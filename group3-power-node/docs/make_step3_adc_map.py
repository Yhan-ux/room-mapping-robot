"""Generate a side-by-side TOP VIEW & FLIPPED BOTTOM (SOLDER) VIEW guide for Step #3 (Both ADC Resistor Dividers)."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-step3-adc-solderview.png"

COLS, ROWS = 27, 22

fig, (ax_top, ax_bot) = plt.subplots(1, 2, figsize=(19.0, 10.2), dpi=180)
fig.patch.set_facecolor("#0f172a")


def draw_resistor_top(ax, xy, c1, r1, c2, r2, label, body_color="#e6c79c", border="#92400e"):
    x1, y1 = xy(c1, r1)
    x2, y2 = xy(c2, r2)
    ax.plot([x1, x2], [y1, y2], color="#cbd5e1", linewidth=2.6, zorder=8)
    xl, xr = min(x1, x2), max(x1, x2)
    cx, cy = (xl + xr) / 2.0, y1
    w = (xr - xl) - 0.85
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

    # Already-done ESP32 headers (dimmed reference)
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

    # Already-done Row R10 GND Bus (dimmed blue reference)
    gx1, gy = xy(3, 10)
    gx2, _ = xy(26, 10)
    ax.plot([gx1, gx2], [gy, gy], color="#38bdf8", linewidth=3.0, alpha=0.65, zorder=6)
    ax.text(xy(10, 10)[0], gy + 0.58, "DONE: Row R10 Star GND Bus", color="#7dd3fc", fontsize=7.4, ha="center", va="bottom", fontweight="bold", zorder=7)

    # Highlight Target ESP32 ADC pins: D34 (Col 13, R11) & D35 (Col 12, R11)
    d34x, d34y = xy(13, 11)
    d35x, d35y = xy(12, 11)
    ax.add_patch(patches.Circle((d34x, d34y), 0.38, facecolor="#facc15", edgecolor="#ffffff", linewidth=1.5, zorder=12))
    ax.add_patch(patches.Circle((d35x, d35y), 0.38, facecolor="#a78bfa", edgecolor="#ffffff", linewidth=1.5, zorder=12))
    ax.text(d34x, d34y - 0.95, "D34", color="#fde047", fontsize=7.6, ha="center", va="center", fontweight="bold", zorder=13)
    ax.text(d35x, d35y - 0.95, "D35", color="#ddd6fe", fontsize=7.6, ha="center", va="center", fontweight="bold", zorder=13)

    # Highlight Resistor Boxes (Pack ADC: R11-R12, 5V ADC: R14-R15)
    for r_top, r_bot, col_e, col_f in [(11, 12, "#facc15", "#422006"), (14, 15, "#a78bfa", "#2e1065")]:
        xa, yt = xy(18, r_top)
        xb, yb = xy(26, r_bot)
        bxl, bxr = min(xa, xb), max(xa, xb)
        ax.add_patch(patches.FancyBboxPatch(
            (bxl - 0.48, yb - 0.48), (bxr - bxl) + 0.96, (yt - yb) + 0.96,
            boxstyle="round,pad=0.04,rounding_size=0.2",
            facecolor=col_f, edgecolor=col_e, linewidth=1.4, linestyle=":", alpha=0.45, zorder=5
        ))

    if not mirrored:
        # TOP VIEW: Draw the 6 physical resistors with labels!
        # Pack ADC: R1 (100k), R2a (10k), R2b (10k)
        draw_resistor_top(ax, xy, 26, 12, 22, 12, "R1 100k", "#fef08a", "#a16207")
        draw_resistor_top(ax, xy, 21, 12, 18, 12, "R2a 10k", "#fde047", "#a16207")
        draw_resistor_top(ax, xy, 18, 11, 21, 11, "R2b 10k", "#fde047", "#a16207")

        # 5V ADC: R3a (10k), R3b (2k), R4 (10k)
        draw_resistor_top(ax, xy, 26, 14, 23, 14, "R3a 10k", "#ddd6fe", "#6d28d9")
        draw_resistor_top(ax, xy, 22, 14, 19, 14, "R3b 2k",  "#c4b5fd", "#6d28d9")
        draw_resistor_top(ax, xy, 19, 15, 23, 15, "R4 10k",  "#ddd6fe", "#6d28d9")

        # Input pad markers (for later connection to 3S+ and 5V+)
        for col, row, txt, clr, dy_off in [
            (26, 12, "+V_PACK IN\n(Col 26, R12)", "#facc15",  3.2),
            (26, 14, "+5V IN\n(Col 26, R14)",     "#a78bfa", -3.0),
        ]:
            px, py = xy(col, row)
            ax.add_patch(patches.Circle((px, py), 0.36, facecolor=clr, edgecolor="#ffffff", linewidth=1.4, zorder=12))
            ax.annotate(
                txt, xy=(px, py), xytext=(px - 1.2, py + dy_off),
                color=clr, fontsize=7.8, fontweight="bold", ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color=clr, lw=1.6),
                bbox=dict(boxstyle="round,pad=0.22", facecolor="#0f172a", edgecolor=clr, lw=1.1), zorder=14
            )

        ax.text(xy(22, 20.2)[0], xy(22, 20.2)[1],
                "Insert 6 resistors on TOP (no polarity):\n"
                "• Pack (Yellow): R1=100k, R2a=10k, R2b=10k\n"
                "• 5V (Purple):   R3a=10k, R3b=2k, R4=10k",
                color="#f8fafc", fontsize=7.8, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.30", facecolor="#1e293b", edgecolor="#94a3b8", lw=1.2), zorder=14)
    else:
        # BOTTOM (SOLDER) VIEW: Draw exact resistor pads, 1-hole solder bridges, and 3 insulated wires!
        # Helper for 1-hole solder bridge
        def bridge(c1, r1, c2, r2, color):
            p1, p2 = xy(c1, r1), xy(c2, r2)
            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=color, linewidth=5.0, solid_capstyle="round", zorder=10)
            for p in (p1, p2):
                ax.add_patch(patches.Circle(p, 0.32, facecolor=color, edgecolor="#ffffff", linewidth=1.1, zorder=11))

        # Show resistor pad pairs faintly so user knows which holes hold resistor legs
        for (c1, r1, c2, r2, clr) in [
            (26, 12, 22, 12, "#facc15"), (21, 12, 18, 12, "#facc15"), (18, 11, 21, 11, "#facc15"),
            (26, 14, 23, 14, "#a78bfa"), (22, 14, 19, 14, "#a78bfa"), (19, 15, 23, 15, "#a78bfa"),
        ]:
            p1, p2 = xy(c1, r1), xy(c2, r2)
            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=clr, linewidth=1.5, linestyle="--", alpha=0.55, zorder=7)
            for p in (p1, p2):
                ax.add_patch(patches.Circle(p, 0.29, facecolor="#1e293b", edgecolor=clr, linewidth=1.5, zorder=9))

        # --- PACK ADC SOLDER BRIDGES (Yellow) ---
        bridge(22, 12, 21, 12, "#facc15")  # R1 -> R2a midpoint
        bridge(18, 12, 18, 11, "#facc15")  # R2a -> R2b series
        bridge(21, 11, 21, 10, "#38bdf8")  # R2b -> Row R10 GND!

        # --- 5V ADC SOLDER BRIDGES (Purple) ---
        bridge(23, 14, 22, 14, "#a78bfa")  # R3a -> R3b series
        bridge(19, 14, 19, 15, "#a78bfa")  # R3b -> R4 midpoint

        # --- INSULATED JUMPER WIRES ---
        # WIRE 4 (Yellow): Pack ADC Midpoint (22, R12) -> ESP32 D34 (13, R11) via Row R13 cleanly!
        w4_pts = [xy(22, 12), xy(22, 13), xy(13, 13), xy(13, 11)]
        ax.plot([p[0] for p in w4_pts], [p[1] for p in w4_pts], color="#0f172a", linewidth=5.4, solid_capstyle="round", zorder=10)
        ax.plot([p[0] for p in w4_pts], [p[1] for p in w4_pts], color="#facc15", linewidth=2.9, solid_capstyle="round", zorder=11)

        # WIRE 5 (Purple): 5V ADC Midpoint (19, R14) -> ESP32 D35 (12, R11) via Row R16 -> Col 12!
        w5_pts = [xy(19, 14), xy(17.2, 14), xy(17.2, 16), xy(12, 16), xy(12, 11)]
        ax.plot([p[0] for p in w5_pts], [p[1] for p in w5_pts], color="#0f172a", linewidth=5.4, solid_capstyle="round", zorder=10)
        ax.plot([p[0] for p in w5_pts], [p[1] for p in w5_pts], color="#a78bfa", linewidth=2.9, solid_capstyle="round", zorder=11)

        # WIRE 6 (Cyan): R4 GND end (23, R15) -> Row R10 GND bus (23, R10) via Col 24.5 (insulated!)
        w6_pts = [xy(23, 15), xy(24.5, 15), xy(24.5, 10), xy(23, 10)]
        ax.plot([p[0] for p in w6_pts], [p[1] for p in w6_pts], color="#0f172a", linewidth=5.4, solid_capstyle="round", zorder=10)
        ax.plot([p[0] for p in w6_pts], [p[1] for p in w6_pts], color="#22d3ee", linewidth=2.9, solid_capstyle="round", zorder=11)
        ax.add_patch(patches.Circle(xy(23, 10), 0.34, facecolor="#38bdf8", edgecolor="#ffffff", linewidth=1.2, zorder=12))

        # Callouts on Solder Side (all placed in open space!)
        ax.annotate(
            "PACK BRIDGES (Yellow + Blue):\n"
            "• (22,R12)-(21,R12)  [Midpoint]\n"
            "• (18,R12)-(18,R11)  [10k+10k]\n"
            "• (21,R11)-(21,R10)  [to GND!]",
            xy=xy(21, 11), xytext=xy(19.5, 5.2),
            color="#fef08a", fontsize=7.9, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#facc15", lw=1.7),
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#422006", edgecolor="#facc15", lw=1.2), zorder=14
        )
        ax.annotate(
            "WIRE 6 (Insulated GND):\n(23,R15) -> (23,R10) GND",
            xy=xy(24.5, 12.5), xytext=xy(23.5, 19.2),
            color="#cffafe", fontsize=7.8, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#22d3ee", lw=1.6),
            bbox=dict(boxstyle="round,pad=0.28", facecolor="#164e63", edgecolor="#22d3ee", lw=1.2), zorder=14
        )
        ax.annotate(
            "WIRE 4 (Insulated):\n(22,R12) -> D34 (13,R11)",
            xy=xy(16, 13), xytext=xy(8.5, 5.5),
            color="#fef08a", fontsize=7.9, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#facc15", lw=1.7),
            bbox=dict(boxstyle="round,pad=0.28", facecolor="#422006", edgecolor="#facc15", lw=1.2), zorder=14
        )
        ax.annotate(
            "WIRE 5 (Insulated):\n(19,R14) -> D35 (12,R11)\n+ Purple Bridges:\n(23,R14)-(22,R14) & (19,R14)-(19,R15)",
            xy=xy(14.5, 16), xytext=xy(10.5, 19.0),
            color="#ede9fe", fontsize=7.7, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#a78bfa", lw=1.7),
            bbox=dict(boxstyle="round,pad=0.28", facecolor="#2e1065", edgecolor="#a78bfa", lw=1.2), zorder=14
        )

    ax.set_title(title, color="#f8fafc" if not mirrored else "#fde047", fontsize=12.2, fontweight="bold", pad=16)
    ax.text((COLS + 1) / 2.0, -1.7, subtitle,
            color="#cbd5e1" if not mirrored else "#fde047", fontsize=8.6, ha="center", va="center", fontweight="bold")
    ax.set_xlim(-1.6, COLS + 2.6)
    ax.set_ylim(-2.4, ROWS + 2.4)
    ax.set_aspect("equal")
    ax.axis("off")


draw_panel(
    ax_top, mirrored=False,
    title="TOP VIEW (Component Side — Insert 6 Resistors Here)",
    subtitle="Cols 1 -> 27 left-to-right  |  USB end on LEFT  |  Bend legs & flip board"
)
draw_panel(
    ax_bot, mirrored=True,
    title="BOTTOM VIEW (SOLDER SIDE — Flip Left-to-Right!)",
    subtitle="Cols 27 -> 1 left-to-right  |  USB end on RIGHT  |  Solder 5 tiny bridges + 3 insulated wires!"
)

fig.suptitle(
    "Group 3 — Step #3: Pack ADC (100k / 20k -> D34) & 5V Rail ADC (12k / 10k -> D35)  [27 × 22 Perfboard]",
    color="#f8fafc", fontsize=14.8, fontweight="bold", y=0.98
)
plt.tight_layout(rect=[0, 0.01, 1, 0.94])
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
