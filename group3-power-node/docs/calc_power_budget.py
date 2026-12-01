"""Group 3 SYS-10 power budget, fuse/buck sizing, and PWR-8 battery life calculator.

Plug in the measured/agreed numbers from Groups 1, 2, and 3 once available:

    python docs/calc_power_budget.py \\
        --motor-stall-a 2.5 --motor-run-a 0.6 \\
        --drive-esp-ma 150 --lidar-ma 600 --nucleo-ma 120 --robot-node-ma 200 \\
        --cell-mah 2600 --parallel 1
"""

import argparse


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--motor-stall-a", type=float, default=2.0, help="Stall current PER motor (A) from Group 1")
    ap.add_argument("--motor-run-a", type=float, default=0.5, help="Cruise current PER motor at 200 mm/s (A) from Group 1")
    ap.add_argument("--drive-esp-ma", type=float, default=150.0, help="Group 1 drive ESP32 + encoders current on 5V rail (mA)")
    ap.add_argument("--lidar-ma", type=float, default=600.0, help="Group 2 lidar spinning current on 5V rail (mA)")
    ap.add_argument("--nucleo-ma", type=float, default=120.0, help="Group 2 Nucleo F446 current on 5V rail (mA)")
    ap.add_argument("--robot-node-ma", type=float, default=220.0, help="Group 3 robot node ESP32 (Wi-Fi on) current on 5V rail (mA)")
    ap.add_argument("--buck-eff", type=float, default=0.88, help="5 V buck converter efficiency (default 0.88)")
    ap.add_argument("--v-nom", type=float, default=11.1, help="3S pack nominal voltage (V)")
    ap.add_argument("--cell-mah", type=float, default=2500.0, help="Single 18650 cell capacity (mAh)")
    ap.add_argument("--usable-frac", type=float, default=0.82, help="Usable capacity fraction from 4.2 V to 3.5 V/cell (low)")
    ap.add_argument("--parallel", type=int, default=1, help="Parallel count (1 for 3S1P, 2 for 3S2P)")
    a = ap.parse_args()

    # 5 V rail load (PWR-6 test current)
    rail5_a = (a.drive_esp_ma + a.lidar_ma + a.nucleo_ma + a.robot_node_ma) / 1000.0
    rail5_w = rail5_a * 5.0
    buck_in_a = rail5_w / (a.v_nom * a.buck_eff)

    # Pack current (normal driving vs peak dual-motor stall)
    pack_run_a = 2.0 * a.motor_run_a + buck_in_a
    pack_peak_a = 2.0 * a.motor_stall_a + buck_in_a

    # Battery life (PWR-8): full (12.6 V) to low (10.5 V)
    usable_mah = a.cell_mah * a.parallel * a.usable_frac
    life_hours = usable_mah / (pack_run_a * 1000.0)
    life_min = life_hours * 60.0

    # Recommended ratings with engineering margin
    rec_buck_a = max(3.0, rail5_a * 1.5)
    rec_fuse_a = max(pack_run_a * 2.0, pack_peak_a * 1.25)

    print("=== Group 3 Power Budget (SYS-10, PWR-1, PWR-6, PWR-8) ===")
    print(f"5 V rail loads : drive={a.drive_esp_ma:.0f} + lidar={a.lidar_ma:.0f} + "
          f"nucleo={a.nucleo_ma:.0f} + node={a.robot_node_ma:.0f} mA")
    print(f"Total 5 V load : {rail5_a:.2f} A ({rail5_w:.2f} W)  <-- PWR-6 test load")
    print(f"Buck input draw: {buck_in_a:.2f} A at {a.v_nom:.1f} V (eff {a.buck_eff*100:.0f}%)")
    print(f"Pack cruise I  : {pack_run_a:.2f} A (2 x {a.motor_run_a:.2f} A motors + rail)")
    print(f"Pack peak I    : {pack_peak_a:.2f} A (2 x {a.motor_stall_a:.2f} A stall + rail)")
    print(f"Recommended    : Buck >= {rec_buck_a:.1f} A | Fuse ~ {rec_fuse_a:.1f} A (below BMS & wire limit)")
    print(f"Pack config    : 3S{a.parallel}P, {a.cell_mah:.0f} mAh/cell, usable ({a.usable_frac*100:.0f}% to 3.5V/cell) = {usable_mah:.0f} mAh")
    print(f"Predicted life : {life_hours:.2f} h ({life_min:.0f} min) at {pack_run_a:.2f} A cruise (PWR-8)")


if __name__ == "__main__":
    main()
