# Group 2 Lidar Bring-Up & Testing Conversation Log

- **Date:** 2026-12-03 (exported 2026-12-05)
- **Repository:** `D:\room-mapping-robot`
- **Branch:** `g2/interface-board` (commit `e4affc6`)
- **Hardware:** Nucleo-F446RE (`COM5` — STMicroelectronics STLink Virtual COM Port) + LDS02RR Lidar
- **Firmware Project:** `group2-lidar/lidar_f446` (STM32CubeIDE)

---

## 1. Switch to Group 2 Branch

**User:**
> Switch to branch of gorup 2

**Summary & Outcome:**
- Found three Group 2 branches in `D:\room-mapping-robot` (previously on `main`):
  - `g2/interface-board` — KiCad schematic, `schematic-diagram-G2`, and `stats_log.py` (`e4affc6`)
  - `g2/can-normal-mode` — CAN1 in Normal mode & bring-up status update (`4d524ad`)
  - `g2/scan-burst` — Send scan burst on `SCAN_CMD` with turn/corr (`8abd90f`)
- User selected **`g2/interface-board`**.
- Switched cleanly via `git switch g2/interface-board` (up to date with `origin/g2/interface-board`), preserving local modifications to:
  - `group2-lidar/lidar_f446/.settings/language.settings.xml`
  - `group2-lidar/lidar_f446/.settings/stm32cubeide.project.prefs`

---

## 2. Python Terminal Commands for Testing

**User:**
> what is the python promt to test in the terminal

**Commands (run from `D:\room-mapping-robot`; replace `COM5` / `COM7` if needed; only one program can hold a COM port at a time):**

1. **Serial monitor (T0 / T1 / live stats):**
   ```powershell
   python -m serial.tools.miniterm COM5 115200
   ```
   *(Press **RESET** on the Nucleo to see the start-up line; `Ctrl+]` quits.)*

2. **T3 stats logger & LID-2/LID-3 check (`group2-lidar/tools/stats_log.py`):**
   ```powershell
   python group2-lidar/tools/stats_log.py --port COM5 --seconds 90 --out t3-run1.txt
   ```
   *(Start it, then press **RESET** on the Nucleo. Use `--selftest` to verify offline.)*

3. **T2 synthetic lidar stream (optional, USB-serial adapter on `PA10`):**
   ```powershell
   python .claude/skills/lidar-f446/scripts/lds_packets.py make --room 4000 3000 --corrupt 0.02 --port COM7
   ```

4. **T4 live scan viewer (LID-5 / LID-9, press `B1` to draw):**
   ```powershell
   python .claude/skills/lidar-f446/scripts/scan_viewer.py --port COM5 --record bench.jsonl
   ```

5. **T5 CAN frame decoder:**
   ```powershell
   python .claude/skills/robot-contract/scripts/robot_can.py decode 280 "B8 0B 00 00 01 04"
   ```

6. **Offline `scan_proc.h` unit check:**
   ```powershell
   python .claude/skills/lidar-f446/scripts/check_scan_proc.py
   ```

---

## 3. How to Test Raw Lidar Inputs in STM32CubeIDE

**User:**
> how do we test the lidar in stmcubeide if it now can scan raw inputs

**Guidance:**
With the lidar wired (`T` → `PA10`/`D2`, `PB4`/`D5` → MOSFET gate, 5 V bench supply with common GND, Nucleo on USB), build and debug in STM32CubeIDE (**F11** → **F8**):

1. **Serial Terminal (1 Hz stats + `B1` scan dump):**
   - Connect to ST-LINK Virtual COM Port (`COM5`, `115200 8-N-1`, no flow control).
   - Expected 1 Hz stats line (`group2-lidar/lidar_f446/Core/Src/app.c`):
     ```text
     pk 450/s ok 1800 bad 0 | rev 20 (90 pk) | rpm 300.1 duty 45% state 1 | front 812 | can tx 3 fail 7 rx 0 | uart err 0
     ```
   - Press blue button **`B1` (`PC13`)** to print one JSON scan line (`{"seq":...,"d":[...]}`) containing 360 millimeter distances (`150..6000`, `0` = invalid/out-of-range).
2. **`Live Expressions` in Debug perspective:**
   - Monitor `rx_buf`, `rx_head`, `parser` (`ok`, `bad`, `pkt[22]`), `rev_raw`, `rev_latest`, `rev_count`, `rev_packets`, `rpm_filt`, `front_mm`, `uart_errors`.
3. **Live 2D Plot (T4):**
   - Disconnect CubeIDE's serial terminal and run `scan_viewer.py --port COM5 --record bench.jsonl`, then press **`B1`**.

---

## 4. Plugged-In Nucleo Verification (`COM5`)

**User:**
> i plugged the nucleo, how to test it? *(attached STM32CubeIDE screenshot showing `lidar_f446/Core/Src/main.c` in C/C++ perspective)*

**Findings & Steps:**
- Confirmed Nucleo connected on **`COM5`** (`STMicroelectronics STLink Virtual COM Port`, `VID:PID=0483:374B`).
- Step-by-step from CubeIDE:
  1. **Build:** Select `lidar_f446` → Hammer icon (`Ctrl+B`), verify `0 errors, 0 warnings`.
  2. **Flash & Run:** **Run → Debug As → STM32 C/C++ Application** (green Bug icon) → **OK** → **Switch** to Debug perspective → wait for `Download verified successfully` → press **F8** (Resume). Green **LD2** blinks at 1 Hz.
  3. **Monitor on `COM5`:** Run `python -m serial.tools.miniterm COM5 115200` and press **RESET** (or use `stats_log.py` / `scan_viewer.py`).

---

## 5. How to Test If It Scans

**User:**
> how to test if it scans?

**Steps:**
- Verified Python `pyserial` and `matplotlib` are installed (`OK`).
- Run:
  ```powershell
  python .claude/skills/lidar-f446/scripts/scan_viewer.py --port COM5 --record bench.jsonl
  ```
- Confirm 1 Hz stats show `pk ~450/s`, `(90 pk)`, `rpm 300.x`, `state 1`, `front > 0`.
- Press blue button **`B1`**: check `valid <N>/360`, test placing a box/hand (>15 cm away) in front of the lidar, and verify orientation (`0°` front, `90°` left; adjust `LIDAR_FRONT_OFFSET` and `LIDAR_RAW_CLOCKWISE` in `group2-lidar/lidar_f446/Core/Inc/app.h` if needed).

---

## 6. Diagnosing `miniterm` Output

**User:**
> is this scanning? *(attached PowerShell screenshot running `miniterm COM5 115200`)*

**Observed Output:**
```text
pk 0/s ok 0 bad 0 | rev 0 (0 pk) | rpm 0.0 duty 60% state 4 | front 0 | can tx 2440 fail 0 rx 2439 | uart err 0
{"seq":0,"h":0,"rpm":0,"front":0,"length":0,"width":0,"d":[0,0,0,...]}
{"seq":1,"h":0,"rpm":0,"front":0,"length":0,"width":0,"d":[0,0,0,...]}
```

**Diagnosis:**
- **Not scanning lidar data yet (`pk 0/s`, `rpm 0.0`, `state 4` fault, all-zero `"d"`).**
- **T0 & T1 are passing:** FreeRTOS threads, 180 MHz clock, VCP output, `B1` scan trigger (`seq: 0`, `seq: 1`), and CAN1 loopback (`can tx` +10/s, `fail 0`) all work.
- Checked hardware causes: 5 V bench supply (≥ 1 A) on lidar `+` and `V`, common `GND` with Nucleo, `PB4`/`D5` → MOSFET gate (`SPIN_KICK_DUTY` in `app.h`), and lidar `T` → `PA10`/`D2`.

---

## 7. Wiring `T -> D2` & DMA Configuration Check

**User:**
> lidar tx to nucleo d2.

**Checks Performed:**
- Verified firmware initialization in `main.c`, `usart.c`, `dma.c`, and `stm32f4xx_it.c`:
  - `MX_DMA_Init()` runs before `MX_USART1_UART_Init()`.
  - `PA10` configured as `USART1_RX` (`GPIO_AF7_USART1`, pull-up).
  - `DMA2_Stream2` Channel 4 Circular + `USART1_IRQn` & `DMA2_Stream2_IRQn` enabled at priority 5.
- Key hardware reminders:
  - The LDS02RR **sends zero UART bytes when stationary** — it only transmits while spinning.
  - All 5 connections + shared `GND` are required (`V` → +5 V, `G` + supply `-` ↔ Nucleo `GND`, `+` → +5 V, `-` → MOSFET Drain, `D5`/`PB4` → MOSFET Gate, `T` → `D2`/`PA10` on `CN9-3`).
- Recommended checking `rx_head` and `parser` in CubeIDE's **Live Expressions** to see whether raw bytes reach `PA10`.

---

## 8. Opening `Live Expressions` in STM32CubeIDE

**User:**
> whwer is the open window? and view ib the ide?

**Navigation:**
- Top menu bar: **`Window → Show View → Live Expressions`** (or **`Window → Show View → Other...`**, search **`Live Expressions`** under **Debug**, and click **Open**).
- Requires an active Debug session (green Bug icon → Switch to Debug perspective → Resume) for values to populate.

---

## 9. Viewing `rx_head` in `Live Expressions`

**User:**
> wher can i se the rx_hed value 0?

**Details:**
- Look at the **`Value`** column on the right side of the `Live Expressions` table (`Expression | Type | Value`).
- Because `rx_head` is `static` in `app.c` (located at `.bss.rx_head` `0x2000028c` in `lidar_f446.map`), use file-scoped GDB syntax if plain `rx_head` fails to evaluate:
  - `'../Core/Src/app.c'::rx_head` (`0` = no bytes; `0..511` changing = bytes arriving)
  - `hdma_usart1_rx.Instance->NDTR` (`512` = no bytes; counting down = bytes arriving)

---

## 10. Resolving `F8` Not Working & Resuming from `main()`

**User:**
> f8 wont work

**Cause & Fix:**
- On Windows laptops (e.g., ThinkPad with FnLock off), `F8` sends a hardware function key unless holding **`Fn + F8`**.
- Use **`Run → Resume`** from the top menu bar or the **`|▶`** toolbar icon instead.

**User:**
> i ran the debug and this showed *(attached screenshot showing `Download verified successfully`, suspended at `main.c:80` `HAL_Init();`, with `|▶` lit up and `Liv...` tab visible on top-right)*

**Next Clicks Given:**
1. Click the **`|▶` (Resume)** icon below `Project` (or **`Run → Resume`**) so `(Suspended : Breakpoint)` changes to `(Running)`.
2. Click the **`Liv...` (`Live Expressions`)** tab on the top-right panel and add `'../Core/Src/app.c'::rx_head` and `'../Core/Src/app.c'::parser`.

---

## 11. Live DMA Reception Confirmed (`rx_head = 435` Changing)

**User:**
> the value of rx_header is running andchangung *(attached screenshot showing `volatile uint16_t` = `435` highlighted purple / updating live, and `lds_parser_t` = `{...}`)*

**Result:**
- **Confirmed:** Raw serial bytes from the lidar **are** actively arriving on `PA10` (`D2`) via `USART1` circular DMA!
- Next steps:
  1. Expand `parser` (`>` arrow) to check `ok` (~450/s) vs `bad` (should be `0` or very low).
  2. Run `python .claude/skills/lidar-f446/scripts/scan_viewer.py --port COM5 --record bench.jsonl` in PowerShell and press **`B1`** to view the 360° scan plot (and later run `stats_log.py` for T3 evidence).

---

## 12. Clearing the `NDTR` Evaluation Error

**User:**
> hdma_usart1_rx.Instance->NDTR failed evaluate expresionon its value

**Resolution:**
- `hdma_usart1_rx.Instance->NDTR` can be deleted (`rx_head` changing already proved DMA is working; GDB only wanted the file prefix `'../Core/Src/usart.c'::hdma_usart1_rx.Instance->NDTR`).
- Recommended replacing it with file-scoped `app.c` expressions:
  - `'../Core/Src/app.c'::parser.ok` — valid packets (~+450/s)
  - `'../Core/Src/app.c'::parser.bad` — failed-checksum packets
  - `'../Core/Src/app.c'::rpm_filt` — live RPM (~`300.0`)
  - `'../Core/Src/app.c'::front_mm` — live front distance (mm)
