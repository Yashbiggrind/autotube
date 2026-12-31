"""Scene templates + renderer. Every template is fully animated and never needs external assets."""
import math
import re
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from .character import EXPRESSIONS, GESTURES, draw_character
from .core import (Ctx, Particles, apply_camera, ball, bgr, bloom, blit, blit_scaled, camera, caption_sprite,
                   chip_sprite, clamp, ease_io, ease_out, glow_dot, lerp, pop, rgradient, text_sprite, vgradient,
                   vignette, zoom_blur)

TEMPLATES = ["character_talk", "xray_body", "bloodstream", "big_stat", "graph", "timer", "icon_hero"]
CAMERAS = ["push_in", "pull_out", "pan_left", "pan_right", "sway", "shake"]
ICONS = ["heart", "drop", "lungs", "clock", "warning", "bolt", "brain", "check", "cross", "arrow_up", "arrow_down",
         "star", "bubble", "wave"]
THEMES = {
    "teal": (bgr(6, 24, 40), bgr(12, 96, 112), bgr(90, 235, 235)),
    "purple": (bgr(24, 10, 48), bgr(88, 36, 130), bgr(200, 140, 255)),
    "red": (bgr(40, 6, 10), bgr(140, 22, 36), bgr(255, 120, 110)),
    "blue": (bgr(8, 16, 48), bgr(24, 70, 160), bgr(110, 190, 255)),
    "dark": (bgr(10, 10, 16), bgr(36, 40, 60), bgr(255, 214, 10)),
}
BGS = ["room", "night", "water", "outdoor"]
XR = bgr(120, 230, 255)


def _pick(v, options, default):
    return v if v in options else default


def _num(v, lo, hi, default):
    try:
        return float(min(hi, max(lo, float(v))))
    except (TypeError, ValueError):
        return default


def _clean_text(s, n):
    s = str(s or "").replace("\u2082", "2").replace("\u2083", "3")
    s = re.sub(r"[^\x20-\x7E]", "", s).strip()
    return s[:n]


def normalize_scene(sc, idx, total):
    sc = sc if isinstance(sc, dict) else {}
    fallback = ["xray_body", "bloodstream", "big_stat", "graph", "icon_hero", "timer"]
    tpl = sc.get("template")
    if tpl not in TEMPLATES:
        tpl = "character_talk" if idx in (0, total - 1) else fallback[idx % len(fallback)]
    raw = sc.get("params") if isinstance(sc.get("params"), dict) else {}
    p = {}
    if tpl == "character_talk":
        p = dict(expression=_pick(raw.get("expression"), EXPRESSIONS, "neutral"),
                 gesture=_pick(raw.get("gesture"), GESTURES, "none"),
                 bg=_pick(raw.get("bg"), BGS, BGS[idx % len(BGS)]),
                 props=[i for i in (raw.get("props") or []) if i in ICONS][:3])
    elif tpl == "xray_body":
        labels = []
        for lb in (raw.get("labels") or [])[:3]:
            if isinstance(lb, dict) and lb.get("text"):
                labels.append(dict(text=_clean_text(lb["text"], 16).upper(),
                                   target=_pick(lb.get("target"), ["lungs", "heart", "diaphragm", "head"], "lungs")))
        p = dict(breath=_pick(raw.get("breath"), ["normal", "fast", "hold", "strain", "release"], "normal"),
                 bpm=_num(raw.get("bpm"), 40, 200, 75), bpm_end=_num(raw.get("bpm_end"), 40, 200, _num(raw.get("bpm"), 40, 200, 75)),
                 labels=labels)
    elif tpl == "bloodstream":
        p = dict(color=_pick(raw.get("color"), ["red", "blue"], "red"), co2_rise=bool(raw.get("co2_rise", True)),
                 speed=_num(raw.get("speed"), 0.4, 2.5, 1.0))
    elif tpl == "big_stat":
        p = dict(value=_clean_text(raw.get("value"), 10) or "90%", label=_clean_text(raw.get("label"), 30).upper(),
                 ring=_num(raw.get("ring"), 0, 1, 0.8), icon=_pick(raw.get("icon"), ICONS, "star"),
                 theme=_pick(raw.get("theme"), list(THEMES), "purple"))
    elif tpl == "graph":
        p = dict(title=_clean_text(raw.get("title"), 28).upper(), trend=_pick(raw.get("trend"), ["down", "up", "spike", "wave"], "down"),
                 y_label=_clean_text(raw.get("y_label"), 14).upper(), x_label=_clean_text(raw.get("x_label"), 14).upper(),
                 danger_line=bool(raw.get("danger_line", False)), theme=_pick(raw.get("theme"), list(THEMES), "blue"))
    elif tpl == "timer":
        p = dict(end_seconds=_num(raw.get("end_seconds"), 5, 600, 60), label=_clean_text(raw.get("label"), 24).upper(),
                 theme=_pick(raw.get("theme"), list(THEMES), "dark"))
    else:
        p = dict(icon=_pick(raw.get("icon"), ICONS, "heart"), text=_clean_text(raw.get("text"), 24).upper(),
                 theme=_pick(raw.get("theme"), list(THEMES), "teal"))
    chips = []
    for c in (sc.get("chips") or [])[:3]:
        if isinstance(c, dict) and c.get("text"):
            chips.append(dict(text=_clean_text(c["text"], 16).upper(), kind=_pick(c.get("kind"), ["good", "bad", "warn", "info"], "info"),
                              trend=_pick(c.get("trend"), ["up", "down"], "")))
    return dict(narration=_clean_text(sc.get("narration"), 400), template=tpl,
                camera=_pick(sc.get("camera"), CAMERAS, CAMERAS[idx % len(CAMERAS)]), params=p, chips=chips)


def word_timings(text, speech_dur, t0=0.05):
    words = text.split()
    if not words:
        return []
    w = []
    for x in words:
        extra = 6 if x[-1] in ".?!" else 3 if x[-1] in ",;:" else 0
        w.append(len(x) + 2 + extra)
    tot = float(sum(w))
    span = max(0.3, speech_dur - t0)
    out, t = [], t0
    for x, wt in zip(words, w):
        d = span * wt / tot
        out.append((x, t, t + d))
        t += d
    return out


def caption_lines(timings):
    lines, cur = [], []
    for item in timings:
        chars = sum(len(i[0]) for i in cur) + len(cur) + len(item[0])
        if cur and (len(cur) >= 3 or chars > 17):
            lines.append(cur)
            cur = []
        cur.append(item)
        if item[0][-1] in ".?!":
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return lines


def draw_captions(ctx, img, t, lines):
    if not lines:
        return
    line, idx = lines[-1], 0
    for ln in lines:
        if t < ln[-1][2] + 0.02:
            line = ln
            break
    for i, (w, a, b) in enumerate(line):
        if t >= a:
            idx = i
    start = line[0][1]
    px, stroke = ctx.p(96), ctx.p(9)
    spr = caption_sprite(tuple(w for w, _, _ in line), idx, px, stroke)
    word_t = line[idx][1]
    s = 1 + 0.16 * (1 - ease_out((t - word_t) / 0.16)) if t >= word_t else 1.0
    s *= 0.78 + 0.22 * pop((t - start) / 0.14 + 0.2) if t - start < 0.3 else 1.0
    fit = min(1.0, 0.94 * ctx.W / spr.shape[1])
    blit_scaled(img, spr, ctx.W / 2, ctx.H * 0.775, s * fit)


def draw_icon(dst, name, cx, cy, s, col, t=0.0):
    th = max(3, int(s * 0.14))
    def pt(x, y):
        return (int(cx + x * s), int(cy + y * s))
    def poly(pts, c=col):
        cv2.fillPoly(dst, [np.array([pt(*q) for q in pts], np.int32)], c, cv2.LINE_AA)

    if name == "heart":
        pts = []
        for a in np.linspace(0, 2 * math.pi, 60):
            x = 16 * math.sin(a) ** 3
            y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
            pts.append((x / 16 * 0.95, y / 16 * 0.95 + 0.05))
        poly(pts)
    elif name == "drop":
        circ = [pt(0.62 * math.cos(a), 0.3 + 0.62 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 40)]
        hull = cv2.convexHull(np.array(circ + [pt(0, -0.95)], np.int32))
        cv2.fillPoly(dst, [hull], col, cv2.LINE_AA)
    elif name == "lungs":
        cv2.line(dst, pt(0, -0.95), pt(0, -0.05), col, th, cv2.LINE_AA)
        for sg in (-1, 1):
            cv2.line(dst, pt(0, -0.05), pt(sg * 0.42, 0.2), col, th, cv2.LINE_AA)
            cv2.ellipse(dst, pt(sg * 0.5, 0.2), (int(0.38 * s), int(0.7 * s)), sg * 8, 0, 360, col, -1, cv2.LINE_AA)
    elif name == "clock":
        cv2.circle(dst, pt(0, 0), int(0.9 * s), col, th, cv2.LINE_AA)
        a = t * 2.4
        cv2.line(dst, pt(0, 0), pt(0.7 * math.sin(a), -0.7 * math.cos(a)), col, th, cv2.LINE_AA)
        cv2.line(dst, pt(0, 0), pt(0.4 * math.sin(a / 12), -0.4 * math.cos(a / 12)), col, th, cv2.LINE_AA)
    elif name == "warning":
        poly([(0, -0.95), (0.98, 0.8), (-0.98, 0.8)])
        cv2.line(dst, pt(0, -0.35), pt(0, 0.22), (255, 255, 255), th + 2, cv2.LINE_AA)
        cv2.circle(dst, pt(0, 0.52), max(3, int(0.09 * s)), (255, 255, 255), -1, cv2.LINE_AA)
    elif name == "bolt":
        poly([(0.15, -1), (-0.6, 0.12), (-0.05, 0.12), (-0.2, 1), (0.6, -0.18), (0.05, -0.18)])
    elif name == "brain":
        for (x, y, r) in [(-0.4, -0.2, 0.45), (0.4, -0.2, 0.45), (0, -0.45, 0.45), (-0.3, 0.3, 0.4), (0.3, 0.3, 0.4),
                          (0, 0.05, 0.4)]:
            cv2.circle(dst, pt(x, y), int(r * s), col, -1, cv2.LINE_AA)
        cv2.line(dst, pt(0, -0.8), pt(0, 0.6), (30, 30, 40), max(2, th // 2), cv2.LINE_AA)
    elif name == "check":
        cv2.polylines(dst, [np.array([pt(-0.7, 0.05), pt(-0.2, 0.55), pt(0.75, -0.55)], np.int32)], False, col, th + 3,
                      cv2.LINE_AA)
    elif name == "cross":
        cv2.line(dst, pt(-0.7, -0.7), pt(0.7, 0.7), col, th + 3, cv2.LINE_AA)
        cv2.line(dst, pt(0.7, -0.7), pt(-0.7, 0.7), col, th + 3, cv2.LINE_AA)
    elif name in ("arrow_up", "arrow_down"):
        f = 1 if name == "arrow_up" else -1
        poly([(0, -0.95 * f), (0.78, 0), (0.3, 0), (0.3, 0.9 * f), (-0.3, 0.9 * f), (-0.3, 0), (-0.78, 0)])
    elif name == "star":
        pts = []
        for i in range(10):
            r = 0.98 if i % 2 == 0 else 0.42
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((r * math.cos(a), r * math.sin(a)))
        poly(pts)
    elif name == "bubble":
        cv2.circle(dst, pt(0, 0), int(0.85 * s), col, th, cv2.LINE_AA)
        cv2.ellipse(dst, pt(0, 0), (int(0.6 * s), int(0.6 * s)), 0, 200, 260, (255, 255, 255), th, cv2.LINE_AA)
    elif name == "wave":
        for k in range(3):
            pts = [pt(x, -0.5 + k * 0.5 + 0.18 * math.sin(x * 5 + t * 3 + k)) for x in np.linspace(-0.9, 0.9, 24)]
            cv2.polylines(dst, [np.array(pts, np.int32)], False, col, th, cv2.LINE_AA)
    else:
        cv2.circle(dst, pt(0, 0), int(0.8 * s), col, -1, cv2.LINE_AA)


def icon(ctx, img, name, cx, cy, s, col, t=0.0, glow_k=0.55):
    draw_icon(img, name, cx, cy, s, col, t)
    draw_icon(ctx.glow, name, cx, cy, s, tuple(int(c * glow_k) for c in col), t)


def pill(ctx, img, text, cx, cy, kind, tt, trend="", size=44):
    s = pop(tt)
    if s <= 0.02:
        return
    spr = chip_sprite(text, kind, trend, ctx.p(size))
    half = spr.shape[1] / 2 + 0.085 * ctx.W
    cx = min(max(cx, half), ctx.W - half)
    blit_scaled(img, spr, cx, cy, s)


def _static_bg(ctx, kind):
    W, H, U = ctx.W, ctx.H, ctx.U
    def make():
        if kind == "night":
            img = vgradient(ctx, bgr(8, 12, 34), bgr(34, 26, 70)).copy()
            cv2.circle(img, (int(0.78 * W), int(0.14 * H)), int(0.07 * W), bgr(250, 244, 220), -1, cv2.LINE_AA)
            rng = np.random.default_rng(3)
            x = 0
            while x < W:
                bw = int(rng.uniform(0.08, 0.16) * W)
                bh = int(rng.uniform(0.18, 0.4) * H)
                cv2.rectangle(img, (x, H - bh), (x + bw, H), bgr(14, 14, 34), -1)
                for wy in range(H - bh + 30, H - 30, 60):
                    for wx in range(x + 14, x + bw - 14, 38):
                        if rng.random() < 0.45:
                            cv2.rectangle(img, (wx, wy), (wx + 16, wy + 26), bgr(255, 214, 120), -1)
                x += bw + 6
        elif kind == "water":
            img = vgradient(ctx, bgr(24, 120, 180), bgr(4, 24, 72)).copy()
            for k in range(6):
                x0 = int((0.05 + 0.18 * k) * W)
                cv2.fillPoly(img, [np.array([[x0, 0], [x0 + int(0.08 * W), 0], [x0 + int(0.25 * W), H], [x0 + int(0.05 * W), H]])],
                             bgr(70, 170, 210))
            img = cv2.addWeighted(img, 0.55, vgradient(ctx, bgr(24, 120, 180), bgr(4, 24, 72)), 0.45, 0)
        elif kind == "outdoor":
            img = vgradient(ctx, bgr(110, 180, 238), bgr(214, 234, 246)).copy()
            cv2.circle(img, (int(0.8 * W), int(0.12 * H)), int(0.09 * W), bgr(255, 244, 190), -1, cv2.LINE_AA)
            for cx_, cy_, rw in [(0.2, 0.2, 0.2), (0.6, 0.3, 0.15), (0.35, 0.42, 0.18)]:
                cv2.ellipse(img, (int(cx_ * W), int(cy_ * H)), (int(rw * W), int(0.04 * H)), 0, 0, 360, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.ellipse(img, (int(0.2 * W), int(0.92 * H)), (int(0.7 * W), int(0.22 * H)), 0, 0, 360, bgr(96, 170, 100), -1, cv2.LINE_AA)
            cv2.ellipse(img, (int(0.85 * W), int(0.95 * H)), (int(0.6 * W), int(0.2 * H)), 0, 0, 360, bgr(70, 140, 84), -1, cv2.LINE_AA)
        else:
            img = vgradient(ctx, bgr(232, 222, 204), bgr(198, 188, 172)).copy()
            fy = int(0.80 * H)
            img[fy:] = (img[fy:] * 0.8).astype(np.uint8)
            cv2.rectangle(img, (int(0.06 * W), int(0.09 * H)), (int(0.42 * W), int(0.37 * H)), bgr(255, 250, 236), -1)
            cv2.line(img, (int(0.24 * W), int(0.09 * H)), (int(0.24 * W), int(0.37 * H)), bgr(210, 200, 180), int(14 * U))
            cv2.line(img, (int(0.06 * W), int(0.23 * H)), (int(0.42 * W), int(0.23 * H)), bgr(210, 200, 180), int(14 * U))
            cv2.rectangle(img, (int(0.66 * W), int(0.44 * H)), (W, fy), bgr(118, 160, 130), -1)
            cv2.rectangle(img, (int(0.50 * W), int(0.12 * H)), (int(0.62 * W), int(0.24 * H)), bgr(190, 150, 120), -1)
            cv2.rectangle(img, (int(0.04 * W), int(0.70 * H)), (int(0.16 * W), fy), bgr(170, 110, 90), -1)
            for lx, ly, lr in [(0.10, 0.62, 0.07), (0.07, 0.66, 0.06), (0.14, 0.65, 0.06)]:
                cv2.circle(img, (int(lx * W), int(ly * H)), int(lr * W), bgr(80, 150, 90), -1, cv2.LINE_AA)
        return cv2.GaussianBlur(img, (0, 0), max(2.0, 12 * U))
    return ctx.cached(("bg", kind), make)


def _particles(ctx, key, n=34, **kw):
    return ctx.cached(("pt", key), lambda: Particles(ctx, n, seed=hash(key) % 997, **kw))


def talk_amt(t, speech):
    if t < 0.05 or t > speech:
        return 0.0
    return clamp(0.18 + 0.82 * abs(math.sin(t * 9.5)) * (0.65 + 0.35 * math.sin(t * 3.1)))


def scene_talk(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    kind = p["bg"]
    base = _static_bg(ctx, kind)
    M = np.float32([[1, 0, -cam[1] * 0.6], [0, 1, -cam[2] * 0.6]])
    img = cv2.warpAffine(base, M, (W, H), borderMode=cv2.BORDER_REFLECT101)
    rising = kind == "water"
    _particles(ctx, ("dust", kind), 40, colors=((255, 255, 255), (200, 230, 255)), rmin=3, rmax=16,
               vy=(-90, -40) if rising else (-14, 8), alpha=0.55 if rising else 0.35).draw(t, ctx.glow)
    _shy, _shw, _shh = int(0.87 * H), int(0.30 * W), int(0.05 * H)
    _sh = np.zeros((H, W), np.float32)
    cv2.ellipse(_sh, (int(W / 2), _shy), (_shw, _shh), 0, 0, 360, 1.0, -1, cv2.LINE_AA)
    _sh = cv2.GaussianBlur(_sh, (0, 0), 28 * U)
    img = (img.astype(np.float32) * (1 - _sh[..., None] * 0.45)).astype(np.uint8)
    R = 0.095 * H
    flush = ease_io(t / max(dur, 0.1)) * 0.9 if p["expression"] == "strained" else 0.0
    look = (0.6 * math.sin(t * 0.9 + si), 0.3 * math.sin(t * 0.7))
    draw_character(ctx, img, W / 2, 0.33 * H, R, t, p["expression"], p["gesture"], talk_amt(t, p.get("_speech", dur)),
                   look, flush, seed=si)
    slots = [(0.16, 0.13), (0.84, 0.13), (0.16, 0.28), (0.84, 0.28)]
    for k, name in enumerate(p["props"]):
        sx, sy = slots[k]
        tt = (t - 0.4 - 0.35 * k) / 0.35
        if tt <= 0:
            continue
        s = pop(tt)
        cx = sx * W + 14 * U * math.sin(t * 2 + k)
        cy = sy * H + 22 * U * math.sin(t * 2.6 + k * 2)
        col = [bgr(255, 120, 130), bgr(120, 220, 255), bgr(255, 214, 60), bgr(140, 255, 170)][k]
        ball(img, cx, cy, 1.35 * 78 * U * s, bgr(18, 22, 40), alpha=0.8, spec=0.15, rim=shade_c(col, 0.35))
        icon(ctx, img, name, cx, cy, 78 * U * s, col, t, 0.25)
    return img


def _beat(phase):
    phase %= 1.0
    return math.exp(-((phase - 0.08) / 0.05) ** 2) + 0.6 * math.exp(-((phase - 0.30) / 0.07) ** 2)


def _ecg(phase):
    p = phase % 1.0
    g = lambda c, w: math.exp(-((p - c) / w) ** 2)
    return 0.12 * g(0.15, 0.04) - 0.15 * g(0.27, 0.012) + 1.0 * g(0.30, 0.012) - 0.25 * g(0.33, 0.012) + 0.25 * g(0.55, 0.06)


def scene_xray(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    img = rgradient(ctx, bgr(10, 70, 90), bgr(2, 10, 20), 0.5, 0.45, 0.85).copy()
    grid = ctx.cached(("grid", W, H), lambda: _grid(ctx))
    dy = int((t * 30 * U) % (90 * U))
    img = cv2.add(img, np.roll(grid, dy, axis=0))
    cx = W / 2
    mode = p["breath"]
    if mode == "normal":
        b = math.sin(t * 2 * math.pi / 3.6)
    elif mode == "fast":
        b = math.sin(t * 2 * math.pi / 1.3)
    elif mode == "hold":
        b = 1.0 + 0.02 * math.sin(t * 28)
    elif mode == "strain":
        gr = ease_io(t / max(dur, 0.1))
        b = 1.0 + 0.05 * gr * math.sin(t * 38)
    else:
        b = 1.0 - 2.0 * ease_out(t / 0.9) if t < 0.9 else math.sin((t - 0.9) * 2 * math.pi / 2.6) * 0.6 - 1.0 * math.exp(-(t - 0.9)) + 0.0
    L = np.zeros_like(img)
    fill = np.zeros_like(img)
    head = (int(cx), int(0.2 * H))
    hr = int(0.075 * H)
    torso = np.array([(cx - 0.27 * W, 0.30 * H), (cx + 0.27 * W, 0.30 * H), (cx + 0.19 * W, 0.70 * H), (cx - 0.19 * W, 0.70 * H)], np.int32)
    cv2.circle(fill, head, hr, bgr(20, 60, 70), -1, cv2.LINE_AA)
    cv2.fillPoly(fill, [torso], bgr(16, 54, 66), cv2.LINE_AA)
    for sg in (-1, 1):
        cv2.line(fill, (int(cx + sg * 0.27 * W), int(0.32 * H)), (int(cx + sg * 0.36 * W), int(0.50 * H)), bgr(16, 54, 66), int(80 * U))
        cv2.line(fill, (int(cx + sg * 0.36 * W), int(0.50 * H)), (int(cx + sg * 0.33 * W), int(0.66 * H)), bgr(16, 54, 66), int(66 * U))
    img = cv2.add(img, fill)
    lung_s = 1 + 0.17 * b
    lung_col = bgr(255, 150, 175) if mode != "strain" else bgr(215, 130, 190)
    for sg in (-1, 1):
        ball(img, cx + sg * 0.115 * W, 0.465 * H, 0.1 * W, lung_col, sx=0.95 * lung_s, sy=1.75 * lung_s, alpha=0.92,
             rim=(40, 20, 30))
    bpm0, bpm1 = p["bpm"], p["bpm_end"]
    phase = (bpm0 * t + 0.5 * (bpm1 - bpm0) * t * t / max(dur, 0.1)) / 60.0
    hb = _beat(phase)
    ball(img, cx - 0.035 * W, 0.50 * H, 0.052 * W * (1 + 0.16 * hb), bgr(235, 50, 70), sx=0.95, sy=1.1, rim=(60, 0, 10))
    glow_dot(ctx.glow, cx - 0.035 * W, 0.50 * H, 0.1 * W, bgr(255, 60, 80), 0.45 * hb)
    spasm = 0.0
    if mode in ("strain", "hold"):
        gr = ease_io(t / max(dur, 0.1))
        spasm = (gr if mode == "strain" else 0.2) * max(0.0, math.sin(t * (6 + 10 * gr)))
    dia_y = 0.605 * H + (-0.018 * H * b) - 0.03 * H * spasm
    cv2.ellipse(L, (int(cx), int(dia_y)), (int(0.26 * W), int(0.045 * H)), 0, 0, 180, XR, int(9 * U), cv2.LINE_AA)
    cv2.line(L, (int(cx), int(0.31 * H)), (int(cx), int(0.62 * H)), XR, int(10 * U), cv2.LINE_AA)
    for i in range(6):
        y = int((0.345 + 0.043 * i) * H)
        a = int((0.22 - abs(i - 2) * 0.016) * W * (1 + 0.09 * b))
        cv2.ellipse(L, (int(cx), y), (a, int(0.035 * H)), 0, -78, 78, XR, int(9 * U), cv2.LINE_AA)
        cv2.ellipse(L, (int(cx), y), (a, int(0.035 * H)), 0, 102, 258, XR, int(9 * U), cv2.LINE_AA)
    cv2.circle(L, head, hr, XR, int(7 * U), cv2.LINE_AA)
    cv2.polylines(L, [torso], True, bgr(60, 160, 190), int(7 * U), cv2.LINE_AA)
    for sg in (-1, 1):
        cv2.line(L, (int(cx + sg * 0.27 * W), int(0.32 * H)), (int(cx + sg * 0.36 * W), int(0.50 * H)), bgr(60, 160, 190), int(6 * U))
        cv2.line(L, (int(cx + sg * 0.36 * W), int(0.50 * H)), (int(cx + sg * 0.33 * W), int(0.66 * H)), bgr(60, 160, 190), int(6 * U))
    img = cv2.add(img, L)
    ctx.glow = cv2.add(ctx.glow, cv2.convertScaleAbs(L, alpha=0.7))
    sy = int((0.22 + 0.5 * ((t * 0.32) % 1)) * H)
    cv2.rectangle(ctx.glow, (0, sy), (W, sy + int(7 * U)), bgr(80, 230, 255), -1)
    ey, ew = 0.86 * H, 0.84 * W
    pts = []
    for i in range(0, 80):
        tx = max(0.0, t - (79 - i) / 79.0 * 2.2)
        ph = (bpm0 * tx + 0.5 * (bpm1 - bpm0) * tx * tx / max(dur, 0.1)) / 60.0
        pts.append((int(0.08 * W + ew * i / 79.0), int(ey - _ecg(ph) * 0.075 * H)))
    cv2.polylines(ctx.glow, [np.array(pts, np.int32)], False, bgr(90, 255, 140), int(8 * U), cv2.LINE_AA)
    cv2.polylines(img, [np.array(pts, np.int32)], False, bgr(140, 255, 170), int(4 * U), cv2.LINE_AA)
    tgt = {"lungs": (cx + 0.115 * W, 0.44 * H), "heart": (cx - 0.035 * W, 0.50 * H), "diaphragm": (cx + 0.1 * W, dia_y),
           "head": (cx + 0.02 * W, 0.2 * H)}
    for k, lb in enumerate(p["labels"]):
        tt = (t - 0.5 - 0.55 * k) / 0.4
        if tt <= 0:
            continue
        side = 1 if k % 2 == 0 else -1
        tx, ty = tgt[lb["target"]]
        _ly_off = [-0.09, 0.02, 0.11][k % 3]
        lx, ly = cx + side * 0.27 * W, ty + _ly_off * H
        e = ease_out(tt)
        ex, ey2 = lerp(tx, lx, e), lerp(ty, ly, e)
        cv2.line(img, (int(tx), int(ty)), (int(ex), int(ey2)), bgr(255, 255, 255), max(2, int(4 * U)), cv2.LINE_AA)
        cv2.circle(img, (int(tx), int(ty)), int(10 * U), bgr(255, 255, 255), -1, cv2.LINE_AA)
        pill(ctx, img, lb["text"], lx, ly, "info", tt - 0.5, size=42)
    return img


def _grid(ctx):
    g = np.zeros((ctx.H, ctx.W, 3), np.uint8)
    step = max(8, int(90 * ctx.U))
    for x in range(0, ctx.W, step):
        cv2.line(g, (x, 0), (x, ctx.H), bgr(12, 46, 56), 1)
    for y in range(0, ctx.H, step):
        cv2.line(g, (0, y), (ctx.W, y), bgr(12, 46, 56), 1)
    return g


def scene_blood(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    blue = p["color"] == "blue"
    inner, outer = (bgr(150, 30, 40), bgr(26, 2, 6)) if not blue else (bgr(50, 60, 150), bgr(4, 6, 28))
    img = rgradient(ctx, inner, outer, 0.5, 0.42, 0.8, 0.8).copy()
    c = (W / 2, 0.42 * H)
    sp = p["speed"]
    ring = np.zeros_like(img)
    for k in range(9):
        ph = ((t * 0.22 * sp + k / 9.0) % 1.0)
        r = lerp(0.04, 1.5, ph ** 1.9) * W
        a = clamp(ph * 3) * (1 - ph ** 3)
        col = tuple(int(x * a * 0.7) for x in ((255, 90, 90) if not blue else (140, 140, 255)))
        cv2.ellipse(ring, (int(c[0]), int(c[1])), (int(r), int(r * 1.25)), 0, 0, 360, (col[2], col[1], col[0]), max(2, int(12 * U * (0.4 + ph * 2))), cv2.LINE_AA)
    img = cv2.add(img, ring)
    ctx.glow = cv2.add(ctx.glow, cv2.convertScaleAbs(ring, alpha=0.5))
    rng = ctx.cached(("cells", si), lambda: np.random.default_rng(si + 5))
    cells = ctx.cached(("cellp", si), lambda: [(rng.random() * 6.28, rng.random(), rng.uniform(0.7, 1.4), rng.random() * 6.28) for _ in range(70)])
    drawn = []
    for th, off, v, sp0 in cells:
        pp = (t * 0.2 * sp * v + off) % 1.0
        drawn.append((pp, th, sp0))
    drawn.sort()
    for pp, th, sp0 in drawn:
        rr = lerp(0.02, 0.78, pp ** 1.6) * W
        x, y = c[0] + rr * math.cos(th), c[1] + rr * 1.3 * math.sin(th)
        r = lerp(5, 105, pp ** 1.7) * U
        squash = 0.55 + 0.45 * abs(math.cos(sp0 + t * 1.6))
        col = bgr(235, 40, 50) if not blue else bgr(120, 90, 230)
        ball(img, x, y, r, col, sx=1.0, sy=squash, alpha=clamp(pp * 5) * 0.95, rim=(70, 10, 10))
        if r > 22 * U:
            ball(img, x, y, r * 0.42, shade_c(col, 0.55), sx=1.0, sy=squash * 0.9, alpha=0.6, spec=0.0)
    ratio = ease_io(t / max(dur, 0.1)) if p["co2_rise"] else 0.15
    for i in range(26):
        th = i * 2.399 + 1
        pp = (t * 0.26 * sp + i * 0.137) % 1.0
        rr = lerp(0.03, 0.8, pp ** 1.4) * W
        x, y = c[0] + rr * math.cos(th), c[1] + rr * 1.25 * math.sin(th)
        is_co2 = (i / 26.0) < ratio * 0.85
        col = bgr(255, 190, 40) if is_co2 else bgr(80, 220, 255)
        r = lerp(4, 30, pp ** 1.3) * U
        ball(img, x, y, r, col, spec=0.9)
        glow_dot(ctx.glow, x, y, r * 2.8, col, 0.7 * clamp(pp * 4))
        if i % 4 == 0 and pp > 0.35:
            txt = "CO2" if is_co2 else "O2"
            blit(img, text_sprite(txt, ctx.p(34), (255, 255, 255), ctx.p(4)), int(x + r), int(y - r * 2), 0.95 * clamp(pp * 3))
    return img


def shade_c(col, f):
    return tuple(int(clamp(c * f, 0, 255)) for c in col)


def _theme_bg(ctx, theme, t):
    top, bot, acc = THEMES[theme]
    img = vgradient(ctx, top, bot).copy()
    for k in range(5):
        x = (0.1 + 0.2 * k) * ctx.W + 40 * ctx.U * math.sin(t * 0.6 + k)
        y = (0.2 + 0.15 * ((k * 3) % 5)) * ctx.H + 50 * ctx.U * math.sin(t * 0.5 + k * 2)
        glow_dot(ctx.glow, x, y, (120 + 30 * k) * ctx.U, shade_c(acc, 0.35), 0.5)
    _particles(ctx, ("tb", theme), 36, colors=(acc, (255, 255, 255)), rmin=3, rmax=14, vy=(-50, -15), alpha=0.5).draw(t, ctx.glow)
    return img


def scene_stat(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    img = _theme_bg(ctx, p["theme"], t)
    acc = THEMES[p["theme"]][2]
    c = (int(W / 2), int(0.40 * H))
    R = int(0.30 * W)
    prog = ease_out(t / 1.4)
    cv2.circle(img, c, R, shade_c(acc, 0.22), int(26 * U), cv2.LINE_AA)
    end = -90 + 360 * p["ring"] * prog
    cv2.ellipse(img, c, (R, R), 0, -90, end, acc, int(26 * U), cv2.LINE_AA)
    cv2.ellipse(ctx.glow, c, (R, R), 0, -90, end, shade_c(acc, 0.8), int(30 * U), cv2.LINE_AA)
    tip = math.radians(end)
    glow_dot(ctx.glow, c[0] + R * math.cos(tip), c[1] + R * math.sin(tip), 60 * U, (255, 255, 255), 0.8 * prog)
    icon(ctx, img, p["icon"], c[0], c[1] - int(0.5 * R), 70 * U * pop((t - 0.2) / 0.4) + 1, acc, t)
    m = re.search(r"[\d,.]+", p["value"])
    val = p["value"]
    if m:
        try:
            tgt = float(m.group(0).replace(",", ""))
            cur = tgt * prog
            numtxt = f"{int(round(cur)):,}" if tgt >= 100 or float(tgt).is_integer() else f"{cur:.1f}"
            val = p["value"][:m.start()] + numtxt + p["value"][m.end():]
        except ValueError:
            pass
    s = 1 + 0.05 * math.sin(t * 6)
    blit_scaled(img, text_sprite(val, ctx.p(190), (255, 255, 255), ctx.p(8), (0, 0, 0)), c[0], c[1] + 0.12 * R, s)
    if p["label"]:
        blit_scaled(img, text_sprite(p["label"], ctx.p(62), tuple(reversed(acc)), ctx.p(5)), W / 2, c[1] + R + 0.06 * H, pop((t - 0.5) / 0.35))
    return img


def scene_graph(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    img = _theme_bg(ctx, p["theme"], t)
    acc = THEMES[p["theme"]][2]
    x0, x1, y0, y1 = 0.12 * W, 0.90 * W, 0.30 * H, 0.60 * H
    for k in range(5):
        y = int(lerp(y0, y1, k / 4))
        cv2.line(img, (int(x0), y), (int(x1), y), shade_c(acc, 0.25), max(1, int(2 * U)))
    cv2.line(img, (int(x0), int(y1)), (int(x1), int(y1)), acc, int(5 * U), cv2.LINE_AA)
    cv2.line(img, (int(x0), int(y0)), (int(x0), int(y1)), acc, int(5 * U), cv2.LINE_AA)

    def f(u):
        if p["trend"] == "down":
            return 1 - u ** 1.6 * 0.92
        if p["trend"] == "up":
            return 0.08 + u ** 1.7 * 0.9
        if p["trend"] == "spike":
            return 0.2 + 0.75 * math.exp(-((u - 0.62) / 0.12) ** 2)
        return 0.5 + 0.35 * math.sin(u * 7)

    prog = ease_io(t / max(0.5, dur * 0.8))
    n = 90
    pts = [(x0 + (x1 - x0) * i / (n - 1), y1 - (y1 - y0) * f(i / (n - 1))) for i in range(n) if i / (n - 1) <= prog]
    if len(pts) > 1:
        poly = np.array(pts + [(pts[-1][0], y1), (pts[0][0], y1)], np.int32)
        area = np.zeros_like(img)
        cv2.fillPoly(area, [poly], shade_c(acc, 0.25))
        img = cv2.add(img, area)
        cv2.polylines(img, [np.array(pts, np.int32)], False, (255, 255, 255), int(9 * U), cv2.LINE_AA)
        cv2.polylines(ctx.glow, [np.array(pts, np.int32)], False, acc, int(14 * U), cv2.LINE_AA)
        tx, ty = pts[-1]
        glow_dot(ctx.glow, tx, ty, (40 + 12 * math.sin(t * 8)) * U, (255, 255, 255), 0.9)
        ball(img, tx, ty, 16 * U, (255, 255, 255), spec=0.2)
    if p["danger_line"]:
        yd = int(lerp(y1, y0, 0.2))
        for xs in range(int(x0), int(x1), int(50 * U)):
            cv2.line(img, (xs, yd), (xs + int(26 * U), yd), bgr(255, 80, 80), int(6 * U), cv2.LINE_AA)
        pill(ctx, img, "DANGER", x1 - 0.12 * W, yd - 0.04 * H, "bad", (t - 0.8) / 0.4, size=38)
    if p["title"]:
        blit_scaled(img, text_sprite(p["title"], ctx.p(66), (255, 255, 255), ctx.p(6)), W / 2, 0.20 * H, pop((t - 0.1) / 0.4))
    if p["y_label"]:
        blit(img, text_sprite(p["y_label"], ctx.p(40), tuple(reversed(acc)), ctx.p(3)), int(0.05 * W), int(y0 - 0.06 * H))
    if p["x_label"]:
        blit_scaled(img, text_sprite(p["x_label"], ctx.p(40), tuple(reversed(acc)), ctx.p(3)), W / 2 + 0.1 * W, y1 + 0.04 * H, 1.0)
    return img


def scene_timer(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    img = _theme_bg(ctx, p["theme"], t)
    acc = THEMES[p["theme"]][2]
    c = (int(W / 2), int(0.40 * H))
    R = int(0.31 * W)
    prog = clamp(t / max(dur * 0.9, 0.5))
    ball(img, c[0], c[1], R * 1.12, bgr(40, 44, 66), spec=0.4, rim=(40, 40, 60))
    cv2.circle(img, c, R, bgr(14, 16, 28), -1, cv2.LINE_AA)
    for k in range(60):
        a = math.radians(k * 6 - 90)
        r1 = R * (0.88 if k % 5 == 0 else 0.93)
        cv2.line(img, (int(c[0] + R * 0.98 * math.cos(a)), int(c[1] + R * 0.98 * math.sin(a))),
                 (int(c[0] + r1 * math.cos(a)), int(c[1] + r1 * math.sin(a))), (200, 200, 210), max(2, int((5 if k % 5 == 0 else 2) * U)), cv2.LINE_AA)
    hot = bgr(255, int(214 - 150 * prog), int(10 + 30 * prog))
    cv2.ellipse(img, c, (int(R * 0.8), int(R * 0.8)), 0, -90, -90 + 360 * prog, hot, int(22 * U), cv2.LINE_AA)
    cv2.ellipse(ctx.glow, c, (int(R * 0.8), int(R * 0.8)), 0, -90, -90 + 360 * prog, shade_c(hot, 0.7), int(26 * U), cv2.LINE_AA)
    a = math.radians(-90 + 360 * prog)
    cv2.line(img, c, (int(c[0] + R * 0.78 * math.cos(a)), int(c[1] + R * 0.78 * math.sin(a))), (255, 255, 255), int(10 * U), cv2.LINE_AA)
    cv2.circle(img, c, int(18 * U), (255, 255, 255), -1, cv2.LINE_AA)
    sec = int(p["end_seconds"] * prog)
    txt = f"{sec // 60}:{sec % 60:02d}"
    blit_scaled(img, text_sprite(txt, ctx.p(190), (255, 255, 255), ctx.p(7)), c[0], c[1] + 0.45 * R, 1 + 0.03 * math.sin(t * 9))
    if p["label"]:
        blit_scaled(img, text_sprite(p["label"], ctx.p(62), tuple(reversed(acc)), ctx.p(5)), W / 2, c[1] + R + 0.065 * H, pop((t - 0.4) / 0.35))
    return img


def scene_icon(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    img = _theme_bg(ctx, p["theme"], t)
    acc = THEMES[p["theme"]][2]
    c = (int(W / 2), int(0.40 * H))
    for k in range(4):
        ph = (t * 0.5 + k / 4.0) % 1.0
        cv2.circle(ctx.glow, c, int((0.12 + 0.5 * ph) * W), shade_c(acc, 0.7 * (1 - ph)), max(2, int(8 * U)), cv2.LINE_AA)
    s = pop((t - 0.05) / 0.5) * (1 + 0.06 * math.sin(t * 5))
    glow_dot(ctx.glow, c[0], c[1], 0.34 * W * max(s, 0.1), acc, 0.5)
    icon(ctx, img, p["icon"], c[0], c[1], 0.22 * W * s + 1, acc, t, 0.7)
    for k in range(6):
        a = t * 1.2 + k * math.pi / 3
        ball(img, c[0] + 0.34 * W * math.cos(a), c[1] + 0.34 * W * 0.6 * math.sin(a), 14 * U, (255, 255, 255), spec=0.8)
    if p["text"]:
        blit_scaled(img, text_sprite(p["text"], ctx.p(88), (255, 255, 255), ctx.p(7)), W / 2, c[1] + 0.34 * W + 0.1 * H, pop((t - 0.4) / 0.35))
    return img


SCENE_FN = {"character_talk": scene_talk, "xray_body": scene_xray, "bloodstream": scene_blood, "big_stat": scene_stat,
            "graph": scene_graph, "timer": scene_timer, "icon_hero": scene_icon}

CHIP_SLOTS = [(0.5, 0.055), (0.25, 0.13), (0.75, 0.13)]


def draw_chips(ctx, img, t, chips):
    for i, c in enumerate(chips):
        tt = (t - 0.35 - 0.5 * i) / 0.32
        if tt <= 0:
            continue
        sx, sy = CHIP_SLOTS[i % len(CHIP_SLOTS)]
        cx = sx * ctx.W + 8 * ctx.U * math.sin(t * 2 + i)
        cy = sy * ctx.H + 10 * ctx.U * math.sin(t * 2.4 + i * 1.7)
        pill(ctx, img, c["text"], cx, cy, c["kind"], tt, c["trend"], size=50)


def chip_times(chips):
    return [0.35 + 0.5 * i for i in range(len(chips))]


def render_frame(ctx, sc, si, t, dur, cam_seed, timings_lines, log):
    ctx.reset_glow()
    cam = camera(sc["camera"], t, dur, ctx.U, cam_seed)
    try:
        img = SCENE_FN[sc["template"]](ctx, t, dur, sc["params"], cam, si)
    except Exception as ex:
        if not getattr(ctx, "_warned", None) == (si, sc["template"]):
            log(f"scene {si} ({sc['template']}) draw error: {ex}; using fallback")
            ctx._warned = (si, sc["template"])
        ctx.reset_glow()
        img = _theme_bg(ctx, "dark", t)
    img = bloom(ctx, img)
    img = apply_camera(img, *cam)
    img = cv2.multiply(img, vignette(ctx, 0.72), scale=1 / 255.0)
    if t < 0.28:
        k = 1 - t / 0.28
        if si > 0:
            img = zoom_blur(img, 0.16 * k)
            img = cv2.addWeighted(img, 1 - 0.38 * k, np.full_like(img, 255), 0.38 * k, 0)
        else:
            img = (img.astype(np.float32) * (1 - k)).astype(np.uint8)
    draw_chips(ctx, img, t, sc["chips"])
    draw_captions(ctx, img, t, timings_lines)
    _blurred = cv2.GaussianBlur(img, (0, 0), max(0.4, 0.5 * ctx.U))
    img = cv2.addWeighted(img, 0.82, _blurred, 0.18, 0)
    return img


def scene_events(sc, start, dur):
    ev = [(start, "whoosh")]
    for tt in chip_times(sc["chips"]):
        ev.append((start + tt + 0.02, "pop"))
    if sc["template"] == "xray_body":
        bpm = sc["params"]["bpm"]
        n = int(dur * bpm / 60.0)
        ev += [(start + 0.3 + i * 60.0 / bpm, "heart") for i in range(max(0, n - 1))]
    if sc["template"] == "timer":
        ev += [(start + 0.5 + i, "tick") for i in range(int(dur - 0.5))]
    if sc["template"] in ("big_stat", "icon_hero"):
        ev.append((start + 0.2, "hit"))
    return ev


def render_video(scenes, durations, speech_durs, out_path, scale=1.0, fps=30, log=print):
    ctx = Ctx(scale, fps)
    err = tempfile.NamedTemporaryFile(delete=False, suffix=".log")
    vf = "scale=1080:1920:flags=lanczos" if ctx.W != 1080 else "null"
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ctx.W}x{ctx.H}", "-r", str(fps), "-i", "-",
           "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
    events, start = [], 0.0
    try:
        for si, sc in enumerate(scenes):
            dur = durations[si]
            sc["params"]["_speech"] = speech_durs[si]
            lines = caption_lines(word_timings(sc["narration"], speech_durs[si]))
            n = int(round(dur * fps))
            for fi in range(n):
                frame = render_frame(ctx, sc, si, fi / fps, dur, si, lines, log)
                proc.stdin.write(frame.tobytes())
            events += scene_events(sc, start, dur)
            log(f"scene {si + 1}/{len(scenes)} done ({sc['template']}, {dur:.1f}s)")
            start += dur
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        err.seek(0)
        log(Path(err.name).read_text()[-1200:])
        raise RuntimeError("ffmpeg failed while encoding the animation")
    return events