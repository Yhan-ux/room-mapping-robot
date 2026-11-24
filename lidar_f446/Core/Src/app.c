/*
 * app.c - group 2 lidar node (Nucleo-F446RE + LDS02RR): bring-up application.
 *
 * What works after bring-up:
 *   - lidar bytes received by circular DMA on USART1 (PA10), parsed, checksums checked (LID-3)
 *   - revolutions assembled and put in contract order (LID-5, set LIDAR_FRONT_OFFSET in app.h)
 *   - lidar motor on TIM3_CH1 (PB4): open-loop kick, then PI on the packet RPM (LID-2)
 *   - LIDAR_STATUS every 100 ms on CAN1 with speed, front distance and state (LID-6)
 *   - ODOM heading and SCAN_CMD received from CAN
 *   - on SCAN_CMD or the blue button B1: one JSON scan line on the VCP for scan_viewer.py (LID-9)
 *   - stats line every second on the VCP (USART2, 115200)
 * Left for the group (marked TODO): the CAN scan burst (LID-4) and SCAN_END turn/corr (DSP-L).
 *
 * Threads (SYS-1), CMSIS-RTOS2:
 *   lidar_rx  osPriorityHigh         thread flags from the UART RxEvent ISR   soft: keep up with 9,900 B/s
 *   spin      osPriorityAboveNormal  every SPIN_PERIOD_MS (20 ms)             hard: fixed control period
 *   status    osPriorityNormal       every 100 ms                             soft: LIDAR_STATUS period
 *   scan      osPriorityBelowNormal  queue from CAN RX ISR / B1 ISR           soft
 */
#include "app.h"

#include <stdio.h>
#include <string.h>

#include "main.h"
#include "usart.h"
#include "can.h"
#include "tim.h"
#include "cmsis_os2.h"

#include "lds.h"
#include "robot_can.h"
#include "scan_proc.h"

/* ------------------------------------------------------------------ shared state */

#define RX_LEN       512u              /* DMA ring; CAO-L-3 decides the final size */
#define FLAG_RX      0x01u
#define FLAG_RESTART 0x02u

typedef struct { uint8_t seq; int16_t heading_cdeg; uint8_t from_can; } scan_req_t;

static uint8_t           rx_buf[RX_LEN];
static volatile uint16_t rx_head;            /* DMA write position, from the RxEvent callback */

static lds_parser_t      parser;
static uint16_t          rev_raw[LDS_READINGS];      /* filled by lidar_rx */
static uint16_t          rev_latest[LDS_READINGS];   /* last finished revolution, contract order (rev_mtx) */
static volatile uint32_t rev_count;                  /* finished revolutions */
static volatile uint8_t  rev_packets;                /* packets in the last finished revolution */

static volatile float    rpm_filt;                   /* smoothed packet RPM */
static volatile uint32_t last_pkt_tick;              /* tick of the last valid packet */
static volatile float    motor_duty;
static volatile uint8_t  motor_on = MOTOR_ON_AT_BOOT;

static volatile int16_t  odom_heading_cdeg;          /* latest ODOM heading from CAN */
static volatile uint8_t  spin_state = RC_LIDAR_SPINUP;  /* owned by spin: SPINUP / READY / FAULT */
static volatile uint8_t  scan_busy;                     /* owned by scan: 1 while sending a scan */
static volatile uint32_t scan_done_tick;                /* owned by scan: when the last scan finished */
static volatile uint8_t  last_scan_seq;
static volatile uint16_t front_mm;

static volatile uint32_t uart_errors, can_tx_ok, can_tx_fail, can_rx;

static osThreadId_t       rx_tid;
static osMessageQueueId_t scan_q;
static osMutexId_t        rev_mtx, can_mtx, log_mtx;

/* ------------------------------------------------------------------ printf -> USART2 (VCP) */

/* Overrides the weak _write in the generated syscalls.c. Thread-safe once the kernel runs.
 * printf of float needs "Use float with printf" in the project settings: this file avoids it. */
int _write(int file, char *ptr, int len)
{
    (void)file;
    int in_thread = (__get_IPSR() == 0u) && (osKernelGetState() == osKernelRunning);
    if (in_thread && log_mtx) osMutexAcquire(log_mtx, osWaitForever);
    HAL_UART_Transmit(&huart2, (uint8_t *)ptr, (uint16_t)len, 1000u);
    if (in_thread && log_mtx) osMutexRelease(log_mtx);
    return len;
}

/* ------------------------------------------------------------------ DWT cycle counter (CAO-1) */

static void dwt_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

/* ------------------------------------------------------------------ CAN */

static void can_start(void)
{
    CAN_FilterTypeDef f = {0};                 /* accept every ID; the callback picks what it needs */
    f.FilterBank = 0;
    f.FilterMode = CAN_FILTERMODE_IDMASK;
    f.FilterScale = CAN_FILTERSCALE_32BIT;
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation = ENABLE;
    f.SlaveStartFilterBank = 14;
    if (HAL_CAN_ConfigFilter(&hcan1, &f) != HAL_OK) printf("CAN filter error\r\n");
    if (HAL_CAN_Start(&hcan1) != HAL_OK) printf("CAN start error (wiring? transceiver powered?)\r\n");
    HAL_CAN_ActivateNotification(&hcan1, CAN_IT_RX_FIFO0_MSG_PENDING);
}

/* Thread context only. Waits up to timeout_ms for a free TX mailbox. */
static bool can_send(uint16_t id, const uint8_t *data, uint8_t dlc, uint32_t timeout_ms)
{
    CAN_TxHeaderTypeDef h = { .StdId = id, .IDE = CAN_ID_STD, .RTR = CAN_RTR_DATA, .DLC = dlc,
                              .TransmitGlobalTime = DISABLE };
    uint32_t mbox, t0 = osKernelGetTickCount();
    bool ok = false;
    osMutexAcquire(can_mtx, osWaitForever);
    while (HAL_CAN_GetTxMailboxesFreeLevel(&hcan1) == 0u) {
        if (osKernelGetTickCount() - t0 >= timeout_ms) goto out;
        osDelay(1);
    }
    ok = (HAL_CAN_AddTxMessage(&hcan1, &h, (uint8_t *)data, &mbox) == HAL_OK);
out:
    osMutexRelease(can_mtx);
    if (ok) can_tx_ok++; else can_tx_fail++;
    return ok;
}

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan)
{
    CAN_RxHeaderTypeDef h;
    uint8_t d[8];
    while (HAL_CAN_GetRxFifoFillLevel(hcan, CAN_RX_FIFO0) > 0u) {
        if (HAL_CAN_GetRxMessage(hcan, CAN_RX_FIFO0, &h, d) != HAL_OK) break;
        can_rx++;
        if (h.IDE != CAN_ID_STD) continue;
        if (h.StdId == RC_ID_ODOM) {
            rc_odom_t o;
            if (rc_unpack_odom(d, (uint8_t)h.DLC, &o)) odom_heading_cdeg = o.heading_cdeg;
        } else if (h.StdId == RC_ID_SCAN_CMD) {
            rc_scan_cmd_t c;
            if (rc_unpack_scan_cmd(d, (uint8_t)h.DLC, &c)) {
                scan_req_t r = { c.seq, odom_heading_cdeg, 1 };     /* heading held at SCAN_CMD */
                osMessageQueuePut(scan_q, &r, 0, 0);
            }
        }
    }
}

/* ------------------------------------------------------------------ UART reception by DMA (LID-3) */

void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size)
{
    if (huart->Instance == USART1) {
        rx_head = (Size >= RX_LEN) ? 0u : Size;       /* half, full (wraps to 0) or idle position */
        osThreadFlagsSet(rx_tid, FLAG_RX);
    }
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1) {
        uart_errors++;
        if (huart->RxState == HAL_UART_STATE_READY) {  /* blocking error (overrun): HAL stopped the DMA */
            HAL_UARTEx_ReceiveToIdle_DMA(&huart1, rx_buf, RX_LEN);
            osThreadFlagsSet(rx_tid, FLAG_RESTART);
        }
    }
}

static void lidar_rx_thread(void *arg)
{
    (void)arg;
    uint16_t tail = 0;
    uint8_t last_idx = 0xFF;
    lds_parser_init(&parser);
    memset(rev_raw, 0, sizeof rev_raw);
    uint8_t packets = 0;

    HAL_UARTEx_ReceiveToIdle_DMA(&huart1, rx_buf, RX_LEN);   /* started here, after the kernel runs */

    for (;;) {
        uint32_t fl = osThreadFlagsWait(FLAG_RX | FLAG_RESTART, osFlagsWaitAny, osWaitForever);
        if (fl & FLAG_RESTART) { tail = 0; parser.n = 0; }
        uint16_t head = rx_head;
        while (tail != head) {
            if (lds_feed(&parser, rx_buf[tail])) {
                const uint8_t *pk = parser.pkt;
                uint8_t idx = lds_index(pk);
                if (last_idx != 0xFF && idx < last_idx) {            /* index wrapped: revolution done */
                    osMutexAcquire(rev_mtx, osWaitForever);
                    lds_to_contract(rev_raw, LIDAR_FRONT_OFFSET, LIDAR_RAW_CLOCKWISE, rev_latest);
                    rev_packets = packets;
                    rev_count++;
                    osMutexRelease(rev_mtx);
                    memset(rev_raw, 0, sizeof rev_raw);              /* lost packets stay 0 */
                    packets = 0;
                }
                lds_store(pk, rev_raw);
                packets++;
                last_idx = idx;
                rpm_filt += 0.1f * (lds_rpm(pk) - rpm_filt);
                last_pkt_tick = osKernelGetTickCount();
            }
            tail = (uint16_t)((tail + 1u) % RX_LEN);
        }
    }
}

/* ------------------------------------------------------------------ motor and spin PI (LID-2) */

static void motor_set(float duty)
{
    if (duty < 0.0f) duty = 0.0f;
    if (duty > 1.0f) duty = 1.0f;
    motor_duty = duty;
    uint32_t period = __HAL_TIM_GET_AUTORELOAD(&htim3) + 1u;
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, (uint32_t)(duty * (float)period));
}

static void spin_thread(void *arg)
{
    (void)arg;
    const float dt = (float)SPIN_PERIOD_MS / 1000.0f;
    float integ = SPIN_KICK_DUTY;
    uint32_t next = osKernelGetTickCount();
    uint32_t in_tol_since = 0;

    HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
    motor_set(0.0f);

    for (;;) {
        next += SPIN_PERIOD_MS;
        osDelayUntil(next);                                   /* fixed period (SYS-2) */
        uint32_t now = osKernelGetTickCount();
        uint32_t since_pkt = now - last_pkt_tick;

        if (!motor_on) { motor_set(0.0f); integ = SPIN_KICK_DUTY; spin_state = RC_LIDAR_SPINUP; continue; }

        if (last_pkt_tick == 0u || since_pkt > 500u) {        /* no feedback yet: open-loop kick */
            integ = SPIN_KICK_DUTY;
            motor_set(SPIN_KICK_DUTY);
            in_tol_since = 0;
            uint32_t on_for = (last_pkt_tick == 0u) ? now : since_pkt;
            spin_state = (on_for > SPIN_FAULT_MS) ? RC_LIDAR_FAULT : RC_LIDAR_SPINUP;
            continue;
        }

        float rpm = rpm_filt;
        float e = SPIN_TARGET_RPM - rpm;
        float u = SPIN_KP * e + integ + SPIN_KI * e * dt;
        if (u > SPIN_DUTY_MIN && u < SPIN_DUTY_MAX) integ += SPIN_KI * e * dt;   /* anti-windup */
        if (u < SPIN_DUTY_MIN) u = SPIN_DUTY_MIN;
        if (u > SPIN_DUTY_MAX) u = SPIN_DUTY_MAX;
        motor_set(u);

        if (e < SPIN_READY_TOL_RPM && e > -SPIN_READY_TOL_RPM) {
            if (in_tol_since == 0u) in_tol_since = now;
        } else {
            in_tol_since = 0;
        }
        spin_state = (in_tol_since && now - in_tol_since > 500u) ? RC_LIDAR_READY : RC_LIDAR_SPINUP;
    }
}

/* ------------------------------------------------------------------ status: LIDAR_STATUS + stats */

static uint16_t status_scan[LDS_READINGS];

/* LIDAR_STATUS byte 4: fault wins, then scanning, then 'scan done' for 1 s, then the spin state. */
static uint8_t lidar_state(void)
{
    if (spin_state == RC_LIDAR_FAULT) return RC_LIDAR_FAULT;
    if (scan_busy) return RC_LIDAR_SCANNING;
    if (scan_done_tick && osKernelGetTickCount() - scan_done_tick < 1000u) return RC_LIDAR_SCAN_DONE;
    return spin_state;
}

static void status_thread(void *arg)
{
    (void)arg;
    uint32_t next = osKernelGetTickCount(), n = 0, last_ok = 0;
    can_start();

    for (;;) {
        next += 100u;
        osDelayUntil(next);

        osMutexAcquire(rev_mtx, osWaitForever);
        memcpy(status_scan, rev_latest, sizeof status_scan);
        osMutexRelease(rev_mtx);
        bool fresh = (osKernelGetTickCount() - last_pkt_tick) < 500u;
        front_mm = fresh ? scan_front_distance(status_scan) : 0u;

        rc_lidar_status_t s = {
            .speed_drpm = fresh ? (uint16_t)(rpm_filt * 10.0f + 0.5f) : 0u,
            .front_mm = front_mm, .state = lidar_state(), .last_scan_seq = last_scan_seq };
        uint8_t buf[8];
        uint8_t dlc = rc_pack_lidar_status(&s, buf);
        (void)can_send(RC_ID_LIDAR_STATUS, buf, dlc, 5u);

        if (++n % 5u == 0u) HAL_GPIO_TogglePin(LD2_GPIO_Port, LD2_Pin);       /* 1 Hz blink = alive */
        if (n % 10u == 0u && osMutexAcquire(log_mtx, 0u) == osOK) {         /* skip if a scan is printing */
            uint32_t ok = parser.ok;
            printf("pk %lu/s ok %lu bad %lu | rev %lu (%u pk) | rpm %lu.%lu duty %lu%% state %u | front %u"
                   " | can tx %lu fail %lu rx %lu | uart err %lu\r\n",
                   (unsigned long)(ok - last_ok), (unsigned long)ok, (unsigned long)parser.bad,
                   (unsigned long)rev_count, (unsigned)rev_packets,
                   (unsigned long)(s.speed_drpm / 10u), (unsigned long)(s.speed_drpm % 10u),
                   (unsigned long)(motor_duty * 100.0f + 0.5f), (unsigned)s.state, (unsigned)front_mm,
                   (unsigned long)can_tx_ok, (unsigned long)can_tx_fail, (unsigned long)can_rx,
                   (unsigned long)uart_errors);
            last_ok = ok;
            osMutexRelease(log_mtx);
        }
    }
}

/* ------------------------------------------------------------------ scan: SCAN_CMD or B1 */

static uint16_t scan_now[LDS_READINGS];

static void print_scan_json(uint8_t seq, int16_t h_cdeg, uint16_t length, uint16_t width)
{
    osMutexAcquire(log_mtx, osWaitForever);        /* recursive: printf inside takes it again */
    printf("{\"seq\":%u,\"h\":%d,\"rpm\":%u,\"front\":%u,\"length\":%u,\"width\":%u,\"d\":[",
           (unsigned)seq, (int)(h_cdeg / 100), (unsigned)(rpm_filt + 0.5f),
           (unsigned)scan_front_distance(scan_now), (unsigned)length, (unsigned)width);
    for (int i = 0; i < LDS_READINGS; i++) printf(i ? ",%u" : "%u", (unsigned)scan_now[i]);
    printf("]}\r\n");
    osMutexRelease(log_mtx);
}

static void scan_thread(void *arg)
{
    (void)arg;
    scan_req_t r;
    for (;;) {
        if (osMessageQueueGet(scan_q, &r, NULL, osWaitForever) != osOK) continue;

        /* Wait for the next complete revolution after the command, so the scan is fresh. */
        uint32_t start = rev_count, t0 = osKernelGetTickCount();
        while (rev_count == start && osKernelGetTickCount() - t0 < 500u) osDelay(5);
        osMutexAcquire(rev_mtx, osWaitForever);
        memcpy(scan_now, rev_latest, sizeof scan_now);
        osMutexRelease(rev_mtx);

        uint16_t length, width;
        scan_room(scan_now, (float)r.heading_cdeg * 0.01f, &length, &width, NULL);

        if (r.from_can) {
            scan_busy = 1;
            /* TODO (LID-4, DSP-L-3): send SCAN_DATA blocks 0..119 with
             * rc_pack_scan_data + can_send (check every return); then SCAN_END with scan_turn()
             * against the previous scan (around = heading change since the previous SCAN_CMD);
             * then ROOM. Keep scan_now of this scan for the next turn.
             * See .claude/skills/lidar-f446 and robot-dsp. */
            last_scan_seq = r.seq;
            scan_done_tick = osKernelGetTickCount();
            scan_busy = 0;
        }
        print_scan_json(r.seq, r.heading_cdeg, length, width);   /* for scan_viewer.py */
    }
}

/* B1 (blue button, PC13, EXTI15_10): bench trigger for a scan print. */
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
    if (GPIO_Pin == B1_Pin) {
        static uint8_t bench_seq;
        scan_req_t r = { bench_seq++, 0, 0 };
        osMessageQueuePut(scan_q, &r, 0, 0);
    }
}

/* ------------------------------------------------------------------ start */

void app_start(void)
{
    static const osMutexAttr_t log_attr = { .name = "log", .attr_bits = osMutexRecursive };
    static const osThreadAttr_t rx_attr     = { .name = "lidar_rx", .stack_size = 1024, .priority = osPriorityHigh };
    static const osThreadAttr_t spin_attr   = { .name = "spin",     .stack_size = 1024, .priority = osPriorityAboveNormal };
    static const osThreadAttr_t status_attr = { .name = "status",   .stack_size = 2048, .priority = osPriorityNormal };
    static const osThreadAttr_t scan_attr   = { .name = "scan",     .stack_size = 2048, .priority = osPriorityBelowNormal };

    dwt_init();
    log_mtx = osMutexNew(&log_attr);
    rev_mtx = osMutexNew(NULL);
    can_mtx = osMutexNew(NULL);
    scan_q  = osMessageQueueNew(4, sizeof(scan_req_t), NULL);

    printf("\r\nlidar_f446 up: SYSCLK %lu Hz, APB1 %lu Hz, APB2 %lu Hz\r\n",
           (unsigned long)HAL_RCC_GetSysClockFreq(), (unsigned long)HAL_RCC_GetPCLK1Freq(),
           (unsigned long)HAL_RCC_GetPCLK2Freq());

    rx_tid = osThreadNew(lidar_rx_thread, NULL, &rx_attr);
    osThreadNew(spin_thread,   NULL, &spin_attr);
    osThreadNew(status_thread, NULL, &status_attr);
    osThreadNew(scan_thread,   NULL, &scan_attr);
}
