---
name: robot-dsp
description: The Digital Signal Processing part of the room-mapping robot (spec Section 6). Covers the drive's wheel-speed decimation filter, 1000 Hz to the PID rate with the stopband at or below 50 Hz (DSP-D); the lidar's turn angle from the normalized circular cross-correlation of scans before and after a turn (DSP-L); and the power node's voltage decimation to 10 Hz with battery-state hysteresis (DSP-P). Each group records from the board, states a spec, designs in SciPy, runs in float on the board, matches lfilter/NumPy within tolerance, and reports. Scripts design FIR/IIR decimators with C coefficients, compare a board log against lfilter, compute the cross-correlation turn, and plot spectra with aliased lines marked. Use this skill for filter design, lfilter/sosfilt, decimation, aliasing, spectra, cross-correlation, "my board output doesn't match Python", OPT-6/7/8, or the DSP section of the report — even if the user only says "the speed is noisy" or "how do I get the angle turned". For group 2's lidar work, lidar-dsp has the detailed DSP-L procedure.
---

# DSP part (spec Section 6)

Each group processes one signal that its subsystem depends on, and the robot uses the output. Graded on
specification and design, real-time on the board matching Python, analysis, and effect on the
robot "shown in numbers" (Table 21).

| Group | Signal | Processing | Used for | Tolerance |
|---|---|---|---|---|
| 1 Drive | each wheel's encoder count every 1 ms | low-pass + decimation 1000 Hz -> PID rate (100 Hz) | the speed the PID holds | lfilter within 0.01 mm/s |
| 2 Lidar | each scan: 360 distances | circular cross-correlation of the scans before and after a turn | the angle turned, against the encoders' | turn = NumPy's; corr within 0.001 |
| 3 Power | pack voltage and 5 V rail | low-pass + decimation to 10 Hz | POWER and the battery state | lfilter within 1 mV |

## The workflow every group follows (DSP-1..5)

1. **Record** the raw signal from the board at a stated sample rate (DSP-1). Log one line per sample
   with a sequence number (`seq,x`) over USB serial and capture it with Python. Gaps in seq mean lost lines.
2. **Analyze** in Python: time plot, averaged spectrum (`scripts/spectrum.py`), and find what must be removed.
3. **Specify** before designing (DSP-3): band kept, band removed and by how much (dB), and the delay the
   robot accepts. Justify the delay from the use: a PID loses phase margin with delay, while a battery state can wait.
4. **Design** in SciPy (`scripts/design_decimator.py`). It prints the achieved attenuation and delay and the
   C coefficient arrays, and writes `coef.json`.
5. **Run on the board** in float, sample by sample, in the task that uses the output (DSP-2). C
   templates are in `references/board_filters.md`. Say in the report which steps run on the board and which in Python.
6. **Prove the match** (DSP-4): log the filter's exact input *and* its output on the board in the same run,
   then run `scripts/compare_board.py`, which applies lfilter to the same input and reports the max error against the tolerance.
7. **Show the effect** on the robot in numbers: for example the spread of the speed the PID sees, or of the
   pack reading, before and after; the step response; or how many times the battery state flickered on a load step.
8. **Report** (DSP-5): for each step, the recordings, plots, specification, design, comparison and effect,
   with the board and Python code, and the theory that explains each result.

## Group 1: wheel speed (DSP-D)

- DSP-D-1: at least 10 s of one wheel's **1 ms count differences** at 200 mm/s, beside the speed the 10 ms count gives.
- Why filter: at 1 ms a wheel advances only a few counts, so the raw speed jumps in large quantized
  steps (one count per ms is worth `mm_per_count x 1000` mm/s). The 10 ms count the PID would otherwise use is a
  10-point moving average: its response is `|sin(10 pi f/fs) / (10 sin(pi f/fs))|`, first null at 100 Hz, with
  sidelobes only ~13 dB down. OPT-6 asks you to plot that.
- DSP-D-2: decimate 1000 Hz -> 100 Hz with the **stopband edge <= 50 Hz** (the new Nyquist), a stated attenuation
  and a stated delay. The trade-off to discuss:
  - linear-phase FIR: delay (N-1)/2 samples. For example 51 taps = 25 ms = 2.5 PID periods. Exact match with lfilter, and the
    output can be computed only every 10th sample (cheaper, a CAO point).
  - IIR (Butterworth/Chebyshev II, 2nd-4th order): fewer multiplies per sample, but a nonlinear phase. It updates every sample
    and must run as second-order sections in float. Its delay is not automatically lower: for 10 Hz kept and 40 dB at 50 Hz,
    a 4th-order Chebyshev II delays ~21 ms at DC versus ~28 ms for the Kaiser FIR, and more near 10 Hz.
    Compare the numbers `design_decimator.py` prints. Relaxing the passband or the attenuation is what buys delay.
- DSP-D-3: runs on the drive ESP32, feeds the PID, and matches lfilter within 0.01 mm/s.
  Feed the filter mm/s (`delta_count x mm_per_count x 1000`), and log that exact float.
- OPT-6: an averaged spectrum of the raw record, with the motor-shaft, encoder-pulse and count-rate lines marked where
  they **fold** (`spectrum.py --mark`).

## Group 2: angle turned (DSP-L)

- DSP-L-1: scan pairs before and after a turn of one angle between 10 and 90 deg, **each way**, measured on a protractor,
  plus one pair with no turn.
- DSP-L-2: in Python, the normalized circular cross-correlation coefficient, means removed, at every shift.
  Plot it with the peak, its height and any other peaks (`scripts/scan_xcorr.py --plot`).
- Definition used by the script (state yours the same way in the report). With `a` = before and `b` = after,
  the turn t (deg CCW) satisfies `b[j] ~ a[(j + t) mod 360]`, and
  `r(t) = sum_j (a[(j+t)%360] - mean_a)(b[j] - mean_b) / sqrt(sum (a-mean_a)^2 * sum (b-mean_b)^2)`.
  Turn = the t with the largest r. A CCW turn by theta shifts every wall to a *lower* reading index, which is why it is `j + t`.
- **Zeros (state the handling, DSP-L-3):** the script's default `fill` replaces each scan's invalid readings with that
  scan's mean of valid readings before removing the mean, so they contribute nothing. `mask` computes the
  coefficient over valid pairs only, at each shift. The F446 must use the same rule as the Python reference.
- DSP-L-3: the F446 searches only within **+/-30 deg of ODOM's turn** (the heading change between the two SCAN_CMDs),
  sends turn (int16 deg) and corr (x 10000) in SCAN_END, turn equal to NumPy's, corr within 0.001. A rectangular
  room correlates strongly at t and at t +/- 180 deg (and a square one every 90 deg), which is why the window is there.
  Show the secondary peaks in the report.
- DSP-L-4: within 3 deg of the protractor. On the robot, report each turn beside ODOM's.
- The method assumes a **pure rotation about the lidar axis** (SYS-9). Any translation between the two scans
  smears the peak.
- OPT-7: a corrected heading hc, kept on the F446 from measured turns whose corr passes a stated threshold.

## Group 3: voltage chain (DSP-P)

- DSP-P-1: decimate from a stated ADC rate (e.g. 1 kHz or 100 Hz) to 10 Hz on the robot node, matching lfilter within 1 mV.
  Report the standard deviation of the pack reading, load off, before and after.
- DSP-P-2: low and critical states on the filtered voltage, each with a stated hysteresis, such that a load step
  alone does not change the state. Show a recorded load step with the raw and filtered voltage and the state.
- OPT-8: record both dividers at >= 1 kHz for 10 s under a load switched at group 1's motor PWM frequency.
  Predict where the ripple folds (`f_alias = |f - round(f/fs) * fs|`; a 20 kHz PWM sampled at exactly 1 kHz folds to
  **0 Hz**, an offset that no digital filter can remove). Find it in averaged spectra, then add an RC low-pass at each ADC
  input and predict and measure the drop.

## Scripts (run with the project's Python; numpy, scipy and matplotlib are installed)

```
python .claude/skills/robot-dsp/scripts/design_decimator.py --fs 1000 --decim 10 --kind fir --passband 10 --stopband 50 --atten 40 --name wheel_lpf --out coef.json
python .claude/skills/robot-dsp/scripts/design_decimator.py --fs 1000 --decim 10 --kind iir --ftype cheby2 --passband 10 --stopband 50 --atten 40 --out coef.json --plot resp.png
python .claude/skills/robot-dsp/scripts/compare_board.py board_log.csv --coef coef.json --x-col x --y-col y --tol 0.01 --skip 200
python .claude/skills/robot-dsp/scripts/scan_xcorr.py before.json after.json --around -88 --window 30 --plot xcorr.png
python .claude/skills/robot-dsp/scripts/spectrum.py raw.csv --col x --fs 1000 --mark 20000 --mark 183 --plot spec.png
```
Each script has `--help`, and `design_decimator.py`, `compare_board.py` and `scan_xcorr.py` have `--selftest`.
