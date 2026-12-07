# Group 3 As-Built Wiring Blueprint & BOM (KiCad 8/9/10 Project — Rev 3.1-AS-BUILT)

**KiCad 8/9/10 Project Files (Updated for your exact `6 × 8 cm` perfboard & 30-pin ESP32 — no LED, no J6, using on-board WCMCU-230 120 Ω):**
- [docs/kicad/group3_power_node.kicad_pro](kicad/group3_power_node.kicad_pro) — KiCad project file (open directly in KiCad 8/9/10)
- [docs/kicad/group3_power_node.kicad_sch](kicad/group3_power_node.kicad_sch) — KiCad schematic (`A3` landscape, **0 ERC errors, 0 ERC warnings** in KiCad 10.0)
- [docs/kicad/Group3.kicad_sym](kicad/Group3.kicad_sym) & [docs/kicad/sym-lib-table](kicad/sym-lib-table) — Project-local KiCad symbol library (loaded automatically via `${KIPRJMOD}`)
- [docs/kicad/group3_power_node.pdf](kicad/group3_power_node.pdf) — Exported A3 landscape schematic PDF
- [docs/kicad/make_kicad_sch.py](kicad/make_kicad_sch.py) — Reproducible schematic & library generator

**Perfboard Build Maps (`6 × 8 cm`, `27 × 22` holes):**
- Step 1 (30-Pin ESP32 placement): [perfboard-27x22-esp32-30pin.png](perfboard-27x22-esp32-30pin.png)
- Step 2 (Row R10 Star GND Bus): [make_step2_gnd_map.py](make_step2_gnd_map.py)
- Step 3 (As-built ADC dividers): [perfboard-step3-adc-solderview.png](perfboard-step3-adc-solderview.png)
- Step 4 (LED R5, Stop R7, 4-pin CAN header): [perfboard-step4-can-stop-led.png](perfboard-step4-can-stop-led.png)

Regenerate & re-plot to PDF (`python docs/kicad/make_kicad_sch.py` + `kicad-cli sch export pdf`) once final measured fuse ratings (`F1`, `F2`), exact connector types, and multimeter-measured divider ratios (`PWR-7`) are finalized on hardware before the Friday 4 December freeze.

---

## 1. Split-Power Chain Order (`PWR-1`, `PWR-6`, `SYS-6`, `SYS-8`)

Group 3 uses a **dual-pack split-power architecture** with a **joined common star ground (`SYS-8`, Row R10 bus on the `6 × 8 cm` perfboard)** so heavy motor startup/stall currents never sag or brown out the ESP32s, Wi-Fi link, or LDS02RR lidar:

```
PACK 1 — MOTOR POWER (3S 18650, 12.6 V max < 13.5 V TB6612FNG limit; 16–18 AWG)
BT1: 3S 18650 Pack (high-current holder/pack)
  └─▶ U1: 3S BMS Protection Board (>= 10–20 A common-port; B+, B2, B1, B- -> P+, P-)
        └─▶ F1: Motor Fuse (positive lead, rating from SYS-10)
              └─▶ SW1: SPST Rocker/Toggle Switch (>= 10 A DC, after fuse, PWR-1)
                    └─▶ J1: J_MOT_OUT (XT30 Female: +V, MOT_PACK_NEG)
                          ║  (mates with J2 XT30-M, OR unplug J1 and plug 12 V bench supply into J2)
                    ┌─▶ J2: J_MOT_IN (XT30 Male labeled Motor Power Input, SYS-6)
                    ├─▶ Input Bulk & Decoupling: C4 (470 µF 25 V) + C5 (100 nF) across +V_PACK / GND
                    ├─▶ J3: J_MOT (XT30 Female: +V_PACK -> Group 1 TB6612FNG VM, GND)
                    └─▶ Pack ADC Divider: R1=100k / (R2a=10k + R2b=10k = 20k) [+ C1=100nF rec.] -> U3 L4 (D34/ADC1_CH6)

PACK 2 — 5 V LOGIC & LIDAR POWER (2S 18650, 8.4 V max / 7.4 V nom; isolated from motor sag)
BT2: 2S 18650 Pack (high-current holder/pack)
  └─▶ U5: 2S BMS Protection Board (>= 5–10 A common-port; B+, B1, B- -> P+, P-)
        └─▶ F2: Logic/Lidar Fuse (5 A, positive lead)
              └─▶ SW3: SPST Rocker/Toggle Switch (>= 5 A DC, after fuse)
                    └─▶ J8: J_2S_OUT (Deans T-Plug Female: +V, LOGIC_PACK_NEG)
                          ║  (mates with J9 T-Plug-M, OR plug 7.4–12 V bench supply into J9)
                    ┌─▶ J9: J_2S_IN (Deans T-Plug Male, +V_2S / GND joined to Row R10 star GND)
                    ├─▶ Input Bulk & Decoupling: C8 (470 µF 16 V) + C9 (100 nF) across +V_2S / GND
                    └─▶ U2: LM2596 3 A Step-Down Buck (43 × 21 mm; set 5.05 V unloaded, PWR-6)
                          ├─▶ Output Bulk & Decoupling: C6 (470 µF 16 V) + C7 (100 nF) across +5V / GND
                          ├─▶ J4: J_5V_G1 (JST-XH-M header: Group 1 Drive ESP32 5V pin, GND)
                          ├─▶ J5: J_5V_G2 (JST-XH-M header, 22 AWG 3 A: Group 2 J1 -> LDS02RR + Nucleo E5V via G2 W1)
                          ├─▶ JP1: 5V_RAIL_EN jumper -> U3 L15 (30-pin ESP32 VIN / 5V pin)
                          └─▶ Rail ADC Divider: (R3a=10k + R3b=2k = 12k) / R4=10k [+ C2=100nF rec.] -> U3 L5 (D35/ADC1_CH7)
```

> **Safety & As-Built Hardware Rules (Spec Section 9):**
> - **Remove `JP1` before connecting USB** to the Robot Node ESP32. Never power any ESP32 or Nucleo from the 5 V rail and USB simultaneously.
> - **LM2596 Buck (`U2`, `PWR-6`):** Pre-set `U2` to **`5.05 V` unloaded** before wiring it to the 5 V rail, lock the brass trimpot with glue/nail polish, and test it under full `~1.5–2 A` load (check voltage stays within **`4.75–5.25 V`** and add a small heatsink if hot). **NEVER use an `XL6019` Boost converter!**
> - **Star Ground (`SYS-8`):** Row R10 bare-copper bus on the `6 × 8 cm` perfboard joins `J2-2` (3S motor ground), `J9-2` (2S logic ground), `U2` (`LM2596` `IN-`/`OUT-`), `U3` (`L14` & `R14` GND), `J11-2` (CAN GND), and all divider/LED/stop-button grounds.
> - **Standalone Bench Rule (`SYS-6`):** Feed `12 V` into `J2` AND `7.4–12 V` into `J9` (or Y-cable from a single `12 V` lab supply). Remove `JP1` whenever USB is connected. Without `12 V` on `J2`, `ADC_PACK = 0 V` latches `RC_POWER_CRITICAL` after `0.60 s` and locks the node in `STOPPED` mode.

---

## 2. Verified 30-Pin DOIT ESP32 DevKit V1 Pinout (`U3` — As-Built)

Matches your physical **30-pin DOIT ESP32 DevKit V1** (15 pins per side: `L1..L15` antenna→USB on the left/top row, `R1..R15` antenna→USB on the right/bottom row) and [perfboard-27x22-esp32-30pin.png](perfboard-27x22-esp32-30pin.png). **Only these 9 pins are wired (status LED omitted); all other 21 pins stay open:**

| Signal | ESP32 Silkscreen | 30-Pin Header Pin | Perfboard Hole (Top View) | Connected To | Notes |
|---|---|---|---|---|---|
| `VIN (5V)` | `VIN` | **`L15`** | `(Col 2, R11)` | `+5V` rail via `JP1` (`5V_RAIL_EN`) | **Remove `JP1` whenever USB is plugged in!** |
| `GND` | `GND` | **`L14`** | `(Col 3, R11)` | Row R10 Star GND bus (`SYS-8`) | 1-hole bridge to `(Col 3, R10)` |
| `STOP_BTN` | `D27` (`GPIO27`) | **`L10`** | `(Col 7, R11)` | `SW2` momentary NO button to `GND` + `R7` (`10 kΩ` to `3V3`) | Required for `PWR-3`, `PWR-10`, `CAO-P-1..3` |
| `ADC_RAIL5` | `D35` (`ADC1_CH7`) | **`L5`** | `(Col 12, R11)` | `R3a` (`10 kΩ`) + `R3b` (`2 kΩ`) / `R4` (`10 kΩ`) [+ `C2` `100 nF` rec.] | `k = 10/22 = 0.4545` (`5.00 V → 2.27 V`); set `4545` or measured in `menuconfig` |
| `ADC_PACK` | `D34` (`ADC1_CH6`) | **`L4`** | `(Col 13, R11)` | `R1` (`100 kΩ`) / (`R2a` `10 kΩ` + `R2b` `10 kΩ`) [+ `C1` `100 nF` rec.] | `k = 20/120 = 0.1667` (`12.6 V → 2.10 V`); set `1667` or measured in `menuconfig` |
| `3V3` | `3V3` | **`R15`** | `(Col 2, R21)` | `J11-1` (`WCMCU-230` `3V3`) + `R7` (`10 kΩ` pull-up) | 3.3 V logic supply (never tie to Group 1/2 `3.3 V`) |
| `GND` | `GND` | **`R14`** | `(Col 3, R21)` | Row R10 Star GND bus (`SYS-8`) | Insulated wire to `(Col 3, R10)` (use `R20` if narrow 0.9" clone) |
| `CAN_TX` | `D21` (`TWAI_TX`) | **`R5`** | `(Col 12, R21)` | `J11-3` → `U4` `WCMCU-230` `CTX` (`D`) | 500 kbit/s CAN TX |
| `CAN_RX` | `D22` (`TWAI_RX`) | **`R2`** | `(Col 15, R21)` | `J11-4` → `U4` `WCMCU-230` `CRX` (`R`) | 500 kbit/s CAN RX |

---

## 3. Off-Board `WCMCU-230` (TI SN65HVD230) CAN Transceiver (`J11` → `U4`)

On the `6 × 8 cm` perfboard, **`J11`** (4-pin male header at **Row R21, Cols 20..23**) connects via a 4-wire Dupont cable to the off-board **`WCMCU-230`** module:

| Perfboard `J11` Pin | Perfboard Hole | Signal | Connects To `WCMCU-230` (`U4`) | Notes |
|---|---|---|---|---|
| Pin 1 | `(Col 20, R21)` | `3V3` | `3V3` / `VCC` (Pin 3) | **3.3 V ONLY** (never 5 V; abs max 4.0 V) |
| Pin 2 | `(Col 21, R21)` | `GND` | `GND` (Pin 2) | Tied to Row R10 Star GND bus |
| Pin 3 | `(Col 22, R21)` | `CTX` (`CAN_TX`) | `CTX` / `D` (Pin 1) | From ESP32 `D21` (`R5`) |
| Pin 4 | `(Col 23, R21)` | `CRX` (`CAN_RX`) | `CRX` / `R` (Pin 4) | To ESP32 `D22` (`R2`) |

> **CAN Bus Termination (`SYS-7`):**
> - The `WCMCU-230` breakout ships with an **on-board SMD `120 Ω` resistor** across `CANH–CANL` and `Rs` tied to `GND` via `10 kΩ`.
> - **Keep that SMD `120 Ω` resistor** if Group 3 sits at a physical end of the CAN bus (`Group 1 [120 Ω] — [T-drop Group 2, no 120 Ω] — Group 3 [WCMCU-230 120 Ω]`), and omit external `JP2 + R6`. Verify `R(CANH, CANL) ≈ 60 Ω` with power OFF!

---

## 4. Labeled Connectors (`SYS-6`, `SYS-7`)

| Ref | Label | Type & Gender | Pins | Notes |
|---|---|---|---|---|
| `J1` | `J_MOT_OUT` | **XT30 Female** (12.6 V live) | `1: +`, `2: - (MOT_PACK_NEG)` | 3S motor pack output (after `U1 → F1 → SW1`) |
| `J2` | `J_MOT_IN` | **XT30 Male** (12.6 V input) | `1: +V_PACK`, `2: GND` | Motor power input (mates with `J1` or 12 V bench supply) |
| `J3` | `J_MOT` | **XT30 Female** (12.6 V out) | `1: +V_PACK`, `2: GND` | Unregulated 3S pack voltage to Group 1 TB6612FNG `VM` |
| `J8` | `J_2S_OUT` | **Deans T-Plug Female** (8.4 V live) | `1: +`, `2: - (LOGIC_PACK_NEG)` | 2S logic pack output (after `U5 → F2 → SW3`) |
| `J9` | `J_2S_IN` | **Deans T-Plug Male** (8.4 V input) | `1: +V_2S`, `2: GND` | `LM2596` buck input (mates with `J8` or 7.4–12 V bench supply) |
| `J4` | `J_5V_G1` | **JST-XH 2-pin Male** (5 V) | `1: +5V`, `2: GND` | 5 V rail to Group 1 Drive ESP32 `5V` pin |
| `J5` | `J_5V_G2` | **JST-XH 2-pin Male**, 22 AWG (5 V) | `1: +5V`, `2: GND` | 5 V rail to Group 2 `J1` (LDS02RR + Nucleo `E5V`); test `PWR-6` on `J4`/`J5` |
| `J11` | `J_CAN_MOD` | **1×4 Male Pin Header** (Perfboard) | `1: 3V3, 2: GND, 3: CTX, 4: CRX` | Connects perfboard to off-board `WCMCU-230` (on-board `120 Ω` termination kept) |
| `J7` / `J10` | `J_CAN_1` / `J_CAN_2` | **JST-XH 3-pin Male** | `1: CANH`, `2: CANL`, `3: GND` | Robot CAN bus & `can_stub` port (`J10` optional) |

---

## 5. Complete As-Built Bill of Materials (BOM — Rev 3.1)

| Ref | Part / Value | Qty | Purpose |
|---|---|---:|---|
| `BT1`, `U1` | **3S 18650 Pack** (12.6 V max) + **3S BMS** (≥ 10–20 A) | 1 set | Dedicated motor pack (`< 13.5 V` TB6612FNG limit, `PWR-1`) |
| `F1` | **Motor Fuse** (`5–10 A` from `SYS-10`) + fuse clip/spades + spare | 1 (+spare) | Mandatory positive-lead fuse before `SW1` (`PWR-1`) |
| `SW1` | **SPST Rocker/Toggle Switch** (`≥ 10 A` DC) | 1 | Mandatory motor power switch after `F1` (`PWR-1`) |
| `BT2`, `U5` | **2S 18650 Pack** (8.4 V max) + **2S BMS** (≥ 5–10 A) | 1 set | Dedicated 5 V logic & lidar pack (zero motor sag) |
| `F2` | **`5 A` Fuse** + clip/holder (or `5 A` PTC) | 1 (+spare) | Positive-lead overcurrent protection before `J8` |
| `SW3` | **SPST Switch** (`≥ 5 A` DC — optional if unplugging `J8/J9`) | 0–1 | Optional 2S power switch after `F2` |
| `U2` | **`LM2596` 3 A Step-Down Buck Module** (`43 × 21 mm`) | 1 | Steps 2S (`6.6–8.4 V`) → **`5.05 V` unloaded** (`PWR-6`) |
| `U3` | **30-Pin DOIT ESP32 DevKit V1** (2× 15-pin female headers) | 1 | Group 3 Robot Node (`Core 0`: Wi-Fi/MQTT, `Core 1`: CAN/control/stop/ADC) |
| `U4` | **Off-Board `WCMCU-230`** (TI SN65HVD230 3.3 V CAN, built-in `120 Ω`) | 1 | 500 kbit/s CAN transceiver via 4-pin header `J11` (no external `JP2`/`R6`) |
| `R1`, `R2a`, `R2b` | **`100 kΩ`**, **`10 kΩ`**, **`10 kΩ`** (1/4 W) | 1, 2 | Pack ADC divider: `100k / (10k+10k)` → `k = 0.1667` (`D34`) |
| `R3a`, `R3b`, `R4` | **`10 kΩ`**, **`2 kΩ`**, **`10 kΩ`** (1/4 W) | 1, 1, 1 | 5 V Rail ADC divider: `(10k+2k) / 10k` → `k = 0.4545` (`D35`) |
| `R7`, `SW2` | **`10 kΩ`** + **Momentary NO Pushbutton** | 1 ea | Mandatory hardware emergency stop (`D27`, `PWR-3`, `PWR-10`, `CAO-P`) |
| `C4`, `C6`, `C8` | **`470 µF 25 V`** (×1), **`470 µF 16 V`** (×2) electrolytic | 3 | Bulk decoupling on `+V_PACK`, `+5V`, `+V_2S` |
| `C1, C2` (+`C5,C7,C9`) | **`100 nF` (0.1 µF)** ceramic capacitors | 2–5 | Recommended anti-aliasing at `D34`/`D35` (`README` Sec. 4) & rail bypass |
| `JP1` | **2-pin 2.54 mm Header + Shunt** (`5V_RAIL_EN`) | 1 | Disconnects `5V` from ESP32 `VIN` whenever USB is plugged in |
| Perfboard | **`6 × 8 cm` Double-Sided Perfboard (`27 × 22` holes)** | 1 | Permanent soldered board for Group 3 |

*(Omitted per as-built decision: `D1` + `R5` status LED, `J6` AUX 5 V header, and external `JP2` + `R6` since `WCMCU-230` already includes on-board `120 Ω` termination.)*

---

## 6. Pre-Power Bring-Up Checklist
- [ ] Verify continuity across all `GND` points along Row R10 (`J2-2`, `J9-2`, `LM2596 IN-/OUT-`, ESP32 `L14`/`R14`, `J11-2`, dividers, `SW2`, `D1`) and **NO short** between `+V_PACK`/`GND`, `+V_2S`/`GND`, `+5V`/`GND`, or `+3V3`/`GND`.
- [ ] Confirm positive-lead order on packs: `BMS P+ → Fuse → SPST Switch → Output`.
- [ ] Pre-set **`LM2596` (`U2`) to `5.05 V` unloaded** BEFORE wiring it to `+5V` / `JP1` / ESP32!
- [ ] Keep **`JP1` REMOVED** and ESP32 unplugged during first power check: verify `D34` socket reads **`≤ 2.15 V`** (with 3S pack) and `D35` socket reads **`~2.27 V`** (with 5 V rail) — **NEVER > 3.3 V!**
- [ ] Measure real divider ratios with a multimeter and enter `ROBOT_PACK_DIV_RATIO_X10000` (nom `1667`) and `ROBOT_RAIL_DIV_RATIO_X10000` (nom `4545`) in `idf.py menuconfig` (`PWR-7`).
- [ ] Confirm power-off CAN resistance `R(CANH, CANL) ≈ 60 Ω` when joined to the robot bus (`SYS-7`).
