"""Group 3 dashboard and remote for the room-mapping robot (PWR-4, PWR-5, OPT-1 buttons, OPT-5).

    python dashboard.py --host 192.168.1.20          live: broker on this laptop, opens the browser
    python dashboard.py --load ../logs/FILE.jsonl     also draw a recorded file
    python dashboard.py --no-mqtt --load FILE         replay a file without a broker (OPT-5)
    python dashboard.py --host 192.168.1.20 --lan     also let a phone on the same Wi-Fi drive (with a key)

How it is built (three parts, one process):
    Link   paho-mqtt client: last will, subscribes to robot/#, publishes robot/remote/*.
           Its network loop runs in paho's own thread and only calls hub.handle().
    Hub    hub.py: the state (node status with the unknown rule, mode, telemetry, pose, scans),
           the event log and the scan recording.
    Web    a small HTTP server. It serves web/ (the page) and streams the hub's events to the
           page with Server-Sent Events; the page sends commands back with POST /api/... .
           By default it listens on 127.0.0.1 only: nothing outside this laptop can reach it.
           With --lan it also listens on the Wi-Fi, for a phone: another device must show the
           key printed at start, and may only drive, stop, scan and change mode (Quit, Load,
           Clear and Save PNG stay on the laptop).

Closing (PWR-4): Ctrl+C here, or Quit on the page, publishes robot/remote/status offline
before the program exits; a crash or a killed process leaves it to the last will.
"""

import argparse
import json
import queue
import secrets
import socket
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import paho.mqtt.client as mqtt

import core
from hub import Hub

HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
LOGS = HERE.parent / "logs"
KEEPALIVE_S = 10
TICK_S = 0.25            # status pushed to the page 4 times a second (staleness, ages)
MAX_BODY = 20_000_000
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
DEFAULTS = {"max_speed_mm_s": 400, "default_speed_mm_s": 200, "turn_ratio": 0.5,
            "pack_full_mv": 12600, "pack_low_mv": 10500, "pack_critical_mv": 9900, "pack_empty_mv": 9000,
            "rail_min_mv": 4750, "rail_max_mv": 5250,
            # robot outline on the map, mm from the lidar axis (the point ODOM tracks). Until group 1 gives the
            # chassis size these are the SYS-9 limits: front edge < 300 mm, sides < 200 mm from the lidar axis.
            "robot_front_mm": 300, "robot_back_mm": 200, "robot_half_width_mm": 200, "lidar_radius_mm": 50}


def lan_addresses():
    """This laptop's IPv4 addresses on its networks (Wi-Fi, hotspot), for the phone link."""
    ips, first = set(), []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:                                   # the address of the default route, if there is one
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # no packet is sent
            first = [s.getsockname()[0]]
    except OSError:
        pass
    rest = sorted(ips - set(first))
    return [ip for ip in first + rest if not ip.startswith(("127.", "169.254."))]


def load_config():
    """Optional config.local.json next to this file (ignored by git); see config.example.json."""
    path = HERE / "config.local.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


class Link:
    """The dashboard's MQTT connection. Runs in paho's thread; only calls hub.handle()."""

    def __init__(self, host, port, client_id, hub):
        self.hub = hub
        self.closed = False
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        # Last will: the broker publishes this if we vanish without a clean disconnect (crash, Wi-Fi lost).
        c.will_set(core.T_REMOTE_STATUS, "offline", qos=1, retain=True)
        c.reconnect_delay_set(min_delay=1, max_delay=5)
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_message
        c.connect_async(host, port, keepalive=KEEPALIVE_S)   # the page opens even if the broker is down
        c.loop_start()
        self.c = c

    def _on_connect(self, c, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.hub.handle("_link", f"refused ({reason_code})")
            return
        c.publish(core.T_REMOTE_STATUS, "online", qos=1, retain=True)
        c.subscribe("robot/#", qos=1)   # on every reconnect: also re-reads the retained values
        self.hub.handle("_link", "connected")

    def _on_disconnect(self, c, userdata, flags, reason_code, properties):
        self.hub.handle("_link", "disconnected" if self.closed else f"disconnected ({reason_code})")

    def _on_message(self, c, userdata, msg):
        self.hub.handle(msg.topic, msg.payload.decode("utf-8", "replace"), msg.retain)

    def cmd(self, word):
        # QoS 1 and NOT retained: a retained "stop" would replay to the robot node on every reconnect.
        return self.c.publish(core.T_REMOTE_CMD, word, qos=1, retain=False).rc == mqtt.MQTT_ERR_SUCCESS

    def drive(self, l, r):
        return self.c.publish(core.T_REMOTE_DRIVE, json.dumps({"l": l, "r": r}), qos=0).rc == mqtt.MQTT_ERR_SUCCESS

    def close(self):
        """PWR-4: a clean disconnect does not fire the will, so publish offline ourselves first."""
        if self.closed:
            return
        self.closed = True
        try:
            if self.c.is_connected():
                self.c.publish(core.T_REMOTE_STATUS, "offline", qos=1, retain=True).wait_for_publish(2)
        except (RuntimeError, ValueError):
            pass
        self.c.disconnect()
        self.c.loop_stop()


class Handler(BaseHTTPRequestHandler):
    # set on the class by main()
    hub = link = stop = None
    cfg = {}
    key = None                 # needed by any device other than this laptop (--lan)
    lan_urls = []
    LAPTOP_ONLY = ("/api/load", "/api/clear", "/api/png", "/api/quit")

    def log_message(self, fmt, *args):      # keep the terminal quiet
        pass

    # ---------- helpers ----------
    def _send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode())

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _authorized(self):
        """This laptop always; another device only with the key (header X-Key or ?key=)."""
        if self._local():
            return True
        given = self.headers.get("X-Key") or parse_qs(urlsplit(self.path).query).get("key", [""])[0]
        return self.key is not None and secrets.compare_digest(given, self.key)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        if n > MAX_BODY:
            raise ValueError("Request too large.")
        return self.rfile.read(n)

    # ---------- GET: the page and the event stream ----------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/hello":
            ok = self._authorized()
            return self._json({"authorized": ok, "local": self._local(),
                               "lan_urls": self.lan_urls if self._local() else []})
        if path == "/events":
            if not self._authorized():
                return self._json({"ok": False, "error": "Wrong or missing key."}, 403)
            return self._events()
        name = "index.html" if path == "/" else path.lstrip("/")
        f = (WEB / name).resolve()
        if f.parent != WEB.resolve() or not f.is_file() or f.suffix not in CONTENT_TYPES:
            return self._send(404, b"not found", "text/plain")
        self._send(200, f.read_bytes(), CONTENT_TYPES[f.suffix])

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        q = self.hub.subscribe()
        try:
            while not self.stop.is_set():
                try:
                    kind, data = q.get(timeout=5)
                    self.wfile.write(f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            self.hub.unsubscribe(q)

    # ---------- POST: commands from the page ----------
    def do_POST(self):
        # Only this dashboard's own page may send commands (not another web site open in the browser),
        # another device needs the key, and only the laptop may quit, load, clear or save.
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://{self.headers.get('Host', '')}":
            return self._json({"ok": False, "error": "Request from another web site refused."}, 403)
        path = self.path.split("?")[0]
        if not self._authorized():
            return self._json({"ok": False, "error": "Wrong or missing key."}, 403)
        if path in self.LAPTOP_ONLY and not self._local():
            return self._json({"ok": False, "error": "Only available on the laptop."}, 403)
        try:
            route = {"/api/cmd": self._cmd, "/api/drive": self._drive, "/api/load": self._load,
                     "/api/clear": self._clear, "/api/png": self._png, "/api/quit": self._quit}.get(path)
            if route is None:
                return self._json({"ok": False, "error": "Unknown request."}, 404)
            route()
        except KeyError as e:
            self._json({"ok": False, "error": f"Missing field {e}."}, 400)
        except (ValueError, TypeError, OverflowError) as e:   # OverflowError: int(Infinity)
            msg = str(e) or "Bad request"
            self._json({"ok": False, "error": msg[0].upper() + msg[1:] + ("" if msg.endswith(".") else ".")}, 400)

    def _cmd(self):
        word = json.loads(self._body())["cmd"]
        if word not in core.COMMANDS:
            raise ValueError(f"Unknown command: {word}.")
        ok = self.link is not None and self.link.cmd(word)
        who = "" if self._local() else f" (from {self.client_address[0]})"
        self.hub.log("info" if ok else "error", f"Sent {word}{who}" if ok else f"{word.capitalize()} not sent: no broker connection")
        if not ok:
            return self._json({"ok": False, "error": "No connection to the broker."})
        self._json({"ok": ok})

    def _drive(self):
        d = json.loads(self._body())
        top = int(self.cfg["max_speed_mm_s"])
        l = max(-top, min(top, int(d["l"])))
        r = max(-top, min(top, int(d["r"])))
        ok = self.link is not None and self.link.drive(l, r)
        self._json({"ok": ok, "l": l, "r": r})

    def _load(self):
        name = self.headers.get("X-Filename", "file")[:120]
        scans, bad = [], 0
        for line in self._body().decode("utf-8", "replace").splitlines():
            if line.strip():
                try:
                    scans.append(core.parse_scan(line))
                except (ValueError, TypeError):
                    bad += 1
        self.hub.load(scans, name, bad)
        self._json({"ok": True, "scans": len(scans), "bad": bad})

    def _clear(self):
        self.hub.clear()
        self._json({"ok": True})

    def _png(self):
        data = self._body()
        if not data.startswith(b"\x89PNG"):
            raise ValueError("Not a PNG image.")
        LOGS.mkdir(parents=True, exist_ok=True)
        path = LOGS / time.strftime("map-%Y%m%d-%H%M%S.png")
        path.write_bytes(data)
        self.hub.log("ok", f"Map saved to logs/{path.name}")
        self._json({"ok": True, "file": path.name})

    def _quit(self):
        self._json({"ok": True})
        self.stop.set()


def main():
    cfg = dict(DEFAULTS, **load_config())
    ap = argparse.ArgumentParser(description="Group 3 dashboard and remote")
    ap.add_argument("--host", default=cfg.get("host", "localhost"), help="broker address (laptop IP)")
    ap.add_argument("--port", type=int, default=cfg.get("port", 1883))
    # A broker allows one connection per client id: a second program with the same id kicks the first off,
    # and both keep reconnecting and losing messages. So each run gets its own id unless one is given.
    ap.add_argument("--client-id", default=cfg.get("client_id") or f"dashboard-{secrets.token_hex(3)}")
    ap.add_argument("--http-port", type=int, default=cfg.get("http_port", 8080), help="port of the page")
    ap.add_argument("--record", type=Path, help="append received scans here (default: a new "
                    "logs/scans-<date>-<time>.jsonl per run, so runs never mix)")
    ap.add_argument("--load", type=Path, help="draw a recorded scans .jsonl at start (OPT-5)")
    ap.add_argument("--no-mqtt", action="store_true", help="no broker: only replay files")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--lan", action="store_true", default=cfg.get("lan", False),
                    help="also serve the page on the Wi-Fi so a phone can drive (needs the key)")
    ap.add_argument("--key", default=cfg.get("lan_key"), help="the phone key (default: a new random one per run)")
    ap.add_argument("--quit-after", type=float, help=argparse.SUPPRESS)   # for automated tests
    a = ap.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    record = a.record or LOGS / f"scans-{stamp}.jsonl"   # each file is created at its first message
    trace = None if a.no_mqtt else {"telemetry": LOGS / f"telemetry-{stamp}.csv", "odom": LOGS / f"odom-{stamp}.csv"}
    page_cfg = {k: cfg[k] for k in DEFAULTS}
    page_cfg["broker"] = None if a.no_mqtt else f"{a.host}:{a.port}"
    hub = Hub(record, page_cfg, trace_paths=trace)
    if a.no_mqtt:
        hub.link_text = "no broker (replay only)"
    if a.load:
        scans, bad = core.load_scans(a.load)
        hub.load(scans, a.load.name, bad)

    stop = threading.Event()
    url = f"http://127.0.0.1:{a.http_port}/"
    Handler.hub, Handler.stop, Handler.cfg = hub, stop, cfg
    if a.lan:
        Handler.key = a.key or f"{secrets.randbelow(10**6):06d}"
        Handler.lan_urls = [f"http://{ip}:{a.http_port}/?key={Handler.key}" for ip in lan_addresses()]
    try:
        httpd = ThreadingHTTPServer(("0.0.0.0" if a.lan else "127.0.0.1", a.http_port), Handler)
    except OSError as e:
        raise SystemExit(f"Port {a.http_port} is busy ({e}). Is the dashboard already running? "
                         f"Close it, or use --http-port 8081.")
    httpd.daemon_threads = True
    link = None if a.no_mqtt else Link(a.host, a.port, a.client_id, hub)
    Handler.link = link
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    print(f"Dashboard: {url}   broker: {page_cfg['broker'] or 'none'}   Ctrl+C or Quit on the page to close")
    if a.lan:
        print(f"Phone (same Wi-Fi; allow TCP {a.http_port} in Windows Firewall once):")
        for u in Handler.lan_urls or [f"http://<laptop IP>:{a.http_port}/?key={Handler.key}"]:
            print("   ", u)
        hub.log("info", f"Phone control on, key {Handler.key}")
    if not a.no_browser:
        webbrowser.open(url)
    t_end = time.monotonic() + a.quit_after if a.quit_after else None
    try:
        while not stop.wait(TICK_S):
            hub.tick()
            if t_end and time.monotonic() > t_end:
                break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        hub.log("info", "Dashboard closing")
        if link:
            link.close()          # publishes robot/remote/status offline (PWR-4)
        httpd.shutdown()
        print("Closed: robot/remote/status offline published." if link else "Closed.")


if __name__ == "__main__":
    main()
