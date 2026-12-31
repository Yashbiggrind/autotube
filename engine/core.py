"""Core drawing helpers for the animation engine.

Only numpy + OpenCV + Pillow are used: no GPU, no Blender, no stock footage.
All scene code is written in a 1080x1920 "design" space and scaled by ctx.U.
"""
import functools
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

DW, DH = 1080, 1920


def bgr(r, g, b):
    return (int(b), int(g), int(r))


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def ease_io(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.9):
    t = clamp(t) - 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2


def pop(t):
    """0 -> overshoot -> 1 spring used for every element that appears."""
    return ease_out_back(t) if t > 0 else 0.0


class Ctx:
    def __init__(self, scale=1.0, fps=30, seed=7):
        self.W = int(round(DW * scale / 2)) * 2
        self.H = int(round(DH * scale / 2)) * 2
        self.U = self.H / DH
        self.fps = fps
        self.seed = seed
        self._cache = {}
        self.glow = np.zeros((self.H, self.W, 3), np.uint8)

    def cached(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def reset_glow(self):
        self.glow[:] = 0

    def p(self, v):
        return int(round(v * self.U))


def vgradient(ctx, top, bot):
    def make():
        t = np.linspace(0, 1, ctx.H, dtype=np.float32)[:, None, None]
        a = np.array(top, np.float32)[None, None, :]
        b = np.array(bot, np.float32)[None, None, :]
        col = a + (b - a) * t
        return np.repeat(col, ctx.W, axis=1).astype(np.uint8)

    return ctx.cached(("vg", top, bot), make)


def rgradient(ctx, inner, outer, cx=0.5, cy=0.5, rad=0.8, power=1.0):
    def make():
        ys, xs = np.mgrid[0:ctx.H, 0:ctx.W].astype(np.float32)
        d = np.sqrt(((xs - cx * ctx.W) / ctx.W) ** 2 + ((ys - cy * ctx.H) / ctx.W) ** 2) / rad
        d = np.clip(d, 0, 1) ** power
        a = np.array(inner, np.float32)[None, None, :]
        b = np.array(outer, np.float32)[None, None, :]
        return (a + (b - a) * d[..., None]).astype(np.uint8)

    return ctx.cached(("rg", inner, outer, cx, cy, rad, power), make)


def vignette(ctx, strength=0.5):
    def make():
        ys, xs = np.mgrid[0:ctx.H, 0:ctx.W].astype(np.float32)
        d = ((xs / ctx.W - 0.5) * 1.6) ** 2 + ((ys / ctx.H - 0.5) * 1.15) ** 2
        v = np.clip(1 - strength * d, 0.25, 1.0)
        return np.repeat((v * 255).astype(np.uint8)[..., None], 3, axis=2)

    return ctx.cached(("vig", strength), make)


def _bucket(r, step=8):
    return max(step, int(math.ceil(r / step) * step))


@functools.lru_cache(maxsize=600)
def _ball_sprite(rb, color, lx, ly, spec, rim):
    n = 2 * rb + 4
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    c = (n - 1) / 2.0
    nx = (xs - c) / rb
    ny = (ys - c) / rb
    d2 = nx * nx + ny * ny
    dist = np.sqrt(d2)
    pixels_inside = (1.0 - dist) * rb
    alpha = np.clip((pixels_inside + 0.75) / 1.5, 0, 1)
    nz = np.sqrt(np.clip(1 - d2, 0, 1))
    lz = math.sqrt(max(0.05, 1 - lx * lx - ly * ly))
    lam = np.clip(nx * lx + ny * ly + nz * lz, 0, 1)
    shade = 0.35 + 0.75 * lam
    col = np.array(color, np.float32)[None, None, :] * shade[..., None]
    hx, hy, hz = lx, ly, lz + 1.0
    hn = math.sqrt(hx * hx + hy * hy + hz * hz)
    h = np.clip(nx * hx / hn + ny * hy / hn + nz * hz / hn, 0, 1)
    col += ((h ** 8) * spec * 220)[..., None]
    if rim is not None:
        col += (((1 - nz) ** 3)[..., None]) * np.array(rim, np.float32)[None, None, :]
    return np.dstack([np.clip(col, 0, 255), alpha * 255]).astype(np.uint8)


@functools.lru_cache(maxsize=200)
def _soft_sprite(rb, color):
    n = 2 * rb + 1
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
    d2 = ((xs - rb) ** 2 + (ys - rb) ** 2) / float(rb * rb)
    inten = np.where(d2 < 1, np.exp(-3.2 * d2), 0)
    return (inten[..., None] * np.array(color, np.float32)[None, None, :]).astype(np.uint8)


def blit(dst, spr, x, y, alpha=1.0):
    H, W = dst.shape[:2]
    h, w = spr.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x0 >= x1 or y0 >= y1:
        return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    a = (s[..., 3:4].astype(np.float32) / 255.0) * alpha
    d = dst[y0:y1, x0:x1].astype(np.float32)
    dst[y0:y1, x0:x1] = (d + (s[..., :3].astype(np.float32) - d) * a).astype(np.uint8)


def blit_add(dst, spr, x, y, k=1.0):
    H, W = dst.shape[:2]
    h, w = spr.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x0 >= x1 or y0 >= y1:
        return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    if k != 1.0:
        s = cv2.convertScaleAbs(s, alpha=k)
    dst[y0:y1, x0:x1] = cv2.add(dst[y0:y1, x0:x1], s)


def blit_scaled(dst, spr, cx, cy, scale=1.0, alpha=1.0):
    if scale <= 0.01 or alpha <= 0.01:
        return
    if abs(scale - 1.0) > 0.01:
        w = max(2, int(spr.shape[1] * scale))
        h = max(2, int(spr.shape[0] * scale))
        spr = cv2.resize(spr, (w, h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    blit(dst, spr, int(cx - spr.shape[1] / 2), int(cy - spr.shape[0] / 2), alpha)


def ball(dst, cx, cy, r, color, sx=1.0, sy=1.0, alpha=1.0, light=(-0.45, -0.55), spec=0.55, rim=None):
    if r < 1.5:
        return
    rb = _bucket(r)
    spr = _ball_sprite(rb, tuple(int(c) for c in color), round(light[0], 2), round(light[1], 2), spec,
                       tuple(rim) if rim else None)
    base = spr.shape[0]
    full = 2 * r * (base / (2.0 * rb))
    w, h = max(2, int(full * sx)), max(2, int(full * sy))
    if (w, h) != (base, base):
        spr = cv2.resize(spr, (w, h), interpolation=cv2.INTER_LINEAR)
    blit(dst, spr, int(cx - w / 2), int(cy - h / 2), alpha)


def glow_dot(dst, cx, cy, r, color, k=1.0):
    r = max(2.0, r)
    rb = int(math.ceil(r / 4.0) * 4)
    spr = _soft_sprite(rb, tuple(int(c) for c in color))
    size = int(2 * r) + 1
    if size != spr.shape[0]:
        spr = cv2.resize(spr, (size, size), interpolation=cv2.INTER_LINEAR)
    blit_add(dst, spr, int(cx - size / 2), int(cy - size / 2), k)


def shade(color, f):
    return tuple(int(clamp(c * f, 0, 255)) for c in color)


def capsule(dst, p1, p2, width, color):
    w = max(2, int(width))
    p1 = (int(p1[0]), int(p1[1]))
    p2 = (int(p2[0]), int(p2[1]))
    dark, mid, hi = shade(color, 0.62), color, shade(color, 1.22)

    def seg(a, b, wd, col, off=(0, 0)):
        a2, b2 = (a[0] + off[0], a[1] + off[1]), (b[0] + off[0], b[1] + off[1])
        cv2.line(dst, a2, b2, col, wd, cv2.LINE_AA)
        cv2.circle(dst, a2, wd // 2, col, -1, cv2.LINE_AA)
        cv2.circle(dst, b2, wd // 2, col, -1, cv2.LINE_AA)

    seg(p1, p2, w, dark)
    o = int(w * 0.08)
    seg(p1, p2, max(2, int(w * 0.80)), mid, (-o, -o))
    seg(p1, p2, max(2, int(w * 0.30)), hi, (-int(w * 0.17), -int(w * 0.2)))


@functools.lru_cache(maxsize=64)
def _rrect_sprite(w, h, rad, color):
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    qx = np.abs(xs - cx) - (w / 2 - rad)
    qy = np.abs(ys - cy) - (h / 2 - rad)
    d = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2) + np.minimum(np.maximum(qx, qy), 0) - rad
    alpha = np.clip(0.5 - d, 0, 1)
    nx = (xs - cx) / (w / 2)
    nz = np.sqrt(np.clip(1 - nx * nx * 0.85, 0, 1))
    lam = np.clip(-0.45 * nx + 0.85 * nz, 0, 1)
    sh = (0.45 + 0.65 * lam) * (1 - 0.28 * (ys / h) ** 2)
    col = np.array(color, np.float32)[None, None, :] * sh[..., None]
    return np.dstack([np.clip(col, 0, 255), alpha * 255]).astype(np.uint8)


def rrect(dst, cx, cy, w, h, rad, color, alpha=1.0):
    wq, hq = max(8, int(w) // 8 * 8), max(8, int(h) // 8 * 8)
    spr = _rrect_sprite(wq, hq, int(min(rad, wq / 2 - 1, hq / 2 - 1)), tuple(int(c) for c in color))
    if (wq, hq) != (int(w), int(h)):
        spr = cv2.resize(spr, (max(2, int(w)), max(2, int(h))), interpolation=cv2.INTER_LINEAR)
    blit(dst, spr, int(cx - spr.shape[1] / 2), int(cy - spr.shape[0] / 2), alpha)


def bloom(ctx, img, strength=1.0, radius=26):
    g = ctx.glow
    small = cv2.resize(g, (g.shape[1] // 4, g.shape[0] // 4), interpolation=cv2.INTER_AREA)
    k = max(3, int(radius * ctx.U / 4) | 1)
    halo = cv2.GaussianBlur(small, (k, k), 0)
    halo = cv2.resize(halo, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_LINEAR)
    out = cv2.add(img, g)
    return cv2.add(out, cv2.convertScaleAbs(halo, alpha=1.6 * strength))


def apply_camera(img, zoom, px, py, rot):
    H, W = img.shape[:2]
    M = cv2.getRotationMatrix2D((W / 2, H / 2), rot, zoom)
    M[0, 2] += px
    M[1, 2] += py
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)


def zoom_blur(img, amt):
    acc = np.zeros(img.shape, np.float32)
    steps = 4
    for i in range(steps):
        acc += apply_camera(img, 1 + amt * i / (steps - 1), 0, 0, 0).astype(np.float32)
    return (acc / steps).astype(np.uint8)


def camera(name, t, dur, U, seed=0):
    p = clamp(t / max(dur, 0.01))
    ph = seed * 1.7
    px = py = rot = 0.0
    if name == "push_in":
        z = 1.05 + 0.17 * ease_io(p)
    elif name == "pull_out":
        z = 1.25 - 0.19 * ease_io(p)
    elif name == "pan_left":
        z = 1.15
        px = lerp(60, -60, ease_io(p)) * U
    elif name == "pan_right":
        z = 1.15
        px = lerp(-60, 60, ease_io(p)) * U
    elif name == "sway":
        z = 1.11
        px = 36 * U * math.sin(t * 1.3 + ph)
        rot = 2.0 * math.sin(t * 1.1 + ph)
    elif name == "shake":
        z = 1.06 + 0.13 * ease_io(p)
        a = 34 * U * math.exp(-t * 2.6)
        px, py = a * math.sin(t * 41), a * math.cos(t * 37)
    else:
        z = 1.06
    px += 7 * U * math.sin(t * 2.1 + ph) + 4 * U * math.sin(t * 4.3 + 1 + ph)
    py += 6 * U * math.sin(t * 1.7 + 2 + ph)
    rot += 0.35 * math.sin(t * 1.9 + ph)
    return z, px, py, rot


class Particles:
    def __init__(self, ctx, n, seed=1, colors=((255, 255, 255),), rmin=2, rmax=9, vy=(-40, -10), vx=(-12, 12),
                 alpha=0.5):
        rng = np.random.default_rng(seed)
        self.n = n
        self.x0 = rng.random(n) * ctx.W
        self.y0 = rng.random(n) * ctx.H
        self.vx = rng.uniform(vx[0], vx[1], n) * ctx.U
        self.vy = rng.uniform(vy[0], vy[1], n) * ctx.U
        self.r = rng.uniform(rmin, rmax, n) * ctx.U
        self.ph = rng.random(n) * 6.28
        self.col = [colors[i % len(colors)] for i in range(n)]
        self.alpha = alpha
        self.W, self.H = ctx.W, ctx.H

    def draw(self, t, target):
        for i in range(self.n):
            x = (self.x0[i] + self.vx[i] * t) % self.W
            y = (self.y0[i] + self.vy[i] * t) % self.H
            a = self.alpha * (0.6 + 0.4 * math.sin(t * 1.7 + self.ph[i]))
            glow_dot(target, x, y, self.r[i], self.col[i], a)


FONT_CANDIDATES = [
    os.getenv("FONT_PATH", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/seguibl.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


@functools.lru_cache(maxsize=64)
def get_font(px):
    for path in FONT_CANDIDATES:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, px)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=px)
    except TypeError:
        return ImageFont.load_default()


def _to_bgra(img):
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@functools.lru_cache(maxsize=600)
def text_sprite(text, px, fill=(255, 255, 255), stroke=0, stroke_fill=(0, 0, 0)):
    f = get_font(px)
    dummy = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    l, t, r, b = dummy.textbbox((0, 0), text, font=f, stroke_width=stroke)
    w, h = r - l + 8, b - t + 8
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4 - l, 4 - t), text, font=f, fill=tuple(fill) + (255,), stroke_width=stroke,
                             stroke_fill=tuple(stroke_fill) + (255,))
    return _to_bgra(img)


@functools.lru_cache(maxsize=800)
def caption_sprite(words, active, px, stroke):
    f = get_font(px)
    dummy = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    space = dummy.textlength(" ", font=f)
    widths = [dummy.textlength(w, font=f) for w in words]
    total = int(sum(widths) + space * (len(words) - 1)) + 2 * stroke + 16
    asc, desc = f.getmetrics()
    h = asc + desc + 2 * stroke + 16
    img = Image.new("RGBA", (total, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = stroke + 8
    for i, w in enumerate(words):
        fill = (255, 214, 10, 255) if i == active else (255, 255, 255, 255)
        d.text((x, 8 + stroke), w, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        x += widths[i] + space
    return _to_bgra(img)


CHIP_COLORS = {
    "good": (46, 204, 113),
    "bad": (255, 84, 84),
    "warn": (255, 196, 40),
    "info": (70, 200, 255),
}


@functools.lru_cache(maxsize=200)
def chip_sprite(text, kind, trend, px):
    col = CHIP_COLORS.get(kind, CHIP_COLORS["info"])
    f = get_font(px)
    dummy = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    tw = int(dummy.textlength(text, font=f))
    pad, gl = int(px * 0.55), int(px * 0.9) if trend else int(px * 0.45)
    h = int(px * 1.9)
    w = pad * 2 + gl + tw + int(px * 0.3)
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 2, fill=(14, 18, 30, 225), outline=col + (255,),
                        width=max(3, px // 12))
    cx, cy = 4 + pad + gl // 2, 4 + h // 2
    s = px * 0.32
    if trend == "up":
        d.polygon([(cx, cy - s), (cx + s, cy + s * 0.7), (cx - s, cy + s * 0.7)], fill=col + (255,))
    elif trend == "down":
        d.polygon([(cx, cy + s), (cx + s, cy - s * 0.7), (cx - s, cy - s * 0.7)], fill=col + (255,))
    else:
        d.ellipse((cx - s * 0.6, cy - s * 0.6, cx + s * 0.6, cy + s * 0.6), fill=col + (255,))
    d.text((4 + pad + gl, 4 + h // 2), text, font=f, fill=(255, 255, 255, 255), anchor="lm")
    return _to_bgra(img)