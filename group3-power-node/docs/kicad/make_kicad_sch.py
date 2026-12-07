"""Generate a clean, self-contained KiCad 8/9/10 schematic project for Group 3 (Power & Robot Node).

Outputs (in docs/kicad/):
  - Group3.kicad_sym              (project-local KiCad symbol library)
  - sym-lib-table                 (registers ${KIPRJMOD}/Group3.kicad_sym -> 0 ERC warnings!)
  - group3_power_node.kicad_pro   (KiCad project file)
  - group3_power_node.kicad_sch   (KiCad schematic, A3 landscape)

Verified against:
  - Spec `docs/project-2026-overview.pdf` (PWR-1, PWR-2, PWR-6, PWR-7, SYS-6..8, Sec. 9 & 10.1)
  - Actual Group 3 hardware on 6 x 8 cm (27 x 22 hole) perfboard:
      * 30-pin DOIT ESP32 DevKit V1 (15 pins/side: L1..L15, R1..R15)
      * LM2596 3A Step-Down Buck module (set to 5.05 V unloaded)
      * Pack ADC divider: R1=100k / (R2a=10k + R2b=10k = 20k), k = 0.1667 -> D34 (ADC1_CH6)
      * 5V Rail ADC divider: (R3a=10k + R3b=2k = 12k) / R4=10k, k = 0.4545 -> D35 (ADC1_CH7)
      * Off-board WCMCU-230 (SN65HVD230) CAN transceiver via 4-pin header (3V3, GND, CTX, CRX)
      * SPST rocker/toggle power switch(es) after fuses
  - Group 1 (`group1-drive`) & Group 2 (`group2-lidar`) power/CAN interfaces
  - KiCad 10.0 `kicad-cli sch erc` (0 Errors, 0 Warnings)

Usage:
    python docs/kicad/make_kicad_sch.py
"""

from pathlib import Path
import json
import uuid

OUT_DIR = Path(__file__).resolve().parent
PRO_PATH = OUT_DIR / "group3_power_node.kicad_pro"
SCH_PATH = OUT_DIR / "group3_power_node.kicad_sch"
SYM_PATH = OUT_DIR / "Group3.kicad_sym"
TBL_PATH = OUT_DIR / "sym-lib-table"

_NS = uuid.UUID("7f3b9a10-2e44-4c61-9b12-8a5c3d1e4f00")


def uid(tag: str) -> str:
    return str(uuid.uuid5(_NS, tag))


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n") + '"'


def fmt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


# ---------------------------------------------------------------------------
# KiCad Symbol Builders (symbol space: +X right, +Y UP)
# All symbols belong to project library `Group3` (written to Group3.kicad_sym
# AND embedded identically in group3_power_node.kicad_sch -> 0 ERC warnings!).
# ---------------------------------------------------------------------------

def _pin(etype, px, py, rot, length, name, num, hide_name=False, hide_num=False):
    nh = " (hide yes)" if hide_name else ""
    mh = " (hide yes)" if hide_num else ""
    return (
        f'        (pin {etype} line (at {fmt(px)} {fmt(py)} {rot}) (length {fmt(length)})\n'
        f'          (name {q(name)} (effects (font (size 1.27 1.27)){nh}))\n'
        f'          (number {q(str(num))} (effects (font (size 1.27 1.27)){mh}))\n'
        f'        )'
    )


def _prop(key, val, x, y, rot=0, hide=False, justify=None):
    eff = "(font (size 1.27 1.27))"
    if justify:
        eff += f" (justify {justify})"
    if hide:
        eff += " (hide yes)"
    return f'      (property {q(key)} {q(val)} (at {fmt(x)} {fmt(y)} {rot}) (effects {eff}))'


def _rect(x1, y1, x2, y2, fill="background", width=0.254):
    return (
        f'        (rectangle (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)})\n'
        f'          (stroke (width {fmt(width)}) (type default)) (fill (type {fill})))'
    )


def _poly(pts, fill="none", width=0.254):
    pstr = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in pts)
    return (
        f'        (polyline (pts {pstr})\n'
        f'          (stroke (width {fmt(width)}) (type default)) (fill (type {fill})))'
    )


def _circle(cx, cy, r, fill="none", width=0.254):
    return (
        f'        (circle (center {fmt(cx)} {fmt(cy)}) (radius {fmt(r)})\n'
        f'          (stroke (width {fmt(width)}) (type default)) (fill (type {fill})))'
    )


def build_box_symbol(name, ref_prefix, default_val, width, height, left_pins, right_pins,
                     footprint="", desc="", plen=2.54, name_offset=1.016, hidden_nc_pins=()):
    """Build a KiCad rectangular IC/module symbol for library `Group3`."""
    hw = width / 2.0
    hh = height / 2.0

    pins_meta = {}
    pin_lines = []
    for num, pname, etype, y in left_pins:
        px = -(hw + plen)
        pin_lines.append(_pin(etype, px, y, 0, plen, pname, num))
        pins_meta[str(num)] = (px, y)
    for num, pname, etype, y in right_pins:
        px = hw + plen
        pin_lines.append(_pin(etype, px, y, 180, plen, pname, num))
        pins_meta[str(num)] = (px, y)
    for num in hidden_nc_pins:
        pin_lines.append(
            f'        (pin no_connect line (at 0 0 0) (length 0) (hide yes)\n'
            f'          (name "NC" (effects (font (size 1.27 1.27))))\n'
            f'          (number {q(str(num))} (effects (font (size 1.27 1.27))))\n'
            f'        )'
        )

    body_lines = [
        f'      (pin_names (offset {fmt(name_offset)}))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", ref_prefix, -hw, hh + 2.54, justify="left"),
        _prop("Value", default_val, -hw, -(hh + 2.54), justify="left"),
        _prop("Footprint", footprint, 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        _prop("Description", desc, 0, 0, hide=True),
        f'      (symbol {q(name + "_0_1")}',
        _rect(-hw, hh, hw, -hh, fill="background"),
        '      )',
        f'      (symbol {q(name + "_1_1")}',
        *pin_lines,
        '      )',
    ]
    return name, body_lines, pins_meta


def build_all_symbols():
    """Return (list of (sym_name, body_lines), dict[lib_id -> dict[pin_num -> (px, py)]])."""
    defs = []
    pin_map = {}

    def add(sym_name, body_lines, pmeta):
        defs.append((sym_name, body_lines))
        pin_map["Group3:" + sym_name] = pmeta

    # 1. R (vertical resistor)
    add("R", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "R", 2.54, 1.27, justify="left"),
        _prop("Value", "R", 2.54, -1.27, justify="left"),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "R_0_1"',
        _rect(-1.016, 2.54, 1.016, -2.54, fill="none"),
        '      )',
        '      (symbol "R_1_1"',
        _pin("passive", 0, 5.08, 270, 2.54, "~", "1", hide_name=True, hide_num=True),
        _pin("passive", 0, -5.08, 90, 2.54, "~", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (0.0, 5.08), "2": (0.0, -5.08)})

    # 2. C (vertical ceramic capacitor)
    add("C", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0.254) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "C", 2.54, 1.27, justify="left"),
        _prop("Value", "C", 2.54, -1.27, justify="left"),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "C_0_1"',
        _poly([(-2.032, 0.762), (2.032, 0.762)], width=0.508),
        _poly([(-2.032, -0.762), (2.032, -0.762)], width=0.508),
        '      )',
        '      (symbol "C_1_1"',
        _pin("passive", 0, 5.08, 270, 4.318, "~", "1", hide_name=True, hide_num=True),
        _pin("passive", 0, -5.08, 90, 4.318, "~", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (0.0, 5.08), "2": (0.0, -5.08)})

    # 2b. C_Polarized (vertical electrolytic bulk capacitor: Pin 1 '+' top, Pin 2 '-' bottom)
    add("C_Polarized", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0.254) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "C", 2.54, 1.27, justify="left"),
        _prop("Value", "CP", 2.54, -1.27, justify="left"),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "C_Polarized_0_1"',
        _rect(-2.032, 1.016, 2.032, 0.381, fill="none", width=0.254),
        _rect(-2.032, -0.381, 2.032, -1.016, fill="outline", width=0.254),
        _poly([(-1.778, 2.032), (-0.762, 2.032)], width=0.2032),
        _poly([(-1.27, 2.54), (-1.27, 1.524)], width=0.2032),
        '      )',
        '      (symbol "C_Polarized_1_1"',
        _pin("passive", 0, 5.08, 270, 4.064, "+", "1", hide_name=True, hide_num=True),
        _pin("passive", 0, -5.08, 90, 4.064, "-", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (0.0, 5.08), "2": (0.0, -5.08)})

    # 3. Fuse (horizontal)
    add("Fuse", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "F", 0, 2.54),
        _prop("Value", "Fuse", 0, -2.54),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "Fuse_0_1"',
        _rect(-2.54, 1.016, 2.54, -1.016, fill="none"),
        _poly([(-2.54, 0), (2.54, 0)], width=0.1524),
        '      )',
        '      (symbol "Fuse_1_1"',
        _pin("passive", -5.08, 0, 0, 2.54, "~", "1", hide_name=True, hide_num=True),
        _pin("passive", 5.08, 0, 180, 2.54, "~", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (-5.08, 0.0), "2": (5.08, 0.0)})

    # 4. SW_SPST (horizontal main power switch)
    add("SW_SPST", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "SW", 0, 3.81),
        _prop("Value", "SW_SPST", 0, -2.54),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "SW_SPST_0_1"',
        _circle(-2.032, 0, 0.508),
        _circle(2.032, 0, 0.508),
        _poly([(-1.524, 0.254), (2.032, 2.032)], width=0.3048),
        '      )',
        '      (symbol "SW_SPST_1_1"',
        _pin("passive", -5.08, 0, 0, 2.54, "A", "1", hide_name=True, hide_num=True),
        _pin("passive", 5.08, 0, 180, 2.54, "B", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (-5.08, 0.0), "2": (5.08, 0.0)})

    # 5. SW_Push (horizontal momentary NO stop button)
    add("SW_Push", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "SW", 0, 5.08),
        _prop("Value", "SW_Push", 0, -2.54),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "SW_Push_0_1"',
        _circle(-2.032, 0, 0.508),
        _circle(2.032, 0, 0.508),
        _poly([(-2.54, 1.524), (2.54, 1.524)], width=0.3048),
        _poly([(0, 1.524), (0, 3.048)], width=0.3048),
        '      )',
        '      (symbol "SW_Push_1_1"',
        _pin("passive", -5.08, 0, 0, 2.54, "1", "1", hide_name=True, hide_num=True),
        _pin("passive", 5.08, 0, 180, 2.54, "2", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (-5.08, 0.0), "2": (5.08, 0.0)})

    # 6. LED (vertical: Pin 2 Anode top, Pin 1 Cathode bottom)
    add("LED", [
        '      (pin_numbers (hide yes)) (pin_names (offset 1.016) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "D", 2.54, 1.27, justify="left"),
        _prop("Value", "LED", 2.54, -1.27, justify="left"),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "LED_0_1"',
        _poly([(-1.524, 1.27), (1.524, 1.27), (0, -1.27), (-1.524, 1.27)], fill="none"),
        _poly([(-1.524, -1.27), (1.524, -1.27)], width=0.3048),
        _poly([(1.778, 0.254), (3.048, -0.762)], width=0.1524),
        _poly([(1.27, -0.508), (2.54, -1.524)], width=0.1524),
        '      )',
        '      (symbol "LED_1_1"',
        _pin("passive", 0, 5.08, 270, 3.81, "A", "2", hide_name=True, hide_num=True),
        _pin("passive", 0, -5.08, 90, 3.81, "K", "1", hide_name=True, hide_num=True),
        '      )',
    ], {"2": (0.0, 5.08), "1": (0.0, -5.08)})

    # 7. Jumper_2 (horizontal 2-pin header jumper)
    add("Jumper_2", [
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "JP", 0, 2.54),
        _prop("Value", "Jumper", 0, -2.54),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "~", 0, 0, hide=True),
        '      (symbol "Jumper_2_0_1"',
        _rect(-2.54, 1.27, 2.54, -1.27, fill="background"),
        _circle(-1.27, 0, 0.45),
        _circle(1.27, 0, 0.45),
        '      )',
        '      (symbol "Jumper_2_1_1"',
        _pin("passive", -5.08, 0, 0, 2.54, "A", "1", hide_name=True, hide_num=True),
        _pin("passive", 5.08, 0, 180, 2.54, "B", "2", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (-5.08, 0.0), "2": (5.08, 0.0)})

    # 8. Connectors
    add(*build_box_symbol(
        "Conn_01x02_L", "J", "Conn_01x02", 10.16, 10.16,
        left_pins=[("1", "+", "passive", 2.54), ("2", "-", "passive", -2.54)],
        right_pins=[], desc="2-pin labeled power connector (pins left)"
    ))
    add(*build_box_symbol(
        "Conn_01x02_R", "J", "Conn_01x02", 10.16, 10.16,
        left_pins=[],
        right_pins=[("1", "+", "passive", 2.54), ("2", "-", "passive", -2.54)],
        desc="2-pin labeled power connector (pins right)"
    ))
    add(*build_box_symbol(
        "Conn_01x03_CAN", "J", "J_CAN", 15.24, 15.24,
        left_pins=[("1", "CANH", "passive", 5.08), ("2", "CANL", "passive", 0.0), ("3", "GND", "passive", -5.08)],
        right_pins=[], desc="3-pin labeled CAN connector (CANH, CANL, GND - SYS-6)"
    ))
    add(*build_box_symbol(
        "Conn_01x04_CANMod", "J", "J_CAN_MOD", 15.24, 20.32,
        left_pins=[
            ("1", "3V3", "passive",  7.62),
            ("3", "CTX", "passive",  2.54),
            ("4", "CRX", "passive", -2.54),
            ("2", "GND", "passive", -7.62),
        ],
        right_pins=[], desc="4-pin perfboard header (R21 C20..23: 1=3V3, 2=GND, 3=CTX, 4=CRX) to off-board WCMCU-230"
    ))

    # 9. Modules & Boards (clean pin names without spaces so KiCad never inserts '_')
    add(*build_box_symbol(
        "Battery_3S_18650", "BT", "3S_18650_Pack", 22.86, 22.86,
        left_pins=[],
        right_pins=[
            ("1", "B+(12.6V)", "power_out",  7.62),
            ("2", "B2(8.4V)",  "passive",    2.54),
            ("3", "B1(4.2V)",  "passive",   -2.54),
            ("4", "B-(0V)",    "power_out", -7.62),
        ],
        plen=3.81,
        desc="3S 18650 Li-ion pack (< 13.5V TB6612FNG limit, PWR-1)"
    ))
    add(*build_box_symbol(
        "BMS_3S", "U", "3S_BMS_Board", 20.32, 22.86,
        left_pins=[
            ("1", "B+", "power_in",  7.62),
            ("2", "B2", "passive",   2.54),
            ("3", "B1", "passive",  -2.54),
            ("4", "B-", "power_in", -7.62),
        ],
        right_pins=[
            ("5", "P+", "power_out",  5.08),
            ("6", "P-", "power_out", -5.08),
        ],
        desc="3S Li-ion BMS protection board (overcharge/discharge/current)"
    ))
    add(*build_box_symbol(
        "Battery_2S_18650", "BT", "2S_18650_Pack", 20.32, 17.78,
        left_pins=[],
        right_pins=[
            ("1", "B+(8.4V)", "power_out",  5.08),
            ("2", "B1(4.2V)", "passive",    0.0),
            ("3", "B-(0V)",   "power_out", -5.08),
        ],
        plen=3.81,
        desc="2S 18650 Li-ion pack (8.4V max / 7.4V nom) dedicated to 5V logic & lidar rail"
    ))
    add(*build_box_symbol(
        "BMS_2S", "U", "2S_BMS_Board", 17.78, 17.78,
        left_pins=[
            ("1", "B+", "power_in",  5.08),
            ("2", "B1", "passive",   0.0),
            ("3", "B-", "power_in", -5.08),
        ],
        right_pins=[
            ("4", "P+", "power_out",  2.54),
            ("5", "P-", "power_out", -2.54),
        ],
        desc="2S Li-ion BMS protection board (>= 5-10A common-port)"
    ))
    add(*build_box_symbol(
        "Buck_5V_Module", "U", "LM2596_Buck_5V_3A", 25.40, 15.24,
        left_pins=[
            ("1", "VIN+", "power_in",  2.54),
            ("2", "VIN-", "power_in", -2.54),
        ],
        right_pins=[
            ("3", "VOUT+(5V)",  "power_out",  2.54),
            ("4", "VOUT-(GND)", "power_in",  -2.54),
        ],
        desc="LM2596 3A step-down buck module (43x21mm, set 5.05V unloaded, PWR-6)"
    ))
    # 30-pin DOIT ESP32 DevKit V1 (15 pins/side: L1..L15 antenna->USB, R1..R15 antenna->USB)
    # Used pins (9 total, LED omitted, matching perfboard-27x22-esp32-30pin.png):
    #   L4=D34, L5=D35, L10=D27, L14=GND, L15=VIN(5V)
    #   R2=D22, R5=D21, R14=GND, R15=3V3
    esp32_used = {"L15", "L4", "L5", "L10", "L14", "R15", "R5", "R2", "R14"}
    esp32_unused = [f"L{i}" for i in range(1, 16) if f"L{i}" not in esp32_used] + \
                   [f"R{i}" for i in range(1, 16) if f"R{i}" not in esp32_used]
    add(*build_box_symbol(
        "ESP32_DevKit_V1_30pin", "U", "ESP32-DevKit-V1-30pin", 45.72, 45.72,
        left_pins=[
            ("L15", "VIN(5V)",       "power_in",  17.78),
            ("L4",  "D34/ADC1_CH6",  "input",      8.89),
            ("L5",  "D35/ADC1_CH7",  "input",      0.00),
            ("L10", "D27/STOP",      "input",     -8.89),
            ("L14", "GND",           "power_in", -17.78),
        ],
        right_pins=[
            ("R15", "3V3",           "power_out",  17.78),
            ("R5",  "D21/TWAI_TX",   "output",      7.62),
            ("R2",  "D22/TWAI_RX",   "input",      -2.54),
            ("R14", "GND",           "power_in",  -15.24),
        ],
        plen=7.62,
        desc="DOIT ESP32 DevKit V1 (ESP32-WROOM-32, 30-pin: 15 pins/side L1..L15, R1..R15)",
        hidden_nc_pins=esp32_unused,
    ))
    add(*build_box_symbol(
        "SN65HVD230", "U", "WCMCU-230_SN65HVD230", 25.40, 25.40,
        left_pins=[
            ("3", "3V3(VCC)", "power_in",  7.62),
            ("1", "CTX(D)",   "input",     2.54),
            ("4", "CRX(R)",   "output",   -2.54),
            ("2", "GND",      "power_in", -7.62),
        ],
        right_pins=[
            ("7", "CANH", "bidirectional",  7.62),
            ("6", "CANL", "bidirectional",  2.54),
        ],
        desc="Off-board WCMCU-230 (TI SN65HVD230 3.3V CAN transceiver, on-board 120R & Rs=10k->GND)"
    ))

    # 10. Power Symbols
    add("PWR_FLAG", [
        '      (power)',
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "#FLG", 0, 1.905, hide=True),
        _prop("Value", "PWR_FLAG", 0, 3.81),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "", 0, 0, hide=True),
        '      (symbol "PWR_FLAG_0_1"',
        _poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)]),
        '      )',
        '      (symbol "PWR_FLAG_1_1"',
        _pin("power_out", 0, 0, 90, 0, "pwr", "1", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (0.0, 0.0)})

    add("GND", [
        '      (power)',
        '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
        '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
        _prop("Reference", "#PWR", 0, -6.35, hide=True),
        _prop("Value", "GND", 0, -3.81),
        _prop("Footprint", "", 0, 0, hide=True),
        _prop("Datasheet", "", 0, 0, hide=True),
        '      (symbol "GND_0_1"',
        _poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)]),
        '      )',
        '      (symbol "GND_1_1"',
        _pin("power_in", 0, 0, 270, 0, "GND", "1", hide_name=True, hide_num=True),
        '      )',
    ], {"1": (0.0, 0.0)})

    for pname in ("+V_PACK", "+V_2S", "+5V", "+3V3"):
        add(pname, [
            '      (power)',
            '      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))',
            '      (exclude_from_sim no) (in_bom yes) (on_board yes)',
            _prop("Reference", "#PWR", 0, -3.81, hide=True),
            _prop("Value", pname, 0, 3.81),
            _prop("Footprint", "", 0, 0, hide=True),
            _prop("Datasheet", "", 0, 0, hide=True),
            f'      (symbol {q(pname + "_0_1")}',
            _poly([(-0.762, 1.27), (0, 2.54), (0.762, 1.27)]),
            _poly([(0, 0), (0, 2.54)]),
            '      )',
            f'      (symbol {q(pname + "_1_1")}',
            _pin("power_in", 0, 0, 90, 0, pname, "1", hide_name=True, hide_num=True),
            '      )',
        ], {"1": (0.0, 0.0)})

    return defs, pin_map


def render_symbol_library(defs) -> str:
    """Write standalone Group3.kicad_sym file so KiCad matches every symbol with 0 warnings."""
    out = [
        '(kicad_symbol_lib',
        '  (version 20231120)',
        '  (generator "kicad_symbol_editor")',
        '  (generator_version "8.0")',
    ]
    for sym_name, body_lines in defs:
        out.append(f'  (symbol {q(sym_name)}')
        for line in body_lines:
            # Unindent by 2 spaces relative to lib_symbols inside .kicad_sch
            out.append(line[2:] if line.startswith("  ") else line)
        out.append('  )')
    out.append(')')
    out.append('')
    return "\n".join(out)


def render_embedded_lib_symbols(defs) -> list[str]:
    out = []
    for sym_name, body_lines in defs:
        out.append(f'    (symbol {q("Group3:" + sym_name)}')
        out.extend(body_lines)
        out.append('    )')
    return out


# ---------------------------------------------------------------------------
# Schematic Builder
# ---------------------------------------------------------------------------

class KiCadSchematic:
    def __init__(self):
        self.sym_defs, self.pin_map = build_all_symbols()
        self.instances = []
        self.wires = []
        self.junctions = []
        self.labels = []
        self.no_connects = []
        self.texts = []
        self.pwr_idx = 1

    def pin_xy(self, inst, pin_num: str):
        px, py = self.pin_map[inst["lib_id"]][str(pin_num)]
        rot = inst["rot"] % 360
        if rot == 0:
            rx, ry = px, py
        elif rot == 90:
            rx, ry = -py, px
        elif rot == 180:
            rx, ry = -px, -py
        elif rot == 270:
            rx, ry = py, -px
        else:
            raise ValueError(f"Unsupported rot {rot}")
        return round(inst["x"] + rx, 4), round(inst["y"] - ry, 4)

    def place(self, sym_name, ref, val, x, y, rot=0, footprint="",
              ref_dx=None, ref_dy=None, val_dx=None, val_dy=None, on_board=True):
        inst = {
            "lib_id": "Group3:" + sym_name, "ref": ref, "val": val,
            "x": float(x), "y": float(y), "rot": rot, "footprint": footprint,
            "on_board": on_board,
            "ref_dx": ref_dx, "ref_dy": ref_dy, "val_dx": val_dx, "val_dy": val_dy,
            "uuid": uid(f"inst:{ref}:{x}:{y}"),
        }
        self.instances.append(inst)
        return inst

    def power(self, sym_name, x, y):
        prefix = "#FLG" if sym_name == "PWR_FLAG" else "#PWR"
        ref = f"{prefix}{self.pwr_idx:03d}"
        self.pwr_idx += 1
        return self.place(sym_name, ref, sym_name, x, y, rot=0, on_board=False)

    def wire(self, p1, p2):
        x1, y1 = round(p1[0], 4), round(p1[1], 4)
        x2, y2 = round(p2[0], 4), round(p2[1], 4)
        if (x1, y1) != (x2, y2):
            self.wires.append(((x1, y1), (x2, y2)))

    def route(self, *pts):
        for a, b in zip(pts, pts[1:]):
            self.wire(a, b)

    def junction(self, pt):
        p = (round(pt[0], 4), round(pt[1], 4))
        if p not in self.junctions:
            self.junctions.append(p)

    def label(self, text, pt, rot=0):
        self.labels.append((text, round(pt[0], 4), round(pt[1], 4), rot))

    def no_connect(self, pt):
        self.no_connects.append((round(pt[0], 4), round(pt[1], 4)))

    def note(self, text, x, y, size=1.524, bold=False):
        self.texts.append((text, float(x), float(y), size, bold))

    def validate(self):
        endpoints = set()
        for a, b in self.wires:
            endpoints.add(a)
            endpoints.add(b)
        for _, x, y, _ in self.labels:
            endpoints.add((x, y))
        for p in self.no_connects:
            endpoints.add(p)

        pwr_pts = set()
        for inst in self.instances:
            if inst["ref"].startswith(("#PWR", "#FLG")):
                pwr_pts.add((round(inst["x"], 4), round(inst["y"], 4)))

        unconnected = []
        off_grid = []
        for inst in self.instances:
            is_pwr = inst["ref"].startswith(("#PWR", "#FLG"))
            for pnum in self.pin_map[inst["lib_id"]]:
                pt = self.pin_xy(inst, pnum)
                if abs(pt[0] / 1.27 - round(pt[0] / 1.27)) > 1e-3 or abs(pt[1] / 1.27 - round(pt[1] / 1.27)) > 1e-3:
                    off_grid.append((inst["ref"], pnum, pt))
                if not is_pwr and pt not in endpoints and pt not in pwr_pts:
                    unconnected.append((inst["ref"], pnum, pt))

        assert not off_grid, f"Off-grid pins: {off_grid}"
        assert not unconnected, f"Unconnected pins: {unconnected}"

    def render(self) -> str:
        self.validate()
        root_uuid = uid("schematic:root")
        out = [
            '(kicad_sch',
            '  (version 20231120)',
            '  (generator "eeschema")',
            '  (generator_version "8.0")',
            f'  (uuid {q(root_uuid)})',
            '  (paper "A3")',
            '  (title_block',
            '    (title "Group 3: Split Power & 30-Pin ESP32 Robot Node")',
            '    (date "2026-12-03")',
            '    (rev "3.1-AS-BUILT")',
            '    (company "Room-Mapping Robot - Group 3 (6x8 cm Perfboard)")',
            '    (comment 1 "30-pin ESP32 V1, LM2596, 100k/20k & 12k/10k ADCs, WCMCU-230 (120R)")',
            '    (comment 2 "No LED/J6/ext-120R. SPST rocker after F1. Remove JP1 for USB.")',
            '  )',
            '  (lib_symbols',
            *render_embedded_lib_symbols(self.sym_defs),
            '  )',
        ]

        for i, (a, b) in enumerate(self.wires):
            out.append(
                f'  (wire (pts (xy {fmt(a[0])} {fmt(a[1])}) (xy {fmt(b[0])} {fmt(b[1])}))\n'
                f'    (stroke (width 0) (type default)) (uuid {q(uid(f"wire:{i}:{a}:{b}"))}))'
            )

        for i, (x, y) in enumerate(self.junctions):
            out.append(
                f'  (junction (at {fmt(x)} {fmt(y)}) (diameter 0) (color 0 0 0 0)\n'
                f'    (uuid {q(uid(f"junc:{i}:{x}:{y}"))}))'
            )

        for i, (x, y) in enumerate(self.no_connects):
            out.append(f'  (no_connect (at {fmt(x)} {fmt(y)}) (uuid {q(uid(f"nc:{i}:{x}:{y}"))}))')

        for i, (text, x, y, rot) in enumerate(self.labels):
            out.append(
                f'  (label {q(text)} (at {fmt(x)} {fmt(y)} {rot}) (fields_autoplaced yes)\n'
                f'    (effects (font (size 1.27 1.27)) (justify left bottom))\n'
                f'    (uuid {q(uid(f"lbl:{i}:{text}:{x}:{y}"))}))'
            )

        for i, (text, x, y, size, bold) in enumerate(self.texts):
            b = " bold" if bold else ""
            out.append(
                f'  (text {q(text)} (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0)\n'
                f'    (effects (font (size {fmt(size)} {fmt(size)}){b}) (justify left top))\n'
                f'    (uuid {q(uid(f"txt:{i}:{x}:{y}"))}))'
            )

        for inst in self.instances:
            is_pwr = inst["ref"].startswith(("#PWR", "#FLG"))
            x, y, rot = inst["x"], inst["y"], inst["rot"]
            if is_pwr:
                rx, ry = x, y + 3.81
                vx, vy = x, (y + 3.81) if inst["val"] == "GND" else (y - 3.81)
            else:
                rx = x + (inst["ref_dx"] if inst["ref_dx"] is not None else 0.0)
                ry = y + (inst["ref_dy"] if inst["ref_dy"] is not None else -3.81)
                vx = x + (inst["val_dx"] if inst["val_dx"] is not None else 0.0)
                vy = y + (inst["val_dy"] if inst["val_dy"] is not None else 3.81)

            j_ref = " (justify left)" if (not is_pwr and inst["ref_dx"] is not None and inst["ref_dx"] > 0) else (
                    " (justify right)" if (not is_pwr and inst["ref_dx"] is not None and inst["ref_dx"] < 0) else "")
            j_val = " (justify left)" if (not is_pwr and inst["val_dx"] is not None and inst["val_dx"] > 0) else (
                    " (justify right)" if (not is_pwr and inst["val_dx"] is not None and inst["val_dx"] < 0) else "")

            lines = [
                f'  (symbol (lib_id {q(inst["lib_id"])}) (at {fmt(x)} {fmt(y)} {rot}) (unit 1)',
                f'    (exclude_from_sim no) (in_bom {"no" if is_pwr else "yes"}) (on_board {"no" if (is_pwr or not inst["on_board"]) else "yes"}) (dnp no)',
                f'    (uuid {q(inst["uuid"])})',
                f'    (property "Reference" {q(inst["ref"])} (at {fmt(rx)} {fmt(ry)} 0) (effects (font (size 1.27 1.27)){j_ref}{" (hide yes)" if is_pwr else ""}))',
                f'    (property "Value" {q(inst["val"])} (at {fmt(vx)} {fmt(vy)} 0) (effects (font (size 1.27 1.27)){j_val}))',
                f'    (property "Footprint" {q(inst["footprint"])} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
                f'    (property "Datasheet" "~" (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            ]
            for pnum in self.pin_map[inst["lib_id"]]:
                lines.append(f'    (pin {q(pnum)} (uuid {q(uid(f"pin:{inst["ref"]}:{pnum}"))}))')
            if inst["lib_id"] == "Group3:ESP32_DevKit_V1_30pin":
                used = set(self.pin_map[inst["lib_id"]])
                for side in ("L", "R"):
                    for i in range(1, 16):
                        pn = f"{side}{i}"
                        if pn not in used:
                            lines.append(f'    (pin {q(pn)} (uuid {q(uid(f"pin:{inst["ref"]}:{pn}"))}))')
            lines.extend([
                '    (instances',
                '      (project "group3_power_node"',
                f'        (path {q("/" + root_uuid)} (reference {q(inst["ref"])}) (unit 1))',
                '      )',
                '    )',
                '  )',
            ])
            out.append("\n".join(lines))

        out.extend([
            '  (sheet_instances',
            '    (path "/" (page "1"))',
            '  )',
            ')',
            '',
        ])
        text = "\n".join(out)
        depth = 0
        in_str = False
        esc = False
        for ch in text:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    assert depth >= 0
        assert depth == 0 and not in_str
        return text


def build_group3_schematic() -> KiCadSchematic:
    s = KiCadSchematic()

    # =====================================================================
    # SECTION 1 (ROW 1): MOTOR BATTERY PACK (3S 18650 -> BMS -> F1 -> SW1 -> J1/J2 -> J3)
    # =====================================================================
    s.note("1. MOTOR PACK (PWR-1: 3S 18650 -> BMS -> F1 -> SW1 -> J1/J2 -> G1 TB6612FNG VM)", 20.32, 16.51, 1.75, bold=True)

    bt1 = s.place("Battery_3S_18650", "BT1", "3S_18650 (12.6V_max)", 33.02, 43.18,
                  ref_dx=0, ref_dy=-15.24, val_dx=0, val_dy=15.24, on_board=False)
    u1  = s.place("BMS_3S", "U1", "3S_BMS (>=10-20A)", 66.04, 43.18,
                  ref_dx=0, ref_dy=-15.24, val_dx=0, val_dy=15.24, on_board=False)
    for p in ("1", "2", "3", "4"):
        s.wire(s.pin_xy(bt1, p), s.pin_xy(u1, p))

    f1  = s.place("Fuse", "F1", "TBD_A (SYS-10)", 99.06, 38.10, ref_dy=-3.81, val_dy=3.81, on_board=False)
    sw1 = s.place("SW_SPST", "SW1", "SPST (>=10A)", 127.00, 38.10, ref_dy=-5.08, val_dy=3.81, on_board=False)
    j1  = s.place("Conn_01x02_L", "J1", "J_MOT_OUT (XT30-F)", 149.86, 40.64, ref_dy=-7.62, val_dy=7.62, on_board=False)

    s.wire(s.pin_xy(u1, "5"), s.pin_xy(f1, "1"))
    s.label("VBAT_PROT", (81.28, 38.10))
    s.wire(s.pin_xy(f1, "2"), s.pin_xy(sw1, "1"))
    s.label("VBAT_FUSED", (106.68, 38.10))
    s.wire(s.pin_xy(sw1, "2"), s.pin_xy(j1, "1"))

    p_u1_neg = s.pin_xy(u1, "6")
    p_j1_neg = s.pin_xy(j1, "2")
    s.route(p_u1_neg, (83.82, p_u1_neg[1]), (83.82, 53.34), (137.16, 53.34), (137.16, p_j1_neg[1]), p_j1_neg)
    s.label("MOT_PACK_NEG", (101.60, 53.34))

    j2 = s.place("Conn_01x02_R", "J2", "J_MOT_IN (XT30-M)", 177.80, 40.64,
                 footprint="Group3:PowerTerm_1x02_P5.08", ref_dy=-7.62, val_dy=7.62)
    j3 = s.place("Conn_01x02_L", "J3", "J_MOT (XT30-F, G1 VM)", 261.62, 40.64,
                 footprint="Group3:PowerTerm_1x02_P5.08", ref_dy=-7.62, val_dy=7.62)
    s.note("Mates w/ J1 (XT30-F) OR\n12V Bench Supply (SYS-6)", 149.86, 53.34, 1.10)

    j2_p1 = s.pin_xy(j2, "1")
    j2_p2 = s.pin_xy(j2, "2")
    j3_p1 = s.pin_xy(j3, "1")
    j3_p2 = s.pin_xy(j3, "2")

    s.wire(j2_p1, j3_p1)
    s.junction((195.58, j2_p1[1]))
    s.wire((195.58, j2_p1[1]), (195.58, 27.94))
    s.power("+V_PACK", 195.58, 27.94)
    s.junction((208.28, j2_p1[1]))
    s.wire((208.28, j2_p1[1]), (208.28, 27.94))
    s.power("PWR_FLAG", 208.28, 27.94)

    s.route(j2_p2, (190.50, j2_p2[1]), (190.50, 60.96))
    s.power("GND", 190.50, 60.96)
    s.junction((190.50, 60.96))
    s.wire((190.50, 60.96), (203.20, 60.96))
    s.power("PWR_FLAG", 203.20, 60.96)

    c4 = s.place("C_Polarized", "C4", "470uF 25V", 215.90, 50.80,
                 footprint="Group3:CP_Radial_D10_P5", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    c5 = s.place("C",           "C5", "100nF",     233.68, 50.80,
                 footprint="Group3:C_Disc_P2.54", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    for cx_inst in (c4, c5):
        p_top = s.pin_xy(cx_inst, "1")
        p_bot = s.pin_xy(cx_inst, "2")
        s.junction((p_top[0], j2_p1[1]))
        s.wire((p_top[0], j2_p1[1]), p_top)
        s.wire(p_bot, (p_bot[0], 60.96))
        s.power("GND", p_bot[0], 60.96)

    s.route(j3_p2, (248.92, j3_p2[1]), (248.92, 60.96))
    s.power("GND", 248.92, 60.96)

    # Top-right architecture, keying & charging summary box
    s.note(
        "SPLIT-POWER ARCHITECTURE & AS-BUILT HARDWARE (6x8 cm Perfboard, Rev 3.1):\n"
        "- Pack 1 (3S 12.6V, 16-18 AWG): feeds Group 1 motors (J3) + Pack ADC (R1/R2a+R2b) ONLY.\n"
        "- Pack 2 (2S 8.4V -> U2 LM2596 5V buck): feeds ALL 3 MCU boards + Lidar (zero motor sag!).\n"
        "- Power Switch: SPST rocker switch after F1 (SW1 >=10A); 2S via SW3 opt. or unplug J8/J9.\n"
        "- Star Ground (SYS-8): Row R10 bus joins Motor GND (J2-2), 2S Logic GND (J9-2) & ESP32 GND.\n"
        "- Buck U2: LM2596 3A STEP-DOWN (dial 5.05V unloaded & lock pot; verify PWR-6 4.75-5.25V load).\n"
        "- Charging: removable cells in Li-ion bay charger, OR 3S (12.6V) & 2S (8.4V) CC/CV chargers\n"
        "  via common-port BMS (never unattended). NEVER power 5V rail (JP1) and USB together!",
        279.40, 22.86, 1.10
    )

    # =====================================================================
    # SECTION 2 (ROW 2): 5 V LOGIC & LIDAR PACK (2S 18650 -> BMS -> F2 -> SW3 -> J8/J9 -> U2 -> J4/J5)
    # =====================================================================
    s.note("2. 5 V LOGIC & LIDAR PACK (2S 18650 -> BMS -> F2 -> J8/J9 -> LM2596 5 V BUCK -> J4, J5)",
           20.32, 76.20, 1.75, bold=True)

    bt2 = s.place("Battery_2S_18650", "BT2", "2S_18650 (8.4V_max)", 31.75, 104.14,
                  ref_dx=0, ref_dy=-12.70, val_dx=0, val_dy=12.70, on_board=False)
    u5  = s.place("BMS_2S", "U5", "2S_BMS (>=5-10A)", 62.23, 104.14,
                  ref_dx=0, ref_dy=-12.70, val_dx=0, val_dy=12.70, on_board=False)
    for p in ("1", "2", "3"):
        s.wire(s.pin_xy(bt2, p), s.pin_xy(u5, p))

    f2  = s.place("Fuse", "F2", "5A (Logic/Lidar)", 91.44, 101.60, ref_dy=-3.81, val_dy=3.81, on_board=False)
    sw3 = s.place("SW_SPST", "SW3", "SPST (>=5A)", 114.30, 101.60, ref_dy=-5.08, val_dy=3.81, on_board=False)
    j8  = s.place("Conn_01x02_L", "J8", "J_2S_OUT (T-Plug-F)", 137.16, 104.14, ref_dy=-7.62, val_dy=7.62, on_board=False)

    s.wire(s.pin_xy(u5, "4"), s.pin_xy(f2, "1"))
    s.label("V2S_PROT", (76.20, 101.60))
    s.wire(s.pin_xy(f2, "2"), s.pin_xy(sw3, "1"))
    s.label("V2S_FUSED", (99.06, 101.60))
    s.wire(s.pin_xy(sw3, "2"), s.pin_xy(j8, "1"))

    p_u5_neg = s.pin_xy(u5, "5")
    p_j8_neg = s.pin_xy(j8, "2")
    s.route(p_u5_neg, (78.74, p_u5_neg[1]), (78.74, 114.30), (124.46, 114.30), (124.46, p_j8_neg[1]), p_j8_neg)
    s.label("LOGIC_PACK_NEG", (93.98, 114.30))

    j9 = s.place("Conn_01x02_R", "J9", "J_2S_IN (T-Plug-M)", 165.10, 104.14,
                 footprint="Group3:PowerTerm_1x02_P5.08", ref_dy=-7.62, val_dy=7.62)
    s.note("Mates w/ J8 (T-Plug-F) OR\n7.4-12V Bench Supply", 137.16, 116.84, 1.10)

    u2 = s.place("Buck_5V_Module", "U2", "LM2596_Buck_5V_3A", 241.30, 104.14,
                 footprint="", ref_dy=-10.16, val_dy=10.16)
    j9_p1  = s.pin_xy(j9, "1")
    j9_p2  = s.pin_xy(j9, "2")
    u2_vin = s.pin_xy(u2, "1")
    u2_gnd = s.pin_xy(u2, "2")

    s.wire(j9_p1, u2_vin)
    s.junction((180.34, j9_p1[1]))
    s.wire((180.34, j9_p1[1]), (180.34, 91.44))
    s.power("+V_2S", 180.34, 91.44)
    s.junction((193.04, j9_p1[1]))
    s.wire((193.04, j9_p1[1]), (193.04, 91.44))
    s.power("PWR_FLAG", 193.04, 91.44)

    s.route(j9_p2, (177.80, j9_p2[1]), (177.80, 124.46))
    s.power("GND", 177.80, 124.46)

    c8 = s.place("C_Polarized", "C8", "470uF 16V", 193.04, 114.30,
                 footprint="Group3:CP_Radial_D10_P5", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    c9 = s.place("C",           "C9", "100nF",     210.82, 114.30,
                 footprint="Group3:C_Disc_P2.54", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    for cx_inst in (c8, c9):
        p_top = s.pin_xy(cx_inst, "1")
        p_bot = s.pin_xy(cx_inst, "2")
        s.junction((p_top[0], j9_p1[1]))
        s.wire((p_top[0], j9_p1[1]), p_top)
        s.wire(p_bot, (p_bot[0], 124.46))
        s.power("GND", p_bot[0], 124.46)

    s.route(u2_gnd, (223.52, u2_gnd[1]), (223.52, 124.46))
    s.power("GND", 223.52, 124.46)

    u2_vout = s.pin_xy(u2, "3")
    u2_ognd = s.pin_xy(u2, "4")
    s.wire(u2_vout, (292.10, u2_vout[1]))
    s.wire((292.10, u2_vout[1]), (292.10, 91.44))
    s.power("+5V", 292.10, 91.44)
    s.route(u2_ognd, (261.62, u2_ognd[1]), (261.62, 124.46))
    s.power("GND", 261.62, 124.46)

    c6 = s.place("C_Polarized", "C6", "470uF 16V", 269.24, 114.30,
                 footprint="Group3:CP_Radial_D10_P5", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    c7 = s.place("C",           "C7", "100nF",     287.02, 114.30,
                 footprint="Group3:C_Disc_P2.54", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    for cx_inst in (c6, c7):
        p_top = s.pin_xy(cx_inst, "1")
        p_bot = s.pin_xy(cx_inst, "2")
        s.junction((p_top[0], u2_vout[1]))
        s.wire((p_top[0], u2_vout[1]), p_top)
        s.wire(p_bot, (p_bot[0], 124.46))
        s.power("GND", p_bot[0], 124.46)

    # 5 V distribution headers (JST-XH-M; J6 AUX omitted — test PWR-6 load on J4 or J5)
    dist_5v = [
        ("J4", "J_5V_G1 (XH-M, G1)",     325.12,  93.98),
        ("J5", "J_5V_G2 (XH-M 3A, G2*)", 375.92,  93.98),
    ]
    for ref, val, cx, cy in dist_5v:
        jc = s.place("Conn_01x02_L", ref, val, cx, cy,
                     footprint="Group3:JST_XH_2P", ref_dy=-7.62, val_dy=7.62)
        p1 = s.pin_xy(jc, "1")
        p2 = s.pin_xy(jc, "2")
        s.wire((p1[0] - 7.62, p1[1]), p1)
        s.power("+5V", p1[0] - 7.62, p1[1])
        s.wire((p2[0] - 7.62, p2[1]), p2)
        s.wire((p2[0] - 7.62, p2[1]), (p2[0] - 7.62, p2[1] + 5.08))
        s.power("GND", p2[0] - 7.62, p2[1] + 5.08)

    s.note(
        "*J5 (22 AWG) -> Group 2 J1\n"
        "(LDS02RR + Nucleo E5V via\n"
        "G2 W1; Nucleo JP5 = E5V).\n"
        "PWR-6 2A load test on J4/J5.",
        325.12, 113.03, 1.15
    )

    # =====================================================================
    # SECTION 3 & 4 (ROW 3 LEFT): AS-BUILT ADC1 DIVIDERS & STOP BUTTON
    # =====================================================================
    s.note("3. ADC1 DIVIDERS (AS-BUILT STEP 3: 100k/20k & 12k/10k; PWR-2, PWR-7)", 20.32, 137.16, 1.50, bold=True)

    # Pack ADC: R1 (100k) top, R2a (10k) + R2b (10k) series (= 20k) bottom -> k = 0.1667
    r1  = s.place("R", "R1",  "100k", 35.56, 152.40, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r2a = s.place("R", "R2a", "10k",  35.56, 165.10, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r2b = s.place("R", "R2b", "10k",  35.56, 177.80, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    c1  = s.place("C", "C1",  "100nF (rec)", 60.96, 170.18, footprint="Group3:C_Disc_P2.54", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)

    s.wire(s.pin_xy(r1, "1"), (35.56, 146.05))
    s.power("+V_PACK", 35.56, 146.05)
    s.wire(s.pin_xy(r1, "2"), s.pin_xy(r2a, "1"))
    s.junction((35.56, 157.48))
    s.route((35.56, 157.48), (60.96, 157.48), s.pin_xy(c1, "1"))
    s.junction((60.96, 157.48))
    s.wire((60.96, 157.48), (76.20, 157.48))
    s.label("ADC_PACK", (76.20, 157.48))
    s.wire(s.pin_xy(r2a, "2"), s.pin_xy(r2b, "1"))
    s.wire(s.pin_xy(r2b, "2"), (35.56, 185.42))
    s.power("GND", 35.56, 185.42)
    s.wire(s.pin_xy(c1, "2"), (60.96, 185.42))
    s.power("GND", 60.96, 185.42)
    s.note("k = 20k/120k = 0.1667\n12.6V -> 2.10V (D34)\n(R2a+R2b = 20k series)", 78.74, 162.56, 1.10)

    # 5V Rail ADC: R3a (10k) + R3b (2k) series (= 12k) top, R4 (10k) bottom -> k = 0.4545
    r3a = s.place("R", "R3a", "10k", 35.56, 203.20, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r3b = s.place("R", "R3b", "2k",  35.56, 215.90, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r4  = s.place("R", "R4",  "10k", 35.56, 228.60, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    c2  = s.place("C", "C2",  "100nF (rec)", 60.96, 228.60, footprint="Group3:C_Disc_P2.54", ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)

    s.wire(s.pin_xy(r3a, "1"), (35.56, 196.85))
    s.power("+5V", 35.56, 196.85)
    s.wire(s.pin_xy(r3a, "2"), s.pin_xy(r3b, "1"))
    s.wire(s.pin_xy(r3b, "2"), s.pin_xy(r4, "1"))
    s.junction((35.56, 220.98))
    s.route((35.56, 220.98), (60.96, 220.98), s.pin_xy(c2, "1"))
    s.junction((60.96, 220.98))
    s.wire((60.96, 220.98), (76.20, 220.98))
    s.label("ADC_RAIL5", (76.20, 220.98))
    s.wire(s.pin_xy(r4, "2"), (35.56, 236.22))
    s.power("GND", 35.56, 236.22)
    s.wire(s.pin_xy(c2, "2"), (60.96, 236.22))
    s.power("GND", 60.96, 236.22)
    s.note("k = 10k/22k = 0.4545\n5.00V -> 2.27V (D35)\n(R3a+R3b = 12k series)", 78.74, 224.79, 1.10)

    # Section 4: Hardware Stop Button (Required for PWR-3, PWR-10, CAO-P-1..3)
    s.note("4. STOP BUTTON & EMI PULL-UP (PWR-3, PWR-10, CAO-P)", 20.32, 245.11, 1.50, bold=True)
    r7  = s.place("R", "R7", "10k", 68.58, 260.35, footprint="Group3:R_Axial_P10.16", ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    sw2 = s.place("SW_Push", "SW2", "STOP_BTN (NO)", 50.80, 267.97, footprint="Group3:SW_PUSH_6mm", ref_dy=-5.08, val_dy=3.81)
    s.wire(s.pin_xy(r7, "1"), (68.58, 252.73))
    s.power("+3V3", 68.58, 252.73)
    s.wire(s.pin_xy(r7, "2"), (68.58, 267.97))
    s.junction((68.58, 267.97))
    s.wire(s.pin_xy(sw2, "1"), (35.56, 267.97))
    s.wire((35.56, 267.97), (35.56, 273.05))
    s.power("GND", 35.56, 273.05)
    s.wire(s.pin_xy(sw2, "2"), (81.28, 267.97))
    s.label("STOP_BTN", (81.28, 267.97))
    s.note("R7 (10k) stiffens pull-up vs 20kHz motor EMI (0 us press delay).", 20.32, 278.13, 1.10)

    # =====================================================================
    # SECTION 5 (ROW 3 CENTER): 30-PIN DOIT ESP32 DEVKIT V1 ROBOT NODE + JP1 + LED
    # =====================================================================
    s.note("5. 30-PIN DOIT ESP32 DEVKIT V1 ROBOT NODE (15 PINS/SIDE: L1..L15, R1..R15)", 116.84, 137.16, 1.50, bold=True)

    u3 = s.place("ESP32_DevKit_V1_30pin", "U3", "ESP32-DevKit-V1 (30-pin)", 180.34, 190.50,
                 footprint="", ref_dy=-26.67, val_dy=26.67)

    p_u3_5v = s.pin_xy(u3, "L15")
    jp1 = s.place("Jumper_2", "JP1", "5V_RAIL_EN (No USB)", 121.92, p_u3_5v[1],
                  footprint="Group3:PinHeader_1x02", ref_dy=-6.35, val_dy=-3.81)
    s.wire((104.14, p_u3_5v[1]), s.pin_xy(jp1, "1"))
    s.power("+5V", 104.14, p_u3_5v[1])
    s.wire(s.pin_xy(jp1, "2"), p_u3_5v)
    s.label("U3_5V", (129.54, p_u3_5v[1]))
    s.junction((142.24, p_u3_5v[1]))
    s.wire((142.24, p_u3_5v[1]), (142.24, p_u3_5v[1] - 7.62))
    s.power("PWR_FLAG", 142.24, p_u3_5v[1] - 7.62)

    for pname, lname in (("L4", "ADC_PACK"), ("L5", "ADC_RAIL5"), ("L10", "STOP_BTN")):
        pt = s.pin_xy(u3, pname)
        s.wire((129.54, pt[1]), pt)
        s.label(lname, (129.54, pt[1]))

    p_u3_g1 = s.pin_xy(u3, "L14")
    s.route(p_u3_g1, (144.78, p_u3_g1[1]), (144.78, 218.44))
    s.power("GND", 144.78, 218.44)

    p_u3_g2 = s.pin_xy(u3, "R14")
    s.route(p_u3_g2, (215.90, p_u3_g2[1]), (215.90, 218.44))
    s.power("GND", 215.90, 218.44)

    p_u3_3v3 = s.pin_xy(u3, "R15")
    s.wire(p_u3_3v3, (223.52, p_u3_3v3[1]))
    s.power("+3V3", 223.52, p_u3_3v3[1])

    p_u3_tx = s.pin_xy(u3, "R5")
    p_u3_rx = s.pin_xy(u3, "R2")
    s.wire(p_u3_tx, (226.06, p_u3_tx[1]))
    s.label("CAN_TX", (226.06, p_u3_tx[1]))
    s.wire(p_u3_rx, (226.06, p_u3_rx[1]))
    s.label("CAN_RX", (226.06, p_u3_rx[1]))

    # =====================================================================
    # SECTION 6 (ROW 3 RIGHT): 4-PIN HEADER -> OFF-BOARD WCMCU-230 & J_CAN
    # =====================================================================
    s.note("6. 4-PIN HEADER -> OFF-BOARD WCMCU-230 (SN65HVD230) & CAN BUS (SYS-6, SYS-7)", 241.30, 137.16, 1.50, bold=True)

    # On-board 4-pin header at Perfboard Row R21, Cols 20..23 (1=3V3, 2=GND, 3=CTX, 4=CRX)
    j11 = s.place("Conn_01x04_CANMod", "J11", "J_CAN_MOD (1x4 Hdr)", 261.62, 190.50,
                  footprint="", ref_dy=-12.70, val_dy=12.70, on_board=True)
    p_j11_3v3 = s.pin_xy(j11, "1")
    p_j11_ctx = s.pin_xy(j11, "3")
    p_j11_crx = s.pin_xy(j11, "4")
    p_j11_gnd = s.pin_xy(j11, "2")

    s.route(p_j11_3v3, (243.84, p_j11_3v3[1]), (243.84, 172.72))
    s.power("+3V3", 243.84, 172.72)
    s.wire((238.76, p_j11_ctx[1]), p_j11_ctx)
    s.label("CAN_TX", (238.76, p_j11_ctx[1]))
    s.wire((238.76, p_j11_crx[1]), p_j11_crx)
    s.label("CAN_RX", (238.76, p_j11_crx[1]))
    s.route(p_j11_gnd, (243.84, p_j11_gnd[1]), (243.84, 208.28))
    s.power("GND", 243.84, 208.28)

    u4 = s.place("SN65HVD230", "U4", "WCMCU-230 (Off-Board)", 314.96, 190.50,
                 footprint="", ref_dy=-15.24, val_dy=15.24, on_board=False)

    p_u4_vcc = s.pin_xy(u4, "3")
    c3 = s.place("C", "C3", "100nF (on-mod)", 279.40, 167.64,
                 footprint="Group3:C_Disc_P2.54", ref_dx=-3.81, ref_dy=-1.27, val_dx=-3.81, val_dy=1.27, on_board=False)
    s.route(p_u4_vcc, (292.10, p_u4_vcc[1]), (292.10, 154.94))
    s.power("+3V3", 292.10, 154.94)
    s.junction((292.10, 160.02))
    s.route((292.10, 160.02), (279.40, 160.02), s.pin_xy(c3, "1"))
    s.wire(s.pin_xy(c3, "2"), (279.40, 175.26))
    s.power("GND", 279.40, 175.26)

    p_u4_d = s.pin_xy(u4, "1")
    p_u4_r = s.pin_xy(u4, "4")
    s.wire((281.94, p_u4_d[1]), p_u4_d)
    s.label("CAN_TX", (281.94, p_u4_d[1]))
    s.wire((281.94, p_u4_r[1]), p_u4_r)
    s.label("CAN_RX", (281.94, p_u4_r[1]))

    p_u4_gnd = s.pin_xy(u4, "2")
    s.route(p_u4_gnd, (292.10, p_u4_gnd[1]), (292.10, 208.28))
    s.power("GND", 292.10, 208.28)

    p_u4_ch = s.pin_xy(u4, "7")
    p_u4_cl = s.pin_xy(u4, "6")

    j7  = s.place("Conn_01x03_CAN", "J7",  "J_CAN_1 (XH-M, Bus)",   386.08, 187.96,
                  footprint="Group3:JST_XH_3P", ref_dy=-10.16, val_dy=10.16)
    j10 = s.place("Conn_01x03_CAN", "J10", "J_CAN_2 (XH-M, Opt.)",  386.08, 215.90,
                  footprint="Group3:JST_XH_3P", ref_dy=-10.16, val_dy=10.16)

    p_j7_ch  = s.pin_xy(j7, "1")
    p_j7_cl  = s.pin_xy(j7, "2")
    p_j7_gnd = s.pin_xy(j7, "3")
    p_j10_ch  = s.pin_xy(j10, "1")
    p_j10_cl  = s.pin_xy(j10, "2")
    p_j10_gnd = s.pin_xy(j10, "3")

    s.wire(p_u4_ch, p_j7_ch)
    s.label("CANH", (332.74, p_u4_ch[1]))
    s.wire(p_u4_cl, p_j7_cl)
    s.label("CANL", (332.74, p_u4_cl[1]))
    s.route(p_j7_gnd, (373.38, p_j7_gnd[1]), (373.38, 198.12))
    s.power("GND", 373.38, 198.12)

    s.junction((363.22, p_u4_ch[1]))
    s.route((363.22, p_u4_ch[1]), (363.22, p_j10_ch[1]), p_j10_ch)
    s.junction((368.30, p_u4_cl[1]))
    s.route((368.30, p_u4_cl[1]), (368.30, p_j10_cl[1]), p_j10_cl)
    s.route(p_j10_gnd, (370.84, p_j10_gnd[1]), (370.84, 228.60))
    s.power("GND", 370.84, 228.60)

    s.note(
        "SYS-7 & WCMCU-230 NOTES:\n"
        "- J11 (Perfboard R21 C20..23) plugs into off-board WCMCU-230 via 4-wire Dupont.\n"
        "- Uses WCMCU-230's built-in on-board SMD 120R termination (external JP2+R6 omitted!).\n"
        "- Bus: G1(120R) -- [T-drop G2, no 120R] -- G3(WCMCU 120R) => ~60 Ohm power-off.",
        241.30, 220.98, 1.12
    )

    # =====================================================================
    # BOTTOM ENGINEERING & STANDALONE BENCH NOTES (Left of Title Block)
    # =====================================================================
    s.note(
        "AS-BUILT 30-PIN ESP32, STAR-GND & BENCH NOTES (Rev 3.1, 6x8 cm Perfboard):\n"
        "- U3 is 30-pin DOIT ESP32 DevKit V1 (15 pins/side; only 9 pins wired, LED omitted).\n"
        "- Star GND (SYS-8): Row R10 bus joins J2-2 (3S), J9-2 (2S), U2 GND, U3 L14/R14 & J11-2.\n"
        "- Measure real divider ratios with multimeter & set in `idf.py menuconfig` (PWR-7:\n"
        "  Pack nom=1667 [100k/20k], 5V Rail nom=4545 [12k/10k]). Add C1/C2 100nF if available.\n"
        "- Standalone bench: remove JP1 before plugging USB; feed 12V to J2 so ADC_PACK != 0V.",
        111.76, 246.38, 1.10
    )

    return s


def write_project_file(path: Path):
    proj = {
        "board": {"3dviewports": [], "design_settings": {}, "ipc2581": {}, "layer_presets": [], "viewports": []},
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "erc": {"erc_exclusions": [], "meta": {"version": 0}, "pin_map": [], "rule_severities": {}},
        "libraries": {"pinned_footprint_libs": ["Group3"], "pinned_symbol_libs": ["Group3"]},
        "meta": {"filename": path.name, "version": 1},
        "net_settings": {"classes": [{"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25,
                                      "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
                                      "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                                      "name": "Default", "pcb_color": "rgba(0, 0, 0, 0.000)",
                                      "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": 0.25,
                                      "via_diameter": 0.8, "via_drill": 0.4, "wire_width": 6}],
                         "meta": {"version": 3}},
        "pcbnew": {"last_paths": {}, "page_layout_descr_file": ""},
        "schematic": {"annotate_start_num": 0, "drawing": {"default_line_thickness": 6.0,
                                                           "default_text_size": 50.0,
                                                           "intersheets_ref_own_page": False,
                                                           "intersheets_ref_prefix": "",
                                                           "intersheets_ref_short": False,
                                                           "intersheets_ref_show": False,
                                                           "intersheets_ref_suffix": "",
                                                           "junction_size_choice": 3,
                                                           "label_size_ratio": 0.375,
                                                           "pin_symbol_size": 25.0,
                                                           "text_offset_ratio": 0.15},
                      "legacy_lib_dir": "", "legacy_lib_list": [],
                      "meta": {"version": 1}, "net_format_name": "",
                      "page_layout_descr_file": "", "plot_directory": "",
                      "spice_current_sheet_as_root": False, "spice_external_command": "spice \"%I\"",
                      "spice_model_current_sheet_as_root": True, "spice_save_all_currents": False,
                      "spice_save_all_dissipations": False, "spice_save_all_voltages": False,
                      "subpart_first_id": 65, "subpart_id_separator": 0},
        "sheets": [[uid("schematic:root"), "Root"]],
        "text_variables": {},
    }
    path.write_text(json.dumps(proj, indent=2) + "\n", encoding="utf-8")


def write_sym_lib_table(path: Path):
    content = (
        "(sym_lib_table\n"
        "  (version 7)\n"
        '  (lib (name "Group3")(type "KiCad")(uri "${KIPRJMOD}/Group3.kicad_sym")(options "")(descr "Group 3 Robot Power & Node Symbols"))\n'
        ")\n"
    )
    path.write_text(content, encoding="utf-8")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sch = build_group3_schematic()
    SYM_PATH.write_text(render_symbol_library(sch.sym_defs), encoding="utf-8")
    write_sym_lib_table(TBL_PATH)
    SCH_PATH.write_text(sch.render(), encoding="utf-8")
    write_project_file(PRO_PATH)
    print(f"[PASS] Generated KiCad library:   {SYM_PATH}")
    print(f"[PASS] Generated sym-lib-table:   {TBL_PATH}")
    print(f"[PASS] Generated KiCad project:   {PRO_PATH}")
    print(f"[PASS] Generated KiCad schematic: {SCH_PATH} "
          f"({len(sch.instances)} symbols, {len(sch.wires)} wires, {len(sch.junctions)} junctions)")


if __name__ == "__main__":
    main()
