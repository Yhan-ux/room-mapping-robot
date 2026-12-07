# Group 3 — Physical Build & Point-to-Point Wiring Guide (`Rev 2.1-FINAL`)

**Scope:** **Group 3 hardware only** (Power Distribution Board + Dual Battery Packs + ESP32 Robot Node + CAN Transceiver). Group 1 and Group 2 connect to our output sockets (`J3`, `J4`, `J5`, `J7/J10`) and build their own subsystems beyond them.

**Visual Reference Files (1:1 matching this guide):**
- KiCad 10 PCB (open and press **`Alt+3`** for interactive 3D view): [group3_power_node.kicad_pcb](kicad/group3_power_node.kicad_pcb)
- Top-down 3D board view: [group3_pcb_top_3d.png](kicad/group3_pcb_top_3d.png)
- Isometric 3D board view: [group3_pcb_iso_3d.png](kicad/group3_pcb_iso_3d.png)
- 1:1 printable 2D wiring/copper layout: [group3_pcb_layout.pdf](kicad/group3_pcb_layout.pdf)
- Full KiCad schematic PDF: [group3_power_node.pdf](kicad/group3_power_node.pdf)
- Detailed parts list & buying guide: [hardware-bom-group3.md](hardware-bom-group3.md)

---

## 0. Two Ways to Build the Board

| Build Method | Best For | Board Size |
|---|---|---|
| **Option A — `8 × 12 cm` Double-Sided Perfboard** *(Recommended for Saturday demo)* | Same-day hands-on soldering using local parts | `120 × 80 mm` (`2.54 mm` grid — matches our PCB **1:1**) |
| **Option B — Fabricated 2-Layer PCB** | Cleanest final build if fabrication time allows | `120 × 80 mm`, 2-layer, DRC-clean (`0` errors) |

> **Mechanical Interface (`SYS-10` — share with Group 1):**
> Board outline is **`120 × 80 mm`** with four **M3 (`Ø 3.2 mm`) mounting holes** inset `5 mm` from each corner (`(5, 5)`, `(115, 5)`, `(5, 75)`, `(115, 75)`), giving **`110 × 70 mm` center-to-center hole spacing**.

---

## 1. Phase 1 — Build the Two Off-Board Battery Packs (Safety First!)

We use **two separate battery packs** so motor startup/stall current spikes never brown out the ESP32s or RPLIDAR. Each pack uses a **different connector type** so they can never be swapped by accident.

> **Safety rules before touching cells:**
> - Remove rings/watches and keep metal tools away from cell terminals.
> - Measure each 18650 cell's voltage first: all cells in the same pack must be within **`0.05 V`** of each other before inserting into the holder.
> - **NEVER** short `B+` to `B-`. Solder the BMS wires **with the cells REMOVED** from the holder whenever possible, then insert the cells last.

### 1A. Pack 1 — `3S` Motors-Only Pack (`11.1 V` nom / `12.6 V` max, `XT30-F` output)

1. **Wire `BT1` (3S 18650 holder) → `U1` (3S 10 A–20 A common-port BMS):**
   - `B-` (`0 V`) → Negative end of Cell 1 (18 AWG Black)
   - `B1` (`~3.7–4.2 V`) → Junction between Cell 1 `+` and Cell 2 `-` (22 AWG)
   - `B2` (`~7.4–8.4 V`) → Junction between Cell 2 `+` and Cell 3 `-` (22 AWG)
   - `B+` (`~11.1–12.6 V`) → Positive end of Cell 3 (18 AWG Red)
2. **Verify tap voltages with a multimeter** (cells inserted, black probe on `B-`):
   - `B-` to `B1`: `3.5–4.2 V`
   - `B-` to `B2`: `7.0–8.4 V`
   - `B-` to `B+`: `10.5–12.6 V`
   - *If `P+` to `P-` reads `0 V`, briefly touch a `12.6 V` 3S charger to `P+`/`P-` for 1 second to wake the BMS.*
3. **Wire the positive protection chain (`P+` → `F1` → `SW1` → `J1`):**
   - `U1 P+` → **`F1` (`10 A` fuse)** using either an automotive blade fuse + two insulated female spade crimp terminals OR PCB glass-fuse clips (`16–18 AWG` Red).
   - `F1` output → **`SW1` (main motor switch, rated `≥ 10 A DC` — rocker or toggle, NOT a tiny slide switch!)** (`16–18 AWG` Red).
   - `SW1` output → **`J1` (`XT30-F` female, flat `+` side)** (`16–18 AWG` Red, heat-shrink soldered cup).
4. **Wire negative return:**
   - `U1 P-` → **`J1` (`XT30-F` female, chamfered `-` side)** (`16–18 AWG` Black, heat-shrink soldered cup).
5. **Confirm polarity:** Turn `SW1` ON and measure `J1` with multimeter: **`+10.5 V` to `+12.6 V`** (red probe on `+`, black on `-`). Turn `SW1` OFF.

### 1B. Pack 2 — `2S` Logic & Lidar Pack (`7.4 V` nom / `8.4 V` max, `Deans T-Plug-F` output)

1. **Wire `BT2` (2S 18650 holder) → `U5` (2S 5 A–10 A common-port BMS):**
   - `B-` (`0 V`) → Negative end of Cell 1 (18 AWG Black)
   - `BM` (`~3.7–4.2 V`) → Junction between Cell 1 `+` and Cell 2 `-` (22 AWG)
   - `B+` (`~7.4–8.4 V`) → Positive end of Cell 2 (18 AWG Red)
2. **Verify tap voltages** (black probe on `B-`): `BM ≈ 3.5–4.2 V`, `B+ ≈ 7.0–8.4 V`. Wake BMS with `8.4 V` charger if `P+`/`P-` reads `0 V`.
3. **Wire the positive protection chain (`P+` → `F2` → `SW3` → `J8`):**
   - `U5 P+` → **`F2` (`5 A` fuse or `5 A` PTC resettable fuse)** (`18 AWG` Red).
   - `F2` output → **`SW3` (logic power switch, rated `≥ 5 A DC`)** (`18 AWG` Red).
   - `SW3` output → **`J8` (`Deans T-Plug-F` female, horizontal bar `+`)** (`18 AWG` Red, heat-shrink).
4. **Wire negative return:**
   - `U5 P-` → **`J8` (`Deans T-Plug-F` female, vertical bar `-`)** (`18 AWG` Black, heat-shrink).
5. **Confirm polarity:** Turn `SW3` ON and verify **`+7.0 V` to `+8.4 V`** across `J8`. Turn `SW3` OFF.

---

## 2. Phase 2 — Pre-Set the XL4015 Buck Converter (`U2`) BEFORE Mounting!

> **CRITICAL:** Never power the board with an unadjusted buck converter — factory XL4015 modules often ship set to `~7–12 V`, which will destroy the ESP32s and RPLIDAR instantly. Also **NEVER** use an XL6019 **Boost** converter (boost modules cannot step `8.4 V` down to `5.0 V`).

1. Keep `U2` (`XL4015 5A Step-Down Buck`, or `Mini560 Pro 5V/5A`) **disconnected from the perfboard**.
2. Connect Pack 2 (`J8`) temporarily to `U2` `IN+` (Red) and `IN-` (Black). Turn `SW3` ON.
3. Clip your multimeter (DC Volts) across `U2` `OUT+` and `OUT-`.
4. Turn the brass trimmer screw slowly (usually **counter-clockwise** to lower voltage — it may take 10–15 turns before the voltage starts dropping) until the meter reads **`5.05 V`** unloaded.
5. Turn `SW3` OFF, disconnect Pack 2, and put a tiny drop of **nail polish or hot glue** on the brass screw so robot vibration cannot shift the voltage.

---

## 3. Phase 3 — Perfboard Component Layout (`8 × 12 cm`)

Follow [group3_pcb_top_3d.png](kicad/group3_pcb_top_3d.png) and [group3_pcb_layout.pdf](kicad/group3_pcb_layout.pdf) directly. Hold the `8 × 12 cm` perfboard horizontally (`12 cm` wide × `8 cm` tall):

```text
+-----------------------------------------------------------------------------+
| (H1) [J9 2S IN] [C8][C9]   [=== U2: XL4015 5A BUCK ===]   [C6][C7] [J4 G1]  |
|                            (IN+ / IN-          OUT+ / OUT-)        [J5 G2]  |
|                            [JP1] [R1][R2][C1]                      [J6 AUX] |
| [J2 3S IN]  [C4][C5]             [R3][R4][C2]             [C3][JP2]         |
|                            +-----------------------+                        |
| [J3 G1 VM]  [D1 LED]       |  U3: ESP32-DevKitC V4 |      [U4] [R6] [J7]   |
|             [R5 330R]      |  (2x 19-pin FEMALE    |     SN65  120R  CAN1   |
| (H3) [SW2]  [R7 10k]       |   headers — socketed!)|     HVD   (V)  [J10]   |
|                            +-----------------------+     230         CAN2   |
+-----------------------------------------------------------------------------+
```

### Key Mounting Rules (Do These First!)
1. **Socket BOTH modules — NEVER solder them directly to the perfboard:**
   - Solder two **1×19-pin female headers** spaced **`25.4 mm` (10 holes)** apart for **`U3` (ESP32-DevKitC V4)**. Leave the USB port hanging toward the left (`J3`/`D1` side) with clearance for a Micro-USB cable.
   - Solder one **1×6-pin female header** for **`U4` (SN65HVD230 CAN transceiver)**.
   - **Keep `U3` and `U4` UNPLUGGED** until Phase 5 voltage tests pass!
2. **Mount `U2` (XL4015 Buck):** Use short M3 nylon standoffs + 18 AWG soldered jumpers into the four `IN+`, `IN-`, `OUT+`, `OUT-` pads (or male header/terminal posts).
3. **Check polarized parts BEFORE soldering:**
   - **Electrolytic capacitors (`C4 = 470 µF 25 V`, `C6 = 470 µF 16 V`, `C8 = 470 µF 16 V`):** Long lead = **`+`** (power rail), white/grey stripe with `-` markings = **`GND`**.
   - **Status LED (`D1`):** Long lead = **Anode (`+`)** → connects to `R5`; flat rim / short lead = **Cathode (`-`)** → connects to **`GND`**.
   - **Ceramic caps (`C1, C2, C3, C5, C7, C9 = 100 nF`), resistors (`R1–R7`), tactile button (`SW2`):** Non-polarized.
4. **Power input pigtails (`J2`, `J9`) and motor output (`J3`):**
   - Solder short `16–18 AWG` pigtails into the 2-pin `5.08 mm` screw terminals (`J9`, `J2`, `J3`):
     - `J9` ← mating **`Deans T-Plug-M`** (plugs into Pack 2 `J8`).
     - `J2` ← mating **`XT30-M`** (plugs into Pack 1 `J1`).
     - `J3` → **`XT30-F`** output socket (hands `11.1 V` motor power to Group 1 TB6612FNG `VM`).

---

## 4. Phase 4 — Complete Point-to-Point Wiring Table

Solder wires on the **bottom side** of the perfboard following this exact net-by-net checklist. Cross off each row as you solder and beep-test it with your multimeter in continuity mode.

### 4A. Star Ground Bus (`GND` — Wire This FIRST!)
Run a thick **`18 AWG` Black** spine across the bottom of the board (`SYS-8` common star ground — connects **both** Pack 1 and Pack 2 negatives together):

| Star GND Node | Connects To (Every Pin Below Joins Common `GND`) | Wire Gauge / Color |
|---|---|---|
| **Power & Caps** | `J9-2` (`2S IN-`), `C8-`, `C9-`, `U2 IN-`, `U2 OUT-`, `C6-`, `C7-`, `J2-2` (`3S IN-`), `J3-2` (`G1 VM-`), `C4-`, `C5-` | **18 AWG Black** (or thick tinned copper bus wire) |
| **5 V Outputs** | `J4-2` (`5V G1`), `J5-2` (`5V G2`), `J6-2` (`5V AUX`) | **20–22 AWG Black** |
| **ESP32 & CAN** | `U3 J2-14` (GND), `U3 J3-1` (GND), `U3 J3-7` (GND), `U4-2` (GND), `C3-2`, `J7-3` (CAN1 GND), `J10-3` (CAN2 GND) | **22 AWG Black** |
| **ADC, LED, Stop** | `R2-2`, `C1-2`, `R4-2`, `C2-2`, `D1-1` (Cathode `-`), `SW2-1` (top pair) | **22–24 AWG Black** |

### 4B. High-Current Power Rails (`+V_PACK`, `+V_2S`, `+5V`)

| Net | From | To | Wire Gauge / Color | Notes |
|---|---|---|---|---|
| **`+V_PACK`** (`11.1–12.6 V`) | `J2-1` (`3S IN+`) | `J3-1` (`G1 VM+`), `C4+` (`470 µF 25 V`), `C5-1` (`100 nF`) | **16–18 AWG Red** | Motors-only rail (max `4 A` peak) |
| **`+V_PACK` (sense tap)** | `C5-1` (`+V_PACK`) | `R1-1` (`100 kΩ 1%`) | **24 AWG Red/Orange** | High-impedance ADC sense only |
| **`+V_2S`** (`7.4–8.4 V`) | `J9-1` (`2S IN+`) | `C8+` (`470 µF 16 V`), `C9-1` (`100 nF`), `U2 IN+` | **18 AWG Orange/Red** | Logic battery feed to XL4015 |
| **`+5V`** (`5.05 V` reg.) | `U2 OUT+` | `C6+` (`470 µF 16 V`), `C7-1` (`100 nF`), `J4-1` (G1), `J5-1` (G2), `J6-1` (AUX) | **18 AWG Red** trunk → **22 AWG Red** to `J4/J5/J6` | Keep `J5` (`RPLIDAR + Pi`) wire short & `22 AWG` |
| **`+5V` (board tap)** | `U2 OUT+` | `JP1-1` (`5V_RAIL_EN` top pin) and `R3-1` (`22 kΩ 1%`) | **22 AWG Red** | `JP1` isolates ESP32 `5V` during USB flashing |
| **`U3_5V`** | `JP1-2` (`5V_RAIL_EN` bottom pin) | **`U3 J2-19`** (ESP32 `5V` pin — bottom-left pin near USB) | **22 AWG Red** | **Remove `JP1` shunt before plugging USB!** |

### 4C. Logic, Sensing, Stop Button, LED & CAN Bus (`24 AWG` Hookup Wire)

| Net | From | To | Color | Firmware Pin / Purpose |
|---|---|---|---|---|
| **`ADC_PACK`** | `R1-2` (`100 kΩ`) + `R2-1` (`20 kΩ`) + `C1-1` (`100 nF`) | **`U3 J2-5`** (`GPIO34 / ADC1_CH6`) | Yellow | `V_adc = V_pack / 6` (`2.10 V` @ `12.6 V`) |
| **`ADC_RAIL5`** | `R3-2` (`22 kΩ`) + `R4-1` (`18 kΩ`) + `C2-1` (`100 nF`) | **`U3 J2-6`** (`GPIO35 / ADC1_CH7`) | White | `V_adc = V_5v × 0.45` (`2.25 V` @ `5.0 V`) |
| **`+3V3`** | **`U3 J2-1`** (`3V3` pin) | `U4-3` (`3V3`), `C3-1` (`100 nF`), `R7-2` (`10 kΩ` pull-up) | Purple/Red | Powers CAN transceiver + Stop pull-up |
| **`STOP_BTN`** | `SW2-2` (bottom pair) + `R7-1` (`10 kΩ`) | **`U3 J2-11`** (`GPIO27`) | Blue | Active-LOW hardware emergency stop (`PWR-3`) |
| **`LED_DRIVE`** | **`U3 J2-9`** (`GPIO25`) | `R5-1` (`330 Ω`) | Green | Active-HIGH status LED (`PWR-10`) |
| **`LED_MID`** | `R5-2` (`330 Ω`) | `D1-2` (Anode `+`, long leg) | Green | `~4.5 mA` LED current |
| **`CAN_TX`** | **`U3 J3-6`** (`GPIO21`) | `U4-1` (`D` / `CTX`) | Orange | ESP32 TWAI TX |
| **`CAN_RX`** | **`U3 J3-3`** (`GPIO22`) | `U4-4` (`R` / `CRX`) | Brown | ESP32 TWAI RX |
| **`CANH`** | `U4-7` (`CANH`) | `JP2-1`, `J7-1`, `J10-1` | Yellow | Twist `CANH` + `CANL` pair on external cables |
| **`CANL`** | `U4-6` (`CANL`) | `R6-2` (`120 Ω`), `J7-2`, `J10-2` | Green | Twist `CANH` + `CANL` pair on external cables |
| **`CAN_TERM_MID`** | `JP2-2` | `R6-1` (`120 Ω`) | — | Install `JP2` jumper if Group 3 is at bus end |

### 4D. Verified ESP32-DevKitC V4 (38-Pin) Pin Quick-Check (`U3`)
Hold the ESP32 with the **Micro-USB port on the LEFT** and the **WROOM-32 antenna on the RIGHT** (matching [group3_pcb_top_3d.png](kicad/group3_pcb_top_3d.png)):
- **Top row (`J2`, left-to-right from USB = Pin 19 down to Pin 1):**
  - Pin 19 (`5V`, 1st from left) → `JP1-2`
  - Pin 14 (`GND`, 6th from left) → `GND`
  - Pin 11 (`GPIO27`, 9th from left) → `STOP_BTN` (`SW2`/`R7`)
  - Pin 9 (`GPIO25`, 11th from left) → `LED_DRIVE` (`R5`)
  - Pin 6 (`GPIO35`, 14th from left) → `ADC_RAIL5` (`R3`/`R4`/`C2`)
  - Pin 5 (`GPIO34`, 15th from left) → `ADC_PACK` (`R1`/`R2`/`C1`)
  - Pin 1 (`3V3`, rightmost pin) → `+3V3` (`U4`, `C3`, `R7`)
- **Bottom row (`J3`, left-to-right from USB = Pin 19 down to Pin 1):**
  - Pin 7 (`GND`, 13th from left) → `GND`
  - Pin 6 (`GPIO21`, 14th from left) → `CAN_TX` (`U4-1`)
  - Pin 3 (`GPIO22`, 17th from left) → `CAN_RX` (`U4-4`)
  - Pin 1 (`GND`, rightmost pin) → `GND`

---

## 5. Phase 5 — Smoke-Free First Power-Up & Bring-Up Checklist

**Keep `U3` (ESP32), `U4` (SN65HVD230), and `JP1` shunt REMOVED for Steps 1–5!**

1. **Unpowered short-circuit check (Multimeter Continuity / Ohms):**
   - Check resistance between **`+V_PACK` & `GND`**, **`+V_2S` & `GND`**, **`+5V` & `GND`**, and **`+3V3` & `GND`**.
   - None may read `0 Ω` (capacitors will briefly charge up and climb into `kΩ`). Fix any solder bridge before applying battery power!
2. **Test Pack 2 + 5 V rail (`JP1` OFF):**
   - Plug Pack 2 (`J8` → `J9`) and turn `SW3` ON.
   - Measure `+5V` at `J4-1`, `J5-1`, `J6-1`, and `JP1-1`: must read **`5.00–5.08 V`**.
   - Measure **`U3 J2-6` (`ADC_RAIL5` socket pin)** to `GND`: must read **`~2.25 V`** (`5.0 V × 18/40`). **NEVER `> 3.3 V`!**
3. **Test Pack 1 + Pack ADC divider:**
   - Plug Pack 1 (`J1` → `J2`) and turn `SW1` ON.
   - Measure `J3-1` (`G1 VM+`) to `J3-2` (`GND`): must read **`10.5–12.6 V`**.
   - Measure **`U3 J2-5` (`ADC_PACK` socket pin)** to `GND`: must read **`1.75–2.10 V`** (`V_pack / 6`). **NEVER `> 3.3 V`!**
4. **Verify `PWR-6` Buck Load Test (before connecting other groups):**
   - Connect a `2 A` test load (`~2.5 Ω` / `10 W` resistor or electronic load) across `J5` (`+5V`/`GND`) for `5 min`.
   - Confirm output stays **`4.85–5.10 V`** (`≥ 4.75 V` required by `PWR-6`) and XL4015 heatsink stays comfortable to touch.
5. **Verify CAN Termination (`JP2`):**
   - With power OFF, install `JP2` jumper and measure `CANH` (`J7-1`) to `CANL` (`J7-2`): must read **`~120 Ω`** alone, and **`~60 Ω`** once Group 1/2's far-end `120 Ω` terminator is plugged in.
6. **Install `U3` (ESP32) and `U4` (SN65HVD230):**
   - Turn **`SW1` and `SW3` OFF**!
   - Double-check orientation (ESP32 USB on LEFT; SN65HVD230 `3V3` at Pin 1 top), then seat both firmly into their female sockets.
7. **USB Flashing & `PWR-7` Calibration (with `JP1` REMOVED!):**
   - Keep `JP1` shunt **REMOVED** while USB is plugged into your laptop (`SW1` ON if calibrating pack voltage, `SW3` ON if calibrating 5 V rail).
   - Flash `robot_node` firmware, run `idf.py monitor`, and verify real-time `pack_v` and `rail5_v` match your handheld multimeter within **`±100 mV`** (adjust scale constants in `idf.py menuconfig` if needed).
8. **Hardware Stop & LED Test (`PWR-3` / `PWR-10`):**
   - Press `SW2` (Stop button): verify `GPIO27` reads `LOW`, firmware broadcasts CAN `0x100` Emergency Stop, and `D1` status LED switches state per `PWR-10`.
9. **Autonomous Battery Run (USB UNPLUGGED!):**
   - Unplug the Micro-USB cable from `U3`.
   - Install the **`JP1`** jumper shunt.
   - Turn `SW3` ON (ESP32 + CAN boot on `5 V` rail) and `SW1` ON (motor rail live). Confirm Wi-Fi/MQTT dashboard telemetry updates live!

---

## 6. Group 3 Interface Handoff (Strictly Our Scope Only)

Group 3 builds and tests up to these four output connectors on our board — Group 1 and Group 2 build everything downstream:

| Group 3 Connector | Type | Pinout | Hands Off To |
|---|---|---|---|
| **`J3` (`J_MOT_G1`)** | `XT30-F` pigtail from `J3` | `1: +V_PACK (11.1–12.6 V)`, `2: GND` | **Group 1** (TB6612FNG `VM` motor supply) |
| **`J4` (`J_5V_G1`)** | `JST-XH 2-pin` | `1: +5V`, `2: GND` | **Group 1** (ESP32 + encoders + TB6612 `VCC`) |
| **`J5` (`J_5V_G2`)** | `JST-XH 2-pin` (`22 AWG`) | `1: +5V`, `2: GND` | **Group 2** (RPLIDAR A1 + Pi/ESP32) |
| **`J7 / J10` (`J_CAN`)** | `JST-XH 3-pin` (×2 daisy-chain) | `1: CANH`, `2: CANL`, `3: GND` | **Group 1 & Group 2** (`500 kbps` CAN bus) |
