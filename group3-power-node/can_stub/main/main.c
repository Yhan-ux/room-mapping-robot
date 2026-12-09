/*
 * can_stub/main/main.c - Group 3 Standalone CAN Stub (ESP-IDF v6.0 TWAI, 500 kbit/s)
 *
 * Emulates Group 1 (Drive: ODOM 0x180 every 50 ms) and Group 2 (Lidar: LIDAR_STATUS
 * 0x280 every 100 ms + full 120-frame room scan on SCAN_CMD 0x200) on a spare ESP32
 * + SN65HVD230 transceiver (TX=GPIO21 -> CTX/D, RX=GPIO22 <- CRX/R).
 *
 * Serial commands (115200 baud, newline-terminated):
 *   odom off / odom on    Stop/start ODOM frames (tests PWR-11 drive offline + STOP 5)
 *   lidar off / lidar on  Stop/start LIDAR_STATUS (tests PWR-11 lidar offline)
 *   drop                  Withhold block 50 on next scan (tests PWR-11 dropped scan)
 *   wall <mm> / wall off  Force front_mm (e.g. "wall 200" tests STOP 4 while driving)
 *   reset                 Reset pose to (2000, 1500, 0 deg) and re-enable streams
 *   help                  Print command list
 */
#include <ctype.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "hal/gpio_ll.h"
#include "robot_can.h"
#include "soc/gpio_struct.h"

#define CAN_TX_GPIO     GPIO_NUM_21
#define CAN_RX_GPIO     GPIO_NUM_22
/* Set to 1 for 2-wire transceiverless bench testing (D21<->D21, GND<->GND); 0 for real SN65HVD230 */
#define CAN_DIRECT_OD   0
#define ROOM_LEN_MM     4000.0f
#define ROOM_WID_MM     3000.0f
#define WHEELBASE_MM    180.0f
#define DEG2RAD         0.017453292519943295f

typedef struct {
    uint32_t id;
    uint8_t  dlc;
    uint8_t  data[8];
    int64_t  rx_us;
} rx_msg_t;

static twai_node_handle_t s_node;
static QueueHandle_t      s_rx_q;
static volatile bool      s_bus_off;

/* Simulated robot state in a 4000 x 3000 mm room */
static float    s_x_mm        = 2000.0f;
static float    s_y_mm        = 1500.0f;
static float    s_h_deg       = 0.0f;
static float    s_last_scan_h = 0.0f;
static uint8_t  s_odom_state  = RC_ODOM_HOLDING;
static uint8_t  s_last_cmd_seq = 0;
static uint8_t  s_last_scan_seq = 0;
static bool     s_stopped_latch = false;

static int16_t  s_cmd_l_mms   = 0;
static int16_t  s_cmd_r_mms   = 0;
static uint8_t  s_cmd_mode    = RC_MODE_HOLD;
static int64_t  s_last_drive_us = 0;

/* Interactive fault-injection toggles */
static volatile bool    s_odom_en       = true;
static volatile bool    s_lidar_en      = true;
static volatile int     s_withhold_blk  = -1;
static volatile int     s_wall_override = -1;
static volatile bool    s_scan_pending  = false;
static volatile uint8_t s_scan_req_seq  = 0;

/* Dedicated static TX buffers so TWAI pointers remain valid until TX completes */
static uint8_t      s_odom_buf[8];
static twai_frame_t s_odom_frame = { .header.id = RC_ID_ODOM, .buffer = s_odom_buf };

static uint8_t      s_lidar_buf[8];
static twai_frame_t s_lidar_frame = { .header.id = RC_ID_LIDAR_STATUS, .buffer = s_lidar_buf };

static uint8_t      s_scan_bufs[RC_SCAN_BLOCKS][8];
static twai_frame_t s_scan_frames[RC_SCAN_BLOCKS];

static uint8_t      s_scan_end_buf[8];
static twai_frame_t s_scan_end_frame = { .header.id = RC_ID_SCAN_END, .buffer = s_scan_end_buf };

static uint8_t      s_room_buf[8];
static twai_frame_t s_room_frame = { .header.id = RC_ID_ROOM, .buffer = s_room_buf };

static float wrap_deg(float deg)
{
    while (deg >= 180.0f) deg -= 360.0f;
    while (deg < -180.0f) deg += 360.0f;
    return deg;
}

static uint16_t raycast_room_mm(float x, float y, float ang_deg)
{
    float rad = ang_deg * DEG2RAD;
    float cx  = cosf(rad);
    float sy  = sinf(rad);
    float t_min = 1e9f;

    if (cx > 1e-5f) {
        float t = (ROOM_LEN_MM - x) / cx;
        if (t > 0.0f && t < t_min) t_min = t;
    } else if (cx < -1e-5f) {
        float t = (0.0f - x) / cx;
        if (t > 0.0f && t < t_min) t_min = t;
    }

    if (sy > 1e-5f) {
        float t = (ROOM_WID_MM - y) / sy;
        if (t > 0.0f && t < t_min) t_min = t;
    } else if (sy < -1e-5f) {
        float t = (0.0f - y) / sy;
        if (t > 0.0f && t < t_min) t_min = t;
    }

    if (t_min < 120.0f || t_min > 8000.0f) {
        return 0;
    }
    return (uint16_t)(t_min + 0.5f);
}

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
        rx_msg_t m = {
            .id    = f.header.id,
            .dlc   = (uint8_t)(f.header.dlc > 8U ? 8U : f.header.dlc),
            .rx_us = esp_timer_get_time(),
        };
        memcpy(m.data, buf, m.dlc);
        (void)xQueueSendFromISR(s_rx_q, &m, &woke);
    }
    return woke == pdTRUE;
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

static void send_full_scan(uint8_t seq)
{
    float x = s_x_mm;
    float y = s_y_mm;
    float h = s_h_deg;
    int withhold = s_withhold_blk;
    s_withhold_blk = -1;

    printf("[%7lld ms] [TX] SCAN seq=%u at (%.0f, %.0f, %.1f deg)%s\n",
           (long long)(esp_timer_get_time() / 1000LL),
           (unsigned)seq, (double)x, (double)y, (double)h,
           withhold >= 0 ? " [WITHHOLDING 1 BLOCK]" : "");

    for (int blk = 0; blk < RC_SCAN_BLOCKS; blk++) {
        if (blk == withhold) {
            continue;
        }
        rc_scan_data_t sd = { .seq = seq, .block = (uint8_t)blk };
        for (int k = 0; k < 3; k++) {
            float deg = h + (float)(blk * 3 + k);
            sd.d_mm[k] = raycast_room_mm(x, y, deg);
        }
        uint8_t dlc = rc_pack_scan_data(&sd, s_scan_bufs[blk]);
        s_scan_frames[blk].header.id  = RC_ID_SCAN_DATA;
        s_scan_frames[blk].header.dlc = dlc;
        s_scan_frames[blk].buffer     = s_scan_bufs[blk];
        s_scan_frames[blk].buffer_len = dlc;
        (void)twai_node_transmit(s_node, &s_scan_frames[blk], 20);
        vTaskDelay(pdMS_TO_TICKS(2));
    }

    int16_t turn_deg = (int16_t)lroundf(wrap_deg(h - s_last_scan_h));
    s_last_scan_h = h;

    rc_scan_end_t se = {
        .seq      = seq,
        .turn_deg = turn_deg,
        .corr_e4  = 9850,
        .hc_cdeg  = rc_deg_to_cdeg(h),
    };
    uint8_t dlc_end = rc_pack_scan_end(&se, s_scan_end_buf);
    s_scan_end_frame.header.dlc = dlc_end;
    s_scan_end_frame.buffer_len = dlc_end;
    (void)twai_node_transmit(s_node, &s_scan_end_frame, 20);
    vTaskDelay(pdMS_TO_TICKS(3));

    rc_room_t rm = {
        .seq       = seq,
        .length_mm = (uint16_t)ROOM_LEN_MM,
        .width_mm  = (uint16_t)ROOM_WID_MM,
    };
    uint8_t dlc_rm = rc_pack_room(&rm, s_room_buf);
    s_room_frame.header.dlc = dlc_rm;
    s_room_frame.buffer_len = dlc_rm;
    (void)twai_node_transmit(s_node, &s_room_frame, 20);

    s_last_scan_seq = seq;
}

static void rx_task(void *arg)
{
    (void)arg;
    rx_msg_t m;
    uint8_t  prev_mode = 255;
    int16_t  prev_a = 0, prev_b = 0;
    int64_t  last_drive_print_us = 0;

    for (;;) {
        if (xQueueReceive(s_rx_q, &m, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        long long ms = (long long)(m.rx_us / 1000LL);

        switch (m.id) {
        case RC_ID_STOP: {
            rc_stop_t st;
            if (rc_unpack_stop(m.data, m.dlc, &st)) {
                s_stopped_latch = true;
                s_cmd_mode      = RC_MODE_HOLD;
                s_cmd_l_mms     = 0;
                s_cmd_r_mms     = 0;
                s_odom_state    = RC_ODOM_STOPPED;
                printf("[%7lld ms] [RX] *** STOP reason=%u ***\n", ms, (unsigned)st.reason);
            }
            break;
        }
        case RC_ID_DRIVE_CMD: {
            rc_drive_cmd_t dc;
            if (rc_unpack_drive_cmd(m.data, m.dlc, &dc)) {
                s_last_drive_us = m.rx_us;
                s_last_cmd_seq  = dc.seq;
                if (dc.mode == RC_MODE_HOLD) {
                    s_stopped_latch = false;
                    s_cmd_mode      = RC_MODE_HOLD;
                    s_cmd_l_mms     = 0;
                    s_cmd_r_mms     = 0;
                    s_odom_state    = RC_ODOM_HOLDING;
                } else if (!s_stopped_latch && dc.mode == RC_MODE_SPEEDS) {
                    s_cmd_mode   = RC_MODE_SPEEDS;
                    s_cmd_l_mms  = dc.a;
                    s_cmd_r_mms  = dc.b;
                    s_odom_state = (dc.a != 0 || dc.b != 0) ? RC_ODOM_MOVING : RC_ODOM_HOLDING;
                }
                bool changed = (dc.mode != prev_mode) || (dc.a != prev_a) || (dc.b != prev_b);
                if (changed || (dc.mode != 0 && (m.rx_us - last_drive_print_us) >= 500000LL)) {
                    printf("[%7lld ms] [RX] DRIVE_CMD mode=%u seq=%u l=%d r=%d mm/s\n",
                           ms, (unsigned)dc.mode, (unsigned)dc.seq, (int)dc.a, (int)dc.b);
                    prev_mode = dc.mode;
                    prev_a    = dc.a;
                    prev_b    = dc.b;
                    last_drive_print_us = m.rx_us;
                }
            }
            break;
        }
        case RC_ID_SCAN_CMD: {
            rc_scan_cmd_t sc;
            if (rc_unpack_scan_cmd(m.data, m.dlc, &sc)) {
                printf("[%7lld ms] [RX] SCAN_CMD seq=%u\n", ms, (unsigned)sc.seq);
                s_scan_req_seq = sc.seq;
                s_scan_pending = true;
            }
            break;
        }
        case RC_ID_POWER: {
            rc_power_t pw;
            if (rc_unpack_power(m.data, m.dlc, &pw)) {
                printf("[%7lld ms] [RX] POWER pack=%u mV rail5=%u mV state=%u\n",
                       ms, (unsigned)pw.pack_mv, (unsigned)pw.rail5_mv, (unsigned)pw.state);
            }
            break;
        }
        default:
            break;
        }
    }
}

static void sim_tx_task(void *arg)
{
    (void)arg;
    TickType_t last = xTaskGetTickCount();
    uint32_t tick = 0;

    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(50)); /* 20 Hz base -> ODOM 50 ms, LIDAR 100 ms */
        tick++;

        if (s_bus_off) {
            s_bus_off = false;
            (void)twai_node_recover(s_node);
        }

        /* Integrate simulated pose at 50 ms step when moving */
        int64_t now_us = esp_timer_get_time();
        if (s_cmd_mode == RC_MODE_SPEEDS && !s_stopped_latch &&
            (now_us - s_last_drive_us) < 400000LL) {
            float dt = 0.05f;
            float v  = 0.5f * ((float)s_cmd_l_mms + (float)s_cmd_r_mms);
            float w_rad = ((float)s_cmd_r_mms - (float)s_cmd_l_mms) / WHEELBASE_MM;
            float h_rad = s_h_deg * DEG2RAD;
            float nx = s_x_mm + v * cosf(h_rad) * dt;
            float ny = s_y_mm + v * sinf(h_rad) * dt;
            if (nx > 250.0f && nx < ROOM_LEN_MM - 250.0f) s_x_mm = nx;
            if (ny > 250.0f && ny < ROOM_WID_MM - 250.0f) s_y_mm = ny;
            s_h_deg = wrap_deg(s_h_deg + (w_rad / DEG2RAD) * dt);
        } else if (!s_stopped_latch) {
            s_odom_state = RC_ODOM_HOLDING;
        }

        if (s_odom_en) {
            rc_odom_t o = {
                .x_mm         = (int16_t)lroundf(s_x_mm),
                .y_mm         = (int16_t)lroundf(s_y_mm),
                .heading_cdeg = rc_deg_to_cdeg(s_h_deg),
                .state        = s_odom_state,
                .cmd_seq      = s_last_cmd_seq,
            };
            uint8_t dlc = rc_pack_odom(&o, s_odom_buf);
            s_odom_frame.header.dlc = dlc;
            s_odom_frame.buffer_len = dlc;
            (void)twai_node_transmit(s_node, &s_odom_frame, 0);
        }

        if (s_lidar_en && (tick % 2U) == 0U) {
            uint16_t front = (s_wall_override >= 0)
                                 ? (uint16_t)s_wall_override
                                 : raycast_room_mm(s_x_mm, s_y_mm, s_h_deg);
            rc_lidar_status_t ls = {
                .speed_drpm    = 3000, /* 300.0 RPM */
                .front_mm      = front,
                .state         = RC_LIDAR_READY,
                .last_scan_seq = s_last_scan_seq,
            };
            uint8_t dlc = rc_pack_lidar_status(&ls, s_lidar_buf);
            s_lidar_frame.header.dlc = dlc;
            s_lidar_frame.buffer_len = dlc;
            (void)twai_node_transmit(s_node, &s_lidar_frame, 0);
        }

        if (s_scan_pending) {
            s_scan_pending = false;
            send_full_scan(s_scan_req_seq);
        }
    }
}

static void handle_cmd(char *line)
{
    while (*line && isspace((unsigned char)*line)) line++;
    size_t len = strlen(line);
    while (len > 0 && isspace((unsigned char)line[len - 1])) line[--len] = '\0';
    if (len == 0) return;

    if (strcmp(line, "odom off") == 0) {
        s_odom_en = false;
        printf("[CMD] ODOM stopped (robot_node should mark drive offline < 1s & STOP 5)\n");
    } else if (strcmp(line, "odom on") == 0) {
        s_odom_en = true;
        printf("[CMD] ODOM resumed\n");
    } else if (strcmp(line, "lidar off") == 0) {
        s_lidar_en = false;
        printf("[CMD] LIDAR_STATUS stopped (robot_node should mark lidar offline < 1s)\n");
    } else if (strcmp(line, "lidar on") == 0) {
        s_lidar_en = true;
        printf("[CMD] LIDAR_STATUS resumed\n");
    } else if (strcmp(line, "drop") == 0) {
        s_withhold_blk = 50;
        printf("[CMD] Next scan will withhold block 50 (PWR-11 incomplete scan test)\n");
    } else if (strncmp(line, "wall ", 5) == 0) {
        if (strcmp(line + 5, "off") == 0) {
            s_wall_override = -1;
            printf("[CMD] Wall override cleared\n");
        } else {
            s_wall_override = atoi(line + 5);
            printf("[CMD] Forced front_mm = %d mm\n", (int)s_wall_override);
        }
    } else if (strcmp(line, "reset") == 0) {
        s_x_mm = 2000.0f; s_y_mm = 1500.0f; s_h_deg = 0.0f; s_last_scan_h = 0.0f;
        s_odom_en = true; s_lidar_en = true; s_wall_override = -1; s_withhold_blk = -1;
        printf("[CMD] Reset pose=(2000,1500,0), odom=ON, lidar=ON\n");
    } else {
        printf("Commands: odom off|on, lidar off|on, drop, wall <mm>|off, reset\n");
    }
}

static void console_task(void *arg)
{
    (void)arg;
    uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0);
    char buf[64];
    int pos = 0;
    uint8_t ch;
    for (;;) {
        if (uart_read_bytes(UART_NUM_0, &ch, 1, pdMS_TO_TICKS(100)) == 1) {
            if (ch == '\r' || ch == '\n') {
                buf[pos] = '\0';
                handle_cmd(buf);
                pos = 0;
            } else if (pos < (int)sizeof(buf) - 1) {
                buf[pos++] = (char)ch;
            }
        }
    }
}

void app_main(void)
{
    s_rx_q = xQueueCreate(64, sizeof(rx_msg_t));
    configASSERT(s_rx_q != NULL);

#if CAN_DIRECT_OD
    gpio_num_t eff_rx = CAN_TX_GPIO;
    const uint32_t eff_bitrate = 50000; /* 20 us/bit fits internal pull-up rise time with 0 external parts */
    gpio_set_direction(CAN_TX_GPIO, GPIO_MODE_INPUT_OUTPUT_OD);
    gpio_set_pull_mode(CAN_TX_GPIO, GPIO_PULLUP_ONLY);
#else
    gpio_num_t eff_rx = CAN_RX_GPIO;
    const uint32_t eff_bitrate = 500000;
#endif

    twai_onchip_node_config_t cfg = {
        .io_cfg = {
            .tx                = CAN_TX_GPIO,
            .rx                = eff_rx,
            .quanta_clk_out    = GPIO_NUM_NC,
            .bus_off_indicator = GPIO_NUM_NC,
        },
        .bit_timing = { .bitrate = eff_bitrate },
        .tx_queue_depth = 32,
        .fail_retry_cnt = -1,
    };
    ESP_ERROR_CHECK(twai_new_node_onchip(&cfg, &s_node));

#if CAN_DIRECT_OD
    gpio_ll_od_enable(&GPIO, CAN_TX_GPIO);
    gpio_input_enable(CAN_TX_GPIO);
    gpio_pullup_en(CAN_TX_GPIO);
#endif

    twai_event_callbacks_t cbs = {
        .on_rx_done      = on_rx_done,
        .on_state_change = on_state_change,
    };
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(s_node, &cbs, NULL));
    ESP_ERROR_CHECK(twai_node_enable(s_node));

    printf("\n=== Group 3 Standalone CAN Stub Ready (%lu kbit/s, TX=GPIO%d, RX=GPIO%d%s) ===\n",
           (unsigned long)(eff_bitrate / 1000U), (int)CAN_TX_GPIO, (int)eff_rx,
           CAN_DIRECT_OD ? ", 2-WIRE OPEN-DRAIN" : "");
    printf("Emulating Group 1 Drive (ODOM 50ms) + Group 2 Lidar (4000x3000 room)\n");
    printf("Type: odom off|on | lidar off|on | drop | wall <mm>|off | reset\n\n");

    xTaskCreatePinnedToCore(rx_task, "stub_rx", 4096, NULL, 12, NULL, 1);
    xTaskCreatePinnedToCore(sim_tx_task, "stub_tx", 4096, NULL, 10, NULL, 1);
    xTaskCreatePinnedToCore(console_task, "stub_cli", 3072, NULL, 5, NULL, 0);
}
