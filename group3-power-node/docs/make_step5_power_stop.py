"""Generate a crystal-clear side-by-side TOP VIEW & FLIPPED BOTTOM (SOLDER) VIEW guide for Step #5
with realistic component shapes (electrolytic cans, ceramic caps, 2-pin headers/wire pads) so every part is obvious at a glance."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-step5-offboard-buck-stop.png"

COLS, ROWS = 27, 22

fig, (ax_top, ax_bot) = plt.subplots(1, 2, figsize=(21.0, 12.6), dpi=180)
fig.patch.set_facecolor("#0f172a")


def draw_electrolytic(ax, xy, col, r_pos, r_neg, name, val, pos_color="#ef4444", label_dx=0.0):
    """Draw a top-down cylindrical electrolytic capacitor with clear + sign and white - stripe."""
    px_p, py_p = xy(col, r_pos)
    px_n, py_n = xy(col, r_neg)
    cx, cy = (px_p + px_n) / 2.0, (py_p + py_n) / 2.0
    rad = 0.98

    # Lead holes peeking out
    ax.add_patch(patches.Circle((px_p, py_p), 0.28, facecolor=pos_color, edgecolor="#ffffff", lw=1.1, zorder=9))
    ax.add_patch(patches.Circle((px_n, py_n), 0.28, facecolor="#38bdf8", edgecolor="#ffffff", lw=1.1, zorder=9))

    # Main cylindrical barrel body (dark blue/slate electrolytic sleeve)
    ax.add_patch(patches.Circle((cx, cy), rad, facecolor="#1e3a8a", edgecolor="#93c5fd", lw=1.8, zorder=10))
    # Metallic aluminum top disc
    ax.add_patch(patches.Circle((cx, cy), rad * 0.70, facecolor="#94a3b8", edgecolor="#cbd5e1", lw=1.0, zorder=11))
    # K-vent cross on aluminum cap top
    ax.plot([cx - 0.32, cx + 0.32], [cy, cy], color="#64748b", lw=0.9, zorder=12)
    ax.plot([cx, cx], [cy - 0.32, cy + 0.32], color="#64748b", lw=0.9, zorder=12)

    # White polarity stripe wedge on the NEGATIVE (bottom, R6) side!
    stripe = patches.Wedge((cx, cy), rad, 225, 315, facecolor="#f8fafc", edgecolor="#38bdf8", lw=1.0, zorder=12)
    ax.add_patch(stripe)

    # Bold + and - markers right on the top/bottom pins
    ax.text(cx, py_p + 0.02, "+", color="#ffffff", fontsize=8.4, ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="circle,pad=0.05", facecolor=pos_color, edgecolor="#ffffff", lw=0.8), zorder=14)
    ax.text(cx, py_n - 0.02, "−", color="#0f172a", fontsize=8.4, ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="circle,pad=0.05", facecolor="#38bdf8", edgecolor="#ffffff", lw=0.8), zorder=14)

    # Label cleanly above
    ax.text(cx + label_dx, py_p + 1.55, f"{name} (CAP)\n{val}", color="#fde047", fontsize=6.4, ha="center", va="bottom",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.14", facecolor="#0f172a", edgecolor="#93c5fd", lw=1.0), zorder=15)


def draw_ceramic_cap(ax, xy, col, r1, r2, name, val="150nF", vertical=True, label_above=True, label_dx=0.0):
    """Draw a realistic orange/amber ceramic disc capacitor spanning two holes."""
    x1, y1 = xy(col, r1)
    x2, y2 = xy(col, r2)
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

    # Leads into both holes
    ax.plot([x1, x2], [y1, y2], color="#e2e8f0", lw=2.4, zorder=10)
    ax.add_patch(patches.Circle((x1, y1), 0.24, facecolor="#f8fafc", edgecolor="#0f172a", lw=0.9, zorder=11))
    ax.add_patch(patches.Circle((x2, y2), 0.24, facecolor="#f8fafc", edgecolor="#0f172a", lw=0.9, zorder=11))

    # Orange/amber ceramic body pill
    w, h = (0.70, 1.28) if vertical else (1.28, 0.70)
    ax.add_patch(patches.FancyBboxPatch(
        (cx - w / 2.0, cy - h / 2.0), w, h,
        boxstyle="round,pad=0.04,rounding_size=0.30",
        facecolor="#f59e0b", edgecolor="#fef08a", lw=1.4, zorder=12
    ))
    ax.text(cx, cy, "154", color="#451a03", fontsize=5.5, ha="center", va="center", fontweight="bold", zorder=13)

    if label_above:
        ax.text(cx + label_dx, max(y1, y2) + 1.55, f"{name} (CAP)\n{val}", color="#fed7aa", fontsize=6.4, ha="center", va="bottom",
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.14", facecolor="#0f172a", edgecolor="#f59e0b", lw=1.0), zorder=15)


def draw_2pin_header(ax, xy, c1, r1, c2, r2, pin1_lbl, pin2_lbl, pin1_clr, pin2_clr,
                     title, title_pos="top", style="header", side="right", label_dx=0.0):
    """Draw a 2-pin male header or wire/screw-terminal block with square gold pins."""
    x1, y1 = xy(c1, r1)
    x2, y2 = xy(c2, r2)
    xl, xr = min(x1, x2), max(x1, x2)
    yb, yt = min(y1, y2), max(y1, y2)
    cx, cy = (xl + xr) / 2.0, (yb + yt) / 2.0

    # Housing style
    if style == "terminal":
        body_face, body_edge = "#1e3a5f", "#60a5fa"
        pad_x, pad_y = 0.60, 0.54
    elif style == "jst":
        body_face, body_edge = "#1f2937", "#f8fafc"
        pad_x, pad_y = 0.52, 0.48
    else:
        body_face, body_edge = "#111827", "#cbd5e1"
        pad_x, pad_y = 0.44, 0.44

    ax.add_patch(patches.FancyBboxPatch(
        (xl - pad_x, yb - pad_y), (xr - xl) + 2 * pad_x, (yt - yb) + 2 * pad_y,
        boxstyle="round,pad=0.04,rounding_size=0.18",
        facecolor=body_face, edgecolor=body_edge, lw=1.7, zorder=10
    ))

    # Colored pin ring + square gold header pin
    for px, py, clr in [(x1, y1, pin1_clr), (x2, y2, pin2_clr)]:
        ax.add_patch(patches.Circle((px, py), 0.33, facecolor=clr, edgecolor="#ffffff", lw=1.0, zorder=11))
        ax.add_patch(patches.Rectangle((px - 0.13, py - 0.13), 0.26, 0.26,
                                       facecolor="#fde047", edgecolor="#451a03", lw=0.7, zorder=12))

    # Pin side badges
    if abs(y1 - y2) > abs(x1 - x2):
        dx = -0.78 if side == "left" else 0.72
        ha = "right" if dx < 0 else "left"
        ax.text(x1 + dx, y1, pin1_lbl, color=pin1_clr, fontsize=6.1, ha=ha, va="center", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.08", facecolor="#0f172a", edgecolor="none", alpha=0.88), zorder=14)
        ax.text(x2 + dx, y2, pin2_lbl, color=pin2_clr, fontsize=6.1, ha=ha, va="center", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.08", facecolor="#0f172a", edgecolor="none", alpha=0.88), zorder=14)
    else:
        ax.text(x1, y1 - 0.72, pin1_lbl, color=pin1_clr, fontsize=6.0, ha="center", va="top", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.08", facecolor="#0f172a", edgecolor="none", alpha=0.88), zorder=14)
        ax.text(x2, y2 - 0.72, pin2_lbl, color=pin2_clr, fontsize=6.0, ha="center", va="top", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.08", facecolor="#0f172a", edgecolor="none", alpha=0.88), zorder=14)

    # Title box
    if title_pos == "top":
        ax.text(cx + label_dx, yt + 1.55, title, color="#f8fafc", fontsize=6.4, ha="center", va="bottom", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="#0f172a", edgecolor=pin1_clr, lw=1.1), zorder=15)
    elif title_pos == "bottom":
        ax.text(cx + label_dx, yb - 1.55, title, color="#f8fafc", fontsize=6.4, ha="center", va="top", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="#0f172a", edgecolor=pin1_clr, lw=1.1), zorder=15)


def draw_panel(ax, mirrored: bool, title: str, subtitle: str):
    ax.set_facecolor("#0f172a")

    def xy(col, row):
        x = (COLS + 1 - col) if mirrored else col
        y = (ROWS + 1) - row
        return x, y

    board_color = "#14532d" if not mirrored else "#0f3d23"
    edge_color = "#86efac" if not mirrored else "#fbbf24"
    ax.add_patch(patches.FancyBboxPatch(
        (0.0, 0.0), COLS + 1.0, ROWS + 1.0,
        boxstyle="round,pad=0.3,rounding_size=0.4",
        facecolor=board_color, edgecolor=edge_color, linewidth=2.4, zorder=1
    ))

    # 4 corner mounting holes
    for mx, my in [(0.4, 0.4), (COLS + 0.6, 0.4), (0.4, ROWS + 0.6), (COLS + 0.6, ROWS + 0.6)]:
        ax.add_patch(patches.Circle((mx, my), 0.45, facecolor="#0f172a", edgecolor="#d4af37", linewidth=1.4, zorder=2))

    # 27 x 22 holes
    for c in range(1, COLS + 1):
        for r in range(1, ROWS + 1):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.22, facecolor="#d4af37", edgecolor="#78350f", linewidth=0.4, zorder=2))
            ax.add_patch(patches.Circle((px, py), 0.10, facecolor="#0f172a", edgecolor="none", zorder=3))

    # Row / Col labels
    for c in range(1, COLS + 1):
        px, _ = xy(c, 1)
        ax.text(px, ROWS + 1.55, str(c), color="#cbd5e1", fontsize=7.6, ha="center", va="center", fontweight="bold")
        ax.text(px, -0.55, str(c), color="#64748b", fontsize=7.0, ha="center", va="center")
    for r in range(1, ROWS + 1):
        _, py = xy(1, r)
        ax.text(-0.55, py, f"R{r}", color="#cbd5e1", fontsize=7.6, ha="right", va="center", fontweight="bold")
        ax.text(COLS + 1.55, py, f"R{r}", color="#64748b", fontsize=7.0, ha="left", va="center")

    # Dimmed DONE zones (Steps 1-4): ESP32, GND bus, ADC dividers, J11
    x_a, y_top = xy(2, 11)
    x_b, y_bot = xy(16, 21)
    xl, xr = min(x_a, x_b), max(x_a, x_b)
    ax.add_patch(patches.FancyBboxPatch(
        (xl - 0.5, y_bot - 0.5), (xr - xl) + 1.0, (y_top - y_bot) + 1.0,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        facecolor="#111827", edgecolor="#475569", linewidth=1.4, linestyle="--", alpha=0.65, zorder=4
    ))
    if not mirrored:
        ax.text((xl + xr) / 2.0, (y_top + y_bot) / 2.0, "DONE (Steps 1–4)\n30-Pin ESP32 Sockets",
                color="#64748b", fontsize=8.2, ha="center", va="center", fontweight="bold", zorder=5)

    # Row R10 Star GND Bus
    gx1, gy = xy(2, 10)
    gx2, _ = xy(27, 10)
    ax.plot([gx1, gx2], [gy, gy], color="#38bdf8", linewidth=3.4, alpha=0.80, zorder=6)
    ax.text(xy(7.0, 10)[0], gy - 0.55, "ROW R10: STAR GND BUS", color="#7dd3fc",
            fontsize=7.0, ha="center", va="top", fontweight="bold", zorder=7)

    # Dimmed Step 3 & 4 boxes on bottom-right
    for c1, r1, c2, r2, lbl in [
        (18, 11, 26, 12, "DONE: Pack ADC"),
        (18, 14, 26, 15, "DONE: 5V ADC"),
        (20, 21, 23, 21, "DONE: J11 CAN"),
    ]:
        xa, yt = xy(c1, r1)
        xb, yb = xy(c2, r2)
        bxl, bxr = min(xa, xb), max(xa, xb)
        ax.add_patch(patches.FancyBboxPatch(
            (bxl - 0.42, yb - 0.42), (bxr - bxl) + 0.84, (yt - yb) + 0.84,
            boxstyle="round,pad=0.04,rounding_size=0.2",
            facecolor="#1e293b", edgecolor="#475569", linewidth=1.1, linestyle=":", alpha=0.65, zorder=5
        ))
        ax.text((bxl + bxr) / 2.0, (yt + yb) / 2.0, lbl, color="#94a3b8",
                fontsize=6.4, ha="center", va="center", fontweight="bold", zorder=6)

    # Key target pads from Steps 1-4
    targets = [
        (2, 11, "VIN", "#ef4444", -0.95),
        (12, 11, "D35", "#a78bfa", -0.95),
        (13, 11, "D34", "#facc15", -0.95),
        (26, 12, "+V_PK\nR1", "#facc15", 0.92),
        (26, 14, "+5V\nR3a", "#f87171", 0.92),
        (23, 17, "R7\nD27", "#f472b6", 0.92),
    ]
    for c, r, lbl, clr, dy in targets:
        px, py = xy(c, r)
        ax.add_patch(patches.Circle((px, py), 0.34, facecolor=clr, edgecolor="#ffffff", linewidth=1.2, zorder=12))
        ax.text(px, py + dy, lbl, color=clr, fontsize=6.4, ha="center", va="center", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.09", facecolor="#0f172a", edgecolor="none", alpha=0.78), zorder=13)

    if not mirrored:
        # ================= TOP VIEW (REALISTIC COMPONENT SHAPES) =================

        # Soft background zone frames (subtle, no heavy opaque boxes hiding holes!)
        def zone_frame(c1, r1, c2, r2, edge, label):
            xa, yt = xy(c1, r1)
            xb, yb = xy(c2, r2)
            bxl, bxr = min(xa, xb), max(xa, xb)
            ax.add_patch(patches.FancyBboxPatch(
                (bxl - 0.55, yb - 0.55), (bxr - bxl) + 1.1, (yt - yb) + 1.1,
                boxstyle="round,pad=0.05,rounding_size=0.25",
                facecolor=edge, edgecolor=edge, linewidth=1.4, linestyle="--", alpha=0.10, zorder=4
            ))
            ax.add_patch(patches.FancyBboxPatch(
                (bxl - 0.55, yb - 0.55), (bxr - bxl) + 1.1, (yt - yb) + 1.1,
                boxstyle="round,pad=0.05,rounding_size=0.25",
                facecolor="none", edgecolor=edge, linewidth=1.4, linestyle="--", alpha=0.75, zorder=5
            ))
            ax.text((bxl + bxr) / 2.0, yb - 0.72, label, color=edge, fontsize=6.7,
                    ha="center", va="top", fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.14", facecolor="#0f172a", edgecolor="none", alpha=0.82), zorder=14)

        zone_frame(4.0, 3.2, 18.8, 6.7, "#f87171", "+5V RAIL ZONE  (LM2596 IN  +  2 Caps  +  G1/G2 Outputs)")
        zone_frame(20.0, 3.2, 26.8, 6.7, "#facc15", "3S SENSE ZONE  (Tap + 2 Caps)")

        # 1. 5V IN (Col 6, R4 & R6) — Direct wires or 2-pin terminal from LM2596
        draw_2pin_header(
            ax, xy, 6, 4, 6, 6, "+5V", "GND", "#ef4444", "#38bdf8",
            "5V IN\n(LM2596)", title_pos="top", style="terminal", side="left", label_dx=-0.35
        )

        # 2. C6 Electrolytic Cap (Col 9, R4+ / R6-)
        draw_electrolytic(ax, xy, 9, 4, 6, "C6", "220uF 10V", pos_color="#ef4444", label_dx=-0.25)

        # 3. C7 Ceramic Cap (Col 11, R4 / R6)
        draw_ceramic_cap(ax, xy, 11, 4, 6, "C7", "150nF", label_dx=0.35)

        # 4. J4 G1 5V 2-Pin Header (Col 14, R4+ / R5-)
        draw_2pin_header(
            ax, xy, 14, 4, 14, 5, "+5V", "GND", "#ef4444", "#38bdf8",
            "J4: G1 5V\n(2-pin hdr)", title_pos="top", style="jst", side="right"
        )

        # 5. J5 G2 5V 2-Pin Header (Col 17, R4+ / R5-)
        draw_2pin_header(
            ax, xy, 17, 4, 17, 5, "+5V", "GND", "#ef4444", "#38bdf8",
            "J5: G2 5V\n(2-pin hdr)", title_pos="top", style="jst", side="right", label_dx=0.35
        )

        # 6. 3S +V_PACK TAP (Col 22, R4+ / R6-)
        draw_2pin_header(
            ax, xy, 22, 4, 22, 6, "+12V", "GND", "#facc15", "#38bdf8",
            "3S TAP\n(wires/hdr)", title_pos="top", style="terminal", side="left", label_dx=-0.55
        )

        # 7. C4 Electrolytic Cap (Col 24, R4+ / R6-)
        draw_electrolytic(ax, xy, 24, 4, 6, "C4", "47uF 25V", pos_color="#facc15", label_dx=-0.10)

        # 8. C5 Ceramic Cap (Col 26, R4 / R6)
        draw_ceramic_cap(ax, xy, 26, 4, 6, "C5", "150nF", label_dx=0.45)

        # 9. JP1 Safety Jumper (Col 1, R8-R9) — 2-pin male header
        draw_2pin_header(
            ax, xy, 1, 8, 1, 9, "+5V", "VIN", "#ef4444", "#fb7185",
            "", title_pos="none", style="header", side="right"
        )
        ax.annotate("JP1 (2-pin male hdr)\n(1,R8)-(1,R9)\nPULL CAP OFF FOR USB!",
                    xy=xy(1.5, 8.5), xytext=xy(6.8, 8.8),
                    color="#fca5a5", fontsize=6.7, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#ef4444", lw=1.6),
                    bbox=dict(boxstyle="round,pad=0.20", facecolor="#450a0a", edgecolor="#ef4444", lw=1.2), zorder=15)

        # 10. J_SW2 2-Pin Male Header for Off-Board Stop Button (23,R18)-(24,R18)
        draw_2pin_header(
            ax, xy, 23, 18, 24, 18, "SIG", "GND", "#f472b6", "#38bdf8",
            "", title_pos="none", style="header"
        )
        ax.annotate("J_SW2 (2-pin male hdr)\n(23,R18)=SIG | (24,R18)=GND\nPlug Off-Board Stop Button",
                    xy=xy(22.4, 18.0), xytext=xy(19.2, 18.6),
                    color="#fbcfe8", fontsize=6.3, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#f472b6", lw=1.4),
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="#500724", edgecolor="#f472b6", lw=1.1), zorder=15)

        # 11. C1 & C2 Anti-Aliasing Caps callout (soldered on BOTTOM)
        ax.annotate("C1 & C2 (2x 150nF Ceramic Caps)\nSolder on BOTTOM side:\nC1: (13,R11)-(13,R10) [D34]\nC2: (12,R11)-(12,R10) [D35]",
                    xy=xy(12.5, 10.3), xytext=xy(15.2, 8.7),
                    color="#fef08a", fontsize=6.4, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#f59e0b", lw=1.6),
                    bbox=dict(boxstyle="round,pad=0.20", facecolor="#1e293b", edgecolor="#f59e0b", lw=1.2), zorder=15)

    else:
        # ================= BOTTOM VIEW (SOLDER SIDE WIRES + C1/C2 CAPS) =================
        def draw_wire(pts_cr, color, lw=3.0):
            pts = [xy(c, r) for c, r in pts_cr]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#0f172a", linewidth=lw + 2.4, solid_capstyle="round", zorder=10)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, linewidth=lw, solid_capstyle="round", zorder=11)

        # +5V Main Bus (Row R4, Cols 6..17) + feed to JP1 (1,R8) + sense wire to R3a (26,R14)
        draw_wire([(6, 4), (17, 4)], "#ef4444", lw=4.0)
        draw_wire([(6, 4), (1, 4), (1, 8)], "#ef4444", lw=3.0)
        draw_wire([(1, 9), (1, 11), (2, 11)], "#fb7185", lw=3.2)
        draw_wire([(17, 4), (17, 8.2), (27.2, 8.2), (27.2, 14), (26, 14)], "#f87171", lw=2.6)

        # +5V Rail GND Bus (Row R6, Cols 6..17) + 1-hole bridges from J4 (14,R5) & J5 (17,R5) -> Row R10 Star GND
        draw_wire([(6, 6), (17, 6)], "#22d3ee", lw=4.0)
        draw_wire([(14, 5), (14, 6)], "#22d3ee", lw=3.6)  # J4- -> GND bus
        draw_wire([(17, 5), (17, 6)], "#22d3ee", lw=3.6)  # J5- -> GND bus
        draw_wire([(6, 6), (6, 10)], "#22d3ee", lw=3.6)
        draw_wire([(17, 6), (17, 10)], "#22d3ee", lw=3.2)

        # 3S +V_PACK Tap (Cols 22..26, Row R4 -> R1 (26,R12)) & GND (Row R6 -> R10)
        draw_wire([(22, 4), (26, 4), (26, 12)], "#facc15", lw=3.5)
        draw_wire([(22, 6), (26, 6)], "#22d3ee", lw=3.5)
        draw_wire([(24, 6), (24, 10)], "#22d3ee", lw=3.5)

        # J_SW2 2-Pin Header: (23,R18) -> 1-hole bridge to (23,R17); (24,R18) -> Row R10 GND (26,R10)
        draw_wire([(23, 17), (23, 18)], "#f472b6", lw=3.6)
        draw_wire([(24, 18), (26.5, 18), (26.5, 10), (26, 10)], "#22d3ee", lw=2.8)

        # Draw C1 & C2 (150nF ceramic caps) physically on the BOTTOM across D34/D35 -> Row R10 GND!
        for col, lbl in [(13, "C1"), (12, "C2")]:
            x1, y1 = xy(col, 11)
            x2, y2 = xy(col, 10)
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            ax.plot([x1, x2], [y1, y2], color="#fef08a", lw=2.4, zorder=12)
            ax.add_patch(patches.FancyBboxPatch(
                (cx - 0.34, cy - 0.42), 0.68, 0.84,
                boxstyle="round,pad=0.03,rounding_size=0.22",
                facecolor="#f59e0b", edgecolor="#fef08a", lw=1.3, zorder=13
            ))
            ax.text(cx, cy, lbl, color="#451a03", fontsize=5.8, ha="center", va="center", fontweight="bold", zorder=14)

        ax.annotate("C1 & C2 (150nF caps)\nsoldered right here!",
                    xy=xy(12.5, 10.1), xytext=xy(12.5, 8.2),
                    color="#fed7aa", fontsize=6.7, fontweight="bold", ha="center", va="center",
                    arrowprops=dict(arrowstyle="->", color="#f59e0b", lw=1.5),
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="#1e293b", edgecolor="#f59e0b", lw=1.1), zorder=15)

        # Pad highlights & tiny component tags above top pads so solder side is easy to follow too
        solder_tags = [
            (6, 3.0, "5V IN", "#fca5a5"),
            (9, 3.0, "C6", "#93c5fd"),
            (11, 3.0, "C7", "#fcd34d"),
            (14, 3.0, "J4", "#fca5a5"),
            (17, 3.0, "J5", "#fca5a5"),
            (22, 3.0, "3S", "#fef08a"),
            (24, 3.0, "C4", "#93c5fd"),
            (26, 3.0, "C5", "#fcd34d"),
        ]
        for c, r, lbl, clr in solder_tags:
            px, py = xy(c, r)
            ax.text(px, py, lbl, color=clr, fontsize=6.6, ha="center", va="center", fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.12", facecolor="#0f172a", edgecolor=clr, lw=0.8), zorder=14)

        for c, r, clr in [
            (1, 8, "#ef4444"), (1, 9, "#fb7185"),
            (6, 4, "#ef4444"), (9, 4, "#ef4444"), (11, 4, "#ef4444"), (14, 4, "#ef4444"), (17, 4, "#ef4444"),
            (6, 6, "#22d3ee"), (9, 6, "#22d3ee"), (11, 6, "#22d3ee"), (14, 5, "#22d3ee"), (17, 5, "#22d3ee"),
            (22, 4, "#facc15"), (24, 4, "#facc15"), (26, 4, "#facc15"),
            (22, 6, "#22d3ee"), (24, 6, "#22d3ee"), (26, 6, "#22d3ee"),
            (23, 18, "#f472b6"), (24, 18, "#22d3ee"),
        ]:
            ax.add_patch(patches.Circle(xy(c, r), 0.30, facecolor=clr, edgecolor="#ffffff", linewidth=1.0, zorder=12))

        # Compact checklist box over empty bottom-center (ESP32 zone)
        ax.text(xy(9.2, 16.5)[0], xy(9.2, 16.5)[1],
                "STEP #5 PERFBOARD SOLDER CHECKLIST:\n"
                "1. C1 & C2 (150nF caps): (13,R11)-(13,R10) & (12,R11)-(12,R10)\n"
                "2. J_SW2 (2-pin hdr): (23,R18)->(23,R17) | (24,R18)->R10 GND\n"
                "3. +5V Bus (Row R4, Cols 6..17): 5V IN, C6+, C7, J4+, J5+\n"
                "   -> JP1 (1,R8)  +  sense wire to R3a (26,R14)\n"
                "4. +5V GND (J4/J5 R5->R6, Cols 6..17) -> Row R10 Star GND\n"
                "5. JP1 Pin 2 (1,R9) -> ESP32 VIN (2,R11) [PULL CAP FOR USB!]\n"
                "6. 3S Tap (Cols 22..26): +12V, C4+, C5 -> R1 (26,R12)\n"
                "   3S GND, C4-, C5- (Row R6) -> Row R10 Star GND",
                color="#f8fafc", fontsize=6.7, ha="center", va="center", family="monospace",
                bbox=dict(boxstyle="round,pad=0.42", facecolor="#1e293b", edgecolor="#fbbf24", lw=1.4), zorder=14)

    ax.set_title(title, color="#f8fafc" if not mirrored else "#fde047", fontsize=12.2, fontweight="bold", pad=16)
    ax.text((COLS + 1) / 2.0, -1.7, subtitle,
            color="#cbd5e1" if not mirrored else "#fde047", fontsize=8.3, ha="center", va="center", fontweight="bold")
    ax.set_xlim(-1.6, COLS + 2.6)
    ax.set_ylim(-2.4, ROWS + 2.5)
    ax.set_aspect("equal")
    ax.axis("off")


draw_panel(
    ax_top, mirrored=False,
    title="TOP VIEW (Component Side — Exact Part Shapes & Polarity)",
    subtitle="Cols 1 -> 27 left-to-right  |  USB end on LEFT  |  Blue cans = Electrolytic Caps (polarized!)  |  Orange pills = Ceramic Caps"
)
draw_panel(
    ax_bot, mirrored=True,
    title="BOTTOM VIEW (SOLDER SIDE — Flip Left-to-Right!)",
    subtitle="Cols 27 -> 1 left-to-right  |  USB end on RIGHT  |  Keep JP1 shunt REMOVED for USB!"
)

fig.suptitle(
    "Group 3 — Step #5 (Clear Component Guide): Perfboard Power Rail, 6 Capacitors & Off-Board Connections",
    color="#f8fafc", fontsize=14.0, fontweight="bold", y=0.985
)

# Visual Legend Bar + Off-Board Power & Safety Chains
fig.text(
    0.5, 0.088,
    "PART LEGEND:   [BLUE CIRCLE + WHITE STRIPE] = Electrolytic Cap (C6=220uF 10V, C4=47uF 25V — LONG LEG '+' on R4, WHITE STRIPE '-' on R6!)   |   "
    "[ORANGE '154' PILL] = 150nF Ceramic Cap (C1,C2,C5,C7 — any direction)   |   "
    "[DARK BLOCK + GOLD PINS] = 2-Pin Male Header / Wires (JP1, J4, J5, J_SW2, 5V IN, 3S TAP)",
    color="#fef08a", fontsize=8.1, ha="center", va="center", fontweight="bold",
    bbox=dict(boxstyle="round,pad=0.38", facecolor="#1e293b", edgecolor="#f59e0b", lw=1.3)
)

fig.text(
    0.5, 0.036,
    "OFF-BOARD POWER & SAFETY CHAINS (Remove cells before soldering BMS! Take photo of BMS -> Fuse -> Switch order for PWR-1!)\n"
    "• PACK 1 (3S Motors, 12.6V max):  BT1 (3S) -> U1 (3S BMS) -> F1 (Fuse) -> SW1 (>=10A) -> J1/J2 (XT30) ---> J3 (G1 VM)  +  Tap (+12V/GND) to Perfboard (22,R4)/(22,R6)\n"
    "• PACK 2 (2S Logic,  8.4V max):   BT2 (2S) -> U5 (2S BMS) -> F2 (5A Fuse) -> SW3 (>=5A) -> J8/J9 (T-Plug) -> LM2596 [PRE-SET 5.05V!] -> Perfboard 5V IN (6,R4)/(6,R6)\n"
    "• STOP BUTTON (SW2, Chassis):     2 wires from Momentary NO button -> plug into Perfboard J_SW2 (23,R18) & (24,R18)   |   CAN (WCMCU-230): 4-wire cable -> Perfboard J11 (20..23,R21)",
    color="#f8fafc", fontsize=8.0, ha="center", va="center", family="monospace",
    bbox=dict(boxstyle="round,pad=0.45", facecolor="#1e293b", edgecolor="#38bdf8", lw=1.4)
)

plt.tight_layout(rect=[0, 0.115, 1, 0.955])
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
