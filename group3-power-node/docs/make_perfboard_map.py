"""Generate a crisp, color-coded 6x8 cm (28x20 hole) perfboard placement & 30-pin ESP32 pinout guide."""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT = Path(__file__).resolve().parent / "perfboard-27x22-esp32-30pin.png"

COLS, ROWS = 27, 22  # User's exact 6x8 cm perfboard: 27 holes along 8 cm, 22 holes along 6 cm

fig, ax = plt.subplots(figsize=(16, 12.0), dpi=180)
fig.patch.set_facecolor("#0f172a")
ax.set_facecolor("#0f172a")

# Board outline (green perfboard)
board = patches.FancyBboxPatch(
    (0.0, 0.0), COLS + 1.0, ROWS + 1.0,
    boxstyle="round,pad=0.3,rounding_size=0.4",
    facecolor="#14532d", edgecolor="#86efac", linewidth=2.5, zorder=1
)
ax.add_patch(board)

# 4 corner mounting holes
for mx, my in [(0.4, 0.4), (COLS + 0.6, 0.4), (0.4, ROWS + 0.6), (COLS + 0.6, ROWS + 0.6)]:
    ax.add_patch(patches.Circle((mx, my), 0.45, facecolor="#0f172a", edgecolor="#d4af37", linewidth=1.6, zorder=2))

# Draw 28 x 20 perfboard holes (Row 1 at TOP -> y = ROWS, Row 20 at BOTTOM -> y = 1)
def xy(col, row):
    return col, (ROWS + 1) - row

for c in range(1, COLS + 1):
    for r in range(1, ROWS + 1):
        px, py = xy(c, r)
        ax.add_patch(patches.Circle((px, py), 0.24, facecolor="#d4af37", edgecolor="#78350f", linewidth=0.5, zorder=2))
        ax.add_patch(patches.Circle((px, py), 0.11, facecolor="#0f172a", edgecolor="none", zorder=3))

# Column & Row numbers along border
for c in range(1, COLS + 1):
    ax.text(c, ROWS + 1.55, str(c), color="#cbd5e1", fontsize=8.5, ha="center", va="center", fontweight="bold")
    ax.text(c, -0.55, str(c), color="#64748b", fontsize=7.5, ha="center", va="center")
for r in range(1, ROWS + 1):
    _, py = xy(1, r)
    ax.text(-0.55, py, f"R{r}", color="#cbd5e1", fontsize=8.5, ha="right", va="center", fontweight="bold")
    ax.text(COLS + 1.55, py, f"R{r}", color="#64748b", fontsize=7.5, ha="left", va="center")

# -------------------------------------------------------------------------
# FUTURE COMPONENT ZONES (Dashed outlines so user sees full 6x8 cm plan)
# -------------------------------------------------------------------------
def zone_box(c1, r1, c2, r2, label, sublabel, edge="#94a3b8", fill="#1e293b", alpha=0.55):
    x1, y_top = xy(c1, r1)
    x2, y_bot = xy(c2, r2)
    rect = patches.FancyBboxPatch(
        (x1 - 0.42, y_bot - 0.42), (x2 - x1) + 0.84, (y_top - y_bot) + 0.84,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        facecolor=fill, edgecolor=edge, linewidth=1.6, linestyle="--", alpha=alpha, zorder=4
    )
    ax.add_patch(rect)
    cx = (x1 + x2) / 2.0
    cy = (y_top + y_bot) / 2.0
    ax.text(cx, cy + 0.45, label, color="#f8fafc", fontsize=10, ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="#0f172a", edgecolor="none", alpha=0.78), zorder=6)
    ax.text(cx, cy - 0.65, sublabel, color="#e2e8f0", fontsize=8.2, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.16", facecolor="#0f172a", edgecolor="none", alpha=0.75), zorder=6)

# Top row: 2S IN, LM2596, 5V OUT
zone_box(1, 1, 3, 8, "2S IN", "8.4V\n+ C8", edge="#fb923c", fill="#431407", alpha=0.55)
zone_box(5, 1, 20, 8, "LM2596 Buck (43x21mm)", "IN+ / IN- (left)   -->   OUT+ 5.05V / OUT- (right)", edge="#38bdf8", fill="#0c4a6e", alpha=0.50)
zone_box(22, 1, 27, 8, "5V OUT + C6", "J4 (G1)  &  J5 (G2)", edge="#f87171", fill="#450a0a", alpha=0.50)

# Right side of ESP32: ADC Dividers, Stop, 4-pin CAN
zone_box(18, 11, 27, 13, "STEP 3: Pack ADC (R1/R2)", "100k / (10k+10k) -> D34", edge="#facc15", fill="#422006", alpha=0.55)
zone_box(18, 14, 27, 16, "STEP 3: 5V ADC (R3/R4)", "(10k+2k) / 10k -> D35", edge="#a78bfa", fill="#2e1065", alpha=0.55)
zone_box(22, 17, 27, 19, "SW2 + R7", "Stop + 10k\n-> D27", edge="#f472b6", fill="#500724", alpha=0.55)
zone_box(18, 20, 27, 22, "4-Pin Header -> Off-Board WCMCU-230", "3V3 | GND | D21(CTX) | D22(CRX) [120R on-mod]", edge="#2dd4bf", fill="#134e4a", alpha=0.60)

# Star GND bus line along Row 10 (leaving Row 9 open below LM2596, and Row 22 free below ESP32!)
gx1, gy = xy(1, 10)
gx2, _ = xy(27, 10)
ax.plot([gx1, gx2], [gy, gy], color="#94a3b8", linewidth=3.2, linestyle=":", zorder=5)
ax.text(14.0, gy + 0.02, "ROW 10: COMMON STAR GND BUS (Row 9 open below LM2596; Row 22 open below ESP32)",
        color="#e2e8f0", fontsize=8.3, ha="center", va="center", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="#1e293b", edgecolor="#94a3b8", linewidth=1.0), zorder=7)

# -------------------------------------------------------------------------
# COMPONENT #1 (HIGHLIGHTED!): 30-PIN ESP32 (15 PINS PER SIDE)
# Top Header: Row 11, Cols 2..16  |  Bottom Header: Row 21, Cols 2..16
# (Note: If narrow 0.9" clone -> Row 20 instead of Row 21!)
# -------------------------------------------------------------------------
ex1, ey_top = xy(2, 11)
ex2, ey_bot = xy(16, 21)

# ESP32 PCB body
esp_body = patches.FancyBboxPatch(
    (ex1 - 0.7, ey_bot - 0.55), (ex2 - ex1) + 1.4, (ey_top - ey_bot) + 1.1,
    boxstyle="round,pad=0.05,rounding_size=0.3",
    facecolor="#111827", edgecolor="#38bdf8", linewidth=2.8, alpha=0.92, zorder=8
)
ax.add_patch(esp_body)

# Micro-USB port on LEFT edge (Cols 1-2, centered vertically)
usb_y = (ey_top + ey_bot) / 2.0
usb = patches.FancyBboxPatch(
    (ex1 - 1.55, usb_y - 1.5), 1.35, 3.0,
    boxstyle="round,pad=0.05,rounding_size=0.15",
    facecolor="#94a3b8", edgecolor="#f8fafc", linewidth=1.5, zorder=9
)
ax.add_patch(usb)
ax.text(ex1 - 0.88, usb_y, "USB\nLEFT", color="#0f172a", fontsize=8, ha="center", va="center", fontweight="bold", zorder=10)

# WROOM-32 Metal Shield + Antenna on RIGHT side of ESP32 (clean vertical clearance from pin labels!)
shield = patches.Rectangle((ex2 - 4.3, usb_y - 2.1), 3.2, 4.2, facecolor="#cbd5e1", edgecolor="#475569", linewidth=1.2, zorder=9)
ax.add_patch(shield)
ax.text(ex2 - 2.7, usb_y, "ESP32\nWROOM\n(30-pin)", color="#0f172a", fontsize=8.0, ha="center", va="center", fontweight="bold", zorder=10)
ant = patches.Rectangle((ex2 - 1.1, usb_y - 2.1), 1.4, 4.2, facecolor="#1e293b", edgecolor="#eab308", linewidth=1.2, zorder=9)
ax.add_patch(ant)
ax.text(ex2 - 0.4, usb_y, "ANT", color="#fde047", fontsize=7.5, ha="center", va="center", fontweight="bold", rotation=90, zorder=10)

# Center instruction inside ESP32 body (cleanly between USB and WROOM shield)
ax.text(6.6, usb_y + 1.15, "COMPONENT #1: 2x 15-PIN FEMALE HEADERS",
        color="#38bdf8", fontsize=8.4, ha="center", va="center", fontweight="bold", zorder=10)
ax.text(6.6, usb_y + 0.15, "Top: Row 11 (Cols 2..16) | Bot: Row 21 (Cols 2..16)",
        color="#f8fafc", fontsize=7.8, ha="center", va="center", zorder=10)
ax.text(6.6, usb_y - 0.80, "Plug headers onto ESP32 first! (Narrow clone -> R20)",
        color="#fde047", fontsize=7.3, ha="center", va="center", zorder=10)
ax.text(6.6, usb_y - 1.70, "Wire ONLY the 9 colored pins; leave gray pins open",
        color="#cbd5e1", fontsize=7.3, ha="center", va="center", zorder=10)

# Exact 30-pin DOIT ESP32 DevKit V1 pinout (rotated 90 deg CW: USB left, Antenna right)
# Top row (Row 10, Cols 2..16 = Pin 15 down to Pin 1 of left side):
top_pins = [
    (2,  "VIN",  "5V IN\n(via JP1)", "#ef4444"),  # Red
    (3,  "GND",  "GND",              "#94a3b8"),  # Gray-white (active GND!)
    (4,  "D13",  None, None),
    (5,  "D12",  None, None),
    (6,  "D14",  None, None),
    (7,  "D27",  "STOP\nBTN",        "#f472b6"),  # Pink
    (8,  "D26",  None, None),
    (9,  "D25",  None, None),                     # LED omitted -> open
    (10, "D33",  None, None),
    (11, "D32",  None, None),
    (12, "D35",  "5V\nADC",          "#a78bfa"),  # Purple
    (13, "D34",  "PACK\nADC",        "#facc15"),  # Yellow
    (14, "VN",   None, None),
    (15, "VP",   None, None),
    (16, "EN",   None, None),
]

# Bottom row (Row 20, Cols 2..16 = Pin 15 down to Pin 1 of right side):
bot_pins = [
    (2,  "3V3",  "3.3V\nOUT",        "#fb923c"),  # Orange
    (3,  "GND",  "GND",              "#94a3b8"),  # Active GND
    (4,  "D15",  None, None),
    (5,  "D2",   None, None),
    (6,  "D4",   None, None),
    (7,  "RX2",  None, None),
    (8,  "TX2",  None, None),
    (9,  "D5",   None, None),
    (10, "D18",  None, None),
    (11, "D19",  None, None),
    (12, "D21",  "CAN\nTX",          "#2dd4bf"),  # Teal
    (13, "RX0",  None, None),
    (14, "TX0",  None, None),
    (15, "D22",  "CAN\nRX",          "#38bdf8"),  # Sky
    (16, "D23",  None, None),
]

# Draw Top Row pins (Row 11)
for col, name, func, color in top_pins:
    px, py = xy(col, 11)
    active = func is not None
    fc = color if active else "#334155"
    ec = "#ffffff" if active else "#64748b"
    r_pad = 0.38 if active else 0.27
    ax.add_patch(patches.Circle((px, py), r_pad, facecolor=fc, edgecolor=ec, linewidth=1.4 if active else 0.7, zorder=11))
    # Printed pin label just inside ESP32 body
    ax.text(px, py - 0.85, name, color="#ffffff" if active else "#64748b",
            fontsize=7.3 if active else 6.4, ha="center", va="center",
            fontweight="bold" if active else "normal", rotation=90, zorder=12)
    if active:
        ax.text(px, py - 2.15, func, color=color, fontsize=7.0, ha="center", va="center", fontweight="bold", zorder=12)

# Draw Bottom Row pins (Row 21)
for col, name, func, color in bot_pins:
    px, py = xy(col, 21)
    active = func is not None
    fc = color if active else "#334155"
    ec = "#ffffff" if active else "#64748b"
    r_pad = 0.38 if active else 0.27
    ax.add_patch(patches.Circle((px, py), r_pad, facecolor=fc, edgecolor=ec, linewidth=1.4 if active else 0.7, zorder=11))
    ax.text(px, py + 0.85, name, color="#ffffff" if active else "#64748b",
            fontsize=7.3 if active else 6.4, ha="center", va="center",
            fontweight="bold" if active else "normal", rotation=90, zorder=12)
    if active:
        ax.text(px, py + 2.15, func, color=color, fontsize=7.0, ha="center", va="center", fontweight="bold", zorder=12)

# Title & Legend Footer
ax.set_title(
    "Group 3 — 6 × 8 cm Perfboard Map (27 × 22 Holes) — Component #1: 30-Pin ESP32 Placement (TOP VIEW)",
    color="#f8fafc", fontsize=14, fontweight="bold", pad=22
)
ax.text(
    14.0, -1.65,
    "TOP VIEW (looking down at component side — flip left-to-right when soldering underneath!)   |   "
    "Always verify pin text printed on YOUR 30-pin ESP32 before wiring!",
    color="#fde047", fontsize=9.8, ha="center", va="center", fontweight="bold"
)

ax.set_xlim(-1.5, COLS + 2.5)
ax.set_ylim(-2.3, ROWS + 2.3)
ax.set_aspect("equal")
ax.axis("off")

plt.tight_layout()
plt.savefig(OUT, dpi=180, facecolor=fig.get_facecolor())
print(f"[PASS] Saved {OUT}")
