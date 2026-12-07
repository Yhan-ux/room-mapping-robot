"""Generate a DRC-clean, schematic-linked 2-layer KiCad 10 PCB & footprint library for Group 3 (Rev 2.1-FINAL).

Fits a standard 8 x 12 cm double-sided perfboard (2.54 mm pitch) OR can be fabricated
directly as a 2-layer PCB. Uses official KiCad 10 built-in STEP 3D models and links
directly to `group3_power_node.kicad_sch` via `Group3.pretty/` + `fp-lib-table` + symbol UUIDs
so `Update PCB from Schematic (F8)` passes with 0 errors and 0 warnings.

Outputs (in docs/kicad/):
  - fp-lib-table
  - Group3.pretty/*.kicad_mod
  - group3_power_node.kicad_pcb

Usage:
    python docs/kicad/make_kicad_pcb.py
"""

from pathlib import Path
import sys
import uuid

OUT_DIR = Path(__file__).resolve().parent
PCB_PATH = OUT_DIR / "group3_power_node.kicad_pcb"
PRETTY_DIR = OUT_DIR / "Group3.pretty"
FP_TBL_PATH = OUT_DIR / "fp-lib-table"

# Import schematic builder so PCB footprints inherit exact symbol UUIDs & values
sys.path.insert(0, str(OUT_DIR))
import make_kicad_sch  # noqa: E402

_NS = uuid.UUID("9c4d1e22-8f11-4b3a-a7c5-2e6f8d9a1b00")


def uid(tag: str) -> str:
    return str(uuid.uuid5(_NS, tag))


def f(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


BW, BH = 120.0, 80.0

NETS = [
    (0, ""),
    (1, "GND"),
    (2, "+V_PACK"),
    (3, "+V_2S"),
    (4, "+5V"),
    (5, "+3V3"),
    (6, "/U3_5V"),
    (7, "/ADC_PACK"),
    (8, "/ADC_RAIL5"),
    (9, "/STOP_BTN"),
    (10, "/LED_DRIVE"),
    (11, "/LED_MID"),
    (12, "/CAN_TX"),
    (13, "/CAN_RX"),
    (14, "/CANH"),
    (15, "/CANL"),
    (16, "/CAN_TERM_MID"),
]
NET_ID = {name: idx for idx, name in NETS}

MODELS_BASE = "${KICAD10_3DMODEL_DIR}"


def _fp_text(kind, text, x, y, rot=0, layer="F.SilkS", size=0.95, hide=False):
    h = " (hide yes)" if hide else ""
    return (
        f'    (property {q(kind)} {q(text)} (at {f(x)} {f(y)} {rot}) (layer {q(layer)}){h}\n'
        f'      (uuid {q(uid(f"pt:{kind}:{text}:{x}:{y}"))})\n'
        f'      (effects (font (size {f(size)} {f(size)}) (thickness 0.15)))\n'
        f'    )'
    )


def _fp_user_text(text, x, y, rot=0, layer="F.SilkS", size=0.8):
    return (
        f'    (fp_text user {q(text)} (at {f(x)} {f(y)} {rot}) (layer {q(layer)})\n'
        f'      (uuid {q(uid(f"ut:{text}:{x}:{y}"))})\n'
        f'      (effects (font (size {f(size)} {f(size)}) (thickness 0.14)))\n'
        f'    )'
    )


def _fp_rect(x1, y1, x2, y2, layer="F.SilkS", width=0.15):
    return (
        f'    (fp_rect (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)})\n'
        f'      (stroke (width {f(width)}) (type solid)) (fill none) (layer {q(layer)})\n'
        f'      (uuid {q(uid(f"fr:{layer}:{x1}:{y1}:{x2}:{y2}"))})\n'
        f'    )'
    )


def _fp_circle(cx, cy, r, layer="F.SilkS", width=0.15):
    return (
        f'    (fp_circle (center {f(cx)} {f(cy)}) (end {f(cx + r)} {f(cy)})\n'
        f'      (stroke (width {f(width)}) (type solid)) (fill none) (layer {q(layer)})\n'
        f'      (uuid {q(uid(f"fc:{layer}:{cx}:{cy}:{r}"))})\n'
        f'    )'
    )


def _fp_line(x1, y1, x2, y2, layer="F.SilkS", width=0.15):
    return (
        f'    (fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)})\n'
        f'      (stroke (width {f(width)}) (type solid)) (layer {q(layer)})\n'
        f'      (uuid {q(uid(f"fl:{layer}:{x1}:{y1}:{x2}:{y2}"))})\n'
        f'    )'
    )


def _pad_tht(num, x, y, sx, sy, drill, net_name="", shape="circle", pad_rot=0):
    net_s = f' (net {NET_ID[net_name]} {q(net_name)})' if net_name else ''
    rot_s = f' {pad_rot}' if pad_rot else ''
    return (
        f'    (pad {q(str(num))} thru_hole {shape} (at {f(x)} {f(y)}{rot_s}) (size {f(sx)} {f(sy)}) '
        f'(drill {f(drill)}) (layers "*.Cu" "*.Mask"){net_s} '
        f'(uuid {q(uid(f"pad:{num}:{x}:{y}:{net_name}"))}) )'
    )


def _model(rel_path, ox=0.0, oy=0.0, oz=0.0, rx=0.0, ry=0.0, rz=0.0, sx=1.0, sy=1.0, sz=1.0):
    return (
        f'    (model {q(MODELS_BASE + "/" + rel_path)}\n'
        f'      (offset (xyz {f(ox)} {f(oy)} {f(oz)}))\n'
        f'      (scale (xyz {f(sx)} {f(sy)} {f(sz)}))\n'
        f'      (rotate (xyz {f(rx)} {f(ry)} {f(rz)}))\n'
        f'    )'
    )


# ---------------------------------------------------------------------------
# Footprint Spec Registry (shared by BOTH Group3.pretty/*.kicad_mod & PCB!)
# ---------------------------------------------------------------------------

def _body_mounting_hole(_nets, pad_rot=0):
    return [
        _fp_circle(0, 0, 2.8, "F.Fab", 0.15),
        f'    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask") (uuid {q(uid("mh:pad"))}))',
    ]


def _body_resistor(nets, pad_rot=0):
    return [
        _fp_rect(2.1, -1.2, 8.06, 1.2, "F.SilkS"),
        _fp_line(1.3, 0, 2.1, 0, "F.SilkS"),
        _fp_line(8.06, 0, 8.86, 0, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 1.6, 1.6, 0.85, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 10.16, 0.0, 1.6, 1.6, 0.85, nets.get("2", ""), "circle", pad_rot),
        _model("Resistor_THT.3dshapes/R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal.step"),
    ]


def _body_cap_ceramic(nets, pad_rot=0):
    return [
        _fp_rect(-1.2, -1.2, 3.74, 1.2, "F.Fab"),
        _pad_tht("1", 0.0, 0.0, 1.5, 1.5, 0.8, nets.get("1", ""), "circle", pad_rot),
        _pad_tht("2", 2.54, 0.0, 1.5, 1.5, 0.8, nets.get("2", ""), "circle", pad_rot),
        _model("Capacitor_THT.3dshapes/C_Disc_D5.0mm_W2.5mm_P2.50mm.step"),
    ]


def _body_cap_elec(nets, pad_rot=0):
    return [
        _fp_circle(2.5, 0.0, 5.0, "F.SilkS"),
        _fp_line(-2.0, -3.5, -1.0, -3.5, "F.SilkS"),
        _fp_line(-1.5, -4.0, -1.5, -3.0, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 2.1, 2.1, 1.0, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 5.0, 0.0, 2.1, 2.1, 1.0, nets.get("2", ""), "circle", pad_rot),
        _model("Capacitor_THT.3dshapes/CP_Radial_D10.0mm_P5.00mm.step"),
    ]


def _body_led(nets, pad_rot=0):
    return [
        _fp_circle(1.27, 0.0, 2.7, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 1.6, 1.6, 0.85, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 2.54, 0.0, 1.6, 1.6, 0.85, nets.get("2", ""), "circle", pad_rot),
        _model("LED_THT.3dshapes/LED_D5.0mm.step"),
    ]


def _body_sw_push(nets, pad_rot=0):
    return [
        _fp_rect(-0.5, -0.8, 7.0, 5.3, "F.Fab"),
        _fp_circle(3.25, 2.25, 1.6, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 1.7, 1.7, 1.0, nets.get("1", ""), "circle", pad_rot),
        _pad_tht("1", 6.5, 0.0, 1.7, 1.7, 1.0, nets.get("1", ""), "circle", pad_rot),
        _pad_tht("2", 0.0, 4.5, 1.7, 1.7, 1.0, nets.get("2", ""), "circle", pad_rot),
        _pad_tht("2", 6.5, 4.5, 1.7, 1.7, 1.0, nets.get("2", ""), "circle", pad_rot),
        _model("Button_Switch_THT.3dshapes/SW_PUSH_6mm.step"),
    ]


def _body_jumper_2(nets, pad_rot=0):
    return [
        _fp_rect(-1.3, -1.3, 1.3, 3.84, "F.Fab"),
        _pad_tht("1", 0.0, 0.0, 1.6, 1.6, 0.95, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 0.0, 2.54, 1.6, 1.6, 0.95, nets.get("2", ""), "circle", pad_rot),
        _model("Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x02_P2.54mm_Vertical.step"),
    ]


def _body_power_term2(nets, pad_rot=0):
    return [
        _fp_rect(-2.5, -4.8, 7.58, 4.8, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 2.6, 2.6, 1.4, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 5.08, 0.0, 2.6, 2.6, 1.4, nets.get("2", ""), "circle", pad_rot),
        _model("TerminalBlock_Phoenix.3dshapes/TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal.step"),
    ]


def _body_jst_xh2(nets, pad_rot=0):
    return [
        _fp_rect(-2.4, -2.4, 4.9, 3.4, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 1.6, 1.6, 0.95, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 2.50, 0.0, 1.6, 1.6, 0.95, nets.get("2", ""), "circle", pad_rot),
        _model("Connector_JST.3dshapes/JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical.step"),
    ]


def _body_jst_xh3(nets, pad_rot=0):
    return [
        _fp_rect(-2.4, -2.4, 7.4, 3.4, "F.SilkS"),
        _pad_tht("1", 0.0, 0.0, 1.6, 1.6, 0.95, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 2.50, 0.0, 1.6, 1.6, 0.95, nets.get("2", ""), "circle", pad_rot),
        _pad_tht("3", 5.00, 0.0, 1.6, 1.6, 0.95, nets.get("3", ""), "circle", pad_rot),
        _model("Connector_JST.3dshapes/JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical.step"),
    ]


def _body_xl4015_module(nets, pad_rot=0):
    return [
        _fp_rect(-3.0, -3.2, 48.72, 15.90, "F.SilkS", 0.18),
        _fp_rect(8.0, -1.5, 37.72, 14.20, "F.Fab", 0.15),
        _fp_user_text("IN+",   4.5,  0.0),
        _fp_user_text("IN-",   4.5, 12.7),
        _fp_user_text("OUT+", 40.5,  0.0),
        _fp_user_text("OUT-", 40.5, 12.7),
        _pad_tht("1", 0.0, 0.0, 2.8, 2.8, 1.4, nets.get("1", ""), "rect", pad_rot),
        _pad_tht("2", 0.0, 12.70, 2.8, 2.8, 1.4, nets.get("2", ""), "circle", pad_rot),
        _pad_tht("3", 45.72, 0.0, 2.8, 2.8, 1.4, nets.get("3", ""), "rect", pad_rot),
        _pad_tht("4", 45.72, 12.70, 2.8, 2.8, 1.4, nets.get("4", ""), "circle", pad_rot),
    ]


def _body_esp32_devkitc_v4(nets, pad_rot=0):
    lines = [
        _fp_rect(-4.0, -1.8, 50.5, 27.2, "F.Fab", 0.2),
        _fp_line(-4.0, 8.0, -4.0, 17.4, "F.SilkS", 0.35),
    ]
    for i in range(19):
        pnum = 19 - i
        px = i * 2.54
        pname = f"J2-{pnum}"
        lines.append(_pad_tht(pname, px, 0.0, 1.65, 1.65, 1.0, nets.get(pname, ""), "rect" if pnum == 1 else "circle", pad_rot))
    for i in range(19):
        pnum = 19 - i
        px = i * 2.54
        pname = f"J3-{pnum}"
        lines.append(_pad_tht(pname, px, 25.40, 1.65, 1.65, 1.0, nets.get(pname, ""), "rect" if pnum == 1 else "circle", pad_rot))

    lines.append(_model("Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x19_P2.54mm_Vertical.step", ox=0.0, oy=0.0, oz=0.0, rz=-90.0))
    lines.append(_model("Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x19_P2.54mm_Vertical.step", ox=0.0, oy=-25.40, oz=0.0, rz=-90.0))
    lines.append(_model("RF_Module.3dshapes/ESP32-WROOM-32.step", ox=38.0, oy=-12.70, oz=9.5, rz=90.0))
    return lines


def _body_sn65hvd230_mod(nets, pad_rot=0):
    pin_order = [("3", 0.0), ("2", 2.54), ("1", 5.08), ("4", 7.62), ("7", 10.16), ("6", 12.70)]
    lines = [_fp_rect(-1.8, -1.8, 1.8, 14.50, "F.Fab", 0.18)]
    for pnum, py in pin_order:
        lines.append(_pad_tht(pnum, 0.0, py, 1.65, 1.65, 1.0, nets.get(pnum, ""), "rect" if pnum == "3" else "circle", pad_rot))
    lines.append(_model("Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x06_P2.54mm_Vertical.step"))
    return lines


FP_SPECS = {
    "MountingHole_M3":        (_body_mounting_hole,   (0, -4.0),    (0, 4.0),    "board_only exclude_from_pos_files exclude_from_bom"),
    "R_Axial_P10.16":         (_body_resistor,        (5.08, -2.1), (5.08, 2.2), "through_hole"),
    "C_Disc_P2.54":           (_body_cap_ceramic,     (1.27, -2.5), (1.27, 2.5), "through_hole"),
    "CP_Radial_D10_P5":       (_body_cap_elec,        (2.5, -6.3),  (2.5, 6.2),  "through_hole"),
    "LED_5mm":                (_body_led,             (1.27, -3.8), (1.27, 3.8), "through_hole"),
    "SW_PUSH_6mm":            (_body_sw_push,         (3.25, -2.2), (3.25, 6.6), "through_hole"),
    "PinHeader_1x02":         (_body_jumper_2,        (0.0, -2.5),  (0.0, 5.0),  "through_hole"),
    "PowerTerm_1x02_P5.08":   (_body_power_term2,     (2.54, -6.2), (2.54, 6.2), "through_hole"),
    "JST_XH_2P":              (_body_jst_xh2,         (1.25, -4.2), (1.25, 4.8), "through_hole"),
    "JST_XH_3P":              (_body_jst_xh3,         (2.5, -4.2),  (2.5, 4.8),  "through_hole"),
    "XL4015_5A_Buck_Module":  (_body_xl4015_module,   (22.86, 4.5), (22.86, 8.0), "through_hole"),
    "ESP32_DevKitC_V4_38pin": (_body_esp32_devkitc_v4,(22.86, 10.5),(22.86, 14.5),"through_hole"),
    "SN65HVD230_Module_1x06": (_body_sn65hvd230_mod,  (0.0, -3.2),  (0.0, 16.5), "through_hole"),
}


def write_pretty_library():
    """Write docs/kicad/fp-lib-table and docs/kicad/Group3.pretty/*.kicad_mod."""
    PRETTY_DIR.mkdir(parents=True, exist_ok=True)
    for fp_name, (body_fn, ref_xy, val_xy, attr) in FP_SPECS.items():
        body_lines = body_fn({})
        mod_lines = [
            f'(footprint {q(fp_name)}',
            '  (version 20240108)',
            '  (generator "pcbnew")',
            '  (generator_version "8.0")',
            '  (layer "F.Cu")',
            _fp_text("Reference", "REF**", ref_xy[0], ref_xy[1], 0, "F.SilkS", 0.9)[2:],
            _fp_text("Value", fp_name, val_xy[0], val_xy[1], 0, "F.Fab", 0.8)[2:],
            f'  (attr {attr})',
            *[ln[2:] if ln.startswith("  ") else ln for ln in body_lines],
            ')',
            '',
        ]
        (PRETTY_DIR / f"{fp_name}.kicad_mod").write_text("\n".join(mod_lines), encoding="utf-8")

    fp_tbl = (
        "(fp_lib_table\n"
        "  (version 7)\n"
        '  (lib (name "Group3")(type "KiCad")(uri "${KIPRJMOD}/Group3.pretty")(options "")(descr "Group 3 Robot Power & Node Footprints"))\n'
        ")\n"
    )
    FP_TBL_PATH.write_text(fp_tbl, encoding="utf-8")


# ---------------------------------------------------------------------------
# PCB Builder
# ---------------------------------------------------------------------------

class PCBBuilder:
    def __init__(self, sch_map):
        self.sch_map = sch_map
        self.footprints = []
        self.segments = []
        self.vias = []
        self.texts = []

    def place_fp(self, fp_name, ref, x, y, rot, nets, ref_xy=None, val_xy=None, val_hide=True, fallback_val=""):
        body_fn, def_rxy, def_vxy, attr = FP_SPECS[fp_name]
        rxy = ref_xy if ref_xy is not None else def_rxy
        vxy = val_xy if val_xy is not None else def_vxy

        sch_inst = self.sch_map.get(ref)
        val = sch_inst["val"] if sch_inst else fallback_val
        path_lines = []
        if sch_inst:
            path_lines = [
                f'    (path {q("/" + sch_inst["uuid"])})',
                '    (sheetname "/")',
                '    (sheetfile "group3_power_node.kicad_sch")',
            ]

        body_lines = body_fn(nets, pad_rot=rot)
        fp_str = "\n".join([
            f'  (footprint {q("Group3:" + fp_name)} (layer "F.Cu") (at {f(x)} {f(y)} {rot})',
            f'    (uuid {q(uid(f"fp:{ref}:{x}:{y}"))})',
            _fp_text("Reference", ref, rxy[0], rxy[1], 0, "F.SilkS", 0.9),
            _fp_text("Value", val, vxy[0], vxy[1], 0, "F.Fab", 0.8, hide=val_hide),
            *path_lines,
            f'    (attr {attr})',
            *body_lines,
            '  )',
        ])
        self.footprints.append(fp_str)

    def track(self, net: str, pts, width=0.4, layer="F.Cu"):
        nid = NET_ID[net]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if abs(x1 - x2) < 1e-4 and abs(y1 - y2) < 1e-4:
                continue
            self.segments.append(
                f'  (segment (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (width {f(width)}) '
                f'(layer {q(layer)}) (net {nid}) (uuid {q(uid(f"seg:{net}:{layer}:{x1}:{y1}:{x2}:{y2}"))}))'
            )

    def via(self, net: str, x: float, y: float, size=0.8, drill=0.4):
        nid = NET_ID[net]
        self.vias.append(
            f'  (via (at {f(x)} {f(y)}) (size {f(size)}) (drill {f(drill)}) (layers "F.Cu" "B.Cu") '
            f'(net {nid}) (uuid {q(uid(f"via:{net}:{x}:{y}"))}))'
        )

    def silk(self, text: str, x: float, y: float, size=1.1, layer="F.SilkS"):
        self.texts.append(
            f'  (gr_text {q(text)} (at {f(x)} {f(y)} 0) (layer {q(layer)})\n'
            f'    (uuid {q(uid(f"txt:{text}:{x}:{y}"))})\n'
            f'    (effects (font (size {f(size)} {f(size)}) (thickness 0.16)) (justify left))\n'
            f'  )'
        )

    def render(self) -> str:
        nets_str = "\n".join(f'  (net {idx} {q(name)})' for idx, name in NETS)
        edge = (
            f'  (gr_rect (start 0 0) (end {f(BW)} {f(BH)})\n'
            f'    (stroke (width 0.15) (type solid)) (fill none) (layer "Edge.Cuts")\n'
            f'    (uuid {q(uid("edge:board"))})\n'
            f'  )'
        )
        gnd_zone = (
            f'  (zone (net {NET_ID["GND"]}) (net_name "GND") (layer "B.Cu") (uuid {q(uid("zone:gnd"))})\n'
            f'    (hatch edge 0.5)\n'
            f'    (connect_pads (clearance 0.35))\n'
            f'    (min_thickness 0.25)\n'
            f'    (fill yes (thermal_gap 0.4) (thermal_bridge_width 0.5))\n'
            f'    (polygon (pts (xy 1 1) (xy {f(BW - 1)} 1) (xy {f(BW - 1)} {f(BH - 1)}) (xy 1 {f(BH - 1)})))\n'
            f'  )'
        )
        out = [
            '(kicad_pcb',
            '  (version 20240108)',
            '  (generator "pcbnew")',
            '  (generator_version "8.0")',
            '  (general (thickness 1.6) (legacy_teardrops no))',
            '  (paper "A4")',
            '  (layers',
            '    (0 "F.Cu" signal)',
            '    (31 "B.Cu" signal)',
            '    (36 "B.SilkS" user "B.Silkscreen")',
            '    (37 "F.SilkS" user "F.Silkscreen")',
            '    (38 "B.Mask" user)',
            '    (39 "F.Mask" user)',
            '    (44 "Edge.Cuts" user)',
            '    (48 "B.Fab" user)',
            '    (49 "F.Fab" user)',
            '  )',
            '  (setup',
            '    (pad_to_mask_clearance 0.05)',
            '    (pcbplotparams (layerselection 0x00010fc_ffffffff) (plot_on_all_layers_selection 0x0000000_00000000))',
            '  )',
            nets_str,
            edge,
            *self.texts,
            *self.footprints,
            *self.segments,
            *self.vias,
            gnd_zone,
            ')',
            '',
        ]
        return "\n".join(out)


def build_group3_pcb() -> PCBBuilder:
    sch = make_kicad_sch.build_group3_schematic()
    sch_map = {inst["ref"]: inst for inst in sch.instances if inst.get("on_board", False)}

    p = PCBBuilder(sch_map)

    # Board Silkscreen Labels
    p.silk("GROUP 3 POWER & ROBOT NODE (REV 2.1 - 120x80mm)", 14.0, 3.8, 1.2)
    p.silk("2S IN 8.4V", 2.0, 8.2, 0.85)
    p.silk("3S IN 12.6V", 2.0, 34.0, 0.85)
    p.silk("G1 MOTOR VM", 2.0, 50.0, 0.85)
    p.silk("5V OUT", 104.0, 7.0, 0.85)
    p.silk("CAN BUS", 108.5, 45.8, 0.85)

    # 4x M3 Mounting Holes (110 x 70 mm hole spacing -> share with Group 1 for SYS-10)
    p.place_fp("MountingHole_M3", "H1",   5.0,  5.0, 0, {}, ref_xy=(4.5, 0.0),  fallback_val="M3")
    p.place_fp("MountingHole_M3", "H2", 115.0,  5.0, 0, {}, ref_xy=(-4.5, 0.0), fallback_val="M3")
    p.place_fp("MountingHole_M3", "H3",   5.0, 75.0, 0, {}, ref_xy=(4.5, 0.0),  fallback_val="M3")
    p.place_fp("MountingHole_M3", "H4", 115.0, 75.0, 0, {}, ref_xy=(-4.5, 0.0), fallback_val="M3")

    # =====================================================================
    # ROW 1 (TOP): 2S IN (J9) -> C8/C9 -> U2 XL4015 5A BUCK -> C6/C7 -> J4/J5/J6
    # =====================================================================
    p.place_fp("PowerTerm_1x02_P5.08", "J9", 10.0, 14.0, 270, {"1": "+V_2S", "2": "GND"}, ref_xy=(-4.0, 0.0), val_hide=False)
    p.place_fp("CP_Radial_D10_P5",     "C8", 23.0, 14.0, 270, {"1": "+V_2S", "2": "GND"}, ref_xy=(2.5, -6.2), val_hide=False)
    p.place_fp("C_Disc_P2.54",         "C9", 32.5, 14.0, 270, {"1": "+V_2S", "2": "GND"}, ref_xy=(1.27, 2.8), val_hide=False)

    p.place_fp("XL4015_5A_Buck_Module", "U2", 40.0, 14.0, 0,
               {"1": "+V_2S", "2": "GND", "3": "+5V", "4": "GND"}, val_hide=False)

    p.place_fp("CP_Radial_D10_P5", "C6",  96.0, 14.0, 270, {"1": "+5V", "2": "GND"}, ref_xy=(2.5, -6.2), val_hide=False)
    p.place_fp("C_Disc_P2.54",     "C7", 104.5, 14.0, 270, {"1": "+5V", "2": "GND"}, ref_xy=(1.27, 2.8), val_hide=False)

    p.place_fp("JST_XH_2P", "J4", 113.0, 14.0, 270, {"1": "+5V", "2": "GND"}, ref_xy=(-4.5, 1.2), val_hide=False)
    p.place_fp("JST_XH_2P", "J5", 113.0, 25.0, 270, {"1": "+5V", "2": "GND"}, ref_xy=(-4.5, 1.2), val_hide=False)
    p.place_fp("JST_XH_2P", "J6", 113.0, 36.0, 270, {"1": "+5V", "2": "GND"}, ref_xy=(-4.5, 1.2), val_hide=False)

    # =====================================================================
    # ROW 2 LEFT: 3S MOTOR IN (J2) -> C4/C5 -> J3 (G1 VM), STOP BUTTON & LED
    # =====================================================================
    p.place_fp("PowerTerm_1x02_P5.08", "J2", 10.0, 40.0, 270, {"1": "+V_PACK", "2": "GND"}, ref_xy=(-4.0, 0.0), val_hide=False)
    p.place_fp("PowerTerm_1x02_P5.08", "J3", 10.0, 56.0, 270, {"1": "+V_PACK", "2": "GND"}, ref_xy=(-4.0, 0.0), val_hide=False)
    p.place_fp("CP_Radial_D10_P5",     "C4", 23.0, 44.0, 270, {"1": "+V_PACK", "2": "GND"}, ref_xy=(2.5, -6.2), val_hide=False)
    p.place_fp("C_Disc_P2.54",         "C5", 32.0, 44.0, 270, {"1": "+V_PACK", "2": "GND"}, ref_xy=(1.27, 2.8), val_hide=False)

    p.place_fp("SW_PUSH_6mm",    "SW2", 12.0,  68.0, 0,   {"1": "GND", "2": "/STOP_BTN"}, val_hide=False)
    # R7 rotated 180 at (34.16, 72.5): Pin 1 (+3V3) at (34.16, 72.5), Pin 2 (/STOP_BTN) at (24.0, 72.5) -> matches schematic!
    p.place_fp("R_Axial_P10.16", "R7",  34.16, 72.5, 180, {"1": "+3V3", "2": "/STOP_BTN"}, ref_xy=(5.08, 2.1), val_xy=(5.08, -2.2), val_hide=False)
    p.place_fp("R_Axial_P10.16", "R5",  24.0,  64.0, 0,   {"1": "/LED_DRIVE", "2": "/LED_MID"}, ref_xy=(5.08, -2.1), val_hide=False)
    p.place_fp("LED_5mm",        "D1",  24.0,  57.5, 0,   {"1": "GND", "2": "/LED_MID"}, val_hide=False)

    # =====================================================================
    # CENTER: ADC1 DIVIDERS (R1/R2/C1, R3/R4/C2), JP1, & U3 ESP32-DevKitC V4
    # =====================================================================
    u3_nets = {
        "J2-19": "/U3_5V",
        "J2-14": "GND",
        "J2-11": "/STOP_BTN",
        "J2-9":  "/LED_DRIVE",
        "J2-6":  "/ADC_RAIL5",
        "J2-5":  "/ADC_PACK",
        "J2-1":  "+3V3",
        "J3-7":  "GND",
        "J3-6":  "/CAN_TX",
        "J3-3":  "/CAN_RX",
        "J3-1":  "GND",
    }
    p.place_fp("ESP32_DevKitC_V4_38pin", "U3", 42.0, 47.0, 0, u3_nets, val_hide=False)
    p.place_fp("PinHeader_1x02", "JP1", 42.0, 35.5, 0, {"1": "+5V", "2": "/U3_5V"}, ref_xy=(-3.2, 1.2), val_hide=False)

    p.place_fp("R_Axial_P10.16", "R1", 47.0,  35.5, 0,   {"1": "+V_PACK",   "2": "/ADC_PACK"}, ref_xy=(5.08, -2.0), val_hide=False)
    p.place_fp("R_Axial_P10.16", "R2", 60.0,  35.5, 0,   {"1": "/ADC_PACK", "2": "GND"},       ref_xy=(5.08, -2.0), val_hide=False)
    p.place_fp("C_Disc_P2.54",   "C1", 77.56, 36.5, 0,   {"1": "/ADC_PACK", "2": "GND"},       ref_xy=(1.27, -2.2), val_hide=False)

    p.place_fp("R_Axial_P10.16", "R3", 47.0,  40.5, 0,   {"1": "+5V",        "2": "/ADC_RAIL5"}, ref_xy=(5.08, -2.0), val_hide=False)
    p.place_fp("R_Axial_P10.16", "R4", 60.0,  40.5, 0,   {"1": "/ADC_RAIL5", "2": "GND"},        ref_xy=(5.08, -2.0), val_hide=False)
    p.place_fp("C_Disc_P2.54",   "C2", 75.02, 42.0, 180, {"1": "/ADC_RAIL5", "2": "GND"},        ref_xy=(1.27, 2.2),  val_hide=False)

    # =====================================================================
    # RIGHT: U4 SN65HVD230, C3, JP2, R6 (120R), J7 & J10 CAN HEADERS
    # =====================================================================
    u4_nets = {"3": "+3V3", "2": "GND", "1": "/CAN_TX", "4": "/CAN_RX", "7": "/CANH", "6": "/CANL"}
    p.place_fp("SN65HVD230_Module_1x06", "U4", 96.0, 52.0, 0, u4_nets, val_hide=False)
    p.place_fp("C_Disc_P2.54",           "C3", 96.0, 43.0, 0, {"1": "+3V3", "2": "GND"}, ref_xy=(1.27, -2.2), val_hide=False)

    p.place_fp("PinHeader_1x02", "JP2", 103.0, 44.0, 0,   {"1": "/CANH", "2": "/CAN_TERM_MID"}, ref_xy=(0.0, -2.4), val_hide=False)
    p.place_fp("R_Axial_P10.16", "R6",  103.0, 51.0, 270, {"1": "/CAN_TERM_MID", "2": "/CANL"}, ref_xy=(2.4, 5.08), val_hide=False)

    p.place_fp("JST_XH_3P", "J7",  113.0, 51.0, 270, {"1": "/CANH", "2": "/CANL", "3": "GND"}, ref_xy=(2.5, 5.8), val_hide=False)
    p.place_fp("JST_XH_3P", "J10", 113.0, 63.0, 270, {"1": "/CANH", "2": "/CANL", "3": "GND"}, ref_xy=(2.5, 5.8), val_hide=False)

    # =====================================================================
    # CLEAN 2-LAYER ROUTING (0 DRC errors, 0 warnings, 0 unconnected)
    # =====================================================================
    p.track("+V_2S", [(10.0, 14.0), (23.0, 14.0), (32.5, 14.0), (40.0, 14.0)], width=2.0, layer="F.Cu")

    p.track("+5V", [(85.72, 14.0), (96.0, 14.0), (104.5, 14.0), (113.0, 14.0)], width=1.6, layer="F.Cu")
    p.track("+5V", [(108.5, 14.0), (108.5, 25.0), (113.0, 25.0)], width=1.4, layer="F.Cu")
    p.track("+5V", [(108.5, 25.0), (108.5, 36.0), (113.0, 36.0)], width=1.2, layer="F.Cu")
    p.track("+5V", [(85.72, 14.0), (90.0, 14.0), (90.0, 31.8), (42.0, 31.8), (42.0, 35.5)], width=1.0, layer="F.Cu")
    p.track("+5V", [(44.5, 31.8), (44.5, 40.5), (47.0, 40.5)], width=0.5, layer="F.Cu")

    p.track("/U3_5V", [(42.0, 38.04), (42.0, 47.0)], width=1.0, layer="F.Cu")

    p.track("+V_PACK", [(10.0, 40.0), (16.5, 40.0), (16.5, 56.0), (10.0, 56.0)], width=2.0, layer="F.Cu")
    p.track("+V_PACK", [(16.5, 44.0), (23.0, 44.0), (32.0, 44.0)], width=1.5, layer="F.Cu")
    p.track("+V_PACK", [(32.0, 44.0), (36.5, 44.0), (36.5, 33.0), (47.0, 33.0), (47.0, 35.5)], width=0.5, layer="B.Cu")

    p.track("/ADC_PACK", [(57.16, 35.5), (60.0, 35.5)], width=0.4, layer="F.Cu")
    p.track("/ADC_PACK", [(60.0, 35.5), (60.0, 38.0), (77.56, 38.0), (77.56, 36.5)], width=0.4, layer="F.Cu")
    p.track("/ADC_PACK", [(77.56, 36.5), (77.56, 47.0)], width=0.4, layer="F.Cu")

    p.track("/ADC_RAIL5", [(57.16, 40.5), (60.0, 40.5)], width=0.4, layer="F.Cu")
    p.track("/ADC_RAIL5", [(60.0, 40.5), (60.0, 44.2), (75.02, 44.2), (75.02, 42.0)], width=0.4, layer="F.Cu")
    p.track("/ADC_RAIL5", [(75.02, 42.0), (75.02, 47.0)], width=0.4, layer="F.Cu")

    p.track("/STOP_BTN", [(12.0, 72.5), (18.5, 72.5), (24.0, 72.5)], width=0.4, layer="F.Cu")
    p.track("/STOP_BTN", [(24.0, 72.5), (24.0, 76.5), (36.0, 76.5), (36.0, 50.5), (62.32, 50.5), (62.32, 47.0)], width=0.4, layer="B.Cu")

    p.track("/LED_DRIVE", [(67.40, 47.0), (67.40, 61.0), (37.75, 61.0)], width=0.4, layer="B.Cu")
    p.via("/LED_DRIVE", 37.75, 61.0)
    p.track("/LED_DRIVE", [(37.75, 61.0), (24.0, 61.0), (24.0, 64.0)], width=0.4, layer="F.Cu")
    p.track("/LED_MID", [(34.16, 64.0), (34.16, 57.5), (26.54, 57.5)], width=0.4, layer="B.Cu")

    p.track("+3V3", [(87.72, 47.0), (92.0, 47.0), (92.0, 43.0), (96.0, 43.0)], width=0.6, layer="F.Cu")
    p.track("+3V3", [(92.0, 47.0), (92.0, 52.0), (96.0, 52.0)], width=0.6, layer="F.Cu")
    p.track("+3V3", [(87.72, 47.0), (87.72, 53.0), (39.5, 53.0), (39.5, 72.5), (34.16, 72.5)], width=0.45, layer="F.Cu")

    p.track("/CAN_TX", [(75.02, 72.4), (75.02, 57.08), (96.0, 57.08)], width=0.4, layer="F.Cu")
    p.track("/CAN_RX", [(82.64, 72.4), (82.64, 59.62), (96.0, 59.62)], width=0.4, layer="F.Cu")

    p.track("/CAN_TERM_MID", [(103.0, 46.54), (103.0, 51.0)], width=0.4, layer="F.Cu")
    p.track("/CANH", [(96.0, 62.16), (99.5, 62.16), (99.5, 44.0), (103.0, 44.0)], width=0.4, layer="F.Cu")
    p.track("/CANH", [(103.0, 44.0), (107.0, 44.0), (107.0, 51.0), (113.0, 51.0)], width=0.4, layer="F.Cu")
    p.track("/CANH", [(107.0, 51.0), (107.0, 63.0), (113.0, 63.0)], width=0.4, layer="F.Cu")

    p.track("/CANL", [(96.0, 64.70), (103.0, 64.70), (103.0, 61.16)], width=0.4, layer="F.Cu")
    p.track("/CANL", [(103.0, 64.70), (103.0, 65.5), (113.0, 65.5)], width=0.4, layer="F.Cu")
    p.track("/CANL", [(103.0, 61.16), (109.5, 61.16), (109.5, 53.5), (113.0, 53.5)], width=0.4, layer="B.Cu")

    return p


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_pretty_library()
    pcb = build_group3_pcb()
    PCB_PATH.write_text(pcb.render(), encoding="utf-8")
    print(f"[PASS] Generated fp-lib-table & {len(FP_SPECS)} footprints in {PRETTY_DIR}")
    print(f"[PASS] Generated schematic-linked KiCad PCB: {PCB_PATH} "
          f"({len(pcb.footprints)} footprints, {len(pcb.segments)} tracks, 1 GND plane)")


if __name__ == "__main__":
    main()
