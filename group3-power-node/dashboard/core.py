"""Pure logic of the group 3 dashboard: no GUI and no network, so it can be unit-tested.

Contract references (spec Section 4, `robot-contract` skill):
- Positions in mm from the start point; x where the robot faced at the start, y to its left,
  heading h in degrees counterclockwise (CCW) from x.
- Reading i of a scan lies i degrees CCW from the robot's front; d = 0 means "no reading".
- Map point: X = x + d cos(h + i), Y = y + d sin(h + i).
"""

import json
import math

# MQTT topics (spec Section 4.2). Only the robot/remote/* topics are published by the dashboard.
T_POWER_STATUS = "robot/power/status"
T_DRIVE_STATUS = "robot/drive/status"
T_LIDAR_STATUS = "robot/lidar/status"
T_REMOTE_STATUS = "robot/remote/status"
T_ODOM = "robot/drive/odom"
T_SCAN = "robot/lidar/scan"
T_TELEMETRY = "robot/power/telemetry"
T_MODE = "robot/mode"
T_REMOTE_DRIVE = "robot/remote/drive"
T_REMOTE_CMD = "robot/remote/cmd"

SCAN_N = 360
SCAN_KEYS = ("seq", "x", "y", "h", "d", "turn", "corr", "length", "width")
SCAN_NUMBERS = ("x", "y", "h", "turn", "corr", "length", "width")
COMMANDS = ("manual", "scan", "stop", "auto", "start")


def wrap180(a):
    """Angle in degrees wrapped into [-180, 180)."""
    return (a + 180.0) % 360.0 - 180.0


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def parse_scan(payload):
    """Parse and check one robot/lidar/scan payload (str or dict). Raises ValueError if malformed.

    Every field the page shows must be a number: anything on the broker can publish here, and a string in
    seq or length must never reach the page as text it could treat as HTML.
    """
    s = json.loads(payload) if isinstance(payload, (str, bytes)) else payload
    if not isinstance(s, dict):
        raise ValueError("Scan is not a JSON object")
    s = dict(s)
    missing = [k for k in SCAN_KEYS if k not in s]
    if missing:
        raise ValueError(f"Scan without {', '.join(missing)}")
    if not isinstance(s["seq"], int) or isinstance(s["seq"], bool):
        raise ValueError("Scan seq is not an integer")
    bad = [k for k in SCAN_NUMBERS if not _number(s[k])]
    if bad:
        raise ValueError(f"Scan {', '.join(bad)} not a number")
    if not isinstance(s["d"], list) or len(s["d"]) != SCAN_N:
        raise ValueError(f"Scan d has {len(s['d']) if isinstance(s['d'], list) else 'no'} readings, not {SCAN_N}")
    if not all(_number(v) and v >= 0 for v in s["d"]):
        raise ValueError("Scan d has a reading that is not a distance")
    if "rpm" in s and not _number(s["rpm"]):
        s.pop("rpm")                         # optional: dropped rather than shown
    return s


def scan_points(s):
    """Map points of one scan as two lists (xs, ys) in mm, skipping d = 0."""
    xs, ys = [], []
    for i, d in enumerate(s["d"]):
        if d:
            phi = math.radians(s["h"] + i)
            xs.append(s["x"] + d * math.cos(phi))
            ys.append(s["y"] + d * math.sin(phi))
    return xs, ys


def drive_speeds(forward, turn, speed, turn_speed):
    """Wheel speeds {l, r} in mm/s for the arrow keys held.

    forward: +1 up, -1 down, 0 neither; turn: +1 left (CCW), -1 right, 0 neither.
    Turning CCW means the right wheel runs faster than the left one.
    """
    l = forward * speed - turn * turn_speed
    r = forward * speed + turn * turn_speed
    return int(round(l)), int(round(r))


def node_display(statuses, node, link_up=True):
    """What the dashboard shows for a node: 'online', 'offline' or 'unknown' (PWR-5).

    statuses: the last payload seen on each robot/<node>/status topic, e.g. {"power": "online"}.
    The drive and the lidar are only known through the robot node, so while the robot node
    (power) is offline or never seen, they are 'unknown' whatever their retained value says.
    Without a broker link the dashboard knows nothing, so everything is 'unknown'.
    """
    if not link_up:
        return "unknown"
    power = statuses.get("power")
    if node == "power":
        return power if power in ("online", "offline") else "unknown"
    if power != "online":
        return "unknown"
    value = statuses.get(node)
    return value if value in ("online", "offline") else "unknown"


def load_scans(path):
    """Read a scans.jsonl file. Returns (scans, number of bad lines skipped)."""
    scans, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                scans.append(parse_scan(line))
            except (ValueError, TypeError):
                bad += 1
    return scans, bad


def scan_row(s, prev_h):
    """Values for the scan list: the lidar's turn against ODOM's heading change since the last scan."""
    dh = None if prev_h is None else wrap180(s["h"] - prev_h)
    err = None if dh is None else wrap180(s["turn"] - dh)
    return {
        "seq": s["seq"], "x": s["x"], "y": s["y"], "h": s["h"],
        "length": s["length"], "width": s["width"],
        "turn": s["turn"], "dh": dh, "err": err, "corr": s["corr"], "hc": s.get("hc"),
    }
