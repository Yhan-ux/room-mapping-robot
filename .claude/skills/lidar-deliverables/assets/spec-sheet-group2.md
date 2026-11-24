# Specification sheet: Group 2, Lidar and Measurement (Nucleo-F446RE + LDS02RR)

Fill "Measured" with mean +/- spread (n), and the date/conditions. Keep failed rows, with the reason.
Clock: ___ MHz. Optimization: -O__. Firmware commit/date: ___.

## Part 1: ES (Table 8 + the SYS rows we show)

| ID | Target | Test method | Measured | Pass/Fail |
|---|---|---|---|---|
| LID-1 | Own interface board (none bought) connects the lidar to the F446; F446 drives the lidar motor by PWM; lidar pins identified before power | Inspection: board vs schematic; pin-identification notes (continuity, motor resistance, TX idle level measured ___ V) | | |
| LID-2 | 300 RPM +/- 10 RPM, starting from standstill with no packets | Log RPM at 10 Hz from power-on: time to ready; then 60 s at 300: mean +/- sd, min/max | | |
| LID-3 | UART RX by DMA; packets found by start byte; failed checksums dropped | Code review (circular DMA + RxEvent); checksum-failure count over 60 s; synthetic corrupted stream (`lds_packets.py make --corrupt 0.05`): bad packets dropped, rest decoded | | |
| LID-4 | On SCAN_CMD: 120 SCAN_DATA blocks, then SCAN_END, then ROOM, same seq | can_stub sends SCAN_CMD x10: frames counted, order and seq checked | | |
| LID-5 | Reading i at i deg CCW from the robot front | Box at front -> i ~ 0; at left -> i ~ 90; at back, right | | |
| LID-6 | Front distance (Section 4.3) in every LIDAR_STATUS | Box at ___ mm ahead (tape) and offset +/-150 mm: reported vs tape; vs `scan_geometry.py` on the same scan | | |
| LID-7 | Turn (DSP-L) in SCAN_END; wall distances, length, width (4.3) in ROOM | ROOM vs `scan_geometry.py` on recorded scans (+/- 1 mm); turn vs NumPy (see DSP part) | | |
| LID-8 | Mast holds the lidar per SYS-9 (above everything, clear view); own bench base | Inspection | | |
| LID-9 | Readings 0/90/180/270 at ~1 m and ~2 m, and room length/width square to walls, within max(50 mm, 2 %) of tape; live scan shown | Tape vs readings, n = 10 scans each; live view `scan_viewer.py` | | |
| SYS-1 | >= 2 CMSIS-RTOS2 threads with priorities and hard/soft deadlines; queues/mutexes | Code + slide table | | |
| SYS-2 | Spin PID at a fixed stated period (___ ms) from a periodic thread/timer | Code; measured period jitter | | |
| SYS-5 | Passes its tests alone against can_stub | Bench | | |
| SYS-6 | Labeled power connector and CAN connector (CANH, CANL, GND); bench supply through the same power connector | Inspection | | |
| SYS-7 | Termination: 120 ohm only at the bus ends (resistor on our transceiver: fitted / removed) | Ohmmeter CANH-CANL, power off: ___ ohm | | |

**SYS-10 numbers**
| Given to | Quantity | Value | How measured |
|---|---|---|---|
| Group 1 | mast + board size, mass, mounting holes | | |
| Group 3 | lidar current (motor + electronics), at 300 RPM | | bench supply, 5 V |
| Group 3 | F446 (Nucleo) + transceiver current | | |
| from Group 1 | (chassis mounting for the mast) | | |

## Part 2: DSP (Section 6, DSP-L)

- Specification: search +/-30 deg around ODOM's turn; resolution 1 deg; accuracy target 3 deg vs protractor; zero rule: ___;
  corr threshold trusted: ___; compute time allowed: ___ ms.
- Recordings (DSP-L-1): pairs at ___ deg CCW, ___ deg CW, and no turn (files: ___).

| Pair | Protractor (deg) | NumPy turn / corr | F446 turn / corr | Match (DSP-4) | Error vs protractor | ODOM turn (robot) |
|---|---|---|---|---|---|---|
| | | | | | | |

- Plots: r(t) for each pair, with peak, height and other peaks (DSP-L-2). Effect on the robot in numbers (DSP-L-4).

## Part 3: CAO (Section 7, CAO-L)

| Case | n | Mean cycles | SD | Min | Max | us | Share at 9,900 B/s |
|---|---|---|---|---|---|---|---|
| IT per byte (register handler, body) | | | | | | | |
| IT per byte (idle-counter share, entry incl.) | | | | | | | |
| DMA: per event + thread, per byte | | | | | | | |

- Time budget (CAO-3): table from `cao_stats.py budget`.
- Choice settled (CAO-L-3): design ___; buffer ___ bytes because ___; NVIC priorities ___.
- Amdahl (CAO-4): part ___ is p = ___; predicted S = ___; measured ___ / not made because ___.
- Flynn (CAO-5): F446 SISD (reason); robot MIMD, distributed memory (reason).
