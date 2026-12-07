/*
 * power_dsp.h - Pure float32 FIR decimator (100 Hz -> 10 Hz) and battery hysteresis
 * state machine for Group 3 (PWR-2, DSP-P-1, DSP-P-2).
 *
 * Hardware-independent so it compiles identically on ESP32 and in host unit tests.
 */
#ifndef POWER_DSP_H
#define POWER_DSP_H

#include <stdbool.h>
#include <stdint.h>

#include "dsp_p_coef.h"
#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 3S Li-ion pack thresholds (mV) and hysteresis (DSP-P-2). */
#define POWER_LOW_MV   10500.0f   /* 3.50 V/cell */
#define POWER_CRIT_MV   9900.0f   /* 3.30 V/cell */
#define POWER_HYST_MV    250.0f   /* 0.25 V hysteresis band */

/* Circular-buffer FIR decimator: computes output only every DSP_P_DECIM-th sample. */
typedef struct {
    float z[DSP_P_NTAPS];
    int   pos;
    int   phase;
    uint32_t sample_count;
} fir_decim_t;

typedef struct {
    fir_decim_t pack_flt;
    fir_decim_t rail_flt;
    uint8_t     state;           /* RC_POWER_OK / RC_POWER_LOW / RC_POWER_CRITICAL */
    float       pack_mv_flt;
    float       rail_mv_flt;
    bool        warmed_up;       /* true once at least DSP_P_NTAPS samples have been fed */
} power_dsp_t;

void    fir_decim_init(fir_decim_t *f);
bool    fir_decim_push(fir_decim_t *f, float x, float *y_out);

void    power_dsp_init(power_dsp_t *p);

/*
 * Feed one 100 Hz sample pair (pack_mv_raw, rail_mv_raw).
 * Returns true at 10 Hz when a decimated output is ready and updates p->pack_mv_flt,
 * p->rail_mv_flt, and p->state (after filter warm-up).
 */
bool    power_dsp_step(power_dsp_t *p, float pack_mv_raw, float rail_mv_raw);

/* Hysteresis transition function exposed for unit testing.
 * Policy: critical latches until reset/power-cycle so a resting battery rebound
 * cannot clear a critical-battery STOP automatically.
 */
uint8_t power_batt_update(uint8_t cur_state, float pack_mv_flt);

/* Pack current filtered telemetry into CAN POWER frame struct (clamped to uint16). */
rc_power_t power_dsp_to_can(const power_dsp_t *p);

const char *power_state_str(uint8_t state);

#ifdef __cplusplus
}
#endif

#endif /* POWER_DSP_H */
