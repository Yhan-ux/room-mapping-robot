/*
 * node_logic.c - Deterministic Core 1 control state machine for the robot node.
 */
#include "node_logic.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

void node_logic_init(node_logic_t *nl, uint8_t broker_lost_reason)
{
    memset(nl, 0, sizeof(*nl));
    nl->mode               = NODE_MODE_STOPPED;
    nl->last_reported_mode = NODE_MODE_STOPPED;
    nl->power_state        = RC_POWER_OK;
    nl->broker_lost_reason = (broker_lost_reason != 0U) ? broker_lost_reason : RC_STOP_REMOTE;
}

void node_logic_on_odom(node_logic_t *nl, const rc_odom_t *odom, int64_t now_us)
{
    nl->odom      = *odom;
    nl->t_odom_us = now_us;
    nl->have_odom = true;
}

void node_logic_on_lidar(node_logic_t *nl, const rc_lidar_status_t *lidar, int64_t now_us)
{
    nl->lidar      = *lidar;
    nl->t_lidar_us = now_us;
    nl->have_lidar = true;
}

void node_logic_on_power_state(node_logic_t *nl, uint8_t power_state)
{
    nl->power_state = power_state;
}

void node_logic_on_remote_drive(node_logic_t *nl, int16_t l_mm_s, int16_t r_mm_s, int64_t now_us)
{
    nl->cmd_l_mm_s        = l_mm_s;
    nl->cmd_r_mm_s        = r_mm_s;
    nl->t_remote_drive_us = now_us;
    nl->have_remote_drive = true;
}

void node_logic_on_remote_cmd(node_logic_t *nl, remote_cmd_t cmd)
{
    switch (cmd) {
    case REMOTE_CMD_MANUAL:
        /* Refuse to leave STOPPED if battery is critical. */
        if (nl->power_state != RC_POWER_CRITICAL) {
            if (nl->mode != NODE_MODE_MANUAL) {
                nl->mode              = NODE_MODE_MANUAL;
                nl->was_driving       = false;
                nl->have_remote_drive = false;
                nl->auto_phase        = AUTO_PHASE_IDLE;
                nl->auto_ticks        = 0;
                nl->drive_seq++;
            }
        }
        break;

    case REMOTE_CMD_AUTO:
        if (nl->power_state != RC_POWER_CRITICAL) {
            if (nl->mode != NODE_MODE_AUTO) {
                nl->mode              = NODE_MODE_AUTO;
                nl->was_driving       = false;
                nl->have_remote_drive = false;
                nl->pending_scan_req  = false;
                nl->auto_phase        = AUTO_PHASE_IDLE;
                nl->auto_ticks        = 0;
                nl->drive_seq++;
            }
        }
        break;

    case REMOTE_CMD_START:
        if (nl->mode == NODE_MODE_AUTO && nl->auto_phase == AUTO_PHASE_IDLE) {
            nl->auto_phase = AUTO_PHASE_SCAN_REQ;
            nl->auto_ticks = 0;
        }
        break;

    case REMOTE_CMD_SCAN:
        if (nl->mode == NODE_MODE_MANUAL) {
            nl->pending_scan_req = true;
        }
        break;

    case REMOTE_CMD_STOP:
        nl->pending_remote_stop = true;
        break;

    case REMOTE_CMD_NONE:
    default:
        break;
    }
}

void node_logic_on_button_stop(node_logic_t *nl)
{
    nl->pending_button_stop = true;
}

void node_logic_on_broker_state(node_logic_t *nl, bool connected)
{
    if (nl->broker_up && !connected) {
        nl->pending_broker_lost = true;
    }
    nl->broker_up = connected;
}

static void enter_stopped(node_logic_t *nl, node_tick_out_t *out, bool emit_can_stop, uint8_t reason)
{
    if (emit_can_stop) {
        out->send_stop   = true;
        out->stop_reason = reason;
    }
    if (nl->mode != NODE_MODE_STOPPED) {
        nl->mode          = NODE_MODE_STOPPED;
        out->mode_changed = true;
        out->new_mode     = NODE_MODE_STOPPED;
    }
    nl->was_driving       = false;
    nl->have_remote_drive = false;
    nl->pending_scan_req  = false;
    nl->auto_phase        = AUTO_PHASE_IDLE;
    nl->auto_ticks        = 0;
}

void node_logic_tick(node_logic_t *nl, int64_t now_us, node_tick_out_t *out)
{
    memset(out, 0, sizeof(*out));

    /* 1. Node online/offline checks (500 ms timeout -> PWR-11) */
    bool new_drive_online = nl->have_odom  && ((now_us - nl->t_odom_us)  < NL_NODE_SILENT_TIMEOUT_US);
    bool new_lidar_online = nl->have_lidar && ((now_us - nl->t_lidar_us) < NL_NODE_SILENT_TIMEOUT_US);

    bool drive_just_dropped = (nl->drive_online && !new_drive_online);

    if (new_drive_online != nl->drive_online) {
        nl->drive_online          = new_drive_online;
        out->drive_status_changed = true;
        out->drive_online         = new_drive_online;
    }
    if (new_lidar_online != nl->lidar_online) {
        nl->lidar_online          = new_lidar_online;
        out->lidar_status_changed = true;
        out->lidar_online         = new_lidar_online;
    }

    /* 2. Check whether remote drive command is fresh (< 300 ms, PWR-9) or auto is moving forward */
    bool drive_fresh = (nl->mode == NODE_MODE_MANUAL)
                    && nl->have_remote_drive
                    && ((now_us - nl->t_remote_drive_us) < NL_REMOTE_DRIVE_TIMEOUT_US)
                    && (nl->cmd_l_mm_s != 0 || nl->cmd_r_mm_s != 0);

    bool auto_moving_fwd = (nl->mode == NODE_MODE_AUTO && nl->auto_phase == AUTO_PHASE_DRIVE);
    bool moving_forward  = auto_moving_fwd
                        || (drive_fresh && (((int32_t)nl->cmd_l_mm_s + (int32_t)nl->cmd_r_mm_s) > 0));

    /* 3. Evaluate STOP triggers in priority order */
    if (nl->pending_button_stop) {
        nl->pending_button_stop = false;
        /* Stop path ISR/prio-24 task already transmitted CAN STOP(1). */
        enter_stopped(nl, out, false, RC_STOP_BUTTON);
    } else if (nl->pending_remote_stop) {
        nl->pending_remote_stop = false;
        enter_stopped(nl, out, true, RC_STOP_REMOTE);
    } else if (nl->power_state == RC_POWER_CRITICAL) {
        bool emit = (nl->mode != NODE_MODE_STOPPED);
        enter_stopped(nl, out, emit, RC_STOP_BATTERY);
    } else if (nl->pending_broker_lost) {
        nl->pending_broker_lost = false;
        enter_stopped(nl, out, true, nl->broker_lost_reason);
    } else if (drive_just_dropped || ((nl->mode == NODE_MODE_MANUAL || nl->mode == NODE_MODE_AUTO)
                                      && !nl->drive_online && nl->have_odom)) {
        enter_stopped(nl, out, true, RC_STOP_NODE_SILENT);
    } else if (moving_forward && nl->lidar_online
               && nl->lidar.front_mm > 0U && nl->lidar.front_mm < NL_WALL_STOP_MM) {
        enter_stopped(nl, out, true, RC_STOP_WALL);
    }

    /* Report any mode transition since the previous tick (including REMOTE_CMD_MANUAL) */
    if (nl->mode != nl->last_reported_mode) {
        out->mode_changed      = true;
        out->new_mode          = nl->mode;
        nl->last_reported_mode = nl->mode;
    }

    /* 4. Handle pending scan request in MANUAL: send mode 0 first, then SCAN_CMD(new seq) */
    if (nl->pending_scan_req && nl->mode == NODE_MODE_MANUAL) {
        nl->pending_scan_req = false;
        nl->was_driving       = false;
        nl->have_remote_drive = false;
        nl->drive_seq++;
        nl->scan_seq++;

        out->send_drive_cmd  = true;
        out->drive_cmd.mode  = RC_MODE_HOLD;
        out->drive_cmd.seq   = nl->drive_seq;
        out->drive_cmd.a     = 0;
        out->drive_cmd.b     = 0;

        out->send_scan_cmd   = true;
        out->scan_cmd.seq    = nl->scan_seq;
        out->scan_held_pose  = nl->odom;
        out->scan_lidar_drpm = nl->lidar_online ? nl->lidar.speed_drpm : 0U;
        return;
    }

    /* 4b. OPT-1 Autonomous mapping loop (NODE_MODE_AUTO) */
    if (nl->mode == NODE_MODE_AUTO) {
        bool wall_near = nl->lidar_online && nl->lidar.front_mm > 0U
                         && nl->lidar.front_mm < NL_AUTO_TURN_WALL_MM;

        switch (nl->auto_phase) {
        case AUTO_PHASE_SCAN_REQ:
            nl->was_driving = false;
            nl->drive_seq++;
            nl->scan_seq++;
            nl->auto_phase = AUTO_PHASE_SCAN_WAIT;
            nl->auto_ticks = 0;

            out->send_drive_cmd  = true;
            out->drive_cmd.mode  = RC_MODE_HOLD;
            out->drive_cmd.seq   = nl->drive_seq;
            out->drive_cmd.a     = 0;
            out->drive_cmd.b     = 0;

            out->send_scan_cmd   = true;
            out->scan_cmd.seq    = nl->scan_seq;
            out->scan_held_pose  = nl->odom;
            out->scan_lidar_drpm = nl->lidar_online ? nl->lidar.speed_drpm : 0U;
            return;

        case AUTO_PHASE_SCAN_WAIT:
            /* Wait 1.2 s (12 ticks) for 122-frame CAN scan burst + MQTT publish */
            nl->auto_ticks++;
            if (nl->auto_ticks >= 12U) {
                nl->auto_phase = wall_near ? AUTO_PHASE_TURN : AUTO_PHASE_DRIVE;
                nl->auto_ticks = 0;
            }
            out->send_drive_cmd = true;
            out->drive_cmd.mode = RC_MODE_HOLD;
            out->drive_cmd.seq  = nl->drive_seq;
            out->drive_cmd.a    = 0;
            out->drive_cmd.b    = 0;
            return;

        case AUTO_PHASE_DRIVE:
            if (wall_near) {
                /* Turn away before approaching the 300 mm hard wall stop */
                nl->auto_phase = AUTO_PHASE_TURN;
                nl->auto_ticks = 0;
                nl->drive_seq++;
                nl->was_driving = true;
                out->send_drive_cmd = true;
                out->drive_cmd.mode = RC_MODE_SPEEDS;
                out->drive_cmd.seq  = nl->drive_seq;
                out->drive_cmd.a    = -140;
                out->drive_cmd.b    = 140;
                return;
            }
            nl->auto_ticks++;
            if (!nl->was_driving) {
                nl->drive_seq++;
                nl->was_driving = true;
            }
            out->send_drive_cmd = true;
            out->drive_cmd.mode = RC_MODE_SPEEDS;
            out->drive_cmd.seq  = nl->drive_seq;
            out->drive_cmd.a    = 200;
            out->drive_cmd.b    = 200;
            if (nl->auto_ticks >= 15U) { /* 1.5 s (~300 mm step) */
                nl->auto_phase = AUTO_PHASE_SETTLE;
                nl->auto_ticks = 0;
            }
            return;

        case AUTO_PHASE_TURN:
            nl->auto_ticks++;
            if (!nl->was_driving) {
                nl->drive_seq++;
                nl->was_driving = true;
            }
            out->send_drive_cmd = true;
            out->drive_cmd.mode = RC_MODE_SPEEDS;
            out->drive_cmd.seq  = nl->drive_seq;
            out->drive_cmd.a    = -140;
            out->drive_cmd.b    = 140;
            if (nl->auto_ticks >= 10U) { /* 1.0 s (~90 deg CCW turn) */
                nl->auto_phase = AUTO_PHASE_SETTLE;
                nl->auto_ticks = 0;
            }
            return;

        case AUTO_PHASE_SETTLE:
            if (nl->was_driving) {
                nl->drive_seq++;
                nl->was_driving = false;
            }
            nl->auto_ticks++;
            out->send_drive_cmd = true;
            out->drive_cmd.mode = RC_MODE_HOLD;
            out->drive_cmd.seq  = nl->drive_seq;
            out->drive_cmd.a    = 0;
            out->drive_cmd.b    = 0;
            if (nl->auto_ticks >= 4U) { /* 0.4 s hold so pose settles before next scan */
                nl->auto_phase = AUTO_PHASE_SCAN_REQ;
                nl->auto_ticks = 0;
            }
            return;

        case AUTO_PHASE_IDLE:
        default:
            if (nl->was_driving) {
                nl->drive_seq++;
                nl->was_driving = false;
            }
            out->send_drive_cmd = true;
            out->drive_cmd.mode = RC_MODE_HOLD;
            out->drive_cmd.seq  = nl->drive_seq;
            out->drive_cmd.a    = 0;
            out->drive_cmd.b    = 0;
            return;
        }
    }

    /* 5. Periodic 100 ms DRIVE_CMD */
    out->send_drive_cmd = true;
    if (nl->mode == NODE_MODE_MANUAL && drive_fresh) {
        if (!nl->was_driving) {
            nl->drive_seq++;
            nl->was_driving = true;
        }
        out->drive_cmd.mode = RC_MODE_SPEEDS;
        out->drive_cmd.seq  = nl->drive_seq;
        out->drive_cmd.a    = nl->cmd_l_mm_s;
        out->drive_cmd.b    = nl->cmd_r_mm_s;
    } else {
        if (nl->was_driving) {
            nl->drive_seq++;
            nl->was_driving = false;
        }
        out->drive_cmd.mode = RC_MODE_HOLD;
        out->drive_cmd.seq  = nl->drive_seq;
        out->drive_cmd.a    = 0;
        out->drive_cmd.b    = 0;
    }
}

const char *node_mode_str(node_mode_t mode)
{
    switch (mode) {
    case NODE_MODE_MANUAL:  return "manual";
    case NODE_MODE_AUTO:    return "auto";
    case NODE_MODE_STOPPED:
    default:                return "stopped";
    }
}

static bool match_trimmed(const char *data, size_t len, const char *lit)
{
    while (len > 0U && isspace((unsigned char)*data)) { data++; len--; }
    while (len > 0U && isspace((unsigned char)data[len - 1U])) { len--; }
    size_t n = strlen(lit);
    return (len == n) && (memcmp(data, lit, n) == 0);
}

remote_cmd_t node_parse_remote_cmd(const char *data, size_t len)
{
    if (data == NULL || len == 0U) { return REMOTE_CMD_NONE; }
    if (match_trimmed(data, len, "manual")) { return REMOTE_CMD_MANUAL; }
    if (match_trimmed(data, len, "auto"))   { return REMOTE_CMD_AUTO;   }
    if (match_trimmed(data, len, "start"))  { return REMOTE_CMD_START;  }
    if (match_trimmed(data, len, "scan"))   { return REMOTE_CMD_SCAN;   }
    if (match_trimmed(data, len, "stop"))   { return REMOTE_CMD_STOP;   }
    return REMOTE_CMD_NONE;
}

static bool extract_json_int16(const char *buf, const char *key, int16_t *out)
{
    const char *p = strstr(buf, key);
    if (p == NULL) { return false; }
    p += strlen(key);
    while (*p != '\0' && (isspace((unsigned char)*p) || *p == ':')) { p++; }
    char *end = NULL;
    long v = strtol(p, &end, 10);
    if (end == p) { return false; }
    if (v > 32767L)  { v = 32767L; }
    if (v < -32768L) { v = -32768L; }
    *out = (int16_t)v;
    return true;
}

bool node_parse_remote_drive_json(const char *data, size_t len, int16_t *l_out, int16_t *r_out)
{
    if (data == NULL || len == 0U || len >= 128U) { return false; }
    char tmp[128];
    memcpy(tmp, data, len);
    tmp[len] = '\0';

    int16_t l = 0, r = 0;
    if (!extract_json_int16(tmp, "\"l\"", &l)) { return false; }
    if (!extract_json_int16(tmp, "\"r\"", &r)) { return false; }
    *l_out = l;
    *r_out = r;
    return true;
}
