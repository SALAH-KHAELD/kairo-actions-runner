"""The music bed: a small chiptune synthesiser, generated in code.

No samples, no network, no external files. Square, triangle and noise voices
only, the way the channels this borrows from do it: a short loop per mood,
seeded so the same spec always produces the same bytes.

Three moods:

    calm      slow, sparse, mid register, mostly triangle, for explanation
    driving   straight sixteenths, square lead, a kick on the floor
    tense     minor, held square pedal, a rising noise sweep every bar

Ducking is measured against the narration, never guessed: the bed is turned
down wherever the voice is present, comes back up in the gaps, and if the sum
would clip the bed is lowered again and the voice is left alone.
"""

import array
import math
import os
import struct
import sys
import wave

SR = 44100

# mood -> tempo, and a four bar loop written as scale degrees
MOODS = {
    "calm": {
        "bpm": 84,
        "lead": "square25",
        "arp": [0, 4, 7, 4, 0, 4, 9, 7],
        "bass": [0, 0, -5, -5],
        "root": 57,                      # A3
        "scale": [0, 2, 3, 5, 7, 8, 10],
        "drums": (0.0, 0.0, 0.0, 0.0),
        "level": 0.20,
    },
    "driving": {
        "bpm": 120,
        "lead": "square50",
        "arp": [0, 7, 12, 7, 3, 10, 15, 10],
        "bass": [0, 0, 3, 3],
        "root": 52,                      # E3
        "scale": [0, 2, 3, 5, 7, 9, 10],
        "drums": (0.9, 0.0, 0.45, 0.0),  # kick, -, hat, -
        "level": 0.24,
    },
    "tense": {
        "bpm": 100,
        "lead": "square12",
        "arp": [0, 1, 7, 1, 0, 1, 8, 7],
        "bass": [0, 0, 1, 1],
        "root": 50,                      # D3
        "scale": [0, 1, 3, 5, 7, 8, 10],
        "drums": (0.7, 0.0, 0.2, 0.0),
        "level": 0.22,
    },
}

MOOD_NAMES = sorted(MOODS)


def _note(root, scale, degree):
    """Degree in the scale, wrapping into octaves above the root."""
    n = len(scale)
    octv, i = divmod(degree, n)
    return root + 12 * octv + scale[i]


def _hz(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def _duty(kind):
    return {"square12": 0.125, "square25": 0.25, "square50": 0.5}.get(kind, 0.5)


class Buf:
    def __init__(self, n):
        self.n = n
        self.d = array.array("f", bytes(4 * n))

    def add(self, i, v):
        if 0 <= i < self.n:
            self.d[i] += v

    def square(self, t0, dur, hz, amp, duty=0.5, decay=6.0, vib=0.0):
        n0 = int(t0 * SR)
        ns = int(dur * SR)
        per = SR / hz
        ph = 0.0
        for k in range(ns):
            i = n0 + k
            if i >= self.n:
                break
            x = k / float(ns)
            if vib:
                per = SR / (hz * (1.0 + vib * math.sin(2 * math.pi * 5.5 * k / SR)))
            ph += 1.0 / per
            if ph >= 1.0:
                ph -= 1.0
            env = math.exp(-decay * x) * (1.0 - x) ** 0.5
            self.add(i, amp * env * (1.0 if ph < duty else -1.0))

    def triangle(self, t0, dur, hz, amp, decay=4.0):
        n0 = int(t0 * SR)
        ns = int(dur * SR)
        per = SR / hz
        ph = 0.0
        for k in range(ns):
            i = n0 + k
            if i >= self.n:
                break
            x = k / float(ns)
            ph += 1.0 / per
            if ph >= 1.0:
                ph -= 1.0
            tri = 4.0 * abs(ph - 0.5) - 1.0
            self.add(i, amp * math.exp(-decay * x) * tri)

    def noise(self, t0, dur, amp, decay=14.0, seed=1):
        n0 = int(t0 * SR)
        ns = int(dur * SR)
        s = seed & 0x7FFFFFFF or 1
        for k in range(ns):
            i = n0 + k
            if i >= self.n:
                break
            s = (1103515245 * s + 12345) & 0x7FFFFFFF
            v = (s / float(0x7FFFFFFF)) * 2.0 - 1.0
            self.add(i, amp * math.exp(-decay * k / float(ns)) * v)

    def kick(self, t0, amp):
        n0 = int(t0 * SR)
        ns = int(0.13 * SR)
        for k in range(ns):
            i = n0 + k
            if i >= self.n:
                break
            x = k / float(ns)
            hz = 110.0 * math.exp(-18.0 * x) + 42.0
            self.add(i, amp * math.exp(-7.0 * x) *
                     math.sin(2 * math.pi * hz * k / SR))


def bed(mood, duration, seed=1, level=None):
    """One loop of the mood, tiled to the clip length with a short tail."""
    cfg = MOODS[mood]
    bpm = cfg["bpm"]
    beat = 60.0 / bpm
    bar = 4 * beat
    n = int(duration * SR)
    b = Buf(n)
    amp = cfg["level"] if level is None else float(level)
    rnd = seed * 2654435761 & 0xFFFFFFFF

    def nxt():
        nonlocal rnd
        rnd = (1103515245 * rnd + 12345) & 0xFFFFFFFF
        return rnd / float(0xFFFFFFFF)

    t = 0.0
    bar_i = 0
    while t < duration:
        # bass: one note per bar, long and soft
        deg = cfg["bass"][bar_i % len(cfg["bass"])]
        b.triangle(t, bar * 0.95, _hz(_note(cfg["root"] - 12, cfg["scale"], deg)),
                   amp * 0.55, decay=1.2)
        # arp: eight sixteenths per bar
        step = bar / 8.0
        for k in range(8):
            deg = cfg["arp"][(bar_i * 8 + k) % len(cfg["arp"])]
            hz = _hz(_note(cfg["root"] + 12, cfg["scale"], deg))
            b.square(t + k * step, step * 0.92, hz, amp * 0.34,
                     duty=_duty(cfg["lead"]), decay=5.0,
                     vib=0.004 if mood == "tense" else 0.0)
        # drums
        kick, snare, hat, open_hat = cfg["drums"]
        for q in range(4):
            if kick:
                b.kick(t + q * beat, amp * kick)
            if hat and q % 2 == 1:
                b.noise(t + q * beat + beat * 0.5, 0.05, amp * hat * 0.5,
                        seed=int(nxt() * 1e6) + 1)
            if snare and q % 2 == 1:
                b.noise(t + q * beat, 0.09, amp * snare * 0.7,
                        seed=int(nxt() * 1e6) + 1)
        if mood == "tense":
            # a rising noise sweep at the end of every other bar
            b.noise(t + bar * 0.75, bar * 0.25, amp * 0.30, decay=1.5,
                    seed=int(nxt() * 1e6) + 1)
        t += bar
        bar_i += 1

    # gentle fade in and out so a loop never clicks
    fi = int(0.06 * SR)
    fo = int(0.18 * SR)
    for k in range(min(fi, n)):
        b.d[k] *= k / float(fi)
    for k in range(min(fo, n)):
        b.d[n - 1 - k] *= k / float(fo)
    return b.d


def _write(path, samples, boost=True):
    """boost=True normalises a bed to a fixed peak. A finished mix is only
    peak-limited: its level is the narration's, and it is never raised."""
    peak = max(1e-4, max(abs(v) for v in samples))
    scale = min(8.0, 0.89 / peak) if boost else min(1.0, 0.98 / peak)
    data = array.array("h", (int(max(-1.0, min(1.0, v * scale)) * 32767)
                             for v in samples))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


def _read(path):
    with wave.open(path, "rb") as w:
        n = w.getnframes()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(n)
        rate = w.getframerate()
    if sw == 2:
        a = array.array("h")
        a.frombytes(raw)
        vals = [v / 32768.0 for v in a]
    else:
        vals = [0.0] * n
    if ch > 1:
        vals = [sum(vals[i:i + ch]) / ch for i in range(0, len(vals), ch)]
    return vals, rate


def _resample(vals, rate, n):
    if rate == SR and len(vals) >= n:
        return vals[:n]
    out = [0.0] * n
    src_n = len(vals)
    if src_n == 0:
        return out
    for i in range(n):
        x = i * (src_n - 1) / float(max(1, n - 1))
        j = int(x)
        f = x - j
        v0 = vals[min(src_n - 1, j)]
        v1 = vals[min(src_n - 1, j + 1)]
        out[i] = v0 + (v1 - v0) * f
    return out


def voice_envelope(voice, attack=0.02, release=0.10):
    """1.0 where the narration is present, 0.0 in the gaps, smoothed."""
    frame = int(0.02 * SR)
    env = [0.0] * len(voice)
    thr = 0.02
    cur = 0.0
    a = 1.0 / max(1.0, attack * SR / frame)
    r = 1.0 / max(1.0, release * SR / frame)
    for i in range(0, len(voice), frame):
        blk = voice[i:i + frame]
        rms = math.sqrt(sum(v * v for v in blk) / max(1, len(blk)))
        target = 1.0 if rms > thr else 0.0
        for k in range(len(blk)):
            if target > cur:
                cur = min(target, cur + a)
            else:
                cur = max(target, cur - r)
            env[i + k] = cur
    return env


def mix(narration_path, bed_samples, out_path, gain_db=-14.0, duck_db=-10.0,
        attack=0.02, release=0.14):
    """Narration + ducked bed. If the sum would clip, the bed comes down; the
    voice is never touched."""
    voice, rate = _read(narration_path) if narration_path else ([], SR)
    n = max(len(voice), len(bed_samples))
    voice = _resample(voice, rate, n) if voice else [0.0] * n
    b = list(bed_samples) + [0.0] * (n - len(bed_samples))
    bp = max(1e-4, max(abs(v) for v in b))
    b = [v * (0.89 / bp) for v in b]          # gain_db is relative to a full bed
    env = voice_envelope(voice, attack, release)
    g0 = 10.0 ** (gain_db / 20.0)
    g1 = 10.0 ** ((gain_db + duck_db) / 20.0)
    bed = [b[i] * (g1 if env[i] > 0.5 else g0) * (0.5 + 0.5 * (1.0 - env[i]))
           for i in range(n)]
    mixd = [voice[i] + bed[i] for i in range(n)]
    peak = max(1e-9, max(abs(v) for v in mixd))
    if peak > 0.98:
        # lower the bed, never the voice
        extra = 0.98 / peak
        bed = [v * extra for v in bed]
        mixd = [voice[i] + bed[i] for i in range(n)]
    _write(out_path, mixd, boost=False)
    return out_path


def render(mood, duration, out_path, seed=1):
    if mood not in MOODS:
        raise ValueError("mood must be one of %s" % ", ".join(MOOD_NAMES))
    return _write(out_path, bed(mood, float(duration), seed))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--mood", default="calm")
    ap.add_argument("--duration", type=float, default=8.0)
    ap.add_argument("--out", default="/tmp/bed.wav")
    ap.add_argument("--voice", default=None)
    a = ap.parse_args()
    b = bed(a.mood, a.duration)
    if a.voice:
        mix(a.voice, b, a.out)
    else:
        _write(a.out, b)
    print(a.out)
