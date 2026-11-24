---
name: esp32-idf
description: ESP-IDF v6.1 on the ESP32 DevKitC (ESP32-WROOM-32) boards of the room-mapping robot. Group 1 (drive) and group 3 (robot node) write their firmware with it, and every group builds, flashes and wires the course's can_stub bench tester on a spare ESP32. Covers the toolchain on this Windows machine, safe GPIOs, ESP-IDF FreeRTOS traps (tick rate, cores, FPU in ISRs, double precision), and the v6.1 drivers — TWAI/CAN with an SN65HVD230, PCNT, LEDC/MCPWM, gptimer, ADC, Wi-Fi + esp-mqtt, cycle counting. Use this skill whenever building, flashing or debugging ESP32 code for this project — can_stub, idf.py errors, COM port or monitor problems, "twai.h is deprecated", "mqtt_client.h not found", a watchdog reset, choosing pins — even if the user only says "the ESP" or "the stub board".
---

# ESP32 firmware (ESP-IDF v6.1)

Two boards run ESP-IDF FreeRTOS: the **drive** (group 1: PID, encoders, odometry) and the
**robot node** (group 3: modes, stop button, battery ADC, MQTT link). Both have a TWAI controller
wired to an SN65HVD230 transceiver. The course mandates ESP-IDF v6.1 (no Arduino) and
FreeRTOS with at least two tasks of stated priority and deadline (SYS-1).

**Every group tests against `can_stub`** (SYS-5), and group 2 uses an ESP32 for nothing else.
**`can_stub`** is the course's ESP-IDF bench tester that plays the other nodes on the CAN bus:
1. Get the `can_stub` project from the course and copy it to a short path without spaces (e.g. `C:\work\can_stub`).
   Long or spaced paths break some IDF tools on Windows.
2. In PowerShell: `. C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1; cd C:\work\can_stub; idf.py set-target esp32; idf.py build`
3. `idf.py -p COMx flash monitor`. The monitor shows the frames it sends and receives. Find COMx in Device Manager
   (the DevKitC's USB-UART bridge). Ctrl+] leaves the monitor.
4. Check the stub's source or README for its TWAI TX/RX pins, and wire an SN65HVD230 to them (3.3 V, D <- TX, R -> RX).
5. A two-node bench bus (F446 + stub) has two ends: **both transceivers keep their 120 ohm**, ~60 ohm across CANH-CANL.
6. If the build warns about `driver/twai.h` being deprecated, that is the stub using the legacy driver. It still works on v6.1.

The rest of this skill is for writing ESP32 firmware (groups 1 and 3, or changing the stub).
Code snippets for every driver are in `references/drivers.md`. Read the section you need
before writing driver code, because v6.x removed or deprecated many APIs that older tutorials use.

## Toolchain (default EIM paths, as on the group 2 laptop; check yours)

ESP-IDF v6.1 is installed by the Espressif Installation Manager:
- Framework: `C:\esp\v6.1\esp-idf` (docs in `docs\en`, examples in `examples\`)
- Tools: `C:\Espressif\tools`. Activate in **PowerShell** with
  `. C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1`. Git Bash has no IDF environment,
  so run `idf.py` from the PowerShell tool, activating in the same command:
  `. C:\Espressif\tools\Microsoft.v6.1.PowerShell_profile.ps1; idf.py build`

Typical loop:
```
idf.py create-project drive          # or copy an example
idf.py set-target esp32
idf.py menuconfig                    # or keep settings in sdkconfig.defaults (preferred)
idf.py build
idf.py -p COM5 flash monitor         # find the port in Device Manager; Ctrl+] exits monitor
```
- esp-mqtt left the framework in v6.0. Add it with `idf.py add-dependency "espressif/mqtt"`
  (the header is still `mqtt_client.h`).
- Keep the settings the report depends on in `sdkconfig.defaults` so they are visible and
  reproducible (CAO-2 asks for the clock and the optimization level):
  ```
  CONFIG_FREERTOS_HZ=1000
  CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y
  CONFIG_COMPILER_OPTIMIZATION_PERF=y
  ```
  Defaults are 100 Hz tick, 160 MHz CPU and `-Og` debug optimization. Change them only on purpose,
  and say so on the spec sheet.

## Pins on the DevKitC (ESP32-WROOM-32)

From the ESP32 Series Datasheet v5.3 (in `docs/datasheets/`: section 2.3 restrictions, Table 3-1 strapping pins, Table 2-1 ADC):

- **Never use GPIO6-11.** They are wired to the module's flash.
- **Input-only: GPIO34, 35, 36 (VP), 39 (VN).** No output driver and no internal pull-ups.
  They are fine for encoder inputs or the ADC if the signal has its own pull-up.
- **Strapping pins: GPIO0, 2, 5, 12 (MTDI), 15 (MTDO).** Their level at reset picks the boot mode
  and flash voltage. A pull-up on GPIO12 (an encoder output, for example) sets 1.8 V flash and the board will not boot.
  Keep them for outputs that are low or floating at reset, or leave them unused.
- GPIO1/3 are the USB console (UART0).
- **ADC: use ADC1 only (GPIO32-39).** ADC2 is unavailable while Wi-Fi runs, which is why the spec
  says ADC1 for the robot node. Channel map: 36=CH0, 39=CH3, 32=CH4, 33=CH5, 34=CH6, 35=CH7
  (37/38 are not on the DevKitC header).
- Inputs take **3.3 V at most**. Measure encoder outputs before connecting them (spec Section 9).
- Good general-purpose I/O: 4, 13, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33.
- TWAI TX/RX can go on any of these via the GPIO matrix. Write every pin on the schematic with its pin name.

## FreeRTOS on ESP-IDF: what bites

- **Tick rate.** At the default 100 Hz, `vTaskDelay(1)` is 10 ms and a 1 ms loop is impossible.
  Either set `CONFIG_FREERTOS_HZ=1000`, or drive the fast loop from a **gptimer** alarm that
  notifies a task (more precise, and it satisfies SYS-2 "from a timer or a periodic task").
- **Fixed periods.** Use `xTaskDelayUntil(&last, period)`, not `vTaskDelay`. `vTaskDelay` drifts
  by the task's own run time.
- **Stack sizes are in bytes** in `xTaskCreatePinnedToCore` on ESP-IDF, not words. 4096 is a sane
  start for tasks using printf or float.
- **Cores.** Wi-Fi runs at priority 23 pinned to core 0. esp_timer is 22 (core 0), the event loop 20,
  lwIP 18. Pin real-time work (PID, sampling, stop path) to **core 1** so the network cannot delay it.
  Priority 24 is the maximum.
- **No float in ISRs.** The FPU state belongs to a task, so do filter or PID math in a task woken
  by the ISR (`vTaskNotifyGiveFromISR` + `portYIELD_FROM_ISR`). A task that touches `float` is
  pinned to its current core automatically.
- **`double` is software-emulated.** The ESP32 FPU is single precision only. Write `0.5f`, not `0.5`, use
  `sinf/cosf/sqrtf/fabsf`, and build with `-Wdouble-promotion` to catch silent promotions
  (`target_compile_options(${COMPONENT_LIB} PRIVATE -Wdouble-promotion)`). This difference is
  exactly what CAO-D-1 measures.
- **ISRs** carry `IRAM_ATTR`, use only `...FromISR` APIs, and never take a mutex.
- **Sharing data (SYS-1).** Hand data between tasks with queues, or with shared data behind a
  mutex. Write each task's priority, period and hard/soft deadline in a comment beside its creation.
  The slides need that table.
- Task watchdog resets ("task_wdt: Task watchdog got triggered") mean a task at priority > 0 never
  blocked. Look for busy-waits.

## TWAI (CAN) essentials

v6.1 uses the node API (`esp_twai.h` + `esp_twai_onchip.h`). The legacy `driver/twai.h` still
compiles but prints a deprecation warning. Write new code against the node API. Snippet: `references/drivers.md#twai`.

- 500 kbit/s: `.bit_timing.bitrate = 500000`. One TWAI controller per ESP32.
- **The driver keeps a pointer to the frame**, not a copy. The `twai_frame_t` and its `buffer` must
  stay valid until the transmit completes. Never transmit a stack-local frame and return. Use a
  static buffer per periodic message, or a small pool released in `on_tx_done`.
- `twai_node_transmit` is ISR-safe (the timeout is ignored there), so a STOP can be sent straight
  from the button ISR. That matters for group 3's stop path (CAO-P).
- Receive only inside `on_rx_done` with `twai_node_receive_from_isr`, then push to a FreeRTOS
  queue. On the robot node, size that queue for the scan burst: 120 SCAN_DATA + SCAN_END + ROOM
  arrive back to back, plus the periodic frames.
- Bench without a partner: `.flags.enable_self_test = 1` (no ACK needed) or `enable_loopback`.
- Bus-off: watch `on_state_change` and call `twai_node_recover`.
- Transceiver: SN65HVD230 at 3.3 V. ESP TX -> D, ESP RX <- R, Rs (pin 8) to GND for full speed.
  Many breakout modules carry a 120 ohm resistor. Only the two end nodes may keep it (SYS-7: about 60 ohm
  between CANH and CANL with power off).
- Pack and parse every frame with the `robot-contract` skill's `robot_can.h`.

## Measuring time (CAO-1)

- `esp_cpu_get_cycle_count()` counts cycles of the **current core only**. Use it inside one ISR
  or in a task pinned to one core. Cycles / CPU MHz = microseconds.
- `esp_timer_get_time()` returns microseconds since boot, shared by both cores. Use it for paths
  that cross cores or tasks (the stop path: button ISR -> task -> TWAI tx done).
- Details and the stats script: the `robot-cao` skill.

## When something does not work

1. `idf.py build` warnings first. A deprecated-API warning often means a v4/v5 tutorial was copied.
2. Read the v6.1 docs locally: `C:\esp\v6.1\esp-idf\docs\en\api-reference\peripherals\<driver>.rst`,
   and the migration notes `docs\en\migration-guides\release-6.x\`.
3. Check the example in `C:\esp\v6.1\esp-idf\examples\peripherals\<driver>` and copy its init order.
4. For CAN, test the node in self-test mode first, then against `can_stub`, then on the robot.
