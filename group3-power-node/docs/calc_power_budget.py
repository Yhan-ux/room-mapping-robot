"""Group 3 SYS-10 power budget, fuse/buck sizing, and PWR-8 battery life calculator.

Default mode matches Group 3's Rev 2.0 split-power architecture:
  - Pack 1 (3S 18650, 12.6 V max): Group 1 motors (TB6612FNG VM) + Pack ADC divider
  - Pack 2 (2S 18650,  8.4 V max): Low-dropout 5 V buck (U2) -> all 3 boards + LDS02RR lidar

Pass --single-pack to compare against a single 3S pack feeding both motors and the 5 V buck.

Usage:
    python docs/calc_power_budget.py \\
        --motor-stall-a 2.0 --motor-run-a 0.5 \\
        --drive-esp-ma 155 --lidar-ma 600 --nucleo-ma 135 --robot-node-ma 240 \\
        --cell-mah 2500
"""

import argparse


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--single-pack", action="store_true",
                    help="Compute single 3S pack feeding both motors and 5 V buck (default: split 3S motors + 2S 5 V)")
    ap.add_argument("--motor-stall-a", type=float, default=2.0, help="Stall current PER motor (A) from Group 1")
    ap.add_argument("--motor-run-a", type=float, default=0.5, help="Cruise current PER motor at 200 mm/s (A) from Group 1")
    ap.add_argument("--drive-esp-ma", type=float, default=155.0, help="Group 1 drive ESP32 + encoders + CAN on 5V rail (mA)")
    ap.add_argument("--lidar-ma", type=float, default=600.0, help="Group 2 lidar spinning avg current on 5V rail (mA)")
    ap.add_argument("--lidar-peak-ma", type=float, default=1000.0, help="Group 2 lidar peak/spin-up current on 5V rail (mA)")
    ap.add_argument("--nucleo-ma", type=float, default=135.0, help="Group 2 Nucleo F446 + CAN current on 5V rail (mA)")
    ap.add_argument("--robot-node-ma", type=float, default=240.0, help="Group 3 robot node ESP32 (Wi-Fi on) + CAN on 5V rail (mA)")
    ap.add_argument("--buck-eff", type=float, default=0.88, help="5 V buck converter efficiency (default 0.88)")
    ap.add_argument("--v-nom-3s", type=float, default=11.1, help="3S pack nominal voltage (V)")
    ap.add_argument("--v-nom-2s", type=float, default=7.4, help="2S pack nominal voltage (V)")
    ap.add_argument("--cell-mah", type=float, default=2500.0, help="Single 18650 cell capacity (mAh)")
    ap.add_argument("--usable-frac", type=float, default=0.82, help="Usable capacity fraction from 4.2 V to 3.5 V/cell (low)")
    ap.add_argument("--parallel-3s", type=int, default=1, help="Parallel count for 3S pack (1=3S1P, 2=3S2P)")
    ap.add_argument("--parallel-2s", type=int, default=1, help="Parallel count for 2S pack (1=2S1P, 2=2S2P)")
    a = ap.parse_args()

    # 5 V rail load (PWR-6 test current)
    rail5_avg_a = (a.drive_esp_ma + a.lidar_ma + a.nucleo_ma + a.robot_node_ma) / 1000.0
    rail5_peak_a = (a.drive_esp_ma + a.lidar_peak_ma + a.nucleo_ma + a.robot_node_ma + 350.0) / 1000.0
    rail5_avg_w = rail5_avg_a * 5.0
    rail5_peak_w = rail5_peak_a * 5.0
    rec_buck_a = max(3.0, rail5_peak_a * 1.4)

    usable_3s_mah = a.cell_mah * a.parallel_3s * a.usable_frac
    usable_2s_mah = a.cell_mah * a.parallel_2s * a.usable_frac

    if a.single_pack:
        buck_in_a = rail5_avg_w / (a.v_nom_3s * a.buck_eff)
        pack_run_a = 2.0 * a.motor_run_a + buck_in_a
        pack_peak_a = 2.0 * a.motor_stall_a + (rail5_peak_w / (a.v_nom_3s * a.buck_eff))
        life_h = usable_3s_mah / (pack_run_a * 1000.0)
        rec_f1_a = max(pack_run_a * 2.0, pack_peak_a * 1.25)

        print("=== Group 3 Power Budget — Single 3S Pack Mode (SYS-10, PWR-1, PWR-6, PWR-8) ===")
        print(f"5 V rail avg   : {rail5_avg_a:.2f} A ({rail5_avg_w:.2f} W) | peak ~ {rail5_peak_a:.2f} A ({rail5_peak_w:.2f} W)")
        print(f"Buck input (3S): {buck_in_a:.2f} A avg at {a.v_nom_3s:.1f} V (eff {a.buck_eff*100:.0f}%)")
        print(f"Pack cruise I  : {pack_run_a:.2f} A | peak dual-stall I : {pack_peak_a:.2f} A")
        print(f"Recommended    : Buck >= {rec_buck_a:.1f} A | F1 Fuse ~ {rec_f1_a:.1f} A")
        print(f"Predicted life : {life_h:.2f} h ({life_h*60:.0f} min) on 3S{a.parallel_3s}P ({usable_3s_mah:.0f} mAh usable)")
        return

    # Split-power mode (Rev 2.0): Pack 1 = 3S motors, Pack 2 = 2S -> low-dropout 5 V buck
    mot_run_a = 2.0 * a.motor_run_a
    mot_peak_a = 2.0 * a.motor_stall_a
    rec_f1_a = max(mot_run_a * 2.0, mot_peak_a * 1.25)
    life_3s_h = usable_3s_mah / (mot_run_a * 1000.0)

    buck_2s_avg_a = rail5_avg_w / (a.v_nom_2s * a.buck_eff)
    buck_2s_peak_a = rail5_peak_w / (6.6 * a.buck_eff)  # worst-case low 2S pack (3.3 V/cell)
    rec_f2_a = max(3.0, buck_2s_peak_a * 1.5)
    life_2s_h = usable_2s_mah / (buck_2s_avg_a * 1000.0)

    lim_h = min(life_3s_h, life_2s_h)

    print("=== Group 3 Split-Power Budget — Rev 2.0 (3S Motors + 2S 5 V Rail) ===")
    print(f"5 V rail loads : G1={a.drive_esp_ma:.0f} + Lidar={a.lidar_ma:.0f} (pk {a.lidar_peak_ma:.0f}) + "
          f"Nucleo={a.nucleo_ma:.0f} + G3={a.robot_node_ma:.0f} mA")
    print(f"Total 5 V load : {rail5_avg_a:.2f} A avg ({rail5_avg_w:.2f} W) | {rail5_peak_a:.2f} A peak ({rail5_peak_w:.2f} W)  <-- PWR-6")
    print("")
    print(f"[Pack 1: 3S{a.parallel_3s}P Motors Only — 12.6 V max, {usable_3s_mah:.0f} mAh usable]")
    print(f"  Motor cruise : {mot_run_a:.2f} A ({mot_run_a * a.v_nom_3s:.1f} W) | Dual stall : {mot_peak_a:.2f} A")
    print(f"  F1 Motor Fuse: ~ {rec_f1_a:.1f} A (below BMS & 16-18 AWG wire limit)")
    print(f"  3S Runtime   : {life_3s_h:.2f} h ({life_3s_h*60:.0f} min)")
    print("")
    print(f"[Pack 2: 2S{a.parallel_2s}P Logic & Lidar — 8.4 V max -> Low-Dropout 5 V Buck, {usable_2s_mah:.0f} mAh usable]")
    print(f"  2S buck draw : {buck_2s_avg_a:.2f} A avg at {a.v_nom_2s:.1f} V | {buck_2s_peak_a:.2f} A peak at 6.6 V")
    print(f"  F2 Logic Fuse: ~ {rec_f2_a:.1f} A (5 A fuse recommended) | U2 Buck >= {rec_buck_a:.1f} A (VIN_min <= 6.5 V)")
    print(f"  2S Runtime   : {life_2s_h:.2f} h ({life_2s_h*60:.0f} min)")
    print("")
    print(f"Limiting Robot Battery Life (PWR-8): {lim_h:.2f} h ({lim_h*60:.0f} min)")


if __name__ == "__main__":
    main()
