"""anim_char.py - the code-drawn anime narrator (blinks, lip-sync, gestures, emotions)"""
import math
from PIL import Image
from anim_core import R, UD, star_pts

CHAR = dict(hair="#25c8b0", hair_dark="#12907f", hair_light="#8af3de",
            skin="#ffe3d0", skin_dark="#f1b99b", blush="#ffa9a9",
            hoodie="#ffc933", hoodie_dark="#d99a00",
            eye="#19a3cc", eye_dark="#0b5c86", eye_light="#86e8ff",
            line="#4a2a3a", mouth="#7a2c3b", tongue="#ff8fa3")

EMO = {
    "happy":     dict(raise_=0,   tilt=0,   eye=1.0,  iris=1.0,  mouth="smile"),
    "excited":   dict(raise_=-10, tilt=-4,  eye=1.05, iris=1.08, mouth="grin", sparkle=True),
    "surprised": dict(raise_=-22, tilt=0,   eye=1.12, iris=0.78, mouth="o"),
    "sad":       dict(raise_=4,   tilt=-16, eye=0.92, iris=1.1,  mouth="frown"),
    "thinking":  dict(raise_=-6,  tilt=0,   eye=0.95, iris=1.0,  mouth="flat", look=(-16, -22)),
    "angry":     dict(raise_=8,   tilt=17,  eye=0.85, iris=0.88, mouth="frown2"),
    "neutral":   dict(raise_=0,   tilt=0,   eye=1.0,  iris=1.0,  mouth="flat_smile"),
}


def _eye(u, side, e, iris, look, sparkle, c):
    ex, ey = side * 78, 90
    if e < 0.2:                                   # blink: relaxed closed eye
        u.arc(ex - 48, ey - 24, ex + 48, ey + 24, 15, 165, c["line"], 10)
        u.line([(ex + side * 46, ey + 2), (ex + side * 66, ey - 12)], c["line"], 8)
        return
    ry = 62 * e
    lx, ly = look[0] * 0.5, look[1] * 0.5
    u.ellipse(ex, ey, 52, ry, fill="#ffffff")
    ir, iry = 40 * iris, min(ry - 3, 54 * iris)
    cy = ey + ly + 3
    u.ellipse(ex + lx, cy, ir, iry, fill=c["eye_dark"])
    u.ellipse(ex + lx, cy + iry * 0.18, ir * 0.84, iry * 0.76, fill=c["eye"])
    u.ellipse(ex + lx, cy + iry * 0.48, ir * 0.58, iry * 0.40, fill=c["eye_light"])
    u.ellipse(ex + lx, cy + 2, ir * 0.42, iry * 0.52, fill="#1a1020")
    u.ellipse(ex + lx - 14, cy - iry * 0.38, 15, 15, fill="#ffffff")
    u.ellipse(ex + lx + 15, cy + iry * 0.36, 7, 7, fill="#ffffff")
    if sparkle:
        u.poly(star_pts(ex + lx + 17, cy - iry * 0.1, 13, 4, 0.3, 0), fill="#ffffff")
    u.arc(ex - 55, ey - ry - 7, ex + 55, ey + ry + 7, 190, 350, c["line"], 15)
    u.line([(ex + side * 49, ey - ry * 0.55), (ex + side * 70, ey - ry * 0.85)], c["line"], 11)


def _mouth(u, kind, mo, c):
    y0 = 172
    if kind == "o" and mo < 0.12:
        u.ellipse(0, y0 + 8, 20, 27, fill=c["mouth"])
        return
    if mo > 0.1 or kind == "grin":
        o = max(mo, 0.5 if kind == "grin" else 0.0)
        wm = 66 + 30 * o
        hm = 12 + 60 * o
        u.chord(-wm / 2, y0 - hm, wm / 2, y0 + hm, 0, 180, c["mouth"])
        u.ellipse(0, y0 + hm * 0.62, wm * 0.27, hm * 0.30, fill=c["tongue"])
        return
    if kind == "smile":
        u.arc(-36, y0 - 22, 36, y0 + 18, 15, 165, c["mouth"], 7)
    elif kind == "flat_smile":
        u.arc(-22, y0 - 8, 22, y0 + 14, 15, 165, c["mouth"], 6)
    elif kind in ("frown", "frown2"):
        u.arc(-30, y0 - 2, 30, y0 + 34, 200, 340, c["mouth"], 7)
    else:
        u.line([(-22, y0 + 6), (22, y0 + 6)], c["mouth"], 6)


def _head(u, t, emo, mo, blink, c):
    e = EMO.get(emo, EMO["happy"])
    look = e.get("look", (math.sin(t * 0.7) * 6, 0))
    # hair behind head
    u.ellipse(0, -5, 254, 268, fill=c["hair_dark"])
    # face
    u.ellipse(0, 40, 176, 186, fill=c["skin"], outline=c["skin_dark"], width=5)
    if emo != "angry":
        for s in (-1, 1):
            u.ellipse(s * 112, 136, 34, 17, fill=c["blush"])
    u.arc(-7, 120, 7, 136, 20, 160, c["skin_dark"], 4)
    _mouth(u, e["mouth"], mo, c)
    eo = e["eye"] * (1 - blink)
    for s in (-1, 1):
        _eye(u, s, eo, e["iris"], look, e.get("sparkle", False), c)
    # side locks (in front of the face edges)
    sw = math.sin(t * 1.8) * 9
    for s in (-1, 1):
        u.poly([(s * 238, -30), (s * 300 + sw * s * 0.4, 120), (s * 286 + sw * s, 335),
                (s * 214 + sw * s * 0.5, 310), (s * 190, 110)], fill=c["hair"])
    # bangs
    pts = []
    for i in range(21):
        a = math.radians(180 + i * 9)
        pts.append((250 * math.cos(a), -5 + 266 * math.sin(a)))
    xs = [226, 186, 140, 96, 50, 6, -40, -86, -132, -178, -222]
    tips = [-4, -52, 4, -58, 8, -62, 2, -56, 6, -50, -2]
    for x, y in zip(xs, tips):
        pts.append((x, y))
    u.poly(pts, fill=c["hair"])
    u.arc(-205, -235, 205, 0, 205, 255, c["hair_light"], 22)
    # ahoge
    sway = math.sin(t * 2.4) * 12
    u.line([(-6, -258), (-26 + sway * 0.4, -322), (10 + sway, -362), (44 + sway, -338)], c["hair"], 17)
    # eyebrows (over the bangs)
    for s in (-1, 1):
        y = 14 + e["raise_"]
        tl = e["tilt"] * (1 if s == 1 else 1)
        if emo == "thinking" and s == 1:
            y -= 14
        u.line([(s * 40, y + tl * 0.7), (s * 80, y - 9), (s * 120, y - tl * 0.7)], c["line"], 11)


def _ik(S, T, L1, L2, side):
    dx, dy = T[0] - S[0], T[1] - S[1]
    d = max(abs(L1 - L2) + 1e-3, min(math.hypot(dx, dy), L1 + L2 - 1e-3))
    a = math.atan2(dy, dx)
    A = math.acos(max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
    best = None
    for sg in (-1, 1):
        ang = a + sg * A
        E = (S[0] + L1 * math.cos(ang), S[1] + L1 * math.sin(ang))
        score = E[0] * side + 0.5 * E[1]          # prefer the elbow outside and low
        if best is None or score > best[0]:
            best = (score, E)
    H = (S[0] + d * math.cos(a), S[1] + d * math.sin(a))
    return best[1], H


def _targets(gesture, t, aside):
    T = {1: (262 + 4 * math.sin(t * 1.7), 610), -1: (-262 + 4 * math.sin(t * 1.7 + 1), 610)}
    if gesture == "wave":
        T[aside] = (aside * (340 + 24 * math.sin(t * 9)), 60 + 14 * math.sin(t * 9 + 1.5))
    elif gesture == "cheer":
        T[1] = (310, 40 + 16 * math.sin(t * 10))
        T[-1] = (-310, 40 + 16 * math.sin(t * 10 + 1))
    elif gesture == "think":
        T[aside] = (aside * 96, 268)
    elif gesture == "point":
        T[aside] = (aside * 480, 170 + 8 * math.sin(t * 3))
    return T


def draw_character(canvas, hx, hy, t, emo, gesture, aside, mo, blink):
    """hx, hy = head centre in design units. aside = +1/-1: the screen side of the gesturing arm."""
    c = CHAR
    u = UD(canvas, hx, hy)
    breath = math.sin(t * 2.2) * 4
    # torso (runs off the bottom of the frame)
    u.rrect(-240, 244 + breath * 0.5, 240, 1200, 96, fill=c["hoodie"], outline=c["hoodie_dark"], width=6)
    u.rrect(-46, 150, 46, 300, 20, fill=c["skin_dark"])
    u.ellipse(0, 266, 170, 64, fill=c["hoodie_dark"])
    u.ellipse(0, 260, 112, 40, fill=c["skin_dark"])
    for s in (-1, 1):
        u.line([(s * 50, 312), (s * 54, 430)], "#fff7e0", 8)
        u.ellipse(s * 54, 436, 11, 11, fill="#fff7e0")
    u.poly(star_pts(0, 520, 46, 5, 0.45), fill="#ffffff")
    u.rrect(-140, 690, 140, 830, 44, fill=c["hoodie"], outline=c["hoodie_dark"], width=6)

    # head (own layer so it can tilt)
    lw = int(900 * R.S)
    layer = Image.new("RGBA", (lw, lw), (0, 0, 0, 0))
    _head(UD(layer, 450, 430), t, emo, mo, blink, c)
    bias = {"sad": 3, "thinking": -4, "angry": -2}.get(emo, 0)
    ang = math.sin(t * 1.2) * 2.4 + bias + (mo * 1.5)
    layer = layer.rotate(ang, resample=Image.BICUBIC, center=(450 * R.S, 660 * R.S))
    dx = math.sin(t * 0.9) * 5
    dy = breath - mo * 3
    canvas.paste(layer, (int((hx - 450 + dx) * R.S), int((hy - 430 + dy) * R.S)), layer)

    # arms (on top of the head so hands can reach the face)
    T = _targets(gesture, t, aside)
    for side in (-1, 1):
        S = (side * 218, 300 + breath * 0.5)
        E, Hd = _ik(S, T[side], 172, 172, side)
        u.line([S, E, Hd], c["hoodie_dark"], 104)
        u.line([S, E, Hd], c["hoodie"], 90)
        u.ellipse(Hd[0], Hd[1], 48, 48, fill=c["skin"], outline=c["skin_dark"], width=5)
