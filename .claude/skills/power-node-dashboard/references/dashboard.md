# Broker and dashboard on the laptop

## Mosquitto (2.x; Windows default `C:\Program Files\mosquitto`)

1. Since Mosquitto 2.0, a broker without a `listener` line accepts only localhost, so the robot node
   cannot connect. Use the project config (run from the repository root):
   ```powershell
   & "C:\Program Files\mosquitto\mosquitto.exe" -c ".claude\skills\power-node-dashboard\assets\mosquitto-robot.conf" -v
   ```
   If the "Mosquitto Broker" Windows service is running, it already holds port 1883. Stop it first
   (`Stop-Service mosquitto`, admin) or give the config another port.
2. Windows Firewall: allow inbound TCP 1883 (admin PowerShell):
   `New-NetFirewallRule -DisplayName "MQTT 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow -Profile Private,Public`
   Classroom Wi-Fi is often the Public profile, which is why the rule lists both.
3. The robot node's broker URI is the laptop's Wi-Fi IPv4 address (`ipconfig`), e.g. `mqtt://192.168.1.20`.
   It changes between networks, so make it configurable (menuconfig / NVS), not hard-coded.
4. Check from the laptop: `mosquitto_sub -h <that IP> -t "robot/#" -v` (with the IP, not localhost, which
   proves the listener is open), then `python tools/mqtt_stub.py --host <IP> --play robot`.
5. Some guest networks isolate clients from each other, and then nothing gets through. Use a phone hotspot or a
   travel router for the demo, with both laptop and robot on it.

## paho-mqtt v2 client pattern (installed; `mqtt_stub.py` uses the same API)

The network loop runs in its own thread (`loop_start`). GUI toolkits (tkinter, matplotlib's
TkAgg) are **not thread-safe**, so callbacks only put messages on a queue and the GUI thread drains it.
```python
import json, queue
import paho.mqtt.client as mqtt

inbox = queue.Queue()

def on_connect(c, userdata, flags, reason_code, properties):
    c.publish("robot/remote/status", "online", qos=1, retain=True)
    c.subscribe("robot/#", qos=1)

def on_message(c, userdata, msg):
    inbox.put((msg.topic, msg.payload.decode("utf-8", "replace"), msg.retain))

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dashboard")
client.will_set("robot/remote/status", "offline", qos=1, retain=True)
client.on_connect, client.on_message = on_connect, on_message
client.connect(host, 1883, keepalive=10)
client.loop_start()

def close():                                   # PWR-4: the will does not fire on a clean exit
    client.publish("robot/remote/status", "offline", qos=1, retain=True).wait_for_publish(2)
    client.loop_stop(); client.disconnect()
```
With tkinter: `root.protocol("WM_DELETE_WINDOW", lambda: (close(), root.destroy()))`, and a
`root.after(50, poll)` loop that drains `inbox` and redraws. Wrap `close()` in `try/finally` for Ctrl+C too.

## Remote (PWR-4)

- Buttons or keys: manual, scan, stop (+ auto, start for OPT-1) -> `robot/remote/cmd`, QoS 1, not retained.
  A retained `stop` would replay to the robot node on every reconnect.
- Driving: while a key is held, publish `{"l": mm/s, "r": mm/s}` on `robot/remote/drive` every 100 ms (QoS 0).
  On release, stop publishing. The robot node's 300 ms timeout then sends mode 0. (Sending one
  `{"l":0,"r":0}` on release also makes stopping quicker.) Limit the speeds to what group 1 supports.
- Show which mode the robot reports (`robot/mode`), not the button last pressed.

## Map and numbers (PWR-5, contract 4.3)

For each `robot/lidar/scan` payload `s`, plot the points of the valid readings:
```python
import math
def scan_points(s):
    pts = []
    for i, d in enumerate(s["d"]):
        if d:                                            # 0 = no reading
            phi = math.radians(s["h"] + i)
            pts.append((s["x"] + d * math.cos(phi), s["y"] + d * math.sin(phi)))
    return pts
```
- Plot with an **equal aspect ratio** (`ax.set_aspect("equal")`). x points where the robot faced at the start
  and y to its left. Plotting x to the right and y up gives the usual CCW-positive view.
- Mark each scan's pose (an arrow at h), list each scan's seq, width and length, and show `turn` against
  ODOM's heading change. The demo checks the lidar's turns against ODOM's.
- Odometry trail from `robot/drive/odom` (200 ms).
- Append every scan to a `scans.jsonl` file. OPT-5 asks for the map drawn from a recorded file, both one you write for
  a rectangular room of known size and one recorded by group 2. Build "load file" into the same drawing code.

## Node status panel (PWR-5)

| power status | drive / lidar shown as |
|---|---|
| online | their own retained status (online / offline) |
| offline or never seen | **unknown**, whatever their retained value says |

Also show the remote's own connection state, and power telemetry (pack mV, rail mV, state).
Demo checks: the F446 unplugged -> lidar offline within 1 s. The robot node switched off -> power offline within ~15 s.
