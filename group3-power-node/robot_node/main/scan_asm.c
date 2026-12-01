/*
 * scan_asm.c - 122-frame CAN scan assembler and MQTT JSON serializer.
 */
#include "scan_asm.h"

#include <stdio.h>
#include <string.h>

void scan_asm_reset(scan_asm_t *s)
{
    memset(s, 0, sizeof(*s));
    s->hc_cdeg = (int16_t)RC_HC_NONE;
}

void scan_asm_start(scan_asm_t *s, uint8_t seq, const rc_odom_t *held_pose,
                    uint16_t speed_drpm, int64_t now_us)
{
    scan_asm_reset(s);
    s->active     = true;
    s->seq        = seq;
    s->x_mm       = held_pose ? held_pose->x_mm : 0;
    s->y_mm       = held_pose ? held_pose->y_mm : 0;
    s->h_cdeg     = held_pose ? held_pose->heading_cdeg : 0;
    s->rpm_drpm   = speed_drpm;
    s->started_us = now_us;
}

bool scan_asm_is_complete(const scan_asm_t *s)
{
    return s->active
        && (s->blocks_seen == RC_SCAN_BLOCKS)
        && s->have_end
        && s->have_room;
}

bool scan_asm_on_data(scan_asm_t *s, const rc_scan_data_t *m)
{
    if (!s->active || m->seq != s->seq || m->block >= RC_SCAN_BLOCKS) {
        return false;
    }
    uint8_t word = (uint8_t)(m->block >> 5);
    uint32_t bit = 1UL << (m->block & 31U);
    if ((s->blocks[word] & bit) == 0U) {
        s->blocks[word] |= bit;
        s->blocks_seen++;
    }
    size_t idx = (size_t)m->block * 3U;
    s->d[idx + 0] = m->d_mm[0];
    s->d[idx + 1] = m->d_mm[1];
    s->d[idx + 2] = m->d_mm[2];
    return scan_asm_is_complete(s);
}

bool scan_asm_on_end(scan_asm_t *s, const rc_scan_end_t *m)
{
    if (!s->active || m->seq != s->seq) {
        return false;
    }
    s->turn_deg = m->turn_deg;
    s->corr_e4  = m->corr_e4;
    s->hc_cdeg  = m->hc_cdeg;
    s->have_end = true;
    return scan_asm_is_complete(s);
}

bool scan_asm_on_room(scan_asm_t *s, const rc_room_t *m)
{
    if (!s->active || m->seq != s->seq) {
        return false;
    }
    s->length_mm = m->length_mm;
    s->width_mm  = m->width_mm;
    s->have_room = true;
    return scan_asm_is_complete(s);
}

bool scan_asm_timed_out(const scan_asm_t *s, int64_t now_us, int64_t timeout_us)
{
    return s->active && ((now_us - s->started_us) >= timeout_us);
}

int scan_asm_missing_blocks(const scan_asm_t *s)
{
    return (int)RC_SCAN_BLOCKS - (int)s->blocks_seen;
}

/* Format signed fixed-point integer scaled by 100 (e.g. -1234 -> "-12.34") without float printf. */
static int fmt_scaled_100(char *buf, size_t rem, int32_t v)
{
    const char *sign = (v < 0) ? "-" : "";
    uint32_t av = (v < 0) ? (uint32_t)(-v) : (uint32_t)v;
    return snprintf(buf, rem, "%s%lu.%02lu", sign,
                    (unsigned long)(av / 100U), (unsigned long)(av % 100U));
}

/* Format signed fixed-point integer scaled by 10000 (e.g. 9876 -> "0.9876"). */
static int fmt_scaled_10000(char *buf, size_t rem, int32_t v)
{
    const char *sign = (v < 0) ? "-" : "";
    uint32_t av = (v < 0) ? (uint32_t)(-v) : (uint32_t)v;
    return snprintf(buf, rem, "%s%lu.%04lu", sign,
                    (unsigned long)(av / 10000U), (unsigned long)(av % 10000U));
}

int scan_asm_to_json(const scan_asm_t *s, char *buf, size_t buf_size)
{
    if (!scan_asm_is_complete(s) || buf == NULL || buf_size == 0U) {
        return -1;
    }

    size_t pos = 0;
    int n = snprintf(buf + pos, buf_size - pos,
                     "{\"seq\":%u,\"x\":%d,\"y\":%d,\"h\":",
                     (unsigned)s->seq, (int)s->x_mm, (int)s->y_mm);
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    n = fmt_scaled_100(buf + pos, buf_size - pos, (int32_t)s->h_cdeg);
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    n = snprintf(buf + pos, buf_size - pos, ",\"rpm\":%u.%u,\"d\":[",
                 (unsigned)(s->rpm_drpm / 10U), (unsigned)(s->rpm_drpm % 10U));
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    for (int i = 0; i < RC_SCAN_READINGS; i++) {
        n = snprintf(buf + pos, buf_size - pos, (i == 0) ? "%u" : ",%u", (unsigned)s->d[i]);
        if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
        pos += (size_t)n;
    }

    n = snprintf(buf + pos, buf_size - pos, "],\"turn\":%d,\"corr\":", (int)s->turn_deg);
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    n = fmt_scaled_10000(buf + pos, buf_size - pos, (int32_t)s->corr_e4);
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    n = snprintf(buf + pos, buf_size - pos, ",\"length\":%u,\"width\":%u",
                 (unsigned)s->length_mm, (unsigned)s->width_mm);
    if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
    pos += (size_t)n;

    if (s->hc_cdeg != (int16_t)RC_HC_NONE) {
        n = snprintf(buf + pos, buf_size - pos, ",\"hc\":");
        if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
        pos += (size_t)n;

        n = fmt_scaled_100(buf + pos, buf_size - pos, (int32_t)s->hc_cdeg);
        if (n < 0 || (size_t)n >= buf_size - pos) { return -1; }
        pos += (size_t)n;
    }

    if (pos + 2U > buf_size) { return -1; }
    buf[pos++] = '}';
    buf[pos]   = '\0';
    return (int)pos;
}
