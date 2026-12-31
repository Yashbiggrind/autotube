"""AutoTube v2 visuals: AI-generated 3D-style images + animated graphics.

Per scene, make_clip() produces a vertical clip using the first thing that works:
  1. AI image (free, Pollinations by default, optional Gemini image) + slow cinematic zoom
  2. Animated graphic drawn in Python (depth / counter / compare / timeline)
  3. Pixabay stock video (if PIXABAY_API_KEY is set)
  4. The old stock-footage function (Pexels)
  5. Animated ambient background (never a plain blank screen)

Try it without any keys:   python visuals.py --preview
"""
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 720, 1280, 30  # graphics are drawn at 720x1280 and upscaled to 1080x1920
OUT_W, OUT_H = 1080, 1920

IMAGE_STYLE = os.getenv(
    "IMAGE_STYLE",
    "stylized 3D render, smooth glossy materials, soft cinematic lighting, rich saturated colors, "
    "clean uncluttered composition, vertical 9:16, no text, no letters, no watermark, no logos",
)
IMAGE_PROVIDERS = []  # disabled: pollinations 402, gemini 429 — Pixabay is primary
ENABLE_LLM_VISUALS = os.getenv("V2_LLM_VISUALS", "1") == "1"
UA = {"User-Agent": "Mozilla/5.0 (autotube personal project)"}


def log(*a):
    print("[autotube]", *a, flush=True)


# --------------------------------------------------------------------------
# Script style rules appended to the Gemini prompt by install_v2.py
# --------------------------------------------------------------------------
STYLE_RULES = """

ADDITIONAL RULES (these override anything above that conflicts):
- Make a fast, curiosity-driven Short in the style of 3D explainer simulations (how deep, how big, how fast, what if).
- Total narration 65 to 95 words across 6 to 9 scenes. Each scene is ONE punchy sentence of 6 to 14 words.
- Scene 1 is a hook that creates curiosity in under 3 seconds: a surprising number, a "what if", or a question. No greetings, no "welcome", no "in this video".
- Escalate: every scene should make the previous fact feel bigger or stranger. The last scene is a twist or a question that invites comments.
- Use only real, checkable numbers and facts. If you are not sure of a number, leave it out. No medical, financial or legal advice.
- Original wording only. Never copy another creator's script or title.
"""


# --------------------------------------------------------------------------
# Small drawing helpers
# --------------------------------------------------------------------------
_FONTS = {}
_FONT_CANDIDATES = [
    "C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
]


def font(size):
    size = int(size)
    if size not in _FONTS:
        f = None
        for path in ([os.getenv("VISUAL_FONT")] if os.getenv("VISUAL_FONT") else []) + _FONT_CANDIDATES:
            try:
                f = ImageFont.truetype(path, size)
                break
            except Exception:
                continue
        _FONTS[size] = f or ImageFont.load_default(size)
    return _FONTS[size]


def clamp01(x):
    return max(0.0, min(1.0, x))


def ease(x):  # smooth in-out
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def mix(a, b, u):
    return tuple(int(a[i] * (1 - u) + b[i] * u) for i in range(3))


def gradient(top, bottom):
    t = np.linspace(0, 1, H)[:, None, None]
    col = np.array(top)[None, None, :] * (1 - t) + np.array(bottom)[None, None, :] * t
    return Image.fromarray(np.repeat(col, W, axis=1).astype(np.uint8), "RGB")


def add_glow(img, layer, radius=5):
    small = layer.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius))
    return ImageChops.add(img, small.resize((W, H), Image.BILINEAR))


def scrim(img, top=0.0, top_h=0, bottom=0.0, bottom_h=0):
    """Darken the top and/or bottom edge so text stays readable over busy backgrounds."""
    m = np.zeros((H, 1), dtype=np.float32)
    if top_h:
        m[:top_h, 0] = np.linspace(top, 0, top_h)
    if bottom_h:
        m[H - bottom_h:, 0] = np.maximum(m[H - bottom_h:, 0], np.linspace(0, bottom, bottom_h))
    mask = Image.fromarray((np.repeat(m, W, axis=1) * 255).astype(np.uint8), "L")
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, mask)


def fit_font(d, text, maxw, start, minsize=26):
    s = start
    while s > minsize and d.textlength(text, font=font(s)) > maxw:
        s -= 4
    return font(s)


def wrap(d, text, fnt, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fnt) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_c(d, xy, s, fnt, fill=(255, 255, 255), stroke=4):
    d.text(xy, s, font=fnt, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=(0, 0, 0))


def title_block(d, title, y=140, size=62):
    if not title:
        return
    f = font(size)
    lines = wrap(d, title.upper(), f, W - 90)[:3]
    for i, ln in enumerate(lines):
        text_c(d, (W // 2, y + i * (size + 10)), ln, f, stroke=5)


def nice_step(raw):
    if raw <= 0:
        return 1
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def fmt(v, decimals=0):
    return f"{v:,.{decimals}f}"


PALETTES = [  # top, bottom, accent
    ((16, 22, 58), (70, 24, 100), (255, 200, 60)),
    ((6, 40, 74), (12, 96, 128), (255, 130, 90)),
    ((30, 10, 52), (128, 34, 84), (90, 225, 255)),
    ((10, 50, 40), (20, 110, 90), (255, 220, 90)),
]


# --------------------------------------------------------------------------
# Graphic templates. Each returns a PIL image for animation progress p (0..1)
# and absolute time t (seconds).
# --------------------------------------------------------------------------
def tpl_depth(P, p, t, ctx):
    value, unit, up = P["value"], P["unit"], P["direction"] == "up"
    f = ease(p)
    cam = value * f
    shallow, deep = ((110, 200, 235), (2, 5, 18)) if not up else ((40, 130, 210), (4, 4, 24))
    u = min(1, f ** 0.8)
    img = gradient(mix(shallow, deep, u), mix(shallow, deep, min(1, u + 0.25)))
    d = ImageDraw.Draw(img)
    gl = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(gl)
    accent = ctx["pal"][2]
    sgn = -1 if up else 1
    cy = 560
    window = max(value * 0.5, 1e-9)
    k = H / window
    step = nice_step(window / 6)

    v_a, v_b = cam + (0 - cy) / k * sgn, cam + (H - cy) / k * sgn
    lo, hi = min(v_a, v_b), max(v_a, v_b)
    v = max(0, math.floor(lo / step) * step)
    while v <= hi:
        y = cy + sgn * (v - cam) * k
        if 330 < y < 900:
            d.line((0, y, 36, y), fill=(255, 255, 255), width=3)
            d.text((46, y), f"{fmt(v)} {unit}", font=font(24), fill=(235, 240, 250), anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
        v += step

    marks = list(P["markers"]) + [{"label": P["end_label"], "value": value}]
    for m in marks:
        y = cy + sgn * (m["value"] - cam) * k
        if -60 < y < H + 60:
            d.line((0, y, W, y), fill=accent, width=5)
            gd.line((0, y, W, y), fill=accent, width=9)
            d.text((W - 20, y - 24), m["label"], font=fit_font(d, m["label"], 300, 32), fill=accent, anchor="rm", stroke_width=3, stroke_fill=(0, 0, 0))
            d.text((W - 20, y + 26), f"{fmt(m['value'])} {unit}", font=font(30), fill=(255, 255, 255), anchor="rm", stroke_width=3, stroke_fill=(0, 0, 0))

    for (px, py0, spd, r) in ctx["parts"]:
        py = (py0 - spd * t) % H
        d.ellipse((px - r, py - r, px + r, py + r), outline=(255, 255, 255), width=2)

    vx, vy = 250 + 18 * math.sin(t * 1.3), cy + 10 * math.sin(t * 2.1)
    if not up:  # submarine
        gd.polygon([(vx + 70, vy + 10), (vx + 260, vy + 330), (vx - 60, vy + 330)], fill=(70, 62, 20))
        d.rounded_rectangle((vx - 20, vy - 62, vx + 30, vy - 30), 10, fill=(230, 160, 20))
        d.ellipse((vx - 95, vy - 40, vx + 95, vy + 40), fill=(255, 200, 40), outline=(190, 130, 20), width=4)
        d.ellipse((vx + 28, vy - 20, vx + 62, vy + 14), fill=(130, 225, 255), outline=(255, 255, 255), width=3)
        d.rectangle((vx - 118, vy - 8, vx - 92, vy + 8), fill=(190, 130, 20))
        d.ellipse((vx - 124, vy - 30 + 6 * math.sin(t * 25), vx - 112, vy + 30 - 6 * math.sin(t * 25)), fill=(120, 80, 10))
    else:  # rocket
        flick = 30 * math.sin(t * 30)
        gd.polygon([(vx - 24, vy + 50), (vx + 24, vy + 50), (vx, vy + 190 + flick)], fill=(255, 150, 40))
        d.polygon([(vx - 34, vy - 60), (vx + 34, vy - 60), (vx, vy - 140)], fill=(235, 60, 60))
        d.rounded_rectangle((vx - 34, vy - 70, vx + 34, vy + 56), 12, fill=(245, 245, 250), outline=(160, 160, 175), width=3)
        d.ellipse((vx - 14, vy - 40, vx + 14, vy - 12), fill=(110, 200, 250), outline=(90, 90, 110), width=3)
        d.polygon([(vx - 34, vy + 10), (vx - 68, vy + 70), (vx - 34, vy + 56)], fill=(235, 60, 60))
        d.polygon([(vx + 34, vy + 10), (vx + 68, vy + 70), (vx + 34, vy + 56)], fill=(235, 60, 60))

    img = add_glow(img, gl, 5)
    img = scrim(img, 0.6, 340, 0.65, 400)
    d = ImageDraw.Draw(img)
    title_block(d, P["title"])
    text_c(d, (W // 2, 960), P["label"], font(36), (235, 235, 245), 3)
    text_c(d, (W // 2, 1060), f"{fmt(cam)} {unit}", fit_font(d, f"{fmt(value)} {unit}", W - 70, 130), accent, 6)
    return img


def tpl_counter(P, p, t, ctx):
    img = gradient(ctx["pal"][0], ctx["pal"][1])
    d = ImageDraw.Draw(img)
    gl = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(gl)
    accent = ctx["pal"][2]
    f = ease(p)
    cx, cy, R = W // 2, 650, 250
    box = (cx - R, cy - R, cx + R, cy + R)
    d.ellipse(box, outline=mix(ctx["pal"][0], (255, 255, 255), 0.18), width=22)
    if f > 0.003:
        d.arc(box, -90, -90 + 360 * f, fill=accent, width=22)
        gd.arc(box, -90, -90 + 360 * f, fill=accent, width=30)
    for i in range(28):
        ang = t * 0.5 + i * 2 * math.pi / 28
        r = R + 62
        x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
        s = 5 + 3 * math.sin(t * 3 + i)
        gd.ellipse((x - s, y - s, x + s, y + s), fill=accent)
    img = add_glow(img, gl, 5)
    d = ImageDraw.Draw(img)
    title_block(d, P["title"])
    dec = P["decimals"]
    num = fmt(P["value"] * f, dec)
    text_c(d, (cx, cy - 15), num, fit_font(d, fmt(P["value"], dec), 2 * R - 70, 130), (255, 255, 255), 6)
    text_c(d, (cx, cy + 95), P["unit"], font(46), accent, 4)
    if P["subtitle"]:
        for i, ln in enumerate(wrap(d, P["subtitle"], font(40), W - 100)[:3]):
            text_c(d, (W // 2, 1010 + i * 52), ln, font(40), stroke=4)
    return img


def tpl_compare(P, p, t, ctx):
    img = gradient(ctx["pal"][0], ctx["pal"][1])
    d = ImageDraw.Draw(img)
    gl = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(gl)
    items = P["items"]
    mx = max(i["value"] for i in items)
    accent = ctx["pal"][2]
    title_block(d, P["title"], y=130, size=56)
    n = len(items)
    row = min(170, 800 // n)
    y0 = 360
    left, full = 50, W - 100
    for i, it in enumerate(items):
        f = ease_out((p - i * 0.10) / 0.55)
        y = y0 + i * row
        top = it["value"] == mx
        col = accent if top else mix((90, 170, 255), (180, 120, 255), i / max(1, n - 1))
        lab = fit_font(d, it["label"], full - 190, 40)
        d.text((left, y), it["label"], font=lab, fill=(255, 255, 255), anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
        d.text((W - left, y), f"{fmt(it['value'] * f, P['decimals'])} {P['unit']}".strip(), font=font(36),
               fill=col, anchor="rm", stroke_width=3, stroke_fill=(0, 0, 0))
        bl = max(14, full * it["value"] / mx * f)
        by = y + 28
        d.rounded_rectangle((left, by, left + full, by + 40), 20, fill=mix(ctx["pal"][0], (255, 255, 255), 0.12))
        d.rounded_rectangle((left, by, left + bl, by + 40), 20, fill=col)
        gd.rounded_rectangle((left, by, left + bl, by + 40), 20, fill=col)
    return add_glow(img, gl, 4)


def tpl_timeline(P, p, t, ctx):
    img = gradient(ctx["pal"][0], ctx["pal"][1])
    d = ImageDraw.Draw(img)
    gl = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(gl)
    accent = ctx["pal"][2]
    ev = P["events"]
    title_block(d, P["title"], y=130, size=56)
    x = 130
    y0, y1 = 330, 1130
    f = ease(p)
    d.line((x, y0, x, y1), fill=mix(ctx["pal"][0], (255, 255, 255), 0.2), width=10)
    d.line((x, y0, x, y0 + (y1 - y0) * f), fill=accent, width=10)
    gd.line((x, y0, x, y0 + (y1 - y0) * f), fill=accent, width=16)
    n = len(ev)
    for i, e in enumerate(ev):
        y = y0 + (y1 - y0) * i / max(1, n - 1)
        a = ease_out((f - i / max(1, n - 1) + 0.08) / 0.2)
        if a <= 0:
            continue
        r = 22 * a
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255), outline=accent, width=6)
        gd.ellipse((x - r - 6, y - r - 6, x + r + 6, y + r + 6), fill=accent)
        ox = 40 * (1 - a)
        d.text((x + 55 + ox, y - 22), e["year"], font=font(54), fill=accent, anchor="lm", stroke_width=4, stroke_fill=(0, 0, 0))
        for j, ln in enumerate(wrap(d, e["label"], font(34), W - x - 90)[:2]):
            d.text((x + 55 + ox, y + 24 + j * 40), ln, font=font(34), fill=(255, 255, 255), anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
    return add_glow(img, gl, 4)


def tpl_ambient(P, p, t, ctx):
    img = gradient(ctx["pal"][0], ctx["pal"][1])
    gl = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(gl)
    acc = mix((0, 0, 0), ctx["pal"][2], 0.22)
    for i in range(4):
        x = W / 2 + 280 * math.sin(t * 0.4 + i * 1.7)
        y = H / 2 + 450 * math.cos(t * 0.3 + i * 2.1)
        r = 230 + 40 * math.sin(t + i)
        gd.ellipse((x - r, y - r, x + r, y + r), fill=acc)
    img = add_glow(img, gl, 12)
    d = ImageDraw.Draw(img)
    for (px, py0, spd, r) in ctx["parts"]:
        py = (py0 - spd * t * 0.5) % H
        d.ellipse((px - r, py - r, px + r, py + r), outline=mix(ctx["pal"][1], (255, 255, 255), 0.4), width=2)
    return img


TEMPLATES = {"depth": tpl_depth, "counter": tpl_counter, "compare": tpl_compare, "timeline": tpl_timeline, "ambient": tpl_ambient}


def render_graphic(kind, params, dur, dest, seed=0):
    """Draw frames and pipe them to FFmpeg. Returns dest."""
    rng = random.Random(seed)
    ctx = {
        "pal": PALETTES[seed % len(PALETTES)],
        "parts": [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(25, 110), rng.uniform(3, 11)) for _ in range(26)],
    }
    n = max(2, int(dur * FPS))
    dest = Path(dest)
    log_f = open(dest.with_suffix(".ffmpeg.log"), "wb")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "20", str(dest)],
        stdin=subprocess.PIPE, stderr=log_f,
    )
    try:
        for i in range(n):
            t = i / FPS
            p = min(1.0, t / (dur * 0.72))  # animation finishes, then holds so numbers can be read
            proc.stdin.write(TEMPLATES[kind](params, p, t, ctx).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    rc = proc.wait()
    log_f.close()
    if rc != 0 or not dest.exists() or dest.stat().st_size < 1000:
        raise RuntimeError(f"graphic render failed (see {dest.with_suffix('.ffmpeg.log')})")
    return dest


# --------------------------------------------------------------------------
# Parameter cleaning (LLM output is untrusted)
# --------------------------------------------------------------------------
def _num(v, default=0.0):
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(v)) or default)
    except ValueError:
        return default


def _s(v, n=60):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def clean_graphic(g):
    """Return (kind, params) or None."""
    if not isinstance(g, dict):
        return None
    kind = str(g.get("type", "")).lower()
    title = _s(g.get("title"), 80)
    if kind == "depth":
        value = _num(g.get("value"))
        if value <= 0:
            return None
        up = str(g.get("direction", "down")).lower() == "up"
        markers = []
        for m in (g.get("markers") or [])[:4]:
            if isinstance(m, dict) and 0 < _num(m.get("value")) < value:
                markers.append({"label": _s(m.get("label"), 28), "value": _num(m.get("value"))})
        return "depth", {"title": title, "value": value, "unit": _s(g.get("unit"), 10) or "m", "direction": "up" if up else "down",
                         "markers": markers, "end_label": _s(g.get("end_label"), 28) or ("Peak" if up else "Bottom"),
                         "label": _s(g.get("label"), 20).upper() or ("HEIGHT" if up else "DEPTH")}
    if kind == "counter":
        value = _num(g.get("value"))
        if value <= 0:
            return None
        return "counter", {"title": title, "value": value, "unit": _s(g.get("unit"), 24), "subtitle": _s(g.get("subtitle"), 90),
                           "decimals": 0 if float(value).is_integer() else (1 if value >= 10 else 2)}
    if kind == "compare":
        items = [{"label": _s(i.get("label"), 30), "value": _num(i.get("value"))} for i in (g.get("items") or []) if isinstance(i, dict)]
        items = [i for i in items if i["value"] > 0 and i["label"]][:6]
        if len(items) < 2:
            return None
        return "compare", {"title": title, "items": items, "unit": _s(g.get("unit"), 12),
                           "decimals": 0 if all(float(i["value"]).is_integer() for i in items) else 1}
    if kind == "timeline":
        ev = [{"year": _s(e.get("year"), 12), "label": _s(e.get("label"), 50)} for e in (g.get("events") or []) if isinstance(e, dict)]
        ev = [e for e in ev if e["year"] and e["label"]][:5]
        if len(ev) < 2:
            return None
        return "timeline", {"title": title, "events": ev}
    return None


def auto_graphic(narration):
    """Last-resort graphic from the first number in the narration."""
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(%|percent|[A-Za-z]+)?", narration)
    if not m:
        return None
    val = _num(m.group(1))
    if val <= 0:
        return None
    unit = (m.group(2) or "").replace("percent", "%")
    if unit.lower() in ("a", "the", "of", "in", "and", "is", "to", "times"):
        unit = ""
    return clean_graphic({"type": "counter", "title": " ".join(narration.split()[:7]), "value": val, "unit": unit})


# --------------------------------------------------------------------------
# AI images (free providers) + Ken Burns zoom
# --------------------------------------------------------------------------
def _valid_image(data):
    import io

    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        return im.size[0] >= 256
    except Exception:
        return False


def _pollinations(prompt, seed, w=1080, h=1920):
    raise RuntimeError('DISABLED_PAID_402')  # Pollinations now requires payment
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) +
           f"?width={w}&height={h}&nologo=true&model={os.getenv('POLLINATIONS_MODEL', 'flux')}&seed={seed}")
    headers = dict(UA)
    if os.getenv("POLLINATIONS_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_TOKEN"]
    r = requests.get(url, headers=headers, timeout=150)
    r.raise_for_status()
    return r.content


def _gemini_image(prompt, seed, w=0, h=0):
    raise RuntimeError('DISABLED_PAID_402')  # Gemini quota gone
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    r = client.models.generate_content(model=os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image"),
                                       contents=prompt + " Vertical 9:16 portrait composition.")
    for cand in r.candidates or []:
        for part in cand.content.parts or []:
            if getattr(part, "inline_data", None) and part.inline_data.data:
                return part.inline_data.data
    raise RuntimeError("Gemini returned no image")


PROVIDERS = {"pollinations": _pollinations, "gemini": _gemini_image}


def ai_image(prompt, dest_png, seed=None):
    """Try each provider in order. Returns path or None."""
    seed = seed if seed is not None else random.randint(1, 10 ** 6)
    full = f"{prompt}, {IMAGE_STYLE}"
    for name in IMAGE_PROVIDERS:
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        for attempt in range(2):
            try:
                data = fn(full, seed)
                if not _valid_image(data):
                    raise RuntimeError("provider returned a non-image")
                Path(dest_png).write_bytes(data)
                return Path(dest_png)
            except Exception as ex:
                log(f"image provider {name} attempt {attempt + 1} failed: {str(ex)[:120]}")
                time.sleep(2 + 3 * attempt)
    return None


def kenburns(img_path, dur, dest, idx=0):
    n = max(2, int(dur * FPS))
    modes = [
        ("min(1.0+0.14*on/{n},1.14)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                  # slow push in
        ("max(1.14-0.14*on/{n},1.0)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                  # pull out
        ("1.12", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),                                      # pan right
        ("1.12", "(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"),                                  # pan left
    ]
    z, x, y = [m.replace("{n}", str(n)) for m in modes[idx % len(modes)]]
    vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={OUT_W}x{OUT_H}:fps={FPS},format=yuv420p")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(img_path), "-vf", vf, "-frames:v", str(n),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(dest)], capture_output=True, text=True)
    if r.returncode != 0 or not Path(dest).exists():
        raise RuntimeError("zoom render failed: " + r.stderr[-300:])
    return Path(dest)


# --------------------------------------------------------------------------
# Optional stock fallback: Pixabay (free key)
# --------------------------------------------------------------------------
def pixabay_clip(query, dest, used):
    key = os.getenv("PIXABAY_API_KEY")
    if not key or not query:
        return None
    try:
        r = requests.get("https://pixabay.com/api/videos/", params={"key": key, "q": query, "per_page": 15, "safesearch": "true"}, timeout=30)
        r.raise_for_status()
        for hit in r.json().get("hits", []):
            if hit["id"] in used:
                continue
            vids = hit.get("videos", {})
            pick = vids.get("large") or vids.get("medium") or vids.get("small")
            if not pick or not pick.get("url"):
                continue
            data = requests.get(pick["url"], timeout=120)
            data.raise_for_status()
            Path(dest).write_bytes(data.content)
            used.add(hit["id"])
            return Path(dest)
    except Exception as ex:
        log("pixabay failed:", str(ex)[:120])
    return None


# --------------------------------------------------------------------------
# Visual planning with the LLM (one extra Gemini call per video)
# --------------------------------------------------------------------------
PLAN_PROMPT = """You are the art director of a viral 3D-explainer YouTube Short. For each narration line below, choose how to show it.

Return ONLY JSON: {{"scenes": [ {{"kind": "image" or "graphic", "image_prompt": "...", "graphic": {{...}} }} ]}} with EXACTLY {n} entries in order.

Rules:
- kind "image": image_prompt = 12 to 30 words describing ONE clear subject and setting for a stylized 3D render (example: "a tiny yellow submarine descending into a glowing deep blue ocean trench, light beams from above"). No text, no real people, no brands, no logos, no celebrities. Always fill image_prompt, even for graphic scenes (it is the fallback).
- kind "graphic" ONLY when the line contains a concrete number, measurement, ranking or timeline whose values you are sure about. At most {maxg} graphic scenes. The first scene must be an image.
- graphic formats:
  {{"type":"depth","title":"short title","value":10935,"unit":"m","direction":"down"|"up","markers":[{{"label":"Mount Everest height","value":8849}}],"end_label":"Challenger Deep"}}
  {{"type":"counter","title":"short title","value":1000000,"unit":"degrees","subtitle":"one short line"}}
  {{"type":"compare","title":"short title","unit":"km","items":[{{"label":"Earth","value":12742}},{{"label":"Jupiter","value":139820}}]}}
  {{"type":"timeline","title":"short title","events":[{{"year":"1969","label":"Moon landing"}},{{"year":"2026","label":"Today"}}]}}
- Only use numbers that appear in the narration or that you are certain are correct.

Topic: {topic}
Narration lines:
{lines}
"""


def enrich_plan(plan, call_llm):
    scenes = plan["scenes"]
    if all("kind" in s for s in scenes):
        return plan
    items = None
    if ENABLE_LLM_VISUALS:
        lines = "\n".join(f"{i + 1}. {s['narration']}" for i, s in enumerate(scenes))
        prompt = PLAN_PROMPT.format(n=len(scenes), maxg=max(1, len(scenes) // 3), topic=plan.get("topic", ""), lines=lines)
        try:
            data = call_llm(prompt)
            items = data.get("scenes") if isinstance(data, dict) else None
        except (Exception, SystemExit) as ex:
            log("visual planning skipped:", str(ex)[:120])
    for i, s in enumerate(scenes):
        it = items[i] if items and i < len(items) and isinstance(items[i], dict) else {}
        s["kind"] = "graphic" if (it.get("kind") == "graphic" and i > 0) else "image"
        s["image_prompt"] = _s(it.get("image_prompt"), 300) or _s(s.get("visual_query"), 100) or "abstract glowing shapes"
        s["graphic"] = it.get("graphic")
    return plan


# --------------------------------------------------------------------------
# Main entry used by pipeline.py
# --------------------------------------------------------------------------
def make_clip(sc, dest, used, stock_fetch, dur, idx):
    """Return a path to a vertical clip at least `dur` seconds long. Never returns None."""
    dest = Path(dest)
    dur = max(dur, 3.0) + 0.5
    kind = sc.get("kind") or "image"
    graphic = clean_graphic(sc.get("graphic")) or (auto_graphic(sc["narration"]) if kind == "graphic" else None)
    order = ["graphic", "image"] if (kind == "graphic" and graphic) else ["image", "graphic"]
    for step in order:
        try:
            if step == "image":
                png = ai_image(sc.get("image_prompt") or sc.get("visual_query") or "abstract shapes", dest.with_suffix(".png"))
                if png:
                    kenburns(png, dur, dest, idx)
                    log(f"scene {idx}: AI image")
                    return dest
            elif step == "graphic" and graphic:
                render_graphic(graphic[0], graphic[1], dur, dest, seed=idx + random.randint(0, 3))
                log(f"scene {idx}: animated {graphic[0]} graphic")
                return dest
        except Exception as ex:
            log(f"scene {idx}: {step} failed: {str(ex)[:160]}")
    q = sc.get("visual_query") or ""
    got = pixabay_clip(q, dest, used)
    if got:
        log(f"scene {idx}: Pixabay footage")
        return got
    try:
        got = stock_fetch(q, dest, used) if stock_fetch else None
    except Exception:
        got = None
    if got:
        log(f"scene {idx}: stock footage")
        return got
    render_graphic("ambient", {}, dur, dest, seed=idx)
    log(f"scene {idx}: animated background (no image or footage available)")
    return dest


def test_image_provider():
    """Used by doctor.py. Returns provider name or raises."""
    import tempfile

    p = Path(tempfile.gettempdir()) / "autotube_img_test.png"
    last = None
    for name in IMAGE_PROVIDERS:
        try:
            data = PROVIDERS[name]("a glossy blue 3D sphere on a white background", 7)
            if _valid_image(data):
                return name
            last = "not an image"
        except Exception as ex:
            last = f"{name}: {str(ex)[:120]}"
    raise RuntimeError(last or "no image provider configured")


def _preview():
    out = Path("output") / "visual_preview"
    out.mkdir(parents=True, exist_ok=True)
    samples = {
        "depth": {"type": "depth", "title": "How deep is the ocean?", "value": 10935, "unit": "m",
                  "markers": [{"label": "Mount Everest height", "value": 8849}, {"label": "Eiffel Tower", "value": 330}], "end_label": "Challenger Deep"},
        "counter": {"type": "counter", "title": "Lightning is hotter than the sun", "value": 30000, "unit": "degrees C", "subtitle": "Five times hotter than the sun's surface"},
        "compare": {"type": "compare", "title": "Planet diameters", "unit": "km",
                    "items": [{"label": "Earth", "value": 12742}, {"label": "Neptune", "value": 49244}, {"label": "Saturn", "value": 116460}, {"label": "Jupiter", "value": 139820}]},
        "timeline": {"type": "timeline", "title": "Race to the moon", "events": [{"year": "1957", "label": "Sputnik launches"}, {"year": "1961", "label": "First human in space"}, {"year": "1969", "label": "Apollo 11 lands"}]},
    }
    for i, (name, g) in enumerate(samples.items()):
        k, p = clean_graphic(g)
        t0 = time.time()
        render_graphic(k, p, 6, out / f"{name}.mp4", seed=i)
        log(f"rendered {name} in {time.time() - t0:.1f}s")
    render_graphic("ambient", {}, 4, out / "ambient.mp4", seed=1)
    log("sample clips are in", out.resolve())
    try:
        log("image provider works:", test_image_provider())
    except Exception as ex:
        log("AI image provider NOT working right now:", ex)


if __name__ == "__main__":
    if "--preview" in sys.argv:
        _preview()
    else:
        print(__doc__)
