# Group 2 Presentation Script & Need-to-Know Guide

- **Slide Deck:** `Group2-Lidar-and-Measurement.pptx` (13 slides)
- **Target Duration:** ~9–10 minutes spoken + Bench Demo & Oral Q&A
- **Style:** Natural, confident Taglish conversational + complete **Need-to-Know** study & oral defense guide

> **Heads-Up Bago Mag-Present (Slide 4 Hardware Note):** Nakasulat pa sa Slide 2 & Slide 4 ng PPT na ito ang `rev C`, `SI2302`, at `2.2 kΩ` mula sa naunang revision. Sa **actual built board** ninyo, **Rev D**, **AO3400** (parehong SOT-23 pinout ng SI2302), at **`R2 = 3.3 kΩ`** (`Vgs ≤ 0.327 V < 0.33 V`) ang ginamit. Naka-weave na sa script at sa Need-to-Know section kung paano ito babanggitin nang maayos kung sakaling hindi pa na-edit yung PPT.

---

## Suggested Speaker Split (4 Members · ~9.5 Minutes)

*(Self-contained ang bawat slide—pwede i-swap kung sino mas komportable sa aling bahagi, o i-deliver ng 1–2 speakers lang.)*

| Block | Slides | Presenter | Target Time |
| :--- | :--- | :--- | :--- |
| Opening & The Big Picture | Slides 1–2 | **Pincess Tolibas** | 1:15 |
| The Job & Hardware | Slides 3–4 | **Rollan Roi Nieva** | 1:40 |
| Measurement & CAN Bus | Slides 5–7 | **Ryan Morao** | 2:20 |
| Work Packages & Bench Output | Slides 8–9 | **Myca Roncales** | 1:35 |
| Expected Results & Honest Scope | Slides 10–11 | **Rollan Roi Nieva** | 1:30 |
| Joined Robot & Closing Summary | Slides 12–13 | **Pincess Tolibas** | 1:15 |
| **Total** | **13 slides** | **All 4 Members** | **~9:35** |

---

## Quick Delivery Reminders

1. **Mag-explain, huwag magbasa:** Maikli at malinis ang slides na ito—gamitin ang script para ipaliwanag *bakit* ganoon ang design.
2. **Ituro ang visuals sa screen:** Sundan ng kamay ang 4-block chain (Slide 2), compass diagram `0°/90°/180°/270°` (Slide 5), CAN bus diagram (Slide 6), at serial output line (Slide 9).
3. **Alamin lahat, hindi lang sariling slide:** Sa oral defense, pwedeng matanong ang kahit sinong member sa Hardware, Firmware/CAN, DSP, o CAO—basahin ang **Part 2 (Need to Know)** sa dulo ng PDF na ito.

---

## Slide-by-Slide Script

### Slide 1 — Title: Lidar and Measurement
- **Presenter:** Pincess Tolibas (~35s)
- **Paano i-deliver:** Ngumiti, mag-eye contact sa prof/panel, tapos ituro saglit yung subtitle at specs bar (`Nucleo-F446RE · LDS02RR · 300 RPM · 500 kbit/s CAN`).

> **Script:**
> "Good morning/afternoon po everyone, at sa ating mga instructors. Kami po ang **Group 2** ng Room-Mapping Robot project, at ang hawak namin ay ang **Lidar and Measurement subsystem**.
>
> Sa simpleng salita, kami ang gumagawa ng **mata ng robot**—isang umiikot na laser rangefinder na sumusukat ng buong kwarto, kasama ang mga CAN messages na nagdadala ng mga numerong 'yon sa ibang boards.
>
> Sa loob ng mga sampung minuto, idi-discuss po namin kung ano ang role ng node namin, anong hardware ang gamit, paano siya gumagana sa loob ng Nucleo-F446RE, paano siya nakikipag-usap sa CAN bus, at ano ang aasahan kapag tinest siya nang mag-isa sa bench at kapag pinagsama na sa buong robot."

---

### Slide 2 — The Big Picture: Our Node in One Line
- **Presenter:** Pincess Tolibas (~40s)
- **Paano i-deliver:** I-trace mula kaliwa papuntang kanan yung 4 boxes (`LDS02RR lidar` → `Interface board` → `Nucleo F446RE` → `CAN bus`).

> **Script:**
> "Kung ibubuod natin ang trabaho ng Group 2 sa iisang linya: **Group 2 is the robot's eye. Hindi kami ang nagda-drive, at hindi kami ang nagde-decide—kami ang sumusukat.**
>
> Tingnan natin itong apat na stages mula kaliwa papuntang kanan:
> 1. Una, ang **LDS02RR lidar**—siya yung umiikot na laser rangefinder.
> 2. Pangalawa, ang sarili naming **custom interface board**—siya yung nagpapakain ng 5 volts sa lidar at nagsu-switch ng motor nito.
> 3. Pangatlo, ang **Nucleo-F446RE** na tumatakbo sa **180 MHz**—siya yung utak na bumabasa at nag-aayos ng bawat serial packet.
> 4. At panghuli, ang **CAN bus** na nagpapasa ng malinis na resulta sa Group 1 at Group 3.
>
> Kami ang may hawak ng gitna ng chain na ito: ginagawa naming **360 malilinis na distances** ang raw laser packets nang halos limang beses bawat segundo. I-pass ko kay **Rollan** para sa apat na trabaho ng firmware at sa hardware components namin."

---

### Slide 3 — The Job: Four Steps, in Order
- **Presenter:** Rollan Roi Nieva (~45s)
- **Paano i-deliver:** Ituro isa-isa ang `01 Spin`, `02 Listen`, `03 Build`, `04 Answer`, tapos i-highlight ang bottom line tungkol sa FreeRTOS.

> **Script:**
> "Thank you, Pincess. Kapag umandar na ang node namin, apat na hakbang ang ginagawa nito nang tuloy-tuloy:
> 1. **Spin:** Pinapaikot at hino-hold namin ang lidar sa **300 RPM**—within **±10 RPM**—mula sa standstill gamit ang maliit na PI control loop.
> 2. **Listen:** Nakikinig kami sa around **450 packets per second** gamit ang **DMA**. Kapag may packet na mali ang checksum, dina-drop namin agad—hinding-hindi kami nanghuhula ng distance.
> 3. **Build:** Inaayos namin ang mga valid packets para makabuo ng isang kumpletong ikot: **360 distances**, kung saan ang reading `i` ay eksaktong `i` degrees **counter-clockwise** mula sa harap ng robot.
> 4. **Answer:** Nagpapadala kami ng status every **100 milliseconds**, at kapag nag-request ng scan ang Group 3, ibinabato namin ang buong 360 distances, yung turn angle, at yung sukat ng kwarto.
>
> Ang maganda rito, **sabay-sabay tumatakbo ang apat na ito sa FreeRTOS**—tig-iisang thread para sa spin, pagbasa ng packets, status reporting, at scan requests."

---

### Slide 4 — Hardware: Components — and What Each One Is For
- **Presenter:** Rollan Roi Nieva (~55s)
- **Paano i-deliver:** Mag-scan pababa sa component table at mag-pause saglit sa safety components (`MOSFET`, `1N5819 diode`, `pull-down resistor`). *(Banggitin nang natural ang actual built values na AO3400 at 3.3 kΩ.)*

> **Script:**
> "Ito naman ang mga pangunahing components ng node namin at kung bakit kailangan ang bawat isa:
> - Ang **LDS02RR lidar** ang sumusukat ng distance bawat 1 degree, 360 points per ikot.
> - Ang **custom interface board** namin ang nagkokonekta ng lidar sa Nucleo, nagpapakain ng 5 V, at nagsu-switch sa motor. *(Note po: Rev C ang nasa slide table, pero sa actual built board namin ay Rev D na gamit ang pin-compatible na **AO3400** MOSFET at **3.3 kΩ** pull-down resistor.)*
> - Ang **logic-level MOSFET** (`AO3400`/`SI2302`) ang nagsisilbing electronic switch para ma-control ng 3.3-volt pin ng STM32 yung 5-volt motor gamit ang PWM, habang ang **1N5819 Schottky flyback diode** ang sumasalo sa voltage spike kapag namamatay yung motor.
> - Yung **gate pull-down resistor** (`3.3 kΩ` sa actual board) ay sobrang importante: kapag nagre-reset o nagbo-boot ang Nucleo, naka-pull-up ang pin `PB4` bilang JTAG reset. Pinapababa ng pull-down ang gate voltage nang ligtas sa ilalim ng threshold para **siguradong hindi iikot nang kusa ang motor habang nagre-reset**.
> - Ang **SN65HVD230** na 3.3 V CAN transceiver ang nagko-convert ng CAN pins ng F446 papunta sa two-wire CAN bus ng robot.
> - Ang **Nucleo-F446RE** (180 MHz, FreeRTOS) ang utak, at may **5 V supply** tayo na kaya ng ~1 A para sa motor—laging magkadugtong ang grounds.
>
> Dalawa sa mga pyesang ito—ang pull-down resistor at flyback diode—ay nandiyan para sa **safety**, hindi para sa bilis. Next, si **Ryan** naman ang magpapaliwanag ng scan geometry at CAN communication."

---

### Slide 5 — Measurement: One Scan Is 360 Numbers
- **Presenter:** Ryan Morao (~45s)
- **Paano i-deliver:** Ituro yung circular compass (`0°` harap, `90°` kaliwa, `180°` likod, `270°` kanan), sabay turo sa apat na callouts sa kaliwa.

> **Script:**
> "Thanks, Rollan. Paano ba namin binabasa ang isang scan? Simpleng-simple: **ang isang kumpletong scan ay 360 numbers lang—isang distance per degree paikot sa robot.**
> - **Reading `i`** ay ang distance na nasa **`i` degrees counter-clockwise** mula sa harap ng robot. Dito sa diagram: `0°` ang harap, `90°` ang kaliwa, `180°` ang likod, at `270°` ang kanan.
> - Kapag **0** ang reading, ibig sabihin **walang echo**—either masyadong malapit, masyadong malayo, o walang tumalbog na laser. Hindi kailanman totoong 0 mm distance ang zero.
> - Ang honest working range ng LDS02RR ay **150 mm hanggang 6,000 mm** (0.15 m to 6 m).
> - At isa sa pinaka-importanteng kinukuha namin bawat ikot ay ang **front distance**: ito yung pinakamalapit na valid point sa harap (within ±90°) na nasa loob ng **200 mm mula sa centerline** ng robot—ito ang ginagamit ng Group 3 para mag-STOP bago bumangga sa pader.
>
> Sa dulo, 360 dots ito paikot sa robot, at ang Group 3 ang gagawa ng floor plan gamit ang mga dots na ito."

---

### Slide 6 — Communication: CAN — One Pair of Wires, Everyone Listens
- **Presenter:** Ryan Morao (~45s)
- **Paano i-deliver:** Ituro ang tatlong nodes (`Group 1 drive`, `Group 2 lidar`, `Group 3 robot node`) na nakakabit sa iisang `CANH / CANL` line na may dalawang `120 Ω` sa dulo.

> **Script:**
> "Paano naman namin pinapasa ang mga numerong ito sa ibang groups? Gamit ang **CAN bus**—iisang pares ng wire (`CANH` at `CANL`) sa bilis na **500 kbit/s** kung saan **lahat ng board nakikinig sa bawat frame**.
>
> Limang rules lang ang nagpapagana dito:
> 1. **The ID says what it is:** Bawat frame may 11-bit ID, at iisa lang ang pwedeng mag-send sa bawat ID. Pipiliin lang ng bawat receiver kung anong ID ang kailangan niya.
> 2. **Lower ID wins:** Kapag nagkasabay magpadala, laging panalo ang mas mababang ID sa hardware arbitration—kaya ang **`0x010 STOP`** ay laging mauuna, at laging maghihintay ang 120-frame scan burst naming **`0x380`**.
> 3. **Two resistors only:** Dalawang **120 Ω** termination resistors lang sa dalawang physical ends ng bus—kaya kapag sinukat ng multimeter habang naka-off ang power, dapat around **60 Ω** ang reading across `CANH` at `CANL`.
> 4. **Silence is a signal:** Walang IP address at walang handshake—kapag tumigil magpadala ng frames ang isang board, alam agad ng iba na offline o dead na siya.
>
> Dahil dito, pwedeng tanggalin o ikabit ang kahit anong board nang hindi nire-reprogram ang iba—kaya nakakagawa ng iisang robot ang tatlong magkakaibang teams."

---

### Slide 7 — Communication: The Frames We Send and Read
- **Presenter:** Ryan Morao (~50s)
- **Paano i-deliver:** Ituro ang unang 2 rows (`0x180`, `0x200` na binabasa natin), tapos yung susunod na 4 rows (`0x280`, `0x380`, `0x340`, `0x360` na pinapadala natin).

> **Script:**
> "Ito naman ang eksaktong anim na CAN frames sa kontrata na ginagamit ng Group 2:
> - **Dalawa ang binabasa namin:** **`0x180 ODOM`** every 50 ms galing sa Group 1 (pose at heading, para ikumpara sa turn angle namin), at **`0x200 SCAN_CMD`** galing sa Group 3 kapag nag-request sila ng scan na may sequence number.
> - **Apat ang pinapadala namin:** Una, **`0x280 LIDAR_STATUS`** every 100 ms na may RPM, front distance, state, at last scan number—ito ang heartbeat namin. Tapos kapag may `SCAN_CMD`, nagpapadala kami ng **120 frames ng `0x380 SCAN_DATA`** (3 distances per frame = buong 360°), kasunod ang **`0x340 SCAN_END`** na may turn angle, correlation, at corrected heading, at panghuli ang **`0x360 ROOM`** na may room length at width in millimeters.
>
> Ang buong scan burst ay **122 frames** lahat at nakakaalis sa loob lang ng **~25 milliseconds**. At dahil pinakamababa ang priority nito kumpara sa `STOP`, `DRIVE_CMD`, at `LIDAR_STATUS`, hindi nito kailanman nade-delay ang safety commands. Fixed din sa shared contract ang bawat byte layout kaya walang group na pwedeng magbago nang mag-isa.
>
> Next, si **Myca** naman para sa work packages namin at kung ano ang hitsura ng bench output."

---

### Slide 8 — The Team: How the Four Work Packages Fit
- **Presenter:** Myca Roncales (~45s)
- **Paano i-deliver:** Ituro ang apat na quadrants: `Hardware`, `Firmware`, `DSP`, at `Computer architecture`, at banggitin ang requirement ID ng bawat isa.

> **Script:**
> "Thank you, Ryan. Para ma-cover lahat ng tatlong courses sa project, hinati namin ang trabaho sa **apat na work packages**:
> 1. **Hardware (`LID-1, LID-8`):** Pag-identify ng limang pads ng lidar gamit ang multimeter bago mag-power, pag-design at paggawa ng sariling interface board, at pag-mount ng lidar mast.
> 2. **Firmware (`LID-2` to `LID-7`):** CubeMX setup, circular DMA receiver na may checksum check, 300 RPM PI control loop, CAN status heartbeat, at ang 122-frame scan burst.
> 3. **DSP (`DSP-L`):** Pagkuha ng turn angle sa pagitan ng dalawang scans gamit ang normalized circular cross-correlation—mula protractor recordings, Python reference, hanggang sa eksaktong float computation sa F446 board.
> 4. **Computer Architecture (`CAO-L`):** Pagsukat ng CPU cycles per received byte—kinukumpara ang one-interrupt-per-byte laban sa circular DMA, pati CPU share at time budget.
>
> Bawat package ay nagtatapos sa konkretong bench test at sukat na numero—unit tests muna bawat grupo bago isama sa buong robot."

---

### Slide 9 — Standalone Test: Alone on the Bench — The Expected Output
- **Presenter:** Myca Roncales (~50s)
- **Paano i-deliver:** Ituro ang 4-item bench chain sa taas (`Lidar` → `Interface board` → `Nucleo` → `Laptop`), tapos ituro mismo yung terminal output box at ang 6 na label sa baba.

> **Script:**
> "Kapag tini-test namin ang Group 2 nang **mag-isa sa bench**, ito lang ang kailangan: ang LDS02RR lidar, interface board, Nucleo-F446RE, laptop via USB serial, isang 5 V bench supply, at para sa CAN test, isang spare ESP32 na nagra-run ng `can_stub`—wala pang robot, walang Wi-Fi, walang dashboard.
>
> Every second, nagpi-print ang Nucleo ng ganitong **iisang linya** sa ST-LINK USB serial port—ito ang buong raw-data output namin:
> - **`pk 451/s ok 450 bad 1`** — total packets per second, ilan ang valid, at ilan ang bagsak sa checksum.
> - **`rev 5 (90 pk)`** — limang kumpletong ikot per second (isang ikot every 200 ms), 90 packets bawat ikot.
> - **`rpm 300.2` at `duty 58%`** — patunay na naka-lock ang PI spin loop sa target na 300 RPM.
> - **`state 1`** — ibig sabihin `READY`, umiikot nang maayos at gumagawa ng valid data.
> - **`front 812`** — ang pinakamalapit na bagay sa harap ay 812 mm ang layo.
> - **`can tx 10 fail 0 rx 0` at `uart err 0`** — bilang ng naipadalang CAN frames (10 per second para sa 100 ms status) at kumpirmasyong walang failed CAN frames o UART overrun errors.
>
> I-pass ko kay **Rollan** para i-discuss kung ano ang target numbers sa bawat test at ano ang hindi pa makikita kapag standalone."

---

### Slide 10 — Standalone Test: What Those Results Should Be
- **Presenter:** Rollan Roi Nieva (~50s)
- **Paano i-deliver:** Mag-walk down nang mabilis sa 7 rows ng table (`LID-2` hanggang `CAO-L`)—huwag basahin nang literal, sabihin lang yung target at ano ang pinapatunayan nito.

> **Script:**
> "Thanks, Myca. Ito ang pitong sukatan na isinusulat namin sa spec sheet at pinapatunayan sa bench test:
> - **`LID-2`:** Umabot at mag-hold sa **300 ± 10 RPM** mula standstill kahit wala pang packets sa simula—patunay na gumagana ang kick + PI control.
> - **`LID-3`:** Around **450 pk/s**, `bad ≈ 0`, at **`uart err = 0`**—patunay na malinis ang DMA reception at nadro-drop ang corrupt packets.
> - **`LID-5 / LID-9`:** Kapag may kahon sa harap, lalabas sa index `0`; sa kaliwa, malapit sa `90`; at ang wall distances ay pasok sa **`max(50 mm, 2%)`**—patunay na tama ang orientation at scale.
> - **`LID-6`:** May tamang front distance sa bawat `LIDAR_STATUS` (halimbawa, `812` para sa pader na 812 mm)—ready na ang data para sa wall-stop rule ng Group 3.
> - **`LID-4`:** Isang `SCAN_CMD` mula sa `can_stub` ay sasagutin ng kumpletong **120 `SCAN_DATA`, `SCAN_END`, at `ROOM`**.
> - **`DSP-L`:** Kapag inikot nang 45° by hand, magre-report ang `SCAN_END` ng **`45° ± 3°`**—patunay na gumagana ang cross-correlation.
> - **`CAO-L`:** Measured cycles per byte ng interrupt-per-byte vs. DMA at CPU share sa 9,900 B/s—patunay na justified ang DMA design.
>
> Sa `can_stub`, makikita mismo sa terminal yung parehong frames na dumarating—nagde-decode siya ng frames, pero hindi pa siya nagdo-drawing ng mapa."

---

### Slide 11 — Standalone Test: What You Will Not See — and Why
- **Presenter:** Rollan Roi Nieva (~40s)
- **Paano i-deliver:** Ituro ang 4 cards (`No map`, `No movement`, `No remote`, `Not a room yet`) nang kalmado at confident—i-frame ito bilang malinaw na subsystem boundary, hindi kulang.

> **Script:**
> "Mahalaga ring maging malinaw kung ano ang **hindi makikita** kapag mag-isa lang sa bench ang Group 2—at bakit:
> 1. **No map:** Wala pa sa bus ang dashboard laptop, kaya ring of 360 distances around one point lang ang meron tayo, hindi pa floor plan.
> 2. **No movement:** Wala pa ang Group 1 drive chassis kaya hindi umaandar ang robot—paulit-ulit lang ang scan at malapit sa `0°` ang turn angle maliban kung iikot namin by hand.
> 3. **No remote:** Walang Wi-Fi o MQTT sa board namin; galing lahat ng test command sa `can_stub` o sa blue button (`B1`) sa Nucleo.
> 4. **Not a room yet:** Ang `ROOM` frame ay nangangailangan ng apat na totoong pader; sa magulong bench, magbabalik lang siya ng numero pero hindi pa tunay na room measurement.
>
> **Walang sira o kulang dito**—sadyang nasa Group 1 ang pose at nasa Group 3 ang remote, network, at mapa. Ang trabaho ng Group 2 ay siguraduhing tama ang 360 numbers at laging on time sa CAN bus. Balik kay **Pincess** para ipakita kung paano ito nagsasama-sama sa buong robot at para sa summary."

---

### Slide 12 — Together: Joined — Our Numbers Become the Map
- **Presenter:** Pincess Tolibas (~40s)
- **Paano i-deliver:** I-trace ang 4 boxes (`A scan` + `A pose` → `The robot node` → `The dashboard`), ituro saglit ang dalawang formula (`X` at `Y`), at banggitin ang 300 mm stop rule at turn angle.

> **Script:**
> "Thank you, Rollan. Ngayon, kapag pinagsama na ang tatlong grupo sa iisang robot, ganito nagiging mapa ang mga numero namin:
>
> Galing sa **Group 2** ang **360 distances**; galing sa **Group 1** ang **pose (`x, y, heading`)**; pinagsasama sila ng **Group 3 robot node** gamit ang polar-to-Cartesian formula: **`X = x + d · cos(h + i)`** at **`Y = y + d · sin(h + i)`**, tapos idino-drawing ng **dashboard** ang buong floor plan ng kwarto sa laptop.
>
> Bukod sa mapa, dalawa pang crucial na tulong ang binibigay ng Group 2:
> - Una, ang **front distance** na nagpapagana sa **300 mm wall-stop rule**—kapag may humarang sa loob ng 300 mm habang umaabante, magpapadala agad ng `STOP` ang Group 3.
> - Pangalawa, ang **turn angle** mula sa DSP—kapag umikot ang robot sa pwesto, nakikita ng lidar kung ilang degrees talaga siya umikot para hindi mag-smear o bumaliko ang mapa kapag nag-slip ang gulong."

---

### Slide 13 — Summary: Three Things to Remember
- **Presenter:** Pincess Tolibas (~35s)
- **Paano i-deliver:** Mag-pause nang bahagya sa bawat isa sa 3 key takeaways, tapos mag-gesture sa buong team habang nag-oopen for Q&A.

> **Script:**
> "Para po mag-iwan ng tatlong bagay na madaling tandaan tungkol sa Group 2:
> 1. **We measure, we do not decide.** Ginagawa naming 360 mapagkakatiwalaang distances ang umiikot na laser sa 300 RPM, at nagre-report kami sa bus sampung beses kada segundo.
> 2. **One language for three boards.** Iisang CAN contract, fixed IDs at byte layouts, lower ID always wins, iisang sender per ID, at 120 Ω termination sa dalawang dulo lang.
> 3. **Tested alone, useful together.** Sa bench, napapatunayan namin ang node namin gamit ang mga numero; kapag kasama na ang Group 1 at Group 3, ang mga numerong 'yon ang nagiging mapa ng kwarto.
>
> Maraming salamat po sa pakikinig! Ready na po kaming lahat para sa mga tanong ninyo."

---

## Need-to-Know Guide (Study Sheet for Oral Q&A)

### 1. Must-Memorize Numbers & Formulas (At a Glance)

| Topic | Exact Value / Formula | Why It Matters |
| :--- | :--- | :--- |
| **MCU & RTOS** | STM32F446RE @ **180 MHz** (`APB1 = 45 MHz`, `APB2 = 90 MHz`), FreeRTOS 1 kHz tick, 4 threads | `lidar_rx` (High), `spin` (AboveNormal, **HARD 20 ms**), `status` (Normal, 100 ms), `scan` (BelowNormal) |
| **Lidar Stream** | **115,200 baud**, **22 B/packet**, **90 packets/rev**, 4 readings/packet = 360° | At **300 RPM** (5 rev/s): **450 pk/s = 9,900 B/s** (1 byte every **101 µs**) |
| **Spin Control (`LID-2`)** | Target **300 ± 10 RPM**, **10 kHz PWM** (`PB4` / `TIM3_CH1`), period **20 ms**, 60% kick, `Kp = 0.003`, `Ki = 0.001` | Zero UART packets at standstill → 60% open-loop kick + pre-loaded integrator (`0.60`) for bumpless handoff; State 4 FAULT if no packets > 3 s |
| **Working Range & Angles** | Valid **150–6000 mm**; `0` = no echo; Reading `i` = **`i°` CCW** from front | `0°` front, `90°` left, `180°` back, `270°` right |
| **Front Distance (`LID-6`)** | Min `d cos(θ)` for `∣θ∣ < 90°` and lateral corridor **`∣d sin(θ)∣ ≤ 200 mm`** | Sent in `0x280 LIDAR_STATUS` every 100 ms; Group 3 sends `STOP` if **`< 300 mm`** while driving forward |
| **Accuracy (`LID-9`)** | Within **`max(50 mm, 2%)`** of tape measure | Checked at ~1 m and ~2 m on `0°/90°/180°/270°` and room length/width |
| **CAN Bus (`SYS-7`)** | **500 kbit/s**, 11-bit ID, **120 Ω** at two physical ends only → **`~60 Ω`** power off | Lower ID wins arbitration: `0x010 STOP` > `0x100 DRIVE_CMD` > `0x180 ODOM` > `0x200 SCAN_CMD` > `0x280 LIDAR_STATUS` > `0x340 SCAN_END` > `0x360 ROOM` > `0x380 SCAN_DATA` |
| **Scan Burst (`LID-4`)** | **122 frames total** (`120 × SCAN_DATA` + `1 × SCAN_END` + `1 × ROOM`) in **~25 ms** | Lowest CAN priority so safety frames are never delayed; `can_send_in_order()` keeps `0..119 → END → ROOM` in order |
| **Motor Switch (`LID-1`)** | `Q1 = AO3400` (SOT-23, low-side on `MOT-`), `D1 = 1N5819` flyback, `R1 = 100 Ω`, **`R2 = 3.3 kΩ`** | Beats `PB4` (`NJTRST`) 30–50 kΩ reset pull-up: $V_{GS} \le 3.3 \times \frac{3.3}{30+3.3} = \mathbf{0.327\text{ V}}$ (firmly OFF; `1.0 mA` when HIGH) |
| **Map Equation (Slide 12)** | **`X = x + d · cos(h + i)`**, **`Y = y + d · sin(h + i)`** | Converts robot-frame polar reading `(d, i)` + Group 1 pose `(x, y, h)` into room-frame `(X, Y)` |
| **DSP-L Turn Angle** | Normalized circular xcorr `r(t)` with means removed, `±30°` around ODOM, `1°` step (**±3°** target) | `b[j]` vs `a[(j + t) mod 360]`; `61 × 360 = 21,960` float MACs on FPU; invalid `0` filled with valid mean |
| **CAO-L DMA vs IRQ** | 1 IRQ/byte = **9,900 IRQ/s** (≥ 24 cycles HW stacking each) vs Circular DMA (512 B) = **~39 IRQ/s** | **256× fewer interrupts**; 512 B ring buffers **51.7 ms** (25.9 ms per half-buffer); `F446 = SISD`, `Robot = MIMD` |

---

### 2. Three Slide Watch-Outs (Huwag Magugulat Kapag Tinanong!)

1. **Slide 4 says `SI2302`, `rev C`, and `2.2 kΩ` — ano isasagot kapag napansin ng prof?**
   - *Answer:* "Sa early Rev C design po `SI2302` at `2.2 kΩ` ang nakalagay, pero sa final Rev D board namin ay **AO3400** (parehong SOT-23 pinout, `RDS(on) < 48 mΩ`, `VGS(th) min = 0.65 V`) at **`R2 = 3.3 kΩ`** ang actual na ginamit—parehong pinapatay ang motor on reset dahil `Vgs ≤ 0.327 V`, at mas magaan pa sa GPIO (`1.0 mA` vs `1.5 mA`)."
2. **Slide 2 & Slide 4 say "about 5.5 turns a second" pero Slide 9 shows `rev 5 (90 pk)` at 300 RPM — bakit?**
   - *Answer:* "Nominal free-run speed po ng LDS02RR ay ~5 to 5.5 Hz (~300–330 RPM), pero dahil naka-PI regulate kami sa eksaktong **300 RPM** (`LID-2`), eksaktong **5.0 rev/s × 90 packets = 450 pk/s = 9,900 B/s** ang nakikita sa bench log."
3. **Slide 9 shows `state 1` — ano yung ibig sabihin ng ibang `state` numbers (`0..4`)?**
   - *Memorize all 5:* `0 = SPINUP`, `1 = READY`, `2 = SCANNING`, `3 = SCAN_DONE` (held 1 s), `4 = FAULT` (no packets > 3 s).

---

### 3. Likely Oral Q&A (Grouped by Slide 8's Four Work Packages)

#### A. Hardware (`LID-1`, `LID-8`, `SYS-6`, `SYS-7`)
**Q1. Bakit kailangan i-multimeter muna ang 5 pads ng lidar (`+ - V G T`) bago mag-power?**
- *Answer:* Nag-iiba-iba ang pad order sa iba't ibang LDS02RR units. Chine-check muna namin na `+` to `-` ay ilang ohms (motor), `-` to `G` ay open circuit (para gumana ang low-side MOSFET), `V` to `G` ay walang short, at kapag pina-power ang `V/G` lang, nag-iidle ang `T` sa **~3.3 V** (safe para sa `PA10` nang walang level shifter). Hindi rin binubuksan ang lidar dahil may Class 1 laser.

**Q2. Bakit `3.3 kΩ` (hindi `10 kΩ`) ang gate pull-down `R2`, at ano ang trabaho ni `D1` (1N5819)?**
- *Answer:* Kapag nag-reset ang STM32, nagde-default si `PB4` sa JTAG `NJTRST` na may internal **30–50 kΩ pull-up**. Sa `10 kΩ`, aabot ng `0.825 V` ang gate (malapit sa threshold ng MOSFET, kaya iikot nang bahagya ang motor). Sa **`3.3 kΩ`**, hanggang **`0.327 V`** lang ang `Vgs`—siguradong OFF. Si **`D1` (1N5819)** naman ay flyback diode: kapag namatay ang MOSFET at 10 kHz, nagbibigay siya ng daanan sa inductive kick ($V = L \, di/dt$) pabalik sa `+5V` para hindi masira si `Q1`.

**Q3. Bakit bawal isaksak ang USB at `E5V` nang sabay, at bakit `~60 Ω` ang CAN bus kapag naka-off?**
- *Answer:* Kapag sabay ang USB (`U5V`) at `E5V`, maglalaban ang dalawang 5 V regulators at pwedeng mag-backfeed sa laptop—kaya **W1 OPEN** sa bench (USB) at **W1 CLOSED** (`JP5=E5V`, `JP1` out, no USB) sa robot. Sa CAN naman, **120 Ω** ang characteristic impedance ng twisted pair; dalawang `120 Ω` sa magkabilang dulo in parallel = **60 Ω** (kapag tatlo, bababa sa 40 Ω at mao-overload ang transceivers).

#### B. Firmware, Measurement & CAN (`LID-2` to `LID-7`, `SYS-1`, `SYS-2`)
**Q4. Bakit kailangan ng 60% open-loop kick sa spin control?**
- *Answer:* Kapag nakahinto ang LDS02RR, **zero UART packets** ang pinapadala nito kaya wala pang RPM feedback. Nagbibigay muna kami ng **60% PWM kick** habang naka-preload ang integrator sa `0.60`, tapos pagdating ng packets lilipat nang smooth (**bumpless handoff**) sa closed-loop PI every **20 ms** (`osDelayUntil`).

**Q5. Ano ang nangyayari kapag may corrupt packet o UART overrun (`ORE`)?**
- *Answer:* Kapag bagsak ang 15-bit XV-11 checksum, dina-drop ang packet (hindi kailanman hinuhulaan), dinadagdagan ang `bad` counter, at nire-replay ang bytes `1..21` para hanapin ang susunod na `0xFA` header. Kapag may HAL `ORE`, nire-restart ng error callback ang `HAL_UARTEx_ReceiveToIdle_DMA()` at nire-reset ang parser state.

**Q6. Paano nasisigurong hindi nade-delay ng 122-frame scan burst ang `STOP` o `LIDAR_STATUS`?**
- *Answer:* Sa CAN bus, **lower ID always wins** hardware arbitration: **`0x010 STOP`** at **`0x280 LIDAR_STATUS`** ay laging mauuna kaysa **`0x380 SCAN_DATA`**. Sa loob ng F446, naka-disable ang `TransmitFifoPriority` (ID-priority mode) at nasa **BelowNormal** thread ang `scan`, tapos `can_send_in_order()` ang nagpapanatili ng strict `0..119 → SCAN_END → ROOM` order.

**Q7. Bakit kailangan ng `X = x + d·cos(h + i)` at `Y = y + d·sin(h + i)` sa Slide 12?**
- *Answer:* Ang lidar reading `d` sa angle `i` ay naka-robot frame lang (relative sa harap ng robot). Para mailagay sa room map, idinadagdag muna ang robot heading `h` (`h + i`), kino-convert sa `(dx, dy)` via `cos/sin`, at idinadagdag sa robot position `(x, y)` galing sa Group 1 `ODOM`.

#### C. Digital Signal Processing (`DSP-L`)
**Q8. Paano kinukuha ang turn angle mula sa dalawang scans, at bakit `±30°` lang sa paligid ng ODOM?**
- *Answer:* Gumagamit kami ng **normalized circular cross-correlation `r(t)`** na tinanggalan ng mean: kinukumpara si `b[j]` kay `a[(j + t) mod 360]`. Tinatanggal ang mean para hindi mag-dominate ang malaking DC wall distance, at nino-normalize sa `[-1, +1]` para hindi depende sa laki ng kwarto. Nililimitahan sa **`±30°` around ODOM** dahil symmetric ang rectangular room sa **180°** (square room sa 90°)—si ODOM ang pumipili ng tamang lobe, si xcorr ang nagre-refine in **1° steps** (pasok sa **±3°** target).

**Q9. Ano ang ginagawa sa mga `0` (no-echo) readings sa cross-correlation, at bakit `float` sa F446?**
- *Answer:* Pinapalitan namin ang mga invalid `0` ng **mean ng valid readings** (`fill` rule), kaya pagkatapos tanggalin ang mean ay nagiging eksaktong `0` sila at walang bias. Naka-**`float`** ito dahil may hardware single-precision FPU ang Cortex-M4F (samantalang software-emulated at 10×+ mas mabagal ang `double`).

#### D. Computer Architecture & Organization (`CAO-L`)
**Q10. Bakit mas maganda ang circular DMA kaysa one-interrupt-per-byte sa 9,900 B/s?**
- *Answer:* Sa 1 IRQ/byte, may **9,900 interrupts/s** (every 101 µs) at bawat isa ay nagbabayad ng **≥ 24 clock cycles** para lang sa Cortex-M4F hardware stacking/unstacking (`12 + 12`) bukod pa sa ISR code. Sa **circular DMA (`DMA2_Stream2`)** na may **512 B ring**, hardware na ang naglilipat mula `USART1->DR` papuntang SRAM over the AHB bus matrix; **~39 IRQ/s** na lang ang CPU (**256× reduction**), at may **51.7 ms** buffer headroom ang ring.

**Q11. Ano ang Flynn's Taxonomy ng STM32F446 at ng buong robot, at paano gumagana ang Amdahl's Law dito?**
- *Answer:*
  - **Flynn (`CAO-5`):** Ang **STM32F446** mag-isa ay **SISD** (iisang core, scalar float FPU; data mover lang ang DMA, hindi second instruction stream). Ang **buong robot** (3 MCUs + laptop over CAN/MQTT) ay **distributed-memory MIMD**.
  - **Amdahl (`CAO-4`):** $S = \frac{1}{(1 - p) + p/s}$ — sa `scan` thread, ang `scan_turn()` (21,960 float MACs) ang dominant compute part `p`; kahit gawing infinitely fast (`s → ∞`), limited pa rin ang overall speedup sa `1/(1 - p)` dahil nandoon pa rin ang CAN burst.
  - **Flash / ART:** Sa 180 MHz, may **5 Flash wait states** ang F446, pero nama-mask ito ng ST **ART Accelerator** sa warm loops—kaya kailangan ng `n ≥ 10` runs (`DWT->CYCCNT`) na may mean, SD, min, max.
