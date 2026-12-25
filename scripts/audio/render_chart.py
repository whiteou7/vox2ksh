#!/usr/bin/env python3
import argparse
import bisect
import collections
import itertools
import os
import struct
import subprocess
import sys
from typing import NamedTuple

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, os.pardir, "shared"))
import fx_dsp as FX  # noqa: E402
import vox_parser as vox  # noqa: E402
from game_paths import find_ffmpeg  # noqa: E402

SR = FX.SR

FX_NAMES = {
    1: "Retrigger", 2: "Gate", 3: "Flanger", 4: "TapeStop", 5: "SideChain",
    6: "Wobble", 7: "BitCrusher", 8: "Echo(RetriggerEx)", 9: "PitchShift",
    10: "TapeStopEx", 11: "LowPassFilter", 12: "HighPassFilter",
    13: "PitchSpeed", 14: "Excerpt",
}
TAB_NAMES = {1: "LowPassFilter", 2: "HighPassFilter", 3: "BitCrusher"}

CHIP_SAMPLE_NAMES = {
    1: "big snare (quiet)", 2: "big clap", 3: "short clap", 4: "big snare",
    5: "short snare", 6: "crash", 7: "kick+crash+downlifter", 8: "open hi-hat",
    9: "kick+crash alt", 10: "snare+click", 11: 'female "oh"', 12: 'male "hey"',
    13: 'male "yeah"', 14: "fireworks",
}

# The game holds each knob value for 80 ms and applies it on the next frame.
PEAK_DELAY = 0.081
# The laser EQ and the duck run live, outside the engine's blocks. They're updated every this many samples.
LIVE_BLOCK = 128
# Hit sounds play this many samples after their note. The chart runs behind the song in the game, and events wait for
# the next frame, so these are averages.
SLAM_DELAY = int(0.007 * SR)
CHIP_DELAY = int(0.011 * SR)
# Every effect reads the song 1.2 times louder, clipped to 16 bits.
SOURCE_BOOST = 1.2
# An FX hold with this effect plays the song's _fx.s3v track instead of an effect.
CUSTOM_TRACK_FX = 254
# Laser filters start this many samples early and run as many past the end.
FILTER_MARGIN = 64
# Effect ids whose phase restarts on the beat grid rather than at the note.
GRID_LOCKED = {1}
# Laser point effect column value that selects #TAB PARAM ASSIGN INFO's sweep.
PARAM_SWEEP_EFFECT = 6
# (effect id, parameter) pairs a laser sweeps in whole steps.
WHOLE_SWEEPS = {(1, 1), (8, 1), (2, 2), (7, 2)}
# Pairs whose bounds are seconds, not beats. Wobble's rate (6, 6) becomes a period in seconds.
SECONDS_SWEEPS = {(1, 3), (8, 3), (2, 3), (5, 2), (10, 3), (10, 4), (10, 5)}
# Pairs that move evenly in pitch: Wobble's two frequencies and the filters' cutoff.
EXPONENTIAL_SWEEPS = {(6, 4), (6, 5), (11, 2), (12, 2)}
# The button filters number their swept parameters mix, cutoff, Q. This is where each one sits in the chart's row.
FILTER_SWEEPS = {(11, 2): 3, (11, 3): 4, (12, 3): 4}
# Index of the mix in an FX-button effect's parameters (row minus its id column); 0 unless listed.
MIX_PARAM = {1: 1, 8: 1, 6: 2}
# Laser positions run 0..1; the engine's knob runs 0..127.
KNOB_MAX = 127.0
# Two laser pieces whose slopes differ by less, in knob steps per tick, count as one straight line.
SLOPE_TOLERANCE = KNOB_MAX * 2.0 ** -23
# LaserPoint.audio_mode values; anything else is normal.
AUDIO_INVERTED = 1
AUDIO_OFF = 2


def sample_index(tl, tick):
    # The game converts milliseconds in 32-bit floats and cuts off the fraction.
    return int(np.float32(tl.seconds_at(tick) * 1000.0) * np.float32(44.1))


def parse_fx_pairs(sec):
    rows = []
    for line in sec.get("#FXBUTTON EFFECT INFO", []):
        parts = [p.strip() for p in line.split(",") if p.strip() != ""]
        try:
            rows.append([float(p) for p in parts])
        except ValueError:
            pass
    return [[first if first and first[0] != 0 else None, second if second and second[0] != 0 else None]
            for first, second in zip(rows[0::2], rows[1::2])]


def parse_param_assign(sec):
    out = collections.defaultdict(list)
    for line in sec.get("#TAB PARAM ASSIGN INFO", []):
        parts = [p.strip() for p in line.replace("\t", ",").split(",") if p.strip() != ""]
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if len(vals) >= 4:
            out[int(vals[0])].append((int(vals[1]), vals[2], vals[3]))
    return out


def parse_effects(sec, key):
    out = []
    for line in sec.get(key, []):
        parts = [p.strip() for p in line.split(",") if p.strip() != ""]
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if vals and any(v != 0 for v in vals):
            out.append(vals)
    return out


def parse_auto_tab(sec, tl):
    for line in sec.get("#TRACK AUTO TAB", []):
        fields = line.split()
        if len(fields) < 3:
            continue
        try:
            length, pair_id = int(fields[1]), int(fields[2])
        except ValueError:
            continue
        yield tl.tick_of_position(fields[0]), length, pair_id


class LaserSegment(NamedTuple):
    start_tick: int
    end_tick: int
    start_knob: float
    end_knob: float
    tab_index: int
    curve: int
    chain_tick: int


def knob_position(position, mirror, audio_mode):
    if audio_mode == AUDIO_OFF:
        return 0.0
    position = np.float32(position)
    return float(1 - position if mirror != (audio_mode == AUDIO_INVERTED) else position)


def laser_segments(points, mirror):
    # A segment takes its audio mode from the point it starts at.
    def knob(position, mode):
        return knob_position(position, mirror, mode) * KNOB_MAX
    chains = itertools.accumulate(points, lambda tick, point: point.tick if point.node_type == 1 else tick, initial=0)
    next(chains)
    return [LaserSegment(current.tick, following.tick, knob(current.pos, current.audio_mode),
                knob(following.pos, current.audio_mode),
                current.effect, current.curve_type, chain_tick)
            for current, following, chain_tick in zip(points, points[1:], chains) if current.node_type != 2]


class LaserPiece(NamedTuple):
    # In samples with whole-number knobs, except while the two lasers are being merged: ticks and exact knobs.
    start: int
    stop: int
    start_knob: float
    end_knob: float
    tab_index: int

    @property
    def slope(self):
        return (self.end_knob - self.start_knob) / (self.stop - self.start)

    def cut(self, start, stop):
        return self._replace(start=start, stop=stop, start_knob=self.start_knob + self.slope * (start - self.start),
                             end_knob=self.start_knob + self.slope * (stop - self.start))


def lane_pieces(points, mirror):
    # One laser as straight pieces in ticks. A piece that carries on the one before joins it.
    pieces = []
    for seg in laser_segments(points, mirror):
        piece = LaserPiece(seg.start_tick, seg.end_tick, seg.start_knob, seg.end_knob, seg.tab_index)
        if piece.start == piece.stop:
            continue
        last = pieces[-1] if pieces else None
        if last and last.stop == piece.start and last.tab_index == piece.tab_index \
                and abs(last.end_knob - piece.start_knob) < 1.0 and abs(last.slope - piece.slope) <= SLOPE_TOLERANCE:
            pieces[-1] = last._replace(stop=piece.stop, end_knob=piece.end_knob)
        else:
            pieces.append(piece)
    return pieces


def split_overlaps(pieces, others):
    # The parts of one laser's pieces where it's alone, and the parts where the other laser is live too.
    alone, shared = [], []
    stops = [other.stop for other in others]
    for piece in pieces:
        done = piece.start
        for other in others[bisect.bisect_right(stops, piece.start):]:
            if other.start >= piece.stop:
                break
            start, stop = max(piece.start, other.start), min(piece.stop, other.stop)
            if done < start:
                alone.append(piece.cut(done, start))
            shared.append(piece.cut(start, stop))
            done = stop
        if done < piece.stop:
            alone.append(piece.cut(done, piece.stop))
    return alone, shared


def merged_laser(chart, n):
    # The engine plays one laser: where both are live, the one with the larger knob, with its own effect.
    # They change over at a whole tick, and the left one wins a tie.
    tl = chart.tl
    left, right = (lane_pieces(points, mirror) for points, mirror in zip(chart.laser, (False, True)))
    merged, left_shared = split_overlaps(left, right)
    alone, right_shared = split_overlaps(right, left)
    merged += alone
    for left, right in zip(left_shared, right_shared):
        lead, end_lead = left.start_knob - right.start_knob, left.end_knob - right.end_knob
        if lead * end_lead < 0.0:
            crossing = int(left.start + (left.stop - left.start) * lead / (lead - end_lead))
            first, second = (left, right) if lead > 0.0 else (right, left)
            merged += [first.cut(left.start, crossing), second.cut(crossing, left.stop)]
        else:
            merged.append(right if min(lead, end_lead) < 0.0 else left)
    pieces = sorted(LaserPiece(max(0, sample_index(tl, start)), min(n, sample_index(tl, stop)),
                               int(low + 0.5), int(high + 0.5), tab_index)
                    for start, stop, low, high, tab_index in merged)

    knobs = np.zeros((2, n), np.float32)
    active = np.zeros(n, bool)
    # Whether the lane whose laser started last, the right one on a tie, has its own effect.
    own_effect, newest = np.zeros(n, bool), np.full(n, -1)
    for lane, (points, mirror) in enumerate(zip(chart.laser, (False, True))):
        for seg in laser_segments(points, mirror):
            start, stop = max(0, sample_index(tl, seg.start_tick)), min(n, sample_index(tl, seg.end_tick))
            if stop > start:
                knobs[lane, start:stop] = np.linspace(seg.start_knob, seg.end_knob, stop - start, endpoint=False)
                active[start:stop] = True
                newer = newest[start:stop] <= seg.chain_tick
                newest[start:stop][newer] = seg.chain_tick
                own_effect[start:stop][newer] = seg.tab_index != 0
    return [piece for piece in pieces if piece.start < piece.stop], np.maximum(*knobs), active, own_effect


def tab_runs(pieces):
    runs = []
    for piece in pieces:
        if runs and runs[-1][-1].stop == piece.start and runs[-1][-1].tab_index == piece.tab_index:
            runs[-1].append(piece)
        else:
            runs.append([piece])
    return runs


def piece_at(pieces, positions, closed=True):
    # The first piece that ends at or after each position, or the last piece.
    at = np.searchsorted([piece.stop for piece in pieces], positions, side="left" if closed else "right")
    return np.minimum(at, len(pieces) - 1)


def sweep_levels(pieces, positions, closed=True):
    """Which pieces of a sweep apply at these samples, and the knob there from 0 to 1.

    Block effects use the first piece that ends at or after the sample, so a piece that ends where the span
    starts still decides its first block, and a gap takes the next piece's first value. Pitch & Speed
    (closed=False) wants the piece the sample is in.
    """
    starts, stops, low, high, tabs = np.array(pieces, np.float64).T
    at = piece_at(pieces, positions, closed)
    elapsed = np.maximum(positions - starts[at], 0.0)
    level = (low[at] + (high[at] - low[at]) * elapsed / np.maximum(stops[at] - starts[at], 1.0)) / KNOB_MAX
    live = tabs[at] == PARAM_SWEEP_EFFECT
    if not closed:
        live &= (positions >= starts[at]) & (positions < stops[at])
    return live, level


class Span(NamedTuple):
    start: int
    stop: int
    pair_index: int


def s3v_header_gain(header):
    if header[:4] != b"S3V0":
        return 1.0
    g0, g1 = struct.unpack_from("<hh", header, 0x14)
    return 10.0 ** (((g0 + g1) / 256.0) / 20.0)


def s3p_header_gains(path):
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        data = f.read()
    magic, count = struct.unpack_from("<4sI", data, 0)
    if magic != b"S3P0":
        return []
    offsets = [struct.unpack_from("<II", data, 8 + i * 8)[0] for i in range(count)]
    return [s3v_header_gain(data[offset:offset + 32]) for offset in offsets]


class Sample(NamedTuple):
    name: str
    left: np.ndarray
    right: np.ndarray
    gain: float


def load_sample_bank(path):
    names = []
    def_path = os.path.splitext(path)[0] + ".def"
    if os.path.exists(def_path):
        with open(def_path) as f:
            names = [w[1] for w in map(str.split, f) if len(w) >= 3 and w[0] == "#define"]
    with open(path, "rb") as f:
        data = f.read()
    magic, count = struct.unpack_from("<4sI", data, 0)
    if magic != b"S3P0":
        raise SystemExit("%s is not an S3P0 container" % path)
    out = []
    for i in range(count):
        offset, size = struct.unpack_from("<II", data, 8 + i * 8)
        blob = data[offset:offset + size]
        hmagic, hsize = struct.unpack_from("<4sI", blob, 0)
        payload = blob[hsize:] if hmagic == b"S3V0" else blob
        left, right = decode_audio(blob=payload, what="SE sample %d of %s" % (i, os.path.basename(path)))
        name = names[i] if i < len(names) else "idx%02d" % i
        out.append(Sample(name, left, right, s3v_header_gain(blob[:32])))
    return out


def mix_sample_into(left, right, position, sample, gain, cut_at=None):
    n = min(sample.left.size, left.size - position)
    if cut_at is not None:
        n = min(n, max(0, cut_at - position))
    if n <= 0:
        return
    left[position:position + n] += sample.left[:n] * gain
    right[position:position + n] += sample.right[:n] * gain


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def decode_audio(src=None, blob=None, what="audio"):
    ff = find_ffmpeg()
    if not ff:
        raise SystemExit("ffmpeg not found - needed to decode the %s (ASF/WMA)" % what)
    r = subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error",
         "-i", src if blob is None else "pipe:0",
         "-f", "s16le", "-ar", str(SR), "-ac", "2", "pipe:1"],
        input=blob, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=_NO_WINDOW)
    if r.returncode != 0:
        raise SystemExit("ffmpeg failed to decode the %s:\n%s"
                         % (what, r.stderr.decode("utf8", "replace").strip()))
    d = np.frombuffer(r.stdout, dtype="<i2").astype(np.float32).reshape(-1, 2)
    return d[:, 0].copy(), d[:, 1].copy()


def encode_pcm(frames, out, sr, quality=6):
    ff = find_ffmpeg()
    if not ff:
        raise SystemExit("ffmpeg not found - needed to encode %s. Write a .wav "
                         "instead, or put ffmpeg on PATH" % os.path.basename(out))
    cmd = [ff, "-hide_banner", "-loglevel", "error",
           "-f", "s16le", "-ar", str(sr), "-ac", "2", "-i", "pipe:0"]
    if os.path.splitext(out)[1].lower() == ".ogg":
        cmd += ["-c:a", "libvorbis", "-q:a", str(quality)]
    cmd += ["-y", out]
    try:
        subprocess.run(cmd, input=frames.tobytes(), check=True, creationflags=_NO_WINDOW)
    except subprocess.CalledProcessError:
        raise SystemExit("ffmpeg failed to encode %s (is libvorbis available in "
                         "this build?). Write a .wav instead." % os.path.basename(out))
    return out


def write_audio(path, left, right, sr, quality=6):
    if os.path.splitext(path)[1].lower() == ".wav":
        FX.write_wav(path, left, right, sr)
        return path
    return encode_pcm(FX.writeback(left, right), path, sr, quality)


class Render:
    def __init__(self, args, chart, left, right, custom_track=None):
        self.args = args
        self.chart = chart
        self.sec = chart.sec
        self.tl = chart.tl
        self.left, self.right = left, right
        self.n = left.size
        self.boosted = np.trunc(np.clip(np.stack((left, right)) * SOURCE_BOOST, -32768.0, 32767.0))
        self.custom_track = custom_track
        self.fxdefs = parse_fx_pairs(self.sec)
        self.tabdefs = parse_effects(self.sec, "#TAB EFFECT INFO")
        self.applied = collections.Counter()
        self.skipped = collections.Counter()
        self.snapped = collections.Counter()
        self.flanger_counter = 0
        tl = self.tl
        self.tempo_samples = np.array([sample_index(tl, tick) for tick, _bpm in tl.bpm_pts])
        self.tempo_beats = np.array([60.0 / bpm for _tick, bpm in tl.bpm_pts])
        self.meter_samples = np.array([sample_index(tl, tl.measure_start_tick(m)) for m, _num, _den in tl.beats])

    def quantize(self, rendered):
        if self.args.no_stage_clip:
            return rendered
        return np.trunc(np.clip(rendered, -32768.0, 32767.0))

    # -- tempo ------------------------------------------------------------

    def beat_seconds(self, samples):
        return self.tempo_beats[np.maximum(np.searchsorted(self.tempo_samples, samples, "right") - 1, 0)]

    def meter_numerator(self, sample):
        return self.tl.beats[max(int(np.searchsorted(self.meter_samples, sample, "right")) - 1, 0)][1]

    def lead_samples(self, effect, start):
        # How far before the note an effect's own clock starts.
        effect_id = int(effect[0])
        beat = int(self.beat_seconds(start) * SR)
        if effect_id == 8 and len(effect) > 7:
            return int(beat * effect[7])
        if self.args.no_grid_snap or effect_id not in GRID_LOCKED or len(effect) <= 3:
            return 0
        period = beat * float(effect[3])
        measure = beat * self.meter_numerator(start)
        if measure <= 0 or int(period) <= 0:
            return 0
        origin = max(marks[marks <= start].max(initial=0) for marks in (self.tempo_samples, self.meter_samples))
        offset = (start - origin) % measure % int(period)
        return 0 if offset > period - 512 else int(offset)

    # -- effects ----------------------------------------------------------

    def apply_button_effect(self, left, right, effect, start, first, lookahead, out):
        # Runs one effect from sample `first`; the note itself starts at `start`. A parameter given as an
        # array holds one value per block.
        args, block = self.args, self.args.block
        effect_id = int(effect[0])
        params = list(effect[1:])
        mix_param = MIX_PARAM.get(effect_id, 0)
        if mix_param < len(params):
            params[mix_param] = params[mix_param] * args.mix_scale
        # shortcut: only Gate, Flanger and Wobble follow a tempo change inside the note, extend if another needs it.
        beat = self.beat_seconds(start)
        beats = self.beat_seconds(np.maximum(first + np.arange(-(-left.size // block)) * block, start))
        resonance = dict(res_scale=args.filter_resonance_scale, res_max_db=args.filter_max_resonance)

        if effect_id in (1, 8):
            count, mix, length, feedback, gate, release = params[:6]
            return FX.fx_retrigger(left, right, mix, length * beat, feedback, int(count), gate, release,
                                   block=block)
        if effect_id == 2:
            mix, steps, length = params[:3]
            return FX.fx_gate(left, right, mix, int(steps), length * beats, block=block)
        if effect_id == 3:
            mix, delay_ms, measures, depth, stages = params[:5]
            end = []
            rendered = FX.fx_flanger(left, right, mix, delay_ms, measures / (self.meter_numerator(start) * beats),
                                     depth, stages, block=block, counter=self.flanger_counter,
                                     lookahead=lookahead, end=end)
            self.flanger_counter = end[0]
            return rendered
        if effect_id == 4:
            return FX.fx_tapestop(left, right, *params[:3], block=block)
        if effect_id == 5:
            mix, length, attack, hold, release = params[:5]
            return FX.fx_sidechain(left, right, mix, length * beat, int(attack), int(hold), int(release),
                                   block=block)
        if effect_id == 6:
            filter_type, wave_type, mix, freq_a, freq_b, rate, q = params[:7]
            rate = float(rate)
            period = rate * beats if args.wobble_legacy_period else beats / max(rate, 1e-6)
            return FX.fx_wobble(left, right, mix, int(filter_type), int(wave_type), freq_a, freq_b, period, q,
                                block=block)
        if effect_id == 7:
            return FX.fx_bitcrush(left, right, params[0], int(params[1]), block=block)
        if effect_id == 9 and not args.no_pitchshift:
            restarts = ()
            if np.ndim(params[1]):
                restarts = {(piece.stop - first) // block + 1 for piece in self.laser_pieces
                            if first <= piece.stop < first + left.size}
            return FX.fx_pitchshift(left, right, params[0], params[1], block=block, lookahead=lookahead,
                                    restarts=restarts)
        if effect_id == 10 and not args.no_tapestop_ex:
            mix, speed, *lengths = params[:5]
            return FX.fx_tapestop_ex(left, right, mix, speed, *(length * beat for length in lengths), block=block,
                                     lookahead=lookahead)
        if effect_id == 11:
            return FX.fx_laser_lpf(left, right, *params[:4], block=block, **resonance)
        if effect_id == 12:
            return FX.fx_laser_hpf(left, right, *params[:4], block=block, **resonance)
        if effect_id == 13 and not args.no_pitch_speed:
            return FX.fx_pitch_speed(left, right, *params[:3], block=block, lookahead=lookahead)
        if effect_id == 14:
            wet, dry, flags, position, pan, freq, q = params[:7]
            backwards = int(flags) // 10 % 10 == 1
            index = self._excerpt_start(int(flags) % 10, position, start) \
                + np.arange(left.size) * (-1 if backwards else 1)
            inside = (index >= 0) & (index < self.n)
            piece = [np.where(inside, full[np.clip(index, 0, self.n - 1)], 0.0) for full in lookahead[:2]]
            return FX.fx_excerpt(*out[:, first:first + left.size], piece, wet, dry, flags, pan, freq, q)
        return None

    def _excerpt_start(self, unit, position, start):
        if position < 0.0:
            return start
        if unit == 0:
            measure = max(int(position) - 1, 0)
            tick = self.tl.measure_start_tick(measure) + position % 1.0 * self.tl.measure_length(measure)
            return int(self.tl.seconds_at(tick) * SR)
        return int(position * SR) if unit == 1 else 0

    def apply_laser_effect(self, left, right, effect, knob):
        args = self.args
        effect_id = int(effect[0])
        params = list(effect[1:])
        params[0] *= args.mix_scale
        resonance = dict(res_scale=args.filter_resonance_scale, res_max_db=args.filter_max_resonance)
        if effect_id == 1:
            return FX.fx_laser_lpf(left, right, *params[:4], knob=knob, block=args.block, **resonance)
        if effect_id == 2:
            return FX.fx_laser_hpf(left, right, *params[:4], knob=knob, block=args.block, **resonance)
        if effect_id == 3:
            return FX.fx_laser_bitcrush(left, right, *params[:2], knob=knob, block=args.block)
        return None

    # -- stages -----------------------------------------------------------

    def _block_range(self, effect, start, stop, swept):
        """Where an effect starts running, where its output starts being kept, and where it ends.

        Effects run in whole blocks, so most carry on past the note's end.
        """
        block, effect_id = self.args.block, int(effect[0])
        if effect_id in (13, 14):
            return start, start, stop
        if effect_id in (11, 12):
            # The filters' first block only settles them.
            first = start if swept else max(0, start - FILTER_MARGIN)
            count = -(-(stop - start) // block) if swept else -(-(stop - start + 2 * FILTER_MARGIN) // block) + 1
            return first, min(first + block, self.n), min(first + count * block, self.n)
        # An early start keeps only the blocks that begin inside the note.
        first = max(0, start - self.lead_samples(effect, start))
        kept = first - (first - start) // block * block
        if swept and effect_id == 7:
            kept += block
        return first, min(kept, self.n), min(first - (first - stop) // block * block, self.n)

    def _sweep_pieces(self, span):
        # The lasers over a span, cut to it, if one of them has C4 = 6.
        if self.args.no_param_assign_sweep:
            return None
        cut = []
        for piece in self.laser_pieces:
            known = piece.tab_index <= len(self.tabdefs) or piece.tab_index == PARAM_SWEEP_EFFECT
            if piece.start >= span.stop or piece.stop < span.start or not known:
                continue
            start, stop = max(span.start, piece.start), min(span.stop, piece.stop)
            cut.append(LaserPiece(start, stop, piece.start_knob + int(piece.slope * (start - piece.start)),
                                  piece.start_knob + int(piece.slope * (stop - piece.start)), piece.tab_index))
        return cut if any(piece.tab_index == PARAM_SWEEP_EFFECT for piece in cut) else None

    def render_spans(self, out, spans, label, sweep=False, swept_only=False):
        # A pair's first effect reads the boosted song, its second the buffer so far.
        for span in spans:
            if not 0 <= span.pair_index < len(self.fxdefs):
                continue
            pieces = self._sweep_pieces(span) if sweep else None
            if swept_only and pieces is None:
                continue
            # A swept pair runs over the lasers' stretch of the hold, not the whole hold.
            start, stop = (pieces[0].start, pieces[-1].stop) if pieces else (span.start, span.stop)
            if stop - start < self.args.block:
                continue
            assigns = self.param_assigns.get(span.pair_index, [])
            for slot, effect in enumerate(self.fxdefs[span.pair_index]):
                if effect is None:
                    continue
                first, kept, last = self._block_range(effect, start, stop, pieces is not None)
                source = self.boosted if slot == 0 else out
                run = (*source[:, first:last], effect, start, first, (*source, first), out)
                assignment = assigns[slot] if pieces and slot < len(assigns) else (0, 0.0, 0.0)
                if 0 < assignment[0] < len(effect):
                    rendered = self._render_swept(*run, pieces, *assignment)
                else:
                    rendered = self.apply_button_effect(*run)
                name = FX_NAMES.get(int(effect[0]), "?")
                if rendered is None:
                    self.skipped[name] += 1
                    continue
                out[:, kept:last] = self.quantize(np.stack(rendered)[:, kept - first:])
                key = "%s (%s)" % (name, label)
                self.applied[key] += 1
                if first < start and int(effect[0]) in GRID_LOCKED:
                    self.snapped[key] += 1

    def _render_swept(self, left, right, effect, start, first, lookahead, out, pieces, param_index, low, high):
        # The laser sets one parameter, read at the first sample of each block.
        block, effect_id = self.args.block, int(effect[0])
        # Pitch & Speed reads its mix at every sample.
        every = 1 if effect_id == 13 and param_index == 1 else block
        live, level = sweep_levels(pieces, np.arange(first, first + left.size, every), closed=effect_id != 13)
        sweep = effect_id, param_index
        param_index = FILTER_SWEEPS.get(sweep, param_index)
        if effect_id == 11:
            level = 1.0 - level
            # shortcut: the low pass starts on its other cutoff only if a C4 = 6 laser covers the whole span.
            if live.all():
                effect = [*effect[:3], effect[2], *effect[4:]]
        beat = self.beat_seconds(start)

        def swept_value(level):
            if sweep in EXPONENTIAL_SWEEPS and min(low, high) > 0.0:
                return low * (high / low) ** level
            value = low + (high - low) * level
            if sweep in SECONDS_SWEEPS:
                return value / beat
            if sweep == (6, 6):
                return beat / np.maximum(value, 1e-6)
            return np.floor(value + 0.5) if sweep in WHOLE_SWEEPS else value

        values = np.where(live, swept_value(level), effect[param_index])
        counter = self.flanger_counter

        def render(value, a=0, b=None):
            self.flanger_counter = counter
            fixed = list(effect)
            fixed[param_index] = value
            return self.apply_button_effect(left[a:b], right[a:b], fixed, start, first + a,
                                            (*lookahead[:2], first + a), out)

        if (effect_id == 3 and param_index < 5) or (effect_id == 9 and param_index == 2) \
                or effect_id == 13:
            return render(values)

        if param_index == 1 + MIX_PARAM.get(effect_id, 0):
            weight = np.clip(np.repeat(values, block)[:left.size] / 100.0, 0.0, 1.0)
            dry, wet = render(0.0), render(100.0)
            if dry is None or wet is None:
                return None
            return tuple(d + weight * (w - d) for d, w in zip(dry, wet))

        if effect_id in (1, 8) and param_index == 1:
            # A new repeat count restarts the effect.
            cuts = [0, *(np.flatnonzero(np.diff(values)) + 1), values.size]
            parts = [render(values[a], a * block, b * block) for a, b in zip(cuts, cuts[1:])]
            return tuple(np.concatenate(channel) for channel in zip(*parts))

        # Each block comes from a render of the whole span at that block's value, so the effect's own clock runs on.
        # shortcut: values snap to 64 steps to bound the renders; raise it if a slow sweep is heard stepping.
        if sweep not in WHOLE_SWEEPS:
            values = np.where(live, swept_value(np.round(level * 64.0) / 64.0), effect[param_index])
        per_sample = np.repeat(values, block)[:left.size]
        result = np.empty((2, left.size), np.float32)
        for value in np.unique(values):
            rendered = render(value)
            if rendered is None:
                return None
            chosen = per_sample == value
            result[0][chosen], result[1][chosen] = rendered[0][chosen], rendered[1][chosen]
        return result

    def apply_tab_runs(self, out, spans=None):
        # Lasers with a filter or Bit Crusher; given spans, only the ones that touch them. All read the buffer as it was.
        block = self.args.block
        source = out.copy()
        pieces = self.laser_pieces if spans is None else [
            piece for piece in self.laser_pieces
            if any(piece.start < span.stop and piece.stop >= span.start for span in spans)]
        for run in tab_runs(pieces):
            start, stop, tab_index = run[0].start, run[-1].stop, run[0].tab_index
            if not 1 <= tab_index < PARAM_SWEEP_EFFECT or tab_index > len(self.tabdefs) or stop - start < block:
                continue
            effect = self.tabdefs[tab_index - 1]
            # Bit Crusher skips the run's first block, the filters only use it to settle.
            if int(effect[0]) == 3:
                first = kept = start + block
                last = first - (start - stop) // block * block
            else:
                first = max(0, start - FILTER_MARGIN)
                kept = first + block
                last = kept - (start - stop - 2 * FILTER_MARGIN) // block * block
            # The knob keeps moving past the run's end, to the end of the last block.
            positions = np.arange(first, last, block)
            knob = np.clip(sweep_levels(run, positions)[1], 0.0, 1.0) * KNOB_MAX
            if int(effect[0]) == 3:
                resting = np.array([piece.start_knob == piece.end_knob == 0 for piece in run])
                knob[resting[piece_at(run, positions)]] = np.nan
            rendered = self.apply_laser_effect(*source[:, first:last], effect, knob)
            name = TAB_NAMES.get(int(effect[0]), "?")
            if rendered is None:
                self.skipped[name] += 1
                continue
            out[:, kept:last] = self.quantize(np.stack(rendered)[:, kept - first:])
            if spans is None:
                self.applied["%s (laser)" % name] += 1

    def _hold_spans(self, notes):
        spans = [Span(max(0, sample_index(self.tl, note.tick)),
                      min(self.n, sample_index(self.tl, note.tick + note.length)), note.c2 - 2)
                 for note in notes if note.length > 0]
        return [span for span in spans if span.stop > span.start]

    def _copy_custom_track(self, out, spans):
        for span in spans:
            if span.pair_index == CUSTOM_TRACK_FX - 2 and self.custom_track is not None:
                track = self.custom_track[:, span.start:span.stop]
                out[:, span.start:span.start + track.shape[1]] = track

    def render_music(self):
        # Like the engine: render the song once per combination of held button and laser, then switch between
        # them. The order matters, because one flanger LFO runs through every render.
        args = self.args
        held = [[] if args.no_fx else self._hold_spans(notes) for notes in self.chart.fx]
        plain, with_laser = [], []
        for label, spans in zip(("FX-L", "FX-R"), held):
            out = self.boosted.copy()
            self.render_spans(out, spans, label)
            self._copy_custom_track(out, spans)
            plain.append(out)
            out = out.copy()
            self.render_spans(out, spans, label + " sweep", sweep=True, swept_only=True)
            self.apply_tab_runs(out, spans)
            self._copy_custom_track(out, spans)
            with_laser.append(out)

        laser = self.boosted.copy()
        self.apply_tab_runs(laser)
        auto = [] if args.no_auto_tab else [
            Span(max(0, sample_index(self.tl, tick)), min(self.n, sample_index(self.tl, tick + length)), pair_id - 2)
            for tick, length, pair_id in parse_auto_tab(self.sec, self.tl)]
        if auto:
            out = self.boosted.copy()
            self.render_spans(out, auto, "AUTO TAB", sweep=True)
            self.apply_tab_runs(out, auto)
            for span in auto:
                for target in (laser, *with_laser):
                    target[:, span.start:span.stop] = out[:, span.start:span.stop]

        # The button pressed last is heard, FX-R if both went down together.
        pressed = np.full((2, self.n), -1, np.int32)
        for lane, spans in enumerate(held):
            pressed_at = released_at = -1
            for span in spans:
                # Holds that touch count as one press.
                if span.start != released_at:
                    pressed_at = span.start
                pressed[lane, span.start:span.stop] = pressed_at
                released_at = span.stop
        heard = np.where(pressed.max(0) < 0, 0, np.where(pressed[1] >= pressed[0], 2, 1))
        heard += 3 * self.laser_active
        for index, version in enumerate((*plain, laser, *with_laser), 1):
            chosen = heard == index
            self.left[chosen], self.right[chosen] = version[0][chosen], version[1][chosen]

    def paramq_knob(self):
        # Knob values wait in a queue. A laser with its own effect silences the EQ at once, and empties the
        # queue when it gets to the front, taking the values queued behind it.
        args = self.args
        delay = int(round(args.peak_delay * SR))
        live = self.laser_active.copy()
        silent = np.zeros(self.n, bool)
        edges = np.flatnonzero(np.diff(self.own_effect, prepend=False, append=False)).reshape(-1, 2)
        for start, stop in [] if args.peak_always else edges.tolist():
            silent[start:stop] = True
            ahead = np.flatnonzero(live[max(0, start - delay):start])
            emptied = max(0, start - delay) + int(ahead[-1]) + delay if ahead.size else stop
            live[start:max(stop, emptied)] = False
        knob = np.concatenate([np.zeros(delay, np.float32), self.laser_knob * live])[:self.n]
        knob[silent] = 0.0
        return knob

    def apply_music_duck(self, knob):
        args = self.args
        per_block = self.knob_per_block(knob).astype(np.int32)
        step = np.inf if args.duck_rate is None else args.duck_rate * LIVE_BLOCK / float(SR)
        gains = np.empty(per_block.size, np.float64)
        gain = 1.0
        for i, knob_value in enumerate(per_block):
            if not (args.duck_hold and knob_value < FX.PEAK_KNOB_DEADZONE):
                target = FX.peak_duck_target(knob_value)
                gain += max(-step, min(step, target - gain))
            gains[i] = gain
        envelope = np.repeat(gains, LIVE_BLOCK)[:self.n].astype(np.float32)
        self.left *= envelope
        self.right *= envelope

    def knob_per_block(self, knob):
        # Read mid-block, so holding the value for a block adds no lag to the delay.
        return knob[np.minimum(np.arange(0, self.n, LIVE_BLOCK) + LIVE_BLOCK // 2, self.n - 1)]

    def _print_paramq_activity(self, knob_per_block):
        active = int((knob_per_block >= FX.PEAK_KNOB_DEADZONE).sum())
        print("device ParamEq: active in %d/%d blocks (%.1f s), peak knob %d\n"
              % (active, knob_per_block.size, active * LIVE_BLOCK / float(SR), int(knob_per_block.max())))

    def apply_device_paramq(self, knob_per_block):
        args = self.args
        self.left[:], self.right[:] = FX.fx_laser_peak(
            self.left, self.right, block=LIVE_BLOCK, knob_per_block=knob_per_block,
            gain_scale=args.peak_gain_scale, max_gain_db=args.peak_max_gain)
        # Its output is clipped at full scale, so the duck lowers music that has already clipped.
        for channel in (self.left, self.right):
            np.clip(channel, -32768.0, 32767.0, out=channel)

    def mix_layered_se(self, folder):
        args, tl, n = self.args, self.tl, self.n
        bank_dir = args.se_bank_dir or os.path.join(os.path.dirname(os.path.dirname(folder)), "sound", "ver5")
        s3p = os.path.join(bank_dir, "general_sampler.s3p")
        if not os.path.exists(s3p):
            print("note: %s not found, skipping layered SE" % s3p)
            return
        bank = load_sample_bank(s3p)
        vgains = s3p_header_gains(os.path.join(os.path.dirname(s3p), "virtical_shot.s3p"))
        if args.slam_gain is not None:
            slam_level = args.slam_gain
        elif args.slam_index < len(vgains):
            slam_level = vgains[args.slam_index] * args.se_trim
        else:
            slam_level = bank[args.slam_index].gain * args.se_trim

        def chip_level(idx):
            return args.se_gain if args.se_gain is not None else bank[idx].gain * args.se_trim

        def play(onsets, sample, level):
            # One voice per sample: a re-trigger cuts the previous one off.
            for k, onset in enumerate(onsets):
                cut_at = onsets[k + 1] if not args.se_polyphonic and k + 1 < len(onsets) else None
                mix_sample_into(self.left, self.right, onset, sample, level, cut_at)

        slam_onsets = []
        for points in self.chart.laser:
            slam_onsets += [sample_index(tl, before.tick) + SLAM_DELAY for before, after in zip(points, points[1:])
                            if before.tick == after.tick and abs(before.pos - after.pos) > 1e-6
                            and before.node_type != 2]
        slam_onsets = sorted({o for o in slam_onsets if 0 <= o < n})
        play(slam_onsets, bank[args.slam_index], slam_level)
        counts = collections.Counter({"laser slam @ %.4f" % slam_level: len(slam_onsets)})

        chips = collections.defaultdict(list)
        for label, notes in (("FX-L", self.chart.fx[0]), ("FX-R", self.chart.fx[1])):
            for note in notes:
                idx = note.c2
                if note.length != 0 or not (1 <= idx <= 14) or idx >= len(bank):
                    continue
                onset = sample_index(tl, note.tick) + CHIP_DELAY
                if 0 <= onset < n:
                    chips[idx].append(onset)
                    counts["FX chip %d %s (%s) @ %.4f"
                           % (idx, CHIP_SAMPLE_NAMES.get(idx, "?"), label, chip_level(idx))] += 1
        for idx, onsets in chips.items():
            play(sorted(set(onsets)), bank[idx], chip_level(idx))

        print("layered SE:")
        for k in sorted(counts):
            print("  %-40s x%d" % (k, counts[k]))
        print()

    def apply_chain(self, folder):
        args = self.args
        self.param_assigns = parse_param_assign(self.sec)
        self.laser_pieces, self.laser_knob, self.laser_active, self.own_effect = merged_laser(self.chart, self.n)
        if args.no_laser:
            self.laser_pieces, self.laser_active = [], np.zeros(self.n, bool)
        self.applied["PeakFilter (laser)"] = sum(run[0].tab_index == 0 for run in tab_runs(self.laser_pieces))
        self.render_music()

        # EQ slot 0 sits on the music path, upstream of the duck and the SE voices.
        knob_per_block = None
        if not (args.no_laser or args.no_peak):
            knob = self.paramq_knob()
            knob_per_block = self.knob_per_block(knob)
            self._print_paramq_activity(knob_per_block)
            if not args.peak_post_se:
                self.apply_device_paramq(knob_per_block)
                knob_per_block = None
            if not args.no_duck:
                self.apply_music_duck(knob)

        if not args.no_se:
            self.mix_layered_se(folder)
        if knob_per_block is not None:
            self.apply_device_paramq(knob_per_block)

        if args.master_gain != 1.0:
            self.left *= args.master_gain
            self.right *= args.master_gain

    def print_summary(self):
        if self.snapped:
            print("grid-locked (phase started before the note):")
            for k in sorted(self.snapped):
                print("  %-34s x%d" % (k, self.snapped[k]))
        print("applied:")
        for k in sorted(self.applied):
            print("  %-34s x%d" % (k, self.applied[k]))
        if self.skipped:
            print("skipped (not implemented):")
            for k in sorted(self.skipped):
                print("  %-34s x%d" % (k, self.skipped[k]))


def build_arg_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="e.g. data/music/2229_kamui_tjhangneil")
    ap.add_argument("-d", "--difficulty", default=None,
                    help="chart suffix: 1n 2a 3e 4i 5m (default: hardest present)")
    ap.add_argument("-a", "--audio", default=None,
                    help="path to the .s3v to render (default: <folder>/<song>.s3v). "
                         "Set this when the chart came from an update that didn't "
                         "reship its (unchanged) audio - see HANDOFF.md item 1")
    ap.add_argument("-o", "--output", default=None,
                    help="output file; the extension picks the container "
                         "(default <song>_fx.ogg). Use a .wav name for a "
                         "lossless render - e.g. when scoring against the "
                         "capture with spectral_metric.py")
    ap.add_argument("--ogg-quality", type=float, default=6,
                    help="libvorbis -q:a for .ogg output, -1..10 (default 6, "
                         "~192 kbps). Ignored for .wav")
    ap.add_argument("-b", "--block", type=int, default=512,
                    help="per-block coefficient/LFO update size in frames "
                         "(the engine uses the audio callback size; 512 measured "
                         "closest against a capture)")
    ap.add_argument("--no-grid-snap", action="store_true",
                    help="diagnostic: start grid-locked effects at the note "
                         "instead of at the previous grid boundary. The engine "
                         "snaps (FUN_18062e310), so this is the wrong model - it "
                         "exists to A/B the difference. See audio_engine.md 5.2")
    ap.add_argument("--wobble-legacy-period", action="store_true",
                    help="diagnostic: treat Wobble's C6 as a period in beats "
                         "rather than a rate in cycles per beat. The wrapper "
                         "takes its reciprocal, so this is the wrong model - it "
                         "exists to A/B the difference")
    ap.add_argument("--no-param-assign-sweep", action="store_true",
                    help="skip #TAB PARAM ASSIGN INFO's laser-driven parameter "
                         "sweep on #TRACK AUTO TAB spans (a C4=6 laser drives "
                         "one parameter of the borrowed effect). On by default: "
                         "+0.698 dB mean over 16 charts, 5 improved/3 worsened/8 "
                         "unaffected (audio_engine.md 9.5)")
    ap.add_argument("--no-tapestop-ex", action="store_true",
                    help="diagnostic: leave Tape Stop Ex (.vox id 10) notes dry, "
                         "which is what this renderer did before 4.6b was "
                         "transcribed. Exists to A/B the implementation")
    ap.add_argument("--no-pitchshift", action="store_true",
                    help="diagnostic: leave Pitch Shift (.vox id 9) notes dry, "
                         "which is what this renderer did before 4.10 was "
                         "transcribed. Exists to A/B the implementation")
    ap.add_argument("--no-pitch-speed", action="store_true",
                    help="diagnostic: leave composite kind 14 (.vox id 13) "
                         "notes dry, which is what this renderer did before "
                         "4.11 was transcribed. Exists to A/B the implementation")
    ap.add_argument("--no-auto-tab", action="store_true",
                    help="skip #TRACK AUTO TAB spans, where a laser borrows an "
                         "FX-button effect pair (33.8%% of charts use this). "
                         "Applying them is worth +1.07 dB over these spans and "
                         "helped on 11 of 11 charts measured, so it is on by "
                         "default")
    ap.add_argument("--no-fx", action="store_true", help="skip FX-button effects")
    ap.add_argument("--no-laser", action="store_true", help="skip laser effects")
    ap.add_argument("--dry", default=None,
                    help="also write the untouched decode here; the extension "
                         "picks the container, same as --output")
    ap.add_argument("--no-se", action="store_true",
                    help="skip the layered hit sounds (laser slams / FX chips)")
    ap.add_argument("--se-bank-dir", default=None,
                    help="directory holding general_sampler.s3p and virtical_shot.s3p "
                         "(default: <folder>/../../sound/ver5, i.e. resolved relative "
                         "to the chart the same way the game install lays it out). Set "
                         "this when `folder` comes from an update that does not carry "
                         "the sample bank itself")
    ap.add_argument("--se-gain", type=float, default=None,
                    help="override the level for FX chip samples. By default each "
                         "sample uses the gain in its own S3V0 header (-13.00 dB "
                         "-> 0.2239 for general_sampler[2..13]) times --se-trim")
    ap.add_argument("--se-trim", type=float, default=1.0,
                    help="multiplier on every gain read from the sample files "
                         "(default %(default)g, the level the current game plays; recordings "
                         "of older versions sit nearer 1.3, see specs/audio_engine.md 6.1.4)")
    ap.add_argument("--peak-delay", type=float, default=PEAK_DELAY,
                    help="seconds the knob value lags before it reaches the device "
                         "ParamEq (default %g: the engine's 80 ms queue, then the next frame)"
                         % PEAK_DELAY)
    ap.add_argument("--duck-rate", type=float, default=None,
                    help="diagnostic: chase the music-voice duck at this many gain "
                         "units per second instead of applying it instantly (the old "
                         "model used %g, the voice's fade rate)" % FX.PEAK_DUCK_RAMP)
    ap.add_argument("--peak-always", action="store_true",
                    help="diagnostic: run the device ParamEq during every laser, "
                         "not only C4 = 0 ones")
    ap.add_argument("--peak-post-se", action="store_true",
                    help="diagnostic: run the device ParamEq after the layered SE are "
                         "mixed in. Measurably wrong - EQ slot 0 sits on the music "
                         "path, upstream of where the SE voices join")
    ap.add_argument("--duck-hold", action="store_true",
                    help="diagnostic: freeze the music-voice duck target while no "
                         "laser is on the queue, instead of letting it return to "
                         "unity. FUN_1805c7a00 only runs when GameAudio::Update "
                         "case 3 pops an entry, so between lasers the engine may "
                         "never re-target")
    ap.add_argument("--no-duck", action="store_true",
                    help="skip the music-voice gain the game applies alongside the "
                         "default laser EQ")
    ap.add_argument("--mix-scale", type=float, default=1.0,
                    help="diagnostic: multiply every effect's wet/dry mix parameter")
    ap.add_argument("--no-stage-clip", action="store_true",
                    help="keep full float precision between effect stages instead of "
                         "round-tripping through int16 as the engine does")
    ap.add_argument("--no-peak", action="store_true",
                    help="skip the default (C4=0) laser peak filter")
    ap.add_argument("--peak-gain-scale", type=float, default=1.0,
                    help="NOT authentic - multiplies the default laser EQ's resonant "
                         "boost (default %(default)g; the transcribed engine value is "
                         "1.0, up to +15 dB - pass --peak-gain-scale 1.0 for that). The "
                         "default peak filter can produce a loud, distracting 'whoosh' "
                         "at some knob positions; this tames it for listening comfort. "
                         "Everything in specs/audio_engine.md §7.1/§9 was measured at "
                         "1.0 - see that section's 'deliberate deviation' note")
    ap.add_argument("--peak-max-gain", type=float, default=15,
                    help="NOT authentic - hard ceiling in dB on the default laser EQ's "
                         "boost (default %(default)g dB; the transcribed engine is "
                         "unclamped up to +15 dB - pass --peak-max-gain 15 to disable "
                         "the cap in practice). Applied after --peak-gain-scale")
    ap.add_argument("--filter-resonance-scale", type=float, default=1.0,
                    help="NOT authentic - fraction of the resonant boost to keep on "
                         "every LPF/HPF that takes a chart Q, laser (#TAB EFFECT INFO "
                         "types 1-2) and FX-button (ids 11-12) alike. An RBJ filter "
                         "peaks at 20*log10(Q) dB at its cutoff, so 0.5 halves that "
                         "figure in dB and 0 removes the resonance entirely. The "
                         "engine always runs the authored Q (default %(default)g). "
                         "Half the corpus's laser filters are authored at Q 3 or 5, "
                         "i.e. +9.5 or +14 dB, which is the loud sweep 'whoosh'; this "
                         "is the LPF/HPF twin of --peak-gain-scale. Does not touch "
                         "Wobble, whose filter carries its own makeup gain")
    ap.add_argument("--filter-max-resonance", type=float, default=99.0,
                    help="NOT authentic - hard ceiling in dB on that same resonant "
                         "boost (default %(default)g dB; the engine is uncapped - pass "
                         "--filter-max-resonance 99 for that). This is the flag that "
                         "tames the sweep 'whoosh' by default: it pulls the corpus's "
                         "two loud presets (Q 3 = +9.5 dB, Q 5 = +14.0 dB) down to one "
                         "ceiling while leaving Q <= 2 untouched, where "
                         "--filter-resonance-scale would thin every filter "
                         "proportionally. Applied after --filter-resonance-scale. The "
                         "boost is authentic and capping it costs 0.157 dB against the "
                         "cabinet corpus - see specs/audio_engine.md 4.1b")
    ap.add_argument("--master-gain", type=float, default=1.0,
                    help="output gain before the hard clip (the game's "
                         "CGainWithHardLimiter stage). Use e.g. 0.9 to buy headroom")
    ap.add_argument("--se-polyphonic", action="store_true",
                    help="diagnostic: let overlapping slam samples sum instead of "
                         "cutting each one off at the next slam. The engine holds one "
                         "voice per (bank, index), so a re-trigger restarts it - "
                         "polyphonic layering is measurably wrong (1.889 vs 1.858)")
    ap.add_argument("--slam-index", type=int, default=0,
                    help="which virtical_shot sample a laser slam plays (0 or 1). The "
                         "engine takes it from the scheduled event, so it is authored "
                         "upstream; 0 is what this chart's capture matches")
    ap.add_argument("--slam-gain", type=float, default=None,
                    help="override the level for the laser slam sample. By default "
                         "it is virtical_shot[N]'s own header gain (-5.17 dB -> "
                         "0.5513 for index 0) times --se-trim")
    return ap


def pick_vox_filename(folder, difficulty):
    voxes = sorted(f for f in os.listdir(folder) if f.endswith(".vox"))
    if not voxes:
        raise SystemExit("no .vox in " + folder)
    if difficulty:
        pick = [v for v in voxes if v.endswith("_%s.vox" % difficulty)]
        if not pick:
            raise SystemExit("no chart for difficulty " + difficulty)
        return pick[0]
    return next((v for d in ("5m", "4i", "3e", "2a", "1n") for v in voxes if v.endswith("_%s.vox" % d)),
                voxes[0])


def print_effect_tables(chart, fxdefs, tabdefs):
    print("format: v%s   BPM %s   %d FX defs, %d laser defs\n"
          % (chart.version, ", ".join("%g" % b for _, b in chart.tl.bpm_pts), len(fxdefs), len(tabdefs)))
    print("FX definitions in this chart (each is a pair, applied in series):")
    for i, pair in enumerate(fxdefs):
        desc = " + ".join("%s(%s)" % (FX_NAMES.get(int(e[0]), "?"), ", ".join("%g" % v for v in e[1:]))
                          for e in pair if e) or "(empty)"
        print("  [%2d] %s" % (i, desc))
    print("laser definitions:")
    for i, e in enumerate(tabdefs):
        print("  [%2d] type %-2d %-18s %s" % (i, int(e[0]), TAB_NAMES.get(int(e[0]), "?"),
                                              ", ".join("%g" % v for v in e[1:])))
    print()


def main(argv=None):
    args = build_arg_parser().parse_args(argv)

    folder = os.path.abspath(args.folder)
    base = os.path.basename(folder)
    vox_name = pick_vox_filename(folder, args.difficulty)
    s3v = args.audio or os.path.join(folder, base + ".s3v")
    if not os.path.exists(s3v):
        raise SystemExit("missing " + s3v)

    out = args.output or (base + "_fx.ogg")
    print("chart : %s" % vox_name)
    print("audio : %s" % os.path.basename(s3v))
    left, right = decode_audio(s3v, what="track")
    if args.dry:
        write_audio(args.dry, left, right, SR, args.ogg_quality)
    print("track : %d frames (%.2f s) @ %d Hz" % (left.size, left.size / float(SR), SR))

    chart = vox.load(os.path.join(folder, vox_name))
    custom = os.path.splitext(s3v)[0] + "_fx.s3v"
    custom_track = np.stack(decode_audio(custom, what="FX track")) if os.path.exists(custom) else None
    render = Render(args, chart, left, right, custom_track)
    print_effect_tables(chart, render.fxdefs, render.tabdefs)

    render.apply_chain(folder)
    write_audio(out, left, right, SR, args.ogg_quality)
    render.print_summary()
    print("\nwrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
