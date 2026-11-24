/*
 * app.h - group 2 lidar node (Nucleo-F446RE + LDS02RR): bring-up application.
 *
 * Call app_start() once, from freertos.c, in  USER CODE BEGIN RTOS_THREADS.
 * Everything here runs on top of the CubeMX-generated init code (see CUBEMX_SETUP.md).
 */
#ifndef APP_H
#define APP_H

/* ---------------- settings you will change on the bench ---------------- */

/* Raw lidar angle that points at the robot's front (LID-5). Find it with a box straight ahead. */
#define LIDAR_FRONT_OFFSET    0
/* LDS02RR raw angles run clockwise. If a box on the robot's LEFT shows near i = 270 instead of 90,
 * set this to 0. */
#define LIDAR_RAW_CLOCKWISE   1

/* Spin control (LID-2). Duty is 0..1 of the TIM3 period. */
#define SPIN_TARGET_RPM       300.0f
#define SPIN_PERIOD_MS        20u        /* stated PID period (SYS-2) */
#define SPIN_KICK_DUTY        0.60f      /* open-loop duty until packets arrive: measure the lowest that starts */
#define SPIN_DUTY_MIN         0.20f
#define SPIN_DUTY_MAX         1.00f
#define SPIN_KP               0.003f     /* duty per RPM of error            } Kaia.ai's LDS02RR values:  */
#define SPIN_KI               0.001f     /* duty per (RPM x second) of error } starting points to tune   */
#define SPIN_READY_TOL_RPM    10.0f
#define SPIN_FAULT_MS         3000u      /* no valid packets this long with the motor on -> state 4 */

/* Set to 0 to keep the motor off at boot (B1 still prints scans). */
#define MOTOR_ON_AT_BOOT      1

void app_start(void);

#endif /* APP_H */
