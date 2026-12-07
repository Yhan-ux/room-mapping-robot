"""Generate a side-by-side TOP VIEW & FLIPPED BOTTOM (SOLDER) VIEW guide for Step #2 (Row R10 Star GND Bus)."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-step2-gnd-solderview.png"

COLS, ROWS = 27, 22

fig, (ax_top, ax_bot) = plt.subplots(1, 2, figsize=(18.5, 9.8), dpi=180)
fig.patch.set_facecolor("#0f172a")


def draw_board(ax, mirrored: bool, title: str, subtitle: str):
    ax.set_facecolor("#0f172a")

    def xy(col, row):
        x = (COLS + 1 - col) if mirrored else col
        y = (ROWS + 1) - row
        return x, y

    # Board outline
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

    # 27 x 22 perfboard holes
    for c in range(1, COLS + 1):
        for r in range(1, ROWS + 1):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.22, facecolor="#d4af37", edgecolor="#78350f", linewidth=0.4, zorder=2))
            ax.add_patch(patches.Circle((px, py), 0.10, facecolor="#0f172a", edgecolor="none", zorder=3))

    # Column & row indices
    for c in range(1, COLS + 1):
        px, _ = xy(c, 1)
        ax.text(px, ROWS + 1.55, str(c), color="#cbd5e1", fontsize=7.5, ha="center", va="center", fontweight="bold")
        ax.text(px, -0.55, str(c), color="#64748b", fontsize=7.0, ha="center", va="center")
    for r in range(1, ROWS + 1):
        _, py = xy(1, r)
        ax.text(-0.55, py, f"R{r}", color="#cbd5e1", fontsize=7.5, ha="right", va="center", fontweight="bold")
        ax.text(COLS + 1.55, py, f"R{r}", color="#64748b", fontsize=7.0, ha="left", va="center")

    # ESP32 female headers outline (Cols 2..16, Rows 11 & 21)
    x_a, y_top = xy(2, 11)
    x_b, y_bot = xy(16, 21)
    x_left, x_right = min(x_a, x_b), max(x_a, x_b)
    ax.add_patch(patches.FancyBboxPatch(
        (x_left - 0.55, y_bot - 0.55), (x_right - x_left) + 1.1, (y_top - y_bot) + 1.1,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        facecolor="#111827", edgecolor="#38bdf8", linewidth=1.8, linestyle="--" if mirrored else "-", alpha=0.72, zorder=4
    ))

    # Draw both 15-pin female header bars
    for r in (11, 21):
        hx1, hy = xy(2, r)
        hx2, _ = xy(16, r)
        xl, xr = min(hx1, hx2), max(hx1, hx2)
        ax.add_patch(patches.Rectangle(
            (xl - 0.42, hy - 0.42), (xr - xl) + 0.84, 0.84,
            facecolor="#1f2937", edgecolor="#64748b", linewidth=1.0, zorder=5
        ))
        for c in range(2, 17):
            px, py = xy(c, r)
            ax.add_patch(patches.Circle((px, py), 0.25, facecolor="#334155", edgecolor="#94a3b8", linewidth=0.6, zorder=6))

    # USB side indicator
    usb_x = x_left - 1.25 if not mirrored else x_right + 1.25
    usb_y = (y_top + y_bot) / 2.0
    ax.text(usb_x, usb_y, "USB\nSIDE", color="#e2e8f0", fontsize=7.8, ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#334155", edgecolor="#94a3b8", linewidth=1.2), zorder=8)

    # Highlight DANGER adjacent pins: Col 2, R11 (VIN) and Col 2, R21 (3V3)
    for r, lbl in [(11, "VIN\n(NO!)"), (21, "3V3\n(NO!)")]:
        px, py = xy(2, r)
        ax.add_patch(patches.Circle((px, py), 0.36, facecolor="#dc2626", edgecolor="#ffffff", linewidth=1.3, zorder=10))
        dx = -1.0 if not mirrored else 1.0
        dy = -1.65 if r == 11 else 1.65
        ax.annotate(
            lbl, xy=(px, py), xytext=(px + dx * 0.2, py + dy),
            color="#fca5a5", fontsize=7.6, fontweight="bold", ha="center", va="center",
            arrowprops=dict(arrowstyle="->", color="#ef4444", lw=1.3),
            bbox=dict(boxstyle="round,pad=0.16", facecolor="#450a0a", edgecolor="#ef4444", lw=0.9), zorder=12
        )

    # Highlight ESP32 GND pins: Col 3, R11 and Col 3, R21 (and dashed hint at R20 for narrow clone)
    for r in (11, 21):
        px, py = xy(3, r)
        ax.add_patch(patches.Circle((px, py), 0.38, facecolor="#38bdf8", edgecolor="#ffffff", linewidth=1.6, zorder=11))

    # Draw Step #2 WIRES!
    # 1. Main Star GND Bus along Row R10 from Col 2 to Col 26
    gx1, gy = xy(2, 10)
    gx2, _ = xy(26, 10)
    ax.plot([gx1, gx2], [gy, gy], color="#f8fafc", linewidth=5.2, solid_capstyle="round", zorder=8)
    ax.plot([gx1, gx2], [gy, gy], color="#0284c7", linewidth=2.6, solid_capstyle="round", zorder=9)

    # Highlight tack-solder pads along Row R10
    for c in (2, 3, 5, 10, 15, 20, 23, 26):
        tx, ty = xy(c, 10)
        ax.add_patch(patches.Circle((tx, ty), 0.34, facecolor="#38bdf8", edgecolor="#ffffff", linewidth=1.3, zorder=10))

    # 2. Short 1-hole bridge: Col 3, R11 -> Col 3, R10
    b1x, b1y = xy(3, 11)
    b0x, b0y = xy(3, 10)
    ax.plot([b1x, b0x], [b1y, b0y], color="#facc15", linewidth=4.8, solid_capstyle="round", zorder=9)

    # 3. Insulated jumper wire underneath: Col 3, R21 -> Col 3, R10 (slight arc so it's unmistakable!)
    j2x, j2y = xy(3, 21)
    mid_col = 4.6  # route slightly inward over Col 4-5 cleanly away from Col 2!
    mx, my_mid = xy(mid_col, 16)
    m1x, m1y = xy(mid_col, 11.5)
    m2x, m2y = xy(mid_col, 20.0)
    ax.plot([j2x, m2x, m1x, b0x], [j2y, m2y, m1y, b0y],
            color="#0f172a", linewidth=5.5, solid_capstyle="round", zorder=8)
    ax.plot([j2x, m2x, m1x, b0x], [j2y, m2y, m1y, b0y],
            color="#22d3ee", linewidth=3.0, solid_capstyle="round", zorder=9)

    # Clear callout badges
    ax.annotate(
        "WIRE 1: Bare copper GND rail\nRow R10, Cols 2 -> 26\n(tack-solder blue dots)",
        xy=xy(14, 10), xytext=xy(14, 5.2),
        color="#f8fafc", fontsize=8.6, fontweight="bold", ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#38bdf8", lw=2.0),
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#0c4a6e", edgecolor="#38bdf8", lw=1.4), zorder=13
    )

    ax.annotate(
        "WIRE 2: 1-hole bridge\n(Col 3, R11 -> Col 3, R10)",
        xy=xy(3, 10.5), xytext=xy(10.5, 13.5),
        color="#fef08a", fontsize=8.2, fontweight="bold", ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#facc15", lw=1.8),
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#422006", edgecolor="#facc15", lw=1.3), zorder=13
    )

    ax.annotate(
        "WIRE 3: Insulated GND wire\n(Col 3, R21 -> Col 3, R10)\n(use R20 if narrow ESP32)",
        xy=xy(mid_col, 16.5), xytext=xy(11.5, 17.6),
        color="#cffafe", fontsize=8.2, fontweight="bold", ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color="#22d3ee", lw=1.8),
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#164e63", edgecolor="#22d3ee", lw=1.3), zorder=13
    )

    ax.set_title(title, color="#f8fafc" if not mirrored else "#fde047", fontsize=12.5, fontweight="bold", pad=16)
    ax.text(
        (COLS + 1) / 2.0, -1.7, subtitle,
        color="#cbd5e1" if not mirrored else "#fde047", fontsize=8.8, ha="center", va="center", fontweight="bold"
    )

    ax.set_xlim(-1.6, COLS + 2.6)
    ax.set_ylim(-2.4, ROWS + 2.4)
    ax.set_aspect("equal")
    ax.axis("off")


draw_board(
    ax_top, mirrored=False,
    title="TOP VIEW (Component Side — Headers Facing You)",
    subtitle="Cols 1 -> 27 left-to-right  |  USB end on LEFT  |  Use for reference only"
)
draw_board(
    ax_bot, mirrored=True,
    title="BOTTOM VIEW (SOLDER SIDE — Flip Board Left-to-Right!)",
    subtitle="Cols 27 -> 1 left-to-right  |  USB end is now on RIGHT  |  SOLDER EXACTLY LIKE THIS!"
)

fig.suptitle(
    "Group 3 — Step #2 Wiring Guide: Common Star GND Bus (Row R10) & ESP32 GND Pins (27 × 22 Perfboard)",
    color="#f8fafc", fontsize=15, fontweight="bold", y=0.98
)
plt.tight_layout(rect=[0, 0.01, 1, 0.94])
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
