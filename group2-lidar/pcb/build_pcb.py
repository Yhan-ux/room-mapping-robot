#!/usr/bin/env python3
"""
Generate the Group 2 Lidar Interface Board KiCad 10 schematic and routed 2-layer PCB.

Outputs (in the same folder by default):
  - lidar_interface.kicad_sch   (synchronized PCB schematic, Rev D circuit: Q1=AO3400, A3=SN65HVD230 VP230 1x6 module)
  - lidar_interface.kicad_pcb   (60 x 45 mm 2-layer PCB, 4x M3 mounting holes, solid B.Cu GND plane)

Re-run this script after any layout change and verify with `kicad-cli pcb drc`.
"""
import argparse
import math
import os
import re
import uuid
from pathlib import Path

# ---------------------------------------------------------------------------
# Configurable mechanical parameters
# ---------------------------------------------------------------------------
BOARD_W = 60.0
BOARD_H = 45.0
CORNER_R = 2.0
ORIGIN_X = 100.0
ORIGIN_Y = 80.0
# Physical SN65HVD230 (VP230) blue breakout module: single-row 1x06 2.54 mm header
# Pin order (top view, header along bottom edge, VP230 IC above): 1:3V3, 2:GND, 3:CTX, 4:CRX, 5:CANH, 6:CANL
CAN_MOD_PIN_PITCH_MM = 2.54

SHEET_UUID = "a1b2c3d4-2026-4f46-9a22-000000000001"
PROJECT_NAME = "lidar_interface"

KICAD_SHARE = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0" / "share" / "kicad"
SYM_DIR = KICAD_SHARE / "symbols"
FP_DIR = KICAD_SHARE / "footprints"


def uid(tag: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"group2.lidar.pcb.{tag}"))


# ---------------------------------------------------------------------------
# S-expression helpers for KiCad 10 symbol & footprint loading
# ---------------------------------------------------------------------------
def extract_sexpr(text: str, head_pattern: str) -> str:
    m = re.search(head_pattern, text)
    if not m:
        raise RuntimeError(f"Could not find {head_pattern}")
    i = m.start()
    depth = 0
    in_str = False
    esc = False
    for j in range(i, len(text)):
        ch = text[j]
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
                if depth == 0:
                    return text[i : j + 1]
    raise RuntimeError(f"Unbalanced s-expr for {head_pattern}")


def load_lib_symbol(sym_file: Path, lib_prefix: str, sym_name: str) -> str:
    text = sym_file.read_text(encoding="utf-8")
    blk = extract_sexpr(text, r'\(symbol "' + re.escape(sym_name) + r'"')
    # Prefix top-level symbol name with lib_prefix:
    blk = blk.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_prefix}:{sym_name}"', 1)
    # Remove any (extends ...) if present (we avoid extended symbols by using base symbols directly)
    return blk


def indent_block(text: str, prefix: str = "\t\t") -> str:
    return "\n".join(prefix + line if line.strip() else "" for line in text.splitlines())


# ---------------------------------------------------------------------------
# Schematic generation (lidar_interface.kicad_sch)
# ---------------------------------------------------------------------------
def sch_wire(x1, y1, x2, y2, tag):
    return (
        f'\t(wire\n'
        f'\t\t(pts (xy {x1:g} {y1:g}) (xy {x2:g} {y2:g}))\n'
        f'\t\t(stroke (width 0) (type default))\n'
        f'\t\t(uuid "{uid("w." + tag)}")\n'
        f'\t)\n'
    )


def sch_junc(x, y, tag):
    return (
        f'\t(junction\n'
        f'\t\t(at {x:g} {y:g})\n'
        f'\t\t(diameter 0)\n'
        f'\t\t(color 0 0 0 0)\n'
        f'\t\t(uuid "{uid("jn." + tag)}")\n'
        f'\t)\n'
    )


def sch_label(name, x, y, angle, justify, tag):
    return (
        f'\t(label "{name}"\n'
        f'\t\t(at {x:g} {y:g} {angle})\n'
        f'\t\t(effects (font (size 1.27 1.27)) (justify {justify}))\n'
        f'\t\t(uuid "{uid("lb." + tag)}")\n'
        f'\t)\n'
    )


def sch_text(txt, x, y, size=1.27, bold=False, tag=""):
    b = "\n\t\t\t\t(bold yes)" if bold else ""
    esc = txt.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return (
        f'\t(text "{esc}"\n'
        f'\t\t(exclude_from_sim no)\n'
        f'\t\t(at {x:g} {y:g} 0)\n'
        f'\t\t(effects (font (size {size:g} {size:g}){b}) (justify left top))\n'
        f'\t\t(uuid "{uid("tx." + tag)}")\n'
        f'\t)\n'
    )


def sch_rect(x1, y1, x2, y2, tag):
    return (
        f'\t(rectangle\n'
        f'\t\t(start {x1:g} {y1:g})\n'
        f'\t\t(end {x2:g} {y2:g})\n'
        f'\t\t(stroke (width 0.25) (type dash))\n'
        f'\t\t(fill (type none))\n'
        f'\t\t(uuid "{uid("rc." + tag)}")\n'
        f'\t)\n'
    )


def sch_symbol(
    lib_id,
    ref,
    val,
    fp,
    x,
    y,
    rot=0,
    mirror=None,
    pins=(),
    ref_pos=None,
    val_pos=None,
    in_bom=True,
    on_board=True,
    hide_ref=False,
    hide_val=False,
):
    u = uid("sym." + ref)
    mir = f"\n\t\t(mirror {mirror})" if mirror else ""
    rx, ry = ref_pos if ref_pos else (x, y - 5.08)
    vx, vy = val_pos if val_pos else (x, y + 5.08)
    hr = "\n\t\t\t(hide yes)" if hide_ref else ""
    hv = "\n\t\t\t(hide yes)" if hide_val else ""
    pin_lines = "".join(
        f'\t\t(pin "{p}"\n\t\t\t(uuid "{uid(f"pin.{ref}.{p}")}")\n\t\t)\n' for p in pins
    )
    return (
        f'\t(symbol\n'
        f'\t\t(lib_id "{lib_id}")\n'
        f'\t\t(at {x:g} {y:g} {rot}){mir}\n'
        f'\t\t(unit 1)\n'
        f'\t\t(exclude_from_sim no)\n'
        f'\t\t(in_bom {"yes" if in_bom else "no"})\n'
        f'\t\t(on_board {"yes" if on_board else "no"})\n'
        f'\t\t(dnp no)\n'
        f'\t\t(uuid "{u}")\n'
        f'\t\t(property "Reference" "{ref}"\n'
        f'\t\t\t(at {rx:g} {ry:g} 0){hr}\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Value" "{val}"\n'
        f'\t\t\t(at {vx:g} {vy:g} 0){hv}\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Footprint" "{fp}"\n'
        f'\t\t\t(at {x:g} {y:g} 0)\n'
        f'\t\t\t(hide yes)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Datasheet" ""\n'
        f'\t\t\t(at {x:g} {y:g} 0)\n'
        f'\t\t\t(hide yes)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'{pin_lines}'
        f'\t\t(instances\n'
        f'\t\t\t(project "{PROJECT_NAME}"\n'
        f'\t\t\t\t(path "/{SHEET_UUID}"\n'
        f'\t\t\t\t\t(reference "{ref}")\n'
        f'\t\t\t\t\t(unit 1)\n'
        f'\t\t\t\t)\n'
        f'\t\t\t)\n'
        f'\t\t)\n'
        f'\t)\n'
    )


def build_schematic(out_dir: Path) -> str:
    local_sym = out_dir / "group2_pcb.kicad_sym"
    lib_blocks = [
        load_lib_symbol(SYM_DIR / "Connector.kicad_sym", "Connector", "Conn_01x02_Pin"),
        load_lib_symbol(SYM_DIR / "Connector.kicad_sym", "Connector", "Conn_01x03_Pin"),
        load_lib_symbol(SYM_DIR / "Connector.kicad_sym", "Connector", "Conn_01x05_Pin"),
        load_lib_symbol(SYM_DIR / "Connector.kicad_sym", "Connector", "Conn_01x07_Pin"),
        load_lib_symbol(SYM_DIR / "Device.kicad_sym", "Device", "C_Polarized"),
        load_lib_symbol(SYM_DIR / "Device.kicad_sym", "Device", "D_Schottky"),
        load_lib_symbol(SYM_DIR / "Device.kicad_sym", "Device", "R"),
        load_lib_symbol(SYM_DIR / "Jumper.kicad_sym", "Jumper", "Jumper_2_Open"),
        load_lib_symbol(SYM_DIR / "Transistor_FET.kicad_sym", "Transistor_FET", "Q_NMOS_GSD"),
        load_lib_symbol(SYM_DIR / "Mechanical.kicad_sym", "Mechanical", "MountingHole"),
        load_lib_symbol(SYM_DIR / "power.kicad_sym", "power", "+5V"),
        load_lib_symbol(SYM_DIR / "power.kicad_sym", "power", "+3V3"),
        load_lib_symbol(SYM_DIR / "power.kicad_sym", "power", "GND"),
        load_lib_symbol(SYM_DIR / "power.kicad_sym", "power", "PWR_FLAG"),
        load_lib_symbol(local_sym, "group2_pcb", "SN65HVD230_Module"),
    ]
    lib_section = "\t(lib_symbols\n" + "\n".join(indent_block(b, "\t\t") for b in lib_blocks) + "\n\t)\n"

    # Exact footprint strings matching the PCB
    FP = {
        "J1": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
        "J4": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal",
        "J2": "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
        "J3": "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
        "W1": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
        "A3": "group2_pcb:SN65HVD230_Module",
        "Q1": "Package_TO_SOT_SMD:SOT-23",
        "D1": "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal",
        "R1": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
        "R2": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
        "C1": "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm",
        "H": "MountingHole:MountingHole_3.2mm_M3",
    }

    body = []

    # Zone frames & titles
    body.append(sch_rect(20.32, 22.86, 93.98, 76.20, "z1"))
    body.append(sch_text("1. POWER INPUT (SYS-6)", 22.86, 25.40, 1.524, True, "z1"))

    body.append(sch_rect(20.32, 81.28, 93.98, 144.78, "z2"))
    body.append(sch_text("2. LIDAR CONNECTOR (LDS02RR, LID-1)", 22.86, 83.82, 1.524, True, "z2"))

    body.append(sch_rect(99.06, 22.86, 187.96, 106.68, "z3"))
    body.append(sch_text("3. LOW-SIDE MOTOR SWITCH (10 kHz PWM, LID-2)", 101.60, 25.40, 1.524, True, "z3"))

    body.append(sch_rect(99.06, 111.76, 187.96, 165.10, "z4"))
    body.append(sch_text("4. CAN TRANSCEIVER & BUS (SYS-6, SYS-7)", 101.60, 114.30, 1.524, True, "z4"))

    body.append(sch_rect(193.04, 22.86, 276.86, 134.62, "z5"))
    body.append(sch_text("5. NUCLEO-F446RE HEADER & E5V LINK", 195.58, 25.40, 1.524, True, "z5"))

    # --- Zone 1: J1 (Power In) + C1 (Bulk Cap) ---
    # J1 at (38.1, 48.26): pin 1 at (43.18, 48.26), pin 2 at (43.18, 50.80)
    body.append(sch_symbol("Connector:Conn_01x02_Pin", "J1", "POWER_IN", FP["J1"], 38.10, 48.26, 0, None, ("1", "2"), (35.56, 43.18), (35.56, 55.88)))
    # C1 at (66.04, 55.88): pin 1 (+) at (66.04, 52.07), pin 2 (-) at (66.04, 59.69)
    body.append(sch_symbol("Device:C_Polarized", "C1", "10uF-100uF 16V", FP["C1"], 66.04, 55.88, 0, None, ("1", "2"), (71.12, 54.61), (71.12, 57.15)))
    # Power symbols
    body.append(sch_symbol("power:+5V", "#PWR01", "+5V", "", 66.04, 43.18, 0, None, ("1",), (66.04, 46.99), (66.04, 39.62), False, True, True, False))
    body.append(sch_symbol("power:PWR_FLAG", "#FLG01", "PWR_FLAG", "", 55.88, 43.18, 0, None, ("1",), (55.88, 45.72), (55.88, 39.62), False, True, True, False))
    body.append(sch_symbol("power:GND", "#PWR02", "GND", "", 66.04, 66.04, 0, None, ("1",), (66.04, 72.39), (66.04, 69.85), False, True, True, False))
    body.append(sch_symbol("power:PWR_FLAG", "#FLG02", "PWR_FLAG", "", 55.88, 66.04, 180, None, ("1",), (55.88, 63.50), (55.88, 70.10), False, True, True, False))
    # Wires Z1
    body.append(sch_wire(43.18, 48.26, 66.04, 48.26, "z1_5v_a"))
    body.append(sch_wire(55.88, 48.26, 55.88, 43.18, "z1_5v_flg"))
    body.append(sch_wire(66.04, 43.18, 66.04, 52.07, "z1_5v_c1"))
    body.append(sch_junc(55.88, 48.26, "z1_5v_f"))
    body.append(sch_junc(66.04, 48.26, "z1_5v_c"))
    body.append(sch_wire(43.18, 50.80, 48.26, 50.80, "z1_gnd_a"))
    body.append(sch_wire(48.26, 50.80, 48.26, 63.50, "z1_gnd_b"))
    body.append(sch_wire(48.26, 63.50, 66.04, 63.50, "z1_gnd_c"))
    body.append(sch_wire(55.88, 63.50, 55.88, 66.04, "z1_gnd_flg"))
    body.append(sch_wire(66.04, 59.69, 66.04, 66.04, "z1_gnd_c1"))
    body.append(sch_junc(55.88, 63.50, "z1_gnd_f"))
    body.append(sch_junc(66.04, 63.50, "z1_gnd_c"))
    body.append(sch_text("J1-1 = +5V, J1-2 = GND (5.08 mm screw terminal)\nC1: D6.3mm P2.5mm radial electrolytic (>=10 V)", 22.86, 68.58, 1.143, False, "z1_n"))

    # --- Zone 2: J2 (Lidar 5-pin header) ---
    # J2 at (38.1, 106.68):
    # pin 1 (+)    at (43.18, 101.60) -> +5V
    # pin 2 (-)    at (43.18, 104.14) -> MOT-
    # pin 3 (V)    at (43.18, 106.68) -> +5V
    # pin 4 (G)    at (43.18, 109.22) -> GND
    # pin 5 (T)    at (43.18, 111.76) -> LIDAR_TX
    body.append(sch_symbol("Connector:Conn_01x05_Pin", "J2", "LIDAR", FP["J2"], 38.10, 106.68, 0, None, ("1", "2", "3", "4", "5"), (35.56, 97.79), (35.56, 116.84)))
    body.append(sch_symbol("power:+5V", "#PWR03", "+5V", "", 55.88, 93.98, 0, None, ("1",), (55.88, 97.79), (55.88, 90.42), False, True, True, False))
    body.append(sch_symbol("power:GND", "#PWR04", "GND", "", 55.88, 121.92, 0, None, ("1",), (55.88, 128.27), (55.88, 125.73), False, True, True, False))
    # Pin 1 -> +5V
    body.append(sch_wire(43.18, 101.60, 55.88, 101.60, "z2_p1a"))
    body.append(sch_wire(55.88, 101.60, 55.88, 93.98, "z2_p1b"))
    # Pin 3 -> +5V (join around pin 2)
    body.append(sch_wire(43.18, 106.68, 55.88, 106.68, "z2_p3a"))
    body.append(sch_wire(55.88, 106.68, 55.88, 101.60, "z2_p3b"))
    body.append(sch_junc(55.88, 101.60, "z2_5v"))
    # Pin 2 -> MOT- (pass through right)
    body.append(sch_wire(43.18, 104.14, 71.12, 104.14, "z2_p2"))
    body.append(sch_label("MOT-", 71.12, 104.14, 0, "left bottom", "z2_motm"))
    # Pin 4 -> GND
    body.append(sch_wire(43.18, 109.22, 55.88, 109.22, "z2_p4a"))
    body.append(sch_wire(55.88, 109.22, 55.88, 121.92, "z2_p4b"))
    # Pin 5 -> LIDAR_TX
    body.append(sch_wire(43.18, 111.76, 71.12, 111.76, "z2_p5"))
    body.append(sch_label("LIDAR_TX", 71.12, 111.76, 0, "left bottom", "z2_tx"))
    body.append(sch_text("LDS02RR bottom pads (+ - V G T) -> J2 pins 1-5:\n1:+ (MOT+)  2:- (MOT-)  3:V (VCC)  4:G (GND)  5:T (3.3V TX)", 22.86, 132.08, 1.143, False, "z2_n"))

    # --- Zone 3: Motor Switch (D1, Q1, R1, R2) ---
    # D1 at (160.02, 48.26) rot=270: pin 1 (K) at (160.02, 44.45), pin 2 (A) at (160.02, 52.07)
    body.append(sch_symbol("Device:D_Schottky", "D1", "1N5819", FP["D1"], 160.02, 48.26, 270, None, ("1", "2"), (166.37, 46.99), (166.37, 49.53)))
    # Q1 at (157.48, 73.66) rot=0: pin 1 (G) at (152.40, 73.66), pin 2 (S) at (160.02, 78.74), pin 3 (D) at (160.02, 68.58)
    body.append(sch_symbol("Transistor_FET:Q_NMOS_GSD", "Q1", "AO3400", FP["Q1"], 157.48, 73.66, 0, None, ("1", "2", "3"), (165.10, 72.39), (165.10, 74.93)))
    # R1 at (124.46, 73.66) rot=90: pin 1 at (120.65, 73.66), pin 2 at (128.27, 73.66)
    # Wait: let's check R rot=90! Local pin 1=(0,+3.81), pin 2=(0,-3.81). Rot 90 CCW: (lx,ly)->(-ly,lx) in math, screen Y down:
    # In schematic, rot=90: pin 1=(0,+3.81) -> (-3.81, 0) => (sx-3.81, sy); pin 2=(0,-3.81) -> (+3.81, 0) => (sx+3.81, sy)!
    # Let's assign R1 pin 2 = MOT_PWM (left), pin 1 = Q1_GATE (right) -> wait, rot=270 puts pin 1 on RIGHT (+3.81) and pin 2 on LEFT (-3.81)!
    body.append(sch_symbol("Device:R", "R1", "100R", FP["R1"], 124.46, 73.66, 270, None, ("1", "2"), (124.46, 69.85), (124.46, 77.47)))
    # R2 at (142.24, 83.82) rot=0: pin 1 at (142.24, 80.01) -> Q1_GATE, pin 2 at (142.24, 87.63) -> GND
    body.append(sch_symbol("Device:R", "R2", "3.3k", FP["R2"], 142.24, 83.82, 0, None, ("1", "2"), (147.32, 82.55), (147.32, 85.09)))
    # Power symbols Z3
    body.append(sch_symbol("power:+5V", "#PWR05", "+5V", "", 160.02, 35.56, 0, None, ("1",), (160.02, 39.37), (160.02, 32.00), False, True, True, False))
    body.append(sch_symbol("power:GND", "#PWR06", "GND", "", 160.02, 93.98, 0, None, ("1",), (160.02, 100.33), (160.02, 97.79), False, True, True, False))
    # Wires Z3
    body.append(sch_wire(160.02, 35.56, 160.02, 44.45, "z3_d1k"))
    body.append(sch_wire(160.02, 52.07, 160.02, 68.58, "z3_motm_v"))
    body.append(sch_wire(139.70, 60.96, 160.02, 60.96, "z3_motm_h"))
    body.append(sch_junc(160.02, 60.96, "z3_motm_j"))
    body.append(sch_label("MOT-", 139.70, 60.96, 0, "left bottom", "z3_motm"))
    body.append(sch_wire(109.22, 73.66, 120.65, 73.66, "z3_pwm"))
    body.append(sch_label("MOT_PWM", 109.22, 73.66, 0, "left bottom", "z3_pwm"))
    body.append(sch_wire(128.27, 73.66, 152.40, 73.66, "z3_gate"))
    body.append(sch_label("Q1_GATE", 132.08, 73.66, 0, "left bottom", "z3_gate"))
    body.append(sch_wire(142.24, 73.66, 142.24, 80.01, "z3_r2_top"))
    body.append(sch_junc(142.24, 73.66, "z3_r2_j"))
    body.append(sch_wire(142.24, 87.63, 142.24, 91.44, "z3_r2_bot"))
    body.append(sch_wire(142.24, 91.44, 160.02, 91.44, "z3_gnd_h"))
    body.append(sch_wire(160.02, 78.74, 160.02, 93.98, "z3_q1s"))
    body.append(sch_junc(160.02, 91.44, "z3_gnd_j"))
    body.append(sch_text("R2=3.3k overrides PB4 NJTRST 30-50k pull-up in reset (Vgs < 0.33V).\nQ1 AO3400 SOT-23: 1=G, 2=S, 3=D. D1 1N5819 clamps switch-off spike.", 101.60, 97.79, 1.143, False, "z3_n"))

    # --- Zone 4: A3 (SN65HVD230 Module) + J4 (CAN 3-pin screw terminal) ---
    # A3 at (134.62, 134.62):
    # pin 1 (3V3)  at (124.46, 130.81)
    # pin 2 (GND)  at (124.46, 133.35)
    # pin 3 (CTX)  at (124.46, 135.89)
    # pin 4 (CRX)  at (124.46, 138.43)
    # pin 5 (CANH) at (144.78, 133.35)
    # pin 6 (CANL) at (144.78, 135.89)
    body.append(sch_symbol("group2_pcb:SN65HVD230_Module", "A3", "SN65HVD230_Module", FP["A3"], 134.62, 134.62, 0, None, ("1", "2", "3", "4", "5", "6"), (134.62, 125.73), (134.62, 143.51)))
    # J4 at (172.72, 135.89) mirror y -> pins face LEFT at x = 172.72 - 5.08 = 167.64:
    # pin 1 (CANH) at (167.64, 133.35)
    # pin 2 (CANL) at (167.64, 135.89)
    # pin 3 (GND)  at (167.64, 138.43)
    body.append(sch_symbol("Connector:Conn_01x03_Pin", "J4", "CAN", FP["J4"], 172.72, 135.89, 0, "y", ("1", "2", "3"), (175.26, 129.54), (175.26, 142.24)))
    body.append(sch_symbol("power:+3V3", "#PWR07", "+3V3", "", 116.84, 124.46, 0, None, ("1",), (116.84, 128.27), (116.84, 120.90), False, True, True, False))
    body.append(sch_symbol("power:PWR_FLAG", "#FLG03", "PWR_FLAG", "", 121.92, 124.46, 0, None, ("1",), (121.92, 127.00), (121.92, 120.90), False, True, True, False))
    body.append(sch_symbol("power:GND", "#PWR08", "GND", "", 116.84, 149.86, 0, None, ("1",), (116.84, 156.21), (116.84, 153.67), False, True, True, False))
    body.append(sch_symbol("power:GND", "#PWR09", "GND", "", 162.56, 149.86, 0, None, ("1",), (162.56, 156.21), (162.56, 153.67), False, True, True, False))
    # Wires Z4
    body.append(sch_wire(124.46, 130.81, 116.84, 130.81, "z4_3v3_a"))
    body.append(sch_wire(116.84, 130.81, 116.84, 124.46, "z4_3v3_b"))
    body.append(sch_wire(121.92, 130.81, 121.92, 124.46, "z4_3v3_f"))
    body.append(sch_junc(121.92, 130.81, "z4_3v3_j"))
    body.append(sch_wire(124.46, 133.35, 116.84, 133.35, "z4_gnd_a"))
    body.append(sch_wire(116.84, 133.35, 116.84, 149.86, "z4_gnd_b"))
    body.append(sch_wire(124.46, 135.89, 106.68, 135.89, "z4_ctx"))
    body.append(sch_label("CAN_TX", 106.68, 135.89, 0, "left bottom", "z4_ctx"))
    body.append(sch_wire(124.46, 138.43, 106.68, 138.43, "z4_crx"))
    body.append(sch_label("CAN_RX", 106.68, 138.43, 0, "left bottom", "z4_crx"))
    body.append(sch_wire(144.78, 133.35, 167.64, 133.35, "z4_canh"))
    body.append(sch_label("CANH", 152.40, 133.35, 0, "left bottom", "z4_canh"))
    body.append(sch_wire(144.78, 135.89, 167.64, 135.89, "z4_canl"))
    body.append(sch_label("CANL", 152.40, 135.89, 0, "left bottom", "z4_canl"))
    body.append(sch_wire(167.64, 138.43, 162.56, 138.43, "z4_j4g_a"))
    body.append(sch_wire(162.56, 138.43, 162.56, 149.86, "z4_j4g_b"))
    body.append(sch_text("Bench: keep 120R on module A3 (~60R CANH-CANL).\nRobot: remove 120R on A3 if F446 is mid-bus (SYS-7).", 101.60, 157.48, 1.143, False, "z4_n"))

    # --- Zone 5: J3 (Nucleo 7-pin header) + W1 (E5V Jumper) ---
    # J3 at (254.00, 63.50) mirror y -> pins face LEFT at x = 248.92:
    # pin 1 (GND)      at (248.92, 55.88)
    # pin 2 (+3V3)     at (248.92, 58.42)
    # pin 3 (LIDAR_TX) at (248.92, 60.96)
    # pin 4 (MOT_PWM)  at (248.92, 63.50)
    # pin 5 (CAN_TX)   at (248.92, 66.04)
    # pin 6 (CAN_RX)   at (248.92, 68.58)
    # pin 7 (E5V)      at (248.92, 71.12)
    body.append(sch_symbol("Connector:Conn_01x07_Pin", "J3", "TO_NUCLEO", FP["J3"], 254.00, 63.50, 0, "y", ("1", "2", "3", "4", "5", "6", "7"), (256.54, 52.07), (256.54, 76.20)))
    # W1 at (220.98, 71.12) rot=0: pin 1 at (215.90, 71.12) -> +5V, pin 2 at (226.06, 71.12) -> E5V
    body.append(sch_symbol("Jumper:Jumper_2_Open", "W1", "E5V_LINK", FP["W1"], 220.98, 71.12, 0, None, ("1", "2"), (220.98, 67.31), (220.98, 74.93)))
    body.append(sch_symbol("power:GND", "#PWR10", "GND", "", 238.76, 55.88, 0, None, ("1",), (238.76, 62.23), (238.76, 59.69), False, True, True, False))
    body.append(sch_symbol("power:+3V3", "#PWR11", "+3V3", "", 228.60, 50.80, 0, None, ("1",), (228.60, 54.61), (228.60, 47.24), False, True, True, False))
    body.append(sch_symbol("power:+5V", "#PWR12", "+5V", "", 208.28, 63.50, 0, None, ("1",), (208.28, 67.31), (208.28, 59.94), False, True, True, False))
    # Wires Z5
    body.append(sch_wire(248.92, 55.88, 238.76, 55.88, "z5_gnd"))
    body.append(sch_wire(248.92, 58.42, 228.60, 58.42, "z5_3v3_a"))
    body.append(sch_wire(228.60, 58.42, 228.60, 50.80, "z5_3v3_b"))
    body.append(sch_wire(248.92, 60.96, 228.60, 60.96, "z5_tx"))
    body.append(sch_label("LIDAR_TX", 228.60, 60.96, 0, "left bottom", "z5_tx"))
    body.append(sch_wire(248.92, 63.50, 228.60, 63.50, "z5_pwm"))
    body.append(sch_label("MOT_PWM", 228.60, 63.50, 0, "left bottom", "z5_pwm"))
    body.append(sch_wire(248.92, 66.04, 228.60, 66.04, "z5_ctx"))
    body.append(sch_label("CAN_TX", 228.60, 66.04, 0, "left bottom", "z5_ctx"))
    body.append(sch_wire(248.92, 68.58, 228.60, 68.58, "z5_crx"))
    body.append(sch_label("CAN_RX", 228.60, 68.58, 0, "left bottom", "z5_crx"))
    body.append(sch_wire(248.92, 71.12, 226.06, 71.12, "z5_e5v"))
    body.append(sch_label("E5V", 233.68, 71.12, 0, "left bottom", "z5_e5v"))
    body.append(sch_wire(215.90, 71.12, 208.28, 71.12, "z5_5v_a"))
    body.append(sch_wire(208.28, 71.12, 208.28, 63.50, "z5_5v_b"))
    body.append(
        sch_text(
            "J3 -> NUCLEO-F446RE (jumper cables):\n"
            "  1: GND      -> CN6-6 GND\n"
            "  2: +3V3     -> CN6-4 +3V3\n"
            "  3: LIDAR_TX -> CN9-3 PA10 / D2 (USART1_RX)\n"
            "  4: MOT_PWM  -> CN9-6 PB4  / D5 (TIM3_CH1)\n"
            "  5: CAN_TX   -> CN5-9 PB9  / D14 (CAN1_TX)\n"
            "  6: CAN_RX   -> CN5-10 PB8 / D15 (CAN1_RX)\n"
            "  7: E5V      -> CN7-6 E5V (robot only)\n"
            "W1 OPEN on bench (USB, JP5=U5V); CLOSED on robot (JP5=E5V, JP1 out, no USB).",
            195.58,
            83.82,
            1.143,
            False,
            "z5_n",
        )
    )

    # --- Mechanical Mounting Holes (H1..H4) ---
    body.append(sch_rect(193.04, 139.70, 276.86, 165.10, "zm"))
    body.append(sch_text("MOUNTING HOLES (4x M3, 52 x 37 mm pattern)", 195.58, 142.24, 1.27, True, "zm"))
    for idx, hx in enumerate((205.74, 223.52, 241.30, 259.08), start=1):
        body.append(sch_symbol("Mechanical:MountingHole", f"H{idx}", "M3", FP["H"], hx, 154.94, 0, None, (), (hx, 149.86), (hx, 160.02), False, True))

    return (
        f'(kicad_sch\n'
        f'\t(version 20250114)\n'
        f'\t(generator "eeschema")\n'
        f'\t(generator_version "10.0")\n'
        f'\t(uuid "{SHEET_UUID}")\n'
        f'\t(paper "A4")\n'
        f'\t(title_block\n'
        f'\t\t(title "Group 2 Lidar Interface Board (PCB)")\n'
        f'\t\t(date "2026-12-06")\n'
        f'\t\t(rev "D-PCB")\n'
        f'\t\t(company "Room-mapping robot 2026, Group 2 (Lidar and Measurement)")\n'
        f'\t\t(comment 1 "60 x 45 mm 2-layer PCB, 4x M3 holes (52 x 37 mm). Matches Rev D wired schematic.")\n'
        f'\t\t(comment 2 "Q1=AO3400 (SOT-23), D1=1N5819 (DO-41), R1=100R, R2=3.3k, C1=10-100uF, A3=SN65HVD230 module")\n'
        f'\t)\n'
        f'{lib_section}'
        f'{"".join(body)}'
        f'\t(sheet_instances\n'
        f'\t\t(path "/"\n'
        f'\t\t\t(page "1")\n'
        f'\t\t)\n'
        f'\t)\n'
        f'\t(embedded_fonts no)\n'
        f')\n'
    )


# ---------------------------------------------------------------------------
# PCB generation (lidar_interface.kicad_pcb)
# ---------------------------------------------------------------------------
NETS = [
    (0, ""),
    (1, "GND"),
    (2, "+5V"),
    (3, "+3V3"),
    (4, "/MOT-"),
    (5, "/Q1_GATE"),
    (6, "/MOT_PWM"),
    (7, "/LIDAR_TX"),
    (8, "/CAN_TX"),
    (9, "/CAN_RX"),
    (10, "/CANH"),
    (11, "/CANL"),
    (12, "/E5V"),
]
NET_ID = {name: idx for idx, name in NETS}


def bx_to_pcb(bx, by):
    return (ORIGIN_X + bx, ORIGIN_Y + by)


def load_footprint_for_pcb(
    fp_path: Path,
    lib_fp_name: str,
    ref: str,
    val: str,
    bx: float,
    by: float,
    rot: float,
    pad_nets: dict,
    ref_offset=None,
    hide_ref=False,
    hide_val=True,
    layer="F.Cu",
) -> str:
    raw = fp_path.read_text(encoding="utf-8")
    # Replace footprint name with Library:Name
    raw = re.sub(r'^\(footprint "[^"]+"', f'(footprint "{lib_fp_name}"', raw, count=1)
    # Remove version and generator lines (not allowed inside embedded PCB footprints in KiCad)
    raw = re.sub(r'^\t\(version [^\n]+\n', "", raw, flags=re.M)
    raw = re.sub(r'^\t\(generator [^\n]+\n', "", raw, flags=re.M)
    raw = re.sub(r'^\t\(generator_version [^\n]+\n', "", raw, flags=re.M)
    raw = re.sub(r'^\t\(embedded_fonts [^\n]+\n', "", raw, flags=re.M)

    px, py = bx_to_pcb(bx, by)
    sym_uuid = uid("sym." + ref)
    fp_uuid = uid("fp." + ref)

    # Insert (uuid ...), (at ...), (path ...) right after (layer ...)
    insert_meta = (
        f'\t(layer "{layer}")\n'
        f'\t(uuid "{fp_uuid}")\n'
        f'\t(at {px:g} {py:g}' + (f' {rot:g}' if rot else '') + ')\n'
        f'\t(path "/{SHEET_UUID}/{sym_uuid}")\n'
    )
    raw = re.sub(r'^\t\(layer "[^"]+"\)\n', insert_meta, raw, count=1, flags=re.M)

    # Replace Reference property value and optional offset/hide
    def repl_ref(m):
        blk = m.group(0)
        blk = blk.replace('"REF**"', f'"{ref}"', 1)
        # Also handle custom footprint default ref like "A3"
        blk = re.sub(r'\(property "Reference" "[^"]+"', f'(property "Reference" "{ref}"', blk, count=1)
        if ref_offset is not None:
            rx, ry, ra = ref_offset
            blk = re.sub(r'\(at [^\)]+\)', f'(at {rx:g} {ry:g} {ra:g})', blk, count=1)
        if hide_ref and "(hide yes)" not in blk:
            blk = blk.replace('(layer "F.SilkS")', '(layer "F.SilkS")\n\t\t(hide yes)', 1)
        return blk

    raw = re.sub(r'\t\(property "Reference"[\s\S]*?\n\t\)', repl_ref, raw, count=1)

    # Replace Value property
    def repl_val(m):
        blk = m.group(0)
        blk = re.sub(r'\(property "Value" "[^"]+"', f'(property "Value" "{val}"', blk, count=1)
        if hide_val and "(hide yes)" not in blk:
            blk = re.sub(r'\(layer "[^"]+"\)', lambda lm: lm.group(0) + '\n\t\t(hide yes)', blk, count=1)
        return blk

    raw = re.sub(r'\t\(property "Value"[\s\S]*?\n\t\)', repl_val, raw, count=1)

    # Attach (net N "NAME") and (uuid ...) to each pad
    pad_counter = [0]

    def repl_pad(m):
        blk = m.group(0)
        pnum = m.group(1)
        pad_counter[0] += 1
        pu = uid(f"pad.{ref}.{pnum}.{pad_counter[0]}")
        net_line = ""
        if pnum in pad_nets:
            nname = pad_nets[pnum]
            nid = NET_ID[nname]
            net_line = f'\n\t\t(net {nid} "{nname}")'
        # Insert before closing \n\t)
        return blk[:-2] + f'{net_line}\n\t\t(uuid "{pu}")\n\t)'

    raw = re.sub(r'\t\(pad "([^"]*)"[\s\S]*?\n\t\)', repl_pad, raw)

    return indent_block(raw, "\t") + "\n"


def pcb_seg(bx1, by1, bx2, by2, width, layer, net_name, tag):
    x1, y1 = bx_to_pcb(bx1, by1)
    x2, y2 = bx_to_pcb(bx2, by2)
    nid = NET_ID[net_name]
    return (
        f'\t(segment\n'
        f'\t\t(start {x1:.4f} {y1:.4f})\n'
        f'\t\t(end {x2:.4f} {y2:.4f})\n'
        f'\t\t(width {width:g})\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(net {nid})\n'
        f'\t\t(uuid "{uid("seg." + tag)}")\n'
        f'\t)\n'
    )


def pcb_poly_route(pts, width, layer, net_name, prefix):
    out = []
    for i in range(len(pts) - 1):
        out.append(pcb_seg(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], width, layer, net_name, f"{prefix}.{i}"))
    return "".join(out)


def pcb_via(bx, by, size, drill, net_name, tag):
    x, y = bx_to_pcb(bx, by)
    nid = NET_ID[net_name]
    return (
        f'\t(via\n'
        f'\t\t(at {x:.4f} {y:.4f})\n'
        f'\t\t(size {size:g})\n'
        f'\t\t(drill {drill:g})\n'
        f'\t\t(layers "F.Cu" "B.Cu")\n'
        f'\t\t(net {nid})\n'
        f'\t\t(uuid "{uid("via." + tag)}")\n'
        f'\t)\n'
    )


def pcb_gr_line(bx1, by1, bx2, by2, width, layer, tag):
    x1, y1 = bx_to_pcb(bx1, by1)
    x2, y2 = bx_to_pcb(bx2, by2)
    return (
        f'\t(gr_line\n'
        f'\t\t(start {x1:.4f} {y1:.4f})\n'
        f'\t\t(end {x2:.4f} {y2:.4f})\n'
        f'\t\t(stroke (width {width:g}) (type solid))\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("gl." + tag)}")\n'
        f'\t)\n'
    )


def pcb_gr_arc(bxs, bys, bxm, bym, bxe, bye, width, layer, tag):
    xs, ys = bx_to_pcb(bxs, bys)
    xm, ym = bx_to_pcb(bxm, bym)
    xe, ye = bx_to_pcb(bxe, bye)
    return (
        f'\t(gr_arc\n'
        f'\t\t(start {xs:.4f} {ys:.4f})\n'
        f'\t\t(mid {xm:.4f} {ym:.4f})\n'
        f'\t\t(end {xe:.4f} {ye:.4f})\n'
        f'\t\t(stroke (width {width:g}) (type solid))\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("ga." + tag)}")\n'
        f'\t)\n'
    )


def pcb_gr_text(txt, bx, by, layer="F.SilkS", size=1.0, thickness=0.15, rot=0, justify="", tag=""):
    x, y = bx_to_pcb(bx, by)
    esc = txt.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    j = f" (justify {justify})" if justify else ""
    if layer.startswith("B.") and "mirror" not in j:
        j = f" (justify {justify} mirror)" if justify else " (justify mirror)"
    return (
        f'\t(gr_text "{esc}"\n'
        f'\t\t(at {x:.4f} {y:.4f}' + (f' {rot:g}' if rot else '') + ')\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("gt." + tag)}")\n'
        f'\t\t(effects (font (size {size:g} {size:g}) (thickness {thickness:g})){j})\n'
        f'\t)\n'
    )


def build_edge_cuts():
    w, h, r = BOARD_W, BOARD_H, CORNER_R
    k = r * (1.0 - math.sqrt(0.5))  # mid-arc offset from corner
    parts = [
        pcb_gr_line(r, 0, w - r, 0, 0.1, "Edge.Cuts", "top"),
        pcb_gr_arc(w - r, 0, w - k, k, w, r, 0.1, "Edge.Cuts", "tr"),
        pcb_gr_line(w, r, w, h - r, 0.1, "Edge.Cuts", "right"),
        pcb_gr_arc(w, h - r, w - k, h - k, w - r, h, 0.1, "Edge.Cuts", "br"),
        pcb_gr_line(w - r, h, r, h, 0.1, "Edge.Cuts", "bot"),
        pcb_gr_arc(r, h, k, h - k, 0, h - r, 0.1, "Edge.Cuts", "bl"),
        pcb_gr_line(0, h - r, 0, r, 0.1, "Edge.Cuts", "left"),
        pcb_gr_arc(0, r, k, k, r, 0, 0.1, "Edge.Cuts", "tl"),
    ]
    return "".join(parts)


def build_gnd_zone():
    # Inset 0.55 mm inside board edge for clean copper-to-edge clearance (>= 0.5 mm rule)
    m = 0.55
    x0, y0 = bx_to_pcb(m, m)
    x1, y1 = bx_to_pcb(BOARD_W - m, BOARD_H - m)
    return (
        f'\t(zone\n'
        f'\t\t(net 1)\n'
        f'\t\t(net_name "GND")\n'
        f'\t\t(layer "B.Cu")\n'
        f'\t\t(uuid "{uid("zone.gnd.bcu")}")\n'
        f'\t\t(hatch edge 0.5)\n'
        f'\t\t(connect_pads (clearance 0.3))\n'
        f'\t\t(min_thickness 0.25)\n'
        f'\t\t(filled_areas_thickness no)\n'
        f'\t\t(fill yes (thermal_gap 0.4) (thermal_bridge_width 0.4))\n'
        f'\t\t(polygon\n'
        f'\t\t\t(pts\n'
        f'\t\t\t\t(xy {x0:.4f} {y0:.4f})\n'
        f'\t\t\t\t(xy {x1:.4f} {y0:.4f})\n'
        f'\t\t\t\t(xy {x1:.4f} {y1:.4f})\n'
        f'\t\t\t\t(xy {x0:.4f} {y1:.4f})\n'
        f'\t\t\t)\n'
        f'\t\t)\n'
        f'\t)\n'
    )


def update_can_module_footprint(out_dir: Path):
    """Generate SN65HVD230_Module.kicad_mod for the blue 1x06 2.54 mm VP230 CAN transceiver module.

    Local orientation (top view, pins along +Y from y=0 to y=12.70 mm, VP230 module body extending into +X):
      Pin 1 (3V3)  at (0,  0.00)
      Pin 2 (GND)  at (0,  2.54)
      Pin 3 (CTX)  at (0,  5.08)
      Pin 4 (CRX)  at (0,  7.62)
      Pin 5 (CANH) at (0, 10.16)
      Pin 6 (CANL) at (0, 12.70)
    Placed at rot=270 on the PCB so Pin 6 (CANL) is leftmost next to J4, Pin 1 (3V3) is rightmost next to J3,
    and the VP230 module body extends downward into the open bottom-center area.
    """
    p = CAN_MOD_PIN_PITCH_MM
    span = 5.0 * p  # 12.70 mm
    mid_y = span / 2.0  # 6.35 mm
    fp_text = f"""(footprint "SN65HVD230_Module"
	(version 20260206)
	(generator "group2-build-pcb")
	(layer "F.Cu")
	(descr "Plug-in SN65HVD230 (VP230) 3.3V CAN transceiver breakout module: single-row 1x06 2.54mm female socket (3V3, GND, CTX, CRX, CANH, CANL)")
	(tags "SN65HVD230 VP230 CAN transceiver module 1x06 2.54mm socket")
	(property "Reference" "A3"
		(at 14.8 {mid_y:.2f} 0)
		(layer "F.SilkS")
		(effects
			(font
				(size 1 1)
				(thickness 0.15)
			)
		)
	)
	(property "Value" "SN65HVD230_Module"
		(at -3.0 {mid_y:.2f} 0)
		(layer "F.Fab")
		(effects
			(font
				(size 1 1)
				(thickness 0.15)
			)
		)
	)
	(attr through_hole)
	(duplicate_pad_numbers_are_jumpers no)
	(fp_rect
		(start -1.8 -1.85)
		(end 13.0 {span + 1.85:.2f})
		(stroke (width 0.12) (type solid))
		(fill no)
		(layer "F.SilkS")
	)
	(fp_rect
		(start -1.35 -1.35)
		(end 1.35 {span + 1.35:.2f})
		(stroke (width 0.12) (type solid))
		(fill no)
		(layer "F.SilkS")
	)
	(fp_rect
		(start -2.1 -2.15)
		(end 13.3 {span + 2.15:.2f})
		(stroke (width 0.05) (type solid))
		(fill no)
		(layer "F.CrtYd")
	)
	(fp_rect
		(start -1.6 -1.65)
		(end 12.8 {span + 1.65:.2f})
		(stroke (width 0.1) (type solid))
		(fill no)
		(layer "F.Fab")
	)
	(fp_rect
		(start 6.8 3.9)
		(end 11.7 8.8)
		(stroke (width 0.1) (type solid))
		(fill no)
		(layer "F.Fab")
	)
	(fp_circle
		(center 10.2 0.8)
		(end 11.8 0.8)
		(stroke (width 0.1) (type solid))
		(fill no)
		(layer "F.Fab")
	)
	(fp_circle
		(center 10.2 11.9)
		(end 11.8 11.9)
		(stroke (width 0.1) (type solid))
		(fill no)
		(layer "F.Fab")
	)
	(fp_text user "3V3" (at 3.7 0.00 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "GND" (at 3.7 2.54 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "CTX" (at 3.7 5.08 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "CRX" (at 3.7 7.62 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "CANH" (at 4.1 10.16 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "CANL" (at 4.1 12.70 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))
	(fp_text user "SN65HVD230" (at 8.6 {mid_y:.2f} 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.15))))
	(fp_text user "VP230" (at 10.9 {mid_y:.2f} 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.15))))
	(fp_text user "${{REFERENCE}}" (at 9.2 {mid_y:.2f} 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
	(pad "1" thru_hole rect
		(at 0 0)
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(pad "2" thru_hole circle
		(at 0 {p:.2f})
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(pad "3" thru_hole circle
		(at 0 {2 * p:.2f})
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(pad "4" thru_hole circle
		(at 0 {3 * p:.2f})
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(pad "5" thru_hole circle
		(at 0 {4 * p:.2f})
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(pad "6" thru_hole circle
		(at 0 {5 * p:.2f})
		(size 1.7 1.7)
		(drill 1.0)
		(layers "*.Cu" "*.Mask")
		(remove_unused_layers no)
	)
	(embedded_fonts no)
	(model "${{KICAD10_3DMODEL_DIR}}/Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x06_P2.54mm_Vertical.step"
		(offset
			(xyz 0 0 0)
		)
		(scale
			(xyz 1 1 1)
		)
		(rotate
			(xyz 0 0 0)
		)
	)
)
"""
    fp_file = out_dir / "group2_pcb.pretty" / "SN65HVD230_Module.kicad_mod"
    fp_file.parent.mkdir(parents=True, exist_ok=True)
    fp_file.write_text(fp_text, encoding="utf-8")
    return fp_file


def build_pcb(out_dir: Path) -> str:
    a3_fp_file = update_can_module_footprint(out_dir)

    nets_str = "".join(f'\t(net {i} "{name}")\n' for i, name in NETS)

    # Footprint files
    fp_files = {
        "J1": (FP_DIR / "TerminalBlock_Phoenix.pretty" / "TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal.kicad_mod", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"),
        "J4": (FP_DIR / "TerminalBlock_Phoenix.pretty" / "TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal.kicad_mod", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal"),
        "J2": (FP_DIR / "Connector_PinHeader_2.54mm.pretty" / "PinHeader_1x05_P2.54mm_Vertical.kicad_mod", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical"),
        "J3": (FP_DIR / "Connector_PinHeader_2.54mm.pretty" / "PinHeader_1x07_P2.54mm_Vertical.kicad_mod", "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical"),
        "W1": (FP_DIR / "Connector_PinHeader_2.54mm.pretty" / "PinHeader_1x02_P2.54mm_Vertical.kicad_mod", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),
        "A3": (a3_fp_file, "group2_pcb:SN65HVD230_Module"),
        "Q1": (FP_DIR / "Package_TO_SOT_SMD.pretty" / "SOT-23.kicad_mod", "Package_TO_SOT_SMD:SOT-23"),
        "D1": (FP_DIR / "Diode_THT.pretty" / "D_DO-41_SOD81_P10.16mm_Horizontal.kicad_mod", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal"),
        "R1": (FP_DIR / "Resistor_THT.pretty" / "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal.kicad_mod", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"),
        "R2": (FP_DIR / "Resistor_THT.pretty" / "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal.kicad_mod", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"),
        "C1": (FP_DIR / "Capacitor_THT.pretty" / "CP_Radial_D6.3mm_P2.50mm.kicad_mod", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"),
        "H": (FP_DIR / "MountingHole.pretty" / "MountingHole_3.2mm_M3.kicad_mod", "MountingHole:MountingHole_3.2mm_M3"),
    }

    fps = []
    # 4x M3 mounting holes (52 x 37 mm pattern)
    for ref, (hx, hy) in (("H1", (4.0, 4.0)), ("H2", (56.0, 4.0)), ("H3", (4.0, 41.0)), ("H4", (56.0, 41.0))):
        fps.append(load_footprint_for_pcb(*fp_files["H"], ref, "M3", hx, hy, 0, {}, hide_ref=True, hide_val=True))

    # J1 POWER IN (left edge, wire entry facing -X)
    fps.append(load_footprint_for_pcb(*fp_files["J1"], "J1", "POWER_IN", 6.0, 10.8, 270, {"1": "+5V", "2": "GND"}, ref_offset=(-3.4, -7.2, 0)))
    # J4 CAN (left edge, wire entry facing -X)
    fps.append(load_footprint_for_pcb(*fp_files["J4"], "J4", "CAN", 6.0, 23.0, 270, {"1": "/CANH", "2": "/CANL", "3": "GND"}, ref_offset=(-2.4, -7.2, 0)))
    # C1 Bulk Cap (+5V top, GND bottom)
    fps.append(load_footprint_for_pcb(*fp_files["C1"], "C1", "10uF-100uF 16V", 18.5, 16.5, 270, {"1": "+5V", "2": "GND"}, ref_offset=(5.8, 0.0, 0)))
    # J2 LIDAR 5-pin (top edge, left-to-right: 1=+, 2=-, 3=V, 4=G, 5=T)
    fps.append(load_footprint_for_pcb(*fp_files["J2"], "J2", "LIDAR", 16.0, 5.5, 90, {"1": "+5V", "2": "/MOT-", "3": "+5V", "4": "GND", "5": "/LIDAR_TX"}, ref_offset=(0.0, -3.5, 0)))
    # D1 1N5819 Schottky flyback (K left = +5V, A right = /MOT-)
    fps.append(load_footprint_for_pcb(*fp_files["D1"], "D1", "1N5819", 21.08, 11.5, 0, {"1": "+5V", "2": "/MOT-"}, ref_offset=(5.08, 2.6, 0)))
    # Q1 AO3400 SOT-23 (rot=180: D left, S top-right, G bottom-right)
    fps.append(load_footprint_for_pcb(*fp_files["Q1"], "Q1", "AO3400", 34.5, 16.0, 180, {"1": "/Q1_GATE", "2": "GND", "3": "/MOT-"}, ref_offset=(0.0, 2.8, 0)))
    # R1 100R gate resistor (left=/Q1_GATE, right=/MOT_PWM)
    fps.append(load_footprint_for_pcb(*fp_files["R1"], "R1", "100R", 39.0, 16.5, 0, {"1": "/Q1_GATE", "2": "/MOT_PWM"}, ref_offset=(3.81, -2.4, 0)))
    # R2 3.3k gate pull-down (left=/Q1_GATE, right=GND)
    fps.append(load_footprint_for_pcb(*fp_files["R2"], "R2", "3.3k", 39.0, 20.5, 0, {"1": "/Q1_GATE", "2": "GND"}, ref_offset=(3.81, 2.4, 0)))
    # A3 SN65HVD230 (VP230) 1x06 module (rot=270: Pin 1=3V3 at (35.00, 28.00) .. Pin 6=CANL at (22.30, 28.00), body extends down to y=41.0)
    fps.append(load_footprint_for_pcb(*fp_files["A3"], "A3", "SN65HVD230_Module", 35.0, 28.0, 270, {"1": "+3V3", "2": "GND", "3": "/CAN_TX", "4": "/CAN_RX", "5": "/CANH", "6": "/CANL"}, ref_offset=(14.8, 6.35, 0)))
    # W1 E5V jumper (rot=90: pin 1 +5V left at 45.0, pin 2 /E5V right at 47.54)
    fps.append(load_footprint_for_pcb(*fp_files["W1"], "W1", "E5V_LINK", 45.0, 34.5, 90, {"1": "+5V", "2": "/E5V"}, ref_offset=(3.0, 1.27, 0)))
    # J3 TO NUCLEO 7-pin (right edge, top-to-bottom: 1=GND .. 7=/E5V)
    fps.append(load_footprint_for_pcb(*fp_files["J3"], "J3", "TO_NUCLEO", 55.0, 13.5, 0, {"1": "GND", "2": "+3V3", "3": "/LIDAR_TX", "4": "/MOT_PWM", "5": "/CAN_TX", "6": "/CAN_RX", "7": "/E5V"}, ref_offset=(0, -2.4, 0)))

    # -----------------------------------------------------------------------
    # Copper Routing (2-layer: F.Cu primary, B.Cu solid GND plane + minimal hops)
    # -----------------------------------------------------------------------
    routes = []

    # 1. +5V high-current bus (1.2 mm F.Cu, zero vias on 1 A motor path!)
    routes.append(pcb_poly_route([(6.0, 10.8), (16.0, 10.8), (18.5, 13.3), (18.5, 16.5)], 1.2, "F.Cu", "+5V", "5v_j1_c1"))
    routes.append(pcb_poly_route([(16.0, 10.8), (16.0, 5.5), (16.0, 2.4), (21.08, 2.4), (21.08, 5.5), (21.08, 11.5)], 1.2, "F.Cu", "+5V", "5v_j2_d1"))
    # +5V branch to W1.1 (0.8 mm, 150 mA Nucleo E5V feed: F.Cu to via (24.0, 19.5), then B.Cu around A3 to W1.1)
    routes.append(pcb_poly_route([(21.08, 11.5), (24.0, 14.42), (24.0, 19.5)], 0.8, "F.Cu", "+5V", "5v_w1_top"))
    routes.append(pcb_via(24.0, 19.5, 1.0, 0.5, "+5V", "5v_w1"))
    routes.append(pcb_poly_route([(24.0, 19.5), (18.0, 25.5), (18.0, 41.5), (45.0, 41.5), (45.0, 34.5)], 0.8, "B.Cu", "+5V", "5v_w1_bot"))

    # 2. /MOT- high-current switched motor return (1.2 mm, zero vias!)
    # J2.2 (18.54, 5.5) -> D1.2 (31.24, 11.5) on B.Cu (both THT), then D1.2 -> Q1.3 (33.5625, 16.0) on F.Cu
    routes.append(pcb_poly_route([(18.54, 5.5), (18.54, 8.5), (31.24, 8.5), (31.24, 11.5)], 1.2, "B.Cu", "/MOT-", "motm_j2_d1"))
    routes.append(pcb_poly_route([(31.24, 11.5), (33.5625, 13.8225), (33.5625, 16.0)], 1.2, "F.Cu", "/MOT-", "motm_d1_q1"))

    # 3. /Q1_GATE (0.4 mm F.Cu, ultra-short)
    routes.append(pcb_poly_route([(35.4375, 16.95), (38.55, 16.95), (39.0, 16.5), (39.0, 20.5)], 0.4, "F.Cu", "/Q1_GATE", "q1_gate"))

    # 4. Q1.2 Source to GND plane (0.8 mm F.Cu stub + 2x GND stitching vias right at MOSFET source)
    routes.append(pcb_poly_route([(35.4375, 15.05), (37.2, 15.05), (37.2, 13.3)], 0.8, "F.Cu", "GND", "q1_src"))
    routes.append(pcb_via(37.2, 15.05, 0.8, 0.4, "GND", "q1_gnd1"))
    routes.append(pcb_via(37.2, 13.3, 0.8, 0.4, "GND", "q1_gnd2"))

    # 5. /MOT_PWM (0.4 mm F.Cu, R1.2 -> J3.4)
    routes.append(pcb_poly_route([(46.62, 16.5), (49.5, 16.5), (49.5, 21.12), (55.0, 21.12)], 0.4, "F.Cu", "/MOT_PWM", "mot_pwm"))

    # 6. /LIDAR_TX (0.35 mm F.Cu, J2.5 -> J3.3, well separated from switching node)
    routes.append(pcb_poly_route([(26.16, 5.5), (49.5, 5.5), (51.5, 7.5), (51.5, 17.5), (52.58, 18.58), (55.0, 18.58)], 0.35, "F.Cu", "/LIDAR_TX", "lidar_tx"))

    # 7. /E5V (0.8 mm F.Cu, W1.2 -> J3.7)
    routes.append(pcb_poly_route([(47.54, 34.5), (50.5, 34.5), (52.5, 32.5), (52.5, 28.74), (55.0, 28.74)], 0.8, "F.Cu", "/E5V", "e5v"))

    # 8. +3V3 (0.5 mm F.Cu, J3.2 -> behind J3 -> A3.1, zero vias!)
    routes.append(pcb_poly_route([(55.0, 16.04), (57.8, 16.04), (57.8, 33.5), (51.5, 39.8), (37.5, 39.8), (35.0, 37.3), (35.0, 28.0)], 0.5, "F.Cu", "+3V3", "3v3"))

    # 9. /CAN_RX (0.35 mm B.Cu, J3.6 -> A3.4, zero vias!)
    routes.append(pcb_poly_route([(55.0, 26.20), (27.38, 26.20), (27.38, 28.0)], 0.35, "B.Cu", "/CAN_RX", "can_rx"))

    # 10. /CAN_TX (0.35 mm F.Cu, J3.5 -> A3.3, zero vias!)
    routes.append(pcb_poly_route([(55.0, 23.66), (31.26, 23.66), (29.92, 25.00), (29.92, 28.0)], 0.35, "F.Cu", "/CAN_TX", "can_tx"))

    # 11. /CANH & /CANL (0.4 mm coupled differential pair, A3 -> J4, zero vias!)
    # /CANL on F.Cu (A3.6 -> J4.2)
    routes.append(pcb_poly_route([(22.30, 28.0), (6.08, 28.0), (6.0, 28.08)], 0.4, "F.Cu", "/CANL", "canl"))
    # /CANH on F.Cu (A3.5 -> J4.1, parallel to /CANL)
    routes.append(pcb_poly_route([(24.84, 28.0), (24.84, 25.0), (22.84, 23.0), (6.0, 23.0)], 0.4, "F.Cu", "/CANH", "canh"))

    # 12. Extra GND stitching vias around the board for solid return paths
    # (THT GND pins J1.2, C1.2, J2.4, R2.2, A3.2, J4.3, J3.1 already stitch to B.Cu GND plane!)

    # -----------------------------------------------------------------------
    # Silkscreen Labels (SYS-6 required connector markings + build aids)
    # -----------------------------------------------------------------------
    silk = [
        # Board title & rev
        pcb_gr_text("LIDAR IF G2", 34.0, 2.8, "F.SilkS", 1.0, 0.16, 0, "", "title"),
        pcb_gr_text("REV D-PCB", 46.5, 2.8, "F.SilkS", 0.85, 0.15, 0, "", "rev"),
        # J1 Power pin labels (right of terminal block, x=12.0)
        pcb_gr_text("+5V", 12.0, 10.8, "F.SilkS", 0.85, 0.15, 0, "left", "j1_p1"),
        pcb_gr_text("GND", 12.0, 15.88, "F.SilkS", 0.85, 0.15, 0, "left", "j1_p2"),
        pcb_gr_text("PWR", 12.0, 9.1, "F.SilkS", 0.8, 0.15, 0, "left", "j1_lbl"),
        # J4 CAN pin labels (right of terminal block, x=12.0)
        pcb_gr_text("H", 12.0, 23.0, "F.SilkS", 0.9, 0.15, 0, "left", "j4_p1"),
        pcb_gr_text("L", 12.0, 28.08, "F.SilkS", 0.9, 0.15, 0, "left", "j4_p2"),
        pcb_gr_text("G", 12.0, 33.16, "F.SilkS", 0.9, 0.15, 0, "left", "j4_p3"),
        pcb_gr_text("CAN", 12.0, 35.6, "F.SilkS", 0.85, 0.15, 0, "left", "j4_lbl"),
        # J2 Lidar pad labels (+ - V G T) just below J2 pins
        pcb_gr_text("+", 16.0, 7.9, "F.SilkS", 0.85, 0.15, 0, "", "j2_p1"),
        pcb_gr_text("-", 18.54, 7.9, "F.SilkS", 0.85, 0.15, 0, "", "j2_p2"),
        pcb_gr_text("V", 21.08, 7.9, "F.SilkS", 0.85, 0.15, 0, "", "j2_p3"),
        pcb_gr_text("G", 23.62, 7.9, "F.SilkS", 0.85, 0.15, 0, "", "j2_p4"),
        pcb_gr_text("T", 26.16, 7.9, "F.SilkS", 0.85, 0.15, 0, "", "j2_p5"),
        pcb_gr_text("LIDAR", 21.08, 2.2, "F.SilkS", 0.85, 0.15, 0, "", "j2_lbl"),
        # J3 Nucleo pin labels just left of J3 (x=52.8, right-justified)
        pcb_gr_text("1 GND", 52.8, 13.50, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p1"),
        pcb_gr_text("2 3V3", 52.8, 16.04, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p2"),
        pcb_gr_text("3 TX", 52.8, 18.58, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p3"),
        pcb_gr_text("4 PWM", 52.8, 21.12, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p4"),
        pcb_gr_text("5 CTX", 52.8, 23.66, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p5"),
        pcb_gr_text("6 CRX", 52.8, 26.20, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p6"),
        pcb_gr_text("7 E5V", 52.8, 28.74, "F.SilkS", 0.8, 0.15, 0, "right", "j3_p7"),
        pcb_gr_text("NUCLEO", 54.5, 9.6, "F.SilkS", 0.85, 0.15, 0, "", "j3_lbl"),
        # W1 E5V jumper reminder
        pcb_gr_text("E5V", 46.27, 37.9, "F.SilkS", 0.85, 0.15, 0, "", "w1_lbl"),
        pcb_gr_text("OPEN=USB", 46.27, 39.5, "F.SilkS", 0.8, 0.14, 0, "", "w1_n1"),
        # Bottom silkscreen summary (placed in pad-free center below A3 pins)
        pcb_gr_text("GROUP 2 LIDAR IF", 29.0, 32.0, "B.SilkS", 0.9, 0.15, 0, "", "b_t1"),
        pcb_gr_text("REV D-PCB 60x45", 29.0, 34.2, "B.SilkS", 0.85, 0.15, 0, "", "b_t2"),
        pcb_gr_text("W1: OPEN=USB", 29.0, 36.8, "B.SilkS", 0.8, 0.14, 0, "", "b_t3"),
        pcb_gr_text("CLOSED=E5V", 29.0, 38.6, "B.SilkS", 0.8, 0.14, 0, "", "b_t4"),
        pcb_gr_text("J3: 1G 2:3V3 3:PA10 4:PB4 5:PB9 6:PB8 7:E5V", 30.0, 43.2, "B.SilkS", 0.8, 0.14, 0, "", "b_t5"),
    ]

    return f"""(kicad_pcb
	(version 20241229)
	(generator "pcbnew")
	(generator_version "10.0")
	(general
		(thickness 1.6)
		(legacy_teardrops no)
	)
	(paper "A4")
	(title_block
		(title "Group 2 Lidar Interface Board")
		(date "2026-12-06")
		(rev "D-PCB")
		(company "Room-mapping robot 2026, Group 2")
		(comment 1 "60 x 45 mm 2-layer PCB, 4x M3 mounting holes (52 x 37 mm)")
		(comment 2 "Q1=AO3400 (SOT-23), D1=1N5819, R1=100R, R2=3.3k, C1=10-100uF, A3=SN65HVD230 module")
	)
	(layers
		(0 "F.Cu" signal)
		(2 "B.Cu" signal)
		(9 "F.Adhes" user "F.Adhesive")
		(11 "B.Adhes" user "B.Adhesive")
		(13 "F.Paste" user)
		(15 "B.Paste" user)
		(5 "F.SilkS" user "F.Silkscreen")
		(7 "B.SilkS" user "B.Silkscreen")
		(1 "F.Mask" user)
		(3 "B.Mask" user)
		(17 "Dwgs.User" user "User.Drawings")
		(19 "Cmts.User" user "User.Comments")
		(21 "Eco1.User" user "User.Eco1")
		(23 "Eco2.User" user "User.Eco2")
		(25 "Edge.Cuts" user)
		(27 "Margin" user)
		(31 "F.CrtYd" user "F.Courtyard")
		(29 "B.CrtYd" user "B.Courtyard")
		(35 "F.Fab" user)
		(33 "B.Fab" user)
	)
	(setup
		(pad_to_mask_clearance 0.05)
		(allow_soldermask_bridges_in_footprints no)
		(tenting front back)
		(pcbplotparams
			(layerselection 0x00000000_00000000_00010fc0_ffffffff)
			(plot_on_all_layers_selection 0x00000000_00000000_00000000_00000000)
			(disableapertmacros no)
			(usegerberextensions yes)
			(usegerberattributes yes)
			(usegerberadvancedattributes yes)
			(creategerberjobfile yes)
			(dashed_line_dash_ratio 12.000000)
			(dashed_line_gap_ratio 3.000000)
			(svgprecision 4)
			(plotframeref no)
			(mode 1)
			(useauxorigin no)
			(hpglpennumber 1)
			(hpglpenspeed 20)
			(hpglpendiameter 15.000000)
			(pdf_front_fp_property_popups yes)
			(pdf_back_fp_property_popups yes)
			(pdf_metadata yes)
			(pdf_single_document no)
			(dxfpolygonmode yes)
			(dxfimperialunits yes)
			(dxfusepcbnewfont yes)
			(psnegative no)
			(psa4output no)
			(plot_black_and_white yes)
			(sketchpadsonfab no)
			(plotpadnumbers no)
			(hidednponfab no)
			(sketchdnponfab yes)
			(crossoutdnponfab yes)
			(subtractmaskfromsilk yes)
			(outputformat 1)
			(mirror no)
			(drillshape 1)
			(scaleselection 1)
			(outputdirectory "gerbers/")
		)
	)
{nets_str}{"".join(fps)}{build_edge_cuts()}{"".join(silk)}{"".join(routes)}{build_gnd_zone()})
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent), help="Output directory")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    sch = build_schematic(out)
    sch_path = out / "lidar_interface.kicad_sch"
    sch_path.write_text(sch, encoding="utf-8")
    print(f"Wrote {sch_path}")

    pcb = build_pcb(out)
    pcb_path = out / "lidar_interface.kicad_pcb"
    pcb_path.write_text(pcb, encoding="utf-8")
    print(f"Wrote {pcb_path}")


if __name__ == "__main__":
    main()
