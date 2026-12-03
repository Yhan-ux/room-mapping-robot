#!/usr/bin/env python3
"""
Record the F446's once-a-second stats lines and summarise them: the evidence for T3 (LID-2, LID-3).

    python group2-lidar/tools/stats_log.py --port COM5 --seconds 90 --out t3-run1.txt
        Start it, then press RESET on the Nucleo: the motor starts from standstill. The start-up line
        ("lidar_f446 up") is time 0. Every line is printed and saved with the laptop time.
    python group2-lidar/tools/stats_log.py --file t3-run1.txt
        Summarise a saved log again.
    python group2-lidar/tools/stats_log.py --selftest

Summary: time from reset to the first packets and to state 1 (ready), then over the lines after ready:
RPM mean, standard deviation, min, max and how many lie within 300 +/- 10; packets per second; checksum
failures (bad) as a share of all packets; UART errors. The stats line comes once a second, so times are
+/- 1 s and the RPM statistics have one sample per second.
"""
import argparse
import re
import statistics
import sys
import time

STATS = re.compile(r"pk (\d+)/s ok (\d+) bad (\d+) \| rev (\d+) \((\d+) pk\) \| rpm (\d+)\.(\d) duty (\d+)% "
                   r"state (\d+) \| front (\d+)(?: \| can tx (\d+) fail (\d+) rx (\d+) \| uart err (\d+))?")
TARGET, TOL = 300.0, 10.0
READY = 1


def parse(lines):
    """lines: (t, text). Returns the reset time (or None) and a list of dicts, one per stats line."""
    t0, rows = None, []
    for t, text in lines:
        if "lidar_f446 up" in text:
            t0, rows = t, []                      # a reset: start again from here
            continue
        m = STATS.search(text)
        if not m:
            continue
        g = [int(x) if x is not None else 0 for x in m.groups()]
        rows.append({"t": t, "pk": g[0], "ok": g[1], "bad": g[2], "rev": g[3], "rev_pk": g[4],
                     "rpm": g[5] + g[6] / 10.0, "duty": g[7], "state": g[8], "front": g[9], "uart": g[13]})
    return t0, rows


def summarise(t0, rows):
    if not rows:
        return "No stats lines found. Is the port right, and is the program running?"
    start = t0 if t0 is not None else rows[0]["t"]
    out = [f"{len(rows)} stats lines over {rows[-1]['t'] - start:.0f} s"
           + ("" if t0 is not None else " (no reset line seen: times are from the first stats line)")]
    first_pk = next((r for r in rows if r["pk"] > 0), None)
    ready = next((r for r in rows if r["state"] == READY), None)
    out.append(f"first packets : {first_pk['t'] - start:5.1f} s after reset" if first_pk else
               "first packets : none (motor not turning, T not on D2, or grounds not joined)")
    if not ready:
        out.append("state 1 ready : never reached")
        faults = sum(r["state"] == 4 for r in rows)
        if faults:
            out.append(f"state 4 fault : {faults} lines")
        return "\n".join(out)
    out.append(f"state 1 ready : {ready['t'] - start:5.1f} s after reset (LID-2: from standstill)")
    after = [r for r in rows if r["t"] > ready["t"]]
    if len(after) < 2:
        out.append("too few lines after ready: record for longer (60 s or more)")
        return "\n".join(out)
    rpm = [r["rpm"] for r in after]
    inside = sum(abs(x - TARGET) <= TOL for x in rpm)
    ok = after[-1]["ok"] - ready["ok"]
    bad = after[-1]["bad"] - ready["bad"]
    out += [f"after ready   : {len(after)} lines, {after[-1]['t'] - ready['t']:.0f} s",
            f"RPM           : mean {statistics.mean(rpm):.1f}, sd {statistics.stdev(rpm):.2f}, "
            f"min {min(rpm):.1f}, max {max(rpm):.1f}; {inside}/{len(rpm)} within {TARGET:.0f} +/- {TOL:.0f}",
            f"duty          : mean {statistics.mean(r['duty'] for r in after):.0f} %",
            f"packets       : {statistics.mean(r['pk'] for r in after):.0f}/s (expect ~450 at 300 RPM)",
            f"checksum fail : {bad} of {ok + bad} packets ({100.0 * bad / max(ok + bad, 1):.2f} %)",
            f"uart errors   : {after[-1]['uart'] - ready['uart']}",
            f"states seen   : {sorted({r['state'] for r in after})}",
            "LID-2 " + ("PASS" if inside == len(rpm) else "FAIL") + f": every 1 s reading after ready within "
            f"{TARGET:.0f} +/- {TOL:.0f} RPM"]
    return "\n".join(out)


def record(port, baud, seconds, out_path):
    try:
        import serial
    except ImportError:
        sys.exit("pyserial is missing: python -m pip install pyserial")
    lines = []
    t_start = time.monotonic()
    with serial.Serial(port, baud, timeout=0.5) as s, open(out_path, "w", encoding="utf-8") as f:
        print(f"recording {port} for {seconds} s into {out_path}: press RESET on the Nucleo now (Ctrl+C stops)")
        try:
            while time.monotonic() - t_start < seconds:
                raw = s.readline()
                if not raw:
                    continue
                text = raw.decode("ascii", errors="replace").rstrip()
                if text.startswith("{"):          # a scan line (B1 or SCAN_CMD): not needed here
                    continue
                t = time.monotonic() - t_start
                lines.append((t, text))
                f.write(f"{t:8.2f}  {text}\n")
                f.flush()
                print(f"{t:8.2f}  {text}")
        except KeyboardInterrupt:
            print("stopped")
    return lines


def load(path):
    lines = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for row in f:
            head, _, rest = row.strip().partition("  ")
            try:
                lines.append((float(head), rest))
            except ValueError:
                pass
    return lines


def selftest():
    fake = [(0.0, "lidar_f446 up: SYSCLK 180000000 Hz, APB1 45000000 Hz, APB2 90000000 Hz")]
    ok = bad = 0
    for i in range(1, 41):
        pk = 0 if i < 3 else 450
        ok += pk
        bad += 1 if i == 20 else 0
        rpm = 0.0 if i < 3 else (250.0 if i < 6 else 300.0 + (i % 3) - 1)
        state = 1 if i >= 7 else 0
        fake.append((float(i), f"pk {pk}/s ok {ok} bad {bad} | rev {i} (90 pk) | rpm {int(rpm)}.{int(rpm * 10) % 10} "
                               f"duty 45% state {state} | front 812 | can tx 3 fail {10 * i} rx 0 | uart err 0"))
    t0, rows = parse(fake)
    assert t0 == 0.0 and len(rows) == 40
    text = summarise(t0, rows)
    assert "first packets :   3.0 s" in text, text
    assert "state 1 ready :   7.0 s" in text, text
    assert "LID-2 PASS" in text and "1 of" in text, text
    print(text)
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", help="the Nucleo's ST-LINK COM port, e.g. COM5")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=90.0, help="how long to record (default 90)")
    ap.add_argument("--out", default="stats-log.txt", help="log file to write (default stats-log.txt)")
    ap.add_argument("--file", help="summarise a saved log instead of recording")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.file:
        lines = load(a.file)
    elif a.port:
        lines = record(a.port, a.baud, a.seconds, a.out)
    else:
        ap.error("give --port COMx to record, or --file log.txt to summarise")
    print()
    print(summarise(*parse(lines)))


if __name__ == "__main__":
    main()
