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
    # knob is one value per block, or (time, value) pairs.
    if knob is None:
        return lambda b: 0.0
    if isinstance(knob, np.ndarray):
        return lambda b: float(knob[b])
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
    # A knob of NaN keeps the rate last in use: the authored one until the knob has moved.
    rate = int(rate)
    nb = (L.size + block - 1) // block
    kv = _knob_curve(knob, nb, block)
    outL, outR = L.copy(), R.copy()
    for bi, (i, j) in enumerate(blocks(L.size, block)):
        if knob is not None and not math.isnan(kv(bi)):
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


def per_block(value, count):
    return np.broadcast_to(np.asarray(value, np.float64), count)


def cycle_clock(lengths, block, n, restart=False):
    # Position in a cycle whose length, one per block, may change with the tempo. A position past the end of a
    # shorter cycle wraps round, or starts over if restart is set.
    clock = np.empty(n, np.int64)
    at = 0
    cuts = [0, *(np.flatnonzero(np.diff(lengths)) + 1).tolist(), lengths.size]
    for a, b in zip(cuts, cuts[1:]):
        i, j = a * block, min(b * block, n)
        length = int(lengths[a])
        if restart:
            at = min(at, length - 1)
        clock[i:j] = (at + np.arange(j - i)) % length
        at = int(clock[j - 1]) + 1
    return clock


def fx_retrigger(L, R, mix, length_sec, feedback, count, gate, release, block=64):
    # length_sec may hold one value per block.
    m = mixof(mix)
    n = L.size
    ln = np.clip(per_block(length_sec, -(-n // block)), 0.1, 8.0)
    fb = clampf(float(feedback), 0.1, 1.0)
    cnt = int(clampf(int(count), 1, 32))
    gt = clampf(float(gate), 0.1, 1.0)
    rel = clampf(float(release), 0.0, 1.0)

    segs = np.maximum((ln * SR).astype(np.int64) // cnt, 1)
    t = cycle_clock(segs * cnt, block, n)
    seg = np.repeat(segs, block)[:n]
    gate_len = (seg * gt).astype(np.int64)
    fade_len = (gate_len * rel).astype(np.int64)
    gtab = np.array([fb ** k for k in range(32)], dtype=np.float32)

    rep = t // seg
    rem = t % seg
    src = np.maximum(np.arange(n) - rep * seg, 0)

    env = gtab[rep]
    tail = (fade_len > 0) & (rem > gate_len - fade_len)
    f = 1.0 - ((rem - gate_len) + fade_len) / np.maximum(fade_len, 1)
    env = np.where(tail, env * np.clip(f, 0.0, 1.0), env)
    env = np.where(rem > gate_len, 0.0, env)

    outL = (1.0 - m) * L + m * L[src] * env
    outR = (1.0 - m) * R + m * R[src] * env
    return outL.astype(np.float32), outR.astype(np.float32)


DEFAULT_GATE_PATTERN = [32, 4] * 8          # the constant at 0x180933e50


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
    # period_sec may hold one value per block.
    m = mixof(mix)
    n = L.size
    a_pct = int(clampf(int(attack), 0, 100))
    h_pct = int(clampf(int(hold), 0, 100))
    r_pct = int(clampf(int(release), 0, 100))

    periods = (np.maximum(per_block(period_sec, -(-n // block)), 0.1) * SR).astype(np.int64)
    t = cycle_clock(periods, block, n, restart=True)
    N = np.repeat(periods, block)[:n]
    A = np.maximum((a_pct * 0.002 * N).astype(np.int64), 1)
    H = (h_pct * 0.003 * N).astype(np.int64)
    Rl = np.maximum((r_pct * 0.005 * N).astype(np.int64), 1)

    g = np.ones(n, dtype=np.float32)
    g = np.where(t < A, 1.0 - t / A, g)
    g = np.where((t >= A) & (t < A + H), 0.0, g)
    seg3 = (t >= A + H) & (t < A + H + Rl)
    g = np.where(seg3, ((t - H) - A) / Rl, g)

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


def fx_excerpt(L, R, piece, wet, dry, flags, pan, freq, q):
    # Mixes piece, taken from elsewhere in the song, over L and R. The sum wraps at 16 bits.
    flags = int(flags)
    kind = {1: "lpf", 2: "hpf"}.get(flags // 1000 % 10)
    if kind:
        piece = [np.trunc(np.clip(x, -32768.0, 32767.0))
                 for x in filter_blocked(*piece, kind, 100.0, lambda b: freq, q, max(L.size, 1))]
    if flags // 100 % 10 == 1:
        wet, dry = clampf(wet, 0.0, 200.0), clampf(dry, 0.0, 200.0)
    else:
        wet, dry = clampf(wet, 0.0, 100.0), clampf(100.0 - wet, 0.0, 100.0)
    p = clampf(pan, 0.0, 1.0)
    if p <= 0.5:
        ll, rl, lr, rr = p + 0.5, 0.5 - p, 0.0, 2.0 * p
    else:
        ll, rl, lr, rr = 2.0 - 2.0 * p, 0.0, p - 0.5, 1.5 - p
    left, right = piece
    mixed = (wet * 0.01 * (ll * left + rl * right) + dry * 0.01 * L,
             wet * 0.01 * (lr * left + rr * right) + dry * 0.01 * R)
    return tuple(((np.trunc(x) + 32768.0) % 65536.0 - 32768.0).astype(np.float32) for x in mixed)


# Pitch & Speed's phase vocoder. Phases are 32-bit fractions of a turn, frequencies the same per sample.
VOC_FRAME = 2048
VOC_HOP = VOC_FRAME // 4
VOC_BINS = VOC_FRAME // 2
VOC_BIN_FREQ = 2 ** 32 // VOC_FRAME
VOC_TURN = 2.0 ** 32 / (2.0 * math.pi)
VOC_SPLIT = int(0.55 * VOC_BIN_FREQ)        # neighbours further apart than this are separate tones
VOC_ESTIMATED_BINS = 100                    # peaks above this bin sit at the bin's own frequency
VOC_INTERPOLATED_BINS = VOC_FRAME * 10000 // SR
VOC_RESET_BINS = VOC_FRAME * 8000 // SR
VOC_ATTACK = int(math.exp(-VOC_HOP / (SR * 0.025)) * 65536.0 + 0.5)
VOC_LAG_COUNT = int(VOC_HOP // 2 / 2.5)
VOC_LAGS = np.array([int((VOC_HOP // 2 - VOC_LAG_COUNT) * (i / VOC_LAG_COUNT) ** 3 + i + 0.5)
                     for i in range(VOC_LAG_COUNT + 1)], np.int64)
VOC_SIN = np.round(255.0 * np.abs(np.sin(np.arange(1024) * np.pi / 1024.0))).astype(np.int64)
VOC_SIN2 = np.round(255.0 * np.sin(np.arange(1024) * np.pi / 1024.0) ** 2).astype(np.int64)


def _wrap32(x):
    return ((x + 2 ** 31) & 0xFFFFFFFF) - 2 ** 31


def _voc_weight(table, phase):
    return table[(phase & 0xFFFFFFFF) >> 22]


def _voc_windows():
    # Each frame supplies the hop around its centre, crossfaded into the next over about 2 ms.
    analysis = np.sin(np.arange(VOC_FRAME) * np.pi / VOC_FRAME)
    t = np.arange(VOC_HOP)
    fade = min(VOC_HOP * 0.5, SR / 459.0)
    x = np.clip((t + 0.5 - (VOC_HOP - fade) * 0.5) / fade, 0.0, 1.0)
    rise = 0.5 - 0.5 * np.cos(x * np.pi)
    fall = 1.0 - rise
    weight = analysis[VOC_BINS + t] * fall + analysis[VOC_BINS - VOC_HOP + t] * rise
    return analysis, rise / weight, fall / weight


VOC_WINDOW, VOC_RISE, VOC_FALL = _voc_windows()


def _voc_regions(mag):
    # The peak each bin belongs to. A peak owns the bins beside it, every other bin stands alone.
    region = np.arange(mag.size)
    peaks = np.flatnonzero((mag[2:-1] > mag[1:-2]) & (mag[2:-1] > mag[3:])) + 2
    region[peaks + 1] = peaks
    taken = peaks[(region[peaks - 1] == peaks - 1) | (mag[peaks - 2] < mag[peaks])]
    region[taken - 1] = taken
    return region


class _Vocoder:
    def __init__(self):
        self.phase = np.zeros((2, VOC_BINS), np.int64)      # how far the output's phase runs ahead of the input's
        self.freq = np.zeros((2, VOC_BINS), np.int64)
        self.mag = np.zeros((2, VOC_BINS), np.int64)
        self.region = np.tile(np.arange(VOC_BINS), (2, 1))
        self.spectrum = np.zeros((2, VOC_BINS), np.complex128)
        self.tail = np.zeros((2, VOC_HOP))

    def _estimate(self, channel, bins, previous, hop_in):
        # A peak's frequency from its neighbours' levels, refined at the bottom by the phase it advanced.
        mag, spectrum = self.mag[channel], self.spectrum[channel]
        skew = np.arctan2(mag[bins + 1] - mag[bins - 1], mag[bins])
        freq = (np.trunc(skew * VOC_TURN).astype(np.int64) >> 9) + bins * VOC_BIN_FREQ
        if hop_in:
            low = bins < 4 * VOC_BINS // VOC_HOP
            advance = np.angle(spectrum[bins] * np.conj(previous[bins])) * VOC_TURN
            excess = _wrap32(freq * hop_in - np.trunc(advance).astype(np.int64))
            refined = freq - np.trunc(excess / hop_in).astype(np.int64)
            freq = np.where(low, np.maximum(refined, 0), freq)
        return freq

    def _split_low_regions(self, region, freq, estimates):
        # Tones closer than a region's width, down where a bin spans several notes.
        start, peak = 0, int(region[0])
        while peak < 12:
            stop = peak + 1
            while stop < VOC_BINS and region[stop] == peak:
                stop += 1
            if start < peak and freq[peak] - estimates[peak - 1] > VOC_SPLIT:
                region[start:peak] = peak - 1
            if peak + 1 < stop and estimates[peak + 1] - freq[peak] > VOC_SPLIT:
                region[peak + 1:stop] = peak + 1
            start = stop
            peak = int(region[stop])

    def _advance(self, amount):
        for phase, freq, region in zip(self.phase, self.freq, self.region):
            step = freq[region]
            split = VOC_BINS // 10
            phase[:split] += step[:split] * amount >> 17
            phase[split:] += (step[split:] >> 17) * amount
            phase[:] = _wrap32(phase)

    def _best_lag(self, count):
        # The time shift that best lines the loudest peaks up with the input, so attacks stay sharp.
        if count < 1:
            return 0
        lags = np.concatenate((-VOC_LAGS[count - 1:0:-1], VOC_LAGS[:count]))
        cost, total = np.zeros(lags.size, np.int64), 0
        for phase, freq, mag, region in zip(self.phase, self.freq, self.mag, self.region):
            peaks = np.unique(region)
            loud = peaks[mag[peaks] > mag.max() // 10][:8]
            shifted = phase[loud][:, None] + freq[loud][:, None] * lags[None, :]
            cost += (_voc_weight(VOC_SIN, shifted) * mag[loud][:, None]).sum(0)
            total += int(mag[loud].sum())
        steps = np.abs(np.arange(1 - count, count))
        cost += _voc_weight(VOC_SIN, -steps * (2 ** 31 // count)) * (total // 3)
        # Ties go to the shorter shift.
        return int(lags[min(range(lags.size), key=lambda i: (cost[i], steps[i], -i))])

    def _align(self, ratio, hop_in, previous_mag, previous_region):
        # Snaps a peak back to the input's phase on an attack or when it is close, and lets it run otherwise.
        stretch = hop_in * ratio / VOC_HOP
        octaves = abs(math.log2(stretch)) if stretch > 0.0 else 0.0
        lag = self._best_lag(min(int(octaves * VOC_LAG_COUNT * 10 + 0.5), VOC_LAG_COUNT) if hop_in else 0)
        semitones = octaves * 12.0
        slack = semitones * 0.85 / 0.2 + 0.15 if stretch > 0.0 and semitones < 0.2 else 1.0
        slack *= VOC_HOP * 0.01 * VOC_HOP / max(hop_in, VOC_HOP) * (2.0 * math.pi / VOC_FRAME)
        limit = min(int(math.pi / slack), VOC_RESET_BINS)
        for ch, (phase, freq, mag, region) in enumerate(zip(self.phase, self.freq, self.mag, self.region)):
            peaks, owner = np.unique(region, return_inverse=True)
            aligned = _wrap32(freq[peaks] * -lag)
            chosen = aligned.copy()
            low = peaks < limit
            p, f, now, base = peaks[low], freq[peaks[low]], phase[peaks[low]], aligned[low]
            level = mag[p]
            before = previous_mag[ch][previous_region[ch][p]]
            shared = np.minimum(level, before)
            sustained = (level < before) | (level * VOC_ATTACK < before * 65536)
            tolerance = _voc_weight(VOC_SIN2, np.maximum(p * int(slack * VOC_TURN), 0x28F5C28)) * level
            off = _wrap32(base - now)
            keep = sustained & (tolerance < _voc_weight(VOC_SIN2, off) * shared)
            # At the very bottom, half a hop earlier or later will also do.
            swing = f * int(hop_in * ratio * 0.5 * 65536.0) >> 16
            later, earlier = _wrap32(off + swing), _wrap32(off - swing)
            later = np.where(np.abs(off) <= np.abs(later), off, later)
            nearest = np.where(np.abs(later) <= np.abs(earlier), later, earlier)
            rescued = ((f < 8 * VOC_BIN_FREQ) & (nearest != off)
                       & (_voc_weight(VOC_SIN2, nearest) * shared <= tolerance))
            chosen[low] = np.where(keep, np.where(rescued, now + nearest, now), base)
            phase[:] = _wrap32(chosen[owner])

    def _lock_stereo(self):
        self.phase[:, 0] = 0
        apart = self.phase[1] - self.phase[0]
        turn = np.exp(1j * apart / VOC_TURN)
        shared = self.phase[0] + np.trunc(np.angle(self.mag[0] + self.mag[1] * turn) * VOC_TURN).astype(np.int64)
        self.phase[:] = np.where(apart == 0, self.phase[0], _wrap32(shared))

    def _shifted_spectrum(self, ch, ratio):
        region = self.region[ch]
        moved = self.spectrum[ch] * np.exp(1j * self.phase[ch] / VOC_TURN)
        shift = self.freq[ch][region] * int((ratio - 1.0) * 131072.0 * VOC_BINS) >> 32
        bins = np.arange(VOC_BINS)
        above = np.flatnonzero(region > VOC_INTERPOLATED_BINS)
        split = int(above[0]) if above.size else VOC_BINS
        out = np.zeros(VOC_BINS + 1, np.complex128)
        target, part = bins[:split] + (shift[:split] >> 16), (shift[:split] & 0xFFFF) / 65536.0
        for at, weight in ((target, 1.0 - part), (target + 1, part)):
            inside = (at >= 0) & (at < VOC_BINS)
            value = (moved[:split] * weight)[inside]
            out[:-1] += np.bincount(at[inside], value.real, VOC_BINS) + 1j * np.bincount(at[inside], value.imag, VOC_BINS)
        at = bins[split:] + (shift[split:] + 0x8000 >> 16)
        inside = (at >= 0) & (at < VOC_BINS)
        out[at[inside]] = moved[split:][inside]
        out[0] = out[0].real
        return out

    def frame(self, samples, ratio, hop_in, first=False):
        # samples is the frame around the current position. Returns the hop that ends there.
        spectrum = np.fft.rfft(np.roll(samples * VOC_WINDOW, -VOC_BINS, axis=1), axis=1)[:, :VOC_BINS]
        previous, previous_mag, previous_region = self.spectrum, self.mag, self.region
        amount = 0 if first else int((VOC_HOP * ratio - hop_in) * 65536.0)
        self._advance(amount)
        self.spectrum = spectrum
        self.mag = (np.abs(spectrum) * (65536.0 / VOC_BINS)).astype(np.int64)
        self.region = np.stack([_voc_regions(mag) for mag in self.mag])
        for ch in (0, 1):
            region, freq = self.region[ch], self.freq[ch]
            peaks = np.unique(region)
            freq[peaks] = peaks * VOC_BIN_FREQ
            low = peaks[(peaks > 0) & (peaks <= VOC_ESTIMATED_BINS)]
            freq[low] = self._estimate(ch, low, previous[ch], hop_in)
            estimates = np.zeros(14, np.int64)
            estimates[1:] = self._estimate(ch, np.arange(1, 14), previous[ch], hop_in)
            self._split_low_regions(region, freq, estimates)
        self._advance(amount)
        if not first:
            self._align(ratio, hop_in, previous_mag, previous_region)
            self._lock_stereo()
        out = np.fft.irfft(np.stack([self._shifted_spectrum(ch, ratio) for ch in (0, 1)]), axis=1)
        block = out[:, -VOC_HOP:] * VOC_RISE + self.tail
        self.tail = out[:, :VOC_HOP] * VOC_FALL
        return block


def _vocode(full_left, full_right, at, n, ratios, speeds):
    # n samples starting at `at`, with a pitch ratio and a speed for every hop.
    count = -(-n // VOC_HOP)
    ratios, speeds = per_block(ratios, count), per_block(speeds, count)
    source = [full[at:] / 32768.0 for full in (full_left, full_right)]
    voc, out, position, owed = _Vocoder(), [], 0, 0

    def around(position):
        window = np.zeros((2, VOC_FRAME))
        for row, x in zip(window, source):
            begin = position - VOC_BINS
            part = x[max(begin, 0):max(begin + VOC_FRAME, 0)]
            row[max(-begin, 0):max(-begin, 0) + part.size] = part
        return window

    voc.frame(around(0), ratios[0], VOC_HOP, first=True)
    for ratio, speed in zip(ratios, speeds):
        hop_in = 0
        if speed > 0.0:
            step = int(65536.0 / speed + 0.5)
            hop_in = max(-(-(VOC_HOP * 65536 - owed) // step), 0)
            owed += hop_in * step - VOC_HOP * 65536
        position += hop_in
        out.append(voc.frame(around(position), ratio, hop_in))
    return np.concatenate(out, axis=1)[:, :n] * 32768.0


def fx_pitch_speed(L, R, mix, semitones, speed, block=512, lookahead=None):
    # mix may hold one value per sample, semitones and speed one per block.
    n = L.size
    if n == 0:
        return L.astype(np.float32), R.astype(np.float32)
    full_left, full_right, at = lookahead or (L, R, 0)
    dry = np.stack((L, R))
    # The engine blends with the dry signal twice, so the wet share is the mix squared.
    m = np.clip(np.asarray(mix, np.float64) / 100.0, 0.0, 1.0) ** 2
    normal_speed = np.all(np.equal(speed, 1.0))
    wet = dry
    if np.any(m) and (np.any(semitones) or not normal_speed):
        wet = _vocode(full_left, full_right, at, n, np.exp2(np.asarray(semitones, np.float64) / 12.0), speed)
    if not normal_speed:
        dry = _vocode(full_left, full_right, at, n, 1.0, speed)
    else:
        # The dry signal is read from the 4-sample boundary before the start, so it lags by up to 3 samples.
        index = np.arange(at - at % 4, at - at % 4 + n)
        dry = np.stack((full_left[index], full_right[index]))
    return tuple(((1.0 - m) * dry + m * wet).astype(np.float32))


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
