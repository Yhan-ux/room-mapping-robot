"""CAN codec for the room-mapping robot (specification Section 4.1).

Mirrors assets/robot_can.h. Use it to decode frames from logs or stub output, to make
test frames, and to check that firmware packs bytes the way the contract says.

    python robot_can.py decode 180 "10 00 F6 FF 28 23 01 05"
    python robot_can.py decode 0x380 0100DC05000000E803
    python robot_can.py encode DRIVE_CMD mode=1 seq=7 a=200 b=-200
    python robot_can.py log < capture.txt     # lines like "0x180 10 00 ..." or "180#1000F6FF..."
    python robot_can.py --selftest

Import it too:  from robot_can import encode, decode
"""

import re
import struct
import sys

# name: (id, struct format after '<', field names, dlc)
FRAMES = {
    "STOP":         (0x010, "B",     ("reason",), 1),
    "DRIVE_CMD":    (0x100, "BBhh",  ("mode", "seq", "a", "b"), 6),
    "ODOM":         (0x180, "hhhBB", ("x_mm", "y_mm", "heading_cdeg", "state", "cmd_seq"), 8),
    "SCAN_CMD":     (0x200, "B",     ("seq",), 1),
    "LIDAR_STATUS": (0x280, "HHBB",  ("speed_drpm", "front_mm", "state", "last_scan_seq"), 6),
    "POWER":        (0x300, "HHB",   ("pack_mv", "rail5_mv", "state"), 5),
    "SCAN_END":     (0x340, "Bhhh",  ("seq", "turn_deg", "corr_e4", "hc_cdeg"), 7),
    "ROOM":         (0x360, "BHH",   ("seq", "length_mm", "width_mm"), 5),
    "SCAN_DATA":    (0x380, "BBHHH", ("seq", "block", "d0_mm", "d1_mm", "d2_mm"), 8),
}
BY_ID = {v[0]: k for k, v in FRAMES.items()}

HC_NONE = 0x7FFF
STOP_REASON = {1: "stop button", 2: "remote", 3: "battery critical", 4: "wall ahead", 5: "node silent"}
MODE = {0: "hold", 1: "wheel speeds", 2: "move", 3: "turn"}
ODOM_STATE = {0: "holding", 1: "moving", 2: "move done", 3: "stopped"}
LIDAR_STATE = {0: "spinning up", 1: "ready", 2: "scanning", 3: "scan done", 4: "fault"}
POWER_STATE = {0: "ok", 1: "low", 2: "critical"}


def encode(name, **fields):
    """Return (can_id, bytes) for frame `name` with the given fields."""
    can_id, fmt, names, _ = FRAMES[name]
    if name == "SCAN_END":
        fields.setdefault("hc_cdeg", HC_NONE)
    missing = [n for n in names if n not in fields]
    if missing:
        raise ValueError(f"{name}: missing fields {missing}")
    return can_id, struct.pack("<" + fmt, *(int(fields[n]) for n in names))


def decode(can_id, data):
    """Return (name, dict of fields) for one frame; raises on unknown id or short data."""
    if can_id not in BY_ID:
        raise ValueError(f"unknown CAN id 0x{can_id:03X}")
    name = BY_ID[can_id]
    _, fmt, names, dlc = FRAMES[name]
    data = bytes(data)
    if name == "SCAN_END" and len(data) in (5, 6):     # hc is optional
        data = data[:5] + struct.pack("<h", HC_NONE)
    if len(data) < dlc:
        raise ValueError(f"{name}: {len(data)} bytes, contract says {dlc}")
    return name, dict(zip(names, struct.unpack_from("<" + fmt, data)))


def describe(can_id, data):
    """One human-readable line, with units and enum names."""
    name, f = decode(can_id, data)
    if name == "STOP":
        s = f"reason={f['reason']} ({STOP_REASON.get(f['reason'], '?')})"
    elif name == "DRIVE_CMD":
        s = f"mode={f['mode']} ({MODE.get(f['mode'], '?')}) seq={f['seq']} a={f['a']} b={f['b']}"
    elif name == "ODOM":
        s = (f"x={f['x_mm']} mm y={f['y_mm']} mm h={f['heading_cdeg'] / 100:.2f} deg "
             f"state={ODOM_STATE.get(f['state'], f['state'])} cmd_seq={f['cmd_seq']}")
    elif name == "LIDAR_STATUS":
        s = (f"speed={f['speed_drpm'] / 10:.1f} rpm front={f['front_mm']} mm "
             f"state={LIDAR_STATE.get(f['state'], f['state'])} last_scan={f['last_scan_seq']}")
    elif name == "POWER":
        s = (f"pack={f['pack_mv']} mV rail5={f['rail5_mv']} mV "
             f"state={POWER_STATE.get(f['state'], f['state'])}")
    elif name == "SCAN_END":
        hc = "none" if f["hc_cdeg"] == HC_NONE else f"{f['hc_cdeg'] / 100:.2f} deg"
        s = f"seq={f['seq']} turn={f['turn_deg']} deg corr={f['corr_e4'] / 10000:.4f} hc={hc}"
    elif name == "SCAN_DATA":
        k = f["block"]
        s = (f"seq={f['seq']} block={k} d[{3 * k}]={f['d0_mm']} d[{3 * k + 1}]={f['d1_mm']} "
             f"d[{3 * k + 2}]={f['d2_mm']}")
    else:
        s = " ".join(f"{k}={v}" for k, v in f.items())
    return f"0x{can_id:03X} {name:<12} {s}"


def parse_hex(text):
    return bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", text))


LOG_LINE = re.compile(r"(?:0x)?([0-9a-fA-F]{1,3})\s*[#:\s]\s*((?:[0-9a-fA-F]{2}\s*)+)")


def selftest():
    cases = [
        ("STOP", dict(reason=1)),
        ("DRIVE_CMD", dict(mode=1, seq=255, a=-200, b=200)),
        ("ODOM", dict(x_mm=-1234, y_mm=32767, heading_cdeg=-18000, state=2, cmd_seq=9)),
        ("SCAN_CMD", dict(seq=0)),
        ("LIDAR_STATUS", dict(speed_drpm=3000, front_mm=0, state=1, last_scan_seq=4)),
        ("POWER", dict(pack_mv=11800, rail5_mv=5010, state=0)),
        ("SCAN_END", dict(seq=3, turn_deg=-90, corr_e4=9876, hc_cdeg=HC_NONE)),
        ("ROOM", dict(seq=3, length_mm=4000, width_mm=0)),
        ("SCAN_DATA", dict(seq=3, block=119, d0_mm=150, d1_mm=0, d2_mm=6000)),
    ]
    for name, fields in cases:
        can_id, data = encode(name, **fields)
        assert len(data) == FRAMES[name][3], name
        got_name, got = decode(can_id, data)
        assert got_name == name and got == fields, (name, got, fields)
    # little-endian check against the contract: x = 16 mm -> bytes 10 00
    assert encode("ODOM", x_mm=16, y_mm=-10, heading_cdeg=9000, state=1, cmd_seq=5)[1] \
        == bytes.fromhex("1000F6FF28230105")
    # optional hc in SCAN_END
    assert decode(0x340, bytes.fromhex("03A6FF9426"))[1]["hc_cdeg"] == HC_NONE
    print("robot_can selftest: OK")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    if argv[0] == "--selftest":
        selftest()
    elif argv[0] == "decode" and len(argv) >= 3:
        print(describe(int(argv[1], 16), parse_hex(" ".join(argv[2:]))))
    elif argv[0] == "encode" and len(argv) >= 2:
        fields = dict(kv.split("=", 1) for kv in argv[2:])
        can_id, data = encode(argv[1].upper(), **{k: int(v, 0) for k, v in fields.items()})
        print(f"0x{can_id:03X} dlc={len(data)} {data.hex(' ').upper()}")
    elif argv[0] == "log":
        for line in sys.stdin:
            m = LOG_LINE.search(line)
            if not m:
                continue
            try:
                print(describe(int(m.group(1), 16), parse_hex(m.group(2))))
            except ValueError as e:
                print(f"?? {line.strip()}  ({e})")
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
