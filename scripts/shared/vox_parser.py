#!/usr/bin/env python3
import bisect
import math
from dataclasses import dataclass
from functools import cached_property

DEFAULT_BEAT_RESOLUTION = 48
# Measures past this are extrapolated from the last time signature.
TABLE_MEASURES = 4000


def read_sections(path):
    with open(path, "r", encoding="cp932", errors="replace") as f:
        lines = f.read().splitlines()
    sections, current_tag = {}, None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("//"):
            continue
        if stripped.split("//", 1)[0].strip() == "#END":
            current_tag = None
        elif stripped.startswith("#"):
            # Inside a section the game reads a "#" line as a row and drops it.
            if current_tag is not None:
                continue
            current_tag = stripped
            sections.setdefault(current_tag, [])
        elif current_tag is not None and stripped:
            sections[current_tag].append(stripped)
    return sections


def parse_position(position):
    measure, beat, cell = (int(x) for x in position.split(","))
    return (measure - 1, beat - 1, cell)


class Timeline:
    def __init__(self, sections, res=DEFAULT_BEAT_RESOLUTION, cell_div=1):
        self.res = res
        self.cell_div = cell_div

        self.beats = sorted(
            (parse_position(fields[0])[0], int(fields[1]), int(fields[2]))
            for fields in (line.split() for line in sections.get("#BEAT INFO", [])))
        if not self.beats:
            self.beats = [(0, 4, 4)]

        self.bpms = sorted(
            parse_position(fields[0]) + (float(fields[1]),)
            for fields in (line.split() for line in sections.get("#BPM INFO", [])))
        if not self.bpms:
            self.bpms = [(0, 0, 0, 120.0)]

        self._measure_tick = []
        self._measure_cpb = []
        self._measure_len = []
        tick, beat_index = 0, 0
        for measure in range(TABLE_MEASURES):
            while beat_index + 1 < len(self.beats) and self.beats[beat_index + 1][0] <= measure:
                beat_index += 1
            numerator, denominator = self.beats[beat_index][1], self.beats[beat_index][2]
            cells_per_beat = self._cells_for_denominator(denominator)
            self._measure_tick.append(tick)
            self._measure_cpb.append(cells_per_beat)
            self._measure_len.append(numerator * cells_per_beat)
            tick += numerator * cells_per_beat

        # (tick, bpm) for every tempo change, with the elapsed seconds at each.
        self.bpm_pts = sorted((self.tick_at(measure, beat, cell), bpm)
                              for (measure, beat, cell, bpm) in self.bpms)
        self._bpm_ticks = [change_tick for change_tick, _ in self.bpm_pts]
        self._bpm_sec = [0.0]
        for (previous_tick, bpm), (next_tick, _) in zip(self.bpm_pts, self.bpm_pts[1:]):
            self._bpm_sec.append(self._bpm_sec[-1] + (next_tick - previous_tick) / self.res * (60.0 / bpm))

    def _cells_for_denominator(self, denominator):
        return int(round((4.0 / denominator) * self.res))

    @staticmethod
    def _in_measure_table(measure0):
        return 0 <= measure0 < TABLE_MEASURES

    def tick_at(self, measure0, beat0, cell):
        cell = (cell + self.cell_div // 2) // self.cell_div
        return self.measure_start_tick(measure0) + beat0 * self.cells_per_beat(measure0) + cell

    def tick_of_position(self, position):
        return self.tick_at(*parse_position(position))

    def tick_and_length(self, position, length):
        measure0, beat0, cell = parse_position(position)
        start = self.tick_at(measure0, beat0, cell)
        if length <= 0 or self.cell_div == 1:
            return start, length
        return start, max(1, self.tick_at(measure0, beat0, cell + length) - start)

    def measure_start_tick(self, measure0):
        if self._in_measure_table(measure0):
            return self._measure_tick[measure0]
        last = TABLE_MEASURES - 1
        return self._measure_tick[last] + (measure0 - last) * self.measure_length(measure0)

    def measure_length(self, measure0):
        if self._in_measure_table(measure0):
            return self._measure_len[measure0]
        numerator, denominator = self.beats[-1][1], self.beats[-1][2]
        return numerator * self._cells_for_denominator(denominator)

    def cells_per_beat(self, measure0):
        if self._in_measure_table(measure0):
            return self._measure_cpb[measure0]
        return self._cells_for_denominator(self.beats[-1][2])

    def measure_and_offset(self, tick):
        meas = max(0, bisect.bisect_right(self._measure_tick, tick) - 1)
        return meas, tick - self._measure_tick[meas]

    def timesig_at_measure(self, measure0):
        signature = self.beats[0][1:]
        for (measure, numerator, denominator) in self.beats:
            if measure > measure0:
                break
            signature = (numerator, denominator)
        return signature

    def bpm_at(self, tick):
        return self.bpm_pts[self._tempo_index(tick)][1]

    def beats_per_measure_at(self, tick):
        numerator, denominator = self.timesig_at_measure(self.measure_and_offset(tick)[0])
        return numerator * (4.0 / denominator)

    def seconds_at(self, tick):
        i = self._tempo_index(tick)
        change_tick, bpm = self.bpm_pts[i]
        return self._bpm_sec[i] + (tick - change_tick) / self.res * (60.0 / bpm)

    def _tempo_index(self, tick):
        return max(0, bisect.bisect_right(self._bpm_ticks, tick) - 1)


@dataclass(slots=True, eq=False)
class ChipHold:
    tick: int
    length: int
    c2: int = 0
    c3: int = None

    @property
    def is_hold(self):
        return self.length > 0

    @property
    def end_tick(self):
        return self.tick + self.length


@dataclass(slots=True, eq=False)
class LaserPoint:
    tick: int
    pos: float
    node_type: int
    roll_type: int
    effect: int
    width: int
    curve_type: int
    roll_length: int
    cells_per_chain: int
    audio_mode: int = 0
    written_pos: float = 0.0  # the sound filters follow this one, notes and tilt follow pos


@dataclass(slots=True, eq=False)
class CameraSeg:
    tick: int
    length: int
    start: float
    end: float
    node_type: int
    c2: int = 2

    @property
    def end_tick(self):
        return self.tick + self.length


def parse_button_track(sections, tl, tag):
    out = []
    for line in sections.get(tag, []):
        fields = line.split()
        if len(fields) < 2:
            continue
        c2 = int(fields[2]) if len(fields) > 2 else 0
        c3 = int(fields[3]) if len(fields) > 3 else None
        out.append(ChipHold(*tl.tick_and_length(fields[0], int(fields[1])), c2, c3))
    out.sort(key=lambda n: n.tick)
    return out


SMALL_LASER_STEP = 0.02068504


def _hold_small_steps(points, version, cell_div):
    """The game draws and judges a step this small as no movement: the point stays where the last moving point was."""
    held = previous = None
    for point in points:
        if previous is not None and point.node_type != 1:
            far_apart = (point.tick - previous.tick) * cell_div > 3
            if ((version < 12 or (point.curve_type == previous.curve_type == 0 and far_apart))
                    and abs(point.written_pos - held) <= SMALL_LASER_STEP):
                point.pos = held
        held, previous = point.pos, point


def parse_laser_track(sections, tl, tag, version):
    out = []
    for line in sections.get(tag, []):
        fields = line.split()
        if len(fields) < 7:
            continue
        pos = float(fields[1])
        if version < 12 or pos > 1.0:
            # Both middle steps are the exact centre.
            pos = 0.5 if pos in (63, 64) else pos / 127.0

        def column(index):
            return int(fields[index]) if len(fields) > index else None

        # v13 inserts the laser's audio mode before the roll length.
        shift = 1 if version >= 13 else 0
        out.append(LaserPoint(
            tick=tl.tick_of_position(fields[0]), pos=pos, node_type=int(fields[2]), roll_type=int(fields[3]),
            effect=int(fields[4]), width=int(fields[5]), curve_type=column(7) or 0,
            roll_length=column(8 + shift) or 0, cells_per_chain=column(9 + shift),
            audio_mode=(column(8) or 0) if shift else 0, written_pos=pos))
    out.sort(key=lambda p: p.tick)
    _hold_small_steps(out, version, tl.cell_div)
    return out


def control_rows(sections, control_types, min_fields):
    for line in sections.get("#SPCONTROLER", []) + sections.get("#LOCKED_SPCONTROLER", []):
        fields = line.split()
        if len(fields) >= min_fields and fields[1] in control_types:
            yield fields


# Realize's C2 and its built-in values at -1, 0 and 1
REALIZED_CONTROLS = {"CAM_Radi": ("3", (103.12, 60.12, 110.12)), "CAM_RotX": ("4", (1.157, 0.72, 1.567))}


def parse_camera_segments(sections, tl, control_type):
    """CAM_RotX values come out in radians and CAM_Radi ones in distance units, both relative to the built-in 0 position."""
    realize_id, curve = REALIZED_CONTROLS.get(control_type, (None, None))
    neutral = curve[1] if curve else 0.0

    def value(field):
        x = float(field.lstrip("d"))
        if curve is None:
            return x
        low, mid, high = curve
        return mid - neutral + (high - low) / 2 * x + ((high + low) / 2 - mid) * x * x

    out = []
    for fields in control_rows(sections, (control_type, "Realize"), 6):
        if fields[1] == "Realize":
            if fields[2] == realize_id and len(fields) > 6:
                curve = tuple(float(field) for field in fields[4:7])
            continue
        node_type = int(float(fields[6].lstrip("d"))) if len(fields) > 6 else 0
        out.append(CameraSeg(*tl.tick_and_length(fields[0], int(float(fields[3]))),
                             value(fields[4]), value(fields[5]), node_type, int(float(fields[2]))))
    out.sort(key=lambda s: s.tick)
    return out


def parse_scroll_stops(sections, tl, end_tick):
    """(start, end) of each stretch where the notes stand still: a pause in #BPM INFO or a ManualSpeed of 0."""
    changes = []
    for fields in (line.split() for line in sections.get("#BPM INFO", [])):
        changes.append((tl.tick_of_position(fields[0]), "pause", len(fields) > 2 and fields[2].endswith("-")))
    for fields in control_rows(sections, ("ManualSpeed",), 5):
        changes.append((tl.tick_of_position(fields[0]), "speed", float(fields[4].lstrip("f")) == 0.0))
    changes.sort(key=lambda change: change[0])

    stops, active, start = [], set(), 0
    for tick, kind, stopped in changes + [(end_tick, "pause", False), (end_tick, "speed", False)]:
        was_stopped = bool(active)
        (active.add if stopped else active.discard)(kind)
        if active and not was_stopped:
            start = tick
        elif was_stopped and not active and tick > start:
            stops.append((start, tick))
    return stops


def parse_hidden_bars(sections):
    """Measures whose bar line BAROFF hides and BAR doesn't add back."""
    switches = sorted((parse_position(fields[0])[0], fields[4] == "ON") for fields in control_rows(sections, ("BAROFF",), 5))
    hidden = set()
    for (start, off), (stop, _off) in zip(switches, switches[1:] + [(TABLE_MEASURES, False)]):
        if off:
            hidden.update(range(start, stop))
    return hidden - {parse_position(fields[0])[0] for fields in control_rows(sections, ("BAR",), 2)}


def parse_tilt_modes(sections, tl):
    rows = [(tl.tick_of_position(fields[0]), int(fields[1]))
            for fields in (line.split() for line in sections.get("#TILT MODE INFO", [])) if len(fields) >= 2]
    rows.sort(key=lambda row: row[0])
    return rows


BT_TAGS = ["#TRACK3", "#TRACK4", "#TRACK5", "#TRACK6"]
FX_TAGS = ["#TRACK2", "#TRACK7"]
LASER_TAGS = ["#TRACK1", "#TRACK8"]


class VoxChart:
    def __init__(self, path, res_unit=None):
        self.path = path
        self.sec = read_sections(path)
        self.version = int((self.sec.get("#FORMAT VERSION") or ["10"])[0].strip())
        res_lines = self.sec.get("#BEAT RESOLUTION")
        self.res = int(res_lines[0].strip()) if res_lines else DEFAULT_BEAT_RESOLUTION
        cell_div = 1
        if res_unit:
            coarse = math.gcd(self.res, res_unit)
            cell_div, self.res = self.res // coarse, coarse
        self.tl = Timeline(self.sec, self.res, cell_div)

        self.bt = [parse_button_track(self.sec, self.tl, t) for t in BT_TAGS]
        self.fx = [parse_button_track(self.sec, self.tl, t) for t in FX_TAGS]
        self.laser = [parse_laser_track(self.sec, self.tl, t, self.version) for t in LASER_TAGS]

        end_position = self.sec.get("#END POSITION")
        self.end_tick = self.tl.tick_of_position(end_position[0]) if end_position else self._infer_end_tick()
        self.scroll_stops = parse_scroll_stops(self.sec, self.tl, self.end_tick)
        self.hidden_bars = parse_hidden_bars(self.sec)

    @cached_property
    def camera(self):
        return {
            "tilt": self._camera_segments("Tilt"),
            "cam_rotx": self._camera_segments("CAM_RotX"),
            "cam_radi": self._camera_segments("CAM_Radi"),
            "bil_rotz": self._camera_segments("BIL_RotZ"),
            "tilt_mode": parse_tilt_modes(self.sec, self.tl),
        }

    def _camera_segments(self, control_type):
        """The rows up to #END POSITION. The game ignores the ones that start there or later, and one that crosses it is cut."""
        out = []
        for seg in parse_camera_segments(self.sec, self.tl, control_type):
            if seg.tick >= self.end_tick:
                continue
            if seg.end_tick > self.end_tick:
                length = self.end_tick - seg.tick
                seg.end = seg.start + (seg.end - seg.start) * length / seg.length
                seg.length = length
            out.append(seg)
        return out

    def _infer_end_tick(self):
        holds = [n.end_tick for track in self.bt + self.fx for n in track]
        points = [p.tick for track in self.laser for p in track]
        return max(holds + points, default=0)


def load(path, res_unit=None):
    return VoxChart(path, res_unit)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        raise SystemExit("usage: vox_parser.py <chart.vox>")
    c = load(sys.argv[1])
    print("version", c.version, "resolution", c.res, "end_tick", c.end_tick)
    for i, lst in enumerate(c.bt):
        print("BT-%s: %d notes" % ("ABCD"[i], len(lst)))
    for i, lst in enumerate(c.fx):
        print("FX-%s: %d notes" % ("LR"[i], len(lst)))
    for i, lst in enumerate(c.laser):
        print("laser-%s: %d points" % ("LR"[i], len(lst)))
    for name, lst in c.camera.items():
        print("%s: %d rows" % (name, len(lst)))
