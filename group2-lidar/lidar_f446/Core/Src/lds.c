/*
 * lds.c - LDS02RR packet parser and scan helpers (group 2, lidar node).
 * Pure C, no HAL: the same file compiles on the laptop for testing.
 */
#include "lds.h"
#include <string.h>

#define LDS_START   0xFA
#define LDS_IDX_LO  0xA0
#define LDS_IDX_HI  0xF9
#define RANGE_MIN   150
#define RANGE_MAX   6000

void lds_parser_init(lds_parser_t *p) { memset(p, 0, sizeof *p); }

/* XV-11 checksum over the first 20 bytes, compared with bytes 20-21. */
bool lds_checksum_ok(const uint8_t *pkt)
{
    uint32_t chk32 = 0;
    for (int i = 0; i < 10; i++) {
        uint32_t w = (uint32_t)pkt[2 * i] | ((uint32_t)pkt[2 * i + 1] << 8);
        chk32 = (chk32 << 1) + w;
    }
    uint32_t c = ((chk32 & 0x7FFFu) + (chk32 >> 15)) & 0x7FFFu;
    return pkt[20] == (uint8_t)(c & 0xFFu) && pkt[21] == (uint8_t)(c >> 8);
}

/* Replay bytes 1..21 of a failed packet: a start byte inside it may begin the real packet.
 * 21 bytes can never complete a packet, so this cannot recurse more than one level. */
static void lds_resync(lds_parser_t *p)
{
    uint8_t tmp[LDS_PKT_LEN - 1];
    memcpy(tmp, p->buf + 1, sizeof tmp);
    p->n = 0;
    for (unsigned i = 0; i < sizeof tmp; i++) (void)lds_feed(p, tmp[i]);
}

bool lds_feed(lds_parser_t *p, uint8_t b)
{
    if (p->n == 0) {
        if (b == LDS_START) p->buf[p->n++] = b;
        return false;
    }
    if (p->n == 1 && (b < LDS_IDX_LO || b > LDS_IDX_HI)) {   /* not an index byte */
        p->n = 0;
        return lds_feed(p, b);                               /* it may be a new start */
    }
    p->buf[p->n++] = b;
    if (p->n < LDS_PKT_LEN) return false;
    if (lds_checksum_ok(p->buf)) {
        memcpy(p->pkt, p->buf, LDS_PKT_LEN);
        p->n = 0;
        p->ok++;
        return true;
    }
    p->bad++;
    lds_resync(p);
    return false;
}

uint8_t lds_index(const uint8_t *pkt) { return (uint8_t)(pkt[1] - LDS_IDX_LO); }

float lds_rpm(const uint8_t *pkt)
{
    return (float)((uint16_t)(pkt[2] | (pkt[3] << 8))) / 64.0f;
}

void lds_store(const uint8_t *pkt, uint16_t raw[LDS_READINGS])
{
    unsigned base = 4u * lds_index(pkt);
    for (unsigned j = 0; j < 4; j++) {
        const uint8_t *q = pkt + 4 + 4 * j;
        uint16_t d = (q[1] & 0xC0u) ? 0 : (uint16_t)(q[0] | ((q[1] & 0x3Fu) << 8));  /* bit7 invalid, bit6 weak */
        raw[base + j] = (d >= RANGE_MIN && d <= RANGE_MAX) ? d : 0;
    }
}

void lds_to_contract(const uint16_t raw[LDS_READINGS], int front_offset, int raw_clockwise,
                     uint16_t out[LDS_READINGS])
{
    for (int i = 0; i < LDS_READINGS; i++) {
        int a = raw_clockwise ? (front_offset - i) : (front_offset + i);
        a %= LDS_READINGS;
        if (a < 0) a += LDS_READINGS;
        out[i] = raw[a];
    }
}
