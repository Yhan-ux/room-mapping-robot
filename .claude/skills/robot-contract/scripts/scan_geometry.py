"""Scan geometry of the room-mapping robot (specification Section 4.3), as a reference.

The F446 (front distance, ROOM) and the dashboard (map points) must agree with these
functions; use them to produce the expected numbers for a recorded scan.

    python scan_geometry.py scan.json               # a robot/lidar/scan payload ("d" and "h")
    python scan_geometry.py d.json --heading 90     # a bare list of 360 distances
    python scan_geometry.py --selftest

Conventions: reading i lies i degrees counterclockwise from the robot's front; 0 means
no reading; valid readings are 150..6000 mm.
"""

import argparse
import json
import math

N = 360
RANGE_MIN_MM, RANGE_MAX_MM = 150, 6000
LATERAL_MM = 200        # front distance corridor half-width
WALL_SECTOR_DEG = 5     # +/- degrees around 0, 90, 180, 270 for a wall's median
SWAP_DEG = 45


def valid(v):
    return RANGE_MIN_MM <= v <= RANGE_MAX_MM


def front_distance(d):
    """Smallest d_i cos(theta_i) over valid readings within 90 deg of the front whose
    lateral offset |d_i sin(theta_i)| is within 200 mm; 0 if none. Readings at exactly
    +/-90 deg are excluded: their forward component is 0, which would read as 'none'."""
    best = None
    for i in range(N):
        a = i if i < 180 else i - 360          # -180..179, signed angle from the front
        if abs(a) >= 90 or not valid(d[i]):
            continue
        t = math.radians(a)
        if abs(d[i] * math.sin(t)) <= LATERAL_MM:
            fwd = d[i] * math.cos(t)
            best = fwd if best is None else min(best, fwd)
    return 0 if best is None else round(best)


def side(d, center):
    """Median of the valid readings within WALL_SECTOR_DEG of `center`; 0 if none."""
    v = sorted(d[(center + k) % N] for k in range(-WALL_SECTOR_DEG, WALL_SECTOR_DEG + 1)
               if valid(d[(center + k) % N]))
    if not v:
        return 0
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def room(d, h_deg):
    """(length along x, width along y) in mm as ROOM carries them, from the scan and the
    ODOM heading held at SCAN_CMD. Same rule as mqtt_stub.py."""
    f, lf, b, rt = (side(d, c) for c in (0, 90, 180, 270))
    along = f + b if f and b else 0
    across = lf + rt if lf and rt else 0
    hh = abs((h_deg + 180) % 360 - 180)
    if SWAP_DEG < hh < 180 - SWAP_DEG:
        along, across = across, along
    return round(along), round(across), dict(front=f, left=lf, back=b, right=rt)


def to_world(d, x, y, h_deg):
    """Map points (X_i, Y_i) for the valid readings of a scan taken at pose (x, y, h)."""
    pts = []
    for i, di in enumerate(d):
        if valid(di):
            phi = math.radians(h_deg + i)
            pts.append((x + di * math.cos(phi), y + di * math.sin(phi)))
    return pts


def rect_room_scan(px, py, h_deg, w, l):
    """Synthetic scan from (px, py) in a w x l room (room frame), as mqtt_stub.py makes."""
    out = []
    for i in range(N):
        phi = math.radians(h_deg + i)
        c, s = math.cos(phi), math.sin(phi)
        tx = (w - px) / c if c > 1e-9 else (-px / c if c < -1e-9 else math.inf)
        ty = (l - py) / s if s > 1e-9 else (-py / s if s < -1e-9 else math.inf)
        dd = round(min(tx, ty))
        out.append(dd if valid(dd) else 0)
    return out


def selftest():
    w, l = 4000, 3000
    d = rect_room_scan(1200, 1200, 0, w, l)
    assert front_distance(d) == 2800, front_distance(d)

    # The median of +/-5 deg around a flat wall reads ~0.1 % long (d / cos ~3 deg):
    # that bias is part of the specified method, so allow 0.5 %.
    def near(got, want):
        return abs(got - want) <= 0.005 * want

    L, W, _ = room(d, 0)
    assert near(L, 4000) and near(W, 3000), (L, W)
    d90 = rect_room_scan(1200, 1200, 90, w, l)
    L, W, _ = room(d90, 90)
    assert near(L, 4000) and near(W, 3000), (L, W)
    # every map point of a scan lies on a wall
    for X, Y in to_world(d, 1200, 1200, 0):
        assert min(abs(X), abs(X - w), abs(Y), abs(Y - l)) < 1.0, (X, Y)
    print("scan_geometry selftest: OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scan", nargs="?", help="JSON: robot/lidar/scan payload or list of 360")
    ap.add_argument("--heading", type=float, help="ODOM heading at SCAN_CMD, degrees")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.scan:
        selftest()
        return
    with open(a.scan) as fh:
        obj = json.load(fh)
    d = obj["d"] if isinstance(obj, dict) else obj
    h = a.heading if a.heading is not None else (obj.get("h", 0) if isinstance(obj, dict) else 0)
    if len(d) != N:
        raise SystemExit(f"expected {N} readings, got {len(d)}")
    length, width, sides = room(d, h)
    print(f"valid readings : {sum(valid(v) for v in d)} / {N}")
    print(f"front distance : {front_distance(d)} mm")
    print("walls          : " + ", ".join(f"{k} {v} mm" for k, v in sides.items()))
    print(f"ROOM (h={h:g})  : length {length} mm, width {width} mm")
    if isinstance(obj, dict) and "length" in obj:
        print(f"payload says   : length {obj['length']} mm, width {obj['width']} mm")


if __name__ == "__main__":
    main()
