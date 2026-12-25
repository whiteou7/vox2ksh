# VOX format documentation

## Credits

This document began as **zacharied's** VOX format notes and was substantially rewritten and extended by **m0seng**, whose v10/v12-focused version is what this project inherited.

## Conventions

+ **Tabsep** is short for "tab-separated".
+ **Commasep** is short for "comma-separated". Comma-separated lines have a tab after each comma in every chart, but the game accepts any whitespace there, or none.
+ **CX**, where X is a number, refers to a specific *0-indexed* column in tab- or comma-separated data.
+ **(v10)**, **(v12)** and **(v13)** denote version-specific parts of the format.
+ **(Ndp)**, where N is a number, indicates a number to N decimal places.

## Encoding

The game reads the bytes as they are and never converts them, so a file has no declared encoding. Japanese text only appears in comments. Most files that have any are **Shift-JIS**, a few from April 2021 on are **UTF-8**, and everything else is plain ASCII. Try UTF-8 first and fall back to Shift-JIS.

## Comments

A line that starts with `//` is a **comment** and is skipped. Text after the last column the game reads on a row is ignored too, so `//` also works at the end of a row. Empty lines are skipped.

All VOX files begin with the following three lines:

```
//====================================
// SOUND VOLTEX OUTPUT TEXT FILE
//====================================
```

## Timings and time signatures

**Timings** describe points in time throughout the format:

```
 +---------- Measure: bar number (1-indexed)
 |  +------- Beat within the measure (1-indexed)
 |  |  +---- Cell within the beat (0-indexed)
 |  |  |
mmm,bb,cc
```

**The beat column counts the local time signature's own denominator unit, not quarter notes.** A 15/16 measure runs `bb` = 1..15 one *16th note* apart; a 4/4 measure runs `bb` = 1..4 one quarter apart. This is worth stating twice because reading `bb` as quarter notes is silent and plausible — it is right on the 94 % of charts that are 4/4 throughout, and puts every event past the first beat of a `/8`, `/16` or `/32` measure whole measures late on the rest.

**Time signatures** describe the division of each measure into beats and cells, and are made up of a top and a bottom number:

+ The top number is the **number of beats per measure**.
+ The bottom number is the **beat value**.
    + Let $x$ be the number of cells in a full 4/4 measure (= `BEAT RESOLUTION` * 4) (usually $x$ = 192).
    + The beat value is then "beats per full 4/4 measure", or "beats per $x$ cells".
    + This is usually a power of 2 (although other divisors of $x$ should work).
    + **Number of cells per beat** = $x$ / beat value

For example: with $x$ = 192, a bar with time signature 4/4 has 4 beats per measure and 192/4 = 48 cells per beat; a 15/16 bar has 15 beats and 192/16 = 12 cells per beat, so the bar is 180 cells long and its last addressable position is `bbb,15,11`.

Both halves hold across the whole 8254-chart corpus: over 7,492,359 timing rows, **no row has `bb` >= the numerator and none has `cc` >= $x$ / beat value**, for any resolution or denominator present (48, 144, 240 and 480; `/1` through `/36`).

Time signature changes live in `#BEAT INFO`, BPM changes in `#BPM INFO`.

## Sections and tags

A VOX file is split into **sections**, broadly divided into:

+ **metadata sections**, which describe the whole chart — time signatures, BPMs, FX definitions;
+ **tracks**, which contain timed elements — notes, FX, lasers, camera movements.

Sections are enclosed by **tags**, lines beginning with `#`. Each section starts with an opening tag naming the section type and ends at the next line starting with `#END`. Some official charts contain extra closing tags which do not close a section; these can be ignored.

Tags are only recognised between sections. Inside one, a line starting with `#` that isn't `#END` is read as a row, fails to parse and is dropped, which is how `#334,01,00	HudY ...` disables a row in 666.

## Metadata

Listed in order of appearance.

### `#FORMAT VERSION`

Single integer denoting the VOX version. The game loads 6 to 13. No chart in the current data is older than 10.

Versions 6 to 9 go through a separate, older parser. It reads the same rows with these differences:

+ Sections it knows: `#BEAT INFO`, `#BPM INFO`, `#TILT MODE INFO`, `#LYRIC INFO`, `#END POSITION`, `#TAB EFFECT INFO`, `#FXBUTTON EFFECT INFO`, `#TAB PARAM ASSIGN INFO`, `#REVERB PARAM INFO`, `#TRACK1` to `#TRACK9`, `#TRACK AUTO TAB` and `#SPCONTROLER`. Everything else is skipped, including `#BEAT RESOLUTION`.
+ Laser rows stop at C5 (position, node type, roll type, filter, range). Positions are 0 - 127 with 63 and 64 both the exact centre.
+ BT and FX rows are C0 to C2. On an FX hold, effect `255` means none and `254` is effect 14.
+ `#TAB EFFECT INFO` rows are the effect type and four numbers.

### (v12) `#BEAT RESOLUTION`

(Optional) Single integer denoting the number of cells in a 1/4th note, 48 by default.

### `#BEAT INFO`

(Tabsep) Defines time signature over the chart.

+ C0: Timing. Always the start of a measure (no known counterexamples).
+ C1/C2: Time signature (see Timings)
    + C1: Top number (beats per measure)
    + C2: Bottom number (beat value)
+ Entries can overlap in time; one example is Xevel MXM.

### `#BPM INFO`

(Tabsep) Defines BPM and pauses over the chart.

+ C0: Timing
+ C1: Beats per minute (4dp)
+ C2: Pause. A number, `4` in nearly every chart, followed by `-` for a pause: the notes stop scrolling until the next entry while the song plays on. The number itself has no effect.
+ Unlike time signatures, BPM changes can occur away from the start of a measure. This is possible, though uncommon, with pauses too (Xevel MXM is the only known example).

### (v13) `#BPM OPTION`

(Optional) (Tabsep) One option per line, a name and a value.

+ `RepresentativeBpm`: a float, e.g. `249` or `174.0000`. The song's main BPM. Without it, the game takes the BPM that is active for the longest total time.
+ `ConstantScroll`: `0` or `1`. With `1`, notes scroll at one speed through every BPM change, the speed they would have at the representative BPM. It also turns off the notice the game gives up to 2 seconds before a BPM change. Pauses still stop the notes.

### (v13) `#GAUGE OPTION`

(Optional) (Tabsep) `TotalGaugeMag` and a float above 0. Every gauge gain is multiplied by it; losses are not.

### `#TILT MODE INFO`

+ C0: Timing
+ C1: Tilt mode
    + `0`: Normal tilt with laser
    + `1`: Bigger tilt with laser
    + `2`: Bigger tilt with laser, stay at maximum tilt
    + Set to `0` for almost all recent charts; notable exceptions include Fiat Lux XCD and OVER+TURE MXM.

### `#LYRIC INFO`

(Tabsep) Obsolete and empty in every chart. A row is a timing, an integer and a string, which the game parses and then never uses. zacharied notes it "defines stuff like Two-Torial's LISTEN"; `SpecialN` commands in `#SPCONTROLER` replaced it.

### `#END POSITION`

Single timing defining the end of the chart. This is the arcade chart's official end and often runs measures past the last note, into silence.

### `#TAB EFFECT INFO`

(Commasep) Five lines, corresponding to laser effects 1-5 referenced by laser tracks (`#TRACK1`/`#TRACK8`).

+ C0: Effect type
    + `1`: Lowpass filter
    + `2`: Highpass filter
        + Parameters for both filters:
        + C1: Mix % (2dp)
        + C2/C3: Lower/upper bounds of cutoff (2dp)
            + The laser's position is the interpolated value between the bounds.
            + Lowpass: default side high, opposite side low. Highpass: default side low, opposite side high.
        + C4: Filter resonance (2dp)
    + `3`: Bitcrush
        + C1: Mix % (2dp)
        + C2: Sample rate reduction factor (integer)

### `#FXBUTTON EFFECT INFO`

(Commasep) 12 pairs of lines. Each pair corresponds to a pair of effects referenced by FX tracks (`#TRACK2`/`#TRACK7`/`#TRACK AUTO TAB`). Both effects in each pair are applied in series. Before v13 a pair can't hold two different effects of one type: the second row's parameters replace the first's.

+ C0: Effect type.

| id   | actual                       |
| ---- | ---------------------------- |
| `0`  | No effect                    |
| `1`  | Retrigger                    |
| `2`  | Gate                         |
| `3`  | Flange                       |
| `4`  | Tape Stop                    |
| `5`  | Side Chain                   |
| `6`  | Wobble                       |
| `7`  | Bit Crusher                  |
| `8`  | Echo / Retrigger Ex          |
| `9`  | Pitch Shift                  |
| `10` | Tape Stop Ex                 |
| `11` | Low Pass Filter              |
| `12` | High Pass Filter             |
| `13` | Pitch & Speed                |
| `14` | Excerpt                      |

+ The number of columns per line depends on the effect type. Exact per-type column order:

    ```
    1  -> %d, %d,  %f, %f, %f, %f, %f      2  -> %d, %f, %d, %f
    3  -> %d, %f,  %f, %f, %d, %f          4  -> %d, %f, %f, %f
    5  -> %d, %f,  %f, %d, %d, %d          6  -> %d, %d, %d, %f, %f, %f, %f, %f
    7  -> %d, %f,  %d                      8  -> %d, %d, %f, %f, %f, %f, %f, %f
    9  -> %d, %f,  %f                      10 -> %d, %f, %f, %f, %f, %f
    11 -> %d, %f,  %f, %f, %f              12 -> %d, %f, %f, %f, %f
    13 -> %d, %f,  %f, %f                  14 -> %d, %f, %f, %d, %f, %f, %f, %f
    ```

+ **Id 13 is `mix%, pitch in semitones, speed multiplier`** — the engine's own routine is named `ApplyPitchAndSpeed` and each of the three columns is only honoured when it differs from its neutral value (`100`, `0`, `1`), so the very common row `13, 100.00, 0.00, 1.00` is an inert pair filler. Speed is a playback-rate multiplier on the source, independent of pitch: `2` plays the region twice as fast, `0.5` half, `0` freezes it. See [`audio_engine.md`](audio_engine.md) §4.11.

+ **Id 14 is `wet%, dry%, flags, position, pan, cutoff, Q`**. It mixes a piece from elsewhere in the song over the note. `flags` is read digit by digit: ones = unit of `position` (0 measure, 1 seconds), tens = 1 to play backwards, hundreds = 1 to use the dry column, thousands = 1 low pass or 2 high pass. A negative position starts at the note itself. Example from `2413_no1_hommarju`: `14, 100.00, 1.00, 0, 28.75, 0.50, 0.00, 0.00` replaces the note with the audio from three quarters into measure 28. See [`audio_engine.md`](audio_engine.md) §4.12.

+ **Units are not uniform, and are not all seconds.** Period/length fields are mostly in **beats** (converted with `60/BPM` by each effect's wrapper), but not all:

    | effect | field | unit |
    |---|---|---|
    | Retrigger / Echo | length | beats |
    | Echo | lead (7th field) | beats, how long before the note the repeats start; `0.00` in every chart |
    | Gate | period | beats |
    | Side Chain | period | beats |
    | Wobble | rate | **cycles per beat** — a rate, not a period; the wrapper takes its reciprocal |
    | Flanger | period | **measures** |
    | Tape Stop (id 4) | duration | **seconds** — passed through unconverted |
    | Tape Stop Ex (id 10) | duration, preroll, window | **beats** — unlike id 4 |
    | Bit Crusher | rate | raw sample count |

### `#TAB PARAM ASSIGN INFO`

(Commasep) Lets lasers modulate a parameter of the effects defined in `#FXBUTTON EFFECT INFO`, when enabled in `#TRACK AUTO TAB`.

Always exactly 24 rows, one row per `#FXBUTTON EFFECT INFO` line, present whether used or not.

+ C0: index of effect pair in `#FXBUTTON EFFECT INFO` (0-indexed).`0,0,1,1,2,2,…,11,11`.
+ C1: index of the pair's parameter to be adjusted
    + `0`: no parameter to be adjusted
    + Otherwise, 0-indexed with respect to column (1-indexed w.r.t. parameter).
+ C2/C3: the bounds the parameter is swept between, as a *from → to* pair rather than an ordering — C2 > C3 occurs in real data (e.g. `6, 3, 3.00, 0.50` and `2, 2, 24.00, 4.00`). The laser drives it as `value = C2 + (C3 - C2) · clamp(laserPosition, 0, 1)`, refreshed every 512 samples, with C1 selecting which of the pair's two effects is modulated by chain position. The control source is a laser with C4 = 6.
+ Worked example — `0002_broken_iroha` 4i, the smallest chart carrying a nonzero row:

    ```
    #TAB PARAM ASSIGN INFO row 12:   6, 3, 3.00, 0.50    -> pair 6 (a Flanger), param 3, swept 3.00 -> 0.50
    #TRACK AUTO TAB single row:      021,03,00  96  8    -> from 021,03,00 for 96 cells, laser uses pair 8-2 = 6
    ```

    The two sections are **independently indexed** (C0 here is 0-indexed, AUTO TAB's C2 is 2-indexed) and not a parent/child pair: a laser span can borrow an effect with or without a parameter sweep configured for it. Roughly 59 % of AUTO TAB spans land on a pair with no modulation, which is simply the "run the effect at its authored parameters" case.

### `#REVERB EFFECT PARAM`

Empty in every chart, and the game doesn't read it. The parser does know a tag called `#REVERB PARAM INFO` (a timing and four floats), which no chart has, and does nothing with its rows.

## Tracks

### `#TRACK1`/`#TRACK8`

(Tabsep) The left and right laser respectively. In v12 and v13 every row has all the columns up to the roll length: 9 (C0-C8) in v12 and 10 (C0-C9) in v13, plus the optional cells per chain. Most v10 rows stop at C6. The game accepts a row that ends at C6, C8, C9 or C10 and drops one that ends at C7.

**The columns from C8 on are not the same quantity in every format version.** Format 13 inserted one new column after the curve type and pushed the roll length and cells-per-chain one place right, so the length lives in C8 up to v12 and in C9 from v13. 

+ C0: Timing

+ C1: Node position, far left to far right
    + (v10) Integer, 0 - 127. `63` and `64` are both the exact centre, 0.5; any other value is divided by 127.
    + (v12) Decimal, 0 - 1 (6dp)

+ C2: Node type
    + `0`: Continuing a laser
    + `1`: Starting a laser
    + `2`: Ending a laser
    + Two points on the same tick create a laser slam
    + Steps of up to 0.0207 (two units of v10's 0 - 127 scale) are drawn and judged as no movement: the point takes the position of the last point that did move. This applies to every point before v12. From v12 it applies only when both points have C7 = 0 and are more than 3 cells apart. The sound filters still follow the written position.

+ C3: Roll/swing type. Lengths below are in 1/4th notes and refer to the time the roll takes to *completely* finish, including overshoots — unlike KSM roll lengths, where the overshoot occurs after the specified length. These values refer to default length if it's not defined in C8/C9.
    + `0`: No roll
    + `1`: 7-beat roll 
    + `2`: 2-beat roll
    + `3`: 3-beat roll
    + `4`: 12-beat triple roll — **three complete turns**, one every quarter of the declared duration
    + `5`: 3-beat swing
    + `6`: (v12) 8x-speed roll (length from C8, or C9 in v13)
    + `7`: (v12)
        | C3 | internal | default duration (C8=0) | explicit-length unit | curve | full turns |
        |---|---|---|---|---|---|
        | 1 | 1 | 7 beats | 1 beat | roll | 1, done at 3/7 of the duration |
        | 2 | 3 | 2 beats | 1 beat | roll | 1, done at 3/7 |
        | 3 | 2 | 3 beats | 1 beat | roll | 1, done at 3/7 |
        | 4 | 4 | 12 beats | 1 beat | **triple** | **3**, done at 1/4, 2/4, 3/4 |
        | 5 | 5 | 3 beats | 1 beat | swing | 0 — a ±61° wobble |
        | 6 | 6 | 7 beats | **1/10 beat** | roll | 1, done at 3/7 |
        | 7 | 7 | 3 beats | **1/10 beat** | **swing** | 0 |

+ C4: Laser effect, applied until the timing of the next node
    + `0`: Peak filter, default side low, opposite side high
    + `1`-`5`: Index of effect in `#TAB EFFECT INFO` (1-indexed)
    + `6`: No filter of its own, but **not inert** — a C4 = 6 laser is the control source for the `#TAB PARAM ASSIGN INFO` sweep on whichever FX effect a `#TRACK AUTO TAB` span is running.

+ C5: Laser range — `1`: normal, `2`: wide. A laser from start to end has one range, the value most of its points carry, or `2` in a tie. `AIRL_ScaX`/`AIRR_ScaX` set how wide each is drawn.

+ C6: Not read. Always `0`.

+ C7: (v12) Curve type. This names the curve the chart tool used. The points in the file already follow the curve, and the game only checks whether the value is 0.
    + `0`: No curve (linear)
    + `1`: Not used in any chart; the game treats it like `2` to `5`
    + `2`: Cubic Hermite spline.
    + `3`: Interpolated linear (for sharp corners)
    + `4`: Sine ease out (start fast, end slow)
    + `5`: Sine ease in (start slow, end fast)
    + A nonzero value turns off the small-step rule under C2, and keeps the points right after a slam that would otherwise be hidden by the slam's own height.
    + This does not always reliably indicate the presence/absence of smooth lasers — e.g. in 緋色月下、狂咲ノ絶 (nayuta 2017 ver) MXM some smooth lasers have curve type `0`.

+ C8:
    + **(v10/v12) Roll/swing length**, in 1/4th notes for types 1-5 and in *tenths* of a 1/4th note for types 6/7 (per the renderer — see the C3 table above; the inherited "1/32 note" reading is what the reference charters transcribe, not what the game does); `0` means "use the type's default length".
    + **(v13) Laser audio mode**: how this laser drives the sound filter. It changes only the sound, never the drawn laser or the judgement. A segment takes the mode of the point it starts at.
        + `0`: Normal
        + `1`: Inverted (the filter runs as if the laser were on the opposite side)
        + `2`: Off (this laser doesn't drive the filter)
        + Any other value counts as `0`. A few charts have a roll length here by mistake.
    + The v13 length is C9. Do not read a v13 `C8=0` as "use the type's default": the default applies when the *length column* is 0, which in v13 means C9.

+ C9:
    + **(v10/v12) (Optional) Cells per chain** — the number of cells per chain contributed by a laser segment. The default is the same as for hold notes (`#TRACK2`/`#TRACK7` C3). Rare.
    + **(v13) Roll/swing length**, for *every* roll type — the same quantity in the same unit as v10/v12's C8, one column to the right. The ksh conversion is unchanged: `24 * C9` for types 1, 2, 3 and 5 (C9 in quarter notes), `3 * C9` for types 6/7, and `48 * C9` for type 4, which additionally carries a manual `tilt=` ramp.
    + A v13 row can carry both C8 and C9: C8 is the audio mode, C9 is the length. See [`camera.md`](camera.md).

+ C10: (v13) (Optional) Cells per chain, as v10/v12's C9.

### `#TRACK2`/`#TRACK7`

(Tabsep) FX-L and FX-R respectively.

+ C0: Timing
+ C1: Note length in cells; `0` for chip notes.
+ C2:
    + For **chip** notes, the sample to play. `0`, `255` and `-1` mean no sample.
        + `1`: Big snare (quiet) (possibly unused)
        + `2`: Big clap
        + `3`: Short clap
        + `4`: Big snare
        + `5`: Short snare
        + `6`: Crash
        + `7`: Kick + crash + downlifter
        + `8`: Open hi-hat
        + `9`: Kick + crash (different)
        + `10`: Snare + click
        + `11`: Female "oh"
        + `12`: Male "hey"
        + `13`: Male "yeah"
        + `14`: Fireworks
    + For **hold** notes, the index of an effect defined in `#FXBUTTON EFFECT INFO`. This is **2-indexed** (`2` is the first effect). `254` plays the same stretch of the song's `<song>_fx.s3v` instead
+ C3: (Optional) Cells per chain contributed by a hold note. If unspecified, a quarter of `#BEAT RESOLUTION` for BPMs $< 255$ and half of it for BPMs $\geq 255$ (12 and 24 at the usual 48). The chain grid restarts at every `#BEAT INFO` entry.
+ A hold that starts on the tick where the lane's previous hold ends is judged as one hold with it. The same goes for the BT lanes.

### `#TRACK3`/`#TRACK4`/`#TRACK5`/`#TRACK6`

(Tabsep) BT-A, BT-B, BT-C and BT-D respectively.

+ C0: Timing
+ C1: Note length in cells; `0` for chip notes.
+ C2: Not read. Usually `2` on hold notes.
+ C3: (Optional) Cells per chain, as for `#TRACK2`/`#TRACK7`.

### `#TRACK AUTO TAB`

(Tabsep) Applies FX hold effects to lasers.

+ C0: Timing
+ C1: Effect length in cells
+ C2: Index of an effect defined in `#FXBUTTON EFFECT INFO`, **2-indexed** (`2` is the first effect); `0` and `1` are unused.
+ This track picks *which* effect pair a laser span runs; `#TAB PARAM ASSIGN INFO` optionally says *which parameter of that pair the laser sweeps, and between what bounds*.

### (v12) `#TRACK ORIGINAL L`/`#TRACK ORIGINAL R`

(Tabsep) Same fields as `#TRACK1`/`#TRACK8`, but holding only the *control* nodes of curved lasers rather than the interpolated ones.

The game doesn't read either section.

### `#TRACK9`

Parsed like a laser track and then unused. No chart has one.

### `#SPCONTROLER`

(Tabsep) Controls the appearance of the game in various ways — camera movement, backgrounds, Live2Ds. Entries often appear out of order with respect to timing.

+ C0: Timing
+ C1: Control type, see below
+ C2: Where a movement starts, for `CAM_RotX`, `CAM_Radi`, `BIL_RotZ`, `LaneY` and `Morphing2`. `2` starts from C4; any other value starts from wherever the control is at that moment and ignores C4.
+ C3: Length in cells
+ C4/C5: Start and end values. Movements are linear and hold their end value.
+ C6/C7: Depend on the control type

C2 and C4 to C7 can carry a prefix: `d` (degrees, converted to radians), `f` (float), `i` (integer) or `x` (hexadecimal). Without one, a number is a float.

Control types that do something:

+ `CAM_RotX`
    + Rotates the lane around the judgement line; roughly KSM's `zoom_top`.
    + C4/C5: start/end positions, decimal -1.00 - 1.00 (2dp). Higher = lane top higher on screen.
    + Rows that start at or after `#END POSITION` are ignored.
+ `CAM_Radi`
    + Zooms in and out of the judgement line; roughly KSM's `zoom_bottom`.
    + C4/C5: start/end positions, decimal -1.00 - 1.00 (2dp). Higher = more zoomed out.
    + Rows that start at or after `#END POSITION` are ignored.
+ `Realize`
    + Sets what the -1 to 1 scale of another control means. C2 picks the control: `3` is `CAM_Radi` (a distance), `4` is `CAM_RotX` (an angle in radians).
    + C4, C5 and C6 are the real values at -1, 0 and 1. Values in between follow the parabola through those three points, so the scale isn't linear. C3 and C7 are unused.
    + It applies to the C4 and C5 of the rows after it in the file, except values with a prefix.
    + 0.72 and 60.12 are the resting camera of the game. A `Realize` row with another middle value moves the lane even at 0.
    + Without a `Realize` row the three values are 103.12, 60.12, 110.12 for `CAM_Radi` and 1.157, 0.720, 1.567 for `CAM_RotX`. Practically every chart has both rows.
+ `AIRL_ScaX`/`AIRR_ScaX`: how wide lasers are drawn. C5 is the width multiplier for lasers with range `1` (`AIRL_ScaX`) and range `2` (`AIRR_ScaX`). The names suggest left and right, but both rows apply to both lasers. A laser uses the last row at or before its start. Charts set 1.00 and 2.00; one April Fools chart goes up to 5.00.
+ `BIL_RotZ`: rotates the lane and judgement line around the camera (or vice versa). Mostly in April Fools charts.
+ `Tilt`
    + Manual lane tilt.
    + C4/C5: start/end positions, decimal -1.00 - 1.00 (2dp). Positive = tilt left (like moving red laser), negative = tilt right. Values up to 0.01 either way count as 0.
    + C6: node type. `1.00` is a single movement from C4 to C5. `2.00` or `0.00` begins a series, which passes through the C4 of every `Tilt` row up to the next `3.00`; that last row also adds its C5 at its end. The C5 of the other rows in a series is ignored.
    + C2/C7 are unused.
+ `LaneY`: position of the lane on the y-axis in units of 1/1024; one way to hide the lane. Note the y-axis is parallel to the lane here, whereas it is vertically perpendicular to the lane in scripts.
+ `BAROFF`: C4 `ON` hides the regular bar lines from this measure on, `OFF` brings them back (e.g. Shockwave Syndrome). Only the measure of C0 counts.
+ `BAR`: adds a bar line at the specified time. It works with or without `BAROFF`.
+ `Morphing2`
    + Lane split (such as in 666 MXM).
    + C4/C5: start/end positions, decimal (1dp or 2dp) — `0.0` default (no split), `0.8` just over 1 lane wide (666 MXM), `-2.82` pairs of button lanes swapped (EXCEED April Fools MXM).
+ `ManualSpeed`
    + Scroll speed multiplier independent of BPM, similar to mania SV (e.g. APOCALYPSE RAY). C4 is the multiplier. It changes at once and holds until the next row.
    + C2: normally `0`. A value that is negative as a 32-bit integer (`2147483648` in charts) keeps the change off the speed display and gives no advance notice of it.
+ `SpecialN`: controls a lot of things. C4 determines the type:
    + `EXBG`: background animation. C5: label to play. C6: `RECURSIVE` (or `0`) or `NONRECURSIVE` (or `1`), whether nested clips play it too.
    + `EXBGTEX`: swaps the pictures on a running background, such as the messages in EXCEED April Fools MXM. C5/C6: which ones.
    + `EXMC_LABEL`: plays a label on one clip of the background. C5: two 16-bit numbers in hexadecimal that pick the clip. C6: label.
    + `EXMC_PARAM`: moves one such clip between two of its labels over C3. C5: two 16-bit numbers in hexadecimal, the background (from 1) and the entry in that background's own list of clips (from 0), which also names the two labels. C6/C7: start and end as a fraction of the way from the first label to the second. C2 has no effect.
    + `LIVE2D`: animation of Live2D backgrounds. C5: Live2D motion name.
    + `LANECOL`: tints the lane. C5: ARGB colour `xAARRGGBB` in hexadecimal.
    + `LANECLEARCOL`: colour and opacity of the lane area shading that appears when the lane texture is hidden by `LaneY`. C5: ARGB colour as above. The game halves red, green and blue and keeps alpha. The shading is fully transparent until the first row.
    + `SE`: triggers a sound effect. C5: name of the sample.
    + `SE2`: the same with a playback area in C6 (`PLAY_IIDX_AREA_BIG` in charts) and a volume in C7 (`1.0` is what `SE` uses). C2 = `1` turns on one more option of the sound call; charts leave it at `0`.
    + `DISABLE_PRE_EFFECT_LINE`: hides the guide line shown ahead of a laser, for lasers that start within C3 cells of the row.
    + `FRAME`: plays an animation of the HUD. C5 picks it: `1` to `5` slide parts of it out (`hud1_out` to `hud5_out`), `6` and `7` are `hud_harf` and `hud_harf_out`, `8` is `hud_feint`, `9` is `hud_return` and `10` and `11` are `hud_harf2` and `hud_harf2_out`. Any other number plays `hud_in`.
    + `SIDEBG`: changes the side background. C5: picture, from 0. C6: how it changes, `0` at once, `1` with noise, `2` with a fade. C3: length of the change.
    + `NEMSYS`: changes the frame around the judgement line and the line itself to one of the game's presets. C5: preset. C6 = `1` goes back to the player's own.
    + `RENDER_PRESET`: C5 = `1` draws notes slightly thicker and bar lines with another blend setting, any other number goes back to normal.

Everything else is parsed and does nothing in current versions. In charts that is `HudY`, `BGROT` and the `SpecialN` types `SIDE`, `EXBGROTF` and `ADJRVZ`. `HudY` once hid the HUD in KAC mode. In VW, `Morphing0`/`Morphing1` bent the lane MUSECA-style and `Morphing3` split all four lanes.

### (v12) `#LOCKED_SPCONTROLER`

Same rows and same effect as `#SPCONTROLER`. The game puts both sections in one list and doesn't remember which one a row came from.

### `#POSTEFFECT`

(Optional) (Tabsep) Controls post-processing effects.

+ C0: Timing, or a time from the start of the song in milliseconds with suffix `ms`
+ C1: Not used
+ C2: Effect length, in cells or in milliseconds with suffix `ms`
+ C3: Effect name, see below
+ C4: Which layer of the screen the effect applies to, from 0. The layers a song has are built into the game per song, and a row for a layer that doesn't exist is ignored, so this section can't add effects to other songs.
+ C5: Which one of the effects of that type in the layer, from 0. For `SetFrameLabel` and `RandomShake`, which clip.
+ C6: Parameter name, varying by effect
+ C7/C8: Start and end value, floats whose suffix `f` is optional. The value moves linearly from one to the other.

| effect | parameters |
|---|---|
| `ChromaticAberration` | `Strength` |
| `ColorConversion` | `Mode` (0 - 4), `Strength` or `Percent` |
| `RadicalBlur` | `Strength`, `CenterPositionX`, `CenterPositionY` |
| `SimpleNoise` | `WholeNoiseStrength`, `WholeNoiseShift`, `RandomNoisePercent`, `StartMaskRegion`, `EndMaskRegion` (0 - 1) |
| `CrtMonitorEffect` | `Active`, `Distortion`, `DarkEdge`, `ScanLineStrength`, `Speed` |
| `LuminousEffect` | `RenderStrengthAdd`, `RenderStrengthMax`, `BlurStrength`, `BlurStrengthX`, `BlurStrengthY` |
| `SetFrameLabel` | C6 is the label to play and C7 the play speed (`0` means 1) |
| `RandomShake` | none; only C7 and C8 count |

An unknown effect name counts as `ChromaticAberration`. That is why the charts' spelling `ChromaticAbberation` works. An unknown parameter name does nothing, such as `Strength` on `LuminousEffect`.

## `#SCRIPT_DEFINE`

(Optional) Scripts that can be applied to notes and lasers.

```
@SCRIPTSTART n
<variable> = <expression> [when <expression> <comparison> <expression>]
// more lines...
@SCRIPTEND
```

+ **All tokens must be space-separated.**
+ Numeric values: integers (`48000`) and floats (`0.178`, `0.355f`).
+ Operators: arithmetic `+`, `-`, `*`, `/`; comparison `==`, `!=`, `>`, `<`, `>=`, `<=`. No logical operators. `*` and `/` go before `+` and `-`; otherwise left to right.
+ Variables — these change only the visible position of a note, not its judgement timing, and no others can be defined:
    + `$targetStep`: scroll position of the note, 48 per quarter note whatever `#BEAT RESOLUTION` is. `ManualSpeed` and `ConstantScroll` stretch it, and it stands still during pauses.
    + `$offsetX`: note position offset in X. Positive is right; a lane is about `0.1775` units wide.
    + `$offsetY`: note position offset in Y. Positive is up.
+ Constants: `$currentStep`, the current scroll position on the same scale.
+ Expressions may consist of numeric values, arithmetic operators, variables/constants and parentheses, which can be nested.
+ Lines that don't parse are skipped.
+ An assignment is successful if the `when` clause is satisfied or absent.
+ Lines are evaluated top to bottom, and **upon the first successful assignment the script finishes** — so each script performs at most one assignment and reads as a chained if-else.
+ Scripts run every frame, each time starting from the note's own position and offsets of 0.

## `#SCRIPTED_TRACK1` ~ `#SCRIPTED_TRACK8`

(Optional) Applies scripts from `#SCRIPT_DEFINE` to the contents of the corresponding one of `#TRACK1` ~ `#TRACK8`.

+ C0: Timing
+ Followed by a space-separated list of script IDs, applied left to right to anything with a matching timing in the corresponding track.
    + For a hold or a laser, only the start timing matches, and the script moves the whole note.
    + If several notes in the track share a timing, the first one gets the script. IDs with no definition are skipped.
    + An assignment is visible to later scripts within a single run of script processing — from EXCEED April Fools MXM's comments: "複数のスクリプトが同じ変数を書き換える場合左のスクリプトから順に処理され、結果が重ね合わされる。" Assignments in one run are not visible in the next.

## Open questions

+ **What `SE2`'s C2 turns on** in the sound call. No chart uses it.
