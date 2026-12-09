# Group 3 Specification Sheet — Power, Remote and Dashboard

**Project:** Room-Mapping Robot (Course Final Project, Demo: Saturday 5 December 2026)  
**Subsystem:** Group 3 — Battery Pack, 5 V Rail, ESP32 Robot Node, Laptop Dashboard & Remote  
**Status:** Live 2-ESP32 standalone verification complete (`8/8` automated hardware tests + `36/36` dashboard tests + `6/6` host C tests + `DSP-P-1` + `SYS-4` all PASS); remaining `[TBD bench]` rows are hardware-only power-pack load, 3-voltage multimeter calibration, stop-button `CAO-P` timing, and final joined-robot integration with replacement `SN65HVD230` transceivers.

---

## 1. Embedded Systems (ES) — Requirements vs. Measurements

### 1.1 Group 3 Requirements (Table 9: PWR-1..11)

| ID | Target | Test method | Measured (mean ± spread, n) | Pass/Fail |
|---|---|---|---|---|
| **PWR-1** | 3S 18650 pack (< 13.5 V full) + 3S BMS + positive-lead fuse + switch after fuse; 5 V buck rail sized from SYS-10 (split 2S 18650 + 2S BMS + F2 + SW3 -> low-dropout 5 V buck, common GND) | Visual & multimeter inspection of both packs, order (`BMS -> fuse -> switch -> loads`), and full-charge voltages | 3S motor pack: `[TBD bench]` V (< 13.5 V), F1: `[TBD]` A; 2S logic pack: `[TBD bench]` V, F2: 5 A, Buck: `[TBD]` A | `[TBD]` |
| **PWR-2** | Robot node samples pack (GPIO34/ADC1_CH6) and 5 V rail (GPIO35/ADC1_CH7), filters per DSP-P, transmits CAN `POWER` (0x300) every 1 s | Bench test with `can_stub` + `mosquitto_sub` + live board DSP-P capture | Live ADC1 + 57-tap FIR verified on perfboard (`logs/dsp_p_bench_quiet.csv`: `0.0037 mV` vs `lfilter`, `4.05×` SD reduction); 1 Hz CAN `0x300` & `robot/power/telemetry` verified in 2-ESP32 run (`logs/standalone_bench_capture.txt`) | **Pass** |
| **PWR-3** | Robot node runs `stopped`/`manual`, sends mode 0 + `SCAN_CMD` on `scan`, hardware stop button sends `STOP(1)`, publishes `odom`, `scan`, and node statuses | Live 2-ESP32 standalone run (`robot_node` + `can_stub` + Mosquitto + Dashboard) | Verified live (`logs/standalone_bench_capture.txt`): `stopped`/`manual`, `SCAN_CMD` + `360/360` scan, remote `STOP(2)`, wall-ahead `STOP(4)`, silent-drive `STOP(5)`, `odom` + statuses. Hardware button `STOP(1)` wired & ISR-ready (`PWR-10` timing `[TBD]`) | **Pass** *(SW/CAN)* |
| **PWR-4** | Dashboard sends `manual`, `scan`, `stop` (not retained), `drive` at 100 ms while held, and publishes `robot/remote/status offline` before exiting | Tested against local Mosquitto 2.x + `tools/mqtt_stub.py --play robot` (Edge + Pixel 7 phone `--lan`) and live `robot_node` + `can_stub` | 10–12 `drive` frames/s + `{0,0}` on release; `offline` published on Quit/Ctrl+C; 36/36 unit tests pass | **Pass** |
| **PWR-5** | Dashboard draws scans at held poses, lists length/width/turn, and shows drive/lidar as `unknown` whenever `robot/power/status` is `offline` | `mqtt_stub --play robot`, live 2-ESP32 run (`logs/standalone_2esp_dashboard.png`), and `--no-mqtt --load` replay (`room-5200x2400.jsonl`) | Live 2-ESP32 `4000×3000 mm` room drawn at held pose `(2315, 1787, 102.5°)` (`360/360` valid); lidar offline `562.8 ms`; robot node offline -> drive/lidar `unknown` | **Pass** |
| **PWR-6** | 5 V rail remains within `4.75–5.25 V` under stated load | Multimeter measurement at 5 V rail output: no load and at stated SYS-10 5 V load (`[TBD]` A) | No load: **`5.076 V`** (LM2596 pre-tuned); Loaded (`[TBD]` A): `[TBD]` V | `[TBD]` |
| **PWR-7** | Reported pack and rail voltages agree with multimeter within `±5 %` | Compare `robot/power/telemetry` against calibrated multimeter at 3 pack voltages + rail | Single-point 12 V bench check: `12,080 mV` (`D34=1.99 V`, `D35=2.30 V`); full 3-voltage sweep `[TBD]` % | `[TBD]` |
| **PWR-8** | Predicted battery life (full to `low`) at robot's total current (limiting pack of split 3S motors + 2S 5 V rail) | `usable_mAh / I_mA` per pack down to 3.5 V/cell using cell datasheet & `docs/calc_power_budget.py` | 3S motors: `[TBD]` min; 2S 5 V rail: `[TBD]` min (limiting: `[TBD]` min) | `[TBD]` |
| **PWR-9** | Remote commands appear on MQTT and `DRIVE_CMD` follows on `can_stub`; remote drive stop / link drop while driving -> `DRIVE_CMD` mode 0 within `500 ms` | Live 2-ESP32 run (`COM7` + `COM13` + Mosquitto, `logs/standalone_bench_capture.txt`, `n = 10` trials) | `DRIVE_CMD mode=1` follows MQTT live; cutoff to `mode=0`: **`418.0 ± 49.2 ms`** (`min 345.1 ms`, **`max 457.2 ms` < 500 ms**, `n = 10/10`); remote `STOP(2)` & wall-ahead `STOP(4)` verified | **Pass** |
| **PWR-10** | Time from stop button falling edge to CAN `STOP` frame transmitted (`on_tx_done`), stated from CAO-P worst case | Hardware `esp_timer_get_time()` in `stop_path.c`, ≥ 10 presses per case (CAO-P-1) | Worst case (chosen placement): `[TBD]` µs (mean ± sd, n ≥ 10; requires 500 kbit/s transceiver + button press capture) | `[TBD]` |
| **PWR-11** | Against `can_stub`: `odom` follows `ODOM` (200 ms); whole scan published with held `SCAN_CMD` pose; 1 withheld `SCAN_DATA` frame -> dropped; stopped frames -> node `offline` within `1 s` | Live 2-ESP32 standalone verification (`logs/standalone_bench_capture.txt`, `logs/standalone_2esp_dashboard.png`) | Whole scan: `1920 B` JSON, **`360/360`** valid, `4000×3000 mm`, exact held pose `(2116, 1475, -25.46°)` in `476 ms`; withheld block 50 -> dropped (`missing_blocks=1`, not published); `lidar off` -> offline in **`562.8 ms`**; `odom off` -> offline in **`514.0 ms`** + **`STOP(5)`** | **Pass** |

### 1.2 Applicable System Requirements (Table 3: SYS-1..10) & Optionals

| ID | Requirement summary | How Group 3 satisfies it | Evidence / Status |
|---|---|---|---|
| **SYS-1** | ≥ 2 RTOS tasks with stated priorities & hard/soft deadlines; safe sharing | 6 tasks pinned across Core 0 & Core 1 (`stop_path` P24, `can_rx` P21, `control` P20 hard 100 ms, `power` P15, `mqtt_pub` P8, `esp-mqtt`); queues + Core 1 mutex | Code in `robot_node/main/main.c` |
| **SYS-3** | Stop never waits on Wi-Fi/broker | `stop_path` & `control` run on Core 1 and NEVER call MQTT APIs or wait on Core 0 locks; all Core 1 → Core 0 posts use `xQueueSend(..., 0)` | Code inspection + bench Wi-Fi-off test `[TBD]` |
| **SYS-4** | Sole MQTT client; LWT `offline` retained; `online` retained on connect | `net_mqtt.c`: `keepalive = 10 s`, LWT `offline` QoS 1 retained on `robot/power/status`, publishes `online` QoS 1 retained in `MQTT_EVENT_CONNECTED` | **Pass** — bench pull-USB test (`logs/sys4_lwt_capture.txt`): `online` `[R]` on connect; LWT `offline` fired **15.81 s** after last telemetry (`1.5 × 10 s` keepalive + broker tick) |
| **SYS-5** | Passes alone against stubs | Dashboard tested with `mqtt_stub`; `robot_node` + `can_stub` + Mosquitto + Dashboard verified end-to-end (`8/8` live hardware tests over 2-wire open-drain TWAI while replacing defective `WCMCU-230` clones) | **Pass** (`logs/standalone_bench_capture.txt`, `logs/standalone_2esp_dashboard.png`) |
| **SYS-6** | Two labeled connectors: power + CAN (`CANH, CANL, GND`) | Power inputs `J2` (`J_MOT_IN`, XT30-M) & `J9` (`J_2S_IN`, T-Plug-M; Y-cable from 12 V bench supply) + CAN `J7`/`J10` (`J_CAN_1`/`J_CAN_2`, JST-XH-M) | Inspection `[TBD]` |
| **SYS-7** | 120 Ω CAN termination at physical bus ends only (~60 Ω power off) | SN65HVD230 termination jumper agreed with Groups 1 & 2; measure `R(CANH, CANL)` power off | Measured: `[TBD]` Ω |
| **SYS-8** | Runs from pack(s) alone; joined grounds | Split 3S motor pack + 2S 5 V logic pack (teacher-confirmed) sharing one star ground (`J2-2`, `J9-2`, Buck `GND`, ESP32 `GND`, CAN `GND`, motor driver `GND`) | Inspection + joined run `[TBD]` |
| **OPT-1** | Auto mode (`auto` / `start` autonomous scan-move-turn loop) | Live 2-ESP32 test (`COM7` + `COM13` + Dashboard) & host C test `test_auto_mode_opt1` (7/7 C tests) | Autonomous 300 mm steps + 90° wall-avoidance turns (`< 650 mm`): 3 consecutive `360/360` scans at `(2000,1500)`, `(2300,1500)`, `(2600,1500)` every `3.2 s`; clean `STOP` | **Pass** |
| **OPT-5** | Map replay from recorded `.jsonl` without broker | `python dashboard.py --no-mqtt --load ../logs/room-5200x2400.jsonl` | **Pass** (7 scans replayed; 5199–5224 × 2395–2413 mm) |

### 1.3 Contract Design Choices (Where Spec Is Silent)

1. **Boot mode:** `stopped` (safe default; remote must explicitly send `manual` before motion is permitted).
2. **Broker-lost `STOP` reason:** `2` (`RC_STOP_REMOTE`, configurable via `CONFIG_ROBOT_BROKER_LOST_STOP_REASON`; confirm with Groups 1 & 2).
3. **Critical battery recovery policy:** `RC_POWER_CRITICAL` (< 9.90 V filtered) **latches** until power cycle/reset so battery open-circuit voltage rebound after stopping motors cannot automatically clear a critical-battery `STOP`.

### 1.4 SYS-10 Shared Power & Mechanical Numbers

| Parameter | From / To | Value | Source / Date |
|---|---|---|---|
| Motor nominal voltage & stall current (per motor) | Group 1 → Group 3 | `[TBD]` V, `[TBD]` A | `[TBD]` |
| Motor PWM frequency | Group 1 → Group 3 | 20 kHz (10-bit LEDC) | `group1-drive/drive_node` (2026-12-01) |
| Drive ESP32 + encoders current (5 V rail) | Group 1 → Group 3 | `[TBD]` mA | `[TBD]` |
| Lidar motor + electronics current (5 V rail) | Group 2 → Group 3 | `[TBD]` mA | `[TBD]` |
| Nucleo F446RE current (5 V rail) | Group 2 → Group 3 | `[TBD]` mA | `[TBD]` |
| Robot node ESP32 current, Wi-Fi active (5 V rail) | Group 3 (measured) | `[TBD]` mA | `[TBD]` |
| Total 5 V rail load (`PWR-6` test current) | Group 3 (calculated) | `[TBD]` A | `calc_power_budget.py` |
| Total pack current (normal / peak) | Group 3 (calculated) | `[TBD]` A / `[TBD]` A | `calc_power_budget.py` |
| Chosen fuse rating & buck converter rating | Group 3 | Fuse `[TBD]` A; Buck `[TBD]` A | `calc_power_budget.py` |
| Pack / robot node / stop button size, mass, holes | Group 3 → Group 1 | `[TBD]` mm, `[TBD]` g | `[TBD]` |

---

## 2. Digital Signal Processing Part (`DSP-P-1`, `DSP-P-2`)

### 2.1 Filter Specification (`DSP-3`)
* **Input sampling rate (`fs`):** `100 Hz` (10 ms hardware `gptimer` on Core 1, `power_adc.c`).
* **Output rate:** `10 Hz` (decimation factor `D = 10`; new Nyquist = `5.0 Hz`).
* **Passband kept:** `0 – 1.0 Hz` (battery discharge and sustained sag live well below 1 Hz; passband droop `< 0.5 dB`).
* **Stopband removed:** `≥ 5.0 Hz` (at or below the new Nyquist `5.0 Hz` so no noise or ripple aliases into `0–5 Hz`) by `≥ 40 dB`.
* **Acceptable delay:** `≤ 1.0 s` (battery supervision tolerates ~0.3 s latency, unlike a 10 ms wheel PID; this delay also rejects short 50–100 ms motor-inrush spikes).
* **Execution split (`DSP-2`):** Real-time 57-tap float32 FIR decimation and hysteresis state updates run sample-by-sample on the ESP32 (`power` task, Core 1); filter design (`dsp/design_dsp_p.py`), spectral/error verification (`compare_board.py`), and plotting run in Python.

### 2.2 Candidate Comparison & Chosen Design (at 12,000 mV Pack Scale)

| Candidate | Attenuation (≥ 5 Hz) | Passband min (0–1 Hz) | Group delay | CPU cost (MACs/s/ch) | Float32 vs Float64 `lfilter` max err | Verdict |
|---|---|---|---|---|---|---|
| IIR Cheby2, 1000 → 10 Hz (2 biquads) | 40.0 dB | -0.435 dB | 214.5 ms | 10,000 | **1.7836 mV** | **FAIL** (> 1 mV tolerance) |
| IIR Cheby2, 100 → 10 Hz (2 biquads) | 40.0 dB | -0.485 dB | 214.4 ms | 1,000 | 0.0912 mV | Pass |
| **FIR Kaiser, 100 → 10 Hz (57 taps)** | **41.3 dB** | **-0.234 dB** | **280.0 ms (exact linear phase)** | **570** | **0.0044 mV** | **CHOSEN** |

**Why FIR Kaiser (100 Hz → 10 Hz, 57 taps) wins:**
1. At `1000 Hz`, an IIR filter with a `1 Hz` passband places poles extremely close to `z = 1`, causing single-precision float32 quantization error (`1.78 mV`) to **exceed** the `1 mV` `DSP-P-1` limit.
2. Because a decimated FIR filter only evaluates its dot product once every `D = 10` input samples (`57 × 10 = 570 MACs/s`), it is **43% cheaper** in MACs/s than a 100 Hz 2-biquad IIR (`1,000 MACs/s`), unconditionally stable, exact linear-phase, and **226× tighter** than the `1 mV` tolerance (`0.0044 mV` in host C verification).
3. At `100 Hz`, UART CSV logging (`seq,x,y`) requires only ~2.5 kB/s (reliable at standard 115200 baud).

### 2.3 Verification Results (`DSP-P-1`, `DSP-P-2`)
* **Pre-bench C code vs. SciPy `lfilter` (`test_robot_node.c` → `dsp/coef.json`):** `n = 194` decimated outputs, decimation phase `[9]`, `max |err| = 0.004416 mV`, `rms = 0.001398 mV` (**PASS**, tolerance `1.0 mV`).
* **Simulated quiet-state noise spread:** raw SD `65.17 mV` → filtered SD `10.46 mV` (`6.2×` reduction).
* **Plots:** `logs/dsp_p_response.png` (magnitude & group delay) and `logs/dsp_p_load_step.png` (100 ms motor-inrush sag to 10.35 V rejected without false `low`, sustained discharge transitions `ok -> low`, 0.25 V hysteresis prevents chatter at 10.62 V, recovery above 10.75 V, latched `critical` below 9.90 V).
* **Live board verification (`logs/dsp_p_bench_quiet.csv`, 946 raw 100 Hz samples / n = 88 steady-state decimated 10 Hz outputs, 12 V supply on perfboard):**
  * Board vs `lfilter` max error (`skip = 60`, tol `1.0 mV`): **`0.0037 mV`** (RMS `0.0017 mV`, **PASS** — 272× tighter than 1 mV limit)
  * Pack reading SD, load off: before **`25.95 mV`** → after **`6.41 mV`** (**`4.05×` reduction**; mean `12,080 mV`)
  * Recorded motor-start load step plot: `logs/dsp_p_bench_load_step.png` `[TBD]`

---

## 3. Computer Architecture and Organization Part (`CAO-P-1`, `CAO-P-2`, `CAO-P-3`)

### 3.1 Measurement Configuration (`CAO-1`, `CAO-2`)
* **Processor:** ESP32-WROOM-32 (dual-core Xtensa LX6), **CPU clock = 240 MHz**, **Compiler optimization = `-O2`** (`CONFIG_COMPILER_OPTIMIZATION_PERF=y`), FreeRTOS tick = 1000 Hz.
* **Hardware counter:** `esp_timer_get_time()` (µs resolution, consistent across cores). First timestamp captured as the **very first statement** of `on_stop_button_isr()`; final timestamp captured in TWAI `on_tx_done()` when CAN `STOP` transmission completes. Samples are buffered in RAM (`s_cao_buf[64]`) and printed later from Core 0 (`CAO,<case>,<us>`).

### 3.2 Stop-Path Timing Measurements (`CAO-P-1` — Fill on Bench, n ≥ 10 Each)

| Case | Design | n | Mean (µs) | SD (µs) | Min (µs) | Max (µs) |
|---|---|---|---|---|---|---|
| First press after reset (cold flash cache) | Design B (ISR → prio-24 task, Core 1) | `[TBD ≥ 10]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| Press during telemetry (≥ 10 s spacing) | Design B (ISR → prio-24 task, Core 1) | `[TBD ≥ 10]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| First press after reset (cold flash cache) | Design A (direct ISR transmit) | `[TBD ≥ 10]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| Press during telemetry (≥ 10 s spacing) | Design A (direct ISR transmit) | `[TBD ≥ 10]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

* **PWR-10 (longest measured time in chosen placement):** `[TBD]` µs.

### 3.3 Path Split & Amdahl's Law (`CAO-P-2`)
* Split captured directly by `stop_path.c` (`split_handler`, `split_wake`, `split_send`):
  * `t_handler = t_isr_exit - t_isr_enter`
  * `t_wake    = t_task_wake - t_isr_exit` (0 in Design A)
  * `t_send    = t_tx_done - t_tx_submit` (includes CAN 500 kbit/s frame wire time: ~47–55 bits ≈ **94–110 µs** minimum on-wire for a 1-byte standard CAN frame!)
* **Amdahl prediction (command ready for bench numbers):**
  ```
  python ../.claude/skills/robot-cao/scripts/cao_stats.py amdahl --parts handler=<H> wake=<W> send=<S> --improve <largest> --s 2
  ```
* **Physical insight:** Because a 1-byte CAN frame at 500 kbit/s physically occupies ~100 µs on the wire, `send` dominates the end-to-end `on_tx_done` latency (`p ≈ 75–90 %`). Eliminating `wake` (Design B → Design A, or moving code to IRAM) only speeds up the small CPU fraction `(1 - p)`, yielding a modest Amdahl speedup compared to the CAN wire time — confirming whether Design B (cleaner ISR) or Design A (shortest latency) is the better engineering trade-off.

### 3.4 Per-Core CPU Time Budget & Core Placement (`CAO-P-3`)

| Core | Task / ISR | Priority | Rate (Hz) | Time mean / max (µs) | CPU share (%) | Deadline |
|---|---|---|---|---|---|---|
| **Core 1** | `on_stop_button_isr` + `stop_path` | ISR / 24 | Event (≤ 1 Hz) | `[TBD]` / `[TBD]` | < 0.01 % | **Hard** (PWR-10) |
| **Core 1** | TWAI `on_rx_done` ISR | ISR | ~30 Hz avg / 122 burst | `[TBD]` / `[TBD]` | `[TBD]` % | Hard (queue 160) |
| **Core 1** | `can_rx` | 21 | ~30 Hz avg / 122 burst | `[TBD]` / `[TBD]` | `[TBD]` % | Soft |
| **Core 1** | `control` | 20 | 10 Hz (100 ms) | `[TBD]` / `[TBD]` | `[TBD]` % | **Hard** 100 ms |
| **Core 1** | `power` (ADC1 + 57-tap FIR) | 15 | 100 Hz (10 ms) | `[TBD]` / `[TBD]` | `[TBD]` % | Soft 10 ms |
| **Core 0** | Wi-Fi stack (ESP-IDF) | 23 | System | System | `[TBD]` % | System |
| **Core 0** | `esp-mqtt` task | default | ~15 Hz | `[TBD]` / `[TBD]` | `[TBD]` % | Soft |
| **Core 0** | `mqtt_pub` | 8 | ~7 Hz + scans | `[TBD]` / `[TBD]` | `[TBD]` % | Soft |

* **Placement justification:** ESP-IDF pins the Wi-Fi task to **Core 0 at priority 23**. Placing `stop_path` (priority 24), `can_rx` (21), and `control` (20) on **Core 1** guarantees they can never be preempted or delayed by Wi-Fi beacons, TCP retransmits, or MQTT broker stalls (`SYS-3`).
* **Processor-design explanation (`CAO-6`):**
  * **Cold first press vs. warm press:** ESP32 executes user code from external SPI flash through an instruction cache; on the first press after reset (or after eviction during telemetry), missing 32-byte cache lines incur SPI flash fetch stalls. Placing the stop path in `IRAM_ATTR` removes flash-cache misses (OPT-11).
  * **Single-precision FPU:** ESP32's Xtensa LX6 FPU supports `float` (32-bit) in hardware; `double` invokes software emulation (`__adddf3`, `__muldf3`). Our firmware compiles with `-Wdouble-promotion` and uses `float` throughout `power_dsp.c`.
* **Flynn's Taxonomy (`CAO-5`):**
  * Each Xtensa LX6 core individually: **SISD** (single instruction stream, single data stream).
  * Dual-core ESP32 chip: **MIMD (shared memory)** — Core 0 (Wi-Fi/MQTT) and Core 1 (CAN/control/stop) execute independent instruction streams over shared SRAM.
  * Complete room-mapping robot (Drive ESP32 + Lidar STM32F446 + Robot Node ESP32 + Laptop): **MIMD with distributed memory** (multicomputer communicating by message passing over CAN and MQTT).
