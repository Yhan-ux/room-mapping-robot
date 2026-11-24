# Tool setup (per group)

Install what your group needs **before the lab**: the downloads are large. Every section ends with a check, so you know
it worked.

| Tool | Group 1 | Group 2 | Group 3 |
|---|---|---|---|
| Git + GitHub access | ✔ | ✔ | ✔ |
| Python 3 + packages | ✔ | ✔ | ✔ |
| ESP-IDF v6.1 | ✔ drive firmware | ✔ only to flash `can_stub` | ✔ robot node firmware |
| STM32CubeMX + STM32CubeIDE | | ✔ | |
| Mosquitto MQTT broker | | | ✔ (dashboard laptop) |
| Claude Code (optional) | ✔ | ✔ | ✔ |

## 1. Git and the repository (everyone)

1. Install **Git for Windows** from https://git-scm.com/download/win (defaults are fine; it also installs Git Bash and
   Git Credential Manager).
2. Make a free GitHub account if you have none, send your username to the repository owner (`Yhan-ux`), and accept the
   invitation e-mail.
3. In PowerShell:
   ```
   git config --global user.name  "Your Name"
   git config --global user.email "your-noreply@users.noreply.github.com"
   cd D:\
   git clone https://github.com/Yhan-ux/room-mapping-robot.git
   ```
   A browser window opens to sign in to GitHub the first time.

**Check:** `cd D:\room-mapping-robot` then `git status` prints `On branch main ... nothing to commit, working tree clean`.

Then read [`CONTRIBUTING.md`](../CONTRIBUTING.md) for the branch and PR workflow.

## 2. Python (everyone)

1. Install Python 3.12 or newer from https://www.python.org/downloads/. Tick **Add python.exe to PATH**.
2. Install the packages the course scripts use:
   ```
   python -m pip install pyserial numpy scipy matplotlib paho-mqtt
   ```

**Check:**
```
python .claude/skills/robot-contract/scripts/robot_can.py --selftest
python tools/mqtt_stub.py --show
```
The first ends with a pass message; the second prints one example of every MQTT payload.

Serial monitor for any board (replace COM5 with your port from Device Manager → *Ports (COM & LPT)*):
```
python -m serial.tools.miniterm COM5 115200
```
Quit with **Ctrl+]**.

## 3. ESP-IDF v6.1 (groups 1 and 3; group 2 only for `can_stub`)

The course requires **ESP-IDF v6.1** (not Arduino). Programming guide: https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32

1. Follow the guide's *Get Started* page for Windows. It installs ESP-IDF through the **ESP-IDF Installation Manager
   (EIM)**. Choose version **v6.1** and keep the default paths (on the group 2 laptop that gave
   `C:\esp\v6.1\esp-idf` for the framework and `C:\Espressif\tools` for the tools).
2. Open the **ESP-IDF PowerShell** shortcut EIM created, or activate in any PowerShell window:
   ```
   . C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1
   ```
   (Use the path EIM shows if yours differs.) Every `idf.py` command runs in such an activated PowerShell. Git Bash has no
   IDF environment.
3. USB driver: the DevKitC's USB-UART chip is a CP210x or CH340. If no new COM port appears in Device Manager when you
   plug the board in, install that chip's driver from its maker.

**Check** (builds and runs the sample program):
```
cd D:\
idf.py create-project idf_check
cd idf_check
idf.py set-target esp32
idf.py build
idf.py -p COM5 flash monitor
```
`idf.py build` ends with `Project build complete`. The monitor shows the boot log. Quit the monitor with **Ctrl+]**.

Settings worth knowing now (put them in your project's `sdkconfig.defaults` so they are visible in review and in the
CAO report): `CONFIG_FREERTOS_HZ=1000`, `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y`, `CONFIG_COMPILER_OPTIMIZATION_PERF=y`.
The defaults (100 Hz tick, 160 MHz, `-Og`) catch many people out. MQTT is a separate component since v6.0:
`idf.py add-dependency "espressif/mqtt"` (group 3).

### Flashing can_stub

Every group tests its subsystem alone against `can_stub` (SYS-5), the course's ESP-IDF program for a **spare ESP32 +
SN65HVD230 transceiver** that plays the other nodes on the CAN bus.

1. Get the `can_stub` project from the course files and copy it to a short path without spaces, e.g. `C:\work\can_stub`.
2. In an activated PowerShell:
   ```
   cd C:\work\can_stub
   idf.py set-target esp32
   idf.py build
   idf.py -p COMx flash monitor
   ```
3. Read the stub's source or README for its TWAI TX/RX pins. Wire the transceiver at **3.3 V**: ESP32 TX → D,
   ESP32 RX ← R, Rs (pin 8) to GND for full speed. CANH to CANH, CANL to CANL, and **join the grounds** of both boards.
4. A warning that `driver/twai.h` is deprecated is expected: the stub uses the legacy driver, which still works on v6.1.

**Check:** with your board on the bus, the stub's monitor prints the frames your board sends. Two-node bench bus: both
transceivers keep their 120 Ω resistor, and a multimeter reads about **60 Ω between CANH and CANL** with the power off.

## 4. STM32 tools (group 2)

1. **STM32CubeMX 6.18** (standalone) from https://www.st.com/en/development-tools/stm32cubemx.html, and
   **STM32CubeIDE 2.3** from https://www.st.com/en/development-tools/stm32cubeide.html (free ST account needed).
   CubeIDE 2.x no longer contains CubeMX, which is why both are installed.
2. Plug in the Nucleo once and let CubeIDE update the ST-LINK firmware when it asks.
3. Import the project (do **not** copy it into the workspace):
   *File → Import → General → Existing Projects into Workspace → Next → Select root directory →*
   `D:\room-mapping-robot\group2-lidar\lidar_f446` → untick **Copy projects into workspace** → Finish.

**Check:** *Project → Build Project* ends with `0 errors, 0 warnings`. The full walkthrough is
[`group2-lidar/CUBEMX_SETUP.md`](../group2-lidar/CUBEMX_SETUP.md).

If you had imported the project from an older folder (such as `D:\project1.2\lidar_f446`), right-click it in the
Project Explorer → *Delete* → leave **"Delete project contents on disk" unticked** → OK, then import it again from the
repository folder.

## 5. Mosquitto (group 3, on the dashboard laptop)

1. Install Mosquitto 2.x from https://mosquitto.org/download/ (Windows 64-bit installer).
2. Since 2.0, Mosquitto accepts only `localhost` unless told otherwise, so the robot node could not connect. Run it with
   the project's config, from the repository root:
   ```
   & "C:\Program Files\mosquitto\mosquitto.exe" -c ".claude\skills\power-node-dashboard\assets\mosquitto-robot.conf" -v
   ```
   If the *Mosquitto Broker* Windows service is already running, it holds port 1883: stop it first (`Stop-Service mosquitto`
   in an administrator PowerShell).
3. Allow the robot in through Windows Firewall (administrator PowerShell, once):
   ```
   New-NetFirewallRule -DisplayName "MQTT 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow -Profile Private,Public
   ```

**Check:** find the laptop's Wi-Fi IPv4 address with `ipconfig`, then in a second window
`python tools/mqtt_stub.py --host <that IP> --play robot`. A third window running
`& "C:\Program Files\mosquitto\mosquitto_sub.exe" -h <that IP> -t "robot/#" -v` shows the stub's messages.
Using the IP (not `localhost`) proves other devices can connect. For the demo use a phone hotspot or travel router:
many school and guest networks block devices from reaching each other.

## 6. Claude Code (optional)

Install it from https://code.claude.com/docs, then start it **in the repository root** (`cd D:\room-mapping-robot`,
then `claude`). It reads `CLAUDE.md` and the skills in `.claude/skills/`. Start by telling it your group, for example
*"I'm in group 3. Walk me through setting up the robot node's MQTT connection."*
