# Group 3 — Hardware & Testing Handoff Guide (Continue From Here)

Everything below reflects the **exact physical state of the hardware and code** as of this commit so any Group 3 member can pull the repo and continue immediately without guessing.

---

## 1. What Is Already DONE & Verified

| Area | Status | Verified Numbers / Evidence |
|---|---|---|
| **Perfboard (`6 × 8 cm`, `27 × 22` holes)** | **100% Soldered & Verified** | Steps 1–6 complete: 30-pin ESP32 sockets, Row R10 Star GND, Pack ADC divider (`100k / 20k`), 5 V ADC divider (`12k / 10k`), `R7` (`10 kΩ`) stop pull-up, `J11` CAN header, `JP1` safety jumper, `J4`/`J5` 5 V outputs, `J_SW2` stop header, and all 6 caps (`C1, C2, C4, C5, C6, C7`). |
| **`LM2596` 5 V Buck (`U2`)** | **Pre-Tuned** | Set to **`5.076 V`** unloaded. *(Put a drop of nail polish/hot glue on the brass screw if not locked yet.)* |
| **Perfboard Voltage Safety Check (Step 8)** | **PASSED** | `V1` (`+5V` at `J4+`) ≈ `5.07 V`, `V2` (`D35`) = **`2.30 V`** (`< 3.3 V`), `V4` (`D34` with 12 V on `3S TAP`) = **`1.99 V`** (`< 3.3 V`), `V5` (`VIN` with `JP1` off) = `0.006 V`. |
| **`DSP-P-1` Live Board Capture** | **PASSED** | [logs/dsp_p_bench_quiet.csv](../logs/dsp_p_bench_quiet.csv) (`946` raw 100 Hz samples, `n = 88` steady-state): max `|board - lfilter|` = **`0.0037 mV`** (limit `1.0 mV`), raw SD **`25.95 mV` → `6.41 mV`** (`4.05×` cleaner), mean `12,080 mV`. |
| **`SYS-4` MQTT LWT Test** | **PASSED** | [logs/sys4_lwt_capture.txt](../logs/sys4_lwt_capture.txt): `robot/power/status` publishes `online` retained on connect and flips to `offline` via LWT **15.81 s** after power cut. |
| **Dashboard & Remote (`PWR-4`, `PWR-5`, `OPT-5`)** | **PASSED** | 36/36 unit tests pass (`.\robot.ps1 test`); live web + phone remote (`--lan`) + offline map replay (`.\robot.ps1 replay`). |
| **ESP32 #1 (`robot_node`)** | **Flashed** | Flashed with real 2-node CAN bus config (`CONFIG_ROBOT_CAN_SELF_TEST=n`, `DSP_CSV_LOG=n`, `LED=-1`, `PACK=1667`, `RAIL=4545`). |
| **ESP32 #2 (`can_stub`)** | **Flashed** | Flashed with [can_stub/main/main.c](../can_stub/main/main.c) emulating Group 1 (`ODOM` 50 ms) + Group 2 (`LIDAR_STATUS` 100 ms + 4000×3000 mm 120-frame room scans). |

---

## 2. Critical Safety & Wiring Rules (Read Before Powering On!)

1. **`JP1` Jumper Cap (`Col 1, R8–R9`):**
   * **USB plugged into ESP32 → `JP1` MUST BE OFF!** (Never power ESP32 from USB and 5 V rail at the same time.)
   * **Running untethered on battery / 5 V rail ONLY (no USB) → put `JP1` ON.**
2. **ESP32 Orientation in Perfboard:** **USB port faces LEFT (`Col 1` side)** so `VIN` (`L15`) and `3V3` (`R15`) sit at `Col 2`.
3. **Bench Supply Wiring (Standalone Without Battery Packs):**
   * `12 V (+)` → `LM2596 IN+` **AND** 1 jumper wire → Perfboard **`3S TAP+`** `(Col 22, R4)` *(required! If `3S TAP+` is `0 V`, firmware latches `CRITICAL` battery after 0.6 s and stays `STOPPED`)*
   * `12 V (-)` → `LM2596 IN-`
   * `LM2596 OUT+` (`5.07 V`) → Perfboard **`5V IN+`** `(Col 6, R4)`
   * `LM2596 OUT-` (`GND`) → Perfboard **`5V IN-`** `(Col 6, R6)`
4. **CAN Transceivers (`2× WCMCU-230` / `SN65HVD230`) — `3.3 V` ONLY (NEVER 5 V!):**
   * **Between the two transceivers:** `CANH ↔ CANH`, `CANL ↔ CANL`, `GND ↔ GND` *(NOT crossed!)*
   * **Transceiver #1 → Perfboard `J11` (`Row R21, Cols 20–23`):**
     * `Col 20` = `3V3` | `Col 21` = `GND` | `Col 22` = `CTX` (`D21`) | `Col 23` = `CRX` (`D22`)
   * **Transceiver #2 → ESP32 #2 (`can_stub`):**
     * `3V3` → `3V3` | `GND` → `GND` | `CTX` → `D21` | `CRX` → `D22`
5. **Stop Button (`SW2`):** Plug any **momentary Normally-Open (NO) pushbutton** (2 wires) onto **`J_SW2`** `(Col 23–24, R18)`. *(For quick desk testing without a button, briefly touch 2 Dupont wires on `J_SW2` together.)*

Visual pin & test maps:
* Step 5 component layout: [perfboard-step5-offboard-buck-stop.png](perfboard-step5-offboard-buck-stop.png)
* Step 6 & 8 multimeter probe map: [perfboard-step6-multimeter-test-guide.png](perfboard-step6-multimeter-test-guide.png)
* Full as-built pinout & schematic: [schematic-group3.md](schematic-group3.md) & [kicad/group3_power_node.pdf](kicad/group3_power_node.pdf)

---

## 3. Exact Point Where We Paused — Do This FIRST (5 Minutes)

Right before handoff, both `robot_node` and `can_stub` booted cleanly, but **both reported `esp_twai: node is bus off`**, meaning the two `WCMCU-230` transceivers weren't echoing/seeing each other on CAN yet.

**Fix it in 3 quick checks:**
1. **Power OFF (unplug both USBs) → Multimeter Ohms (`200 Ω`) across `CANH` and `CANL`:**
   * Should read **`~60 Ω`** (`120 Ω || 120 Ω`). Record this number for **`SYS-7`**!
   * If `120 Ω` or `OL`: one `CANH`/`CANL` wire is loose. If `0 Ω`: `CANH` and `CANL` are shorted.
2. **Power ON (plug both USBs in) → Multimeter DC Volts on both `WCMCU-230` boards (`GND` to `3V3`):**
   * Must read **`~3.3 V`** on both modules.
3. **Check `CTX` and `CRX`:**
   * Make sure `CTX → D21` and `CRX → D22` (matching the silkscreen on each `WCMCU-230`). If both still report `bus off` despite `~60 Ω` and `3.3 V`, **swap `CTX ↔ CRX`** on both transceivers (some `WCMCU-230` clones silkscreen them reversed).

Once wired properly, opening a serial monitor (`115200 baud`) on `can_stub` will immediately show:
```text
[RX] DRIVE_CMD mode=0 seq=...
[RX] POWER pack=12080 mV rail5=5070 mV state=0
```
and `robot_node` will log `Drive status -> online` and `Lidar status -> online`!

---

## 4. Software Setup on Your Laptop (Once Per Groupmate)

Because `sdkconfig` and `config.local.json` are git-ignored (no passwords in git), each person sets their own local hotspot/IP once:

1. **Pull this branch** (or `main` after PR #7 is merged):
   ```powershell
   git fetch origin
   git checkout g3/robot-node-dsp-docs
   ```
2. **Turn on Windows Mobile Hotspot** (or phone hotspot) and note your laptop's IPv4 address (`ipconfig`, usually `192.168.137.1` on Windows Hotspot).
3. **Set your Wi-Fi SSID, password, and broker IP in `robot_node`:**
   ```powershell
   . 'C:\Espressif\tools\Microsoft.v6.0.PowerShell_profile.ps1'
   cd group3-power-node\robot_node
   idf.py menuconfig
   # -> Group 3 Robot Node Configuration -> Network and MQTT
   #    Set ROBOT_WIFI_SSID, ROBOT_WIFI_PASS, ROBOT_BROKER_URI (e.g. mqtt://192.168.137.1:1883)
   # Save & quit, then flash:
   idf.py -p COMx flash
   ```
   *(If you need to re-flash `can_stub` to the 2nd ESP32: `idf.py -C group3-power-node\can_stub -p COMy flash`.)*
4. **Start Mosquitto** (from repo root):
   ```powershell
   & "C:\Program Files\mosquitto\mosquitto.exe" -c ".claude\skills\power-node-dashboard\assets\mosquitto-robot.conf" -v
   ```
5. **Start Dashboard / MQTT Watcher** (from `group3-power-node\`):
   ```powershell
   .\robot.ps1 dash    # Laptop dashboard (or .\robot.ps1 phone for phone remote)
   .\robot.ps1 watch   # Live MQTT topic viewer on robot/#
   ```

---

## 5. Remaining Bench Tests to Fill In [spec-sheet-group3.md](spec-sheet-group3.md)

Complete these in order and write the measured numbers into [spec-sheet-group3.md](spec-sheet-group3.md):

1. **`SYS-7` (CAN Termination):** Record power-off multimeter Ohms across `CANH–CANL` (`~60 Ω`).
2. **`PWR-6` (5 V Rail Under Load):** Measure `+5V` at `J4`/`J5` with **no load** (`5.076 V`) and with a **`~2 A` dummy load** (e.g. two `4.7 Ω 10 W` resistors in parallel = `2.35 Ω`) → confirm `4.75–5.25 V`.
3. **`PWR-7` (ADC Calibration at 3 Voltages):** Feed 3 voltages into `3S TAP` (e.g., `10.2 V`, `11.1 V`, `12.4 V`) + check `5 V` rail; compare `robot/power/telemetry` against your multimeter → confirm `< 5%` error. *(If off, update `ROBOT_PACK_DIV_RATIO_X10000` / `ROBOT_RAIL_DIV_RATIO_X10000` in `menuconfig`.)*
4. **`PWR-9` (Remote Drive + Wi-Fi Cutoff `< 500 ms`):**
   * Click **Manual** on dashboard and hold arrow keys → confirm `DRIVE_CMD mode=1` prints on `can_stub` and the robot moves on the dashboard!
   * While holding forward, **turn off laptop Wi-Fi / hotspot** → confirm `can_stub` logs `DRIVE_CMD mode=0` within **`< 500 ms`** (repeat `n = 10` runs).
5. **`PWR-11` (ODOM, Full Scan, Dropped Frame, Offline `< 1 s`):**
   * Click **Scan** on dashboard → `can_stub` sends 120 `SCAN_DATA` + `SCAN_END` + `ROOM` → confirm `4000 × 3000 mm` room draws live on dashboard!
   * In `can_stub` serial monitor, type **`drop`** then click **Scan** → confirm incomplete scan is **dropped** (not published to map).
   * Type **`lidar off`** → dashboard marks Lidar **`offline` within `< 1 s`**. Type **`lidar on`** to restore.
   * Type **`odom off`** → dashboard marks Drive **`offline` within `< 1 s`** and `can_stub` prints **`*** STOP reason=5 ***`**. Type **`odom on`** to restore.
6. **`PWR-10` & `CAO-P-1..3` (Stop Button Timing):**
   * With `SW2` connected to `J_SW2` (and CAN bus working so `on_tx_done` fires), capture `CAO,<case>,<us>` lines from `robot_node` UART:
     * **10+ presses** right after reset (`first_after_reset`)
     * **10+ presses** during telemetry spaced `≥ 10 s` apart (`during_telemetry`)
   * Run `python ../.claude/skills/robot-cao/scripts/cao_stats.py stats logs/cao_log.txt` and `amdahl` / `budget` per [README.md](../README.md#10-cao-part-cao-p-the-stop-path).
   * *(Optional comparison: toggle `CONFIG_ROBOT_STOP_PATH_ISR_TX=y` for Design A vs Design B.)*
7. **`PWR-1` & `SYS-8` (Final Joining with Packs, Fuse & Switch):**
   * Connect **3S motor pack** (`3S BMS → F1 Motor Fuse 5–10 A → SW1 ≥ 10 A Switch → Group 1 VM + 3S TAP`) and **2S logic pack** (`2S BMS → F2 5 A Fuse → LM2596 → 5V IN`).
   * Unplug USB, install **`JP1` shunt cap**, and verify full robot runs untethered on battery alone (`SYS-8`).
   * Bring a **spare `F1` fuse** and **charged packs** on demo day!
