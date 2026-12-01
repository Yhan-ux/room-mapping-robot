/*
 * scan_asm.h - 122-frame CAN scan assembler and MQTT JSON serializer (PWR-3, PWR-11).
 *
 * Holds the ODOM pose frozen when SCAN_CMD was transmitted, tracks all 120 SCAN_DATA
 * blocks with a 120-bit mask, waits for SCAN_END and ROOM with the matching seq,
 * and drops incomplete scans on timeout without publishing.
 */
#ifndef SCAN_ASM_H
#define SCAN_ASM_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

#define SCAN_ASM_TIMEOUT_US   1500000LL  /* 1.5 s timeout to receive all 122 frames */
#define SCAN_JSON_BUF_SIZE    3072       /* 360 x 5 chars + header ~ 2.1 KB */

typedef struct {
    bool     active;
    uint8_t  seq;                        /* SCAN_CMD seq we requested */
    int16_t  x_mm;                       /* ODOM pose held when SCAN_CMD was sent */
    int16_t  y_mm;
    int16_t  h_cdeg;
    uint16_t rpm_drpm;                   /* LIDAR_STATUS speed_drpm at scan start/receipt */
    uint16_t d[RC_SCAN_READINGS];
    uint32_t blocks[4];                  /* 120-bit mask (bits 0..119) */
    uint8_t  blocks_seen;
    bool     have_end;
    bool     have_room;
    int16_t  turn_deg;
    int16_t  corr_e4;
    int16_t  hc_cdeg;
    uint16_t length_mm;
    uint16_t width_mm;
    int64_t  started_us;
} scan_asm_t;

void scan_asm_reset(scan_asm_t *s);

/* Start assembling a new scan with seq, holding the current ODOM pose and lidar RPM. */
void scan_asm_start(scan_asm_t *s, uint8_t seq, const rc_odom_t *held_pose,
                    uint16_t speed_drpm, int64_t now_us);

/* Feed CAN frames. Each returns true iff this frame completed the entire scan. */
bool scan_asm_on_data(scan_asm_t *s, const rc_scan_data_t *m);
bool scan_asm_on_end(scan_asm_t *s, const rc_scan_end_t *m);
bool scan_asm_on_room(scan_asm_t *s, const rc_room_t *m);

/* Check whether all 120 blocks + SCAN_END + ROOM have arrived. */
bool scan_asm_is_complete(const scan_asm_t *s);

/* Returns true if active scan has exceeded timeout_us (caller should log missing & reset). */
bool scan_asm_timed_out(const scan_asm_t *s, int64_t now_us, int64_t timeout_us);

/* Count how many SCAN_DATA blocks (0..119) are still missing. */
int  scan_asm_missing_blocks(const scan_asm_t *s);

/*
 * Format completed scan into JSON matching MQTT contract `robot/lidar/scan`:
 *   {"seq":..,"x":..,"y":..,"h":..,"rpm":..,"d":[360],"turn":..,"corr":..,"length":..,"width":..}
 * plus `"hc":..` when hc_cdeg != RC_HC_NONE.
 * Returns number of bytes written (excluding NUL), or -1 on buffer overflow.
 */
int  scan_asm_to_json(const scan_asm_t *s, char *buf, size_t buf_size);

#ifdef __cplusplus
}
#endif

#endif /* SCAN_ASM_H */
