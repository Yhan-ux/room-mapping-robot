#!/usr/bin/env python3
"""
Group 2 schematic: the lidar interface board and its wiring to the Nucleo-F446RE (spec Section 10.1).

Edit CONFIG when you build or measure something, then run:
    python make_schematic.py          writes lidar-schematic.svg, lidar-schematic.html, lidar-schematic-print.html
    python make_schematic.py --pdf    also writes lidar-schematic.pdf (A3 landscape), printed with Edge or Chrome

Everything is drawn from CONFIG, so the sheet stays in step with what you built.
"""
import argparse
import html
import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

CONFIG = {
    "rev": "C",
    "date": "2026-11-27",
    "status": "DRAFT, as designed",
    # Our LDS02RR's bottom board has five pads above its connector P1, labelled on the silkscreen + - V G T.
    # We solder one wire to each pad and bring the five wires to J2 on the interface board, in this order:
    # (J2 pin, silkscreen pad, signal). Signals: MOT+, MOT-, VCC, GND, TX.
    # Confirm the pads with a multimeter before power-up (LID-1), then set lidar_pins_verified to True.
    "lidar_pins": [(1, "+", "MOT+"), (2, "-", "MOT-"), (3, "V", "VCC"), (4, "G", "GND"), (5, "T", "TX")],
    "lidar_pins_verified": False,
    "tx_level": None,              # the measured lidar TX high level, e.g. "3.31 V"
    "q1": "SI2302 (2302)",         # N-MOSFET, logic level
    "d1": "1N5819",                # Schottky flyback diode
    "r1": "100 Ω",                 # gate resistor
    "r2": "2.2 kΩ",                # gate pull-down: beats PB4's 30-50 kohm JTAG pull-up in reset (gate < 0.25 V)
    "c1": "10 µF",                 # bulk capacitor on +5V
    "rt_fitted": True,             # the 120 ohm terminator on the SN65HVD230 module (U1)
    "rs_low": None,                # True once you have checked that U1's Rs pin (8) is tied low (high-speed mode)
    "nucleo_rev": "MB1136 C-02 or later",
}

C = {
    "paper": "#fffefa", "frame": "#5b6873", "zone": "#a3afb9", "wire": "#106b3f", "sym": "#8e1f1f",
    "ink": "#1b2731", "grey": "#5d6a75", "lab_fill": "#fff1c7", "lab_line": "#9b7400", "lab_ink": "#5a4300",
    "warn_fill": "#ffe2d3", "warn_line": "#c0420f", "warn_ink": "#922f08", "ok": "#157a3c",
}
MONO = "Consolas, 'IBM Plex Mono', Menlo, 'DejaVu Sans Mono', monospace"
SANS = "'Segoe UI', 'IBM Plex Sans', Arial, Helvetica, sans-serif"
W, H = 1400, 990


def esc(t):
    return html.escape(str(t), quote=False)


class Svg:
    def __init__(self):
        self.el = []

    def add(self, s):
        self.el.append(s)

    def poly(self, pts, color, w=2.0, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        p = " ".join(f"{x:g},{y:g}" for x, y in pts)
        self.add(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{w}" '
                 f'stroke-linecap="round" stroke-linejoin="round"{d}/>')

    def wire(self, *pts):
        self.poly(pts, C["wire"], 2)

    def stub(self, *pts):
        self.poly(pts, C["sym"], 2)

    def dot(self, x, y):
        self.add(f'<circle cx="{x}" cy="{y}" r="3.6" fill="{C["wire"]}"/>')

    def rect(self, x, y, w, h, stroke=None, fill="none", sw=2.0, dash=None, rx=0):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        s = stroke or C["sym"]
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}" '
                 f'stroke="{s}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, t, size=12, anchor="start", color=None, mono=True, weight=400, spacing=None):
        """t is a string, or a list of (string, colour) pieces."""
        fam = MONO if mono else SANS
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        if isinstance(t, str):
            body = esc(t)
        else:
            body = "".join(f'<tspan fill="{c or C["ink"]}">{esc(s)}</tspan>' for s, c in t)
        self.add(f'<text x="{x:g}" y="{y:g}" font-family="{fam}" font-size="{size}" font-weight="{weight}" '
                 f'text-anchor="{anchor}" fill="{color or C["ink"]}"{ls}>{body}</text>')

    def gnd(self, x, y):
        self.stub((x, y), (x, y + 10))
        for dy, half in ((10, 10), (15, 6), (20, 2)):
            self.stub((x - half, y + dy), (x + half, y + dy))

    def label(self, x, y, name, side="left", size=12):
        """Net label (flag). (x, y) is where the wire meets it; side is where its body sits."""
        w = len(name) * size * 0.62 + 18
        h = 18
        if side == "left":
            x0 = x - w
            pts = [(x, y - h / 2), (x0 + 9, y - h / 2), (x0, y), (x0 + 9, y + h / 2), (x, y + h / 2)]
            tx = x0 + 9 + (w - 9) / 2
        else:
            x1 = x + w
            pts = [(x, y - h / 2), (x1 - 9, y - h / 2), (x1, y), (x1 - 9, y + h / 2), (x, y + h / 2)]
            tx = x + (w - 9) / 2
        p = " ".join(f"{a:g},{b:g}" for a, b in pts)
        self.add(f'<polygon points="{p}" fill="{C["lab_fill"]}" stroke="{C["lab_line"]}" stroke-width="1.4"/>')
        self.text(tx, y + 4.2, name, size, "middle", C["lab_ink"], weight=600)

    def tag(self, x, y, t, size=10.5):
        w = len(t) * size * 0.62 + 14
        self.rect(x, y - 13, w, 19, stroke=C["warn_line"], fill=C["warn_fill"], sw=1.3, rx=3)
        self.text(x + w / 2, y + 0.5, t, size, "middle", C["warn_ink"], weight=700)
        return w

    def zone(self, x, y, w, h, title):
        self.rect(x, y, w, h, stroke=C["zone"], sw=1.2, dash="6 5", rx=6)
        self.text(x + 12, y + 20, title, 12, "start", C["grey"], mono=False, weight=700, spacing="0.06em")

    def lines(self, x, y, rows, size=11, color=None, mono=False, lh=None, weight=400):
        lh = lh or size * 1.36
        for i, r in enumerate(rows):
            self.text(x, y + i * lh, r, size, "start", color or C["grey"], mono=mono, weight=weight)


def build_svg(cfg):
    s = Svg()
    dash5 = "\u2212"

    def disp(sig):
        return sig.replace("-", dash5)

    # sheet
    s.add(f'<rect x="0" y="0" width="{W}" height="{H}" fill="{C["paper"]}"/>')
    s.rect(12, 12, W - 24, H - 24, stroke=C["frame"], sw=1.6)
    s.rect(20, 20, W - 40, H - 40, stroke=C["frame"], sw=0.8)

    # ---------------- 1 POWER IN ----------------
    s.zone(32, 32, 438, 222, "1 · POWER IN")
    s.text(70, 82, [("J1", C["ink"]), ("  power in", C["grey"])], 13, weight=700)
    s.rect(70, 90, 38, 80)
    s.text(89, 114, "1", 11, "middle", C["sym"])
    s.text(89, 154, "2", 11, "middle", C["sym"])
    s.stub((108, 110), (130, 110))
    s.stub((108, 150), (130, 150))
    s.text(134, 104, "+5V", 10, "start", C["grey"])
    s.text(134, 144, "GND", 10, "start", C["grey"])
    s.lines(48, 192, ["2-pin, labelled", "+5V and GND"], 10.5)
    s.wire((130, 110), (380, 110))
    s.dot(280, 110)
    s.label(380, 110, "+5V", "right")
    s.wire((280, 110), (280, 140))
    s.stub((264, 140), (296, 140))
    s.stub((264, 148), (296, 148))
    s.wire((280, 148), (280, 180))
    s.gnd(280, 180)
    s.text(304, 141, "C1", 12, weight=700)
    s.text(304, 155, cfg["c1"], 11, color=C["grey"])
    s.text(304, 169, "bulk, ≥10 V", 11, color=C["grey"])
    s.wire((130, 150), (170, 150), (170, 180))
    s.gnd(170, 180)
    s.lines(48, 232, ["Bench: 5 V bench supply.  Robot: the 5 V rail (group 3).",
                      "The lidar's motor and electronics draw up to about 1 A at 5 V."], 10.5)

    # ---------------- 2 LIDAR + J2 ----------------
    s.zone(32, 266, 438, 424, "2 · LIDAR AND ITS WIRES")
    pins = cfg["lidar_pins"]
    ys = [352 + 40 * i for i in range(len(pins))]
    row = {sig: y for (_, _, sig), y in zip(pins, ys)}
    box_r = 180                                                          # lidar box right edge = the pads
    s.rect(46, 296, box_r - 46, ys[-1] + 28 - 296, dash="7 4")
    s.text(56, 314, "LDS02RR lidar", 11.5, "start", C["ink"], weight=700)
    s.text(56, 328, "bottom board, P1 pads", 9.5, "start", C["grey"], mono=False)
    # inside the lidar (not ours, drawn for clarity): the motor between + and -, the electronics on V, G, T
    if "MOT+" in row and "MOT-" in row:
        y0, y1 = sorted((row["MOT+"], row["MOT-"]))
        cy = (y0 + y1) / 2
        s.add(f'<circle cx="80" cy="{cy}" r="12" fill="none" stroke="{C["sym"]}" stroke-width="2"/>')
        s.text(80, cy + 4.5, "M", 12, "middle", C["sym"], weight=700)
        s.text(98, cy + 4, "motor", 9.5, "start", C["grey"], mono=False)
        s.poly([(80, cy - 12), (80, row["MOT+"]), (box_r - 6, row["MOT+"])], C["sym"], 1.6)
        s.poly([(80, cy + 12), (80, row["MOT-"]), (box_r - 6, row["MOT-"])], C["sym"], 1.6)
    elec = [row[k] for k in ("VCC", "GND", "TX") if k in row]
    if elec:
        ey0, ey1 = min(elec) - 14, max(elec) + 10
        s.rect(56, ey0, 62, ey1 - ey0, sw=1.6)
        s.lines(62, (ey0 + ey1) / 2 - 2, ["lidar", "electronics"], 9.5, lh=12)
        for y in elec:
            s.poly([(118, y), (box_r - 6, y)], C["sym"], 1.6)
    for (_, pad, sig), y in zip(pins, ys):                                # solder pads with their silkscreen
        s.add(f'<circle cx="{box_r}" cy="{y}" r="5.5" fill="{C["paper"]}" stroke="{C["sym"]}" stroke-width="2"/>')
        s.text(box_r - 9, y - 6, disp(pad), 13, "end", C["ink"], weight=700)
    s.text(212, 296, "5 wires,", 9.5, "middle", C["grey"], mono=False)
    s.text(212, 308, "soldered", 9.5, "middle", C["grey"], mono=False)
    s.text(212, 320, "to the pads", 9.5, "middle", C["grey"], mono=False)
    s.text(240, 334, [("J2", C["ink"]), ("  lidar wires", C["grey"])], 13, weight=700)
    s.rect(240, 340, 33, ys[-1] - 340 + 22)
    for (num, pad, sig), y in zip(pins, ys):
        s.wire((box_r + 5.5, y), (240, y))
        s.text(212, y - 6, disp(sig), 9.5, "middle", C["grey"])
        s.text(256.5, y + 4, str(num), 11, "middle", C["sym"])
        s.stub((273, y), (291, y))
        if sig == "GND":
            s.wire((291, y), (318, y))
            s.gnd(318, y)
        else:
            net = {"MOT+": "+5V", "VCC": "+5V", "MOT-": "MOT" + dash5, "TX": "LIDAR_TX"}[sig]
            s.wire((291, y), (372, y))
            s.label(372, y, net, "right")
            if sig == "TX":
                if cfg["tx_level"]:
                    s.text(296, y - 7, f"{cfg['tx_level']} measured", 9.5, "start", C["ok"], mono=False)
                else:
                    s.text(296, y - 7, "3.3 V? measure", 9.5, "start", C["warn_ink"], mono=False, weight=700)
    s.text(56, ys[-1] + 44, "Keep the lidar closed: it holds a laser.", 9.5, "start", C["grey"], mono=False)
    if not cfg["lidar_pins_verified"]:
        s.tag(48, 590, "CONFIRM PADS WITH A METER")
        notes = ["Pad names are the lidar's silkscreen. Unpowered: + to − reads a few Ω",
                 "(motor); − to G reads open (else Q1 can't switch the motor); V to G",
                 "is no short. Then 5 V on V and G only: T idles high. Measure it."]
    else:
        notes = ["Pads checked with a multimeter on our lidar (LID-1): + to − is the",
                 "motor, − to G open, V to G no short, T idles high when powered.",
                 "T goes straight to PA10 (3.3 V level, no level shifter)."]
    s.lines(48, 618, notes, 10.5, lh=13.5)

    # ---------------- 3 MOTOR SWITCH ----------------
    s.zone(482, 32, 398, 410, "3 · LIDAR MOTOR SWITCH (LOW SIDE)")
    s.label(570, 110, "+5V", "left")
    s.wire((570, 110), (650, 110), (650, 140))
    s.stub((638, 140), (662, 140))                                       # D1 cathode bar
    s.add(f'<polygon points="650,141 638,164 662,164" fill="none" stroke="{C["sym"]}" stroke-width="2" '
          f'stroke-linejoin="round"/>')
    s.wire((650, 164), (650, 230))
    s.text(636, 150, "D1", 12, "end", weight=700)
    s.text(636, 164, cfg["d1"], 11, "end", C["grey"])
    s.text(636, 178, "Schottky", 11, "end", C["grey"])
    s.label(570, 230, "MOT" + dash5, "left")
    s.wire((570, 230), (720, 230), (720, 275), (710, 275))
    s.dot(650, 230)
    for y0, y1 in ((266, 284), (291, 309), (316, 334)):                  # Q1 channel
        s.poly([(710, y0), (710, y1)], C["sym"], 2.6)
    s.poly([(702, 266), (702, 334)], C["sym"], 2.6)                      # gate plate
    s.wire((710, 300), (720, 300), (720, 325))
    s.add(f'<polygon points="711,300 720,295 720,305" fill="{C["sym"]}"/>')  # N-channel arrow
    s.wire((710, 325), (720, 325), (720, 360))
    s.gnd(720, 360)
    s.text(736, 282, "Q1", 12, weight=700)
    s.lines(736, 297, [cfg["q1"], "N-MOSFET, SOT-23", "logic level"], 11, lh=15)
    s.text(728, 252, "D", 9.5, "start", C["grey"])
    s.text(728, 352, "S", 9.5, "start", C["grey"])
    s.text(694, 292, "G", 9.5, "end", C["grey"])
    s.label(570, 300, "MOT_PWM", "left")
    s.wire((570, 300), (595, 300))
    s.rect(595, 294, 40, 12)
    s.wire((635, 300), (702, 300))
    s.dot(670, 300)
    s.text(615, 287, "R1  " + cfg["r1"], 11, "middle", C["ink"])
    s.wire((670, 300), (670, 318))
    s.rect(664, 318, 12, 34)
    s.wire((670, 352), (670, 370))
    s.gnd(670, 370)
    s.text(658, 334, "R2", 12, "end", weight=700)
    s.text(658, 348, cfg["r2"], 11, "end", C["grey"])
    s.lines(496, 404, ["10 kHz PWM from PB4 (TIM3_CH1) via J3 pin 4. D1 clamps the",
                       "switch-off spike. In reset PB4 is NJTRST with a 30-50 kΩ pull-up:",
                       "R2 keeps the gate below 0.25 V, so the motor stays off."], 10.5, lh=13)

    # ---------------- 4 CAN TRANSCEIVER ----------------
    s.zone(482, 454, 398, 236, "4 · CAN TRANSCEIVER")
    s.text(600, 490, [("U1", C["ink"]), ("  SN65HVD230 module", C["grey"])], 12.5, weight=700)
    s.rect(600, 498, 120, 152)
    left = [("3V3", " VCC 3", 515), ("GND", " 2", 550), ("CTX", " D 1", 585), ("CRX", " R 4", 620)]
    for name, ic, y in left:
        s.stub((575, y), (600, y))
        s.text(606, y + 4, [(name, C["ink"]), (ic, C["grey"])], 11)
    for name, ic, y in (("CANH", " 7", 535), ("CANL", " 6", 575)):
        s.stub((720, y), (745, y))
        s.text(714, y + 4, [(name, C["ink"]), (ic, C["grey"])], 11, "end")
    if cfg["rs_low"]:
        s.text(606, 642, "Rs 8 tied low on module", 9.5, "start", C["grey"])
    else:
        s.text(606, 642, "Rs 8 low? check module", 9.5, "start", C["warn_ink"], weight=700)
    s.label(575, 515, "+3V3", "left")
    s.wire((575, 550), (560, 550))
    s.gnd(560, 550)
    s.label(575, 585, "CAN_TX", "left")
    s.label(575, 620, "CAN_RX", "left")
    s.wire((745, 535), (800, 535))
    s.wire((745, 575), (800, 575))
    if cfg["rt_fitted"]:
        s.dot(770, 535)
        s.dot(770, 575)
        s.wire((770, 535), (770, 543))
        s.rect(764, 543, 12, 24)
        s.wire((770, 567), (770, 575))
        s.text(758, 551, "R_T", 10.5, "end", C["ink"], weight=700)
        s.text(758, 565, "120 Ω", 10.5, "end", C["grey"])
    s.text(818, 508, [("J4", C["ink"]), ("  CAN", C["grey"])], 13, weight=700)
    s.rect(818, 515, 54, 120)
    for i, (n, name) in enumerate(((1, "CANH"), (2, "CANL"), (3, "GND"))):
        y = 535 + 40 * i
        s.stub((800, y), (818, y))
        s.text(824, y + 4, f"{n} {name}", 11, "start", C["sym"])
    s.wire((800, 615), (790, 615))
    s.gnd(790, 615)
    rt_note = ("R_T = the 120 Ω on U1, FITTED. Bench: keep it (2 nodes, both ends)." if cfg["rt_fitted"]
               else "R_T (120 Ω on U1) REMOVED: this node is mid-bus on the robot.")
    s.lines(496, 668, [rt_note, "Measure ~60 Ω CANH to CANL, power off. Robot: remove it if mid-bus (SYS-7)."],
            10, lh=13)

    # ---------------- 5 J3 + NUCLEO ----------------
    s.zone(892, 32, 476, 658, "5 · J3 AND THE NUCLEO-F446RE")
    s.text(1010, 102, [("J3", C["ink"]), ("  to Nucleo", C["grey"])], 13, weight=700)
    j3 = ["GND", "+3V3", "LIDAR_TX", "MOT_PWM", "CAN_TX", "CAN_RX", "NUCLEO_5V"]
    jy = [130 + 40 * i for i in range(7)]
    s.rect(1010, 110, 36, 280)
    for i, (net, y) in enumerate(zip(j3, jy)):
        s.text(1028, y + 4, str(i + 1), 11, "middle", C["sym"])
        s.stub((990, y), (1010, y))
        s.stub((1046, y), (1066, y))
        s.wire((1066, y), (1130, y))
        if net == "GND":
            s.wire((990, y), (972, y))
            s.gnd(972, y)
        elif net == "NUCLEO_5V":
            s.wire((990, y), (976, y))
            s.add(f'<circle cx="{971}" cy="{y}" r="4.5" fill="none" stroke="{C["sym"]}" stroke-width="2"/>')
            s.add(f'<circle cx="{953}" cy="{y}" r="4.5" fill="none" stroke="{C["sym"]}" stroke-width="2"/>')
            s.poly([(947, y - 11), (947, y - 15), (977, y - 15), (977, y - 11)], C["sym"], 1.6, dash="3 3")
            s.wire((948.5, y), (942, y))
            s.label(942, y, "+5V", "left")
            s.text(962, y + 24, "W1  E5V link", 10, "middle", C["ink"], weight=700)
        else:
            s.label(990, y, net, "left")
    s.text(1098, 118, "jumper cables", 9.5, "middle", C["grey"], mono=False)
    s.text(1150, 100, "NUCLEO-F446RE", 13, "start", C["ink"], weight=700)
    s.rect(1150, 108, 206, 512)
    nuc = [("GND", "CN6 pin 6"),
           ("+3V3", "CN6 pin 4 · 3.3 V out"),
           ("PA10 · USART1_RX", "CN9 pin 3 · Arduino D2"),
           ("PB4 · TIM3_CH1", "CN9 pin 6 · Arduino D5"),
           ("PB9 · CAN1_TX", "CN5 pin 9 · Arduino D14"),
           ("PB8 · CAN1_RX", "CN5 pin 10 · Arduino D15"),
           ("E5V", "CN7 pin 6 · robot only")]
    for (a, b), y in zip(nuc, jy):
        s.stub((1130, y), (1150, y))
        s.text(1158, y + 4, a, 12, "start", C["ink"], weight=600)
        s.text(1158, y + 17, b, 9.5, "start", C["grey"])
    s.add(f'<line x1="1150" y1="402" x2="1356" y2="402" stroke="{C["sym"]}" stroke-width="1"/>')
    s.lines(1160, 424, ["Jumpers and on-board parts"], 11, C["ink"], weight=700)
    s.lines(1160, 442, ["JP5 = U5V on the bench (USB)", "JP5 = E5V on the robot (no USB)",
                        "JP1 removed when on E5V", "",
                        "USB = ST-LINK: programming and", "the VCP, USART2 on PA2 / PA3", "",
                        "On board: LD2 = PA5, B1 = PC13", "",
                        "CN6 pin 5 (+5V) is an output:", "never feed the rail into it.", "",
                        f"Board: {cfg['nucleo_rev']}"], 10.5, lh=14)
    s.lines(904, 432, ["W1 links the 5 V rail to E5V:", "· bench: OPEN, Nucleo on USB",
                       "· robot: CLOSED, no USB", "Never the rail and USB together", "(spec Section 9).", "",
                       "J3 pin 1 joins the board ground", "to the Nucleo ground.", "",
                       "J3: 7-pin header, 2.54 mm pitch."], 10.5, lh=14)

    # ---------------- bottom: notes, parts, legend + title ----------------
    s.zone(32, 702, 488, 256, "NOTES")
    notes = [
        "A flag such as +5V or CAN_TX names a net. Flags with the same name are connected.",
        "Every ground symbol is the same GND. J3 pin 1 joins it to the Nucleo.",
        "Bench: Nucleo on USB (JP5 = U5V), W1 open, lidar 5 V into J1 from the bench supply, "
        "can_stub on J4. Both transceivers keep their 120 Ω.",
        "Robot: no USB, JP5 = E5V, JP1 removed (UM1724 7.5.2), W1 closed, the 5 V rail into J1.",
        "Before you submit, replace every VERIFY tag and '?' with what you built and measured, "
        "then regenerate (python make_schematic.py --pdf).",
    ]
    y = 744
    for i, n in enumerate(notes, 1):
        wrapped = textwrap.wrap(n, 74)
        for j, row in enumerate(wrapped):
            s.text(48 if j == 0 else 64, y, (f"{i}.  " if j == 0 else "") + row, 10.5, "start", C["ink"],
                   mono=False)
            y += 14
        y += 5

    s.zone(532, 702, 426, 256, "PARTS")
    parts = [
        ("J1", "2-pin connector", "power in, labelled +5V / GND"),
        ("J2", "5-pin header", "wires from the lidar pads + − V G T"),
        ("J3", "7-pin header", "jumper cables to the Nucleo"),
        ("J4", "3-pin connector", "CAN, labelled CANH / CANL / GND"),
        ("Q1", cfg["q1"], "N-MOSFET, logic level"),
        ("D1", cfg["d1"], "Schottky, flyback"),
        ("R1", cfg["r1"], "gate resistor"),
        ("R2", cfg["r2"], "gate pull-down"),
        ("C1", cfg["c1"], "bulk capacitor on +5V"),
        ("W1", "2-pin jumper", "E5V link, robot only"),
        ("U1", "SN65HVD230 module", "CAN transceiver, 3.3 V"),
        ("", "Nucleo-F446RE", "MB1136, rev C-02 or later"),
        ("", "LDS02RR lidar", "off-board, 5 wires to J2"),
    ]
    s.text(546, 742, "REF", 9.5, "start", C["grey"], mono=False, weight=700, spacing="0.06em")
    s.text(588, 742, "PART", 9.5, "start", C["grey"], mono=False, weight=700, spacing="0.06em")
    s.text(736, 742, "USE", 9.5, "start", C["grey"], mono=False, weight=700, spacing="0.06em")
    for i, (ref, part, use) in enumerate(parts):
        y = 760 + 15 * i
        s.text(546, y, ref, 11, "start", C["sym"], weight=700)
        s.text(588, y, part, 11, "start", C["ink"])
        s.text(736, y, use, 10.5, "start", C["grey"], mono=False)

    s.zone(970, 702, 398, 256, "LEGEND")
    s.label(1060, 742, "NET", "left")
    s.text(1072, 746, "net flag: same name = connected", 10.5, "start", C["grey"], mono=False)
    s.gnd(1030, 756)
    s.text(1072, 772, "ground (GND)", 10.5, "start", C["grey"], mono=False)
    s.wire((1010, 796), (1050, 796))
    s.dot(1030, 796)
    s.text(1072, 800, "junction: wires joined", 10.5, "start", C["grey"], mono=False)
    s.tag(990, 822, "VERIFY", 9.5)
    s.text(1072, 822, "to confirm on the real hardware", 10.5, "start", C["grey"], mono=False)
    # title block
    s.rect(970, 840, 398, 118, stroke=C["frame"], sw=1.4)
    s.add(f'<line x1="970" y1="878" x2="1368" y2="878" stroke="{C["frame"]}" stroke-width="1"/>')
    s.add(f'<line x1="970" y1="900" x2="1368" y2="900" stroke="{C["frame"]}" stroke-width="1"/>')
    s.add(f'<line x1="970" y1="924" x2="1368" y2="924" stroke="{C["frame"]}" stroke-width="1"/>')
    for x in (1070, 1220):
        s.add(f'<line x1="{x}" y1="900" x2="{x}" y2="924" stroke="{C["frame"]}" stroke-width="1"/>')
    s.text(982, 866, "Lidar interface board + Nucleo wiring", 17, "start", C["ink"], mono=False, weight=700)
    s.text(982, 893, "Room-mapping robot · Group 2 · Lidar and Measurement", 11, "start", C["grey"], mono=False)
    s.text(982, 917, f"Rev {cfg['rev']}", 11.5, "start", C["ink"], weight=700)
    s.text(1082, 917, cfg["date"], 11.5, "start", C["ink"])
    s.text(1232, 917, "Sheet 1 / 1", 11.5, "start", C["ink"])
    done = cfg["lidar_pins_verified"] and cfg["tx_level"]
    st = cfg["status"] + ("" if done else ": confirm the lidar pads, TX level and parts as built")
    for j, row in enumerate(textwrap.wrap("Status: " + st, 62)):
        s.text(982, 942 + 13 * j, row, 10.5, "start", C["ok"] if done else C["warn_ink"], mono=False, weight=600)

    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'role="img" aria-labelledby="sch-t sch-d">'
            f'<title id="sch-t">Lidar interface board and Nucleo-F446RE wiring, Rev {cfg["rev"]}</title>'
            f'<desc id="sch-d">Schematic: J1 power in with C1; the LDS02RR lidar pads + − V G T wired to J2; the low-side motor '
            f'switch Q1 with D1, R1, R2; the SN65HVD230 CAN module U1 and J4; and J3 wired to the '
            f'Nucleo-F446RE pins PA10, PB4, PB8, PB9, +3V3, GND and E5V.</desc>')
    return head + "".join(s.el) + "</svg>"


PAGE_CSS = """
:root {
  --bg: #f3f5f7; --surface: #ffffff; --sunk: #e9edf1; --ink: #142029; --muted: #566573; --line: #d5dde4;
  --accent: #8e1f1f; --ok: #157a3c; --warn: #b3410e;
  --font-display: "IBM Plex Sans Condensed", "Arial Narrow", system-ui, sans-serif;
  --font-body: "IBM Plex Sans", "Segoe UI", system-ui, -apple-system, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0d1217; --surface: #141b22; --sunk: #1b242d; --ink: #e2e9ef; --muted: #93a2b0; --line: #27323d;
    --accent: #ff8f84; --ok: #4ccb7f; --warn: #ff9a63; color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0d1217; --surface: #141b22; --sunk: #1b242d; --ink: #e2e9ef; --muted: #93a2b0; --line: #27323d;
  --accent: #ff8f84; --ok: #4ccb7f; --warn: #ff9a63; color-scheme: dark;
}
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--ink); font-family: var(--font-body); font-size: 15px; line-height: 1.6;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
code { font-family: var(--font-mono); font-size: 0.88em; }
.wrap { max-width: 1240px; margin: 0 auto; padding-block: 36px 72px; display: flex; flex-direction: column; gap: 40px; }
.eyebrow { font-family: var(--font-display); text-transform: uppercase; letter-spacing: 0.1em; font-size: 12.5px; font-weight: 600; color: var(--muted); }
h1 { font-family: var(--font-display); font-weight: 700; font-size: clamp(32px, 5vw, 46px); line-height: 1.05; margin: 6px 0 12px; text-wrap: balance; }
h2 { font-family: var(--font-display); font-weight: 700; font-size: 24px; margin: 0; text-wrap: balance; }
p { margin: 0; max-width: 70ch; }
.lede { color: var(--muted); font-size: 16px; }
.status { display: inline-flex; gap: 8px; align-items: center; margin-top: 14px; font-size: 13.5px; font-weight: 600;
  color: var(--warn); border: 1px solid currentColor; border-radius: 999px; padding: 2px 12px; }
.status.ok { color: var(--ok); }
.sheet { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 10px; overflow-x: auto; }
.sheet svg { display: block; width: 100%; min-width: 1000px; height: auto; border-radius: 4px; }
.hint { font-size: 13px; color: var(--muted); margin-top: 8px; }
section { display: flex; flex-direction: column; gap: 14px; }
.cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 28px 40px; }
@media (max-width: 820px) { .cols { grid-template-columns: minmax(0, 1fr); } }
ol.todo { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 10px; }
ol.todo li { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 10px 14px; display: grid;
  grid-template-columns: 22px minmax(0, 1fr); gap: 10px; align-items: start; }
ol.todo input { width: 17px; height: 17px; margin: 3px 0 0; accent-color: var(--ok); }
ol.todo label { cursor: pointer; }
dl.how { margin: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
dl.how dt { font-family: var(--font-display); font-weight: 600; font-size: 16.5px; }
dl.how dd { margin: 2px 0 0; color: var(--muted); max-width: 70ch; }
footer { border-top: 1px solid var(--line); padding-top: 16px; font-size: 13px; color: var(--muted); }
"""


def build_page(cfg, svg):
    done = cfg["lidar_pins_verified"] and cfg["tx_level"]
    status = ('<span class="status ok">As built, verified</span>' if done else
              '<span class="status">Draft: lidar pads and TX level still to confirm</span>')
    todo = [
        ("t-pins", "<strong>Confirm the lidar's pads with a multimeter</strong>, unpowered: + to − reads a few ohms "
                   "(the motor), − to G reads open (if it is joined to G inside the lidar, the low-side switch cannot work), "
                   "and V to G is not a short. Then put 5 V on V and G only: T is the pad that idles high. If anything "
                   "differs, fix <code>lidar_pins</code>; then set <code>lidar_pins_verified</code>."),
        ("t-tx", "<strong>Measure the TX high level</strong> (expect 3.3 V) before connecting it to PA10, and enter it as "
                 "<code>tx_level</code>."),
        ("t-parts", "<strong>Check every part on your board</strong> against the parts list (Q1, D1, R1, R2, C1) and "
                    "change any that differ."),
        ("t-rt", "<strong>Look at the CAN module.</strong> Its 120 Ω terminator: keep it for the bench; on the robot, ask "
                 "group 3 where the F446 sits on the bus and remove it if it is a middle node (<code>rt_fitted</code>). "
                 "Its Rs pin (8) must be tied low for full speed: check with a multimeter and set <code>rs_low</code>."),
        ("t-nucleo", "<strong>Read the Nucleo sticker</strong>: MB1136 C-02 or later, which the 8 MHz clock relies on. "
                     "For the robot (E5V), check that JP1 is removed."),
        ("t-r2", "<strong>Check the motor stays off in reset</strong>: lidar powered, hold the Nucleo's reset "
                 "button: the Q1 gate reads under 0.3 V and the motor does not move (R2 = 2.2 kΩ)."),
        ("t-pdf", "<strong>Regenerate and submit</strong>: <code>python make_schematic.py --pdf</code>, then hand in "
                  "<code>lidar-schematic.pdf</code>. The grader checks that it matches the hardware."),
    ]
    todo_html = "".join(f'<li><input type="checkbox" id="{i}"><label for="{i}">{t}</label></li>' for i, t in todo)
    how = [
        ("1 · Power in (J1, C1)", "5 V enters through a labelled connector. C1 is a reservoir next to the lidar, "
                                  "so the motor's current pulses don't pull the 5 V line down."),
        ("2 · Lidar (J2)", "Five wires soldered to the pads on the lidar's bottom board, named on its silkscreen: "
                           "+ and − are the motor (+ to 5 V, − to Q1), V and G are 5 V and ground for the electronics, and "
                           "T is the 3.3 V serial output at 115200 baud that goes to PA10 (USART1_RX)."),
        ("3 · Motor switch (Q1, D1, R1, R2)", "Q1 connects MOT− to ground when PB4 is high, so the PWM duty sets the "
                                              "motor speed. D1 gives the motor's current a path when Q1 switches off, "
                                              "which stops the voltage spike that would damage Q1. R1 limits the "
                                              "current into the gate. In reset PB4 is still the JTAG reset pin "
                                              "(NJTRST) with an internal 30-50 kΩ pull-up; R2 = 2.2 kΩ holds the "
                                              "gate below 0.25 V against it, under Q1's 0.4 V minimum threshold."),
        ("4 · CAN (U1, J4)", "The SN65HVD230 module turns the F446's CAN1 TX/RX logic signals into the CANH/CANL "
                             "pair of the shared bus. It runs on the Nucleo's 3.3 V."),
        ("5 · Nucleo (J3, W1)", "Seven jumper cables carry the signals and ground to the Nucleo's Arduino and morpho "
                                "headers. W1 feeds the 5 V rail into E5V on the robot only (JP5 on E5V, JP1 "
                                "removed), so the board is never powered by the rail and USB at the same time."),
    ]
    how_html = "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in how)
    return f"""<title>Lidar Interface Schematic</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans+Condensed:wght@600;700&family=IBM+Plex+Sans:wght@400;600&display=swap">
<style>{PAGE_CSS}</style>
<div class="wrap">
  <header>
    <div class="eyebrow">Room-mapping robot · Group 2 · Spec Section 10.1</div>
    <h1>Lidar interface schematic</h1>
    <p class="lede">Every board, part and connector of the lidar node, with pin names and numbers: the LDS02RR, the
      interface board (power, motor switch, CAN transceiver) and the jumper wiring to the Nucleo-F446RE.
      Rev {esc(cfg["rev"])}, {esc(cfg["date"])}.</p>
    {status}
  </header>

  <section aria-label="Schematic sheet">
    <div class="sheet">{svg}</div>
    <p class="hint">On a phone, scroll the sheet sideways. The PDF for submission is printed from the same drawing.</p>
  </section>

  <div class="cols">
    <section>
      <h2>Before you submit</h2>
      <ol class="todo">{todo_html}</ol>
    </section>
    <section>
      <h2>What each block does</h2>
      <dl class="how">{how_html}</dl>
    </section>
  </div>

  <footer>Drawn from <code>group2-lidar\\schematic\\make_schematic.py</code>; edit its CONFIG block and run it again
    to update the sheet, this page and the PDF. Pin positions follow the Nucleo manual UM1724; the SN65HVD230 pin
    numbers are the chip's own (D 1, GND 2, VCC 3, R 4, CANL 6, CANH 7, Rs 8).</footer>
</div>
<script>
(function () {{
  var KEY = "lidar-schematic-todo-v1", st = {{}};
  try {{ st = JSON.parse(localStorage.getItem(KEY) || "{{}}") || {{}}; }} catch (e) {{ st = {{}}; }}
  document.querySelectorAll("ol.todo input").forEach(function (b) {{
    b.checked = !!st[b.id];
    b.addEventListener("change", function () {{
      st[b.id] = b.checked;
      try {{ localStorage.setItem(KEY, JSON.stringify(st)); }} catch (e) {{}}
    }});
  }});
}})();
</script>
"""


def build_print(svg):
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>Lidar interface schematic</title>"
            "<style>@page { size: 420mm 297mm; margin: 0 } html, body { margin: 0 } "
            "svg { display: block; width: 420mm; height: 297mm }</style></head><body>" + svg + "</body></html>")


def find_browser():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("msedge") or shutil.which("chrome") or shutil.which("google-chrome")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", action="store_true", help="also print lidar-schematic.pdf with Edge or Chrome")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent), help="output folder")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    svg = build_svg(CONFIG)
    (out / "lidar-schematic.svg").write_text(svg, encoding="utf-8")
    (out / "lidar-schematic.html").write_text(build_page(CONFIG, svg), encoding="utf-8")
    pr = out / "lidar-schematic-print.html"
    pr.write_text(build_print(svg), encoding="utf-8")
    print("wrote", out / "lidar-schematic.svg")
    print("wrote", out / "lidar-schematic.html")
    print("wrote", pr)
    if a.pdf:
        b = find_browser()
        if not b:
            print("No Edge or Chrome found: open lidar-schematic-print.html and print it to PDF (A3 landscape).")
            return
        pdf = out / "lidar-schematic.pdf"
        with tempfile.TemporaryDirectory() as prof:
            subprocess.run([b, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={prof}", f"--print-to-pdf={pdf}", pr.resolve().as_uri()],
                           check=False, timeout=120, capture_output=True)
        print("wrote", pdf) if pdf.exists() else print("PDF printing failed: print lidar-schematic-print.html by hand.")


if __name__ == "__main__":
    main()
