/*
 * node_logic.h - Deterministic Core 1 control state machine for the Group 3 robot node
 * (PWR-3, PWR-9, PWR-11, SYS-3).
 *
 * Pure C (no ESP-IDF or MQTT calls) so every safety trigger, timeout, sequence number,
 * and node-status transition can be unit-tested on the host PC before flashing.
 */
#ifndef NODE_LOGIC_H
#define NODE_LOGIC_H

#include <stdbool.h>
#include <stdint.h>

#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Contract timing constants (microseconds) */
#define NL_REMOTE_DRIVE_TIMEOUT_US   300000LL   /* 300 ms -> DRIVE_CMD mode 0 (PWR-9) */
#define NL_NODE_SILENT_TIMEOUT_US    500000LL   /* 500 ms -> drive/lidar offline & STOP 5 */
#define NL_WALL_STOP_MM              300U       /* front_mm < 300 && != 0 while moving forward */
#define NL_AUTO_TURN_WALL_MM         650U       /* OPT-1: turn away when approaching wall */

typedef enum {
    NODE_MODE_STOPPED = 0,
    NODE_MODE_MANUAL  = 1,
    NODE_MODE_AUTO    = 2,
} node_mode_t;

typedef enum {
    AUTO_PHASE_IDLE      = 0,
    AUTO_PHASE_SCAN_REQ  = 1,
    AUTO_PHASE_SCAN_WAIT = 2,
    AUTO_PHASE_DRIVE     = 3,
    AUTO_PHASE_TURN      = 4,
    AUTO_PHASE_SETTLE    = 5,
} auto_phase_t;

typedef enum {
    REMOTE_CMD_NONE   = 0,
    REMOTE_CMD_MANUAL = 1,
    REMOTE_CMD_SCAN   = 2,
    REMOTE_CMD_STOP   = 3,
    REMOTE_CMD_AUTO   = 4,
    REMOTE_CMD_START  = 5,
} remote_cmd_t;

/* Actions emitted by one 100 ms control tick for the caller to transmit / queue. */
typedef struct {
    bool           send_stop;
    uint8_t        stop_reason;
    bool           send_drive_cmd;
    rc_drive_cmd_t drive_cmd;
    bool           send_scan_cmd;
    rc_scan_cmd_t  scan_cmd;
    rc_odom_t      scan_held_pose;
    uint16_t       scan_lidar_drpm;
    bool           mode_changed;
    node_mode_t    new_mode;
    bool           drive_status_changed;
    bool           drive_online;
    bool           lidar_status_changed;
    bool           lidar_online;
} node_tick_out_t;

typedef struct {
    node_mode_t mode;
    node_mode_t last_reported_mode;
    uint8_t     drive_seq;
    bool        was_driving;            /* tracks hold->drive transitions to increment seq */
    uint8_t     scan_seq;
    uint8_t     broker_lost_reason;

    /* Latest remote drive command */
    int16_t     cmd_l_mm_s;
    int16_t     cmd_r_mm_s;
    int64_t     t_remote_drive_us;
    bool        have_remote_drive;

    /* Pending edge events */
    bool        pending_button_stop;    /* hardware stop path already sent CAN STOP(1) */
    bool        pending_remote_stop;
    bool        pending_scan_req;
    bool        pending_broker_lost;

    /* Latest CAN inputs and arrival timestamps */
    rc_odom_t         odom;
    int64_t           t_odom_us;
    bool              have_odom;
    bool              drive_online;

    rc_lidar_status_t lidar;
    int64_t           t_lidar_us;
    bool              have_lidar;
    bool              lidar_online;

    /* Latest filtered battery state from Core 1 power task */
    uint8_t           power_state;      /* RC_POWER_OK / LOW / CRITICAL */
    bool              broker_up;

    /* OPT-1 autonomous mapping state (active only in NODE_MODE_AUTO) */
    auto_phase_t      auto_phase;
    uint16_t          auto_ticks;       /* 100 ms ticks elapsed in current auto_phase */
} node_logic_t;

void node_logic_init(node_logic_t *nl, uint8_t broker_lost_reason);

/* Input feeds (called from Core 1 control task after draining queues/snapshots) */
void node_logic_on_odom(node_logic_t *nl, const rc_odom_t *odom, int64_t now_us);
void node_logic_on_lidar(node_logic_t *nl, const rc_lidar_status_t *lidar, int64_t now_us);
void node_logic_on_power_state(node_logic_t *nl, uint8_t power_state);
void node_logic_on_remote_drive(node_logic_t *nl, int16_t l_mm_s, int16_t r_mm_s, int64_t now_us);
void node_logic_on_remote_cmd(node_logic_t *nl, remote_cmd_t cmd);
void node_logic_on_button_stop(node_logic_t *nl);
void node_logic_on_broker_state(node_logic_t *nl, bool connected);

/* Execute one 100 ms control tick. Populates `out` with all CAN/MQTT actions to emit. */
void node_logic_tick(node_logic_t *nl, int64_t now_us, node_tick_out_t *out);

const char *node_mode_str(node_mode_t mode);

/* Parse remote MQTT payloads (pure C helpers) */
remote_cmd_t node_parse_remote_cmd(const char *data, size_t len);
bool         node_parse_remote_drive_json(const char *data, size_t len, int16_t *l_out, int16_t *r_out);

#ifdef __cplusplus
}
#endif

#endif /* NODE_LOGIC_H */
