/*
 * can_drive.h - ESP-IDF v6.x TWAI (500 kbit/s CAN) wrapper for Group 1 drive node.
 *
 * Filters RX in ISR to STOP (0x010) and DRIVE_CMD (0x100) so Group 2's 120-frame
 * LIDAR scan bursts never flood the drive node's RX queue.
 * Throttles bus-off recovery so standalone operation (no CAN transceiver attached)
 * stays quiet with zero control-loop deadline misses.
 */
#ifndef CAN_DRIVE_H
#define CAN_DRIVE_H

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
} can_drive_rx_msg_t;

void          can_drive_init(gpio_num_t tx_gpio, gpio_num_t rx_gpio);
QueueHandle_t can_drive_rx_queue(void);
bool          can_drive_send_odom(const rc_odom_t *odom);
void          can_drive_check_recover(int64_t now_us);
bool          can_drive_is_bus_off(void);
uint32_t      can_drive_rx_drops(void);
uint32_t      can_drive_tx_drops(void);

#ifdef __cplusplus
}
#endif

#endif /* CAN_DRIVE_H */
