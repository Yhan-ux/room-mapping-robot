/*
 * cli_bench.c - Standalone USB serial bench console for Group 1 (runs on Core 0, prio 3).
 */
#include "cli_bench.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int16_t clamp_i16_long(long v)
{
    if (v > 32767L)  { return 32767; }
    if (v < -32768L) { return -32768; }
    return (int16_t)v;
}

void cli_bench_parse_line(const char *line, cli_cmd_t *out)
{
    memset(out, 0, sizeof(*out));
    if (line == NULL) {
        out->action = CLI_ACTION_NONE;
        return;
    }

    /* Skip leading whitespace */
    while (*line != '\0' && isspace((unsigned char)*line)) {
        line++;
    }
    if (*line == '\0') {
        out->action = CLI_ACTION_NONE;
        return;
    }

    char verb[16];
    int n = 0;
    while (*line != '\0' && !isspace((unsigned char)*line) && n < (int)sizeof(verb) - 1) {
        verb[n++] = (char)tolower((unsigned char)*line++);
    }
    verb[n] = '\0';

    if (strcmp(verb, "help") == 0 || strcmp(verb, "?") == 0) {
        out->action = CLI_ACTION_HELP;
        return;
    }
    if (strcmp(verb, "status") == 0 || strcmp(verb, "s") == 0) {
        out->action = CLI_ACTION_STATUS;
        return;
    }
    if (strcmp(verb, "zero") == 0) {
        out->action = CLI_ACTION_ZERO;
        return;
    }
    if (strcmp(verb, "stop") == 0) {
        out->action = CLI_ACTION_STOP;
        return;
    }
    if (strcmp(verb, "hold") == 0) {
        out->action = CLI_ACTION_HOLD;
        return;
    }

    if (strcmp(verb, "speed") == 0) {
        long l = 0;
        long r = 0;
        float sec = 5.0f;
        int parsed = sscanf(line, "%ld %ld %f", &l, &r, &sec);
        if (parsed < 2) {
            out->action = CLI_ACTION_INVALID;
            return;
        }
        if (parsed == 3) {
            if (sec < 0.0f)  { sec = 0.0f; }
            if (sec > 60.0f) { sec = 60.0f; }
        }
        out->action     = CLI_ACTION_SPEED;
        out->a          = clamp_i16_long(l);
        out->b          = clamp_i16_long(r);
        out->duration_s = sec;
        return;
    }

    if (strcmp(verb, "move") == 0) {
        long dist = 0;
        long spd  = 0;
        int parsed = sscanf(line, "%ld %ld", &dist, &spd);
        if (parsed < 1) {
            out->action = CLI_ACTION_INVALID;
            return;
        }
        out->action = CLI_ACTION_MOVE;
        out->a      = clamp_i16_long(dist);
        out->b      = (parsed >= 2) ? clamp_i16_long(spd) : 0;
        return;
    }

    if (strcmp(verb, "turn") == 0) {
        long deg = 0;
        long spd = 0;
        int parsed = sscanf(line, "%ld %ld", &deg, &spd);
        if (parsed < 1) {
            out->action = CLI_ACTION_INVALID;
            return;
        }
        out->action = CLI_ACTION_TURN;
        out->a      = clamp_i16_long(deg);
        out->b      = (parsed >= 2) ? clamp_i16_long(spd) : 0;
        return;
    }

    out->action = CLI_ACTION_INVALID;
}

#ifdef ESP_PLATFORM

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "cli_bench";

#define CLI_POLL_MS         20
#define CLI_REFRESH_US      100000LL   /* 100 ms keepalive matching Group 3 DRIVE_CMD rate */

static cli_bench_hooks_t s_hooks;
static volatile bool     s_bench_active;
static rc_drive_cmd_t    s_bench_cmd;
static int64_t           s_bench_expire_us; /* 0 = no auto-expire */
static int64_t           s_last_refresh_us;
static uint8_t           s_bench_seq;

static void print_help(void)
{
    printf("\n--- Group 1 Standalone USB Bench Commands ---\n"
           "  speed <L> <R> [sec]  : wheel speeds mm/s (default auto-hold 5s; 0=until hold/stop)\n"
           "  move <mm> [speed]    : closed-loop straight move (mm, optional max mm/s)\n"
           "  turn <deg> [speed]   : closed-loop turn (+CCW deg, optional max mm/s)\n"
           "  hold                 : zero speed & release STOP latch\n"
           "  stop                 : immediate STOP latch (STBY LOW)\n"
           "  zero                 : reset odometry pose & encoder counts\n"
           "  status               : print current state, pose, velocity, encoders\n"
           "  help                 : show this list\n"
           "(Any real CAN STOP/DRIVE_CMD immediately overrides bench mode.)\n\n");
}

static void execute_cmd(const cli_cmd_t *c, int64_t now_us)
{
    switch (c->action) {
    case CLI_ACTION_NONE:
        break;

    case CLI_ACTION_HELP:
        print_help();
        break;

    case CLI_ACTION_STATUS:
        if (s_hooks.print_status != NULL) {
            s_hooks.print_status();
        }
        break;

    case CLI_ACTION_ZERO:
        if (s_hooks.reset_odom != NULL) {
            s_hooks.reset_odom();
            ESP_LOGI(TAG, "Odometry and encoder counters reset to 0");
        }
        break;

    case CLI_ACTION_STOP:
        s_bench_active = false;
        if (s_hooks.apply_stop != NULL) {
            s_hooks.apply_stop(RC_STOP_REMOTE);
            ESP_LOGW(TAG, "Bench STOP -> motors disabled, latched STOPPED (type 'hold' to release)");
        }
        break;

    case CLI_ACTION_HOLD:
        s_bench_seq++;
        s_bench_cmd.mode  = RC_MODE_HOLD;
        s_bench_cmd.seq   = s_bench_seq;
        s_bench_cmd.a     = 0;
        s_bench_cmd.b     = 0;
        s_bench_expire_us = 0;
        s_bench_active    = true;
        s_last_refresh_us = now_us;
        if (s_hooks.apply_cmd != NULL) {
            s_hooks.apply_cmd(&s_bench_cmd, now_us);
        }
        ESP_LOGI(TAG, "Bench HOLD (seq=%u)", (unsigned)s_bench_seq);
        break;

    case CLI_ACTION_SPEED:
        s_bench_seq++;
        s_bench_cmd.mode  = RC_MODE_SPEEDS;
        s_bench_cmd.seq   = s_bench_seq;
        s_bench_cmd.a     = c->a;
        s_bench_cmd.b     = c->b;
        s_bench_expire_us = (c->duration_s > 0.0f)
                            ? (now_us + (int64_t)(c->duration_s * 1000000.0f))
                            : 0;
        s_bench_active    = true;
        s_last_refresh_us = now_us;
        if (s_hooks.apply_cmd != NULL) {
            s_hooks.apply_cmd(&s_bench_cmd, now_us);
        }
        ESP_LOGI(TAG, "Bench SPEED L=%d R=%d mm/s (dur=%.1fs, seq=%u)",
                 (int)c->a, (int)c->b, (double)c->duration_s, (unsigned)s_bench_seq);
        break;

    case CLI_ACTION_MOVE:
        s_bench_seq++;
        s_bench_cmd.mode  = RC_MODE_MOVE;
        s_bench_cmd.seq   = s_bench_seq;
        s_bench_cmd.a     = c->a;
        s_bench_cmd.b     = c->b;
        s_bench_expire_us = 0;
        s_bench_active    = true;
        s_last_refresh_us = now_us;
        if (s_hooks.apply_cmd != NULL) {
            s_hooks.apply_cmd(&s_bench_cmd, now_us);
        }
        ESP_LOGI(TAG, "Bench MOVE dist=%d mm speed=%d (seq=%u)",
                 (int)c->a, (int)c->b, (unsigned)s_bench_seq);
        break;

    case CLI_ACTION_TURN:
        s_bench_seq++;
        s_bench_cmd.mode  = RC_MODE_TURN;
        s_bench_cmd.seq   = s_bench_seq;
        s_bench_cmd.a     = c->a;
        s_bench_cmd.b     = c->b;
        s_bench_expire_us = 0;
        s_bench_active    = true;
        s_last_refresh_us = now_us;
        if (s_hooks.apply_cmd != NULL) {
            s_hooks.apply_cmd(&s_bench_cmd, now_us);
        }
        ESP_LOGI(TAG, "Bench TURN angle=%d deg speed=%d (seq=%u)",
                 (int)c->a, (int)c->b, (unsigned)s_bench_seq);
        break;

    case CLI_ACTION_INVALID:
    default:
        printf("Unknown command. Type 'help' for usage.\n");
        break;
    }
}

static void cli_bench_task(void *arg)
{
    (void)arg;
    setvbuf(stdin, NULL, _IONBF, 0);

    char line[96];
    size_t len = 0;

    ESP_LOGI(TAG, "Standalone USB CLI ready on Core 0 (type 'help' for bench commands)");

    for (;;) {
        int c = fgetc(stdin);
        while (c != EOF) {
            if (c == '\r' || c == '\n') {
                if (len > 0U) {
                    putchar('\n');
                    fflush(stdout);
                    line[len] = '\0';
                    cli_cmd_t parsed;
                    cli_bench_parse_line(line, &parsed);
                    execute_cmd(&parsed, esp_timer_get_time());
                    len = 0;
                }
            } else if ((c == '\b' || c == 0x7F) && len > 0U) {
                len--;
                printf("\b \b");
                fflush(stdout);
            } else if (c >= 0x20 && c < 0x7F && len < sizeof(line) - 1U) {
                line[len++] = (char)c;
                putchar(c);
                fflush(stdout);
            }
            c = fgetc(stdin);
        }
        clearerr(stdin);

        int64_t now_us = esp_timer_get_time();
        if (s_bench_active) {
            if (s_bench_expire_us > 0 && now_us >= s_bench_expire_us) {
                /* Auto-hold when timed speed command ends */
                s_bench_cmd.mode  = RC_MODE_HOLD;
                s_bench_cmd.seq   = ++s_bench_seq;
                s_bench_cmd.a     = 0;
                s_bench_cmd.b     = 0;
                s_bench_expire_us = 0;
                if (s_hooks.apply_cmd != NULL) {
                    s_hooks.apply_cmd(&s_bench_cmd, now_us);
                }
                ESP_LOGI(TAG, "Bench SPEED complete -> HOLD");
            } else if ((s_bench_cmd.mode == RC_MODE_MOVE || s_bench_cmd.mode == RC_MODE_TURN)
                       && s_hooks.is_motion_done != NULL && s_hooks.is_motion_done()) {
                s_bench_active = false;
                ESP_LOGI(TAG, "Bench motion complete (MOVE_DONE)");
            } else if ((now_us - s_last_refresh_us) >= CLI_REFRESH_US) {
                s_last_refresh_us = now_us;
                if (s_hooks.apply_cmd != NULL) {
                    s_hooks.apply_cmd(&s_bench_cmd, now_us);
                }
            }
        }

        vTaskDelay(pdMS_TO_TICKS(CLI_POLL_MS));
    }
}

void cli_bench_start(const cli_bench_hooks_t *hooks)
{
    s_hooks        = *hooks;
    s_bench_active = false;
    BaseType_t ok  = xTaskCreatePinnedToCore(cli_bench_task, "cli_bench", 4096, NULL, 3, NULL, 0);
    configASSERT(ok == pdPASS);
}

void cli_bench_notify_can_rx(void)
{
    s_bench_active = false;
}

#endif /* ESP_PLATFORM */
