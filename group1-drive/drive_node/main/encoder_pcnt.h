/*
 * encoder_pcnt.h - Hardware ESP32 PCNT 4x quadrature encoder reader (left & right).
 */
#ifndef ENCODER_PCNT_H
#define ENCODER_PCNT_H

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    gpio_num_t left_a_gpio;
    gpio_num_t left_b_gpio;
    gpio_num_t right_a_gpio;
    gpio_num_t right_b_gpio;
    bool       invert_left;
    bool       invert_right;
} encoder_pcnt_cfg_t;

/* Initialize two PCNT units in 4x quadrature mode with internal pull-ups and 1 us glitch filter. */
void encoder_pcnt_init(const encoder_pcnt_cfg_t *cfg);

/* Read signed 4x quadrature count deltas since the previous call (no counts lost between reads). */
void encoder_pcnt_read_deltas(int32_t *dleft_out, int32_t *dright_out);

#ifdef __cplusplus
}
#endif

#endif /* ENCODER_PCNT_H */
