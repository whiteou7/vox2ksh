# SOUND VOLTEX audio engine

## 1. Where the effects live

`BMSoundLibSvo::CSvoEffectedAudioGeneratorImpl` (vftable `0x180919ca8`, roughly `0x180628000` to `0x180650000`) is the whole FX chain.

| layer | address | role |
|---|---|---|
| generator ctor | `0x180628b50` | builds parameter vectors |
| chart to generator | `0x18022db60` | `switch` on `.vox` effect id, fills the vectors |
| per-block dispatcher | `0x18062e3d0` | `switch` on internal kind, calls a wrapper |
| dispatcher (animated params) | `0x180633360` | same kinds, parameters interpolated over time |
| wrappers | `0x180630110` to `0x180632c10` | chart params to DSP args (BPM, knob, grid snap) |
| DSP leaves | `0x18063df40` to `0x1806429b0` | the sample math |

| address | function |
|---|---|
| `0x18063d9e0` | prepare: int16 to float L/R work buffers |
| `0x18063dc40` | writeback: float to clamped int16, interleaved |
| `0x18062e310` | grid snap, `samplesPerBeat = trunc(2646000 / BPM)` (2646000 = 44100*60) |
| `0x180796b80` / `0x18076f5d0` / `0x18076b420` | `sincosf` / `sinf` / `powf` |

Addresses in this file are from the older build unless noted. The same functions in the 2026-10-27 build:

| function | older | 2026-10-27 |
|---|---|---|
| generator | `0x180628b50` | `0x1806e28d0` |
| dispatcher / animated dispatcher | `0x18062e3d0` / `0x180633360` | `0x1806e8b00` / `0x1806ee250` |
| render chart / laser runs | `0x18062ef70` / `0x18062ea60` | `0x1806e9540` / `0x1806e9040` |
| laser merge | `0x1802409f0` | `0x1803016f0` |
| x1.2 copy | `0x1806282b0` | `0x1806e2030` |
| grid snap | `0x18062e310` | `0x1806e8a40` |
| LPF / HPF / BPF | `0x18063df40` / `0x18063e500` / `0x18063eb10` | `0x1806fb070` / `0x1806fb630` / `0x1806fbc40` |
| Flanger | `0x18063f420` | `0x1806fc550` |
| Bit Crusher | `0x18063fc60` | `0x1806fcd90` |
| Retrigger / Echo | `0x18063ffb0` | `0x1806fd0e0` |
| Tape Stop / Tape Stop Ex | `0x180640700` / `0x180640c20` | `0x1806fd830` / `0x1806fdd50` |
| Wobble | `0x1806414f0` | `0x1806fe620` |
| Side Chain | `0x180641770` | `0x1806fe8a0` |
| Gate | `0x180641d20` | `0x1806fee50` |
| Pitch Shift | `0x1806429b0` | `0x1806ffae0` |
| `ApplyPitchAndSpeed` / its wrapper | `0x18062ca80` / `0x180632c10` | `0x1806e6bc0` / `0x1806ed2b0` |
| PhaseGear ctor / per block | `0x180620010` / `0x180620860` | `0x1806d3090` / `0x1806d38e0` |
| PhaseGear core init / signal init / synthesis | `0x180784910` / `0x180787e20` / `0x1807894b0` | `0x180851300` / `0x180854810` / `0x180855ea0` |
| Excerpt (id 14) | none | `0x1806ed9d0` |

The effects are the same in both builds. The newer one adds Excerpt (§4.12) and counts a laser that ends exactly where a hold starts as overlapping it (§6.3).

## 2. Signal path

```
.s3v (16-bit PCM, 44100 Hz stereo)
  -> x1.2, clamp to [-32768, 32767], truncate
  -> FUN_18063d9e0   float L[], R[] holding raw int16 magnitudes (+-32768, no /32768 anywhere)
  -> one effect      dry at gen+0x38/0x40, wet at gen+0x58/0x60
  -> FUN_18063dc40   clamp to [-32768, 32767], truncate toward zero, write interleaved int16
```

* Sample rate is fixed at 44100. `0.00014247585` = 2pi/44100 is in every filter.
* All math is single-precision float, coefficients included.
* Dry/wet: `out = (1-mix)*dry + mix*wet`, `mix = clamp(param, 0, 100) / 100`. A few effects add makeup gain to the wet term.
* The whole song is rendered while it loads, in blocks of 512 samples (`gen+0x1a0`). Coefficients and LFOs update once per block, and most effects run to the end of their last block, past the end of the note.
* Lengths in beats follow a tempo change inside a hold, because the BPM is read again every block. When the cycle gets shorter than the position in it, Retrigger and Echo wrap the position round and Side Chain starts the cycle over. `render_chart.py` keeps Tape Stop Ex at the tempo its hold starts in; no chart changes tempo inside one.
* LPF and HPF start 64 samples early, run 64 samples past the end, and use their first block only to settle.
* Only Retrigger is snapped to the musical grid (§5.2).
* The boost applies to everything rendered here, so a hold or a laser plays 1.58 dB louder than the bare song, which plays as it is in the file.
* `FUN_18063d9e0` zeroes both channels of any frame whose left sample is exactly 0.

## 3. Effect inventory

The `.vox` id (`#FXBUTTON EFFECT INFO` column 1) maps to an internal kind in `FUN_18022db60`:

| id | kind | vec (this+) | fields | wrapper | DSP leaf | effect |
|---|---|---|---|---|---|---|
| 1 | 3 | 0xb0 | 6 | `0x180630fa0` | `0x18063ffb0` | Retrigger |
| 2 | 5 | 0xe0 | 35 | `0x1806317a0` | `0x180641d20` | Gate |
| 3 | 6 | 0xf8 | 5 | `0x180631cf0` | `0x18063f420` | Flanger |
| 4 | 7 | 0x110 | 3 | inline | `0x180640700` | Tape Stop |
| 5 | 9 | 0x140 | 5 | `0x1806324b0` | `0x180641770` | Side Chain |
| 6 | 10 | 0x158 | 7 | `0x180632820` | `0x1806414f0` | Wobble |
| 7 | 2 | 0x98 | 2 | `0x180630d10` | `0x18063fc60` | Bit Crusher |
| 8 | 4 | 0xd0 | 7 | `0x180631390` | `0x18063ffb0` | Retrigger Ex / Echo |
| 9 | 11 | 0x178 | 2 | inline | `0x1806429b0` | Pitch Shift |
| 10 | 8 | 0x130 | 5 | `0x1806320d0` | `0x180640c20` | Tape Stop Ex |
| 11 | 12 | 0x70 | 4 | `0x180630110` | `0x18063df40` | Low Pass |
| 12 | 13 | 0x88 | 4 | `0x180630760` | `0x18063e500` | High Pass |
| 13 | 14 | 0x190 | 3 | `0x180632c10` | `ApplyPitchAndSpeed` | Pitch & Speed (§4.11) |
| 14 | 15 | | 7 | inline | `0x1806ed9d0` (2026-10-27) | Excerpt (§4.12) |

An FX hold can also name effect 254, which plays the same stretch of `<song>_fx.s3v` instead of running an effect.

Lasers (`#TAB EFFECT INFO`) reuse the same vectors and leaves, registered into a second map (`gen+0x58`, against `gen+0x38`) by `FUN_180639290/360/430`:

| id | kind | vec | wrapper | leaf | effect |
|---|---|---|---|---|---|
| 1 | 1 | 0x70 | `0x180630110` | `0x18063df40` | Low Pass (knob-swept) |
| 2 | 2 | 0x88 | `0x1806303f0` | `0x18063e500` | High Pass (knob-swept) |
| 3 | 3 | 0xa0 | `0x180630a20` | `0x18063fc60` | Bit Crusher (knob-swept) |

A laser node's effect comes from `#TRACK1`/`#TRACK8` column C4: `0` is the peak filter (default), `1..5` index `#TAB EFFECT INFO` (1-indexed), and `6` has no filter but is the control source for `#TAB PARAM ASSIGN INFO` (§6.3). `FUN_18062ea60` keys its map on `noteField[4] - 1`.

The peak filter, used by most laser nodes, isn't in this engine. C4=0 gives key `-1`, the no-op sentinel `FUN_18063a070` installs (`laserMap[-1] = kind 0`). It's a DirectSound ParamEq driven from the gameplay event dispatcher (§7.1). The band-pass at `0x18063eb10` is reachable only through Wobble.

Column order per type, from reader `FUN_180239810` / writer `FUN_1800d40c0`:

```
1  -> %d, %d,  %f, %f, %f, %f, %f      2  -> %d, %f, %d, %f
3  -> %d, %f,  %f, %f, %d, %f          4  -> %d, %f, %f, %f
5  -> %d, %f,  %f, %d, %d, %d          6  -> %d, %d, %d, %f, %f, %f, %f, %f
7  -> %d, %f,  %d                      8  -> %d, %d, %f, %f, %f, %f, %f, %f
9  -> %d, %f,  %f                      10 -> %d, %f, %f, %f, %f, %f
11 -> %d, %f,  %f, %f, %f              12 -> %d, %f, %f, %f, %f
13 -> %d, %f,  %f, %f                  14 -> %d, %f, %f, %d, %f, %f, %f, %f
TAB 1/2 -> %d, %f, %f, %f, %f          TAB 3 -> %d, %f, %d
```

## 4. Algorithms

`N` is the block length, `x` dry, `y` wet, `m` mix (0..1).

### 4.1 Biquads (LPF `0x18063df40`, HPF `0x18063e500`, BPF `0x18063eb10`)

RBJ cookbook, Direct Form I, coefficients per block:

```
f  = max(freq, 1.0)                 # LPF: <=1 -> 1; HPF/BPF: <1 -> 1
Q  = max(q, 0.1)
w0 = f * 2*pi/44100
sn, cs = sincosf(w0)
alpha  = sn * (0.5 / Q)
a0i    = 1 / (1 + alpha)

LPF:  b0 = b2 = (1-cs)*0.5*a0i ,  b1 = (1-cs)*a0i
HPF:  b0 = b2 = (1+cs)*0.5*a0i ,  b1 = -(1+cs)*a0i
BPF:  b0 = alpha*a0i , b1 = 0 , b2 = -alpha*a0i
a1 = -2*cs*a0i        a2 = (1-alpha)*a0i

y[n] = b0*x[n] + b1*x[n-1] + b2*x[n-2] - a1*y[n-1] - a2*y[n-2]
```

Output stage:

```
LPF / HPF:  out = ((1-m)*x + m*y) * (1 - Q*0.04)
BPF:        G = (Q <= 1) ? max(Q + 0.9, 0.1) : (Q*0.2 + 2.0 > 4.0 ? 3.0 : Q*0.2 + 2.0)
            out = (1-m)*x + m*y*G
```

The `(1 - Q*0.04)` trim applies to the mixed signal, so it attenuates the dry path too and laser sweeps duck slightly.

The filter history is float. `FUN_18063e500` keeps raw filter outputs in float buffers at `gen+0x48` (L) and `gen+0x50` (R) and reads them back on the next sample. The mixed, trimmed result goes to separate wet buffers (`gen+0x58`/`0x60`). The only int16 clamp is `FUN_18063dc40`, once per stage (§8.1).

### 4.1b Resonance cap

The engine uses the authored Q unscaled: wrapper `FUN_180630760` passes mix, cutoff and Q straight to `FUN_18063e500`. Tab LPF/HPF definitions are mostly Q=0.7 (no peak), Q=3.0 (+9.5 dB) or Q=5.0 (+14.0 dB). Wobble is almost always Q=1.4 and has its own makeup gain.

`render_chart.py` renders the authored Q. `--filter-max-resonance DB` caps the resonant peak of every LPF/HPF that takes a chart Q (laser and FX button, not Wobble) for listening comfort, and `--filter-resonance-scale` scales it.

### 4.2 Laser / knob sweep (wrappers `0x180630110` LPF, `0x1806303f0` + `0x180630760` HPF)

Params `{mix, freqLo, freqHi, Q}`. Per block:

```
lo    = max(freqLo, 1.0)
ratio = freqHi / lo
v     = knob position 0..127, linearly interpolated across the segment
LPF:  cutoff = lo * ratio ** (1 - v/127)      # v=0 -> freqHi, v=127 -> freqLo
HPF:  cutoff = lo * ratio ** (    v/127)      # v=0 -> freqLo, v=127 -> freqHi
```

`1/127 = 0.007874016f`.

Each laser's knob comes from its position (0 left, 1 right) and its audio mode, chart column C8 in v13 (`vox_format.md`); older formats are always mode 0. A segment uses the mode of its starting node at both ends (`FUN_1802409f0`).

| mode | VOL-L knob | VOL-R knob |
|---|---|---|
| 0 normal | pos | 1 - pos |
| 1 inverted | 1 - pos | pos |
| 2 off | 0 | 0 |

The engine merges the two lasers into one before it renders (2026-10-27: `0x1803016f0`, `0x1803020f0`, `0x1803022f0`):

* Each laser is a list of straight pieces in chart ticks. A piece that continues the one before it at the same slope, with the same effect (C4), joins it.
* Where only one laser is live, it plays with its own effect, wherever its knob is.
* Where both are live, the one with the larger knob plays, with its own effect. The other isn't heard. If the knobs cross, the change is at the whole tick before the crossing. VOL-L wins a tie.
* The knobs at the ends of each resulting piece are rounded to whole numbers, and the effects interpolate between them.

The older build steps through the chart tick by tick instead, and keeps the previous laser while both knobs are 0.

The merged laser also drives the TAB PARAM ASSIGN sweep (§6.3).

The peak filter (C4 = 0) runs live during play, not in the engine's blocks:

* It takes the larger of the two knobs, 80 ms late through a queue, and applies it on the next frame. `render_chart.py` uses 81 ms and updates it every 128 samples.
* A laser with its own effect silences the filter at once. When that laser reaches the front of the queue it empties the queue, taking the values behind it along. With two lasers live, the one that started last decides, VOL-R if they started together.
* Its output is clipped to 16 bits before the music duck lowers it.

Laser Bit Crusher (`0x180630a20`) ignores the chart rate once the knob moves: `rate = int(clamp(v/127, 0, 1) * 29.0 + 1.0)`, 1 to 30. In a block where the segment has both knobs at 0, the last rate used holds, and that's the chart's own rate until the knob has moved. It leaves the first block of a run dry.

### 4.3 Bit Crusher (`0x18063fc60`)

Sample-and-hold, no bit-depth reduction:

```
m    = clamp(mix,0,100)/100
rate = clamp(rate, 1, 30)
for i in 0 .. blockLen-1:          # i is the index within the block
    k = i % rate
    s = (k == 0) ? x[i] : x[i-k]
    out[i] = (1-m)*x[i] + m*s
```

The right channel uses the same `k`. The counter is function-local, so the hold grid restarts every block.

### 4.4 Retrigger / Echo (`0x18063ffb0`)

Params `mix, lengthSec, feedback, count, gate, release`:

```
m    = clamp(mix,0,100)/100
len  = clamp(lengthSec, 0.1, 8.0)
fb   = clamp(feedback,  0.1, 1.0)
cnt  = clamp(count,     1,   32)
gt   = clamp(gate,      0.1, 1.0)
rel  = clamp(release,   0.0, 1.0)

seg     = int(len*44100) // cnt
gateLen = int(seg * gt)
fadeLen = int(gateLen * rel)
g[k]    = fb ** k   for k = 0..31       # table at this+0x154

t   = phase counter (samples since effect start)
rep = t // seg ;  if rep >= cnt: rep = 0, t -= seg*cnt
rem = t %  seg
if rem > gateLen:             wet = 0
elif rem > gateLen - fadeLen: wet = delayed * g[rep] * (1 - (rem-gateLen+fadeLen)/fadeLen)
else:                         wet = delayed * g[rep]
delayed = dry[i - rep*seg]
out = (1-m)*dry + m*wet
```

The leading integer is the repeat `count`, passed through unchanged (`0x180631285`). Id 8 (Echo) feeds the same routine and has a 7th field, a lead time in beats: the repeat cycle starts that long before the note, and only the blocks inside the note are kept. It's `0.00` in every chart.

### 4.5 Gate (`0x180641d20`)

```
m       = clamp(mix,0,100)/100
steps   = clamp(steps, 1, 32)
period  = clamp(periodSec, 0.1, 4.0) * 44100
stepLen = int(period) // steps
t   = phase counter, wrapped at period
idx = t // stepLen ; if idx > 15: idx -= 16
g   = float(patternTable[idx] * 0.0322)        # int32 table, double multiply
out = (1-m)*x + m*x*g
```

The gain changes at most once in a block. If a step boundary falls inside a block, the gain switches there from the step at the block's start to the step at its end. The counter wraps when it passes `period`, at a block boundary.

The 16-entry int32 table at `struct+0x10` defaults (from `FUN_18022db60`) to `{32, 4}` repeated 8 times, giving gains of 1.0304 (+0.26 dB) and 0.1288 (-17.8 dB).

### 4.6 Tape Stop (`0x180640700`)

```
m     = clamp(mix,0,100)/100
speed = clamp(speed, 1.0, 10.0)
dur   = clamp(durSec, 0.1, 2.0)
total = dur * 44100
step  = 1 / total

if written + N >= total:   out = (1-m)*dry      # tested once per block
else:
    append dry block to the record buffer
    for each sample:
        if frac < 1.0:
            idx  += 1
            frac += idx_before * step * speed + 1.0
        env  = 1 - written * step
        wet  = record[idx] * env
        out  = (1-m)*dry + m*wet
        written += 1
        frac    -= 1.0
```

Playback rate is about `1/(1 + idx*step*speed)`, a hyperbolic slow-down, while `env` fades linearly to silence over `dur`. Duration is in seconds.

### 4.6b Tape Stop Ex (`0x180640c20`)

Id 10 winds the track down like Tape Stop, stays silent, then spins it back up to the live track. Params: `mix, speed, duration, preroll, window`. The three time fields are in beats: wrapper `0x1806320d0` multiplies them by `60/BPM` (`0x180632170` to `0x18063218a`). After conversion, in seconds:

```
m       = clamp(mix, 0, 100) / 100
speed   = clamp(speed, 1.0, 10.0)
dur     = clamp(duration, 0.1, 2.0) * 44100
window  = clamp(window,   0.1, 2.0) * 44100
preroll = max(preroll, 0.0) * 44100            # no upper clamp
```

The phase is chosen once per block, from the position `end` at the end of the block:

* `end < min(dur, preroll)`: wind down. The same tape read as §4.6, over `dur`, with the envelope `1 - t/dur`.
* `end <= preroll`: silent, `(1-m)*dry`.
* `end <= preroll + window`: spin up. `i` counts samples of this phase, `position` starts at 0, and `frac` restarts at 0 in every block:
  ```
  if frac < 1.0:
      position += 1
      frac = max(frac + (window - i)*speed/window + 1.0, 1.0)
  frac -= 1.0
  env  = min(i/window * (1 - floor) + floor, 1.0)
  wet  = track[phaseStart + int(window) - steps + position]
  out  = m * env * wet + (1-m) * dry
  ```
  `steps` is how far the tape travels over the whole window, so the read head meets the live track as the window ends.
* after that: dry.

`floor` is the wind-down envelope's last value, or 0 if there was no wind-down. The spin-up reads the track itself, often past the note's end, so `fx_tapestop_ex` takes `lookahead=(fullL, fullR, offset)`.

### 4.7 Side Chain (`0x180641770`)

A volume envelope, no detector:

```
m      = clamp(mix,0,100)/100
period = max(periodSec, 0.1)
A%,H%,R% = clamp(each, 0, 100)
N = int(period*44100)
A = int(A% * 0.002 * N)
H = int(H% * 0.003 * N)
R = int(R% * 0.005 * N)

t = counter, wrapped at N
if   t < A:        g = 1 - t/A
elif t < A+H:      g = 0
elif t < A+H+R:    g = (t - H - A)/R
else:              g = 1.0
out = (1-m)*x + m*x*g
```

Example `5, 90.00, 1.00, 45, 50, 60`: 1 s cycle, 90 ms duck, 150 ms silence, 300 ms recovery.

### 4.8 Flanger (`0x18063f420`)

Multi-pass modulated delay, with a quadrature LFO on the right channel:

```
m     = clamp(mix,0,100)/100
d     = clamp(delayMs, 0.1, 3.0) * 44.1        # samples
rate  = max(rateParam, 0.0) * 0.5              # Hz
depth = clamp(feedbackPct, 0, 100)/100 * d
st    = clamp(stages, 0.0, 4.0)                # ceil() -> pass count

for pass in ceil(st) .. 0:
    for i in block:
        sL   = sinf(counter * rate * 2*pi/44100)
        posL = i - (sL*depth + d)
        L'   = lerp(buf[floor(posL)], buf[floor(posL)+1], frac(posL))
        c2   = counter + 11025/rate (wrapped)             # 90 degrees
        sR   = sinf(c2 * rate * 2*pi/44100)
        posR = i - (sR*depth + d)
        R'   = lerp(...)
        if pass == topPass:                               # partial last pass
            a = m - (1-m)*(topPass - st) ; b = (topPass - st)*m + (1-m)
            out = a*L' + b*x
        else:
            out = m*L' + (1-m)*x
        if st >= 1 and pass == 0: out *= 1.5              # make-up
        counter += 1 ; wrap at 22050/rate
```

One flanger serves the whole chart. `counter` is a generator field (`gen+0x100`) set to zero only when the generator is built, so each hold carries on from where the last one ended, in render order (§5.4). A hold advances it by whole 512-sample blocks, and it drops by `int(22050/rate)` at the block boundary where it passes `22050/rate`.

Each block runs every pass over its own window, which starts `gen+0xcc` = 1328 samples of source before the block. Pass `p` starts `int(p * 265.6)` samples before the block, its LFO as well, so the passes after it have processed audio to read back into. `floor(pos)` is a truncation toward zero, so in the last pass a tap that falls before its block lands one sample late. BPM is read again every block.

### 4.9 Wobble (`0x1806414f0`)

An LFO sweeping one biquad. Params `mix, filterType, waveType, freqA, freqB, rate, Q`:

```
mix    = clamp(mix, 0, 100)
lo, hi = min(freqA,freqB), max(freqA,freqB)
period = max(periodSec, 0.1) * 44100
Q      = max(Q, 0.1)
ph     = counter / period
ratio  = hi / lo

waveType 0: f = lo + ph*(hi-lo)                            # saw up
waveType 1: f = hi - ph*(hi-lo)                            # saw down
waveType 2: f = lo * ratio ** ((sinf(ph*2*pi) + 1) * 0.5)  # log-sine
waveType 3: f = lo * ratio ** (ph < 0.5 ? 2*ph : 2-2*ph)   # log-triangle
waveType 4: f = (counter >= period/2) ? hi : lo            # square

counter += N ; if counter >= period: counter -= period
filterType 0 -> LPF, 1 -> HPF, 2 -> BPF
```

C6 is a rate in cycles per beat. The wrapper takes `1.0 / field[5]` (`0x180632aa0`) and scales it by `60.0 / BPM` (`0x180632ab6`):

```
periodSec = (60 / BPM) / C6
```

So `6, 0, 3, 80.00, 500.00, 18000.00, 4.00, 1.40` is an LPF with a log-triangle wave, 80% wet, sweeping 500 to 18000 Hz at 4 wobbles per beat, Q=1.4.

BPM is read again every block, so `period` follows a tempo change. The LFO counter restarts at every note. It's a member at `this+0x238`, but `FUN_180632820` zeroes it before each note's block loop (`mov dword ptr [rax + 0x238], 0` at `0x1806329eb`), so it carries across blocks only within a note. BitCrusher's hold position and Gate's step counter don't carry across notes either.

### 4.10 Pitch Shift (`0x1806429b0`)

SOLA splice plus sinc resample. The routine takes five arguments `(this, blockLen, blockOffsetFrames, mix, amount)`, with `amount` on the stack at `[rsp+0x160]`, which Ghidra's decompile drops.

Conditioning (`0x180642a2a` to `0x180642a9c`):

```
mix    = (mix >= 0 ? min(mix, 100) : 0) * 0.01
amount: if (amount >= -12) { a = min(amount, 12); if (a < 0) a = min(a, -1); }
        else                 a = -12
        if (0 < a && a < 1)  a = 1
ratio  = pow(2.0, a/12)                       # double pow @ 0x180769d80
```

Shift is clamped to +-12 semitones, and any nonzero magnitude under one semitone becomes +-1. Exactly 0 is a unison passthrough.

Object layout (ctor `FUN_18063d5d0`; all three buffer pairs are `PS_BUFLEN` floats):

| offset | meaning |
|---|---|
| `0x00` | int16 interleaved source |
| `0x38`/`0x40` | dry float L/R, filled by `FUN_18063d9e0` |
| `0x58`/`0x60` | output float L/R |
| `0x244` | 441, autocorrelation window (10 ms) |
| `0x248` | output cursor; the only state kept across calls |
| `0x24c` | 17640, input buffer length (400 ms) |
| `0x250`/`0x258` | grain buffer L/R |
| `0x260` | 17640, input load count |
| `0x268`/`0x270` | input window float L/R |
| `0x278` | 17640, accumulator capacity |
| `0x280`/`0x288` | output accumulator L/R |

Each block starts its input at the block's own first sample, whatever is still waiting in the output accumulator, then runs passes until the accumulator holds a block.

Stage 1, pitch period: each pass reloads the 17640-frame window from the source cursor, then autocorrelates 441 left-channel samples at every lag from 132 to 882 (`0x84` to `0x372`, 50 to 334 Hz), keeping a running max in a double. The winning lag applies to both channels. Ties keep the earlier lag, so a silent window gives 132. The loader zeroes both channels where the left sample is 0 (`0x180642b43`), like `FUN_18063d9e0`.

Stage 2, grain (SOLA splice). `c` is the read position inside the window and `w` the write position in the grain buffer, both 0 at the block's first pass. `f = j/lag`:

```
ratio < 1 (drop one period):
    hop = int(lag / (1/ratio - 1) + 0.5)
    grain[w+j]     = (1-f)*in[c+j] + f*in[c+lag+j]              j in [0, lag)
    grain[w+lag..] = in[c+2*lag ..]                              up to hop samples from w
    count = hop + lag ;  c += hop + lag ;  w += hop
ratio > 1 (repeat one period):
    hop = int(lag / (ratio - 1) + 0.5)
    grain[w+j]       = in[c+j]                                   j in [0, lag)
    grain[w+lag+j]   = (1-f)*in[c+lag+j] + f*in[c+j]             j in [0, lag)
    grain[w+2*lag..] = in[c+lag ..]                              up to hop+lag samples from w
    count = hop ;  c += hop ;  w += hop + lag
```

This changes duration without a discontinuity, not pitch. The source cursor also advances by `c` after each pass.

Stage 3, 25-tap windowed sinc resample into `0x280`/`0x288`, which moves the pitch:

```
for i in [0, count):                       # reads from the start of the grain buffer on every pass
    c = int(i*ratio)
    for k in [c-12, c+12]:
        if k < 0: skip
        x = (i*ratio - k) * pi
        w = (x == 0) ? 1.0 : sinf(x) / x
        acc[cursor + i] += w * grain[k]
```

Both directions run the same code (`0x180643337` up, `0x180643a73` down).

Stage 4, mix: once the accumulator holds a block, `out = (1-mix)*dry + mix*acc` against this call's dry buffers. The accumulator is `memmove`d down by the block length and zero-filled.

When a laser sweeps the amount (§6.3), the accumulator and grain buffer are cleared in the block after each laser segment ends.

Implemented as `fx_dsp.fx_pitchshift`.

### 4.11 Pitch & Speed (id 13, kind 14, wrapper `0x180632c10`)

The wrapper does no DSP. Case `0xd` in `FUN_18022db60` pushes three floats per definition (`+0x16c`, `+0x170`, `+0x174`) into the vector at `+0x190`. The wrapper reads them, wraps them in `std::function<float(float)>` objects and calls one routine:

```
std::shared_ptr<BMSoundLib2017::WaveBuffer> ApplyPitchAndSpeed(
    short const*, unsigned __int64, int, int,
    std::function<float(float)>,   // 1: PITCH, semitones
    std::function<float(float)>,   // 2: SPEED, playback-rate multiplier
    std::function<float(float)>,   // 3: MIX, percent
    std::function<float(float)>)   // 4: TIME, progress remap
```

So `13, p1, p2, p3` is `mix%, semitones, speed`.

Each parameter is used only when it differs from neutral by more than `FLT_EPSILON` (`|p2| > e` at `0x180632cf6`, `|p3 - 1| > e` at `0x180632db8`, `|p1 - 100| > e` at `0x180632e5b`). Otherwise the wrapper passes an empty `std::function`, meaning "leave alone". So `13, 100.00, 0.00, 1.00`, the most common id-13 row, does nothing. At mix 100 there's no mixing stage.

The mixing stage (`0x18062ca80`, both the speed-1 loop and the second-render loop) advances one interleaved sample per pass but blends a whole frame of `channels` samples from that position, so in stereo every sample is blended twice. With mix fraction `m` the output is `(1 - m*m)*dry + m*m*wet`, not `(1-m)*dry + m*wet`: authored 60 plays as 36% wet, 72 as 52%.

Speed is a playback rate. `FUN_180784e10` advances a 16.16 position accumulator by `(int)(65536.0/speed + 0.5)` per input frame consumed: speed 2 eats two input frames per output frame, 0.5 eats half a frame, and `speed <= 0` freezes. Charts use 0, 0.5, 1 and 2. Pitch is `powf(2, semitones/12)` at `0x18062d92e`, unclamped (charts range over [-24, 24]).

When speed isn't 1, the dry side of the mix isn't the dry track. `FUN_18062ca80` renders twice, once with both parameters and once with the same speed and a constant-0 pitch lambda (`0x1802be750`, at `0x18062cf79`), and mixes against the second render. At speed 1 the second pass is skipped (`0x18062ce2b`), and the dry side is read from `start - start % 4`, so it lags the track by up to 3 samples.

The input runs from the note's first frame to the end of the buffer, not the note's end (`0x18062cd2f`), so speed > 1 pulls audio from after the note. The output is `end - start + 1` frames, `memcpy`d back (`0x180633227`).

The engine is PhaseGear, a third-party FFT phase vocoder (`BMSoundLib2017::PhaseGearDriverImpl`, ctor `0x180620010`, per-block driver `0x180620860`, plus `PhaseGearCore`, `PhaseGearSignalProc` and `PhaseGearLib::FFTHandler`). From `PhaseGearCore::Initialize` (`0x180784910`): frame size `1 << (log2(sampleRate) - 4)` = 2048, synthesis hop `frame >> 2` (4x overlap), and a ring buffer primed with `frame/2` zeros. Pitch and speed reach it via `0x180784600` (`core+0x38`) and `0x180784620` (`core+0x34`), gated by `core+0x30`. A formant section (`core+0x44..0x4c`) and a four-band section (`core+0x60`, stride `0x18`) exist, but this caller leaves them off.

Per output hop of 512 samples:

* The first frame is centred on the note's start. Each later one is centred `512/speed` samples further on. The analysis window is a sine.
* Magnitudes are integers. A peak is a bin louder than the bin on each side. It owns those two bins, and every other bin stands alone.
* A peak's frequency comes from its neighbours' magnitudes. Below bin 8 the phase advance since the last frame refines it, and above bin 100 the bin's own frequency is used. For peaks below bin 12, an owned bin goes its own way if its frequency is more than 0.55 bin from the peak's.
* A peak's phase advances by `frequency * (512*pitch - input advance)`, half with the old frame's peaks and half with the new one's. Left and right share one phase.
* Each peak's phase then snaps back to the input's, read at one time lag for the whole frame. The lag is up to 251 samples either way, and the one that best fits up to 8 of the loudest peaks in each channel wins.
* Below about bin 200 (4.3 kHz) a peak keeps running instead, unless it grew by more than 1.6 times since the last frame (an attack) or is already close to the input.
* Pitch is shifted by moving bins, split linearly between two bins below 10 kHz and rounded to one above.
* Only the hop around the frame's centre is used, joined to the last one by a 96-sample half-cosine crossfade (`44100/459`) and divided by the analysis window.

Sines, cosines and arctangents come from tables (4096-entry cosine, 512-entry arctangent, `255*|sin|` and `255*sin^2`), and phases are 32-bit fractions of a turn.

Implemented as `fx_dsp.fx_pitch_speed`. PhaseGear's 32-bit overflow at peak magnitudes of 32768 and up isn't reproduced.

### 4.12 Excerpt (id 14)

Mixes a piece from elsewhere in the song over the note. The 2026-10-27 build has it and the older one doesn't. 18 charts of 9 songs define it.

```
14, wet, dry, flags, position, pan, freq, Q

flags, decimal digits:
  ones       unit of position: 0 = measure (28.75 is three quarters into measure 28), 1 = seconds
  tens       1 = play backwards
  hundreds   1 = use the dry field, clamp both to 0..200;  otherwise dry = 100 - wet, both 0..100
  thousands  1 = low pass the piece, 2 = high pass it (freq, Q)
position < 0 starts at the note itself
```

Pan is 0 to 1, with 0.5 leaving both channels alone:

```
pan <= 0.5:  L' = (pan + 0.5)*l + (0.5 - pan)*r     R' = 2*pan*r
pan >  0.5:  L' = (2 - 2*pan)*l                     R' = (pan - 0.5)*l + (1.5 - pan)*r
out = wet/100 * piece' + dry/100 * buffer
```

The sum wraps at 16 bits where every other effect clamps. Implemented as `fx_dsp.fx_excerpt`.

## 5. Chart to DSP conversion

Chart times become samples as `int(ms * 44.1f)`, with `ms` a 32-bit float, so the fraction is cut off. That holds for FX notes, lasers and AUTO TAB spans.

Wrappers convert chart values using the BPM at the effect's start (`60/BPM`, constant `0x18092e700`). Gate, Flanger and Wobble read the BPM again every block:

| effect | field | conversion | at |
|---|---|---|---|
| Retrigger / Echo | length | beats: `sec = beats * 60/BPM` | `0x180631198`, `0x180631271` |
| Gate | period | beats | `0x180631bb2` to `0x180631bbb` |
| Side Chain | period | beats | `0x180632552` |
| Wobble | rate | cycles per beat: `sec = (60/BPM) / rate` | `0x180632aa0`, `0x180632ab6` |
| Flanger | period | measures: `rate = measures / secPerMeasure` | `0x180631f6b` to `0x180631f8d` |
| Tape Stop (id 4) | duration | seconds, passed through | inline case 7 |
| Tape Stop Ex (id 10) | duration, preroll, window | beats | `0x180632170` to `0x18063218a` |
| Bit Crusher | rate | raw sample count | `0x180630d10` |
| LPF / HPF | freqLo/Hi | Hz, plus the §4.2 exponent | `0x180630110` |

`FUN_18062e2e0` returns the beat numerator active at a position; the flanger uses it for `secPerMeasure`. A laser note's effect index is `noteField[4] - 1` (`FUN_18062ea60` at `0x18062ea7c`); an FX note's definition index is `noteField[4] - 2` (`FUN_18062e3d0` at `0x18062e3f0`).

### 5.1 Laser event grouping and slams

A laser event is a 20-byte struct per adjacent point pair: `{startSample, endSample, startKnob, endKnob, effectIndex}`. `FUN_18062ef70` groups events into runs that are contiguous in time and share an effect index. The wrapper skips runs shorter than one block (`FUN_18062ea60` at `18062ea7c`: `if (gen->blockSize <= (lastEnd - firstStart))`).

A slam (two points on one tick) is a zero-duration step in the knob curve of the run it sits in, so the cutoff jumps across the whole `freqLo..freqHi` range within one block. A run splits wherever the per-point effect index changes, and a slam isolated in a run shorter than one block produces nothing.

A point pair has to sit inside one section. C2 is the node type (1 starts, 0 continues, 2 ends), and a chart can end one laser and start another on the same tick (`2` then `1`). That's a handoff, not a slam: the game draws two sections, schedules no kind-6 event (no slam SE, §6.1.1), and no knob event crosses the boundary. The note converter applies the same rule (`scripts/notes/laser_curves.py`).

### 5.2 Retrigger is locked to the musical grid

Retrigger's repeat cycle runs on the song's grid. A note that starts mid-cycle joins it partway through and can open by replaying audio from before the note. Echo/RetriggerEx is note-locked: its wrapper (`0x180631390`) reaches the shared DSP at `0x1806316a7` with no snap. Retrigger's wrapper `0x180630fa0` calls `FUN_18062e310` at `0x1806310e5`.

Args `(gen, notePos, lengthBeats, secPerBeat)`. It takes the last BPM-list (`gen+0x28`) and time-signature-list (`gen+0x30`) entries at or before `notePos`:

```
samplesPerBeat    = trunc(2646000 / BPM)
samplesPerMeasure = samplesPerBeat * timeSigNumerator       # raw numerator
period            = trunc(samplesPerBeat * lengthBeats)
anchor            = max(lastBpmChangePos, lastTimeSigChangePos)   # cmovle at 0x18062e387
offset            = ((notePos - anchor) % samplesPerMeasure) % period
if offset > period - 512:  offset = 0                       # 0x18092e884 = 512.0
return offset
```

The wrapper then does `snappedStart = notePos - offset` (`0x1806310ea`). Example: a 2-beat Retrigger at 210 BPM has `samplesPerBeat` 12600 and `period` 25200. A note one beat in gets offset 12600, so with `count` 16 (1575-sample slices) it opens at slice 8.

`render_chart.py` computes this in `lead_samples`, renders from `offset` samples before the note and discards the pre-roll.

### 5.3 `#BEAT RESOLUTION`

Cells per beat is set per chart by the optional `#BEAT RESOLUTION` tag: 48 when absent, which is nearly every chart, otherwise 144, 240 or 480. `VoxChart` reads it and hands it to `Timeline`, which `render_chart.py` shares with the note converter.

### 5.3b The beat column is in denominator units

The beat in `measure,beat,cell` is one denominator unit, `res * 4 / den` cells: 48 in 4/4 and 12 in 15/16. `Timeline.tick_at` computes it that way.

### 5.3c Laser positions

Laser positions are integers 0 to 127 in format 10 and floats 0 to 1 in later formats (a value above 1 is divided by 127 whatever the version). `render_chart.py` takes laser points from `VoxChart`, so it reads them the same way the note converter does; a format 10 position of exactly `1` is 1/127, not full scale.

### 5.4 Render order and overlapping holds

The engine renders the whole song into six buffers while it loads, then switches between them during play. Each starts from the boosted song. In order:

1. FX-L holds
2. FX-L holds, with the lasers that touch them
3. FX-R holds
4. FX-R holds, with the lasers that touch them
5. lasers alone
6. AUTO TAB spans, with the lasers that touch them

Buffers 2 and 4 are copies of 1 and 3. A hold under a C4=6 laser is rendered again there with the sweep (§6.3), and each laser filter then reads what the holds wrote. The order is audible because the Flanger's LFO runs on through every render (§4.8).

In a pair, the first effect reads the boosted song and the second reads the buffer so far. One hold never reads the other button's output.

The buffer that plays follows what is held and whether a laser is live. Where both buttons are down, the later press is heard until it ends, then the other hold again if it's still down. Holds on one button that touch end to start count as one press. In the game, a chart that starts both holds on the same tick plays whichever the player pressed later. `render_chart.py` plays FX-R. During an AUTO TAB span its buffer plays whenever a laser is live.

## 6. Reference implementation

`fx_dsp.py` implements §4 on 16-bit WAVs in the same float domain with the same clamps and block structure. It needs `numpy` (optionally `scipy`) and `ffmpeg` for `.s3v`.

```bash
python scripts/audio/fx_dsp.py in.wav out.wav --effect retrigger --params 95,2.0,1.0,4,0.85,0.15
python scripts/audio/fx_dsp.py in.wav out.wav --effect laser_lpf --params 90,400,18000,0.7 --knob 0:0,4:127
python scripts/audio/fx_dsp.py in.wav out.wav --effect wobble --params 80,0,3,500,18000,4.0,1.4 --range 8:16
python scripts/audio/fx_dsp.py --list
```

`render_chart.py` drives it from a chart: parses the `.vox`, decodes the `.s3v`, applies every FX hold and laser segment, and adds the device ParamEq and music duck (§7.1) and the layered SE (§6.1).

```bash
python scripts/audio/render_chart.py data/music/2229_kamui_tjhangneil -d 5m -o kamui_fx.ogg
```

The `-o` extension picks the container (default Vorbis). Use `.wav` for the §7 metric.

Flags:

```
device ParamEq (7.1)
  --no-peak          skip it
  --peak-delay S     knob lag (default 0.081, the engine's 80 ms and the next frame)
  --peak-always      run it during every laser, not only C4 = 0
  --peak-post-se     put it after the SE mix
  --no-duck          skip the music duck
  --duck-rate R      chase the duck at R gain/s (default: instant)
  --duck-hold        freeze the duck target between lasers
  --peak-gain-scale  multiplies the resonant gain (default 1.0, the engine's value)
  --peak-max-gain    ceiling in dB (default 15, the most the engine reaches)

layered SE (6.1)
  --no-se            skip them
  --slam-index N     which virtical_shot sample a slam plays (0 or 1)
  --se-polyphonic    let overlapping slams sum instead of restarting one voice
  --se-trim X        multiplier on header-derived SE gains (default 1.0, 6.1.4)
  --slam-gain X      override the slam level, bypassing header and trim
  --se-gain X        the same for FX chip samples

effect behaviour
  --no-grid-snap       start Retrigger at the note (5.2)
  --no-auto-tab        skip #TRACK AUTO TAB spans (6.3)
  --no-param-assign-sweep  borrowed effects use authored parameters (6.3)
  --no-tapestop-ex     leave Tape Stop Ex dry (4.6b)
  --no-pitchshift      leave Pitch Shift dry (4.10)
  --no-pitch-speed     leave id 13 dry (4.11)
  --wobble-legacy-period read Wobble's C6 as a period (4.9)
  --filter-max-resonance DB  resonance cap on LPF/HPF (4.1b, default 99, no cap)
  --filter-resonance-scale X  scale that resonance in dB (4.1b)
  --mix-scale X        scale every effect's mix
  --no-stage-clip      keep float between stages (8.1)

output
  -b, --block N        per-block update size (default 512)
  --master-gain X      gain before the hard clip (6.2)
  --dry PATH           also write the untouched decode
```

`.vox` track layout: `#TRACK1` VOL-L, `#TRACK2` FX-L, `#TRACK3..6` BT-A..D, `#TRACK7` FX-R, `#TRACK8` VOL-R.

```
FX    C0 timing   C1 length(cells, 0=chip)   C2 chip:sample / hold:effect+2   C3 cells-per-chain
laser C0 timing   C1 position (v10 0..127, v12 0.0..1.0)   C2 node type (0 mid/1 start/2 end)
      C3 roll type   C4 LASER EFFECT   C5 range (1/2 wide)   C6 unused
      C7 curve type  C8 roll length    C9 cells-per-chain
```

FX chips apply no track effect (zero length, and the wrappers need a full block) but trigger a sample (§6.1). A worked example (`2229_kamui_tjhangneil` MXM) is in the evidence file.

### 6.1 The layered SE bank

Two gameplay events mix a sample over the track from `data/sound/ver5/general_sampler.s3p` (bank id 9, registered at `0x1805c5960`; `sys_sd_shotfx.2dx` is bank 4 with the same 15 names).

```
'S3P0', u32 count, count * { u32 offset, u32 size }
each entry: 'S3V0', u32 headerSize, ... , then an ASF/WMA stream at +headerSize
```

| idx | name | dur | attack | role |
|---|---|---|---|---|
| 0 | `fs00_virtical_se01` | 1.78 s | 228 ms | laser slam (played from bank `0xd`, 6.1.1) |
| 1 | `fs01_virtical_se02` | 3.03 s | 1.1 ms | also a laser sound, not played by slams |
| 2 to 14 | `fs02_shot01` to `fs14_shot13` | 0.40 to 6.15 s | 1 to 30 ms | FX chip hits |

On a chip, the FX note's C2 is a `general_sampler` index (on a hold the same column is effect + 2). 0 and 255 are silent, and nearly all chips are 0. The names are in `vox_format.md` under `#TRACK2`/`#TRACK7`.

### 6.1.1 Trigger code

Voice API: `Play = FUN_1805c6ec0(this, bankId, sampleIdx, flag)` (voice `vtable+0x10`), `SetVolume = FUN_1805c6e40(this, bankId, sampleIdx, vol)` (`vtable+0x40`, `vol/127`). Both triggers are in the event dispatcher `FUN_180407200`. Ghidra types its selector as `float`, so case labels show as denormals (`2.8026e-45` = 2, `4.2039e-45` = 3, and so on).

FX chip, case 4:

```c
if ((0 < (int)idx) && (idx != 255)) {
    snd = FUN_1800967c0();
    FUN_1805c6ec0(snd, 9, idx);        // bank 9 = ver5/general_sampler
}
```

Case 3 mirrors VOL-R (`if (field == 2) v = 1.0f - v;`, §7.1).

A laser slam plays in two stages. Event kind 6 (`0x18040773a`, tag 5) is a scheduled play request, queued at `gameAudio+0x80`:

```c
entry.index = event.a;                                     // event+0x08, verbatim
entry.due   = now - (long long)((event.time - audioPos) * 1000.0f);
```

Drained later in the same call once `entry.due < now`:

```c
FUN_1805c6ec0(snd, 0xd, entry.index, 0);   // bank 0xd = ver5/virtical_shot
```

Bank `0xd` is `/data/sound/ver5/virtical_shot.s3p`, whose two entries hold the same audio as `general_sampler`'s first two. The sample index comes from `event+0x08`, and the code that builds the event always writes 0 there (2026-10-27: `0x1804a2810`, the write is at `0x1804a28f6`). `render_chart.py` plays `general_sampler[0]`, and `--slam-index 1` selects the other.

Both sounds are timed against the chart clock, which runs 12 ms behind the song, or 14 ms on one machine type (2026-10-27: `0x18049dc60`). In gameplay videos a slam comes 7 ms after its note on average and a chip 11 ms, give or take 3.5 ms. `render_chart.py` plays both on the note, and `SLAM_DELAY` and `CHIP_DELAY` move them.

Bank table, from `FUN_1805c5960`:

```
0 sys_sd_credit.2dx   1 sys_sd_sram.2dx    2 <the song's own .s3v, loaded per song>
3 sys_sd.2dx          4 sys_sd_shotfx.2dx  6 00_title_bgm_06   7 sys_sd_virtical.2dx
8 ver6/bgm_00         9 ver5/general_sampler   0xd ver5/virtical_shot
0xe voice_mitsuru_00  0xf voice_tama_00     0x10 hexa    0xa..0xc,0x11..0x18 ver6/se_*
```

### 6.1.2 No level goes through Play

Both SE `Play` calls pass flag 0 (`0x18040752a` chip, `0x1804080e4` slam), voice `vtable+0x10` (`0x1806a1cc0`) takes no gain, and none of the 19 `SetVolume` call sites names bank 9 or `0xd`. Voices start at unity (`VoiceImpl` ctor `0x1806a183a`). An SE's level comes from its header gain (6.1.4) and from the sample itself: the chips are mastered hot, several at full scale, and the slam peaks lower with a 228 ms swell.

### 6.1.3 One voice per sample

`Play` resolves to a single persistent voice per `(bank, sampleIndex)`, allocated at bank load:

```c
voices = FUN_1805c5830(bank);                  // vector<shared_ptr<Voice>>, 16 bytes/entry
voice  = voices[index];
voice->vtable[0x10](flag);
```

Playing a sample that's still sounding restarts its voice. VOL-L and VOL-R slamming together is one Play. `render_chart.py` truncates each slam at the next onset, and `--se-polyphonic` sums them instead.

### 6.1.4 Per-sample gain is in the `S3V0` header

Each `.s3p` entry and each standalone `.s3v` starts with a 32-byte header:

```
+0x00  'S3V0'
+0x04  u32   header size (always 0x20)
+0x08  u32   payload size
+0x0c  u32   checksum
+0x10  u32   (0 for every gameplay sample)
+0x14  i16   gain, 8.8 fixed-point dB          <-- the level
+0x16  i16   gain trim, same units (0 for gameplay samples)
+0x18  u32   (0)
+0x1c  i16   pan, /32768 (0 for gameplay samples)
```

The bank loader (`0x1805ce7b0`, `'S3V0'` check at `0x1805ce834`):

```
1805cec47  movsx r13d, word [rbp+4]      ; hdr +0x14
1805cec4c  movsx ecx,  word [rbp+6]      ; hdr +0x16
1805cec50  add   ecx, r13d
           xmm1 = (float)((double)ecx * 0.00390625) * 0.05     ; /256 dB, then /20
           xmm0 = 10.0
1805cec6b  call  powf                                          ; 0x18076b420
1805cec76  call  rbx                     ; voice->GetMixerConnection(0)->SetGain(xmm1)
           ... then pan: (float)((double)(i16)hdr[+0x1c] * (1/32768)) -> voice vtable+0x50
```

```
gain = 10 ^ ( ( (i16)hdr[0x14] + (i16)hdr[0x16] ) / 256 / 20 )
```

File values are mostly multiples of `0x80` (0.5 dB steps). The gain lands on the voice's mixer connection: `VoiceImpl::vtable+0xd0` (`0x1806a2fc0`) returns `this->connections[i]`, and `MixerConnectionImpl::vtable+0x20` (`0x1802fbf40`) is `movss [conn+0x20], xmm1`. Nothing changes it afterwards. The standalone `.s3v` loader (`0x1805cf8c8`) does the same for the song.

| bank | sample | `hdr+0x14` | dB | linear |
|---|---|---|---|---|
| `0xd` virtical_shot | 0 `fs00_virtical_se01` (slam) | -1324 | -5.172 | 0.5513 |
| `0xd` virtical_shot | 1 `fs01_virtical_se02` | -2072 | -8.094 | 0.3938 |
| 9 general_sampler | 0, 1 | -1324 | -5.172 | 0.5513 |
| 9 general_sampler | 2..13 (FX chips) | -3328 | -13.000 | 0.2239 |
| 9 general_sampler | 14 `fs14_shot13` | 0 | 0.000 | 1.0000 |
| 2 | `2229_kamui_tjhangneil.s3v` (music) | 0 | 0.000 | 1.0000 |

Chips sit 7.83 dB below the slam, and the music is at unity. `virtical_shot[1]` and `general_sampler[1]` hold identical audio with different header gains, so the gain is per bank entry.

The current game plays chips at the header's level: in 13 charts recorded from it they fit 0.93 times the header gain. Recordings of older versions fit 1.3 times. Two loader results are untraced: the standalone `.s3v` loader keeps a second `powf` result at `[rsp+0x60]`, and the `.s3p` loader appends the gain to a `std::vector<float>` (`0x1805ced2c`).

`load_sample_bank` returns each sample's header gain, and every SE mixes at `header_gain * --se-trim`. The default of 1.0 plays what the files say, 1.3 matches the older recordings, and `--slam-gain` and `--se-gain` bypass both.

### 6.2 Output stage: `CGainWithHardLimiter`

`BMSoundLib2017::CGainWithHardLimiter::Process` (`0x18069f090`, vftable `0x180925df8`):

```
gain  = this->0x18 (float)     set by 0x1802f8120
limit = this->0x1c (float)     set by 0x1802fbf30 (both at once: 0x1802ffe90)
for each sample (SSE, 4 at a time):
    x = x * gain
    x = min(max(x, -limit), +limit)
```

A gain and a hard clip, with no knee, lookahead or release. `--master-gain` sets the gain.

### 6.3 `#TRACK AUTO TAB` and `#TAB PARAM ASSIGN INFO`

`#TRACK AUTO TAB` lets a laser span run an effect pair borrowed from `#FXBUTTON EFFECT INFO`. `#TAB PARAM ASSIGN INFO` can attach a rule that the laser position drives one of the pair's parameters between two bounds. `render_chart.py` applies both (`--no-auto-tab` and `--no-param-assign-sweep` turn them off).

The same rule applies to an ordinary FX hold while a C4=6 laser is live: both go through `FUN_18062ef70`.

AUTO TAB is used in about a third of charts. PARAM ASSIGN has 24 rows in every chart, but only about 5% have nonzero C1 to C3.

```
#TAB PARAM ASSIGN INFO, one row per #FXBUTTON EFFECT INFO slot (24 rows = 12 pairs x 2):
  C0  effect-pair index, 0-indexed (always 0,0,1,1,...,11,11)
  C1  index of the pair's own parameter to modulate (0 = none)
  C2/C3  bounds the parameter is swept between

#TRACK AUTO TAB rows (same shape as an FX hold):
  C0 timing   C1 length (cells)   C2 effect index, 2-INDEXED: pair = C2 - 2
```

The sweep is `value = C2 + (C3 - C2) * level`, where `level` is the laser's knob from 0 to 1. It's read at the first sample of every 512-sample block, and `param1` and `param2` are chosen by chain position. The control source is a C4=6 laser.

`FUN_18062ef70` cuts each laser segment that overlaps the span to the span's edges, with its two knobs rounded to whole numbers and a flag set when it is C4=6. If any segment is flagged, the pair goes through the animated dispatcher `0x180633360`, over the stretch from the first segment's start to the last one's end. A segment overlaps when `start < spanEnd` and `end >= spanStart`, so a laser that ends on the exact sample a hold starts counts. In the older build the second test is `end > spanStart`.

A laser filter over a hold starts at the first merged laser piece (§4.2) that touches the hold, not at the start of the laser.

Block effects look the value up in the first segment whose end is at or after the block's first sample:

* flagged segment: `C2 + (C3 - C2) * level`, with `level` interpolated between the segment's knobs
* any other segment: the authored value
* a gap between segments takes the next segment's first value
* a segment that ends where the span starts decides the first block

Most parameters move in a straight line from C2 to C3. The others:

| parameter | how it moves |
|---|---|
| Wobble's two frequencies, low pass and high pass cutoff | evenly in pitch: `C2 * (C3/C2) ** level` |
| Retrigger and Echo count, Gate steps, Bit Crusher rate | straight, rounded to a whole number |
| lengths and periods of Retrigger, Echo, Gate, Side Chain and Tape Stop Ex | straight, with C2 and C3 in seconds, not beats |
| Wobble rate | straight, as a period in seconds |

Low pass and high pass number their parameters 1 mix, 2 cutoff, 3 Q here, and the low pass sweeps backwards, from C3 to C2. A swept Bit Crusher leaves its first 512 samples dry.

The effect is not restarted per block. Pitch & Speed (`0x1806371f0`) gets the swept parameter as a `std::function` of time and renders once. Its evaluator `0x180637cc0` returns the swept value inside a flagged segment and the authored value elsewhere, at every sample for mix and every hop for pitch and speed.

`render_chart.py` follows this exactly for every Flanger parameter except the stage count, Pitch Shift's amount, all of Pitch & Speed, Retrigger's count and any effect's mix. For other parameters, each block comes from a render of the whole span at that block's value (64 steps), so the effect's own clock runs on.

Example: the AUTO TAB row `021,03,00  96  8` selects pair 8-2=6. If that pair's assign row is `6, 3, 3.00, 0.50`, the sweep drives param 3 of a Flanger, its period, from 3.00 to 0.50 measures. Most AUTO TAB spans land on an unmodulated pair and run at their authored parameters.

`#TRACK ORIGINAL L/R` has no effect on audio. It holds only the un-interpolated control points, and `#TRACK1`/`#TRACK8` already carry the sequence that plays.
 