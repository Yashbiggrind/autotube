"""
make_video.py  -  AutoTube pipeline (free):
  LLM -> JSON scenes -> edge-tts voice -> Blender render per scene
  -> FFmpeg clips -> concat -> burned-in captions (+ optional music.mp3)

Usage:
  python make_video.py "Why octopuses have three hearts"
  python make_video.py "Why octopuses have three hearts" --preview   (fast, small)
"""
import os, sys, json, re, shutil, subprocess, asyncio, argparse
from llm_chain import call_llm

BLENDER_PATH = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
VOICE = "en-US-ChristopherNeural"   # deep storyteller voice. Try en-US-GuyNeural too
RATE = "-6%"
PITCH = "-4Hz"
FPS = 24          # final video frame rate
RENDER_FPS = 12   # Blender renders at this rate (half the frames); ffmpeg duplicates up to FPS
WORK = os.path.abspath("work")


# ------------------------------------------------------------------ 1. script
PROMPT = """You are a viral YouTube Shorts writer and 3D scene director.
Topic: {topic}

Return ONLY valid JSON (no markdown, no comments) in exactly this shape:
{{
 "title": "short catchy title",
 "scenes": [
  {{
   "narration": "1-2 short punchy sentences spoken in this scene",
   "bg": "#0b1d3a",
   "motion": "orbit",
   "objects": [
     {{"type":"heart","pos":[0,0,1.5],"scale":[1.2,1.2,1.2],"rot":[0,0,0],"color":"#ff3b5c","anim":"pulse"}}
   ]
  }}
 ]
}}

RULES:
- 6 to 8 scenes. Total narration about 90-120 words (~40 seconds).
- Scene 1 is a shocking hook question or fact. Last scene is a twist or punchline.
- Short sentences. Simple spoken English. No emojis.
- "motion" is one of: orbit, zoom_in, zoom_out, pan_up. Vary it between scenes.
- "type" is one of: sphere, cube, cylinder, cone, torus, heart, tentacle.
  heart: scale[0] is size. tentacle: pos is its base, scale[0]=base thickness,
  scale[2]=length, rot[2]=direction angle in degrees.
- "anim" is one of: none, spin, pulse, float.
- 3 to 12 objects per scene. Coordinates: x,y in -3..3, z is UP and must be >= 0.
  The floor is at z=0, so a sphere of radius 1 sits at z=1.
- Build the subject from several shapes (e.g. an octopus = big sphere head + 8 tentacles
  around it + 2 small white eye spheres + 3 pulsing hearts shown in another scene).
- Use bold, saturated colors that contrast with "bg". Dark moody bg (deep blue, purple,
  near-black) for mystery topics, bright cyan bg for fun science.
"""


def extract_json(text):
    text = text.replace("```json", "").replace("```", "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON found")
    return json.loads(text[a:b + 1])


def get_plan(topic):
    last = None
    for attempt in range(1, 5):
        try:
            raw = call_llm(PROMPT.format(topic=topic))
            plan = extract_json(raw)
            scenes = plan["scenes"]
            assert 3 <= len(scenes) <= 12, "bad scene count"
            for s in scenes:
                assert s.get("narration"), "scene without narration"
                s.setdefault("objects", [])
                s.setdefault("bg", "#0b1d3a")
                s.setdefault("motion", "orbit")
            return plan
        except Exception as e:
            last = e
            print(f"  plan attempt {attempt} failed: {e}")
    raise RuntimeError(f"LLM could not produce a valid plan: {last}")


# ------------------------------------------------------------------ 2. voice
def ffprobe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True).stdout.strip()
    return float(out)


async def _tts(text, mp3_path):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions only emit word boundaries by default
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
    dur = ffprobe_duration(mp3_path)
    if not words:  # fallback: spread words evenly
        toks = text.split()
        step = dur / max(1, len(toks))
        words = [(w, i * step, (i + 1) * step) for i, w in enumerate(toks)]
    return dur, words


# ------------------------------------------------------------------ 3. render
def render_scene(idx, scene, duration, preview):
    sdir = os.path.join(WORK, f"scene_{idx:02d}")
    frames = os.path.join(sdir, "frames")
    shutil.rmtree(frames, ignore_errors=True)
    os.makedirs(frames, exist_ok=True)

    cfg = {
        "duration": duration,
        "fps": RENDER_FPS,
        "bg": scene["bg"],
        "motion": scene["motion"],
        "objects": scene["objects"],
        "res": [540, 960] if preview else [1080, 1920],
        "samples": 8 if preview else 32,
    }
    cfg_path = os.path.join(sdir, "scene.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)

    here = os.path.dirname(os.path.abspath(__file__))
    cmd = [BLENDER_PATH, "-b", "--python", os.path.join(here, "blender_scene.py"),
           "--", cfg_path, frames]
    res = subprocess.run(cmd, capture_output=True, text=True)
    pngs = [p for p in os.listdir(frames) if p.endswith(".png")]
    if not pngs:
        print("Blender failed. Last output:")
        print((res.stdout + res.stderr)[-1500:])
        raise RuntimeError(f"scene {idx} render failed")
    return sdir, frames


def make_clip(sdir, frames, mp3, duration, out_mp4):
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-framerate", str(RENDER_FPS), "-i", os.path.join(frames, "f_%04d.png"),
           "-i", mp3,
           "-af", "apad", "-t", f"{duration:.3f}",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-ar", "44100", "-ac", "2", out_mp4]
    subprocess.run(cmd, check=True)


# ------------------------------------------------------------------ 4. captions
def ass_time(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(all_words, path, res):
    w, h = res
    fs = int(h * 0.055)
    margin_v = int(h * 0.30)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial Black,{fs},&H0000FFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(3, fs // 12)},2,2,60,60,{margin_v},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = []
    chunk = 3
    for i in range(0, len(all_words), chunk):
        grp = all_words[i:i + chunk]
        start, end = grp[0][1], grp[-1][2]
        text = " ".join(g[0] for g in grp).upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", nargs="*")
    ap.add_argument("--preview", action="store_true", help="fast low-res test render")
    ap.add_argument("--resume", action="store_true",
                    help="keep ./work, reuse plan.json and any finished scene clips")
    args = ap.parse_args()
    topic = " ".join(args.topic) or "why octopuses have three hearts"
    res = (540, 960) if args.preview else (1080, 1920)

    plan_path = os.path.join(WORK, "plan.json")
    if args.resume and os.path.exists(plan_path):
        print("[1/4] Resuming: reusing saved plan")
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
    else:
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        print(f"[1/4] Writing script for: {topic}")
        plan = get_plan(topic)
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)
    print(f"      {len(plan['scenes'])} scenes")

    clips, all_words, t_offset = [], [], 0.0
    for i, sc in enumerate(plan["scenes"], 1):
        print(f"[2/4] Scene {i}/{len(plan['scenes'])}: voice + render")
        sdir = os.path.join(WORK, f"scene_{i:02d}")
        os.makedirs(sdir, exist_ok=True)
        mp3 = os.path.join(sdir, "voice.mp3")
        clip = os.path.join(sdir, "clip.mp4")
        a_dur, words = make_voice(sc["narration"], mp3)   # always redo voice: gives caption timings
        if args.resume and os.path.exists(clip) and os.path.getsize(clip) > 10000:
            duration = ffprobe_duration(clip)
            print(f"      scene {i} already done, skipping render")
        else:
            duration = round(a_dur + 0.35, 3)
            _, frames = render_scene(i, sc, duration, args.preview)
            make_clip(sdir, frames, mp3, duration, clip)
            shutil.rmtree(frames, ignore_errors=True)   # free disk space

        clips.append(clip)
        all_words += [(w, s + t_offset, e + t_offset) for (w, s, e) in words]
        t_offset += duration

    print("[3/4] Joining scenes")
    lst = os.path.join(WORK, "clips.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + c.replace("\\", "/") + "'\n")
    joined = os.path.join(WORK, "joined.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c", "copy", joined], check=True)

    print("[4/4] Burning captions")
    write_ass(all_words, os.path.join(WORK, "captions.ass"), res)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", plan.get("title", topic))[:50] or "video"
    final = os.path.abspath(f"{safe}.mp4")

    music = os.path.abspath("music.mp3")
    # run inside WORK so the subtitles filter uses a plain relative path (avoids C:\ escaping bugs)
    if os.path.exists(music):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4",
               "-stream_loop", "-1", "-i", music,
               "-filter_complex",
               "[0:v]subtitles=captions.ass[v];[1:a]volume=0.10[m];[0:a][m]amix=inputs=2:duration=first[a]",
               "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-shortest", final]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4",
               "-vf", "subtitles=captions.ass", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "copy", final]
    subprocess.run(cmd, check=True, cwd=WORK)
    print(f"\nDONE -> {final}")


if __name__ == "__main__":
    main()
