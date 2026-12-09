/*
 * test_robot_node.c - Host unit tests for Group 3 robot_node pure C modules:
 *   - robot_can.h   (pack/unpack contract)
 *   - node_logic.c  (modes, DRIVE_CMD 300 ms timeout, all STOP rules, node status)
 *   - scan_asm.c    (120-block scan assembly, withheld-frame drop, JSON output)
 *   - power_dsp.c   (57-tap float32 FIR decimator + battery hysteresis)
 *
 * Also optionally emits:
 *   --dsp-csv <path>   : 100 Hz (seq,x,y) CSV from the exact C FIR filter for compare_board.py
 *   --scan-json <path> : one serialized robot/lidar/scan JSON for dashboard/core.py parse_scan()
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "node_logic.h"
#include "power_dsp.h"
#include "robot_can.h"
#include "scan_asm.h"

static int s_tests_passed = 0;

#define RUN_TEST(fn) do { fn(); s_tests_passed++; printf("  [PASS] %s\n", #fn); } while (0)

/* ---------------- 1. CAN contract tests ---------------- */
static void test_can_pack_unpack(void)
{
    uint8_t buf[8];

    rc_odom_t o_in = { .x_mm = -1234, .y_mm = 2500, .heading_cdeg = -9050, .state = RC_ODOM_MOVING, .cmd_seq = 42 };
    uint8_t dlc = rc_pack_odom(&o_in, buf);
    assert(dlc == RC_DLC_ODOM);
    rc_odom_t o_out;
    assert(rc_unpack_odom(buf, dlc, &o_out));
    assert(o_out.x_mm == -1234 && o_out.y_mm == 2500 && o_out.heading_cdeg == -9050);
    assert(o_out.state == RC_ODOM_MOVING && o_out.cmd_seq == 42);
    assert(!rc_unpack_odom(buf, dlc - 1U, &o_out));

    rc_drive_cmd_t d_in = { .mode = RC_MODE_SPEEDS, .seq = 7, .a = 200, .b = -150 };
    dlc = rc_pack_drive_cmd(&d_in, buf);
    assert(dlc == RC_DLC_DRIVE_CMD);
    rc_drive_cmd_t d_out;
    assert(rc_unpack_drive_cmd(buf, dlc, &d_out));
    assert(d_out.mode == RC_MODE_SPEEDS && d_out.seq == 7 && d_out.a == 200 && d_out.b == -150);

    /* SCAN_END optional hc_cdeg */
    rc_scan_end_t se_in = { .seq = 9, .turn_deg = -90, .corr_e4 = 9876, .hc_cdeg = (int16_t)RC_HC_NONE };
    dlc = rc_pack_scan_end(&se_in, buf);
    rc_scan_end_t se_out;
    assert(rc_unpack_scan_end(buf, 5, &se_out));
    assert(se_out.seq == 9 && se_out.turn_deg == -90 && se_out.corr_e4 == 9876);
    assert(se_out.hc_cdeg == (int16_t)RC_HC_NONE);
}

/* ---------------- 2. Node logic & safety tests ---------------- */
static void test_boot_and_manual_drive_timeout(void)
{
    node_logic_t nl;
    node_tick_out_t out;
    node_logic_init(&nl, RC_STOP_REMOTE);

    /* Boot in STOPPED -> sends DRIVE_CMD mode 0 */
    node_logic_tick(&nl, 100000LL, &out);
    assert(nl.mode == NODE_MODE_STOPPED);
    assert(out.send_drive_cmd && out.drive_cmd.mode == RC_MODE_HOLD);
    assert(!out.send_stop);

    /* Bring drive & lidar online */
    rc_odom_t odom = { .x_mm = 100, .y_mm = 200, .heading_cdeg = 4500, .state = RC_ODOM_HOLDING, .cmd_seq = 0 };
    rc_lidar_status_t lidar = { .speed_drpm = 3005, .front_mm = 1500, .state = RC_LIDAR_READY, .last_scan_seq = 0 };
    node_logic_on_odom(&nl, &odom, 200000LL);
    node_logic_on_lidar(&nl, &lidar, 200000LL);
    node_logic_on_broker_state(&nl, true);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);

    node_logic_tick(&nl, 200000LL, &out);
    assert(out.drive_status_changed && out.drive_online);
    assert(out.lidar_status_changed && out.lidar_online);
    assert(out.mode_changed && out.new_mode == NODE_MODE_MANUAL);
    assert(out.drive_cmd.mode == RC_MODE_HOLD); /* no remote drive yet */

    /* Drive stream at t=250 ms -> mode 1 at t=300 ms */
    node_logic_on_remote_drive(&nl, 200, 200, 250000LL);
    node_logic_on_odom(&nl, &odom, 300000LL);
    node_logic_on_lidar(&nl, &lidar, 300000LL);
    node_logic_tick(&nl, 300000LL, &out);
    assert(out.drive_cmd.mode == RC_MODE_SPEEDS);
    assert(out.drive_cmd.a == 200 && out.drive_cmd.b == 200);
    uint8_t seq1 = out.drive_cmd.seq;

    /* Continue stream at t=400 ms -> same seq */
    node_logic_on_remote_drive(&nl, 200, 150, 350000LL);
    node_logic_on_odom(&nl, &odom, 400000LL);
    node_logic_tick(&nl, 400000LL, &out);
    assert(out.drive_cmd.mode == RC_MODE_SPEEDS && out.drive_cmd.seq == seq1);

    /* Silence > 300 ms (last remote drive at 350 ms, now 700 ms -> 350 ms age) -> mode 0, NO STOP (PWR-9) */
    node_logic_on_odom(&nl, &odom, 700000LL);
    node_logic_tick(&nl, 700000LL, &out);
    assert(!out.send_stop);
    assert(nl.mode == NODE_MODE_MANUAL);
    assert(out.drive_cmd.mode == RC_MODE_HOLD);
    assert(out.drive_cmd.seq != seq1);
}

static void test_all_stop_triggers(void)
{
    node_logic_t nl;
    node_tick_out_t out;
    rc_odom_t odom = { 0 };
    rc_lidar_status_t lidar = { .speed_drpm = 3000, .front_mm = 1000, .state = RC_LIDAR_READY };

    /* A. Wall ahead (< 300 mm while moving forward -> STOP reason 4) */
    node_logic_init(&nl, RC_STOP_REMOTE);
    node_logic_on_broker_state(&nl, true);
    node_logic_on_odom(&nl, &odom, 100000LL);
    node_logic_on_lidar(&nl, &lidar, 100000LL);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_tick(&nl, 100000LL, &out);

    /* Reversing near wall MUST NOT trigger wall STOP */
    lidar.front_mm = 250;
    node_logic_on_odom(&nl, &odom, 200000LL);
    node_logic_on_lidar(&nl, &lidar, 200000LL);
    node_logic_on_remote_drive(&nl, -150, -150, 190000LL);
    node_logic_tick(&nl, 200000LL, &out);
    assert(!out.send_stop && nl.mode == NODE_MODE_MANUAL);

    /* Moving forward with front_mm = 250 -> STOP reason 4 */
    node_logic_on_odom(&nl, &odom, 300000LL);
    node_logic_on_lidar(&nl, &lidar, 300000LL);
    node_logic_on_remote_drive(&nl, 200, 200, 290000LL);
    node_logic_tick(&nl, 300000LL, &out);
    assert(out.send_stop && out.stop_reason == RC_STOP_WALL);
    assert(nl.mode == NODE_MODE_STOPPED && out.drive_cmd.mode == RC_MODE_HOLD);

    /* B. ODOM silent > 500 ms -> drive offline + STOP reason 5 (PWR-11) */
    lidar.front_mm = 1200;
    node_logic_on_odom(&nl, &odom, 400000LL);
    node_logic_on_lidar(&nl, &lidar, 400000LL);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_tick(&nl, 400000LL, &out);
    assert(nl.mode == NODE_MODE_MANUAL);

    node_logic_on_lidar(&nl, &lidar, 950000LL);
    node_logic_tick(&nl, 950000LL, &out);   /* 550 ms since ODOM */
    assert(out.drive_status_changed && !out.drive_online);
    assert(out.send_stop && out.stop_reason == RC_STOP_NODE_SILENT);
    assert(nl.mode == NODE_MODE_STOPPED);

    /* C. Hardware button stop -> transitions to STOPPED without duplicate CAN STOP */
    node_logic_on_odom(&nl, &odom, 1000000LL);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_tick(&nl, 1000000LL, &out);
    assert(nl.mode == NODE_MODE_MANUAL);

    node_logic_on_button_stop(&nl);
    node_logic_on_odom(&nl, &odom, 1100000LL);
    node_logic_tick(&nl, 1100000LL, &out);
    assert(!out.send_stop);   /* stop_path ISR/prio-24 already sent STOP(1) */
    assert(nl.mode == NODE_MODE_STOPPED && out.mode_changed);

    /* D. Broker lost -> STOP with configured broker_lost_reason */
    node_logic_on_odom(&nl, &odom, 1200000LL);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_tick(&nl, 1200000LL, &out);
    node_logic_on_broker_state(&nl, false);
    node_logic_on_odom(&nl, &odom, 1300000LL);
    node_logic_tick(&nl, 1300000LL, &out);
    assert(out.send_stop && out.stop_reason == RC_STOP_REMOTE);
    assert(nl.mode == NODE_MODE_STOPPED);

    /* E. Battery critical -> STOP reason 3 & refuses REMOTE_CMD_MANUAL */
    node_logic_on_broker_state(&nl, true);
    node_logic_on_odom(&nl, &odom, 1400000LL);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_tick(&nl, 1400000LL, &out);
    assert(nl.mode == NODE_MODE_MANUAL);

    node_logic_on_power_state(&nl, RC_POWER_CRITICAL);
    node_logic_on_odom(&nl, &odom, 1500000LL);
    node_logic_tick(&nl, 1500000LL, &out);
    assert(out.send_stop && out.stop_reason == RC_STOP_BATTERY);
    assert(nl.mode == NODE_MODE_STOPPED);

    node_logic_on_remote_cmd(&nl, REMOTE_CMD_MANUAL);
    node_logic_on_odom(&nl, &odom, 1600000LL);
    node_logic_tick(&nl, 1600000LL, &out);
    assert(nl.mode == NODE_MODE_STOPPED);
}

static void test_remote_parsers(void)
{
    assert(node_parse_remote_cmd("manual", 6) == REMOTE_CMD_MANUAL);
    assert(node_parse_remote_cmd(" scan\n", 6) == REMOTE_CMD_SCAN);
    assert(node_parse_remote_cmd("stop", 4) == REMOTE_CMD_STOP);
    assert(node_parse_remote_cmd("auto", 4) == REMOTE_CMD_AUTO);
    assert(node_parse_remote_cmd("start", 5) == REMOTE_CMD_START);
    assert(node_parse_remote_cmd("bogus", 5) == REMOTE_CMD_NONE);

    int16_t l = 0, r = 0;
    const char *js = "{\"l\": 200, \"r\": -150}";
    assert(node_parse_remote_drive_json(js, strlen(js), &l, &r));
    assert(l == 200 && r == -150);
    assert(!node_parse_remote_drive_json("{\"l\": 200}", 10, &l, &r));
}

/* ---------------- 3. Scan assembly & JSON tests ---------------- */
static void test_scan_assembly(const char *json_out_path)
{
    scan_asm_t sa;
    rc_odom_t held = { .x_mm = 1200, .y_mm = -450, .heading_cdeg = 9025, .state = RC_ODOM_HOLDING };
    scan_asm_start(&sa, 5, &held, 3012, 1000000LL);

    /* Wrong seq must be ignored */
    rc_scan_data_t wrong = { .seq = 4, .block = 0, .d_mm = { 1000, 1000, 1000 } };
    assert(!scan_asm_on_data(&sa, &wrong));
    assert(sa.blocks_seen == 0);

    /* Feed 119 blocks (skip block 42) + END + ROOM -> MUST NOT complete (PWR-11) */
    for (uint8_t b = 0; b < RC_SCAN_BLOCKS; b++) {
        if (b == 42U) { continue; }
        rc_scan_data_t sd = { .seq = 5, .block = b, .d_mm = { 2000, 2005, 2010 } };
        assert(!scan_asm_on_data(&sa, &sd));
    }
    rc_scan_end_t se = { .seq = 5, .turn_deg = 90, .corr_e4 = 9875, .hc_cdeg = 8950 };
    rc_room_t rm = { .seq = 5, .length_mm = 4005, .width_mm = 3004 };
    assert(!scan_asm_on_end(&sa, &se));
    assert(!scan_asm_on_room(&sa, &rm));
    assert(!scan_asm_is_complete(&sa));
    assert(scan_asm_missing_blocks(&sa) == 1);
    assert(!scan_asm_timed_out(&sa, 2000000LL, SCAN_ASM_TIMEOUT_US));
    assert(scan_asm_timed_out(&sa, 2600000LL, SCAN_ASM_TIMEOUT_US));

    /* Now supply the missing block 42 -> completes immediately */
    rc_scan_data_t last = { .seq = 5, .block = 42, .d_mm = { 0, 1995, 2000 } };
    assert(scan_asm_on_data(&sa, &last));
    assert(scan_asm_is_complete(&sa));
    assert(scan_asm_missing_blocks(&sa) == 0);

    char json[SCAN_JSON_BUF_SIZE];
    int n = scan_asm_to_json(&sa, json, sizeof(json));
    assert(n > 500 && n < SCAN_JSON_BUF_SIZE);
    assert(strstr(json, "\"seq\":5") != NULL);
    assert(strstr(json, "\"x\":1200,\"y\":-450,\"h\":90.25") != NULL);
    assert(strstr(json, "\"rpm\":301.2") != NULL);
    assert(strstr(json, "\"corr\":0.9875") != NULL);
    assert(strstr(json, "\"length\":4005,\"width\":3004") != NULL);
    assert(strstr(json, "\"hc\":89.50") != NULL);

    if (json_out_path != NULL) {
        FILE *fp = fopen(json_out_path, "w");
        assert(fp != NULL);
        fprintf(fp, "%s\n", json);
        fclose(fp);
    }
}

/* ---------------- 4. DSP-P FIR + hysteresis tests ---------------- */
static void test_power_dsp_and_hysteresis(const char *csv_out_path)
{
    power_dsp_t p;
    power_dsp_init(&p);

    FILE *fp = NULL;
    if (csv_out_path != NULL) {
        fp = fopen(csv_out_path, "w");
        assert(fp != NULL);
        fprintf(fp, "seq,x,y\n");
    }

    /* Deterministic pseudo-random noise (LCG) + load sag scenario at 100 Hz for 20 s */
    uint32_t rng = 123456789U;
    bool saw_low = false;
    bool saw_recovered_ok = false;
    bool saw_crit = false;

    for (int i = 0; i < 2000; i++) {
        float t = (float)i / (float)DSP_P_FS_HZ;
        float v_pack = 10900.0f;
        /* Brief 100 ms motor-start inrush sag to 10.35 V (< 10.50 V): must NOT flip state */
        if (t >= 3.0f && t < 3.10f) { v_pack -= 550.0f; }
        /* Sustained drop below LOW (10.50 V) */
        else if (t >= 6.0f && t < 10.0f) { v_pack = 10300.0f; }
        /* Bounce inside hysteresis band (10.62 V < 10.75 V): must STAY LOW */
        else if (t >= 10.0f && t < 13.0f) { v_pack = 10620.0f; }
        /* Recovery above LOW + HYST (10.90 V > 10.75 V): returns to OK */
        else if (t >= 13.0f && t < 16.0f) { v_pack = 10900.0f; }
        /* Critical drop (< 9.90 V) */
        else if (t >= 16.0f && t < 18.0f) { v_pack = 9750.0f; }
        /* Rebound after critical (11.50 V): latches CRITICAL */
        else if (t >= 18.0f) { v_pack = 11500.0f; }

        rng = rng * 1664525U + 1013904223U;
        float noise = ((float)(rng >> 16) / 32768.0f - 1.0f) * 80.0f;
        float x_pack = v_pack + noise;
        float x_rail = 5000.0f + noise * 0.2f;

        bool produced = power_dsp_step(&p, x_pack, x_rail);
        if (fp != NULL) {
            if (produced) {
                fprintf(fp, "%d,%.6f,%.6f\n", i, (double)x_pack, (double)p.pack_mv_flt);
            } else {
                fprintf(fp, "%d,%.6f,\n", i, (double)x_pack);
            }
        }

        if (produced) {
            /* During and right after the brief 180 ms motor sag (t < 5.5 s), must remain OK */
            if (t < 5.5f) {
                assert(p.state == RC_POWER_OK);
            }
            if (t >= 8.0f && t < 9.5f) {
                assert(p.state == RC_POWER_LOW);
                saw_low = true;
            }
            if (t >= 11.0f && t < 12.5f) {
                /* Hysteresis holds LOW at 10.62 V */
                assert(p.state == RC_POWER_LOW);
            }
            if (t >= 14.5f && t < 15.5f) {
                assert(p.state == RC_POWER_OK);
                saw_recovered_ok = true;
            }
            if (t >= 17.5f) {
                /* Latches CRITICAL even after rebound at t >= 18 s */
                assert(p.state == RC_POWER_CRITICAL);
                saw_crit = true;
            }
        }
    }

    if (fp != NULL) {
        fclose(fp);
    }

    assert(saw_low && saw_recovered_ok && saw_crit);
    rc_power_t can_p = power_dsp_to_can(&p);
    assert(can_p.state == RC_POWER_CRITICAL);
    assert(can_p.rail5_mv >= 4900U && can_p.rail5_mv <= 5100U);
}

static void test_auto_mode_opt1(void)
{
    assert(node_parse_remote_cmd("auto", 4) == REMOTE_CMD_AUTO);
    assert(node_parse_remote_cmd("start\n", 6) == REMOTE_CMD_START);
    assert(strcmp(node_mode_str(NODE_MODE_AUTO), "auto") == 0);

    node_logic_t nl;
    node_tick_out_t out;
    node_logic_init(&nl, RC_STOP_REMOTE);
    int64_t t = 1000000LL;

    rc_odom_t odom = { .x_mm = 2000, .y_mm = 1500, .heading_cdeg = 0, .state = RC_ODOM_HOLDING };
    rc_lidar_status_t lidar = { .speed_drpm = 3000, .front_mm = 1500, .state = RC_LIDAR_READY };

    /* Enter auto -> holds idle until start */
    node_logic_on_odom(&nl, &odom, t);
    node_logic_on_lidar(&nl, &lidar, t);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_AUTO);
    node_logic_tick(&nl, t, &out);
    assert(nl.mode == NODE_MODE_AUTO);
    assert(out.mode_changed && out.new_mode == NODE_MODE_AUTO);
    assert(out.send_drive_cmd && out.drive_cmd.mode == RC_MODE_HOLD);
    assert(!out.send_scan_cmd);

    /* Send start -> immediate SCAN_CMD with held pose */
    t += 100000LL;
    node_logic_on_odom(&nl, &odom, t);
    node_logic_on_lidar(&nl, &lidar, t);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_START);
    node_logic_tick(&nl, t, &out);
    assert(out.send_scan_cmd && out.scan_cmd.seq == 1U);
    assert(out.drive_cmd.mode == RC_MODE_HOLD);

    /* 12 ticks scan wait (HOLD), then forward DRIVE */
    for (int i = 0; i < 12; i++) {
        t += 100000LL;
        node_logic_on_odom(&nl, &odom, t);
        node_logic_on_lidar(&nl, &lidar, t);
        node_logic_tick(&nl, t, &out);
        assert(out.drive_cmd.mode == RC_MODE_HOLD);
    }
    t += 100000LL;
    node_logic_on_odom(&nl, &odom, t);
    node_logic_on_lidar(&nl, &lidar, t);
    node_logic_tick(&nl, t, &out);
    assert(out.drive_cmd.mode == RC_MODE_SPEEDS && out.drive_cmd.a == 200 && out.drive_cmd.b == 200);

    /* Approach wall (front_mm = 500 < 650) -> turns in place instead of hitting wall */
    lidar.front_mm = 500;
    t += 100000LL;
    node_logic_on_odom(&nl, &odom, t);
    node_logic_on_lidar(&nl, &lidar, t);
    node_logic_tick(&nl, t, &out);
    assert(!out.send_stop);
    assert(out.drive_cmd.mode == RC_MODE_SPEEDS && out.drive_cmd.a == -140 && out.drive_cmd.b == 140);

    /* Remote stop halts auto cleanly */
    t += 100000LL;
    node_logic_on_odom(&nl, &odom, t);
    node_logic_on_lidar(&nl, &lidar, t);
    node_logic_on_remote_cmd(&nl, REMOTE_CMD_STOP);
    node_logic_tick(&nl, t, &out);
    assert(out.send_stop && out.stop_reason == RC_STOP_REMOTE);
    assert(nl.mode == NODE_MODE_STOPPED);
}

int main(int argc, char **argv)
{
    const char *dsp_csv   = NULL;
    const char *scan_json = NULL;

    for (int i = 1; i + 1 < argc; i++) {
        if (strcmp(argv[i], "--dsp-csv") == 0)   { dsp_csv   = argv[++i]; }
        if (strcmp(argv[i], "--scan-json") == 0) { scan_json = argv[++i]; }
    }

    printf("Running Group 3 robot_node host C unit tests...\n");
    RUN_TEST(test_can_pack_unpack);
    RUN_TEST(test_boot_and_manual_drive_timeout);
    RUN_TEST(test_all_stop_triggers);
    RUN_TEST(test_remote_parsers);
    RUN_TEST(test_auto_mode_opt1);
    test_scan_assembly(scan_json);
    s_tests_passed++;
    printf("  [PASS] test_scan_assembly\n");
    test_power_dsp_and_hysteresis(dsp_csv);
    s_tests_passed++;
    printf("  [PASS] test_power_dsp_and_hysteresis\n");

    printf("All %d robot_node C unit tests PASSED.\n", s_tests_passed);
    return 0;
}
