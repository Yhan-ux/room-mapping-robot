<!-- Title: "G1: ...", "G2: ...", "G3: ...", "Shared: ..." or "Docs: ...", then what this PR does (and the requirement ID). -->

## Group

<!-- Tick one. -->
- [ ] Group 1: Drive and Odometry
- [ ] Group 2: Lidar and Measurement
- [ ] Group 3: Power, Remote and Dashboard
- [ ] Shared (contract, docs, tools, skills)

## What and why

<!-- What does this change do, and why is it needed? Two to five sentences. -->

## Requirements touched

<!-- e.g. DRV-3, DRV-6, SYS-3 / LID-4 / PWR-9, DSP-P-1, CAO-P-1. Write "none" for docs-only PRs. -->

## How it was tested

<!-- Board, setup (bench supply, can_stub, mqtt_stub, wheels up...), what you did, and the result IN NUMBERS.
     Paste the serial log lines, measured values with n, mean and spread, or attach a photo or plot. -->

```
paste the log here
```

## Contract impact

- [ ] None: frames and topics are sent and read exactly as `robot_can.h` and spec Section 4 say
- [ ] Uses a contract change that all three groups agreed in issue #___

## Checklist

- [ ] One topic only; the title says what it does
- [ ] Builds with no new warnings (`idf.py build` / CubeIDE *Build Project*)
- [ ] Only files in my group's folder (group 3: the *Folder guard* check must be green), or I am a maintainer changing shared files
- [ ] No secrets (Wi-Fi password, tokens), no build output (`build/`, `Debug/`), no files over 50 MB
- [ ] My group's README (status, members, numbers) is updated if this changes what is done
- [ ] I can explain every line of this change at the demo
