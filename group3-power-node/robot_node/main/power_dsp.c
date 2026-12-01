/*
 * power_dsp.c - Single-precision float32 FIR decimator and battery state hysteresis.
 *
 * Uses float32 everywhere (no double promotion) for the ESP32 single-precision FPU.
 */
#include "power_dsp.h"

#include <string.h>

void fir_decim_init(fir_decim_t *f)
{
    memset(f, 0, sizeof(*f));
}

bool fir_decim_push(fir_decim_t *f, float x, float *y_out)
{
    f->z[f->pos] = x;
    f->sample_count++;

    bool produced = false;
    if (++f->phase == DSP_P_DECIM) {
        f->phase = 0;
        float acc = 0.0f;
        int k = f->pos;
        for (int i = 0; i < DSP_P_NTAPS; i++) {
            acc += dsp_p_b[i] * f->z[k];
            k = (k == 0) ? (DSP_P_NTAPS - 1) : (k - 1);
        }
        if (y_out != NULL) {
            *y_out = acc;
        }
        produced = true;
    }

    f->pos = (f->pos + 1 == DSP_P_NTAPS) ? 0 : (f->pos + 1);
    return produced;
}

void power_dsp_init(power_dsp_t *p)
{
    memset(p, 0, sizeof(*p));
    p->state = RC_POWER_OK;
}

uint8_t power_batt_update(uint8_t cur_state, float pack_mv_flt)
{
    switch (cur_state) {
    case RC_POWER_OK:
        if (pack_mv_flt < POWER_CRIT_MV) {
            return RC_POWER_CRITICAL;
        }
        if (pack_mv_flt < POWER_LOW_MV) {
            return RC_POWER_LOW;
        }
        return RC_POWER_OK;

    case RC_POWER_LOW:
        if (pack_mv_flt < POWER_CRIT_MV) {
            return RC_POWER_CRITICAL;
        }
        if (pack_mv_flt > POWER_LOW_MV + POWER_HYST_MV) {
            return RC_POWER_OK;
        }
        return RC_POWER_LOW;

    case RC_POWER_CRITICAL:
    default:
        /* Latch critical until power cycle / reset so resting rebound never clears STOP. */
        return RC_POWER_CRITICAL;
    }
}

bool power_dsp_step(power_dsp_t *p, float pack_mv_raw, float rail_mv_raw)
{
    float y_pack = 0.0f;
    float y_rail = 0.0f;
    bool out_p = fir_decim_push(&p->pack_flt, pack_mv_raw, &y_pack);
    bool out_r = fir_decim_push(&p->rail_flt, rail_mv_raw, &y_rail);

    if (out_p && out_r) {
        p->pack_mv_flt = y_pack;
        p->rail_mv_flt = y_rail;
        if (!p->warmed_up && p->pack_flt.sample_count >= (uint32_t)DSP_P_NTAPS) {
            p->warmed_up = true;
        }
        if (p->warmed_up) {
            p->state = power_batt_update(p->state, p->pack_mv_flt);
        }
        return true;
    }
    return false;
}

static uint16_t clamp_u16(float v)
{
    if (v <= 0.0f) {
        return 0;
    }
    if (v >= 65535.0f) {
        return 65535;
    }
    return (uint16_t)(v + 0.5f);
}

rc_power_t power_dsp_to_can(const power_dsp_t *p)
{
    rc_power_t msg;
    msg.pack_mv  = clamp_u16(p->pack_mv_flt);
    msg.rail5_mv = clamp_u16(p->rail_mv_flt);
    msg.state    = p->state;
    return msg;
}

const char *power_state_str(uint8_t state)
{
    switch (state) {
    case RC_POWER_OK:       return "ok";
    case RC_POWER_LOW:      return "low";
    case RC_POWER_CRITICAL: return "critical";
    default:                return "critical";
    }
}
