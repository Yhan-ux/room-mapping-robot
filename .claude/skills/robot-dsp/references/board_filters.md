# Board-side filters in float (ESP32 and F446)

Both MCUs have a **single-precision** FPU. `double` is software-emulated and many times slower, so
write `float` everywhere, put `f` on constants and use `sinf/cosf/sqrtf`. Do the math in a task, not an ISR
(on the ESP32 the FPU is not available in ISRs by default). Paste the coefficient arrays that
`design_decimator.py` prints. They are float32-exact, so the Python reference uses the same numbers.

DSP-2: the real-time steps run as samples arrive, in the task that uses the output. Feed the filter one
sample per call and log the same `x` you passed in.

## FIR decimator (circular buffer, output every D-th sample)

```c
#include <stdbool.h>
/* paste from design_decimator.py: #define LPF_NTAPS 57 and static const float lpf_b[57] */
#define DECIM 10

typedef struct { float z[LPF_NTAPS]; int pos; int phase; } fir_dec_t;   /* zero-initialise */

/* Push one input; returns true and writes *y when this sample produces an output. */
static bool fir_dec_push(fir_dec_t *f, float x, float *y)
{
    f->z[f->pos] = x;
    bool out = (++f->phase == DECIM);
    if (out) {
        f->phase = 0;
        float acc = 0.0f;
        int k = f->pos;                                   /* newest sample pairs with b[0] */
        for (int i = 0; i < LPF_NTAPS; i++) {
            acc += lpf_b[i] * f->z[k];
            k = (k == 0) ? LPF_NTAPS - 1 : k - 1;
        }
        *y = acc;
    }
    f->pos = (f->pos + 1 == LPF_NTAPS) ? 0 : f->pos + 1;
    return out;
}
```
It computes only the outputs it keeps: N multiply-adds per output, so N/D per input sample. This is the
cheap side of the CAO float-vs-double and Amdahl discussion. The first output comes at input index D-1,
and `compare_board.py` reads the phase from the log.

## IIR as second-order sections, DF2T (same structure as scipy's sosfilt/lfilter)

```c
/* paste: #define LPF_NSEC 2 and static const float lpf_sos[2][6] (b0 b1 b2 a0 a1 a2) */
typedef struct { float s1, s2; } biquad_t;
typedef struct { biquad_t st[LPF_NSEC]; int phase; } iir_dec_t;           /* zero-initialise */

static float sos_step(biquad_t *st, float x)
{
    for (int k = 0; k < LPF_NSEC; k++) {
        const float *c = lpf_sos[k];
        float y = c[0] * x + st[k].s1;
        st[k].s1 = c[1] * x - c[4] * y + st[k].s2;
        st[k].s2 = c[2] * x - c[5] * y;
        x = y;
    }
    return x;
}

static bool iir_dec_push(iir_dec_t *f, float x, float *y)   /* runs every sample */
{
    float v = sos_step(f->st, x);
    if (++f->phase == DECIM) { f->phase = 0; *y = v; return true; }
    return false;
}
```
Never implement a high-order IIR as one big direct-form polynomial in float. Its poles move enough to
fail the tolerance or go unstable. Sections keep it robust.

## One-pole low-pass (the simplest power-chain filter)

`y += alpha * (x - y)` is `lfilter([alpha], [1, -(1 - alpha)], x)`. Cutoff
`fc ~ alpha * fs / (2 pi)` for small alpha. Check it with
`compare_board.py log.csv --b <alpha> --a 1 <alpha-1> --tol 0.001`.
Its stopband attenuation is weak (20 dB/decade), so show its response against your specification before choosing it.

## Battery states with hysteresis (DSP-P-2)

```c
typedef enum { BATT_OK = 0, BATT_LOW = 1, BATT_CRIT = 2 } batt_t;
static batt_t batt_update(batt_t s, float v)          /* v: FILTERED pack volts at 10 Hz */
{
    switch (s) {
    case BATT_OK:   if (v < LOW_V)            s = BATT_LOW;  break;
    case BATT_LOW:  if (v < CRIT_V)           s = BATT_CRIT;
                    else if (v > LOW_V + HYST) s = BATT_OK;  break;
    case BATT_CRIT: if (v > CRIT_V + HYST)    s = BATT_LOW;  break;
    }
    return s;
}
```
Whether to allow recovery from `critical` is a design choice. State it. A load step must not cross
a threshold on its own: that is what the filter delay and the hysteresis buy. Show it on a recorded step.

## Logging for DSP-1 / DSP-4

```c
printf("%lu,%.6f,%s\n", (unsigned long)seq++, (double)x, have_y ? ybuf : "");   // ybuf: "%.6f" of y
```
`%f` promotes to double inside printf, which is fine because it is only for the log. At 1 kHz the line rate is
~20-30 kB/s, so check the UART baud rate, or log in binary and convert on the laptop. Python capture:
```python
import serial, sys
with serial.Serial(sys.argv[1], 921600) as s, open(sys.argv[2], "w") as f:
    f.write("seq,x,y\n")
    while True:
        f.write(s.readline().decode(errors="replace"))
```
