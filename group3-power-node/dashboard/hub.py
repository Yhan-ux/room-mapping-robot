"""The dashboard's state, fed by MQTT messages and read by the web page.

No network and no GUI here, so it can be unit-tested (test_hub.py). The MQTT thread calls
`handle()`; the web server calls `subscribe()` to stream events to each open page.

Events sent to the page (Server-Sent Events, JSON):
    snapshot  everything, sent when a page connects and after load/clear
    status    links, node states, mode, telemetry, pose (on every change and 4 times a second)
    odom      one robot/drive/odom message
    telemetry one robot/power/telemetry message, with its time t (s since start) for the strip chart
    scan      one robot/lidar/scan message with its scan-list row
    log       one line of the event log
"""

import csv
import json
import queue
import threading
import time
from collections import deque

import core

ODOM_STATES = {0: "holding", 1: "moving", 2: "move done", 3: "stopped"}
TRAIL_MAX = 3000          # odometry points kept (10 min at 200 ms)
STALE_S = 3.0             # telemetry / odom older than this is shown as stale
POWER_TIMEOUT_S = 2.5     # 1 Hz telemetry missing longer than this -> show robot node offline without waiting ~15 s for LWT
LOG_MAX = 300
TELEMETRY_COLS = ["pack_mv", "rail5_mv", "state"]
ODOM_COLS = ["x_mm", "y_mm", "h_deg", "state"]
CLIENT_QUEUE = 2000
TEL_HISTORY = 120         # telemetry samples kept for the page's strip chart (2 min at 1 s)


class Hub:
    def __init__(self, record_path=None, config=None, clock=time.monotonic, trace_paths=None):
        self.lock = threading.RLock()
        self.clients = []
        self.record_path = record_path
        # {"telemetry": Path, "odom": Path}: CSV evidence for PWR-7, PWR-8 and DSP-P (one pair per run)
        self.trace_paths = dict(trace_paths or {})
        self.t0 = clock()
        self.config = dict(config or {})
        self.clock = clock
        self.link_text, self.link_up = "connecting", False
        self.statuses = {}            # last payload on robot/<node>/status
        self.t_power_online = None    # clock time robot/power/status last reported online
        self.mode = None              # what the robot node reports on robot/mode
        self.telemetry, self.t_telemetry = None, None
        self.odom, self.t_odom = None, None
        self.trail = []
        self.scans = []               # [{"scan": ..., "row": ...}]
        self.prev_scan_h = None
        self.last_scan_raw = None
        self.source = "live"
        self.events = []
        self.recorded = 0
        self.tel_history = deque(maxlen=TEL_HISTORY)   # [t, pack_mv, rail5_mv, state]
        self.node_shown = {}          # node -> the state last shown on the page
        self.node_since = {}          # node -> clock time that state began (as seen here)

    # ---------- page connections ----------
    def subscribe(self):
        q = queue.Queue(maxsize=CLIENT_QUEUE)
        with self.lock:
            q.put(("snapshot", self.snapshot()))
            self.clients.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.clients:
                self.clients.remove(q)

    def _emit(self, kind, data):
        for q in list(self.clients):
            try:
                q.put_nowait((kind, data))
            except queue.Full:            # a page that stopped reading: resend it everything
                while not q.empty():
                    q.get_nowait()
                q.put_nowait(("snapshot", self.snapshot()))

    # ---------- state the page shows ----------
    def _power_timed_out(self, now):
        """True when 1 Hz telemetry has been seen from the robot node and has stopped for > POWER_TIMEOUT_S."""
        if self.statuses.get("power") != "online" or self.t_telemetry is None:
            return False
        ref = self.t_telemetry if self.t_power_online is None else max(self.t_telemetry, self.t_power_online)
        return (now - ref) > POWER_TIMEOUT_S

    def node_states(self, now=None):
        if now is None:
            now = self.clock()
        statuses = dict(self.statuses, power="offline") if self._power_timed_out(now) else self.statuses
        nodes = {n: core.node_display(statuses, n, self.link_up) for n in ("power", "drive", "lidar")}
        nodes["remote"] = "online" if self.link_up else "offline"
        return nodes

    def _log_node_changes(self, before, after, suffix=""):
        names = {"power": "Robot node", "drive": "Drive", "lidar": "Lidar"}
        for n in ("power", "drive", "lidar"):
            if before.get(n) != after[n]:
                note = f" ({suffix})" if suffix and n == "power" and after[n] == "offline" else ""
                self.log("ok" if after[n] == "online" else "warn", f"{names[n]} {after[n]}{note}")

    def _node_ages(self, nodes, now):
        """Seconds each node has been in the state shown (online, offline, unknown), as seen by the dashboard."""
        for n, v in nodes.items():
            if self.node_shown.get(n) != v:
                self.node_shown[n], self.node_since[n] = v, now
        return {n: round(now - self.node_since[n], 1) for n in nodes}

    def status(self):
        now = self.clock()
        nodes = self.node_states(now)
        tel = odom = None
        if self.telemetry is not None:
            tel = dict(self.telemetry, age=round(now - self.t_telemetry, 1),
                       stale=now - self.t_telemetry > STALE_S)
        if self.odom is not None:
            odom = dict(self.odom, age=round(now - self.t_odom, 1), stale=now - self.t_odom > STALE_S,
                        state_name=ODOM_STATES.get(self.odom.get("state"), "?"))
        return {"link": self.link_text, "link_up": self.link_up, "nodes": nodes,
                "node_age": self._node_ages(nodes, now), "uptime": round(now - self.t0, 1),
                # robot/mode is retained, so it can be stale: like drive and lidar (PWR-5), the mode is only
                # known while the robot node is online
                "mode": self.mode if nodes["power"] == "online" else None,
                "telemetry": tel, "odom": odom, "scans": len(self.scans),
                "source": self.source, "record": self.record_path.name if self.record_path else None,
                "trace": [p.name for p in self.trace_paths.values()], "recorded": self.recorded}

    def snapshot(self):
        with self.lock:
            return {"status": self.status(), "scans": list(self.scans), "trail": list(self.trail),
                    "events": list(self.events), "config": self.config, "tel_history": list(self.tel_history)}

    def tick(self):
        with self.lock:
            prev = dict(self.node_shown)
            st = self.status()
            if prev:
                self._log_node_changes(prev, st["nodes"], suffix="telemetry timeout")
            self._emit("status", st)

    def log(self, level, text):
        """level: info, ok, warn, error."""
        with self.lock:
            e = {"t": time.strftime("%H:%M:%S"), "level": level, "text": text}
            self.events.append(e)
            del self.events[:-LOG_MAX]
            self._emit("log", e)

    # ---------- MQTT messages (called from the MQTT thread) ----------
    def handle(self, topic, payload, retained=False):
        with self.lock:
            try:
                self._handle(topic, payload, retained)
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
                # a malformed payload is logged and dropped; it must never reach paho's network thread
                self.log("warn", f"Ignored a malformed message on {topic}: {e}")

    def _handle(self, topic, payload, retained):
        if topic == "_link":
            up = payload == "connected"
            if payload.startswith("disconnected") and not self.link_up and self.link_text.startswith("disconnected"):
                self.link_text = payload       # still down: no new log line on every retry
                return
            if up != self.link_up or payload != self.link_text:
                self.log("ok" if up else "error", f"Broker {payload}")
            self.link_text, self.link_up = payload, up
            self._emit("status", self.status())
        elif topic in (core.T_POWER_STATUS, core.T_DRIVE_STATUS, core.T_LIDAR_STATUS):
            now = self.clock()
            before = self.node_states(now)
            node = topic.split("/")[1]
            self.statuses[node] = payload
            if node == "power" and payload == "online":
                self.t_power_online = now
            after = self.node_states(now)
            self._log_node_changes(before, after)
            self._emit("status", self.status())
        elif topic == core.T_MODE:
            if payload != self.mode:
                self.log("warn" if payload == "stopped" else "info", f"Robot mode: {payload}")
            self.mode = payload
            self._emit("status", self.status())
        elif topic == core.T_TELEMETRY:
            raw = json.loads(payload)
            # keep only the contract's fields, as numbers and a known state word (the page shows them)
            t = {"pack_mv": int(raw["pack_mv"]), "rail5_mv": int(raw["rail5_mv"]),
                 "state": raw.get("state") if raw.get("state") in ("ok", "low", "critical") else "?"}
            old = self.telemetry.get("state") if self.telemetry else None
            if t.get("state") != old and t.get("state") in ("low", "critical"):
                self.log("error" if t["state"] == "critical" else "warn", f"Battery {t['state']}")
            now = self.clock()
            before = self.node_states(now)
            self.telemetry, self.t_telemetry = t, now
            after = self.node_states(now)
            sample = [round(self.t_telemetry - self.t0, 2), int(t["pack_mv"]), int(t["rail5_mv"]), t.get("state")]
            self.tel_history.append(sample)
            self._emit("telemetry", sample)
            if before != after:
                self._log_node_changes(before, after)
                self._emit("status", self.status())
            self._trace("telemetry", TELEMETRY_COLS, [int(t["pack_mv"]), int(t["rail5_mv"]), t.get("state", "")])
        elif topic == core.T_ODOM:
            o = json.loads(payload)
            o = {"x": float(o["x"]), "y": float(o["y"]), "h": float(o["h"]), "state": o.get("state")}
            self.odom, self.t_odom = o, self.clock()
            self._trace("odom", ODOM_COLS, [o["x"], o["y"], o["h"], "" if o["state"] is None else o["state"]])
            self.trail.append([o["x"], o["y"]])
            del self.trail[:-TRAIL_MAX]
            self._emit("odom", o)
        elif topic == core.T_SCAN:
            if payload == self.last_scan_raw:      # QoS 1 may deliver a duplicate
                return
            self.last_scan_raw = payload
            s = core.parse_scan(payload)
            self._record(s)
            item = self._add_scan(s)
            r = item["row"]
            self.log("ok", f"Scan {r['seq']} received: length {r['length']} mm, width {r['width']} mm")
            self._emit("scan", item)

    def _add_scan(self, s):
        row = core.scan_row(s, self.prev_scan_h)
        row["valid"] = sum(1 for d in s["d"] if d)
        row["rpm"] = s.get("rpm")
        self.prev_scan_h = s["h"]
        item = {"scan": {k: s[k] for k in ("seq", "x", "y", "h", "d", "length", "width", "turn", "corr")},
                "row": row}
        self.scans.append(item)
        return item

    def _record(self, s):
        """Append every received scan to this run's JSONL file: demo evidence, and OPT-5 replays it."""
        if self.record_path is None:
            return
        try:
            self.record_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.record_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(s, t=time.strftime("%Y-%m-%dT%H:%M:%S"))) + "\n")
            self.recorded += 1
        except OSError as e:                      # a full disk or a locked file must not stop the map or the remote
            self.record_path = None
            self.log("warn", f"Scan recording stopped: {e}")

    def _trace(self, kind, cols, values):
        """Append one row to this run's telemetry or odom CSV (created with its header on the first row).

        t_s is seconds since the dashboard started (monotonic, for plots); time is the wall clock, to match
        a multimeter reading or a stopwatch by hand. The values are as received: the robot node's filtered
        10 Hz output reported every 1 s, not the raw ADC samples.
        """
        path = self.trace_paths.get(kind)
        if path is None:
            return
        try:
            new = not path.exists()
            if new:
                path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["t_s", "time"] + cols)
                w.writerow([f"{self.clock() - self.t0:.3f}", time.strftime("%Y-%m-%dT%H:%M:%S")] + values)
        except OSError as e:                      # a full disk or a locked file must not stop the remote
            self.trace_paths.pop(kind, None)
            self.log("warn", f"{kind.capitalize()} recording stopped: {e}")

    # ---------- actions from the page ----------
    def clear(self):
        with self.lock:
            self.scans, self.trail, self.prev_scan_h = [], [], None
            self.source = "live"
            self.log("info", "Map cleared")
            self._emit("snapshot", self.snapshot())

    def load(self, scans, name, bad=0):
        with self.lock:
            self.scans, self.trail, self.prev_scan_h = [], [], None
            for s in scans:
                self._add_scan(s)
            self.source = name
            self.log("info", f"Loaded {len(scans)} scans from {name}" + (f" ({bad} unreadable lines skipped)" if bad else ""))
            self._emit("snapshot", self.snapshot())
