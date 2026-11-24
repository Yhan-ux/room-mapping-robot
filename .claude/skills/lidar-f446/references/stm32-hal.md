# STM32F446 (Nucleo-F446RE) HAL + CMSIS-RTOS2 reference for the lidar node

Contents: [CubeMX setup](#cubemx) · [CMSIS-RTOS2](#rtos) · [UART RX by circular DMA](#dma) ·
[Interrupt per byte (CAO-L-1)](#it) · [bxCAN](#can) · [Motor PWM](#pwm) · [DWT cycle counter](#dwt) ·
[Logging and recording](#log)

---

<a id="cubemx"></a>
## CubeMX / CubeIDE setup

The group's verified click-by-click guide, pin plan and bring-up code are in `group2-lidar/` of this repository
(`CUBEMX_SETUP.md`, `drop-in\Core\...`). Use them first. This section is the reference behind them.
On the group 2 laptop: standalone STM32CubeMX (`AppData\Local\Programs\STM32CubeMX`) plus STM32CubeIDE 2.3, which no
longer contains CubeMX: edit the .ioc in CubeMX, regenerate, then F5 in the IDE.

1. New project from the **Board Selector: NUCLEO-F446RE**. Accept the default peripherals: USART2 = VCP, LD2, B1.
2. Clock: the board preset runs at **84 MHz from HSI**. Change it to HCLK **180 MHz** with RCC HSE = **BYPASS Clock Source**
   (the ST-LINK's 8 MHz MCO, on boards MB1136 C-02 or later) and PLL source HSE. HSI's ~1 % is too loose for 500 kbit/s
   CAN. Then APB1 = 45 MHz, APB1 timers = 90 MHz, APB2 = 90 MHz. CAN timing and PWM periods are computed from them,
   and the CAO report states the clock.
   Pins chosen for the group (all confirmed in CubeMX's F446 database): USART1_RX **PA10 (D2)**, TIM3_CH1 **PB4 (D5)**,
   CAN1_RX **PB8 (D15)**, CAN1_TX **PB9 (D14)**. Debug must be Serial Wire, because JTAG would take PB4 (JTRST).
   In Project Manager > Advanced Settings, MX_DMA_Init must be called before MX_USART1_UART_Init.
3. **SYS -> Timebase Source: TIM6**, not SysTick. FreeRTOS owns SysTick, and CubeMX warns about this.
4. **Middleware -> FREERTOS -> Interface CMSIS_V2.** Raise `TOTAL_HEAP_SIZE` (e.g. 32 KB of the 128 KB
   SRAM). Enable `USE_NEWLIB_REENTRANT` if threads call printf.
5. USART1 (or USART6): Asynchronous, 115200, 8N1. DMA: add USART1_RX, **Mode Circular**, byte/byte,
   memory increment. NVIC: enable the USART1 global interrupt (needed for the idle-line event) and the DMA stream interrupt.
6. CAN1: Prescaler 5, Time Quanta in Bit Segment 1 = 15, Segment 2 = 2, SJW = 1. At APB1 = 45 MHz:
   45 MHz / 5 / (1 + 15 + 2) = **500 kbit/s**, sample point 16/18 = 88.9 %. Automatic Bus-Off Management
   = Enable, Automatic Retransmission = Enable, **Transmit FIFO Priority = Disable** (priority by ID).
   NVIC: CAN1 RX0 and CAN1 TX interrupts. Check the bit time formula in RM0390 (bxCAN chapter): it is
   `tq = (BRP+1) x tPCLK` and `NominalBitTime = tq x (1 + BS1 + BS2)`.
7. Lidar motor PWM: a timer channel on a free pin (e.g. TIM3_CH1 on PB4 = D5; confirm in the pinout).
   Prescaler 0 and `ARR = f_timer / f_pwm - 1`. With a 90 MHz timer clock, 10 kHz gives ARR = 8999.
8. **NVIC priorities:** every ISR that calls an RTOS function (UART/DMA, CAN) must have a preemption priority
   numerically **>= 5** (`configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY`). CubeMX shows a
   "Uses FreeRTOS functions" column. A priority of 0-4 that calls `osThreadFlagsSet` leads to random hard faults.
9. Project Manager: "Generate peripheral initialization as a pair of .c/.h files". Keep your code
   between `/* USER CODE BEGIN */` and `/* USER CODE END */`, or in your own files. Regeneration erases anything else.
10. CubeIDE's Debug build is **-O0**. Measure CAO numbers at a stated level, and preferably compare -O0 vs -O2
    only as a deliberate one-variable experiment.

---

<a id="rtos"></a>
## CMSIS-RTOS2

```c
#include "cmsis_os2.h"

typedef struct { uint8_t seq; int16_t heading_cdeg; } scan_req_t;   // heading held at SCAN_CMD

osThreadId_t   rx_tid;
osMessageQueueId_t scan_q;
osMutexId_t    rev_mtx, can_tx_mtx;

static const osThreadAttr_t rx_attr     = { .name = "lidar_rx", .stack_size = 1024, .priority = osPriorityHigh };
static const osThreadAttr_t spin_attr   = { .name = "spin",     .stack_size = 1024, .priority = osPriorityAboveNormal };
static const osThreadAttr_t status_attr = { .name = "status",   .stack_size = 1024, .priority = osPriorityNormal };
static const osThreadAttr_t scan_attr   = { .name = "scan",     .stack_size = 4096, .priority = osPriorityBelowNormal };

void app_start(void)               // call from the USER CODE section in MX_FREERTOS_Init / main before osKernelStart
{
    scan_q     = osMessageQueueNew(4, sizeof(scan_req_t), NULL);
    rev_mtx    = osMutexNew(NULL);
    can_tx_mtx = osMutexNew(NULL);
    rx_tid = osThreadNew(lidar_rx_thread, NULL, &rx_attr);
    osThreadNew(spin_thread,   NULL, &spin_attr);
    osThreadNew(status_thread, NULL, &status_attr);
    osThreadNew(scan_thread,   NULL, &scan_attr);
}

// Periodic thread with a fixed period (SYS-2): osDelayUntil takes an ABSOLUTE tick.
void status_thread(void *arg)
{
    uint32_t next = osKernelGetTickCount();          // tick = 1 ms (configTICK_RATE_HZ 1000)
    for (;;) {
        next += 100;
        osDelayUntil(next);
        /* front distance from the latest revolution (under rev_mtx), send LIDAR_STATUS */
    }
}
```
- `stack_size` is in **bytes**. Check `uxTaskGetStackHighWaterMark` during bring-up.
- From an ISR, use only `osThreadFlagsSet`, `osMessageQueuePut(..., 0)` (timeout 0) and `osSemaphoreRelease`.
  Never use a mutex there.
- The scan thread computes the DSP-L correlation (61 shifts x 360 MACs in float) and needs stack for 2-3
  copies of 360-element arrays. Make the arrays static, not locals.

---

<a id="dma"></a>
## UART reception by circular DMA + idle line (LID-3)

```c
#define RX_LEN 512                         // CAO-L-3 decides this; state why
static uint8_t rx_buf[RX_LEN];
static volatile uint16_t rx_head;          // DMA write index reported by the last event

void lidar_uart_start(void)
{
    HAL_UARTEx_ReceiveToIdle_DMA(&huart1, rx_buf, RX_LEN);   // circular mode set in CubeMX
}

// Called at half transfer, transfer complete and idle line. Size = write position in the buffer.
void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size)
{
    if (huart->Instance == USART1) {
        rx_head = (Size == RX_LEN) ? 0 : Size;
        osThreadFlagsSet(rx_tid, 0x1);
    }
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)   // overrun / noise / framing stops reception
{
    if (huart->Instance == USART1) { /* count it */ HAL_UARTEx_ReceiveToIdle_DMA(&huart1, rx_buf, RX_LEN); }
}

void lidar_rx_thread(void *arg)
{
    uint16_t tail = 0;
    for (;;) {
        osThreadFlagsWait(0x1, osFlagsWaitAny, osWaitForever);
        uint16_t head = rx_head;
        while (tail != head) {
            if (lds_feed(&parser, rx_buf[tail])) handle_packet(parser.buf);   // see lds02rr.md
            tail = (uint16_t)((tail + 1) % RX_LEN);
        }
    }
}
```
If the thread falls more than RX_LEN bytes behind, data is overwritten silently. Size the buffer from the
time budget: at 9,900 B/s, a 512-byte half-buffer event comes every ~26 ms.

---

<a id="it"></a>
## Interrupt per byte (the CAO-L-1 comparison case)

Register-level handler. Replace the HAL handler body for this experiment only. HAL's per-byte IT
path costs far more cycles, which is a valid second case, but compare one change at a time.
```c
static volatile uint8_t  ring[RX_LEN];
static volatile uint16_t ring_head;

void USART1_IRQHandler(void)
{
    uint32_t t0 = DWT->CYCCNT;
    uint32_t sr = USART1->SR;
    if (sr & USART_SR_RXNE) {
        ring[ring_head] = (uint8_t)USART1->DR;            // reading DR clears RXNE (and ORE after SR read)
        ring_head = (uint16_t)((ring_head + 1) % RX_LEN);
    }
    cyc_log(DWT->CYCCNT - t0);                             // body only, see note
}
```
"Entry included" (CAO-L-1): the body measurement misses hardware stacking and unstacking (the Cortex-M4
documents 12 cycles entry with zero-wait-state memory, plus exit and tail-chaining effects). Two ways to cover it:
1. Add the documented entry and exit cycles, and say so.
2. Better: measure the **share of the processor** directly with an idle counter. A lowest-priority thread
   increments a counter in a loop. Compare its count per second with the lidar stream off and on. That
   includes every cycle the reception costs.
Share = cycles per byte x 9,900 B/s / 180e6.

---

<a id="can"></a>
## bxCAN (CAN1)

```c
#include "robot_can.h"

void can_start(void)
{
    // 16-bit list mode: four exact standard IDs in one bank (STOP, ODOM, SCAN_CMD, DRIVE_CMD unused here)
    CAN_FilterTypeDef f = {0};
    f.FilterBank = 0;
    f.FilterMode = CAN_FILTERMODE_IDLIST;
    f.FilterScale = CAN_FILTERSCALE_16BIT;
    f.FilterIdHigh     = RC_ID_STOP     << 5;
    f.FilterIdLow      = RC_ID_ODOM     << 5;
    f.FilterMaskIdHigh = RC_ID_SCAN_CMD << 5;
    f.FilterMaskIdLow  = RC_ID_SCAN_CMD << 5;   // repeat to fill the 4th slot
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation = ENABLE;
    f.SlaveStartFilterBank = 14;
    HAL_CAN_ConfigFilter(&hcan1, &f);
    HAL_CAN_Start(&hcan1);
    HAL_CAN_ActivateNotification(&hcan1, CAN_IT_RX_FIFO0_MSG_PENDING);
}

static volatile int16_t latest_heading_cdeg;

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan)
{
    CAN_RxHeaderTypeDef h; uint8_t d[8];
    while (HAL_CAN_GetRxFifoFillLevel(hcan, CAN_RX_FIFO0) > 0) {
        if (HAL_CAN_GetRxMessage(hcan, CAN_RX_FIFO0, &h, d) != HAL_OK || h.IDE != CAN_ID_STD) break;
        if (h.StdId == RC_ID_ODOM) {
            rc_odom_t o; if (rc_unpack_odom(d, (uint8_t)h.DLC, &o)) latest_heading_cdeg = o.heading_cdeg;
        } else if (h.StdId == RC_ID_SCAN_CMD) {
            rc_scan_cmd_t c;
            if (rc_unpack_scan_cmd(d, (uint8_t)h.DLC, &c)) {
                scan_req_t r = { c.seq, latest_heading_cdeg };     // heading held at SCAN_CMD
                osMessageQueuePut(scan_q, &r, 0, 0);
            }
        }
    }
}

// Thread context only. Several threads send, so serialize the mailbox check and the add.
bool can_send(uint16_t id, const uint8_t *data, uint8_t dlc, uint32_t timeout_ms)
{
    CAN_TxHeaderTypeDef h = { .StdId = id, .IDE = CAN_ID_STD, .RTR = CAN_RTR_DATA, .DLC = dlc,
                              .TransmitGlobalTime = DISABLE };
    uint32_t mbox, t0 = osKernelGetTickCount();
    bool ok = false;
    osMutexAcquire(can_tx_mtx, osWaitForever);
    while (HAL_CAN_GetTxMailboxesFreeLevel(&hcan1) == 0) {
        if (osKernelGetTickCount() - t0 > timeout_ms) goto out;
        osDelay(1);                       // or wait on a semaphore from HAL_CAN_TxMailboxXCompleteCallback
    }
    ok = HAL_CAN_AddTxMessage(&hcan1, &h, (uint8_t *)data, &mbox) == HAL_OK;
out:
    osMutexRelease(can_tx_mtx);
    return ok;
}
```
- To bench-test with no other node: `hcan1.Init.Mode = CAN_MODE_LOOPBACK` (or `CAN_MODE_SILENT_LOOPBACK`). The
  node receives its own frames with no ACK needed. RM0390 describes the bxCAN test modes.
- If `HAL_CAN_Start` hangs or returns an error: the transceiver is not wired, CANRX is not seeing recessive,
  or the pin alternate function is wrong.
- In the scan burst, check the return value of every `can_send`. A frame that fails means the robot node
  will (correctly) discard the scan.

---

<a id="pwm"></a>
## Lidar motor PWM

```c
HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);

static inline void motor_set(float duty)                 // 0..1
{
    if (duty < 0.0f) duty = 0.0f; else if (duty > 1.0f) duty = 1.0f;
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, (uint32_t)(duty * (float)(htim3.Init.Period + 1)));
}
```

---

<a id="dwt"></a>
## DWT cycle counter (CAO-1)

```c
static inline void dwt_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}
// uint32_t t0 = DWT->CYCCNT;  ...work...  uint32_t cyc = DWT->CYCCNT - t0;   // unsigned math handles one wrap
```
At 180 MHz the counter wraps every ~23.9 s. Measure and subtract the cost of an empty `t0`/`t1` pair.
Keep the measured region free of preemption (or note it), and collect at least 10 samples per case (CAO-2).

---

<a id="log"></a>
## Logging and recording (DSP-1)

- Retarget `printf` to USART2 (VCP) with a `_write` that calls `HAL_UART_Transmit`, from threads only.
- For data recordings, print one line per sample with a sequence number (`seq,value,...`) and record with
  a Python serial reader on the laptop. Gaps in seq show dropped lines. Raise the VCP baud rate if the
  sample rate needs it, and state the rate.
- For scans, print the 360 readings as one JSON line. `robot-dsp/scripts/scan_xcorr.py` and
  `robot-contract/scripts/scan_geometry.py` read that directly.
