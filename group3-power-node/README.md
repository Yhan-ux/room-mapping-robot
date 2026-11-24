# Group 3 · Power, Remote and Dashboard

You build **everything that powers the robot and everything that talks to the laptop**: the 18650 battery pack with
its protection, fuse and switch; the 5 V rail; the **robot node** ESP32 (the robot's only Wi-Fi/MQTT link, its modes,
its stop button, battery monitoring, and the sender of DRIVE_CMD, SCAN_CMD, STOP and POWER); and the **laptop dashboard**
(remote control, the map, room length and width, node status). You also do a **DSP part** (filter the battery
voltages) and a **CAO part** (time the stop path).

Deadline and demo: **Saturday 5 December 2026**. How to submit work: [`PR_GUIDE.md`](PR_GUIDE.md).
Spec: [`docs/project-2026-overview.pdf`](../docs/project-2026-overview.pdf) Tables 1, 9, 14, 19, Sections 4 and 9.

## Members

Fill in your main job in your first PR (see [`PR_GUIDE.md`](PR_GUIDE.md)).

| Name | GitHub username | Main job |
|---|---|---|
| Joshua Santonia | W4H-0324 | |
| Carl Justine Olavario | ceed-jay | |
| Ken Espera | KenEspera | |

A natural split: **power hardware** (pack, rail, dividers, battery life), **robot node** (modes, timeouts, scans, stop path,
Wi-Fi, last will, publishing), **dashboard**.

**Where you may make changes:** only `group3-power-node/` and `.claude/skills/power-node-dashboard/`. The *Folder guard*
check fails a PR that touches anything else. For a change elsewhere (the contract, root docs, `.gitignore`, another
group's folder), open an issue and a maintainer makes it. See [`PR_GUIDE.md`](PR_GUIDE.md).

## Status

Keep this current in your PRs.

| Date | Done | Next |
|---|---|---|
| 24 Nov | Guide and PR guide in the repository | Power numbers from groups 1 and 2; Mosquitto on the laptop; robot node Wi-Fi + MQTT with last will |

## Contents

1. [What you deliver](#1-what-you-deliver)
2. [Your requirements](#2-your-requirements)
3. [Your interfaces (CAN and MQTT)](#3-your-interfaces)
4. [Power design and the numbers you need (SYS-10)](#4-power-design)
5. [A starting pin plan for the robot node](#5-a-starting-pin-plan-for-the-robot-node)
6. [Step by step](#6-step-by-step)
7. [Robot node design (tasks, modes, timeouts, scans)](#7-robot-node-design)
8. [Dashboard design](#8-dashboard-design)
9. [DSP part (DSP-P)](#9-dsp-part-dsp-p)
10. [CAO part (CAO-P): the stop path](#10-cao-part-cao-p-the-stop-path)
11. [Bench tests for the spec sheet](#11-bench-tests-for-the-spec-sheet)
12. [Deliverables, demo and oral questions](#12-deliverables-demo-and-oral-questions)
13. [When something goes wrong](#13-when-something-goes-wrong)

## 1. What you deliver

| Item | Notes |
|---|---|
| Battery pack (PWR-1) | 18650 cells + protection board, **fuse** in the positive lead, **power switch** after the fuse; fully charged under the TB6612FNG's 13.5 V |
| 5 V rail (PWR-1, PWR-6) | for every board and the lidar; within 4.75-5.25 V under a stated load |
| Robot node ESP32 (ESP-IDF v6.1) | modes, stop button, DRIVE_CMD every 100 ms, SCAN_CMD, scan assembly, STOP rules, POWER, all MQTT publishing |
| Dashboard on the laptop (any language) | remote (manual, scan, stop), map of the scans at their poses, length and width, node status |
| DSP-P | decimation filter of the pack and rail voltages to 10 Hz; battery states with hysteresis |
| CAO-P | the stop path, button → STOP frame, measured and placed on a core and priority |
| Schematic, spec sheet, slides | see [section 12](#12-deliverables-demo-and-oral-questions) |

Code goes in `group3-power-node/robot_node/` (ESP-IDF project) and `group3-power-node/dashboard/` (create them in the
steps below). Evidence logs and plots go in `group3-power-node/logs/`.

## 2. Your requirements

| ID | Requirement | Verified by |
|---|---|---|
| PWR-1 | Pack of 18650 cells with a protection board, a fuse in its positive lead and a power switch after the fuse; fully charged, under 13.5 V. A 5 V rail for the boards and the lidar. Both sized from the SYS-10 numbers | Inspection |
| PWR-2 | The robot node measures the pack and the rail on ADC1 pins, filtered as DSP-P gives, and sends POWER | Bench |
| PWR-3 | The robot node runs the modes, sends SCAN_CMD on scan from the remote, has a stop button that sends STOP, and publishes ODOM, each scan and each node's status (Section 4) | Bench |
| PWR-4 | The dashboard's remote sends manual drive, scan and stop, and publishes offline itself before the program closes | Bench |
| PWR-5 | The dashboard draws the scans as the map at each scan's pose, shows each scan's width and length, and each node's status, the drive's and the lidar's as **unknown** while the robot node is offline | Bench |
| PWR-6 | The 5 V rail stays within 4.75-5.25 V under a stated load | Bench |
| PWR-7 | Reported pack and rail voltages agree with a multimeter within 5 % | Bench |
| PWR-8 | Battery life, full charge to the low state, at the robot's total current: predicted from the cells' capacity | Spec sheet |
| PWR-9 | Every remote command appears in an MQTT client, and DRIVE_CMD follows on a CAN stub. With the laptop's Wi-Fi off while driving, mode 0 follows within 500 ms | Bench |
| PWR-10 | Time from the stop button to the STOP frame: stated (CAO-P) | Bench |
| PWR-11 | Against the CAN stub: `robot/drive/odom` follows ODOM; each scan is published whole with the pose held at SCAN_CMD, and one with a frame withheld is not; each node's status goes offline within 1 s of its frames stopping | Bench |
| SYS-1..8 | Two or more tasks with stated priorities and deadlines (SYS-1); a stop never waits on Wi-Fi (SYS-3); the only broker link, last will offline, online retained (SYS-4); stubs (SYS-5); labeled connectors (SYS-6); termination (SYS-7); runs from the pack alone, grounds joined (SYS-8) | Code, bench, inspection |
| DSP-P-1, -2 | Decimation filter from a stated rate to 10 Hz on the robot node, matching `lfilter` within 1 mV; pack reading spread before and after; low and critical states with stated hysteresis that a load step alone does not change | Report |
| CAO-P-1..3 | Stop path time, first press after reset and a press during telemetry; split into handler / task wake / send with Amdahl; budget per core and the stop path's core and priority beside Wi-Fi (23, core 0) | Report |
| Optional | OPT-1 auto mode, OPT-4 pack current, OPT-5 rail ripple / battery life measured / map from a recorded file, OPT-8 ripple folding and RC filters, OPT-11 stop path in IRAM | after every required row passes |

All rows of all groups: [`.claude/skills/robot-deliverables/references/requirements.md`](../.claude/skills/robot-deliverables/references/requirements.md).

## 3. Your interfaces

### CAN (500 kbit/s, little-endian; use [`robot_can.h`](../.claude/skills/robot-contract/assets/robot_can.h))

| Direction | ID | Frame | Notes |
|---|---|---|---|
| send | 0x010 | STOP | reason 1 button, 2 remote, 3 battery critical, 4 wall ahead, 5 node silent; broker lost: agree a reason with the other groups |
| send | 0x100 | DRIVE_CMD every 100 ms | mode 0 hold, or mode 1 with a = left, b = right mm/s from the remote |
| send | 0x200 | SCAN_CMD | new scan seq; send mode 0 first |
| send | 0x300 | POWER every 1000 ms | pack mV, rail mV, state 0 ok / 1 low / 2 critical |
| receive | 0x180 | ODOM every 50 ms | pose and state from the drive (group 1) |
| receive | 0x280 | LIDAR_STATUS every 100 ms | speed, **front distance**, state (group 2) |
| receive | 0x380, 0x340, 0x360 | 120 x SCAN_DATA, SCAN_END, ROOM | one scan, all with your SCAN_CMD's seq (group 2) |

### MQTT (broker on the dashboard laptop, keepalive 10 s, JSON)

| Topic | Who publishes | QoS / timing | Payload |
|---|---|---|---|
| robot/power/status | robot node | 1, retained | `online` / `offline`; **last will `offline`** |
| robot/drive/status, robot/lidar/status | robot node | 1, retained | `online` while ODOM / LIDAR_STATUS arrive, `offline` after 500 ms without |
| robot/drive/odom | robot node | 0, every 200 ms | `{"x","y","h","state"}` |
| robot/lidar/scan | robot node | 1, each scan | `{"seq","x","y","h","rpm","d":[360],"turn","corr","length","width"}` (+ `"hc"`) |
| robot/power/telemetry | robot node | 0, every 1 s | `{"pack_mv","rail5_mv","state":"ok"/"low"/"critical"}` |
| robot/mode | robot node | 1, retained | `manual` / `auto` / `stopped` |
| robot/remote/status | dashboard | 1, retained | `online` / `offline`; last will `offline` |
| robot/remote/drive | dashboard | 0, every 100 ms while driving | `{"l": mm/s, "r": mm/s}` |
| robot/remote/cmd | dashboard | 1 (not retained) | `manual` / `scan` / `stop` (+ `auto` / `start`, OPT-1) |

Full contract and its timing rules: [`robot-contract`](../.claude/skills/robot-contract/SKILL.md). Run
`python tools/mqtt_stub.py --show` to print one example of every payload.

## 4. Power design

- **Series count:** the TB6612FNG's motor supply is at most 13.5 V. A full Li-ion cell is 4.2 V, so **3S (12.6 V full)** is
  the only series count that fits. 4S (16.8 V) would destroy the driver. Use 3S2P for more capacity if needed.
- **Order on the positive lead:** protection board → **fuse** → **power switch** → loads.
- **Fuse:** above the normal peak (both motors accelerating plus the rail), below the protection board's and the wiring's
  ratings. Group 1's stall current decides it. Check the protection board's continuous and over-current ratings too.
- **5 V rail:** a **buck converter**, not a linear regulator (12.6 V → 5 V at 1.5 A would burn ~11 W in a linear part).
  Load = lidar motor (up to ~1 A) + lidar electronics + Nucleo + two ESP32 (Wi-Fi peaks of a few hundred mA) + transceivers.
  Add margin; state the load you test PWR-6 at.
- **Feeding the boards:** ESP32 DevKitC on its 5V pin; Nucleo on **E5V with jumper JP5 on E5V**. **Never rail and USB at the
  same time.** All grounds joined: pack -, driver, rail, CAN GND (SYS-8).
- **Dividers to ADC1** (12 dB attenuation, calibrated range ~150-2450 mV): scale the highest voltage to ~2.2-2.4 V.
  Pack: 13.5 V x k ≤ 2.4 V → k ≈ 0.17 (e.g. 100 kΩ / 20 kΩ). Rail: 5.25 V x k ≤ 2.4 V → k ≈ 0.45 (e.g. 22 kΩ / 18 kΩ).
  Measure each real ratio with a multimeter and use it in code (PWR-7). 100 nF at each ADC pin.
- **Battery states** on the *filtered* pack voltage: starting points for 3S Li-ion are low below ~10.5 V (3.5 V/cell),
  critical below ~9.9 V (3.3 V/cell), with 0.2-0.3 V hysteresis. Measure the sag at a motor start, then adjust and state.

Numbers you need (fill in as they arrive, with the source):

| Number | From | Value | Source |
|---|---|---|---|
| Motor voltage and stall current per motor | group 1 | | |
| Motor PWM frequency | group 1 | | |
| Drive board current | group 1 | | |
| Lidar current while spinning; Nucleo current | group 2 | | |
| Robot node current (Wi-Fi on), measured | you | | |
| Total → fuse rating, rail rating, battery life | you | | |
| Pack, robot node, stop button: size, mass, mounting holes | you → group 1 | | |

## 5. A starting pin plan for the robot node

Safe pins on the DevKitC; change them if needed and draw the final plan on the schematic. Never GPIO6-11; avoid the
strapping pins 0, 2, 5, 12, 15; **ADC1 only** (ADC2 does not work while Wi-Fi runs).

| Signal | ESP32 GPIO | Notes |
|---|---|---|
| Pack divider → ADC1_CH6 | 34 | input only, fine for the ADC |
| Rail divider → ADC1_CH7 | 35 | input only |
| Stop button | 27 | internal pull-up, button to GND, interrupt on the falling edge (with debounce) |
| TWAI TX → transceiver D | 21 | |
| TWAI RX ← transceiver R | 22 | |
| Status LED (optional) | 25 | through a resistor |

## 6. Step by step

Each phase ends with **Check** and **PR**. The dashboard (phases 1-2) and the power hardware (phase 9) can start on day 1
in parallel with the robot node. Ask Claude Code (`power-node-dashboard` and `esp32-idf` skills) to explain any step.

### Phase 1 · Broker on the laptop (day 1)

Install Mosquitto and open the firewall as in [`docs/SETUP.md`](../docs/SETUP.md#5-mosquitto-group-3-on-the-dashboard-laptop).
Start it with the project config, then run `python tools/mqtt_stub.py --host <laptop IP> --play robot` and watch with
`mosquitto_sub -h <laptop IP> -t "robot/#" -v`.

*Check:* the stub's odom, telemetry and status messages appear in `mosquitto_sub`. *PR:* none needed, or notes in `docs`.

### Phase 2 · Dashboard against the stub (PWR-4, PWR-5)

1. Create `group3-power-node/dashboard/`. Python with tkinter and matplotlib plus paho-mqtt v2 is the quickest path
   (any language is allowed). The pattern that is safe with a GUI is in
   [`dashboard.md`](../.claude/skills/power-node-dashboard/references/dashboard.md): MQTT callbacks only put messages on a
   queue; the GUI thread drains it with `root.after(50, poll)`.
2. Remote: buttons for manual, scan, stop (`robot/remote/cmd`, QoS 1, **not retained**: a retained stop would replay on every
   reconnect). Arrow keys publish `{"l","r"}` every 100 ms while held. Show the mode the robot **reports** (`robot/mode`).
3. Last will `offline` on `robot/remote/status`, and **publish `offline` yourself before closing** (a clean disconnect does not fire the will).
4. Map: each scan's points `X = x + d cos(h + i)`, `Y = y + d sin(h + i)` (skip d = 0), **equal axis scales**, an arrow at each
   scan's pose, and a list of seq, length, width, turn. Append every scan to `scans.jsonl`, and add "load file" (OPT-5).
5. Node status: drive and lidar shown as **unknown** while `robot/power/status` is offline, whatever their retained value says.

*Check:* with `mqtt_stub.py --play robot`: scans draw where they should; typing `lidar off` in the stub shows the lidar offline;
closing the dashboard leaves `robot/remote/status offline` in `mosquitto_sub`. *PR:* `g3/dashboard-map-remote`.

### Phase 3 · Robot node: Wi-Fi, MQTT and the last will (SYS-4)

1. Create the ESP-IDF project (activated PowerShell):
   ```
   cd D:\room-mapping-robot\group3-power-node
   idf.py create-project robot_node
   cd robot_node
   ```
   Add `sdkconfig.defaults` (`CONFIG_FREERTOS_HZ=1000`, `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y`,
   `CONFIG_COMPILER_OPTIMIZATION_PERF=y`), then `idf.py set-target esp32` and `idf.py add-dependency "espressif/mqtt"`.
2. Wi-Fi station + esp-mqtt: snippet in [`drivers.md`](../.claude/skills/esp32-idf/references/drivers.md) (Wi-Fi + esp-mqtt section).
   Last will `offline` retained on `robot/power/status`; publish `online` retained in `MQTT_EVENT_CONNECTED`; keepalive 10 s.
   **Put the SSID, password and broker address in menuconfig (a `Kconfig.projbuild` menu) so they live in the ignored `sdkconfig`,
   never in a committed file.**

*Check:* `mosquitto_sub` shows `robot/power/status online` after boot; pull the board's power and `offline` appears within ~15 s.
*PR:* `g3/node-mqtt-last-will`.

### Phase 4 · Robot node on CAN, against can_stub

TWAI at 500 kbit/s with the node API; receive in `on_rx_done` → queue → `can_rx` task. **Size the queue for the 122-frame scan
burst.** Transmit from static buffers. Wire `can_stub` ([`docs/SETUP.md`](../docs/SETUP.md#flashing-can_stub)), 120 Ω at both ends.

*Check:* your log shows ODOM and LIDAR_STATUS from the stub; the stub shows your DRIVE_CMD every 100 ms. *PR:* `g3/node-can`.

### Phase 5 · Modes, DRIVE_CMD and the STOP rules (PWR-3, PWR-9, SYS-3)

Mode machine `stopped` / `manual` (/ `auto`, OPT-1); boot in `stopped`. A 100 ms control task sends DRIVE_CMD: mode 1 with the
remote's l/r if the last `robot/remote/drive` is younger than 300 ms, otherwise mode 0. It checks every STOP condition
([section 7](#7-robot-node-design)). **Nothing on the CAN or stop side may call MQTT or wait on a lock an MQTT task holds.**

*Check:* with `mqtt_stub.py --play remote` (`drive 200 200 3`, `scan`, `stop`): each command shows in `mosquitto_sub` and DRIVE_CMD
follows on `can_stub`; stop typing → mode 0 within 300 ms; laptop Wi-Fi off while driving → mode 0 within 500 ms. *PR:* `g3/node-modes`.

### Phase 6 · Scans (PWR-3, PWR-11)

On `scan` in manual: send mode 0, then SCAN_CMD with a new seq, and **hold the ODOM pose of that moment**. Collect 120 SCAN_DATA
(a 120-bit mask), SCAN_END and ROOM with that seq. Publish `robot/lidar/scan` only when all arrived; after a timeout (e.g. 1 s)
drop it and log the missing blocks. The JSON is ~2 KB: raise esp-mqtt's buffer size to match.

*Check:* a whole scan from `can_stub` is published with the held pose; one with a frame withheld is not. *PR:* `g3/node-scans`.

### Phase 7 · Node status (PWR-11)

Publish `robot/drive/status` / `robot/lidar/status` `online` while ODOM / LIDAR_STATUS arrive and `offline` after 500 ms
without (on change and on every reconnect). `robot/drive/odom` every 200 ms from the latest ODOM.

*Check:* stop the stub's ODOM → drive offline within 1 s and STOP reason 5. *PR:* `g3/node-status`.

### Phase 8 · Stop button and the stop path (PWR-10, CAO-P)

GPIO interrupt on the button. Two designs to measure ([section 10](#10-cao-part-cao-p-the-stop-path)): **A** transmit STOP straight
from the ISR (`twai_node_transmit` is ISR-safe, static frame), or **B** ISR → notify a priority-24 task on core 1 → transmit.

*Check:* the button stops the robot from `manual` every time; timings logged. *PR:* `g3/stop-path`.

### Phase 9 · Pack, fuse, switch and rail (PWR-1, PWR-6, SYS-8)

Build on the bench with a current-limited supply first, then the real cells. Measure the rail at no load and at the stated load.
Label the power and CAN connectors. **Safety:** protected cells, Li-ion charger only, never charge unattended.

*Check:* rail within 4.75-5.25 V at the stated load; fuse and switch in the right order (photo + schematic). *PR:* `g3/power-hardware`.

### Phase 10 · Battery measurement, DSP-P and POWER (PWR-2, PWR-7)

ADC oneshot with calibration on ADC1 (snippet: drivers.md, ADC section), sampled at a stated rate from a gptimer or periodic task,
filtered and decimated to 10 Hz ([section 9](#9-dsp-part-dsp-p)), states with hysteresis, POWER every 1 s and
`robot/power/telemetry` every 1 s.

*Check:* pack and rail within 5 % of a multimeter at three voltages; a motor start does not flip the state. *PR:* `g3/power-adc-dsp`.

### Phase 11 · Battery life (PWR-8) and joining the robot

Usable capacity from full to `low` (from the cell datasheet's discharge curve) divided by the robot's total current (SYS-10).
Then join the robot with groups 1 and 2: map a room under the remote.

## 7. Robot node design

| Task | Core | Prio | Trigger | Work | Deadline |
|---|---|---|---|---|---|
| stop path | 1 | 24 (or the ISR) | button GPIO ISR | send STOP reason 1, set the `stopped` flag | **hard**, as measured (PWR-10) |
| can_rx | 1 | 21 | queue from `on_rx_done` | dispatch ODOM / LIDAR_STATUS / SCAN_* / ROOM, timestamps | soft (queue absorbs a 122-frame burst) |
| control | 1 | 20 | `xTaskDelayUntil` 100 ms | mode machine, DRIVE_CMD, every timeout, STOP decisions | **hard** 100 ms |
| power | 1 | 15 | gptimer / periodic at the stated ADC rate | sample, filter, decimate to 10 Hz, states, POWER every 1 s | soft |
| mqtt_pub | 0 | 5-10 | queue + 200 ms / 1 s timers | publish odom, telemetry, statuses, mode, scans | soft |
| mqtt events | 0 | esp-mqtt's | broker | parse `robot/remote/*`, post to control's queue | soft |

STOP triggers (checked in the control task, except the button):

| Condition | Action | Reason |
|---|---|---|
| stop button | STOP from the stop path | 1 |
| `robot/remote/cmd` = stop | STOP | 2 |
| POWER critical | STOP | 3 |
| front distance < 300 mm and ≠ 0 **while moving forward** | STOP | 4 |
| no ODOM for 500 ms | STOP | 5 |
| broker lost (`MQTT_EVENT_DISCONNECTED`) | STOP | agree with the other groups and state it |
| manual, no `robot/remote/drive` for 300 ms | mode 0 (no STOP) | - |

After a STOP: mode `stopped`, publish it, keep sending DRIVE_CMD mode 0 (the drive ignores modes 1-3 until it sees mode 0),
and leave `stopped` only on `manual` or `auto` from the remote. Full detail:
[`robot-node.md`](../.claude/skills/power-node-dashboard/references/robot-node.md).

## 8. Dashboard design

- Language is yours; the reference pattern is Python + paho-mqtt v2 + tkinter/matplotlib.
- Panels: connection and mode; remote (manual, scan, stop; arrow keys to drive); map; scan list (seq, length, width, turn vs
  ODOM's heading change); node status (power / drive / lidar / remote, with the **unknown** rule); telemetry (pack, rail, state).
- Demo checks you must pass: F446 unplugged → lidar offline within 1 s; robot node switched off → power offline within ~15 s
  (1.5 x keepalive) and drive/lidar unknown.
- Keep everything in `scans.jsonl`: it is your evidence, and OPT-5 replays it.

## 9. DSP part (DSP-P)

1. **Record** both dividers from the board at a stated rate (e.g. 1 kHz), one `seq,x` line per sample, load off and with the
   motors starting.
2. **Specify:** band kept, band removed and by how much, and the delay a battery state can accept (seconds are fine here, unlike a PID).
3. **Design** the decimator to 10 Hz:
   `python .claude/skills/robot-dsp/scripts/design_decimator.py --fs 1000 --decim 100 --kind iir --ftype cheby2 --passband 1 --stopband 5 --atten 40 --out coef.json`
   (adjust the numbers to your specification; try FIR too and compare the cost).
4. **Run on the robot node** in float in the power task; C templates in [`board_filters.md`](../.claude/skills/robot-dsp/references/board_filters.md).
5. **Prove the match** (DSP-P-1): `compare_board.py board_log.csv --coef coef.json --x-col x --y-col y --tol 1 --skip 200` (mV).
   Report the standard deviation of the pack reading, load off, before and after.
6. **States** (DSP-P-2): low and critical with stated hysteresis; show a recorded load step with raw voltage, filtered voltage and state.
7. Optional OPT-8: the motor PWM ripple folds (`f_alias = |f - round(f/fs)·fs|`; 20 kHz sampled at exactly 1 kHz folds to 0 Hz,
   which no digital filter can remove). Predict, find it in averaged spectra (`spectrum.py`), add an RC low-pass at each ADC input.

Full method: the [`robot-dsp`](../.claude/skills/robot-dsp/SKILL.md) skill.

## 10. CAO part (CAO-P): the stop path

1. **Measure** (CAO-P-1): `esp_timer_get_time()` as the ISR's **first** statement and again in `on_tx_done` (the driver's report
   that STOP was sent). Cases: the **first press after reset** (cold flash cache) and presses **during telemetry at least 10 s after
   the last**. At least 10 each, stored in RAM, printed as `CAO,<case>,<us>`.
2. `python .claude/skills/robot-cao/scripts/cao_stats.py stats log.txt` → n, mean, sd, min, max. State the clock and optimization level.
3. **Split** (CAO-P-2) into handler / task wake / send, then Amdahl on the largest part made twice as fast:
   `cao_stats.py amdahl --parts handler=1.2 wake=6.5 send=14.0 --improve send --s 2` (your numbers). Decide, and say why.
4. **Budget per core** (CAO-P-3): rate x time = share for each task and ISR (`cao_stats.py budget budget.csv`), and place the stop
   path: its core and priority beside Wi-Fi (priority 23, core 0). On core 0 it can wait behind Wi-Fi; on core 1 it cannot.
5. PWR-10 = the longest time measured in the placement you chose.
6. Explain from the design: code in flash runs through a cache, so a cold or evicted line costs a flash read; `IRAM_ATTR` code never
   misses (OPT-11 counts the 32-byte blocks the path spans in `build/robot_node.map`). Flynn: each core SISD, the chip MIMD,
   the robot MIMD with distributed memory.

Full method: the [`robot-cao`](../.claude/skills/robot-cao/SKILL.md) skill.

## 11. Bench tests for the spec sheet

| ID | Test | Pass |
|---|---|---|
| SYS-4 | boot: `robot/power/status online` retained; power pulled → `offline` | within ~15 s |
| PWR-4 | dashboard commands appear in `mosquitto_sub`; dashboard closed → `robot/remote/status offline` | every time |
| PWR-5 | map from `mqtt_stub --play robot` and from `scans.jsonl`; lidar off → offline; robot node offline → drive/lidar unknown | correct display |
| PWR-6 | rail voltage at no load and at the stated load | 4.75-5.25 V |
| PWR-7 | pack and rail vs multimeter at three voltages | within 5 % |
| PWR-9 | `mqtt_stub --play remote` → DRIVE_CMD on `can_stub`; Wi-Fi off while driving | mode 0 within 500 ms |
| PWR-10 | button → STOP sent, ≥ 10 presses per case | stated (longest measured) |
| PWR-11 | odom follows ODOM; whole scan published with the held pose; withheld frame → not published; frames stopped → offline | within 1 s |
| PWR-1, SYS-8 | inspection: cell count, protection, fuse then switch, grounds joined, runs from the pack alone | as designed |

## 12. Deliverables, demo and oral questions

Submit by 5 December: **schematic** (cells, protection board, fuse rating, switch, buck converter, dividers with values, ADC pins,
stop button, transceiver, connectors, all grounds), **source code** (robot node and dashboard), **spec sheet** (PWR-1..11 + SYS rows;
DSP part; CAO part), **slides** (subsystem picture, task table per core, spec against measurements, DSP, CAO, one problem solved).

Demo: robot node alone against `can_stub` and `mqtt_stub`; the joined robot mapping a room under your remote; Wi-Fi off while
driving → the robot stops; F446 unplugged → lidar offline within 1 s; robot node off → offline within 15 s. Bring a charged pack,
a spare fuse, and a phone hotspot or travel router for the network.

Prepare each member for questions such as:
- ES: why can the stop never wait on Wi-Fi, and how does your design guarantee it? What happens when the broker drops? Why does
  the last will not fire when the dashboard closes normally?
- DSP: why decimate to 10 Hz, and what delay does it add? Why hysteresis? Where does the motor PWM ripple fold?
- CAO: why is the first press after reset slower? Which core and priority does the stop path run at, and why? What did Amdahl predict?

Checklists and the spec-sheet format: the [`robot-deliverables`](../.claude/skills/robot-deliverables/SKILL.md) skill.

## 13. When something goes wrong

| Symptom | Look at |
|---|---|
| Robot node cannot connect to the broker | Mosquitto started without the project config (localhost only); firewall; wrong laptop IP; network isolates clients (use a hotspot) |
| `mqtt_client.h` not found | esp-mqtt is a separate component since v6.0: `idf.py add-dependency "espressif/mqtt"` |
| Scan JSON never arrives | esp-mqtt buffer smaller than ~2 KB; a SCAN_DATA lost because the CAN RX queue is too small for the burst |
| Dashboard freezes or crashes | GUI calls from the MQTT thread; use a queue and `after()` |
| ADC reads wrong or jumps | ADC2 pin used (dead while Wi-Fi runs); divider ratio not measured; no 100 nF at the pin |
| State flickers when the motors start | filtering on raw samples, or no hysteresis |
| Stop is slow sometimes | stop path on core 0 behind Wi-Fi, or waiting on a mutex an MQTT task holds |
| Watchdog reset | a task never blocks (busy wait), or a long callback in the MQTT event handler |

Safety (spec Section 9): protected 18650 cells only; Li-ion charger only; never charge unattended; stay with the pack during a
battery test; never feed a board from the rail and USB at the same time.
