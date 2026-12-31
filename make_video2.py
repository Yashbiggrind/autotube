r"""
make_video2.py - AutoTube photoreal macro pipeline (free tools)
Usage:  python .\make_video2.py "How to remove gum from carpet" [--resume]
Your own pictures/clips: put them in .\my_shots\ as shot_01.png / shot_01.mp4 ...
Prompts for every shot are written to work2\prompts.txt
"""
import os, sys, json, re, shutil, subprocess, asyncio, argparse, zlib, time
import urllib.request, urllib.parse

from llm_chain import call_llm

# ------------------------------------------------------------------ settings
W, H, FPS = 1080, 1920, 30
VOICE = "en-US-AndrewNeural"      # also try: en-US-GuyNeural, en-US-ChristopherNeural
RATE, PITCH = "+4%", "+0Hz"
WORK = os.path.abspath("work2")
MY_SHOTS = os.path.abspath("my_shots")

STYLE = ("photorealistic 3D render, extreme macro lens, shallow depth of field, "
         "glossy materials with subsurface scattering, rich saturated colors, "
         "soft cinematic lighting, razor sharp micro detail, vertical 9:16, "
         "no text, no watermark")

GRADE = ("eq=contrast=1.07:saturation=1.2:gamma=0.98,"
         "unsharp=5:5:0.7:5:5:0.0,"
         "split[ga][gb];[gb]gblur=sigma=20,eq=brightness=-0.1[gbl];"
         "[ga][gbl]blend=all_mode=screen:all_opacity=0.22,"
         "vignette=angle=PI/5")
GRAIN = "noise=alls=4:allf=t"

MOTIONS = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "handheld"]

PROMPT = """You are the director of viral, oddly-satisfying "how to / did you know" YouTube Shorts
in a photoreal 3D miniature-macro style (giant hands, tiny objects, one consistent room).
Topic: {topic}

Return ONLY valid JSON (no markdown) in exactly this shape:
{{
 "title": "short catchy title",
 "hero": "one sentence: the recurring main subject (colour, material, size)",
 "world": "one sentence: the single consistent environment (room, floor, wall colour, light)",
 "shots": [
   {{"say": "3-8 spoken words", "image": "one sentence: what the camera sees", "motion": "push_in"}}
 ]
}}

RULES:
- 14 to 18 shots. All "say" lines joined must read as ONE smooth script of 60-90 words.
- Shot 1 is a hook. The last shot is a satisfying payoff. Simple spoken English, no emojis.
- "image" = ONE concrete physical moment (a finger pressing, an object up close, ice melting,
  a spoon scooping...). Vary framing: extreme macro, low angle, top-down, medium.
  Never ask for text, letters, logos or labels inside the picture.
- "motion" is one of: push_in, pull_out, pan_left, pan_right, tilt_up, handheld. Vary them.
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
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", path]).stdout.strip()
    return float(out)


def extract_json(text):
    text = text.replace("```json", "").replace("```", "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON found")
    return json.loads(text[a:b + 1])


# ------------------------------------------------------------------ 1. plan
def get_plan(topic):
    last = None
    for attempt in range(1, 5):
        try:
            plan = extract_json(call_llm(PROMPT.format(topic=topic)))
            shots = plan["shots"]
            assert 6 <= len(shots) <= 24, f"bad shot count {len(shots)}"
            plan.setdefault("hero", "a small glossy pink object")
            plan.setdefault("world", "a blue carpeted room with soft window light")
            for s in shots:
                assert s.get("say", "").strip(), "shot without 'say'"
                s["say"] = s["say"].strip()
                s.setdefault("image", s["say"])
                if s.get("motion") not in MOTIONS:
                    s["motion"] = MOTIONS[len(plan["shots"]) % len(MOTIONS)]
            return plan
        except Exception as e:
            last = e
            print(f"  plan attempt {attempt} failed: {e}")
    raise RuntimeError(f"LLM could not produce a valid plan: {last}")


def full_prompt(plan, shot):
    return f"{shot['image']}. Main subject: {plan['hero']}. Setting: {plan['world']}. {STYLE}"[:900]


# ------------------------------------------------------------------ 2. voice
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
    n_chars = sum(len(t) + 1 for t in toks) or 1
    out, t = [], 0.0
    for tok in toks:
        d = total * (len(tok) + 1) / n_chars
        out.append((tok, t, t + d))
        t += d
    return out


def shot_starts(shots, words, total):
    counts = [len(s["say"].split()) for s in shots]
    if not (words and len(words) == sum(counts)):
        words = spread_words(" ".join(s["say"] for s in shots), total)
    starts, k = [], 0
    for c in counts:
        starts.append(words[k][1])
        k += c
    starts[0] = 0.0
    return starts


# ------------------------------------------------------------------ 3. visuals
def find_user_shot(i):
    for ext in ("mp4", "mov", "webm", "png", "jpg", "jpeg", "webp"):
        p = os.path.join(MY_SHOTS, f"shot_{i:02d}.{ext}")
        if os.path.exists(p):
            return p
    return None


def gen_image(prompt, path, seed):
    import imagegen
    imagegen.generate(prompt, path, seed, 768, 1344)


def get_visual(i, plan, shot, seed):
    mine = find_user_shot(i)
    if mine:
        return mine
    path = os.path.join(WORK, "shots", f"shot_{i:02d}.png")
    if not (os.path.exists(path) and os.path.getsize(path) > 20000):
        gen_image(full_prompt(plan, shot), path, seed)
    return path


# ------------------------------------------------------------------ 4. motion + look
def motion_vf(motion, D):
    p = f"min(t/{D:.3f},1)"
    e = f"({p}*{p}*(3-2*{p}))"
    ZM = 1.25
    pre = (f"scale={int(W * ZM)}:{int(H * ZM)}:force_original_aspect_ratio=increase:flags=lanczos,"
           f"crop={int(W * ZM)}:{int(H * ZM)}")
    if motion in ("push_in", "pull_out"):
        z0, z1 = (1.0, 1.2) if motion == "push_in" else (1.2, 1.0)
        z = f"({z0}+({z1}-{z0})*{e})"
        return (f"{pre},scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame:flags=bicubic,"
                f"crop={W}:{H},setsar=1")
    if motion == "pan_left":
        return f"{pre},crop={W}:{H}:x='(iw-ow)*(1-{e})':y='(ih-oh)/2',setsar=1"
    if motion == "pan_right":
        return f"{pre},crop={W}:{H}:x='(iw-ow)*{e}':y='(ih-oh)/2',setsar=1"
    if motion == "tilt_up":
        return f"{pre},crop={W}:{H}:x='(iw-ow)/2':y='(ih-oh)*(1-{e})',setsar=1"
    return (f"{pre},crop={W}:{H}:"
            f"x='(iw-ow)/2+(iw-ow)*0.30*sin(2*PI*0.7*t)':"
            f"y='(ih-oh)/2+(ih-oh)*0.30*sin(2*PI*0.9*t+1)',setsar=1")


def build_clip(visual, motion, D, out):
    enc = ["-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "17",
           "-pix_fmt", "yuv420p", "-an", out]
    if visual.lower().endswith((".mp4", ".mov", ".webm")):
        cd = ffprobe_duration(visual)
        f = min(max(D / cd, 1.0), 2.5)
        vf = (f"setpts={f:.4f}*PTS,fps={FPS},"
              f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={W}:{H},setsar=1,{GRADE},format=yuv420p")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", visual,
               "-t", f"{D:.3f}", "-vf", vf] + enc
    else:
        vf = f"{motion_vf(motion, D)},{GRADE},format=yuv420p"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS),
               "-t", f"{D:.3f}", "-i", visual, "-vf", vf] + enc
    run(cmd)


# ------------------------------------------------------------------ 5. captions
def ass_time(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(words, path):
    fs = int(H * 0.040)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial,{fs},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{max(3, fs // 10)},1,2,60,60,{int(H * 0.035)},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines, i = [], 0
    while i < len(words):
        n = 2 if len(words) - i != 3 else 3
        grp = words[i:i + n]
        i += n
        text = " ".join(g[0] for g in grp).replace("{", "").replace("}", "")
        end = grp[-1][2] if i >= len(words) else words[i][1]
        lines.append(f"Dialogue: 0,{ass_time(grp[0][1])},{ass_time(end)},Default,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")


# ------------------------------------------------------------------ 6. audio + final
def make_whoosh(path):
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "anoisesrc=d=0.45:c=pink:r=44100:a=0.6",
         "-af", "highpass=f=300,lowpass=f=5000,afade=t=in:st=0:d=0.22,afade=t=out:st=0.22:d=0.23",
         path])


def final_encode(total, cuts, final):
    music = os.path.abspath("music.mp3")
    have_music = os.path.exists(music)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4", "-i", "voice.mp3", "-i", "whoosh.wav"]
    if have_music:
        cmd += ["-stream_loop", "-1", "-i", music]

    fc = ["[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo[voice]"]
    n = len(cuts)
    mix = "[voice]"
    k = 1
    if n:
        fc.append("[2:a]aresample=44100,aformat=channel_layouts=stereo,asplit=%d%s" %
                  (n, "".join(f"[s{i}]" for i in range(n))))
        for i, c in enumerate(cuts):
            ms = int(max(0.0, c - 0.12) * 1000)
            fc.append(f"[s{i}]adelay={ms}|{ms},volume=0.20[w{i}]")
            mix += f"[w{i}]"
        k += n
    if have_music:
        fc.append("[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.10[mus]")
        mix += "[mus]"
        k += 1
    fc.append(f"{mix}amix=inputs={k}:normalize=0:duration=longest,alimiter=limit=0.95[aout]")

    cmd += ["-filter_complex", ";".join(fc),
            "-vf", f"{GRAIN},subtitles=captions.ass",
            "-map", "0:v", "-map", "[aout]",
            "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final]
    run(cmd, cwd=WORK)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", nargs="*")
    ap.add_argument("--resume", action="store_true",
                    help="reuse plan, voice and already-generated pictures in .\\work2")
    ap.add_argument("--prompts-only", action="store_true", help="only write prompts.txt, make no pictures")
    args = ap.parse_args()
    topic = " ".join(args.topic) or "how to remove gum from carpet"
    seed = zlib.crc32(topic.encode("utf-8")) % 100000

    plan_p = os.path.join(WORK, "plan.json")
    voice_p = os.path.join(WORK, "voice.mp3")
    words_p = os.path.join(WORK, "words.json")

    if args.resume and os.path.exists(plan_p):
        print("[1/5] Resuming: reusing saved plan")
        plan = json.load(open(plan_p, encoding="utf-8"))
    else:
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        print(f"[1/5] Writing script for: {topic}")
        plan = get_plan(topic)
        json.dump(plan, open(plan_p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    os.makedirs(os.path.join(WORK, "shots"), exist_ok=True)
    shots = plan["shots"]
    print(f"      {len(shots)} shots")

    with open(os.path.join(WORK, "prompts.txt"), "w", encoding="utf-8") as f:
        for i, s in enumerate(shots, 1):
            f.write(f"shot_{i:02d}  say: {s['say']}\n  IMAGE PROMPT: {full_prompt(plan, s)}\n"
                    f"  MOTION PROMPT: slow {s['motion'].replace('_', ' ')} camera move, subtle realistic motion\n\n")

    if args.prompts_only:
        print("Prompts saved in work2/prompts.txt. Make the pictures, save them in my_shots as shot_01.png ..., then run again with --resume")
        return

    print("[2/5] Voice-over")
    text = " ".join(s["say"] for s in shots)
    if args.resume and os.path.exists(voice_p) and os.path.exists(words_p):
        total = ffprobe_duration(voice_p)
        words = [tuple(w) for w in json.load(open(words_p, encoding="utf-8"))]
    else:
        total, words = make_voice(text, voice_p)
        json.dump(words, open(words_p, "w", encoding="utf-8"))
    if not words or len(words) != len(text.split()):
        words = spread_words(text, total)

    starts = shot_starts(shots, words, total)
    total_video = total + 0.4
    durs = []
    for i, st in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else total_video
        durs.append(max(0.8, end - st))
    total_video = sum(durs)

    print("[3/5] Pictures + animated clips")
    clips = []
    for i, (s, D) in enumerate(zip(shots, durs), 1):
        print(f"      shot {i}/{len(shots)}  ({D:.1f}s, {s['motion']})")
        visual = get_visual(i, plan, s, seed)
        clip = os.path.join(WORK, f"clip_{i:02d}.mp4")
        build_clip(visual, s["motion"], D, clip)
        clips.append(clip)

    print("[4/5] Joining + captions")
    with open(os.path.join(WORK, "clips.txt"), "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + os.path.basename(c) + "'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", "clips.txt", "-c", "copy", "joined.mp4"], cwd=WORK)
    write_ass(words, os.path.join(WORK, "captions.ass"))
    make_whoosh(os.path.join(WORK, "whoosh.wav"))

    print("[5/5] Mixing sound + final encode")
    cuts, acc = [], 0.0
    for D in durs[:-1]:
        acc += D
        cuts.append(acc)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", plan.get("title", topic))[:50] or "video"
    final = os.path.abspath(f"{safe}_v2.mp4")
    final_encode(total_video, cuts, final)
    print(f"\nDONE -> {final}")
    print("Prompts for every shot (for better generators): work2\\prompts.txt")


if __name__ == "__main__":
    main()
