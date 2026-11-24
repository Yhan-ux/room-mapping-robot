# Archived skills (not loaded by Claude Code)

The project's skills were tailored to **group 2 (Lidar and Measurement)** on 2026-11-23.
These are the parts written for the other groups, kept in case they are needed again:

- `drive-odometry/`: group 1 (drive ESP32, TB6612FNG, encoders, PID, odometry)
- `power-node-dashboard/`: group 3 (pack, 5 V rail, robot node, Mosquitto, dashboard)
- `robot-dsp-all-groups/`, `robot-cao-all-groups/`, `robot-deliverables-all-groups/`: the
  all-groups versions of the shared skills. They include DSP-D/DSP-P filter design tools
  (`design_decimator.py`, `compare_board.py`, `spectrum.py`) and the CAO-D/CAO-P procedures.

To restore one, move its folder back into `.claude/skills/`. For the `-all-groups` copies, rename the
folder to match the `name:` in its SKILL.md and replace the group-2 version.
