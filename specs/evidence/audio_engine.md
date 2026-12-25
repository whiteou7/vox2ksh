# Audio engine evidence

The measurements behind [`../audio_engine.md`](../audio_engine.md), moved out verbatim. Read this when you need to check a claim there or judge a change against it.

## 4.1 Truncating feedback, measured

Measured over 40 (chart, capture) pairs, `-b 512`: the two hyena windows improve +1.23 dB each (3.712 to 2.478, 3.924 to 2.702) and clipped samples fall 110 to 6. Corpus-wide it's small: laser region +0.008 (10 up, 2 down), FX HighPassFilter +0.119 (carried by `aimai_chocolate` 5m), ALL +0.004, other effects unchanged within 0.004. `check_all_charts.py` can't see the laser row (§ audio-refcheck skill).

## 4.1b Resonance damping, measured

Measured on frames with a live Q >= 3 tab filter (5 pairs, 4842 frames):

| setting | gain vs dry | Q3 becomes | Q5 becomes |
|---|---|---|---|
| scale 1.0 (authentic) | +2.794 | +9.5 dB | +14.0 dB |
| scale 0.5 | +2.654 | +4.8 | +7.0 |
| scale 0.0 | +2.191 | 0 | 0 |
| max-resonance off (authentic) | +2.794 | +9.5 | +14.0 |
| max 12 dB | +2.801 | +9.5 | +12.0 |
| max 9 dB | +2.733 | +9.0 | +9.0 |
| max 6 dB (CLI default) | +2.637 | +6.0 | +6.0 |
| max 3 dB | +2.453 | +3.0 | +3.0 |

## 5.1 Same-section handoffs, measured

Rare: 18 pairs against 584760 genuine ones across 8254 charts, in `2397_ultracharge_yutaimai_5m` (12), `2385_cyanotype_synthion_5m` (4), `0697_syousitsu_cosmo_4i` (1), `2088_xinca_tonarinoniwa_5m` (1), plus 2 in `2406_saihate_namv_5m` (not in this install; user-reported, measures 9 and 10). Each is a loud noise on a downbeat. On `2088_xinca_tonarinoniwa` MXM at 35.74 s, the render's error over 0.4 s falls from 5.584 to 3.158 dB with the guard (gain over dry +1.723 to +4.149; over 0.8 s, 4.245 to 2.858). Control windows move 0.000. The cabinet plays no slam sound at a `2`/`1` handoff.

## 5.3b Beat column fix, measured

Over the 34 (chart, capture) pairs (of 645) with a non-`/4` measure, every effect improves, 84 chart-rows up and 4 down:

| effect | before | after | delta | up/down |
|---|---|---|---|---|
| PitchShift | +2.137 | +2.137 | 0 | 0/0 |
| HighPassFilter | +5.254 | +5.407 | +0.153 | 1/0 |
| SideChain | +2.612 | +3.104 | +0.492 | 6/1 |
| Flanger | +0.901 | +1.401 | +0.500 | 13/0 |
| Wobble | +1.518 | +2.045 | +0.526 | 10/1 |
| Echo | +2.111 | +2.781 | +0.670 | 11/0 |
| Retrigger | +1.917 | +2.595 | +0.678 | 4/1 |
| BitCrusher | +1.439 | +2.119 | +0.680 | 17/0 |
| Gate | +2.099 | +2.993 | +0.895 | 13/0 |
| TapeStop | +3.271 | +4.350 | +1.079 | 7/0 |
| PitchSpeed | +2.388 | +4.056 | +1.668 | 2/0 |

Several effects went from negative to positive, which marks a region in the wrong place rather than wrong coefficients: Gate on `re_call/mxm` -2.198 to +3.536 (367 frames), Tape Stop on `extridia/mxm` -3.478 to +4.881, Wobble on `extridia/mxm` -1.745 to +2.813. All four regressions are on `spear_of_justice/mxm` (SideChain -0.937, Retrigger -0.148), both already negative; one chart against 84 is not a finding.

## 6.1.2 Loudness of the SE samples

The samples differ in loudness themselves:

| idx | name | dur | peak | dBFS | loudest 300 ms RMS |
|---|---|---|---|---|---|
| 0 | `fs00_virtical_se01` (slam) | 1.78 s | 17446 | -5.5 | 5341 |
| 1 | `fs01_virtical_se02` | 3.03 s | 10386 | -10.0 | 4002 |
| 2 | `fs02_shot01` | 1.73 s | 28765 | -1.1 | 9256 |
| 3 | `fs03_shot02` | 0.78 s | 32767 | 0.0 | 8179 |
| 9 | `fs09_shot08` | 2.90 s | 32768 | 0.0 | 11057 |
| 10 | `fs10_shot09` | 1.31 s | 32768 | 0.0 | 9682 |
| 14 | `fs14_shot13` | 6.10 s | 23029 | -3.1 | 4307 |

That spread is authentic. Each sample also has an authored header gain (6.1.4).

## 6.1.4 Slam gain sweep

**It doesn't fully agree with the capture.** Sweeping the slam gain with chips pinned at 0.2239:

```
slam gain   0.40   0.45   0.50   0.5513   0.60   0.65   0.70   0.78
score       1.943  1.897  1.858  1.826    1.807  1.797  1.797  1.816
```

The optimum is about 0.69, 2 dB above the header. It's not a metric artefact: scoring only the 1187 frames a slam is sounding in, with the level offset taken far from any slam, gives the same answer. Chips are unmeasurable on this chart.

## 7 Score by render stage

| render | all | FX | peak-laser | tab-laser | idle |
|---|---|---|---|---|---|
| untouched | 3.169 | 4.808 | 4.247 | 5.557 | 1.221 |
| effects only, no SE | 2.934 | | | | |
| + layered SE | 2.380 | | | | |
| + peak filter, fitted (old) | 2.310 | 3.123 | 3.011 | 2.788 | 1.137 |
| effects + peak, no SE | 2.500 | | | | |
| + peak filter, transcribed (7.1) | 1.924 | 2.583 | 2.127 | 2.698 | 1.362 |
| + one voice per SE sample (6.1.3) | 1.799 | 2.520 | 1.929 | 2.320 | 1.327 |

Everything adopted since (§4.9 Wobble rate, §4.6b Tape Stop Ex, §6.3 sweep) leaves kamui at 1.808, against 3.169 untouched and a 1.14 floor. Idle worsens in the last rows only because the metric matches one global level offset and the duck lowers 62% of the track.

## 7.1 Predictions confirmed by the capture

Three predictions are confirmed by the capture:

| prediction | test | result |
|---|---|---|
| 80 ms queue delay | sweep `--peak-delay` | minimum at 0.08 s (0.06: 2.088, 0.08: 1.924, 0.10: 2.155) |
| `event+0x10 != 0` mutes the EQ | `--peak-always` | tab-laser 2.787 to 3.820; peak-laser unchanged. That field is the C4 effect index |
| the duck exists | `--no-duck` | 1.924 to 2.195 |

## 7.2 SE level sweeps

Sweeping slam gain against the corrected baseline:

```
slam gain   0.40   0.55   0.60   0.65   0.70   0.80   1.00
score       1.943  1.827  1.807  1.797  1.798  1.825  1.940
```

0.65 is optimal, flat to 0.70, and only meaningful with the one-voice rule (6.1.3): while overlapping copies could sum, the fit was 0.5. Sweeping the trim:

```
--se-trim   0.80   0.90   1.00   1.10   1.25   1.40
score       1.905  1.861  1.826  1.805  1.796  1.813
```

1.00 is what the files say; the minimum is 1.25 (+1.9 dB). The kamui recording comes from an older game version. `virtical_shot[0]` scores 1.924 against `virtical_shot[1]`'s 2.366 and 2.500 with no SE.

The level depends on the game version. Measured on single FX chips away from holds and lasers, by fitting the known sample to what is left after subtracting the song, and calibrated against a render with a known level:

| source | charts | chips | `--se-trim` that fits |
|---|---|---|---|
| gameplay videos of the current game | 13 | 54 | 0.93 (10% to 90%: 0.91 to 0.99) |
| reference captures, older versions | 27 | 57 | 1.29 (10% to 90%: 1.11 to 1.46) |

Spectral score over 16 charts against the same videos, all frames: 1.254 at trim 0.8, 1.258 at 1.0, 1.322 at 1.2, 1.486 at 1.5.

## 7.3 Boost under holds and lasers

The renders carry the 1.58 dB boost of §2 under holds and lasers only. If a recording had it everywhere or nowhere, its level against the render would step by 1.58 dB there. Median step:

| source | charts | FX holds | default laser | tab laser |
|---|---|---|---|---|
| gameplay videos of the current game | 16 | -0.03 dB | -0.01 dB | -0.04 dB |
| reference captures | 31 | +0.04 dB | -0.03 dB (all lasers) | |

## 7.4 Delay of the laser EQ

The EQ runs live, so its delay depends on the machine that made the recording. Best `--peak-delay` over frames where the knob moves and no slam or chip sounds, scanned from 70 to 100 ms:

| chart | best delay |
|---|---|
| `2229_kamui_tjhangneil` 5m, 3e | 81 ms, 82 ms |
| `2202_ardenok_kanonenora2r` 3e | 82 ms |
| `1770_zeus_blacky` 3e, 5m | 85 ms, 91 ms |
| `1694_2094_yutablack` 5m | 91 ms |
| `1471_helloplanet_sasakure` 3e, 5m | 100 ms or more |
| `1672_valkyrieassault_syunn` 3e, 5m | 100 ms or more |

In the gameplay videos of the current game (8 charts), over the frames where the EQ knob moves:

| delay, EQ updated every 128 samples | 77 ms | 80 ms | 83 ms |
|---|---|---|---|
| error | 0.946 | 0.857 | 0.865 |

| EQ updated every | 512 samples | 367 | 128 |
|---|---|---|---|
| error at 80 ms | 0.929 | 0.893 | 0.857 |

The curve's best point is about 81 ms.

## 7.5 Port of the 2026-10-27 DLL, before and after

Error in dB, lower is better. "Before" is commit 037b856, "after" the port, both at `--se-trim 1.2`.

Gameplay videos of the current game, 16 charts, better in 16 of 16 in every row:

| frames | before | after |
|---|---|---|
| FX hold | 1.544 | 1.114 |
| laser | 1.561 | 1.173 |
| FX hold and laser | 1.698 | 1.295 |
| slam or chip | 1.790 | 1.581 |
| none of these | 1.186 | 1.015 |
| all | 1.575 | 1.322 |

At the default trim of 1.0, "all" is 1.258.

Reference captures, every sixth chart (120), effects scored where they sound alone. The four bands without an FFT bin are left out:

| frames | charts | dry | before | after | charts better / worse by over 0.05 |
|---|---|---|---|---|---|
| all | 120 | 3.923 | 2.535 | 2.368 | 103 / 1 |
| laser | 120 | 4.847 | 2.630 | 2.518 | 98 / 0 |
| none | 120 | 2.726 | 2.289 | 2.273 | 2 / 0 |
| Gate | 117 | 5.765 | 2.353 | 2.308 | 41 / 0 |
| Flanger | 117 | 5.431 | 2.781 | 2.600 | 79 / 1 |
| Wobble | 110 | 4.745 | 2.238 | 2.177 | 53 / 2 |
| BitCrusher | 104 | 5.102 | 2.417 | 2.163 | 95 / 0 |
| Retrigger | 90 | 5.968 | 2.182 | 2.097 | 61 / 0 |
| TapeStop | 61 | 6.718 | 2.343 | 2.263 | 39 / 1 |
| SideChain | 56 | 5.754 | 2.312 | 2.272 | 20 / 1 |
| Echo | 54 | 5.299 | 2.070 | 2.003 | 35 / 0 |
| HighPassFilter | 24 | 8.590 | 2.698 | 2.504 | 22 / 0 |
| PitchSpeed | 7 | 6.334 | 3.778 | 2.630 | 7 / 0 |
| TapeStopEx | 6 | 6.622 | 5.126 | 2.672 | 6 / 0 |
| LowPassFilter | 3 | 9.396 | 1.933 | 1.725 | 2 / 0 |

`check_all_charts.py` over all 721 captures reports a gain of +1.282 dB before and +1.419 after, with 542 rows down by over 0.1 dB. Its four empty bands turn the 1.58 dB boost into about 0.14 dB of error. Without them 15 of the 542 are still down by over 0.1:

* Flanger on 1852 5m, 1944 3e and 5m, 1902 3e, 2119 5m and 2230 5m: the older engine's rule for a laser that only touches a hold (4.8). 1951 5m is unexplained.
* Wobble on `1471_helloplanet_sasakure` 3e and SideChain on `1672_valkyrieassault_syunn` 5m: the recording's EQ delay (7.4). At that delay the port is ahead, 1.444 to 1.324 and 1.799 to 1.725.
* Six rows of 20 to 46 frames, 0.10 to 0.27 dB: SideChain on 1071 5m and 1795 5m, TapeStop on 2172 5m and 1859 5m, BitCrusher on 1757 5m, HighPassFilter on 2145 5m. Not looked into.

## 7.6 Fixes after the port

Error in dB at each version's defaults. Gameplay videos of the current game, 16 charts, all frames: 1.258 at 49b2e92, 1.124 at bbf9d73. bbf9d73 plays slams 7 ms and chips 11 ms after the note (7.7); with both on the note it's 1.241.

By what sounds in the frame at bbf9d73, next to the bare song's error in the same videos, which is the lowest a perfect render could get:

| frames | count | error | bare song |
|---|---|---|---|
| slam or chip | 20351 | 1.234 | 0.618 |
| laser EQ | 2868 | 0.709 | 0.580 |
| Flanger | 1027 | 0.757 | 0.588 |
| Gate | 665 | 0.699 | 0.601 |
| Echo | 703 | 0.596 | 0.597 |
| Wobble | 687 | 0.474 | 0.567 |
| laser filter | 543 | 0.548 | 0.552 |
| Bit Crusher | 337 | 0.625 | 0.599 |
| Tape Stop | 115 | 0.664 | 0.633 |
| Side Chain | 115 | 0.531 | 0.515 |

What is left:

* Slams and chips: when each one lands (7.7). With every sound moved to its own measured time, those frames go from 1.350 to 0.656, against 0.617 for the bare song.
* Flanger: both buttons pressed on the same tick. Of 13 such holds the videos play FX-R 8 times and FX-L 5 times.
* Gate: the player pressing or letting go 20 to 50 ms early.

Pitch Shift, Pitch & Speed and Tape Stop Ex aren't in these videos.

Reference captures, the same 120 charts as 7.5, `--se-trim 1.2`:

| frames | charts | 49b2e92 | bbf9d73 | charts better / worse by over 0.05 |
|---|---|---|---|---|
| all | 120 | 2.370 | 2.331 | 55 / 9 |
| laser | 120 | 2.519 | 2.465 | 69 / 12 |
| none | 120 | 2.274 | 2.248 | 40 / 9 |
| Gate | 117 | 2.308 | 2.271 | 45 / 11 |
| Flanger | 117 | 2.600 | 2.552 | 51 / 15 |
| Wobble | 110 | 2.177 | 2.148 | 34 / 15 |
| BitCrusher | 104 | 2.169 | 2.151 | 30 / 15 |
| Retrigger | 90 | 2.097 | 2.069 | 28 / 11 |
| TapeStop | 61 | 2.263 | 2.230 | 21 / 5 |
| SideChain | 56 | 2.272 | 2.223 | 20 / 10 |
| Echo | 54 | 2.003 | 1.984 | 16 / 6 |
| HighPassFilter | 24 | 2.504 | 2.468 | 9 / 7 |
| PitchSpeed | 7 | 2.630 | 2.622 | 2 / 1 |
| TapeStopEx | 7 | 2.538 | 2.534 | 2 / 2 |
| LowPassFilter | 3 | 1.725 | 1.701 | 1 / 0 |

30 of the charts have a row that drops by over 0.1. Tracing 11 of them commit by commit, the largest first, finds two causes:

* The hit-sound delay (7.7), which is 7 and 11 ms in bbf9d73 and differs in each recording: 1743 5m, 2212 5m, 1857 3e, 2167 5m, 1987 5m, 1680 5m, 2223 5m, and most of 1802 5m.
* The laser EQ clipping before the duck (7.8), which the older recordings don't show: the High Pass holds of 2229 5m and 2261 5m.

2131 5m has both.

Two parts of the port behave differently in the older engine, so captures of it score lower there:

* Laser merge (4.2): where a laser with a filter rests at knob 0 it is silent in the older engine. 2051 5m at 32.63 s goes from 5.15 to 9.87 and 2190 5m at 98.47 s from 4.81 to 7.04. Over 22 changed stretches the mean still falls from 4.342 to 3.895, better in 14.
* Laser EQ clip: 9 captures go from 2.555 to 2.583, better in 2.

A tempo change inside a Side Chain hold, on the three captures that have one: 2.98 to 2.83, 6.22 to 2.58, 6.01 to 6.13, 6.31 to 5.85 and 4.95 to 4.63 over five stretches.

## 7.7 Delay of slam and chip sounds

Time between the note and its sound, by fitting the known sample to what is left after subtracting the song:

| source | sound | mean | spread (sd) |
|---|---|---|---|
| gameplay videos of the current game | slam | 7.0 ms | 3.5 ms |
| gameplay videos of the current game | chip | 11.5 ms | 3.5 ms |

That's 335 slams and 73 chips. Medians per video run from 5.7 to 9.9 ms for slams (16 videos) and 9.3 to 12.4 ms for chips (8 videos). All the videos are from one channel, so part of the delay may be that machine's.

Adding the two delays takes the 16 videos from 1.258 to 1.142. They're 0 by default in `render_chart.py`; 7 and 11 ms are the values to try when revising that.

The chart clock is the song position minus 12 ms, or minus 14.08 ms on one machine type (`0x18049dc60`, set up in `0x18049d200`). What makes up the rest of the difference, and why chips come later than slams, isn't known. The sdvxindex.com editor plays both sounds on the note.

Each reference capture has its own delay. Median slam delay in 21 captures with at least 5 clear slams: -13 to +12 ms, between 2 and 9 ms in 15 of them. `1471_helloplanet_sasakure` 5m is at -13, `2212_everythingbk_nora2r` 3e and `2223_chaplet_djtotto` 5m at 0, `2229_kamui_tjhangneil` 5m at 6.5.

## 7.8 Where the laser EQ clips

Clip level on the EQ's output, before the duck, over the laser EQ frames of 8 videos:

| clip at full scale times | 0.85 | 1.0 | 1.1 | 1.2 | 1.35 |
|---|---|---|---|---|---|
| error | 0.761 | 0.742 | 0.766 | 0.812 | 0.899 |

Clipping after the duck instead gives 0.805.

## 8.1 Chain, dry and add

A laser reads what the FX buttons wrote: no disagreement. Measured over the 20 charts with most overlap, scoring overlap frames:

```
16 charts, 4656 overlap frames:
  chain  mean +2.706  frame-weighted +2.696  wins 13/16
  dry    mean +2.096  frame-weighted +2.098  wins  3/16
  add    mean +0.895  frame-weighted +0.978  wins  0/16
```

The three charts preferring `dry` do so by 0.1 to 0.5 dB, inside the spread; `add` is out. The independent reimplementation also reads `chain` (9.1).

## 8.1 FX-L and FX-R overlap

Not an edge case: across 8255 charts, FX-L and FX-R overlap on 18776 same-pair and 9664 different-pair holds. The exposing case is `2337_recipinoriddle_oster` 5m, m114 b4, where both buttons hold the same Wobble + PitchSpeed pair for a bar. Chained, the 4 to 8 kHz band sits 11 dB below the capture with modulation depth 0.083 (capture 0.165). Reading dry per note puts the band within 0.8 dB at depth 0.192, and improves every scored region: Wobble +0.301 to +0.592, PitchSpeed +0.461 to +0.697, Tape Stop Ex +3.204 to +3.552.

## 9.3 and 9.4 Cross-check scores

Each was A/B'd on the frames it could affect:

| | mean(base) | mean(alt) | delta | frame-wtd | result (16 charts each) |
|---|---|---|---|---|---|
| Gate hard-binary | +3.427 | +1.975 | -1.452 | -1.474 | ours, 16/16 |
| BitCrusher continuous | +2.476 | +1.894 | -0.582 | -0.513 | ours, 16/16 |
| Tape Stop Ex 3-phase | +2.908 | +2.800 | -0.108 | -0.082 | ours (8 up / 6 down / 2 tied) |
| Laser C7 easing | +1.744 | +1.743 | -0.001 | -0.001 | no difference |
| Sample domain (float) | +0.956 | +0.955 | 0 | 0 | no difference |
| Param-assign sweep | +0.454 | +1.152 | +0.698 | +0.445 | adopted, 5 up / 3 down / 8 unaffected |

* Gate's step table and BitCrusher's block-realigned grid win decisively. Both are direct transcriptions here against untraced simplifications there.
* Tape Stop Ex's three-phase model (attack, hold, release against preroll, spin-up) split 8 to 6 against the fitted-floor version of the time. The transcription in 4.6b replaces both.
* The param-assign sweep is the one real adoption beyond Wobble. On charts where AUTO TAB overlaps an active C4=6 laser it beats static parameters on 5 of 8 charts that change at all. Wins are large (+5.165, +3.517, +2.617), losses smaller (-1.600, -1.053, -0.459).
* Laser easing and sample domain make no measurable difference. The float flag changes output (up to 61295 raw-sample magnitude on `2229_kamui`) but not the spectral metric. Int16 stage-clipping stays on, knob stays linear.

### 9.4 Head-to-head

Same charts, audio, recording, alignment and metric. `gain = dry - render`. Theirs ran with `--no-knob --no-shot`; ours with `--no-se` (like for like) and default.

```
12 charts, whole-track ALL frames
              mean     median
theirs       +0.122   +0.217
ours --no-se +0.351   +0.435     effects-only: ours ahead on  9/12 charts
ours full    +0.837   +0.889     full mix    : ours ahead on 11/12 charts
```

Charts were picked by alignment correlation, which favours charts that differ little from dry (`1849_sasoribi_virkato` scores +0.003 for all three), compressing every number toward zero. The full-mix row includes the SE bank, header gains and duck, which theirs doesn't attempt. On effect rendering alone, ours is ahead by about 0.23 dB mean and wins 9 of 12.

## Moved from the spec

Details that used to sit in `../audio_engine.md` next to the rules they support.

### 3 Peak-filter prevalence

On `2229_kamui` MXM, 870 of 894 VOL-L nodes are C4=0.

### 4.1 Feedback truncation: mechanism

An earlier `fx_dsp.py` truncated the feedback to int16 on every sample. At low cutoffs the poles sit within 1e-3 of the unit circle (9.5e-4 at 40 Hz), so a +-1 LSB error set off a limit cycle. On `0381_hyena_hommarju` 4i (tab HPF 40 to 2000 Hz, Q 3, at m10 beat 2 and m12 beat 2), a 40 Hz HPF produced +8.3 dB at 250 to 700 Hz and 57 clipped samples, where the capture is flat. The problem disappears by 200 Hz, which is why it showed up in only two laser runs. The device ParamEq shares the recursion (centre clamped to [80, 16000]) and was hit less. Removing the truncation improved the two bad hyena laser runs by about 1.2 dB each and cut clipped samples from 110 to 6.

### 4.1b Q prevalence and cap cost

Of 32430 LPF/HPF definitions in `#TAB EFFECT INFO`, 52.2% have Q > 2, nearly all on two presets: Q=3.0 (25.9%, +9.5 dB peak) and Q=5.0 (25.8%, +14.0 dB). Q=0.7 (47.6%) has no peak. FX-button filters (2474 definitions) are 38% above Q 2. Wobble is 94.8% Q=1.4 (+2.9 dB). Both damping controls were scored on frames with a live Q >= 3 tab filter, and every step down from the authored value scored worse. The 6 dB default cap costs 0.157 dB on the frames it touches (ALL +0.918 to +0.901).

### 4.3 and 4.5 Transcription against simplification

A continuous BitCrusher hold grid scores 0.582 dB worse than the block-realigned one on 16 of 16 charts. A hard `1.0/0.0` gate scores 1.452 dB worse than the `{32, 4}` table on 16 of 16 charts.

### 4.6b Tape Stop Ex

* Only 27 reference-matched charts have a note that reaches the active branch (spans 0.14 to 2.7 s). `1954_treajourney_chubay` has ten id-10 notes and fires on none.
* The transcription (wind down, silence, spin up) improves all 25 capture-matched charts that fire over the earlier fitted-floor version, +2.44 dB on average.

### 4.9 Wobble

* Reading C6 as cycles per beat improves 13 of 13 capture-matched charts, +0.077 to +0.955 dB mean exclusive over 3247 frames. The independent reimplementation's version of the same change gave +0.878 dB.
* LFO restart: on `2337_recipinoriddle_oster` 5m at m114 b4, a persisted phase scores 3.671 against the capture and a per-note restart 1.877 (dry 4.456), and the restart reproduces the capture's 3 to 15 kHz modulation profile.
* BitCrusher and Gate state is not threaded across notes. They score +2.3 and +3.2 as they are.
* Clamp: the chart asks for 61 ms, the clamp gives 100 ms, and modulation peaks at 10.0 Hz, not 16.3.

### 4.10 Pitch Shift

Over 8 capture-matched charts with scorable regions: +0.983 to +1.929 dB exclusive, delta +0.946 (+1.057 frame-weighted), 7 up, 0 down, other effects flat within 0.002. The reference set has 61 FX-button Pitch Shift notes in 12 capture-matched charts, longest 2.82 s. Restarting the input at every block and the full splice of the 2026-10-27 disassembly add another +1.54 dB, 8 of 8 charts up.

### 5.1 Slam sections

* On `2229_kamui` at 50.571 s the knob slams 127 to 0 on an HPF (40 to 2000 Hz, Q 3) and the 60 to 400 Hz band jumps 28x within 100 ms.
* Collapsing a section to one filter misplaces the slam over 18 s of audio on `2229_kamui`.
* Handoffs: 18 pairs against 584760 real ones, in 5 charts. On `2088_xinca_tonarinoniwa` MXM the guard takes the error over the 0.4 s the phantom SE covers from 5.584 to 3.158 dB.

### 5.2 Grid snap

Over the 14 best-aligned charts with off-grid Retrigger notes, snapping wins 14/14, mean +0.882 dB on exclusive frames, smallest margin +0.210.

### 5.3 and 5.3b Beat resolution and beat column

* `#BEAT RESOLUTION`: 48 (absent) in 8088 charts, 144 in 1, 240 in 10, 480 in 8. `1972_guinevere_penoreri` scored -6 to -10 dB on Echo, Flanger, Gate, SideChain and HPF with good alignment (corr 0.607) before `Timeline` read the tag.
* Beat column: `2152_nemsysarena_tonarinoniwa_3e` measure 55 (12/16) addresses beat 12 at true offset 132, and the old reading gave 528 in a 144-cell measure. 501 of 8254 charts have a non-`/4` signature, 416 place events where this moves, and 47,156 timing rows were pushed outside their own measure. On the 7751 `/4` charts it's a no-op.

### 6 Worked example

`2229_kamui_tjhangneil` MXM, 210 BPM, 153.1 s, 12 FX definitions and 5 laser definitions. FX buttons: Echo x28, Flanger x22, Gate x11, BitCrusher x11, Wobble x10, TapeStop x8, HPF x7, Retrigger x1. Lasers: LPF x6, BitCrusher x4, HPF x2 (C4=1..5), and 57 peak-filter runs (C4=0). Device EQ is active 67.2 s of 153.1 s with the knob reaching 127. Layered SE: 138 laser slams and 3 sampled FX chips. 110 of 111 FX-L chips are 0, and 3 of 228 chips are sampled.

### 6.1.3 Slam onsets

On `2229_kamui` MXM, 138 slam points make 124 distinct onsets (14 are VOL-L and VOL-R slamming together, one Play). The median gap is 0.429 s (min 0.000, max 13.286). Layering scores 1.889 and one-voice restart scores 1.858.

### 6.1.4 Slam gain

The best-fit slam gain is about 0.69 against the header's 0.5513. Freezing the duck between lasers (`--duck-hold`) costs 0.34. The slam peaks at -5.5 dBFS (table under 6.1.2).

### 6.1.1 Kind-6 producer search

The kind-6 vector arrives as `Update`'s second argument. Field-store scans and vtable xrefs didn't reach its producer; `FUN_18041c220` constructs the object at `world+0xb8`.

### 6.1.4 SE gap: ruled out

What doesn't explain the older recordings' louder samples: a per-bank level (`FUN_1805c63b0` takes no gain, and registration passes only ids and paths); a duck that rests below unity (`0x1805c7b3d` loads `1.0` when the knob is under 4); freezing the duck between lasers (`--duck-hold`); additive layering (worse at any gain); another module owning the mixer (`S3P0`, `S3V0` and `2DX9` appear only in `soundvoltex.dll`). The current game plays them at the header level (7.2).

### 6.3 AUTO TAB and PARAM ASSIGN

* Gain from applying them: +1.07 dB (AUTO TAB) and +0.698 dB (param-assign sweep).
* Usage over 8107 charts: AUTO TAB non-empty in 2738 (33.8%); PARAM ASSIGN present (24 rows) in every chart but only 431 (5.3%) have nonzero C1 to C3; `#TRACK ORIGINAL L/R` non-empty in 2488 (30.7%).
* Across 2128 AUTO TAB rows in charts with modulation, a span lands on a modulated pair 40.7% of the time read 2-indexed against 13.1% (chance) read 0-indexed.
* `0002_broken_iroha`'s single AUTO TAB row `021,03,00  96  8` selects pair 8-2=6, the pair its one nonzero assign row modulates (`6, 3, 3.00, 0.50`: param 3 of a Flanger, its period, swept 3.00 to 0.50 measures). About 59% of AUTO TAB spans land on an unmodulated pair.
* Swept parameters over the corpus, by (`.vox` effect id, param index): mix (index 1) dominates, with Pitch & Speed (13, 1) the most common at 11 rows, then Tape Stop, Flanger, Side Chain, Tape Stop Ex, Bit Crusher.
* Continuous mix sweep: `2413_no1_hommarju` 5m m102 (AUTO TAB `102,01,00 285 5`, pair 3 = Flanger + Pitch & Speed +5 st, mix swept 60 to 0, both lasers C4=6 held at 0). Restarting the phase vocoder every 512 samples put an 86 Hz peak in the m102 envelope spectrum at 3.6x its median (max sample step 0.558); rendering once and blending removes it (0.8x, max step 0.357). Full refcheck before/after: every effect flat (+0.000 dB, 4 charts up, none down), because no captured chart has a moving mix sweep. A render of hommarju 5m made by another tool that runs the game's own effect code, sample-aligned with the `.s3v`, isn't part of the refcheck corpus.
* Pitch & Speed squared mix law (§4.11), against that render. A power-spectrum fit `ref = a*dry + b*pitched` gives dry/wet amplitudes of 0.946/0.42 at m102 (Flanger mix 0, i.e. 1.5x make-up, then Pitch & Speed mix 60: predicted 0.96/0.36*g) and 0.47/0.44 at the m21.4 FX hold `13, 72, 12, 1` (predicted 0.48/0.52*g), so the phase vocoder gain g is about 0.8. Mean band error (40 bands, 80 Hz-16 kHz, level matched on m99): m102 2.49 dB linear mix, 1.71 squared, 1.73 with no AUTO TAB, 1.92 dry; m21.4 2.97 linear, 2.23 squared, 4.59 dry. These figures predate the transcribed vocoder. Rejected on the way: lasers at m102 not driving the sweep (C8=2 "audio mode" pins both knobs at 0, matching the engine, `0x1802409f0`); AUTO TAB not playing when knobs rest at 0 (spans with both lasers at C8=2 still match the AUTO TAB render).

### 7 Calibration

An untouched track scores 1.22 on idle frames, and the codec floor is 1.14. Kamui went from 3.169 untouched to 1.808 now. The per-stage table is under 7 above.

### 7.1 Peak filter placement

Placed before the layered SE the EQ scores 1.924, and after it 2.029.

### 8.1 Overlap behaviour

* Chain against dry and add: 16 charts scored on overlap frames, `chain` beats `dry` on 13 and `add` on all 16 (full numbers under 8.1 above).
* Laser plus laser: on `2335_specterchaser_coyaan` 5m measure 62 beats 3 to 4, VOL-L held at 1.0 and VOL-R sweeping, both on C4=2 (LPF 600 to 15000 Hz, Q 5), no FX live. Chaining gives a mean band deviation of 9.78 dB against 2.51 dB for the later run alone. The capture shows the authored Q=5 resonance (0.8 to 1.6 kHz at -7.2 dB against -12.8 dry), and uncapped Q takes the deviation from 2.51 to 0.94 dB. VOL-L's nodes there carry C8=2 (off), so VOL-R is the driving laser.
* Larger knob drives (§4.2), against the later run overwriting. Of 721 (chart, capture) pairs 640 contain a stretch where the rule matters. The 100 most affected (342 of 621 s), scored on those stretches only, go from 4.86 to 2.81 and all 100 improve once `1962_phony_tsumiki` and `1858_spearofjustice_tobyfox` (5.32 to 3.42) are aligned with a windowed fit. Audio outside the stretches is unchanged except for under 0.1 s on three charts and 0.4 s on `1764_bayonex_kameria`, where both knobs are equal and the driving laser only shifts the Bit Crusher's hold phase, and 8 sampled charts with no such stretch render bit-identical.
* `1962_phony_tsumiki` needs that fit because `check_one_chart.py` gives it 210 samples/s of drift. With a windowed fit (0.46 samples/s) the changed spots score 5.50 before and 2.75 after, better in 13 of 13.

* Later press heard (§5.4): over the 24 reference charts with most overlaps, the 88 different-pair overlaps where FX-L starts second go from 6.28 to 1.76 dB (dry 5.30), better in 85. Where FX-R starts second (38) nothing changes: 1.71 to 1.61. The November 2026 v13 charts agree in 6 of 6.

### 4.8 Flanger phase

* Fitting the LFO's start phase to the audio of each hold in 16 v13 charts gives 115 clear fits on holds that don't overlap. A counter that runs through all FX-L holds and then all FX-R holds in 512-sample blocks predicts them to a median 0.007 of a sweep, and all 115 within 0.05. Running it in time order puts 16 within 0.05. Block sizes 1024 and 2048 give 105 and 61.
* Flanger holds in those charts go from 2.00 to 1.17 dB, where the other effects sit at 1.11. The one-sample truncation accounts for 0.03 of that.
* The phase, the overlap rule, sweeps on FX holds and pair chaining together, on 80 (chart, capture) pairs over the frames that changed: +1.29 dB mean, all 80 up. Flanger +1.25, 76 of 76 well-aligned charts up.
* A pitch sweep on an FX hold: `2273_obliviouseutopia_alkome` 5m m13 beat 4 (pair 8, Wobble then Pitch & Speed, `8, 2, 0.00, 12.00`) goes from 4.0 to 2.1 dB. The fit over depth and delay peaks at scale 1.0 and no delay.

* A laser that ends on the exact sample a hold starts counts as overlapping in the 2026-10-27 build and not in the older one (§6.3). It decides whether the hold is rendered a second time with the sweep, which moves the LFO for every later flanger. The captures side with the older build: with its rule, Flanger goes from 1.65 to 3.61 on 1852 5m, 2.51 to 3.04 on 2119 5m, 2.37 to 3.02 on 1944 3e, 2.03 to 2.61 on 1944 5m, 2.31 to 2.81 on 1902 3e and 1.85 to 2.13 on 2230 5m. The hommarju render sides with the newer one.
* Where a laser overlaps for longer, 2242 3e and 5m confirm that the sweep render moves the LFO. 1951 5m doesn't fit, unexplained.

### 5 Start of a grid-locked Retrigger hold

* A Retrigger that starts on the song's grid runs from the last grid point before the hold and keeps only the whole blocks that begin inside it, so up to 511 samples at the start of the hold stay the plain boosted song. On 39 such holds in 16 captures with no other hold or laser near, the plain song is the closer match in all 39.
* Where a hold in the other lane ends on the sample the Retrigger starts, 73 holds in 13 charts agree except for a few: `1770_zeus_blacky` 3e at 25.00 s, `1794_hydroblast_aoisiromaru` 3e at 6.19 and 18.56 s, `2154_entropicenhancement_chubay` 3e at 108.43 s and `2047_emergencycode_gainen` 3e at 51.07 s clearly play the end of the earlier hold's last block for another 3 to 10 ms. Nothing in the chart sets these apart from the others.

### 4.2 Laser audio mode (v13 C8)

* `FUN_1802409f0` in the older DLL (`0x1802c4300` in the 2026-07-16 build) builds both knobs from the segment's starting node, then takes the larger.
* Charts with C8 set, scored on the frames the change touches: `0008_smooooch_kn` 4i 5.44 to 3.69, `2339_fluffyadventure_miini` 5m 4.97 to 2.85.
* 16 v13 charts against gameplay videos (8 songs, EXH and MXM): stretches over 2.6 dB fall from 66 (39.9 s) to 9 (1.9 s). Of 65 laser stretches 60 drop below the threshold, median peak 3.58 to 1.19 dB. The 6 FX-hold stretches don't change.

### 8.2 High-Q laser passages

On `2226_gryphone_etia` 5m measures 30 to 33 (fast laser wiggle through the tab LPF at Q 5.0), the render rises +1.9 dB over its whole-track level and the capture +1.0 dB, an overshoot of about 0.9 dB, with 0.35% of the window's samples clipping. The metric barely sees it: 3.542 rendered against 4.895 dry, and the overshoot moves it 0.005. The truncating feedback of 4.1 masked about 0.3 dB of it.

### 4.6b, 7.2, 8.1 Further details

* Tape Stop Ex without `lookahead`: three charts scored -6 to -24 dB.
* Slam gain optimum is 0.65 (flat to 0.70) with the one-voice rule; the fit was 0.5 while overlapping copies could sum.
* FX-L and FX-R overlap: 18776 same-pair and 9664 different-pair holds across the corpus. On `2337_recipinoriddle_oster` 5m, chaining put a 4 to 8 kHz band 11 dB under the capture, and reading dry per note matches it within 0.8 dB.
