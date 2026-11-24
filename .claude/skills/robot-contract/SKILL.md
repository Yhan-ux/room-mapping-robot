---
name: robot-contract
description: The room-mapping robot's interface contract (spec Section 4) — every CAN frame (0x010 STOP, 0x100 DRIVE_CMD, 0x180 ODOM, 0x200 SCAN_CMD, 0x280 LIDAR_STATUS, 0x300 POWER, 0x340 SCAN_END, 0x360 ROOM, 0x380 SCAN_DATA) with byte layouts, rates and DLCs; the DRIVE_CMD modes; the timeout/STOP rules; every MQTT topic and JSON payload; and the map geometry (x/y/heading convention, reading i at i degrees CCW, front distance, room length/width). Use this skill whenever code sends, parses, logs or tests a CAN frame or MQTT message for this robot, when deciding what a node must do on a timeout, STOP or lost broker, when computing front distance, length, width or map points, or when someone asks things like "what is byte 6 of ODOM" or "who sends SCAN_CMD" — on the drive ESP32, the F446, the robot node or the laptop dashboard, even if they never say "contract".
---

# Room-mapping robot: interface contract

All three groups build against this contract. It is graded under Embedded Systems as
"Keeps the contract", and a change needs all three groups to agree and the class to be told.
So never add, move or resize a CAN field on your own. If a need comes up, write it down as a
proposal for the other groups. A subsystem *may* add MQTT topics under its own name
(e.g. `robot/lidar/debug`) without asking.

Source of truth: `docs/project-2026-overview.pdf`, Section 4 (pages 3-5). If anything here seems to
disagree with the PDF, re-read the PDF and follow it.

Shared helpers in this skill. Use them instead of hand-packing bytes:
- `assets/robot_can.h`: header-only C pack/unpack for every frame (ESP32 and F446 alike).
  Copy it into each firmware project so all three boards share one definition.
- `scripts/robot_can.py`: the same codec in Python. Decodes frames from logs or stub output,
  encodes test frames, and has a `--selftest`.
- `scripts/scan_geometry.py`: front distance, wall sides, room length/width and map points,
  exactly as Section 4.3 defines them. Use it as the reference to check F446 or dashboard output.

## CAN bus

500 kbit/s, 11-bit identifiers, **multi-byte fields little-endian**, one sender per identifier.
DLC = the number of bytes listed. Receivers should accept `dlc >= needed` and ignore extra bytes.

| ID | Name | Sender | When | DLC | Bytes |
|---|---|---|---|---|---|
| 0x010 | STOP | robot node | on the event | 1 | 0 reason: 1 stop button, 2 remote, 3 battery critical, 4 wall ahead, 5 node silent |
| 0x100 | DRIVE_CMD | robot node | every 100 ms | 6 | 0 mode; 1 seq; 2-3 a int16; 4-5 b int16 |
| 0x180 | ODOM | drive | every 50 ms | 8 | 0-1 x int16 mm; 2-3 y int16 mm; 4-5 heading int16 0.01 deg in [-180, +180]; 6 state 0 holding, 1 moving, 2 move done, 3 stopped; 7 seq of the command reported on |
| 0x200 | SCAN_CMD | robot node | on the event | 1 | 0 scan seq |
| 0x280 | LIDAR_STATUS | F446 | every 100 ms | 6 | 0-1 speed uint16 0.1 RPM; 2-3 front distance uint16 mm (0 = none); 4 state 0 spinning up, 1 ready, 2 scanning, 3 scan done, 4 fault; 5 seq of last finished scan |
| 0x300 | POWER | robot node | every 1000 ms | 5 | 0-1 pack uint16 mV; 2-3 5 V rail uint16 mV; 4 state 0 ok, 1 low, 2 critical |
| 0x340 | SCAN_END | F446 | after the scan's last SCAN_DATA | 7 | 0 scan seq; 1-2 turn int16 deg CCW (DSP-L); 3-4 corr int16 x0.0001; 5-6 hc int16 0.01 deg, 0x7FFF when not kept (OPT-7) |
| 0x360 | ROOM | F446 | after SCAN_END | 5 | 0 scan seq; 1-2 length uint16 mm; 3-4 width uint16 mm (0 = none) |
| 0x380 | SCAN_DATA | F446 | on SCAN_CMD, one frame per block | 8 | 0 scan seq; 1 block k = 0..119; 2-3 reading 3k; 4-5 reading 3k+1; 6-7 reading 3k+2 (uint16 mm, 0 = none) |

Lower ID wins arbitration, so the table runs from highest to lowest priority. STOP beats
everything. The 122-frame SCAN_DATA burst has the lowest priority and cannot starve DRIVE_CMD or ODOM.

### DRIVE_CMD modes

| Mode | Use | a (bytes 2-3) | b (bytes 4-5) |
|---|---|---|---|
| 0 hold | wheels stopped | unused | unused |
| 1 wheel speeds | manual driving | left wheel mm/s | right wheel mm/s |
| 2 move (OPT-2) | drive straight | distance mm, negative = backward | speed mm/s |
| 3 turn (OPT-2) | turn in place | angle deg, positive = CCW | wheel speed mm/s |

The same seq continues the command in progress. A new seq starts a new command. A move or turn
ends with ODOM state 2 "move done", reporting that seq in byte 7.

### Timing and safety rules (who does what)

| Node | Trigger | Required action |
|---|---|---|
| Drive | no DRIVE_CMD for 300 ms | stop the wheels by itself (DRV-6, SYS-3) |
| Drive | STOP received | stop at once; ignore modes 1-3 until a mode 0 arrives |
| Robot node | after sending STOP | set mode to `stopped`, send mode 0; leave `stopped` only on `manual` or `auto` from the remote |
| Robot node | manual mode and no `robot/remote/drive` for 300 ms | send mode 0 |
| Robot node | `scan` from remote in manual | send mode 0, then SCAN_CMD with a new seq |
| Robot node | ODOM missing 500 ms / POWER critical / front distance < 300 mm and != 0 while moving forward / broker lost | send STOP with reason 5 / 3 / 4 / ?. The contract names no reason for a lost broker. Agree one with the other groups (2 "remote" is the closest) and write it on the spec sheet |
| F446 | SCAN_CMD | SCAN_DATA blocks 0..119, then SCAN_END, then ROOM, all with the command's seq |
| Robot node | complete scan | publish `robot/lidar/scan` with the ODOM pose it held **when it sent SCAN_CMD**. If any frame is missing, do not publish |
| Robot node | ODOM / LIDAR_STATUS arriving or missing for 500 ms | publish `robot/drive/status` / `robot/lidar/status` online or offline |

SYS-3: a stop never waits on Wi-Fi or the broker. Anything on the stop path must not block on
MQTT, the network or a mutex held by a network task.

## MQTT

The broker runs on the dashboard laptop. Keepalive 10 s. Payloads are JSON (status topics are
plain `online`/`offline` strings). The robot node is the robot's only MQTT client: the drive
and the F446 never touch MQTT.

| Topic | Publisher | QoS / timing | Payload |
|---|---|---|---|
| robot/power/status | robot node | 1, retained | online / offline; **will: offline** |
| robot/drive/status | robot node | 1, retained | online / offline, from ODOM on the bus |
| robot/lidar/status | robot node | 1, retained | online / offline, from LIDAR_STATUS on the bus |
| robot/remote/status | dashboard | 1, retained | online / offline; **will: offline** |
| robot/drive/odom | robot node | 0, every 200 ms | `{"x": mm, "y": mm, "h": deg, "state": 0..3}` |
| robot/lidar/scan | robot node | 1, each scan | `{"seq", "x", "y", "h", "rpm", "d": [360 mm, 0 = none], "turn", "corr", "length", "width"}` + `"hc"` if kept |
| robot/power/telemetry | robot node | 0, every 1 s | `{"pack_mv", "rail5_mv", "state": "ok"/"low"/"critical"}` |
| robot/mode | robot node | 1, retained | manual / auto / stopped |
| robot/remote/drive | dashboard | 0, every 100 ms while driving | `{"l": mm/s, "r": mm/s}` |
| robot/remote/cmd | dashboard | 1 | manual / scan / stop (+ auto / start with OPT-1) |

Things that trip people up:
- A last will fires only on an *unclean* disconnect. A program that closes normally must publish
  `offline` itself first (PWR-4), as `mqtt_stub.py` does in its `finally:` block.
- A broker declares a silent client dead after about 1.5 x keepalive = 15 s. That is why the
  demo allows 15 s for the robot node to show offline.
- Retained status values can be stale. While `robot/power/status` is offline, the dashboard shows
  drive and lidar as **unknown**, whatever their retained value says (PWR-5).
- In JSON, `h` is degrees (float OK), while ODOM carries 0.01 deg integers. `corr` in JSON is
  the coefficient (e.g. 0.987), and SCAN_END carries it x10000.

## Positions, scans and the map (Section 4.3)

- Millimeters from the start point. x points where the robot faced at the start, y to its left,
  heading h in degrees CCW from x, kept in [-180, +180].
- Reading i of a scan, distance d_i, lies at theta_i = i degrees **counterclockwise** from the robot's front.
- Map point: `X_i = x + d_i cos(h + theta_i)`, `Y_i = y + d_i sin(h + theta_i)`. Skip d_i = 0.
- **Front distance** (LIDAR_STATUS): the smallest `d_i cos(theta_i)` among valid readings within
  90 deg of the front whose lateral offset `|d_i sin(theta_i)| <= 200 mm`. 0 if none.
- **Wall distance of a side**: the median of the valid readings within +/-5 deg of 0, 90, 180 or 270.
  0 if none.
- **ROOM**: using the ODOM heading held at SCAN_CMD, length (along x) = front + back and width
  (along y) = left + right when h is within 45 deg of 0 or 180. Otherwise they swap. A sum that needs
  a 0 side is 0.
- Valid reading: 150..6000 mm (the LDS02RR range). The stub uses the same limits.

`scripts/scan_geometry.py` implements each of these. Run it on a recorded scan to get the
numbers the F446 must reproduce (`python scan_geometry.py scan.json --heading 90`).

## Testing against the stubs (SYS-5)

- `tools/mqtt_stub.py` (needs `pip install paho-mqtt`):
  `--show` prints one of each payload with no broker. `--play robot` fakes the robot node for
  testing the dashboard. `--play remote` fakes the dashboard for testing the robot node. Without
  `--play` it only watches `robot/#`.
- `can_stub` is ESP-IDF firmware for a spare ESP32 + transceiver that sends the other subsystems'
  frames and prints what it receives. It comes from the course and is not in this repository.
  Ask the user for it if a CAN-side test needs it.
- To decode frames printed by a stub or logger:
  `python .claude/skills/robot-contract/scripts/robot_can.py decode 180 "10 00 F6 FF 28 23 01 05"`

## Common contract bugs to check for in review

- Packing a C struct with `memcpy` (padding, host endianness). Use the byte helpers in `robot_can.h`.
- Heading not wrapped to [-180, 180) before scaling to int16 0.01 deg (18000 fits, 36000 does not).
- Treating uint8 sequence numbers as ordered. They wrap 255 -> 0, so compare for equality only.
- Publishing a scan assembled from two different SCAN_CMD seqs, or with a missing block.
- Using the pose at SCAN_END time instead of the pose held when SCAN_CMD was sent.
- Reading order reversed (the LDS02RR spins clockwise). Reading i must be CCW from the front (LID-5).
