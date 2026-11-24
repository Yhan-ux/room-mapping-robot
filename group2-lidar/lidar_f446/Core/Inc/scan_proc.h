/*
 * scan_proc.h - the F446's scan computations, as a reference (spec Section 4.3 and DSP-L).
 *
 *   scan_front_distance()  LIDAR_STATUS bytes 2-3 (LID-6)
 *   scan_side(), scan_room()  ROOM length/width (LID-7)
 *   scan_turn()            SCAN_END turn and corr (DSP-L-3)
 *
 * Input scans are in contract order: d[i] = distance in mm at i degrees CCW from the robot
 * front, 0 = no reading. Pure C99 + <math.h>, float only (the Cortex-M4F FPU is single
 * precision), no allocation, no RTOS calls: call from the scan/status threads.
 *
 * Checked on the laptop against robot-contract/scripts/scan_geometry.py and
 * robot-dsp/scripts/scan_xcorr.py by scripts/check_scan_proc.py (gcc). Re-run it after any change.
 * Known difference: ties at exactly .5 mm round half-up here and half-to-even in Python, so
 * ROOM can differ by 1 mm.
 */
#ifndef SCAN_PROC_H
#define SCAN_PROC_H

#include <math.h>
#include <stdbool.h>
#include <stdint.h>

#define SCAN_N            360
#define SCAN_RANGE_MIN_MM 150
#define SCAN_RANGE_MAX_MM 6000
#define SCAN_LATERAL_MM   200.0f   /* front-distance corridor half-width */
#define SCAN_SECTOR_DEG   5        /* +/- degrees for a wall's median */
#define SCAN_SWAP_DEG     45.0f

static inline bool scan_valid(uint16_t v) { return v >= SCAN_RANGE_MIN_MM && v <= SCAN_RANGE_MAX_MM; }

/* Smallest d cos(theta) over valid readings with |theta| < 90 deg and |d sin(theta)| <= 200 mm. */
static inline uint16_t scan_front_distance(const uint16_t d[SCAN_N])
{
    float best = -1.0f;
    for (int a = -89; a <= 89; a++) {
        uint16_t v = d[(a + SCAN_N) % SCAN_N];
        if (!scan_valid(v)) continue;
        float t = (float)a * 0.017453292519943295f;
        if (fabsf((float)v * sinf(t)) <= SCAN_LATERAL_MM) {
            float fwd = (float)v * cosf(t);
            if (best < 0.0f || fwd < best) best = fwd;
        }
    }
    return best < 0.0f ? 0 : (uint16_t)floorf(best + 0.5f);
}

/* Median of the valid readings within +/-5 deg of `center`, in mm (x.5 possible); 0 if none. */
static inline float scan_side(const uint16_t d[SCAN_N], int center)
{
    uint16_t v[2 * SCAN_SECTOR_DEG + 1];
    int n = 0;
    for (int k = -SCAN_SECTOR_DEG; k <= SCAN_SECTOR_DEG; k++) {
        uint16_t x = d[((center + k) % SCAN_N + SCAN_N) % SCAN_N];
        if (scan_valid(x)) v[n++] = x;
    }
    if (n == 0) return 0.0f;
    for (int i = 1; i < n; i++) {                        /* insertion sort, at most 11 values */
        uint16_t x = v[i]; int j = i - 1;
        while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; }
        v[j + 1] = x;
    }
    return (n % 2) ? (float)v[n / 2] : 0.5f * ((float)v[n / 2 - 1] + (float)v[n / 2]);
}

/* ROOM: length along x, width along y, from the scan and the ODOM heading held at SCAN_CMD. */
static inline void scan_room(const uint16_t d[SCAN_N], float heading_deg,
                             uint16_t *length_mm, uint16_t *width_mm, float sides_out[4])
{
    float f = scan_side(d, 0), lf = scan_side(d, 90), b = scan_side(d, 180), rt = scan_side(d, 270);
    float along = (f > 0.0f && b > 0.0f) ? f + b : 0.0f;
    float across = (lf > 0.0f && rt > 0.0f) ? lf + rt : 0.0f;
    float hh = fabsf(fmodf(fmodf(heading_deg + 180.0f, 360.0f) + 360.0f, 360.0f) - 180.0f);
    if (hh > SCAN_SWAP_DEG && hh < 180.0f - SCAN_SWAP_DEG) { float t = along; along = across; across = t; }
    *length_mm = (uint16_t)floorf(along + 0.5f);
    *width_mm = (uint16_t)floorf(across + 0.5f);
    if (sides_out) { sides_out[0] = f; sides_out[1] = lf; sides_out[2] = b; sides_out[3] = rt; }
}

/* Centre a scan for the correlation: invalid readings become the valid mean ("fill"), so after
 * mean removal they are exactly 0 and contribute nothing. Returns sum of squares. */
static inline float scan_center(const uint16_t d[SCAN_N], float out[SCAN_N])
{
    float sum = 0.0f; int n = 0;
    for (int i = 0; i < SCAN_N; i++) if (scan_valid(d[i])) { sum += (float)d[i]; n++; }
    float mean = n ? sum / (float)n : 0.0f, ss = 0.0f;
    for (int i = 0; i < SCAN_N; i++) {
        out[i] = scan_valid(d[i]) ? (float)d[i] - mean : 0.0f;
        ss += out[i] * out[i];
    }
    return ss;
}

/*
 * DSP-L: turn (deg CCW, [-180, 180)) and normalized correlation between scan `a` (before) and
 * `b` (after), searched over around_deg - window .. around_deg + window, in that order, keeping the
 * first maximum (same as NumPy's argmax in scan_xcorr.py).
 *     r(t) = sum_j a'[(j+t) % 360] b'[j] / sqrt(sum a'^2 * sum b'^2)
 * Work buffers ca/cb (360 floats each) are passed in so they can be static.
 * Returns false if either scan has no variance (all invalid or flat).
 */
static inline bool scan_turn(const uint16_t a[SCAN_N], const uint16_t b[SCAN_N],
                             int around_deg, int window, float ca[SCAN_N], float cb[SCAN_N],
                             int16_t *turn_deg, float *corr)
{
    float den = sqrtf(scan_center(a, ca) * scan_center(b, cb));
    if (den <= 0.0f) return false;
    float best = -2.0f; int best_t = 0;
    for (int k = -window; k <= window; k++) {
        int t = ((around_deg + k) % SCAN_N + SCAN_N) % SCAN_N;
        float acc = 0.0f;
        int idx = t;                                     /* a index = (j + t) % 360 */
        for (int j = 0; j < SCAN_N; j++) {
            acc += ca[idx] * cb[j];
            if (++idx == SCAN_N) idx = 0;
        }
        float r = acc / den;
        if (r > best) { best = r; best_t = t; }
    }
    *turn_deg = (int16_t)(((best_t + 180) % SCAN_N) - 180);
    *corr = best;
    return true;
}

/* SCAN_END corr field: coefficient x 10000 as int16. */
static inline int16_t scan_corr_e4(float corr) { return (int16_t)floorf(corr * 10000.0f + 0.5f); }

#endif /* SCAN_PROC_H */
