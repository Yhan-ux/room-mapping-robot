/*
 * can_bus.c - ESP-IDF v6.1 TWAI node implementation for Group 3 robot node.
 */
#include "can_bus.h"

#include <string.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "hal/gpio_ll.h"
#include "soc/gpio_struct.h"

static const char *TAG = "can_bus";

#define CAN_RX_QUEUE_LEN 160   /* 120 SCAN_DATA + SCAN_END + ROOM + periodic frames */

static twai_node_handle_t    s_node;
static QueueHandle_t         s_rx_q;
static can_stop_tx_done_cb_t s_stop_tx_done_cb;

static volatile uint32_t s_rx_drops;
static volatile uint32_t s_tx_drops;
static volatile bool     s_bus_off;

/* Static TX buffers (one per message ID so pointers remain valid until TX completes). */
static uint8_t      s_stop_isr_buf[8];
static twai_frame_t s_stop_isr_frame = { .header.id = RC_ID_STOP, .buffer = s_stop_isr_buf };

static uint8_t      s_stop_buf[8];
static twai_frame_t s_stop_frame = { .header.id = RC_ID_STOP, .buffer = s_stop_buf };

static uint8_t      s_drive_buf[8];
static twai_frame_t s_drive_frame = { .header.id = RC_ID_DRIVE_CMD, .buffer = s_drive_buf };

static uint8_t      s_scan_buf[8];
static twai_frame_t s_scan_frame = { .header.id = RC_ID_SCAN_CMD, .buffer = s_scan_buf };

static uint8_t      s_power_buf[8];
static twai_frame_t s_power_frame = { .header.id = RC_ID_POWER, .buffer = s_power_buf };

static bool IRAM_ATTR on_rx_done(twai_node_handle_t h,
                                 const twai_rx_done_event_data_t *edata,
                                 void *ctx)
{
    (void)edata;
    (void)ctx;
    uint8_t buf[8];
    twai_frame_t f = { .buffer = buf, .buffer_len = sizeof(buf) };
    BaseType_t woke = pdFALSE;

    if (twai_node_receive_from_isr(h, &f) == ESP_OK && !f.header.ide) {
        can_rx_msg_t msg;
        msg.id    = f.header.id;
        msg.dlc   = (uint8_t)(f.header.dlc > 8U ? 8U : f.header.dlc);
        msg.rx_us = esp_timer_get_time();
        memcpy(msg.data, buf, msg.dlc);
        if (xQueueSendFromISR(s_rx_q, &msg, &woke) != pdTRUE) {
            s_rx_drops++;
        }
    }
    return woke == pdTRUE;
}

static bool IRAM_ATTR on_tx_done(twai_node_handle_t h,
                                 const twai_tx_done_event_data_t *edata,
                                 void *ctx)
{
    (void)h;
    (void)ctx;
    /* Match the exact hardware stop-button frame pointer so control-task STOPs never skew CAO-P */
    if (edata != NULL && edata->done_tx_frame == &s_stop_isr_frame
        && s_stop_tx_done_cb != NULL) {
        s_stop_tx_done_cb(esp_timer_get_time());
    }
    return false;
}

static bool IRAM_ATTR on_state_change(twai_node_handle_t h,
                                      const twai_state_change_event_data_t *edata,
                                      void *ctx)
{
    (void)h;
    (void)ctx;
    if (edata != NULL && edata->new_sta == TWAI_ERROR_BUS_OFF) {
        s_bus_off = true;
    }
    return false;
}

void can_bus_init(gpio_num_t tx_gpio, gpio_num_t rx_gpio,
                  can_stop_tx_done_cb_t stop_tx_done_cb)
{
    s_stop_tx_done_cb = stop_tx_done_cb;
    s_rx_q = xQueueCreate(CAN_RX_QUEUE_LEN, sizeof(can_rx_msg_t));
    configASSERT(s_rx_q != NULL);

#ifdef CONFIG_ROBOT_CAN_DIRECT_OD
    gpio_num_t eff_rx = tx_gpio;
    const uint32_t eff_bitrate = 50000; /* 20 us/bit fits internal pull-up rise time with 0 external parts */
    gpio_set_direction(tx_gpio, GPIO_MODE_INPUT_OUTPUT_OD);
    gpio_set_pull_mode(tx_gpio, GPIO_PULLUP_ONLY);
#else
    gpio_num_t eff_rx = rx_gpio;
    const uint32_t eff_bitrate = 500000;
#endif

    twai_onchip_node_config_t cfg = {
        .io_cfg = {
            .tx                = tx_gpio,
            .rx                = eff_rx,
            .quanta_clk_out    = GPIO_NUM_NC,
            .bus_off_indicator = GPIO_NUM_NC,
        },
        .bit_timing = {
            .bitrate = eff_bitrate,
        },
        .tx_queue_depth = 16,
        .fail_retry_cnt = -1,
#ifdef CONFIG_ROBOT_CAN_SELF_TEST
        .flags = {
            .enable_self_test = 1,
        },
#endif
    };

    ESP_ERROR_CHECK(twai_new_node_onchip(&cfg, &s_node));

#ifdef CONFIG_ROBOT_CAN_DIRECT_OD
    gpio_ll_od_enable(&GPIO, tx_gpio);
    gpio_input_enable(tx_gpio);
    gpio_pullup_en(tx_gpio);
#endif

    twai_event_callbacks_t cbs = {
        .on_rx_done      = on_rx_done,
        .on_tx_done      = on_tx_done,
        .on_state_change = on_state_change,
    };
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(s_node, &cbs, NULL));
    ESP_ERROR_CHECK(twai_node_enable(s_node));

    ESP_LOGI(TAG, "TWAI enabled at %lu kbit/s (TX=%d, RX=%d, RX queue=%d%s%s)",
             (unsigned long)(eff_bitrate / 1000U), (int)tx_gpio, (int)eff_rx, CAN_RX_QUEUE_LEN,
#ifdef CONFIG_ROBOT_CAN_SELF_TEST
             ", SELF-TEST NO-ACK",
#else
             "",
#endif
#ifdef CONFIG_ROBOT_CAN_DIRECT_OD
             ", 2-WIRE OPEN-DRAIN"
#else
             ""
#endif
             );
}

QueueHandle_t can_bus_rx_queue(void)
{
    return s_rx_q;
}

bool IRAM_ATTR can_bus_send_stop_isr(uint8_t reason)
{
    s_stop_isr_buf[0]           = reason;
    s_stop_isr_frame.buffer_len = RC_DLC_STOP;
    s_stop_isr_frame.header.dlc = RC_DLC_STOP;
    if (twai_node_transmit(s_node, &s_stop_isr_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

bool can_bus_send_stop(uint8_t reason)
{
    rc_stop_t m = { .reason = reason };
    uint8_t dlc = rc_pack_stop(&m, s_stop_buf);
    s_stop_frame.buffer_len = dlc;
    s_stop_frame.header.dlc = dlc;
    if (twai_node_transmit(s_node, &s_stop_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

bool can_bus_send_drive_cmd(const rc_drive_cmd_t *cmd)
{
    uint8_t dlc = rc_pack_drive_cmd(cmd, s_drive_buf);
    s_drive_frame.buffer_len = dlc;
    s_drive_frame.header.dlc = dlc;
    if (twai_node_transmit(s_node, &s_drive_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

bool can_bus_send_scan_cmd(const rc_scan_cmd_t *cmd)
{
    uint8_t dlc = rc_pack_scan_cmd(cmd, s_scan_buf);
    s_scan_frame.buffer_len = dlc;
    s_scan_frame.header.dlc = dlc;
    if (twai_node_transmit(s_node, &s_scan_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

bool can_bus_send_power(const rc_power_t *pwr)
{
    uint8_t dlc = rc_pack_power(pwr, s_power_buf);
    s_power_frame.buffer_len = dlc;
    s_power_frame.header.dlc = dlc;
    if (twai_node_transmit(s_node, &s_power_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

void can_bus_check_recover(void)
{
    if (s_bus_off) {
        s_bus_off = false;
        ESP_LOGW(TAG, "TWAI bus-off detected; initiating recovery");
        (void)twai_node_recover(s_node);
    }
}

uint32_t can_bus_rx_drops(void) { return s_rx_drops; }
uint32_t can_bus_tx_drops(void) { return s_tx_drops; }
