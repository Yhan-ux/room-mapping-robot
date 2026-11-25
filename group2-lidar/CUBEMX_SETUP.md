# Lidar node (group 2): CubeMX project setup and bring-up, hands-on

Nucleo-F446RE + LDS02RR. Follow it top to bottom. Every value below was checked against the group
laptop's tools (STM32CubeMX in `AppData\Local\Programs\STM32CubeMX`, STM32CubeIDE 2.3.0 with
GNU Tools 14.3) and against the board manuals in `docs\datasheets`. The drop-in code in `drop-in\`
compiles with no warnings against ST's current STM32F4 HAL.

Result at the end: a CubeIDE project `D:\room-mapping-robot\group2-lidar\lidar_f446` that receives the lidar by DMA, spins
it at 300 RPM, sends LIDAR_STATUS on CAN, and prints scans for `scan_viewer.py`.

Paths assume the class repository is cloned to `D:\room-mapping-robot`; use your own clone folder if it differs. The
project already exists in the repository, so a new teammate reads sections 0, 1 and 2.0, skips the creation steps
(2.1-2.12), and imports it in section 3.

**Status, 24 Nov 2026:** sections 2 and 3 are done. CubeMX was set up and the code generated on 23 Nov (every value
checked, 2.12); the empty project built clean in CubeIDE 2.3 on 24 Nov (0 errors, 0 warnings). Section 4's six files are
copied and the two `freertos.c` lines added, and the build is clean. **T0 passed** on the board (SYSCLK 180 MHz, `state 4`
after 3 s, `can tx 3 fail` +10/s, LD2 blinks, B1 prints a scan line). **T1 passed** (loopback: tx = rx,
+10/s, fail 0). Next: CAN1 back to Normal, then T2 (optional, USB-serial adapter) or T3 (the real lidar).
Day log of 23-24 Nov: `group2-day-log-2026-11-23.pdf` (and `-minimal.pdf`, black and white) in this folder.

New to CubeMX? Start with section 2.0, a short tour of the window and the words it uses. The same guide, with tick
boxes and diagrams, is `lidar-bringup.html` in this folder.

---

## 0. Before the lab (needs internet)

- [ ] **Download the STM32F4 firmware package once:** open STM32CubeMX -> *Help -> Manage embedded software
      packages* -> STM32F4 -> tick the newest **STM32Cube MCU Package for STM32F4** -> *Install*. (The last
      time CubeMX ran here it could not reach ST's server, so do this on a network that works.)
- [ ] **Check the board revision:** sticker on the bottom of the Nucleo, `MB1136 C-0x`.
      **C-02 or later** has the ST-LINK's 8 MHz clock wired to the F446 (used below). **C-01** doesn't: tell me and
      we switch to the internal oscillator (less accurate, see section 2.3).
- [ ] Plug the Nucleo in by USB once and let CubeIDE update the ST-LINK firmware if it asks.
- [ ] Bring the lidar pin identification notes (spec Section 9: pins found with a multimeter, TX level measured).

## 1. Pin plan and bench wiring

| Signal | F446 pin | Nucleo header | Why this pin |
|---|---|---|---|
| Lidar TX -> **USART1_RX** | **PA10** | CN9 pin 3 = **D2** | USART2 is taken by the ST-LINK USB serial port |
| (USART1_TX, unused) | PA9 | D8 | assigned by CubeMX, leave unconnected |
| Lidar motor PWM -> MOSFET gate (via resistor) | **PB4 = TIM3_CH1** | CN9 pin 6 = **D5** | timer channel on the Arduino header |
| **CAN1_RX** <- transceiver R / RXD | **PB8** | CN5 pin 10 = **D15** | CAN1 alternate function AF9 (CubeMX database) |
| **CAN1_TX** -> transceiver D / TXD | **PB9** | CN5 pin 9 = **D14** | " |
| Transceiver 3V3 / GND | +3.3V / GND | CN6 pin 4 / CN6 pin 6 | Nucleo 3.3 V regulator, 500 mA max |
| USB serial (logs, scans) | PA2/PA3 = USART2 | via ST-LINK USB | the board preset's VCP |
| LD2 green LED / B1 blue button | PA5 / PC13 | (on board) | 1 Hz blink = alive / B1 = print a scan |

Full schematic (interface board + this wiring): `schematic\lidar-schematic.pdf`, drawn by
`schematic\make_schematic.py` (edit its CONFIG block when you build or measure something, then re-run it with `--pdf`).

**Bench power:** the Nucleo runs from **USB only** (JP5 on U5V). The lidar (VCC and the motor, up to ~1 A) runs from a
**5 V bench supply** through your power connector. **Join the grounds.** Do not feed 5 V into the Nucleo while USB is
plugged in (spec Section 9). On the robot it changes to E5V (CN7 pin 6) with JP5 on E5V and no USB.

**CAN on the bench:** two nodes (F446 + can_stub), so both transceivers keep their 120 ohm resistor. Measure ~60 ohm
between CANH and CANL with the power off.

---

## 2. STM32CubeMX, step by step

Written for someone who has never used CubeMX. Every step says **where** to click, **what** to set, **why**, and
what you should **see** afterwards. Field names are copied from STM32CubeMX 6.18.1 on this laptop (its database and the
NUCLEO-F446RE board preset); another version may word a few of them differently. Use the standalone STM32CubeMX:
CubeIDE 2.x no longer contains it. Press **Ctrl+S** often, because CubeMX does not save by itself.

### 2.0 How CubeMX works (read this once)

STM32CubeMX is a set-up program. With the mouse you choose which peripherals of the chip you use, which pins they go
to, and their settings. **GENERATE CODE** then writes the start-up C code for you (clock set-up, pin set-up, one init
function per peripheral) and a CubeIDE project around it. All your choices are stored in one file, `lidar_f446.ioc`.
To change a setting later, change it in CubeMX and generate again. You never edit the generated set-up code by hand.

The window:

```
+--------------------------------------------------------------------------------------+
| (1) Pinout & Configuration | Clock Configuration | Project Manager | Tools           |
+----------------+--------------------------------------------+------------------------+
| (2) Categories | (3) Mode panel                             | (5) Pinout view        |
|  System Core   |     Mode: [Asynchronous v]                 |      _|_|_|_|_|_       |
|   RCC  SYS ... |--------------------------------------------|    -|            |-    |
|  Timers        | (4) Configuration panel                    |    -| STM32F446  |-    |
|   TIM3         |  [Parameter Settings] [User Constants]     |    -|   LQFP64   |-    |
|  Connectivity  |  [NVIC Settings] [DMA Settings]            |    -|____________|-    |
|   CAN1 USART1  |  [GPIO Settings]                           |       | | | | | |      |
|  Middleware... |   Baud Rate ........ 115200 Bits/s         |   search box: [PB8]    |
+----------------+--------------------------------------------+------------------------+
```

1. **Tabs.** You use the first three: *Pinout & Configuration* for peripherals and pins, *Clock Configuration* for
   the clock (2.3), *Project Manager* for names and code options (2.10).
2. **Categories.** Every peripheral of the F446, in groups. Click a name to open it. A green tick means it is switched
   on. A yellow warning sign means a pin it needs is already used by something else; hover over the name to read which.
3. **Mode panel.** Switches the peripheral on and chooses how it works (e.g. *Asynchronous* for a serial port). This
   is what assigns its pins.
4. **Configuration panel.** The peripheral's settings, in tabs. The steps below use *Parameter Settings*,
   *NVIC Settings*, *DMA Settings* and *GPIO Settings*.
5. **Pinout view.** The chip seen from above, all 64 pins. Scroll to zoom, drag to move. Type a pin name such as `PB8`
   into the search box under the chip and it flashes.

**Pins.** Left-click a pin to see every function it can take, then click one. *Reset_State* frees the pin again.
Right-click -> *Enter User Label* gives it a name. A pin that is in use and set up is **green**; one that has a signal
but whose peripheral isn't switched on in its Mode panel is **orange**; a free pin is grey. Most peripherals can use
more than one set of pins and CubeMX picks the first free set. This project moves two of them (CAN1 and TIM3's
channel 1) to pins on the Arduino headers.

**The one rule about regenerating.** Generated files contain comment pairs such as `/* USER CODE BEGIN Includes */`
... `/* USER CODE END Includes */`. When you generate again, CubeMX rewrites those files and keeps only what is
between such a pair. Anything you typed elsewhere in them is lost. Files CubeMX didn't create (our `app.c`, `lds.c` ...)
are never touched.

Words you will meet:

| Word | Meaning |
|---|---|
| Peripheral | A hardware block inside the chip that does one job by itself: a serial port (USART), the CAN controller, a timer, DMA |
| Pin function | Most pins can connect to several peripherals (ST calls these alternate functions). You choose one per pin |
| HAL, handle | HAL is ST's C library; its functions start with `HAL_`. A handle (`huart1`, `hcan1`, `htim3`) is the variable holding one peripheral's settings; every HAL call takes one |
| HSI, HSE, PLL | HSI is a 16 MHz oscillator inside the chip. HSE is a clock fed in from outside. The PLL multiplies a clock up |
| HCLK, APB1, APB2 | HCLK is the CPU clock. Peripherals sit on two buses, APB1 and APB2, each with its own slower clock divided from HCLK |
| Interrupt, NVIC | An interrupt makes the CPU pause and run a short function (the handler). The NVIC decides which runs first by priority number: smaller = more urgent |
| DMA | A copier in hardware: it moves data between a peripheral and memory without the CPU |
| RTOS, thread | FreeRTOS runs several loops (threads) side by side, switching between them by priority. CMSIS-RTOS2 is the standard set of function names (`osThreadNew`, `osDelay` ...) the code calls it through |
| Timebase | HAL's own millisecond counter, used by `HAL_Delay` and timeouts |
| VCP | Virtual COM port: the ST-LINK chip carries USART2 over the USB cable, so the laptop sees a COM port |

### 2.1 New project from the board, then save it

*Where:* home screen -> **ACCESS TO BOARD SELECTOR**

1. Start STM32CubeMX. On the home screen, under *New Project*, click **ACCESS TO BOARD SELECTOR**
   (*File -> New Project*, then the *Board Selector* tab, does the same).
2. In the *Commercial Part Number* box type **NUCLEO-F446RE**. Click the NUCLEO-F446RE row in the *Boards List*, then
   **Start Project** (top right).
3. "Initialize all peripherals with their default Mode?" -> **Yes**.
4. Open the **Project Manager** tab: *Project Name* `lidar_f446`, *Project Location* `D:\room-mapping-robot\group2-lidar`,
   *Toolchain / IDE* **STM32CubeIDE**. Press **Ctrl+S**. If a folder dialog opens instead, create and choose
   `D:\room-mapping-robot\group2-lidar\lidar_f446`: CubeMX names the project after the folder.
5. Go back to the **Pinout & Configuration** tab.

*You should see:* the file `D:\room-mapping-robot\group2-lidar\lidar_f446\lidar_f446.ioc` exists. These pins are already green and labelled:
PA2/PA3 (USART_TX, USART_RX), PA5 (LD2 [Green Led]), PC13 (B1 [Blue PushButton]), PA13/PA14 (TMS, TCK), PH0/PH1,
PC14/PC15.

*Why the board and not the chip:* the preset knows the Nucleo's wiring (LED, button, USB serial, debug pins), already
named. `app.c` uses two of those names, `LD2_Pin` and `B1_Pin`, so **don't rename or clear the labels on PA5 and PC13**.
Starting from the MCU Selector would give a bare chip without them.

**Check that B1 is on PC13.** In our first project B1 ended up on **PB13**, and then a press never reaches the chip.
To fix it: PB13 -> *Reset_State*; PC13 -> **GPIO_EXTI13**; right-click PC13 -> *Enter User Label* -> `B1`; then
*System Core -> GPIO*, PC13 row: **External Interrupt Mode with Falling edge trigger detection**, **No pull-up and no
pull-down** (the board has its own pull-up, and a press pulls the pin low).

### 2.2 System Core -> SYS

*Where:* Pinout & Configuration -> System Core -> SYS

| Field | Value | Why |
|---|---|---|
| Debug | **Serial Wire** (the preset sets it; check) | the ST-LINK programs and debugs the F446 over PA13/PA14 only. The JTAG options also take PB4 (JTRST), which drives our motor |
| Timebase Source | change SysTick -> **TIM6** | HAL counts milliseconds for `HAL_Delay` and timeouts. FreeRTOS needs SysTick for its own tick, so HAL gets TIM6, which nothing else uses |

*You should see:* PA13 and PA14 green, PB4 grey (free). PB3 may keep its label SWO; Serial Wire doesn't use it, so
leave it or click PB3 -> *Reset_State*. If you skip the timebase, CubeMX warns at GENERATE CODE that HAL should not use
SysTick with FreeRTOS.

**PA0 must stay free.** If PA0 shows *SYS_WKUP0* (a wake-up pin), it was set by a stray click, as happened once on this
project. Left-click PA0 -> *Reset_State*.

### 2.3 The clock: RCC, then the Clock Configuration tab

Everything in the chip runs from one clock, divided down for each part. The CAN bit rate, the lidar's baud rate and
the PWM frequency are all counted from it, so it must be fast and accurate.

*Where:* Pinout & Configuration -> System Core -> RCC

1. *High Speed Clock (HSE)*: change **Crystal/Ceramic Resonator** (the preset's choice) to **BYPASS Clock Source**.
2. *Low Speed Clock (LSE)*: **Disable**. That 32.768 kHz clock is for the real-time clock, which we don't use.

*Where:* the **Clock Configuration** tab. The diagram reads left to right: clock sources, the PLL that multiplies, the
*System Clock Mux* that picks the CPU clock, then the dividers for each bus.

3. Far left, the *Input frequency* box next to HSE must read **8** (MHz). The preset already has 8.
4. *PLL Source Mux*: click the **HSE** input.
5. *System Clock Mux*: **PLLCLK** (already selected).
6. Click into the *HCLK (MHz)* box, type **180**, press **Enter**. CubeMX works out the PLL and dividers itself.
7. Check the result. No box may be red (red = above that part's limit; hover over it to read which):

```
ST-LINK 8 MHz -> HSE bypass (PH0) 8 MHz -> PLL -> SYSCLK = HCLK 180 MHz (CPU, memory, DMA)
                                                   |- APB1 /4          45 MHz : CAN1, USART2
                                                   |- APB1 timers x2   90 MHz : TIM3 (motor PWM), TIM6 (HAL tick)
                                                   '- APB2 /2          90 MHz : USART1 (lidar)
```

*Why:* the preset runs at **84 MHz** from HSI, the RC oscillator inside the chip. HSI is only ~1 % accurate, and two
CAN nodes with these settings must agree to within ~0.3 %. The Nucleo has no crystal for the F446; the ST-LINK chip
next to it has one, and on board revision C-02 or later its 8 MHz output is wired to the F446's PH0. *BYPASS* means
"take this ready-made clock as it is". *Crystal* would try to drive a crystal that isn't there, and the board would stop
at start-up (in `Error_Handler`). 180 MHz is the F446's maximum, which leaves the most time for the scan maths.

*You should see:* PH0 green (RCC_OSC_IN); PH1, PC14, PC15 free. Optional: *RCC -> Parameter Settings* now shows
*Flash Latency(WS)* 5 WS (6 CPU cycle), *Power Regulator Voltage Scale* 1 and *Power Over Drive* Enabled. CubeMX set
these itself: at 180 MHz the flash needs extra wait cycles and the core a higher voltage.

*Board C-01 only:* leave HSE on Disable, set PLL Source Mux = HSI, still type 180, tell me, and note it in the report
(CAN timing is then less certain).

### 2.4 Connectivity -> USART2 (check only)

Nothing to change: Mode Asynchronous, Baud Rate 115200 Bits/s, Word Length 8 Bits (including Parity), Parity None,
Stop Bits 1, pins PA2 = USART2_TX and PA3 = USART2_RX. This is the virtual COM port: `printf` output and the scan lines
for `scan_viewer.py` come out here, over the USB cable you program with. CubeMX recalculates its baud-rate divider for
the new 45 MHz APB1 clock by itself.

### 2.5 Connectivity -> USART1 (the lidar)

The lidar sends ~9,900 bytes a second (450 packets x 22 bytes) at 115200 baud, without pause, on one wire. USART1
receives them. DMA writes each byte into a 512-byte RAM buffer by itself, and *Circular* mode makes it wrap back to the
start forever. The code reads the buffer when the DMA reports "half full" or "full", or when the line goes quiet between
bursts (the idle-line event, which needs the USART1 interrupt).

*Where:* Pinout & Configuration -> Connectivity -> USART1

1. Mode panel: *Mode* **Asynchronous**, *Hardware Flow Control (RS232)* Disable.
2. In the chip view check **PA10 = USART1_RX** and **PA9 = USART1_TX** are green. If CubeMX chose PB7/PB6, click
   PA10 -> USART1_RX and PA9 -> USART1_TX.
3. *Parameter Settings* tab: as in the table.
4. *DMA Settings* tab: click **Add**, open the *DMA Request* list in the new row and choose **USART1_RX**. Then click
   that row and set *DMA Request Settings* underneath: *Mode* **Circular**, the rest as in the table.
5. *NVIC Settings* tab: tick **USART1 global interrupt**.
6. *GPIO Settings* tab: click the PA10 row -> *GPIO Pull-up/Pull-down* **Pull-up**.

| Field | Value | Why |
|---|---|---|
| Baud Rate | 115200 Bits/s | the LDS02RR's fixed rate |
| Word Length · Parity · Stop Bits | 8 Bits (including Parity) · None · 1 | |
| Data Direction · Over Sampling | Receive and Transmit · 16 Samples | defaults; PA9 stays unconnected |
| DMA Request · Stream | USART1_RX · DMA2 Stream 2 | Stream 5 also works |
| Direction · Priority | Peripheral To Memory · Low | filled in by CubeMX |
| DMA Request Settings -> Mode | **Circular** | the default, Normal, stops after one buffer |
| Increment Address | Memory ticked, Peripheral unticked | each byte goes to the next buffer slot |
| Data Width · Use Fifo | Byte / Byte · unticked | |
| NVIC Settings | USART1 global interrupt ticked | the idle-line event needs it |
| GPIO Settings -> PA10 | Pull-up | an unplugged lidar line idles high instead of picking up noise |

*You should see:* one row in the DMA table (USART1_RX, DMA2 Stream 2, Peripheral To Memory) and two ticks on the NVIC
tab: *DMA2 stream2 global interrupt* (CubeMX adds it) and *USART1 global interrupt*.
*Common mistake:* DMA Mode left on Normal: reception stops after 512 bytes and the packet count drops to 0.

### 2.6 Connectivity -> CAN1

CAN is the two-wire bus the three boards share. CAN1 inside the F446 builds, sends and checks the frames; the
SN65HVD230 transceiver turns its logic-level TX/RX pins into the bus wires CANH/CANL. Every node must use the same bit
rate, 500 kbit/s here (can_stub too).

*Where:* Pinout & Configuration -> Connectivity -> CAN1

1. Mode panel: tick **Activated**. CubeMX puts CAN1 on PA11/PA12.
2. Move it: in the chip view click **PB8 -> CAN1_RX**, then **PB9 -> CAN1_TX**. PA11/PA12 turn grey. (Type the pin
   name into the search box under the chip if you can't find it.)
3. *Parameter Settings* tab, *Bit Timings Parameters*: set the first four rows below, then read the three grey rows
   CubeMX calculates; they must match.
4. Same tab: *Basic Parameters* and *Advanced Parameters* as below.
5. *NVIC Settings* tab: tick **CAN1 RX0 interrupt** only (TX, RX1, SCE stay off).

| Field | Value | Why |
|---|---|---|
| Prescaler (for Time Quantum) | **5** | 45 MHz / 5 = 9 MHz, so 1 time quantum (tq) = 111.1 ns |
| Time Quanta in Bit Segment 1 | **15 Times** | |
| Time Quanta in Bit Segment 2 | **2 Times** | one bit = 1 (sync) + 15 + 2 = 18 tq = 2 µs; sampled after 16 tq = 88.9 % |
| ReSynchronization Jump Width | 1 Time | |
| Time Quantum (grey) | 111.11 ns | calculated |
| Time for one Bit (grey) | 2000 ns | calculated |
| Baud Rate (grey) | **500000 bit/s** | calculated; must read exactly this |
| Time Triggered Communication Mode | Disable | |
| Automatic Bus-Off Management | **Enable** | after a burst of errors the node rejoins the bus by itself |
| Automatic Wake-Up Mode | Disable | |
| Automatic Retransmission | **Enable** | a frame nobody acknowledged is sent again |
| Receive Fifo Locked Mode | Disable | |
| Transmit Fifo Priority | **Disable** | lowest ID leaves first, so LIDAR_STATUS (0x280) beats SCAN_DATA (0x380) |
| Operating Mode | **Normal** | Loopback only for test T1 |

There are no filter settings here: `app.c` sets the receive filter in code (`can_start`).
*You should see:* Baud Rate 500000 bit/s, PB8 and PB9 green. If the Baud Rate isn't 500000, APB1 isn't 45 MHz: go
back to 2.3 rather than changing the prescaler.

### 2.7 Timers -> TIM3 (lidar motor PWM)

PWM switches the motor's MOSFET on and off 10,000 times a second; the share of time it is on (the duty) sets the
motor's average voltage and so its speed. TIM3 counts 0 ... 8999 at 90 MHz and starts again: 9000 counts = 100 µs =
10 kHz. The pin is high while the count is below *Pulse*, so duty = Pulse / 9000. The spin thread changes Pulse.

*Where:* Pinout & Configuration -> Timers -> TIM3

1. Mode panel: *Clock Source* **Internal Clock**, *Channel1* **PWM Generation CH1** (Channel2-4 stay Disable).
2. CubeMX puts TIM3_CH1 on PA6. **Click PB4 -> TIM3_CH1**, and PA6 turns grey.
3. *Parameter Settings* tab:

| Field | Value | Why |
|---|---|---|
| Prescaler (PSC) | **0** | count at the full 90 MHz |
| Counter Mode | Up | |
| Counter Period (AutoReload Register) | **8999** | 90 MHz / 9000 = **10 kHz**, "several kilohertz" (spec Table 2) |
| Internal Clock Division · auto-reload preload | No Division · **Enable** | |
| PWM mode · Pulse | PWM mode 1 · **0** | the motor stays off until the code starts it |
| Output compare preload · Fast Mode | Enable · Disable | |
| CH Polarity | **High** | high = MOSFET on = motor on |

*You should see:* PB4 green with TIM3_CH1. If PB4 offers SYS_JTRST instead, Debug (2.2) is a JTAG option.

### 2.8 Middleware -> FREERTOS

The firmware is four loops that must all keep running: lidar_rx, spin, status and scan. FreeRTOS switches between
them, always running the most urgent one that has work, while the others sleep until their time comes or their data
arrives. CMSIS-RTOS2 (*CMSIS_V2*) is the standard set of names the code calls it through (`osThreadNew`,
`osDelayUntil`, `osMessageQueuePut`).

*Where:* Pinout & Configuration -> Middleware and Software Packs -> FREERTOS

1. Mode panel: *Interface* **CMSIS_V2**.
2. *Config parameters* tab: as below. Most are already right; you change TOTAL_HEAP_SIZE and CHECK_FOR_STACK_OVERFLOW.
3. *Include parameters* tab: check that *uxTaskGetStackHighWaterMark* reads **Enabled**. It already does in CubeMX 6.18.1.
4. *Advanced settings* tab, *Newlib settings*: *USE_NEWLIB_REENTRANT* **Enabled** (if a note pops up, read it, OK).
5. *Tasks and Queues* tab: one task, `defaultTask`. Leave it; our threads are created in code.

| Field | Value | Why |
|---|---|---|
| TICK_RATE_HZ | 1000 | default; 1 tick = 1 ms |
| USE_MUTEXES · USE_RECURSIVE_MUTEXES | Enabled · Enabled | defaults; the log mutex is recursive |
| TOTAL_HEAP_SIZE | **32768** | default 15360; every thread stack, queue and mutex comes from it (the F446 has 128 KB RAM) |
| CHECK_FOR_STACK_OVERFLOW | **Option2** | a thread that overruns its stack stops in a hook in freertos.c instead of corrupting memory |
| LIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY | 5 | default, leave it: the limit used in 2.9 |
| uxTaskGetStackHighWaterMark | **Enabled** | default in 6.18.1; to measure each thread's stack use |
| USE_NEWLIB_REENTRANT | **Enabled** | printf from several threads |

*You should see:* in System Core -> NVIC, *Priority Group* now reads "4 bits for pre-emption priority 0 bits for
subpriority". FreeRTOS needs that.

### 2.9 System Core -> NVIC (interrupt priorities)

The NVIC decides which interrupt runs first by its *preemption priority*: 0 is the most urgent, 15 the least. FreeRTOS
adds one rule: an interrupt that calls an RTOS function must have a priority number of **5 or more**, so it is never
more urgent than the kernel. All four of ours call one (each wakes a thread). Break the rule and the board hard-faults
at random, sometimes only after minutes.

*Where:* Pinout & Configuration -> System Core -> NVIC -> *NVIC* tab.

1. The middle panel has two tabs, *NVIC* and *Code generation*. Stay on **NVIC** and leave *Code generation* alone.
2. At the top, *Priority Group* must read **4 bits for pre-emption priority 0 bits for subpriority**. Leave it.
3. The table has the columns *NVIC Interrupt Table · Enabled · Preemption Priority · Sub Priority · Uses FreeRTOS
   functions*. To find a row, type part of its name (e.g. `CAN`) in the search box above the table.
4. For each row in the table below: tick *Enabled*, tick *Uses FreeRTOS functions* if it isn't, then click the number
   under *Preemption Priority* and pick the value from the list. Sub Priority stays 0.
5. In practice that is two changes: **CAN1 RX0 interrupt 5 -> 6** (CubeMX gives it 5), and **EXTI line[15:10]
   interrupts**: tick Enabled, priority **10**. DMA2 stream2 and USART1 are already 5.
6. Leave every other row as CubeMX set it (System tick timer, PendSV, TIM6 time base). Press **Ctrl+S**.

| Interrupt | Enabled | Preemption priority | Why |
|---|---|---|---|
| DMA2 stream2 global interrupt | yes | **5** | a late DMA event loses lidar bytes, and a lost byte costs a whole packet |
| USART1 global interrupt | yes | **5** | the idle-line event |
| CAN1 RX0 interrupt | yes | **6** | the 3-frame hardware FIFO lets it wait a little |
| EXTI line[15:10] interrupts (B1) | **tick it** (off in the preset) | **10** | the bench "print a scan" button can wait a lot |
| TIM6 global interrupt and DAC1, DAC2 underrun error interrupts | (auto) | leave | HAL's time base |

While *Uses FreeRTOS functions* is ticked, CubeMX only offers 5 to 15, which keeps you inside the rule.
*No EXTI line[15:10] row?* PC13 isn't set to GPIO_EXTI13. Fix the button first (end of 2.1).
(CAO-L-3 asks you to justify this order, and OPT-10 tries the other one.)

### 2.10 Project Manager, then Generate

*Where:* the **Project Manager** tab, with three sub-tabs on its left side.

1. *Project* sub-tab, *Project Settings*: name, location and IDE from 2.1; tick *Generate Under Root*.
2. Same sub-tab, *Linker Settings*: *Minimum Heap Size* `0x200` -> **0x1000** (4096 bytes), *Minimum Stack Size*
   `0x400` -> **0x800** (2048 bytes). Select the old value, type the new one, press Enter. The defaults are too small:
   printf needs heap, and interrupts use the main stack.
3. Same sub-tab, *Thread-safe Settings*: tick **Enable multi-threaded support** and leave *Thread-safe Locking Strategy*
   on **Default** (generated as strategy 4, FreeRTOS, in `Core\ThreadSafe\`). It makes malloc and printf safe from
   several threads.
4. Same sub-tab, *Mcu and Firmware Package*: the F4 package from step 0 must be shown (STM32Cube FW_F4 V1.28 or newer;
   V1.28.3 on the group laptop). If it is empty, do step 0 first.
5. *Code Generator* sub-tab: library files **Copy only the necessary library files** (the folder then holds everything
   it needs, so a teammate can open a copy). Tick **"Generate peripheral initialization as a pair of '.c/.h' files per
   peripheral"** (off by default; `app.c` includes `usart.h`, `can.h`, `tim.h`). Keep "Keep User Code when
   re-generating" and "Delete previously generated files when not re-generated" ticked. Leave both *HAL Settings*
   boxes unticked.
6. *Advanced Settings* sub-tab: every driver on HAL. In *Generated Function Calls*, **MX_DMA_Init must be above
   MX_USART1_UART_Init** (on our project it already was: 3rd and 7th). If not, click MX_DMA_Init and move it up with the
   arrow beside the list. If it comes after, DMA reception silently never starts. Leave *Do Not Generate Function Call*
   unticked, and *Register Callback* on DISABLE for every peripheral (`app.c`'s `HAL_...Callback` functions rely on it).
7. **Ctrl+S**, then **GENERATE CODE** (top right). If a note about newlib or thread safety pops up, read it and click OK.
   Read any warning list: a note about SysTick means 2.2 wasn't done; a request to download a package means step 0
   wasn't done (needs internet).
8. At "The Code is successfully generated", click *Close* (or *Open Folder*). Don't use *Open Project*: section 3
   imports the project into CubeIDE 2.3.

*You should find in* `D:\room-mapping-robot\group2-lidar\lidar_f446` (as generated on 23 Nov):

```
lidar_f446.ioc              your CubeMX settings
.project  .cproject         the CubeIDE project (section 3 imports it)
Core\Inc\                   main.h usart.h can.h tim.h dma.h gpio.h FreeRTOSConfig.h stm32f4xx_hal_conf.h stm32f4xx_it.h
Core\Src\                   main.c freertos.c usart.c can.c tim.c dma.c gpio.c stm32f4xx_it.c stm32f4xx_hal_msp.c
                            stm32f4xx_hal_timebase_tim.c syscalls.c sysmem.c system_stm32f4xx.c
Core\Startup\               startup_stm32f446retx.s
Core\ThreadSafe\            newlib_lock_glue.c stm32_lock.h (from Thread-safe Settings)
Drivers\                    ST's HAL and CMSIS
Middlewares\Third_Party\FreeRTOS\
STM32F446RETX_FLASH.ld      linker script (the one the build uses)
STM32F446RETX_RAM.ld        linker script for running from RAM, not used
```

### 2.11 Last check, and how to change things later

These pins should be green in the Pinout view:

| Pin | Shown as | Header | For |
|---|---|---|---|
| PA2 · PA3 | USART2_TX · USART2_RX | ST-LINK USB | logs, scan lines |
| PA5 | GPIO_Output · LD2 | on board | 1 Hz "alive" blink |
| PC13 | GPIO_EXTI13 · B1 | on board | print a scan |
| PA13 · PA14 | SYS_JTMS-SWDIO · SYS_JTCK-SWCLK | ST-LINK | programming, debugging |
| PH0 | RCC_OSC_IN | ST-LINK | 8 MHz clock in |
| PA10 · PA9 | USART1_RX · USART1_TX | D2 · D8 | lidar TX · unused |
| PB8 · PB9 | CAN1_RX · CAN1_TX | D15 · D14 | transceiver R · D |
| PB4 | TIM3_CH1 | D5 | MOSFET gate |

To change a setting later (test T1 does this twice): in CubeMX *File -> Load Project* ->
`D:\room-mapping-robot\group2-lidar\lidar_f446\lidar_f446.ioc` -> change it -> **Ctrl+S** -> **GENERATE CODE**. Then in CubeIDE click the
project, press **F5** (refresh) and build. Our files and everything inside USER CODE blocks survive. Then repeat 2.12.

### 2.12 Check the generated code

CubeMX writes every setting into C files, so you can confirm each one. Open the file (any text editor, or CubeIDE after
section 3), press **Ctrl+F**, search for the text in the middle column and compare. Do this after **every** GENERATE
CODE: it catches a setting that didn't stick before you spend time debugging the board.

| File (in `Core\` unless shown) | Search for | Must read |
|---|---|---|
| `Src\main.c` | `HSEState` | `RCC_HSE_BYPASS` |
| `Src\main.c` | `PLLN` | `180`, with PLLM `4` and PLLP `RCC_PLLP_DIV2` above and below it |
| `Src\main.c` | `FLASH_LATENCY` | `FLASH_LATENCY_5`; APB1 `RCC_HCLK_DIV4`, APB2 `RCC_HCLK_DIV2` just above |
| `Src\main.c` | `MX_DMA_Init();` | comes **before** `MX_USART1_UART_Init();` |
| `Src\usart.c` | `GPIO_PULLUP` | in the block with `GPIO_PIN_10` (PA10) |
| `Src\usart.c` | `DMA_CIRCULAR` | on `hdma_usart1_rx`, with `DMA2_Stream2` |
| `Src\can.c` | `Prescaler` | `5`, then `CAN_BS1_15TQ` and `CAN_BS2_2TQ` |
| `Src\can.c` | `AutoRetransmission` | `ENABLE`; also `AutoBusOff = ENABLE`, `TransmitFifoPriority = DISABLE` |
| `Src\tim.c` | `Period` | `8999`, with `Prescaler = 0` and `Pulse = 0` |
| `Inc\main.h` | `B1_GPIO_Port` | `GPIOC` (B1 on PC13) |
| `Src\dma.c` · `usart.c` · `can.c` · `gpio.c` | `HAL_NVIC_SetPriority` | DMA2_Stream2 `5`, USART1 `5`, CAN1_RX0 `6`, EXTI15_10 `10` |
| `Inc\FreeRTOSConfig.h` | `configTOTAL_HEAP_SIZE` | `32768`; CHECK_FOR_STACK_OVERFLOW `2`; USE_NEWLIB_REENTRANT `1` |
| `STM32F446RETX_FLASH.ld` | `_Min_Heap_Size` | `0x1000`; `_Min_Stack_Size` `0x800` |
| `Src\syscalls.c` | `int _write` | preceded by `__attribute__((weak))`, so app.c's `_write` replaces it |

*23 Nov 2026:* all 14 rows matched on the code generated at 22:20.

---

## 3. Open it in STM32CubeIDE 2.3

CubeIDE 2.x no longer contains CubeMX: you edit the `.ioc` in standalone CubeMX, regenerate, then press **F5**
(refresh) in CubeIDE. Don't double-click the `.ioc` inside CubeIDE. The Nucleo doesn't need to be plugged in for this
section.
1. Start **STM32CubeIDE 2.3.0** -> *Select a directory as workspace*: keep the default
   (`C:\Users\USER\STM32CubeIDE\workspace_2.3.0` on the group laptop) -> **Launch**. Close the Information Center tab.
   *Why:* the workspace only holds CubeIDE's own settings; the project stays in `D:\room-mapping-robot\group2-lidar\lidar_f446`.
2. *File -> Import -> General -> Existing Projects into Workspace* -> Next -> *Select root directory* -> Browse ->
   **D:\room-mapping-robot\group2-lidar\lidar_f446** -> Select Folder. `lidar_f446` appears ticked in the *Projects* list.
3. Under *Options*, **untick "Copy projects into workspace"** -> Finish.
   *Why:* with it ticked, CubeIDE builds a copy, and code that CubeMX regenerates never reaches it.
   *You should see:* `lidar_f446` in the Project Explorer with `Includes`, `Core`, `Drivers`, `Middlewares`,
   `lidar_f446.ioc` and `STM32F446RETX_FLASH.ld`.
4. Click `lidar_f446` once -> *Project -> Build Project* (hammer). The first build takes a minute or two, because it
   compiles all of ST's HAL and FreeRTOS. It must build clean before you add our code. *You should see*, at the end of the
   Console:
   ```
   Finished building target: lidar_f446.elf
      text    data     bss     dec     hex filename
     31704      96   43264   75064   12538 lidar_f446.elf
   Build Finished. 0 errors, 0 warnings.
   ```
   If there are errors, don't edit the generated files: copy the first red line from the Console or the *Problems* tab.

*24 Nov 2026:* exactly these numbers, 0 errors, 0 warnings. The bss includes the 32 KB FreeRTOS heap.

## 4. Add the drop-in code

1. Copy `D:\room-mapping-robot\group2-lidar\drop-in\Core\Inc\*.h` -> `lidar_f446\Core\Inc\`
   (app.h, lds.h, robot_can.h, scan_proc.h), and `drop-in\Core\Src\*.c` -> `lidar_f446\Core\Src\` (app.c, lds.c).
   CubeMX leaves files it didn't generate alone when you regenerate.
2. Edit `Core\Src\freertos.c`, **only inside the USER CODE blocks** (anything outside them is erased on regenerate):
   ```c
   /* USER CODE BEGIN Includes */
   #include "app.h"
   /* USER CODE END Includes */
   ...
     /* USER CODE BEGIN RTOS_THREADS */
     app_start();
     /* USER CODE END RTOS_THREADS */
   ```
   (On 24 Nov these went on lines 28 and 111.) `app_start()` creates the four threads: lidar_rx, spin, status and scan.
3. Click the project -> **F5**, then *Project -> Build Project*. *Why F5:* CubeIDE only sees files added from outside
   after a refresh; `app.c` and `lds.c` now show under *Core -> Src*. Expected: 0 errors, 0 warnings, and
   `text 56008  data 112  bss 46816` (24 Nov): 11 % of the 512 KB flash, 36 % of the 128 KB RAM.
   - `_write`: `app.c` has its own, which sends printf to USART2. The generated `syscalls.c` marks its `_write` weak
     (2.12), so ours wins with no change. Only if a build still says `multiple definition of '_write'`, delete that one
     function from `Core\Src\syscalls.c`.
   - `undefined reference to HAL_CAN_...` or `huart1`: a peripheral wasn't enabled in CubeMX, or the per-peripheral
     .c/.h option was off. Fix it in CubeMX and regenerate.
4. Load and run: plug in the Nucleo's USB -> *Run -> Debug As -> STM32 C/C++ Application* -> OK (defaults). Wait for
   `Download verified successfully` in the Console -> **Switch** to the Debug perspective -> it stops at `main()` ->
   **F8** (Resume). Next time, **F11** (or the bug icon) builds, loads and starts it in one step.
   - **ST-LINK firmware upgrade.** The first time, CubeIDE 2.3 may ask to upgrade the ST-LINK firmware and open a small
     **STLinkUpgrade** window, often hidden behind CubeIDE (Alt+Tab). Until it's done, nothing is loaded, and the window
     holds the ST-LINK so no tool can reach the board. In it: **Refresh device list** -> **Open in update mode** ->
     **Upgrade** (don't unplug while it runs) -> close it -> unplug and replug the USB cable -> Debug As again.
     *24 Nov: upgraded to V2J49M36.*
5. Serial monitor on the ST-LINK COM port (Device Manager -> Ports -> "STMicroelectronics STLink Virtual COM Port";
   COM5 on the group laptop): `python -m serial.tools.miniterm COM5 115200` (`py -m ...` works too; Ctrl+] quits).
   It runs in any terminal, including CubeIDE's *Terminal* tab. Press the black **RESET** button after opening it: the
   first line is printed at start-up, before the monitor was open. The monitor can stay open while CubeIDE loads a new
   program, but only one program can have COM5 open at a time.

## 5. Bring-up tests, in order

Each test has an expected line. Write the measured result into the spec sheet
(`.claude/skills/robot-deliverables/assets/spec-sheet-group2.md`).

**T0: board and clock (nothing wired).** Expected after reset:
```
lidar_f446 up: SYSCLK 180000000 Hz, APB1 45000000 Hz, APB2 90000000 Hz
pk 0/s ok 0 bad 0 | rev 0 (0 pk) | rpm 0.0 duty 60% state 0 | front 0 | can tx 3 fail 7 rx 0 | uart err 0
```
LD2 blinks at 1 Hz. After 3 s, `state 4` (fault: motor "on" but no packets). That's correct with no lidar. With a scope,
PB4 shows 10 kHz at 60 %. The CAN numbers depend on the wiring:
- transceiver connected, no other node: `can tx 3 fail 7`. 3 frames fill the mailboxes and are never ACKed, the rest time out.
- nothing on PB8/PB9: the unconnected CANRX pin floats. Either you get "CAN start error" and `tx 0 fail 10` (CANRX never
  sees the recessive level it needs to join the bus), or it floats high and you get the pattern above. Both are fine for T0.

Then press **B1**: a long `{"seq":0,"h":0,...,"d":[0,0,...]}` line appears, all zeros with no lidar.

*24 Nov 2026 result:* start-up line exactly as above (so HSE bypass works and the board is C-02 or later), one stats line
per second, `state 0` for 3 lines then `state 4`, `duty 60%`, `can tx 3 fail 7, 17, 27 ...`, no "CAN start error".
LD2 blinks at 1 Hz and B1 prints the all-zero scan line. **PASS.**

**T1: CAN on its own (loopback).** CubeMX -> CAN1 -> Parameter Settings -> Advanced Parameters -> Operating Mode
**Loopback** -> GENERATE CODE -> CubeIDE: F5 -> F11 (build and load) -> F8.
Expected: `can tx` grows ~10 per second, `fail 0`, and `rx` grows the same (it receives its own LIDAR_STATUS). Then set
**Normal** again and regenerate; `can.c` must say `CAN_MODE_NORMAL`, and the T0 pattern (`tx 3 fail 7, 17 ...`) returns.

*24 Nov 2026 result:* `tx` = `rx`, both +10/s, `fail 0`. **PASS.** CAN1, its bit timing in the controller, the filter, the
RX0 interrupt and the receive callback work.

**T2 (optional): the parser without the lidar.** With a **3.3 V** USB-serial adapter (TX -> PA10, GND -> GND):
```
python .claude/skills/lidar-f446/scripts/lds_packets.py make --room 4000 3000 --corrupt 0.02 --port COM7
```
Expected: `pk ~450/s`, `bad` about 2 % of `ok`, `rev` +5/s with `(90 pk)` mostly, `rpm ~300` (synthetic).
Press B1: a long `{"seq":...,"d":[...]}` line appears. This tests DMA, parsing and ordering before the real lidar arrives.

**T3: the real lidar.** First check the pin identification and the TX level (3.3 V). Then 5 V from the bench supply,
TX -> D2, PWM -> your MOSFET gate, grounds joined. Expected: the motor starts (kick at 60 %), then
`pk ~450/s`, `bad` ~0, `rpm 300.x`, `state 1` (ready). If it never starts, raise `SPIN_KICK_DUTY`. If it hunts, tune
`SPIN_KP` / `SPIN_KI` (all in `app.h`). Record RPM from standstill for LID-2.

**T4: live scan and the front direction (LID-5, LID-9).** Close the serial monitor, then:
```
python .claude/skills/lidar-f446/scripts/scan_viewer.py --port COM5 --record bench.jsonl
```
Press B1 to draw a scan. Put a box straight ahead of the robot's front. If it shows at index `i` (not 0), set
`LIDAR_FRONT_OFFSET` = (360 - i) % 360 in `app.h` and rebuild: the box moves to 0. Then a box on the **left** must
show near **90**. If it shows near 270, set `LIDAR_RAW_CLOCKWISE 0` (keep the offset).

**T5: against can_stub (SYS-5).** CAN Normal, can_stub ESP32 on the bus, both ends terminated (~60 ohm).
The stub prints LIDAR_STATUS (0x280) every 100 ms: speed in 0.1 RPM, front distance, state. When the stub sends
SCAN_CMD, the stub receives 120 SCAN_DATA (blocks 0..119), then SCAN_END, then ROOM, all with that seq. The F446 prints
`scan <seq>: 122 frames sent in <about 125> ms` and the scan line, and LIDAR_STATUS byte 5 echoes the seq. Without a
second node on the bus it prints `scan <seq>: stopped after 0 of 122 frames` instead. Decode any frame with
`python .claude/skills/robot-contract/scripts/robot_can.py decode 280 "..."`.

## 6. If something is wrong

| Symptom | Likely cause |
|---|---|
| No text at all on the COM port | wrong COM port or baud; program not running (press Resume); `_write` link problem (section 4) |
| No text at all, and the Console never showed `Download verified successfully` | the program wasn't loaded. Usually the STLinkUpgrade window is open behind CubeIDE (Alt+Tab): finish the upgrade, replug the USB, Debug As again (4.4) |
| Only stats lines, no `lidar_f446 up` line | it was printed at start-up, before the monitor was open. Press RESET |
| miniterm: `could not open port 'COM5'` / Access is denied | another program has COM5 open (a second miniterm, `scan_viewer.py`, a CubeIDE serial console). Close it |
| `ST-LINK error (DEV_CONNECT_ERR)`, or a probe listed with a blank `ST-LINK FW` | something else holds the ST-LINK: the STLinkUpgrade window, a debug session still running (red Terminate button), or STM32CubeProgrammer. Close it, replug |
| SYSCLK prints 84000000 | the clock settings of 2.3 weren't applied. Regenerate |
| HardFault soon after start | an RTOS-calling ISR has priority < 5 (2.9); a thread stack overflow (CHECK_FOR_STACK_OVERFLOW hook in freertos.c) |
| `pk 0/s`, motor spinning | TX not on D2 / wrong lidar pin / grounds not joined / MX_DMA_Init after MX_USART1_UART_Init |
| `bad` high, `uart err` growing | noise or level problem on TX; a missing ground; wrong baud |
| rpm reads ~0 but packets OK | speed field misread: check lds.c against references/lds02rr.md |
| CAN `fail` grows with can_stub present | bit timing (check 500000 shown in CubeMX), CANH/CANL swapped, no termination, stub not running |
| B1 does nothing | B1 isn't on PC13 (`main.h` must say `B1_GPIO_Port GPIOC`; fix in 2.1), or the EXTI line[15:10] interrupt isn't enabled (2.9) |
| CubeMX: the NVIC table has no EXTI line[15:10] row | PC13 isn't set to GPIO_EXTI13. Fix the button (2.1) |
| CubeMX: PA0 shows SYS_WKUP0 | A wake-up pin was set by a stray click. Left-click PA0 -> Reset_State (2.2) |
| Build error `'LD2_Pin' undeclared` / `'B1_Pin' undeclared` | project started from the MCU Selector, or the PA5/PC13 labels changed. Right-click PA5 -> Enter User Label -> `LD2`, PC13 -> `B1`, regenerate (2.1) |
| Build error `usart.h: No such file or directory` | "pair of '.c/.h' files per peripheral" was off. Tick it, regenerate (2.10) |
| Board stops in `Error_Handler` right after reset (inside `SystemClock_Config`) | HSE still on Crystal/Ceramic Resonator instead of BYPASS, or a C-01 board without the ST-LINK clock (use HSI). See 2.3 |
| CubeMX: PB4 doesn't offer TIM3_CH1 | Debug is a JTAG option, which keeps PB4. Set Serial Wire (2.2) |
| CubeMX: CAN1 Baud Rate isn't 500000 | APB1 isn't 45 MHz. Redo the clock (2.3) instead of changing the CAN values |
| CubeMX: yellow warning sign next to a peripheral | a pin it needs is used by something else; hover over the name to see which, then move one of them |

## 7. What is deliberately left for you (with pointers)

Done since this guide was written (in `app.c`, `scan_thread`; the copies in `drop-in/` and `lidar-bringup.html` are
the originals with the TODO):
- **LID-4:** SCAN_DATA blocks 0..119, then SCAN_END, then ROOM, all with the command's seq (`scan_send`). Each frame
  is queued only after the previous one has left (`can_send_in_order`), so the burst keeps its order.
- **DSP-L-3:** turn and corr against the previous scan with `scan_turn()` from `scan_proc.h`, `around` = ODOM's
  heading change between the two scans, into SCAN_END with `scan_corr_e4()`. The first scan after reset sends 0 and 0.

Still left: the CAO-L measurements (DWT is already running, `dwt_init()`), and the interrupt-per-byte comparison build.

The skills in `.claude/skills/` (lidar-f446, robot-dsp, robot-cao, robot-contract) explain each step. Ask Claude with
those in mind.
