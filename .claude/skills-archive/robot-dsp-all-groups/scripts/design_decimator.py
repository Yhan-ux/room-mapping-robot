"""Design a low-pass decimation filter, report what it achieves, and export it for the board.

    python design_decimator.py --fs 1000 --decim 10 --kind fir --passband 10 --stopband 50 --atten 40
    python design_decimator.py --fs 1000 --decim 10 --kind iir --ftype cheby2 --passband 10 --stopband 50 --atten 40
    python design_decimator.py --fs 100 --decim 10 --kind iir --order 2 --cutoff 1 --ftype butter   # power: 100 Hz -> 10 Hz
    python design_decimator.py --selftest

Writes coef.json (read by compare_board.py) and prints C arrays in float32 for
references/board_filters.md. Options --plot resp.png draws the magnitude and group delay.

FIR: Kaiser-window design (scipy.signal.kaiserord + firwin), odd length, delay (N-1)/2.
IIR: scipy.signal.iirdesign (from passband/stopband/atten/ripple) or iirfilter (--order, --cutoff),
     always as second-order sections (run them as DF2T biquads in float on the board).
"""

import argparse
import json
import sys

import numpy as np
from scipy import signal


def design(a):
    nyq = a.fs / 2
    if a.kind == "fir":
        if a.numtaps:
            n = a.numtaps
            beta = signal.kaiser_beta(a.atten)
        else:
            n, beta = signal.kaiserord(a.atten, (a.stopband - a.passband) / nyq)
        n += (n % 2 == 0)                                  # odd length: type I, integer delay
        cutoff = a.cutoff or (a.passband + a.stopband) / 2
        b = signal.firwin(n, cutoff, window=("kaiser", beta), fs=a.fs)
        return {"kind": "fir", "b": b.tolist(), "a": [1.0]}
    if a.order:
        sos = signal.iirfilter(a.order, a.cutoff or a.passband, btype="low", ftype=a.ftype,
                               rp=a.ripple, rs=a.atten, fs=a.fs, output="sos")
    else:
        sos = signal.iirdesign(a.passband, a.stopband, a.ripple, a.atten, ftype=a.ftype,
                               fs=a.fs, output="sos")
    return {"kind": "iir", "sos": sos.tolist()}


def response(coef, fs, n=8192):
    if coef["kind"] == "fir":
        w, h = signal.freqz(coef["b"], coef["a"], worN=n, fs=fs)
        b, a = np.array(coef["b"]), np.array(coef["a"])
    else:
        sos = np.array(coef["sos"])
        w, h = signal.sosfreqz(sos, worN=n, fs=fs)
        b, a = signal.sos2tf(sos)
    _, gd = signal.group_delay((b, a), w=w, fs=fs)
    return w, h, gd


def report(coef, a):
    w, h, gd = response(coef, a.fs)
    mag = 20 * np.log10(np.maximum(np.abs(h), 1e-12))
    pb = w <= a.passband
    sb = w >= a.stopband
    out_rate = a.fs / a.decim
    lines = [
        f"kind {coef['kind']}" + (f", {len(coef['b'])} taps" if coef["kind"] == "fir"
                                   else f", {len(coef['sos'])} sections ({2 * len(coef['sos'])}th order)"),
        f"fs {a.fs:g} Hz -> decimate by {a.decim} -> {out_rate:g} Hz (new Nyquist {out_rate / 2:g} Hz)",
        f"DC gain {mag[0]:+.3f} dB; passband 0-{a.passband:g} Hz: min {mag[pb].min():+.3f} dB, "
        f"max {mag[pb].max():+.3f} dB",
        f"stopband >= {a.stopband:g} Hz: worst {(-mag[sb].max()):.1f} dB attenuation "
        f"(at {w[sb][np.argmax(mag[sb])]:.1f} Hz); spec asked {a.atten:g} dB",
        f"group delay at DC {gd[0]:.2f} samples = {1000 * gd[0] / a.fs:.2f} ms; "
        f"at {a.passband:g} Hz {np.interp(a.passband, w, gd):.2f} samples",
    ]
    if a.stopband > out_rate / 2 + 1e-9:
        lines.append(f"WARNING: stopband edge {a.stopband:g} Hz is above the new Nyquist {out_rate / 2:g} Hz: "
                     "components between them alias after decimation")
    return lines, (w, mag, gd)


def c_arrays(coef, name):
    def f32(v):                                   # a valid C float literal, exact for float32
        s = f"{np.float32(v):.9g}"
        return (s if any(ch in s for ch in ".eEn") else s + ".0") + "f"
    if coef["kind"] == "fir":
        b = coef["b"]
        body = ",\n    ".join(", ".join(f32(v) for v in b[i:i + 6]) for i in range(0, len(b), 6))
        return f"#define {name.upper()}_NTAPS {len(b)}\nstatic const float {name}_b[{len(b)}] = {{\n    {body}\n}};"
    sos = coef["sos"]
    rows = ",\n    ".join("{" + ", ".join(f32(v) for v in r) + "}" for r in sos)
    return (f"#define {name.upper()}_NSEC {len(sos)}\n/* each row: b0 b1 b2 a0 a1 a2 (a0 = 1) */\n"
            f"static const float {name}_sos[{len(sos)}][6] = {{\n    {rows}\n}};")


def float32_check(coef, n=20000, seed=0):
    """Max |float32 board-style result - float64 lfilter| on a noisy step, relative to the input
    scale: what to expect in the DSP-4 comparison."""
    rng = np.random.default_rng(seed)
    x = (200.0 + 50.0 * rng.standard_normal(n)).astype(np.float32)
    if coef["kind"] == "fir":
        b = np.float32(coef["b"])
        ref = signal.lfilter(b.astype(np.float64), [1.0], x.astype(np.float64))
        zbuf = np.zeros(len(b), np.float32)
        y = np.empty(n, np.float32)
        for i, xi in enumerate(x):
            zbuf = np.roll(zbuf, 1)
            zbuf[0] = xi
            acc = np.float32(0)
            for bk, zk in zip(b, zbuf):
                acc = np.float32(acc + np.float32(bk * zk))
            y[i] = acc
    else:
        sos = np.float32(coef["sos"])
        ref = signal.sosfilt(sos.astype(np.float64), x.astype(np.float64))
        s = np.zeros((len(sos), 2), np.float32)
        y = np.empty(n, np.float32)
        for i, xi in enumerate(x):
            v = xi
            for k, c in enumerate(sos):
                out = np.float32(c[0] * v + s[k, 0])
                s[k, 0] = np.float32(c[1] * v - c[4] * out + s[k, 1])
                s[k, 1] = np.float32(c[2] * v - c[5] * out)
                v = out
            y[i] = v
    return float(np.max(np.abs(y - ref)))


def selftest():
    class A:
        fs, decim, kind, passband, stopband, atten, ripple = 1000.0, 10, "fir", 10.0, 50.0, 40.0, 0.5
        numtaps = order = cutoff = None
        ftype = "cheby2"
    a = A()
    fir = design(a)
    lines, (w, mag, gd) = report(fir, a)
    assert -mag[w >= 50].max() >= 39.0, lines
    assert abs(gd[0] - (len(fir["b"]) - 1) / 2) < 1e-6
    a.kind = "iir"
    iir = design(a)
    _, (w, mag, _) = report(iir, a)
    assert -mag[w >= 50].max() >= 39.0
    assert float32_check(iir, n=3000) < 0.01 and float32_check(fir, n=1000) < 0.01
    assert "static const float" in c_arrays(fir, "t") and "_sos" in c_arrays(iir, "t")
    print("design_decimator selftest: OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fs", type=float, required=True, help="input sample rate, Hz")
    ap.add_argument("--decim", type=int, required=True, help="decimation factor (fs / output rate)")
    ap.add_argument("--kind", choices=["fir", "iir"], required=True)
    ap.add_argument("--passband", type=float, required=True, help="edge of the band kept, Hz")
    ap.add_argument("--stopband", type=float, help="edge of the band removed, Hz (default: new Nyquist)")
    ap.add_argument("--atten", type=float, default=40.0, help="stopband attenuation, dB")
    ap.add_argument("--ripple", type=float, default=0.5, help="IIR passband ripple, dB")
    ap.add_argument("--numtaps", type=int, help="FIR: force a length instead of kaiserord's")
    ap.add_argument("--order", type=int, help="IIR: force an order (uses --cutoff or --passband)")
    ap.add_argument("--cutoff", type=float, help="cutoff for firwin / iirfilter")
    ap.add_argument("--ftype", default="butter", choices=["butter", "cheby1", "cheby2", "ellip"])
    ap.add_argument("--name", default="lpf", help="C identifier prefix")
    ap.add_argument("--out", default="coef.json")
    ap.add_argument("--plot")
    a = ap.parse_args()
    a.stopband = a.stopband or a.fs / a.decim / 2

    coef = design(a)
    coef.update(fs=a.fs, decim=a.decim, spec=dict(passband=a.passband, stopband=a.stopband,
                                                   atten=a.atten, ripple=a.ripple))
    lines, (w, mag, gd) = report(coef, a)
    print("\n".join(lines))
    print(f"float32 board arithmetic vs float64 lfilter on a 200 +/- 50 input: max diff "
          f"{float32_check(coef, n=5000):.2e} (same units as the input)")
    with open(a.out, "w") as fh:
        json.dump(coef, fh, indent=1)
    print(f"coefficients -> {a.out}\n")
    print(c_arrays(coef, a.name))
    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(8, 6))
        ax1.plot(w, mag)
        ax1.axvline(a.passband, ls="--", c="g", label="passband edge")
        ax1.axvline(a.stopband, ls="--", c="r", label="stopband edge")
        ax1.axhline(-a.atten, ls=":", c="r", label=f"-{a.atten:g} dB")
        ax1.set_ylim(max(mag.min(), -120), 5)
        ax1.set_ylabel("magnitude, dB")
        ax1.legend()
        ax1.grid(True)
        ax2.plot(w, 1000 * gd / a.fs)
        ax2.set_ylabel("group delay, ms")
        ax2.set_xlabel("frequency, Hz")
        ax2.grid(True)
        fig.suptitle(f"{coef['kind'].upper()} decimator, fs {a.fs:g} Hz / {a.decim}")
        fig.tight_layout()
        fig.savefig(a.plot, dpi=130)
        print(f"\nplot -> {a.plot}")


if __name__ == "__main__":
    main()
