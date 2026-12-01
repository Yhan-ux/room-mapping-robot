/*
 * can_drive.c - ESP-IDF v6.x TWAI node implementation for Group 1 drive node.
 */
#include "can_drive.h"

#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"

static const char *TAG = "can_drive";

#define CAN_DRIVE_RX_QUEUE_LEN      32
#define CAN_RECOVER_RETRY_US        1000000LL   /* Retry bus-off recovery once per second */

static twai_node_handle_t s_node;
static QueueHandle_t      s_rx_q;
static volatile uint32_t  s_rx_drops;
static volatile uint32_t  s_tx_drops;
static volatile bool      s_bus_off;
static volatile bool      s_bus_off_entered;
static volatile bool      s_bus_recovered;
static int64_t            s_last_recover_us;

/* Static TX buffer for ODOM (TWAI keeps pointer until TX completes). */
static uint8_t      s_odom_buf[8];
static twai_frame_t s_odom_frame = {
    .header.id = RC_ID_ODOM,
    .buffer    = s_odom_buf,
};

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
        /* Only enqueue frames relevant to Group 1; ignore LIDAR 120-frame scan bursts. */
        if (f.header.id == RC_ID_STOP || f.header.id == RC_ID_DRIVE_CMD) {
            can_drive_rx_msg_t msg;
            msg.id    = f.header.id;
            msg.dlc   = (uint8_t)(f.header.dlc > 8U ? 8U : f.header.dlc);
            msg.rx_us = esp_timer_get_time();
            memcpy(msg.data, buf, msg.dlc);
            if (xQueueSendFromISR(s_rx_q, &msg, &woke) != pdTRUE) {
                s_rx_drops++;
            }
        }
    }
    return woke == pdTRUE;
}

static bool IRAM_ATTR on_state_change(twai_node_handle_t h,
                                      const twai_state_change_event_data_t *edata,
                                      void *ctx)
{
    (void)h;
    (void)ctx;
    if (edata != NULL) {
        if (edata->new_sta == TWAI_ERROR_BUS_OFF) {
            if (!s_bus_off) {
                s_bus_off_entered = true;
            }
            s_bus_off = true;
        } else if (edata->new_sta == TWAI_ERROR_ACTIVE && s_bus_off) {
            s_bus_off       = false;
            s_bus_recovered = true;
        }
    }
    return false;
}

void can_drive_init(gpio_num_t tx_gpio, gpio_num_t rx_gpio)
{
    s_rx_q = xQueueCreate(CAN_DRIVE_RX_QUEUE_LEN, sizeof(can_drive_rx_msg_t));
    configASSERT(s_rx_q != NULL);

    twai_onchip_node_config_t cfg = {
        .io_cfg = {
            .tx                = tx_gpio,
            .rx                = rx_gpio,
            .quanta_clk_out    = GPIO_NUM_NC,
            .bus_off_indicator = GPIO_NUM_NC,
        },
        .bit_timing = {
            .bitrate = 500000,
        },
        .tx_queue_depth = 8,
        .fail_retry_cnt = -1,
    };

    ESP_ERROR_CHECK(twai_new_node_onchip(&cfg, &s_node));

    twai_event_callbacks_t cbs = {
        .on_rx_done      = on_rx_done,
        .on_state_change = on_state_change,
    };
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(s_node, &cbs, NULL));
    ESP_ERROR_CHECK(twai_node_enable(s_node));

    ESP_LOGI(TAG, "TWAI enabled at 500 kbit/s (TX=%d, RX=%d)", (int)tx_gpio, (int)rx_gpio);
}

QueueHandle_t can_drive_rx_queue(void)
{
    return s_rx_q;
}

bool can_drive_send_odom(const rc_odom_t *odom)
{
    /* Skip TX while bus-off so standalone operation doesn't spam esp_twai error logs. */
    if (s_bus_off) {
        s_tx_drops++;
        return false;
    }

    uint8_t dlc = rc_pack_odom(odom, s_odom_buf);
    s_odom_frame.buffer_len = dlc;
    s_odom_frame.header.dlc = dlc;
    if (twai_node_transmit(s_node, &s_odom_frame, 0) != ESP_OK) {
        s_tx_drops++;
        return false;
    }
    return true;
}

void can_drive_check_recover(int64_t now_us)
{
    if (s_bus_recovered) {
        s_bus_recovered = false;
        ESP_LOGI(TAG, "TWAI bus active (CAN link recovered)");
    }

    if (s_bus_off_entered) {
        s_bus_off_entered = false;
        ESP_LOGW(TAG, "TWAI bus-off (standalone / no CAN ACK); retrying quietly every 1 s");
    }

    if (s_bus_off && ((now_us - s_last_recover_us) >= CAN_RECOVER_RETRY_US)) {
        s_last_recover_us = now_us;
        (void)twai_node_recover(s_node);
    }
}

bool     can_drive_is_bus_off(void) { return s_bus_off; }
uint32_t can_drive_rx_drops(void)   { return s_rx_drops; }
uint32_t can_drive_tx_drops(void)   { return s_tx_drops; }
