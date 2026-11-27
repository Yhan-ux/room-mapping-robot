# Dashboard and remote (PWR-4, PWR-5, OPT-1 buttons, OPT-5)

The laptop program that drives the robot and draws the map. It is the robot's remote and the only
thing the operator looks at during the demo.

```
pip install -r requirements.txt                          # paho-mqtt only
python dashboard.py --host <laptop IP>                    # opens http://127.0.0.1:8080 in the browser
python dashboard.py --no-mqtt --load ../logs/room-4000x3000.jsonl   # replay a file, no broker (OPT-5)
python make_room.py --room 4000 3000                      # write a test room of known size (OPT-5)
python -m unittest -v                                     # 35 unit tests (core.py, hub.py)
```

### From a phone

```
python dashboard.py --host <laptop IP> --lan
```

The terminal and the **Phone** button on the laptop page show a link such as `http://192.168.43.10:8080/?key=482913`.
Put the phone on the same Wi-Fi or hotspot as the laptop and open it. The first time, allow the port in an
Administrator PowerShell (the Phone dialog shows the exact command):
`New-NetFirewallRule -DisplayName "Robot dashboard 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private,Public`

- The phone page puts STOP, Manual/Scan and a large hold-to-drive pad first, with node status and the battery in the header.
- Without the key (it changes every run, or set `--key`) a device can see nothing and send nothing.
- A phone can drive, stop, scan and change mode only. Quit, Load, Clear and Save PNG work only on the laptop.
- The laptop program stays the only MQTT client. If the phone loses Wi-Fi or its screen locks, the drive messages
  stop and the robot node's 300 ms timeout holds the robot.

Close with **Quit** on the page or **Ctrl+C** in the terminal: both publish `robot/remote/status offline`
first (PWR-4). Closing only the browser tab leaves the program running.

Optional: copy `config.example.json` to `config.local.json` (ignored by git) to set the broker address,
the speed limit (ask group 1 for the robot's top speed), the battery thresholds drawn on the pack chart, and the
robot's outline on the map (`robot_front_mm`, `robot_back_mm`, `robot_half_width_mm`, `lidar_radius_mm`, in mm from
the lidar axis). The outline defaults to the SYS-9 limits (front edge 300 mm, sides 200 mm); put in group 1's real
chassis size when they have it.

## Using it

| Control | What it does | MQTT |
|---|---|---|
| **STOP**, Space or Esc | stop at once | `robot/remote/cmd` `stop` |
| **Manual \| Auto** switch (M for manual) | change mode. The switch shows the mode the robot node *reports* on `robot/mode`, not the last button pressed; neither side is lit while it is `stopped`, or while the robot node is offline (its retained mode may be stale, as for drive and lidar in PWR-5). After a click the side is outlined for 2 s; if the robot node has not reported the new mode by then, a message says so (e.g. auto mode not built, OPT-1) | `robot/remote/cmd` `manual` / `auto` |
| **Scan** (C) | take a scan; the robot stops first | `robot/remote/cmd` `scan` |
| **Start** (OPT-1) | run auto mode; enabled only while the robot node reports `auto` | `robot/remote/cmd` `start` |
| Arrows / WASD, or hold a pad button | drive while held | `robot/remote/drive` `{"l","r"}` every 100 ms; one `{0,0}` on release |
| Speed slider | forward speed; turning uses half of it per wheel | |
| Load file, Save PNG, Clear map | replay a `.jsonl`; save the map to `logs/`; empty the map | |
| Keyboard button or `?` | the list of keys and mouse actions. Behind an open dialog only stop works (Space, Esc); Esc also closes it | |

The message under STOP says why the robot will not move: no broker connection, robot node offline, battery
critical, robot stopped (press Manual), or lidar offline. The result of each action (command sent or not, scan
received, file loaded, map saved) appears as a short notice in the bottom-right corner; warnings and errors stay
longer, and each can be dismissed. If the page loses focus while a key is held, the key is released.

Every scan field the page shows is checked to be a number before it is drawn or listed (`core.parse_scan`), so a
malformed or hostile message on the broker is dropped and logged instead of reaching the page.

**Top bar:** broker link, the reported mode, the latest room size, what is being recorded (or which file is shown)
and the session time since the dashboard started.

**Map:** walls and obstacles as lines (neighbouring readings joined when close, gaps left open), the explored
floor shaded, each scan's pose numbered with its heading, the odometry path dashed, and the robot's outline to
scale with its lidar circle and heading line (red while stopped, grey when its pose is stale; a small wedge when
zoomed too far out to draw it). The selected scan (click its number or its row) is orange. **Filters** in the
map's title bar turns the layers on and off (remembered in this browser). Scroll to zoom, drag to pan,
double-click or **Fit** to fit, **Follow** to keep the robot centred. The cursor position is shown in metres.

**Panels:** node status with the time each node has been in its state, as seen by the dashboard (drive and lidar
**unknown** while the robot node is offline, PWR-5; PWR-11 checks a node goes offline within 1 s of its frames
stopping). Battery: the pack voltage and state, a strip chart of the last 60 s with the low and critical
thresholds (a load step shows as a dip that does not change the state, DSP-P-2), and the 5 V rail against
4.75-5.25 V. The pose. The room: length and width of the selected scan, the lidar's turn against ODOM's heading
change (the demo compares them; more than 10° is flagged), and the lidar speed when that scan was taken (the
robot node copies it from LIDAR_STATUS; the target is 300 rpm). Below the map, the scan list and the event log.

**Recordings (in `../logs/`, one set per live run, each file created at its first message):**

| File | One row per | Columns | Evidence for |
|---|---|---|---|
| `scans-<date>-<time>.jsonl` | `robot/lidar/scan` | the whole scan payload + time | PWR-5, OPT-5 replay, DSP-L |
| `telemetry-<date>-<time>.csv` | `robot/power/telemetry` (1 s) | `t_s, time, pack_mv, rail5_mv, state` | PWR-7 (against the multimeter at `time`), PWR-8 (battery life), DSP-P-2 (states under a load step) |
| `odom-<date>-<time>.csv` | `robot/drive/odom` (200 ms) | `t_s, time, x_mm, y_mm, h_deg, state` | the path, ODOM vs lidar turn, odometry drift |

`t_s` is seconds since the dashboard started, for plots, and `time` is the wall clock. The voltages are what the robot
node reports (already filtered to 10 Hz, sent every 1 s): raw ADC samples for DSP-P have to be logged on the
robot node itself. Nothing is recorded with `--no-mqtt`.

## How it is built

```
 MQTT broker  <-->  Link (paho thread)  -->  Hub (state, log, recording)  -->  web page (SSE stream)
                         ^                                                          |
                         +----------------------  POST /api/cmd, /api/drive  <------+
```

- `dashboard.py`: the MQTT link (last will `offline` on `robot/remote/status`, `online` on connect,
  subscribes to `robot/#`; its own client id per run, because a broker kicks off the older of two clients with the
  same id), and a small web server that serves `web/` and streams events. It listens on **127.0.0.1 only**, or with
  `--lan` also on the Wi-Fi for a phone with the key. Commands from any other web site are refused (Origin check).
- `hub.py`: the state the page shows. The node-status rule and the time in each state, mode, telemetry with
  staleness (3 s) and the last 2 minutes of it for the chart, pose and path,
  scans with their list rows, the event log, and the recordings (scans `.jsonl`, telemetry and odom `.csv`, see above)
  (one file per run). No network code, so it is unit-tested (`test_hub.py`).
- `core.py`: the contract maths: map points `X = x + d cos(h + i)`, `Y = y + d sin(h + i)`, scan checks, the
  unknown rule, turn against ODOM (`test_core.py`).
- `web/`: `index.html` (layout), `style.css` (light and dark themes), `map.js` (the map), `app.js` (events,
  commands, driving). No internet needed.
- `make_room.py`: writes a rectangular room of known size with the stub's geometry, for OPT-5.

Why a web page: tkinter cannot easily look like a modern control panel, and a browser canvas draws the map
fast with zoom and pan. The Python program still does everything that matters for the contract (MQTT, the
will, `offline` on close, recording), so the page is only the display and the buttons.

## Test evidence (against `tools/mqtt_stub.py --play robot`, local Mosquitto 2.x, Edge)

| Test | Result |
|---|---|
| Unit tests | 35 / 35 pass |
| Hold ↑ for 1 s | 11-12 `robot/remote/drive` `{"l": 200, "r": 200}`, then one `{"l": 0, "r": 0}` |
| C × 4, Space | `scan` × 4 and `stop` on `robot/remote/cmd`, not retained |
| 4 scans of the 4000 × 3000 mm stub room | drawn at their poses; length 4005-4006, width 3004; turn +90.0 vs ODOM +90.0 |
| `lidar off` in the stub | lidar OFFLINE and "Lidar offline" warning within 0.8 s |
| stub killed | robot node OFFLINE, drive and lidar UNKNOWN |
| Quit on the page | `robot/remote/status offline` published, program exits 0 |
| Replay `room-5200x2400.jsonl` (15 mm noise) without broker | 7 scans drawn; lengths 5199-5224, widths 2395-2413 |
| Phone (Pixel 7 emulation, over the laptop's LAN address, `--lan`) | no key or wrong key: 403 and a banner; Quit with the key: 403 (laptop only); laptop-only buttons hidden |
| Phone: touch-hold ▲ for 1 s | 10 `{"l": 200, "r": 200}` 100 ms apart, then `{"l": 0, "r": 0}` 100 ms after release; Scan × 3 and STOP sent |
