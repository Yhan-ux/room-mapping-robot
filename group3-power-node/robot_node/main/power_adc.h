/*
 * power_adc.h - Calibrated ADC1 sampling (100 Hz via gptimer), DSP-P FIR decimation
 * to 10 Hz, battery hysteresis states, and 1 Hz CAN POWER + MQTT telemetry publishing
 * (PWR-2, PWR-7, DSP-P-1, DSP-P-2).
 */
#ifndef POWER_ADC_H
#define POWER_ADC_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Start ADC1_CH6 (GPIO34 pack) + ADC1_CH7 (GPIO35 rail), 100 Hz gptimer, and Core 1 power task. */
void     power_adc_init(void);

/* Latest filtered battery state (RC_POWER_OK / LOW / CRITICAL), lock-free read for Core 1 control. */
uint8_t  power_adc_get_state(void);

/* Diagnostics: count of 10 ms periods missed by the power task (for CAO/slides). */
uint32_t power_adc_missed_ticks(void);

#ifdef __cplusplus
}
#endif

#endif /* POWER_ADC_H */
