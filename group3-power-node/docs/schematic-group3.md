# Group 3 As-Built Schematic Reference (KiCad 8 Project)

**KiCad 8/9/10 Project Files:**
- [docs/kicad/group3_power_node.kicad_pro](kicad/group3_power_node.kicad_pro) — KiCad project file (open directly in KiCad 8/9/10)
- [docs/kicad/group3_power_node.kicad_sch](kicad/group3_power_node.kicad_sch) — KiCad schematic (`A3` landscape, **0 ERC errors, 0 ERC warnings** in KiCad 10.0)
- [docs/kicad/Group3.kicad_sym](kicad/Group3.kicad_sym) & [docs/kicad/sym-lib-table](kicad/sym-lib-table) — Project-local KiCad symbol library (loaded automatically via `${KIPRJMOD}`)
- [docs/kicad/group3_power_node.pdf](kicad/group3_power_node.pdf) — Exported A3 landscape schematic PDF
- [docs/kicad/make_kicad_sch.py](kicad/make_kicad_sch.py) — Reproducible schematic & library generator

Export to PDF from KiCad (`File -> Plot -> PDF`, A3 landscape) once final measured fuse rating, divider ratios, and CAN termination jumper state (`JP2`) are updated on the sheet.

---

## 1. Power Chain Order (`PWR-1`, `SYS-6`, `SYS-8`)

```
BT1: 3S 18650 Pack (12.6 V full < 13.5 V TB6612FNG limit)
  └─▶ U1: 3S BMS Protection Board (B+, B2, B1, B- -> P+, P-)
        └─▶ F1: Fuse (positive lead, rating from SYS-10)
              └─▶ SW1: Main Power Switch (after fuse, PWR-1)
                    └─▶ J1: J_PACK_OUT (+V_PACK, GND)
                          ║  (mates with J2, OR unplug J1 and plug 12 V bench supply into J2 for SYS-6)
                    ┌─▶ J2: J_PWR_IN (labeled Power Input Connector, SYS-6)
                    ├─▶ J3: J_MOT (V_PACK -> Group 1 TB6612FNG VM, GND)
                    ├─▶ Pack ADC Divider: R1=100k / R2=20k + C1=100nF -> U3 J2-5 (IO34/ADC1_CH6)
                    └─▶ U2: 5 V Buck Converter (12.6 V -> 5.00 V, >= 3 A, PWR-6)
                          ├─▶ J4: J_5V_G1 (Group 1 Drive ESP32 5V pin, GND)
                          ├─▶ J5: J_5V_G2 (Group 2 Nucleo E5V [JP5=E5V], GND)
                          ├─▶ J6: J_5V_LD (Group 2 LDS02RR Lidar 5V, GND)
                          ├─▶ JP1: 5V_RAIL_EN jumper -> U3 J2-19 (Robot Node ESP32 5V pin)
                          └─▶ Rail ADC Divider: R3=22k / R4=18k + C2=100nF -> U3 J2-6 (IO35/ADC1_CH7)
```

> **Safety rule (Spec Section 9):** Remove `JP1` before connecting a USB cable to the Robot Node ESP32. Never power any ESP32 or Nucleo from the 5 V rail and USB simultaneously. All grounds share one star ground (`SYS-8`).

---

## 2. Verified ESP32-DevKitC V4 (38-Pin) Pinout (`U3`)

Verified against the official Espressif **ESP32-DevKitC V4** `J2` (left 19-pin) and `J3` (right 19-pin) header pinout:

| Signal | ESP32 GPIO | Official DevKitC V4 Header Pin | Connected To | Notes |
|---|---|---|---|---|
| `3V3` | — | **`J2-1`** | `U4` SN65HVD230 Pin 3 (`VCC`) + `C3` (100 nF) | 3.3 V logic supply |
| `ADC_PACK` | `GPIO34` (`ADC1_CH6`) | **`J2-5`** | `R1` (100 kΩ) / `R2` (20 kΩ) + `C1` (100 nF) | Input-only; `ADC1` works with Wi-Fi on |
| `ADC_RAIL5` | `GPIO35` (`ADC1_CH7`) | **`J2-6`** | `R3` (22 kΩ) / `R4` (18 kΩ) + `C2` (100 nF) | Input-only; `ADC1` works with Wi-Fi on |
| `STATUS_LED` | `GPIO25` | **`J2-9`** | `R5` (330 Ω) → `D1` LED → `GND` | Optional (`manual` = solid, `stopped` = blink) |
| `STOP_BTN` | `GPIO27` | **`J2-11`** | `SW2` momentary NO pushbutton to `GND` | Internal pull-up; falling-edge ISR on Core 1 |
| `GND` | — | **`J2-14`**, **`J3-1`**, **`J3-7`** | Common ground bus (`SYS-8`) | Star ground |
| `5V` | — | **`J2-19`** | `+5V` rail via `JP1` (`5V_RAIL_EN`) | Remove `JP1` whenever USB is plugged in |
| `CAN_RX` | `GPIO22` (`TWAI_RX`) | **`J3-3`** | `U4` SN65HVD230 Pin 4 (`R`) | 500 kbit/s CAN RX |
| `CAN_TX` | `GPIO21` (`TWAI_TX`) | **`J3-6`** | `U4` SN65HVD230 Pin 1 (`D`) | 500 kbit/s CAN TX |

---

## 3. Verified TI SN65HVD230 CAN Transceiver Pinout (`U4`)

| Pin | Name | Connected To | Notes |
|---|---|---|---|
| 1 | `D` (TXD) | `U3` `J3-6` (`GPIO21`) | CAN transmit input |
| 2 | `GND` | Common `GND` | Ground reference |
| 3 | `VCC` | `+3V3` (`U3` `J2-1`) + `C3` (100 nF to `GND`) | 3.3 V supply (never 5 V) |
| 4 | `R` (RXD) | `U3` `J3-3` (`GPIO22`) | CAN receive output |
| 5 | `VREF` | No Connect (`NC`) | Left floating |
| 6 | `CANL` | `J7` Pin 2 (`CANL`) + `R6` (120 Ω via `JP2`) | CAN Low |
| 7 | `CANH` | `J7` Pin 1 (`CANH`) + `JP2` (`CAN_TERM_EN`) | CAN High |
| 8 | `Rs` | `GND` | Tied LOW for high-speed 500 kbit/s mode |

---

## 4. Labeled Connectors (`SYS-6`, `SYS-7`)

| Ref | Label | Pins | Notes |
|---|---|---|---|
| `J1` | `J_PACK_OUT` | `1: +V_PACK`, `2: GND` | Battery pack output (after BMS → Fuse → Switch) |
| `J2` | `J_PWR_IN` | `1: +V_PACK`, `2: GND` | Robot Node / distribution input (mates with `J1` OR 12 V bench supply) |
| `J3` | `J_MOT` | `1: +V_PACK`, `2: GND` | Unregulated pack voltage to Group 1 TB6612FNG `VM` |
| `J4` | `J_5V_G1` | `1: +5V`, `2: GND` | 5 V rail to Group 1 Drive ESP32 `5V` pin |
| `J5` | `J_5V_G2` | `1: +5V`, `2: GND` | 5 V rail to Group 2 Nucleo `E5V` (`JP5` on `E5V`) |
| `J6` | `J_5V_LD` | `1: +5V`, `2: GND` | 5 V rail to Group 2 LDS02RR Lidar |
| `J7` | `J_CAN` | `1: CANH`, `2: CANL`, `3: GND` | Fit `JP2` (120 Ω) ONLY if physical bus end; check `R ≈ 60 Ω` power off |

---

## 5. Pre-Power Bring-Up Checklist
- [ ] Verify continuity across all `GND` pins (`< 0.5 Ω`) and NO short between `+V_PACK`/`GND`, `+5V`/`GND`, or `+3V3`/`GND`.
- [ ] Confirm positive-lead order on pack assembly: `BT1 B+ -> U1 BMS P+ -> F1 Fuse -> SW1 Switch -> J1`.
- [ ] Remove `JP1` and power `J2` from a current-limited 12 V bench supply (0.5 A limit) first; verify `U2` output is `5.00 V` (`4.75–5.25 V`) BEFORE installing `JP1` or connecting any board.
- [ ] Measure exact divider ratios `V(ADC_PACK)/V_PACK` and `V(ADC_RAIL5)/V_5V` with a multimeter and set `ROBOT_PACK_DIV_RATIO_X10000` & `ROBOT_RAIL_DIV_RATIO_X10000` in `idf.py menuconfig` (`PWR-7`).
- [ ] Verify `JP2` (120 Ω) matches agreed bus-end placement (`SYS-7`) and power-off `R(CANH, CANL) ≈ 60 Ω`.
