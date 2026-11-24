"""DSP-4: compare the board's filter output with the same processing in SciPy.

The board logs, in ONE run, the exact float it fed the filter (x) and the filter's output (y).
Log one CSV row per input sample. y may be empty on rows where the decimator produced no output:

    seq,x,y
    0,201.3,
    ...
    9,198.7,200.12      <- an output row

    python compare_board.py board_log.csv --coef coef.json --tol 0.01 [--skip 200] [--plot cmp.png]
    python compare_board.py log.csv --b 0.1 --a 1 -0.9 --tol 0.001      # coefficients inline
    python compare_board.py --selftest

The reference is scipy.signal.lfilter(b, a, x) (FIR, or IIR as a transfer function) and, for IIR,
also sosfilt(sos, x), using the float32-rounded coefficients the board holds. Both start from
zero state at the first logged row, so log from the moment the board's filter state is zero, or
use --skip to drop the start-up transient. The decimation phase is taken from which rows carry y.
"""

import argparse
import csv
import json
import math
import sys

import numpy as np
from scipy import signal


def load_csv(path, xcol, ycol):
    xs, ys = [], []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            xs.append(float(row[xcol]))
            v = (row.get(ycol) or "").strip()
            ys.append(float(v) if v else math.nan)
    return np.array(xs), np.array(ys)


def references(coef, x):
    f32 = lambda v: np.float32(v).astype(np.float64)
    refs = {}
    if coef.get("kind") == "iir" and "sos" in coef:
        sos = f32(coef["sos"])
        refs["sosfilt"] = signal.sosfilt(sos, x)
        b, a = signal.sos2tf(sos)
        refs["lfilter"] = signal.lfilter(b, a, x)
    else:
        refs["lfilter"] = signal.lfilter(f32(coef["b"]), f32(coef.get("a", [1.0])), x)
    return refs


def compare(x, y, coef, tol, skip):
    rows = np.flatnonzero(~np.isnan(y))
    rows = rows[rows >= skip]
    if rows.size == 0:
        raise SystemExit("no output rows (y) after --skip")
    results = {}
    for name, ref in references(coef, x).items():
        err = y[rows] - ref[rows]
        results[name] = dict(n=int(rows.size), max=float(np.max(np.abs(err))),
                             rms=float(np.sqrt(np.mean(err ** 2))),
                             worst_row=int(rows[np.argmax(np.abs(err))]), ref=ref)
    phases = np.unique(rows % coef.get("decim", 1)) if coef.get("decim") else []
    return results, rows, phases


def selftest():
    rng = np.random.default_rng(3)
    x = (200 + 30 * rng.standard_normal(3000)).astype(np.float32).astype(np.float64)
    sos = signal.butter(2, 15, fs=1000, output="sos")
    coef = {"kind": "iir", "sos": sos.tolist(), "decim": 10}
    s32 = np.float32(sos)
    st = np.zeros((len(s32), 2), np.float32)
    y = np.full(x.size, np.nan)
    for i, xi in enumerate(np.float32(x)):                 # board-style float32 DF2T, decimated
        v = xi
        for k, c in enumerate(s32):
            out = np.float32(c[0] * v + st[k, 0])
            st[k, 0] = np.float32(c[1] * v - c[4] * out + st[k, 1])
            st[k, 1] = np.float32(c[2] * v - c[5] * out)
            v = out
        if i % 10 == 9:
            y[i] = v
    res, rows, phases = compare(x, y, coef, 0.01, 0)
    # float32 rounding of a low-cutoff IIR is ~1e-3 here: inside DSP-D's 0.01 mm/s, but not by 100x
    assert res["sosfilt"]["max"] < 0.005 and list(phases) == [9], (res["sosfilt"]["max"], phases)
    y_bad = y.copy()
    y_bad[rows[50]] += 0.5
    res, _, _ = compare(x, y_bad, coef, 0.01, 0)
    assert res["sosfilt"]["max"] > 0.4
    print("compare_board selftest: OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv")
    ap.add_argument("--coef", help="coef.json from design_decimator.py")
    ap.add_argument("--b", type=float, nargs="+", help="numerator, instead of --coef")
    ap.add_argument("--a", type=float, nargs="+", default=[1.0], help="denominator, with --b")
    ap.add_argument("--x-col", default="x")
    ap.add_argument("--y-col", default="y")
    ap.add_argument("--tol", type=float, required=True, help="DSP-4 tolerance, units of y")
    ap.add_argument("--skip", type=int, default=0, help="ignore output rows before this row index")
    ap.add_argument("--plot")
    a = ap.parse_args()
    if a.coef:
        with open(a.coef) as fh:
            coef = json.load(fh)
    elif a.b:
        coef = {"kind": "tf", "b": a.b, "a": a.a}
    else:
        raise SystemExit("give --coef or --b/--a")

    x, y = load_csv(a.csv, a.x_col, a.y_col)
    res, rows, phases = compare(x, y, coef, a.tol, a.skip)
    print(f"{x.size} input rows, {rows.size} output rows compared (from row {rows[0]})")
    if len(phases):
        print(f"decimation phase(s) seen: {[int(p) for p in phases]} of {coef['decim']}"
              + ("" if len(phases) == 1 else "  <- outputs not evenly spaced: check the board"))
    for name, r in res.items():
        print(f"vs {name:8s}: max |err| {r['max']:.3g}, rms {r['rms']:.3g}, worst at row {r['worst_row']}"
              f"  -> {'PASS' if r['max'] <= a.tol else 'FAIL'} (tol {a.tol:g})")
    # For IIR, sosfilt is the same structure the board runs; lfilter is the same maths as one polynomial.
    verdict = min(r["max"] for r in res.values()) <= a.tol
    print("RESULT:", "PASS" if verdict else "FAIL")
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ref = next(iter(res.values()))["ref"]
        fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
        ax1.plot(x, lw=0.5, alpha=0.5, label="input x")
        ax1.plot(rows, ref[rows], ".", ms=3, label="Python reference")
        ax1.plot(rows, y[rows], "x", ms=3, label="board y")
        ax1.legend()
        ax1.grid(True)
        ax2.plot(rows, y[rows] - ref[rows], ".", ms=3)
        ax2.axhline(a.tol, ls="--", c="r")
        ax2.axhline(-a.tol, ls="--", c="r")
        ax2.set_ylabel("board - reference")
        ax2.set_xlabel("input sample")
        ax2.grid(True)
        fig.tight_layout()
        fig.savefig(a.plot, dpi=130)
        print(f"plot -> {a.plot}")
    sys.exit(0 if verdict else 1)


if __name__ == "__main__":
    main()
