"""Unit tests for hub.py:  python -m unittest -v  (from this folder)."""

import json
import tempfile
import unittest
from pathlib import Path

import core
from hub import Hub


def scan_json(seq=1, **kw):
    s = {"seq": seq, "x": 0, "y": 0, "h": 0, "rpm": 300, "d": [1000] * 360,
         "turn": 0, "corr": 0.99, "length": 4000, "width": 3000}
    s.update(kw)
    return json.dumps(s)


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


class HubTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rec = Path(self.tmp.name) / "scans.jsonl"
        self.clock = FakeClock()
        self.hub = Hub(self.rec, {"max_speed_mm_s": 400}, clock=self.clock)
        self.hub.handle("_link", "connected")

    def tearDown(self):
        self.tmp.cleanup()

    def test_unknown_rule_through_messages(self):
        h = self.hub
        h.handle(core.T_DRIVE_STATUS, "online", True)       # stale retained value, robot node never seen
        self.assertEqual(h.status()["nodes"]["drive"], "unknown")
        h.handle(core.T_POWER_STATUS, "online", True)
        self.assertEqual(h.status()["nodes"]["drive"], "online")
        h.handle(core.T_POWER_STATUS, "offline")
        self.assertEqual(h.status()["nodes"]["drive"], "unknown")
        self.assertEqual(h.status()["nodes"]["power"], "offline")

    def test_broker_lost_means_unknown_and_remote_offline(self):
        h = self.hub
        h.handle(core.T_POWER_STATUS, "online")
        h.handle("_link", "disconnected")
        st = h.status()
        self.assertEqual(st["nodes"]["power"], "unknown")
        self.assertEqual(st["nodes"]["remote"], "offline")

    def test_scan_is_recorded_and_streamed_once(self):
        q = self.hub.subscribe()
        drain(q)                                            # the snapshot
        raw = scan_json(7)
        self.hub.handle(core.T_SCAN, raw)
        self.hub.handle(core.T_SCAN, raw)                   # QoS 1 duplicate
        kinds = [k for k, _ in drain(q)]
        self.assertEqual(kinds.count("scan"), 1)
        lines = self.rec.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["seq"], 7)
        self.assertEqual(self.hub.status()["recorded"], 1)

    def test_bad_scan_is_logged_not_raised(self):
        self.hub.handle(core.T_SCAN, scan_json(d=[0] * 10))
        self.assertEqual(len(self.hub.scans), 0)
        self.assertEqual(self.hub.events[-1]["level"], "warn")

    def test_turn_against_odom_between_scans(self):
        self.hub.handle(core.T_SCAN, scan_json(1, h=0))
        self.hub.handle(core.T_SCAN, scan_json(2, h=90, turn=88))
        row = self.hub.scans[-1]["row"]
        self.assertAlmostEqual(row["dh"], 90)
        self.assertAlmostEqual(row["err"], -2)
        self.assertEqual(row["valid"], 360)

    def test_odom_trail_and_staleness(self):
        h = self.hub
        h.handle(core.T_ODOM, json.dumps({"x": 100, "y": 50, "h": 10, "state": 1}))
        st = h.status()["odom"]
        self.assertFalse(st["stale"])
        self.assertEqual(st["state_name"], "moving")
        self.clock.t = 5.0
        self.assertTrue(h.status()["odom"]["stale"])
        self.assertEqual(h.trail, [[100.0, 50.0]])

    def test_battery_state_change_is_logged(self):
        self.hub.handle(core.T_TELEMETRY, json.dumps({"pack_mv": 10400, "rail5_mv": 5000, "state": "low"}))
        self.assertIn("Battery low", self.hub.events[-1]["text"])

    def test_mode_stopped_is_logged_as_warning(self):
        self.hub.handle(core.T_POWER_STATUS, "online")
        self.hub.handle(core.T_MODE, "stopped", True)
        self.assertEqual(self.hub.status()["mode"], "stopped")
        self.assertEqual(self.hub.events[-1]["level"], "warn")

    def test_mode_is_unknown_while_the_robot_node_is_offline(self):
        h = self.hub
        h.handle(core.T_MODE, "manual", True)                # retained, robot node never seen: stale
        self.assertIsNone(h.status()["mode"])
        h.handle(core.T_POWER_STATUS, "online")
        self.assertEqual(h.status()["mode"], "manual")
        h.handle(core.T_POWER_STATUS, "offline")
        self.assertIsNone(h.status()["mode"])

    def test_odd_payloads_are_dropped_not_raised(self):
        for topic, payload in [(core.T_TELEMETRY, "[1, 2]"), (core.T_TELEMETRY, "null"), (core.T_ODOM, '"x"'),
                               (core.T_ODOM, '{"x": 1}'), (core.T_SCAN, "{}"), (core.T_SCAN, "not json")]:
            self.hub.handle(topic, payload)                  # must not raise
        self.assertEqual(sum(1 for e in self.hub.events if e["text"].startswith("Ignored")), 6)

    def test_unwritable_recording_stops_but_the_scan_still_arrives(self):
        h = Hub(Path(self.tmp.name), {}, clock=self.clock)  # a folder, not a file: open() fails
        h.handle(core.T_SCAN, scan_json(1))
        self.assertEqual(len(h.scans), 1)
        self.assertIsNone(h.status()["record"])
        self.assertIn("Scan recording stopped", h.events[-2]["text"])

    def test_load_replaces_map_and_does_not_record(self):
        self.hub.handle(core.T_SCAN, scan_json(1))
        scans = [core.parse_scan(scan_json(i)) for i in (1, 2, 3)]
        self.hub.load(scans, "room.jsonl")
        self.assertEqual(len(self.hub.scans), 3)
        self.assertEqual(self.hub.status()["source"], "room.jsonl")
        self.assertEqual(len(self.rec.read_text(encoding="utf-8").splitlines()), 1)

    def test_slow_page_gets_a_fresh_snapshot(self):
        q = self.hub.subscribe()
        for i in range(2100):                               # more than the queue holds
            self.hub.handle(core.T_ODOM, json.dumps({"x": i, "y": 0, "h": 0, "state": 1}))
        kinds = [k for k, _ in drain(q)]
        self.assertIn("snapshot", kinds)


    def test_telemetry_and_odom_are_traced_to_csv(self):
        d = Path(self.tmp.name)
        h = Hub(self.rec, {}, clock=self.clock,
                trace_paths={"telemetry": d / "tel.csv", "odom": d / "odom.csv"})
        h.handle("_link", "connected")
        self.assertFalse((d / "tel.csv").exists())              # nothing received yet: no empty file
        self.clock.t = 1.5
        h.handle(core.T_TELEMETRY, json.dumps({"pack_mv": 11800, "rail5_mv": 5020, "state": "ok"}))
        self.clock.t = 2.5
        h.handle(core.T_TELEMETRY, json.dumps({"pack_mv": 10400, "rail5_mv": 4990, "state": "low"}))
        h.handle(core.T_ODOM, json.dumps({"x": 120, "y": -4, "h": 1.25, "state": 1}))
        tel = [r.split(",") for r in (d / "tel.csv").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(tel[0], ["t_s", "time", "pack_mv", "rail5_mv", "state"])
        self.assertEqual([r[0] for r in tel[1:]], ["1.500", "2.500"])
        self.assertEqual(tel[2][2:], ["10400", "4990", "low"])
        odom = [r.split(",") for r in (d / "odom.csv").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(odom[0][2:], ["x_mm", "y_mm", "h_deg", "state"])
        self.assertEqual(odom[1][2:], ["120.0", "-4.0", "1.25", "1"])

    def test_bad_telemetry_is_not_traced(self):
        d = Path(self.tmp.name)
        h = Hub(self.rec, {}, clock=self.clock, trace_paths={"telemetry": d / "tel.csv"})
        h.handle(core.T_TELEMETRY, json.dumps({"pack_mv": "x"}))
        self.assertFalse((d / "tel.csv").exists())

    def test_node_age_counts_from_each_state_change(self):
        h = self.hub
        self.clock.t = 10.0
        h.handle(core.T_POWER_STATUS, "online")
        h.handle(core.T_DRIVE_STATUS, "online")
        self.clock.t = 12.5
        st = h.status()
        self.assertEqual(st["node_age"]["power"], 2.5)
        self.assertEqual(st["node_age"]["drive"], 2.5)
        h.handle(core.T_POWER_STATUS, "offline")          # drive becomes unknown at the same moment
        self.clock.t = 13.0
        st = h.status()
        self.assertEqual(st["node_age"]["power"], 0.5)
        self.assertEqual(st["node_age"]["drive"], 0.5)
        self.assertEqual(st["nodes"]["drive"], "unknown")
        self.assertEqual(st["uptime"], 13.0)

    def test_telemetry_history_is_kept_and_streamed(self):
        q = self.hub.subscribe()
        drain(q)
        for i in range(130):                                # more than the history keeps
            self.clock.t = float(i)
            self.hub.handle(core.T_TELEMETRY, json.dumps({"pack_mv": 12000 - i, "rail5_mv": 5000, "state": "ok"}))
        sent = [d for k, d in drain(q) if k == "telemetry"]
        self.assertEqual(len(sent), 130)
        self.assertEqual(sent[-1], [129.0, 11871, 5000, "ok"])
        hist = self.hub.snapshot()["tel_history"]
        self.assertEqual(len(hist), 120)
        self.assertEqual(hist[0][0], 10.0)

    def test_scan_row_carries_rpm(self):
        self.hub.handle(core.T_SCAN, scan_json(rpm=298.5))
        self.assertEqual(self.hub.scans[-1]["row"]["rpm"], 298.5)

    def test_power_telemetry_timeout_marks_offline_before_lwt(self):
        h = self.hub
        self.clock.t = 1.0
        h.handle(core.T_POWER_STATUS, "online")
        h.handle(core.T_DRIVE_STATUS, "online")
        h.handle(core.T_MODE, "manual")
        h.handle(core.T_TELEMETRY, json.dumps({"pack_mv": 12000, "rail5_mv": 5000, "state": "ok"}))
        self.assertEqual(h.status()["nodes"]["power"], "online")
        self.assertEqual(h.status()["nodes"]["drive"], "online")

        # 2.0 s later: still within POWER_TIMEOUT_S
        self.clock.t = 3.0
        h.tick()
        self.assertEqual(h.status()["nodes"]["power"], "online")

        # 2.6 s after last telemetry: flips offline immediately without waiting 15 s for LWT
        self.clock.t = 3.6
        h.tick()
        st = h.status()
        self.assertEqual(st["nodes"]["power"], "offline")
        self.assertEqual(st["nodes"]["drive"], "unknown")
        self.assertIsNone(st["mode"])
        self.assertTrue(any("telemetry timeout" in e["text"] for e in h.events))

        # Later LWT offline arrives: no duplicate Robot node offline log
        n_events = len(h.events)
        self.clock.t = 16.0
        h.handle(core.T_POWER_STATUS, "offline")
        self.assertEqual(len(h.events), n_events)

        # Reconnect: power online snaps back immediately before first new telemetry
        self.clock.t = 20.0
        h.handle(core.T_POWER_STATUS, "online")
        self.assertEqual(h.status()["nodes"]["power"], "online")
        self.assertEqual(h.status()["nodes"]["drive"], "online")


if __name__ == "__main__":
    unittest.main()
