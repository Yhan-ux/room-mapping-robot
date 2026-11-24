"""Averaged spectrum (Welch) of a recorded column, with known lines marked where they fold.

    python spectrum.py raw.csv --col x --fs 1000 [--mark 20000 --mark 183.3 --harmonics 3] [--plot spec.png]
    python spectrum.py --alias 20000 --fs 1000          # just print where a frequency folds

A component at f sampled at fs appears at |f - round(f / fs) * fs|, between 0 and fs/2.
Use it for OPT-6 (motor shaft, encoder pulse and count-rate lines) and OPT-8 (motor PWM ripple on
the ADC). --nperseg sets the segment length: longer segments give finer resolution, more segments
give a smoother average.
"""

import argparse
import csv
import sys

import numpy as np
from scipy import signal


def alias(f, fs):
    return abs(f - round(f / fs) * fs)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--col", default="x")
    ap.add_argument("--fs", type=float, required=True)
    ap.add_argument("--nperseg", type=int, default=1024)
    ap.add_argument("--mark", type=float, action="append", default=[], help="a line's true frequency, Hz")
    ap.add_argument("--harmonics", type=int, default=1, help="also mark 2f..Nf")
    ap.add_argument("--alias", type=float, help="print where this frequency folds and exit")
    ap.add_argument("--plot")
    a = ap.parse_args()

    if a.alias is not None:
        print(f"{a.alias:g} Hz sampled at {a.fs:g} Hz appears at {alias(a.alias, a.fs):g} Hz")
        return
    if not a.csv:
        ap.error("give a CSV file, or --alias")
    with open(a.csv, newline="") as fh:
        x = np.array([float(r[a.col]) for r in csv.DictReader(fh) if (r.get(a.col) or "").strip()])
    print(f"{x.size} samples = {x.size / a.fs:.2f} s at {a.fs:g} Hz; mean {x.mean():.4g}, sd {x.std():.4g}")
    f, p = signal.welch(x - x.mean(), fs=a.fs, nperseg=min(a.nperseg, x.size), detrend="constant")
    pdb = 10 * np.log10(np.maximum(p, 1e-30))
    top = np.argsort(p)[::-1][:5]
    print("strongest bins: " + ", ".join(f"{f[i]:.2f} Hz ({pdb[i]:.1f} dB)" for i in sorted(top)))
    marks = [(m * k, alias(m * k, a.fs)) for m in a.mark for k in range(1, a.harmonics + 1)]
    for true_f, fa in marks:
        print(f"line {true_f:g} Hz -> appears at {fa:.2f} Hz"
              + ("   (folds to DC: an offset no filter can remove)" if fa < a.fs / x.size * 2 else ""))
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.plot(f, pdb, lw=0.8)
        for true_f, fa in marks:
            ax.axvline(fa, ls="--", c="r", alpha=0.6)
            ax.annotate(f"{true_f:g} Hz", (fa, pdb.max()), rotation=90, fontsize=7, va="top")
        ax.set_xlabel("frequency, Hz")
        ax.set_ylabel("PSD, dB (units^2/Hz)")
        ax.set_title(f"Welch average, {x.size // (a.nperseg // 2) - 1} segments of {a.nperseg}")
        ax.grid(True)
        fig.tight_layout()
        fig.savefig(a.plot, dpi=130)
        print(f"plot -> {a.plot}")


if __name__ == "__main__":
    main()
