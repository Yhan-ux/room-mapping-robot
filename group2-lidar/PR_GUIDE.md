# Group 2 · Pull request guide

Read [`CONTRIBUTING.md`](../CONTRIBUTING.md) first (the git commands, step by step). This page adds what is specific to
group 2 and the STM32 tools.

## Your rules

- Branches start with **`g2/`**. Commit messages and PR titles start with **`G2:`**.
- You own **`group2-lidar/`** and the skills `.claude/skills/lidar-*`.
- Group 2 (`Yhan-ux`, `RoiNieva`) are also the **maintainers**: you change the shared files (root docs, `.gitignore`,
  `docs/`, `tools/`, the shared skills, the contract after an agreed proposal) on `shared/` or `docs/` branches, and you
  act on issues other groups open for changes outside their folders. `.github/` (the folder guard and CODEOWNERS) stays
  with the repository owner.
- One member of group 2 approves each PR, preferably one who did **not** write it, so two people can explain it.
- Before merging another group's PR, check that its **Folder guard** check is green.
- `lidar_f446/Core/Inc/robot_can.h` is a copy of the shared contract header. Never change it in a `g2/` PR; a contract change
  goes through a proposal first.

## Your first PR (everyone, 10 minutes)

1. `git switch main` → `git pull` → `git switch -c g2/add-<yourname>`
2. In the *Members* table of [`README.md`](README.md), fill in your name and main job in your row (add a row if you are not listed).
3. `git add group2-lidar/README.md` → `git commit -m "G2: <yourname> in members"` → `git push -u origin g2/add-<yourname>`
4. Open the PR, ask a groupmate to approve, then **Squash and merge**.

## CubeMX changes (the `.ioc` file) need special care

The `.ioc` file and the code CubeMX generates from it cannot be merged line by line like normal code. So:

1. **One CubeMX change per PR**, and only one person changes the `.ioc` at a time. Say so in the group chat before you start.
2. Start from an up-to-date `main` (`git pull`), make the change in **standalone STM32CubeMX**, Ctrl+S, **GENERATE CODE**, then F5
   and build in CubeIDE.
3. Commit the `.ioc` **together with every file CubeMX regenerated** (`git status` lists them), in one commit.
4. In the PR, write the click path and the old → new value, e.g. *Connectivity → CAN1 → Operating Mode: Loopback → Normal*.
   The reviewer checks the generated diff matches only that change.
5. If a merge conflicts in the `.ioc` or a generated file: **do not edit the markers by hand**. Take `main`'s version
   (`git checkout --theirs <file>` during a merge of `origin/main`, or start a fresh branch from `main`), redo your change in
   CubeMX, regenerate, and commit.

Our own code lives in `app.c`, `lds.c`, `app.h`, `lds.h`, `scan_proc.h` and inside the `USER CODE BEGIN/END` blocks of the
generated files. Anything typed elsewhere in a generated file disappears at the next GENERATE CODE.

## What to commit from the CubeIDE project

| Commit | Do not commit (already in `.gitignore`) |
|---|---|
| `lidar_f446.ioc`, `.project`, `.cproject`, `.mxproject`, `*.ld`, `lidar_f446.launch` | `Debug/`, `Release/` (build output) |
| `Core/**`, and `Drivers/**`, `Middlewares/**` when CubeMX regenerates them | `*.bak`, `.ioc.bak-*` backups |
| shared `.settings/` files that CubeIDE needs to build | `.settings/com.st.stm32cube.ide.mcu.sfrview.prefs` (your own register view) |
| small evidence: logs (`.txt`, `.csv`, `.jsonl`), plots (PNG) in `group2-lidar/logs/` | lidar captures over a few MB, videos (link them) |

`drop-in/` holds the original copies of our six files that `CUBEMX_SETUP.md` section 4 copies in. The live code is in
`lidar_f446/Core/`. Change `drop-in/` only together with the guide.

`CUBEMX_SETUP.md` and `lidar-bringup.html` describe the same steps. When one changes, change the other in the same PR.

## Before you open a PR

- [ ] *Project → Build Project*: **0 errors, 0 warnings**
- [ ] Loaded and run on the Nucleo; the stats line looks right (paste a few lines)
- [ ] For CAN: tested against `can_stub` (or in loopback, and the PR says so)
- [ ] For the lidar: pins identified before power; lidar powered from the bench supply, grounds joined
- [ ] New threads or priorities: priority, period and hard/soft deadline written in a comment (SYS-1) and in the README table
- [ ] Evidence in the PR in numbers: packets/s, RPM mean and spread, cycle counts with n, mean, sd
- [ ] `README.md` status table and *Next* list updated if a test passed or a task finished
- [ ] `git status` shows nothing unexpected: no `Debug/`

## Suggested PR sequence

| Branch | Requirement | Done when (paste this evidence) |
|---|---|---|
| `g2/can-normal-mode` | before T5 | `.ioc` + `can.c` on Normal; build clean; with no partner on the bus, `can tx` stops rising and `fail` counts (no ACK): expected |
| `g2/interface-board` | LID-1 | lidar pinout measured (photo + table), MOSFET switch built, schematic updated |
| `g2/t3-real-lidar` | LID-2, LID-3 | stats lines: ~450 pk/s, bad ≈ 0, 300 ± 10 RPM from standstill (mean, spread over 30 s), state 1 |
| `g2/scan-orientation` | LID-5, LID-9 | `scan_viewer.py` capture: readings 0/90/180/270 against a tape at ~1 m and ~2 m; `LIDAR_FRONT_OFFSET` set |
| `g2/scan-burst` | LID-4, LID-7 | `can_stub` log: 120 SCAN_DATA + SCAN_END + ROOM with the command's seq; ROOM length/width against the tape |
| `g2/front-distance-can` | LID-6, T5 | `can_stub` log of LIDAR_STATUS every 100 ms with front distance; obstacle test |
| `g2/dsp-xcorr-python` | DSP-L-1, -2 | protractor pairs recorded (each way + no turn), `scan_xcorr.py` plots with peaks |
| `g2/dsp-xcorr-f446` | DSP-L-3, -4 | SCAN_END turn = NumPy's, corr within 0.001; within 3° of the protractor; zero-reading rule stated |
| `g2/cao-dwt` | CAO-L-1..3 | `cao_stats.py` tables: interrupt-per-byte vs DMA (clock 180 MHz, `-O` level), budget, priorities, buffer size |
| `g2/mast` | LID-8, SYS-9 | photo + drawing with dimensions, numbers sent to group 1 |
| `g2/schematic-as-built` | deliverable | schematic matches the wired board on the day |
| `g2/spec-sheet` | deliverable | every LID, SYS, DSP-L, CAO-L row with measured values (template in `lidar-deliverables`) |

## Example PR description

The numbers below only show the format. Put your own measurements in.

```
G2: CAN1 back to Normal mode after the loopback test

Group: [x] Group 2

What and why
T1 put CAN1 in Loopback to test the controller without a bus. T5 and the robot need Normal mode.
CubeMX: Connectivity → CAN1 → Parameter Settings → Operating Mode: Loopback → Normal. Regenerated.
Only can.c (hcan1.Init.Mode) and the .ioc changed.

Requirements touched: SYS-5 (prepares T5)

How it was tested
Build: 0 errors, 0 warnings. Board alone on the bench (no partner):
  pk 0/s ok 0 bad 0 | ... | can tx 3 fail 41 rx 0 | uart err 0
tx stays at 3 and fail rises, as expected with no node to acknowledge. With can_stub on the bus:
  can tx 312 fail 0 rx 0   (stub prints LIDAR_STATUS every 100 ms)

Contract impact: [x] None
```

## Reviewing a groupmate's PR

Use the reviewer checklist in CONTRIBUTING, plus:
- Generated files: only the change the PR describes; nothing typed outside USER CODE blocks.
- ISRs stay short (thread flags or queues to the threads); no `printf` or blocking calls in ISRs; priorities of interrupts that
  call FreeRTOS `...FromISR` functions are numerically ≥ `configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY` (5).
- Reading order: reading i is i degrees **counterclockwise** from the robot's front; 0 means no reading.
- Frame layouts through `robot_can.h` only; seq echoed correctly in SCAN_DATA, SCAN_END and ROOM.
