"""Image provider chain for story_motion.py. Order: STORY_IMAGE_ORDER (default pollinations,hf,gemini)."""
import os, time, hashlib
from urllib.parse import quote
import requests

STYLE = ("flat 2D cartoon characters with solid white circular faces, thick dark outlines, flat black oval eyes, thin black stick arms and legs, "
         "flat solid-color clothes and hair, no shading on characters, placed inside a fully 3D stylized environment with perspective, "
         "textures, directional sunlight, soft shadows, depth of field, saturated colors, game-like 3D scene, no text, no watermark")
DIMS = {"9:16": (576, 1024), "16:9": (1024, 576), "1:1": (1024, 1024)}


def log(*a):
    print("[imgs]", *a, flush=True)


def compact_prompt(plan, b):
    cast = " ".join(f"{p['name']}: {p['design']}." for p in plan["cast"])
    s = plan["setting"]
    place = f"{s.get('location', '')}, {s.get('palette', '')}, {s.get('lighting', '')}"
    p = f"{STYLE}. CAST: {cast} SETTING: {place}. SHOT: {b['action']}"
    return p[:1500]


def _check(data, ctype=""):
    if not data or len(data) < 5000:
        raise RuntimeError("response too small to be an image")
    head = data[:12]
    if not (head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8") or head[:4] == b"RIFF"):
        raise RuntimeError("response is not an image: " + data[:120].decode("utf-8", "ignore"))
    return data


def pollinations(plan, b, ratio, ref):
    w, h = DIMS.get(ratio, DIMS["9:16"])
    seed = int(hashlib.md5(plan.get("title", "x").encode()).hexdigest()[:6], 16)
    url = f"https://image.pollinations.ai/prompt/{quote(compact_prompt(plan, b))}"
    headers = {}
    if os.getenv("POLLINATIONS_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_TOKEN"]
    model = os.getenv("POLLINATIONS_MODEL", "flux")
    r = requests.get(url, params={"width": w, "height": h, "model": model, "nologo": "true", "seed": seed},
                     headers=headers, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"pollinations HTTP {r.status_code}: {r.text[:120]}")
    return _check(r.content)


def hf(plan, b, ratio, ref):
    tok = os.getenv("HF_TOKEN")
    if not tok:
        raise RuntimeError("no HF_TOKEN")
    w, h = DIMS.get(ratio, DIMS["9:16"])
    model = os.getenv("STORY_HF_MODEL", "black-forest-labs/FLUX.1-schnell")
    r = requests.post(f"https://router.huggingface.co/hf-inference/models/{model}",
                      headers={"Authorization": "Bearer " + tok},
                      json={"inputs": compact_prompt(plan, b), "parameters": {"width": w, "height": h}}, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"hf HTTP {r.status_code}: {r.text[:120]}")
    return _check(r.content)


def gemini(plan, b, ratio, ref):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = compact_prompt(plan, b)
    parts = [prompt]
    if ref:
        parts = [types.Part.from_bytes(data=ref, mime_type="image/png"),
                 "Use the attached image only as the character and style reference. " + prompt]
    try:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"],
                                          image_config=types.ImageConfig(aspect_ratio=ratio))
    except Exception:
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"])
    r = client.models.generate_content(model=os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image"),
                                       contents=parts, config=cfg)
    for cand in r.candidates or []:
        for p in cand.content.parts or []:
            if getattr(p, "inline_data", None) and p.inline_data.data:
                return p.inline_data.data
    raise RuntimeError("gemini returned no image")


PROVIDERS = {"pollinations": pollinations, "hf": hf, "gemini": gemini}


def generate(plan, b, ratio, ref):
    order = [x.strip() for x in os.getenv("STORY_IMAGE_ORDER", "pollinations,hf,gemini").split(",") if x.strip()]
    errs = []
    for name in order:
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        for attempt in range(3):
            try:
                data = fn(plan, b, ratio, ref)
                log(f"ok via {name}")
                return data
            except Exception as ex:
                msg = str(ex)[:200]
                errs.append(f"{name}: {msg}")
                log(f"{name} failed: {msg}")
                if "429" in msg or "403" in msg or "quota" in msg.lower() or "no HF_TOKEN" in msg:
                    break
                time.sleep(50 if ("402" in msg or "FREE_LIMIT" in msg) else 8)
    raise RuntimeError("all image providers failed:\n  " + "\n  ".join(errs))


# --- free-tier pacing (added by fix_autotube.ps1) ---
_orig_poll = pollinations
_last_poll = [0.0]


def pollinations(plan, b, ratio, ref):
    gap = float(os.getenv("POLLINATIONS_GAP", "46"))
    wait = _last_poll[0] + gap - time.time()
    if wait > 0:
        log(f"pollinations pacing: waiting {wait:.0f}s (free tier allows 1 image per 45s)")
        time.sleep(wait)
    try:
        return _orig_poll(plan, b, ratio, ref)
    finally:
        _last_poll[0] = time.time()


PROVIDERS["pollinations"] = pollinations
