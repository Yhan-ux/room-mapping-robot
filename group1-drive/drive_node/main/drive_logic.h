/*
 * drive_logic.h - Pure-C differential drive control, odometry, velocity PID, and
 *                 CAN contract state machine for Group 1 (DRV-1..6).
 *
 * Zero ESP-IDF dependencies so every mode, STOP latch, timeout, odometry step, and
 * PID response can be unit-tested on the host PC before flashing.
 */
#ifndef DRIVE_LOGIC_H
#define DRIVE_LOGIC_H

#include <stdbool.h>
#include <stdint.h>

#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float   wheel_diameter_mm;
    float   track_width_mm;
    float   counts_per_wheel_rev;
    float   max_wheel_speed_mm_s;
    float   max_accel_mm_s2;       /* 0 disables slew limiting */
    float   kp;                    /* duty per (mm/s) */
    float   ki;                    /* duty per mm */
    float   kd;                    /* duty*s per (mm/s) */
    float   kff;                   /* feedforward duty per (mm/s) */
    float   move_pos_tol_mm;       /* RC_MODE_MOVE completion tolerance */
    float   turn_ang_tol_rad;      /* RC_MODE_TURN completion tolerance */
    float   move_kp_pos;           /* proportional speed gain (1/s) */
    float   move_kp_hdg;           /* heading hold gain (mm/s per rad) */
    float   turn_kp_ang;           /* turn proportional speed gain (1/s) */
    float   min_profile_speed_mm_s;/* minimum creep speed near MOVE/TURN goal */
    int64_t cmd_timeout_us;        /* DRIVE_CMD watchdog timeout */
} drive_cfg_t;

typedef struct {
    float duty_l;      /* normalized [-1.0, +1.0] */
    float duty_r;      /* normalized [-1.0, +1.0] */
    bool  stby_enable; /* false -> TB6612FNG STBY LOW (hard motor disable) */
    bool  brake;       /* true when holding at zero speed */
} drive_actuation_t;

typedef struct {
    float integral;
    float prev_meas;
    float setpoint;
} wheel_pid_t;

typedef struct {
    drive_cfg_t cfg;
    float       mm_per_count;

    /* Odometry pose (robot starts at origin facing +X) */
    float   x_mm;
    float   y_mm;
    float   theta_rad;
    float   vel_l_mm_s;
    float   vel_r_mm_s;
    int64_t total_counts_l;
    int64_t total_counts_r;

    /* Command & safety state machine */
    uint8_t state;            /* RC_ODOM_HOLDING / MOVING / MOVE_DONE / STOPPED */
    uint8_t cmd_mode;         /* active RC_MODE_* */
    uint8_t cmd_seq;          /* latest accepted DRIVE_CMD seq */
    uint8_t last_stop_reason;
    bool    stopped_latched;  /* true after STOP; cleared ONLY by DRIVE_CMD mode 0 */
    bool    have_cmd;
    int64_t last_cmd_us;

    /* Speed targets (mm/s) */
    float target_l_mm_s;
    float target_r_mm_s;

    /* Closed-loop MOVE / TURN profile state */
    bool    motion_active;
    uint8_t motion_seq;
    float   motion_start_x;
    float   motion_start_y;
    float   motion_start_theta;
    float   motion_goal_dist_mm;
    float   motion_goal_ang_rad;
    float   motion_turn_accum_rad;
    float   motion_max_speed_mm_s;

    wheel_pid_t pid_l;
    wheel_pid_t pid_r;
} drive_logic_t;

/* Populate reasonable defaults for a JGB37-520 differential chassis. */
void drive_cfg_defaults(drive_cfg_t *cfg);

/* Initialize drive state machine and odometry at (0, 0, 0). */
void drive_logic_init(drive_logic_t *dl, const drive_cfg_t *cfg);

/* Reset odometry pose and total encoder counts to zero. */
void drive_logic_reset_odom(drive_logic_t *dl);

/*
 * Handle incoming CAN STOP frame (0x010).
 * Immediately latches RC_ODOM_STOPPED; modes 1-3 are ignored until DRIVE_CMD mode 0 arrives.
 */
void drive_logic_on_stop(drive_logic_t *dl, uint8_t reason);

/*
 * Handle incoming CAN DRIVE_CMD frame (0x100).
 * Contract rule: while STOPPED is latched, modes 1..3 are ignored until mode 0 (HOLD) is seen.
 *   mode 0 (HOLD):   releases STOP latch, stops wheels.
 *   mode 1 (SPEEDS): a = left mm/s, b = right mm/s.
 *   mode 2 (MOVE):   a = signed distance mm, b = max speed mm/s (<=0 uses default 200 mm/s).
 *   mode 3 (TURN):   a = signed angle deg (+CCW), b = max wheel speed mm/s (<=0 uses 150 mm/s).
 */
void drive_logic_on_cmd(drive_logic_t *dl, const rc_drive_cmd_t *cmd, int64_t now_us);

/*
 * Execute one control step (typically every 10 ms / 100 Hz).
 * Updates odometry from encoder deltas, checks command watchdog, runs MOVE/TURN & wheel PID,
 * and writes motor actuation outputs into `out`.
 */
void drive_logic_step(drive_logic_t *dl,
                      int32_t dcounts_l,
                      int32_t dcounts_r,
                      float dt_s,
                      int64_t now_us,
                      drive_actuation_t *out);

/* Build the current CAN ODOM frame (0x180). */
void drive_logic_get_odom(const drive_logic_t *dl, rc_odom_t *odom_out);

#ifdef __cplusplus
}
#endif

#endif /* DRIVE_LOGIC_H */
