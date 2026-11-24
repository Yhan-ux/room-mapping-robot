# Group 1 · Drive and Odometry

You build **the chassis that carries the whole robot, its two motors with encoders, and the drive ESP32** that
holds each wheel's speed with a PID loop, works out where the robot is (odometry), and obeys the CAN commands of the
robot node. You also do a **DSP part** (filter the wheel speed) and a **CAO part** (float versus double on the ESP32).

Deadline and demo: **Saturday 5 December 2026**. How to submit work: [`PR_GUIDE.md`](PR_GUIDE.md).
Spec: [`docs/project-2026-overview.pdf`](../docs/project-2026-overview.pdf) Tables 1, 7, 12, 17.

## Members

Add yourself in your first PR (see [`PR_GUIDE.md`](PR_GUIDE.md)).

| Name | GitHub username | Main job |
|---|---|---|
| | | |
| | | |
| | | |
| | | |

## Status

Keep this current in your PRs.

| Date | Done | Next |
|---|---|---|
| 24 Nov | Guide and PR guide in the repository | Measure the motors and encoders; first motor spin, wheels up |

## Contents

1. [What you deliver](#1-what-you-deliver)
2. [Your requirements](#2-your-requirements)
3. [Your CAN interface](#3-your-can-interface)
4. [Numbers to give and get (SYS-10)](#4-numbers-to-give-and-get-sys-10)
5. [Hardware facts and a starting pin plan](#5-hardware-facts-and-a-starting-pin-plan)
6. [Step by step](#6-step-by-step)
7. [Firmware design (tasks, PID, odometry)](#7-firmware-design)
8. [DSP part (DSP-D)](#8-dsp-part-dsp-d)
9. [CAO part (CAO-D)](#9-cao-part-cao-d)
10. [Bench tests for the spec sheet](#10-bench-tests-for-the-spec-sheet)
11. [Deliverables, demo and oral questions](#11-deliverables-demo-and-oral-questions)
12. [When something goes wrong](#12-when-something-goes-wrong)

## 1. What you deliver

| Item | Notes |
|---|---|
| Chassis (DRV-1, SYS-9) | carries groups 2 and 3, turns in place **about the lidar's spin axis**, front edge < 300 mm and sides < 200 mm from that axis |
| Two JGB37-520 gearmotors with Hall encoders on a TB6612FNG carrier (DRV-2) | counts per wheel revolution **measured** |
| Drive ESP32 firmware (ESP-IDF v6.1, FreeRTOS) | wheel-speed PID every 10 ms, odometry, ODOM every 50 ms, DRIVE_CMD and STOP handling |
| DSP-D | decimating low-pass filter of the 1 ms encoder counts, designed in Python, run on the ESP32 |
| CAO-D | cycles of the filter step and the control step in float vs double; Amdahl; time budget |
| Schematic, spec sheet, slides | see [section 11](#11-deliverables-demo-and-oral-questions) |

Supplied: ESP32 DevKitC (ESP32-WROOM-32), SN65HVD230 CAN transceiver module, 2 x JGB37-520 (12 V, 110 RPM, 11 pulses per
motor-shaft revolution, wheel, bracket, coupling), TB6612FNG carrier. Yours to find: chassis material, casters or skids,
connectors (one power, one CAN with CANH/CANL/GND, SYS-6), wire, screws.

Code goes in `group1-drive/drive_esp32/` (create it in phase 1). Python scripts and logs that are evidence go in
`group1-drive/tools/` and `group1-drive/logs/` (keep logs small: CSV or text, not videos).

## 2. Your requirements

Every row goes on your spec sheet with its measured value (mean, spread, n) and pass or fail.

| ID | Requirement | Verified by |
|---|---|---|
| DRV-1 | The chassis of SYS-9, with mounting for groups 2 and 3 | Inspection |
| DRV-2 | Two gearmotors through the TB6612FNG. Counts per wheel revolution measured | Bench |
| DRV-3 | A PID loop per wheel every 10 ms holds the commanded speed, from the filtered speed of DSP-D | Code, bench |
| DRV-4 | Position and heading from the encoders, sent in ODOM every 50 ms | Bench |
| DRV-5 | Wheels up, each wheel's speed averaged over 1 s is within 5 % of 200 mm/s | Bench |
| DRV-6 | The wheels stop within 300 ms of the last DRIVE_CMD | Bench |
| SYS-1, SYS-2 | At least two FreeRTOS tasks with stated priorities and hard/soft deadlines; data shared by queue or mutex; PID at a fixed stated period from a timer or periodic task | Code, slides |
| SYS-3 | Wheels stop by themselves when commands stop | Bench |
| SYS-5, -6, -7 | Pass alone against `can_stub`; labeled power and CAN connectors; 120 Ω only at bus ends | Bench, inspection |
| SYS-9 | Chassis geometry as above; lidar above everything with a clear view | Inspection, floor |
| DSP-D-1..3 | 10 s record of 1 ms count differences at 200 mm/s; decimation filter 1000 Hz → PID rate, stopband edge ≤ 50 Hz, stated attenuation and delay; runs on the ESP32, feeds the PID, matches `lfilter` within 0.01 mm/s | Report |
| CAO-D-1..2 | Cycles of the filter step and control step in float and double vs their 1 ms and 10 ms periods; Amdahl on the control step's largest part made twice as fast | Report |
| Optional | OPT-2 (move/turn modes), OPT-3 (pack current at rest, 200 mm/s, stall), OPT-6 (spectrum, folded lines), OPT-9 (instructions and CPI of the PID update) | only after every required row passes |

All rows of all groups: [`.claude/skills/robot-deliverables/references/requirements.md`](../.claude/skills/robot-deliverables/references/requirements.md).

## 3. Your CAN interface

500 kbit/s, 11-bit IDs, little-endian. Use the shared header
[`robot_can.h`](../.claude/skills/robot-contract/assets/robot_can.h) (copy it into `drive_esp32/main/`) to pack and unpack.

| Direction | ID | Frame | What you do |
|---|---|---|---|
| receive | 0x010 | STOP (reason) | stop **at once** (setpoints 0, short brake, reset integrators); then **ignore modes 1-3 until a mode 0 arrives**; ODOM state 3 while latched |
| receive | 0x100 | DRIVE_CMD every 100 ms: mode, seq, a, b | mode 0: hold, wheels stopped. Mode 1: a = left mm/s, b = right mm/s setpoints. Modes 2/3 optional (OPT-2). Same seq continues a command, new seq starts a new one |
| send | 0x180 | ODOM every 50 ms: x, y (int16 mm), heading (int16, 0.01°, -180..+180), state, seq | state 0 holding, 1 moving, 2 move done, 3 stopped; byte 7 = seq of the command you are executing |

Timing rule: **no DRIVE_CMD for 300 ms → the wheels stop by themselves** (DRV-6, SYS-3). The robot node sends STOP when
ODOM is missing for 500 ms, so your ODOM must never pause.

Positions: millimeters from the start point; x points where the robot faced at the start, y to its left, heading
counterclockwise positive. Full contract: [`robot-contract`](../.claude/skills/robot-contract/SKILL.md).

## 4. Numbers to give and get (SYS-10)

Fill this table as the numbers arrive, and add the source (who, when).

| Number | From → to | Value | Source |
|---|---|---|---|
| Motor voltage (pack nominal / full) | you → group 3 | | |
| Stall current per motor (measured, briefly) | you → group 3 | | |
| Motor PWM frequency (your choice, e.g. 20 kHz) | you → group 3 | | |
| Drive board current (ESP32 + transceiver + driver logic) | you → group 3 | | |
| Mast + interface board size, mass, mounting holes, lidar axis position | group 2 → you | | |
| Pack, robot node board, stop button size, mass, mounting holes | group 3 → you | | |

## 5. Hardware facts and a starting pin plan

**TB6612FNG** (datasheet and Pololu carrier page in [`docs/datasheets/`](../docs/datasheets/)):
- VM (motor) 4.5-13.5 V, **15 V absolute max**. A 3S Li-ion pack is 12.6 V full: fine. 4S would destroy it.
- VCC (logic) 2.7-5.5 V: feed **3.3 V** from the ESP32 side so its inputs see 3.3 V logic.
- Carrier: 1 A continuous / 3 A peak per channel. PWM up to 100 kHz. All inputs have pull-downs, so the motors stay off
  while the ESP32 boots (STBY low).
- Per channel: IN1 H + IN2 L + PWM H = forward; IN1 L + IN2 H = reverse; PWM L or IN1 = IN2 = H = **short brake**;
  IN1 = IN2 = L = coast; STBY L = standby.

**JGB37-520 encoder:** 11 pulses per **motor-shaft** revolution per channel. Decoded x4 that is 44 counts per motor
revolution, so counts per wheel revolution = 44 x gear ratio. The gear ratio, stall current, encoder supply range and
wheel diameter are **not published: measure them**. Wire colours vary between batches, so identify each wire with a
multimeter first. An ESP32 input takes **3.3 V at most**: power the encoder from 3.3 V if it works there, otherwise
measure its output high level and add a divider or level shifter.

**ESP32 pins:** never GPIO6-11 (flash); avoid the strapping pins 0, 2, 5, 12, 15 (a pull-up on GPIO12 stops the board
booting); 34-39 are input only, without pull-ups; GPIO1/3 are the USB console.

A **starting pin plan** (all safe pins; change it if your wiring needs to, and draw the final one on the schematic):

| Signal | ESP32 GPIO | Goes to |
|---|---|---|
| PWMA (left motor speed, LEDC) | 25 | TB6612 PWMA |
| AIN1 / AIN2 (left direction) | 26 / 27 | TB6612 AIN1 / AIN2 |
| PWMB (right motor speed, LEDC) | 32 | TB6612 PWMB |
| BIN1 / BIN2 (right direction) | 33 / 13 | TB6612 BIN1 / BIN2 |
| STBY | 4 | TB6612 STBY (low = motors off) |
| Left encoder A / B (PCNT) | 18 / 19 | encoder outputs (≤ 3.3 V!) |
| Right encoder A / B (PCNT) | 16 / 17 | encoder outputs (≤ 3.3 V!) |
| TWAI TX → transceiver D | 21 | SN65HVD230 D (TXD) |
| TWAI RX ← transceiver R | 22 | SN65HVD230 R (RXD) |
| 3V3 / GND | 3V3 / GND | TB6612 VCC, transceiver 3V3, encoder supply (if 3.3 V) |

Power: on the bench, the ESP32 from USB, the motors (VM) from a bench supply at pack voltage with a current limit
(start at 1 A). Join all grounds. On the robot, the ESP32 takes the 5 V rail on its 5V pin and **never USB at the same time**.

## 6. Step by step

Each phase ends with **Check** (how you know it is done) and **PR** (what to merge). Phases 1-4 can be split between
members and run in parallel. Ask Claude Code (`drive-odometry` and `esp32-idf` skills) to explain or review any step.

### Phase 0 · Measure before wiring (day 1)

1. Identify the encoder wires (motor +/-, encoder VCC, GND, A, B) with a multimeter and the supplier's sheet if any.
2. Power one encoder at 3.3 V, turn the shaft slowly by hand, and measure A and B: they should swing between ~0 and ~3.3 V.
3. Measure the **gear ratio**: mark the motor shaft (or count encoder pulses with a scope or the ESP32 later) against 10
   wheel turns. The **wheel diameter**: roll the wheel 10 turns along a tape; circumference = distance / 10.
4. **Stall current**: bench supply at pack voltage, hold the wheel **briefly** (a second), read the current. Compare with the
   driver's 1 A continuous / 3 A peak.

*Check:* the numbers are in the table of [section 4](#4-numbers-to-give-and-get-sys-10) and sent to group 3.
*PR:* `g1/measured-numbers` updating this README.

### Phase 1 · ESP-IDF project and the first motor spin, wheels up (DRV-2)

1. Install ESP-IDF v6.1 ([`docs/SETUP.md`](../docs/SETUP.md)). Create the project in an activated PowerShell:
   ```
   cd D:\room-mapping-robot\group1-drive
   idf.py create-project drive_esp32
   cd drive_esp32
   ```
2. Create `sdkconfig.defaults` in that folder with
   ```
   CONFIG_FREERTOS_HZ=1000
   CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y
   CONFIG_COMPILER_OPTIMIZATION_PERF=y
   ```
   then run `idf.py set-target esp32`, which builds `sdkconfig` from those defaults. (Without them you get a 100 Hz tick,
   160 MHz and `-Og`; you need 1 ms timing, and CAO needs stated settings.) The defaults only fill a **new** `sdkconfig`:
   if you change them later, delete `sdkconfig` and run `idf.py reconfigure`.
3. Wire the TB6612FNG with the **wheels off the floor**. Drive one channel with LEDC PWM at 20 kHz (inaudible), 10-bit
   resolution: STBY high, IN1/IN2 for direction, duty 30 %. Snippet: `esp32-idf/references/drivers.md` (LEDC section).
4. Measure the wheel speed at a few duties and at full duty (`v_at_full_duty`, used later as feed-forward).

*Check:* both wheels turn both ways on command; `idf.py build` has no warnings. *PR:* `g1/motor-pwm`.

### Phase 2 · Encoders with PCNT (DRV-2)

1. One PCNT unit per wheel, two channels for x4 quadrature decoding, with a glitch filter. Snippet: drivers.md (PCNT section).
2. Turn each wheel exactly 10 revolutions by hand, read the count, divide by 10. Repeat each way and 3 times.
3. Left and right wheels spin opposite ways for the same robot motion, so **flip the sign of one encoder in software**:
   forward motion must give positive counts on both.

*Check:* counts per wheel revolution, mean and spread, both directions (DRV-2 row). *PR:* `g1/encoder-pcnt`.

### Phase 3 · CAN with the SN65HVD230, then against can_stub

1. TWAI node API (`esp_twai.h`, `esp_twai_onchip.h`) at 500 kbit/s. Snippet: drivers.md (TWAI section). The driver keeps a
   **pointer** to your frame, so transmit from a static buffer, never a local variable.
2. First test alone with `.flags.enable_self_test = 1`: send ODOM every 50 ms and see the transmit-done callback.
3. Then wire to a second ESP32 running `can_stub` ([`docs/SETUP.md`](../docs/SETUP.md#flashing-can_stub)), 120 Ω at both ends
   (~60 Ω across CANH-CANL, power off). Receive in `on_rx_done` → FreeRTOS queue → a task that decodes with `robot_can.h`.

*Check:* the stub prints your ODOM every 50 ms; your log prints each DRIVE_CMD the stub sends. *PR:* `g1/can-odom-drivecmd`.

### Phase 4 · The control task and the wheel-speed PID (DRV-3, DRV-5, SYS-2)

1. A **gptimer** alarm every 1 ms notifies a control task pinned to **core 1** at high priority (e.g. 22). Each wake: read
   both PCNT counts (1 ms differences). Every 10th wake: speed per wheel, PID per wheel, set PWM and direction.
2. Until the DSP-D filter exists, the speed is the 10 ms count difference x mm per count x 100 (mm/s).
3. PID per wheel, output duty in [-1, 1]: sign → direction pins, magnitude → PWM.
   - **Feed-forward** `duty_ff = v_set / v_at_full_duty` so the PID only corrects the error.
   - **Anti-windup:** stop integrating while the output is saturated. Reset the integrator on mode 0 and on STOP.
   - Kd is usually 0: the derivative of a quantized speed is noise.
4. Tune with the wheels up: step 0 → 200 mm/s, log the speed at 100 Hz over USB, plot it in Python. Raise Kp until it reaches
   ~70 % quickly without ringing, then add Ki to remove the steady error. Keep the plot for the slides.

*Check:* DRV-5: ten 1 s averages per wheel within 190-210 mm/s. *PR:* `g1/wheel-pid` with the step-response plot and gains.

### Phase 5 · Timeout and STOP (DRV-6, SYS-3)

1. Record the time of each DRIVE_CMD (`esp_timer_get_time()`). In the 10 ms step, if the last one is older than your timeout,
   set both setpoints to 0 and **short-brake**. DRV-6 counts the braking time too, so trigger a little early (e.g. 250 ms,
   still more than two missed frames) and state the choice.
2. STOP (0x010): stop at once, latch, ignore modes 1-3 until mode 0, ODOM state 3.
3. Test with `can_stub`: drive at 200 mm/s, stop the stub's DRIVE_CMD, and measure last frame → wheels stopped (log both
   times, or a scope on PWM and an encoder line). Repeat at least 10 times.

*Check:* every stop ≤ 300 ms; STOP latch ignores mode 1 until mode 0. *PR:* `g1/timeout-stop`.

### Phase 6 · Odometry and ODOM (DRV-4)

Integrate from the **raw counts** at the 10 ms step (counts are exact; a filtered speed would add delay):
```
dL = dcountL * mm_per_count_L      dR = dcountR * mm_per_count_R
ds = (dL + dR) / 2                 dth = (dR - dL) / B            // B = wheel base, rad, CCW positive
x += ds * cosf(th + dth/2)         y += ds * sinf(th + dth/2)     th = wrap(th + dth)
```
Keep x, y, th in `float` (write `0.5f`, use `cosf`/`sinf`). Send ODOM every 50 ms from a periodic task (`xTaskDelayUntil`)
that copies the pose under a mutex: int16 mm, heading as int16 hundredths of a degree wrapped to [-180, 180).

*Check:* push the robot 1 m along a tape: x ≈ 1000, y ≈ 0. Turn it 4 x 90° by hand: heading returns near 0. Calibrate B by
commanding 10 turns in place. ODOM interval measured on the stub: 50 ms ± jitter. *PR:* `g1/odometry`.

### Phase 7 · DSP-D and CAO-D

[Section 8](#8-dsp-part-dsp-d) and [section 9](#9-cao-part-cao-d). One PR each: `g1/dsp-wheel-filter`, `g1/cao-float-double`.

### Phase 8 · Chassis and joining the robot (DRV-1, SYS-6, SYS-9)

- Put the **lidar axis on the midpoint of the wheel axle** (two driven wheels plus casters or skids). Then turning in place
  is a pure rotation of the scan, which is what group 2's turn-angle measurement (DSP-L) needs.
- Front edge < 300 mm and sides < 200 mm from the lidar axis (so the robot is under 400 mm wide).
- Keep the pack low and near the axle so the casters do not unload and slip. Mount group 2's mast and group 3's pack,
  board and stop button from their numbers.
- Two labeled connectors: power, and CAN (CANH, CANL, GND).

*PR:* `g1/chassis-drawing` (dimensioned drawing or photo with measurements, in `group1-drive/docs/`).

## 7. Firmware design

| Task | Trigger / period | Core, priority | Work | Deadline |
|---|---|---|---|---|
| control | gptimer 1 ms → task notify | core 1, 22 | read PCNT, filter step (float); every 10th: PID, PWM, odometry, timeout check | 1 ms, **hard** |
| can_rx | queue from TWAI `on_rx_done` | core 1, 20 | DRIVE_CMD → command struct (mutex) + timestamp; STOP → latch | soft |
| odom_tx | `xTaskDelayUntil` 50 ms | core 0 or 1, 18 | copy pose (mutex), pack ODOM, transmit | 50 ms, soft |

Write each task's priority, period and hard/soft deadline as a comment beside its creation: the slides need this table
(SYS-1). Things that bite on ESP-IDF: stack sizes are in **bytes**; no float in ISRs (notify a task instead); `double`
is software-emulated (the FPU is single precision); `vTaskDelay` drifts, `xTaskDelayUntil` does not; ISRs carry
`IRAM_ATTR` and use only `...FromISR` calls. Details: the [`esp32-idf`](../.claude/skills/esp32-idf/SKILL.md) skill.

## 8. DSP part (DSP-D)

Why: at 1 ms a wheel advances only a few counts, so the raw speed jumps in large steps. The 10 ms count is a 10-point
moving average whose response has sidelobes only ~13 dB down. You design a proper decimating low-pass instead.

1. **Record** (DSP-D-1): at 200 mm/s, log each wheel's **1 ms count difference** with a sequence number (`seq,x` per line)
   for at least 10 s, beside the 10 ms-count speed. Capture over USB with Python.
2. **Analyze:** time plot and averaged spectrum: `python .claude/skills/robot-dsp/scripts/spectrum.py raw.csv --col x --fs 1000 --plot spec.png`.
3. **Specify** before designing (DSP-3): band kept (e.g. 0-10 Hz), stopband edge ≤ 50 Hz (the new Nyquist at 100 Hz), attenuation (e.g. 40 dB),
   and the delay the PID accepts.
4. **Design** (DSP-D-2):
   ```
   python .claude/skills/robot-dsp/scripts/design_decimator.py --fs 1000 --decim 10 --kind fir --passband 10 --stopband 50 --atten 40 --name wheel_lpf --out coef.json
   ```
   It prints the achieved attenuation, the delay, and the C coefficient arrays. Compare FIR and IIR (`--kind iir --ftype cheby2`):
   FIR is linear-phase and can be computed only every 10th sample; IIR uses fewer multiplies but has nonlinear phase. Discuss the delay.
5. **Run on the ESP32** in float, sample by sample, in the control task (DSP-2). Templates: [`board_filters.md`](../.claude/skills/robot-dsp/references/board_filters.md).
6. **Prove the match** (DSP-D-3): log the filter's exact input and output in the same run, then
   `python .claude/skills/robot-dsp/scripts/compare_board.py board_log.csv --coef coef.json --x-col x --y-col y --tol 0.01 --skip 200`.
7. **Effect on the robot** in numbers: the spread of the speed the PID sees, before and after; the step response.

Full method: the [`robot-dsp`](../.claude/skills/robot-dsp/SKILL.md) skill.

## 9. CAO part (CAO-D)

1. Time the **filter step** (period 1 ms) and the **control step** (10 ms) with `esp_cpu_get_cycle_count()` in the pinned task,
   with `typedef float real_t;` versus `typedef double real_t;` as **the only change**. At least 10 samples per case; store them in a
   RAM array and print afterwards as `CAO,<case>,<cycles>` (a `printf` inside the timed code would time the UART).
2. `python .claude/skills/robot-cao/scripts/cao_stats.py stats log.txt --clock-mhz 240` → n, mean, sd, min, max per case.
   State the clock (240 MHz) and optimization level (`-O2` with `CONFIG_COMPILER_OPTIMIZATION_PERF`).
3. Share of the CPU = cycles / (240 MHz x period). Explain why double is many times slower: the ESP32 FPU is single
   precision only, so `double` becomes calls to `__adddf3`/`__muldf3` (find them in `xtensa-esp-elf-objdump -d build/drive_esp32.elf`).
4. **Time budget** (CAO-3): rate x time = share for every task and ISR of yours, one table per core:
   `cao_stats.py budget budget.csv`.
5. **Amdahl** (CAO-D-2): the control step's largest part made twice as fast:
   `cao_stats.py amdahl --parts filter=... pid=... odom=... --improve pid --s 2`. Predict, then make it and measure, or show it is not worth it.
6. **Flynn** (CAO-5): each ESP32 core is SISD; the dual-core chip is MIMD; the robot as a whole is MIMD with distributed memory.

Full method: the [`robot-cao`](../.claude/skills/robot-cao/SKILL.md) skill.

## 10. Bench tests for the spec sheet

Run against `can_stub`, wheels up unless stated, at least 10 repetitions.

| ID | Test | Pass |
|---|---|---|
| DRV-2 | counts per wheel revolution, 10-turn method, both directions | stated, consistent spread |
| DRV-3 | code review: PID every 10 ms from the DSP-D filtered speed | timer or periodic task |
| DRV-4 | ODOM every 50 ms (timestamps on the stub); 1 m push along a tape; 4 x 90° by hand | 50 ms ± stated jitter; x ≈ 1000, y ≈ 0, h ≈ 0 |
| DRV-5 | 200 mm/s from the stub, ten 1 s averages per wheel | 190-210 mm/s each |
| DRV-6 | stop the stub's DRIVE_CMD; last frame → wheels stopped | ≤ 300 ms every time |
| SYS-3 | STOP from the stub while driving; mode 1 ignored until mode 0 | stops at once, stays stopped |

## 11. Deliverables, demo and oral questions

Submit by 5 December: **schematic** (ESP32 with GPIO numbers and header pins, TB6612FNG carrier pins, motors, encoders with their
supply and any level shifting, STBY, transceiver, both connectors, power), **source code** (this folder), **spec sheet** (ES rows
DRV-1..6 + SYS rows; DSP part; CAO part), and **slides**: the subsystem in one picture, the task table, PID period and gains with
the step response, spec against measurements, DSP, CAO, and one real problem you met and solved.

Demo: your subsystem alone on a bench supply against `can_stub` running your spec-sheet tests; then the joined robot mapping a
room under the remote; Wi-Fi off while driving → the robot stops.

Each student answers one question per course. Prepare, for example:
- ES: why this task priority? What happens if DRIVE_CMD stops, or STOP arrives? How do you guarantee SYS-3? Why 120 Ω only at the ends?
- DSP: why is the stopband edge at 50 Hz? What delay does your filter add and why is it acceptable? Where do the motor lines fold?
- CAO: why is double slower here? What did Amdahl predict and what did you decide? Which Flynn class is the ESP32, and the robot?

Checklists and the spec-sheet format: the [`robot-deliverables`](../.claude/skills/robot-deliverables/SKILL.md) skill.

## 12. When something goes wrong

| Symptom | Look at |
|---|---|
| Board will not boot after wiring the encoders | a pull-up on a strapping pin (GPIO 0, 2, 5, 12, 15); move that signal |
| `vTaskDelay(1)` waits 10 ms | tick still 100 Hz: `CONFIG_FREERTOS_HZ=1000` in `sdkconfig.defaults`, delete `sdkconfig`, `idf.py reconfigure build` |
| "task_wdt: Task watchdog got triggered" | a task never blocks (busy-wait loop) |
| Speed oscillates | Kp too high, or the filter delay too long for the gains; anti-windup missing |
| Robot drifts or the heading is wrong | encoder sign, wheel diameter per side, wheel base B; calibrate with 10 turns |
| Wheels do not stop when the stub goes quiet | timeout measured from the wrong timestamp, or STBY/PWM left on; brake, do not coast |
| No CAN frames on the stub | grounds not joined, TX/RX swapped, wrong bitrate, no termination; test with `enable_self_test` first |
| ODOM fine on the bench, missing on the robot | a transmit from a stack buffer (the driver keeps the pointer); bus-off not recovered |

Safety: first motor runs with the wheels off the floor. Measure the encoder outputs before connecting them. Keep VM under 13.5 V.
The driver gets hot.
