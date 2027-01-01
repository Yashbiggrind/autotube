import os, asyncio, subprocess, json, math, tempfile
import numpy as np
import soundfile as sf

SR = 48000
DUR = 30.0
OUT_DIR = "daily/audio"
os.makedirs(OUT_DIR, exist_ok=True)

LINES = [
    (0.0, 4.0, "What would happen if you accidentally fell into a black hole?"),
    (4.0, 9.0, "First, gravity bends the light around you making the universe look completely distorted."),
    (9.0, 14.0, "Then you reach the event horizon the point beyond which not even light can escape."),
    (14.0, 21.0, "Near a smaller black hole, the difference in gravity across your body could stretch you apart like spaghetti."),
    (21.0, 26.0, "But around a supermassive black hole, crossing the horizon might feel surprisingly ordinary."),
    (26.0, 30.0, "And what happens beyond that point? We still don't know."),
]

CAPTIONS = [
    (0.4, 3.8, "YOU JUST FELL INTO A BLACK HOLE."),
    (4.4, 8.8, "SPACE ITSELF IS BENDING."),
    (9.4, 13.8, "THE POINT OF NO RETURN."),
    (14.4, 20.8, "SPAGHETTIFICATION."),
    (21.4, 25.8, "SIZE CHANGES EVERYTHING."),
    (26.2, 29.5, "WHAT'S INSIDE?"),
]

def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def tts_to_wav(text, wav_path):
    mp3 = wav_path + ".mp3"
    ok = False
    try:
        import edge_tts
        async def gen():
            comm = edge_tts.Communicate(text, voice="en-US-AndrewMultilingualNeural", rate="+4%", pitch="-2Hz")
            await comm.save(mp3)
        asyncio.run(gen())
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", str(SR), "-ac", "1", wav_path])
        ok = True
    except Exception as e:
        print("edge-tts failed:", e)
    if not ok:
        try:
            from gtts import gTTS
            t = gTTS(text=text, lang="en"); t.save(mp3)
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", str(SR), "-ac", "1", wav_path])
            ok = True
        except Exception as e:
            print("gTTS failed:", e)
    if not ok:
        run(["espeak-ng", "-s", "155", "-v", "en-us", "-w", wav_path, text])
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-ar", str(SR), "-ac", "1", wav_path + ".tmp.wav"])
        os.replace(wav_path + ".tmp.wav", wav_path)
    return wav_path

def fit_audio(wav_path, max_dur):
    data, sr = sf.read(wav_path)
    if data.ndim > 1: data = data.mean(axis=1)
    dur = len(data) / sr
    if dur <= max_dur:
        return wav_path
    factor = min(2.0, dur / max_dur)
    out = wav_path + ".fit.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-filter:a", f"atempo={factor:.3f}", "-ar", str(SR), "-ac", "1", out])
    return out

def add_fade(data, sr, fade=0.02):
    n = int(fade * sr)
    if n > 0 and len(data) > 2*n:
        data[:n] *= np.linspace(0, 1, n)
        data[-n:] *= np.linspace(1, 0, n)
    return data

def synth_impact(dur=1.4):
    t = np.linspace(0, dur, int(SR*dur), endpoint=False)
    low = np.sin(2*np.pi*(55 - 20*t/dur)*t) * np.exp(-4.5*t/dur)
    noise = np.random.normal(0, 1, len(t)) * np.exp(-8*t/dur)
    return 0.75*low + 0.25*noise

def synth_whoosh(dur=0.9):
    t = np.linspace(0, dur, int(SR*dur), endpoint=False)
    noise = np.random.normal(0, 1, len(t))
    env = np.sin(np.pi * t / dur) ** 1.5
    k = 64; kernel = np.ones(k)/k
    noise = np.convolve(noise, kernel, mode='same')
    return noise * env * 0.6

def synth_riser(dur=1.2):
    t = np.linspace(0, dur, int(SR*dur), endpoint=False)
    f = 120 + 700*(t/dur)**2
    phase = 2*np.pi*np.cumsum(f)/SR
    return np.sin(phase) * (t/dur)**2 * 0.5

def synth_drone():
    t = np.linspace(0, DUR, int(SR*DUR), endpoint=False)
    lfo = 0.6 + 0.4*np.sin(2*np.pi*0.07*t)
    sig = 0.25*np.sin(2*np.pi*40*t) + 0.12*np.sin(2*np.pi*80*t + 0.7) + 0.06*np.sin(2*np.pi*120*t)
    return sig * lfo

buf = np.zeros((int(SR*DUR), 2), dtype=np.float64)
tmp = tempfile.mkdtemp(prefix="bh_audio_")

for idx, (start, end, text) in enumerate(LINES):
    wav = os.path.join(tmp, f"line_{idx}.wav")
    tts_to_wav(text, wav)
    wav = fit_audio(wav, max(0.5, end - start - 0.15))
    data, sr = sf.read(wav)
    if data.ndim > 1: data = data.mean(axis=1)
    data = add_fade(data.astype(np.float64), sr, 0.02)
    s0 = max(0, int(start * SR))
    n = min(len(data), len(buf) - s0)
    if n > 0:
        buf[s0:s0+n, 0] += data[:n] * 0.95
        buf[s0:s0+n, 1] += data[:n] * 0.95

def place(sig, at, gain=0.4):
    s0 = int(at * SR)
    if s0 >= len(buf): return
    n = min(len(sig), len(buf) - s0)
    if n <= 0: return
    if sig.ndim == 1:
        buf[s0:s0+n, 0] += sig[:n] * gain
        buf[s0:s0+n, 1] += sig[:n] * gain
    else:
        buf[s0:s0+n, :] += sig[:n, :] * gain

place(synth_drone(), 0.0, 0.16)
for t0 in [0.15, 4.0, 9.0, 14.0, 21.0, 26.0, 29.4]:
    place(synth_impact(1.4), t0, 0.45)
for t0 in [3.7, 8.7, 13.7, 20.7, 25.7]:
    place(synth_whoosh(0.9), t0, 0.35)
for t0 in [2.8, 7.8, 12.8, 19.5, 24.8]:
    place(synth_riser(1.2), t0, 0.25)

buf[:int(0.03*SR)] *= np.linspace(0,1,int(0.03*SR))[:,None]
buf[-int(0.4*SR):] *= np.linspace(1,0,int(0.4*SR))[:,None]
peak = np.max(np.abs(buf))
if peak > 0.98:
    buf *= 0.98 / peak

tmp_wav = os.path.join(tmp, "mix_raw.wav")
sf.write(tmp_wav, buf.astype(np.float32), SR)
final_wav = os.path.join(OUT_DIR, "mix_final.wav")
run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp_wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", final_wav])

def srt_time(sec):
    ms = int(round(sec * 1000))
    h = ms // 3600000; ms %= 3600000
    m = ms // 60000; ms %= 60000
    s = ms // 1000; ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

srt_path = os.path.join(OUT_DIR, "captions.srt")
with open(srt_path, "w", encoding="utf-8") as f:
    for i, (a, b, text) in enumerate(CAPTIONS, 1):
        f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n")

print("AUDIO_READY:", final_wav)
print("CAPTIONS_READY:", srt_path)