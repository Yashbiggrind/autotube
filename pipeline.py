#!/usr/bin/env python3
"""Free, automated YouTube Shorts pipeline — 100% procedural animation engine.

trends -> LLM storyboard -> TTS voiceover -> 3D-style animation engine -> sound FX -> YouTube upload
NO stock footage, NO Blender, NO GPU. Every frame is drawn by engine/.
"""
import argparse
import asyncio
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
OUT = ROOT / "output"
WORK = OUT / "work"
HISTORY = ROOT / "history.json"

NICHE = os.getenv("NICHE", "science and body explainers: what happens if...")
SEARCH_QUERIES = [q.strip() for q in os.getenv("SEARCH_QUERIES", "science,human body,space").split(",") if q.strip()]
REDDIT_SUBS = [s.strip() for s in os.getenv("REDDIT_SUBS", "science,todayilearned").split(",") if s.strip()]
USE_HACKERNEWS = os.getenv("USE_HACKERNEWS", "1") == "1"
VOICE = os.getenv("TTS_VOICE", "en-US-AriaNeural")
TTS_RATE = os.getenv("TTS_RATE", "+5%")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
PRIVACY = os.getenv("PRIVACY_STATUS", "private")
CATEGORY_ID = os.getenv("CATEGORY_ID", "28")
PAD = 0.4
RENDER_SCALE = float(os.getenv("RENDER_SCALE", "1.0"))
UA = {"User-Agent": "Mozilla/5.0 (autotube personal project)"}

FORMATS = [
    "Myth vs fact: bust a common misconception connected to the news",
    "3 things you need to know, each with a concrete example",
    "Explain it like I'm 12, built around one simple analogy",
    "What this actually means for everyday people, with a clear point of view",
    "Before vs after: what changed and why it matters",
    "The one detail most people are missing about this story",
]


def log(*a):
    print("[autotube]", *a, flush=True)


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        log("COMMAND FAILED:", " ".join(map(str, cmd)))
        log(r.stderr[-1500:])
        raise RuntimeError("ffmpeg/ffprobe step failed")
    return r.stdout


def load_history():
    if HISTORY.exists():
        try:
            return json.loads(HISTORY.read_text())
        except Exception:
            pass
    return []


def fetch_candidates():
    items = []
    for q in SEARCH_QUERIES:
        try:
            import feedparser
            url = f"https://news.google.com/rss/search?q={requests.utils.quote(q)}+when:1d&hl=en-US&gl=US&ceid=US:en"
            feed = feedparser.parse(requests.get(url, headers=UA, timeout=20).content)
            for e in feed.entries[:8]:
                summ = re.sub(r"<[^>]+>", "", e.get("summary", ""))[:300]
                items.append({"title": e.title, "source": "google_news", "summary": summ})
        except Exception as ex:
            log("google news failed:", q, ex)
    if USE_HACKERNEWS:
        try:
            ids = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=20).json()[:20]
            for i in ids:
                s = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", timeout=20).json()
                if s and s.get("title"):
                    items.append({"title": s["title"], "source": "hackernews", "summary": f"{s.get('score', 0)} points"})
        except Exception as ex:
            log("hackernews failed:", ex)
    for sub in REDDIT_SUBS:
        try:
            import feedparser
            r = requests.get(f"https://www.reddit.com/r/{sub}/top/.rss?t=day", headers=UA, timeout=20)
            feed = feedparser.parse(r.content)
            for e in feed.entries[:8]:
                items.append({"title": e.title, "source": f"reddit/{sub}", "summary": ""})
        except Exception as ex:
            log("reddit failed:", sub, ex)
    seen, uniq = set(), []
    for it in items:
        key = it["title"].lower()[:60]
        if key not in seen:
            seen.add(key)
            uniq.append(it)
    log(f"{len(uniq)} trend candidates")
    return uniq[:45]


def build_prompt(cands, history, fmt, forced_topic=None):
    recent = "\n".join(f"- {h.get('topic', '')}" for h in history[-30:]) or "(none yet)"
    if forced_topic:
        source = f"TOPIC (given by the channel owner, use it exactly): {forced_topic}"
        task = "Write the video about that topic. Set chosen_index to 0."
    else:
        listing = "\n".join(f"{i}. [{c['source']}] {c['title']} - {c['summary']}" for i, c in enumerate(cands))
        source = f"TRENDING CANDIDATES (today):\n{listing}"
        task = "Pick the ONE candidate that best fits the niche and will interest a general audience, then write the video."
    return f"""You are the writer AND director of a daily 3D-animated explainer Short. Niche: {NICHE}.
Style: fast, punchy, fully animated 3D-cartoon explainers (a clay-style character + x-ray / inside-the-body / data scenes).

{source}

ALREADY COVERED RECENTLY (do not repeat):
{recent}

TODAY'S FORMAT: {fmt}

TASK: {task}

WRITING RULES
- Use ONLY facts in the candidate text plus well-established general knowledge. Never invent statistics, quotes, names or dates; hedge honestly when unsure.
- Add a real point of view or insight, not a headline reread. Hook in the first sentence. End with a question for comments.
- Educational "what happens if..." science / body / tech / history explainers are fine. NEVER give medical, financial or legal advice, never tell viewers to do anything risky (if the topic is risky, say clearly NOT to try it). Skip tragedies, violence, politics.
- 7 to 9 scenes. Total narration 100 to 125 words (about 45 seconds). Plain spoken English, no emojis/markdown. title <= 70 chars, curious but truthful.

DIRECTOR RULES (every scene must be visual and animated)
templates: character_talk {{expression,gesture,bg,props}}, xray_body {{breath,bpm,bpm_end,labels}}, bloodstream {{color,co2_rise,speed}}, big_stat {{value,label,ring,icon,theme}}, graph {{title,trend,y_label,x_label,danger_line,theme}}, timer {{end_seconds,label,theme}}, icon_hero {{icon,text,theme}}
camera: push_in|pull_out|pan_left|pan_right|sway|shake
icons: heart drop lungs clock warning bolt brain check cross arrow_up arrow_down star bubble wave
Scene 1 and last scene are character_talk. Use at least 4 DIFFERENT templates. Never repeat same camera twice.

Return ONLY JSON:
{{"chosen_index": 0, "topic": "...", "title": "...", "description": "...", "tags": ["..."], "scenes": [{{"narration":"...","template":"character_talk","camera":"push_in","params":{{}},"chips":[]}}]}}"""


def call_llm(prompt):
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    last = None
    for attempt in range(4):
        try:
            r = client.models.generate_content(
                model=GEMINI_MODEL, contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.9},
            )
            txt = re.sub(r"^```(?:json)?|```$", "", r.text.strip(), flags=re.M).strip()
            return json.loads(txt)
        except Exception as ex:
            last = ex
            wait = 15 * (attempt + 1)
            log(f"LLM attempt {attempt + 1} failed ({ex}); retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"LLM failed: {last}")


def validate_plan(plan):
    from engine.scenes import normalize_scene
    raw = plan.get("scenes") or []
    if not 4 <= len(raw) <= 12:
        raise ValueError("bad scene count")
    scenes = [normalize_scene(sc, i, len(raw)) for i, sc in enumerate(raw)]
    if any(not sc["narration"] for sc in scenes):
        raise ValueError("empty narration")
    plan["scenes"] = scenes
    plan["topic"] = str(plan.get("topic") or plan.get("title") or "untitled")
    plan["title"] = (str(plan.get("title") or plan["topic"]).strip())[:95]
    plan["description"] = str(plan.get("description", "")).strip()
    plan["tags"] = [str(t)[:30] for t in (plan.get("tags") or [])][:15]
    return plan


def plan_video(cands, history, forced_topic=None):
    fmt = random.choice(FORMATS)
    log("format:", fmt)
    for attempt in range(3):
        try:
            return validate_plan(call_llm(build_prompt(cands, history, fmt, forced_topic)))
        except Exception as ex:
            log("plan invalid:", ex)
    raise RuntimeError("could not get a valid plan from the LLM")


async def _tts_all(scenes, folder):
    import edge_tts
    paths = []
    for i, s in enumerate(scenes):
        p = folder / f"voice_{i}.mp3"
        for attempt in range(3):
            try:
                await edge_tts.Communicate(s["narration"], VOICE, rate=TTS_RATE).save(str(p))
                break
            except Exception as ex:
                log(f"tts scene {i} attempt {attempt + 1} failed: {ex}")
                if attempt == 2:
                    try:
                        from gtts import gTTS
                        gTTS(text=s["narration"], lang="en").save(str(p))
                        log(f"tts scene {i}: gTTS fallback used")
                        break
                    except Exception as gex:
                        log(f"gTTS fallback failed: {gex}")
                        raise
                await asyncio.sleep(3)
        paths.append(p)
    return paths


def audio_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def build_video(plan, demo=False):
    from engine import sfx
    from engine.scenes import render_video
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = plan["scenes"]
    if demo:
        voices = []
        speech = [max(1.5, len(sc["narration"].split()) * 0.36) for sc in scenes]
    else:
        log("generating voiceover...")
        voices = asyncio.run(_tts_all(scenes, WORK))
        speech = [audio_duration(p) for p in voices]
    durations = [d + PAD for d in speech]
    log(f"video length about {sum(durations):.0f}s, rendering at scale {RENDER_SCALE} ...")
    silent = WORK / "animation.mp4"
    events = render_video(scenes, durations, speech, silent, scale=RENDER_SCALE, fps=30, log=log)
    starts, t = [], 0.0
    for d in durations:
        starts.append(t)
        t += d
    sfx.mix(events, list(zip(starts, voices)), t, WORK / "audio.wav")
    final = OUT / f"{dt.datetime.now().strftime('%Y-%m-%d_%H%M')}.mp4"
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(WORK / "audio.wav"), "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", "-shortest", str(final)])
    log("video ready:", final)
    return final


def upload(video, plan):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from youtube_auth import get_credentials
    yt = build("youtube", "v3", credentials=get_credentials())
    desc = (plan["description"] + "\n\n#Shorts " + " ".join("#" + re.sub(r"\W", "", t) for t in plan["tags"][:3])).strip()
    body = {
        "snippet": {"title": plan["title"], "description": desc, "tags": plan["tags"], "categoryId": CATEGORY_ID},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"upload {int(status.progress() * 100)}%")
    log(f"uploaded ({PRIVACY}): https://youtube.com/watch?v={resp['id']}")
    return resp["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true", help="make the video but do not upload")
    ap.add_argument("--topic", help="make a video about this topic instead of a trending one")
    ap.add_argument("--demo", action="store_true", help="offline sample video, needs no keys or internet")
    ap.add_argument("--storyboard", help="load a storyboard JSON from this path (bypasses LLM, uses real voice)")
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    history = load_history()

    if args.storyboard:
        from engine.scenes import normalize_scene
        sb_path = Path(args.storyboard)
        if not sb_path.is_absolute():
            sb_path = ROOT / sb_path
        raw = json.loads(sb_path.read_text(encoding="utf-8"))
        plan = {"topic": raw.get("topic", "custom"), "title": raw.get("title", "Custom"),
                "description": raw.get("description", ""), "tags": raw.get("tags", []),
                "scenes": [normalize_scene(sc, i, len(raw["scenes"])) for i, sc in enumerate(raw["scenes"])]}
        log("storyboard loaded:", sb_path.name)
        video = build_video(plan)
        if args.no_upload:
            log("--no-upload set, skipping upload")
        else:
            upload(video, plan)
        return

    if args.demo:
        from engine.scenes import normalize_scene
        raw = json.loads((ROOT / "demo_storyboard.json").read_text())
        plan = {"topic": "demo", "title": "Demo", "description": "", "tags": [],
                "scenes": [normalize_scene(sc, i, len(raw)) for i, sc in enumerate(raw)]}
        build_video(plan, demo=True)
        return

    if args.topic:
        cands = []
    else:
        cands = fetch_candidates()
        if not cands:
            sys.exit("No trend candidates found, check your internet connection.")
    plan = plan_video(cands, history, args.topic)
    log("topic:", plan["topic"], "| title:", plan["title"])
    video = build_video(plan)
    vid = None
    if args.no_upload:
        log("--no-upload set, skipping upload")
    else:
        vid = upload(video, plan)
    history.append({"date": dt.date.today().isoformat(), "topic": plan["topic"], "title": plan["title"], "video_id": vid})
    HISTORY.write_text(json.dumps(history[-200:], indent=2))


# --- viral overrides (added by fix_autotube.ps1) ---
try:
    import viral_overrides as _vo
    call_llm = _vo.call_llm
    build_prompt = _vo.build_prompt
    FORMATS = _vo.FORMATS
except Exception as _ex:
    print("[autotube] viral_overrides not loaded:", _ex, flush=True)


if __name__ == "__main__":
    main()