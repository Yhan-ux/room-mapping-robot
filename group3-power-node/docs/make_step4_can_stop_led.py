"""Generate a side-by-side TOP VIEW & FLIPPED BOTTOM (SOLDER) VIEW guide for Step #4 (Stop Pull-Up R7 & 4-Pin CAN Header — No LED)."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-step4-can-stop-led.png"

COLS, ROWS = 27, 22

fig, (ax_top, ax_bot) = plt.subplots(1, 2, figsize=(19.2, 10.4), dpi=180)
fig.patch.set_facecolor("#0f172a")


def draw_resistor_top(ax, xy, c1, r1, c2, r2, label, body_color, border):
    x1, y1 = xy(c1, r1)
    x2, y2 = xy(c2, r2)
    ax.plot([x1, x2], [y1, y2], color="#cbd5e1", linewidth=2.6, zorder=8)
    xl, xr = min(x1, x2), max(x1, x2)
    cx, cy = (xl + xr) / 2.0, y1
    w = (xr - xl) - 0.75
    ax.add_patch(patches.FancyBboxPatch(
        (cx - w / 2.0, cy - 0.34), w, 0.68,
        boxstyle="round,pad=0.04,rounding_size=0.18",
        facecolor=body_color, edgecolor=border, linewidth=1.3, zorder=9
    ))
    ax.text(cx, cy, label, color="#0f172a", fontsize=6.6, ha="center", va="center", fontweight="bold", zorder=10)
    for px, py in [(x1, y1), (x2, y2)]:
        ax.add_patch(patches.Circle((px, py), 0.28, facecolor="#f8fafc", edgecolor="#0f172a", linewidth=0.9, zorder=10))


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

    for mx, my in [(0.4, 0.4), (COLS + 0.6, 0.4), (0.4, ROWS + 0.6), (COLS + 0.6, ROWS + 0.6)]:
        ax.add_patch(patches.Circle((mx, my), 0.45, facecolor="#0f172a", edgecolor="#d4af37", linewidth=1.4, zorder=2))

    for c in range(1, COLS + 1):
        for r in range(1, ROWS + 1):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.22, facecolor="#d4af37", edgecolor="#78350f", linewidth=0.4, zorder=2))
            ax.add_patch(patches.Circle((px, py), 0.10, facecolor="#0f172a", edgecolor="none", zorder=3))

    for c in range(1, COLS + 1):
        px, _ = xy(c, 1)
        ax.text(px, ROWS + 1.55, str(c), color="#cbd5e1", fontsize=7.5, ha="center", va="center", fontweight="bold")
        ax.text(px, -0.55, str(c), color="#64748b", fontsize=7.0, ha="center", va="center")
    for r in range(1, ROWS + 1):
        _, py = xy(1, r)
        ax.text(-0.55, py, f"R{r}", color="#cbd5e1", fontsize=7.5, ha="right", va="center", fontweight="bold")
        ax.text(COLS + 1.55, py, f"R{r}", color="#64748b", fontsize=7.0, ha="left", va="center")

    # Dimmed already-done zones: ESP32, GND bus, ADC dividers
    x_a, y_top = xy(2, 11)
    x_b, y_bot = xy(16, 21)
    xl, xr = min(x_a, x_b), max(x_a, x_b)
    ax.add_patch(patches.FancyBboxPatch(
        (xl - 0.5, y_bot - 0.5), (xr - xl) + 1.0, (y_top - y_bot) + 1.0,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        facecolor="#111827", edgecolor="#475569", linewidth=1.5, linestyle="--", alpha=0.65, zorder=4
    ))
    for r in (11, 21):
        for c in range(2, 17):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.24, facecolor="#334155", edgecolor="#64748b", linewidth=0.6, zorder=5))

    usb_x = xl - 1.2 if not mirrored else xr + 1.2
    ax.text(usb_x, (y_top + y_bot) / 2.0, "USB\nSIDE", color="#94a3b8", fontsize=7.4, ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="#1e293b", edgecolor="#64748b", linewidth=1.0), zorder=6)

    # Dimmed Row R10 GND Bus
    gx1, gy = xy(3, 10)
    gx2, _ = xy(26, 10)
    ax.plot([gx1, gx2], [gy, gy], color="#38bdf8", linewidth=2.8, alpha=0.55, zorder=5)

    # Dimmed Step 3 ADC zone
    xa, yt = xy(18, 11)
    xb, yb = xy(26, 15)
    ax.add_patch(patches.FancyBboxPatch(
        (min(xa, xb) - 0.45, yb - 0.45), abs(xb - xa) + 0.9, (yt - yb) + 0.9,
        boxstyle="round,pad=0.04,rounding_size=0.2",
        facecolor="#1e293b", edgecolor="#64748b", linewidth=1.1, linestyle=":", alpha=0.55, zorder=5
    ))
    ax.text((xa + xb) / 2.0, (yt + yb) / 2.0, "DONE: Step #3\nADC Dividers", color="#94a3b8",
            fontsize=7.6, ha="center", va="center", fontweight="bold", zorder=6)

    # Highlight the 4 active ESP32 pins for Step #4 (LED skipped -> D25 left open!)
    esp_pins = [
        (7,  11, "D27", "#f472b6", -0.95),  # STOP_BTN
        (2,  21, "3V3", "#fb923c", +0.95),  # 3.3V OUT
        (12, 21, "D21", "#2dd4bf", +0.95),  # CAN_TX
        (15, 21, "D22", "#38bdf8", +0.95),  # CAN_RX
    ]
    for col, row, name, clr, dy in esp_pins:
        px, py = xy(col, row)
        ax.add_patch(patches.Circle((px, py), 0.38, facecolor=clr, edgecolor="#ffffff", linewidth=1.5, zorder=12))
        ax.text(px, py + dy, name, color=clr, fontsize=7.6, ha="center", va="center", fontweight="bold", zorder=13)

    # 4-Pin CAN Header box at Row R21, Cols 20..23
    c_pins = [
        (20, "3V3", "#fb923c"),
        (21, "GND", "#94a3b8"),
        (22, "CTX", "#2dd4bf"),
        (23, "CRX", "#38bdf8"),
    ]
    cx1, cy = xy(20, 21)
    cx2, _ = xy(23, 21)
    ax.add_patch(patches.FancyBboxPatch(
        (min(cx1, cx2) - 0.48, cy - 0.48), abs(cx2 - cx1) + 0.96, 0.96,
        boxstyle="round,pad=0.04,rounding_size=0.15",
        facecolor="#0f172a", edgecolor="#2dd4bf", linewidth=1.8, zorder=8
    ))
    for col, lbl, clr in c_pins:
        px, py = xy(col, 21)
        ax.add_patch(patches.Circle((px, py), 0.34, facecolor=clr, edgecolor="#ffffff", linewidth=1.3, zorder=12))
        ax.text(px, py - 0.92, lbl, color=clr, fontsize=7.0, ha="center", va="center", fontweight="bold", zorder=13)

    if not mirrored:
        # TOP VIEW: Draw R7 (10k) + future SW2 zone + 4-pin CAN header labels (NO LED / R5!)
        draw_resistor_top(ax, xy, 23, 17, 26, 17, "R7 10k",  "#fbcfe8", "#9d174d")

        # Future SW2 placeholder right below R7
        xa, yt = xy(23, 18)
        xb, yb = xy(26, 19)
        ax.add_patch(patches.FancyBboxPatch(
            (min(xa, xb) - 0.4, yb - 0.4), abs(xb - xa) + 0.8, (yt - yb) + 0.8,
            boxstyle="round,pad=0.04,rounding_size=0.18",
            facecolor="#0f172a", edgecolor="#f472b6", linewidth=1.1, linestyle=":", alpha=0.65, zorder=6
        ))
        ax.text((xa + xb) / 2.0, (yt + yb) / 2.0, "Future SW2 (Stop)\nBtn -> (23,R17) & GND",
                color="#f472b6", fontsize=6.4, ha="center", va="center", fontweight="bold", zorder=7)

        ax.annotate(
            "4-Pin Header (Row R21, Cols 20..23)\nPlugs into off-board WCMCU-230 (has 120R):\n3V3 | GND | CTX(D21) | CRX(D22)",
            xy=xy(21.5, 21), xytext=xy(15, 5.2),
            color="#99f6e4", fontsize=8.4, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#2dd4bf", lw=1.8),
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#134e4a", edgecolor="#2dd4bf", lw=1.3), zorder=14
        )
        ax.text(xy(14, 1.8)[0], xy(14, 1.8)[1],
                "Insert on TOP:  R7 (10k) at (23,R17)-(26,R17)  |  4-Pin CAN Header at (20..23,R21)   [No LED / R5!]",
                color="#f8fafc", fontsize=7.9, ha="center", va="center", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#1e293b", edgecolor="#94a3b8", lw=1.1), zorder=14)
    else:
        # BOTTOM (SOLDER) VIEW: Draw R7 pads + 5 insulated jumper wires cleanly!
        p1, p2 = xy(23, 17), xy(26, 17)
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color="#f472b6", linewidth=1.6, linestyle="--", alpha=0.6, zorder=7)
        for p in (p1, p2):
            ax.add_patch(patches.Circle(p, 0.30, facecolor="#1e293b", edgecolor="#f472b6", linewidth=1.5, zorder=9))

        def draw_wire(pts_cr, color, lw=2.8):
            pts = [xy(c, r) for c, r in pts_cr]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#0f172a", linewidth=lw + 2.4, solid_capstyle="round", zorder=10)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, linewidth=lw, solid_capstyle="round", zorder=11)

        # WIRE 7 (Pink): R7 (23,R17) -> D27 (7,R11)
        draw_wire([(23, 17), (23, 18.2), (7, 18.2), (7, 11)], "#f472b6")
        # WIRE 8 (Orange): ESP32 3V3 (2,R21) -> CAN 3V3 (20,R21) -> R7 (26,R17) along Row R22!
        draw_wire([(2, 21), (2, 22), (20, 22), (20, 21)], "#fb923c")
        draw_wire([(20, 21), (20, 19.3), (26, 19.3), (26, 17)], "#fb923c")
        # WIRE 9 (Cyan): CAN GND (21,R21) -> Row R10 GND bus (25,R10) cleanly via Col 27!
        draw_wire([(21, 21), (21, 22), (27, 22), (27, 10), (25, 10)], "#22d3ee")
        ax.add_patch(patches.Circle(xy(25, 10), 0.34, facecolor="#38bdf8", edgecolor="#ffffff", linewidth=1.2, zorder=12))
        # WIRE 10 (Teal): ESP32 D21 (12,R21) -> CAN CTX (22,R21) via Row R19.6
        draw_wire([(12, 21), (12, 19.6), (22, 19.6), (22, 21)], "#2dd4bf")
        # WIRE 11 (Sky): ESP32 D22 (15,R21) -> CAN CRX (23,R21) via Row R20.3
        draw_wire([(15, 21), (15, 20.3), (23, 20.3), (23, 21)], "#38bdf8")

        # Clean summary callout box in empty top area (Rows R2..R8!)
        ax.text(xy(14, 4.8)[0], xy(14, 4.8)[1],
                "SOLDER 5 INSULATED WIRES (solder ONLY their ends!):\n"
                "• WIRE 7  (Pink):   R7 (23,R17)  -->  D27 (7,R11)       [Stop Button]\n"
                "• WIRE 8  (Orange): 3V3 (2,R21)  -->  CAN 3V3 (20,R21)  -->  R7 (26,R17)\n"
                "• WIRE 9  (Cyan):   CAN GND (21,R21)  -->  Row R10 GND Bus (25,R10)\n"
                "• WIRE 10 (Teal):   D21 (12,R21) -->  CAN CTX (22,R21)\n"
                "• WIRE 11 (Blue):   D22 (15,R21) -->  CAN CRX (23,R21)",
                color="#f8fafc", fontsize=8.0, ha="center", va="center", family="monospace",
                bbox=dict(boxstyle="round,pad=0.45", facecolor="#1e293b", edgecolor="#fbbf24", lw=1.5), zorder=14)

    ax.set_title(title, color="#f8fafc" if not mirrored else "#fde047", fontsize=12.2, fontweight="bold", pad=16)
    ax.text((COLS + 1) / 2.0, -1.7, subtitle,
            color="#cbd5e1" if not mirrored else "#fde047", fontsize=8.6, ha="center", va="center", fontweight="bold")
    ax.set_xlim(-1.6, COLS + 2.6)
    ax.set_ylim(-2.4, ROWS + 2.4)
    ax.set_aspect("equal")
    ax.axis("off")


draw_panel(
    ax_top, mirrored=False,
    title="TOP VIEW (Component Side — Insert R7 & 4-Pin Header)",
    subtitle="Cols 1 -> 27 left-to-right  |  USB end on LEFT"
)
draw_panel(
    ax_bot, mirrored=True,
    title="BOTTOM VIEW (SOLDER SIDE — Flip Left-to-Right!)",
    subtitle="Cols 27 -> 1 left-to-right  |  USB end on RIGHT  |  All 5 wires are plastic-insulated!"
)

fig.suptitle(
    "Group 3 — Step #4: Stop Pull-Up R7 (10k) & 4-Pin CAN Header (No LED)  [27 × 22 Perfboard]",
    color="#f8fafc", fontsize=14.6, fontweight="bold", y=0.98
)
plt.tight_layout(rect=[0, 0.01, 1, 0.94])
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
