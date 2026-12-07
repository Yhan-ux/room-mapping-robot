/*
 * stop_path.h - Hardware stop button path and CAO-P timing harness (PWR-10, CAO-P-1..3, SYS-3).
 *
 * Supports both designs for CAO-P comparison (selected via menuconfig):
 *   Design A (CONFIG_ROBOT_STOP_PATH_ISR_TX=y): GPIO ISR transmits STOP(1) directly.
 *   Design B (CONFIG_ROBOT_STOP_PATH_ISR_TX=n): GPIO ISR wakes prio-24 task on Core 1 -> transmit.
 *
 * Timestamps use esp_timer_get_time() (us) stored in RAM and printed outside the measured path
 * in `CAO,<case>,<us>` format for `robot-cao/scripts/cao_stats.py`.
 */
#ifndef STOP_PATH_H
#define STOP_PATH_H

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Initialize stop button GPIO (falling edge, pull-up) and (if Design B) Core 1 prio-24 task. */
void stop_path_init(gpio_num_t btn_gpio);

/* Callback passed to can_bus_init() to capture on_tx_done timestamp of STOP frame. */
void stop_path_on_tx_done(int64_t tx_done_us);

/* Atomically consume whether the stop button fired since the last check (called by control task). */
bool stop_path_consume_triggered(void);

/* Print any completed CAO-P timing samples from RAM (call from a low-priority task, NEVER ISR). */
void stop_path_flush_cao_logs(void);

#ifdef __cplusplus
}
#endif

#endif /* STOP_PATH_H */
