---
name: lidar-dsp
description: Group 2's detailed Digital Signal Processing guide (prefer it over the all-groups robot-dsp for lidar work) for the room-mapping robot (spec Section 6, DSP-1..5 and DSP-L) — the angle turned between two lidar scans from the normalized circular cross-correlation (means removed) of the scans before and after a turn, analysed in Python and computed on the F446 in float within ±30° of ODOM's turn, sent as turn and corr in SCAN_END. Covers recording protractor scan pairs (10-90° each way, plus no turn), the sign convention, zero-reading handling, secondary peaks in symmetric rooms, matching NumPy (turn equal, corr within 0.001), protractor and ODOM comparisons, the corrected heading hc (OPT-7), and the DSP report. Bundled scan_xcorr.py computes and plots the correlation for a pair or a whole recording. Use this skill whenever the user works on the turn angle, cross-correlation, SCAN_END turn/corr, DSP-L recordings, F446-vs-NumPy checks, or the DSP section of the report or slides — even if they only say "how do we get the angle turned" or "the turn is off".
---

# DSP part for group 2: the angle turned (DSP-L)

The robot turns in place about the lidar's axis. The F446 compares the scan after the turn with the scan
before it and finds the rotation that lines them up best. That is the angle turned, measured
independently of the wheel encoders, and the robot reports it beside ODOM's (DSP-L-4). Graded on
specification and design, real-time on the board matching Python, analysis "right and read rightly", and
effect on the robot shown in numbers (Table 21).

## Requirements

| ID | What |
|---|---|
| DSP-1 | Record the signal from the board at a stated rate (here: whole scans, e.g. one per SCAN_CMD or per revolution at 5 Hz); analyze in Python |
| DSP-2 | Real-time steps on the board as data arrives, in **float**, in the task that uses the output (the scan thread); the rest in Python. The report says which is which |
| DSP-3 | Start from a stated specification. For DSP-L: search range (+/-30 deg around ODOM), angular resolution (1 deg, the scan's), accuracy target (3 deg vs protractor), the corr threshold you trust, the zero-reading rule, and the time allowed (the computation must finish before SCAN_END is due) |
| DSP-4 | F446 output = NumPy's on the same recorded scans: **turn equal, corr within 0.001** |
| DSP-5 | Report: recordings, plots, spec, design, comparison, effect on the robot, F446 + Python code, theory |
| DSP-L-1 | Scan pairs before/after a turn of one angle between 10 and 90 deg, **each way**, measured on a protractor, plus one pair with no turn |
| DSP-L-2 | Python: normalized circular cross-correlation coefficient, means removed, at every shift: plotted with the peak, its height and any other peaks |
| DSP-L-3 | F446 computes it after each scan within 30 deg of ODOM's turn and sends turn and corr in SCAN_END. The handling of readings of 0 is stated |
| DSP-L-4 | Turn within 3 deg of the protractor; on the robot each turn reported beside ODOM's |
| OPT-7 | Corrected heading hc, kept on the F446 from measured turns whose corr passes a stated threshold, sent in SCAN_END bytes 5-6 |

## The definition (put it in the report exactly like this)

With `a` = scan before and `b` = scan after (reading i at i deg CCW from the robot front), a turn of t
degrees CCW moves every wall to a **lower** index: `b[j] ~ a[(j + t) mod 360]`. Then
```
r(t) = sum_j (a[(j+t)%360] - mean_a) * (b[j] - mean_b) / sqrt( sum (a - mean_a)^2 * sum (b - mean_b)^2 )
turn = argmax_t r(t)   (reported in [-180, 180) deg CCW),   corr = r(turn)
```
- **Zeros (state this, DSP-L-3):** the bundled code uses **fill**. Each scan's invalid readings
  (0, or outside 150-6000 mm) are replaced by that scan's mean of valid readings, so after mean removal
  they are exactly 0 and add nothing to the numerator or the norms. Alternatives (`--zeros mask`: per-shift
  Pearson over valid pairs only; `keep`: zeros as 0 mm) exist for discussion. The F446 and Python **must use the same rule**.
- Why a window around ODOM's turn: a rectangular room correlates strongly at t and also near
  t +/- 180 deg (a square room near every 90 deg). The encoders say roughly where the true peak is, and the
  lidar refines it. Show the secondary peaks in DSP-L-2's plots and explain them from the room's symmetry.
- It assumes a **pure rotation about the lidar axis** (SYS-9). Any translation between the scans changes
  the distances, not just their order, so the peak drops and smears. A low corr is the warning sign.
- Theory to cite: circular cross-correlation (circular because a scan is periodic in angle), normalization
  to a correlation coefficient in [-1, 1], mean removal (otherwise the large constant part of the distances dominates),
  and the 1 deg resolution of the scan (finer turns need interpolating around the peak, e.g. a parabola fit,
  as an optional refinement).

## Workflow

1. **Record (DSP-L-1)** on the bench: mast on the protractor, `lidar-f446/scripts/scan_viewer.py --port COMx
   --record pairs.jsonl`. Take a scan, turn by a measured angle (10-90 deg, both ways), take a scan. Repeat, plus a no-turn
   pair. Note each protractor angle (a CSV beside the JSONL).
2. **Analyze (DSP-L-2)** in Python, with every shift plotted:
   ```
   python .claude/skills/robot-dsp/scripts/scan_xcorr.py pairs.jsonl:0 pairs.jsonl:1 --around 45 --plot pair1.png
   ```
   It prints the global peak, the peak within the window, and the other peaks with their heights.
3. **Board (DSP-L-3):** `lidar-f446/assets/scan_proc.h` `scan_turn()` is the same computation in float (about
   61 shifts x 360 multiply-adds per scan). Run it in the scan thread after each scan, with `around` = ODOM's heading
   change between the two SCAN_CMDs. Send `turn` and `scan_corr_e4(corr)` in SCAN_END.
4. **Match (DSP-4):** have the F446 print each scan with its `turn` and `corr` (the JSON line format in `lidar-f446`),
   record them, then:
   ```
   python .claude/skills/robot-dsp/scripts/scan_xcorr.py rec.jsonl --consecutive
   ```
   lists, for each consecutive pair, ODOM's turn, NumPy's turn and corr, and the F446's. It flags any pair whose
   turn differs or whose corr is off by more than 0.001. Before flashing, `lidar-f446/scripts/check_scan_proc.py`
   checks the C code itself against NumPy on the laptop.
5. **Accuracy and effect (DSP-L-4):** a table of protractor angle vs lidar turn vs ODOM turn, with the errors and their
   mean and spread. On the robot, each turn beside ODOM's. The effect in numbers: how far the encoders drift over
   several turns, and how well the lidar agrees (and hc's correction, if OPT-7 is done).

## Points examiners are likely to probe

- Why remove the means? Why normalize? What would a corr of 0.6 mean physically?
- Why is the turn sign `j + t` and not `j - t`? (Walk through a wall at index 90 after a +30 deg CCW turn: it is at index 60.)
- What happens with many zero readings (open doorway, glass), or in a square room?
- Why only 1 deg resolution, and how could you get finer?
- Why float on the F446, and what is the cost? (Tie this to CAO: cycles per scan, against the time between scans.)
