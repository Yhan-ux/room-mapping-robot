"""MQTT stub for the room-mapping robot (specification, SYS-5).

Plays the subsystems a group does not have, on the topics of Section 4.2, and
prints every message on robot/#.

    pip install paho-mqtt
    python mqtt_stub.py --host localhost --play robot      (test the dashboard)
    python mqtt_stub.py --host 192.168.1.20 --play remote  (test the robot node)
    python mqtt_stub.py --show            (print one of each payload, no broker)

The robot node is the robot's only MQTT client (2026-11-21), so the stub
plays either side of that one link:

    robot   the robot node, with the drive and the lidar behind it:
            robot/power/status (its will), robot/drive/status and
            robot/lidar/status, robot/drive/odom every 200 ms,
            robot/power/telemetry every 1 s, robot/mode; robot/lidar/scan
            each time scan appears on robot/remote/cmd, from a rectangular
            room, with the length and width the F446 would send in ROOM.
            Type "lidar off" or "lidar on" to drop or restore the lidar.
    remote  robot/remote/status; then type commands:
                drive L R SECONDS    robot/remote/drive every 100 ms
                manual | scan | stop | auto | start     robot/remote/cmd
                quit

Each played side is its own client, with a last will of offline on its
status topic, keep-alive 10 s. The pretend robot stands in a room of --room
W L millimeters and moves to the next of a few poses after each scan.
"""

import argparse
import json
import math
import sys
import threading
import time

KEEPALIVE_S = 10
SCAN_N = 360
RANGE_MIN_MM, RANGE_MAX_MM = 150, 6000
WALL_SECTOR_DEG = 5
SWAP_DEG = 45


def room_scan(px, py, h_deg, w, l):
    """360 distances in mm from (px, py) inside a w x l room; reading i lies
    i degrees counterclockwise from the heading. 0 where out of range."""
    out = []
    for i in range(SCAN_N):
        phi = math.radians(h_deg + i)
        c, s = math.cos(phi), math.sin(phi)
        tx = (w - px) / c if c > 1e-9 else (-px / c if c < -1e-9 else math.inf)
        ty = (l - py) / s if s > 1e-9 else (-py / s if s < -1e-9 else math.inf)
        d = round(min(tx, ty))
        out.append(d if RANGE_MIN_MM <= d <= RANGE_MAX_MM else 0)
    return out


def side(d, center):
    """Section 4.3: the median of the valid readings within WALL_SECTOR_DEG
    of a side; 0 for none."""
    v = sorted(d[(center + k) % SCAN_N]
               for k in range(-WALL_SECTOR_DEG, WALL_SECTOR_DEG + 1)
               if RANGE_MIN_MM <= d[(center + k) % SCAN_N] <= RANGE_MAX_MM)
    if not v:
        return 0
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def room(d, h):
    """Length along x and width along y, as ROOM carries them."""
    f, lf, b, rt = (side(d, c) for c in (0, 90, 180, 270))
    along = f + b if f and b else 0
    across = lf + rt if lf and rt else 0
    hh = abs((h + 180) % 360 - 180)
    if SWAP_DEG < hh < 180 - SWAP_DEG:
        along, across = across, along
    return round(along), round(across)


class Robot:
    """The pretend robot: a start point in the room and a few poses, in the
    contract's coordinates (x ahead at the start, y to the left)."""

    def __init__(self, w, l):
        self.w, self.l = w, l
        self.start = (w * 0.3, l * 0.4)          # room coordinates, mm
        self.poses = [(0, 0, 0), (500, 0, 0), (1000, 0, 0), (1000, 0, 90),
                      (1000, 500, 90)]
        self.i = 0
        self.seq = 0
        self.prev_h = 0

    @property
    def pose(self):
        return self.poses[self.i]

    def odom(self):
        x, y, h = self.pose
        return {"x": x, "y": y, "h": h, "state": 0}

    def scan(self):
        x, y, h = self.pose
        d = room_scan(self.start[0] + x, self.start[1] + y, h, self.w, self.l)
        self.seq += 1
        turn = (h - self.prev_h + 180) % 360 - 180
        self.prev_h = h
        length, width = room(d, h)
        scan = {"seq": self.seq, "x": x, "y": y, "h": h, "rpm": 300, "d": d,
                "turn": turn, "corr": 0.99, "length": length,
                "width": width}
        self.i = (self.i + 1) % len(self.poses)
        return scan


def show(robot):
    print("robot/drive/odom     ", json.dumps(robot.odom()))
    scan = robot.scan()
    short = dict(scan, d=scan["d"][:6] + ["..."])
    print("robot/lidar/scan     ", json.dumps(short))
    print("robot/power/telemetry",
          json.dumps({"pack_mv": 11800, "rail5_mv": 5010, "state": "ok"}))
    print("robot/mode           ", "manual")
    print("robot/remote/drive   ", json.dumps({"l": 200, "r": 200}))
    print("robot/remote/cmd     ", "manual | scan | stop | auto | start")


STATUS = {"robot": "robot/power/status", "remote": "robot/remote/status",
          "watch": "robot/watch/status"}


def client(name, host, port, on_message=None):
    import paho.mqtt.client as mqtt
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                    client_id=f"stub-{name}")
    status = STATUS[name]
    c.will_set(status, "offline", qos=1, retain=True)
    if on_message:
        c.on_message = on_message
    c.connect(host, port, keepalive=KEEPALIVE_S)
    c.loop_start()
    c.publish(status, "online", qos=1, retain=True)
    return c


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--play", nargs="*", default=[],
                    choices=["robot", "remote"])
    ap.add_argument("--room", nargs=2, type=int, default=[4000, 3000],
                    metavar=("W", "L"))
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    robot = Robot(*a.room)
    if a.show:
        show(robot)
        return

    lock = threading.Lock()
    clients = {}
    lidar_on = threading.Event()
    lidar_on.set()

    def printer(_c, _u, msg):
        text = msg.payload.decode("utf-8", "replace")
        if len(text) > 110:
            text = text[:107] + "..."
        flag = " (retained)" if msg.retain else ""
        print(f"{time.strftime('%H:%M:%S')}  {msg.topic}{flag}  {text}")
        if (msg.topic == "robot/remote/cmd" and text == "scan"
                and "robot" in clients and not msg.retain
                and lidar_on.is_set()):
            with lock:
                scan = robot.scan()
            clients["robot"].publish("robot/lidar/scan", json.dumps(scan),
                                     qos=1)

    watcher = client("watch", a.host, a.port, printer)
    watcher.publish("robot/watch/status", "", qos=1, retain=True)  # not a node
    watcher.subscribe("robot/#", qos=1)
    for name in a.play:
        clients[name] = client(name, a.host, a.port)
    if "robot" in clients:
        rb = clients["robot"]
        rb.publish("robot/mode", "manual", qos=1, retain=True)
        for node in ("drive", "lidar"):
            rb.publish(f"robot/{node}/status", "online", qos=1, retain=True)

    stop = threading.Event()

    def periodic():
        n = 0
        while not stop.wait(0.2):
            n += 1
            if "robot" in clients:
                with lock:
                    odom = robot.odom()
                clients["robot"].publish("robot/drive/odom", json.dumps(odom))
            if "robot" in clients and n % 5 == 0:
                clients["robot"].publish(
                    "robot/power/telemetry",
                    json.dumps({"pack_mv": 11800, "rail5_mv": 5010,
                                "state": "ok"}))

    threading.Thread(target=periodic, daemon=True).start()

    try:
        if "remote" in clients:
            rc = clients["remote"]
            print("drive L R SECONDS | manual | scan | stop | auto | start "
                  "| quit")
            for line in sys.stdin:
                words = line.split()
                if not words:
                    continue
                if words[0] == "quit":
                    break
                if words[0] == "drive" and len(words) == 4:
                    l, r, secs = int(words[1]), int(words[2]), float(words[3])
                    end = time.time() + secs
                    while time.time() < end:
                        rc.publish("robot/remote/drive",
                                   json.dumps({"l": l, "r": r}))
                        time.sleep(0.1)
                elif words[0] in ("manual", "scan", "stop", "auto", "start"):
                    rc.publish("robot/remote/cmd", words[0], qos=1)
                else:
                    print("?")
        elif "robot" in clients:
            print("lidar off | lidar on | quit")
            for line in sys.stdin:
                words = line.split()
                if words[:1] == ["quit"]:
                    break
                if words[:1] == ["lidar"] and words[1:] in (["on"], ["off"]):
                    if words[1] == "on":
                        lidar_on.set()
                    else:
                        lidar_on.clear()
                    clients["robot"].publish(
                        "robot/lidar/status",
                        "online" if words[1] == "on" else "offline",
                        qos=1, retain=True)
                else:
                    print("?")
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for name, c in clients.items():
            c.publish(STATUS[name], "offline", qos=1,
                      retain=True).wait_for_publish(2)
            c.loop_stop()
            c.disconnect()
        watcher.loop_stop()
        watcher.disconnect()


if __name__ == "__main__":
    main()
