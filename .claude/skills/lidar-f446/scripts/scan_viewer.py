"""Live scan view for LID-9, plus recording for DSP-L-1, from the F446's debug output.

The F446 prints one JSON line per scan on the ST-LINK virtual COM port (USART2), e.g.
    {"seq": 3, "h": 0, "rpm": 300.2, "front": 2800, "length": 4006, "width": 3004,
     "turn": 0, "corr": 0.9876, "d": [360 readings in contract order]}
Only "d" is required. "h" is the ODOM heading held at SCAN_CMD (0 on the bench). Other lines
(logs) are echoed. The viewer recomputes front distance, wall sides and ROOM with the
contract's reference (robot-contract/scripts/scan_geometry.py) and shows them beside the
F446's own numbers, which checks LID-6/LID-7 live.

    python scan_viewer.py --port COM5 [--baud 921600] [--record scans.jsonl]   # live window
    python scan_viewer.py --file scans.jsonl [--index -1] --png scan.png        # replay / save
    python scan_viewer.py --selftest

A 360-reading line is ~2 KB. At 115200 baud that is ~0.2 s per scan, so print one scan per
SCAN_CMD or per second, or raise the VCP baud rate. Plot orientation: robot front up, its left
to the left.
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True     # keep the skill folders clean
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "robot-contract" / "scripts"))
import scan_geometry as geo  # noqa: E402


def parse(line):
    line = line.strip()
    if not line or line[0] not in "[{":
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if isinstance(obj, list):
        obj = {"d": obj}
    return obj if isinstance(obj, dict) and len(obj.get("d", [])) == 360 else None


def summary(s):
    d, h = s["d"], s.get("h", 0)
    L, W, sides = geo.room(d, h)
    return {"valid": sum(1 for v in d if geo.valid(v)), "front": geo.front_distance(d),
            "length": L, "width": W, "sides": sides}


def text_lines(s, m):
    rows = [f"seq {s.get('seq', '-')}   valid {m['valid']}/360   rpm {s.get('rpm', '-')}",
            "d[0] {} d[90] {} d[180] {} d[270] {}".format(*(s["d"][i] for i in (0, 90, 180, 270))),
            "walls F {front:.0f} L {left:.0f} B {back:.0f} R {right:.0f}".format(**m["sides"])]
    for key in ("front", "length", "width"):
        f446 = s.get(key)
        flag = "" if f446 is None or abs(f446 - m[key]) <= 1 else "   <- differs"
        rows.append(f"{key:<6} ref {m[key]:>5}   F446 {f446 if f446 is not None else '-':>5}{flag}")
    if "turn" in s:
        rows.append(f"turn {s['turn']} deg  corr {s.get('corr', '-')}")
    return rows


def draw(ax, s, m):
    ax.clear()
    xs, ys = [], []
    for i, v in enumerate(s["d"]):
        if geo.valid(v):
            t = math.radians(i)
            xs.append(-v * math.sin(t))                      # left of the robot -> left of the plot
            ys.append(v * math.cos(t))                       # front -> up
    ax.scatter(xs, ys, s=4)
    ax.annotate("", xy=(0, 300), xytext=(0, 0), arrowprops=dict(arrowstyle="->", lw=2, color="r"))
    if m["front"]:
        ax.axhline(m["front"], ls=":", c="r", lw=1)
        ax.axvspan(-geo.LATERAL_MM, geo.LATERAL_MM, alpha=0.08, color="r")
    ax.set_aspect("equal")
    ax.grid(True)
    ax.set_xlabel("mm (left <- -> right)")
    ax.set_ylabel("mm (front up)")
    ax.set_title("\n".join(text_lines(s, m)), fontsize=8, loc="left", family="monospace")


def save_png(s, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 8))
    draw(ax, s, summary(s))
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def live(port, baud, record, png=None, max_scans=None):
    import serial                                            # pip install pyserial
    ser = port if hasattr(port, "readline") else serial.serial_for_url(port, baud, timeout=0.2)
    plt = ax = None
    if not png:
        import matplotlib.pyplot as plt
        plt.ion()
        fig, ax = plt.subplots(figsize=(7, 8))
    rec = open(record, "a") if record else None
    n = 0
    try:
        while max_scans is None or n < max_scans:
            raw = ser.readline()
            if not raw:
                if plt:
                    plt.pause(0.01)
                continue
            line = raw.decode("utf-8", "replace")
            s = parse(line)
            if s is None:
                print(line.rstrip())
                continue
            n += 1
            m = summary(s)
            print(" | ".join(text_lines(s, m)[:2]))
            if rec:
                s["t_laptop"] = time.time()
                rec.write(json.dumps(s) + "\n")
                rec.flush()
            if png:
                save_png(s, png)
            else:
                draw(ax, s, m)
                plt.pause(0.01)
    except KeyboardInterrupt:
        pass
    finally:
        if rec:
            rec.close()
    return n


def selftest():
    import os
    import tempfile
    import serial
    d = geo.rect_room_scan(1200, 1200, 0, 4000, 3000)
    L, W, _ = geo.room(d, 0)
    s_line = json.dumps({"seq": 1, "h": 0, "front": geo.front_distance(d), "length": L, "width": W, "d": d})
    ser = serial.serial_for_url("loop://", timeout=0.2)
    ser.write(b"I lidar: ready\n" + s_line.encode() + b"\n")
    with tempfile.TemporaryDirectory() as tmp:
        rec, png = os.path.join(tmp, "r.jsonl"), os.path.join(tmp, "s.png")
        assert live(ser, 0, rec, png=png, max_scans=1) == 1
        got = [json.loads(x) for x in open(rec)]
        assert len(got) == 1 and got[0]["d"] == d and os.path.getsize(png) > 10000
    m = summary(parse(s_line))
    assert not any("differs" in r for r in text_lines(parse(s_line), m))
    print("scan_viewer selftest: OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", help="serial port (COM5) or pyserial URL")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--record", help="append every scan to this JSONL file")
    ap.add_argument("--file", help="replay a JSONL recording instead of a port")
    ap.add_argument("--index", type=int, default=-1, help="with --file: which scan")
    ap.add_argument("--png", help="save the scan to this PNG instead of opening a window")
    a = ap.parse_args()
    if a.file:
        scans = [s for s in (parse(x) for x in open(a.file)) if s]
        if not scans:
            raise SystemExit("no scans in file")
        s = scans[a.index]
        print("\n".join(text_lines(s, summary(s))))
        if a.png:
            save_png(s, a.png)
            print(f"plot -> {a.png}")
        else:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(7, 8))
            draw(ax, s, summary(s))
            plt.show()
    elif a.port:
        live(a.port, a.baud, a.record, a.png)
    else:
        ap.error("give --port or --file")


if __name__ == "__main__":
    main()
