/*
 * stop_path.c - Hardware stop button path + CAO-P latency instrumentation.
 */
#include "stop_path.h"

#include <stdio.h>

#include "can_bus.h"
#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "robot_can.h"
#include "sdkconfig.h"

static const char *TAG = "stop_path";

#define STOP_DEBOUNCE_US  20000LL   /* 20 ms software debounce; first falling edge acts */
#define CAO_BUF_SIZE      64

#ifdef CONFIG_ROBOT_STOP_PATH_IRAM
#define STOP_CODE_ATTR IRAM_ATTR
#else
#define STOP_CODE_ATTR
#endif

typedef struct {
    bool    is_first_after_reset;
    int64_t total_us;
    int64_t handler_us;
    int64_t wake_us;
    int64_t send_us;
} cao_sample_t;

static volatile bool    s_triggered;
static volatile bool    s_awaiting_tx_done;
static volatile bool    s_first_press_seen;
static volatile int64_t s_last_edge_us;

/* Timestamps for one press in flight (us from esp_timer_get_time) */
static volatile int64_t s_t_isr_enter;
static volatile int64_t s_t_isr_exit;
static volatile int64_t s_t_task_wake;
static volatile int64_t s_t_tx_submit;
static volatile bool    s_in_flight_first;

static cao_sample_t     s_cao_buf[CAO_BUF_SIZE];
static volatile int     s_cao_head;
static volatile int     s_cao_tail;

#ifndef CONFIG_ROBOT_STOP_PATH_ISR_TX
static TaskHandle_t s_stop_task;

/*
 * Task: stop_path (Design B)
 * Core: 1 | Priority: 24 (above Wi-Fi's prio 23 on Core 0, highest user task on Core 1)
 * Trigger: GPIO falling-edge ISR notification | Deadline: hard, minimized (PWR-10)
 */
static void STOP_CODE_ATTR stop_task(void *arg)
{
    (void)arg;
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        s_t_task_wake = esp_timer_get_time();
        s_t_tx_submit = s_t_task_wake;
        (void)can_bus_send_stop_isr(RC_STOP_BUTTON);
    }
}
#endif

static void IRAM_ATTR on_stop_button_isr(void *arg)
{
    int64_t t_enter = esp_timer_get_time();   /* CAO-P-1: MUST be the very first statement */
    (void)arg;

    if (s_last_edge_us != 0 && (t_enter - s_last_edge_us) < STOP_DEBOUNCE_US) {
        return;
    }
    s_last_edge_us     = t_enter;
    s_triggered        = true;
    s_in_flight_first  = !s_first_press_seen;
    s_first_press_seen = true;
    s_t_isr_enter      = t_enter;
    s_awaiting_tx_done = true;

#ifdef CONFIG_ROBOT_STOP_PATH_ISR_TX
    /* Design A: transmit STOP directly from the GPIO ISR (twai_node_transmit is ISR-safe) */
    s_t_tx_submit = esp_timer_get_time();
    s_t_isr_exit  = s_t_tx_submit;
    s_t_task_wake = s_t_tx_submit;
    (void)can_bus_send_stop_isr(RC_STOP_BUTTON);
#else
    /* Design B: notify priority-24 Core 1 task */
    BaseType_t woke = pdFALSE;
    s_t_isr_exit = esp_timer_get_time();
    vTaskNotifyGiveFromISR(s_stop_task, &woke);
    if (woke == pdTRUE) {
        portYIELD_FROM_ISR();
    }
#endif
}

void IRAM_ATTR stop_path_on_tx_done(int64_t tx_done_us)
{
    if (!s_awaiting_tx_done) {
        return;
    }
    s_awaiting_tx_done = false;

    int next = (s_cao_head + 1) % CAO_BUF_SIZE;
    if (next == s_cao_tail) {
        return;   /* buffer full; drop rather than stall ISR */
    }

    cao_sample_t *s = &s_cao_buf[s_cao_head];
    s->is_first_after_reset = s_in_flight_first;
    s->total_us             = tx_done_us - s_t_isr_enter;
    s->handler_us           = s_t_isr_exit - s_t_isr_enter;
    s->wake_us              = s_t_task_wake - s_t_isr_exit;
    s->send_us              = tx_done_us - s_t_tx_submit;
    s_cao_head              = next;
}

void stop_path_init(gpio_num_t btn_gpio)
{
#ifndef CONFIG_ROBOT_STOP_PATH_ISR_TX
    BaseType_t ok = xTaskCreatePinnedToCore(stop_task, "stop_path", 3072, NULL, 24, &s_stop_task, 1);
    configASSERT(ok == pdPASS);
    ESP_LOGI(TAG, "Stop path Design B active (Core 1, prio 24, GPIO %d)", (int)btn_gpio);
#else
    ESP_LOGI(TAG, "Stop path Design A active (direct ISR transmit, GPIO %d)", (int)btn_gpio);
#endif

    gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << (uint32_t)btn_gpio,
        .mode         = GPIO_MODE_INPUT,
        .pull_up_en   = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type    = GPIO_INTR_NEGEDGE,
    };
    ESP_ERROR_CHECK(gpio_config(&cfg));

    esp_err_t err = gpio_install_isr_service(0);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_ERROR_CHECK(err);
    }
    ESP_ERROR_CHECK(gpio_isr_handler_add(btn_gpio, on_stop_button_isr, NULL));
}

bool stop_path_consume_triggered(void)
{
    if (!s_triggered) {
        return false;
    }
    s_triggered = false;
    return true;
}

void stop_path_flush_cao_logs(void)
{
    while (s_cao_tail != s_cao_head) {
        cao_sample_t s = s_cao_buf[s_cao_tail];
        s_cao_tail = (s_cao_tail + 1) % CAO_BUF_SIZE;

        const char *tag = s.is_first_after_reset ? "first_after_reset" : "during_telemetry";
        printf("CAO,%s,%lld\n", tag, (long long)s.total_us);
        printf("CAO,split_handler,%lld\n", (long long)s.handler_us);
        printf("CAO,split_wake,%lld\n", (long long)s.wake_us);
        printf("CAO,split_send,%lld\n", (long long)s.send_us);
    }
}
