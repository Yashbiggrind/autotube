r"""
make_anim.py - AutoTube fully-animated anime narrator videos (100% code-drawn, no AI image service)

  python .\make_anim.py "Why octopuses have three hearts" --preview     (fast low-res test)
  python .\make_anim.py "Why octopuses have three hearts"               (full 1080x1920)
  add --resume to reuse the saved plan, voices and finished scenes in .\work3

Needs: anim_core.py, anim_char.py, llm_chain.py in the same folder; pip install edge-tts pillow numpy
"""
import os, sys, json, re, shutil, subprocess, asyncio, argparse, math, random

import numpy as np
from PIL import Image, ImageDraw

import anim_core as core
from anim_core import R, UD, make_bg, draw_particles, get_sprite, get_font, ease_out_back, \
    ease_out_cubic, ease_in_out, ease_out_bounce, clamp01
from anim_char import draw_character, EMO
from llm_chain import call_llm

FPS = 30
VOICE, RATE, PITCH = "en-US-JennyNeural", "+6%", "+2Hz"
LEAD, TAIL = 0.15, 0.35
WORK = os.path.abspath("work3")

BGS = list(core.BGS)
EMOS = list(EMO)
GESTURES = ["none", "wave", "cheer", "think", "point"]
CAMS = ["zoom_in", "zoom_out", "none"]
ANIMS = ["pop", "bounce", "float", "spin", "shake", "slide_left", "slide_right", "pulse", "swing", "grow"]
SLOTS = {"top_left": (285, 430), "top_center": (540, 410), "top_right": (795, 430),
         "mid_left": (285, 750), "mid_center": (540, 715), "mid_right": (795, 750)}
SIZES = {"small": 230, "medium": 340, "large": 440}

PROMPT = """You are the director of a fully animated anime-style YouTube Short.
A cute anime narrator girl talks to the viewer, and objects pop up on screen exactly when she says their names.
Topic: {topic}

Return ONLY valid JSON (no markdown) in exactly this shape:
{{
 "title": "short catchy title",
 "scenes": [
  {{"say": "1-2 short spoken sentences, 8-18 words",
    "bg": "sky", "emotion": "happy", "gesture": "none", "camera": "zoom_in",
    "title": "",
    "objects": [{{"emoji": "(one emoji character)", "on": "octopus", "slot": "mid_center", "size": "large", "anim": "pop"}}]}}
 ]
}}

RULES:
- 7 to 9 scenes. All "say" lines together: 90-130 words, one smooth story with a hook first and a
  "follow for more" ending. Scene 1: greet the viewer with gesture "wave".
- "bg" is one of: {bgs}. Change it when the mood changes.
- "emotion" is one of: {emos}. "gesture" is one of: {gestures}. "camera" is one of: {cams}.
- "title": optional big on-screen text of 1-3 words (or empty string).
- "objects": 1 to 3 per scene. Every object is ONE standard emoji for a noun that appears in that scene's
  "say" text, and "on" is that exact spoken word (lowercase, one word). Use plain single emoji only
  (no flags, no skin tones, no combined people).
- "slot" is one of: top_left, top_center, top_right, mid_left, mid_center, mid_right (never reuse a slot in one scene).
- "size" is one of: small, medium, large. "anim" is one of: {anims}.
"""


# ------------------------------------------------------------------ helpers
def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print("COMMAND FAILED:", " ".join(str(c) for c in cmd)[:300])
        print(r.stderr[-1800:])
        raise RuntimeError("ffmpeg/ffprobe failed")
    return r


def ffprobe_duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=nw=1:nk=1", path]).stdout.strip())


def extract_json(text):
    text = text.replace("```json", "").replace("```", "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON found")
    return json.loads(text[a:b + 1])


def pick(v, allowed, default):
    return v if v in allowed else default


# ------------------------------------------------------------------ plan
def clean_plan(plan):
    scenes = plan["scenes"]
    assert 3 <= len(scenes) <= 14, f"bad scene count {len(scenes)}"
    for i, s in enumerate(scenes):
        assert str(s.get("say", "")).strip(), "scene without 'say'"
        s["say"] = s["say"].strip()
        s["bg"] = pick(s.get("bg"), BGS, BGS[i % len(BGS)])
        s["emotion"] = pick(s.get("emotion"), EMOS, "happy")
        s["gesture"] = pick(s.get("gesture"), GESTURES, "wave" if i == 0 else "none")
        s["camera"] = pick(s.get("camera"), CAMS, "zoom_in")
        s["title"] = str(s.get("title") or "").strip()[:28]
        used, objs = set(), []
        for o in (s.get("objects") or [])[:4]:
            em = str(o.get("emoji", "")).strip()
            if not em or all(ord(c) < 0x2000 for c in em):
                continue
            slot = o.get("slot")
            if slot not in SLOTS or slot in used:
                free = [k for k in SLOTS if k not in used]
                if not free:
                    continue
                slot = free[0]
            used.add(slot)
            objs.append(dict(emoji=em, on=str(o.get("on", "")), slot=slot,
                             size=pick(o.get("size"), SIZES, "medium"),
                             anim=pick(o.get("anim"), ANIMS, "pop")))
        s["objects"] = objs
    return plan


def get_plan(topic):
    last = None
    for attempt in range(1, 5):
        try:
            raw = call_llm(PROMPT.format(topic=topic, bgs=", ".join(BGS), emos=", ".join(EMOS),
                                         gestures=", ".join(GESTURES), cams=", ".join(CAMS),
                                         anims=", ".join(ANIMS)))
            return clean_plan(extract_json(raw))
        except Exception as e:
            last = e
            print(f"  plan attempt {attempt} failed: {e}")
    raise RuntimeError(f"LLM could not produce a valid plan: {last}")


# ------------------------------------------------------------------ voice
async def _tts(text, mp3_path):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH)
    words = []
    with open(mp3_path, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7))
    return words


def make_voice(text, mp3_path):
    words = asyncio.run(_tts(text, mp3_path))
    return ffprobe_duration(mp3_path), words


def spread_words(text, total):
    toks = text.split()
    n = sum(len(t) + 1 for t in toks) or 1
    out, t = [], 0.0
    for tok in toks:
        d = total * (len(tok) + 1) / n
        out.append((tok, t, t + d))
        t += d
    return out


def mouth_envelope(mp3, dur, nframes):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp3, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    win = 16000 // FPS
    lead = int(LEAD * 16000)
    a = np.concatenate([np.zeros(lead, np.float32), a])
    need = nframes * win
    a = np.pad(a, (0, max(0, need - len(a))))[:need]
    rms = np.sqrt((a.reshape(nframes, win) ** 2).mean(axis=1))
    ref = np.percentile(rms[rms > 1e-4], 90) if (rms > 1e-4).any() else 1.0
    env = np.clip(rms / max(ref, 1e-4), 0, 1)
    env = np.convolve(env, [0.25, 0.5, 0.25], mode="same")
    env[env < 0.12] = 0.0
    return env


def find_word_time(on, words, fallback):
    key = re.sub(r"[^a-z]", "", on.lower())
    if key:
        for w, s, e in words:
            ww = re.sub(r"[^a-z]", "", w.lower())
            if ww and (ww == key or (len(key) >= 4 and len(ww) >= 4 and (ww[:4] == key[:4]))):
                return s
    return fallback


# ------------------------------------------------------------------ objects + title
def anim_state(kind, ts):
    """Transform of an object ts seconds after it appears: dx, dy (units), scale, angle, alpha."""
    ap = ease_out_back(ts / 0.5)
    sc, dx, dy, ang, al = max(ap, 0.001), 0.0, 0.0, 0.0, clamp01(ts / 0.15)
    if kind == "pop":
        dy = math.sin(ts * 2.0) * 10
    elif kind == "bounce":
        sc = 1.0
        dy = -(1 - ease_out_bounce(ts / 0.7)) * 520 if ts < 0.7 else -abs(math.sin((ts - 0.7) * 3.0)) * 46
    elif kind == "float":
        dy = math.sin(ts * 1.6) * 28
        ang = math.sin(ts * 1.1) * 5
    elif kind == "spin":
        ang = (ts * 170) % 360
    elif kind == "shake":
        dx = math.sin(ts * 38) * 9
    elif kind in ("slide_left", "slide_right"):
        sc = 1.0
        dx = (-1 if kind == "slide_left" else 1) * (1 - ease_out_cubic(ts / 0.6)) * 760
    elif kind == "pulse":
        sc *= 1 + 0.11 * abs(math.sin(ts * 4.2))
    elif kind == "swing":
        ang = math.sin(ts * 3) * 18
    elif kind == "grow":
        sc *= 1 + 0.06 * min(ts, 4)
    return dx, dy, sc, ang, al


def prep_objects(sc, words):
    out = []
    for i, o in enumerate(sc["objects"]):
        sp = get_sprite(o["emoji"])
        target = SIZES[o["size"]]
        cx, cy = SLOTS[o["slot"]]
        if o["slot"] not in ("top_center", "mid_center") and o["size"] == "large":
            target = SIZES["medium"]
        k = target * R.S / max(sp.width, sp.height)
        base = sp.resize((max(2, int(sp.width * k)), max(2, int(sp.height * k))), Image.LANCZOS)
        t0 = max(0.0, find_word_time(o["on"], words, 0.4 + i * 0.7) - 0.05)
        out.append(dict(img=base, cx=cx, cy=cy, t0=t0, anim=o["anim"]))
    return out


def draw_objects(canvas, objs, t):
    for o in objs:
        ts = t - o["t0"]
        if ts < 0:
            continue
        dx, dy, s, ang, al = anim_state(o["anim"], ts)
        im = o["img"]
        if abs(s - 1) > 0.01:
            im = im.resize((max(2, int(im.width * s)), max(2, int(im.height * s))), Image.BILINEAR)
        if abs(ang) > 0.5:
            im = im.rotate(ang, resample=Image.BICUBIC, expand=True)
        if al < 0.99:
            a = im.getchannel("A").point(lambda p: int(p * al))
            im = im.copy()
            im.putalpha(a)
        x = int((o["cx"] + dx) * R.S - im.width / 2)
        y = int((o["cy"] + dy) * R.S - im.height / 2)
        canvas.paste(im, (x, y), im)


def make_title(text):
    if not text:
        return None
    text = text.upper()
    size = 150
    while size > 60:
        f = get_font(size * R.S)
        l, t, r, b = f.getbbox(text, stroke_width=int(12 * R.S))
        if (r - l) <= 960 * R.S:
            break
        size -= 8
    pad = int(30 * R.S)
    im = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=(255, 255, 255, 255),
                            stroke_width=int(12 * R.S), stroke_fill=(40, 24, 80, 255))
    return im


# ------------------------------------------------------------------ one scene -> clip.mp4 (with audio)
def render_scene(idx, sc, dur, mp3, words, out_mp4):
    n = int(round(dur * FPS))
    bg, pkind, parts = make_bg(sc["bg"], seed=idx * 7 + 3)
    env = mouth_envelope(mp3, dur, n)
    objs = prep_objects(sc, words)
    title = make_title(sc["title"])
    rng = random.Random(idx * 101)
    blinks, tb = [], rng.uniform(0.8, 2.0)
    while tb < dur:
        blinks.append(tb)
        tb += rng.uniform(2.0, 4.0)
    side = [540, 330, 750][idx % 3]
    aside = 1 if side <= 540 else -1
    emo, gest, cam = sc["emotion"], sc["gesture"], sc["camera"]
    white = Image.new("RGB", (R.W, R.H), (255, 255, 255))

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{R.W}x{R.H}", "-r", str(FPS), "-i", "-",
           "-i", mp3,
           "-af", f"aformat=channel_layouts=stereo,adelay={int(LEAD * 1000)}|{int(LEAD * 1000)},apad",
           "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for f in range(n):
            t = f / FPS
            canvas = bg.copy()
            draw_particles(canvas, pkind, parts, t)
            if emo in ("surprised", "excited"):
                u = UD(canvas)
                for k in range(18):
                    a0 = math.radians(k * 20 + t * 10)
                    a1 = a0 + math.radians(7)
                    u.poly([(540, 700), (540 + 1700 * math.cos(a0), 700 + 1700 * math.sin(a0)),
                            (540 + 1700 * math.cos(a1), 700 + 1700 * math.sin(a1))], fill=(255, 255, 255, 34))
            draw_objects(canvas, objs, t)
            closed = 0.0
            for b in blinks:
                d = abs(t - b)
                if d < 0.09:
                    closed = max(closed, 1 - d / 0.09)
            g = gest if (gest != "wave" or t < 3.0) else "none"
            draw_character(canvas, side, 1180, t, emo, g, aside, float(env[min(f, n - 1)]), closed)
            if title is not None:
                ts = t - 0.1
                if ts > 0:
                    s = max(ease_out_back(ts / 0.4), 0.01)
                    im = title.resize((max(2, int(title.width * s)), max(2, int(title.height * s))), Image.BILINEAR)
                    canvas.paste(im, (int(540 * R.S - im.width / 2), int(190 * R.S - im.height / 2)), im)
            p = f / max(1, n - 1)
            z = 1.0 + (0.07 * ease_in_out(p) if cam == "zoom_in" else
                       0.07 * (1 - ease_in_out(p)) if cam == "zoom_out" else 0.0)
            w, h = R.CW / z, R.CH / z
            x0 = (R.CW - w) / 2 + math.sin(t * 0.8) * 6 * R.SS
            x0 = min(max(x0, 0.0), R.CW - w)
            y0 = min(max((R.CH - h) / 2, 0.0), R.CH - h)
            frame = canvas.resize((R.W, R.H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))
            if idx > 0 and t < 0.14:
                frame = Image.blend(frame, white, 0.35 * (1 - t / 0.14))
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        proc.wait()
    if proc.returncode != 0:
        print(err[-1500:])
        raise RuntimeError(f"scene {idx + 1} encode failed")


# ------------------------------------------------------------------ captions + final
def ass_time(t):
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(words, path):
    fs = int(R.H * 0.046)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {R.W}
PlayResY: {R.H}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial,{fs},&H00FFFFFF,&H000000FF,&H00301828,&H64000000,-1,0,0,0,100,100,0,0,1,{max(4, fs // 7)},1,2,60,60,{int(R.H * 0.045)},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines, i = [], 0
    while i < len(words):
        n = 2 if len(words) - i != 3 else 3
        grp = words[i:i + n]
        i += n
        text = " ".join(g[0] for g in grp).replace("{", "").replace("}", "")
        end = grp[-1][2] if i >= len(words) else min(words[i][1], grp[-1][2] + 0.4)
        lines.append(f"Dialogue: 0,{ass_time(grp[0][1])},{ass_time(end)},Default,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")


def make_whoosh(path):
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=0.45:c=pink:r=44100:a=0.6",
         "-af", "highpass=f=300,lowpass=f=5000,afade=t=in:st=0:d=0.22,afade=t=out:st=0.22:d=0.23", path])


def final_encode(total, cuts, final):
    music = os.path.abspath("music.mp3")
    have_music = os.path.exists(music)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4", "-i", "whoosh.wav"]
    if have_music:
        cmd += ["-stream_loop", "-1", "-i", music]
    fc = ["[0:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo[voice]"]
    n, mix, k = len(cuts), "[voice]", 1
    if n:
        fc.append("[1:a]aresample=44100,aformat=channel_layouts=stereo,asplit=%d%s" %
                  (n, "".join(f"[s{i}]" for i in range(n))))
        for i, c in enumerate(cuts):
            ms = int(max(0.0, c - 0.1) * 1000)
            fc.append(f"[s{i}]adelay={ms}|{ms},volume=0.18[w{i}]")
            mix += f"[w{i}]"
        k += n
    if have_music:
        fc.append("[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.10[mus]")
        mix += "[mus]"
        k += 1
    fc.append(f"{mix}amix=inputs={k}:normalize=0:duration=longest,alimiter=limit=0.95[aout]")
    cmd += ["-filter_complex", ";".join(fc), "-vf", "subtitles=captions.ass",
            "-map", "0:v", "-map", "[aout]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final]
    run(cmd, cwd=WORK)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", nargs="*")
    ap.add_argument("--preview", action="store_true", help="fast 540x960 test render")
    ap.add_argument("--resume", action="store_true", help="reuse plan, voices and finished scenes in .\\work3")
    args = ap.parse_args()
    topic = " ".join(args.topic) or "why octopuses have three hearts"
    core.set_res(540, 960, 2) if args.preview else core.set_res(1080, 1920, 2)

    plan_p = os.path.join(WORK, "plan.json")
    if args.resume and os.path.exists(plan_p):
        print("[1/4] Resuming: reusing saved plan")
        plan = json.load(open(plan_p, encoding="utf-8"))
    else:
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        print(f"[1/4] Writing the script for: {topic}")
        plan = get_plan(topic)
        json.dump(plan, open(plan_p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    scenes = plan["scenes"]
    print(f"      {len(scenes)} scenes")

    clips, all_words, cuts, acc = [], [], [], 0.0
    for i, sc in enumerate(scenes):
        sdir = os.path.join(WORK, f"scene_{i + 1:02d}")
        os.makedirs(sdir, exist_ok=True)
        mp3, wp, clip = (os.path.join(sdir, "voice.mp3"), os.path.join(sdir, "words.json"),
                         os.path.join(sdir, f"clip_{R.W}.mp4"))
        if args.resume and os.path.exists(mp3) and os.path.exists(wp):
            a_dur = ffprobe_duration(mp3)
            words = [tuple(w) for w in json.load(open(wp, encoding="utf-8"))]
        else:
            a_dur, words = make_voice(sc["say"], mp3)
            json.dump(words, open(wp, "w", encoding="utf-8"))
        if not words or abs(len(words) - len(sc["say"].split())) > 2:
            words = spread_words(sc["say"], a_dur)
        words = [(w, s + LEAD, e + LEAD) for (w, s, e) in words]
        dur = round(a_dur + LEAD + TAIL, 3)
        if args.resume and os.path.exists(clip) and os.path.getsize(clip) > 10000:
            print(f"[2/4] Scene {i + 1}/{len(scenes)}: already done")
            dur = ffprobe_duration(clip)
        else:
            print(f"[2/4] Scene {i + 1}/{len(scenes)}: animating {dur:.1f}s ({sc['bg']}, {sc['emotion']})")
            render_scene(i, sc, dur, mp3, words, clip)
        clips.append(clip)
        all_words += [(w, s + acc, e + acc) for (w, s, e) in words]
        if i > 0:
            cuts.append(acc)
        acc += dur

    print("[3/4] Joining scenes + captions")
    with open(os.path.join(WORK, "clips.txt"), "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + os.path.relpath(c, WORK).replace("\\", "/") + "'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "clips.txt",
         "-c", "copy", "joined.mp4"], cwd=WORK)
    write_ass(all_words, os.path.join(WORK, "captions.ass"))
    make_whoosh(os.path.join(WORK, "whoosh.wav"))

    print("[4/4] Final mix")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", plan.get("title", topic))[:50] or "video"
    final = os.path.abspath(f"{safe}_anim{'_preview' if args.preview else ''}.mp4")
    final_encode(acc, cuts, final)
    print(f"\nDONE -> {final}")


if __name__ == "__main__":
    main()
