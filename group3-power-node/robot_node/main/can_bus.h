/*
 * can_bus.h - ESP-IDF v6.1 TWAI (500 kbit/s CAN) driver wrapper for the Group 3 robot node.
 *
 * Uses static TX buffers (the TWAI driver keeps a pointer until transmission finishes)
 * and a 160-frame RX queue to absorb 122-frame SCAN_DATA + SCAN_END + ROOM bursts without loss.
 */
#ifndef CAN_BUS_H
#define CAN_BUS_H

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "robot_can.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t id;
    uint8_t  dlc;
    uint8_t  data[8];
    int64_t  rx_us;
} can_rx_msg_t;

typedef void (*can_stop_tx_done_cb_t)(int64_t tx_done_us);

/* Initialize TWAI at 500 kbit/s on tx_gpio/rx_gpio and enable the node. */
void          can_bus_init(gpio_num_t tx_gpio, gpio_num_t rx_gpio,
                           can_stop_tx_done_cb_t stop_tx_done_cb);

/* Queue populated from TWAI on_rx_done ISR (size 160). */
QueueHandle_t can_bus_rx_queue(void);

/* Transmit helpers (all non-blocking, timeout = 0, static frame buffers). */
bool can_bus_send_stop_isr(uint8_t reason);   /* ISR-safe: dedicated static STOP frame */
bool can_bus_send_stop(uint8_t reason);
bool can_bus_send_drive_cmd(const rc_drive_cmd_t *cmd);
bool can_bus_send_scan_cmd(const rc_scan_cmd_t *cmd);
bool can_bus_send_power(const rc_power_t *pwr);

/* Poll/trigger bus-off recovery from a Core 1 task (non-blocking). */
void can_bus_check_recover(void);

/* Diagnostics counters */
uint32_t can_bus_rx_drops(void);
uint32_t can_bus_tx_drops(void);

#ifdef __cplusplus
}
#endif

#endif /* CAN_BUS_H */
