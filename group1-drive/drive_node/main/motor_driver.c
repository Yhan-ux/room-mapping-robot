/*
 * motor_driver.c - TB6612FNG dual H-bridge driver using ESP-IDF LEDC + GPIO.
 */
#include "motor_driver.h"

#include <math.h>

#include "driver/ledc.h"
#include "esp_err.h"
#include "esp_log.h"

static const char *TAG = "motor_driver";

#define MD_LEDC_MODE      LEDC_LOW_SPEED_MODE
#define MD_LEDC_TIMER     LEDC_TIMER_0
#define MD_LEDC_RES       LEDC_TIMER_10_BIT
#define MD_LEDC_MAX_DUTY  ((1U << 10) - 1U)   /* 1023 */
#define MD_CH_LEFT        LEDC_CHANNEL_0
#define MD_CH_RIGHT       LEDC_CHANNEL_1
#define MD_ZERO_THRESH    0.001f

static motor_driver_cfg_t s_cfg;

static void config_output_low(gpio_num_t pin)
{
    if (pin < 0) {
        return;
    }
    gpio_config_t io = {
        .pin_bit_mask = (1ULL << (uint32_t)pin),
        .mode         = GPIO_MODE_OUTPUT,
        .pull_up_en   = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type    = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&io));
    ESP_ERROR_CHECK(gpio_set_level(pin, 0));
}

static void apply_channel(gpio_num_t in1, gpio_num_t in2, ledc_channel_t ch,
                          float duty, bool invert, bool brake)
{
    if (invert) {
        duty = -duty;
    }
    if (duty > 1.0f)  { duty = 1.0f; }
    if (duty < -1.0f) { duty = -1.0f; }

    float mag = fabsf(duty);
    if (mag < MD_ZERO_THRESH) {
        if (brake) {
            /* TB6612FNG short brake: IN1=H, IN2=H, PWM=0 */
            gpio_set_level(in1, 1);
            gpio_set_level(in2, 1);
        } else {
            /* TB6612FNG coast/stop: IN1=L, IN2=L, PWM=0 */
            gpio_set_level(in1, 0);
            gpio_set_level(in2, 0);
        }
        ledc_set_duty(MD_LEDC_MODE, ch, 0);
        ledc_update_duty(MD_LEDC_MODE, ch);
        return;
    }

    if (duty > 0.0f) {
        gpio_set_level(in1, 1);
        gpio_set_level(in2, 0);
    } else {
        gpio_set_level(in1, 0);
        gpio_set_level(in2, 1);
    }

    uint32_t raw = (uint32_t)(mag * (float)MD_LEDC_MAX_DUTY + 0.5f);
    if (raw > MD_LEDC_MAX_DUTY) {
        raw = MD_LEDC_MAX_DUTY;
    }
    ledc_set_duty(MD_LEDC_MODE, ch, raw);
    ledc_update_duty(MD_LEDC_MODE, ch);
}

void motor_driver_init(const motor_driver_cfg_t *cfg)
{
    s_cfg = *cfg;

    /* Keep STBY LOW first so motors cannot twitch while direction/PWM pins initialize. */
    config_output_low(s_cfg.stby_gpio);
    config_output_low(s_cfg.ain1_gpio);
    config_output_low(s_cfg.ain2_gpio);
    config_output_low(s_cfg.bin1_gpio);
    config_output_low(s_cfg.bin2_gpio);

    ledc_timer_config_t tcfg = {
        .speed_mode      = MD_LEDC_MODE,
        .duty_resolution = MD_LEDC_RES,
        .timer_num       = MD_LEDC_TIMER,
        .freq_hz         = s_cfg.pwm_freq_hz,
        .clk_cfg         = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&tcfg));

    ledc_channel_config_t ch_a = {
        .gpio_num   = s_cfg.pwma_gpio,
        .speed_mode = MD_LEDC_MODE,
        .channel    = MD_CH_LEFT,
        .timer_sel  = MD_LEDC_TIMER,
        .duty       = 0,
        .hpoint     = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&ch_a));

    ledc_channel_config_t ch_b = {
        .gpio_num   = s_cfg.pwmb_gpio,
        .speed_mode = MD_LEDC_MODE,
        .channel    = MD_CH_RIGHT,
        .timer_sel  = MD_LEDC_TIMER,
        .duty       = 0,
        .hpoint     = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&ch_b));

    ESP_LOGI(TAG, "TB6612FNG ready @ %lu Hz (PWMA=%d AIN1=%d AIN2=%d | PWMB=%d BIN1=%d BIN2=%d | STBY=%d)",
             (unsigned long)s_cfg.pwm_freq_hz,
             (int)s_cfg.pwma_gpio, (int)s_cfg.ain1_gpio, (int)s_cfg.ain2_gpio,
             (int)s_cfg.pwmb_gpio, (int)s_cfg.bin1_gpio, (int)s_cfg.bin2_gpio,
             (int)s_cfg.stby_gpio);
}

void motor_driver_emergency_stop(void)
{
    if (s_cfg.stby_gpio >= 0) {
        gpio_set_level(s_cfg.stby_gpio, 0);
    }
    ledc_set_duty(MD_LEDC_MODE, MD_CH_LEFT, 0);
    ledc_update_duty(MD_LEDC_MODE, MD_CH_LEFT);
    ledc_set_duty(MD_LEDC_MODE, MD_CH_RIGHT, 0);
    ledc_update_duty(MD_LEDC_MODE, MD_CH_RIGHT);
    gpio_set_level(s_cfg.ain1_gpio, 0);
    gpio_set_level(s_cfg.ain2_gpio, 0);
    gpio_set_level(s_cfg.bin1_gpio, 0);
    gpio_set_level(s_cfg.bin2_gpio, 0);
}

void motor_driver_set(float duty_l, float duty_r, bool stby_enable, bool brake)
{
    if (!stby_enable) {
        motor_driver_emergency_stop();
        return;
    }

    apply_channel(s_cfg.ain1_gpio, s_cfg.ain2_gpio, MD_CH_LEFT,  duty_l, s_cfg.invert_left,  brake);
    apply_channel(s_cfg.bin1_gpio, s_cfg.bin2_gpio, MD_CH_RIGHT, duty_r, s_cfg.invert_right, brake);

    if (s_cfg.stby_gpio >= 0) {
        gpio_set_level(s_cfg.stby_gpio, 1);
    }
}
