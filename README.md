# Room-Mapping Robot

A multi-node autonomous/teleoperated **room-mapping robot** built across three embedded subsystems connected over a **500 kbit/s CAN bus**, paired with a **Wi-Fi / MQTT web dashboard** that drives the robot, renders 2D lidar wall maps in real time, and measures room **length and width**.

Developed as an integrated 2026 capstone covering **Embedded Systems (ES)**, **Digital Signal Processing (DSP)**, and **Computer Architecture & Organization (CAO)**.

> Full project specification: [`docs/project-2026-overview.pdf`](docs/project-2026-overview.pdf)

---

## System Architecture

```mermaid
flowchart LR
    subgraph Robot["Robot (500 kbit/s CAN Bus)"]
        G1["Group 1 · Drive & Odometry<br/>ESP32 + TB6612FNG + 2× JGB37-520<br/>Wheel PID (10 ms), Encoders, ODOM"]
        G2["Group 2 · Lidar & Measurement<br/>STM32 Nucleo-F446RE + LDS02RR<br/>300 RPM PI, DMA UART, Scans & Room Size"]
        G3["Group 3 · Robot Node<br/>ESP32 Dual-Core<br/>Modes, Hardware E-Stop, ADC/DSP, MQTT Bridge"]
        PWR["Group 3 · Power<br/>18650 Pack, BMS, Fuse, Switch, 5 V Buck Rail"]
        G1 <-- "CAN 500 kbit/s" --> G3
        G2 <-- "CAN 500 kbit/s" --> G3
        PWR -. "Power" .-> G1 & G2 & G3
    end
    G3 <-. "Wi-Fi · MQTT (QoS 0/1, LWT)" .-> Broker["Mosquitto MQTT Broker<br/>(Dashboard Laptop)"]
    Broker <--> Dash["Group 3 · Laptop & Phone Dashboard<br/>Live 2D Map, Teleop Remote, Telemetry"]
```

### Hardware & Dashboard Previews

| Group 2 · Lidar Interface PCB (Rev D) | Group 3 · Power & Robot Node PCB | Group 3 · Dashboard 2D Room Map |
| :---: | :---: | :---: |
| ![Group 2 Lidar Interface PCB](group2-lidar/pcb/preview/pcb-iso-3d.png) | ![Group 3 Power Node PCB](group3-power-node/docs/kicad/group3_pcb_iso_3d.png) | ![Dashboard Map Preview](group3-power-node/logs/map-20261125-152304.png) |

---

## Subsystems

| Group | Subsystem | Hardware & Stack | Highlights | Folder & Docs |
|---|---|---|---|---|
| **1** | **Drive & Odometry** | ESP32 DevKitC, TB6612FNG, 2× JGB37-520 Hall-encoder gearmotors, SN65HVD230 | 10 ms wheel-speed PID, x4 PCNT quadrature odometry (`ODOM` @ 50 ms), 300 ms command timeout & `STOP` latch, DSP-D speed decimator, CAO-D float vs. double timing *(firmware on branch `g1/drive-node-firmware`)* | [`group1-drive/`](group1-drive/) · [Guide](group1-drive/README.md) |
| **2** | **Lidar & Measurement** | STM32 Nucleo-F446RE (180 MHz, FreeRTOS / CMSIS-RTOS2), LDS02RR 360° lidar, custom 2-layer KiCad interface PCB | 300 RPM PI motor control (10 kHz PWM), circular-DMA UART RX with XV-11 checksum, 120-frame `SCAN_DATA` + `SCAN_END` + `ROOM` burst, circular cross-correlation turn angle (DSP-L), DWT interrupt-vs-DMA profiling (CAO-L) | [`group2-lidar/`](group2-lidar/) · [Guide](group2-lidar/README.md) · [PCB](group2-lidar/pcb/README.md) · [Schematic PDF](group2-lidar/schematic/schematic-diagram-G2/Schematic-Group2.pdf) |
| **3** | **Power, Robot Node & Dashboard** | ESP32 DevKitC (ESP-IDF v6.1), 18650 pack + BMS/fuse/switch + 5 V buck rail, KiCad PCB, Python + Web Dashboard | Core-isolated dual-core FreeRTOS design (stop/CAN on Core 1, Wi-Fi/MQTT on Core 0), 57-tap float32 Kaiser FIR battery filter (DSP-P), hardware E-stop latency profiling (CAO-P), real-time browser + phone dashboard with `.jsonl` map replay | [`group3-power-node/`](group3-power-node/) · [Guide](group3-power-node/README.md) · [Firmware](group3-power-node/robot_node/README.md) · [Dashboard](group3-power-node/dashboard/README.md) |

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/Yhan-ux/room-mapping-robot.git
cd room-mapping-robot
```

> On Windows with ESP-IDF, use a short path without spaces (e.g., `D:\room-mapping-robot`).

### 2. Try the Dashboard Immediately (No Hardware Required)

Replay a recorded multi-scan room map locally in your browser without a broker or robot:

```bash
cd group3-power-node/dashboard
pip install -r requirements.txt
python dashboard.py --no-mqtt --load ../logs/room-5200x2400.jsonl
```

Or run the dashboard test suite (35 unit tests):

```bash
python -m unittest -v
```

### 3. Run the Robot Node Pure-C Host Tests (No Hardware Required)

```bash
cd group3-power-node/robot_node
gcc -Wall -Wextra -Werror -Wdouble-promotion -Imain test_host/test_robot_node.c main/node_logic.c main/scan_asm.c main/power_dsp.c -lm -o test_robot_node
./test_robot_node
```

### 4. Build & Flash Firmware

Full tool installation instructions (Git, Python, ESP-IDF v6.1, STM32CubeMX, STM32CubeIDE, Mosquitto) are in [`docs/SETUP.md`](docs/SETUP.md).

- **Group 2 (STM32 Nucleo-F446RE):** Import `group2-lidar/lidar_f446` into STM32CubeIDE (*untick "Copy projects into workspace"*), build, and flash over ST-LINK. See [`group2-lidar/docs/CUBEMX_SETUP.md`](group2-lidar/docs/CUBEMX_SETUP.md).
- **Group 3 (ESP32 Robot Node & CAN Stub):**
  ```bash
  cd group3-power-node/robot_node
  idf.py set-target esp32
  idf.py menuconfig   # Configure Wi-Fi SSID, password, broker URI, and ADC divider ratios
  idf.py build flash monitor
  ```
- **Stub Testing (Standalone Subsystem Verification):**
  - **CAN stub:** `group3-power-node/can_stub/` (ESP-IDF firmware for a spare ESP32 + SN65HVD230)
  - **MQTT stub:** `python tools/mqtt_stub.py --play robot` (simulates the robot node) or `--play remote` (simulates the dashboard)

---

## Interface Contract

All three subsystems communicate using a strict CAN + MQTT contract (specification Section 4). Full codec and timing rules live in [`.claude/skills/robot-contract/SKILL.md`](.claude/skills/robot-contract/SKILL.md).

### CAN Bus (`500 kbit/s`, 11-bit standard IDs, little-endian)

| ID | Frame | Sender | Rate / Trigger | Payload |
|---|---|---|---|---|
| `0x010` | `STOP` | Robot node (G3) | Event | `0`: reason (`1` button, `2` remote, `3` battery critical, `4` wall ahead, `5` node silent) |
| `0x100` | `DRIVE_CMD` | Robot node (G3) | 100 ms | `0`: mode (`0` hold, `1` wheel speeds, `2` move, `3` turn); `1`: seq; `2–3`: a (`int16`); `4–5`: b (`int16`) |
| `0x180` | `ODOM` | Drive (G1) | 50 ms | `0–1`: x (mm); `2–3`: y (mm); `4–5`: heading (`0.01°`); `6`: state; `7`: seq |
| `0x200` | `SCAN_CMD` | Robot node (G3) | Event | `0`: scan seq |
| `0x280` | `LIDAR_STATUS` | Lidar F446 (G2) | 100 ms | `0–1`: speed (`0.1 RPM`); `2–3`: front dist (mm); `4`: state; `5`: last scan seq |
| `0x300` | `POWER` | Robot node (G3) | 1000 ms | `0–1`: pack (mV); `2–3`: 5 V rail (mV); `4`: state (`0` ok, `1` low, `2` critical) |
| `0x340` | `SCAN_END` | Lidar F446 (G2) | After `SCAN_DATA` | `0`: seq; `1–2`: turn (`° CCW`); `3–4`: corr (`×0.0001`); `5–6`: `hc` (`0.01°` or `0x7FFF`) |
| `0x360` | `ROOM` | Lidar F446 (G2) | After `SCAN_END` | `0`: seq; `1–2`: length (mm); `3–4`: width (mm) |
| `0x380` | `SCAN_DATA` | Lidar F446 (G2) | On `SCAN_CMD` (120×) | `0`: seq; `1`: block `k` (`0..119`); `2–7`: readings `3k, 3k+1, 3k+2` (mm) |

### MQTT Topics (JSON payloads, 10 s keepalive)

Only the Group 3 robot node connects to the MQTT broker on the robot side (`SYS-4`):

- **Status (QoS 1, retained, LWT `offline`):** `robot/power/status`, `robot/drive/status`, `robot/lidar/status`, `robot/remote/status`
- **Telemetry & Mapping:** `robot/drive/odom` (200 ms), `robot/lidar/scan` (QoS 1, 360-point scan + held pose + room dimensions), `robot/power/telemetry` (1 s), `robot/mode` (retained)
- **Remote Control:** `robot/remote/drive` (100 ms while held), `robot/remote/cmd` (`manual` / `auto` / `scan` / `stop` / `start`, not retained)

Shared contract helpers:
- C header: [`.claude/skills/robot-contract/assets/robot_can.h`](.claude/skills/robot-contract/assets/robot_can.h)
- Python CAN codec: `python .claude/skills/robot-contract/scripts/robot_can.py --selftest`
- Map & room geometry reference: `python .claude/skills/robot-contract/scripts/scan_geometry.py --help`

---

## DSP & Computer Architecture Highlights

| Course | Group 1 (Drive) | Group 2 (Lidar) | Group 3 (Power / Node) |
|---|---|---|---|
| **DSP** | `DSP-D`: 1000 Hz → 100 Hz wheel-speed decimating LPF (`fc_stop ≤ 50 Hz`), matched against SciPy `lfilter` within `0.01 mm/s` | `DSP-L`: Turn angle between consecutive 360° scans via normalized circular cross-correlation in float32 on STM32F446 (matched to NumPy) | `DSP-P`: 100 Hz → 10 Hz 57-tap float32 Kaiser FIR battery/rail decimator (`0.0037 mV` max error vs. `lfilter`, `4.05×` noise SD reduction) + hysteresis state machine |
| **CAO** | `CAO-D`: ESP32 cycle count comparison of float32 (hardware FPU) vs. double (soft-float), per-core time budget & Amdahl's Law | `CAO-L`: Cortex-M4F DWT cycle counts comparing byte-interrupt vs. circular-DMA UART RX at 9,900 B/s, NVIC priorities & CPU budget | `CAO-P`: Stop-button-to-CAN-`STOP` latency (cold flash vs. warm cache, ISR vs. prio-24 task, IRAM placement), Core 0/Core 1 isolation from Wi-Fi |

---

## Repository Layout

```text
.
├── README.md                         Project overview (this file)
├── CONTRIBUTING.md                   Branching and pull-request workflow
├── docs/
│   ├── project-2026-overview.pdf     Full system specification (ES, DSP, CAO)
│   ├── SETUP.md                      Toolchain setup per group
│   └── datasheets/                   ESP32, TB6612FNG, STM32F446 RM0390, Nucleo UM1724, LDS02RR
├── tools/
│   └── mqtt_stub.py                  Standalone MQTT stub (robot or remote simulator)
├── group1-drive/                     Group 1 guide, PR guide (drive firmware on g1/drive-node-firmware)
├── group2-lidar/
│   ├── lidar_f446/                   STM32CubeIDE / FreeRTOS firmware for Nucleo-F446RE
│   ├── pcb/                          KiCad 10 2-layer interface board PCB, Gerbers & 3D previews
│   ├── schematic/                    KiCad schematic & exported PDF (Schematic-Group2.pdf)
│   ├── PPT/                          Final presentation deck (.pptx)
│   ├── docs/                         CubeMX setup guide, bring-up page, 3D robot sketch
│   └── tools/                        Serial stats logger
└── group3-power-node/
    ├── robot_node/                   ESP-IDF v6.1 firmware + pure-C host unit tests
    ├── can_stub/                     Standalone ESP-IDF CAN bench tester
    ├── dashboard/                    Python + Web live map & remote control (desktop & phone)
    ├── dsp/                          Kaiser FIR design script & exported coefficients
    ├── docs/                         KiCad PCB & schematic, BOM, wiring guides, spec sheet
    ├── logs/                         Recorded room scans (.jsonl), DSP captures & plots
    └── shortcuts/                    Windows one-click launch scripts
```

---

## Hardware & Safety Notes

- Use protected 18650 cells or a proper BMS protection board; charge only with a dedicated Li-ion charger and never unattended.
- Keep motor supply voltage under **13.5 V** (3S Li-ion max `12.6 V`) to protect the TB6612FNG driver.
- **Never power a microcontroller board from both the 5 V rail and USB at the same time** (on Nucleo-F446RE, switch `JP5` to `E5V` and remove `JP1` only when powered from the robot rail).
- Verify LDS02RR pinout and 3.3 V UART TX logic level with a multimeter before powering; do not open the lidar enclosure (contains a laser).
- Keep CAN bus `120 Ω` termination resistors at the two physical ends of the bus only (~`60 Ω` measured unpowered between `CANH` and `CANL`).

---

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the branching, commit, and pull-request conventions used across all three groups.
