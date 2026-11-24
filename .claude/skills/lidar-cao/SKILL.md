---
name: lidar-cao
description: Group 2's detailed Computer Architecture and Organization guide (prefer it over the all-groups robot-cao for F446 work) for the room-mapping robot (spec Section 7, CAO-1..6 and CAO-L) on the STM32F446 — receiving the LDS02RR stream by one interrupt per byte versus by DMA, measured with the DWT cycle counter (10+ runs, mean and spread, one change per comparison, clock and -O level stated), the processor share at 9,900 bytes/s with interrupt entry included, the time budget of the group's threads and handlers, and from it the reception design, buffer size and interrupt priorities. Also Amdahl's Law predicted vs measured, Flynn's taxonomy, explanations from the Cortex-M4F design (exception entry, flash wait states, ART accelerator, FPU, DMA), and OPT-10 overruns. Script cao_stats.py makes the tables, budget and Amdahl numbers. Use this skill whenever the user measures cycles or CPU load on the F446, compares interrupt and DMA reception, sizes the DMA buffer, sets NVIC priorities, applies Amdahl's Law, or writes the CAO part of the report or slides.
---

# CAO part for group 2: receiving the lidar stream on the STM32F446

Measure how the reception code runs on the F446, explain the numbers from the processor's design, and
use them to settle **the reception design, buffer sizes and interrupt priorities**. Graded on measurement
(repeated, mean and spread, one change between cases), time budget, explanation from the processor's design, and
Amdahl's Law with the choice and Flynn (Table 21).

| ID | What |
|---|---|
| CAO-1 | Time from the **DWT cycle counter** (`lidar-f446/references/stm32-hal.md#dwt`) |
| CAO-2 | Each case at least 10 times, mean and spread. Compared cases differ in one thing. Clock (180 MHz?) and optimization level stated |
| CAO-3 | Time budget of the group's own threads and handlers: rate, time, share (time x rate) |
| CAO-4 | Amdahl's Law on one part: predicted overall speedup, then the change made and measured, or shown not worth making |
| CAO-5 | The F446 and the robot placed in Flynn's taxonomy, with the reason |
| CAO-6 | Report: each measurement, the budget, the Amdahl prediction, the choice settled, the measuring code, explanations |
| CAO-L-1 | One interrupt per byte: cycles per byte, **entry included**, and the share of the processor at **9,900 B/s** |
| CAO-L-2 | The same by DMA, with the interrupts the design uses |
| CAO-L-3 | The time budget, and from it the reception design, buffer sizes and interrupt priorities |
| OPT-10 | Overruns over one minute in each design under full load; for interrupt-per-byte, with the reception priority above and below the other handlers |

Why 9,900 B/s: 300 RPM = 5 rev/s x 90 packets x 22 bytes. The line could carry 11,520 B/s (115,200 baud, 10 bits per byte).

## Measuring (CAO-1, CAO-2)

- Store each sample in a RAM array inside the measured code and print the samples afterwards, as
  `CAO,<case>,<cycles>` lines over the VCP. A `printf` inside the measured region measures the UART.
  ```c
  #define NS 64
  static uint32_t cao_buf[NS]; static int cao_n;
  static inline void cao_add(uint32_t v) { if (cao_n < NS) cao_buf[cao_n++] = v; }
  static void cao_dump(const char *c) { for (int i = 0; i < cao_n; i++) printf("CAO,%s,%lu\n", c, (unsigned long)cao_buf[i]); cao_n = 0; }
  /* uint32_t t0 = DWT->CYCCNT; ...; cao_add(DWT->CYCCNT - t0 - overhead); */
  ```
  Measure `overhead` once with nothing between the two reads, and subtract it.
- `python .claude/skills/robot-cao/scripts/cao_stats.py stats cao_log.txt --clock-mhz 180` prints n, mean, sd, min, max and
  microseconds per case, and the ratio between cases.
- **One change between cases:** keep the clock, the `-O` level (CubeIDE Debug = `-O0`: say so, or use Release),
  the other threads, and the lidar at 300 RPM.

## The two designs and what to measure

**A. One interrupt per byte (CAO-L-1).** A register-level `USART1_IRQHandler` that reads DR into a ring buffer
(`stm32-hal.md#it`). "Entry included" has two parts:
1. **Handler body:** DWT at the first and last line of the handler.
2. **Entry and exit:** the Cortex-M4 takes 12 cycles to stack the registers when it takes an interrupt (with zero-wait-state
   memory), plus the exit. With FPU lazy stacking, more if the ISR touches float. These cycles are invisible from inside
   the handler. Either add the documented figures with a citation, or **measure the share directly with an idle counter**:
   the lowest-priority thread increments a counter in a loop. Compare counts per second with the stream off and on:
   `share = 1 - on/off`. That captures everything (entry, exit, tail-chaining, cache effects).

Share at 9,900 B/s = cycles per byte x 9,900 / 180e6. Compare the HAL per-byte path (`HAL_UART_Receive_IT`) only as a
separate one-change case. It costs much more than a register handler.

**B. Circular DMA + idle line (CAO-L-2).** The CPU is involved only in the RxEvent callbacks (half, full, idle)
and the rx thread's copy-and-parse. Measure each callback and the thread's work per event. Per byte = (callback +
thread time per event) / bytes per event. The same idle-counter method gives the share.

## Time budget (CAO-3) and the choices it settles (CAO-L-3)

List every thread and handler of yours: rate x time = share. Write it as CSV
(`name,core,rate_hz,time_us,max_us`; core = `F446`) and run `cao_stats.py budget budget.csv`:

| Item | Rate | Time to measure |
|---|---|---|
| USART RX (per byte) **or** DMA half/full/idle callbacks | 9,900 Hz **or** ~2 x 9,900/buffer_len + idle | handler |
| lidar_rx thread (parse, checksum, decode) | per event or per packet (450 Hz) | per packet |
| spin PID | 1 / period | step |
| status (front distance + LIDAR_STATUS) | 10 Hz | step |
| scan (reorder, 122 CAN frames, `scan_turn` correlation, ROOM) | per SCAN_CMD | whole job, and correlation alone |
| CAN RX callback | ODOM 20 Hz + SCAN_CMD | handler |
| FreeRTOS tick | 1 kHz | handler |

Then settle and justify:
- **Design:** DMA versus interrupt per byte, from the shares and the latency risk.
- **Buffer size:** the bytes that arrive during the longest time the rx thread may be kept from running (the higher-priority
  work's worst case, e.g. the scan burst or the correlation if it is placed higher), with margin, rounded so half-buffer
  events come at a sensible rate. 512 B holds ~52 ms of stream.
- **Priorities:** NVIC (UART/DMA vs CAN vs TIM6 timebase; all >= 5 if they call RTOS functions) and thread priorities.
  Say why reception must not be starved, and what happens on an overrun (ORE: bytes lost, so packets fail the checksum).

## Amdahl (CAO-4)

`S = 1 / ((1 - p) + p / s)`. Pick the largest part of a measured path, e.g. the correlation in the scan job, or the
parse in the rx thread. Predict S for that part made twice as fast, then make the change (e.g. `-O2`, or a
cheaper inner loop) and measure it, or show it isn't worth making against the deadline margin.
`cao_stats.py amdahl --parts reorder=40 can_tx=300 xcorr=900 room=20 --improve xcorr --s 2`

## Flynn (CAO-5)

- F446 (Cortex-M4F): **SISD**, one instruction stream and one data stream. It has DSP-extension packed 8/16-bit
  instructions (SADD16, SMLAD), a sub-word SIMD capability inside a SISD core. State whether your code uses them
  (float code does not). The DMA controller moves data in parallel with the CPU, but it isn't a second instruction stream.
- The robot: three MCUs and a laptop, each running its own program on its own data and exchanging messages over CAN
  and MQTT. That is **MIMD with distributed memory**.

## Explaining the numbers (CAO-6)

| Observation | Explanation |
|---|---|
| Interrupt per byte costs far more than its few useful instructions | Exception entry and exit (register stacking, pipeline refill), plus the handler's status-register reads. Paid 9,900 times a second |
| DMA nearly free | The DMA controller moves bytes over the AHB bus matrix without the CPU. The CPU runs only at buffer events |
| First run slower than later runs | Flash needs **5 wait states at 180 MHz** (RM0390 Table 5). The ART accelerator's prefetch and 64 x 128-bit instruction cache hide them once code is cached |
| float cheap, double expensive | Single-precision FPU: VADD/VMUL 1 cycle, VMLA 3, VDIV/VSQRT 14 (Cortex-M4 TRM). `double` becomes software calls (`__aeabi_dmul` ...). Check the disassembly for them |
| Spread between runs | Interrupts preempting the measured code, cache state, bus contention with DMA. Report the spread, don't hide it |

## OPT-10

Count ORE (overrun) errors over one minute under full load (lidar + scan bursts + CAN), for each design. For
interrupt-per-byte, run it with the UART priority above and below the CAN and DMA handlers, and explain the difference.
