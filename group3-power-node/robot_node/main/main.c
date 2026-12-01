/*
 * main.c - Group 3 Robot Node (ESP32, ESP-IDF v6.1) entry point and Core 1 RTOS tasks.
 *
 * Task architecture (SYS-1, SYS-3, CAO-P-3):
 *   Task         Core  Prio  Trigger                  Deadline
 *   -----------  ----  ----  -----------------------  -----------------------------
 *   stop_path     1     24   GPIO falling-edge ISR    Hard, minimized (PWR-10)
 *                            (or direct ISR tx in Design A)
 *   can_rx        1     21   TWAI RX queue (160)      Soft (absorbs 122-frame burst)
 *   control       1     20   xTaskDelayUntil 100 ms   Hard 100 ms (PWR-9, STOP rules)
 *   power         1     15   gptimer 100 Hz (10 ms)   Soft 10 ms (DSP-P, POWER 1 Hz)
 *   mqtt_pub      0      8   pub_q + 100 ms poll      Soft (publishes MQTT on Core 0)
 *   esp-mqtt      0    def   Broker socket            Soft (parses robot/remote/#)
 *   Wi-Fi         0     23   ESP-IDF Wi-Fi stack      System
 *
 * SYS-3 isolation: Core 1 tasks and peripheral ISRs (TWAI, GPIO stop button, gptimer)
 * are initialized FROM Core 1 so all real-time interrupts execute on Core 1, isolated
 * from Core 0 Wi-Fi/MQTT. Core 1 tasks NEVER call esp-mqtt APIs or wait on Core 0 locks.
 */
#include <stdio.h>
#include <string.h>

#include "can_bus.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "net_mqtt.h"
#include "node_logic.h"
#include "power_adc.h"
#include "robot_can.h"
#include "scan_asm.h"
#include "sdkconfig.h"
#include "stop_path.h"

static const char *TAG = "robot_node";

#define CONTROL_PERIOD_MS 100

/* Core 1 shared state between can_rx (prio 21) and control (prio 20) ONLY (never Core 0). */
static SemaphoreHandle_t s_core1_mtx;
static QueueHandle_t     s_ctrl_evt_q;

static node_logic_t      s_logic;
static scan_asm_t        s_scan_asm;
static char              s_scan_json_buf[SCAN_JSON_BUF_SIZE];
static uint32_t          s_ctrl_deadline_misses;

/*
 * Task: can_rx
 * Core: 1 | Priority: 21 | Trigger: TWAI RX queue (size 160) | Deadline: soft
 */
static void can_rx_task(void *arg)
{
    (void)arg;
    QueueHandle_t rx_q = can_bus_rx_queue();
    can_rx_msg_t msg;

    for (;;) {
        if (xQueueReceive(rx_q, &msg, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        bool scan_completed = false;
        int  json_len       = -1;

        xSemaphoreTake(s_core1_mtx, portMAX_DELAY);
        switch (msg.id) {
        case RC_ID_ODOM: {
            rc_odom_t o;
            if (rc_unpack_odom(msg.data, msg.dlc, &o)) {
                node_logic_on_odom(&s_logic, &o, msg.rx_us);
            }
            break;
        }

        case RC_ID_LIDAR_STATUS: {
            rc_lidar_status_t ls;
            if (rc_unpack_lidar_status(msg.data, msg.dlc, &ls)) {
                node_logic_on_lidar(&s_logic, &ls, msg.rx_us);
            }
            break;
        }

        case RC_ID_SCAN_DATA: {
            rc_scan_data_t sd;
            if (rc_unpack_scan_data(msg.data, msg.dlc, &sd)) {
                scan_completed = scan_asm_on_data(&s_scan_asm, &sd);
            }
            break;
        }

        case RC_ID_SCAN_END: {
            rc_scan_end_t se;
            if (rc_unpack_scan_end(msg.data, msg.dlc, &se)) {
                scan_completed = scan_asm_on_end(&s_scan_asm, &se);
            }
            break;
        }

        case RC_ID_ROOM: {
            rc_room_t rm;
            if (rc_unpack_room(msg.data, msg.dlc, &rm)) {
                scan_completed = scan_asm_on_room(&s_scan_asm, &rm);
            }
            break;
        }

        default:
            break;
        }

        if (scan_completed) {
            json_len = scan_asm_to_json(&s_scan_asm, s_scan_json_buf, sizeof(s_scan_json_buf));
            uint8_t done_seq = s_scan_asm.seq;
            scan_asm_reset(&s_scan_asm);
            xSemaphoreGive(s_core1_mtx);

            if (json_len > 0) {
                net_mqtt_post_scan_json(s_scan_json_buf, (size_t)json_len);
                ESP_LOGI(TAG, "Scan seq=%u complete (%d bytes JSON queued)",
                         (unsigned)done_seq, json_len);
            } else {
                ESP_LOGE(TAG, "Scan seq=%u JSON formatting overflow", (unsigned)done_seq);
            }
        } else {
            xSemaphoreGive(s_core1_mtx);
        }
    }
}

/*
 * Task: control
 * Core: 1 | Priority: 20 | Period: 100 ms (xTaskDelayUntil) | Deadline: hard 100 ms
 */
static void control_task(void *arg)
{
    (void)arg;
    TickType_t last_wake = xTaskGetTickCount();
    const TickType_t period = pdMS_TO_TICKS(CONTROL_PERIOD_MS);
    uint32_t tick_count = 0;

    for (;;) {
        if (xTaskDelayUntil(&last_wake, period) == pdFALSE) {
            s_ctrl_deadline_misses++;
        }
        tick_count++;

        int64_t now_us = esp_timer_get_time();
        node_tick_out_t out;
        rc_odom_t odom_snap;
        bool publish_odom = false;
        bool scan_timed_out = false;
        uint8_t timed_out_seq = 0;
        int missing_blocks = 0;
        bool missing_end = false;
        bool missing_room = false;

        xSemaphoreTake(s_core1_mtx, portMAX_DELAY);

        /* Drain all queued remote/broker events from Core 0 (non-blocking) */
        net_to_ctrl_evt_t ev;
        while (xQueueReceive(s_ctrl_evt_q, &ev, 0) == pdTRUE) {
            switch (ev.kind) {
            case NET_EVT_REMOTE_CMD:
                node_logic_on_remote_cmd(&s_logic, ev.u.cmd);
                break;
            case NET_EVT_REMOTE_DRIVE:
                node_logic_on_remote_drive(&s_logic, ev.u.drive.l_mm_s, ev.u.drive.r_mm_s, ev.ts_us);
                break;
            case NET_EVT_BROKER_STATE:
                node_logic_on_broker_state(&s_logic, ev.u.broker_up);
                break;
            default:
                break;
            }
        }

        /* Consume hardware stop button edge (CAN STOP(1) already sent by stop_path) */
        if (stop_path_consume_triggered()) {
            node_logic_on_button_stop(&s_logic);
        }

        /* Read latest filtered battery state from Core 1 power task */
        node_logic_on_power_state(&s_logic, power_adc_get_state());

        /* Run deterministic mode/timeout/STOP state machine */
        node_logic_tick(&s_logic, now_us, &out);

        /* If SCAN_CMD is being issued, start assembling with the held ODOM pose */
        if (out.send_scan_cmd) {
            scan_asm_start(&s_scan_asm, out.scan_cmd.seq,
                           &out.scan_held_pose, out.scan_lidar_drpm, now_us);
        }

        /* Check active scan timeout (PWR-11: drop incomplete scans without publishing) */
        if (scan_asm_timed_out(&s_scan_asm, now_us, SCAN_ASM_TIMEOUT_US)) {
            scan_timed_out = true;
            timed_out_seq  = s_scan_asm.seq;
            missing_blocks = scan_asm_missing_blocks(&s_scan_asm);
            missing_end    = !s_scan_asm.have_end;
            missing_room   = !s_scan_asm.have_room;
            scan_asm_reset(&s_scan_asm);
        }

        /* Snapshot ODOM every 200 ms (every 2nd 100 ms tick) while drive is online */
        if ((tick_count % 2U) == 0U && s_logic.drive_online) {
            odom_snap    = s_logic.odom;
            publish_odom = true;
        }

        node_mode_t cur_mode = s_logic.mode;
        xSemaphoreGive(s_core1_mtx);

        /* --- Execute CAN transmissions (Core 1, never waits on MQTT) --- */
        if (out.send_stop) {
            (void)can_bus_send_stop(out.stop_reason);
            ESP_LOGW(TAG, "Sent CAN STOP reason=%u", (unsigned)out.stop_reason);
        }
        if (out.send_drive_cmd) {
            (void)can_bus_send_drive_cmd(&out.drive_cmd);
        }
        if (out.send_scan_cmd) {
            (void)can_bus_send_scan_cmd(&out.scan_cmd);
            ESP_LOGI(TAG, "Sent CAN SCAN_CMD seq=%u (held pose x=%d y=%d h=%d cdeg)",
                     (unsigned)out.scan_cmd.seq, (int)out.scan_held_pose.x_mm,
                     (int)out.scan_held_pose.y_mm, (int)out.scan_held_pose.heading_cdeg);
        }

        /* --- Enqueue non-blocking MQTT updates for Core 0 mqtt_pub --- */
        if (out.mode_changed) {
            net_mqtt_post_mode(out.new_mode);
        }
        if (out.drive_status_changed) {
            net_mqtt_post_drive_status(out.drive_online);
            ESP_LOGI(TAG, "Drive status -> %s", out.drive_online ? "online" : "offline");
        }
        if (out.lidar_status_changed) {
            net_mqtt_post_lidar_status(out.lidar_online);
            ESP_LOGI(TAG, "Lidar status -> %s", out.lidar_online ? "online" : "offline");
        }
        if (publish_odom) {
            net_mqtt_post_odom(&odom_snap);
        }
        if (scan_timed_out) {
            ESP_LOGW(TAG, "Dropped incomplete scan seq=%u (missing_blocks=%d, end=%d, room=%d)",
                     (unsigned)timed_out_seq, missing_blocks,
                     missing_end ? 0 : 1, missing_room ? 0 : 1);
        }

        /* Optional status LED: solid ON in MANUAL, slow blink in STOPPED */
#if CONFIG_ROBOT_STATUS_LED_GPIO >= 0
        int led_level = (cur_mode == NODE_MODE_MANUAL) ? 1 : (int)((tick_count / 5U) & 1U);
        gpio_set_level((gpio_num_t)CONFIG_ROBOT_STATUS_LED_GPIO, led_level);
#else
        (void)cur_mode;
#endif

        can_bus_check_recover();
    }
}

static void status_led_init(void)
{
#if CONFIG_ROBOT_STATUS_LED_GPIO >= 0
    gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << (uint32_t)CONFIG_ROBOT_STATUS_LED_GPIO,
        .mode         = GPIO_MODE_OUTPUT,
        .pull_up_en   = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type    = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&cfg));
    gpio_set_level((gpio_num_t)CONFIG_ROBOT_STATUS_LED_GPIO, 0);
#endif
}

/*
 * One-shot bootstrap pinned to Core 1 so peripheral ISRs (TWAI, GPIO stop button, gptimer)
 * are allocated on Core 1's interrupt controller rather than Core 0 (beside Wi-Fi prio 23).
 */
static void core1_hw_init_task(void *arg)
{
    SemaphoreHandle_t done_sem = (SemaphoreHandle_t)arg;

    /* 1. Start CAN bus first on Core 1 so stop_path can transmit immediately */
    can_bus_init((gpio_num_t)CONFIG_ROBOT_CAN_TX_GPIO,
                 (gpio_num_t)CONFIG_ROBOT_CAN_RX_GPIO,
                 stop_path_on_tx_done);

    /* 2. Start hardware stop path + GPIO ISR on Core 1 (prio 24 or direct ISR) */
    stop_path_init((gpio_num_t)CONFIG_ROBOT_STOP_BTN_GPIO);

    /* 3. Start Core 1 ADC1 + 100 Hz gptimer + DSP-P power task */
    power_adc_init();

    xSemaphoreGive(done_sem);
    vTaskDelete(NULL);
}

void app_main(void)
{
#ifdef CONFIG_ROBOT_DSP_CSV_LOG
    /* Keep UART0 output clean (pure seq,x,y CSV lines) for compare_board.py */
    esp_log_level_set("*", ESP_LOG_NONE);
#endif
    ESP_LOGI(TAG, "Group 3 Robot Node booting (240 MHz, FreeRTOS %d Hz)", CONFIG_FREERTOS_HZ);

    s_core1_mtx  = xSemaphoreCreateMutex();
    s_ctrl_evt_q = xQueueCreate(32, sizeof(net_to_ctrl_evt_t));
    SemaphoreHandle_t core1_ready = xSemaphoreCreateBinary();
    configASSERT(s_core1_mtx != NULL && s_ctrl_evt_q != NULL && core1_ready != NULL);

    node_logic_init(&s_logic, (uint8_t)CONFIG_ROBOT_BROKER_LOST_STOP_REASON);
    scan_asm_reset(&s_scan_asm);
    status_led_init();

    /* Initialize TWAI, GPIO stop ISR, and gptimer ON CORE 1 (CAO-P-3, SYS-3) */
    BaseType_t ok = xTaskCreatePinnedToCore(core1_hw_init_task, "c1_init", 4096,
                                            core1_ready, 22, NULL, 1);
    configASSERT(ok == pdPASS);
    xSemaphoreTake(core1_ready, portMAX_DELAY);
    vSemaphoreDelete(core1_ready);

    /* Start Core 1 real-time CAN RX and 100 ms control tasks */
    ok = xTaskCreatePinnedToCore(can_rx_task, "can_rx", 4096, NULL, 21, NULL, 1);
    configASSERT(ok == pdPASS);
    ok = xTaskCreatePinnedToCore(control_task, "control", 4096, NULL, 20, NULL, 1);
    configASSERT(ok == pdPASS);

    /* Start Core 0 Wi-Fi + MQTT client and publisher task */
    net_mqtt_init(s_ctrl_evt_q);

    ESP_LOGI(TAG, "All robot_node tasks running (boot mode: %s)", node_mode_str(s_logic.mode));
}
