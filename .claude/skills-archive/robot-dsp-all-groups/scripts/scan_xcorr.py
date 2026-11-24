"""DSP-L: the angle turned between two scans, by normalized circular cross-correlation.

Convention (state it in the report): a = scan before, b = scan after, reading i at i degrees CCW
from the robot front. A CCW turn by t moves every wall to a lower index: b[j] ~ a[(j + t) % 360].

    r(t) = sum_j (a[(j+t)%360] - mean_a)(b[j] - mean_b) / sqrt(sum (a - mean_a)^2 * sum (b - mean_b)^2)

turn = argmax r(t), reported in [-180, 180) degrees CCW; corr = r(turn).

Zero readings (no return): --zeros fill (default) replaces each scan's invalid readings with that
scan's mean of valid readings, so after mean removal they contribute nothing; --zeros mask
computes the coefficient over the valid pairs of each shift; --zeros keep uses them as 0 mm.

    python scan_xcorr.py before.json after.json [--around -88 --window 30] [--plot xcorr.png]
    python scan_xcorr.py scans.jsonl --consecutive         # every consecutive pair of a recording
    python scan_xcorr.py --selftest

Inputs: JSON list of 360, a robot/lidar/scan payload (uses "d"), a CSV row/column of 360 numbers,
or a JSONL file of payloads (pick one with path.jsonl:INDEX).
"""

import argparse
import csv
import json
import math
import sys

import numpy as np

N = 360
RANGE_MIN, RANGE_MAX = 150, 6000


def load(spec):
    path, idx = spec, ""
    head, sep, tail = spec.rpartition(":")
    if sep and tail.isdigit() and head.endswith(".jsonl"):   # scans.jsonl:3 (Windows drive colons are fine)
        path, idx = head, tail
    if path.endswith(".jsonl"):
        scans = [json.loads(l) for l in open(path) if l.strip()]
        return scans if not idx else scans[int(idx)]
    if path.endswith(".csv"):
        vals = [float(v) for row in csv.reader(open(path)) for v in row if v.strip()]
        return {"d": vals}
    obj = json.load(open(path))
    return obj if isinstance(obj, dict) else {"d": obj}


def valid(d):
    d = np.asarray(d, float)
    return (d >= RANGE_MIN) & (d <= RANGE_MAX)


def xcorr(a, b, zeros="fill", min_pairs=60):
    """r[t] for t = 0..359 (turn CCW)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    va, vb = valid(a), valid(b)
    if zeros == "mask":
        r = np.full(N, np.nan)
        for t in range(N):
            ar, m_a = np.roll(a, -t), np.roll(va, -t)
            m = m_a & vb
            if m.sum() < min_pairs:
                continue
            x, y = ar[m] - ar[m].mean(), b[m] - b[m].mean()
            den = math.sqrt(float(x @ x) * float(y @ y))
            r[t] = float(x @ y) / den if den else np.nan
        return r
    if zeros == "fill":
        a = np.where(va, a, a[va].mean() if va.any() else 0.0)
        b = np.where(vb, b, b[vb].mean() if vb.any() else 0.0)
    a, b = a - a.mean(), b - b.mean()
    den = math.sqrt(float(a @ a) * float(b @ b))
    return np.array([float(np.roll(a, -t) @ b) / den if den else np.nan for t in range(N)])


def signed(t):
    return int((t + 180) % 360 - 180)


def best_turn(r, around=None, window=30):
    if around is None:
        cand = np.arange(N)
    else:
        cand = np.array([(int(round(around)) + k) % N for k in range(-window, window + 1)])
    cand = cand[~np.isnan(r[cand])]
    t = int(cand[np.argmax(r[cand])])
    return signed(t), float(r[t])


def peaks(r, n=4):
    rr = np.nan_to_num(r, nan=-2.0)
    idx = [t for t in range(N) if rr[t] >= rr[(t - 1) % N] and rr[t] >= rr[(t + 1) % N] and rr[t] > -1.5]
    idx.sort(key=lambda t: -rr[t])
    return [(signed(t), float(r[t])) for t in idx[:n]]


def wrap(x):
    return (x + 180.0) % 360.0 - 180.0


def analyse(a, b, args, label=""):
    r = xcorr(a, b, args.zeros)
    t_all, c_all = best_turn(r)
    line = f"{label}global peak: turn {t_all:+d} deg, corr {c_all:.4f}"
    if args.around is not None:
        t, c = best_turn(r, args.around, args.window)
        line += f" | within {args.around:+.1f} +/- {args.window}: turn {t:+d} deg, corr {c:.4f}"
    print(line)
    print("   other peaks: " + ", ".join(f"{t:+d} deg ({c:.3f})" for t, c in peaks(r)[1:]))
    return r


def plot(r, args, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ts = np.array([signed(t) for t in range(N)])
    order = np.argsort(ts)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(ts[order], r[order])
    for k, (t, c) in enumerate(peaks(r)):
        ax.plot(t, c, "o" if k == 0 else "x", c="r" if k == 0 else "k")
        ax.annotate(f"{t:+d} deg\n{c:.3f}", (t, c), textcoords="offset points", xytext=(5, 5), fontsize=8)
    if args.around is not None:
        ax.axvspan(args.around - args.window, args.around + args.window, alpha=0.15, label="search window")
        ax.legend()
    ax.set_xlabel("turn t, degrees CCW")
    ax.set_ylabel("normalized correlation r(t)")
    ax.set_xlim(-180, 180)
    ax.grid(True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    print(f"plot -> {path}")


def rect_scan(px, py, h, w=4000, l=3000):
    out = []
    for i in range(N):
        phi = math.radians(h + i)
        c, s = math.cos(phi), math.sin(phi)
        tx = (w - px) / c if c > 1e-9 else (-px / c if c < -1e-9 else math.inf)
        ty = (l - py) / s if s > 1e-9 else (-py / s if s < -1e-9 else math.inf)
        d = round(min(tx, ty))
        out.append(d if RANGE_MIN <= d <= RANGE_MAX else 0)
    return out


def selftest():
    a = np.array(rect_scan(1300, 1100, 10), float)
    for theta in (37, -50, 90, -12):
        b = np.roll(a, -theta)                              # b[j] = a[j + theta]
        for z in ("fill", "mask", "keep"):
            t, c = best_turn(xcorr(a, b, z))
            assert t == theta and c > 0.999, (theta, z, t, c)
    # physical check: the same room seen after turning in place by +40 deg
    b = np.array(rect_scan(1300, 1100, 50), float)
    assert best_turn(xcorr(a, b))[0] == 40
    # dropouts and noise
    rng = np.random.default_rng(0)
    b2 = b + rng.normal(0, 15, N)
    b2[rng.choice(N, 40, replace=False)] = 0
    assert abs(best_turn(xcorr(a, b2, "fill"), around=35, window=30)[0] - 40) <= 1
    assert abs(best_turn(xcorr(a, b2, "mask"), around=35, window=30)[0] - 40) <= 1
    print("scan_xcorr selftest: OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("before")
    ap.add_argument("after", nargs="?")
    ap.add_argument("--zeros", choices=["fill", "mask", "keep"], default="fill")
    ap.add_argument("--around", type=float, help="ODOM's turn between the scans, degrees CCW")
    ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--consecutive", action="store_true", help="JSONL: every consecutive pair")
    ap.add_argument("--plot")
    a = ap.parse_args()

    if a.consecutive:
        scans = load(a.before)
        print("pair  seq   odom_turn  xcorr_turn  corr    | payload turn/corr (F446)")
        for s0, s1 in zip(scans, scans[1:]):
            odom = wrap(s1["h"] - s0["h"])
            r = xcorr(s0["d"], s1["d"], a.zeros)
            t, c = best_turn(r, odom, a.window)
            pay = f"{s1.get('turn', '-')}/{s1.get('corr', '-')}"
            flag = "" if "turn" not in s1 or (s1["turn"] == t and abs(s1["corr"] - c) <= 0.001) else "  <- differs"
            print(f"      {s0.get('seq')}->{s1.get('seq')}  {odom:+8.2f}  {t:+8d}  {c:8.4f}  | {pay}{flag}")
        return

    s0, s1 = load(a.before), load(a.after)
    if a.around is None and "h" in s0 and "h" in s1:
        a.around = wrap(s1["h"] - s0["h"])
        print(f"ODOM turn from the payloads' headings: {a.around:+.2f} deg")
    r = analyse(s0["d"], s1["d"], a)
    if a.plot:
        plot(r, a, a.plot)


if __name__ == "__main__":
    main()
