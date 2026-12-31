#!/usr/bin/env python3
"""AutoTube story engine.
  python story_engine.py "topic" [--seconds 40] [--ratio 9:16]   -> clip prompts + narration + upload package
  python story_engine.py --stitch <story folder> [--upload]       -> join clip_1..clip_N.mp4 + narration -> final mp4
"""
import argparse, asyncio, datetime as dt, json, os, re, subprocess, sys, time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
STORIES = ROOT / "output" / "stories"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
VOICE = os.getenv("STORY_VOICE", "en-US-GuyNeural")
RATE = os.getenv("STORY_TTS_RATE", "+0%")
COMMUNITY = os.getenv("COMMUNITY_LINK", "").strip()
FENCE = chr(96) * 3

STYLE_BLOCK = """MANDATORY VISUAL STYLE: a hybrid scene combining FLAT 2D illustrated characters with a fully dimensional stylized 3D environment.
CHARACTERS ARE STRICTLY FLAT 2D, like flat hand-drawn animation cels composited into the scene:
- Solid white circular face with a thick, consistent dark outline.
- Flat black oval eyes, separate graphic eyebrows, simple drawn mouth.
- Flat solid-color hair and clothes, no gradients or modeled volume.
- Small narrow torso, extremely thin black line arms and legs, small flat rounded hands, minimal feet.
- No visible thickness, sculpted cheeks, spherical skull, cylindrical limbs, volumetric clothing, realistic anatomy, skin texture, highlights or ambient shading on characters.
- Characters may cast ground shadows, but faces and clothes stay flat and unshaded.
- Show turns through redrawn 2D poses, not a rotating 3D model. Animate with simple joint rotations, small body bounces, deliberate head tilts and clear changes of eyebrows, eyes and mouths. Keep foot placement and prop contact readable.
ENVIRONMENTS AND PROPS ARE STYLIZED 3D: clear perspective, material textures, gentle ambient shading, directional light, contact shadows, rich readable colors, simple modeled architecture and objects, strong foreground/background separation. Smooth camera tracks, dollies, gentle push-ins, high-angle inserts and reaction close-ups. Clean cuts for actions and reveals.
Keep the flat characters visually distinct from shaded 3D objects. Do NOT drift into rounded 3D characters, anime faces, photoreal people, whiteboard animation or flat vector environments."""

SILENT_BLOCK = "Silent output. No dialogue, lip-sync, narration, music, sound effects, captions, speech bubbles, logos, watermarks or written text."

CONT_LINE = ("Use the attached final-frame screenshot from the previous clip as the starting image. "
             "Match its composition and continue the existing action before making the next cut.")

RATIOS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def log(*a):
    print("[story]", *a, flush=True)


def call_llm(prompt):
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    last = None
    for attempt in range(4):
        try:
            r = client.models.generate_content(
                model=GEMINI_MODEL, contents=prompt,
                config={"response_mime_type": "application/json", "temperature": 0.8})
            txt = re.sub(r"^```(?:json)?|```$", "", r.text.strip(), flags=re.M).strip()
            return json.loads(txt)
        except Exception as ex:
            last = ex
            wait = 10 * (attempt + 1)
            log(f"LLM attempt {attempt + 1} failed ({ex}); retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"LLM failed: {last}")


def build_llm_prompt(topic, n, ratio, error=None):
    fix = f"\nYOUR PREVIOUS ANSWER WAS REJECTED: {error}. Fix that.\n" if error else ""
    return f"""You are a What-If animated story writer and director. Topic: {topic}
Create a {n * 10}-second silent animated story made of exactly {n} clips of 10 seconds each ({ratio}).
{fix}
RULES
- Plan the whole arc first: hook, escalation, a setback or discovery, and a satisfying twist ending. Do not resolve early.
- Cast: 2 to 4 flat 2D characters, each with an unmistakable visual identifier (hair silhouette, clothing colors). One shaded 3D setting with a clear palette, lighting direction and layout. Randomize designs; keep them fixed across clips.
- State a clear story rule: what causes each consequence and what does or does not change.
- Only readable physical actions and facial expressions. Characters never speak. Invented events are fiction, never presented as real science.
- Each clip has 2 to 4 beats. Beat times are contiguous: first start 0, each start equals the previous end, last end is exactly 10.
- A clip's opening continues exactly from the previous clip's final_frame. Non-final clips end on a readable composition (no dissolve, flash or blur).
- narration per clip: 18 to 25 words, engaging storyteller voice, matches that clip's visible events. Narrator describes; characters never speak.
- description_body: 2 to 3 sentences explaining the premise WITHOUT spoiling the ending.
- 5 curiosity-driven, truthful titles; recommended_title is one of them (max 90 chars).
- thumbnail_prompt: one detailed image prompt in the same flat-2D-character / shaded-3D-environment style with the exact cast and clothing, strong expression, recognizable key object, clear focal point.

Return ONLY this JSON:
{{"title":"working title","summary":"2 sentences","rule":"the story rule",
"cast":[{{"name":"...","design":"full flat 2D design: hair, clothes, identifier, proportions"}}],
"setting":{{"location":"...","palette":"...","lighting":"...","layout":"...","props":"..."}},
"clips":[{{"characters_visible":"who is visible and their exact looks","environment_state":"current environment, props and their current states","opening":"opening composition and action","beats":[{{"start":0,"end":3,"action":"shot, action, expression, framing, camera"}}],"final_frame":"precise final-frame description","narration":"..."}}],
"titles":["..."],"recommended_title":"...","description_body":"...","tags":["..."],"thumbnail_prompt":"...","thumbnail_text":"2-4 words"}}"""


def validate(plan, n):
    for k in ("title", "cast", "setting", "clips", "recommended_title", "description_body", "tags", "thumbnail_prompt"):
        if not plan.get(k):
            raise ValueError("missing " + k)
    if len(plan["clips"]) != n:
        raise ValueError(f"need exactly {n} clips, got {len(plan['clips'])}")
    for i, c in enumerate(plan["clips"]):
        for k in ("characters_visible", "environment_state", "opening", "beats", "final_frame", "narration"):
            if not c.get(k):
                raise ValueError(f"clip {i + 1} missing {k}")
        b = c["beats"]
        if not 2 <= len(b) <= 4:
            raise ValueError(f"clip {i + 1} needs 2-4 beats")
        t = 0.0
        for x in b:
            if abs(float(x["start"]) - t) > 0.01:
                raise ValueError(f"clip {i + 1} beats not contiguous")
            t = float(x["end"])
        if abs(t - 10.0) > 0.01:
            raise ValueError(f"clip {i + 1} beats must total 10 seconds")
        if len(c["narration"].split()) > 32:
            raise ValueError(f"clip {i + 1} narration too long")
    return plan


def make_plan(topic, n, ratio):
    err = None
    for attempt in range(3):
        try:
            return validate(call_llm(build_llm_prompt(topic, n, ratio, err)), n)
        except Exception as ex:
            err = str(ex)
            log("plan rejected:", err)
    raise RuntimeError("could not get a valid story plan: " + str(err))


def build_clip_prompt(plan, i, n, ratio):
    c = plan["clips"][i]
    s = plan["setting"]
    cast = "\n".join(f"- {p['name']}: {p['design']}" for p in plan["cast"])
    out = []
    if i > 0:
        out.append(CONT_LINE)
        out.append("")
    out.append(f"Create a 10-second {ratio} animated clip ({i + 1} of {n}).")
    out.append("")
    out.append(STYLE_BLOCK)
    out.append("")
    out.append("CONSISTENT CAST (keep these exact designs):\n" + cast)
    out.append("")
    out.append("SETTING: " + "; ".join(f"{k}: {v}" for k, v in s.items()))
    out.append("")
    out.append("CHARACTERS VISIBLE IN THIS CLIP: " + c["characters_visible"])
    out.append("CURRENT ENVIRONMENT STATE: " + c["environment_state"])
    out.append("STORY RULE: " + plan.get("rule", ""))
    out.append("")
    if i > 0:
        out.append("OPENING: starts exactly on this frame: " + plan["clips"][i - 1]["final_frame"])
        out.append("Then: " + c["opening"])
    else:
        out.append("OPENING: " + c["opening"])
    out.append("")
    for b in c["beats"]:
        out.append(f"{float(b['start']):g}-{float(b['end']):g} SECONDS: {b['action']}")
    out.append("")
    hold = " Hold this clear composition for the final half-second. No dissolve, flash or motion blur on the last frame." if i < n - 1 else " Hold the ending composition for the final half-second."
    out.append("FINAL FRAME: " + c["final_frame"] + hold)
    out.append("")
    out.append(SILENT_BLOCK)
    return "\n".join(out)


async def _tts(text, path):
    import edge_tts
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))
            return
        except Exception as ex:
            log(f"tts attempt {attempt + 1} failed: {ex}")
            if attempt == 2:
                raise
            await asyncio.sleep(3)


def hashtags(plan):
    tags = [re.sub(r"\W", "", t) for t in plan["tags"][:3]]
    return " ".join("#" + t for t in tags if t)


def full_description(plan):
    d = plan["description_body"].strip()
    d += "\n\nWhat would you do in this situation? Tell us in the comments."
    d += "\nSubscribe for more animated what-if stories."
    if COMMUNITY:
        d += f"\nCommunity: {COMMUNITY}"
    d += "\n\nAn AI-assisted fictional animation created for entertainment."
    return d


def generate(topic, seconds, ratio):
    n = seconds // 10
    plan = make_plan(topic, n, ratio)
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:40] or "story"
    folder = STORIES / f"{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}_{slug}"
    folder.mkdir(parents=True, exist_ok=True)

    prompts = [build_clip_prompt(plan, i, n, ratio) for i in range(n)]
    md = [f"# {plan['title']}", "", plan.get("summary", ""), "", f"Aspect ratio: {ratio} | Clips: {n} x 10s", "",
          "HOW TO CHAIN: generate Clip 1, screenshot its final clean frame, attach it as Clip 2's starting image, repeat.",
          "Save each finished clip as clip_1.mp4, clip_2.mp4 ... in this folder.", ""]
    for i, p in enumerate(prompts):
        a, b = i * 10, (i + 1) * 10
        rng = f"{a // 60:02d}:{a % 60:02d}-{b // 60:02d}:{b % 60:02d}"
        md += [f"## Clip {i + 1} of {n}  ({rng})", FENCE, p, FENCE, ""]
        (folder / f"clip_{i + 1}_prompt.txt").write_text(p, encoding="utf-8")
    (folder / "clip_prompts.md").write_text("\n".join(md), encoding="utf-8")

    narration = " ".join(c["narration"].strip() for c in plan["clips"])
    (folder / "narration.txt").write_text(narration, encoding="utf-8")
    log("voiceover...")
    asyncio.run(_tts(narration, folder / "narration.mp3"))

    desc = full_description(plan)
    meta = ["TITLES (recommended marked *):"]
    for t in plan.get("titles", []):
        meta.append(("* " if t == plan["recommended_title"] else "  ") + t)
    meta += ["", "DESCRIPTION:", desc + "\n\n" + hashtags(plan), "",
             "THUMBNAIL PROMPT:", plan["thumbnail_prompt"], "",
             "THUMBNAIL TEXT (add separately): " + str(plan.get("thumbnail_text", ""))]
    (folder / "upload_package.txt").write_text("\n".join(meta), encoding="utf-8")

    store = dict(plan)
    store.update({"topic": topic, "ratio": ratio, "seconds": seconds,
                  "description": desc, "title_final": plan["recommended_title"][:95]})
    (folder / "story.json").write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")

    log("DONE:", folder)
    log(f"narration words: {len(narration.split())}")
    log(f"NEXT: generate the {n} clips from clip_prompts.md, save as clip_1.mp4 .. clip_{n}.mp4 in that folder,")
    log(f"then run: python story_engine.py --stitch \"{folder}\"")
    return folder


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip())


def stitch(folder, do_upload):
    folder = Path(folder)
    plan = json.loads((folder / "story.json").read_text(encoding="utf-8"))
    n = len(plan["clips"])
    W, H = RATIOS.get(plan.get("ratio", "9:16"), RATIOS["9:16"])
    clips = []
    for i in range(1, n + 1):
        p = next((x for x in (folder / f"clip_{i}.mp4", folder / f"clip_{i:02d}.mp4") if x.exists()), None)
        if not p:
            sys.exit(f"Missing clip_{i}.mp4 in {folder}")
        clips.append(p)
    narr = folder / "narration.mp3"
    if not narr.exists():
        sys.exit("narration.mp3 missing, re-run generation")

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for c in clips:
        cmd += ["-i", str(c)]
    cmd += ["-i", str(narr)]
    parts = [f"[{k}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{k}]"
             for k in range(n)]
    fc = ";".join(parts) + ";" + "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    final = folder / f"story_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-af", "apad", "-shortest", str(final)]
    log("stitching...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stderr[-1500:])
        sys.exit("ffmpeg failed")
    vd, nd = duration(final), duration(narr)
    log(f"final: {final}  ({vd:.1f}s)")
    if nd > vd + 0.3:
        log(f"WARNING: narration ({nd:.1f}s) is longer than the video ({vd:.1f}s), the end is cut. Shorten the script or the speech rate.")
    if do_upload:
        from pipeline import upload
        upload(final, {"title": plan["title_final"], "description": plan["description"], "tags": plan["tags"]})
    else:
        log("not uploaded. Add --upload to upload (privacy comes from PRIVACY_STATUS in .env).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", nargs="?")
    ap.add_argument("--seconds", type=int, default=40)
    ap.add_argument("--ratio", default="9:16", choices=list(RATIOS))
    ap.add_argument("--stitch", help="story folder containing clip_1.mp4 ...")
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    if a.stitch:
        return stitch(a.stitch, a.upload)
    if not a.topic:
        sys.exit("give a topic, or use --stitch <folder>")
    if a.seconds % 10 or not 30 <= a.seconds <= 120:
        sys.exit("--seconds must be a multiple of 10 between 30 and 120")
    generate(a.topic, a.seconds, a.ratio)


try:
    import viral_overrides as _vo
    call_llm = _vo.call_llm
except Exception as _ex:
    print('[story] LLM failover not loaded:', _ex)


if __name__ == "__main__":
    main()