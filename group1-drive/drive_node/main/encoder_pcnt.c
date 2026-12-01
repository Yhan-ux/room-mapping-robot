/*
 * encoder_pcnt.c - Hardware ESP32 PCNT 4x quadrature decoder using ESP-IDF driver/pulse_cnt.h.
 */
#include "encoder_pcnt.h"

#include "driver/pulse_cnt.h"
#include "esp_err.h"
#include "esp_log.h"

static const char *TAG = "encoder_pcnt";

#define PCNT_LIMIT        30000
#define PCNT_GLITCH_NS    1000   /* 1 us hardware glitch filter */

static pcnt_unit_handle_t s_unit_l;
static pcnt_unit_handle_t s_unit_r;
static int                s_prev_l;
static int                s_prev_r;
static bool               s_inv_l;
static bool               s_inv_r;

static pcnt_unit_handle_t init_quad_unit(gpio_num_t gpio_a, gpio_num_t gpio_b)
{
    pcnt_unit_config_t ucfg = {
        .high_limit = PCNT_LIMIT,
        .low_limit  = -PCNT_LIMIT,
        .flags = {
            .accum_count = true,
        },
    };
    pcnt_unit_handle_t unit = NULL;
    ESP_ERROR_CHECK(pcnt_new_unit(&ucfg, &unit));

    pcnt_glitch_filter_config_t fcfg = {
        .max_glitch_ns = PCNT_GLITCH_NS,
    };
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(unit, &fcfg));

    pcnt_chan_config_t ch_a_cfg = {
        .edge_gpio_num  = gpio_a,
        .level_gpio_num = gpio_b,
    };
    pcnt_channel_handle_t ch_a = NULL;
    ESP_ERROR_CHECK(pcnt_new_channel(unit, &ch_a_cfg, &ch_a));

    pcnt_chan_config_t ch_b_cfg = {
        .edge_gpio_num  = gpio_b,
        .level_gpio_num = gpio_a,
    };
    pcnt_channel_handle_t ch_b = NULL;
    ESP_ERROR_CHECK(pcnt_new_channel(unit, &ch_b_cfg, &ch_b));

    /* Standard 4x quadrature actions (+4 per cycle when A leads B) */
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ch_a,
                                                 PCNT_CHANNEL_EDGE_ACTION_DECREASE,
                                                 PCNT_CHANNEL_EDGE_ACTION_INCREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(ch_a,
                                                  PCNT_CHANNEL_LEVEL_ACTION_KEEP,
                                                  PCNT_CHANNEL_LEVEL_ACTION_INVERSE));

    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ch_b,
                                                 PCNT_CHANNEL_EDGE_ACTION_INCREASE,
                                                 PCNT_CHANNEL_EDGE_ACTION_DECREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(ch_b,
                                                  PCNT_CHANNEL_LEVEL_ACTION_KEEP,
                                                  PCNT_CHANNEL_LEVEL_ACTION_INVERSE));

    /* Watch points required for accum_count software extension across +/-30000 wrap */
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(unit, PCNT_LIMIT));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(unit, -PCNT_LIMIT));

    /* Enable ESP32 internal pull-ups on encoder inputs (group1_drive.pdf Note 3) */
    ESP_ERROR_CHECK(gpio_set_pull_mode(gpio_a, GPIO_PULLUP_ONLY));
    ESP_ERROR_CHECK(gpio_set_pull_mode(gpio_b, GPIO_PULLUP_ONLY));

    ESP_ERROR_CHECK(pcnt_unit_enable(unit));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(unit));
    ESP_ERROR_CHECK(pcnt_unit_start(unit));
    return unit;
}

void encoder_pcnt_init(const encoder_pcnt_cfg_t *cfg)
{
    s_inv_l  = cfg->invert_left;
    s_inv_r  = cfg->invert_right;
    s_prev_l = 0;
    s_prev_r = 0;

    s_unit_l = init_quad_unit(cfg->left_a_gpio, cfg->left_b_gpio);
    s_unit_r = init_quad_unit(cfg->right_a_gpio, cfg->right_b_gpio);

    ESP_LOGI(TAG, "PCNT 4x quadrature ready (L=%d/%d inv=%d | R=%d/%d inv=%d)",
             (int)cfg->left_a_gpio, (int)cfg->left_b_gpio, (int)s_inv_l,
             (int)cfg->right_a_gpio, (int)cfg->right_b_gpio, (int)s_inv_r);
}

void encoder_pcnt_read_deltas(int32_t *dleft_out, int32_t *dright_out)
{
    int cur_l = 0;
    int cur_r = 0;
    ESP_ERROR_CHECK(pcnt_unit_get_count(s_unit_l, &cur_l));
    ESP_ERROR_CHECK(pcnt_unit_get_count(s_unit_r, &cur_r));

    int32_t dl = (int32_t)(cur_l - s_prev_l);
    int32_t dr = (int32_t)(cur_r - s_prev_r);
    s_prev_l   = cur_l;
    s_prev_r   = cur_r;

    if (s_inv_l) { dl = -dl; }
    if (s_inv_r) { dr = -dr; }

    *dleft_out  = dl;
    *dright_out = dr;
}
