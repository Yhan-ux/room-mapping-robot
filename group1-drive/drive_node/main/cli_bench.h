/*
 * cli_bench.h - Optional Core 0 USB serial bench console for standalone Group 1 testing.
 *
 * Lets Group 1 test motors, encoders, PID, and odometry over USB without Group 3 or CAN.
 * Automatically yields the instant any real CAN STOP or DRIVE_CMD frame arrives.
 */
#ifndef CLI_BENCH_H
#define CLI_BENCH_H

#include <stdbool.h>
#include <stdint.h>

#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    CLI_ACTION_NONE = 0,
    CLI_ACTION_HELP,
    CLI_ACTION_STATUS,
    CLI_ACTION_ZERO,
    CLI_ACTION_STOP,
    CLI_ACTION_HOLD,
    CLI_ACTION_SPEED,
    CLI_ACTION_MOVE,
    CLI_ACTION_TURN,
    CLI_ACTION_INVALID,
} cli_action_t;

typedef struct {
    cli_action_t action;
    int16_t      a;           /* left mm/s, dist mm, or angle deg */
    int16_t      b;           /* right mm/s, or profile max speed mm/s */
    float        duration_s;  /* speed auto-hold duration (<=0 means manual hold/stop) */
} cli_cmd_t;

/* Pure-C line parser (unit-testable on host). */
void cli_bench_parse_line(const char *line, cli_cmd_t *out);

#ifdef ESP_PLATFORM
typedef struct {
    void (*apply_cmd)(const rc_drive_cmd_t *cmd, int64_t now_us);
    void (*apply_stop)(uint8_t reason);
    void (*reset_odom)(void);
    void (*print_status)(void);
    bool (*is_motion_done)(void);
} cli_bench_hooks_t;

/* Start Core 0 low-priority USB CLI task (115200 baud UART0 console). */
void cli_bench_start(const cli_bench_hooks_t *hooks);

/* Call whenever a real CAN STOP or DRIVE_CMD frame arrives; yields control to CAN immediately. */
void cli_bench_notify_can_rx(void);
#endif

#ifdef __cplusplus
}
#endif

#endif /* CLI_BENCH_H */
