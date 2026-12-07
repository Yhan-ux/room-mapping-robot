# Group 3 Presentation Slides Outline & Oral Q&A Prep

Structured per spec Section 10.1 (`robot-deliverables` skill). Target: 7 concise technical slides + live demo.

---

## Slide 1 · Subsystem Overview (One Picture)
* **Visual:** KiCad schematic ([docs/kicad/group3_power_node.kicad_sch](kicad/group3_power_node.kicad_sch), exported to PDF) showing the split-power design (`3S 18650 motor pack -> BMS -> F1 -> SW1 -> G1 VM` + `2S 18650 logic pack -> 2S BMS -> F2 -> SW3 -> low-dropout 5 V buck` with joined star ground), ESP32-DevKitC V4 Robot Node, `SW2` hardware stop button, SN65HVD230 CAN transceiver, and Laptop Dashboard + Phone remote.
* **Interfaces owned:**
  * **CAN (500 kbit/s):** Sends `STOP (0x010)`, `DRIVE_CMD (0x100, 100 ms)`, `SCAN_CMD (0x200)`, `POWER (0x300, 1 s)`; receives `ODOM`, `LIDAR_STATUS`, `120× SCAN_DATA + SCAN_END + ROOM`.
  * **MQTT (sole client, `SYS-4`):** Publishes `power/drive/lidar` status, `odom`, `scan`, `telemetry`, `mode`; subscribes to `robot/remote/#`.

## Slide 2 · RTOS Tasks, Cores, Priorities & Safety Isolation (`SYS-1`, `SYS-3`)
* **Table:** Core 1 (`stop_path` P24 hard, `can_rx` P21 soft / 160-deep queue, `control` P20 hard 100 ms, `power` P15 soft 10 ms) vs. Core 0 (Wi-Fi P23, `esp-mqtt`, `mqtt_pub` P8 soft).
* **Key rule (`SYS-3`):** Core 1 never calls `esp_mqtt_client_publish` or acquires any lock held by Core 0; all cross-core traffic uses zero-timeout queues.
* **Safety triggers:** Button (1), remote stop (2), critical battery (3), front wall `< 300 mm` moving forward (4), ODOM silent `> 500 ms` (5), broker disconnect (2), plus 300 ms remote-drive timeout → mode 0 (`PWR-9`).

## Slide 3 · Power Design & Dashboard (`PWR-1`, `PWR-4`–`PWR-8`)
* **Split-power chain (isolated from motor sag, joined star GND):**
  * **Motor Pack (`BT1`):** 3S Li-ion (`12.6 V < 13.5 V` TB6612FNG limit) → 3S BMS → `F1` (`[TBD]` A) → `SW1` → `J3` Group 1 `VM` + Pack ADC divider.
  * **5 V Logic/Lidar Pack (`BT2`):** 2S Li-ion (`8.4 V` max) → 2S BMS → `F2` (`5 A`) → `SW3` → low-dropout sync 5 V Buck (`[TBD]` V under `[TBD]` A load, `PWR-6`) → all 3 boards + LDS02RR lidar.
* **Battery life (`PWR-8`):** Usable capacity (`4.2 → 3.5 V/cell`) ÷ current = `[TBD]` min (3S motors) / `[TBD]` min (2S 5 V rail).
* **Dashboard:** Web/SSE + `paho-mqtt` v2 (`dashboard/`): real-time map, scan list, battery strip chart, phone `--lan` mode, `unknown` rule when robot node offline, 35/35 unit tests passing, `.jsonl`/`.csv` evidence logging.

## Slide 4 · Specification vs. Measurements (ES Table)
* Condensed summary table from [spec-sheet-group3.md](spec-sheet-group3.md): `PWR-1..11`, `SYS-3/4/7/8`, `OPT-5`.
* Highlight measured numbers with mean ± spread and `n` (rail voltage, multimeter error %, Wi-Fi-off stop latency, scan drop test). Clearly call out any fail/limitation with root cause.

## Slide 5 · DSP-P: Battery Decimation Filter & Hysteresis (`DSP-P-1`, `DSP-P-2`)
* **Spec:** `100 Hz → 10 Hz` (`D = 10`, new Nyquist `5 Hz`), passband `0–1 Hz`, stopband `≥ 5 Hz` (`≥ 40 dB`), delay `≤ 1 s`.
* **Why 57-tap Kaiser FIR beat 1 kHz IIR:** 1 kHz Cheby2 IIR fails `1 mV` float32 tolerance (`1.78 mV`); 100 Hz 57-tap FIR achieves `41.3 dB` stopband, exact `280 ms` linear phase, **570 MACs/s** (43% cheaper than 100 Hz IIR), and **`0.0044 mV`** error vs `lfilter`.
* **Plots:** `logs/dsp_p_response.png` + `logs/dsp_p_load_step.png` (replace/augment with bench motor-start capture) + quiet SD before/after.

## Slide 6 · CAO-P: Stop-Path Latency, Budget, Amdahl & Flynn (`CAO-P-1..3`)
* **Measurements (240 MHz, `-O2`, n ≥ 10):** First press after reset (cold flash cache) vs. presses during telemetry; Design A vs. Design B.
* **Split & Amdahl:** `handler` + `wake` + `send` (~100 µs CAN wire time at 500 kbit/s dominates `send`), predicted vs. measured speedup, design settled, and Core 1 placement beside Wi-Fi (Core 0, P23).
* **Per-core budget** + **Flynn:** core = SISD, ESP32 = shared-memory MIMD, robot = distributed-memory MIMD.

## Slide 7 · One Real Problem Met & Solved (With Evidence)
* *Candidate 1 (already solved with numbers!):* **Float32 IIR quantization failure at 1 kHz:** Designing a 1000 Hz → 10 Hz Chebyshev II IIR for 12,000 mV battery voltage produced `1.78 mV` error vs. SciPy `lfilter` in float32 (failing the `1 mV` `DSP-P-1` tolerance) because poles sit too close to `z = 1`. Switching to `100 Hz → 10 Hz` 57-tap Kaiser FIR dropped error by `400×` (to `0.0044 mV`) AND cut MACs/s by `17×` (10,000 → 570 MACs/s).
* *(Or swap in a hardware/integration issue met during bring-up if more impactful, backed by a log/plot.)*

---

## Oral Exam Q&A Prep (Every Member Should Know All Three Courses)

### Embedded Systems (ES)
* **Why can a stop never wait on Wi-Fi, and how do we guarantee it?**  
  Wi-Fi/MQTT can stall for seconds on retransmits or broker loss. Our stop button ISR, `stop_path` (P24), `can_rx` (P21), and `control` (P20) all run on **Core 1**, never call `esp_mqtt_client_*`, never take any Core 0 mutex, and post updates to `mqtt_pub` (Core 0, P8) with timeout `0`. Even if Wi-Fi hangs, `control` sends `DRIVE_CMD` mode 0 within 300 ms of silent remote drive (`PWR-9`).
* **Why doesn't the MQTT Last Will fire when the dashboard closes normally?**  
  An MQTT broker only publishes the LWT on an *unclean* disconnect (TCP drop / keepalive timeout). On clean close (`Quit` or `Ctrl+C`), `dashboard.py` explicitly publishes `robot/remote/status` = `"offline"` (retained) before disconnecting (`PWR-4`).
* **Why must `robot/remote/cmd` NOT be retained?**  
  A retained `stop` or `scan` would replay every time the robot node reconnects to the broker.
* **Why 120 Ω termination at the two physical ends only?**  
  Matches the 120 Ω characteristic impedance of twisted-pair CAN cable to prevent reflections; two 120 Ω resistors in parallel measure `~60 Ω` power off (`SYS-7`). Three resistors drop bus impedance to 40 Ω and overload transceiver drivers.

### Digital Signal Processing (DSP)
* **Why decimate to 10 Hz with stopband edge ≤ 5 Hz?**  
  Decimating to `10 Hz` creates a new Nyquist frequency of `fs_out / 2 = 5 Hz`. Attenuating all energy `≥ 5 Hz` by `≥ 40 dB` prevents high-frequency ADC noise and motor ripple from aliasing back into the `0–5 Hz` band.
* **Why is 280 ms delay acceptable here (unlike a wheel PID)?**  
  A wheel PID needs phase margin at 100 Hz; battery state monitoring only tracks slow discharge over seconds, and 280 ms smoothing actually helps reject brief 50–100 ms motor-inrush sags.
* **Why hysteresis on battery states?**  
  Without hysteresis, noise or load sag near 10.5 V would rapidly chatter between `ok` and `low`. A 0.25 V hysteresis band (trip at 10.50 V, recover at 10.75 V) plus latching `critical` (< 9.90 V) prevents oscillation.
* **Where does 20 kHz motor PWM ripple fold?**  
  `f_alias = |f - round(f / fs) * fs|`. At exact `fs = 100 Hz` (or `1000 Hz`), `20,000 Hz` is an integer multiple of `fs` and folds straight to `0 Hz` (DC), which no digital filter can remove—so an analog RC low-pass before the ADC (`100 nF` at the divider output) is required to attenuate it before sampling.

### Computer Architecture & Organization (CAO)
* **Why is the first button press after reset slower?**  
  ESP32 fetches code from external SPI flash through an instruction cache. On the first execution after reset, cold cache lines miss and stall on SPI flash reads; subsequent presses hit cache (and `IRAM_ATTR` avoids flash altogether).
* **Why place `stop_path` on Core 1 at priority 24?**  
  ESP-IDF runs Wi-Fi on Core 0 at priority 23. Pinning `stop_path` to Core 1 at priority 24 isolates it completely from Wi-Fi bursts and gives it highest priority over `can_rx` (21), `control` (20), and `power` (15).
* **What did Amdahl's Law show?**  
  `S = 1 / ((1 - p) + p / s)`. Because CAN 500 kbit/s on-wire transmission time (~100 µs) accounts for most of `on_tx_done` latency, halving a small software segment (`handler` or `wake`) gives a small overall speedup compared to the wire time.
* **Flynn's taxonomy?**  
  Single core = **SISD**; dual-core ESP32 = **MIMD (shared memory)**; 3 MCUs + laptop over CAN/MQTT = **MIMD (distributed memory)**.
