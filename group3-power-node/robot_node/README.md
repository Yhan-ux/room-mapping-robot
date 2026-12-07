# Group 3 Robot Node Firmware (`robot_node/`, ESP-IDF v6.1)

ESP32 firmware acting as the robot's sole Wi-Fi/MQTT bridge (`SYS-4`), CAN controller (`PWR-3`, `PWR-9`, `PWR-11`),
hardware emergency-stop transmitter (`PWR-10`, `CAO-P`), and calibrated battery/rail monitor (`PWR-2`, `PWR-7`, `DSP-P`).

## Architecture & Core Placement (`SYS-1`, `SYS-3`, `CAO-P-3`)

| Task | Core | Prio | Trigger / Period | Deadline | Role |
|---|---|---|---|---|---|
| `stop_path` | 1 | 24 (or ISR) | GPIO27 falling-edge ISR | **Hard** (PWR-10) | Transmits CAN `STOP` reason 1; records CAO-P timestamps |
| `can_rx` | 1 | 21 | TWAI RX queue (160 deep) | Soft | Dispatches `ODOM`, `LIDAR_STATUS`, 120× `SCAN_DATA`, `SCAN_END`, `ROOM` |
| `control` | 1 | 20 | `xTaskDelayUntil` 100 ms | **Hard** 100 ms | Mode machine, `DRIVE_CMD`, 300 ms remote timeout, all `STOP` rules, `SCAN_CMD` |
| `power` | 1 | 15 | `gptimer` 100 Hz (10 ms) | Soft 10 ms | Calibrated ADC1 (GPIO34/35), 57-tap float32 FIR → 10 Hz, hysteresis, CAN `POWER` 1 Hz |
| `mqtt_pub` | 0 | 8 | Non-blocking `pub_q` | Soft | Publishes `odom`, `telemetry`, `status`, `mode`, and ~2 KB `scan` JSON; flushes CAO logs |
| `esp-mqtt` | 0 | default | Broker TCP socket | Soft | Subscribes to `robot/remote/#`, posts events to Core 1 `ctrl_evt_q` |
| Wi-Fi stack | 0 | 23 | ESP-IDF system | System | Isolated on Core 0 so Core 1 stop/control tasks never block behind Wi-Fi |

## Build, Configure & Flash (ESP-IDF v6.0 / v6.1 PowerShell)

On this Windows laptop (ESP-IDF v6.0 installed at `C:\esp\v6.0\esp-idf`):
```powershell
. 'C:\Espressif\tools\Microsoft.v6.0.PowerShell_profile.ps1'
cd C:\Users\KenCarlKate\Documents\room-mapping-robot\group3-power-node\robot_node
idf.py set-target esp32
idf.py menuconfig     # Set Wi-Fi SSID, password, broker URI, and measured divider ratios!
idf.py build
idf.py -p COMx flash monitor
```
*(If using a lab machine with ESP-IDF v6.1, source `Microsoft.v6.1.PowerShell_profile.ps1` instead.)*

> **Never commit `sdkconfig` or `sdkconfig.old`:** Wi-Fi credentials live only in `sdkconfig` (git-ignored).

## Running Bench Experiments

1. **DSP-P-1 verification (`compare_board.py`):**
   * Enable `Group 3 Robot Node Configuration -> Power ADC Calibration -> Log 100 Hz ADC pack samples as CSV` in `menuconfig`.
   * Capture serial output to `logs/dsp_board_log.csv` (115200 baud is plenty at 100 Hz).
   * Run: `python ../.claude/skills/robot-dsp/scripts/compare_board.py logs/dsp_board_log.csv --coef dsp/coef.json --tol 1 --skip 60 --plot logs/dsp_p_board_cmp.png`
2. **CAO-P stop-path measurements (`cao_stats.py`):**
   * Reset the board and press the stop button once (`CAO,first_after_reset,<us>`). Repeat ≥ 10 resets.
   * With telemetry running, press the stop button ≥ 10 times spaced ≥ 10 s apart (`CAO,during_telemetry,<us>` plus `split_handler`, `split_wake`, `split_send`).
   * Toggle `ROBOT_STOP_PATH_ISR_TX` (Design A vs Design B) and `ROBOT_STOP_PATH_IRAM` (OPT-11) in `menuconfig` to compare.
   * Run: `python ../.claude/skills/robot-cao/scripts/cao_stats.py stats logs/cao_stop.txt`

## Host Unit Tests (No Hardware Required)

The pure C core modules (`node_logic.c`, `scan_asm.c`, `power_dsp.c`, `robot_can.h`) compile and run directly on PC:

```powershell
gcc -Wall -Wextra -Werror -Wdouble-promotion -Imain test_host/test_robot_node.c main/node_logic.c main/scan_asm.c main/power_dsp.c -lm -o test_robot_node.exe
.\test_robot_node.exe
```
