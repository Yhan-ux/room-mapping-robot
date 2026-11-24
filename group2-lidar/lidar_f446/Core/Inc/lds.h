/*
 * lds.h - LDS02RR packet parser and scan helpers (group 2, lidar node).
 *
 * Packet: 22 bytes = 0xFA, index 0xA0..0xF9, speed (RPM x 64, LE), 4 readings x 4 bytes,
 * checksum (XV-11, LE). Raw angle of reading j = 4*(index-0xA0) + j, clockwise on the LDS02RR.
 * See .claude/skills/lidar-f446/references/lds02rr.md for the details and the reasons.
 */
#ifndef LDS_H
#define LDS_H

#include <stdbool.h>
#include <stdint.h>

#define LDS_PKT_LEN   22
#define LDS_PACKETS   90      /* per revolution */
#define LDS_READINGS  360

typedef struct {
    uint8_t  buf[LDS_PKT_LEN];
    uint8_t  pkt[LDS_PKT_LEN];   /* last valid packet, stable until the next valid one */
    uint8_t  n;
    uint32_t ok;                 /* packets with a good checksum */
    uint32_t bad;                /* packets dropped for a bad checksum (OPT-4) */
} lds_parser_t;

void     lds_parser_init(lds_parser_t *p);
bool     lds_feed(lds_parser_t *p, uint8_t byte);      /* true: p->pkt holds a new valid packet */
bool     lds_checksum_ok(const uint8_t *pkt);
uint8_t  lds_index(const uint8_t *pkt);                 /* 0..89 */
float    lds_rpm(const uint8_t *pkt);                   /* motor speed from the packet */
void     lds_store(const uint8_t *pkt, uint16_t raw[LDS_READINGS]);   /* 4 readings, invalid -> 0 */

/* Contract order (reading i at i degrees CCW from the robot front) from raw (sensor) order.
 * raw_clockwise = 1 for the LDS02RR: d[i] = raw[(front_offset - i) mod 360]. */
void     lds_to_contract(const uint16_t raw[LDS_READINGS], int front_offset, int raw_clockwise,
                         uint16_t out[LDS_READINGS]);

#endif /* LDS_H */
