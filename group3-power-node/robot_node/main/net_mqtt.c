/*
 * net_mqtt.c - Wi-Fi station and esp-mqtt publisher/subscriber pinned to Core 0.
 */
#include "net_mqtt.h"

#include <stdio.h>
#include <string.h>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/task.h"
#include "mqtt_client.h"
#include "nvs_flash.h"
#include "power_dsp.h"
#include "scan_asm.h"
#include "sdkconfig.h"
#include "stop_path.h"

static const char *TAG = "net_mqtt";

/* Contract MQTT topics (Section 4.2) */
#define T_POWER_STATUS  "robot/power/status"
#define T_DRIVE_STATUS  "robot/drive/status"
#define T_LIDAR_STATUS  "robot/lidar/status"
#define T_DRIVE_ODOM    "robot/drive/odom"
#define T_LIDAR_SCAN    "robot/lidar/scan"
#define T_POWER_TEL     "robot/power/telemetry"
#define T_MODE          "robot/mode"
#define T_REMOTE_SUB    "robot/remote/#"
#define T_REMOTE_CMD    "robot/remote/cmd"
#define T_REMOTE_DRIVE  "robot/remote/drive"

typedef enum {
    PUB_MODE = 1,
    PUB_DRIVE_STATUS,
    PUB_LIDAR_STATUS,
    PUB_ODOM,
    PUB_TELEMETRY,
    PUB_SCAN,
    PUB_RESYNC_ALL,
} pub_kind_t;

typedef struct {
    pub_kind_t kind;
    union {
        node_mode_t mode;
        bool        online;
        rc_odom_t   odom;
        rc_power_t  pwr;
    } u;
} pub_msg_t;

static esp_mqtt_client_handle_t s_mqtt;
static QueueHandle_t            s_ctrl_q;
static QueueHandle_t            s_pub_q;
static volatile bool            s_broker_up;
static volatile bool            s_wifi_started;
static volatile bool            s_mqtt_started;

/* Latest retained states cached on Core 0 so reconnect republishes them cleanly */
static node_mode_t s_cached_mode         = NODE_MODE_STOPPED;
static bool        s_cached_drive_online = false;
static bool        s_cached_lidar_online = false;

/* Double-buffered scan JSON transfer slot (Core 1 writes free slot, Core 0 publishes it) */
static char          s_scan_slots[2][SCAN_JSON_BUF_SIZE];
static size_t        s_scan_lens[2];
static volatile int  s_scan_write_idx;
static volatile bool s_scan_ready[2];

static void post_ctrl_evt(const net_to_ctrl_evt_t *ev)
{
    if (s_ctrl_q != NULL) {
        (void)xQueueSend(s_ctrl_q, ev, 0);
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)data;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        s_wifi_started = true;
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "Wi-Fi disconnected; reconnecting");
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *ev = (ip_event_got_ip_t *)data;
        ESP_LOGI(TAG, "Wi-Fi got IP: " IPSTR, IP2STR(&ev->ip_info.ip));
        if (!s_mqtt_started && s_mqtt != NULL) {
            s_mqtt_started = true;
            ESP_ERROR_CHECK(esp_mqtt_client_start(s_mqtt));
        }
    }
}

static void mqtt_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)base;
    esp_mqtt_event_handle_t e = (esp_mqtt_event_handle_t)data;

    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED: {
        s_broker_up = true;
        ESP_LOGI(TAG, "MQTT connected to %s", CONFIG_ROBOT_BROKER_URI);

        /* SYS-4: publish online (QoS 1, retained) immediately on connect */
        esp_mqtt_client_publish(s_mqtt, T_POWER_STATUS, "online", 0, 1, 1);
        esp_mqtt_client_subscribe(s_mqtt, T_REMOTE_SUB, 1);

        net_to_ctrl_evt_t ce = {
            .kind  = NET_EVT_BROKER_STATE,
            .ts_us = esp_timer_get_time(),
            .u.broker_up = true,
        };
        post_ctrl_evt(&ce);

        pub_msg_t pm = { .kind = PUB_RESYNC_ALL };
        (void)xQueueSend(s_pub_q, &pm, 0);
        break;
    }

    case MQTT_EVENT_DISCONNECTED: {
        s_broker_up = false;
        ESP_LOGW(TAG, "MQTT disconnected");
        net_to_ctrl_evt_t ce = {
            .kind  = NET_EVT_BROKER_STATE,
            .ts_us = esp_timer_get_time(),
            .u.broker_up = false,
        };
        post_ctrl_evt(&ce);
        break;
    }

    case MQTT_EVENT_DATA: {
        if (e->topic == NULL || e->data == NULL) {
            break;
        }
        int64_t now_us = esp_timer_get_time();

        if ((size_t)e->topic_len == strlen(T_REMOTE_CMD)
            && memcmp(e->topic, T_REMOTE_CMD, (size_t)e->topic_len) == 0) {
            remote_cmd_t cmd = node_parse_remote_cmd(e->data, (size_t)e->data_len);
            if (cmd != REMOTE_CMD_NONE) {
                net_to_ctrl_evt_t ce = {
                    .kind  = NET_EVT_REMOTE_CMD,
                    .ts_us = now_us,
                    .u.cmd = cmd,
                };
                post_ctrl_evt(&ce);
            }
        } else if ((size_t)e->topic_len == strlen(T_REMOTE_DRIVE)
                   && memcmp(e->topic, T_REMOTE_DRIVE, (size_t)e->topic_len) == 0) {
            int16_t l = 0, r = 0;
            if (node_parse_remote_drive_json(e->data, (size_t)e->data_len, &l, &r)) {
                net_to_ctrl_evt_t ce = {
                    .kind = NET_EVT_REMOTE_DRIVE,
                    .ts_us = now_us,
                    .u.drive = { .l_mm_s = l, .r_mm_s = r },
                };
                post_ctrl_evt(&ce);
            }
        }
        break;
    }

    default:
        break;
    }
}

/*
 * Task: mqtt_pub
 * Core: 0 | Priority: 8 (below Wi-Fi prio 23)
 * Trigger: pub_q events (100 ms poll for CAO log flush) | Deadline: soft
 */
static void mqtt_pub_task(void *arg)
{
    (void)arg;
    pub_msg_t msg;
    char json[160];

    for (;;) {
        if (xQueueReceive(s_pub_q, &msg, pdMS_TO_TICKS(100)) == pdTRUE) {
            /* Update local cached states even while disconnected so reconnect resyncs */
            if (msg.kind == PUB_MODE) {
                s_cached_mode = msg.u.mode;
            } else if (msg.kind == PUB_DRIVE_STATUS) {
                s_cached_drive_online = msg.u.online;
            } else if (msg.kind == PUB_LIDAR_STATUS) {
                s_cached_lidar_online = msg.u.online;
            }

            if (!s_broker_up || s_mqtt == NULL) {
                continue;
            }

            switch (msg.kind) {
            case PUB_RESYNC_ALL:
                esp_mqtt_client_publish(s_mqtt, T_MODE, node_mode_str(s_cached_mode), 0, 1, 1);
                esp_mqtt_client_publish(s_mqtt, T_DRIVE_STATUS,
                                        s_cached_drive_online ? "online" : "offline", 0, 1, 1);
                esp_mqtt_client_publish(s_mqtt, T_LIDAR_STATUS,
                                        s_cached_lidar_online ? "online" : "offline", 0, 1, 1);
                break;

            case PUB_MODE:
                esp_mqtt_client_publish(s_mqtt, T_MODE, node_mode_str(msg.u.mode), 0, 1, 1);
                break;

            case PUB_DRIVE_STATUS:
                esp_mqtt_client_publish(s_mqtt, T_DRIVE_STATUS,
                                        msg.u.online ? "online" : "offline", 0, 1, 1);
                break;

            case PUB_LIDAR_STATUS:
                esp_mqtt_client_publish(s_mqtt, T_LIDAR_STATUS,
                                        msg.u.online ? "online" : "offline", 0, 1, 1);
                break;

            case PUB_ODOM: {
                int32_t hc = (int32_t)msg.u.odom.heading_cdeg;
                const char *sign = (hc < 0) ? "-" : "";
                uint32_t ahc = (hc < 0) ? (uint32_t)(-hc) : (uint32_t)hc;
                int n = snprintf(json, sizeof(json),
                                 "{\"x\":%d,\"y\":%d,\"h\":%s%lu.%02lu,\"state\":%u}",
                                 (int)msg.u.odom.x_mm, (int)msg.u.odom.y_mm,
                                 sign, (unsigned long)(ahc / 100U), (unsigned long)(ahc % 100U),
                                 (unsigned)msg.u.odom.state);
                if (n > 0) {
                    esp_mqtt_client_publish(s_mqtt, T_DRIVE_ODOM, json, n, 0, 0);
                }
                break;
            }

            case PUB_TELEMETRY: {
                int n = snprintf(json, sizeof(json),
                                 "{\"pack_mv\":%u,\"rail5_mv\":%u,\"state\":\"%s\"}",
                                 (unsigned)msg.u.pwr.pack_mv,
                                 (unsigned)msg.u.pwr.rail5_mv,
                                 power_state_str(msg.u.pwr.state));
                if (n > 0) {
                    esp_mqtt_client_publish(s_mqtt, T_POWER_TEL, json, n, 0, 0);
                }
                break;
            }

            case PUB_SCAN:
                for (int slot = 0; slot < 2; slot++) {
                    if (s_scan_ready[slot]) {
                        esp_mqtt_client_publish(s_mqtt, T_LIDAR_SCAN,
                                                s_scan_slots[slot], (int)s_scan_lens[slot], 1, 0);
                        s_scan_ready[slot] = false;
                    }
                }
                break;

            default:
                break;
            }
        }

        /* Flush any buffered CAO-P stop-path timestamps safely from Core 0 */
        stop_path_flush_cao_logs();
    }
}

static void wifi_init_sta(void)
{
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    (void)esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL));

    wifi_config_t wifi_cfg = { 0 };
    strncpy((char *)wifi_cfg.sta.ssid, CONFIG_ROBOT_WIFI_SSID, sizeof(wifi_cfg.sta.ssid) - 1U);
    strncpy((char *)wifi_cfg.sta.password, CONFIG_ROBOT_WIFI_PASS, sizeof(wifi_cfg.sta.password) - 1U);
    wifi_cfg.sta.threshold.authmode =
        (CONFIG_ROBOT_WIFI_PASS[0] != '\0') ? WIFI_AUTH_WPA_WPA2_PSK : WIFI_AUTH_OPEN;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
}

void net_mqtt_init(QueueHandle_t ctrl_evt_queue)
{
    s_ctrl_q = ctrl_evt_queue;
    s_pub_q  = xQueueCreate(32, sizeof(pub_msg_t));
    configASSERT(s_pub_q != NULL);

    esp_mqtt_client_config_t mqtt_cfg = {
        .broker.address.uri  = CONFIG_ROBOT_BROKER_URI,
        .session.keepalive   = CONFIG_ROBOT_MQTT_KEEPALIVE_S,
        .session.last_will   = {
            .topic  = T_POWER_STATUS,
            .msg    = "offline",
            .qos    = 1,
            .retain = 1,
        },
        .buffer.size         = 4096,
        .buffer.out_size     = 4096,
    };

    s_mqtt = esp_mqtt_client_init(&mqtt_cfg);
    configASSERT(s_mqtt != NULL);
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(s_mqtt, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL));

    BaseType_t ok = xTaskCreatePinnedToCore(mqtt_pub_task, "mqtt_pub", 4096, NULL, 8, NULL, 0);
    configASSERT(ok == pdPASS);

    /* Start Wi-Fi after s_mqtt is ready; MQTT starts upon IP_EVENT_STA_GOT_IP */
    wifi_init_sta();
}

void net_mqtt_post_mode(node_mode_t mode)
{
    pub_msg_t m = { .kind = PUB_MODE, .u.mode = mode };
    (void)xQueueSend(s_pub_q, &m, 0);
}

void net_mqtt_post_drive_status(bool online)
{
    pub_msg_t m = { .kind = PUB_DRIVE_STATUS, .u.online = online };
    (void)xQueueSend(s_pub_q, &m, 0);
}

void net_mqtt_post_lidar_status(bool online)
{
    pub_msg_t m = { .kind = PUB_LIDAR_STATUS, .u.online = online };
    (void)xQueueSend(s_pub_q, &m, 0);
}

void net_mqtt_post_odom(const rc_odom_t *odom)
{
    pub_msg_t m = { .kind = PUB_ODOM, .u.odom = *odom };
    (void)xQueueSend(s_pub_q, &m, 0);
}

void net_mqtt_post_telemetry(const rc_power_t *pwr)
{
    pub_msg_t m = { .kind = PUB_TELEMETRY, .u.pwr = *pwr };
    (void)xQueueSend(s_pub_q, &m, 0);
}

void net_mqtt_post_scan_json(const char *json, size_t len)
{
    if (json == NULL || len == 0U || len >= SCAN_JSON_BUF_SIZE) {
        return;
    }
    int slot = s_scan_write_idx;
    if (s_scan_ready[slot]) {
        slot ^= 1;
        if (s_scan_ready[slot]) {
            return;   /* both slots busy; never block Core 1 */
        }
    }
    memcpy(s_scan_slots[slot], json, len);
    s_scan_slots[slot][len] = '\0';
    s_scan_lens[slot]       = len;
    s_scan_ready[slot]      = true;
    s_scan_write_idx        = slot ^ 1;

    pub_msg_t m = { .kind = PUB_SCAN };
    (void)xQueueSend(s_pub_q, &m, 0);
}

bool net_mqtt_is_connected(void)
{
    return s_broker_up;
}
