# ESP-IDF v6.1 driver snippets for the robot

Checked against the headers in `C:\esp\v6.1\esp-idf\components` (Nov 2026). Every call
returns `esp_err_t`, so wrap it in `ESP_ERROR_CHECK` during bring-up. Pins are placeholders: pick them from
the SKILL.md pin rules and record them on the schematic.

Contents: [TWAI](#twai) · [PCNT quadrature](#pcnt) · [LEDC PWM for the TB6612FNG](#ledc) ·
[gptimer periodic wake-up](#gptimer) · [ADC oneshot + calibration](#adc) ·
[Wi-Fi + MQTT](#mqtt) · [GPIO button ISR](#gpio) · [Periodic task template](#task)

---

<a id="twai"></a>
## TWAI (CAN) — `esp_twai.h`, `esp_twai_onchip.h`

```c
#include "esp_twai.h"
#include "esp_twai_onchip.h"
#include "freertos/queue.h"
#include "robot_can.h"

typedef struct { uint32_t id; uint8_t dlc; uint8_t data[8]; } can_msg_t;
static twai_node_handle_t s_node;
static QueueHandle_t s_rx_q;                       // can_msg_t, sized for the scan burst

static bool IRAM_ATTR on_rx(twai_node_handle_t h, const twai_rx_done_event_data_t *e, void *ctx)
{
    uint8_t buf[8];
    twai_frame_t f = { .buffer = buf, .buffer_len = sizeof(buf) };
    BaseType_t woke = pdFALSE;
    if (twai_node_receive_from_isr(h, &f) == ESP_OK && !f.header.ide) {
        can_msg_t m = { .id = f.header.id, .dlc = (uint8_t)f.header.dlc };
        memcpy(m.data, buf, m.dlc > 8 ? 8 : m.dlc);
        xQueueSendFromISR(s_rx_q, &m, &woke);     // full queue = lost frame: size it generously
    }
    return woke == pdTRUE;                         // true -> yield at ISR exit
}

void can_init(gpio_num_t tx, gpio_num_t rx)
{
    s_rx_q = xQueueCreate(160, sizeof(can_msg_t)); // robot node: 122-frame scan burst + periodic frames
    twai_onchip_node_config_t cfg = {
        .io_cfg = { .tx = tx, .rx = rx, .quanta_clk_out = GPIO_NUM_NC, .bus_off_indicator = GPIO_NUM_NC },
        .bit_timing = { .bitrate = 500000 },
        .tx_queue_depth = 16,
        .fail_retry_cnt = -1,          // -1 retry forever; 0 = single shot
        // .flags.enable_self_test = 1, // bench test with no other node (no ACK needed)
    };
    ESP_ERROR_CHECK(twai_new_node_onchip(&cfg, &s_node));
    twai_event_callbacks_t cbs = { .on_rx_done = on_rx };
    ESP_ERROR_CHECK(twai_node_register_event_callbacks(s_node, &cbs, NULL));
    ESP_ERROR_CHECK(twai_node_enable(s_node));
}

// Transmit. The driver keeps the POINTER until the frame is sent, so the frame and its
// buffer must outlive the call. Static storage per periodic message is the simplest rule.
static uint8_t s_odom_buf[8];
static twai_frame_t s_odom_frame = { .header.id = RC_ID_ODOM, .buffer = s_odom_buf };

void send_odom(const rc_odom_t *o)
{
    // Do not overwrite s_odom_buf while the previous ODOM is still queued: at 50 ms
    // spacing it will have gone, but check the return code and count failures.
    s_odom_frame.buffer_len = rc_pack_odom(o, s_odom_buf);
    s_odom_frame.header.dlc = s_odom_frame.buffer_len;
    if (twai_node_transmit(s_node, &s_odom_frame, 0) != ESP_OK) { /* count a tx drop */ }
}
```

Acceptance filters (optional; filter 0, single 11-bit ID + mask, or use `twai_make_dual_filter`):
```c
twai_mask_filter_config_t f = { .id = RC_ID_DRIVE_CMD, .mask = 0x7FF, .is_ext = false };
ESP_ERROR_CHECK(twai_node_disable(s_node));        // filters are set while disabled
ESP_ERROR_CHECK(twai_node_config_mask_filter(s_node, 0, &f));
ESP_ERROR_CHECK(twai_node_enable(s_node));
```
Accepting everything and switching on `id` in the task is simpler and fine at these rates.

Bus-off recovery: register `.on_state_change`. When the new state is bus-off, notify a task
that calls `twai_node_recover(s_node)`.

Reference: `docs/en/api-reference/peripherals/twai.rst`, `examples/peripherals/twai/twai_network`.

---

<a id="pcnt"></a>
## PCNT quadrature encoder — `driver/pulse_cnt.h` (x4 decoding)

```c
#include "driver/pulse_cnt.h"

pcnt_unit_handle_t encoder_init(int gpio_a, int gpio_b)
{
    pcnt_unit_config_t ucfg = { .low_limit = -30000, .high_limit = 30000,
                                .flags.accum_count = 1 };   // keep counting across the 16-bit limit
    pcnt_unit_handle_t u;
    ESP_ERROR_CHECK(pcnt_new_unit(&ucfg, &u));
    pcnt_glitch_filter_config_t gf = { .max_glitch_ns = 1000 };
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(u, &gf));

    pcnt_chan_config_t ca = { .edge_gpio_num = gpio_a, .level_gpio_num = gpio_b };
    pcnt_chan_config_t cb = { .edge_gpio_num = gpio_b, .level_gpio_num = gpio_a };
    pcnt_channel_handle_t ha, hb;
    ESP_ERROR_CHECK(pcnt_new_channel(u, &ca, &ha));
    ESP_ERROR_CHECK(pcnt_new_channel(u, &cb, &hb));
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ha, PCNT_CHANNEL_EDGE_ACTION_DECREASE, PCNT_CHANNEL_EDGE_ACTION_INCREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(ha, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE));
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(hb, PCNT_CHANNEL_EDGE_ACTION_INCREASE, PCNT_CHANNEL_EDGE_ACTION_DECREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(hb, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE));

    // accum_count needs the limits as watch points so the driver can fold overflows in
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(u, ucfg.low_limit));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(u, ucfg.high_limit));
    ESP_ERROR_CHECK(pcnt_unit_enable(u));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(u));
    ESP_ERROR_CHECK(pcnt_unit_start(u));
    return u;
}
// In the 1 ms sampling task:  int c; pcnt_unit_get_count(u, &c); int delta = c - last; last = c;
```
- If a wheel counts backwards, swap A/B in software. Do not rewire.
- Hall encoder outputs are often open-collector. Use pull-ups to **3.3 V**, never to the
  encoder's 5 V supply (input pins 34-39 have no internal pull-ups).
- Reference: `examples/peripherals/pcnt/rotary_encoder`.

---

<a id="ledc"></a>
## LEDC PWM for the TB6612FNG — `driver/ledc.h`

The TB6612FNG takes PWM up to 100 kHz. 20 kHz is above hearing, and 10-bit resolution fits
(80 MHz / 20 kHz = 4000 counts). Direction goes on two plain GPIOs (AIN1/AIN2).

```c
#include "driver/ledc.h"

void pwm_init(int gpio_pwma, int gpio_pwmb)
{
    ledc_timer_config_t t = { .speed_mode = LEDC_HIGH_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                              .timer_num = LEDC_TIMER_0, .freq_hz = 20000, .clk_cfg = LEDC_AUTO_CLK };
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    ledc_channel_config_t a = { .gpio_num = gpio_pwma, .speed_mode = LEDC_HIGH_SPEED_MODE,
                                .channel = LEDC_CHANNEL_0, .timer_sel = LEDC_TIMER_0, .duty = 0 };
    ledc_channel_config_t b = a; b.gpio_num = gpio_pwmb; b.channel = LEDC_CHANNEL_1;
    ESP_ERROR_CHECK(ledc_channel_config(&a));
    ESP_ERROR_CHECK(ledc_channel_config(&b));
}

void pwm_set(ledc_channel_t ch, uint32_t duty /* 0..1023 */)
{
    ledc_set_duty(LEDC_HIGH_SPEED_MODE, ch, duty);
    ledc_update_duty(LEDC_HIGH_SPEED_MODE, ch);
}
```
State the PWM frequency on the spec sheet. Group 3 needs it (SYS-10, OPT-8).
MCPWM (`driver/mcpwm_prelude.h`) also works if you want synchronized edges. LEDC is simpler.

---

<a id="gptimer"></a>
## gptimer periodic wake-up — `driver/gptimer.h`

The precise way to run a 1 ms sampler or a 10 ms PID (SYS-2: "from a timer").
```c
#include "driver/gptimer.h"

static TaskHandle_t s_ctrl_task;

static bool IRAM_ATTR on_alarm(gptimer_handle_t t, const gptimer_alarm_event_data_t *e, void *ctx)
{
    BaseType_t woke = pdFALSE;
    vTaskNotifyGiveFromISR(s_ctrl_task, &woke);   // no float here: math runs in the task
    return woke == pdTRUE;
}

void tick_1ms_start(void)
{
    gptimer_handle_t t;
    gptimer_config_t c = { .clk_src = GPTIMER_CLK_SRC_DEFAULT, .direction = GPTIMER_COUNT_UP,
                           .resolution_hz = 1000000 };            // 1 us per count
    ESP_ERROR_CHECK(gptimer_new_timer(&c, &t));
    gptimer_event_callbacks_t cb = { .on_alarm = on_alarm };
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(t, &cb, NULL));
    gptimer_alarm_config_t a = { .alarm_count = 1000, .reload_count = 0,
                                 .flags.auto_reload_on_alarm = true };
    ESP_ERROR_CHECK(gptimer_set_alarm_action(t, &a));
    ESP_ERROR_CHECK(gptimer_enable(t));
    ESP_ERROR_CHECK(gptimer_start(t));
}

// task body:  for (;;) { ulTaskNotifyTake(pdTRUE, portMAX_DELAY); sample(); if (++n % 10 == 0) pid(); }
```
If `ulTaskNotifyTake` ever returns > 1, the task missed a period. Count that: it is your
deadline-miss evidence for the slides.

---

<a id="adc"></a>
## ADC oneshot + calibration — `esp_adc/adc_oneshot.h`, `esp_adc/adc_cali_scheme.h`

ESP32 supports only the **line-fitting** calibration scheme. With `ADC_ATTEN_DB_12` the
calibrated range is about 150-2450 mV, with +/-60 mV total error (datasheet Table 4-4). Design the
dividers so full-charge pack and 5.25 V rail land below ~2.4 V.
```c
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"

static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t s_cali;

void adc_init(void)
{
    adc_oneshot_unit_init_cfg_t u = { .unit_id = ADC_UNIT_1 };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&u, &s_adc));
    adc_oneshot_chan_cfg_t ch = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc, ADC_CHANNEL_6, &ch));  // GPIO34: pack divider
    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc, ADC_CHANNEL_7, &ch));  // GPIO35: 5 V divider
    adc_cali_line_fitting_config_t cc = { .unit_id = ADC_UNIT_1, .atten = ADC_ATTEN_DB_12,
                                          .bitwidth = ADC_BITWIDTH_DEFAULT };
    ESP_ERROR_CHECK(adc_cali_create_scheme_line_fitting(&cc, &s_cali));
}

int read_mv(adc_channel_t ch)            // pin millivolts; multiply by the divider ratio after
{
    int raw, mv;
    adc_oneshot_read(s_adc, ch, &raw);   // not ISR-safe: call from the sampling task
    adc_cali_raw_to_voltage(s_cali, raw, &mv);
    return mv;
}
```
Measure the actual divider ratio with a multimeter and use the measured value (PWR-7 is
within 5 %). A 100 nF capacitor from the ADC pin to ground helps. OPT-8 asks for an RC low-pass.

---

<a id="mqtt"></a>
## Wi-Fi station + esp-mqtt (robot node)

Wi-Fi: start from `examples/wifi/getting_started/station` (copy its `wifi_init_sta` and event
handler; put SSID/password in `menuconfig` or `sdkconfig.defaults`, not in git).

MQTT: `idf.py add-dependency "espressif/mqtt"`. Then:
```c
#include "mqtt_client.h"

static esp_mqtt_client_handle_t s_mqtt;
static volatile bool s_broker_up;

static void mqtt_evt(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_handle_t e = data;
    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED:
        s_broker_up = true;
        esp_mqtt_client_publish(s_mqtt, "robot/power/status", "online", 0, 1, 1);  // SYS-4, retained
        esp_mqtt_client_subscribe(s_mqtt, "robot/remote/#", 1);
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_broker_up = false;           // -> robot node must send STOP (contract 4.1)
        break;
    case MQTT_EVENT_DATA:              // e->topic / e->data are NOT NUL-terminated
        /* copy topic_len/data_len bytes, then post to the mode task's queue */
        break;
    default: break;
    }
}

void mqtt_start(const char *uri /* "mqtt://192.168.1.20" */)
{
    esp_mqtt_client_config_t c = {
        .broker.address.uri = uri,
        .session.keepalive = 10,
        .session.last_will = { .topic = "robot/power/status", .msg = "offline",
                               .qos = 1, .retain = 1 },
        .buffer.size = 4096,           // a scan payload (360 readings) is ~2 KB of JSON
        .buffer.out_size = 4096,
    };
    s_mqtt = esp_mqtt_client_init(&c);
    esp_mqtt_client_register_event(s_mqtt, ESP_EVENT_ANY_ID, mqtt_evt, NULL);
    esp_mqtt_client_start(s_mqtt);
}
```
- `esp_mqtt_client_publish` blocks on the socket. Call it only from a low-priority MQTT task,
  never from the CAN receive path or the stop path (SYS-3). `esp_mqtt_client_enqueue` queues
  without blocking.
- After `esp_mqtt_client_init`, the managed component's header is in
  `managed_components/espressif__mqtt/include/mqtt_client.h`. Check field names there if
  the build complains.

---

<a id="gpio"></a>
## GPIO button ISR (stop button)

```c
#include "driver/gpio.h"

static void IRAM_ATTR on_stop_button(void *arg)
{
    // CAO-P: read esp_timer_get_time() or the cycle counter here as the first instruction.
    // Either send STOP right here (twai_node_transmit is ISR-safe) or notify a high-priority task.
}

void button_init(gpio_num_t pin)
{
    gpio_config_t c = { .pin_bit_mask = 1ULL << pin, .mode = GPIO_MODE_INPUT,
                        .pull_up_en = GPIO_PULLUP_ENABLE, .intr_type = GPIO_INTR_NEGEDGE };
    ESP_ERROR_CHECK(gpio_config(&c));
    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_isr_handler_add(pin, on_stop_button, NULL));
}
```
Debounce in software by ignoring edges for ~20 ms after the first. The first edge is the one that counts.

---

<a id="task"></a>
## Periodic task template (SYS-1 / SYS-2)

```c
// Task: wheel PID. Period 10 ms, priority 20, core 1, deadline 10 ms (hard).
static void pid_task(void *arg)
{
    TickType_t last = xTaskGetTickCount();
    const TickType_t period = pdMS_TO_TICKS(10);      // needs CONFIG_FREERTOS_HZ=1000 for 1 ms steps
    for (;;) {
        xTaskDelayUntil(&last, period);
        /* read filtered speed (queue or mutex-protected struct), run PID, set PWM */
    }
}
xTaskCreatePinnedToCore(pid_task, "pid", 4096 /* bytes */, NULL, 20, NULL, 1);
```
`xTaskDelayUntil` returns pdFALSE when the task was already late. Count those as deadline misses.
