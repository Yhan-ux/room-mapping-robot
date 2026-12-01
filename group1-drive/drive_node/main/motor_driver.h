/*
 * motor_driver.h - TB6612FNG dual H-bridge driver (LEDC PWM + direction + STBY).
 */
#ifndef MOTOR_DRIVER_H
#define MOTOR_DRIVER_H

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    gpio_num_t pwma_gpio;
    gpio_num_t ain1_gpio;
    gpio_num_t ain2_gpio;
    gpio_num_t pwmb_gpio;
    gpio_num_t bin1_gpio;
    gpio_num_t bin2_gpio;
    gpio_num_t stby_gpio;     /* GPIO_NUM_NC (-1) if STBY is hardwired HIGH */
    uint32_t   pwm_freq_hz;
    bool       invert_left;
    bool       invert_right;
} motor_driver_cfg_t;

/* Initialize GPIOs (STBY LOW first) and LEDC 10-bit PWM channels at 0% duty. */
void motor_driver_init(const motor_driver_cfg_t *cfg);

/* Apply normalized duties [-1.0, +1.0], standby enable, and zero-speed short-brake. */
void motor_driver_set(float duty_l, float duty_r, bool stby_enable, bool brake);

/* Immediate hardware cutoff: pulls STBY LOW and zeroes PWM + direction pins. */
void motor_driver_emergency_stop(void);

#ifdef __cplusplus
}
#endif

#endif /* MOTOR_DRIVER_H */
