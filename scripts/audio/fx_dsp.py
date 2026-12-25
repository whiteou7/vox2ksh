#!/usr/bin/env python3
import argparse
import math
import sys
import wave

import numpy as np

SR = 44100
TWO_PI_OVER_SR = 0.00014247585
INV_127 = 0.007874016


def read_wav(path):
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise SystemExit("only 16-bit PCM WAV is supported (the engine's native format)")
        ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    if ch == 1:
        L = R = data
    else:
        data = data.reshape(-1, ch)
        L, R = data[:, 0].copy(), data[:, 1].copy()
    if sr != SR:
        print(f"warning: input is {sr} Hz; the engine is hard-coded to {SR} Hz. "
              f"Times/frequencies will be off unless you resample first.", file=sys.stderr)
    return L.astype(np.float32), R.astype(np.float32), sr


def writeback(L, R):
    def q(a):
        a = np.where(a < -32768.0, -32768.0, np.where(a > 32767.0, 32767.0, a))
        return np.trunc(a).astype(np.int16)
    inter = np.empty(L.size * 2, dtype=np.int16)
    inter[0::2] = q(L)
    inter[1::2] = q(R)
    return inter


def write_wav(path, L, R, sr):
    inter = writeback(L, R)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(inter.tobytes())


def clampf(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def mixof(v):
    return clampf(float(v), 0.0, 100.0) * 0.01


def blocks(n, block):
    i = 0
    while i < n:
        j = min(i + block, n)
        yield i, j
        i = j


def biquad_coeffs(kind, freq, q):
    f = max(float(freq), 1.0)
    Q = max(float(q), 0.1)
    w0 = np.float32(f * TWO_PI_OVER_SR)
    sn, cs = math.sin(w0), math.cos(w0)
    alpha = sn * (0.5 / Q)
    a0i = 1.0 / (1.0 + alpha)
    if kind == "lpf":
        b0 = b2 = (1.0 - cs) * 0.5 * a0i
        b1 = (1.0 - cs) * a0i
    elif kind == "hpf":
        b0 = b2 = (1.0 + cs) * 0.5 * a0i
        b1 = -((1.0 + cs) * a0i)
    elif kind == "bpf":
        b0 = alpha * a0i
        b1 = 0.0
        b2 = -alpha * a0i
    else:
        raise ValueError(kind)
    a1 = -2.0 * cs * a0i
    a2 = (1.0 - alpha) * a0i
    return (b0, b1, b2, a1, a2)


def _iir_run(x, c, state):
    b0, b1, b2, a1, a2 = c
    x1, x2, y1, y2 = state
    y = np.empty_like(x)
    for i in range(x.size):
        xn = float(x[i])
        yn = b0 * xn + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        y[i] = yn
        x2, x1 = x1, xn
        y2, y1 = y1, yn
    state[0], state[1], state[2], state[3] = x1, x2, y1, y2
    return y


def _new_iir_state():
    return [0.0, 0.0, 0.0, 0.0]


def damp_resonance(q, scale=1.0, max_db=None):
    q = float(q)
    if q <= 1.0:
        return q
    boost_db = 20.0 * math.log10(q) * scale
    if max_db is not None and boost_db > max_db:
        boost_db = max_db
    if boost_db < 0.0:
        boost_db = 0.0
    return min(q, 10.0 ** (boost_db / 20.0))


def filter_blocked(L, R, kind, mix, freq_fn, q, block,
                   res_scale=1.0, res_max_db=None):
    m = mixof(mix)
    Q = max(float(q), 0.1)
    if kind == "bpf":
        if Q <= 1.0:
            g = max(Q + 0.9, 0.1)
        else:
            g = Q * 0.2 + 2.0
            if g > 4.0:
                g = 3.0
        trim = 1.0
        Qc = Q
    else:
        g = 1.0
        trim = 1.0 - Q * 0.04
        Qc = damp_resonance(Q, res_scale, res_max_db)

    sl, sr_ = _new_iir_state(), _new_iir_state()
    outL, outR = L.copy(), R.copy()
    for bi, (i, j) in enumerate(blocks(L.size, block)):
        c = biquad_coeffs(kind, freq_fn(bi), Qc)
        yl = _iir_run(L[i:j], c, sl)
        yr = _iir_run(R[i:j], c, sr_)
        if kind == "bpf":
            outL[i:j] = (1.0 - m) * L[i:j] + m * yl * g
            outR[i:j] = (1.0 - m) * R[i:j] + m * yr * g
        else:
            outL[i:j] = ((1.0 - m) * L[i:j] + m * yl) * trim
            outR[i:j] = ((1.0 - m) * R[i:j] + m * yr) * trim
    return outL, outR


def fx_lpf(L, R, mix, freq, q, block=64, res_scale=1.0, res_max_db=None):
    return filter_blocked(L, R, "lpf", mix, lambda b: freq, q, block,
                          res_scale, res_max_db)


def fx_hpf(L, R, mix, freq, q, block=64, res_scale=1.0, res_max_db=None):
    return filter_blocked(L, R, "hpf", mix, lambda b: freq, q, block,
                          res_scale, res_max_db)


def fx_peak(L, R, mix, freq, q, block=64):
    return filter_blocked(L, R, "bpf", mix, lambda b: freq, q, block)


def _knob_curve(knob, nblocks, block):
    if not knob:
        return lambda b: 0.0
    ts = np.array([k[0] for k in knob], dtype=np.float64)
    vs = np.array([k[1] for k in knob], dtype=np.float64)
    bt = (np.arange(nblocks) * block) / float(SR)
    vals = np.interp(bt, ts, vs)
    return lambda b: float(vals[min(b, nblocks - 1)])


def fx_laser_lpf(L, R, mix, f_lo, f_hi, q, knob=None, block=64,
                 res_scale=1.0, res_max_db=None):
    lo = max(float(f_lo), 1.0)
    ratio = float(f_hi) / lo
    nb = (L.size + block - 1) // block
    kv = _knob_curve(knob, nb, block)
    return filter_blocked(L, R, "lpf", mix,
                          lambda b: lo * (ratio ** (1.0 - kv(b) * INV_127)), q, block,
                          res_scale, res_max_db)


def fx_laser_hpf(L, R, mix, f_lo, f_hi, q, knob=None, block=64,
                 res_scale=1.0, res_max_db=None):
    lo = max(float(f_lo), 1.0)
    ratio = float(f_hi) / lo
    nb = (L.size + block - 1) // block
    kv = _knob_curve(knob, nb, block)
    return filter_blocked(L, R, "hpf", mix,
                          lambda b: lo * (ratio ** (kv(b) * INV_127)), q, block,
                          res_scale, res_max_db)


def peaking_coeffs(freq, q, gain_db):
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * max(float(freq), 20.0) / SR
    sn, cs = math.sin(w0), math.cos(w0)
    alpha = sn / (2.0 * max(q, 0.05))
    a0 = 1.0 + alpha / A
    b0 = (1.0 + alpha * A) / a0
    b1 = (-2.0 * cs) / a0
    b2 = (1.0 - alpha * A) / a0
    a1 = (-2.0 * cs) / a0
    a2 = (1.0 - alpha / A) / a0
    return (b0, b1, b2, a1, a2)


def peaking_coeffs_bw(freq, bw_semitones, gain_db):
    if gain_db == 0.0:
        return (1.0, 0.0, 0.0, 0.0, 0.0)
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * max(float(freq), 20.0) / SR
    sn, cs = math.sin(w0), math.cos(w0)
    bw = max(float(bw_semitones), 1.0) / 12.0
    alpha = sn * math.sinh(0.5 * math.log(2.0) * bw * w0 / sn)
    a0 = 1.0 + alpha / A
    return ((1.0 + alpha * A) / a0, (-2.0 * cs) / a0, (1.0 - alpha * A) / a0,
            (-2.0 * cs) / a0, (1.0 - alpha / A) / a0)


PEAK_FC_TABLE = (
    0.0, 6.0, 12.0, 18.0, 24.0, 30.0, 36.0, 42.0,
    48.0, 54.0, 100.0, 106.0, 112.0, 118.0, 124.0, 130.0,
    136.0, 142.0, 148.0, 154.0, 160.0, 166.0, 172.0, 178.0,
    184.0, 190.0, 196.0, 202.0, 232.0, 262.0, 292.0, 322.0,
    352.0, 382.0, 412.0, 442.0, 472.0, 522.0, 572.0, 622.0,
    672.0, 722.0, 772.0, 822.0, 872.0, 922.0, 972.0, 1022.0,
    1072.0, 1122.0, 1172.0, 1222.0, 1272.0, 1322.0, 1372.0, 1422.0,
    1472.0, 1522.0, 1572.0, 1622.0, 1672.0, 1722.0, 1772.0, 1822.0,
    1872.0, 1922.0, 1972.0, 2022.0, 2072.0, 2122.0, 2172.0, 2222.0,
    2272.0, 2322.0, 2372.0, 2422.0, 2472.0, 2522.0, 2572.0, 2622.0,
    2672.0, 2722.0, 2772.0, 2822.0, 2872.0, 2922.0, 2972.0, 3022.0,
    3072.0, 3122.0, 3172.0, 3222.0, 3272.0, 3322.0, 3372.0, 3422.0,
    3472.0, 3522.0, 3572.0, 3622.0, 3672.0, 3852.0, 4032.0, 4212.0,
    4392.0, 4572.0, 4752.0, 4932.0, 5112.0, 5292.0, 5472.0, 5652.0,
    5832.0, 6012.0, 6192.0, 6372.0, 6552.0, 6732.0, 6912.0, 7400.0,
    7700.0, 8000.0, 8400.0, 8800.0, 9270.0, 9750.0, 10240.0, 10800.0,
)

# DirectSound ParamEq limits, applied verbatim by FUN_1805c7a00.
PEAK_CENTER_MIN = 80.0
PEAK_CENTER_MAX = 16000.0

PEAK_KNOB_DEADZONE = 4

PEAK_DUCK_MAX = 0.8
PEAK_DUCK_MIN = 0.57
PEAK_DUCK_SLOPE = 0.0025274728
PEAK_DUCK_RAMP = 0.33


def paramq_from_knob(knob, gain_scale=1.0, max_gain_db=None):
    v = int(knob)
    v = 0 if v < 0 else (127 if v > 127 else v)
    fc = PEAK_FC_TABLE[v]
    if fc > PEAK_CENTER_MAX:
        fc = PEAK_CENTER_MAX
    elif fc < PEAK_CENTER_MIN:
        fc = PEAK_CENTER_MIN
    if fc < 200.0:
        bw = gain = fc * 0.075
    elif fc < 1000.0:
        bw = gain = 15.0
    else:
        bw = 15.0 - (fc - 1000.0) * 0.0003
        gain = 15.0 - (fc - 1000.0) * 0.0005
    if v < PEAK_KNOB_DEADZONE:
        gain = 0.0
    gain *= gain_scale
    if max_gain_db is not None and gain > max_gain_db:
        gain = max_gain_db
    return fc, bw, gain


def peak_duck_target(knob):
    v = int(knob)
    v = 0 if v < 0 else (127 if v > 127 else v)
    if v < PEAK_KNOB_DEADZONE:
        return 1.0
    if v < 95:
        return PEAK_DUCK_MAX - (v - 4) * PEAK_DUCK_SLOPE
    if v < 100:
        return PEAK_DUCK_MIN
    if v < 120:
        return (v - 100) * 0.011500001 + PEAK_DUCK_MIN
    return PEAK_DUCK_MAX


def fx_laser_peak(L, R, knob=None, block=64, knob_per_block=None,
                   gain_scale=1.0, max_gain_db=None):
    nb = (L.size + block - 1) // block
    if knob_per_block is None:
        kv = _knob_curve(knob, nb, block)
        kvals = [kv(b) for b in range(nb)]
    else:
        kvals = knob_per_block
    sl, sr_ = _new_iir_state(), _new_iir_state()
    outL, outR = L.copy(), R.copy()
    for bi, (i, j) in enumerate(blocks(L.size, block)):
        fc, bw, gain = paramq_from_knob(kvals[bi], gain_scale, max_gain_db)
        c = peaking_coeffs_bw(fc, bw, gain)
        outL[i:j] = _iir_run(L[i:j], c, sl)
        outR[i:j] = _iir_run(R[i:j], c, sr_)
    return outL, outR


def fx_laser_bitcrush(L, R, mix, rate, knob=None, block=64):
    # Where the knob stays at 0, the rate last in use holds: the authored one until the knob has moved.
    rate = int(rate)
    nb = (L.size + block - 1) // block
    kv = _knob_curve(knob, nb, block)
    times, values = np.array(knob or [(0.0, 0.0)] * 2, np.float64).T
    outL, outR = L.copy(), R.copy()
    for bi, (i, j) in enumerate(blocks(L.size, block)):
        after = min(max(int(np.searchsorted(times, i / float(SR))), 1), times.size - 1)
        if values[after - 1] != 0.0 or values[after] != 0.0:
            rate = int(clampf(kv(bi) * INV_127, 0.0, 1.0) * 29.0 + 1.0)
        outL[i:j], outR[i:j] = fx_bitcrush(L[i:j], R[i:j], mix, rate, block=block)
    return outL, outR


def fx_bitcrush(L, R, mix, rate, block=64):
    m = mixof(mix)
    rate = int(clampf(int(rate), 1, 30))
    outL, outR = L.copy(), R.copy()
    for i, j in blocks(L.size, block):
        loc = np.arange(j - i)
        src = i + (loc - (loc % rate))
        outL[i:j] = (1.0 - m) * L[i:j] + m * L[src]
        outR[i:j] = (1.0 - m) * R[i:j] + m * R[src]
    return outL.astype(np.float32), outR.astype(np.float32)


def fx_retrigger(L, R, mix, length_sec, feedback, count, gate, release, block=64):
    m = mixof(mix)
    ln = clampf(float(length_sec), 0.1, 8.0)
    fb = clampf(float(feedback), 0.1, 1.0)
    cnt = int(clampf(int(count), 1, 32))
    gt = clampf(float(gate), 0.1, 1.0)
    rel = clampf(float(release), 0.0, 1.0)

    seg = max(int(ln * SR) // cnt, 1)
    gate_len = int(seg * gt)
    fade_len = int(gate_len * rel)
    gtab = np.array([fb ** k for k in range(32)], dtype=np.float32)

    n = L.size
    t = np.arange(n) % (seg * cnt)
    rep = t // seg
    rem = t % seg
    src = np.maximum(np.arange(n) - rep * seg, 0)

    env = gtab[rep]
    if fade_len > 0:
        tail = rem > (gate_len - fade_len)
        f = 1.0 - ((rem - gate_len) + fade_len) / float(fade_len)
        env = np.where(tail, env * np.clip(f, 0.0, 1.0), env)
    env = np.where(rem > gate_len, 0.0, env)

    outL = (1.0 - m) * L + m * L[src] * env
    outR = (1.0 - m) * R + m * R[src] * env
    return outL.astype(np.float32), outR.astype(np.float32)


DEFAULT_GATE_PATTERN = [32, 4] * 8          # the constant at 0x180933e50


def per_block(value, count):
    return np.broadcast_to(np.asarray(value, np.float64), count)


def fx_gate(L, R, mix, steps, period_sec, pattern=None, block=64):
    # period_sec may hold one value per block. The gain changes at most once in a block.
    m = mixof(mix)
    steps = int(clampf(int(steps), 1, 32))
    pat = pattern or DEFAULT_GATE_PATTERN
    n = L.size
    periods = per_block(period_sec, -(-n // block))
    g = np.empty(n, np.float32)

    def level(step):
        return pat[min(step - 16 if step > 15 else step, len(pat) - 1)] * 0.0322

    counter = 0
    for period_sec, (i, j) in zip(periods, blocks(n, block)):
        period = int(clampf(period_sec, 0.1, 4.0) * SR)
        step_len = max(period // steps, 1)
        after = counter + block
        change = min(i + block - after % step_len, j)
        g[i:change] = level(counter // step_len)
        g[change:j] = level(after // step_len)
        if counter // step_len == after // step_len:
            g[i:j] = level(counter // step_len)
        counter = after - period if after > period else after

    return ((1.0 - m) * L + m * L * g).astype(np.float32), ((1.0 - m) * R + m * R * g).astype(np.float32)


def _tape_index(count, position, span, speed):
    # Read positions of a tape that slows from full speed over span samples.
    index = np.empty(count, np.int64)
    phase = 0.0
    for i in range(count):
        if phase < 1.0:
            phase += position * speed / span + 1.0
            position += 1
        index[i] = position
        phase -= 1.0
    return index


def fx_tapestop(L, R, mix, speed, dur_sec, block=64):
    m = mixof(mix)
    speed = clampf(float(speed), 1.0, 10.0)
    total = clampf(float(dur_sec), 0.1, 2.0) * SR
    # The end is tested once per block, so the block that would cross it is already silent.
    live = min(L.size, (math.ceil(total / block) - 1) * block)
    index = _tape_index(live, -1, total, speed)
    env = 1.0 - np.arange(live) / total
    out = []
    for x in (L, R):
        y = (1.0 - m) * x
        y[:live] += m * x[index] * env
        out.append(y.astype(np.float32))
    return tuple(out)


def fx_tapestop_ex(L, R, mix, speed, dur_sec, preroll_sec, window_sec, block=64, lookahead=None):
    # Winds down over dur, stays silent until preroll, then spins back up to the live track over window.
    m = mixof(mix)
    speed = clampf(float(speed), 1.0, 10.0)
    dur = clampf(float(dur_sec), 0.1, 2.0) * SR
    window = clampf(float(window_sec), 0.1, 2.0) * SR
    preroll = int(max(float(preroll_sec), 0.0) * SR)
    n = L.size
    full_left, full_right, at = lookahead or (L, R, 0)

    # Each phase is chosen once per block, from the position at the block's end.
    down = min(n, max(math.ceil(min(dur, preroll) / block) - 1, 0) * block)
    silent = min(n, max(preroll // block * block, down))
    up = min(n, int((preroll + window) // block) * block)

    down_index = np.minimum(_tape_index(down, 0, dur, speed), n - 1)
    down_env = 1.0 - np.arange(down) / dur
    floor = float(down_env[-1]) if down else 0.0

    steps, phase = 0, 0.0
    for i in range(math.ceil(window)):
        if phase < 1.0:
            steps += 1
            phase += i * speed / window + 1.0
        phase -= 1.0
    up_index = np.empty(max(up - silent, 0), np.int64)
    position = 0
    for i in range(up_index.size):
        if i and i % block == 0:
            phase = 0.0
        if phase < 1.0:
            position += 1
            phase = max((window - i) * speed / window + 1.0 + phase, 1.0)
        phase -= 1.0
        up_index[i] = int(window) - steps + position
    up_env = np.minimum(np.arange(up_index.size) / window * (1.0 - floor) + floor, 1.0)

    out = []
    for x, full in ((L, full_left), (R, full_right)):
        y = x.astype(np.float64)
        y[:max(silent, up)] *= 1.0 - m
        y[:down] += m * down_env * x[down_index]
        y[silent:silent + up_index.size] += m * up_env * full[np.clip(at + silent + up_index, 0, full.size - 1)]
        out.append(y.astype(np.float32))
    return tuple(out)


def fx_sidechain(L, R, mix, period_sec, attack, hold, release, block=64):
    m = mixof(mix)
    period = max(float(period_sec), 0.1)
    a_pct = int(clampf(int(attack), 0, 100))
    h_pct = int(clampf(int(hold), 0, 100))
    r_pct = int(clampf(int(release), 0, 100))

    N = int(period * SR)
    A = max(int(a_pct * 0.002 * N), 1)
    H = int(h_pct * 0.003 * N)
    Rl = max(int(r_pct * 0.005 * N), 1)

    t = np.arange(L.size) % N
    g = np.ones(L.size, dtype=np.float32)
    g = np.where(t < A, 1.0 - t / float(A), g)
    g = np.where((t >= A) & (t < A + H), 0.0, g)
    seg3 = (t >= A + H) & (t < A + H + Rl)
    g = np.where(seg3, ((t - H) - A) / float(Rl), g)

    outL = (1.0 - m) * L + m * L * g
    outR = (1.0 - m) * R + m * R * g
    return outL.astype(np.float32), outR.astype(np.float32)


FLANGER_HISTORY = 1328      # samples of earlier audio the engine reads
FLANGER_STAGE_LAG = 265.6   # each extra stage runs this many samples behind the last


def fx_flanger(L, R, mix, delay_ms, rate, depth_pct, stages, block=64, counter=0, lookahead=None, end=None):
    # mix, delay_ms, rate and depth_pct may hold one value per block. counter is the LFO's position, which the
    # engine never resets; end, if given, is a list that receives its position afterwards.
    n = L.size
    count = -(-n // block)
    m = np.clip(per_block(mix, count), 0.0, 100.0)[:, None] * 0.01
    d = np.clip(per_block(delay_ms, count), 0.1, 3.0)[:, None] * 44.1
    rates = np.maximum(per_block(rate, count), 0.0) * 0.5
    depth = np.clip(np.trunc(per_block(depth_pct, count)), 0.0, 100.0)[:, None] * 0.01 * d
    stages = clampf(float(stages), 0.0, 4.0)
    top = int(math.ceil(stages))

    starts = np.empty(count, np.int64)
    for b in range(count):
        starts[b] = counter
        counter += block
        if rates[b] > 0.0 and counter > 22050.0 / rates[b]:
            counter -= int(22050.0 / rates[b])
    if end is not None:
        end.append(counter)

    full_left, full_right, at = lookahead or (L, R, 0)
    window = (at - FLANGER_HISTORY + np.arange(count)[:, None] * block
              + np.arange(FLANGER_HISTORY + block)[None, :])
    inside = (window >= 0) & (window < full_left.size)
    cur = [np.where(inside, full[np.clip(window, 0, full.size - 1)], 0.0).astype(np.float64)
           for full in (full_left, full_right)]
    cur[1][cur[0] == 0.0] = 0.0

    r = rates[:, None]
    moving = r > 0.0
    safe = np.where(moving, r, 1.0)
    row = np.arange(count)[:, None]
    for p in range(top, -1, -1):
        offset = int(-p * FLANGER_STAGE_LAG)
        base = FLANGER_HISTORY + offset
        j = np.arange(block - offset)[None, :]
        clock_left = np.trunc(starts[:, None] - p * FLANGER_STAGE_LAG) + j
        clock_right = np.trunc(11025.0 / safe + clock_left)
        clock_right -= np.where(clock_right > 22050.0 / safe, np.trunc(22050.0 / safe), 0.0)
        for ch, clock in enumerate((clock_left, clock_right)):
            sweep = np.where(moving, np.sin(clock * r * TWO_PI_OVER_SR), 0.0)
            pos = j - (sweep * depth + d)
            whole = np.trunc(pos).astype(np.int64)
            frac = pos - whole
            frac += frac < 0.0
            tap = np.clip(whole + base, 0, cur[ch].shape[1] - 2)
            wet = frac * cur[ch][row, tap + 1] + (1.0 - frac) * cur[ch][row, tap]
            if p == top:
                short = top - stages
                mixed = (m - (1.0 - m) * short) * wet + (short * m + (1.0 - m)) * cur[ch][:, base:]
            else:
                mixed = m * wet + (1.0 - m) * cur[ch][:, base:]
            if stages >= 1.0 and p == 0:
                mixed *= 1.5
            cur[ch][:, base:] = mixed
    return tuple(c[:, FLANGER_HISTORY:].reshape(-1)[:n].astype(np.float32) for c in cur)


def fx_wobble(L, R, mix, filter_type, wave_type, freq_a, freq_b,
              period_sec, q, block=64):
    # period_sec may hold one value per block.
    lo = min(float(freq_a), float(freq_b))
    hi = max(float(freq_a), float(freq_b))
    periods = np.maximum(per_block(period_sec, -(-L.size // block)), 0.1) * SR
    Q = max(float(q), 0.1)
    ratio = hi / max(lo, 1e-9)
    kind = {0: "lpf", 1: "hpf", 2: "bpf"}[int(filter_type)]
    wt = int(wave_type)
    counters = [0]
    for period in periods:
        after = counters[-1] + block
        counters.append(after - int(period) if after >= period else after)

    def freq_for(bi):
        counter, period = counters[bi], periods[bi]
        ph = counter / period
        if wt == 0:
            return lo + ph * (hi - lo)
        if wt == 1:
            return hi - ph * (hi - lo)
        if wt == 2:
            return lo * (ratio ** ((math.sin(ph * 2.0 * math.pi) + 1.0) * 0.5))
        if wt == 3:
            tri = 2.0 * ph if counter < period * 0.5 else 2.0 - 2.0 * ph
            return lo * (ratio ** tri)
        if wt == 4:
            return hi if counter >= period * 0.5 else lo
        return lo

    return filter_blocked(L, R, kind, mix, freq_for, Q, block)


PS_CORRLEN = 441
PS_BUFLEN = 17640
PS_LAG_MIN = 132
PS_LAG_MAX = 882
PS_TAPS = 12


def ps_ratio(amount):
    a = float(amount)
    if a >= -12.0:
        a = min(a, 12.0)
        if a < 0.0:
            a = min(a, -1.0)
    else:
        a = -12.0
    if 0.0 < a < 1.0:
        a = 1.0
    return math.pow(2.0, a / 12.0)


def _ps_best_lag(win):
    ref = win[:PS_CORRLEN]
    if ref.size < PS_CORRLEN:
        ref = np.pad(ref, (0, PS_CORRLEN - ref.size))
    need = PS_LAG_MAX + PS_CORRLEN
    src = win[:need]
    if src.size < need:
        src = np.pad(src, (0, need - src.size))
    lags = np.arange(PS_LAG_MIN, PS_LAG_MAX + 1)
    idx = lags[:, None] + np.arange(PS_CORRLEN)[None, :]
    corr = (src.astype(np.float64)[idx] * ref.astype(np.float64)[None, :]).sum(1)
    return int(lags[int(np.argmax(corr))])


def _ps_sinc_into(acc, cursor, grain, count, ratio):
    if count <= 0:
        return
    i = np.arange(count, dtype=np.float64)
    pos = i * ratio
    centre = pos.astype(np.int64)
    k = centre[:, None] + np.arange(-PS_TAPS, PS_TAPS + 1)[None, :]
    x = (pos[:, None] - k) * 3.1415927
    w = np.where(x == 0.0, 1.0, np.sin(x) / np.where(x == 0.0, 1.0, x))
    ok = (k >= 0) & (k < grain.size)
    contrib = np.where(ok, w * grain[np.clip(k, 0, grain.size - 1)], 0.0)
    end = min(cursor + count, acc.size)
    take = end - cursor
    if take > 0:
        acc[cursor:end] += contrib.sum(1)[:take].astype(np.float32)


def _ps_window(full_left, full_right, at):
    window = np.zeros((2, PS_BUFLEN), np.float64)
    for row, full in zip(window, (full_left, full_right)):
        part = full[at:at + PS_BUFLEN]
        row[:part.size] = part
    window[1][window[0] == 0.0] = 0.0
    return window


def fx_pitchshift(L, R, mix, amount, block=512, lookahead=None, restarts=()):
    # amount may hold one value per block. restarts lists blocks where the output buffer is cleared.
    m = mixof(mix)
    n = L.size
    full_left, full_right, at = lookahead or (L, R, 0)
    out = np.empty((2, n), np.float32)
    acc = np.zeros((2, PS_BUFLEN + PS_LAG_MAX), np.float64)
    grain = np.zeros((2, 2 * PS_BUFLEN), np.float64)
    have = 0

    for bi, (i0, i1) in enumerate(blocks(n, block)):
        if bi in restarts:
            acc[:], grain[:], have = 0.0, 0.0, 0
        ratio = ps_ratio(per_block(amount, -(-n // block))[bi])
        # The input restarts at the block itself, whatever is still waiting in the output buffer.
        source, read, write = at + i0, 0, 0
        while have < block:
            window = _ps_window(full_left, full_right, source)
            if ratio == 1.0:
                acc[:, have:block] = window[:, :block - have]
                have = block
                break
            lag = _ps_best_lag(window[0])
            fade = np.arange(lag) / float(lag)
            first, second = window[:, read:read + lag], window[:, read + lag:read + 2 * lag]
            if ratio > 1.0:
                # Repeat one period, then speed up.
                hop = int(lag / (ratio - 1.0) + 0.5)
                stop = min(hop, PS_BUFLEN - read)
                grain[:, write:write + lag] = first
                grain[:, write + lag:write + 2 * lag] = (1.0 - fade) * second + fade * first
                if stop > lag:
                    grain[:, write + 2 * lag:write + lag + stop] = window[:, read + lag:read + stop]
                count, read, write = hop, read + hop, write + hop + lag
            else:
                # Drop one period, then slow down.
                hop = int(lag / (1.0 / ratio - 1.0) + 0.5)
                stop = min(hop, PS_BUFLEN - read - lag)
                grain[:, write:write + lag] = (1.0 - fade) * first + fade * second
                if stop > lag:
                    grain[:, write + lag:write + stop] = window[:, read + 2 * lag:read + lag + stop]
                count, read, write = hop + lag, read + hop + lag, write + hop
            # Every pass resamples from the start of the grain buffer.
            for channel in (0, 1):
                _ps_sinc_into(acc[channel], have, grain[channel], count, ratio)
            have += count
            source += read

        for channel, dry in enumerate((L, R)):
            out[channel, i0:i1] = (1.0 - m) * dry[i0:i1] + m * acc[channel, :i1 - i0]
        have -= block
        acc[:, :-block] = acc[:, block:].copy()
        acc[:, -block:] = 0.0
    return out[0], out[1]


PV_FRAME = 2048         # 0x180784910: 1 << (log2(44100) - 4)
PV_HOP = PV_FRAME >> 2  # 0x180784910: frame >> 2, i.e. 4x overlap


def _pv_window():
    return np.hanning(PV_FRAME + 1)[:PV_FRAME].astype(np.float64)


def _pv_render(x, hop_a, n_out, track=None):
    # track(i) gives frame i's analysis position when it isn't i * hop_a.
    if n_out <= 0:
        return np.zeros(0, np.float64)
    win = _pv_window()
    nbins = PV_FRAME // 2 + 1
    omega = 2.0 * np.pi * np.arange(nbins) / PV_FRAME

    pad = PV_FRAME // 2
    src = np.concatenate([np.zeros(pad), np.asarray(x, dtype=np.float64)])
    nframes = int(np.ceil((n_out + pad) / float(PV_HOP))) + 1
    at = track(np.arange(nframes)) if track else np.arange(nframes) * hop_a
    need = max(int(np.ceil(at[-1] + hop_a)), pad + PV_HOP) + PV_FRAME
    if src.size < need:
        src = np.concatenate([src, np.zeros(need - src.size)])

    def analyse(a):
        spec = np.fft.rfft(src[a:a + PV_FRAME] * win)
        return np.abs(spec), np.angle(spec)

    def deviate(ang, prev, hop):
        d = ang - prev - omega * hop
        d -= 2.0 * np.pi * np.round(d / (2.0 * np.pi))
        return omega + d / hop

    def lock(syn, mag, ang):
        p = np.flatnonzero((mag[1:-1] > mag[:-2]) & (mag[1:-1] >= mag[2:])) + 1
        if p.size == 0:
            return syn
        edges = np.concatenate([[0], (p[:-1] + p[1:] + 1) // 2, [mag.size]])
        owner = np.repeat(p, np.diff(edges))
        return syn[owner] + (ang - ang[owner])

    acc = np.zeros(nframes * PV_HOP + PV_FRAME)
    norm = np.zeros_like(acc)
    frozen = None
    if hop_a <= 0.0:
        mag0, ang0 = analyse(pad)
        frozen = (mag0, deviate(analyse(pad + PV_HOP)[1], ang0, PV_HOP), ang0)

    prev = np.zeros(nbins)
    phase = None
    for i in range(nframes):
        if frozen is not None:
            mag, freq, ang = frozen
            phase = ang.copy() if phase is None else lock(phase + freq * PV_HOP, mag, ang)
        else:
            mag, ang = analyse(int(at[i]))
            if phase is None:
                phase = ang.copy()
            else:
                phase = lock(phase + deviate(ang, prev, at[i] - at[i - 1]) * PV_HOP, mag, ang)
            prev = ang
        o = i * PV_HOP
        acc[o:o + PV_FRAME] += np.fft.irfft(mag * np.exp(1j * phase)) * win
        norm[o:o + PV_FRAME] += win * win

    out = acc[pad:pad + n_out] / np.maximum(norm[pad:pad + n_out], 1e-9)
    if out.size < n_out:
        out = np.concatenate([out, np.zeros(n_out - out.size)])
    return out


def _pv_channel(x, ratio, speed, n_out):
    if ratio == 1.0:
        return _pv_render(x, PV_HOP * speed, n_out)
    m = int(np.ceil(n_out * ratio)) + 2
    mid = _pv_render(x, PV_HOP * speed / ratio, m)
    pos = np.arange(n_out) * ratio
    return np.interp(pos, np.arange(mid.size), mid)


def _pv_glide_channel(x, ratio, n_out):
    # As _pv_channel at speed 1, with one pitch ratio per output sample.
    pos = np.concatenate(([0.0], np.cumsum(ratio[:-1])))
    end = int(np.ceil(pos[-1])) + 2

    def track(frames):
        at = frames * float(PV_HOP)
        return np.interp(at, pos, np.arange(n_out)) + np.maximum(at - pos[-1], 0.0) / ratio[-1]

    mid = _pv_render(x, PV_HOP / float(np.min(ratio)), end, track)
    return np.interp(pos, np.arange(mid.size), mid)


def pitch_speed_wet(m):
    return m * m


def fx_pitch_glide(L, R, mix, semitones, lookahead):
    # fx_pitch_speed at speed 1 with one semitone value per sample.
    n = L.size
    m = pitch_speed_wet(mixof(mix))
    ratio = np.exp2(np.asarray(semitones, np.float64) / 12.0)
    full_left, full_right, at = lookahead
    need = n + PV_FRAME * 2
    return tuple(((1.0 - m) * dry + m * _pv_glide_channel(full[at:at + need], ratio, n)).astype(np.float32)
                 for dry, full in ((L, full_left), (R, full_right)))


def fx_pitch_speed(L, R, mix, semitones, speed, block=512, lookahead=None):
    n = L.size
    semitones, speed = float(semitones), float(speed)
    if n <= 0 or (semitones == 0.0 and speed == 1.0):
        return L.astype(np.float32), R.astype(np.float32)

    m = pitch_speed_wet(mixof(mix))
    ratio = math.pow(2.0, semitones / 12.0)      # 0x18062d92e
    speed = max(speed, 0.0)

    srcL, srcR = L, R
    if lookahead is not None:
        need = int(n * max(speed, 1.0)) + PV_FRAME * 2
        fl, fr, off = lookahead
        srcL, srcR = fl[off:off + need], fr[off:off + need]

    wetL = _pv_channel(srcL, ratio, speed, n)
    wetR = _pv_channel(srcR, ratio, speed, n)
    if speed == 1.0:
        refL, refR = L.astype(np.float64), R.astype(np.float64)
    else:
        refL = _pv_channel(srcL, 1.0, speed, n)
        refR = _pv_channel(srcR, 1.0, speed, n)

    outL = ((1.0 - m) * refL + m * wetL).astype(np.float32)
    outR = ((1.0 - m) * refR + m * wetR).astype(np.float32)
    return outL, outR


EFFECTS = {
    "retrigger":     (fx_retrigger,      "mix,lengthSec,feedback,count,gate,release"),
    "gate":          (fx_gate,           "mix,steps,periodSec"),
    "flanger":       (fx_flanger,        "mix,delayMs,rate,depthPct,stages"),
    "tapestop":      (fx_tapestop,       "mix,speed,durSec"),
    "tapestop_ex":   (fx_tapestop_ex,    "mix,speed,durSec,prerollSec,windowSec"),
    "sidechain":     (fx_sidechain,      "mix,periodSec,attack,hold,release"),
    "wobble":        (fx_wobble,         "mix,filterType,waveType,freqA,freqB,periodSec,Q"),
    "bitcrush":      (fx_bitcrush,       "mix,rate"),
    "pitchshift":    (fx_pitchshift,     "mix,amount"),
    "pitch_speed":   (fx_pitch_speed,    "mix,semitones,speed"),
    "lpf":           (fx_lpf,            "mix,freq,Q"),
    "hpf":           (fx_hpf,            "mix,freq,Q"),
    "peak":          (fx_peak,           "mix,freq,Q"),
    "laser_lpf":     (fx_laser_lpf,      "mix,freqLo,freqHi,Q"),
    "laser_hpf":     (fx_laser_hpf,      "mix,freqLo,freqHi,Q"),
    "laser_bitcrush":(fx_laser_bitcrush, "mix,rate"),
}

INT_PARAMS = {
    "retrigger": {3},
    "gate": {1},
    "flanger": {3},
    "sidechain": {2, 3, 4},
    "wobble": {1, 2},
    "bitcrush": {1},
    "laser_bitcrush": {1},
}


def parse_knob(s):
    if not s:
        return None
    out = []
    for part in s.split(","):
        t, v = part.split(":")
        out.append((float(t), float(v)))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(
        description="Apply SOUND VOLTEX FX/laser effects to a 16-bit WAV file.")
    ap.add_argument("input", nargs="?")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--effect", "-e")
    ap.add_argument("--params", "-p", default="",
                    help="comma-separated, in .vox column order (see --list)")
    ap.add_argument("--range", "-r", default=None,
                    help="apply only to START:END seconds, e.g. 8:16")
    ap.add_argument("--knob", "-k", default=None,
                    help="laser knob automation: 'sec:val,sec:val' with val in 0..127")
    ap.add_argument("--block", "-b", type=int, default=64,
                    help="per-block coefficient update size in frames (default 64)")
    ap.add_argument("--list", action="store_true", help="list effects and parameters")
    args = ap.parse_args()

    if args.list or not args.effect:
        print("effect          parameters (.vox column order)")
        print("-" * 66)
        for k, (_, sig) in EFFECTS.items():
            print(f"{k:<16}{sig}")
        return 0

    if not args.input or not args.output:
        ap.error("input and output are required")

    if args.effect not in EFFECTS:
        ap.error(f"unknown effect {args.effect!r}; try --list")
    fn, sig = EFFECTS[args.effect]

    raw = [p for p in args.params.split(",") if p != ""]
    ints = INT_PARAMS.get(args.effect, set())
    params = [int(float(p)) if i in ints else float(p) for i, p in enumerate(raw)]
    want = len(sig.split(","))
    if len(params) != want:
        ap.error(f"{args.effect} takes {want} params ({sig}), got {len(params)}")

    L, R, sr = read_wav(args.input)

    if args.range:
        a, b = args.range.split(":")
        i0, i1 = int(float(a) * sr), int(float(b) * sr)
        i0, i1 = max(0, i0), min(L.size, i1)
    else:
        i0, i1 = 0, L.size

    kw = {"block": args.block}
    if args.effect.startswith("laser_"):
        kw["knob"] = parse_knob(args.knob)

    wl, wr = fn(L[i0:i1].copy(), R[i0:i1].copy(), *params, **kw)
    outL, outR = L.copy(), R.copy()
    outL[i0:i1], outR[i0:i1] = wl, wr

    write_wav(args.output, outL, outR, sr)
    print(f"wrote {args.output}  [{args.effect} {args.params} over "
          f"{i0/sr:.3f}s..{i1/sr:.3f}s, block={args.block}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
