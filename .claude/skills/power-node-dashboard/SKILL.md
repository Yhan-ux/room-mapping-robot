---
name: power-node-dashboard
description: Group 3 of the room-mapping robot. Covers the 18650 pack (3S limit under the TB6612FNG's 13.5 V, protection board, fuse, switch), the 5 V rail, ADC1 voltage dividers and battery states with hysteresis, and the ESP32 robot node — modes (manual/auto/stopped), the stop button and stop path, DRIVE_CMD streaming, SCAN_CMD and scan assembly, the STOP rules (node silent, battery critical, wall ahead, broker lost), node status online/offline, and the robot's only MQTT link with last will. Also covers the Mosquitto broker on this laptop and the dashboard (remote control, map from scans at their poses, width/length, node status, publishing offline on close). Use this skill whenever the user works on the battery pack, fuse, buck converter, voltage dividers, POWER/telemetry, the robot node's state machine or stop button, MQTT/Mosquitto connection problems, the laptop dashboard or remote, or PWR-1..PWR-11 tests — even if they only say "the robot doesn't stop when Wi-Fi drops" or "the dashboard can't connect".
---

# Power, remote and dashboard (group 3)

The group delivers (spec Tables 1, 9, 14, 19): the pack, the 5 V rail and the power wiring, the
robot node ESP32 (the robot's **only** MQTT client and the sender of STOP, DRIVE_CMD, SCAN_CMD and
POWER), and the laptop dashboard and remote. Plus the DSP part (voltage decimation filter and
battery states, `robot-dsp`) and the CAO part (the stop path, `robot-cao`). ESP-IDF details:
`esp32-idf`. Frames and topics: `robot-contract`.

References in this skill:
- `references/robot-node.md`: the robot node's tasks, mode state machine, every timeout,
  scan assembly, status publishing and the stop path. Read it before writing robot-node code.
- `references/dashboard.md`: the Mosquitto setup on the dashboard laptop, a paho-mqtt v2 client pattern
  that is safe with a GUI, the map maths, and the PWR-4/PWR-5 behaviours.
- `assets/mosquitto-robot.conf`: a broker config that accepts the robot over Wi-Fi.

## Power design (PWR-1, PWR-6..8, SYS-8)

- **Pack voltage:** the TB6612FNG's motor supply is at most 13.5 V (15 V absolute). A fully charged
  Li-ion cell is 4.2 V, so **3S (12.6 V full)** is the only series count that fits. 4S is 16.8 V and would
  destroy the driver. Add cells in parallel (3S2P) for capacity if needed.
- Order on the positive lead: protection board -> **fuse** -> **power switch** -> loads (PWR-1).
  - Size the fuse from SYS-10 numbers: above the normal peak (both motors accelerating plus the rail) and
    below the protection board's and wiring's ratings. Group 1's stall current decides it.
  - Check the protection board's continuous and over-current ratings against the same numbers.
- **5 V rail:** a buck converter, not a linear regulator (12.6 V -> 5 V at ~1.5 A would burn ~11 W in a linear
  part). Load = lidar motor (up to ~1 A) + lidar electronics + Nucleo + 2 x ESP32 (Wi-Fi peaks of a few
  hundred mA) + transceivers. Get each figure from groups 1 and 2 (SYS-10), add margin, and state the load you test
  PWR-6 at (4.75-5.25 V).
- Boards on the rail: ESP32 DevKitC through its 5V pin, Nucleo through **E5V with JP5 on E5V**.
  Never rail and USB at once (spec Section 9). All grounds joined: pack -, driver, rail and CAN GND (SYS-8).
- **Dividers to ADC1** (`esp32-idf/references/drivers.md#adc`): with 12 dB attenuation the
  calibrated range is ~150-2450 mV (+/-60 mV). Scale the highest expected voltage to about 2.2-2.4 V:
  - pack: 13.5 V x k <= 2.4 V -> k ~ 0.17 (e.g. 100 k / 20-22 k)
  - rail: 5.25 V x k <= 2.4 V -> k ~ 0.42-0.45 (e.g. 22 k / 18 k)
  Measure the real ratio with a multimeter and use it in code (PWR-7: within 5 % of the meter). Add 100 nF at
  each ADC pin. OPT-8 asks for a designed RC low-pass there.
- **Battery states (DSP-P-2):** `ok` / `low` / `critical` on the *filtered* pack voltage, each with a stated
  hysteresis, so that a load step (motors starting) alone does not change the state. Example
  starting points for 3S Li-ion: low below ~10.5 V (3.5 V/cell), critical below ~9.9 V (3.3 V/cell),
  0.2-0.3 V hysteresis. Choose, measure the sag at a load step, adjust, and state the result.
- **Battery life (PWR-8):** usable capacity from full to `low` (from the cell datasheet's discharge curve)
  divided by the robot's total current, with the currents from SYS-10. Stay with the pack during any
  battery test. Charge only with a Li-ion charger, never unattended.

## Robot node in one screen (details in `references/robot-node.md`)

- Modes: `manual`, `auto` (OPT-1), `stopped`, published retained on `robot/mode`.
- Every 100 ms: DRIVE_CMD (mode 1 with the remote's l/r in manual, otherwise mode 0).
- Manual with no `robot/remote/drive` for 300 ms -> mode 0 (this is what makes PWR-9 pass when the laptop's Wi-Fi goes off).
- `scan` -> mode 0, then SCAN_CMD with a new seq. Snapshot the latest ODOM pose **at that moment**.
  Collect 120 SCAN_DATA + SCAN_END + ROOM with that seq and publish `robot/lidar/scan` only if all arrived.
- STOP (0x010) on: the button (1), remote `stop` (2), POWER critical (3), front distance < 300 mm and != 0 while
  moving forward (4), ODOM missing 500 ms (5), broker lost. Then mode `stopped`, keep sending mode 0,
  and leave only on `manual`/`auto` from the remote.
- Node status: `robot/drive/status` and `robot/lidar/status` online while ODOM / LIDAR_STATUS arrive,
  offline after 500 ms without (PWR-11: within 1 s).
- MQTT: last will `offline` on `robot/power/status`, publish `online` retained once connected (SYS-4),
  keepalive 10 s. **Nothing on the stop path or the CAN path may wait on MQTT** (SYS-3).
- The stop path is the CAO-P subject: the button ISR -> (task wake) -> TWAI transmit -> `on_tx_done`.
  Pin it to core 1 at a priority above everything there. Wi-Fi is priority 23 on core 0.

## Dashboard in one screen (details in `references/dashboard.md`)

- Broker: Mosquitto 2.x on the dashboard laptop (Windows default `C:\Program Files\mosquitto`). Since 2.0 it accepts only
  localhost unless configured. Run it with `assets/mosquitto-robot.conf` and open TCP 1883 in Windows Firewall.
- Remote (PWR-4): manual / scan / stop (+ auto / start), and drive `{"l","r"}` every 100 ms while a key is held.
  Will `offline` on `robot/remote/status`. **Publish `offline` yourself before the program closes.** A clean
  disconnect does not fire the will.
- Map (PWR-5): each scan drawn at its own pose with `X = x + d cos(h + i)`, `Y = y + d sin(h + i)`, equal axis
  scales, plus each scan's width and length. Node status panel: drive and lidar show **unknown** while
  `robot/power/status` is offline.
- Save every scan to a JSONL file. OPT-5 replays a recorded file, and it is your evidence for the demo.

## Testing against the stubs (SYS-5, PWR-9, PWR-11)

- Dashboard alone: `python tools/mqtt_stub.py --host localhost --play robot` (fake robot node; type
  `lidar off` to test the offline display).
- Robot node alone: `python tools/mqtt_stub.py --host <laptop IP> --play remote` (fake dashboard: `drive 200 200 3`,
  `scan`, `stop`), with `can_stub` on the bus playing the drive and the lidar.
  - PWR-9: every command appears in the stub's printout and DRIVE_CMD follows on the CAN stub. Wi-Fi off while
    driving -> mode 0 within 500 ms.
  - PWR-11: odom follows ODOM; a whole scan is published with the pose held at SCAN_CMD; a scan with one
    frame withheld is not; each node goes offline within 1 s of its frames stopping.
- Watch everything: `"C:\Program Files\mosquitto\mosquitto_sub.exe" -h localhost -t "robot/#" -v`
