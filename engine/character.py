"""A rigged, shaded "clay 3D" character: expressions, blinking, talking mouth, arm gestures."""
import math

import cv2
import numpy as np

from .core import (ball, bgr, blit, capsule, clamp, ease_out, lerp, rrect)

SKIN = bgr(238, 192, 160)
HAIR = bgr(72, 42, 30)
SHIRT = bgr(62, 116, 214)
IRIS = bgr(96, 62, 38)
WHITE = bgr(246, 246, 246)
MOUTH_IN = (46, 22, 40)

EXPRESSIONS = ["neutral", "shocked", "worried", "strained", "happy", "dizzy"]
GESTURES = ["none", "point_up", "hands_chest", "wave", "hands_head"]

EXPR = {
    "neutral": dict(brow_y=-0.40, tilt=0.0, lid=0.0, eye=1.0, mouth="line"),
    "shocked": dict(brow_y=-0.56, tilt=-0.1, lid=0.0, eye=1.22, mouth="o"),
    "worried": dict(brow_y=-0.44, tilt=-0.55, lid=0.08, eye=1.05, mouth="wavy"),
    "strained": dict(brow_y=-0.34, tilt=0.85, lid=0.26, eye=0.95, mouth="press"),
    "happy": dict(brow_y=-0.48, tilt=-0.12, lid=0.14, eye=1.0, mouth="smile"),
    "dizzy": dict(brow_y=-0.42, tilt=-0.25, lid=0.05, eye=1.1, mouth="wavy"),
}


def _pose(gesture, t):
    sw = 3 * math.sin(t * 1.6)
    idle_r, idle_l = (78 + sw, 84 + sw), (78 - sw, 84 - sw)
    if gesture == "point_up":
        return (-38, -92 + 4 * math.sin(t * 3)), idle_l, idle_r
    if gesture == "wave":
        return (-14, -92 + 28 * math.sin(t * 9)), idle_l, idle_r
    if gesture == "hands_chest":
        return (72, 200), (72, 200), idle_r
    if gesture == "hands_head":
        return (-55, 217), (-55, 217), idle_r
    return idle_r, idle_l, idle_r


def _arm(img, S, th1, th2, side, R):
    L1, L2 = 1.45 * R, 1.30 * R
    a1, a2 = math.radians(th1), math.radians(th2)
    E = (S[0] + L1 * side * math.cos(a1), S[1] + L1 * math.sin(a1))
    Wr = (E[0] + L2 * side * math.cos(a2), E[1] + L2 * math.sin(a2))
    capsule(img, S, E, 0.84 * R, SHIRT)
    capsule(img, E, Wr, 0.6 * R, SKIN)
    ball(img, Wr[0], Wr[1], 0.32 * R, SKIN, spec=0.3)


def draw_character(ctx, img, cx, cy, R, t, expr="neutral", gesture="none", speaking=0.0, look=(0.0, 0.0),
                   flush=0.0, seed=0):
    ex = EXPR.get(expr, EXPR["neutral"])
    bob = 0.014 * R * math.sin(t * 5.6 + seed)
    sway = 0.03 * R * math.sin(t * 2.4 + seed)
    cx, cy = cx + sway, cy + bob
    breath = 1 + 0.018 * math.sin(t * 5.6 + seed)

    def P(dx, dy):
        return (int(cx + dx * R), int(cy + dy * R))

    capsule(img, P(0, 0.7), P(0, 1.45), 0.8 * R, bgr(214, 160, 130))
    rrect(img, cx - sway * 0.4, cy + 3.5 * R, 3.0 * R * breath, 4.4 * R, 0.95 * R, SHIRT)
    k = ease_out(t / 0.35)
    idle = _pose("none", t)
    tgt = _pose(gesture, t)
    arms = []
    for i, side in enumerate((1, -1)):
        a = tuple(lerp(idle[i][j], tgt[i][j], k) for j in range(2))
        arms.append((side, a))
    for side, (th1, th2) in arms:
        _arm(img, (cx + side * 1.22 * R, cy + 1.85 * R), th1, th2, side, R)

    cv2.ellipse(img, P(0, 1.34), (int(0.5 * R), int(0.3 * R)), 0, 0, 180, bgr(222, 170, 140), -1, cv2.LINE_AA)

    for s in (-1, 1):
        ball(img, cx + s * 0.97 * R, cy + 0.08 * R, 0.2 * R, SKIN, spec=0.2)
    ball(img, cx, cy - 0.2 * R, 1.08 * R, HAIR, spec=0.3)
    ball(img, cx, cy, R, SKIN, spec=0.38)
    if flush > 0.01:
        ball(img, cx, cy, R, bgr(225, 70, 70), alpha=0.42 * flush, spec=0.0)

    ball(img, cx + 0.02 * R, cy + 0.17 * R, 0.13 * R, bgr(226, 170, 140), spec=0.3)
    if expr == "strained":
        for s in (-1, 1):
            ball(img, cx + s * 0.64 * R, cy + 0.42 * R, 0.3 * R, bgr(240, 120, 110), alpha=0.5, spec=0.1)
    elif expr == "happy":
        for s in (-1, 1):
            ball(img, cx + s * 0.6 * R, cy + 0.34 * R, 0.2 * R, bgr(244, 140, 130), alpha=0.4, spec=0.0)

    blink_phase = (t + seed) % 3.3
    blink = math.sin(math.pi * blink_phase / 0.15) if blink_phase < 0.15 else 0.0
    lid = clamp(max(ex["lid"], blink))
    fy = clamp(int(cy - 0.5 * R), 0, img.shape[0] - 1)
    fx = clamp(int(cx), 0, img.shape[1] - 1)
    skin_s = tuple(int(c) for c in img[fy, fx])
    for s in (-1, 1):
        exx, eyy = P(s * 0.38, -0.05)
        er = 0.2 * R * ex["eye"]
        ball(img, exx, eyy, er, WHITE, light=(-0.2, -0.3), spec=0.12)
        ix = exx + look[0] * 0.075 * R
        iy = eyy + look[1] * 0.075 * R
        if expr == "dizzy":
            pts = []
            for a in np.linspace(0, 4 * math.pi, 40):
                rr = er * 0.78 * a / (4 * math.pi)
                pts.append((int(exx + rr * math.cos(a + t * 8)), int(eyy + rr * math.sin(a + t * 8))))
            cv2.polylines(img, [np.array(pts, np.int32)], False, (30, 24, 24), max(2, int(0.035 * R)), cv2.LINE_AA)
        else:
            ball(img, ix, iy, 0.12 * R * (0.88 if expr == "shocked" else 1.0), IRIS, spec=0.5)
            cv2.circle(img, (int(ix), int(iy)), max(2, int(0.062 * R)), (14, 12, 12), -1, cv2.LINE_AA)
            cv2.circle(img, (int(ix - 0.035 * R), int(iy - 0.045 * R)), max(2, int(0.024 * R)), WHITE, -1,
                       cv2.LINE_AA)
        if lid > 0.02:
            ye = eyy - er + 2 * er * lid
            pts = [(exx - 1.2 * er, eyy - 1.5 * er), (exx + 1.2 * er, eyy - 1.5 * er)]
            for a in np.linspace(0, math.pi, 14):
                pts.append((exx + 1.2 * er * math.cos(a), ye + 0.28 * er * math.sin(a)))
            cv2.fillPoly(img, [np.array(pts, np.int32)], skin_s, cv2.LINE_AA)
            cv2.polylines(img, [np.array(pts[2:], np.int32)], False, shade(skin_s, 0.55), max(2, int(0.03 * R)),
                          cv2.LINE_AA)

    bw = max(3, int(0.09 * R))
    for s in (-1, 1):
        inner = (cx + s * 0.13 * R, cy + (ex["brow_y"] + 0.17 * ex["tilt"]) * R)
        outer = (cx + s * 0.64 * R, cy + (ex["brow_y"] - 0.07 * ex["tilt"] + 0.04) * R)
        mid = ((inner[0] + outer[0]) / 2, min(inner[1], outer[1]) - 0.04 * R)
        capsule(img, inner, mid, bw, HAIR)
        capsule(img, mid, outer, bw, HAIR)

    mouth = ex["mouth"]
    mp = P(0, 0.54)
    thick = max(3, int(0.045 * R))
    if speaking > 0.06:
        ry = int((0.035 + 0.17 * speaking) * R)
        rx = int(0.19 * R * (0.85 + 0.2 * speaking))
        cv2.ellipse(img, mp, (rx, ry), 0, 0, 360, MOUTH_IN, -1, cv2.LINE_AA)
        if ry > 0.09 * R:
            cv2.ellipse(img, (mp[0], mp[1] + int(ry * 0.45)), (int(rx * 0.6), int(ry * 0.45)), 0, 0, 360,
                        bgr(215, 100, 110), -1, cv2.LINE_AA)
        cv2.ellipse(img, mp, (rx, ry), 0, 0, 360, bgr(170, 100, 90), max(2, thick // 2), cv2.LINE_AA)
    elif mouth == "o":
        cv2.ellipse(img, mp, (int(0.13 * R), int(0.19 * R)), 0, 0, 360, MOUTH_IN, -1, cv2.LINE_AA)
        cv2.ellipse(img, mp, (int(0.13 * R), int(0.19 * R)), 0, 0, 360, bgr(170, 100, 90), thick // 2 + 1, cv2.LINE_AA)
    elif mouth == "smile":
        cv2.ellipse(img, (mp[0], mp[1] - int(0.05 * R)), (int(0.24 * R), int(0.14 * R)), 0, 10, 170, bgr(120, 60, 60),
                    thick, cv2.LINE_AA)
    elif mouth == "wavy":
        pts = [(int(mp[0] + x * R), int(mp[1] + (0.025 * math.sin(x * 22 + t * 6)) * R))
               for x in np.linspace(-0.22, 0.22, 14)]
        cv2.polylines(img, [np.array(pts, np.int32)], False, bgr(120, 60, 60), thick, cv2.LINE_AA)
    elif mouth == "press":
        cv2.line(img, (mp[0] - int(0.2 * R), mp[1]), (mp[0] + int(0.2 * R), mp[1]), bgr(150, 70, 70), thick + 1,
                 cv2.LINE_AA)
    else:
        cv2.line(img, (mp[0] - int(0.17 * R), mp[1]), (mp[0] + int(0.17 * R), mp[1]), bgr(130, 66, 66), thick,
                 cv2.LINE_AA)

    ball(img, cx + 0.06 * R, cy - 0.80 * R, 0.78 * R, HAIR, sx=1.32, sy=0.62, spec=0.35)
    ball(img, cx - 0.62 * R, cy - 0.58 * R, 0.34 * R, HAIR, sx=0.9, sy=1.2, spec=0.3)


def shade(color, f):
    return tuple(int(clamp(c * f, 0, 255)) for c in color)