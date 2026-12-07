"""Generate a crystal-clear TOP-VIEW Multimeter Probe Placement Guide for Step #6 (Unpowered) & Step #8 (Powered)."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-step6-multimeter-test-guide.png"

COLS, ROWS = 27, 22

fig, (ax_unp, ax_pwr) = plt.subplots(1, 2, figsize=(22.0, 13.4), dpi=180)
fig.patch.set_facecolor("#0f172a")


def xy(col, row):
    return col, (ROWS + 1) - row


def draw_base_board(ax, title: str, subtitle: str, border_clr: str):
    ax.set_facecolor("#0f172a")

    # Board outline
    ax.add_patch(patches.FancyBboxPatch(
        (0.0, 0.0), COLS + 1.0, ROWS + 1.0,
        boxstyle="round,pad=0.3,rounding_size=0.4",
        facecolor="#14532d", edgecolor=border_clr, linewidth=2.6, zorder=1
    ))

    # 4 corner mounting holes
    for mx, my in [(0.4, 0.4), (COLS + 0.6, 0.4), (0.4, ROWS + 0.6), (COLS + 0.6, ROWS + 0.6)]:
        ax.add_patch(patches.Circle((mx, my), 0.45, facecolor="#0f172a", edgecolor="#d4af37", linewidth=1.3, zorder=2))

    # 27x22 perfboard holes (subtle)
    for c in range(1, COLS + 1):
        for r in range(1, ROWS + 1):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.20, facecolor="#a16207", edgecolor="#713f12", linewidth=0.3, alpha=0.55, zorder=2))
            ax.add_patch(patches.Circle((px, py), 0.09, facecolor="#0f172a", edgecolor="none", zorder=3))

    # Col / Row labels
    for c in range(1, COLS + 1):
        px, _ = xy(c, 1)
        ax.text(px, ROWS + 1.55, str(c), color="#cbd5e1", fontsize=7.4, ha="center", va="center", fontweight="bold")
        ax.text(px, -0.55, str(c), color="#64748b", fontsize=6.8, ha="center", va="center")
    for r in range(1, ROWS + 1):
        _, py = xy(1, r)
        ax.text(-0.55, py, f"R{r}", color="#cbd5e1", fontsize=7.4, ha="right", va="center", fontweight="bold")
        ax.text(COLS + 1.55, py, f"R{r}", color="#64748b", fontsize=6.8, ha="left", va="center")

    # ESP32 female sockets (empty! DO NOT PLUG IN)
    xa, yt = xy(2, 11)
    xb, yb = xy(16, 21)
    ax.add_patch(patches.FancyBboxPatch(
        (xa - 0.55, yb - 0.55), (xb - xa) + 1.1, (yt - yb) + 1.1,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        facecolor="#0f172a", edgecolor="#64748b", linewidth=1.6, linestyle="--", alpha=0.82, zorder=4
    ))
    for r in (11, 21):
        for c in range(2, 17):
            px, py = xy(c, r)
            ax.add_patch(patches.Rectangle((px - 0.24, py - 0.24), 0.48, 0.48,
                                           facecolor="#1e293b", edgecolor="#64748b", lw=0.7, zorder=5))
    ax.text((xa + xb) / 2.0 + 0.5, (yt + yb) / 2.0 - 0.15,
            "EMPTY ESP32 SOCKETS\n(Keep ESP32 UNPLUGGED!\nPoke probe into holes)",
            color="#94a3b8", fontsize=7.6, ha="center", va="center", fontweight="bold", zorder=6)

    # Row R10 Star GND Bus
    gx1, gy = xy(2, 10)
    gx2, _ = xy(27, 10)
    ax.plot([gx1, gx2], [gy, gy], color="#38bdf8", linewidth=3.4, alpha=0.75, zorder=5)
    ax.text(xy(10.5, 10)[0], gy + 0.55, "ROW R10: STAR GND BUS", color="#7dd3fc",
            fontsize=6.5, ha="center", va="bottom", fontweight="bold", zorder=6)

    # Subtle installed component outlines (as-built: C6=470uF 16V, C4=470uF 25V, C5/C7=104)
    # Power headers / caps on top rows
    def mini_box(c1, r1, c2, r2, face, edge, lbl, lbl_dy=1.15):
        x1, y1 = xy(c1, r1)
        x2, y2 = xy(c2, r2)
        xl, xr = min(x1, x2), max(x1, x2)
        yb_, yt_ = min(y1, y2), max(y1, y2)
        ax.add_patch(patches.FancyBboxPatch(
            (xl - 0.42, yb_ - 0.42), (xr - xl) + 0.84, (yt_ - yb_) + 0.84,
            boxstyle="round,pad=0.04,rounding_size=0.16",
            facecolor=face, edgecolor=edge, lw=1.2, alpha=0.85, zorder=6
        ))
        if lbl:
            ax.text((xl + xr) / 2.0, yt_ + lbl_dy, lbl, color="#e2e8f0", fontsize=5.8,
                    ha="center", va="bottom", fontweight="bold", zorder=7)

    mini_box(6, 4, 6, 6, "#1e293b", "#f87171", "5V IN", lbl_dy=0.68)
    mini_box(9, 4, 9, 6, "#1e3a8a", "#93c5fd", "C6\n470uF", lbl_dy=0.68)
    mini_box(11, 4, 11, 6, "#78350f", "#f59e0b", "C7\n104", lbl_dy=0.68)
    mini_box(14, 4, 14, 5, "#1f2937", "#f87171", "J4\nG1 5V", lbl_dy=0.68)
    mini_box(17, 4, 17, 5, "#1f2937", "#f87171", "J5\nG2 5V", lbl_dy=0.68)
    mini_box(22, 4, 22, 6, "#1e293b", "#facc15", "3S TAP", lbl_dy=0.68)
    mini_box(24, 4, 24, 6, "#1e3a8a", "#93c5fd", "C4\n470uF", lbl_dy=0.68)
    mini_box(26, 4, 26, 6, "#78350f", "#f59e0b", "C5\n104", lbl_dy=0.68)

    # JP1 (Col 1, R8-R9)
    mini_box(1, 8, 1, 9, "#450a0a", "#ef4444", "", lbl_dy=0)
    ax.text(xy(1, 7.2)[0], xy(1, 7.2)[1], "JP1\nOFF!", color="#fca5a5", fontsize=6.2,
            ha="center", va="bottom", fontweight="bold", zorder=8)

    # ADC Resistors boxes (dimmed)
    for c1, r1, c2, r2, lbl in [
        (18, 11, 26, 12, "Pack ADC (100k / 20k)"),
        (18, 14, 26, 15, "5V ADC (12k / 10k)"),
    ]:
        x1, y1 = xy(c1, r1)
        x2, y2 = xy(c2, r2)
        ax.add_patch(patches.FancyBboxPatch(
            (min(x1, x2) - 0.35, min(y1, y2) - 0.35), abs(x2 - x1) + 0.7, abs(y2 - y1) + 0.7,
            boxstyle="round,pad=0.04,rounding_size=0.16",
            facecolor="#1e293b", edgecolor="#64748b", lw=1.0, linestyle=":", alpha=0.6, zorder=5
        ))
        ax.text((x1 + x2) / 2.0, (y1 + y2) / 2.0, lbl, color="#94a3b8", fontsize=5.8,
                ha="center", va="center", fontweight="bold", zorder=6)

    # R7 + J_SW2 + J11 CAN
    mini_box(23, 17, 26, 17, "#3b0764", "#f472b6", "", lbl_dy=0)
    ax.text(xy(24.5, 17)[0], xy(24.5, 17)[1], "R7 10k", color="#fbcfe8", fontsize=5.6, ha="center", va="center", fontweight="bold", zorder=7)
    mini_box(23, 18, 24, 18, "#500724", "#f472b6", "", lbl_dy=0)
    ax.text(xy(25.3, 18.0)[0], xy(25.3, 18.0)[1], "J_SW2", color="#fbcfe8", fontsize=6.0, ha="left", va="center", fontweight="bold", zorder=7)
    mini_box(20, 21, 23, 21, "#0f172a", "#2dd4bf", "", lbl_dy=0)
    ax.text(xy(21.5, 22.1)[0], xy(21.5, 22.1)[1], "J11 CAN (Unplugged)", color="#5eead4", fontsize=6.0, ha="center", va="top", fontweight="bold", zorder=7)

    ax.set_title(title, color="#f8fafc", fontsize=12.4, fontweight="bold", pad=16)
    ax.text((COLS + 1) / 2.0, -1.75, subtitle, color=border_clr, fontsize=8.3, ha="center", va="center", fontweight="bold")
    ax.set_xlim(-1.8, COLS + 2.8)
    ax.set_ylim(-2.5, ROWS + 2.5)
    ax.set_aspect("equal")
    ax.axis("off")


def draw_probe_badge(ax, col, row, tag, text_xy, note, badge_bg="#ef4444", badge_fg="#ffffff",
                     box_bg="#1e293b", box_edge="#ef4444", note_clr="#fecaca", rad=0.42):
    px, py = xy(col, row)
    tx, ty = xy(text_xy[0], text_xy[1])
    # Highlight pad
    ax.add_patch(patches.Circle((px, py), rad, facecolor=badge_bg, edgecolor="#ffffff", linewidth=1.6, zorder=15))
    ax.text(px, py, tag, color=badge_fg, fontsize=6.3, ha="center", va="center", fontweight="bold", zorder=16)
    if note:
        ax.annotate(
            note,
            xy=(px, py), xytext=(tx, ty),
            color=note_clr, fontsize=6.8, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color=box_edge, lw=1.6, shrinkA=4, shrinkB=6),
            bbox=dict(boxstyle="round,pad=0.22", facecolor=box_bg, edgecolor=box_edge, lw=1.3),
            zorder=17
        )


def draw_black_probe(ax, col, row, text_xy, label):
    px, py = xy(col, row)
    tx, ty = xy(text_xy[0], text_xy[1])
    ax.add_patch(patches.Circle((px, py), 0.50, facecolor="#020617", edgecolor="#38bdf8", linewidth=2.2, zorder=16))
    ax.text(px, py, "−", color="#38bdf8", fontsize=10.0, ha="center", va="center", fontweight="bold", zorder=17)
    ax.annotate(
        label,
        xy=(px, py), xytext=(tx, ty),
        color="#e0f2fe", fontsize=7.0, fontweight="bold", ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#38bdf8", lw=2.0, shrinkA=4, shrinkB=7),
        bbox=dict(boxstyle="round,pad=0.26", facecolor="#082f49", edgecolor="#38bdf8", lw=1.6),
        zorder=18
    )


# ==============================================================================
# PANEL 1: STEP 6 — UNPOWERED MULTIMETER TEST (CONTINUITY + OHMS)
# ==============================================================================
draw_base_board(
    ax_unp,
    title="STEP 6: UNPOWERED TEST (NO BATTERY! ESP32, CAN & JP1 OFF)",
    subtitle="TOP VIEW (Cols 1 -> 27)  |  Start in CONTINUITY (Beep) mode, then OHMS (200kΩ) mode",
    border_clr="#38bdf8"
)

# Highlight ALL cyan GND pads (Check 2: ALL must beep!)
gnd_pads = [
    (6, 6), (9, 6), (11, 6), (14, 5), (17, 5),
    (22, 6), (24, 6), (26, 6),
    (3, 11), (3, 21), (21, 21), (24, 18)
]
for gc, gr in gnd_pads:
    px, py = xy(gc, gr)
    ax_unp.add_patch(patches.Circle((px, py), 0.34, facecolor="#0ea5e9", edgecolor="#e0f2fe", lw=1.3, zorder=12))

# Black probe anchor at (6, R6)
draw_black_probe(
    ax_unp, 6, 6, (6.0, 8.6),
    "BLACK PROBE (COM)\nHold on ANY blue GND dot\n(e.g. 5V IN- or Row R10)"
)

# Short checks (S1, S2, S3) — MUST NOT BEEP!
draw_probe_badge(
    ax_unp, 6, 4, "S1", (9.2, 1.3),
    "S1: RED on (6,R4) [+5V]\nNO BEEP! (R climbs in kΩ)",
    badge_bg="#ef4444", box_bg="#450a0a", box_edge="#ef4444", note_clr="#fecaca"
)
draw_probe_badge(
    ax_unp, 22, 4, "S2", (21.5, 1.3),
    "S2: RED on (22,R4) [+12V]\nNO BEEP! Also S1↔S2: NO BEEP!",
    badge_bg="#f59e0b", badge_fg="#0f172a", box_bg="#451a03", box_edge="#f59e0b", note_clr="#fef08a"
)
draw_probe_badge(
    ax_unp, 2, 11, "S3", (2.8, 13.7),
    "S3: VIN (2,R11)\n& 3V3 (2,R21)\nNO BEEP to GND!",
    badge_bg="#ef4444", box_bg="#450a0a", box_edge="#ef4444", note_clr="#fecaca"
)
# Also mark 3V3 pad for S3 + subtle arrow from S3 box down to (2,R21)
px33, py33 = xy(2, 21)
ax_unp.add_patch(patches.Circle((px33, py33), 0.38, facecolor="#ef4444", edgecolor="#ffffff", lw=1.4, zorder=15))
ax_unp.text(px33, py33, "S3", color="#ffffff", fontsize=5.8, ha="center", va="center", fontweight="bold", zorder=16)
ax_unp.annotate(
    "", xy=(px33, py33), xytext=xy(2.8, 14.5),
    arrowprops=dict(arrowstyle="->", color="#ef4444", lw=1.4, shrinkA=4, shrinkB=6),
    zorder=16
)

# All cyan GND beep callout
ax_unp.annotate(
    "GND BEEP CHECK:\nTouch RED probe to EVERY\nblue dot (12 dots total)\n-> ALL MUST BEEP!",
    xy=xy(17, 5), xytext=xy(16.8, 8.3),
    color="#cffafe", fontsize=6.7, fontweight="bold", ha="center", va="center",
    arrowprops=dict(arrowstyle="->", color="#38bdf8", lw=1.6),
    bbox=dict(boxstyle="round,pad=0.22", facecolor="#082f49", edgecolor="#38bdf8", lw=1.3),
    zorder=17
)

# Resistance checks (R1, R2, R3, R4, R5) — OHMS MODE
draw_probe_badge(
    ax_unp, 13, 11, "R1", (16.5, 13.1),
    "R1: D34 (13,R11) [Ω mode]\nto GND ≈ 20 kΩ\nto 3S+ (22,R4) ≈ 100 kΩ",
    badge_bg="#eab308", badge_fg="#0f172a", box_bg="#422006", box_edge="#facc15", note_clr="#fef08a"
)
draw_probe_badge(
    ax_unp, 12, 11, "R2", (9.2, 13.1),
    "R2: D35 (12,R11) [Ω mode]\nto GND ≈ 10 kΩ\nto +5V (6,R4) ≈ 12 kΩ",
    badge_bg="#a855f7", badge_fg="#ffffff", box_bg="#2e1065", box_edge="#c084fc", note_clr="#ede9fe"
)
draw_probe_badge(
    ax_unp, 7, 11, "R3", (6.2, 18.8),
    "R3: D27 (7,R11) [Stop]\nto J_SW2+ (23,R18) = 0 Ω\nto 3V3 (2,R21) ≈ 10 kΩ",
    badge_bg="#ec4899", badge_fg="#ffffff", box_bg="#500724", box_edge="#f472b6", note_clr="#fbcfe8"
)
# Also mark J_SW2+ pad
pxsw, pysw = xy(23, 18)
ax_unp.add_patch(patches.Circle((pxsw, pysw), 0.34, facecolor="#ec4899", edgecolor="#ffffff", lw=1.3, zorder=15))
ax_unp.text(pxsw, pysw, "R3", color="#ffffff", fontsize=5.6, ha="center", va="center", fontweight="bold", zorder=16)

draw_probe_badge(
    ax_unp, 1, 8, "R4", (2.8, 5.2),
    "R4: JP1 Pins\n(1,R8)↔+5V = 0 Ω\n(1,R9)↔VIN = 0 Ω",
    badge_bg="#22c55e", badge_fg="#052e16", box_bg="#052e16", box_edge="#4ade80", note_clr="#bbf7d0"
)
pxjp2, pyjp2 = xy(1, 9)
ax_unp.add_patch(patches.Circle((pxjp2, pyjp2), 0.32, facecolor="#22c55e", edgecolor="#ffffff", lw=1.2, zorder=15))

draw_probe_badge(
    ax_unp, 22, 21, "R5", (15.5, 19.2),
    "R5: J11 CAN Header (0 Ω each)\n(20,R21)↔3V3 | (22,R21)↔D21\n(23,R21)↔D22 | (21,R21)↔GND",
    badge_bg="#14b8a6", badge_fg="#042f2e", box_bg="#042f2e", box_edge="#2dd4bf", note_clr="#99f6e4"
)
for cc in (20, 23):
    pxc, pyc = xy(cc, 21)
    ax_unp.add_patch(patches.Circle((pxc, pyc), 0.30, facecolor="#14b8a6", edgecolor="#ffffff", lw=1.1, zorder=14))


# ==============================================================================
# PANEL 2: STEP 8 — POWERED DC VOLTS TEST (ESP32, CAN & JP1 STILL OFF!)
# ==============================================================================
draw_base_board(
    ax_pwr,
    title="STEP 8: POWERED DC VOLTS TEST (ESP32, CAN & JP1 STILL REMOVED!)",
    subtitle="TOP VIEW (Cols 1 -> 27)  |  Meter on DC VOLTS (20 VDC)  |  NEVER plug ESP32 in until V1–V6 PASS!",
    border_clr="#4ade80"
)

# Subtle cyan GND dots
for gc, gr in gnd_pads:
    px, py = xy(gc, gr)
    ax_pwr.add_patch(patches.Circle((px, py), 0.28, facecolor="#0284c7", edgecolor="#bae6fd", lw=1.0, alpha=0.8, zorder=12))

# Black probe anchor at (6, R6)
draw_black_probe(
    ax_pwr, 6, 6, (6.5, 8.6),
    "BLACK PROBE (COM)\nClip / hold on GND\n(e.g. 5V IN- or L14)"
)

# V1: +5V rail (Pack 2 + pre-set LM2596 ON)
draw_probe_badge(
    ax_pwr, 14, 4, "V1", (11.5, 1.3),
    "V1: J4+ (14,R4), J5+ (17,R4), JP1-1 (1,R8)\nPASS: 5.00 – 5.08 V  (Pack 2 / LM2596 ON)",
    badge_bg="#22c55e", badge_fg="#052e16", box_bg="#052e16", box_edge="#4ade80", note_clr="#bbf7d0"
)
for cc, rr in [(17, 4), (1, 8)]:
    pxv, pyv = xy(cc, rr)
    ax_pwr.add_patch(patches.Circle((pxv, pyv), 0.36, facecolor="#22c55e", edgecolor="#ffffff", lw=1.3, zorder=15))
    ax_pwr.text(pxv, pyv, "V1", color="#052e16", fontsize=5.8, ha="center", va="center", fontweight="bold", zorder=16)

# V3: +12V 3S tap (Pack 1 ON)
draw_probe_badge(
    ax_pwr, 22, 4, "V3", (22.8, 1.3),
    "V3: 3S TAP+ (22,R4) [Pack 1 ON]\nPASS: 10.5 – 12.6 V  (< 13.5 V!)",
    badge_bg="#eab308", badge_fg="#0f172a", box_bg="#422006", box_edge="#facc15", note_clr="#fef08a"
)

# V2: CRITICAL D35 socket check!
draw_probe_badge(
    ax_pwr, 12, 11, "V2", (9.2, 13.6),
    "V2: CRITICAL! ESP32 D35 (12,R11)\nPASS: 2.25 – 2.32 V\nSTOP IF > 3.3 V! (Will fry ESP32)",
    badge_bg="#a855f7", badge_fg="#ffffff", box_bg="#3b0764", box_edge="#e879f9", note_clr="#f5d0fe"
)

# V4: CRITICAL D34 socket check!
draw_probe_badge(
    ax_pwr, 13, 11, "V4", (18.2, 13.6),
    "V4: CRITICAL! ESP32 D34 (13,R11)\nPASS: 1.75 – 2.12 V\nSTOP IF > 3.3 V! (Will fry ESP32)",
    badge_bg="#f97316", badge_fg="#ffffff", box_bg="#431407", box_edge="#fb923c", note_clr="#ffedd5"
)

# V5: Safety check on VIN (must be 0.00 V with JP1 removed!)
draw_probe_badge(
    ax_pwr, 2, 11, "V5", (2.8, 17.8),
    "V5: ESP32 VIN (2,R11)\nPASS: 0.00 V\n(Confirms JP1 OFF\nisolates USB!)",
    badge_bg="#38bdf8", badge_fg="#082f49", box_bg="#082f49", box_edge="#38bdf8", note_clr="#e0f2fe"
)

# V6: Safety check on 3V3 (must be 0.00 V while ESP32 is unplugged!)
draw_probe_badge(
    ax_pwr, 2, 21, "V6", (12.8, 19.3),
    "V6: ESP32 3V3 (2,R21) & J11-1 (20,R21)\nPASS: 0.00 V  (Confirms NO 5V/12V leak into 3.3V!)",
    badge_bg="#38bdf8", badge_fg="#082f49", box_bg="#082f49", box_edge="#38bdf8", note_clr="#e0f2fe"
)
px20, py20 = xy(20, 21)
ax_pwr.add_patch(patches.Circle((px20, py20), 0.34, facecolor="#38bdf8", edgecolor="#ffffff", lw=1.2, zorder=15))
ax_pwr.text(px20, py20, "V6", color="#082f49", fontsize=5.6, ha="center", va="center", fontweight="bold", zorder=16)

# Big green GO banner in open bottom-right space on Panel 2
ax_pwr.text(
    xy(21.5, 8.6)[0], xy(21.5, 8.6)[1],
    "ALL V1–V6 PASS?\n1. Turn BOTH packs OFF\n2. Plug in ESP32 (USB LEFT)\n   & WCMCU-230 on J11\n3. Keep JP1 OFF for USB!",
    color="#bbf7d0", fontsize=7.0, ha="center", va="center", fontweight="bold",
    bbox=dict(boxstyle="round,pad=0.30", facecolor="#052e16", edgecolor="#4ade80", lw=1.5),
    zorder=16
)

# ==============================================================================
# SUPTITLE & BOTTOM QUICK-REFERENCE STRIP
# ==============================================================================
fig.suptitle(
    "Group 3 — Multimeter Probe Placement Guide: Step 6 (Unpowered) & Step 8 (First Power-Up)",
    color="#f8fafc", fontsize=14.6, fontweight="bold", y=0.985
)

fig.text(
    0.5, 0.048,
    "MULTIMETER QUICK ORDER (Keep ESP32, WCMCU-230 & JP1 REMOVED until Step 8 passes!)\n"
    "1) DIAL -> CONTINUITY (Beep):  Hold BLACK on GND (6,R6). Touch S1 (+5V), S2 (+12V), S3 (VIN/3V3), and S1↔S2 -> MUST NOT BEEP.  Touch all 12 blue GND dots -> ALL MUST BEEP.\n"
    "2) DIAL -> OHMS (200kΩ):       Check R1 D34 (20kΩ to GND / 100kΩ to 3S+),  R2 D35 (10kΩ to GND / 12kΩ to +5V),  R3 D27 (0Ω to J_SW2+ / 10kΩ to 3V3),  R4 JP1 & R5 J11 (0Ω).\n"
    "3) DIAL -> DC VOLTS (20 VDC):  Pre-set LM2596 to 5.05V ALONE first! Power Pack 2 & Pack 1 -> Check V1 (5.00–5.08V), V2 D35 (~2.27V <3.3V!), V3 (10.5–12.6V), V4 D34 (~2.1V <3.3V!), V5/V6 (0.00V).",
    color="#f8fafc", fontsize=8.0, ha="center", va="center", family="monospace",
    bbox=dict(boxstyle="round,pad=0.45", facecolor="#1e293b", edgecolor="#fbbf24", lw=1.4)
)

plt.tight_layout(rect=[0, 0.095, 1, 0.955])
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
