---
name: robot-deliverables
description: Deliverables, demo and grading for the room-mapping robot final project (spec Section 10, due Saturday 5 December 2026). Covers the specification sheet in its three parts (ES rows with target, method, measured value with spread and pass/fail; DSP; CAO), the as-built schematic checklist, the slide outline (tasks with priorities and deadlines, PID period and gains, spec vs measurements, DSP, CAO, one problem solved), the bench and joined-robot demonstration checklist, likely oral questions per course, and a countdown plan. Also holds every requirement row (SYS, DRV, LID, PWR, DSP, CAO, OPT) in references/requirements.md. Use this skill whenever the user asks what they must submit or demonstrate, wants a spec sheet, test table, slide deck, report section or schematic review for this project, asks what a requirement ID means, how they will be graded, or what to prepare for the demo or questions — even if they just say "what's left to do" or "make our spec sheet". For group 2, lidar-deliverables has a pre-filled spec sheet and more detail.
---

# Deliverables, demo and grading (spec Section 10)

**Deadline: Saturday 5 December 2026**, the day of the presentations and the demonstration. Each
group submits its **schematic, source code, specification sheet and slides** by then. The spec says AI tools are
recommended, but students may be asked to explain any part, so make sure the group understands
whatever you write for them: explain the reasoning, not just the result.

All requirement rows, condensed: `references/requirements.md`. Quote the PDF
(`docs/project-2026-overview.pdf`) when exact wording matters.

## 1. Specification sheet: three parts

**ES (Embedded Systems):** one row per requirement of the group's table (Table 7 DRV, 8 LID or 9 PWR), plus
the SYS rows the group shows (SYS-1, -2, -3, -5, -6, -7 and the SYS-10 numbers exchanged):

| ID | Target | Test method | Measured (mean +/- spread, n) | Pass/Fail |
|---|---|---|---|---|
| DRV-5 | each wheel 200 mm/s +/- 5 % over 1 s | wheels up, DRIVE_CMD mode 1 a=b=200 from can_stub, 10 x 1 s averages from logged filtered speed | L 201.8 +/- 1.9, R 198.7 +/- 2.4 mm/s (n = 10) | Pass |

Rules: every value marked "stated" in the spec is the group's to choose, then measure (e.g. PWR-6's load,
PWR-10's time). A measured value always carries its spread and n. Fail rows stay on the sheet with the reason.
Record the SYS-10 numbers given and received, with their source.

**DSP part:** for each step, the specification (band kept, band removed and by how much, delay accepted), the design and its
achieved numbers (from `robot-dsp/scripts/design_decimator.py`), the board-vs-Python comparison result and tolerance,
and the effect on the robot in numbers.

**CAO part:** the measurement table (case, n, mean, sd, min, max, clock, optimization level), the time budget per core,
the Amdahl prediction against the result, the choice settled, and Flynn. `robot-cao/scripts/cao_stats.py` prints these tables.

Produce the sheet in whatever format the user wants (a shared doc, a spreadsheet, Word). Use the session's
document or spreadsheet tools rather than plain text when they ask for a file.

## 2. Schematic (as built)

"Every board, part, and connector, with pin names and numbers, as built. A photograph or breadboard view is not a
schematic." Checklist:
- [ ] Every board as a symbol with the pins actually used: name **and** number/header position (ESP32 GPIO and DevKitC
      header pin; Nucleo Arduino/morpho pin and STM32 port pin).
- [ ] Power connector and CAN connector (CANH, CANL, GND), labeled as on the hardware (SYS-6).
- [ ] SN65HVD230 module with Rs, the 120 ohm resistor fitted or removed (SYS-7), and the 3.3 V supply.
- [ ] Group 1: TB6612FNG carrier pins, motors, encoder wiring with supply and any level shifting, STBY handling.
- [ ] Group 2: lidar connector with the identified pinout and version, MOSFET, flyback diode, gate resistors, bulk cap, PWM pin, UART RX pin, Nucleo power (E5V/JP5).
- [ ] Group 3: cells, protection board, fuse rating, switch, buck converter, dividers with values, ADC pins, stop button, all grounds joined.
- [ ] Matches the wiring on the day: the grader checks "schematic and code match what was built".
KiCad is the natural tool. Hand-drawn is acceptable only if it is complete and legible.

## 3. Slides (Section 10.1)

1. The subsystem in one picture: boards, connectors, frames sent and received.
2. **Tasks:** table of each task/ISR with priority, period or trigger, deadline (hard or soft), core (ESP32), and how they share data (SYS-1).
3. **Control:** the PID period and gains, and how they were tuned (step-response plot).
4. **Specification against measurements:** the ES table, highlights and fails.
5. **DSP:** spec, design, response plot, board vs Python, effect on the robot.
6. **CAO:** measurements, budget, Amdahl prediction vs result, choice settled, Flynn.
7. **One problem met and how it was solved:** a real one, with evidence.
Make a deck with the session's slide tooling when asked.

## 4. Demonstration (Section 10.2) checklist

- [ ] Each subsystem alone on a bench supply through its power connector, against its stubs, running the spec-sheet tests (bring the commands ready to paste).
- [ ] Joined robot maps a room or hallway under the remote. Width and length checked against a tape. Lidar turns against ODOM's.
- [ ] Wi-Fi switched off while driving -> the robot stops.
- [ ] F446 unplugged from the bus -> dashboard shows the lidar offline within 1 s.
- [ ] Robot node switched off -> dashboard shows it offline within 15 s (1.5 x the 10 s keepalive).
- [ ] A subsystem that fails on the day is replaced by its stub. Have `can_stub` and `tools/mqtt_stub.py` ready.
- [ ] Charged pack, spare fuse, tape measure, protractor, laptop with Mosquitto config, the network to use (hotspot), USB cables.

## 5. Oral questions: one per course, per student

Prepare each member to answer for the whole subsystem, for example:
- ES: why this task priority? What happens if DRIVE_CMD stops / the broker drops / a CAN frame is lost? How is SYS-3 guaranteed? Why 120 ohm at the ends only?
- DSP: why this stopband edge (the new Nyquist)? What delay does the filter add, and why is it acceptable? Where does this line fold? Why does the correlation have a second peak? How are zero readings handled?
- CAO: why is double slower on this processor? What does Amdahl predict, and why didn't you make the change? Where is the time in the stop path? Why does the first run take longer (cache / flash wait states)? Flynn class and why.

## 6. Countdown from 23 Nov 2026 (12 days)

| By | Milestone |
|---|---|
| Wed 25 Nov | SYS-10 numbers exchanged; pins chosen; schematic draft; each board talks CAN to `can_stub` |
| Sat 28 Nov | Core function passes on the bench alone (DRV-5/6, LID-2/4, PWR-9/11); DSP recordings made |
| Tue 1 Dec | Joined robot first run; DSP on board matches Python; CAO measurements done |
| Thu 3 Dec | Mapping run against a tape; spec sheet filled with measured values; slides drafted |
| Fri 4 Dec | Freeze: rehearse the demo and the questions, charge the pack, final schematic matches the hardware |
| Sat 5 Dec | Demonstration and presentation |

Optional requirements (Table 20) only after every required row passes.
