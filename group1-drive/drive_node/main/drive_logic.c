/*
 * drive_logic.c - Pure-C differential drive control, odometry, velocity PID, and
 *                 CAN contract state machine for Group 1.
 */
#include "drive_logic.h"

#include <math.h>
#include <string.h>

#define DL_PI_F            3.14159265358979323846f
#define DL_RAD_TO_DEG_F    (180.0f / DL_PI_F)
#define DL_DEG_TO_RAD_F    (DL_PI_F / 180.0f)
#define DL_DEFAULT_MOVE_V  200.0f
#define DL_DEFAULT_TURN_V  150.0f

static float clampf(float v, float lo, float hi)
{
    if (v < lo) { return lo; }
    if (v > hi) { return hi; }
    return v;
}

static int16_t clamp_i16(float v)
{
    if (v >= 32767.0f)  { return 32767; }
    if (v <= -32768.0f) { return -32768; }
    return (int16_t)(v >= 0.0f ? (v + 0.5f) : (v - 0.5f));
}

static float wrap_pi(float a)
{
    while (a >= DL_PI_F)  { a -= 2.0f * DL_PI_F; }
    while (a < -DL_PI_F)  { a += 2.0f * DL_PI_F; }
    return a;
}

static void reset_pids(drive_logic_t *dl)
{
    memset(&dl->pid_l, 0, sizeof(dl->pid_l));
    memset(&dl->pid_r, 0, sizeof(dl->pid_r));
}

void drive_cfg_defaults(drive_cfg_t *cfg)
{
    memset(cfg, 0, sizeof(*cfg));
    cfg->wheel_diameter_mm      = 65.0f;
    cfg->track_width_mm         = 180.0f;
    cfg->counts_per_wheel_rev   = 1320.0f;
    cfg->max_wheel_speed_mm_s   = 500.0f;
    cfg->max_accel_mm_s2        = 1200.0f;
    cfg->kp                     = 0.0020f;
    cfg->ki                     = 0.0080f;
    cfg->kd                     = 0.0f;
    cfg->kff                    = 0.0018f;
    cfg->move_pos_tol_mm        = 5.0f;
    cfg->turn_ang_tol_rad       = 2.0f * DL_DEG_TO_RAD_F;
    cfg->move_kp_pos            = 2.5f;
    cfg->move_kp_hdg            = 120.0f;
    cfg->turn_kp_ang            = 2.5f;
    cfg->min_profile_speed_mm_s = 35.0f;
    cfg->cmd_timeout_us         = 500000LL;
}

void drive_logic_init(drive_logic_t *dl, const drive_cfg_t *cfg)
{
    memset(dl, 0, sizeof(*dl));
    if (cfg != NULL) {
        dl->cfg = *cfg;
    } else {
        drive_cfg_defaults(&dl->cfg);
    }

    if (dl->cfg.counts_per_wheel_rev < 1.0f) {
        dl->cfg.counts_per_wheel_rev = 1320.0f;
    }
    if (dl->cfg.track_width_mm < 1.0f) {
        dl->cfg.track_width_mm = 180.0f;
    }

    dl->mm_per_count = (DL_PI_F * dl->cfg.wheel_diameter_mm) / dl->cfg.counts_per_wheel_rev;
    dl->state        = RC_ODOM_HOLDING;
    dl->cmd_mode     = RC_MODE_HOLD;
}

void drive_logic_reset_odom(drive_logic_t *dl)
{
    dl->x_mm           = 0.0f;
    dl->y_mm           = 0.0f;
    dl->theta_rad      = 0.0f;
    dl->vel_l_mm_s     = 0.0f;
    dl->vel_r_mm_s     = 0.0f;
    dl->total_counts_l = 0;
    dl->total_counts_r = 0;
}

void drive_logic_on_stop(drive_logic_t *dl, uint8_t reason)
{
    dl->stopped_latched  = true;
    dl->last_stop_reason = reason;
    dl->state            = RC_ODOM_STOPPED;
    dl->cmd_mode         = RC_MODE_HOLD;
    dl->motion_active    = false;
    dl->target_l_mm_s    = 0.0f;
    dl->target_r_mm_s    = 0.0f;
    reset_pids(dl);
}

void drive_logic_on_cmd(drive_logic_t *dl, const rc_drive_cmd_t *cmd, int64_t now_us)
{
    if (cmd == NULL) {
        return;
    }

    dl->have_cmd    = true;
    dl->last_cmd_us = now_us;

    /*
     * Contract rule (README Section 7):
     * After STOP, the drive ignores modes 1..3 until it receives DRIVE_CMD mode 0 (HOLD).
     */
    if (dl->stopped_latched) {
        if (cmd->mode != RC_MODE_HOLD) {
            return;
        }
        dl->stopped_latched = false;
    }

    dl->cmd_seq = cmd->seq;

    switch (cmd->mode) {
    case RC_MODE_HOLD:
        dl->cmd_mode      = RC_MODE_HOLD;
        dl->motion_active = false;
        dl->target_l_mm_s = 0.0f;
        dl->target_r_mm_s = 0.0f;
        dl->state         = RC_ODOM_HOLDING;
        reset_pids(dl);
        break;

    case RC_MODE_SPEEDS: {
        float vmax = dl->cfg.max_wheel_speed_mm_s;
        dl->cmd_mode      = RC_MODE_SPEEDS;
        dl->motion_active = false;
        dl->target_l_mm_s = clampf((float)cmd->a, -vmax, vmax);
        dl->target_r_mm_s = clampf((float)cmd->b, -vmax, vmax);
        if (cmd->a == 0 && cmd->b == 0) {
            dl->state = RC_ODOM_HOLDING;
        } else {
            dl->state = RC_ODOM_MOVING;
        }
        break;
    }

    case RC_MODE_MOVE: {
        bool new_motion = (dl->cmd_mode != RC_MODE_MOVE) || (cmd->seq != dl->motion_seq);
        dl->cmd_mode = RC_MODE_MOVE;
        if (new_motion) {
            float spd = (cmd->b > 0) ? (float)cmd->b : DL_DEFAULT_MOVE_V;
            dl->motion_active         = true;
            dl->motion_seq            = cmd->seq;
            dl->motion_start_x        = dl->x_mm;
            dl->motion_start_y        = dl->y_mm;
            dl->motion_start_theta    = dl->theta_rad;
            dl->motion_goal_dist_mm   = (float)cmd->a;
            dl->motion_max_speed_mm_s = clampf(spd, dl->cfg.min_profile_speed_mm_s,
                                               dl->cfg.max_wheel_speed_mm_s);
            dl->state                 = RC_ODOM_MOVING;
        }
        break;
    }

    case RC_MODE_TURN: {
        bool new_motion = (dl->cmd_mode != RC_MODE_TURN) || (cmd->seq != dl->motion_seq);
        dl->cmd_mode = RC_MODE_TURN;
        if (new_motion) {
            float spd = (cmd->b > 0) ? (float)cmd->b : DL_DEFAULT_TURN_V;
            dl->motion_active         = true;
            dl->motion_seq            = cmd->seq;
            dl->motion_start_theta    = dl->theta_rad;
            dl->motion_goal_ang_rad   = (float)cmd->a * DL_DEG_TO_RAD_F;
            dl->motion_turn_accum_rad = 0.0f;
            dl->motion_max_speed_mm_s = clampf(spd, dl->cfg.min_profile_speed_mm_s,
                                               dl->cfg.max_wheel_speed_mm_s);
            dl->state                 = RC_ODOM_MOVING;
        }
        break;
    }

    default:
        /* Unknown mode -> safe hold */
        dl->cmd_mode      = RC_MODE_HOLD;
        dl->motion_active = false;
        dl->target_l_mm_s = 0.0f;
        dl->target_r_mm_s = 0.0f;
        dl->state         = RC_ODOM_HOLDING;
        reset_pids(dl);
        break;
    }
}

static float step_wheel_pid(const drive_cfg_t *cfg,
                            wheel_pid_t *pid,
                            float target_mm_s,
                            float meas_mm_s,
                            float dt_s)
{
    /* Slew-rate limit setpoint so abrupt starts don't spike battery current */
    if (cfg->max_accel_mm_s2 > 0.0f) {
        float max_delta = cfg->max_accel_mm_s2 * dt_s;
        float diff      = target_mm_s - pid->setpoint;
        if (diff > max_delta) {
            pid->setpoint += max_delta;
        } else if (diff < -max_delta) {
            pid->setpoint -= max_delta;
        } else {
            pid->setpoint = target_mm_s;
        }
    } else {
        pid->setpoint = target_mm_s;
    }

    /* Dead-stop hold: avoid buzz/creep when target and ramped setpoint are zero */
    if (fabsf(target_mm_s) < 0.5f && fabsf(pid->setpoint) < 0.5f) {
        pid->integral  = 0.0f;
        pid->prev_meas = meas_mm_s;
        return 0.0f;
    }

    float err   = pid->setpoint - meas_mm_s;
    float ff    = cfg->kff * pid->setpoint;
    float p     = cfg->kp * err;
    float d     = -cfg->kd * ((meas_mm_s - pid->prev_meas) / dt_s);
    float raw   = ff + p + pid->integral + d;
    float duty  = clampf(raw, -1.0f, 1.0f);

    /* Conditional integration anti-windup */
    bool sat_hi = (duty >= 1.0f)  && (err > 0.0f);
    bool sat_lo = (duty <= -1.0f) && (err < 0.0f);
    if (!sat_hi && !sat_lo) {
        pid->integral = clampf(pid->integral + (cfg->ki * err * dt_s), -1.0f, 1.0f);
    }

    pid->prev_meas = meas_mm_s;
    return clampf(ff + p + pid->integral + d, -1.0f, 1.0f);
}

void drive_logic_step(drive_logic_t *dl,
                      int32_t dcounts_l,
                      int32_t dcounts_r,
                      float dt_s,
                      int64_t now_us,
                      drive_actuation_t *out)
{
    memset(out, 0, sizeof(*out));
    if (dt_s <= 0.0f) {
        return;
    }

    /* 1. Update odometry (midpoint / RK2 differential kinematics) */
    dl->total_counts_l += (int64_t)dcounts_l;
    dl->total_counts_r += (int64_t)dcounts_r;

    float dl_mm = (float)dcounts_l * dl->mm_per_count;
    float dr_mm = (float)dcounts_r * dl->mm_per_count;

    dl->vel_l_mm_s = dl_mm / dt_s;
    dl->vel_r_mm_s = dr_mm / dt_s;

    float ds     = 0.5f * (dl_mm + dr_mm);
    float dtheta = (dr_mm - dl_mm) / dl->cfg.track_width_mm;
    float mid    = dl->theta_rad + 0.5f * dtheta;

    dl->x_mm      += ds * cosf(mid);
    dl->y_mm      += ds * sinf(mid);
    dl->theta_rad  = wrap_pi(dl->theta_rad + dtheta);

    if (dl->motion_active && dl->cmd_mode == RC_MODE_TURN) {
        dl->motion_turn_accum_rad += dtheta;
    }

    /* 2. Latched STOP overrides everything: hard-disable TB6612FNG STBY */
    if (dl->stopped_latched) {
        dl->state        = RC_ODOM_STOPPED;
        out->stby_enable = false;
        out->brake       = true;
        out->duty_l      = 0.0f;
        out->duty_r      = 0.0f;
        return;
    }

    /* 3. Command watchdog: if no DRIVE_CMD arrived yet or timed out, safely hold */
    bool cmd_timed_out = !dl->have_cmd || ((now_us - dl->last_cmd_us) >= dl->cfg.cmd_timeout_us);
    if (cmd_timed_out) {
        dl->motion_active = false;
        dl->target_l_mm_s = 0.0f;
        dl->target_r_mm_s = 0.0f;
        dl->state         = RC_ODOM_HOLDING;
        reset_pids(dl);
        out->stby_enable = false;
        out->brake       = true;
        out->duty_l      = 0.0f;
        out->duty_r      = 0.0f;
        return;
    }

    /* 4. Update closed-loop MOVE / TURN profile targets */
    if (dl->cmd_mode == RC_MODE_MOVE && dl->motion_active) {
        float dx       = dl->x_mm - dl->motion_start_x;
        float dy       = dl->y_mm - dl->motion_start_y;
        float traveled = dx * cosf(dl->motion_start_theta) + dy * sinf(dl->motion_start_theta);
        float rem      = dl->motion_goal_dist_mm - traveled;

        if (fabsf(rem) <= dl->cfg.move_pos_tol_mm) {
            dl->motion_active = false;
            dl->target_l_mm_s = 0.0f;
            dl->target_r_mm_s = 0.0f;
            dl->state         = RC_ODOM_MOVE_DONE;
            reset_pids(dl);
        } else {
            float v = clampf(rem * dl->cfg.move_kp_pos,
                             -dl->motion_max_speed_mm_s,
                             dl->motion_max_speed_mm_s);
            if (fabsf(v) < dl->cfg.min_profile_speed_mm_s) {
                v = (rem > 0.0f) ? dl->cfg.min_profile_speed_mm_s : -dl->cfg.min_profile_speed_mm_s;
            }
            float hdg_err = wrap_pi(dl->motion_start_theta - dl->theta_rad);
            float corr    = clampf(hdg_err * dl->cfg.move_kp_hdg, -80.0f, 80.0f);
            float vmax    = dl->cfg.max_wheel_speed_mm_s;
            dl->target_l_mm_s = clampf(v - corr, -vmax, vmax);
            dl->target_r_mm_s = clampf(v + corr, -vmax, vmax);
            dl->state         = RC_ODOM_MOVING;
        }
    } else if (dl->cmd_mode == RC_MODE_TURN && dl->motion_active) {
        float rem = dl->motion_goal_ang_rad - dl->motion_turn_accum_rad;

        if (fabsf(rem) <= dl->cfg.turn_ang_tol_rad) {
            dl->motion_active = false;
            dl->target_l_mm_s = 0.0f;
            dl->target_r_mm_s = 0.0f;
            dl->state         = RC_ODOM_MOVE_DONE;
            reset_pids(dl);
        } else {
            float arc_v = rem * (0.5f * dl->cfg.track_width_mm) * dl->cfg.turn_kp_ang;
            arc_v = clampf(arc_v, -dl->motion_max_speed_mm_s, dl->motion_max_speed_mm_s);
            if (fabsf(arc_v) < dl->cfg.min_profile_speed_mm_s) {
                arc_v = (rem > 0.0f) ? dl->cfg.min_profile_speed_mm_s : -dl->cfg.min_profile_speed_mm_s;
            }
            /* Positive angle is CCW: left wheel backward, right wheel forward */
            dl->target_l_mm_s = -arc_v;
            dl->target_r_mm_s = +arc_v;
            dl->state         = RC_ODOM_MOVING;
        }
    }

    /* 5. Holding / Move-done zero-speed state */
    if (dl->state == RC_ODOM_HOLDING || dl->state == RC_ODOM_MOVE_DONE) {
        out->stby_enable = true;
        out->brake       = true;
        out->duty_l      = 0.0f;
        out->duty_r      = 0.0f;
        return;
    }

    /* 6. Active velocity PID for left and right wheels */
    out->stby_enable = true;
    out->brake       = false;
    out->duty_l      = step_wheel_pid(&dl->cfg, &dl->pid_l, dl->target_l_mm_s, dl->vel_l_mm_s, dt_s);
    out->duty_r      = step_wheel_pid(&dl->cfg, &dl->pid_r, dl->target_r_mm_s, dl->vel_r_mm_s, dt_s);
}

void drive_logic_get_odom(const drive_logic_t *dl, rc_odom_t *odom_out)
{
    odom_out->x_mm         = clamp_i16(dl->x_mm);
    odom_out->y_mm         = clamp_i16(dl->y_mm);
    odom_out->heading_cdeg = rc_deg_to_cdeg(dl->theta_rad * DL_RAD_TO_DEG_F);
    odom_out->state        = dl->state;
    odom_out->cmd_seq      = dl->cmd_seq;
}
