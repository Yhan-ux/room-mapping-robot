"""Generate a clean, self-contained KiCad 8/9/10 schematic project for Group 3 (Power & Robot Node).

Outputs (in docs/kicad/):
  - Group3.kicad_sym              (project-local KiCad symbol library)
  - sym-lib-table                 (registers ${KIPRJMOD}/Group3.kicad_sym -> 0 ERC warnings!)
  - group3_power_node.kicad_pro   (KiCad project file)
  - group3_power_node.kicad_sch   (KiCad schematic, A3 landscape)

Verified against:
  - Spec `docs/project-2026-overview.pdf` (PWR-1, PWR-2, PWR-6, PWR-7, SYS-6..8, Sec. 9 & 10.1)
  - Official Espressif ESP32-DevKitC V4 38-pin J2/J3 header pinout
  - Official TI SN65HVD230 8-pin transceiver pinout (with Rs=GND and 120R jumper JP2)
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
                     footprint="", desc="", plen=2.54, name_offset=1.016):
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

    # 2. C (vertical capacitor)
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
        "Buck_5V_Module", "U", "Buck_12V_to_5V_3A", 25.40, 15.24,
        left_pins=[
            ("1", "VIN+", "power_in",  2.54),
            ("2", "VIN-", "power_in", -2.54),
        ],
        right_pins=[
            ("3", "VOUT+(5V)",  "power_out",  2.54),
            ("4", "VOUT-(GND)", "power_in",  -2.54),
        ],
        desc="Step-down 12.6V to 5.0V buck converter (>= 3A, 4.75-5.25V PWR-6)"
    ))
    add(*build_box_symbol(
        "ESP32_DevKitC_V4", "U", "ESP32-DevKitC-V4", 45.72, 45.72,
        left_pins=[
            ("J2-19", "5V",            "power_in",  17.78),
            ("J2-5",  "IO34/ADC1_CH6", "input",     10.16),
            ("J2-6",  "IO35/ADC1_CH7", "input",      2.54),
            ("J2-11", "IO27/STOP",     "input",     -5.08),
            ("J2-9",  "IO25/LED",      "output",   -12.70),
            ("J2-14", "GND",           "power_in", -17.78),
        ],
        right_pins=[
            ("J2-1",  "3V3",           "power_out",  17.78),
            ("J3-6",  "IO21/TWAI_TX",  "output",      7.62),
            ("J3-3",  "IO22/TWAI_RX",  "input",      -2.54),
            ("J3-1",  "GND",           "power_in",  -12.70),
            ("J3-7",  "GND",           "power_in",  -17.78),
        ],
        plen=7.62,
        desc="Espressif ESP32-DevKitC V4 (ESP32-WROOM-32, 38-pin J2/J3)"
    ))
    add(*build_box_symbol(
        "SN65HVD230", "U", "SN65HVD230", 25.40, 25.40,
        left_pins=[
            ("3", "VCC",  "power_in",  7.62),
            ("1", "D",    "input",     2.54),
            ("4", "R",    "output",   -2.54),
            ("2", "GND",  "power_in", -7.62),
        ],
        right_pins=[
            ("7", "CANH", "bidirectional",  7.62),
            ("6", "CANL", "bidirectional",  2.54),
            ("5", "VREF", "output",        -2.54),
            ("8", "Rs",   "input",         -7.62),
        ],
        desc="TI SN65HVD230 3.3V CAN transceiver module (Rs=GND, 500 kbit/s)"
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

    for pname in ("+V_PACK", "+5V", "+3V3"):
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
              ref_dx=None, ref_dy=None, val_dx=None, val_dy=None):
        inst = {
            "lib_id": "Group3:" + sym_name, "ref": ref, "val": val,
            "x": float(x), "y": float(y), "rot": rot, "footprint": footprint,
            "ref_dx": ref_dx, "ref_dy": ref_dy, "val_dx": val_dx, "val_dy": val_dy,
            "uuid": uid(f"inst:{ref}:{x}:{y}"),
        }
        self.instances.append(inst)
        return inst

    def power(self, sym_name, x, y):
        prefix = "#FLG" if sym_name == "PWR_FLAG" else "#PWR"
        ref = f"{prefix}{self.pwr_idx:03d}"
        self.pwr_idx += 1
        return self.place(sym_name, ref, sym_name, x, y, rot=0)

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
            '    (title "Group 3: Power Distribution, 5 V Rail & ESP32 Robot Node")',
            '    (date "2026-12-01")',
            '    (rev "1.0-DRAFT")',
            '    (company "Room-Mapping Robot - Group 3 (PWR-1, PWR-2, PWR-6, PWR-7, SYS-6..8)")',
            '    (comment 1 "Verify fuse rating, divider ratios & 120R CAN termination (SYS-7) before print")',
            '    (comment 2 "SAFETY: Remove JP1 before USB. Never power 5V rail & USB simultaneously.")',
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
                f'    (exclude_from_sim no) (in_bom {"no" if is_pwr else "yes"}) (on_board {"no" if is_pwr else "yes"}) (dnp no)',
                f'    (uuid {q(inst["uuid"])})',
                f'    (property "Reference" {q(inst["ref"])} (at {fmt(rx)} {fmt(ry)} 0) (effects (font (size 1.27 1.27)){j_ref}{" (hide yes)" if is_pwr else ""}))',
                f'    (property "Value" {q(inst["val"])} (at {fmt(vx)} {fmt(vy)} 0) (effects (font (size 1.27 1.27)){j_val}))',
                f'    (property "Footprint" {q(inst["footprint"])} (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
                f'    (property "Datasheet" "~" (at {fmt(x)} {fmt(y)} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            ]
            for pnum in self.pin_map[inst["lib_id"]]:
                lines.append(f'    (pin {q(pnum)} (uuid {q(uid(f"pin:{inst["ref"]}:{pnum}"))}))')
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
    # SECTION 1 & 2 (TOP): BATTERY PACK, BMS, FUSE, SWITCH, J1/J2, 5V BUCK
    # =====================================================================
    s.note("1. BATTERY PACK ASSEMBLY (PWR-1: 3S 18650 -> BMS -> FUSE -> SWITCH -> J1)", 25.4, 20.32, 2.0, bold=True)
    s.note("2. POWER DISTRIBUTION & 5 V BUCK RAIL (SYS-6, SYS-8, PWR-6)", 193.04, 20.32, 2.0, bold=True)

    bt1 = s.place("Battery_3S_18650", "BT1", "3S_18650 (12.6V_max)", 38.10, 50.80,
                  ref_dx=0, ref_dy=-15.24, val_dx=0, val_dy=15.24)
    u1  = s.place("BMS_3S", "U1", "3S_BMS_Prot", 76.20, 50.80,
                  ref_dx=0, ref_dy=-15.24, val_dx=0, val_dy=15.24)

    for p in ("1", "2", "3", "4"):
        s.wire(s.pin_xy(bt1, p), s.pin_xy(u1, p))

    # Spaced cleanly so VBAT_PROT and VBAT_FUSED never touch F1 or SW1
    f1  = s.place("Fuse", "F1", "TBD_A (SYS-10)", 114.30, 45.72, ref_dy=-3.81, val_dy=3.81)
    sw1 = s.place("SW_SPST", "SW1", "Main_Power_SW", 147.32, 45.72, ref_dy=-5.08, val_dy=3.81)
    j1  = s.place("Conn_01x02_L", "J1", "J_PACK_OUT", 172.72, 48.26, ref_dy=-7.62, val_dy=7.62)

    s.wire(s.pin_xy(u1, "5"), s.pin_xy(f1, "1"))
    s.label("VBAT_PROT", (93.98, 45.72))
    s.wire(s.pin_xy(f1, "2"), s.pin_xy(sw1, "1"))
    s.label("VBAT_FUSED", (124.46, 45.72))
    s.wire(s.pin_xy(sw1, "2"), s.pin_xy(j1, "1"))

    p_minus = s.pin_xy(u1, "6")
    j1_gnd  = s.pin_xy(j1, "2")
    s.route(p_minus, (96.52, p_minus[1]), (96.52, 58.42), (160.02, 58.42), (160.02, j1_gnd[1]), j1_gnd)
    s.junction((96.52, 58.42))
    s.wire((96.52, 58.42), (96.52, 66.04))
    s.power("GND", 96.52, 66.04)

    # J2 Power Input (Pack / 12 V Bench Supply, SYS-6) -> U2 Buck
    j2 = s.place("Conn_01x02_R", "J2", "J_PWR_IN (Pack/Bench)", 200.66, 48.26, ref_dy=-7.62, val_dy=7.62)
    s.note("Mates with J1 (Pack) OR\n12 V Bench Supply (SYS-6)", 180.34, 62.23, 1.27)

    u2 = s.place("Buck_5V_Module", "U2", "Buck_12V_to_5V (>=3A)", 251.46, 48.26,
                 ref_dy=-10.16, val_dy=10.16)
    j2_p1 = s.pin_xy(j2, "1")
    j2_p2 = s.pin_xy(j2, "2")
    u2_vin = s.pin_xy(u2, "1")
    u2_gnd = s.pin_xy(u2, "2")

    s.wire(j2_p1, u2_vin)
    s.junction((218.44, j2_p1[1]))
    s.wire((218.44, j2_p1[1]), (218.44, 38.10))
    s.power("+V_PACK", 218.44, 38.10)
    s.junction((228.60, j2_p1[1]))
    s.wire((228.60, j2_p1[1]), (228.60, 38.10))
    s.power("PWR_FLAG", 228.60, 38.10)

    s.wire(j2_p2, u2_gnd)
    s.junction((220.98, j2_p2[1]))
    s.wire((220.98, j2_p2[1]), (220.98, 60.96))
    s.power("GND", 220.98, 60.96)

    u2_vout = s.pin_xy(u2, "3")
    u2_ognd = s.pin_xy(u2, "4")
    s.wire(u2_vout, (279.40, u2_vout[1]))
    s.power("+5V", 279.40, u2_vout[1])
    s.wire(u2_ognd, (279.40, u2_ognd[1]))
    s.wire((279.40, u2_ognd[1]), (279.40, 60.96))
    s.power("GND", 279.40, 60.96)

    dist_conns = [
        ("J3", "J_MOT (G1 TB6612 VM)",  "+V_PACK", 320.04, 38.10),
        ("J4", "J_5V_G1 (Drive ESP32)", "+5V",     320.04, 60.96),
        ("J5", "J_5V_G2 (Nucleo E5V*)", "+5V",     378.46, 38.10),
        ("J6", "J_5V_LD (LDS02RR 5V)",  "+5V",     378.46, 60.96),
    ]
    for ref, val, pwr_net, cx, cy in dist_conns:
        jc = s.place("Conn_01x02_L", ref, val, cx, cy, ref_dy=-7.62, val_dy=7.62)
        p1 = s.pin_xy(jc, "1")
        p2 = s.pin_xy(jc, "2")
        s.wire((p1[0] - 7.62, p1[1]), p1)
        s.power(pwr_net, p1[0] - 7.62, p1[1])
        s.wire((p2[0] - 7.62, p2[1]), p2)
        s.wire((p2[0] - 7.62, p2[1]), (p2[0] - 7.62, p2[1] + 5.08))
        s.power("GND", p2[0] - 7.62, p2[1] + 5.08)

    s.note("*Nucleo JP5 must be set to E5V. NEVER connect 5V rail & USB at the same time (Spec Sec. 9).",
           292.10, 78.74, 1.35, bold=True)

    # =====================================================================
    # SECTION 3 & 4 (LEFT): ADC1 DIVIDERS (PWR-2, PWR-7, DSP-P) & STOP BTN
    # =====================================================================
    s.note("3. ADC1 VOLTAGE DIVIDERS & 100 nF ANTI-ALIASING CAPS (PWR-2, PWR-7, DSP-P)", 25.4, 91.44, 1.8, bold=True)

    r1 = s.place("R", "R1", "100k 1%", 45.72, 114.30, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r2 = s.place("R", "R2", "20k 1%",  45.72, 134.62, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    c1 = s.place("C", "C1", "100nF",   73.66, 134.62, ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)

    s.wire(s.pin_xy(r1, "1"), (45.72, 104.14))
    s.power("+V_PACK", 45.72, 104.14)
    s.wire(s.pin_xy(r1, "2"), s.pin_xy(r2, "1"))
    s.junction((45.72, 124.46))
    s.route((45.72, 124.46), (73.66, 124.46), s.pin_xy(c1, "1"))
    s.junction((73.66, 124.46))
    s.wire((73.66, 124.46), (88.90, 124.46))
    s.label("ADC_PACK", (88.90, 124.46))
    s.wire(s.pin_xy(r2, "2"), (45.72, 144.78))
    s.power("GND", 45.72, 144.78)
    s.wire(s.pin_xy(c1, "2"), (73.66, 144.78))
    s.power("GND", 73.66, 144.78)
    s.note("k = 20k/120k = 0.1667\n12.6V -> 2.10V (fc = 95 Hz)", 27.94, 152.40, 1.27)

    r3 = s.place("R", "R3", "22k 1%", 45.72, 177.80, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    r4 = s.place("R", "R4", "18k 1%", 45.72, 198.12, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    c2 = s.place("C", "C2", "100nF",  73.66, 198.12, ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)

    s.wire(s.pin_xy(r3, "1"), (45.72, 167.64))
    s.power("+5V", 45.72, 167.64)
    s.wire(s.pin_xy(r3, "2"), s.pin_xy(r4, "1"))
    s.junction((45.72, 187.96))
    s.route((45.72, 187.96), (73.66, 187.96), s.pin_xy(c2, "1"))
    s.junction((73.66, 187.96))
    s.wire((73.66, 187.96), (88.90, 187.96))
    s.label("ADC_RAIL5", (88.90, 187.96))
    s.wire(s.pin_xy(r4, "2"), (45.72, 208.28))
    s.power("GND", 45.72, 208.28)
    s.wire(s.pin_xy(c2, "2"), (73.66, 208.28))
    s.power("GND", 73.66, 208.28)
    s.note("k = 18k/40k = 0.4500\n5.00V -> 2.25V (fc = 161 Hz)", 27.94, 215.90, 1.27)

    s.note("4. STOP BUTTON (PWR-3, CAO-P)", 25.4, 231.14, 1.8, bold=True)
    sw2 = s.place("SW_Push", "SW2", "STOP_BTN (NO)", 63.50, 246.38, ref_dy=-5.08, val_dy=3.81)
    s.wire(s.pin_xy(sw2, "1"), (45.72, 246.38))
    s.wire((45.72, 246.38), (45.72, 254.00))
    s.power("GND", 45.72, 254.00)
    s.wire(s.pin_xy(sw2, "2"), (88.90, 246.38))
    s.label("STOP_BTN", (88.90, 246.38))

    # =====================================================================
    # SECTION 5 (CENTER): ESP32-DEVKITC V4 ROBOT NODE + JP1 + LED
    # =====================================================================
    s.note("5. ESP32-DEVKITC V4 ROBOT NODE (OFFICIAL J2/J3 PINOUT)", 147.32, 91.44, 1.8, bold=True)

    u3 = s.place("ESP32_DevKitC_V4", "U3", "ESP32-DevKitC-V4", 190.50, 154.94,
                 ref_dy=-26.67, val_dy=26.67)

    # USB-safety isolation jumper JP1 on U3 5V input (J2-19 at x=160.02, y=137.16)
    p_u3_5v = s.pin_xy(u3, "J2-19")
    jp1 = s.place("Jumper_2", "JP1", "5V_RAIL_EN (Remove for USB)", 134.62, p_u3_5v[1],
                  ref_dy=-6.35, val_dy=-3.81)
    s.wire((116.84, p_u3_5v[1]), s.pin_xy(jp1, "1"))
    s.power("+5V", 116.84, p_u3_5v[1])
    s.wire(s.pin_xy(jp1, "2"), p_u3_5v)
    s.junction((152.40, p_u3_5v[1]))
    s.wire((152.40, p_u3_5v[1]), (152.40, p_u3_5v[1] - 7.62))
    s.power("PWR_FLAG", 152.40, p_u3_5v[1] - 7.62)

    # ADC_PACK, ADC_RAIL5, STOP_BTN
    for pname, lname in (("J2-5", "ADC_PACK"), ("J2-6", "ADC_RAIL5"), ("J2-11", "STOP_BTN")):
        pt = s.pin_xy(u3, pname)
        s.wire((139.70, pt[1]), pt)
        s.label(lname, (139.70, pt[1]))

    # Status LED on U3 J2-9 (IO25)
    p_u3_25 = s.pin_xy(u3, "J2-9")
    r5 = s.place("R", "R5", "330R", 139.70, 182.88, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    d1 = s.place("LED", "D1", "STATUS_LED", 139.70, 200.66, ref_dx=3.81, ref_dy=-1.27, val_dx=3.81, val_dy=1.27)
    s.route(p_u3_25, (139.70, p_u3_25[1]), s.pin_xy(r5, "1"))
    s.wire(s.pin_xy(r5, "2"), s.pin_xy(d1, "2"))
    s.wire(s.pin_xy(d1, "1"), (139.70, 210.82))
    s.power("GND", 139.70, 210.82)

    # U3 GNDs
    p_u3_g1 = s.pin_xy(u3, "J2-14")
    s.route(p_u3_g1, (154.94, p_u3_g1[1]), (154.94, 182.88))
    s.power("GND", 154.94, 182.88)

    p_u3_g2 = s.pin_xy(u3, "J3-1")
    p_u3_g3 = s.pin_xy(u3, "J3-7")
    s.route(p_u3_g2, (226.06, p_u3_g2[1]), (226.06, 182.88))
    s.wire(p_u3_g3, (226.06, p_u3_g3[1]))
    s.junction((226.06, p_u3_g3[1]))
    s.power("GND", 226.06, 182.88)

    # U3 3V3, CAN_TX, CAN_RX
    p_u3_3v3 = s.pin_xy(u3, "J2-1")
    s.wire(p_u3_3v3, (233.68, p_u3_3v3[1]))
    s.power("+3V3", 233.68, p_u3_3v3[1])

    p_u3_tx = s.pin_xy(u3, "J3-6")
    p_u3_rx = s.pin_xy(u3, "J3-3")
    s.wire(p_u3_tx, (236.22, p_u3_tx[1]))
    s.label("CAN_TX", (236.22, p_u3_tx[1]))
    s.wire(p_u3_rx, (236.22, p_u3_rx[1]))
    s.label("CAN_RX", (236.22, p_u3_rx[1]))

    # =====================================================================
    # SECTION 6 (RIGHT): SN65HVD230 CAN TRANSCEIVER, 120R JUMPER & J7 CAN
    # =====================================================================
    s.note("6. CAN TRANSCEIVER (SN65HVD230), TERMINATION (SYS-7) & J_CAN (SYS-6)", 256.54, 91.44, 1.8, bold=True)

    u4 = s.place("SN65HVD230", "U4", "SN65HVD230", 297.18, 154.94,
                 ref_dy=-15.24, val_dy=15.24)

    p_u4_vcc = s.pin_xy(u4, "3")
    c3 = s.place("C", "C3", "100nF", 274.32, 134.62, ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)
    s.wire((266.70, p_u4_vcc[1]), p_u4_vcc)
    s.junction((274.32, p_u4_vcc[1]))
    s.wire((274.32, p_u4_vcc[1]), s.pin_xy(c3, "2"))
    s.wire((266.70, p_u4_vcc[1]), (266.70, 124.46))
    s.power("+3V3", 266.70, 124.46)
    s.route(s.pin_xy(c3, "1"), (274.32, 124.46), (284.48, 124.46), (284.48, 129.54))
    s.power("GND", 284.48, 129.54)

    p_u4_d = s.pin_xy(u4, "1")
    p_u4_r = s.pin_xy(u4, "4")
    s.wire((261.62, p_u4_d[1]), p_u4_d)
    s.label("CAN_TX", (261.62, p_u4_d[1]))
    s.wire((261.62, p_u4_r[1]), p_u4_r)
    s.label("CAN_RX", (261.62, p_u4_r[1]))

    p_u4_gnd = s.pin_xy(u4, "2")
    s.route(p_u4_gnd, (276.86, p_u4_gnd[1]), (276.86, 170.18))
    s.power("GND", 276.86, 170.18)

    s.no_connect(s.pin_xy(u4, "5"))

    p_u4_rs = s.pin_xy(u4, "8")
    s.route(p_u4_rs, (317.50, p_u4_rs[1]), (317.50, 170.18))
    s.power("GND", 317.50, 170.18)

    p_u4_ch = s.pin_xy(u4, "7")
    p_u4_cl = s.pin_xy(u4, "6")

    j7 = s.place("Conn_01x03_CAN", "J7", "J_CAN (500kbit/s)", 381.00, 152.40,
                 ref_dy=-10.16, val_dy=10.16)
    p_j7_ch  = s.pin_xy(j7, "1")
    p_j7_cl  = s.pin_xy(j7, "2")
    p_j7_gnd = s.pin_xy(j7, "3")

    s.wire(p_u4_ch, p_j7_ch)
    s.wire(p_u4_cl, p_j7_cl)
    s.route(p_j7_gnd, (363.22, p_j7_gnd[1]), (363.22, 170.18))
    s.power("GND", 363.22, 170.18)

    jp2 = s.place("Jumper_2", "JP2", "CAN_TERM_EN", 332.74, 129.54, rot=90,
                  ref_dx=-3.81, ref_dy=0.0, val_dx=-7.62, val_dy=0.0)
    r6  = s.place("R", "R6", "120R", 347.98, 129.54,
                  ref_dx=2.54, ref_dy=-1.27, val_dx=2.54, val_dy=1.27)

    s.junction((332.74, p_u4_ch[1]))
    s.wire((332.74, p_u4_ch[1]), s.pin_xy(jp2, "1"))
    s.route(s.pin_xy(jp2, "2"), (332.74, 119.38), (347.98, 119.38), s.pin_xy(r6, "1"))
    s.junction((347.98, p_u4_cl[1]))
    s.wire(s.pin_xy(r6, "2"), (347.98, p_u4_cl[1]))

    s.note("SYS-7: Fit JP2 (120R) ONLY if Robot Node\nis at a physical end of the CAN bus.\nPower-off R(CANH, CANL) must read ~60 Ohm.",
           314.96, 177.80, 1.27)

    # =====================================================================
    # BOTTOM ENGINEERING NOTES
    # =====================================================================
    s.note(
        "PIN & SAFETY NOTES (Spec Section 9 & ESP32 Datasheet):\n"
        "- ADC1 only (GPIO34/35): ADC2 is disabled while Wi-Fi runs. Never use GPIO6-11 (SPI flash) or strapping pins 0/2/5/12/15.\n"
        "- Measure real divider ratios R2/(R1+R2) and R4/(R3+R4) with a multimeter and set them in `idf.py menuconfig` (PWR-7).\n"
        "- All grounds (Pack-, BMS P-, Buck GND, ESP32 GND, SN65HVD230 GND, J_CAN GND, Group 1/2 GND) share one common ground (SYS-8).",
        147.32, 236.22, 1.35
    )

    return s


def write_project_file(path: Path):
    proj = {
        "board": {"3dviewports": [], "design_settings": {}, "ipc2581": {}, "layer_presets": [], "viewports": []},
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "erc": {"erc_exclusions": [], "meta": {"version": 0}, "pin_map": [], "rule_severities": {}},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": ["Group3"]},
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
