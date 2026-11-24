# Group 1 · Pull request guide

Read [`CONTRIBUTING.md`](../CONTRIBUTING.md) first (the git commands, step by step). This page adds what is specific to
group 1.

## Your rules

- Branches start with **`g1/`**. Commit messages and PR titles start with **`G1:`**.
- You own **`group1-drive/`** and the skill `.claude/skills/drive-odometry/`. Anything else needs a reviewer from the
  group that owns it (table in CONTRIBUTING).
- One member of group 1 approves each PR. Choose a reviewer who did **not** write the code, so two people can explain it.
- Changes to `robot_can.h` or any frame layout go through a contract proposal first, never in a `g1/` PR.

## Your first PR (everyone, 10 minutes)

1. `git switch main` → `git pull` → `git switch -c g1/add-<yourname>`
2. Add your name, GitHub username and main job to the *Members* table in [`README.md`](README.md).
3. `git add group1-drive/README.md` → `git commit -m "G1: add <yourname> to members"` → `git push -u origin g1/add-<yourname>`
4. Open the PR, ask a groupmate to approve, then **Squash and merge**.

## What to commit from the ESP-IDF project

| Commit | Do not commit (already in `.gitignore`) |
|---|---|
| `drive_esp32/CMakeLists.txt`, `main/CMakeLists.txt`, `main/*.c`, `main/*.h` | `build/` |
| `sdkconfig.defaults` (tick, clock, optimization: the report depends on them) | `sdkconfig`, `sdkconfig.old` (generated from the defaults) |
| `main/idf_component.yml` and `dependencies.lock` if you add components | `managed_components/` |
| `robot_can.h` copied unchanged from the contract skill | Wi-Fi or other secrets (the drive needs none) |
| small evidence files: CSV logs, plots (PNG), in `group1-drive/logs/` | videos, huge logs (link them instead) |

## Before you open a PR

- [ ] `idf.py build` finishes with **no new warnings** (add `-Wdouble-promotion`: a hidden `double` is a bug here)
- [ ] Flashed and tested on the board; for anything on the bus, tested **against `can_stub`**
- [ ] Motor tests were done with the wheels off the floor
- [ ] Every new task has a comment with its priority, period and hard/soft deadline (SYS-1)
- [ ] The evidence is in the PR: the log lines, the measured numbers (n, mean, spread), a plot or photo
- [ ] `README.md` updated if a number, pin or status changed (members, SYS-10 table, pin plan)
- [ ] `git status` shows nothing unexpected: no `build/`, no `sdkconfig`

## Suggested PR sequence

Each line is one PR. They follow the phases of the [group guide](README.md#6-step-by-step); the first four can run in parallel.

| Branch | Requirement | Done when (paste this evidence) |
|---|---|---|
| `g1/measured-numbers` | DRV-2, SYS-10 | gear ratio, wheel diameter, stall current, PWM frequency in the README table, sent to group 3 |
| `g1/motor-pwm` | DRV-2 | both wheels both ways at a few duties; speed at full duty |
| `g1/encoder-pcnt` | DRV-2 | counts per wheel revolution, 10-turn method, both directions, mean and spread |
| `g1/can-odom-drivecmd` | contract, SYS-5 | `can_stub` log showing ODOM every 50 ms and your log showing its DRIVE_CMD |
| `g1/wheel-pid` | DRV-3, DRV-5, SYS-2 | step-response plot 0 → 200 mm/s; ten 1 s averages per wheel within 190-210 mm/s; Kp, Ki, period |
| `g1/timeout-stop` | DRV-6, SYS-3 | 10 measurements of last DRIVE_CMD → wheels stopped, all ≤ 300 ms; STOP latch behaviour |
| `g1/odometry` | DRV-4 | 1 m tape push (x, y), 4 x 90° (h), ODOM interval measured on the stub |
| `g1/dsp-wheel-filter` | DSP-D-1..3 | raw record, spec, design printout, `compare_board.py` result ≤ 0.01 mm/s, effect in numbers |
| `g1/cao-float-double` | CAO-D-1..2 | `cao_stats.py` table float vs double, budget, Amdahl prediction and decision |
| `g1/chassis-drawing` | DRV-1, SYS-9 | dimensioned drawing: lidar axis on the axle midpoint, front < 300 mm, sides < 200 mm |
| `g1/schematic` | deliverable | as-built schematic (PDF + source) in `group1-drive/docs/` |
| `g1/spec-sheet` | deliverable | every DRV, SYS, DSP-D and CAO-D row with measured values |

## Example PR description

The numbers below only show the format. Put your own measurements in.

```
G1: stop the wheels 250 ms after the last DRIVE_CMD (DRV-6)

Group: [x] Group 1

What and why
The control task now records the time of every DRIVE_CMD. If none arrived for 250 ms it zeroes both
setpoints, resets the integrators and short-brakes. DRV-6 allows 300 ms including braking; braking
from 200 mm/s takes 25-35 ms, so 250 ms leaves margin and still tolerates two lost frames.

Requirements touched: DRV-6, SYS-3

How it was tested
Wheels up, can_stub sending mode 1 a=b=200 then stopping. Timestamps of the last frame and of the
encoder count reaching zero, 10 runs:
  stop time 276 ± 6 ms (min 268, max 287), n = 10. All ≤ 300 ms.
STOP from the stub at 200 mm/s: wheels stop; mode 1 ignored until mode 0 (log attached).

Contract impact: [x] None
```

## Reviewing a groupmate's PR

Use the reviewer checklist in CONTRIBUTING, plus:
- Units and scaling: mm/s, mm, 0.01°; int16 ranges; the encoder sign convention.
- No float in ISRs; no blocking calls in the 1 ms control task; shared data behind a mutex or passed by queue.
- Frames transmitted from static buffers (the TWAI driver keeps the pointer).
- Can you explain the change? If not, ask in a comment. You will be asked at the demo.
