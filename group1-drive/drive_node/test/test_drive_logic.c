/*
 * test_drive_logic.c - Host unit tests for Group 1 drive_logic + robot_can contract.
 *
 * Compile & run:
 *   gcc -Wall -Wextra -Wdouble-promotion -Imain main/drive_logic.c test/test_drive_logic.c -lm -o test_drive_logic
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "cli_bench.h"
#include "drive_logic.h"
#include "robot_can.h"

static void test_stop_latch_and_hold_release(void)
{
    drive_logic_t dl;
    drive_cfg_t cfg;
    drive_cfg_defaults(&cfg);
    drive_logic_init(&dl, &cfg);

    drive_actuation_t act;
    rc_odom_t odom;

    /* Before any command, watchdog keeps STBY disabled */
    drive_logic_step(&dl, 0, 0, 0.01f, 10000, &act);
    assert(!act.stby_enable);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_HOLDING);

    /* Valid SPEEDS command drives motors */
    rc_drive_cmd_t cmd_fwd = { .mode = RC_MODE_SPEEDS, .seq = 1, .a = 200, .b = 200 };
    drive_logic_on_cmd(&dl, &cmd_fwd, 20000);
    drive_logic_step(&dl, 0, 0, 0.01f, 30000, &act);
    assert(act.stby_enable);
    assert(act.duty_l > 0.0f && act.duty_r > 0.0f);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_MOVING);
    assert(odom.cmd_seq == 1);

    /* CAN STOP arrives -> STBY disabled immediately, latched STOPPED */
    drive_logic_on_stop(&dl, RC_STOP_BUTTON);
    drive_logic_step(&dl, 0, 0, 0.01f, 40000, &act);
    assert(!act.stby_enable);
    assert(act.duty_l == 0.0f && act.duty_r == 0.0f);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_STOPPED);

    /* Modes 1..3 MUST be ignored while STOPPED is latched (Group 3 contract!) */
    rc_drive_cmd_t cmd_ignored = { .mode = RC_MODE_SPEEDS, .seq = 2, .a = 300, .b = 300 };
    drive_logic_on_cmd(&dl, &cmd_ignored, 50000);
    drive_logic_step(&dl, 0, 0, 0.01f, 60000, &act);
    assert(!act.stby_enable);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_STOPPED);
    assert(odom.cmd_seq == 1);

    /* Mode 0 (HOLD) releases the STOP latch cleanly */
    rc_drive_cmd_t cmd_hold = { .mode = RC_MODE_HOLD, .seq = 3, .a = 0, .b = 0 };
    drive_logic_on_cmd(&dl, &cmd_hold, 70000);
    drive_logic_step(&dl, 0, 0, 0.01f, 80000, &act);
    assert(act.stby_enable);
    assert(act.brake);
    assert(act.duty_l == 0.0f && act.duty_r == 0.0f);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_HOLDING);
    assert(odom.cmd_seq == 3);

    /* Now mode 1 works again */
    rc_drive_cmd_t cmd_resume = { .mode = RC_MODE_SPEEDS, .seq = 4, .a = 150, .b = 150 };
    drive_logic_on_cmd(&dl, &cmd_resume, 90000);
    drive_logic_step(&dl, 0, 0, 0.01f, 100000, &act);
    assert(act.stby_enable);
    assert(act.duty_l > 0.0f && act.duty_r > 0.0f);
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_MOVING);
    assert(odom.cmd_seq == 4);
}

static void test_watchdog_timeout(void)
{
    drive_logic_t dl;
    drive_cfg_t cfg;
    drive_cfg_defaults(&cfg);
    cfg.cmd_timeout_us = 500000LL;
    drive_logic_init(&dl, &cfg);

    rc_drive_cmd_t cmd = { .mode = RC_MODE_SPEEDS, .seq = 10, .a = 200, .b = 200 };
    drive_logic_on_cmd(&dl, &cmd, 100000);

    drive_actuation_t act;
    drive_logic_step(&dl, 0, 0, 0.01f, 590000, &act);
    assert(act.stby_enable);

    /* 500 ms after last cmd -> timeout disables motors */
    drive_logic_step(&dl, 0, 0, 0.01f, 600000, &act);
    assert(!act.stby_enable);
    assert(act.duty_l == 0.0f && act.duty_r == 0.0f);
    rc_odom_t odom;
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_HOLDING);
}

static void test_odometry_straight_and_turn(void)
{
    drive_logic_t dl;
    drive_cfg_t cfg;
    drive_cfg_defaults(&cfg);
    /* Pick exact geometry: wheel circumference = 200 mm, CPR = 1000 -> 0.2 mm/count */
    cfg.wheel_diameter_mm    = 200.0f / 3.14159265358979323846f;
    cfg.track_width_mm       = 200.0f;
    cfg.counts_per_wheel_rev = 1000.0f;
    drive_logic_init(&dl, &cfg);

    drive_actuation_t act;
    /* Drive straight 1 full rev (1000 counts each wheel) = +200 mm in +X */
    for (int i = 0; i < 100; ++i) {
        drive_logic_step(&dl, 10, 10, 0.01f, (int64_t)(i + 1) * 10000LL, &act);
    }
    rc_odom_t odom;
    drive_logic_get_odom(&dl, &odom);
    assert(odom.x_mm == 200);
    assert(odom.y_mm == 0);
    assert(odom.heading_cdeg == 0);

    /* Rotate in place +90 deg CCW: arc per wheel = (pi/2) * (track/2) = 50*pi mm = 785.398 counts */
    int32_t total_turn = 785;
    drive_logic_step(&dl, -total_turn, +total_turn, 0.01f, 2000000LL, &act);
    drive_logic_get_odom(&dl, &odom);
    /* 785 * 0.2 = 157.0 mm; dtheta = 314.0 / 200 = 1.57 rad = 89.954 deg -> ~8995 cdeg */
    assert(odom.heading_cdeg >= 8980 && odom.heading_cdeg <= 9010);
    assert(odom.x_mm == 200);
    assert(odom.y_mm == 0);
}

static void test_move_and_turn_modes(void)
{
    drive_logic_t dl;
    drive_cfg_t cfg;
    drive_cfg_defaults(&cfg);
    cfg.wheel_diameter_mm    = 200.0f / 3.14159265358979323846f;
    cfg.track_width_mm       = 200.0f;
    cfg.counts_per_wheel_rev = 1000.0f;
    drive_logic_init(&dl, &cfg);

    /* Command MOVE +100 mm */
    rc_drive_cmd_t mv = { .mode = RC_MODE_MOVE, .seq = 5, .a = 100, .b = 200 };
    int64_t t = 0;
    drive_logic_on_cmd(&dl, &mv, t);

    drive_actuation_t act;
    /* Simulate simple plant: wheel speed = duty * 500 mm/s */
    for (int i = 0; i < 300; ++i) {
        t += 10000;
        if ((i % 10) == 0) {
            drive_logic_on_cmd(&dl, &mv, t); /* periodic refresh like Group 3 */
        }
        drive_logic_step(&dl, 0, 0, 0.01f, t, &act);
        if (dl.state == RC_ODOM_MOVE_DONE) {
            break;
        }
        int32_t dl_c = (int32_t)(act.duty_l * 500.0f * 0.01f / dl.mm_per_count);
        int32_t dr_c = (int32_t)(act.duty_r * 500.0f * 0.01f / dl.mm_per_count);
        t += 10000;
        drive_logic_step(&dl, dl_c, dr_c, 0.01f, t, &act);
        if (dl.state == RC_ODOM_MOVE_DONE) {
            break;
        }
    }
    rc_odom_t odom;
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_MOVE_DONE);
    assert(odom.x_mm >= 94 && odom.x_mm <= 106);

    /* Command TURN +90 deg */
    rc_drive_cmd_t tr = { .mode = RC_MODE_TURN, .seq = 6, .a = 90, .b = 180 };
    drive_logic_on_cmd(&dl, &tr, t);
    for (int i = 0; i < 300; ++i) {
        t += 10000;
        if ((i % 10) == 0) {
            drive_logic_on_cmd(&dl, &tr, t);
        }
        drive_logic_step(&dl, 0, 0, 0.01f, t, &act);
        if (dl.state == RC_ODOM_MOVE_DONE) {
            break;
        }
        int32_t dl_c = (int32_t)(act.duty_l * 500.0f * 0.01f / dl.mm_per_count);
        int32_t dr_c = (int32_t)(act.duty_r * 500.0f * 0.01f / dl.mm_per_count);
        t += 10000;
        drive_logic_step(&dl, dl_c, dr_c, 0.01f, t, &act);
        if (dl.state == RC_ODOM_MOVE_DONE) {
            break;
        }
    }
    drive_logic_get_odom(&dl, &odom);
    assert(odom.state == RC_ODOM_MOVE_DONE);
    assert(odom.heading_cdeg >= 8700 && odom.heading_cdeg <= 9300);
}

static void test_can_pack_roundtrip(void)
{
    rc_odom_t in = {
        .x_mm = -1234,
        .y_mm = 5678,
        .heading_cdeg = rc_deg_to_cdeg(-45.25f),
        .state = RC_ODOM_MOVING,
        .cmd_seq = 42,
    };
    uint8_t buf[8] = {0};
    uint8_t dlc = rc_pack_odom(&in, buf);
    assert(dlc == RC_DLC_ODOM);

    rc_odom_t out;
    assert(rc_unpack_odom(buf, dlc, &out));
    assert(out.x_mm == in.x_mm);
    assert(out.y_mm == in.y_mm);
    assert(out.heading_cdeg == in.heading_cdeg);
    assert(out.state == in.state);
    assert(out.cmd_seq == in.cmd_seq);
}

static void test_cli_parser(void)
{
    cli_cmd_t c;

    cli_bench_parse_line("  help  ", &c);
    assert(c.action == CLI_ACTION_HELP);

    cli_bench_parse_line("SPEED 150 -200", &c);
    assert(c.action == CLI_ACTION_SPEED && c.a == 150 && c.b == -200 && fabsf(c.duration_s - 5.0f) < 0.01f);

    cli_bench_parse_line("speed 200 200 2.5", &c);
    assert(c.action == CLI_ACTION_SPEED && c.a == 200 && c.b == 200 && fabsf(c.duration_s - 2.5f) < 0.01f);

    cli_bench_parse_line("move 500 250", &c);
    assert(c.action == CLI_ACTION_MOVE && c.a == 500 && c.b == 250);

    cli_bench_parse_line("turn -90", &c);
    assert(c.action == CLI_ACTION_TURN && c.a == -90 && c.b == 0);

    cli_bench_parse_line("hold", &c);
    assert(c.action == CLI_ACTION_HOLD);

    cli_bench_parse_line("stop", &c);
    assert(c.action == CLI_ACTION_STOP);

    cli_bench_parse_line("zero", &c);
    assert(c.action == CLI_ACTION_ZERO);

    cli_bench_parse_line("status", &c);
    assert(c.action == CLI_ACTION_STATUS);

    cli_bench_parse_line("speed 100", &c);
    assert(c.action == CLI_ACTION_INVALID);

    cli_bench_parse_line("bogus", &c);
    assert(c.action == CLI_ACTION_INVALID);
}

int main(void)
{
    test_stop_latch_and_hold_release();
    test_watchdog_timeout();
    test_odometry_straight_and_turn();
    test_move_and_turn_modes();
    test_can_pack_roundtrip();
    test_cli_parser();
    printf("ALL DRIVE LOGIC + CLI TESTS PASSED\n");
    return 0;
}
