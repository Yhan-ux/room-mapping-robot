# Group 3 — Detailed Hardware Components & Shopping Guide (Rev 2.1-FINAL)

Complete component reference matching the finalized wiring blueprint [group3_power_node.pdf](kicad/group3_power_node.pdf) (`Rev 2.1-FINAL`: split `3S` motor pack + `2S → 5 V buck` logic/lidar pack, joined star ground, and hardware stop button `SW2`).

---

## Important Hardware Decisions & Safety Warnings (Read Before Buying)

1. **Slide Switches (`SW1`, `SW3`) — Current Rating Matters!**
   - **Tiny breadboard / PCB mini slide switches** (e.g., `SS-12D00`, 3-pin mini slide switches rated `0.3–0.5 A`) are **NOT SAFE** for `SW1` or `SW3` — they will overheat, melt, or cause severe voltage drop under motor (`4–6 A` stall) or 2S logic (`1.6 A` peak) current!
   - **High-current power slide switches** are **OK** **only if** stamped/rated:
     - **`SW1` (3S motor pack):** **`≥ 10 A` DC** (or `≥ 10 A` AC-rated heavy power switch; carries `1 A` cruise / `4–6 A` dual-motor stall).
     - **`SW3` (2S logic/lidar pack):** **`≥ 5 A`** (carries `~0.9 A` avg / `~1.6 A` peak).
   - If your slide switch has no `≥ 5 A` / `≥ 10 A` rating stamped on it, use a proper heavy-duty rocker/toggle/power slide switch instead.
2. **Fuses (`F1`, `F2`) — Fuse Is Mandatory (`PWR-1`), Bulky Inline Holder Is NOT:**
   - **`F1` (positive lead of 3S pack) is mandatory** for `PWR-1` inspection and you must bring a **spare fuse** to the demo.
   - You do **not** need a bulky automotive inline wire fuse holder. Instead, use:
     - **Option 1 (cheapest & cleanest on perfboard):** **5×20 mm PCB fuse clips** (soldered directly to your perfboard; just snap a glass fuse in/out in 2 seconds).
     - **Option 2 (for automotive blade fuses):** Push **2× insulated female spade terminals** onto a standard ATC/ATO blade fuse (no holder needed, still quick-swappable).
     - **For `F2` (`5 A` on 2S logic pack):** Either a 5×20 mm PCB fuse clip + `5 A` fuse, **or** a **`5 A` resettable PTC polyfuse** (`≥ 16 V`).
   - *Never solder wires directly to the metal end-caps of a glass fuse* — soldering heat damages the fuse element and prevents swapping a blown fuse on demo day.
3. **5 V Buck Converter (`U2`) — Step-Down ONLY (NEVER `XL6019` Boost!):**
   - Use an **`XL4015` 5 A Step-Down (Buck) module** (dial to **`5.05 V` unloaded** and glue-lock the trimpot before connecting any board) **or** a **`Mini560 Pro` fixed `5 V / 5 A`** buck.
   - **NEVER use an `XL6019` Boost (Step-Up) converter** — boost modules cannot output a lower voltage than `2S` (`8.4 V`) and will pass `~8 V` straight into both ESP32s, the Nucleo, and the lidar, destroying them instantly.

---

## 1. Supplied by the Course (Verify — Do Not Buy Duplicates)

| Ref | Component | Qty | Detailed Description & Verification Check |
|---|---|---:|---|
| `U3` | **ESP32-DevKitC V4** (ESP32-WROOM-32) | 1 | Group 3 Robot Node microcontroller (dual-core 240 MHz, Wi-Fi/MQTT on Core 0, CAN/control/stop/ADC on Core 1). **Check:** confirm 38 pins (19/side); if 30-pin variant, wire by GPIO numbers (`34, 35, 27, 25, 21, 22`). |
| `U4` | **TI SN65HVD230** 3.3 V CAN Transceiver Module | 1 | Converts ESP32 TWAI logic (`GPIO21/22`) to differential `500 kbit/s` CAN (`CANH/CANL`). Runs on `3.3 V` (`U3 J2-1`, **never 5 V**). **Check:** inspect whether a `120 Ω` SMD resistor is pre-soldered across `CANH–CANL` and `Rs` (pin 8) is tied to `GND`. |
| `BT1` | **18650 Li-ion Cells** (3S Motor Pack) | 3 | Three cells in series = `11.1 V` nominal / **`12.6 V` full** (safely under Group 1's `13.5 V` TB6612FNG limit, `PWR-1`). Feeds Group 1 motors (`J3`) and `ADC_PACK` only. |
| `U1` | **3S BMS Protection Board** (`≥ 10–20 A`) | 1 | Protects `BT1` against overcharge, overdischarge, short-circuit, and cell imbalance (`B+, B2, B1, B-` → `P+, P-`). Verify it is **common-port** (`P+/P-` used for both charge and discharge). |

---

## 2. Mandatory Components to Buy

### 2A. Dual-Pack Power & 5 V Regulation
| Ref | Component & Exact Spec | Qty | Detailed Description & Why Needed |
|---|---|---:|---|
| `BT1` holder | **High-Current 3S 18650 Battery Holder** | 1 | Holds the 3 supplied motor cells with low-resistance contacts (solder tabs or thick `16–18 AWG` leads — avoid flimsy thin-wire spring holders that cause voltage sag). Skip if cells are spot-welded. |
| `F1` | **5×20 mm Glass Fuses** (or ATC Blade Fuses): **`5 A`, `7.5 A`, `10 A`** + **PCB Fuse Clips** (or 2× female spade terminals) | 1 clip pair + 3–5 fuses | **Mandatory (`PWR-1`)** positive-lead overcurrent protection between `U1 P+` and `SW1`. Pick final amp rating from Group 1's measured stall current (`calc_power_budget.py`). Bring a **spare fuse** to demo day. |
| `SW1` | **High-Current SPST Power Switch (`≥ 10 A` DC)** — heavy slide, rocker, or toggle | 1 | **Mandatory (`PWR-1`)** main motor power cutoff placed **after `F1`**. Must be rated `≥ 10 A` to survive `4–6 A` dual-motor startup/stall without melting contacts. |
| `BT2` | **2× Matched 18650 Li-ion Cells** (`≥ 2000–2600 mAh`) + **2S 18650 Battery Holder** | 2 cells + 1 holder | Dedicated `7.4 V` nom / `8.4 V` full logic & lidar pack. Completely isolates both ESP32s, Nucleo, and LDS02RR lidar from motor startup voltage sag (`~2.3 hrs` estimated runtime). |
| `U5` | **2S BMS Protection Board (`≥ 5–10 A`, common-port)** | 1 | Cell balancing and overcharge/overdischarge/short protection for `BT2` (`B+, B1, B-` → `P+, P-`). |
| `F2` | **`5 A` Fuse + PCB Fuse Clips** *(or `5 A` Resettable PTC Polyfuse, `≥ 16 V`)* | 1 (+2 spares) | Positive-lead overcurrent protection for the 2S logic/lidar pack (peak 2S draw is `~1.6 A`; `5 A` protects wiring & BMS cleanly). |
| `SW3` | **Power Switch (`≥ 5 A` DC)** — heavy slide, rocker, or toggle | 1 | Main on/off switch for the 5 V logic/lidar pack placed after `F2`. Do **not** use a `0.5 A` mini breadboard slide switch. |
| `U2` | **`XL4015` 5 A DC-DC Step-Down (Buck) Module** (with heatsink) **OR** **`Mini560 Pro` Fixed `5 V / 5 A`** Sync Buck | 1 *(buy 2 for spare)* | Steps `BT2` (`6.6–8.4 V`) down to **`5.00 V` (`4.75–5.25 V`, `PWR-6`)** for all 3 MCU boards + lidar (`~1.13 A` avg, `~2.0 A` peak). Runs cool with huge current margin. **NEVER buy `XL6019` Boost.** |

### 2B. Discrete Electronics (ADC Dividers, Bulk Caps & Stop Button)
| Ref | Component & Exact Spec | Qty | Detailed Description & Why Needed |
|---|---|---:|---|
| `C4` | **470 µF, 25 V** Electrolytic Capacitor | 1 | Bulk energy reservoir on `+V_PACK` (`J2`/`J3`); absorbs 20 kHz motor PWM current spikes so `ADC_PACK` readings stay clean. *(Mind `+`/`-` polarity!)* |
| `C6, C8` | **470 µF, 16 V** Low-ESR Electrolytic Capacitors | 2 | `C8` buffers `U2` buck input (`+V_2S`); `C6` buffers `+5V` output during sudden LDS02RR motor spin-up and ESP32 Wi-Fi TX bursts (`PWR-6`). *(Mind `+`/`-` polarity!)* |
| `C1, C2, C3, C5, C7, C9` | **100 nF (`0.1 µF`), 50 V** Ceramic Capacitors (X7R) | 6 | `C1`/`C2` form analog RC anti-aliasing filters at `ADC_PACK` (`fc = 95 Hz`) and `ADC_RAIL5` (`fc = 161 Hz`) rejecting 20 kHz motor PWM ripple (`> 42 dB`); `C3` decouples `U4` (`+3V3`); `C5`/`C7`/`C9` suppress high-frequency rail noise. |
| `R1` | **100 kΩ, 1%**, 1/4 W Metal Film Resistor | 1 | Top resistor of 3S motor pack voltage divider (`R1/R2` → `k = 0.1667`, scales `12.6 V` → `2.10 V`, safely inside ESP32 `150–2450 mV` calibrated ADC1 range). |
| `R2` | **20 kΩ, 1%**, 1/4 W Metal Film Resistor | 1 | Bottom resistor of 3S pack voltage divider (`GPIO34` / `ADC1_CH6`). Measure actual ratio with a multimeter for `PWR-7`. |
| `R3` | **22 kΩ, 1%**, 1/4 W Metal Film Resistor | 1 | Top resistor of 5 V rail voltage divider (`R3/R4` → `k = 0.4500`, scales `5.00 V` → `2.25 V`, `5.25 V` → `2.36 V`). |
| `R4` | **18 kΩ, 1%**, 1/4 W Metal Film Resistor | 1 | Bottom resistor of 5 V rail voltage divider (`GPIO35` / `ADC1_CH7`). Measure actual ratio with a multimeter for `PWR-7`. |
| `SW2` | **Momentary Normally-Open (NO) Pushbutton** | 1 | **Mandatory (`PWR-3`, `PWR-10`, `CAO-P-1..3`)** hardware emergency stop button connected between `GPIO27` (`J2-11`) and `GND`. Pressing triggers Core 1 ISR → immediate CAN `STOP(1)` without waiting on Wi-Fi (`SYS-3`). |
| `R7` | **10 kΩ, 1%**, 1/4 W Metal Film Resistor | 1 | External pull-up from `GPIO27` (`STOP_BTN`) to `+3V3`; stiffens the ESP32's weak ~45 kΩ internal pull-up against 20 kHz motor PWM EMI with `0 µs` added press latency (`CAO-P`). |
| `JP1` | **2-Pin 2.54 mm Male Header + Jumper Shunt** | 1 set | **Critical safety jumper (`5V_RAIL_EN`)** between `+5V` and `U3 J2-19`. **Remove `JP1` whenever USB is plugged into `U3`** so the rail and USB never fight (Spec Sec. 9). |

### 2C. 3-Way Keyed Connectors, Board & Wiring (`SYS-6`, `SYS-8`)
| Ref | Component & Exact Spec | Qty | Detailed Description & Keying Purpose |
|---|---|---:|---|
| `J1`, `J3` (+bench) | **XT30 Female** (2-pin socket, `12.6 V` live) | 3 | Recessed contacts prevent accidental shorts on live `12.6 V` leads: `J1` (`J_MOT_OUT`), `J3` (`J_MOT` to Group 1 `VM`), +1 for your 12 V lab bench supply lead. |
| `J2` (+G1 mate) | **XT30 Male** (2-pin plug, `12.6 V` input) | 2 | `J2` (`J_MOT_IN` on Group 3 board; mates with `J1` or bench lead) + 1 mating plug for Group 1's motor cable. |
| `J8` (+bench) | **Deans T-Plug Female** (`8.4 V` live) | 2 | Recessed socket on live 2S pack (`J8` `J_2S_OUT`) + 1 for bench supply lead/Y-cable. Physically impossible to plug into XT30 (`12.6 V`) or JST-XH (`5 V`). |
| `J9` | **Deans T-Plug Male** (`8.4 V` input) | 1 | `J9` (`J_2S_IN` on Group 3 board; feeds `U2` buck input). |
| `J4`, `J5` | **JST-XH 2-Pin Male** PCB Headers + **Female** Pre-Crimped Pigtails (**22 AWG**) | 2 pairs | `J4` feeds Group 1 Drive ESP32 (`5V`/`GND`); `J5` feeds Group 2 interface board `J1` (22 AWG rated `3 A` for LDS02RR lidar + Nucleo `E5V` via G2 `W1`). |
| `J7` | **JST-XH 3-Pin Male** PCB Header + **Female** Pre-Crimped Pigtails | 1 hdr + 2 pigtails | Labeled CAN bus connector (`1:CANH, 2:CANL, 3:GND`, matching Group 2 `J4`). One pigtail for the robot bus, one for `can_stub` bench testing (`SYS-5`, `SYS-6`). |
| Perfboard | **Double-Sided Solderable Perfboard** (~`8×12 cm`) | 1 | Permanent soldered board for Group 3 distribution, dividers, `U2`, `U3`, `U4`, and labeled connectors (breadboards fail vibration and loose-ground checks). |
| Module Sockets | **2.54 mm Female Pin Header Strips** (2× 19-pin + 1× 6-pin) | 1 set | Solder sockets onto the perfboard so `U3` (ESP32) and `U4` (SN65HVD230) plug in cleanly without permanently soldering modules. |
| Power Wire | **16–18 AWG Stranded Silicone Wire** (Red & Black) | ~2 m | Low-resistance wiring for 3S pack, `F1`, `SW1`, `J1–J3`, and the main **star ground (`SYS-8`)** joining `J2-2` (3S) and `J9-2` (2S). |
| Signal Wire | **22 AWG Stranded Wire** (Red, Black + 2 signal colors) | ~3 m | 2S logic pack, 5 V rail (`J4–J5`), twisted-pair `CANH`/`CANL`, and twisted-pair `SW2` stop button leads. |
| Mounting & Labels | **Heat-Shrink Tubing**, **M3 Standoffs/Screws**, **Cable Labels** | 1 kit | Insulate all exposed XT30/T-Plug/switch joints, mount board/packs to Group 1 chassis (`SYS-10`), and clearly label Power & CAN connectors (`SYS-6`). |

---

## 3. Optional Components (Safe to Skip to Save Cost/Space)

| Ref | Component | Qty | When You Can Safely Skip It |
|---|---|---:|---|
| `D1` + `R5` | **Status LED** + **`330 Ω` resistor** | 1 ea | Completely optional (mode is already shown on the laptop dashboard). If omitted, leave `U3 J2-9 (GPIO25)` unconnected and set `ROBOT_STATUS_LED_GPIO = -1` in `menuconfig` (or leave default). |
| `J6` | **`J_5V_AUX` JST-XH 2-pin header** | 1 pair | Convenient dedicated port for the `PWR-6` 2 A load test, but optional — you can clip your dummy load to `J4` or `J5` during bench testing instead. |
| `JP2` + `R6` | **2-pin Jumper + `120 Ω` resistor** | 1 set | **Skip if** you keep the pre-soldered SMD `120 Ω` resistor on `U4` (SN65HVD230) and keep Group 3 permanently at one physical end of the CAN bus (`G1 [120 Ω] — [T-drop G2, no 120 Ω] — G3 [120 Ω]`). Only install `JP2 + R6` if you desolder the SMD `120 Ω` on `U4`! |
| `J10` | **`J_CAN_2` JST-XH 3-pin header** | 1 hdr | Optional parallel daisy-chain header; not needed if Group 3 sits at a physical end of the bus with only one CAN cable (`J7`). |

*(Remember: whichever optional parts you leave off the real board, remove or mark them `DNP` in `make_kicad_sch.py` before final Dec 5 submission so the schematic matches "as built"!)*

---

## 4. Charging, Bench Testing & Demo Day Equipment

| Item | Qty | Purpose (Spec Reference) |
|---|---:|---|
| **Li-ion Battery Charger** (multi-bay 18650 charger if cells are removable, **or** separate `12.6 V` 3S + `8.4 V` 2S CC/CV chargers) | 1 | **Mandatory (`Spec Sec. 9`):** *"Charge only with a lithium-ion charger, never unattended."* |
| **USB Data Cable** for ESP32-DevKitC (confirm Micro-USB vs. USB-C on your board) | 1–2 | Flashing firmware, `DSP-P` serial CSV capture, and `CAO-P` timing logs. *(Always remove `JP1` first!)* |
| **Spare ESP32 + SN65HVD230** (`can_stub`) | 1 set | Standalone bench tests (`SYS-5`, `PWR-9`, `PWR-11`) — borrow from lab or share across groups. |
| **12 V Current-Limited Bench Power Supply** + Y-cable (`XT30-F` + `T-Plug-F`) | 1 (lab) | Safe first bring-up (`0.5 A` limit), standalone `SYS-6` demo (one 12 V supply feeds both `J2` and `J9` via Y-cable), and `PWR-7` 3-voltage calibration. |
| **Digital Multimeter** | 1 (lab) | Measure real divider ratios (`PWR-7`), verify `5.00 V` (`PWR-6`), check `~60 Ω` power-off CAN resistance (`SYS-7`), and pre-power continuity checks. |
| **5 V Dummy Load** (e.g., two **`4.7 Ω, 10 W`** cement power resistors in parallel = `2.35 Ω` → **`~2.1 A`** at `5 V`) | 1 (lab) | Proves `U2` holds `4.75–5.25 V` under full `~2 A` robot load for `PWR-6`. |
| **Dashboard Laptop + Phone Hotspot / Travel Router** | 1 | Runs Mosquitto 2.x + `dashboard.py` on a clean local Wi-Fi network without campus client isolation (`SYS-4`, Demo Sec. 10.2). |
