---
name: lidar-deliverables
description: Group 2's detailed deliverables, demonstration and grading guide (prefer it over the all-groups robot-deliverables for group 2) for the room-mapping robot final project (spec Section 10, due Saturday 5 December 2026) — the specification sheet (a pre-filled template with every LID, SYS, DSP-L and CAO-L row, its target and test method), the as-built schematic of the lidar interface board and Nucleo wiring, the slide outline (threads with priorities and deadlines, spin PID period and gains, spec vs measurements, DSP, CAO, one problem solved), the bench and joined-robot demo checklist, likely oral questions per course, and a countdown plan. Every requirement row of all groups is in robot-deliverables/references/requirements.md. Use this skill whenever the user asks what group 2 must submit or demonstrate, wants the spec sheet, a test table, slides, a report section or a schematic review, asks what a requirement ID means or how they are graded, or what to prepare for the demo or the questions — even if they just say "what's left to do" or "make our spec sheet".
---

# Group 2 deliverables, demo and grading (spec Section 10)

**Deadline: Saturday 5 December 2026**, the day of the presentations and the demonstration. Group 2 submits
its **schematic, source code (F446 firmware + any laptop scripts), specification sheet and slides**. The spec
recommends AI tools, but any student may be asked to explain any part, so explain the reasoning to the group,
not just the result.

All requirement rows (every group, condensed): `.claude/skills/robot-deliverables/references/requirements.md`. Quote the PDF
(`docs/project-2026-overview.pdf`) when exact wording matters.

## 1. Specification sheet

Start from **`assets/spec-sheet-group2.md`**. It already lists every row group 2 is graded on, with its target and a
test method, in the three parts the spec asks for: **ES** (Table 8 LID-1..9 + SYS-1/2/5/6/7 + the SYS-10 numbers),
**DSP** (DSP-L) and **CAO** (CAO-L). Rules:
- Every measured value carries its spread and n, and the conditions (distance, room, clock, `-O` level).
- Values marked "stated" in the spec (the PID period, the zero-reading rule, the thresholds) are the group's to choose and then measure.
- Failed rows stay on the sheet with the reason. Optional rows (OPT-4, OPT-7, OPT-10) only after every required row passes.
- When the user wants the sheet as a file or a shared doc, use the session's document or spreadsheet tools, built from the template.

Tools that produce the numbers: `lidar-f446/scripts/scan_viewer.py` (live and recorded scans, front/ROOM check),
`lds_packets.py` (checksum stats, synthetic streams), `check_scan_proc.py` (C vs Python),
`robot-dsp/scripts/scan_xcorr.py` (DSP-L), `robot-cao/scripts/cao_stats.py` (CAO tables).

## 2. Schematic (as built)

"Every board, part, and connector, with pin names and numbers, as built. A photograph or breadboard view is not a schematic."
- [ ] Nucleo-F446RE: every pin used, with its STM32 name and its header position (e.g. PA10 = CN9 D2 / USART1_RX;
      CAN1 TX/RX pins; the motor PWM pin with its timer channel; E5V CN7-6; GND). JP5 position noted, and JP1 removed on E5V.
- [ ] Lidar wiring: our LDS02RR's pads `+ - V G T` (MOT+, MOT-, VCC, GND, TX) to J2 pins 1-5, and how they were
      confirmed (the multimeter readings: `+` to `-` ohms, `-` to `G` open, `V` to `G` no short, `T` idling high).
- [ ] Motor switch: the MOSFET part number, flyback diode, gate resistor, gate pull-down (2.2 kohm, and why: PB4's
      JTAG pull-up in reset), bulk capacitor (values).
- [ ] TX level: 3.3 V measured, direct to the RX pin (or the level shifting used).
- [ ] SN65HVD230 module: 3.3 V, D/R to CAN TX/RX, Rs pin, **120 ohm fitted or removed** (SYS-7).
- [ ] Labeled power connector (5 V, GND) and CAN connector (CANH, CANL, GND) (SYS-6).
- [ ] Matches the hardware on the day: the grader checks "schematic and code match what was built".
KiCad is the natural tool: ours is `group2-lidar/schematic/kicad/group2_lidar.kicad_pro` (rev C, with the HTML sheet
drawn from `make_schematic.py`; keep the two in step or submit only the KiCad PDF). Maker's Pet's schematic is a
reference only. LID-1 requires your own board.

## 3. Slides

1. The subsystem in one picture: lidar -> interface board -> F446 -> CAN. Frames sent (LIDAR_STATUS, SCAN_DATA,
   SCAN_END, ROOM) and received (SCAN_CMD, ODOM).
2. **Threads:** lidar_rx, spin, status, scan, plus the ISRs: priority, period/trigger, deadline (hard or soft), queues and mutexes (SYS-1).
3. **Spin PID:** period and gains, the start-from-standstill strategy, an RPM-vs-time plot (LID-2).
4. **Specification against measurements:** the ES table, highlights and any fails.
5. **DSP:** definition, r(t) plots with secondary peaks, F446 vs NumPy, protractor accuracy, lidar vs ODOM turns.
6. **CAO:** interrupt per byte vs DMA (cycles, share), time budget, the choice settled (design, buffer, priorities), Amdahl, Flynn.
7. **One problem met and how it was solved:** a real one, with evidence (e.g. pin order, checksum failures, reversed scan direction).

## 4. Demonstration checklist (Section 10.2)

- [ ] **Alone on the bench:** bench supply through the power connector, `can_stub` on the bus (both ends terminated),
      running the spec-sheet tests: spin-up to 300 RPM, SCAN_CMD -> 120 + END + ROOM, front distance at a taped box,
      live scan on the laptop.
- [ ] **Joined robot:** maps a room or hallway under the remote. Width and length checked against the tape. **The lidar's turns
      against ODOM's** (our DSP-L output is shown here).
- [ ] **F446 unplugged from the bus** -> the dashboard shows the lidar offline within 1 s (group 3 shows it; our part is that
      LIDAR_STATUS really stops).
- [ ] A subsystem that fails is replaced by its stub. If ours fails, group 3's robot node must cope, so tell them our state values.
- [ ] Bring: tape measure, protractor, a box target, spare lidar cable, USB cable, the laptop with the scripts, the charged pack (group 3).

## 5. Oral questions (one per course, per student)

- **ES:** Why DMA? What happens on a UART overrun? Why is the lidar's motor controlled by us, and what does the PID do
  before packets arrive? Why is the gate pull-down 2.2 kohm and not 10 kohm (PB4 is NJTRST with a pull-up in reset)?
  What does D1 do when Q1 turns off? Why 120 ohm only at the bus ends, and what do you measure? How does the F446 avoid starving
  LIDAR_STATUS during the 122-frame burst (ID priority, mailboxes)? How is the scan direction fixed (LID-5)?
- **DSP:** Define r(t). Why remove the means, and why normalize? Why `j + t`? Why is there a second peak, and why search only
  +/-30 deg around ODOM? How are zeros handled? Why does translation hurt? How could you get better than 1 deg?
- **CAO:** Cycles per byte with an interrupt, and where they go (entry, stacking, handler). Share at 9,900 B/s. Why DMA is cheaper.
  How the buffer size follows from the budget. The Amdahl prediction vs the measurement. Flynn class of the F446 and of the robot, and why.

## 6. Countdown from 23 Nov 2026 (12 days)

| By | Group 2 milestone |
|---|---|
| Wed 25 Nov | Lidar pins identified and measured; schematic draft; CubeMX project with RTOS, USART DMA, CAN, PWM; CAN talking to can_stub (loopback first) |
| Sat 28 Nov | Packets parsed (synthetic stream, then real); spin PID at 300 RPM from standstill (LID-2); LIDAR_STATUS with front distance; SYS-10 numbers sent |
| Tue 1 Dec | SCAN_CMD -> SCAN_DATA/END/ROOM (LID-4); scan direction fixed (LID-5); DSP-L pairs recorded; `scan_turn` on the F446 matches NumPy; CAO measurements done |
| Thu 3 Dec | LID-9 against tape; joined-robot run with groups 1 and 3; spec sheet filled; slides drafted |
| Fri 4 Dec | Freeze: final schematic matches the hardware; rehearse the demo and the questions |
| Sat 5 Dec | Demonstration and presentation |
