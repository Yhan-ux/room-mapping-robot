---
name: robot-cao
description: The Computer Architecture and Organization part of the room-mapping robot (spec Section 7). Covers timing with hardware counters (DWT on the STM32F446, esp_cpu_get_cycle_count / esp_timer_get_time on the ESP32), repeated measurements with mean and spread, one change per comparison, per-core time budgets (rate x time = share), Amdahl's Law against measurement, Flynn's taxonomy, and explaining numbers from the processor design (single-precision FPU, flash wait states, ART accelerator, ESP32 cache/IRAM, interrupt entry, DMA). Per group, that means float-vs-double control step (CAO-D), interrupt-per-byte vs DMA reception (CAO-L), the stop-button-to-STOP path (CAO-P), and OPT-9/10/11. Script cao_stats.py makes stats tables, budgets and Amdahl predictions. Use this skill whenever the user measures cycles or latency, compares two implementations' speed, builds a CPU budget, applies Amdahl's Law, asks about CPI, cache/IRAM or interrupt priorities vs DMA, or writes the CAO part of the report or slides. For group 2's F446 work, lidar-cao has the detailed CAO-L procedure.
---

# CAO part (spec Section 7)

Each group measures how its code runs on its processor, explains the numbers from the
processor's design, and uses them to settle a design choice. Graded on measurement (repeated, with mean and
spread, one change between cases), time budget, explanation, and Amdahl's Law with the choice and Flynn (Table 21).

| Group | Processor | Measured | Choice settled |
|---|---|---|---|
| 1 Drive | ESP32 (drive) | control step's cycles in float and in double, against its periods | number format of the filter and PID |
| 2 Lidar | STM32F446 | reception by one interrupt per byte, then by DMA | reception design, buffer sizes, interrupt priorities |
| 3 Power | ESP32 robot node | stop path, button -> STOP frame | the stop path's core and priority |

## Measurement rules (CAO-1, CAO-2)

- **Hardware counters only:** DWT->CYCCNT on the F446 (`lidar-f446/references/stm32-hal.md#dwt`);
  `esp_cpu_get_cycle_count()` (per core, so only in a pinned task or a single ISR) or `esp_timer_get_time()`
  (microseconds, valid across cores) on the ESP32.
- **At least 10 runs per case.** Report n, mean, standard deviation, min and max. Keep the max: deadlines care about the worst case.
- **One change between compared cases** (float vs double, IT vs DMA, flash vs IRAM). Everything else stays the same:
  clock, optimization level, other tasks running. **State the clock and the optimization level**
  (ESP-IDF default `-Og`, perf `-O2`; CubeIDE Debug `-O0`).
- Store the samples in a RAM array inside the measured code and print them afterwards. A `printf` inside
  the measured region measures the UART. Subtract the cost of an empty start/stop pair.
- Log format the script reads: one line per sample, `CAO,<case>,<value>`. Example harness (both MCUs):
  ```c
  #define NS 64
  static uint32_t cao_buf[NS]; static int cao_n;
  static inline void cao_add(uint32_t v) { if (cao_n < NS) cao_buf[cao_n++] = v; }
  static void cao_dump(const char *name) { for (int i = 0; i < cao_n; i++) printf("CAO,%s,%lu\n", name, (unsigned long)cao_buf[i]); cao_n = 0; }
  /* F446:  uint32_t t0 = DWT->CYCCNT; work(); cao_add(DWT->CYCCNT - t0 - overhead);
     ESP32: uint32_t t0 = esp_cpu_get_cycle_count(); work(); cao_add(esp_cpu_get_cycle_count() - t0 - overhead); */
  ```
- `python .claude/skills/robot-cao/scripts/cao_stats.py stats log.txt --clock-mhz 240` prints the table.

## Time budget (CAO-3)

For each of the group's own tasks and handlers on that processor (on the ESP32, one table **per core**):
rate (Hz) x time (us, mean and max) = share of the CPU. Include your ISRs (UART/DMA/CAN/GPIO/timer) and
the work they trigger. Use the max for hard deadlines. Write it as a CSV and run
`cao_stats.py budget budget.csv`, which sums each core and compares the total with the Liu-Layland rate-monotonic
bound. That bound is only a guide, since FreeRTOS priorities are yours to set.

## Amdahl's Law (CAO-4)

`S = 1 / ((1 - p) + p / s)`, where p = the fraction of the time in the part you speed up and s = that part's speedup.
Predict first, then make the change and measure it, or show it is not worth making. Halving a part that is 20 % of
the time gives S = 1/(0.8 + 0.1) = 1.11. Compare that with the deadline margin to decide.
`cao_stats.py amdahl --parts handler=1.2 wake=6.5 send=14.0 --improve send --s 2`

## Flynn's taxonomy (CAO-5)

- STM32F446 (Cortex-M4F): **SISD**, one instruction stream on one data stream. Its DSP extension adds packed
  8/16-bit instructions (e.g. SADD16, SMLAD), a sub-word SIMD capability inside a SISD core. Say whether your code uses them.
- ESP32 (dual-core Xtensa LX6): each core is SISD. The chip runs two independent instruction streams on
  their own data, which is **MIMD** (shared memory).
- The robot: three MCUs and a laptop, each running its own program on its own data and exchanging messages over CAN
  and MQTT. That is **MIMD with distributed memory** (a multicomputer).

## Explaining numbers from the processor design (CAO-6)

| Observation | Explanation to give |
|---|---|
| double is many times slower than float | Both FPUs are **single precision** only. `double` becomes calls to software routines (`__adddf3`, `__muldf3` on Xtensa; `__aeabi_dadd`, `__aeabi_dmul` on ARM). Find them in the disassembly |
| a hidden double | A constant without `f` or a call to `sin()` promotes the whole expression. Show it with `-Wdouble-promotion` |
| Cortex-M4 float op costs | VADD/VMUL 1 cycle, VMLA 3, VDIV/VSQRT 14 (ARM Cortex-M4 TRM). Divides are worth removing |
| F446 first run slower than later runs | Flash needs **5 wait states at 180 MHz** (RM0390 Table 5). The ART accelerator's prefetch and 64 x 128-bit instruction cache hide them once the code is cached |
| ESP32 first press after reset slower | Code in flash runs through a cache, and a cold or evicted line costs a flash read. `IRAM_ATTR` code never misses (OPT-11: count the 32-byte blocks the path spans in `build/*.map`) |
| interrupt per byte is costly | Every byte pays exception entry (12 cycles stacking on the M4, plus FPU lazy stacking if the ISR uses float), the handler, and the exit. 9,900 times per second |
| DMA nearly free | The DMA controller moves bytes over the bus matrix without the CPU. The CPU is involved only at half/full/idle events |
| the stop path depends on the core | Wi-Fi runs at priority 23 on core 0. A stop task on core 0 can wait behind it, and on core 1 it cannot |

## Group procedures

**Drive (CAO-D):** time the filter step (period 1 ms) and the control step (10 ms) with
`typedef float real_t;` vs `typedef double real_t;` (the one change), task pinned, at least 10 samples each.
Share = cycles / (f_cpu x period). CAO-D-2: Amdahl on the control step's largest part made twice as fast.
OPT-9: `xtensa-esp-elf-objdump -d build/<app>.elf` -> the PID update's instructions executed, and CPI = cycles / instructions.

**Lidar (CAO-L):** CAO-L-1 cycles per byte with one interrupt per byte, entry included, and the share at
9,900 B/s. The idle-counter method in `lidar-f446/references/stm32-hal.md#it` captures entry and exit. CAO-L-2: the same
with DMA (cycles per half or full event / bytes per event). CAO-L-3: budget -> buffer size (bytes accumulated between
the rx thread's worst-case wake-ups, plus margin) and NVIC priorities. OPT-10: overrun count (ORE) over one minute under
full load, with the reception priority above and below the other handlers.

**Power (CAO-P):** CAO-P-1 timestamps from the button handler's first instruction to `on_tx_done`, for the first press after
reset and for presses during telemetry at least 10 s after the last (at least 10 each). CAO-P-2 split into handler / task wake / send,
then Amdahl on the largest part made twice as fast. CAO-P-3 budget per core, the stop path's core and priority beside Wi-Fi (23, core 0).
PWR-10 = the longest time measured in the chosen placement.
