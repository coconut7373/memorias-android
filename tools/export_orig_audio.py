#!/usr/bin/env python3
"""Synthesize lightweight mono 22050 Hz WAV SFX and seamless ambient loops."""

from pathlib import Path
import math
import random
import struct
import wave

SAMPLE_RATE = 22050
TWO_PI = 2.0 * math.pi
OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "audio"


def _clamp(x: float) -> float:
    return -1.0 if x < -1.0 else (1.0 if x > 1.0 else x)


def _write_wav(path: Path, samples: list[float]) -> None:
    pcm = [int(_clamp(s) * 32767.0) for s in samples]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))


def _env_ad(t: float, attack: float, decay: float) -> float:
    if t < 0.0:
        return 0.0
    if t < attack:
        return t / max(attack, 1e-6)
    return math.exp(-(t - attack) / max(decay, 1e-6))


def _loop_freq(target_hz: float, duration: float) -> float:
    cycles = max(1, round(target_hz * duration))
    return cycles / duration


def _make_periodic_noise(n: int, seed: int, cutoff: float = 0.08) -> list[float]:
    """Generate low-passed noise wrapped cleanly so the seam has no click."""
    rng = random.Random(seed)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    y = 0.0
    for s in raw:
        y += cutoff * (s - y)
    out = [0.0] * n
    for i, s in enumerate(raw):
        y += cutoff * (s - y)
        out[i] = y
    peak = max(abs(v) for v in out) or 1.0
    return [v / peak for v in out]


def _sfx_slash() -> list[float]:
    dur = 0.18
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(101)
    phase = 0.0
    lp = 0.0
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        freq = 920.0 * (1.0 - p) + 180.0 * p
        phase += TWO_PI * freq / SAMPLE_RATE
        noise = rng.uniform(-1.0, 1.0)
        lp += (0.35 * (1.0 - 0.65 * p)) * (noise - lp)
        env = _env_ad(t, 0.012, 0.055)
        out.append(0.75 * env * (0.68 * (noise - lp * 0.5) + 0.32 * math.sin(phase)))
    return out


def _sfx_hit() -> list[float]:
    dur = 0.16
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(102)
    phase = 0.0
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        freq = 185.0 * (1.0 - p) + 52.0 * p
        phase += TWO_PI * freq / SAMPLE_RATE
        thud = math.sin(phase) * _env_ad(t, 0.004, 0.05)
        crunch = rng.uniform(-1.0, 1.0) * _env_ad(t, 0.002, 0.02)
        out.append(0.85 * (0.78 * thud + 0.22 * crunch))
    return out


def _sfx_dash() -> list[float]:
    dur = 0.22
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(103)
    phase = 0.0
    lp = 0.0
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        env = math.sin(math.pi * p) ** 1.15
        freq = 160.0 + 360.0 * math.sin(math.pi * p)
        phase += TWO_PI * freq / SAMPLE_RATE
        noise = rng.uniform(-1.0, 1.0)
        lp += 0.18 * (noise - lp)
        out.append(0.7 * env * (0.75 * lp + 0.25 * math.sin(phase)))
    return out


def _sfx_parry() -> list[float]:
    dur = 0.32
    n = int(SAMPLE_RATE * dur)
    freqs = (880.0, 1347.0, 2110.0, 3190.0)
    decays = (0.14, 0.11, 0.08, 0.05)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        val = 0.0
        for idx, (f, d) in enumerate(zip(freqs, decays)):
            val += math.sin(TWO_PI * f * t) * _env_ad(t, 0.002, d) / (idx + 1.2)
        out.append(0.82 * val)
    return out


def _sfx_arpeggio(notes: tuple[float, ...], step: float, tail: float, amp: float) -> list[float]:
    dur = step * len(notes) + tail
    n = int(SAMPLE_RATE * dur)
    out = [0.0] * n
    for idx, freq in enumerate(notes):
        start = int(idx * step * SAMPLE_RATE)
        for i in range(start, n):
            t = (i - start) / SAMPLE_RATE
            env = _env_ad(t, 0.008, tail * 0.48)
            tone = math.sin(TWO_PI * freq * t) + 0.32 * math.sin(TWO_PI * freq * 2.0 * t)
            out[i] += amp * env * tone * 0.55
    return out


def _sfx_chest() -> list[float]:
    return _sfx_arpeggio((523.25, 659.25, 783.99, 1046.5), step=0.075, tail=0.30, amp=0.65)


def _sfx_level_up() -> list[float]:
    return _sfx_arpeggio((587.33, 739.99, 880.0, 1174.66), step=0.085, tail=0.36, amp=0.68)


def _sfx_boss_roar() -> list[float]:
    dur = 0.95
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(107)
    p1 = 0.0
    p2 = 0.0
    lp = 0.0
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        base = 118.0 - 52.0 * p + 6.0 * math.sin(TWO_PI * 19.0 * t)
        p1 += TWO_PI * base / SAMPLE_RATE
        p2 += TWO_PI * (base * 1.49) / SAMPLE_RATE
        growl = math.tanh(2.4 * (0.65 * math.sin(p1) + 0.35 * math.sin(p2)))
        noise = rng.uniform(-1.0, 1.0)
        lp += 0.14 * (noise - lp)
        env = math.sin(math.pi * min(1.0, p / 0.12)) * math.exp(-max(0.0, p - 0.18) * 2.4)
        out.append(0.8 * env * (0.72 * growl + 0.28 * lp))
    return out


def _sfx_ui_click() -> list[float]:
    dur = 0.06
    n = int(SAMPLE_RATE * dur)
    phase = 0.0
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        freq = 1120.0 * (1.0 - p) + 620.0 * p
        phase += TWO_PI * freq / SAMPLE_RATE
        out.append(0.55 * _env_ad(t, 0.002, 0.014) * math.sin(phase))
    return out


def _make_ambient(
    duration: float,
    freqs: tuple[float, ...],
    lfo_hz: float,
    noise_seed: int,
    noise_amt: float,
    noise_cutoff: float,
    amp: float,
) -> list[float]:
    n = int(SAMPLE_RATE * duration)
    l_freqs = [_loop_freq(f, duration) for f in freqs]
    l_lfo = _loop_freq(lfo_hz, duration)
    noise = _make_periodic_noise(n, noise_seed, cutoff=noise_cutoff)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        lfo = 0.72 + 0.28 * math.sin(TWO_PI * l_lfo * t)
        pad = sum(
            math.sin(TWO_PI * f * t + idx * 0.7) / (idx + 1.0)
            for idx, f in enumerate(l_freqs)
        )
        pad /= max(1.0, len(l_freqs) * 0.65)
        out.append(amp * (0.78 * pad * lfo + noise_amt * noise[i]))
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    clips: dict[str, list[float]] = {
        "slash": _sfx_slash(),
        "hit": _sfx_hit(),
        "dash": _sfx_dash(),
        "parry": _sfx_parry(),
        "chest": _sfx_chest(),
        "boss_roar": _sfx_boss_roar(),
        "level_up": _sfx_level_up(),
        "ui_click": _sfx_ui_click(),
        "amb_citadel": _make_ambient(6.0, (110.0, 164.81, 220.0), 0.33, 201, 0.22, 0.04, 0.42),
        "amb_highland": _make_ambient(5.0, (146.83, 220.0, 369.99), 0.40, 202, 0.45, 0.07, 0.38),
        "amb_mirewood": _make_ambient(5.0, (98.0, 138.59, 196.0), 0.20, 203, 0.36, 0.05, 0.40),
        "amb_maniac": _make_ambient(4.0, (123.47, 130.81, 185.0), 1.00, 204, 0.30, 0.09, 0.38),
    }
    for name, samples in clips.items():
        _write_wav(OUT_DIR / f"{name}.wav", samples)
    print(f"[export-audio] Done: {len(clips)} files.")


if __name__ == "__main__":
    main()
