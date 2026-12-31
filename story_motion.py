#!/usr/bin/env python3
"""AutoTube motion-comic maker.
AI still image per story beat (flat 2D cast in a 3D world) -> camera pushes/pans -> narration + word captions.
  python story_motion.py <story folder> [--upload] [--redo]
Images are cached in <folder>\\img, so a re-run only regenerates missing ones.
"""
import argparse, asyncio, datetime as dt, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import story_finish as sf

IMG_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
FPS = 30

STYLE = ("Hybrid animation frame: FLAT 2D illustrated characters composited into a fully dimensional stylized 3D environment. "
         "Characters are strictly flat 2D cels: solid white circular face with a thick dark outline, flat black oval eyes, graphic eyebrows, "
         "simple drawn mouth, flat solid-color hair and clothes with no gradients or shading, small narrow torso, extremely thin black line arms and legs, "
         "small flat rounded hands. Characters have no volume, no face shading, no realistic anatomy. "
         "The environment and props are stylized 3D: clear perspective, material textures, directional sunlight, contact shadows, rich saturated colors, depth of field. "
         "No text, no captions, no logos, no watermarks, no speech bubbles.")


def log(*a):
    print("[motion]", *a, flush=True)


def beat_list(plan):
    out = []
    for ci, c in enumerate(plan["clips"], 1):
        for bi, b in enumerate(c["beats"], 1):
            out.append({"clip": ci, "beat": bi, "dur": float(b["end"]) - float(b["start"]),
                        "action": b["action"], "c": c})
    return out


def image_prompt(plan, b, ratio):
    cast = " ".join(f"{p['name']}: {p['design']}." for p in plan["cast"])
    s = plan["setting"]
    setting = "; ".join(f"{k}: {v}" for k, v in s.items())
    c = b["c"]
    return (f"{STYLE}\nVertical {ratio} frame.\nCAST (keep exactly): {cast}\nSETTING: {setting}\n"
            f"STORY RULE: {plan.get('rule', '')}\nENVIRONMENT NOW: {c['environment_state']}\n"
            f"CHARACTERS VISIBLE: {c['characters_visible']}\nTHIS SHOT: {b['action']}")


def gen_image(client, types, prompt, ref_bytes, ratio):
    parts = [prompt]
    if ref_bytes:
        parts = [types.Part.from_bytes(data=ref_bytes, mime_type="image/png"),
                 "Use the attached image ONLY as the character and style reference. Keep the same characters, designs and art style. " + prompt]
    last = None
    for attempt in range(5):
        try:
            try:
                cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"],
                                                  image_config=types.ImageConfig(aspect_ratio=ratio))
            except Exception:
                cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"])
            r = client.models.generate_content(model=IMG_MODEL, contents=parts, config=cfg)
            for cand in r.candidates or []:
                for p in cand.content.parts or []:
                    if getattr(p, "inline_data", None) and p.inline_data.data:
                        return p.inline_data.data
            raise RuntimeError("no image in response (safety block or text-only reply)")
        except Exception as ex:
            last = ex
            wait = 12 * (attempt + 1)
            log(f"image attempt {attempt + 1} failed ({str(ex)[:160]}); retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"image generation failed: {last}")


def make_segment(img, dur, kind, W, H, out):
    frames = max(int(round(dur * FPS)), 2)
    big = f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2}"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "push":
        zp = f"z='1+0.22*on/{frames}':x='{cx}':y='{cy}'"
    elif kind == "pull":
        zp = f"z='1.22-0.22*on/{frames}':x='{cx}':y='{cy}'"
    elif kind == "panl":
        zp = f"z=1.2:x='(iw-iw/zoom)*(1-on/{frames})':y='{cy}'"
    else:
        zp = f"z=1.2:x='(iw-iw/zoom)*on/{frames}':y='{cy}'"
    vf = f"{big},zoompan={zp}:d={frames}:s={W}x{H}:fps={FPS},format=yuv420p"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stderr[-1200:])
        sys.exit("ffmpeg segment failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--redo", action="store_true", help="regenerate all images")
    ap.add_argument("--voice", default=sf.VOICE)
    a = ap.parse_args()

    folder = Path(a.folder).resolve()
    plan = json.loads((folder / "story.json").read_text(encoding="utf-8"))
    ratio = plan.get("ratio", "9:16")
    W, H = SIZES.get(ratio, SIZES["9:16"])
    beats = beat_list(plan)
    img_dir = folder / "img"
    img_dir.mkdir(exist_ok=True)

    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    ref = None
    for i, b in enumerate(beats):
        p = img_dir / f"c{b['clip']}_b{b['beat']}.png"
        b["img"] = p
        if p.exists() and not a.redo:
            if ref is None:
                ref = p.read_bytes()
            continue
        log(f"image {i + 1}/{len(beats)} (clip {b['clip']} beat {b['beat']})")
        data = __import__("story_imgs").generate(plan, b, ratio, ref)
        p.write_bytes(data)
        if ref is None:
            ref = data

    text = (folder / "narration.txt").read_text(encoding="utf-8").strip()
    mp3 = folder / "narration.mp3"
    log("voiceover with word timings...")
    words = asyncio.run(sf.tts_words(text, mp3, a.voice, sf.RATE))
    nd = sf.probe(mp3)
    if not words:
        words = sf.even_words(text, nd)
    sf.write_ass(words, folder / "captions.ass", W, H)

    total = nd + 0.6
    base = sum(b["dur"] for b in beats)
    kinds = ["push", "panr", "pull", "panl"]
    seg_dir = folder / "seg"
    seg_dir.mkdir(exist_ok=True)
    listing = []
    for i, b in enumerate(beats):
        d = b["dur"] * total / base
        sp = seg_dir / f"s{i:02d}.mp4"
        log(f"segment {i + 1}/{len(beats)} ({d:.1f}s, {kinds[i % 4]})")
        make_segment(b["img"], d, kinds[i % 4], W, H, sp)
        listing.append(f"file '{sp.name}'")
    (seg_dir / "list.txt").write_text("\n".join(listing), encoding="utf-8")

    final = folder / f"motion_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "seg/list.txt", "-i", "narration.mp3",
           "-vf", "subtitles=captions.ass", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", final.name]
    log("joining + captions + voice...")
    r = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stderr[-1800:])
        sys.exit("ffmpeg final failed")
    log(f"FINAL: {final}  ({sf.probe(final):.1f}s)")
    if a.upload:
        from pipeline import upload
        upload(final, {"title": plan["title_final"], "description": plan["description"] + "\n\n#Shorts", "tags": plan["tags"]})
    else:
        log("not uploaded. Add --upload when you are happy.")


if __name__ == "__main__":
    main()