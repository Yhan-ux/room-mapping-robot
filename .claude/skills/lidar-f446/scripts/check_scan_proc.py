"""Check assets/scan_proc.h (the F446's scan maths) against the Python references, on the laptop.

Compiles a small host program with gcc, feeds it test scans, and compares:
  front distance   == robot-contract/scripts/scan_geometry.py front_distance  (exact)
  ROOM             == scan_geometry.room                                       (within 1 mm, rounding ties)
  turn, corr       == robot-dsp/scripts/scan_xcorr.py, fill mode               (turn equal, corr within 0.001)

    python check_scan_proc.py                     # synthetic rooms, rotations, noise, dropouts
    python check_scan_proc.py --scans scans.jsonl # also every consecutive pair of a recording
    python check_scan_proc.py --header my_scan_proc.h   # check your own modified copy

The tolerances are DSP-L-3's ("turn equals NumPy's and corr agrees within 0.001"), so a pass here
means the same C code on the F446 should pass too. The F446 also computes in float, but compile it
with the same flags you measure with.
"""

import argparse
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.dont_write_bytecode = True     # keep the skill folders clean
sys.path.insert(0, str(SKILLS / "robot-contract" / "scripts"))
sys.path.insert(0, str(SKILLS / "robot-dsp" / "scripts"))
import scan_geometry as geo          # noqa: E402
import scan_xcorr as xc              # noqa: E402

HOST_C = r"""
#include <stdio.h>
#include "scan_proc.h"
static uint16_t a[SCAN_N], b[SCAN_N]; static float ca[SCAN_N], cb[SCAN_N];
static int rd(uint16_t *d) { for (int i = 0; i < SCAN_N; i++) { unsigned v; if (scanf("%u", &v) != 1) return 0; d[i] = (uint16_t)v; } return 1; }
int main(void) {
    char op;
    while (scanf(" %c", &op) == 1) {
        if (op == 'F') { rd(a); printf("%u\n", scan_front_distance(a)); }
        else if (op == 'R') { float h; uint16_t L, W; scanf("%f", &h); rd(a); scan_room(a, h, &L, &W, 0); printf("%u %u\n", L, W); }
        else if (op == 'T') { int around, win; int16_t t; float c; scanf("%d %d", &around, &win); rd(a); rd(b);
            if (scan_turn(a, b, around, win, ca, cb, &t, &c)) printf("%d %.7f\n", t, (double)c); else printf("X 0\n"); }
        fflush(stdout);
    }
    return 0;
}
"""


def build(header, tmp):
    tmp = Path(tmp)
    (tmp / "scan_proc.h").write_bytes(Path(header).read_bytes())
    (tmp / "host.c").write_text(HOST_C)
    exe = tmp / ("host.exe" if os.name == "nt" else "host")
    cmd = ["gcc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Wdouble-promotion", "-Werror",
           str(tmp / "host.c"), "-o", str(exe), "-lm"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("gcc failed:\n" + r.stderr)
    return exe


def run(exe, lines):
    out = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True)
    return out.stdout.split("\n")


def cases(extra_scans):
    rng = random.Random(4)
    scans, pairs = [], []
    for _ in range(25):
        w, l = rng.randint(1500, 7000), rng.randint(1500, 7000)
        px, py, h = rng.uniform(300, w - 300), rng.uniform(300, l - 300), rng.uniform(-180, 180)
        d = geo.rect_room_scan(px, py, h, w, l)
        for _ in range(rng.randint(0, 30)):                      # dropouts
            d[rng.randrange(360)] = 0
        d = [max(0, v + rng.randint(-8, 8)) if v else 0 for v in d]  # noise
        scans.append((d, h))
        turn = rng.choice([-1, 1]) * rng.randint(10, 90)
        d2 = geo.rect_room_scan(px, py, h + turn, w, l)          # turned in place
        d2 = [max(0, v + rng.randint(-8, 8)) if v else 0 for v in d2]
        pairs.append((d, d2, turn + rng.randint(-8, 8)))         # ODOM's turn, a little off
    pairs.append((scans[0][0], scans[0][0], 0))                  # no turn
    for s0, s1 in zip(extra_scans, extra_scans[1:]):
        pairs.append((s0["d"], s1["d"], xc.wrap(s1["h"] - s0["h"])))
        scans.append((s1["d"], s1["h"]))
    return scans, pairs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--header", default=str(HERE.parent / "assets" / "scan_proc.h"))
    ap.add_argument("--scans", help="JSONL of scans with d and h (e.g. recorded by scan_viewer.py)")
    ap.add_argument("--window", type=int, default=30)
    a = ap.parse_args()

    extra = [json.loads(x) for x in open(a.scans) if x.strip()] if a.scans else []
    scans, pairs = cases(extra)
    with tempfile.TemporaryDirectory(prefix="scanproc_") as tmp:
        exe = build(a.header, tmp)
        report(a, scans, pairs, exe)


def report(a, scans, pairs, exe):
    lines = []
    for d, h in scans:
        lines.append("F " + " ".join(map(str, d)))
        lines.append(f"R {h:.6f} " + " ".join(map(str, d)))
    for p0, p1, around in pairs:
        lines.append(f"T {int(round(around))} {a.window} " + " ".join(map(str, p0)) + " " + " ".join(map(str, p1)))
    out = iter(run(exe, lines))

    fails = 0
    worst_corr = 0.0
    for d, h in scans:
        f_c = int(next(out))
        L_c, W_c = map(int, next(out).split())
        f_p = geo.front_distance(d)
        L_p, W_p, _ = geo.room(d, h)
        if f_c != f_p or abs(L_c - L_p) > 1 or abs(W_c - W_p) > 1:
            fails += 1
            print(f"FAIL geometry h={h:.1f}: C front {f_c} L {L_c} W {W_c} | Python {f_p} {L_p} {W_p}")
    for p0, p1, around in pairs:
        t_c, c_c = next(out).split()
        t_p, c_p = xc.best_turn(xc.xcorr(p0, p1, "fill"), around, a.window)
        if t_c == "X" or int(t_c) != t_p or abs(float(c_c) - c_p) > 0.001:
            fails += 1
            print(f"FAIL turn around {around:+.0f}: C {t_c} {c_c} | Python {t_p} {c_p:.7f}")
        else:
            worst_corr = max(worst_corr, abs(float(c_c) - c_p))
    print(f"{len(scans)} scans (front distance, ROOM), {len(pairs)} scan pairs (turn, corr)")
    print(f"largest corr difference C(float) vs NumPy(double): {worst_corr:.2e} (tolerance 1e-3)")
    print("RESULT:", "PASS" if fails == 0 else f"FAIL ({fails})")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
