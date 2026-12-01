/*
 * main.c - Group 1 Drive Node (ESP32-DevKitC V4, ESP-IDF v6.x) entry point.
 *
 * Task architecture (SYS-1, DRV-1..6):
 *   Task         Core  Prio  Trigger / Period         Deadline
 *   -----------  ----  ----  -----------------------  -----------------------------
 *   can_rx        1     22   TWAI RX queue (STOP/CMD) Hard (immediate STOP cutoff)
 *   drive_ctrl    1     20   xTaskDelayUntil 10 ms    Hard 10 ms (PID + ODOM @ 50 ms)
 *   diag_log      0      4   vTaskDelay 1000 ms       Soft (1 Hz status, offloads UART from Core 1)
 *   cli_bench     0      3   USB UART poll 20 ms      Soft (standalone bench commands, CAN overrides)
 *
 * Pinout: group1_drive.pdf with GPIO 26 / 27 swapped (AIN1=27, AIN2=26), STBY=4,
 *         Left Enc=18/19, Right Enc=16/17, TWAI TX=21, RX=22. All configurable in menuconfig.
 */
#include <stdio.h>

#include "can_drive.h"
#include "cli_bench.h"
#include "drive_logic.h"
#include "encoder_pcnt.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "motor_driver.h"
#include "robot_can.h"
#include "sdkconfig.h"

static const char *TAG = "drive_node";

#define CTRL_PERIOD_MS       10
#define CTRL_DT_S            0.01f
#define ODOM_DIVIDER         5      /* 5 x 10 ms = 50 ms (20 Hz ODOM per contract) */
#define DIAG_PERIOD_MS       1000   /* 1 Hz diagnostic status on Core 0 */

static SemaphoreHandle_t s_drive_mtx;
static drive_logic_t     s_drive;
static drive_actuation_t s_last_act;
static volatile uint32_t s_ctrl_deadline_misses;

static const char *odom_state_str(uint8_t state)
{
    switch (state) {
    case RC_ODOM_HOLDING:   return "HOLD";
    case RC_ODOM_MOVING:    return "MOVE";
    case RC_ODOM_MOVE_DONE: return "DONE";
    case RC_ODOM_STOPPED:   return "STOP";
    default:                return "?";
    }
}

static void print_drive_status(void)
{
    rc_odom_t odom;
    drive_actuation_t act;
    float vel_l, vel_r;
    int64_t cnt_l, cnt_r;

    xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
    drive_logic_get_odom(&s_drive, &odom);
    act   = s_last_act;
    vel_l = s_drive.vel_l_mm_s;
    vel_r = s_drive.vel_r_mm_s;
    cnt_l = s_drive.total_counts_l;
    cnt_r = s_drive.total_counts_r;
    xSemaphoreGive(s_drive_mtx);

    ESP_LOGI(TAG,
             "state=%s can=%s seq=%u pose=(%d,%d mm, %.2f deg) vel=(%.0f,%.0f mm/s) duty=(%.2f,%.2f) cnt=(%lld,%lld) drop=(%lu/%lu) miss=%lu",
             odom_state_str(odom.state),
             can_drive_is_bus_off() ? "OFF" : "OK",
             (unsigned)odom.cmd_seq,
             (int)odom.x_mm,
             (int)odom.y_mm,
             (double)rc_cdeg_to_deg(odom.heading_cdeg),
             (double)vel_l,
             (double)vel_r,
             (double)act.duty_l,
             (double)act.duty_r,
             (long long)cnt_l,
             (long long)cnt_r,
             (unsigned long)can_drive_rx_drops(),
             (unsigned long)can_drive_tx_drops(),
             (unsigned long)s_ctrl_deadline_misses);
}

#ifdef CONFIG_DRIVE_ENABLE_USB_CLI
static void cli_apply_cmd(const rc_drive_cmd_t *cmd, int64_t now_us)
{
    xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
    drive_logic_on_cmd(&s_drive, cmd, now_us);
    xSemaphoreGive(s_drive_mtx);
}

static void cli_apply_stop(uint8_t reason)
{
    xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
    motor_driver_emergency_stop();
    drive_logic_on_stop(&s_drive, reason);
    xSemaphoreGive(s_drive_mtx);
}

static void cli_reset_odom(void)
{
    xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
    drive_logic_reset_odom(&s_drive);
    xSemaphoreGive(s_drive_mtx);
}

static bool cli_is_motion_done(void)
{
    xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
    bool done = (s_drive.state == RC_ODOM_MOVE_DONE || s_drive.state == RC_ODOM_STOPPED);
    xSemaphoreGive(s_drive_mtx);
    return done;
}
#endif

/*
 * Task: can_rx
 * Core: 1 | Priority: 22 | Receives RC_ID_STOP (0x010) and RC_ID_DRIVE_CMD (0x100)
 */
static void can_rx_task(void *arg)
{
    (void)arg;
    QueueHandle_t rx_q = can_drive_rx_queue();
    can_drive_rx_msg_t msg;

    for (;;) {
        if (xQueueReceive(rx_q, &msg, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        if (msg.id == RC_ID_STOP) {
            rc_stop_t s;
            if (rc_unpack_stop(msg.data, msg.dlc, &s)) {
                cli_bench_notify_can_rx();
                xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
                /* Immediate hardware motor cutoff + latch STOPPED state */
                motor_driver_emergency_stop();
                drive_logic_on_stop(&s_drive, s.reason);
                xSemaphoreGive(s_drive_mtx);
                ESP_LOGW(TAG, "RX STOP (reason=%u) -> motors disabled, latched STOPPED",
                         (unsigned)s.reason);
            }
        } else if (msg.id == RC_ID_DRIVE_CMD) {
            rc_drive_cmd_t cmd;
            if (rc_unpack_drive_cmd(msg.data, msg.dlc, &cmd)) {
                cli_bench_notify_can_rx();
                xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
                drive_logic_on_cmd(&s_drive, &cmd, msg.rx_us);
                xSemaphoreGive(s_drive_mtx);
            }
        }
    }
}

/*
 * Task: drive_ctrl
 * Core: 1 | Priority: 20 | 100 Hz (10 ms) PID + odometry; 20 Hz (50 ms) CAN ODOM TX
 * Never blocks on UART logging so the 10 ms deadline holds with zero misses.
 */
static void drive_ctrl_task(void *arg)
{
    (void)arg;
    TickType_t last_wake    = xTaskGetTickCount();
    const TickType_t period = pdMS_TO_TICKS(CTRL_PERIOD_MS);
    uint32_t tick           = 0;

    for (;;) {
        if (xTaskDelayUntil(&last_wake, period) == pdFALSE) {
            s_ctrl_deadline_misses++;
        }
        tick++;

        int32_t dl = 0;
        int32_t dr = 0;
        encoder_pcnt_read_deltas(&dl, &dr);

        int64_t now_us = esp_timer_get_time();
        drive_actuation_t act;
        rc_odom_t odom;
        bool send_odom = ((tick % ODOM_DIVIDER) == 0U);

        xSemaphoreTake(s_drive_mtx, portMAX_DELAY);
        drive_logic_step(&s_drive, dl, dr, CTRL_DT_S, now_us, &act);
        motor_driver_set(act.duty_l, act.duty_r, act.stby_enable, act.brake);
        s_last_act = act;
        if (send_odom) {
            drive_logic_get_odom(&s_drive, &odom);
        }
        xSemaphoreGive(s_drive_mtx);

        if (send_odom) {
            (void)can_drive_send_odom(&odom);
        }
    }
}

/*
 * Task: diag_log
 * Core: 0 | Priority: 4 | 1 Hz status log + throttled CAN bus-off recovery
 */
static void diag_log_task(void *arg)
{
    (void)arg;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(DIAG_PERIOD_MS));
        can_drive_check_recover(esp_timer_get_time());
        print_drive_status();
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "Group 1 Drive Node starting (ESP-IDF v6.x, CAN 500 kbit/s)");

    s_drive_mtx = xSemaphoreCreateMutex();
    configASSERT(s_drive_mtx != NULL);

    /* 1. Initialize TB6612FNG first (STBY stays LOW until active DRIVE_CMD arrives) */
    motor_driver_cfg_t mcfg = {
        .pwma_gpio    = (gpio_num_t)CONFIG_DRIVE_PWMA_GPIO,
        .ain1_gpio    = (gpio_num_t)CONFIG_DRIVE_AIN1_GPIO,
        .ain2_gpio    = (gpio_num_t)CONFIG_DRIVE_AIN2_GPIO,
        .pwmb_gpio    = (gpio_num_t)CONFIG_DRIVE_PWMB_GPIO,
        .bin1_gpio    = (gpio_num_t)CONFIG_DRIVE_BIN1_GPIO,
        .bin2_gpio    = (gpio_num_t)CONFIG_DRIVE_BIN2_GPIO,
        .stby_gpio    = (gpio_num_t)CONFIG_DRIVE_STBY_GPIO,
        .pwm_freq_hz  = (uint32_t)CONFIG_DRIVE_PWM_FREQ_HZ,
#ifdef CONFIG_DRIVE_INVERT_LEFT_MOTOR
        .invert_left  = true,
#else
        .invert_left  = false,
#endif
#ifdef CONFIG_DRIVE_INVERT_RIGHT_MOTOR
        .invert_right = true,
#else
        .invert_right = false,
#endif
    };
    motor_driver_init(&mcfg);

    /* 2. Initialize PCNT 4x quadrature encoders */
    encoder_pcnt_cfg_t ecfg = {
        .left_a_gpio  = (gpio_num_t)CONFIG_DRIVE_ENC_L_A_GPIO,
        .left_b_gpio  = (gpio_num_t)CONFIG_DRIVE_ENC_L_B_GPIO,
        .right_a_gpio = (gpio_num_t)CONFIG_DRIVE_ENC_R_A_GPIO,
        .right_b_gpio = (gpio_num_t)CONFIG_DRIVE_ENC_R_B_GPIO,
#ifdef CONFIG_DRIVE_INVERT_LEFT_ENC
        .invert_left  = true,
#else
        .invert_left  = false,
#endif
#ifdef CONFIG_DRIVE_INVERT_RIGHT_ENC
        .invert_right = true,
#else
        .invert_right = false,
#endif
    };
    encoder_pcnt_init(&ecfg);

    /* 3. Initialize pure-C drive control & odometry state machine */
    drive_cfg_t dcfg;
    drive_cfg_defaults(&dcfg);
    dcfg.wheel_diameter_mm    = (float)CONFIG_DRIVE_WHEEL_DIAMETER_MM_X10 * 0.1f;
    dcfg.track_width_mm       = (float)CONFIG_DRIVE_TRACK_WIDTH_MM_X10 * 0.1f;
    dcfg.counts_per_wheel_rev = (float)CONFIG_DRIVE_ENC_COUNTS_PER_WHEEL_REV;
    dcfg.max_wheel_speed_mm_s = (float)CONFIG_DRIVE_MAX_WHEEL_SPEED_MM_S;
    dcfg.max_accel_mm_s2      = (float)CONFIG_DRIVE_MAX_ACCEL_MM_S2;
    dcfg.kp                   = (float)CONFIG_DRIVE_PID_KP_X1000 * 0.001f;
    dcfg.ki                   = (float)CONFIG_DRIVE_PID_KI_X1000 * 0.001f;
    dcfg.kd                   = (float)CONFIG_DRIVE_PID_KD_X1000 * 0.001f;
    dcfg.kff                  = (float)CONFIG_DRIVE_PID_KFF_X10000 * 0.0001f;
    dcfg.cmd_timeout_us       = (int64_t)CONFIG_DRIVE_CMD_TIMEOUT_MS * 1000LL;
    drive_logic_init(&s_drive, &dcfg);

    /* 4. Initialize TWAI (500 kbit/s CAN) */
    can_drive_init((gpio_num_t)CONFIG_DRIVE_CAN_TX_GPIO,
                   (gpio_num_t)CONFIG_DRIVE_CAN_RX_GPIO);

    /* 5. Launch real-time tasks on Core 1 and diagnostics/CLI on Core 0 */
    BaseType_t ok;
    ok = xTaskCreatePinnedToCore(can_rx_task, "can_rx", 4096, NULL, 22, NULL, 1);
    configASSERT(ok == pdPASS);

    ok = xTaskCreatePinnedToCore(drive_ctrl_task, "drive_ctrl", 4096, NULL, 20, NULL, 1);
    configASSERT(ok == pdPASS);

    ok = xTaskCreatePinnedToCore(diag_log_task, "diag_log", 3072, NULL, 4, NULL, 0);
    configASSERT(ok == pdPASS);

#ifdef CONFIG_DRIVE_ENABLE_USB_CLI
    cli_bench_hooks_t hooks = {
        .apply_cmd      = cli_apply_cmd,
        .apply_stop     = cli_apply_stop,
        .reset_odom     = cli_reset_odom,
        .print_status   = print_drive_status,
        .is_motion_done = cli_is_motion_done,
    };
    cli_bench_start(&hooks);
#endif

    ESP_LOGI(TAG, "Drive node ready: ODOM @ 20 Hz, PID @ 100 Hz, PWM @ %d Hz",
             CONFIG_DRIVE_PWM_FREQ_HZ);
}
