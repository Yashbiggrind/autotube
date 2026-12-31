"""Synthesized sound effects + soft ambient pad, mixed under the voiceover (numpy only)."""
import subprocess
import wave

import numpy as np

SR = 44100


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def whoosh(seed=0):
    n = int(0.55 * SR)
    rng = np.random.default_rng(seed)
    noise = rng.normal(size=n).astype(np.float32)
    k1 = int(0.003 * SR) | 1
    k2 = int(0.02 * SR) | 1
    low = np.convolve(noise, np.ones(k1) / k1, mode="same")
    band = np.convolve(noise, np.ones(k2) / k2, mode="same") - low
    sweep = np.linspace(0, 1, n) ** 1.5
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return (band * env * sweep * 0.35).astype(np.float32)


def pop(seed=0):
    t = _t(0.14)
    n = len(t)
    freq = 880 - 400 * t / 0.14
    sine = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-6 * t)
    rng = np.random.default_rng(seed)
    click = rng.normal(size=n) * np.exp(-40 * t) * 0.4
    return (0.55 * sine + click).astype(np.float32)


def heart(seed=0):
    t = _t(0.42)
    thump1 = np.sin(2 * np.pi * 55 * t) * np.exp(-14 * t)
    t2 = np.maximum(0, t - 0.16)
    thump2 = np.sin(2 * np.pi * 48 * t2) * np.exp(-14 * t2) * 0.7
    return (0.55 * (thump1 + thump2)).astype(np.float32)


def tick(seed=0):
    t = _t(0.06)
    rng = np.random.default_rng(seed)
    click = rng.normal(size=len(t)) * np.exp(-80 * t)
    sine = np.sin(2 * np.pi * 2400 * t) * np.exp(-50 * t)
    return (0.35 * click + 0.25 * sine).astype(np.float32)


def hit(seed=0):
    t = _t(0.55)
    n = len(t)
    boom = np.sin(2 * np.pi * 42 * t) * np.exp(-5 * t)
    rng = np.random.default_rng(seed)
    noise = rng.normal(size=n) * np.exp(-25 * t) * 0.3
    return (0.7 * boom + noise).astype(np.float32)


def ambient(dur, seed=0):
    t = _t(dur)
    a = np.sin(2 * np.pi * 55 * t + 0.3 * np.sin(2 * np.pi * 0.1 * t))
    b = np.sin(2 * np.pi * 82.5 * t + 0.5 * np.sin(2 * np.pi * 0.13 * t))
    c = np.sin(2 * np.pi * 110 * t) * 0.3
    mix = (a + b + c) / 3
    lfo = 0.7 + 0.3 * np.sin(2 * np.pi * 0.05 * t)
    return (mix * lfo * 0.06).astype(np.float32)


def _decode_voice(path):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed for {path}: {p.stderr[-300:]}")
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def mix(events, voices, total_dur, out_path):
    n_total = int((total_dur + 0.3) * SR)
    master = np.zeros(n_total, dtype=np.float32)

    for start, vpath in voices:
        if vpath is None or not str(vpath):
            continue
        try:
            clip = _decode_voice(vpath) * 0.95
        except Exception:
            continue
        s = int(start * SR)
        e = min(n_total, s + len(clip))
        if s < n_total:
            master[s:e] += clip[:e - s]

    sfx_fns = {"whoosh": whoosh, "pop": pop, "heart": heart, "tick": tick, "hit": hit}
    for i, ev in enumerate(events):
        if len(ev) < 2:
            continue
        t_ev, kind = ev[0], ev[1]
        fn = sfx_fns.get(kind)
        if fn is None:
            continue
        try:
            snd = fn(seed=i) * 0.55
        except Exception:
            continue
        s = int(float(t_ev) * SR)
        if s < 0 or s >= n_total:
            continue
        e = min(n_total, s + len(snd))
        master[s:e] += snd[:e - s]

    pad = ambient((n_total / SR), seed=1)
    pad = pad[:n_total] if len(pad) >= n_total else np.pad(pad, (0, n_total - len(pad)))
    master += pad

    master = np.tanh(master * 1.2)
    peak = float(np.max(np.abs(master)) + 1e-9)
    master = master / peak * 0.7

    pcm = (master * 32767).astype(np.int16)
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())