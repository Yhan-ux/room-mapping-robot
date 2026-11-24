# Room-mapping robot: class repository (groups 1-3)

Final project for Embedded Systems, DSP, and Computer Architecture and Organization. Demo and deadline:
**Saturday 5 December 2026**. The specification is `docs/project-2026-overview.pdf`; when anything here or in a skill
disagrees with it, the PDF wins.

## Who you are helping

Students from three groups share this repository. **Find out which group the person is in before giving
subsystem-specific advice** (ask if their message and the files they touch do not make it clear), then use that group's skill:

| Group | Folder | Skills |
|---|---|---|
| 1 Drive and Odometry (ESP32, TB6612FNG, encoders) | `group1-drive/` | `drive-odometry`, `esp32-idf`, `robot-dsp`, `robot-cao`, `robot-deliverables` |
| 2 Lidar and Measurement (Nucleo-F446RE, LDS02RR) | `group2-lidar/` | `lidar-f446`, `lidar-dsp`, `lidar-cao`, `lidar-deliverables` |
| 3 Power, Remote and Dashboard (ESP32 robot node, pack, laptop) | `group3-power-node/` | `power-node-dashboard`, `esp32-idf`, `robot-dsp`, `robot-cao`, `robot-deliverables` |
| everyone | | `robot-contract` (CAN frames, MQTT topics, timeouts, geometry) |

Each group's code and guide are that group's own work. Help the person in front of you with their part; do not
write another group's subsystem for them unless they are in that group.

GitHub members: group 2 `Yhan-ux` (owner) and `RoiNieva` are the maintainers; group 3 is `W4H-0324`, `ceed-jay`,
`KenEspera`. **Group 3 members may change only `group3-power-node/` and `.claude/skills/power-node-dashboard/`**
(`.github/folder-guard.json`, checked by the Folder guard workflow). When helping one of them, keep every edit inside
those paths; for anything else, draft an issue for the maintainers instead. Only the owner changes `.github/`.

## Rules for changes in this repository

- **Git workflow (`CONTRIBUTING.md`):** never commit to or push `main`. Work on a branch named `g1/...`, `g2/...`, `g3/...`,
  `shared/...` or `docs/...`, commit with a `G1:`/`G2:`/`G3:`/`Shared:`/`Docs:` prefix, and open a PR that fills in
  `.github/pull_request_template.md` (requirement IDs, test evidence in numbers). Stage files by name, never `git add .`.
  Commit, push or open a PR only when the person asks.
- **Interface contract:** never add, move or resize a CAN field or change an MQTT topic or payload in one group's PR.
  Write a proposal (GitHub issue) for all three groups instead. A group may add MQTT topics under its own name.
  `robot_can.h` in `.claude/skills/robot-contract/assets/` is the shared definition every board copies.
- **Generated code:** in CubeMX projects (`group2-lidar/lidar_f446/`) edit only inside `USER CODE BEGIN/END` blocks or in the
  group's own files (`app.c`, `lds.c`, ...); change peripherals in the `.ioc` with STM32CubeMX and regenerate.
  ESP-IDF settings the report depends on (tick rate, CPU clock, optimization) go in `sdkconfig.defaults`.
- **No secrets** in commits (Wi-Fi credentials, tokens): use menuconfig/`sdkconfig` (ignored) or an ignored `secrets.h`.
- Documentation in this repository is written in English, even when the conversation is in Tagalog or Taglish.
- Students may be asked to explain any part of their subsystem at the demo: explain the reasoning, define terms on first
  use, and give click paths and expected results for tools they are new to.

## Useful commands (from the repository root)

- `python .claude/skills/robot-contract/scripts/robot_can.py --selftest`: CAN codec; also decodes logged frames
- `python .claude/skills/robot-contract/scripts/scan_geometry.py --help`: front distance, ROOM, map points
- `python tools/mqtt_stub.py --help`: fake robot node (`--play robot`) or fake dashboard (`--play remote`)
- `python .claude/skills/robot-dsp/scripts/design_decimator.py --help`, `compare_board.py`, `scan_xcorr.py`, `spectrum.py`
- `python .claude/skills/robot-cao/scripts/cao_stats.py --help`: CAO tables, time budget, Amdahl
- ESP-IDF v6.1 runs from PowerShell after activating the EIM profile (see the `esp32-idf` skill and `docs/SETUP.md`)
