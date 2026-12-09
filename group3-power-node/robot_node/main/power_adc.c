/*
 * power_adc.c - 100 Hz ADC1 sampling + DSP-P decimation task on Core 1.
 */
#include "power_adc.h"

#include <stdio.h>

#include "can_bus.h"
#include "driver/gptimer.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "net_mqtt.h"
#include "power_dsp.h"
#include "sdkconfig.h"

static const char *TAG = "power_adc";

/* Starting pin plan: GPIO34 = ADC1_CH6 (pack), GPIO35 = ADC1_CH7 (5 V rail). */
#define PACK_ADC_CH  ADC_CHANNEL_6
#define RAIL_ADC_CH  ADC_CHANNEL_7

static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t         s_cali;
static TaskHandle_t              s_power_task;
static power_dsp_t               s_dsp;

static volatile uint8_t          s_latest_state = RC_POWER_OK;
static volatile uint32_t         s_missed_ticks;

static bool IRAM_ATTR on_adc_timer_alarm(gptimer_handle_t timer,
                                         const gptimer_alarm_event_data_t *edata,
                                         void *ctx)
{
    (void)timer;
    (void)edata;
    (void)ctx;
    BaseType_t woke = pdFALSE;
    vTaskNotifyGiveFromISR(s_power_task, &woke);
    return woke == pdTRUE;
}

#ifndef CONFIG_ROBOT_BENCH_USB_NO_12V
static float read_pin_mv(adc_channel_t ch)
{
    int raw = 0;
    int mv  = 0;
    if (adc_oneshot_read(s_adc, ch, &raw) == ESP_OK) {
        if (s_cali != NULL && adc_cali_raw_to_voltage(s_cali, raw, &mv) == ESP_OK) {
            return (float)mv;
        }
        /* Fallback uncalibrated linear approximation (only if eFuse cali unavailable) */
        return (float)raw * (3300.0f / 4095.0f);
    }
    return 0.0f;
}
#endif

/*
 * Task: power
 * Core: 1 | Priority: 15 (below stop_path=24, can_rx=21, control=20)
 * Trigger: 100 Hz gptimer (10 ms) | Deadline: soft 10 ms
 * Work: sample ADC1 pack & rail, run 57-tap float32 FIR decimator -> 10 Hz,
 *       update battery hysteresis state, emit CAN POWER + MQTT telemetry every 1 s.
 */
static void power_task(void *arg)
{
    (void)arg;
#ifndef CONFIG_ROBOT_BENCH_USB_NO_12V
    const float pack_scale = 10000.0f / (float)CONFIG_ROBOT_PACK_DIV_RATIO_X10000;
    const float rail_scale = 10000.0f / (float)CONFIG_ROBOT_RAIL_DIV_RATIO_X10000;
#endif

    uint32_t dec_out_count = 0;
#ifdef CONFIG_ROBOT_DSP_CSV_LOG
    uint32_t csv_seq = 0;
    printf("seq,x,y\n");
#endif

    for (;;) {
        uint32_t n = ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        if (n > 1U) {
            s_missed_ticks += (n - 1U);
        }

#ifdef CONFIG_ROBOT_BENCH_USB_NO_12V
        float pack_raw_mv = 12080.0f;
        float rail_raw_mv = 5070.0f;
#else
        float pack_raw_mv = read_pin_mv(PACK_ADC_CH) * pack_scale;
        float rail_raw_mv = read_pin_mv(RAIL_ADC_CH) * rail_scale;
#endif

        bool produced = power_dsp_step(&s_dsp, pack_raw_mv, rail_raw_mv);

#ifdef CONFIG_ROBOT_DSP_CSV_LOG
        if (produced) {
            printf("%lu,%.3f,%.3f\n",
                   (unsigned long)csv_seq++,
                   (double)pack_raw_mv,
                   (double)s_dsp.pack_mv_flt);
        } else {
            printf("%lu,%.3f,\n",
                   (unsigned long)csv_seq++,
                   (double)pack_raw_mv);
        }
#endif

        if (produced) {
            s_latest_state = s_dsp.state;
            if (++dec_out_count >= (uint32_t)DSP_P_OUT_HZ) {
                dec_out_count = 0;
                rc_power_t pwr = power_dsp_to_can(&s_dsp);
                (void)can_bus_send_power(&pwr);
                net_mqtt_post_telemetry(&pwr);
            }
        }
    }
}

void power_adc_init(void)
{
    power_dsp_init(&s_dsp);

    adc_oneshot_unit_init_cfg_t unit_cfg = {
        .unit_id = ADC_UNIT_1,
    };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &s_adc));

    adc_oneshot_chan_cfg_t ch_cfg = {
        .atten    = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc, PACK_ADC_CH, &ch_cfg));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc, RAIL_ADC_CH, &ch_cfg));

    adc_cali_line_fitting_config_t cali_cfg = {
        .unit_id  = ADC_UNIT_1,
        .atten    = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    esp_err_t cal_err = adc_cali_create_scheme_line_fitting(&cali_cfg, &s_cali);
    if (cal_err != ESP_OK) {
        ESP_LOGW(TAG, "ADC line-fitting calibration unavailable (%s); using raw fallback",
                 esp_err_to_name(cal_err));
        s_cali = NULL;
    }

    BaseType_t ok = xTaskCreatePinnedToCore(power_task, "power", 4096, NULL, 15, &s_power_task, 1);
    configASSERT(ok == pdPASS);

    /* 100 Hz gptimer (10,000 us alarm at 1 MHz resolution) */
    gptimer_handle_t timer = NULL;
    gptimer_config_t tcfg = {
        .clk_src       = GPTIMER_CLK_SRC_DEFAULT,
        .direction     = GPTIMER_COUNT_UP,
        .resolution_hz = 1000000,
    };
    ESP_ERROR_CHECK(gptimer_new_timer(&tcfg, &timer));

    gptimer_event_callbacks_t cbs = {
        .on_alarm = on_adc_timer_alarm,
    };
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer, &cbs, NULL));

    gptimer_alarm_config_t acfg = {
        .alarm_count                = 1000000ULL / (uint64_t)DSP_P_FS_HZ,
        .reload_count               = 0,
        .flags.auto_reload_on_alarm = true,
    };
    ESP_ERROR_CHECK(gptimer_set_alarm_action(timer, &acfg));
    ESP_ERROR_CHECK(gptimer_enable(timer));
    ESP_ERROR_CHECK(gptimer_start(timer));

    ESP_LOGI(TAG, "ADC1 + DSP-P started: %d Hz -> %d Hz (%d-tap FIR), pack_ratio=0.%04d, rail_ratio=0.%04d",
             DSP_P_FS_HZ, DSP_P_OUT_HZ, DSP_P_NTAPS,
             CONFIG_ROBOT_PACK_DIV_RATIO_X10000, CONFIG_ROBOT_RAIL_DIV_RATIO_X10000);
}

uint8_t power_adc_get_state(void)
{
    return s_latest_state;
}

uint32_t power_adc_missed_ticks(void)
{
    return s_missed_ticks;
}
