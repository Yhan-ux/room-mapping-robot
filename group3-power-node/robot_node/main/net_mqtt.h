/*
 * net_mqtt.h - Wi-Fi station + MQTT client + non-blocking publisher task on Core 0
 * (SYS-3, SYS-4, PWR-3, PWR-11).
 *
 * Isolation guarantee (SYS-3): Core 1 tasks ONLY enqueue plain structs into a bounded
 * FreeRTOS queue with timeout 0 (`xQueueSend(..., 0)`). They NEVER call esp-mqtt APIs
 * and NEVER wait on any mutex held by Core 0 / Wi-Fi / MQTT.
 */
#ifndef NET_MQTT_H
#define NET_MQTT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "node_logic.h"
#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Events posted from Core 0 MQTT callback -> Core 1 control task (non-blocking) */
typedef enum {
    NET_EVT_REMOTE_CMD = 1,
    NET_EVT_REMOTE_DRIVE,
    NET_EVT_BROKER_STATE,
} net_evt_kind_t;

typedef struct {
    net_evt_kind_t kind;
    int64_t        ts_us;
    union {
        remote_cmd_t cmd;
        struct { int16_t l_mm_s; int16_t r_mm_s; } drive;
        bool         broker_up;
    } u;
} net_to_ctrl_evt_t;

/* Initialize NVS, Wi-Fi station, esp-mqtt (LWT offline retained), and Core 0 mqtt_pub task. */
void net_mqtt_init(QueueHandle_t ctrl_evt_queue);

/* Non-blocking enqueue helpers called from Core 1 (timeout = 0; never block Core 1). */
void net_mqtt_post_mode(node_mode_t mode);
void net_mqtt_post_drive_status(bool online);
void net_mqtt_post_lidar_status(bool online);
void net_mqtt_post_odom(const rc_odom_t *odom);
void net_mqtt_post_telemetry(const rc_power_t *pwr);

/* Enqueue a completed ~2 KB scan JSON string (copies into internal static slot). */
void net_mqtt_post_scan_json(const char *json, size_t len);

bool net_mqtt_is_connected(void);

#ifdef __cplusplus
}
#endif

#endif /* NET_MQTT_H */
