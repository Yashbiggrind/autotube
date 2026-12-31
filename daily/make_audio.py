import time
import asyncio, json, math, os, subprocess, sys, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY = os.path.join(ROOT, "daily")
AUDIO = os.path.join(DAILY, "audio")
os.makedirs(AUDIO, exist_ok=True)

SR = 48000
DURATION = 30.0

def run(cmd):
    subprocess.run(cmd, check=True)

def read_wav_mono(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() == 2:
            data = data.reshape(-1, 2).mean(axis=1)
        return data, sr

def write_wav(path, samples, sr=SR):
    s = np.clip(samples, -1.0, 1.0)
    pcm = (s * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())

def synth_bgm(dur=DURATION):
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    bpm = 110.0
    beat = 60.0 / bpm
    pulse = (0.5 + 0.5 * np.sin(2 * np.pi * (t / beat) - np.pi / 2)) ** 4
    sub = 0.22 * np.sin(2 * np.pi * 55.0 * t) * (0.35 + 0.65 * pulse)
    pad = (0.07 * np.sin(2 * np.pi * 110.0 * t) +
           0.05 * np.sin(2 * np.pi * 164.81 * t) +
           0.04 * np.sin(2 * np.pi * 261.63 * t)) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.12 * t))
    rng = np.random.default_rng(42)
    air = rng.normal(0, 1, n).astype(np.float32)
    air = np.convolve(air, np.ones(480)/480, mode="same") * 0.055
    fade = np.minimum(1.0, t / 0.5) * np.minimum(1.0, (dur - t) / 0.8)
    mix = (sub + pad + air) * fade
    peak = np.max(np.abs(mix)) or 1.0
    return (mix / peak * 0.24).astype(np.float32)

def synth_sfx(kind, dur=None):
    if dur is None:
        dur = 1.0 if kind in ("riser", "impact") else 0.8
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    rng = np.random.default_rng(abs(hash(kind)) % (2**32))
    noise = rng.normal(0, 1, t.shape).astype(np.float32)

    if kind == "whoosh":
        env = np.sin(np.pi * t / dur) ** 1.5
        sig = (noise * 0.35) * env
        sig = np.convolve(sig, np.ones(180)/180, mode="same")
    elif kind == "riser":
        env = (t / dur) ** 1.6
        freq = 180 + 680 * (t / dur) ** 2
        phase = 2 * np.pi * np.cumsum(freq) / SR
        sig = (0.35 * np.sin(phase) + 0.2 * noise) * env
    elif kind == "impact":
        env = np.exp(-t * 6) * np.minimum(1, t * 90)
        sig = (0.6 * np.sin(2 * np.pi * 58 * t) + 0.25 * np.sin(2 * np.pi * 116 * t) + noise * 0.18) * env
    elif kind == "spark":
        d = min(dur, 0.22)
        tt = np.linspace(0, d, int(SR * d), endpoint=False)
        sig = (np.sin(2 * np.pi * 2200 * tt) * 0.35 + rng.normal(0, 0.5, tt.shape) * 0.4) * np.exp(-tt * 30)
        t = tt
    elif kind == "exhaust":
        env = np.sin(np.pi * t / dur) ** 2
        sig = (noise * 0.3) * env
        sig = np.convolve(sig, np.ones(320)/320, mode="same")
    elif kind == "pop":
        env = np.exp(-t * 18) * np.minimum(1, t * 200)
        sig = 0.5 * np.sin(2 * np.pi * 440 * t) * env
    else:
        sig = noise * 0.2

    peak = np.max(np.abs(sig)) or 1.0
    return (sig / peak).astype(np.float32) * 0.5

async def tts_continuous(text, mp3_path, voice, rate, pitch):
    import edge_tts
    words = []
    communicate = edge_tts.Communicate(
        text, voice, rate=rate, pitch=pitch, boundary="WordBoundary"
    )
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                words.append((chunk["text"], start, start + dur))
    return words

def sapi_offline_tts(text, wav_path):
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        f"$s.SetOutputToWaveFile('{wav_path}'); "
        "$s.Speak(@'\n" + text + "\n'@); "
        "$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)

def srt_time(t):
    ms = int(round(t * 1000))
    h = ms // 3600000; ms %= 3600000
    m = ms // 60000; ms %= 60000
    s = ms // 1000; ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def build_word_captions(words, offset=0.25):
    if not words:
        return []
    entries = []
    cur = []
    cur_start = words[0][1] + offset
    cur_end = words[0][2] + offset
    for w, s, e in words:
        s2, e2 = s + offset, e + offset
        if not cur:
            cur = [w]; cur_start, cur_end = s2, e2
        else:
            candidate = cur + [w]
            cand_dur = e2 - cur_start
            if len(candidate) <= 6 and cand_dur <= 1.7 and not cur[-1].endswith((".", "?", "!")):
                cur = candidate; cur_end = e2
            else:
                entries.append((cur_start, cur_end, " ".join(cur)))
                cur = [w]; cur_start, cur_end = s2, e2
    if cur:
        entries.append((cur_start, cur_end, " ".join(cur)))
    return entries


def tts_with_fallback(text, mp3_path, voice, rate, pitch, wav_path):
    voices = [voice, "en-US-AndrewMultilingualNeural", "en-US-ChristopherNeural",
              "en-US-GuyNeural", "en-US-AriaNeural", "en-US-JennyNeural"]
    seen = []
    for v in voices:
        if not v or v in seen:
            continue
        seen.append(v)
        try:
            words = asyncio.run(tts_continuous(text, mp3_path, v, rate, pitch))
            if words:
                run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path])
                return words
        except Exception as e:
            print(f"EDGE_TTS_VOICE_FAILED {v}: {e}", flush=True)
            time.sleep(2)
    try:
        from gtts import gTTS
        gTTS(text=text, lang="en", slow=False).save(mp3_path)
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path, "-ar", str(SR), "-ac", "1", wav_path])
        data, sr = read_wav_mono(wav_path)
        tokens = [w for w in text.split() if w.strip()]
        vdur = len(data) / sr if sr else 0
        step = vdur / max(1, len(tokens))
        words = [(tok, i * step, (i + 1) * step) for i, tok in enumerate(tokens)]
        print("GTTS_FALLBACK_OK", flush=True)
        return words
    except Exception as ge:
        print("GTTS_FAILED:", ge, flush=True)
    if os.name == "nt":
        sapi_offline_tts(text, wav_path)
    else:
        subprocess.run(["espeak-ng", "-w", wav_path, text], check=True)
    data, sr = read_wav_mono(wav_path)
    tokens = [w for w in text.split() if w.strip()]
    vdur = len(data) / sr if sr else 0
    step = vdur / max(1, len(tokens))
    return [(tok, i * step, (i + 1) * step) for i, tok in enumerate(tokens)]

def main():
    global DURATION
    spec = json.load(open(os.path.join(DAILY, "job_spec.json"), encoding="utf-8-sig"))
    duration = float(spec.get("duration", DURATION))
    DURATION = duration
    total_n = int(SR * duration)

    narration = spec.get("narration")
    if not narration:
        lines = spec.get("lines", [])
        narration = " ".join(l.get("text", "") for l in lines).strip()
    if not narration:
        narration = spec.get("title", "Here is something fascinating you need to know.")

    voice = spec.get("voice", "en-US-AndrewMultilingualNeural")
    rate = spec.get("rate", "+4%")
    pitch = spec.get("pitch", "-2Hz")

    mp3 = os.path.join(AUDIO, "narration.mp3")
    wav = os.path.join(AUDIO, "narration.wav")
    words = tts_with_fallback(narration, mp3, voice, rate, pitch, wav)
    data, sr = read_wav_mono(wav)
        tokens = narration.split()
        dur = len(data) / sr
        step = dur / max(1, len(tokens))
        words = [(tok, i * step, (i + 1) * step) for i, tok in enumerate(tokens)]

    data, sr = read_wav_mono(wav)
    if sr != SR:
        wav2 = os.path.join(AUDIO, "narration_48k.wav")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ar", str(SR), "-ac", "1", wav2])
        data, sr = read_wav_mono(wav2)

    if not words:
        tokens = [w for w in narration.split() if w.strip()]
        vdur = len(data) / SR
        if tokens and vdur > 0:
            step = vdur / len(tokens)
            words = [(tok, i * step, (i + 1) * step) for i, tok in enumerate(tokens)]
        print("WORD_TIMINGS_FALLBACK_USED:", len(words), flush=True)

    target_voice_dur = duration - 1.2
    voice_dur = len(data) / SR
    if voice_dur > target_voice_dur:
        tempo = min(1.35, max(1.0, voice_dur / target_voice_dur))
        wav_fit = os.path.join(AUDIO, "narration_fit.wav")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-filter:a", f"atempo={tempo:.3f}", wav_fit])
        data, sr = read_wav_mono(wav_fit)
        scale = 1.0 / tempo
        words = [(w, s * scale, e * scale) for (w, s, e) in words]

    master = np.zeros(total_n, dtype=np.float32)
    voice_offset = 0.25
    v_idx = int(voice_offset * SR)
    v_end = min(total_n, v_idx + len(data))
    if v_idx < total_n:
        master[v_idx:v_end] += data[:v_end - v_idx] * 0.88

    for ev in spec.get("sfx", []):
        t_ev = float(ev.get("t", 0))
        s = synth_sfx(ev.get("type", "whoosh"))
        idx = int(t_ev * SR)
        end = min(total_n, idx + len(s))
        if 0 <= idx < total_n:
            master[idx:end] += s[:end - idx] * 0.55

    bgm = synth_bgm(duration)
    master += bgm[:total_n] * 0.6

    master = np.tanh(master * 1.12) * 0.96
    raw_wav = os.path.join(AUDIO, "mix_raw.wav")
    write_wav(raw_wav, master, SR)

    final_wav = os.path.join(AUDIO, "mix_final.wav")
    run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", raw_wav,
        "-af", f"apad=whole_dur={duration},atrim=0:{duration},loudnorm=I=-14:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", final_wav
    ])

    entries = build_word_captions(words, offset=voice_offset)
    srt_path = os.path.join(AUDIO, "captions.srt")
    with open(srt_path, "w", encoding="utf-8") as f:
        for k, (a, b, text) in enumerate(entries, 1):
            f.write(f"{k}\n{srt_time(max(0, a))} --> {srt_time(min(duration, b))}\n{text}\n\n")

    print("AUDIO_READY:", final_wav)
    print("CAPTIONS_READY:", srt_path)
    print("NARRATION_WORDS:", len(words))

if __name__ == "__main__":
    main()
