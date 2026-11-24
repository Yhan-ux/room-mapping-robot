"""LDS02RR packet tool: decode raw captures, or synthesize a valid stream for testing.

    python lds_packets.py make --room 4000 3000 --pos 1200 1200 --heading 0 --revs 20 --out room.bin
    python lds_packets.py make --room 4000 3000 --corrupt 0.05 --port COM7   # real-time to a USB-UART
    python lds_packets.py decode capture.bin [--front-offset N] [--json scan.json]
    python lds_packets.py --selftest

Packet: 0xFA, index 0xA0..0xF9, speed (RPM*64, LE), 4 x [dist LSB, dist MSB|flags, strength LE],
checksum (XV-11, LE). Raw angle 4*(index-0xA0)+j runs clockwise; contract reading i (CCW from the
robot front) = raw[(front_offset - i) % 360].
"""

import argparse
import json
import math
import random
import statistics
import sys
import time

START, IDX_LO, IDX_HI, PKT = 0xFA, 0xA0, 0xF9, 22
RANGE_MIN, RANGE_MAX = 150, 6000


def checksum(p20):
    chk32 = 0
    for i in range(10):
        chk32 = ((chk32 << 1) + (p20[2 * i] | (p20[2 * i + 1] << 8))) & 0xFFFFFFFF
    return ((chk32 & 0x7FFF) + (chk32 >> 15)) & 0x7FFF


def build_packet(idx, rpm, dists, strength=500):
    """idx 0..89; dists: 4 values in mm, 0 -> sent with the invalid flag."""
    b = bytearray([START, IDX_LO + idx])
    sp = int(round(rpm * 64))
    b += bytes([sp & 0xFF, sp >> 8])
    for d in dists:
        if d:
            b += bytes([d & 0xFF, (d >> 8) & 0x3F, strength & 0xFF, strength >> 8])
        else:
            b += bytes([0x00, 0x80, 0x00, 0x00])           # bit 7: invalid
    c = checksum(b)
    b += bytes([c & 0xFF, c >> 8])
    return bytes(b)


class Parser:
    """Same algorithm as the C parser in references/lds02rr.md."""

    def __init__(self):
        self.buf, self.ok, self.bad = bytearray(), 0, 0

    def feed(self, byte):
        if not self.buf:
            if byte == START:
                self.buf.append(byte)
            return None
        if len(self.buf) == 1 and not (IDX_LO <= byte <= IDX_HI):
            self.buf.clear()
            return self.feed(byte)
        self.buf.append(byte)
        if len(self.buf) < PKT:
            return None
        pkt = bytes(self.buf)
        self.buf.clear()
        c = checksum(pkt[:20])
        if pkt[20] == (c & 0xFF) and pkt[21] == (c >> 8):
            self.ok += 1
            return pkt
        self.bad += 1
        for x in pkt[1:]:                                  # resync inside the failed bytes
            self.feed(x)
        return None


def decode_packet(pkt):
    idx = pkt[1] - IDX_LO
    rpm = (pkt[2] | (pkt[3] << 8)) / 64.0
    d = []
    for j in range(4):
        q = pkt[4 + 4 * j: 8 + 4 * j]
        v = 0 if q[1] & 0xC0 else (q[0] | ((q[1] & 0x3F) << 8))
        d.append(v if RANGE_MIN <= v <= RANGE_MAX else 0)
    return idx, rpm, d


def revolutions(data):
    """Yield (raw[360], packets_seen, rpm_list) per completed revolution; plus parser."""
    p = Parser()
    raw, seen, rpms, last = [0] * 360, set(), [], None
    for byte in data:
        pkt = p.feed(byte)
        if pkt is None:
            continue
        idx, rpm, d = decode_packet(pkt)
        if last is not None and idx < last and seen:
            yield raw, len(seen), rpms, p
            raw, seen, rpms = [0] * 360, set(), []
        raw[4 * idx: 4 * idx + 4] = d
        seen.add(idx)
        rpms.append(rpm)
        last = idx
    yield raw, len(seen), rpms, p


def to_contract(raw, front_offset):
    return [raw[(front_offset - i) % 360] for i in range(360)]


def room_scan(px, py, h_deg, w, l):
    """Contract-ordered scan (reading i CCW from the front) in a w x l room."""
    out = []
    for i in range(360):
        phi = math.radians(h_deg + i)
        c, s = math.cos(phi), math.sin(phi)
        tx = (w - px) / c if c > 1e-9 else (-px / c if c < -1e-9 else math.inf)
        ty = (l - py) / s if s > 1e-9 else (-py / s if s < -1e-9 else math.inf)
        d = round(min(tx, ty))
        out.append(d if RANGE_MIN <= d <= RANGE_MAX else 0)
    return out


def make_stream(a):
    d = room_scan(a.pos[0], a.pos[1], a.heading, a.room[0], a.room[1])
    raw = [0] * 360
    for i in range(360):                                   # place contract reading i at its raw angle
        raw[(a.front_offset - i) % 360] = d[i]
    rng = random.Random(a.seed)
    for _ in range(a.revs):
        for idx in range(90):
            rpm = a.rpm + rng.uniform(-2, 2)
            pkt = bytearray(build_packet(idx, rpm, raw[4 * idx: 4 * idx + 4]))
            if a.corrupt and rng.random() < a.corrupt:
                pkt[rng.randrange(2, PKT)] ^= 1 << rng.randrange(8)
            yield bytes(pkt)


def cmd_make(a):
    if a.port:
        import serial                                      # pip install pyserial
        with serial.Serial(a.port, 115200) as s:
            period = PKT / 9900.0 * 300.0 / a.rpm          # seconds per packet at this rpm
            t = time.perf_counter()
            while True:
                for pkt in make_stream(a):
                    s.write(pkt)
                    t += period
                    time.sleep(max(0.0, t - time.perf_counter()))
                a.seed += 1
    blob = b"".join(make_stream(a))
    with open(a.out, "wb") as fh:
        fh.write(blob)
    print(f"wrote {len(blob)} bytes ({a.revs} revolutions) to {a.out}")


def cmd_decode(a):
    with open(a.file, "rb") as fh:
        data = fh.read()
    revs = list(revolutions(data))
    p = revs[-1][3]
    full = [r for r in revs if r[1] == 90]
    rpms = [x for r in revs for x in r[2]]
    total = p.ok + p.bad
    print(f"bytes {len(data)}, packets ok {p.ok}, checksum failures {p.bad}"
          f" ({100.0 * p.bad / total if total else 0:.2f} %)")
    print(f"revolutions {len(revs)}, complete {len(full)}")
    if rpms:
        print(f"rpm mean {statistics.mean(rpms):.1f}, sd {statistics.pstdev(rpms):.2f}")
    # Use the last revolution with the best packet coverage; readings of lost packets stay 0,
    # as they would on the F446.
    inner = revs[1:-1] or revs                     # first/last may be partial captures
    best = max(r[1] for r in inner)
    raw, n_pk = next(r for r in reversed(inner) if r[1] == best)[:2]
    d = to_contract(raw, a.front_offset)
    print(f"scan used: {n_pk}/90 packets; contract readings 0/90/180/270:",
          [d[i] for i in (0, 90, 180, 270)], f"valid {sum(1 for v in d if v)}/360")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(d, fh)
        print(f"scan (contract order) -> {a.json}")


def selftest():
    class A:
        room, pos, heading, front_offset, revs, rpm, corrupt, seed = (4000, 3000), (1200, 1200), 0, 37, 3, 300, 0.0, 1
    a = A()
    clean = b"".join(make_stream(a))
    assert len(clean) == 3 * 90 * PKT
    revs = [r for r in revolutions(clean) if r[1] == 90]
    assert len(revs) == 3 and revs[-1][3].bad == 0
    want = room_scan(1200, 1200, 0, 4000, 3000)
    assert to_contract(revs[0][0], 37) == want
    a.corrupt, a.revs = 0.2, 20
    noisy = b"".join(make_stream(a))
    p = list(revolutions(noisy))[-1][3]
    assert p.bad > 0 and p.ok + p.bad >= 0.95 * 20 * 90, (p.ok, p.bad)
    print(f"lds_packets selftest: OK (corrupted stream: {p.ok} ok, {p.bad} dropped)")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--room", nargs=2, type=int, default=[4000, 3000], metavar=("W", "L"))
    m.add_argument("--pos", nargs=2, type=float, default=[1200, 1200], metavar=("X", "Y"))
    m.add_argument("--heading", type=float, default=0.0)
    m.add_argument("--front-offset", type=int, default=0, help="raw angle of the robot front")
    m.add_argument("--rpm", type=float, default=300.0)
    m.add_argument("--revs", type=int, default=20)
    m.add_argument("--corrupt", type=float, default=0.0, help="fraction of packets with a flipped bit")
    m.add_argument("--seed", type=int, default=1)
    m.add_argument("--out", default="lds_stream.bin")
    m.add_argument("--port", help="stream to this serial port in real time instead of a file")
    d = sub.add_parser("decode")
    d.add_argument("file")
    d.add_argument("--front-offset", type=int, default=0)
    d.add_argument("--json", help="write the last complete scan, contract order")
    a = ap.parse_args()
    (cmd_make if a.cmd == "make" else cmd_decode)(a)


if __name__ == "__main__":
    main()
