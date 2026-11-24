---
name: drive-odometry
description: Group 1 of the room-mapping robot. Covers the chassis (SYS-9 — turning in place about the lidar axis, size limits, mounts), the two JGB37-520 Hall-encoder gearmotors on a TB6612FNG carrier, and the drive ESP32 firmware — quadrature counting, wheel-speed PID every 10 ms on the DSP-D filtered speed, differential-drive odometry sent as ODOM every 50 ms, DRIVE_CMD modes, the 300 ms command timeout, the STOP latch, and the optional move/turn modes (OPT-2). Use this skill whenever the user works on motors, wheels, encoders, the TB6612FNG, PID tuning, odometry, heading, ODOM/DRIVE_CMD handling on the drive board, measuring counts per revolution, gear ratio, wheel diameter or wheel base, or the DRV-1..DRV-6 bench tests — even if they only say "the wheels don't stop", "the robot drifts" or "speed oscillates".
---

# Drive and odometry (group 1)

What the group delivers (spec Tables 1, 7, 12, 17): the chassis with motors, wheels and encoders.
Drive ESP32 firmware that holds each wheel's speed with a 10 ms PID, integrates position and heading,
and obeys the CAN contract. Plus the DSP part (wheel-speed filter, `robot-dsp`) and the CAO part
(float vs double control step, `robot-cao`). ESP-IDF specifics are in `esp32-idf`. Frame layouts
are in `robot-contract` (use its `robot_can.h`).

## Hardware facts (from the datasheets in `docs/datasheets/`)

**TB6612FNG** (Toshiba datasheet, Pololu carrier page):
- VM (motor) 4.5-13.5 V recommended, **15 V absolute max**. VCC (logic) 2.7-5.5 V, so feed it 3.3 V from
  the ESP32 side so the inputs see 3.3 V logic.
- Carrier: 1 A continuous / 3 A peak per channel. Chip: 1.2 A average / 3.2 A peak (20 ms pulses).
  PWM up to 100 kHz. All inputs have 200 kohm pull-downs, so STBY is low at reset and the motors
  stay off while the ESP32 boots.
- Truth table (per channel; IN1/IN2 = AIN1/AIN2 or BIN1/BIN2):

  | IN1 | IN2 | PWM | Result |
  |---|---|---|---|
  | H | L | H | CW (OUT1 H, OUT2 L) |
  | L | H | H | CCW |
  | H/L | H/L | L | short brake |
  | H | H | x | short brake |
  | L | L | H | stop, outputs off (coast) |
  | x | x | x, STBY L | standby (coast) |

  Speed control = PWM on PWMx with IN1/IN2 setting direction. During the PWM off-time the motor
  is short-braked (slow decay). For a hard stop (DRV-6), short brake. For a "relaxed" hold, coast.
- Carrier pins: VM, VCC, GND, AO1, AO2, BO2, BO1 | PWMA, AIN2, AIN1, STBY, BIN1, BIN2, PWMB, GND.
  The carrier has reverse-polarity protection on VM only, not on VCC.

**JGB37-520 gearmotor** (spec Table 2): 12 V, 110 RPM, Hall encoder with **11 pulses per motor-shaft
revolution** per channel. Gear ratio, stall current, encoder supply range and wheel diameter are
**not published: measure them** (DRV-2, SYS-10). Wire colours vary, so identify the pins with a multimeter.
- Quadrature decoded x4 gives 44 counts per motor revolution, so counts per wheel revolution = 44 x gear ratio.
- Power the encoder from 3.3 V if it works there. If it needs 5 V, measure its output high level first.
  An ESP32 input takes 3.3 V at most (spec Section 9). Use a divider or level shifter if needed.

## Measurements to make first (they feed the spec sheet and the other groups)

| Quantity | How | Who needs it |
|---|---|---|
| Counts per wheel revolution | Mark the wheel, turn it exactly 10 revolutions by hand, read the PCNT total, divide by 10. Repeat each way | DRV-2, odometry |
| Wheel diameter | Roll the robot 10 wheel revolutions along a tape; circumference = distance / 10 (better than calipers: includes tyre squash) | odometry |
| Wheel base B | Start from the axle centre distance. Calibrate by commanding 10 turns in place and correcting B until the heading agrees | odometry, OPT-2 |
| Stall current | Bench supply at pack voltage, hold the wheel **briefly**, read the current (OPT-3). Compare with the driver's 3 A peak / 1 A continuous | group 3 (fuse, pack), SYS-10 |
| Motor PWM frequency | Your choice (20 kHz is inaudible). State it | group 3 (OPT-8 ripple) |
| Drive board current | ESP32 + transceiver from the 5 V rail | group 3 (rail sizing) |
| Chassis size, mass, mounting holes | from groups 2 and 3 | you (SYS-10) |

## Chassis (SYS-9, DRV-1)

- The robot turns in place **about the lidar's spin axis**. Put the lidar axis on the midpoint of the
  wheel axle (two driven wheels plus casters or skids), so a pure rotation of the wheels is a
  pure rotation of the scan. That is what makes DSP-L's correlation-based turn angle work.
- The front edge must be < 300 mm from the lidar axis and the sides < 200 mm (so width < 400 mm).
- The lidar sits above every other part with a clear 360 deg view. Mount group 2's mast and group 3's
  pack, board and stop button. Get their sizes and holes early.
- Keep the pack low and near the axle so the casters do not unload and slip.

## Firmware architecture (drive ESP32)

The DSP rule DSP-2 says the filter runs "in the task that uses the output", which is the PID task. So the
natural design is one control task woken every 1 ms:

| Task | Trigger / period | Core, priority | Work | Deadline |
|---|---|---|---|---|
| control | gptimer alarm 1 ms -> task notify | core 1, high (e.g. 22) | read both PCNT counts, filter step per wheel (float); every 10th wake: PID per wheel, set PWM/direction, integrate odometry, check the command timeout | 1 ms, hard |
| can_rx | queue from TWAI `on_rx_done` | core 1 or 0, medium | DRIVE_CMD -> command struct (mutex) + timestamp; STOP -> latch | soft |
| odom_tx | `xTaskDelayUntil` 50 ms | any, medium | copy the pose (mutex), pack ODOM, transmit | 50 ms, soft |

State each task's priority, period and hard/soft deadline in code comments and on the slides (SYS-1).
Count missed periods (see the gptimer note in `esp32-idf/references/drivers.md`).

### Command handling (contract Section 4.1)

- Mode 1: `a` = left wheel mm/s, `b` = right wheel mm/s, as setpoints for the two PIDs.
- **Timeout:** no DRIVE_CMD for 300 ms -> wheels stop by themselves (DRV-6, SYS-3). DRIVE_CMD arrives
  every 100 ms. DRV-6 says the wheels *stop within* 300 ms of the last command, so the braking
  time counts too. Trigger the timeout a little earlier (e.g. 250 ms, still more than 2 missed frames),
  short-brake, and state the choice.
- **STOP (0x010):** stop at once (zero setpoints, short brake, reset the PID integrators). Then **ignore modes
  1-3 until a mode 0 arrives**. ODOM state = 3 "stopped" while latched.
- Same seq = continue; new seq = new command. Echo the seq of the command you are executing in
  ODOM byte 7.
- ODOM state: 0 holding (mode 0, wheels stopped), 1 moving, 2 move done (modes 2/3 finished),
  3 stopped (STOP latch).

### Speed measurement and PID

- Encoder counts arrive in 1 ms differences of only a few counts. At 200 mm/s one count per ms
  is worth (circumference / counts_per_rev) x 1000 mm/s, often tens of mm/s. The raw speed is badly
  quantized, which is why DSP-D designs a low-pass decimating filter from 1000 Hz to the PID's 100 Hz.
  Until the designed filter exists, use the 10 ms count difference (a 10-point moving average).
- PID per wheel at 10 ms (DRV-3), output duty in [-1, 1] -> sign = direction pins, |duty| = PWM.
  - Add a feed-forward term `duty_ff = v_set / v_at_full_duty` (measure v_at_full_duty at pack voltage).
    The PID then only corrects the error, and it starts faster.
  - Anti-windup: stop integrating while the output is saturated. Reset the integrator on mode 0 and STOP.
  - Kd is usually 0: the derivative of a quantized speed is noise.
- Tuning: wheels up, step the setpoint 0 -> 200 mm/s, log the filtered speed at 100 Hz over USB, and plot.
  Raise Kp until it reaches ~70 % quickly without ringing, then add Ki to remove the steady error.
  Write the period and gains on the slides (Section 10.1).
- DRV-5: wheels up, each wheel's speed averaged over 1 s within 5 % of 200 mm/s (190-210).
  Report the mean and spread of several 1 s windows.

### Odometry (DRV-4)

Integrate from **raw counts** at the 10 ms step. Counts are exact. A filtered speed would add delay.
```
dL = dcountL * mm_per_count_L      dR = dcountR * mm_per_count_R
ds = (dL + dR) / 2                 dth = (dR - dL) / B            // rad, CCW positive
x += ds * cosf(th + dth/2)         y += ds * sinf(th + dth/2)     th = wrap(th + dth)
```
- x ahead at the start, y to the left, heading CCW positive (contract 4.3). Left and right wheels spin
  opposite ways for the same direction of travel, so fix the sign of one encoder in software.
- Keep x, y, th in float. Send rounded int16 mm and int16 0.01 deg (`rc_deg_to_cdeg`, wraps to [-180, 180)).
- Check: push the robot 1 m along a tape (x ~ 1000, y ~ 0), then turn it 4 x 90 deg by hand (h returns to ~0).

### Optional modes 2 and 3 (OPT-2)

Closed loop on odometry. Move: ramp the speed up and down, steer to hold the start heading, finish when the
distance is reached and report state 2. Turn: equal and opposite wheel speeds, slow down near the
target angle, finish with state 2. Targets: 1000 mm within 20 mm of the tape and 50 mm of the line;
four 90 deg turns end within 10 deg.

## Bench tests (DRV-1..6), run against `can_stub`

| ID | Test | Pass |
|---|---|---|
| DRV-2 | counts per wheel rev, 10-rev method, both directions | stated, consistent |
| DRV-3 | code review: PID every 10 ms from the DSP-D filtered speed | timer/periodic task |
| DRV-4 | ODOM every 50 ms (timestamp the frames on the stub); push-along-tape check | 50 ms +/- jitter stated |
| DRV-5 | wheels up, 200 mm/s, 1 s averages | within 5 % |
| DRV-6 | stop the stub's DRIVE_CMD, measure last frame -> wheels stopped (log, or scope on PWM + encoder) | <= 300 ms |

Safety (spec Section 9): first motor runs with the wheels off the floor. Measure the encoder outputs before
connecting them. Keep VM under 13.5 V (a 3S pack is 12.6 V full). The driver gets hot.
