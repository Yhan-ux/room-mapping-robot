# Group 2 · Lidar Interface Board PCB (Rev D-PCB)

2-layer KiCad 10 PCB for the **Room-Mapping Robot Group 2 (Lidar & Measurement)** interface board (spec **LID-1, LID-2, SYS-6, SYS-7**).

Matches the Group 2 Rev D interface board circuit (`lidar_interface.kicad_sch`, and see `../schematic/schematic-diagram-G2/`):
- Low-side PWM motor switch (**Q1 = AO3400** SOT-23, **D1 = 1N5819** flyback, **R1 = 100 Ω**, **R2 = 3.3 kΩ** reset pull-down)
- Bulk 5 V decoupling (**C1 = 10 µF – 100 µF ≥ 10 V** radial electrolytic)
- Plug-in **SN65HVD230 (VP230)** 3.3 V CAN transceiver module (**A3**, single-row **1×6 2.54 mm** female socket: `3V3, GND, CTX, CRX, CANH, CANL`)
- Labeled **5.08 mm screw terminals** for Power In (**J1**) and CAN Bus (**J4**), **2.54 mm headers** for LDS02RR Lidar (**J2**), Nucleo-F446RE (**J3**), and the **W1** E5V jumper

## Board Specifications (for Group 1 / SYS-10)

| Parameter | Value |
|---|---|
| Dimensions | **60.0 × 45.0 mm** (2.0 mm corner fillets) |
| Thickness / Layers | 1.6 mm FR-4, 2 layers (1 oz Cu), solid **B.Cu GND plane** |
| Mounting holes | **4× M3 (Ø3.2 mm NPTH)** at corners, **52.0 × 37.0 mm** rectangular pattern (4.0 mm from each edge) |
| High-current traces (`+5V`, `/MOT-`) | **1.2 mm** width (> 2.5 A capacity at 10 °C rise; lidar motor draws up to ~1 A) |
| Nucleo E5V feed (`+5V` branch, `/E5V`) | **0.8 mm** width |
| CAN differential pair (`/CANH`, `/CANL`) | **0.4 mm** width, routed in parallel |
| Logic signals (`/LIDAR_TX`, `/CAN_TX`, `/CAN_RX`) | **0.35 mm** width (`/LIDAR_TX` isolated from motor switching node) |
| Design Rules (JLCPCB / PCBWay) | ≥ 0.20 mm track, ≥ 0.25 mm clearance, ≥ 0.50 mm copper-to-edge, 0.8/0.4 mm vias |
| Verification | KiCad 10 **ERC: 0 errors, 0 warnings** · **DRC: 0 violations, 0 unconnected pads, 0 schematic parity issues** |

## Files in This Folder

| File | Purpose |
|---|---|
| `lidar_interface.kicad_pro` | KiCad 10 project file (includes net classes & DRC rules) |
| `lidar_interface.kicad_sch` | PCB-synchronized KiCad 10 schematic (open in Eeschema) |
| `lidar_interface.kicad_pcb` | Routed 2-layer KiCad 10 PCB with filled B.Cu GND plane (open in Pcbnew) |
| `group2_pcb.kicad_sym` | Custom KiCad symbol for the plug-in `SN65HVD230_Module` (`A3`) |
| `group2_pcb.pretty/SN65HVD230_Module.kicad_mod` | Custom KiCad footprint for `A3` (single-row 1×6 2.54 mm female socket + VP230 module outline) |
| `build_pcb.py` | Reproducible Python generator for both schematic and PCB |
| `lidar_interface_gerbers.zip` | Ready-to-upload Gerber + Excellon drill fabrication archive |
| `gerbers/` | Unpacked Gerber layers + PTH/NPTH drill files + drill map PDF |
| `preview/` | 3D renders (`pcb-top-3d.png`, `pcb-bottom-3d.png`, `pcb-iso-3d.png`), 2D SVG, schematic PDF |
| `erc_report.rpt`, `drc_report.rpt` | KiCad 10 ERC and DRC verification reports |

## Bill of Materials (BOM)

| Ref | Qty | Value / Part | Package / Footprint | Notes |
|---|---|---|---|---|
| **J1** | 1 | 2-pin Screw Terminal (KF301 / Phoenix MKDS) | 5.08 mm pitch, horizontal | Labeled `+5V`, `GND` (**SYS-6**) |
| **J4** | 1 | 3-pin Screw Terminal (KF301 / Phoenix MKDS) | 5.08 mm pitch, horizontal | Labeled `CANH`, `CANL`, `GND` (**SYS-6**) |
| **J2** | 1 | 1×5 Male Pin Header (or JST-XH 5-pin) | 2.54 mm pitch, vertical | Lidar pads `+ - V G T` |
| **J3** | 1 | 1×7 Male Pin Header | 2.54 mm pitch, vertical | Jumper cables to Nucleo-F446RE |
| **W1** | 1 | 1×2 Male Pin Header + 2.54 mm Shunt | 2.54 mm pitch, vertical | E5V link (**OPEN** on bench/USB, **CLOSED** on robot) |
| **A3** | 1 | SN65HVD230 (`VP230`) 3.3 V CAN Module + 1×6 Female Socket | Single-row 1×6, **2.54 mm** pitch (`3V3, GND, CTX, CRX, CANH, CANL`) | Keep 120 Ω (`121` SMD) on bench; remove if mid-bus on robot (**SYS-7**) |
| **Q1** | 1 | **AO3400** (or **Si2302**) N-MOSFET | **SOT-23** (SMD, 1=G, 2=S, 3=D) | Logic-level, $R_{\text{DS(on)}} < 48\text{ m}\Omega$ at 2.5 V |
| **D1** | 1 | **1N5819** Schottky Diode | **DO-41** axial (THT, 10.16 mm pitch) | Flyback clamp across motor (`K` to `+5V`, `A` to `MOT-`) |
| **R1** | 1 | **100 Ω** 1/4 W Resistor | Axial DIN0207 (THT, 7.62 mm pitch) | MOSFET gate current-limiting resistor |
| **R2** | 1 | **3.3 kΩ** 1/4 W Resistor | Axial DIN0207 (THT, 7.62 mm pitch) | Pull-down beats PB4's 30–50 kΩ NJTRST pull-up in reset ($V_{\text{GS}} < 0.33\text{ V}$) |
| **C1** | 1 | **10 µF – 100 µF** ≥ 16 V Electrolytic Capacitor | Radial **Ø6.3 mm, 2.50 mm pitch** | Bulk reservoir on `+5V` (fits 10 µF, 47 µF, or 100 µF 16 V/25 V) |
| **H1–H4** | 4 | M3 Nylon Standoffs & Screws | Ø3.2 mm mounting holes | 52.0 × 37.0 mm pattern |

## Connector Pinouts

### J1 — Power Input (5.08 mm Screw Terminal)
| Pin | Silkscreen | Net | Function |
|---|---|---|---|
| 1 | `+5V` | `+5V` | 5 V bench supply (bench) or 5 V rail from Group 3 (robot) |
| 2 | `GND` | `GND` | Power ground (joined to Nucleo & CAN ground) |

### J2 — LDS02RR Lidar (5-pin 2.54 mm Header)
| Pin | Silkscreen | Lidar Pad | Net | Function |
|---|---|---|---|---|
| 1 | `+` | `+` (MOT+) | `+5V` | Lidar motor positive (+5 V) |
| 2 | `-` | `-` (MOT-) | `/MOT-` | Lidar motor negative (switched low-side by Q1) |
| 3 | `V` | `V` (VCC) | `+5V` | Lidar electronics +5 V |
| 4 | `G` | `G` (GND) | `GND` | Lidar ground |
| 5 | `T` | `T` (TX) | `/LIDAR_TX` | 115200 baud 3.3 V UART TX → Nucleo PA10 |

### J3 — To Nucleo-F446RE (7-pin 2.54 mm Header)
| Pin | Silkscreen | Net | Nucleo-F446RE Header | STM32 Peripheral |
|---|---|---|---|---|
| 1 | `1 GND` | `GND` | CN6 pin 6 | Common ground |
| 2 | `2 3V3` | `+3V3` | CN6 pin 4 (+3V3 out) | Powers CAN transceiver A3 |
| 3 | `3 TX` | `/LIDAR_TX` | CN9 pin 3 (D2) | `PA10` (`USART1_RX`, circular DMA) |
| 4 | `4 PWM` | `/MOT_PWM` | CN9 pin 6 (D5) | `PB4` (`TIM3_CH1`, 10 kHz PWM) |
| 5 | `5 CTX` | `/CAN_TX` | CN5 pin 9 (D14) | `PB9` (`CAN1_TX`, 500 kbit/s) |
| 6 | `6 CRX` | `/CAN_RX` | CN5 pin 10 (D15) | `PB8` (`CAN1_RX`, 500 kbit/s) |
| 7 | `7 E5V` | `/E5V` | CN7 pin 6 (E5V) | External 5 V in (robot only, via W1) |

### J4 — CAN Bus (3-pin 5.08 mm Screw Terminal)
| Pin | Silkscreen | Net | Function |
|---|---|---|---|
| 1 | `H` | `/CANH` | CAN High (twisted pair) |
| 2 | `L` | `/CANL` | CAN Low (twisted pair) |
| 3 | `G` | `GND` | CAN Bus ground reference |

### W1 — E5V Power Link (2-pin 2.54 mm Jumper)
- **Bench (Nucleo on USB, JP5 = U5V):** Leave **W1 OPEN**. Never power the Nucleo from both USB and the 5 V rail at the same time (spec Section 9).
- **Robot (5 V rail into J1, no USB):** Fit **W1 CLOSED**, move Nucleo **JP5 → E5V (pins 2–3)**, and **remove JP1** (UM1724 §7.5.2).

---

## Before Ordering Fabrication

1. **Check your physical SN65HVD230 (`VP230`) module orientation before plugging in:**
   - The footprint `group2_pcb:SN65HVD230_Module` fits the compact blue single-row **1×6 2.54 mm** `VP230` module (`3V3, GND, CTX, CRX, CANH, CANL`).
   - Plug the module into `A3` with the **`VP230` IC facing UP** and extending downward inside the white `SN65HVD230 / VP230` silkscreen box so all 6 pin labels (`CANL, CANH, CRX, CTX, GND, 3V3` left-to-right) align 1-to-1.
2. **Order settings (JLCPCB / PCBWay):**
   - Upload `lidar_interface_gerbers.zip`
   - 2 Layers · 60 × 45 mm · FR-4 TG155 · 1.6 mm thickness · 1 oz outer copper · HASL (lead-free) or ENIG · Green (or any) solder mask, White silkscreen

## Post-Assembly Bring-Up Checklist (LID-1 / Section 9)

1. **Unpowered continuity check:** Verify `+5V` to `GND`, `+3V3` to `GND`, and `/MOT-` to `GND` are not shorted.
2. **Lidar pad check (unpowered):** On the LDS02RR pads, confirm `+` to `-` reads a few ohms (motor), `-` to `G` reads open, and `V` to `G` is not a short. Apply 5 V to `V`/`G` only and verify `T` idles at **~3.3 V** before connecting to `J3`/PA10.
3. **Reset motor-off check:** With lidar powered on `J1`, Nucleo on USB (`W1` **OPEN**), hold the Nucleo's black **RESET (B2)** button: verify `Q1` gate reads **< 0.35 V** and the lidar motor does **not** creep (`R2 = 3.3 kΩ` beats PB4's internal JTAG pull-up).
4. **CAN termination check (SYS-7):** With power off, measure resistance across `J4` pins `H` and `L` with the bus connected: must read **~60 Ω** (two 120 Ω end terminators). Keep 120 Ω on `A3` for 2-node bench tests with `can_stub`; remove it if Group 2 sits mid-bus on the full robot.
5. **5 V ripple check:** With the lidar spinning at 300 RPM, probe `+5V` at `J2` pin 3 (`V`). If ripple exceeds ~0.2 V, populate `C1` with a **100 µF 16 V** low-ESR electrolytic (fits the same Ø6.3 mm footprint).
