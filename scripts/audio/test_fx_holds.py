"""Self-check for the flanger's running LFO and the pitch glide: python scripts/audio/test_fx_holds.py"""
import numpy as np

import fx_dsp as FX

rng = np.random.default_rng(0)
noise = (rng.standard_normal(44100) * 3000).astype(np.float32)
params = (75, 2, 1.7, 90, 2)
first, history = 512 * 40, 1328

# A hold picked up partway, given the running counter and the audio before it, matches one long hold.
whole = FX.fx_flanger(noise, noise, *params, block=512)[0]
part = FX.fx_flanger(noise[first - history:], noise[first - history:], *params, block=512,
                     counter=first, history=history)[0][history:]
assert np.abs(whole[first:] - part).max() < 1.0
restarted = FX.fx_flanger(noise[first - history:], noise[first - history:], *params, block=512,
                          history=history)[0][history:]
assert np.abs(whole[first:] - restarted).max() > 1000.0

# A steady glide is the fixed pitch shift, and a moving one tracks its semitone curve.
tone = np.sin(2 * np.pi * 440 * np.arange(3 * 44100) / 44100) * 8000
n = 2 * 44100
fixed = FX.fx_pitch_speed(tone[:n], tone[:n], 100, 5.0, 1.0, lookahead=(tone, tone, 0))[0]
steady = FX.fx_pitch_glide(tone[:n], tone[:n], 100, np.full(n, 5.0), (tone, tone, 0))[0]
assert np.abs(fixed - steady).max() < 1.0
glide = FX.fx_pitch_glide(tone[:n], tone[:n], 100, np.linspace(0, 12, n), (tone, tone, 0))[0]
middle = np.abs(np.fft.rfft(glide[n // 2 - 4096:n // 2 + 4096] * np.hanning(8192), 65536)).argmax() * 44100 / 65536
assert abs(12 * np.log2(middle / 440) - 6.0) < 0.2
print("ok")
