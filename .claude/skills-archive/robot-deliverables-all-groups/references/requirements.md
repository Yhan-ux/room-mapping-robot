# All requirement rows (from project-2026-overview.pdf, condensed)

Use the IDs exactly as written. If wording matters (grading), quote the PDF.

## System (Table 3)
| ID | Requirement | Verified by |
|---|---|---|
| SYS-1 | Each controller (drive ESP32, F446, robot node) runs >= 2 RTOS tasks with stated priorities and deadlines (hard or soft); data shared via queues or mutex-guarded data. CMSIS-RTOS v2 on F446, ESP-IDF FreeRTOS on ESP32s | Code, slides |
| SYS-2 | Every PID loop runs at a fixed, stated period, from a timer or periodic task | Code |
| SYS-3 | A stop never waits on Wi-Fi or the broker; wheels stop by themselves when commands stop | Bench |
| SYS-4 | Robot node is the only link to the broker; last will offline on robot/power/status; publishes online, retained, once connected | Bench |
| SYS-5 | Each subsystem passes its tests alone, against the supplied stubs | Bench |
| SYS-6 | Two labeled connectors per subsystem: power, and CAN (CANH, CANL, GND); bench supply feeds the same power connector | Inspection |
| SYS-7 | CAN terminated 120 ohm at its two ends only; ~60 ohm CANH-CANL power off | Inspection |
| SYS-8 | Runs from its pack alone; pack feeds motor driver and a 5 V rail for every board and the lidar; grounds joined | Robot |
| SYS-9 | Chassis carries all three, turns in place about the lidar axis; lidar above everything, clear view; front edge < 300 mm and sides < 200 mm from the lidar axis | Inspection, floor |
| SYS-10 | Groups share numbers: 2 & 3 give 1 size, mass, holes; 1 & 2 give 3 motor voltage and stall current, motor PWM frequency, each board's and the lidar's current | Spec sheet |

## Drive and odometry (Table 7)
| DRV-1 | Chassis of SYS-9 with mounting for groups 2 and 3 | Inspection |
|---|---|---|
| DRV-2 | Two gearmotors through the TB6612FNG; counts per wheel revolution measured | Bench |
| DRV-3 | PID per wheel every 10 ms holds the commanded speed, from DSP-D's filtered speed | Code, bench |
| DRV-4 | Position and heading from encoders, sent in ODOM every 50 ms | Bench |
| DRV-5 | Wheels up, each wheel's speed averaged over 1 s within 5 % of 200 mm/s | Bench |
| DRV-6 | Wheels stop within 300 ms of the last DRIVE_CMD | Bench |

## Lidar and measurement (Table 8)
| LID-1 | Own interface board (none bought) connects lidar to F446 and lets F446 drive the motor by PWM; pins identified before power | Inspection |
|---|---|---|
| LID-2 | PID holds 300 RPM within 10 RPM, starting from standstill with no packets yet | Bench |
| LID-3 | UART reception by DMA; packets found by start byte; failed checksums dropped | Code, bench |
| LID-4 | On SCAN_CMD, one revolution in SCAN_DATA, then SCAN_END and ROOM | Bench |
| LID-5 | Reading i lies i degrees CCW from the robot front | Bench |
| LID-6 | Front distance (4.3) in every LIDAR_STATUS | Bench |
| LID-7 | Angle turned since previous scan (DSP-L) in SCAN_END; wall distances, length, width (4.3) in ROOM | Bench |
| LID-8 | Mast holding the lidar per SYS-9, with its own base for the bench | Inspection |
| LID-9 | Readings 0/90/180/270 to walls at ~1 and ~2 m, and room length/width square to walls, within 50 mm or 2 % (larger); live scan shown | Bench |

## Power, remote and dashboard (Table 9)
| PWR-1 | 18650 pack + protection board, fuse in + lead, switch after fuse; full charge under 13.5 V; 5 V rail for boards and lidar; sized from SYS-10 | Inspection |
|---|---|---|
| PWR-2 | Robot node measures pack and rail on ADC1, filtered per DSP-P, sends POWER | Bench |
| PWR-3 | Robot node runs the modes, sends SCAN_CMD on scan, stop button sends STOP, publishes ODOM, each scan, each node's status | Bench |
| PWR-4 | Remote sends manual drive, scan, stop; publishes offline itself before the program closes | Bench |
| PWR-5 | Dashboard draws scans as the map at each scan's pose, shows each scan's width and length and each node's status (drive/lidar unknown while robot node offline) | Bench |
| PWR-6 | 5 V rail within 4.75-5.25 V under a stated load | Bench |
| PWR-7 | Reported pack and rail voltages within 5 % of a multimeter | Bench |
| PWR-8 | Battery life, full to low, at total current, predicted from cell capacity | Spec sheet |
| PWR-9 | Every remote command appears in an MQTT client and DRIVE_CMD follows on a CAN stub; laptop Wi-Fi off while driving -> mode 0 within 500 ms | Bench |
| PWR-10 | Time from stop button to STOP frame: stated (CAO-P) | Bench |
| PWR-11 | Against CAN stub: odom follows ODOM; each scan published whole with pose at SCAN_CMD, one with a frame withheld is not; each node offline within 1 s of its frames stopping | Bench |

## DSP (Tables 11-14)
| DSP-1 | Signal recorded from the board at a stated rate, analyzed in Python |
|---|---|
| DSP-2 | Real-time steps on the board as samples arrive, float, in the task using the output; rest in Python; report says which |
| DSP-3 | Each design starts from a stated spec: band kept, band removed and by how much, delay accepted |
| DSP-4 | Board output matches SciPy/NumPy on a recorded input within tolerance |
| DSP-5 | Report: records, plots, spec, design, comparison, effect on robot, board + Python code, theory |
| DSP-D-1 | Record of one wheel's 1 ms count differences at 200 mm/s, >= 10 s, beside the 10 ms count speed |
| DSP-D-2 | Decimation filter (FIR or IIR) 1000 Hz -> PID rate, stopband edge <= 50 Hz, stated attenuation and delay |
| DSP-D-3 | Runs on drive ESP32, feeds PID; matches lfilter within 0.01 mm/s |
| DSP-L-1 | Scan pairs before/after a turn of one angle 10-90 deg each way (protractor), and one pair with no turn |
| DSP-L-2 | Python: normalized circular cross-correlation coefficient, means removed, every shift: plotted with peak, height, other peaks |
| DSP-L-3 | F446 computes it after each scan within 30 deg of ODOM's turn, sends turn and corr in SCAN_END; turn = NumPy's, corr within 0.001; handling of 0 readings stated |
| DSP-L-4 | Turn within 3 deg of protractor; on the robot each turn reported beside ODOM's |
| DSP-P-1 | Decimation filter from a stated rate to 10 Hz on robot node; matches lfilter within 1 mV; SD of pack reading, load off, before/after |
| DSP-P-2 | Low and critical states on filtered voltage, each with stated hysteresis; a load step alone does not change state |

## CAO (Tables 16-19)
| CAO-1 | Time from a hardware counter: DWT on F446; esp_cpu_get_cycle_count() or esp_timer_get_time() on ESP32 |
|---|---|
| CAO-2 | Each case >= 10 times, mean and spread; compared cases differ in one thing; clock and optimization level stated |
| CAO-3 | Time budget of own tasks and handlers: rate, time, share; one per core on ESP32 |
| CAO-4 | Amdahl on one part: predicted overall speedup, then change made and measured, or shown not worth making |
| CAO-5 | Processor and robot placed in Flynn's taxonomy, with reason |
| CAO-6 | Report: each measurement, budget, Amdahl prediction, choice settled, measuring code, explanation from processor design |
| CAO-D-1 | Cycles of speed-filter step and control step, float and double, against 1 ms and 10 ms periods |
| CAO-D-2 | Amdahl on control step's largest part made twice as fast: predicted speedup and margin, decision; re-measured if made |
| CAO-L-1 | One interrupt per byte: cycles per byte, entry included, and share of processor at 9,900 B/s |
| CAO-L-2 | Same by DMA, with the interrupts the design uses |
| CAO-L-3 | Time budget, and from it reception design, buffer sizes, interrupt priorities |
| CAO-P-1 | Stop path from button handler's first instruction to driver's report that STOP was sent: first press after reset, and a press during telemetry >= 10 s after the last |
| CAO-P-2 | Path split into handler, task wake, send; Amdahl on the largest part x2: predicted gain and decision |
| CAO-P-3 | Budget per core; stop path's core and priority beside Wi-Fi (23, core 0); PWR-10 = longest time so placed |

## Optional (Table 20): only after the required rows are met
OPT-1 auto mode (robot) · OPT-2 DRIVE_CMD modes 2/3 (drive) · OPT-3 pack current rest/200 mm/s/stall ·
OPT-4 checksum failure share and lidar + F446 current · OPT-5 rail ripple, measured battery life, map from recorded files ·
OPT-6 drive spectrum with folded lines and the 10-point moving average response · OPT-7 corrected heading hc ·
OPT-8 divider ripple folding and RC low-pass · OPT-9 instructions and CPI of a short function ·
OPT-10 overruns per design under full load · OPT-11 stop path in IRAM: cache blocks and gain against Amdahl
