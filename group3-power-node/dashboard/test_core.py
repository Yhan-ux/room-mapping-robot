"""Unit tests for core.py:  python -m unittest -v  (from this folder)."""

import json
import math
import os
import tempfile
import unittest

import core


def scan(**kw):
    s = {"seq": 1, "x": 0, "y": 0, "h": 0, "rpm": 300, "d": [0] * 360,
         "turn": 0, "corr": 0.99, "length": 0, "width": 0}
    s.update(kw)
    return s


class MapMaths(unittest.TestCase):
    def test_front_reading_at_heading_zero_lies_on_x(self):
        d = [0] * 360
        d[0] = 1000
        xs, ys = core.scan_points(scan(d=d))
        self.assertEqual(len(xs), 1)
        self.assertAlmostEqual(xs[0], 1000)
        self.assertAlmostEqual(ys[0], 0)

    def test_reading_90_is_to_the_left_ccw(self):
        d = [0] * 360
        d[90] = 500
        xs, ys = core.scan_points(scan(d=d))
        self.assertAlmostEqual(xs[0], 0, places=6)
        self.assertAlmostEqual(ys[0], 500)

    def test_pose_and_heading_are_applied(self):
        d = [0] * 360
        d[0] = 1000                         # straight ahead of a robot at (200, 100) facing +y
        xs, ys = core.scan_points(scan(x=200, y=100, h=90, d=d))
        self.assertAlmostEqual(xs[0], 200, places=6)
        self.assertAlmostEqual(ys[0], 1100)

    def test_zero_readings_are_skipped(self):
        xs, _ = core.scan_points(scan())
        self.assertEqual(xs, [])

    def test_wrap180(self):
        self.assertEqual(core.wrap180(190), -170)
        self.assertEqual(core.wrap180(-190), 170)
        self.assertEqual(core.wrap180(90), 90)


class Parsing(unittest.TestCase):
    def test_good_scan(self):
        self.assertEqual(core.parse_scan(json.dumps(scan()))["seq"], 1)

    def test_short_scan_rejected(self):
        with self.assertRaises(ValueError):
            core.parse_scan(json.dumps(scan(d=[0] * 359)))
        for bad in ({"seq": "<img src=x onerror=alert(1)>"}, {"length": "4000"}, {"width": None}, {"h": float("nan")},
                    {"seq": True}, {"d": ["1"] * 360}, {"d": [-5] * 360}):
            with self.assertRaises(ValueError, msg=str(bad)):
                core.parse_scan(json.dumps(scan(**bad)))
        with self.assertRaises(ValueError):
            core.parse_scan("[1, 2, 3]")
        self.assertNotIn("rpm", core.parse_scan(json.dumps(scan(rpm="fast"))))

    def test_missing_key_rejected(self):
        s = scan()
        del s["width"]
        with self.assertRaises(ValueError):
            core.parse_scan(s)

    def test_load_scans_skips_bad_lines(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(json.dumps(scan(seq=1)) + "\n\nnot json\n" + json.dumps(scan(seq=2)) + "\n")
            path = f.name
        try:
            scans, bad = core.load_scans(path)
        finally:
            os.unlink(path)
        self.assertEqual([s["seq"] for s in scans], [1, 2])
        self.assertEqual(bad, 1)

    def test_scan_row_turn_against_odom(self):
        r = core.scan_row(scan(h=-170, turn=-25), prev_h=170)   # ODOM turned +20 across the +-180 seam
        self.assertAlmostEqual(r["dh"], 20)
        self.assertAlmostEqual(r["err"], -45)
        self.assertIsNone(core.scan_row(scan(), None)["dh"])


class Driving(unittest.TestCase):
    def test_forward(self):
        self.assertEqual(core.drive_speeds(1, 0, 200, 100), (200, 200))

    def test_turn_left_in_place_is_ccw(self):
        l, r = core.drive_speeds(0, 1, 200, 100)
        self.assertLess(l, 0)
        self.assertGreater(r, 0)

    def test_forward_and_right(self):
        self.assertEqual(core.drive_speeds(1, -1, 200, 100), (300, 100))


class NodeStatus(unittest.TestCase):
    def test_unknown_while_robot_node_offline(self):
        st = {"power": "offline", "drive": "online", "lidar": "online"}   # stale retained values
        self.assertEqual(core.node_display(st, "power"), "offline")
        self.assertEqual(core.node_display(st, "drive"), "unknown")
        self.assertEqual(core.node_display(st, "lidar"), "unknown")

    def test_never_seen_is_unknown(self):
        self.assertEqual(core.node_display({}, "power"), "unknown")
        self.assertEqual(core.node_display({"drive": "online"}, "drive"), "unknown")

    def test_own_values_while_robot_node_online(self):
        st = {"power": "online", "drive": "online", "lidar": "offline"}
        self.assertEqual(core.node_display(st, "drive"), "online")
        self.assertEqual(core.node_display(st, "lidar"), "offline")

    def test_no_broker_means_unknown(self):
        self.assertEqual(core.node_display({"power": "online"}, "power", link_up=False), "unknown")


if __name__ == "__main__":
    unittest.main()
