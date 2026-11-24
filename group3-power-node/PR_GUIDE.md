# Group 3 · Pull request guide

Read [`CONTRIBUTING.md`](../CONTRIBUTING.md) first (the git commands, step by step). This page adds what is specific to
group 3.

## Your rules

- Branches start with **`g3/`**. Commit messages and PR titles start with **`G3:`**.
- **You may change only `group3-power-node/` and `.claude/skills/power-node-dashboard/`.** The *Folder guard* check on every
  PR enforces it: if your PR touches any other file, the check turns red and a comment lists the files. Take them out
  (`git checkout origin/main -- <file>`, commit, push) and it turns green. **Never merge a PR with a red Folder guard.**
- Need something changed outside your folder (the contract, a shared guide, `.gitignore`, another group's files)? Open an
  **Issue** saying what and why; the maintainers (group 2: `Yhan-ux`, `RoiNieva`) make the change.
- One member of group 3 approves each PR, preferably one who did **not** write it, so two people can explain it.
- Your status lives in the *Status* table of your own [`README.md`](README.md); update it there, not in the root README.
- You are the only group that touches MQTT. Topics and payloads in spec Section 4.2 are part of the contract; extra topics
  are allowed only under your own name (e.g. `robot/power/debug`).

## Your first PR (everyone, 10 minutes)

1. `git switch main` → `git pull` → `git switch -c g3/add-<yourname>`
2. In the *Members* table of [`README.md`](README.md), your name and username are already there: fill in your main job
   (and correct your name if needed).
3. `git add group3-power-node/README.md` → `git commit -m "G3: <yourname>'s main job"` → `git push -u origin g3/add-<yourname>`
4. Open the PR, check that **Folder guard** is green, ask a groupmate to approve, then **Squash and merge**.

## Secrets: the one rule you cannot break

The robot node needs a Wi-Fi SSID, a password and the broker's address. **None of them goes into a committed file.**
- Make a menu in `robot_node/main/Kconfig.projbuild` (`ROBOT_WIFI_SSID`, `ROBOT_WIFI_PASS`, `ROBOT_BROKER_URI`) with harmless
  defaults, and set the real values with `idf.py menuconfig`. They are stored in `sdkconfig`, which is **ignored** by git.
- The dashboard reads the broker host from a command-line option or an ignored `.env` / `config.local.json`; commit a
  `config.example.json` with dummy values.
- Before every commit: `git diff --cached` and look for your password. If one was pushed, change the password at once (removing
  the commit does not un-publish it), then fix the file in a new PR.

## What to commit

| Commit | Do not commit (already in `.gitignore`) |
|---|---|
| `robot_node/CMakeLists.txt`, `main/CMakeLists.txt`, `main/*.c`, `main/*.h`, `main/Kconfig.projbuild` | `build/`, `managed_components/` |
| `sdkconfig.defaults` (tick, clock, optimization, MQTT buffer size; **no** credentials) | `sdkconfig`, `sdkconfig.old` (hold your Wi-Fi password) |
| `main/idf_component.yml` and `dependencies.lock` (esp-mqtt) | `.env`, `config.local.json`, `secrets.h` |
| `dashboard/*.py` (or your language's sources), `requirements.txt` | `.venv/`, `__pycache__/` |
| `robot_can.h` copied unchanged from the contract skill | huge logs, videos (link them) |
| small evidence: `scans.jsonl` samples, CSV logs, plots in `group3-power-node/logs/` | |

## Before you open a PR

- [ ] `idf.py build` with **no new warnings**; the dashboard starts without errors
- [ ] Tested against the stubs: `can_stub` for CAN, `python tools/mqtt_stub.py --play remote` or `--play robot` for MQTT
- [ ] Nothing on the CAN or stop path calls MQTT or waits on a lock an MQTT task holds (SYS-3)
- [ ] New tasks: core, priority, period and hard/soft deadline in a comment (SYS-1) and in the README task table
- [ ] **No secrets** in `git diff --cached`
- [ ] Evidence in the PR in numbers: times (n, mean, max), voltages against the multimeter, `mosquitto_sub` output
- [ ] Battery work: protected cells, current-limited supply first, never charging unattended
- [ ] `README.md` updated if a number, pin or status changed (members, SYS-10 table, pin plan)

## Suggested PR sequence

The dashboard, the robot node and the power hardware can run in parallel from day 1.

| Branch | Requirement | Done when (paste this evidence) |
|---|---|---|
| `g3/power-budget` | SYS-10, PWR-1 | numbers from groups 1 and 2 in the README; fuse rating, rail rating, cell count chosen with the reasoning |
| `g3/dashboard-map-remote` | PWR-4, PWR-5 | screenshot against `mqtt_stub --play robot`; `lidar off` → offline; close → `robot/remote/status offline` |
| `g3/node-mqtt-last-will` | SYS-4 | `mosquitto_sub` showing `online` retained after boot and `offline` ~15 s after pulling power |
| `g3/node-can` | contract, SYS-5 | `can_stub` log of your DRIVE_CMD every 100 ms; your log of ODOM and LIDAR_STATUS |
| `g3/node-modes` | PWR-3, PWR-9 | `mqtt_stub --play remote` commands → DRIVE_CMD on the stub; Wi-Fi off → mode 0 within 500 ms (10 runs) |
| `g3/node-scans` | PWR-3, PWR-11 | whole scan published with the held pose; one with a withheld frame not published |
| `g3/node-status` | PWR-11 | each node offline within 1 s of its frames stopping; STOP reason 5 on missing ODOM |
| `g3/stop-path` | PWR-10, CAO-P-1 | ≥ 10 timings per case (first press after reset; during telemetry), both designs if you compare |
| `g3/power-hardware` | PWR-1, PWR-6, SYS-8 | photo + schematic; rail voltage at no load and the stated load |
| `g3/power-adc-dsp` | PWR-2, PWR-7, DSP-P | voltages vs multimeter within 5 %; `compare_board.py` within 1 mV; load-step plot with states |
| `g3/cao-stop-path` | CAO-P-2, -3 | split, Amdahl prediction and decision, budget per core, chosen core and priority |
| `g3/battery-life` | PWR-8 | predicted life from the cells' capacity and the measured total current |
| `g3/schematic` | deliverable | as-built schematic (PDF + source) in `group3-power-node/docs/` |
| `g3/spec-sheet` | deliverable | every PWR, SYS, DSP-P and CAO-P row with measured values |

## Example PR description

The numbers below only show the format. Put your own measurements in.

```
G3: send mode 0 when the remote goes quiet (PWR-9)

Group: [x] Group 3

What and why
The control task now sends DRIVE_CMD mode 0 when the newest robot/remote/drive is older than 300 ms.
That is what stops the robot when the laptop's Wi-Fi drops (PWR-9), without waiting for the broker's
keepalive (SYS-3). Timestamps come from esp_timer_get_time() in the MQTT event handler.

Requirements touched: PWR-9, SYS-3

How it was tested
mqtt_stub --play remote: "drive 200 200 5", then the laptop's Wi-Fi switched off after ~2 s.
Time from the last robot/remote/drive to the first mode 0 on can_stub, 10 runs:
  mean 342 ms, sd 18 ms, max 371 ms (n = 10). All within 500 ms.

Contract impact: [x] None
```

## Reviewing a groupmate's PR

Use the reviewer checklist in CONTRIBUTING, plus:
- No MQTT call, `printf` flood or long lock on core 1's real-time tasks; the stop path never waits on the network.
- Retained flags and QoS exactly as Section 4.2 (`robot/remote/cmd` is **not** retained).
- The CAN RX queue is big enough for 120 SCAN_DATA + SCAN_END + ROOM arriving back to back.
- Dashboard: MQTT callbacks only queue messages; drawing happens in the GUI thread; `offline` published on close.
- No credentials anywhere in the diff.
