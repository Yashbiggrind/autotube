r"""
make_viral.py - AutoTube "viral facts" Shorts: real stock footage + hook script + pop-in karaoke captions
  python .\make_viral.py "Why octopuses have three hearts"
  add --resume to reuse the saved plan / voice / downloaded footage in .\work4
Needs a free Pexels API key:  $env:PEXELS_API_KEY = "your key"   (pexels.com/api)
"""
import os, sys, json, re, shutil, subprocess, asyncio, argparse, random, time
import urllib.request, urllib.parse

from llm_chain import call_llm

W, H, FPS = 1080, 1920, 30
VOICE, RATE, PITCH = "en-US-AndrewNeural", "+8%", "+0Hz"
WORK = os.path.abspath("work4")
CACHE = os.path.abspath("footage_cache")
GRADE = "eq=contrast=1.08:saturation=1.15,unsharp=5:5:0.6:5:5:0.0,vignette=angle=PI/6"

PROMPT = """You write viral YouTube Shorts / Reels scripts (faceless "mind-blowing facts" style).
Topic: {topic}

Return ONLY valid JSON (no markdown) in exactly this shape:
{{"title": "short catchy title",
  "shots": [{{"say": "4-9 spoken words", "search": "2-3 word stock-video search query"}}]}}

RULES:
- 16 to 20 shots. All "say" lines joined must read as one smooth script of 80-110 words (35-45 seconds).
- Shot 1 is a shocking hook that creates curiosity, max 9 words. Never start with "Did you know".
- Every shot adds a new surprising fact or a twist, so the viewer must keep watching.
- The last shot is a punchline or twist that makes people replay it or comment.
- Short punchy sentences, simple words, no emojis.
- "search" = what a camera would film for that line: concrete, visual English nouns
  (e.g. "octopus underwater", "heart beating", "ocean waves"). No abstract words, no famous people.
"""


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print("COMMAND FAILED:", " ".join(str(c) for c in cmd)[:300])
        print(r.stderr[-1800:])
        raise RuntimeError("ffmpeg/ffprobe failed")
    return r


def dur_of(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=nw=1:nk=1", path]).stdout.strip())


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
            plan = extract_json(call_llm(PROMPT.format(topic=topic)))
            shots = plan["shots"]
            assert 8 <= len(shots) <= 28, f"bad shot count {len(shots)}"
            for s in shots:
                s["say"] = str(s.get("say", "")).strip()
                assert s["say"], "shot without 'say'"
                s["search"] = str(s.get("search") or topic).strip()
            return plan
        except Exception as e:
            last = e
            print(f"  plan attempt {attempt} failed: {e}")
    raise RuntimeError(f"LLM could not produce a valid plan: {last}")


# ------------------------------------------------------------------ voice + timing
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
    return dur_of(mp3_path), words


def spread_words(text, total):
    toks = text.split()
    n = sum(len(t) + 1 for t in toks) or 1
    out, t = [], 0.0
    for tok in toks:
        d = total * (len(tok) + 1) / n
        out.append((tok, t, t + d))
        t += d
    return out


def shot_starts(shots, words):
    counts = [len(s["say"].split()) for s in shots]
    starts, k = [], 0
    for c in counts:
        starts.append(words[k][1])
        k += c
    starts[0] = 0.0
    return starts


# ------------------------------------------------------------------ stock footage (Pexels)
def pexels_search(query):
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("PEXELS_API_KEY is not set. Get a free key at pexels.com/api, then run:  "
                           '$env:PEXELS_API_KEY = "YOUR_KEY"')
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": query, "orientation": "portrait", "size": "medium", "per_page": 10})
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("videos", [])


def pick_link(video):
    files = [f for f in video.get("video_files", [])
             if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 540]
    files.sort(key=lambda f: abs((f.get("width") or 0) - 1080))
    return files[0]["link"] if files else None


def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f)


def get_footage(query, need, used, fallback):
    os.makedirs(CACHE, exist_ok=True)
    for q in (query, " ".join(query.split()[:1]), fallback):
        for attempt in range(2):
            try:
                vids = pexels_search(q)
                break
            except RuntimeError:
                raise
            except Exception:
                vids, _ = [], time.sleep(2)
        fresh = [v for v in vids if v.get("id") not in used]
        fresh.sort(key=lambda v: 0 if (v.get("duration") or 0) >= need else 1)
        for v in fresh:
            link = pick_link(v)
            if not link:
                continue
            path = os.path.join(CACHE, f"{v['id']}.mp4")
            try:
                if not (os.path.exists(path) and os.path.getsize(path) > 50000):
                    download(link, path)
                used.add(v["id"])
                return path
            except Exception:
                continue
    raise RuntimeError(f"no footage found for '{query}'")


def build_clip(src, D, out):
    cd = dur_of(src)
    start = random.uniform(0, max(0.0, cd - D - 0.3)) if cd > D + 0.5 else 0.0
    p = f"min(t/{D:.3f},1)"
    z = f"(1+0.12*{p}*{p}*(3-2*{p}))"
    vf = (f"scale={int(W * 1.2)}:{int(H * 1.2)}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={int(W * 1.2)}:{int(H * 1.2)},"
          f"scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame:flags=bicubic,"
          f"crop={W}:{H},setsar=1,fps={FPS},{GRADE},format=yuv420p")
    run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", src,
         "-t", f"{D:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
         "-pix_fmt", "yuv420p", out])


# ------------------------------------------------------------------ captions (pop-in, current word highlighted)
def ass_time(t):
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(words, total, path):
    fs = int(H * 0.05)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial Black,{fs},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{max(6, fs // 9)},3,5,60,60,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    chunks, cur = [], []
    for w in words:
        if cur and len(" ".join(x[0] for x in cur + [w])) > 12:
            chunks.append(cur)
            cur = []
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.!?,]$", w[0]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    lines = []
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0][1] if ci + 1 < len(chunks) else total
        for j, (w, s, e) in enumerate(ch):
            end = ch[j + 1][1] if j + 1 < len(ch) else min(nxt, e + 0.35)
            parts = []
            for k, (ww, _, _) in enumerate(ch):
                t = ww.upper().replace("{", "").replace("}", "")
                if k == j:
                    parts.append("{\\c&H0000FFFF&\\fscx122\\fscy122\\t(0,110,\\fscx100\\fscy100)}" + t +
                                 "{\\c&H00FFFFFF&\\fscx100\\fscy100}")
                else:
                    parts.append(t)
            lines.append(f"Dialogue: 0,{ass_time(s)},{ass_time(max(end, s + 0.05))},Default,,0,0,0,,"
                         f"{{\\pos({W // 2},{int(H * 0.60)})}}" + " ".join(parts))
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")


# ------------------------------------------------------------------ audio + final
def make_whoosh(path):
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=0.4:c=pink:r=44100:a=0.6",
         "-af", "highpass=f=300,lowpass=f=5000,afade=t=in:st=0:d=0.2,afade=t=out:st=0.2:d=0.2", path])


def final_encode(total, cuts, final):
    music = os.path.abspath("music.mp3")
    have_music = os.path.exists(music)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4", "-i", "voice.mp3", "-i", "whoosh.wav"]
    if have_music:
        cmd += ["-stream_loop", "-1", "-i", music]
    fc = [f"color=c=0xFFD400:s={W}x14:r={FPS}:d={total + 1:.2f}[bar]",
          "[0:v]subtitles=captions.ass[sv]",
          f"[sv][bar]overlay=x='-w+w*t/{total:.3f}':y=0[vout]",
          "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,apad[voice]"]
    n, mix, k = len(cuts), "[voice]", 1
    if n:
        fc.append("[2:a]aresample=44100,aformat=channel_layouts=stereo,asplit=%d%s" %
                  (n, "".join(f"[s{i}]" for i in range(n))))
        for i, c in enumerate(cuts):
            ms = int(max(0.0, c - 0.1) * 1000)
            fc.append(f"[s{i}]adelay={ms}|{ms},volume=0.16[w{i}]")
            mix += f"[w{i}]"
        k += n
    if have_music:
        fc.append("[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.10[mus]")
        mix += "[mus]"
        k += 1
    fc.append(f"{mix}amix=inputs={k}:normalize=0:duration=longest,alimiter=limit=0.95[aout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final]
    run(cmd, cwd=WORK)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", nargs="*")
    ap.add_argument("--resume", action="store_true", help="reuse plan, voice and footage in .\\work4")
    args = ap.parse_args()
    topic = " ".join(args.topic) or "why octopuses have three hearts"

    plan_p, voice_p, words_p = (os.path.join(WORK, n) for n in ("plan.json", "voice.mp3", "words.json"))
    if args.resume and os.path.exists(plan_p):
        print("[1/5] Resuming: reusing saved plan")
        plan = json.load(open(plan_p, encoding="utf-8"))
    else:
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        print(f"[1/5] Writing the viral script for: {topic}")
        plan = get_plan(topic)
        json.dump(plan, open(plan_p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    shots = plan["shots"]
    print(f"      {len(shots)} shots")

    print("[2/5] Voice-over")
    text = " ".join(s["say"] for s in shots)
    if args.resume and os.path.exists(voice_p) and os.path.exists(words_p):
        total = dur_of(voice_p)
        words = [tuple(w) for w in json.load(open(words_p, encoding="utf-8"))]
    else:
        total, words = make_voice(text, voice_p)
        json.dump(words, open(words_p, "w", encoding="utf-8"))
    if len(words) != len(text.split()):
        words = spread_words(text, total)

    starts = shot_starts(shots, words)
    total_video = total + 0.5
    durs = [max(0.9, (starts[i + 1] if i + 1 < len(starts) else total_video) - starts[i])
            for i in range(len(starts))]
    total_video = sum(durs)

    print("[3/5] Stock footage + clips")
    used, clips = set(), []
    for i, (s, D) in enumerate(zip(shots, durs), 1):
        print(f"      shot {i}/{len(shots)}  ({D:.1f}s)  '{s['search']}'")
        src = get_footage(s["search"], D, used, topic)
        clip = os.path.join(WORK, f"clip_{i:02d}.mp4")
        build_clip(src, D, clip)
        clips.append(clip)

    print("[4/5] Joining + captions")
    with open(os.path.join(WORK, "clips.txt"), "w", encoding="utf-8") as f:
        for c in clips:
            f.write("file '" + os.path.basename(c) + "'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "clips.txt",
         "-c", "copy", "joined.mp4"], cwd=WORK)
    write_ass(words, total_video, os.path.join(WORK, "captions.ass"))
    make_whoosh(os.path.join(WORK, "whoosh.wav"))

    print("[5/5] Mixing sound + final encode")
    cuts, acc = [], 0.0
    for D in durs[:-1]:
        acc += D
        cuts.append(acc)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", plan.get("title", topic))[:50] or "video"
    final = os.path.abspath(f"{safe}_viral.mp4")
    final_encode(total_video, cuts, final)
    print(f"\nDONE -> {final}")


if __name__ == "__main__":
    main()
