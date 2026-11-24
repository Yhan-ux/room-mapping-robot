# LDS02RR lidar: packets, parser, ordering, motor

Sources: spec Table 2, Maker's Pet adapter schematic (`docs/datasheets/`), and the Kaia.ai LDS library
(`kaiaai/LDS`, where `LDS_LDS02RR` reuses the Neato XV-11 parser with `cw = true`).

## Stream

- UART 115,200 baud 8N1, 3.3 V TX, no RX. The lidar sends continuously while it spins.
- 22-byte packets, 90 packets per revolution, 4 readings each = 360 readings, one per degree.
- At 300 RPM: 5 rev/s, 450 packets/s, **9,900 bytes/s** (86 % of the line's 11,520 B/s), so an
  interrupt per byte means 9,900 interrupts/s (CAO-L-1).
- Distances are valid only near 300 RPM. The lidar has no speed control of its own: the F446 must close the loop.

## Packet layout (22 bytes)

| Byte | Content |
|---|---|
| 0 | start `0xFA` |
| 1 | index `0xA0`..`0xF9` (packet 0..89 of the revolution) |
| 2-3 | motor speed, uint16 little-endian, **RPM x 64** |
| 4-7, 8-11, 12-15, 16-19 | four readings, each: byte0 distance LSB; byte1 bits 0-5 distance MSB (14-bit mm), **bit 7 invalid**, **bit 6 strength warning**; bytes 2-3 signal strength uint16 LE |
| 20-21 | checksum, little-endian (15 bits) |

Raw angle of reading j (0..3) in packet `idx = byte1 - 0xA0`: `a = 4*idx + j`, running **clockwise**
for the LDS02RR. If either flag bit is set, the reading is invalid: report 0.

## Checksum (XV-11 algorithm)

```c
static bool lds_checksum_ok(const uint8_t *p)          // p = 22-byte packet
{
    uint32_t chk32 = 0;
    for (int i = 0; i < 10; i++) {                       // first 20 bytes as 10 LE words
        uint32_t w = (uint32_t)p[2 * i] | ((uint32_t)p[2 * i + 1] << 8);
        chk32 = (chk32 << 1) + w;
    }
    uint32_t c = ((chk32 & 0x7FFF) + (chk32 >> 15)) & 0x7FFF;
    return p[20] == (uint8_t)(c & 0xFF) && p[21] == (uint8_t)(c >> 8);
}
```

## Parser with resync (LID-3)

Find packets by the start byte. When a checksum fails, search the failed bytes for the next 0xFA
rather than skipping all 22, or a single corrupted byte can cost two packets.
```c
typedef struct { uint8_t buf[22]; uint8_t n; uint32_t ok, bad; } lds_parser_t;

bool lds_feed(lds_parser_t *p, uint8_t b);

static void lds_resync(lds_parser_t *p)          // replay bytes 1..21 of the failed packet
{
    uint8_t tmp[21];
    memcpy(tmp, p->buf + 1, sizeof tmp);
    p->n = 0;
    for (int i = 0; i < 21; i++) (void)lds_feed(p, tmp[i]);   // 21 bytes cannot complete a packet
}

bool lds_feed(lds_parser_t *p, uint8_t b)        // true -> p->buf holds a valid packet
{
    if (p->n == 0) { if (b == 0xFA) p->buf[p->n++] = b; return false; }
    if (p->n == 1 && (b < 0xA0 || b > 0xF9)) {   // not an index: maybe this byte is a new start
        p->n = 0;
        return lds_feed(p, b);
    }
    p->buf[p->n++] = b;
    if (p->n < 22) return false;
    if (lds_checksum_ok(p->buf)) { p->n = 0; p->ok++; return true; }
    p->bad++;
    lds_resync(p);
    return false;
}
```
Copy `p->buf` before feeding the next byte. `p->bad / (p->ok + p->bad)` over one minute is OPT-4.

## Decoding and assembling a revolution

```c
typedef struct { uint16_t raw[360]; uint32_t seen[3]; } rev_t;   // seen: 90-bit mask of packet indices

static void rev_add(rev_t *r, const uint8_t *pk)
{
    unsigned idx = pk[1] - 0xA0u;
    for (unsigned j = 0; j < 4; j++) {
        const uint8_t *q = pk + 4 + 4 * j;
        uint16_t d = (q[1] & 0xC0) ? 0 : (uint16_t)(q[0] | ((q[1] & 0x3F) << 8));
        r->raw[4 * idx + j] = (d >= 150 && d <= 6000) ? d : 0;
    }
    r->seen[idx / 32] |= 1u << (idx % 32);
}
// float rpm = (float)(pk[2] | (pk[3] << 8)) / 64.0f;
```
- A revolution ends when the index wraps (the new index is lower than the last one). Then hand the finished
  buffer to the other threads (double buffer + mutex), and clear the next one: readings of packets
  never seen stay 0.
- **Ordering for the contract (LID-5):** `d[i] = raw[(FRONT_OFFSET - i + 360) % 360]` gives reading i at
  i deg CCW from the robot front. `FRONT_OFFSET` is the raw angle that points at the robot's front for
  your mast. Find it with a box straight ahead. Then put the box on the robot's left: it must appear near
  i = 90. If it appears near 270, the direction assumption is wrong for your unit: use
  `raw[(FRONT_OFFSET + i) % 360]` and note it in the report.

## Motor and spin control (LID-2)

- Motor: 5 V, up to about 1 A, PWM of several kHz (spec Table 2; Maker's Pet's adapter page gives the
  frequency they use). Switch it low-side with a logic-level N-MOSFET. See the interface board notes in SKILL.md.
- Speed feedback = the packet speed field (RPM x 64), averaged over the packets of the last 20 ms or so. There is
  **no feedback at standstill**, so the controller needs a start-up phase:
  1. `spinning up` (state 0): fixed kick duty (find it on the bench: the lowest duty that reliably
     starts the motor, plus margin) until valid packets arrive.
  2. Close the loop: PI on RPM error, output duty clamped to [d_min, 1], with anti-windup. Kaia.ai uses
     Kp = 3e-3, Ki = 1e-3 per RPM on a 0..1 duty at 20 ms.
  3. `ready` (state 1) when |RPM - 300| < 10 for a stated time. `fault` (state 4) if no valid packets
     within a timeout, or they stop for longer than a timeout: drop to the kick and retry.
- LID-2 evidence: a log of RPM from standstill (time to ready), then the mean and spread over a minute.

## Synthetic stream for testing without the lidar

`scripts/lds_packets.py` builds valid packets from a rectangular room, with an optional corruption
rate, writes them to a file, or streams them to a USB-serial adapter wired to the F446 RX pin at the
real byte rate. The same script decodes a raw capture:
```
python lds_packets.py make --room 4000 3000 --pos 1200 1200 --heading 0 --front-offset 0 --revs 20 --out room.bin
python lds_packets.py make --room 4000 3000 --corrupt 0.05 --port COM7          # real-time, Ctrl+C to stop
python lds_packets.py decode capture.bin --front-offset 0 --json scan.json       # stats + one ordered scan
```
