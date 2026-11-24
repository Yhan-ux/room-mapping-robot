/*
 * robot_can.h - CAN frames of the room-mapping robot (specification Section 4.1).
 *
 * Header-only, no dependencies beyond <stdint.h>/<stdbool.h>. Works the same on the
 * ESP32 (ESP-IDF TWAI) and the STM32F446 (HAL bxCAN): pack into an 8-byte buffer, hand
 * the buffer and the returned DLC to the driver; on receive, pass the ID's buffer and DLC
 * to the matching unpack function, which returns false if the frame is too short.
 *
 * Fields are little-endian, packed byte by byte; never memcpy a struct onto the wire.
 * Keep one copy of this file in every firmware project and change it only when all three
 * groups have agreed the contract change.
 */
#ifndef ROBOT_CAN_H
#define ROBOT_CAN_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---- identifiers, highest priority first ---- */
enum {
    RC_ID_STOP         = 0x010,
    RC_ID_DRIVE_CMD    = 0x100,
    RC_ID_ODOM         = 0x180,
    RC_ID_SCAN_CMD     = 0x200,
    RC_ID_LIDAR_STATUS = 0x280,
    RC_ID_POWER        = 0x300,
    RC_ID_SCAN_END     = 0x340,
    RC_ID_ROOM         = 0x360,
    RC_ID_SCAN_DATA    = 0x380,
};

/* ---- enumerations carried in the frames ---- */
enum { RC_STOP_BUTTON = 1, RC_STOP_REMOTE = 2, RC_STOP_BATTERY = 3,
       RC_STOP_WALL = 4, RC_STOP_NODE_SILENT = 5 };
enum { RC_MODE_HOLD = 0, RC_MODE_SPEEDS = 1, RC_MODE_MOVE = 2, RC_MODE_TURN = 3 };
enum { RC_ODOM_HOLDING = 0, RC_ODOM_MOVING = 1, RC_ODOM_MOVE_DONE = 2, RC_ODOM_STOPPED = 3 };
enum { RC_LIDAR_SPINUP = 0, RC_LIDAR_READY = 1, RC_LIDAR_SCANNING = 2,
       RC_LIDAR_SCAN_DONE = 3, RC_LIDAR_FAULT = 4 };
enum { RC_POWER_OK = 0, RC_POWER_LOW = 1, RC_POWER_CRITICAL = 2 };

#define RC_SCAN_BLOCKS   120     /* SCAN_DATA blocks 0..119, 3 readings each */
#define RC_SCAN_READINGS 360
#define RC_HC_NONE       0x7FFF  /* SCAN_END bytes 5-6 when no corrected heading is kept */

/* ---- DLC of each frame ---- */
enum {
    RC_DLC_STOP = 1, RC_DLC_DRIVE_CMD = 6, RC_DLC_ODOM = 8, RC_DLC_SCAN_CMD = 1,
    RC_DLC_LIDAR_STATUS = 6, RC_DLC_POWER = 5, RC_DLC_SCAN_END = 7, RC_DLC_ROOM = 5,
    RC_DLC_SCAN_DATA = 8,
};

/* ---- little-endian helpers ---- */
static inline void rc_put_u16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline uint16_t rc_get_u16(const uint8_t *p) { return (uint16_t)(p[0] | ((uint16_t)p[1] << 8)); }
static inline void rc_put_i16(uint8_t *p, int16_t v) { rc_put_u16(p, (uint16_t)v); }
static inline int16_t rc_get_i16(const uint8_t *p) { return (int16_t)rc_get_u16(p); }

/* ---- frame contents ---- */
typedef struct { uint8_t reason; } rc_stop_t;
typedef struct { uint8_t mode; uint8_t seq; int16_t a; int16_t b; } rc_drive_cmd_t;
typedef struct { int16_t x_mm; int16_t y_mm; int16_t heading_cdeg; uint8_t state; uint8_t cmd_seq; } rc_odom_t;
typedef struct { uint8_t seq; } rc_scan_cmd_t;
typedef struct { uint16_t speed_drpm; uint16_t front_mm; uint8_t state; uint8_t last_scan_seq; } rc_lidar_status_t;
typedef struct { uint16_t pack_mv; uint16_t rail5_mv; uint8_t state; } rc_power_t;
typedef struct { uint8_t seq; int16_t turn_deg; int16_t corr_e4; int16_t hc_cdeg; } rc_scan_end_t;
typedef struct { uint8_t seq; uint16_t length_mm; uint16_t width_mm; } rc_room_t;
typedef struct { uint8_t seq; uint8_t block; uint16_t d_mm[3]; } rc_scan_data_t;

/* ---- pack: write into buf[8], return the DLC ---- */
static inline uint8_t rc_pack_stop(const rc_stop_t *m, uint8_t *buf)
{ buf[0] = m->reason; return RC_DLC_STOP; }

static inline uint8_t rc_pack_drive_cmd(const rc_drive_cmd_t *m, uint8_t *buf)
{ buf[0] = m->mode; buf[1] = m->seq; rc_put_i16(buf + 2, m->a); rc_put_i16(buf + 4, m->b); return RC_DLC_DRIVE_CMD; }

static inline uint8_t rc_pack_odom(const rc_odom_t *m, uint8_t *buf)
{
    rc_put_i16(buf + 0, m->x_mm); rc_put_i16(buf + 2, m->y_mm); rc_put_i16(buf + 4, m->heading_cdeg);
    buf[6] = m->state; buf[7] = m->cmd_seq; return RC_DLC_ODOM;
}

static inline uint8_t rc_pack_scan_cmd(const rc_scan_cmd_t *m, uint8_t *buf)
{ buf[0] = m->seq; return RC_DLC_SCAN_CMD; }

static inline uint8_t rc_pack_lidar_status(const rc_lidar_status_t *m, uint8_t *buf)
{
    rc_put_u16(buf + 0, m->speed_drpm); rc_put_u16(buf + 2, m->front_mm);
    buf[4] = m->state; buf[5] = m->last_scan_seq; return RC_DLC_LIDAR_STATUS;
}

static inline uint8_t rc_pack_power(const rc_power_t *m, uint8_t *buf)
{ rc_put_u16(buf + 0, m->pack_mv); rc_put_u16(buf + 2, m->rail5_mv); buf[4] = m->state; return RC_DLC_POWER; }

static inline uint8_t rc_pack_scan_end(const rc_scan_end_t *m, uint8_t *buf)
{
    buf[0] = m->seq; rc_put_i16(buf + 1, m->turn_deg); rc_put_i16(buf + 3, m->corr_e4);
    rc_put_i16(buf + 5, m->hc_cdeg); return RC_DLC_SCAN_END;
}

static inline uint8_t rc_pack_room(const rc_room_t *m, uint8_t *buf)
{ buf[0] = m->seq; rc_put_u16(buf + 1, m->length_mm); rc_put_u16(buf + 3, m->width_mm); return RC_DLC_ROOM; }

static inline uint8_t rc_pack_scan_data(const rc_scan_data_t *m, uint8_t *buf)
{
    buf[0] = m->seq; buf[1] = m->block;
    rc_put_u16(buf + 2, m->d_mm[0]); rc_put_u16(buf + 4, m->d_mm[1]); rc_put_u16(buf + 6, m->d_mm[2]);
    return RC_DLC_SCAN_DATA;
}

/* ---- unpack: return false if the frame is shorter than the contract says ---- */
static inline bool rc_unpack_stop(const uint8_t *buf, uint8_t dlc, rc_stop_t *m)
{ if (dlc < RC_DLC_STOP) return false; m->reason = buf[0]; return true; }

static inline bool rc_unpack_drive_cmd(const uint8_t *buf, uint8_t dlc, rc_drive_cmd_t *m)
{
    if (dlc < RC_DLC_DRIVE_CMD) return false;
    m->mode = buf[0]; m->seq = buf[1]; m->a = rc_get_i16(buf + 2); m->b = rc_get_i16(buf + 4); return true;
}

static inline bool rc_unpack_odom(const uint8_t *buf, uint8_t dlc, rc_odom_t *m)
{
    if (dlc < RC_DLC_ODOM) return false;
    m->x_mm = rc_get_i16(buf + 0); m->y_mm = rc_get_i16(buf + 2); m->heading_cdeg = rc_get_i16(buf + 4);
    m->state = buf[6]; m->cmd_seq = buf[7]; return true;
}

static inline bool rc_unpack_scan_cmd(const uint8_t *buf, uint8_t dlc, rc_scan_cmd_t *m)
{ if (dlc < RC_DLC_SCAN_CMD) return false; m->seq = buf[0]; return true; }

static inline bool rc_unpack_lidar_status(const uint8_t *buf, uint8_t dlc, rc_lidar_status_t *m)
{
    if (dlc < RC_DLC_LIDAR_STATUS) return false;
    m->speed_drpm = rc_get_u16(buf + 0); m->front_mm = rc_get_u16(buf + 2);
    m->state = buf[4]; m->last_scan_seq = buf[5]; return true;
}

static inline bool rc_unpack_power(const uint8_t *buf, uint8_t dlc, rc_power_t *m)
{
    if (dlc < RC_DLC_POWER) return false;
    m->pack_mv = rc_get_u16(buf + 0); m->rail5_mv = rc_get_u16(buf + 2); m->state = buf[4]; return true;
}

static inline bool rc_unpack_scan_end(const uint8_t *buf, uint8_t dlc, rc_scan_end_t *m)
{
    if (dlc < 5) return false;                       /* hc (bytes 5-6) is optional */
    m->seq = buf[0]; m->turn_deg = rc_get_i16(buf + 1); m->corr_e4 = rc_get_i16(buf + 3);
    m->hc_cdeg = (dlc >= RC_DLC_SCAN_END) ? rc_get_i16(buf + 5) : (int16_t)RC_HC_NONE;
    return true;
}

static inline bool rc_unpack_room(const uint8_t *buf, uint8_t dlc, rc_room_t *m)
{
    if (dlc < RC_DLC_ROOM) return false;
    m->seq = buf[0]; m->length_mm = rc_get_u16(buf + 1); m->width_mm = rc_get_u16(buf + 3); return true;
}

static inline bool rc_unpack_scan_data(const uint8_t *buf, uint8_t dlc, rc_scan_data_t *m)
{
    if (dlc < RC_DLC_SCAN_DATA) return false;
    m->seq = buf[0]; m->block = buf[1];
    m->d_mm[0] = rc_get_u16(buf + 2); m->d_mm[1] = rc_get_u16(buf + 4); m->d_mm[2] = rc_get_u16(buf + 6);
    return true;
}

/* ---- unit helpers ---- */

/* Wrap degrees to [-180, 180) and convert to the int16 0.01-degree field of ODOM / SCAN_END. */
static inline int16_t rc_deg_to_cdeg(float deg)
{
    while (deg >= 180.0f) deg -= 360.0f;
    while (deg < -180.0f) deg += 360.0f;
    float c = deg * 100.0f;
    return (int16_t)(c >= 0.0f ? c + 0.5f : c - 0.5f);
}

static inline float rc_cdeg_to_deg(int16_t cdeg) { return (float)cdeg * 0.01f; }

#ifdef __cplusplus
}
#endif

#endif /* ROBOT_CAN_H */
