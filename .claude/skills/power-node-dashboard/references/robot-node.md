# Robot node (ESP32): tasks, state machine, timeouts, scans, stop path

Everything here derives from spec Section 4 (contract) and Table 9. Where the contract is
silent (boot mode, seq policy, the STOP reason for a lost broker), choose, write the choice on
the spec sheet, and tell the other groups.

## Tasks (SYS-1: at least two, with stated priority and hard/soft deadline)

| Task | Core | Prio | Trigger | Work | Deadline |
|---|---|---|---|---|---|
| stop path | 1 | 24 (or the ISR itself) | button GPIO ISR | send STOP reason 1, set the `stopped` flag | hard, as short as measured (PWR-10) |
| can_rx | 1 | 21 | queue from TWAI `on_rx_done` | dispatch ODOM / LIDAR_STATUS / SCAN_* / ROOM, update timestamps | soft (but the queue must absorb a 122-frame burst) |
| control | 1 | 20 | `xTaskDelayUntil` 100 ms | mode machine, DRIVE_CMD, all timeout checks, STOP decisions | hard 100 ms |
| power | 1 | 15 | gptimer or `xTaskDelayUntil` at the stated ADC rate | sample, filter, decimate to 10 Hz (DSP-P), states, POWER every 1 s | soft |
| mqtt_pub | 0 | 5-10 | queue + 200 ms / 1 s timers | publish odom, telemetry, statuses, mode, scans | soft |
| mqtt events | 0 | (esp-mqtt task) | broker | parse `robot/remote/*`, post to control's queue | soft |

Rule: no task on core 1 ever calls an MQTT function or waits on a lock that an MQTT task holds.
Shared state (latest pose, timestamps, mode) lives behind one short-held mutex, or goes by queue.

## Mode state machine

```
                remote "manual"                  remote "auto" (OPT-1)
   STOPPED  ───────────────────▶  MANUAL  ◀──────────────────▶  AUTO
      ▲                              │                            │
      └──────── any STOP trigger ────┴────────────────────────────┘
```
- Boot state: choose. `stopped` is the safe choice: the remote must send `manual` before anything moves.
  Publish `robot/mode` (retained) on every change and on connect.
- On entering STOPPED: send STOP (once) with the reason, publish `stopped`, then DRIVE_CMD mode 0 every 100 ms.
  The drive ignores modes 1-3 until it sees mode 0, so mode 0 must actually go out.
- MANUAL: DRIVE_CMD mode 1, a = l, b = r from the latest `robot/remote/drive`, if it is younger than
  300 ms. Otherwise mode 0.
- Sequence numbers: keep the same seq while one continuous command runs (one drive stream, one move).
  Increment it when a new command starts (mode change, the remote resuming after a gap, each OPT-2 move or turn).

## Timeouts and STOP triggers (check them all in the 100 ms control task)

| Condition | Action | Reason byte |
|---|---|---|
| stop button | STOP (from the stop path, not the control task) | 1 |
| `robot/remote/cmd` = stop | STOP | 2 |
| POWER state critical | STOP | 3 |
| front distance (LIDAR_STATUS) < 300 mm and != 0 **while moving forward** (commanded l + r > 0) | STOP | 4 |
| no ODOM for 500 ms | STOP | 5 |
| broker lost (`MQTT_EVENT_DISCONNECTED`) | STOP | choose (contract silent) |
| manual, no `robot/remote/drive` for 300 ms | mode 0 (no STOP) | - |
| no ODOM / LIDAR_STATUS for 500 ms | publish drive / lidar status `offline` | - |

Timestamps come from `esp_timer_get_time()`, stored when each frame or message arrives.

## Scan assembly (PWR-3, PWR-11)

```c
typedef struct {
    uint8_t  seq;                  // the SCAN_CMD seq we sent
    int16_t  x, y, h_cdeg;         // ODOM pose held when SCAN_CMD was sent
    uint16_t d[360];
    uint32_t blocks[4];            // 120-bit mask of SCAN_DATA blocks seen
    bool     have_end, have_room;
    int16_t  turn, corr_e4, hc;
    uint16_t length, width;
    int64_t  started_us;
} scan_asm_t;
```
1. On remote `scan` in manual: send mode 0, then SCAN_CMD(seq+1). Fill `seq`, the pose and `started_us`. Clear the rest.
2. SCAN_DATA with the matching seq: write readings 3k..3k+2 and set bit k. Ignore other seqs.
3. SCAN_END, then ROOM with the matching seq: store the fields.
4. Complete when all 120 bits are set and both END and ROOM arrived. Build the JSON and queue it to mqtt_pub. Otherwise,
   after a timeout (e.g. 1 s), **drop it without publishing** and log which blocks were missing.
5. JSON: `{"seq","x","y","h" (degrees),"rpm" (from LIDAR_STATUS / 10),"d":[360],"turn","corr" (corr_e4/10000),
   "length","width"}` plus `"hc"` if != 0x7FFF. About 2 KB, so set esp-mqtt's buffer sizes to match.

## Status topics

- `robot/power/status`: will `offline`; publish `online` retained in `MQTT_EVENT_CONNECTED` (SYS-4).
- `robot/drive/status`, `robot/lidar/status`: retained, QoS 1, published on change and again on every (re)connect.
- `robot/drive/odom`: QoS 0 every 200 ms from the latest ODOM (decimate the 50 ms frames, don't forward all of them).
- `robot/power/telemetry`: QoS 0 every 1 s, `"state"` as the string "ok" / "low" / "critical".

## The stop path (PWR-10, CAO-P)

Two designs. Measure both and settle on one (CAO-P-2/3):
- **A: transmit from the ISR.** GPIO ISR (IRAM) -> `twai_node_transmit` (ISR-safe) on a static STOP frame.
  Shortest path. The mode change is done later by the control task, which sees a flag.
- **B: ISR -> task.** GPIO ISR -> `vTaskNotifyGiveFromISR` -> priority-24 task on core 1 -> transmit.
  Adds the task-wake time, but keeps the ISR trivial.

Timestamps: `esp_timer_get_time()` as the ISR's first statement, and again in `on_tx_done` (the driver's
report that STOP was sent). Cases (CAO-P-1): the first press after reset (cold flash cache), and a press
during telemetry at least 10 s after the last one. Split the path into handler / task wake / send for
Amdahl (CAO-P-2). OPT-11 moves the path's code into IRAM (`IRAM_ATTR`), counts the 32-byte cache
blocks it spans from the map file (`build/<project>.map`), and compares the gain with Amdahl's prediction.

## Bench checklist

- [ ] `mosquitto_sub -t "robot/#" -v` shows `robot/power/status online` (retained) after boot. Pull the
      robot node's power and `offline` appears within ~15 s (1.5 x keepalive).
- [ ] `tools/mqtt_stub.py --play remote`: drive, then stop typing -> mode 0 within 300 ms. `scan` -> mode 0, then SCAN_CMD on the CAN stub.
- [ ] Laptop Wi-Fi off while driving -> mode 0 within 500 ms (PWR-9), and STOP once the broker loss is detected.
- [ ] CAN stub withholds one SCAN_DATA -> no `robot/lidar/scan` published.
- [ ] CAN stub stops ODOM -> STOP reason 5 and `robot/drive/status offline` within 1 s.
