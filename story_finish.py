#!/usr/bin/env python3
"""AutoTube story finisher: join clip_1..N.mp4 + narration + word-by-word captions -> final mp4.
  python story_finish.py <story folder> [--upload] [--no-captions] [--voice en-US-GuyNeural]
"""
import argparse, asyncio, datetime as dt, json, os, re, subprocess, sys
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

VOICE = os.getenv("STORY_VOICE", "en-US-GuyNeural")
RATE = os.getenv("STORY_TTS_RATE", "+0%")
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def log(*a):
    print("[finish]", *a, flush=True)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip())


async def tts_words(text, mp3, voice, rate):
    import edge_tts
    try:
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        com = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words


def even_words(text, total):
    toks = text.split()
    if not toks:
        return []
    weights = [max(len(t), 2) for t in toks]
    s, t = sum(weights), 0.0
    out = []
    for tok, w in zip(toks, weights):
        d = total * w / s
        out.append((t, t + d, tok))
        t += d
    return out


def ass_time(t):
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_ass(words, path, W, H):
    fs = int(W * 0.085)
    mv = int(H * 0.22)
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
            "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,"
            "MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Cap,Arial Black,{fs},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
            f"{max(4, fs // 9)},2,2,60,60,{mv},1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    lines = []
    for i, (a, b, w) in enumerate(words):
        end = words[i + 1][0] if i + 1 < len(words) else b + 0.3
        end = max(end, a + 0.12)
        clean = re.sub(r"[{}\\]", "", w)
        lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(end)},Cap,,0,0,0,,{{\\fscx115\\fscy115\\t(0,80,\\fscx100\\fscy100)}}{clean}")
    Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--voice", default=VOICE)
    a = ap.parse_args()

    folder = Path(a.folder).resolve()
    plan = json.loads((folder / "story.json").read_text(encoding="utf-8"))
    n = len(plan["clips"])
    W, H = SIZES.get(plan.get("ratio", "9:16"), SIZES["9:16"])
    clips = []
    for i in range(1, n + 1):
        p = next((x for x in (folder / f"clip_{i}.mp4", folder / f"clip_{i:02d}.mp4") if x.exists()), None)
        if not p:
            sys.exit(f"Missing clip_{i}.mp4 in {folder}")
        clips.append(p.name)

    text = (folder / "narration.txt").read_text(encoding="utf-8").strip()
    mp3 = folder / "narration.mp3"
    log("voiceover with word timings...")
    words = asyncio.run(tts_words(text, mp3, a.voice, RATE))
    nd = probe(mp3)
    if not words:
        log("no word timings from edge-tts, spreading words evenly")
        words = even_words(text, nd)
    write_ass(words, folder / "captions.ass", W, H)

    final = folder / f"story_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for c in clips:
        cmd += ["-i", c]
    cmd += ["-i", "narration.mp3"]
    parts = [f"[{k}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30[v{k}]" for k in range(n)]
    cat = "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0"
    cat += ("[vc];[vc]subtitles=captions.ass[v]" if not a.no_captions else "[v]")
    fc = ";".join(parts) + ";" + cat
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-af", "apad", "-shortest", final.name]
    log("rendering (captions burned in)..." if not a.no_captions else "rendering...")
    r = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stderr[-1800:])
        sys.exit("ffmpeg failed")
    vd = probe(final)
    log(f"FINAL: {final}  ({vd:.1f}s, narration {nd:.1f}s)")
    if nd > vd + 0.3:
        log("WARNING: narration is longer than the video, the end is cut. Shorten the script.")
    if a.upload:
        sys.path.insert(0, str(Path(__file__).parent))
        from pipeline import upload
        desc = plan["description"] + "\n\n#Shorts"
        upload(final, {"title": plan["title_final"], "description": desc, "tags": plan["tags"]})
    else:
        log("not uploaded. Re-run with --upload when you are happy (privacy comes from PRIVACY_STATUS in .env).")


if __name__ == "__main__":
    main()