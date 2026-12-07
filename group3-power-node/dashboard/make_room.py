"""Write a scans file for a rectangular room of known size (OPT-5: "the map drawn from a recorded
file of scans, one the group writes for a rectangular room of known size").

    python make_room.py --room 4000 3000                     -> ../logs/room-4000x3000.jsonl
    python make_room.py --room 5200 2400 --noise 15 --out my-room.jsonl
    python dashboard.py --no-mqtt --load ../logs/room-4000x3000.jsonl

The scans use the same geometry as tools/mqtt_stub.py (spec Section 4.3): the robot starts at
30 % / 40 % of the room, facing +x, and visits a few poses, turning 90 degrees CCW on the way.
Length and width are computed as the F446 would (median of +-5 degrees around each side).
"""

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import mqtt_stub  # noqa: E402  (shared tool: room_scan(), room())

POSES = [(0, 0, 0), (600, 0, 0), (1200, 0, 0), (1200, 0, 90), (1200, 500, 90), (1200, 500, 180), (600, 500, 180)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--room", nargs=2, type=int, default=[4000, 3000], metavar=("W", "L"),
                    help="room size in mm along x (W) and y (L), as in mqtt_stub.py")
    ap.add_argument("--noise", type=float, default=0.0, help="Gaussian noise on each reading, mm (sd)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    w, l = a.room
    rnd = random.Random(a.seed)
    sx, sy = w * 0.3, l * 0.4
    out = a.out or HERE.parent / "logs" / f"room-{w}x{l}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    prev_h = 0
    with open(out, "w", encoding="utf-8") as f:
        for seq, (x, y, h) in enumerate(POSES, start=1):
            if not (0 < sx + x < w and 0 < sy + y < l):
                raise SystemExit(f"pose {seq} is outside a {w} x {l} room; use a bigger --room")
            d = mqtt_stub.room_scan(sx + x, sy + y, h, w, l)
            if a.noise:
                d = [max(0, round(v + rnd.gauss(0, a.noise))) if v else 0 for v in d]
            length, width = mqtt_stub.room(d, h)
            turn = (h - prev_h + 180) % 360 - 180
            prev_h = h
            f.write(json.dumps({"seq": seq, "x": x, "y": y, "h": h, "rpm": 300, "d": d, "turn": turn,
                                "corr": 1.0, "length": length, "width": width}) + "\n")
    print(f"{len(POSES)} scans of a {w} x {l} mm room -> {out}")


if __name__ == "__main__":
    main()
