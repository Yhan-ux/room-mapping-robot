---
name: lidar-f446
description: Group 2 of the room-mapping robot. Covers the Nucleo-F446RE + LDS02RR lidar subsystem — the self-designed interface board (identifying the lidar's pins, MOSFET motor switch, connectors, Nucleo power), STM32CubeMX/HAL setup with CMSIS-RTOS2 (FreeRTOS), UART reception by circular DMA with packet sync and the XV-11 checksum, the 300 RPM spin PID from standstill, assembling a revolution into 360 readings ordered CCW from the robot front, front distance and LIDAR_STATUS, the SCAN_CMD -> 120 SCAN_DATA + SCAN_END + ROOM burst on bxCAN, the DWT cycle counter, reference C for front distance/ROOM/turn, and a live scan viewer. Use this skill whenever the user works on the STM32/Nucleo, CubeMX/CubeIDE, HAL UART/DMA/CAN/timers, CMSIS-RTOS2 threads or queues, the LDS02RR packets, lidar RPM control, scan ordering, front distance, ROOM length/width, or LID-1..LID-9 — even if they just say "the lidar", "the STM", or "packets are garbage".
---

# Lidar and measurement (group 2)

The group delivers (spec Tables 1, 8, 13, 18): the lidar mast, a **self-designed** interface
board (no bought adapter, LID-1), and F446 firmware that spins the lidar at 300 RPM, receives it
by DMA, sends LIDAR_STATUS, and answers SCAN_CMD with the scan, SCAN_END and ROOM. Plus the DSP
part (turn angle by circular cross-correlation, `lidar-dsp`) and the CAO part (interrupt-per-byte
vs DMA, `lidar-cao`). Frame layouts and geometry: `robot-contract` (use `robot_can.h`, and
`scan_geometry.py` as the reference for front distance and ROOM).

Detailed references in this skill:
- `references/stm32-hal.md`: CubeMX settings, CMSIS-RTOS2, bxCAN init/filter/TX/RX, UART
  ReceiveToIdle DMA, interrupt-per-byte variant, timer PWM, DWT. Read it before writing HAL code.
- `references/lds02rr.md`: packet format, checksum (C code), parser state machine, angle
  mapping, motor and interface board, spin PID.
- `assets/scan_proc.h`: reference C for the F446's scan maths: front distance (LID-6), wall
  medians and ROOM (LID-7), and the DSP-L turn/corr search (DSP-L-3), all in float, no allocation.
  Copy it into the CubeIDE project or use it to check your own version.
- `scripts/check_scan_proc.py`: compiles `scan_proc.h` (or `--header yours.h`) with gcc on the
  laptop and compares it with the Python references on synthetic rooms, rotations, noise and
  dropouts (`--scans rec.jsonl` adds real recordings). Currently PASS: turn identical, corr within
  1e-6 against the 0.001 tolerance. Re-run it after every change to the scan maths.
- `scripts/scan_viewer.py`: the **live scan** for LID-9. It reads the JSON scan lines the F446 prints on
  the VCP, draws them (front up), recomputes front/length/width with the reference and flags any
  difference from the F446's numbers, and `--record` saves scans to JSONL for DSP-L-1.
- `scripts/lds_packets.py`: decode a raw byte capture (packet count, checksum failures, RPM),
  or **generate a synthetic LDS02RR stream** (file or COM port at real-time rate) from a room of
  known size. Use it to test the parser before the lidar is wired.

## Bench setup for this group (SYS-5)

- The F446 is tested alone against **`can_stub`**: course-supplied ESP-IDF firmware on a spare ESP32 with its
  own SN65HVD230. It plays the robot node (SCAN_CMD) and the drive (ODOM), and prints what it receives. To build
  and flash it, see the `esp32-idf` skill (PowerShell + `idf.py`).
- **A two-node bench bus has two ends, so both transceivers keep their 120 ohm resistor** (~60 ohm measured).
  On the robot the F446 is likely a middle node: remove its resistor then, and measure again (SYS-7).
- Debug output over the VCP (USART2), one JSON line per scan, read by `scan_viewer.py`:
  `{"seq":3,"h":0,"rpm":300.2,"front":2800,"length":4006,"width":3004,"turn":0,"corr":0.9876,"d":[...360]}`
  It is ~2 KB per line, so print one per SCAN_CMD or per second, or raise the VCP baud rate. Never print it
  from the rx thread.
- The bench has no ODOM, so `h` = 0, and for DSP-L-1 you turn the mast by hand on the protractor.
  Then pass the protractor angle as `--around` to `robot-dsp/scripts/scan_xcorr.py` (or send ODOM frames from
  can_stub with the heading you turned to, so the F446's own search window is exercised).

## Board facts (UM1724 and RM0390 in `docs/datasheets/`)

- STM32F446RET6: Cortex-M4F, up to 180 MHz, **single-precision** FPU (double is software), ART
  flash accelerator. With the CubeMX 180 MHz clock tree, APB1 = 45 MHz (CAN, USART2-5) and APB2 = 90 MHz (USART1/6).
- **USART2 (PA2/PA3) is the ST-LINK virtual COM port.** Keep it for logs and data recording
  (DSP-1). Put the lidar on another USART RX, e.g. USART1_RX on PA10 (Arduino D2) or USART6_RX on PC7 (D9).
  The lidar has TX only, so the F446 needs RX only.
- CAN1 pins: PA11/PA12 (morpho CN10) or PB8/PB9 (Arduino D15/D14). Confirm in the CubeMX pinout, then
  put the pin names and numbers on the schematic (Section 10.1).
- Power (UM1724 section 7.5): on the bench, USB (JP5 on U5V). On the robot, 5 V from the rail into **E5V (CN7
  pin 6, 4.75-5.25 V, 500 mA)** with **JP5 on E5V (pins 2-3) and JP1 removed** (UM1724 7.5.2). Never feed the rail
  into the +5V pin, which is an output.
  The course rule (spec Section 9) is to never power a board from the rail and USB at the same
  time. If you must attach USB while on E5V, follow UM1724's sequence (external power first, then USB).
- DWT->CYCCNT counts core clock cycles (CAO-1).

## Interface board (LID-1)

Use Maker's Pet's schematic (`LDS02RR-adapter-schematic-Makers-Pet.pdf`) as reference only. Design your own.
Group 2's design is in `group2-lidar/schematic/` (KiCad project in `kicad/`, rev C).
- Lidar signals: MOT+ (to +5 V), MOT- (to the MOSFET), VCC (+5 V), GND, TX (3.3 V level). **Group 2's LDS02RR**
  has five pads above its connector P1 on the bottom board, labelled on the silkscreen **`+ - V G T`** (MOT+, MOT-,
  VCC, GND, TX). One wire is soldered to each pad and the five go to J2 pins 1-5 in that order. Other LDS02RR
  versions bring the same signals out on a connector whose pin order differs (Maker's Pet's symbol shows two
  numberings, with GND twice), so never copy a pin order: confirm it on the unit itself.
- Confirm the pads with a multimeter, unpowered, before applying power (LID-1, Section 9): `+` to `-` reads a few
  ohms (the motor); `-` to `G` reads **open** (if MOT- were tied to GND inside, a low-side switch could not turn the
  motor off); `V` to `G` is not a short. Then put 5 V on `V` and `G` only: `T` idles high. Measure its level
  (expect 3.3 V) before connecting it to PA10. Never open the lidar: it holds a laser.
- Motor switch: a logic-level N-MOSFET low-side on MOT- (Si2302, as in the reference), driven by an
  F446 timer PWM pin at several kHz (PB4 = TIM3_CH1, 10 kHz), through a small gate resistor (100 ohm). Add a
  Schottky flyback diode across the motor (1N5819, cathode to +5 V) and a bulk capacitor on 5 V (the reference
  has 10 uF; measure the ripple at `V` with the motor running and go to 100 uF if it is more than about 0.2 V).
  The motor takes up to about 1 A at 5 V.
- **Gate pull-down: 2.2 kohm, not 10 kohm.** During reset, and until CubeMX's init sets PB4 to TIM3_CH1, PB4 is
  NJTRST with a 30-50 kohm internal pull-up (RM0390 7.3.1). Against 10 kohm that leaves the gate at 0.55-0.83 V,
  inside the Si2302's VGS(th) range of 0.40-0.85 V, so the motor can creep while the F446 is held in reset, being
  flashed, or halted by the debugger. 2.2 kohm keeps the gate below 0.25 V and loads PB4 with only ~1.4 mA when high.
  Check: lidar powered, hold the reset button B2: the gate reads under 0.3 V and the motor does not move.
  (On a PWM pin without a JTAG pull-up, ~10 kohm would be enough.)
- Connectors (SYS-6): a labeled power connector and a labeled CAN connector (CANH, CANL, GND).
  SN65HVD230 at 3.3 V. Remove its 120 ohm resistor unless this node is at an end of the bus (SYS-7).
- Give group 1 the mast and board size, mass and holes. Give group 3 the lidar and F446 currents (SYS-10).

## Firmware design (CMSIS-RTOS2 on FreeRTOS)

| Thread | Trigger / period | Priority | Work | Deadline |
|---|---|---|---|---|
| lidar_rx | thread flag from the UART RxEvent callback (DMA half / full / idle) | osPriorityHigh | copy new bytes out of the DMA ring, sync on 0xFA + index, checksum, decode packets into the revolution buffer, update the RPM | soft: must keep up with 450 packets/s |
| spin | `osDelayUntil`, fixed period (e.g. 20 ms) | osPriorityAboveNormal | RPM -> PID -> timer CCR; open-loop kick when no packets yet | stated period |
| status | `osDelayUntil` 100 ms | osPriorityNormal | front distance from the last full revolution; LIDAR_STATUS | 100 ms, soft |
| scan | message queue from the CAN RX callback (SCAN_CMD) | osPriorityBelowNormal | take the next complete revolution, reorder CCW-from-front, send 120 SCAN_DATA, compute turn/corr (DSP-L), SCAN_END, ROOM | soft |

Share the revolution buffer through a mutex, or double-buffer it (rx fills one, swaps a pointer under a mutex).
Store the latest ODOM heading from CAN (needed for ROOM, and for DSP-L's search window), and snapshot it at SCAN_CMD.

### Key behaviours

- **Spin PID (LID-2):** 300 RPM within 10 RPM, **starting from standstill when no packets arrive yet**.
  There is no speed feedback until the lidar spins fast enough to send packets, so start open-loop
  (a fixed kick duty) until valid packets arrive, then close the loop on the packet speed field (RPM x 64).
  Kaia.ai's library uses PI gains Kp = 3e-3, Ki = 1e-3 on a 0..1 duty with a 20 ms sample time, a reasonable start.
  LIDAR_STATUS reports speed in 0.1 RPM and state 0 spinning up / 1 ready (within tolerance) / 4 fault (no packets after a timeout).
- **Reception (LID-3):** circular DMA, find packets by the start byte, drop failed checksums,
  and resync from the next 0xFA after a failure, not 22 bytes later. Count failures (OPT-4).
- **Ordering (LID-5):** the LDS02RR's raw angle runs **clockwise** (`4*(index-0xA0)+j`). Contract reading
  i is i deg **counterclockwise** from the robot front, so `d[i] = raw[(front_offset - i) mod 360]`.
  Find `front_offset` (mounting) and confirm the direction on the bench: an object at the robot's front
  must appear at i ~ 0, and one on its left at i ~ 90.
- **Invalid readings -> 0** (flag bit 7 "invalid" or bit 6 "strength warning", or outside 150..6000 mm,
  or a missing packet).
- **Front distance (LID-6)** and **ROOM (LID-7)**: implement exactly Section 4.3 (median within +/-5 deg,
  swap length and width when the held heading is more than 45 deg from 0/180). `assets/scan_proc.h` does
  this. If you write your own, check it with `scripts/check_scan_proc.py --header yours.h`.
- **SCAN burst (LID-4):** blocks 0..119 (readings 3k..3k+2), then SCAN_END, then ROOM, all with the
  command's seq. bxCAN has 3 TX mailboxes, so wait for a free mailbox between frames, with a semaphore released in
  the TX-complete callback, or `osDelay(1)` polling. Set "Transmit FIFO priority" = Disable (priority by
  identifier), so a queued LIDAR_STATUS (0x280) leaves before SCAN_DATA (0x380).
- **DSP-L in SCAN_END:** turn (deg CCW) and corr x 10000 versus the previous scan, searched within
  +/-30 deg of ODOM's turn between the two SCAN_CMDs. Algorithm, zero handling and NumPy reference: the `lidar-dsp` skill.

## Bench tests (LID-1..9), against `can_stub` and the tape

| ID | How |
|---|---|
| LID-2 | log RPM at 10 Hz from standstill: time to ready, then mean and spread over 1 min, within 300 +/- 10 |
| LID-3 | code review plus the checksum-failure count; feed a corrupted synthetic stream (`lds_packets.py make --corrupt 0.05`) and confirm bad packets are dropped |
| LID-4 | `can_stub` sends SCAN_CMD and counts 120 + END + ROOM with the same seq |
| LID-5/6 | box at the front, then the left; check reading indices and front distance |
| LID-9 | robot square to walls at ~1 m and ~2 m: readings 0/90/180/270 and length/width vs tape within max(50 mm, 2 %). Live scan: `scan_viewer.py --port COMx --record lid9.jsonl` |

Write each with target, method, measured value with spread, and pass/fail on the spec sheet
(`lidar-deliverables`).
