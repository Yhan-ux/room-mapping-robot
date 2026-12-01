# Group 1 Drive Node (`drive_node`)

ESP-IDF v6.x firmware for Group 1's ESP32-DevKitC V4 drive controller, matched to Group 3's `robot_node` CAN contract (`robot_can.h`, 500 kbit/s).

## Hardware Pinout (`../docs/group1_drive.pdf` + GPIO 26/27 swap)

| Signal | GPIO | Notes |
|---|---|---|
| `PWMA` (Left PWM) | `25` | 20 kHz LEDC 10-bit |
| `AIN1` (Left Dir 1) | **`27`** | Swapped with GPIO 26 per Group 1 hardware |
| `AIN2` (Left Dir 2) | **`26`** | Swapped with GPIO 27 per Group 1 hardware |
| `PWMB` (Right PWM) | `32` | 20 kHz LEDC 10-bit |
| `BIN1` (Right Dir 1) | `33` | |
| `BIN2` (Right Dir 2) | `14` | |
| `STBY` | `4` | Held LOW at boot & on `STOP` (set `-1` if hardwired HIGH) |
| Left Encoder `C1` / `C2` | `18` / `19` | PCNT 4x quadrature, internal pull-ups + 1 µs glitch filter |
| Right Encoder `C1` / `C2` | `16` / `17` | PCNT 4x quadrature, internal pull-ups + 1 µs glitch filter |
| `TWAI TX` (`D`) / `RX` (`R`) | `21` / `22` | 500 kbit/s CAN via `SN65HVD230` (`Rs` → `GND`) |

All pins, polarity invert flags, chassis geometry, and PID gains are editable in `idf.py menuconfig` → **Group 1 Drive Node Configuration**.

## CAN Contract (with Group 3 `robot_node`)

- **RX `0x010` (`STOP`)**: Immediately pulls `STBY` LOW, zeroes PWM, and latches `RC_ODOM_STOPPED (3)`. Modes `1..3` are ignored until `DRIVE_CMD` with `mode = 0 (HOLD)` arrives.
- **RX `0x100` (`DRIVE_CMD`)**: Expected every 100 ms from Group 3 (`mode 0` hold, `mode 1` left/right mm/s, `mode 2` straight move mm, `mode 3` turn deg). Watchdog disables motors if silent for 500 ms.
- **TX `0x180` (`ODOM`)**: Sent every **50 ms (20 Hz)** with `x_mm`, `y_mm`, `heading_cdeg`, `state`, and `cmd_seq`.
- Group 2's 120-frame LIDAR scan bursts (`0x380`) are ignored in the TWAI RX ISR so they never flood Group 1's RX queue.

## Build, Flash, and Bench Verification

```powershell
cd C:\Users\KenCarlKate\Documents\room-mapping-robot\group1-drive\drive_node
idf.py set-target esp32
idf.py menuconfig   # verify wheel diameter, track width, counts/rev, polarity
idf.py build
idf.py -p COMx flash monitor
```

### Quick Bench Bring-Up Checklist (Wheels Off Ground First!)
1. **Verify `ODOM` on Group 3**: Power both ESP32s on the terminated (~60 Ω) CAN bus. Group 3 should mark Drive **online** immediately.
2. **Verify encoder signs & CPR**: Spin each wheel forward **1 full turn by hand** and read `cnt=(L,R)` in the 1 Hz serial log. Both counts should increase positively; if one is negative, toggle `DRIVE_INVERT_LEFT_ENC` or `DRIVE_INVERT_RIGHT_ENC` in `menuconfig`. Record the exact counts per revolution into `DRIVE_ENC_COUNTS_PER_WHEEL_REV`.
3. **Verify motor directions**: Switch Group 3 to `manual` and send a low forward speed (e.g., `100 mm/s` on both wheels). Both wheels should spin forward and match encoder sign; if one spins backward, toggle `DRIVE_INVERT_LEFT_MOTOR` or `DRIVE_INVERT_RIGHT_MOTOR` in `menuconfig`.
4. **Verify `STOP` latch**: Press Group 3's stop button while driving — motors must cut off immediately and `state=STOP` must stay latched until Group 3 sends `DRIVE_CMD mode 0`.

## Standalone USB Bench Commands (No Group 3 / CAN Needed)

Type any of these directly into the VS Code ESP-IDF serial monitor (115200 baud) to test Group 1 completely standalone:

| Command | Effect |
|---|---|
| `speed <L> <R> [sec]` | Run left/right wheels in mm/s (auto-holds after `sec`, default 5 s; `0` = until `hold`/`stop`) |
| `move <mm> [speed]` | Closed-loop straight move (signed mm, optional max mm/s) |
| `turn <deg> [speed]` | Closed-loop in-place turn (`+CCW` degrees, optional max mm/s) |
| `hold` | Zero speed and release a `STOP` latch |
| `stop` | Immediate `STOP` latch (`STBY` pulled LOW) |
| `zero` | Reset odometry pose and encoder counts to 0 |
| `status` | Print immediate state, CAN link status, pose, velocity, and encoder counts |
| `help` | Show command summary |

*(Whenever a real CAN `STOP` or `DRIVE_CMD` arrives from Group 3, CAN automatically takes priority and cancels bench mode.)*

