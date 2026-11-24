"""CAO helpers: measurement statistics, time budgets, Amdahl's Law.

    python cao_stats.py stats log.txt [--clock-mhz 240] [--unit cycles|us]
        Reads lines "CAO,<case>,<value>" (anything else in the log is ignored) or a CSV with
        columns case,value. Prints n, mean, sd, min, max per case (+ microseconds if cycles).

    python cao_stats.py budget budget.csv
        CSV columns: name,core,rate_hz,time_us[,max_us]. Prints share = rate x time per item,
        totals per core, and the Liu-Layland bound n(2^(1/n)-1) for comparison.

    python cao_stats.py amdahl --p 0.4 --s 2
    python cao_stats.py amdahl --parts handler=1.2 wake=6.5 send=14.0 --improve send --s 2

    python cao_stats.py --selftest
"""

import argparse
import csv
import math
import re
import statistics
import sys
from collections import OrderedDict

LINE = re.compile(r"CAO,([^,\s]+),\s*(-?[0-9.]+)")


def read_samples(path):
    cases = OrderedDict()
    text = open(path, encoding="utf-8", errors="replace").read()
    hits = LINE.findall(text)
    if not hits:                                            # plain CSV case,value
        for row in csv.DictReader(text.splitlines()):
            hits.append((row["case"], row["value"]))
    for case, v in hits:
        cases.setdefault(case, []).append(float(v))
    return cases


def stats_table(cases, clock_mhz=None, unit="cycles"):
    rows = []
    for case, v in cases.items():
        sd = statistics.stdev(v) if len(v) > 1 else 0.0
        r = dict(case=case, n=len(v), mean=statistics.mean(v), sd=sd, min=min(v), max=max(v))
        if unit == "cycles" and clock_mhz:
            r.update(mean_us=r["mean"] / clock_mhz, max_us=r["max"] / clock_mhz)
        rows.append(r)
    return rows


def amdahl(p, s):
    return 1.0 / ((1.0 - p) + p / s)


def budget(rows):
    per_core = OrderedDict()
    out = []
    for r in rows:
        rate, t = float(r["rate_hz"]), float(r["time_us"])
        tmax = float(r.get("max_us") or t)
        share, share_max = rate * t * 1e-6, rate * tmax * 1e-6
        out.append((r["name"], r["core"], rate, t, tmax, share, share_max))
        c = per_core.setdefault(r["core"], [0.0, 0.0, 0])
        c[0] += share
        c[1] += share_max
        c[2] += 1
    return out, per_core


def selftest():
    import os
    import tempfile
    fd, p = tempfile.mkstemp(suffix=".txt")
    with os.fdopen(fd, "w") as fh:
        fh.write("boot noise\nCAO,float,100\nCAO,float,110\nCAO,double,900\nI (12) x\nCAO,double,1100\n")
    rows = stats_table(read_samples(p), 100)
    os.remove(p)
    assert rows[0]["case"] == "float" and rows[0]["mean"] == 105 and rows[1]["max_us"] == 11.0
    assert abs(amdahl(0.2, 2) - 1 / 0.9) < 1e-12
    items, cores = budget([dict(name="pid", core="1", rate_hz="100", time_us="50"),
                           dict(name="isr", core="1", rate_hz="1000", time_us="2", max_us="5")])
    assert abs(cores["1"][0] - 0.007) < 1e-12 and abs(cores["1"][1] - 0.010) < 1e-12
    print("cao_stats selftest: OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stats")
    s.add_argument("log")
    s.add_argument("--clock-mhz", type=float)
    s.add_argument("--unit", choices=["cycles", "us"], default="cycles")
    b = sub.add_parser("budget")
    b.add_argument("csv")
    m = sub.add_parser("amdahl")
    m.add_argument("--p", type=float, help="fraction of time in the improved part (0..1)")
    m.add_argument("--s", type=float, required=True, help="speedup of that part")
    m.add_argument("--parts", nargs="+", help="name=time ... (any unit)")
    m.add_argument("--improve", help="which part of --parts is sped up")
    a = ap.parse_args()

    if a.cmd == "stats":
        rows = stats_table(read_samples(a.log), a.clock_mhz, a.unit)
        u = a.unit
        hdr = f"{'case':<20}{'n':>4}{'mean':>12}{'sd':>10}{'min':>12}{'max':>12}"
        if rows and "mean_us" in rows[0]:
            hdr += f"{'mean us':>10}{'max us':>10}"
        print(f"values in {u}" + (f", clock {a.clock_mhz:g} MHz" if a.clock_mhz else ""))
        print(hdr)
        for r in rows:
            line = f"{r['case']:<20}{r['n']:>4}{r['mean']:>12.1f}{r['sd']:>10.1f}{r['min']:>12.0f}{r['max']:>12.0f}"
            if "mean_us" in r:
                line += f"{r['mean_us']:>10.2f}{r['max_us']:>10.2f}"
            print(line)
            if r["n"] < 10:
                print(f"   ^ only {r['n']} samples: CAO-2 asks for at least 10")
        if len(rows) >= 2:
            base = rows[0]
            for r in rows[1:]:
                print(f"{r['case']} / {base['case']} = {r['mean'] / base['mean']:.2f}x (means)")
    elif a.cmd == "budget":
        with open(a.csv, newline="") as fh:
            items, cores = budget(list(csv.DictReader(fh)))
        print(f"{'name':<18}{'core':>5}{'rate Hz':>10}{'time us':>10}{'max us':>10}{'share %':>9}{'max %':>8}")
        for n, c, rate, t, tmax, sh, shm in items:
            print(f"{n:<18}{c:>5}{rate:>10g}{t:>10.2f}{tmax:>10.2f}{100 * sh:>9.2f}{100 * shm:>8.2f}")
        for c, (sh, shm, k) in cores.items():
            bound = k * (2 ** (1 / k) - 1)
            print(f"core {c}: total {100 * sh:.2f} % (worst case {100 * shm:.2f} %) over {k} items; "
                  f"Liu-Layland bound for {k}: {100 * bound:.1f} %"
                  + ("  <- OVER 100 %" if shm > 1 else ""))
    else:
        if a.parts:
            parts = OrderedDict((k, float(v)) for k, v in (x.split("=") for x in a.parts))
            total = sum(parts.values())
            if a.improve not in parts:
                raise SystemExit(f"--improve must be one of {list(parts)}")
            p = parts[a.improve] / total
            for k, v in parts.items():
                print(f"  {k:<12}{v:>10g}  {100 * v / total:5.1f} %")
            print(f"total {total:g}; '{a.improve}' is p = {p:.3f}")
        elif a.p is not None:
            p = a.p
        else:
            raise SystemExit("give --p or --parts/--improve")
        S = amdahl(p, a.s)
        print(f"Amdahl: S = 1 / ((1 - {p:.3f}) + {p:.3f}/{a.s:g}) = {S:.3f}  "
              f"(time {100 / S:.1f} % of before; limit as s -> inf: {1 / (1 - p) if p < 1 else math.inf:.3f})")


if __name__ == "__main__":
    main()
