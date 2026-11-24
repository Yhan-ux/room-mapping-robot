# Room-Mapping Robot · Final Project 2026 (Groups 1-3)

One class robot that maps a room or a hallway. It is driven from a laptop dashboard, takes a lidar scan at each stop,
and the dashboard draws the walls with the room's **length and width**. Three groups each build one subsystem,
and the three join on one **CAN bus**. The same robot is also the final project for **Digital Signal Processing** and
**Computer Architecture and Organization**.

> **Demonstration and deadline: Saturday 5 December 2026.**
> Each group submits its schematic, source code, specification sheet and slides by then.
> Full specification: [`docs/project-2026-overview.pdf`](docs/project-2026-overview.pdf).

```mermaid
flowchart LR
    subgraph Robot
        D["Group 1<br/>Drive ESP32<br/>motors, encoders, PID, odometry"]
        L["Group 2<br/>Nucleo-F446RE<br/>LDS02RR lidar, scans, room size"]
        N["Group 3<br/>Robot node ESP32<br/>modes, stop button, battery"]
        P["Group 3<br/>18650 pack, fuse, switch, 5 V rail"]
        D <-- "CAN 500 kbit/s" --> N
        L <-- "CAN 500 kbit/s" --> N
        P -. power .-> D & L & N
    end
    N <-. "Wi-Fi, MQTT" .-> B["MQTT broker<br/>(Mosquitto on the laptop)"]
    B <--> DB["Group 3<br/>Dashboard: map, remote, node status"]
```

## Find your group

| Group | Subsystem | Board(s) | Members (GitHub) | Your folder | Your guide | Your PR guide |
|---|---|---|---|---|---|---|
| **1** | Drive and Odometry | ESP32 DevKitC, TB6612FNG, 2 x JGB37-520 | not on GitHub yet | [`group1-drive/`](group1-drive/) | [Group 1 guide](group1-drive/README.md) | [PR guide](group1-drive/PR_GUIDE.md) |
| **2** | Lidar and Measurement | Nucleo-F446RE, LDS02RR | Yhan-ux, RoiNieva (maintainers) | [`group2-lidar/`](group2-lidar/) | [Group 2 guide](group2-lidar/README.md) | [PR guide](group2-lidar/PR_GUIDE.md) |
| **3** | Power, Remote and Dashboard | ESP32 robot node, 18650 pack, laptop | W4H-0324, ceed-jay, KenEspera | [`group3-power-node/`](group3-power-node/) | [Group 3 guide](group3-power-node/README.md) | [PR guide](group3-power-node/PR_GUIDE.md) |

Each group changes only its own folder (and its own skill). Group 3's PRs are checked automatically by the *Folder guard*;
see [Who may change what](CONTRIBUTING.md#who-may-change-what).

Every group also does a **DSP part** (spec Section 6) and a **CAO part** (spec Section 7) on its own board.
Your group guide explains both.

## Start here (every member, about 30 minutes)

1. **Get access.** The repository is private. Send your GitHub username to the repository owner (`Yhan-ux`), then
   accept the e-mail invitation (or open https://github.com/notifications).
2. **Install the tools** for your group: [`docs/SETUP.md`](docs/SETUP.md). Everyone needs Git and Python; groups 1 and 3
   need ESP-IDF v6.1; group 2 needs STM32CubeMX and STM32CubeIDE.
3. **Clone the repository** (once):
   ```
   git clone https://github.com/Yhan-ux/room-mapping-robot.git
   cd room-mapping-robot
   ```
   Use a short path without spaces, such as `D:\room-mapping-robot`. ESP-IDF breaks on long paths or paths with spaces.
4. **Read your group's guide** (table above) from top to bottom. It lists what you must build, in what order, and how
   each step is tested.
5. **Read [`CONTRIBUTING.md`](CONTRIBUTING.md)**, the pull-request (PR) workflow for everyone, then your group's
   `PR_GUIDE.md`. **Nobody pushes straight to `main`. Every change arrives by pull request.**
6. **Make your first PR:** fill in your row of the *Members* table in your group's README (add it if you are not
   listed). That checks your setup end to end.

## Repository layout

```
README.md                  this page
CONTRIBUTING.md            the pull-request workflow for everyone (git commands step by step)
CLAUDE.md                  instructions Claude Code reads in this repository
.github/
  pull_request_template.md the form every PR starts from
  folder-guard.json        who may change which folders (checked on every PR by workflows/folder-guard.yml)
  CODEOWNERS               who reviews which folders
.claude/skills/            Claude Code skills for all three groups (see "Using Claude Code" below)
docs/
  project-2026-overview.pdf  the specification (source of truth)
  SETUP.md                 tool installation per group
  datasheets/              ESP32, TB6612FNG + Pololu carrier, STM32F446 RM0390, Nucleo UM1724, LDS02RR adapter
tools/
  mqtt_stub.py             course MQTT stub: plays the robot node or the dashboard on robot/#
group1-drive/              Group 1: guide, PR guide, and (once created) the drive ESP32 firmware
group2-lidar/              Group 2: F446 firmware (lidar_f446/), bring-up guide, schematic, tools
group3-power-node/         Group 3: guide, PR guide, and (once created) robot node firmware and dashboard
```

## Status board

Each group keeps its status at the top of its own README, in its own PRs:
[group 1](group1-drive/README.md#status) · [group 2](group2-lidar/README.md#status-24-nov-2026) ·
[group 3](group3-power-node/README.md#status).

At 24 Nov: group 2's F446 project builds clean and passes **T0** (board, 180 MHz, threads) and **T1** (CAN loopback); groups 1
and 3 have their guides and start from their phase 0.

## The interface contract (spec Section 4), at a glance

**All three groups build against this. A change must be agreed by all three groups and announced to the class before
it is used** (see [`CONTRIBUTING.md`](CONTRIBUTING.md#changing-the-interface-contract)). Full details, timing rules, and the
C/Python codec: [`.claude/skills/robot-contract/`](.claude/skills/robot-contract/SKILL.md).

CAN: 500 kbit/s, 11-bit IDs, multi-byte fields little-endian, one sender per ID.

| ID | Name | Sender | When | Bytes |
|---|---|---|---|---|
| 0x010 | STOP | robot node (G3) | on the event | 0 reason: 1 button, 2 remote, 3 battery critical, 4 wall ahead, 5 node silent |
| 0x100 | DRIVE_CMD | robot node (G3) | every 100 ms | 0 mode; 1 seq; 2-3 a int16; 4-5 b int16 |
| 0x180 | ODOM | drive (G1) | every 50 ms | 0-1 x mm; 2-3 y mm; 4-5 heading 0.01°; 6 state; 7 seq |
| 0x200 | SCAN_CMD | robot node (G3) | on the event | 0 scan seq |
| 0x280 | LIDAR_STATUS | F446 (G2) | every 100 ms | 0-1 speed 0.1 RPM; 2-3 front distance mm; 4 state; 5 last scan seq |
| 0x300 | POWER | robot node (G3) | every 1000 ms | 0-1 pack mV; 2-3 5 V rail mV; 4 state 0 ok, 1 low, 2 critical |
| 0x340 | SCAN_END | F446 (G2) | after the last SCAN_DATA | 0 seq; 1-2 turn °CCW; 3-4 corr x0.0001; 5-6 hc 0.01° or 0x7FFF |
| 0x360 | ROOM | F446 (G2) | after SCAN_END | 0 seq; 1-2 length mm; 3-4 width mm |
| 0x380 | SCAN_DATA | F446 (G2) | on SCAN_CMD, 120 frames | 0 seq; 1 block k; 2-7 readings 3k, 3k+1, 3k+2 (mm) |

DRIVE_CMD modes: 0 hold (wheels stopped), 1 wheel speeds (a = left mm/s, b = right mm/s), 2 move and 3 turn (optional, OPT-2).

MQTT (broker on the dashboard laptop, keepalive 10 s, JSON payloads): `robot/power/status`, `robot/drive/status`,
`robot/lidar/status`, `robot/remote/status`, `robot/drive/odom`, `robot/lidar/scan`, `robot/power/telemetry`, `robot/mode`,
`robot/remote/drive`, `robot/remote/cmd`. Only the robot node (group 3) talks MQTT on the robot.

Shared helpers so every board packs frames the same way:
- C header for every board: [`.claude/skills/robot-contract/assets/robot_can.h`](.claude/skills/robot-contract/assets/robot_can.h). Copy it into your firmware.
- Python codec: `python .claude/skills/robot-contract/scripts/robot_can.py --selftest`
- Map and room geometry reference: `python .claude/skills/robot-contract/scripts/scan_geometry.py --help`

## Numbers the groups owe each other (SYS-10)

Exchange these early. The receiving group designs from them, so post them in the class chat **and** in a PR that adds
them to the giving group's README.

| From | To | What |
|---|---|---|
| Group 2 | Group 1 | Mast and interface board size, mass, mounting holes; where the lidar axis is |
| Group 3 | Group 1 | Pack, robot node board, stop button: size, mass, mounting holes |
| Group 1 | Group 3 | Motor voltage and stall current; motor PWM frequency; drive board current |
| Group 2 | Group 3 | Lidar current while spinning (up to about 1 A at 5 V); Nucleo current |

## Shared timeline (11 days left)

| By | Milestone |
|---|---|
| Wed 25 Nov | SYS-10 numbers exchanged; pins chosen; schematic drafts; each board talks CAN to `can_stub` |
| Sat 28 Nov | Each subsystem's core function passes on the bench alone (DRV-5/6, LID-2/4, PWR-9/11); DSP recordings made |
| Tue 1 Dec | Joined robot first run; DSP on the board matches Python; CAO measurements done |
| Thu 3 Dec | Mapping run against a tape; spec sheets filled with measured values; slides drafted |
| Fri 4 Dec | Freeze `main`: rehearse the demo and the questions, charge the pack, schematics match the hardware |
| Sat 5 Dec | Demonstration and presentation |

## Testing without the other groups (SYS-5)

Every subsystem must pass its tests **alone, against the stubs**:
- **`can_stub`**: course-supplied ESP-IDF firmware for a spare ESP32 + SN65HVD230. It sends the other nodes' CAN frames and
  prints what it receives. Get it from the course and flash it as in [`docs/SETUP.md`](docs/SETUP.md#flashing-can_stub).
- **`tools/mqtt_stub.py`**: plays the robot node (`--play robot`, to test the dashboard) or the dashboard (`--play remote`,
  to test the robot node). Needs `pip install paho-mqtt`. Run `python tools/mqtt_stub.py --help`.

A two-node bench bus (your board + the stub) has two ends, so both transceivers keep their 120 Ω resistor:
about 60 Ω between CANH and CANL with the power off (SYS-7).

## Using Claude Code (optional, recommended by the spec)

Open Claude Code **at the repository root**. It reads [`CLAUDE.md`](CLAUDE.md) and loads the skills in `.claude/skills/`,
which hold the course's facts, pin rules, code patterns and test procedures. Tell it your group first.

| Skill | For |
|---|---|
| `robot-contract` | everyone: CAN frames, MQTT topics, timeouts, map geometry |
| `esp32-idf` | groups 1 and 3, and anyone flashing `can_stub`: ESP-IDF v6.1, pins, TWAI, PCNT, LEDC, ADC, MQTT |
| `robot-dsp` / `robot-cao` / `robot-deliverables` | everyone: DSP part, CAO part, spec sheet, slides, demo checklist |
| `drive-odometry` | group 1 |
| `lidar-f446`, `lidar-dsp`, `lidar-cao`, `lidar-deliverables` | group 2 |
| `power-node-dashboard` | group 3 |

Good first prompts: *"I'm in group 1. What should I do first today?"*, *"Explain DRV-6 and how we test it"*,
*"Check my DRIVE_CMD parser against the contract"*, *"Commit this on a new branch and open a PR following our PR guide"*.
The spec allows AI tools, **but any student may be asked to explain any part at the demo**, so ask it to explain, and
understand what you commit.

## Safety (spec Section 9)

- Use protected 18650 cells or a protection board. Charge only with a Li-ion charger, never unattended. Stay with the pack
  during a battery-life test.
- Never power a board from the rail and from USB at the same time.
- Find the lidar's pins with a multimeter and measure its TX level before connecting it. Do not open it: it holds a laser.
- Measure encoder outputs before connecting them: an ESP32 input takes 3.3 V at most.
- Run the first motor tests with the wheels off the floor.
