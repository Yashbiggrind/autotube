import re
from pathlib import Path

p = Path(r'C:\Users\Vansh\AutoTube\engine\scenes.py')
src = p.read_text(encoding='utf-8')
changes = []

# 1. TEMPLATES
if '"stick_figure"' not in src.split('CAMERAS =')[0]:
    old = 'TEMPLATES = ["character_talk", "xray_body", "bloodstream", "big_stat", "graph", "timer", "icon_hero"]'
    new = 'TEMPLATES = ["character_talk", "xray_body", "bloodstream", "big_stat", "graph", "timer", "icon_hero", "stick_figure"]'
    if old in src:
        src = src.replace(old, new, 1); changes.append('TEMPLATES+stick')

# 2. BGS
if '"apocalypse"' not in src.split('XR =')[0]:
    old = 'BGS = ["room", "night", "water", "outdoor"]'
    new = 'BGS = ["room", "night", "water", "outdoor", "apocalypse"]'
    if old in src:
        src = src.replace(old, new, 1); changes.append('BGS+apocalypse')

# 3. _static_bg: add apocalypse before else
if 'kind == "apocalypse"' not in src:
    old = '''        else:
            img = vgradient(ctx, bgr(232, 222, 204), bgr(198, 188, 172)).copy()'''
    apoc = '''        elif kind == "apocalypse":
            img = vgradient(ctx, bgr(20, 10, 40), bgr(180, 40, 30)).copy()
            cv2.circle(ctx.glow, (int(0.72*W), int(0.15*H)), int(0.11*W), bgr(180,40,20), -1, cv2.LINE_AA)
            cv2.circle(img, (int(0.72*W), int(0.15*H)), int(0.075*W), bgr(220,70,40), -1, cv2.LINE_AA)
            rng = np.random.default_rng(42)
            x = 0
            while x < W:
                bw = int(rng.uniform(0.06, 0.14) * W)
                bh = int(rng.uniform(0.28, 0.52) * H)
                cv2.rectangle(img, (x, H - bh), (x + bw, H), bgr(8,6,12), -1)
                for wy in range(H - bh + int(0.05*H), H - int(0.03*H), int(0.055*H)):
                    for wx in range(x + int(0.008*W), x + bw - int(0.008*W), int(0.022*W)):
                        if rng.random() < 0.12:
                            cv2.rectangle(img, (wx, wy), (wx + int(0.010*W), wy + int(0.022*H)), bgr(60,80,140), -1)
                x += bw + int(0.004*W)
            cv2.rectangle(img, (0, int(0.72*H)), (W, H), bgr(12,10,18), -1)
            fog = np.full_like(img, bgr(40,30,60))
            fog_y = int(0.68*H)
            cv2.rectangle(fog, (0, fog_y), (W, fog_y + int(0.06*H)), bgr(50,40,70), -1)
            fog = cv2.GaussianBlur(fog, (0,0), 18*U)
            img = cv2.addWeighted(img, 0.72, fog, 0.28, 0)
            _particles(ctx, ("ash",), 24, colors=((80,80,80),(140,130,120)), rmin=2, rmax=6, vy=(20,50), alpha=0.4).draw(t, ctx.glow)
        else:
            img = vgradient(ctx, bgr(232, 222, 204), bgr(198, 188, 172)).copy()'''
    if old in src:
        src = src.replace(old, apoc, 1); changes.append('_static_bg+apocalypse')

# 4. normalize_scene: stick_figure branch
if 'tpl == "stick_figure"' not in src:
    old = '''    else:
        p = dict(icon=_pick(raw.get("icon"), ICONS, "heart"), text=_clean_text(raw.get("text"), 24).upper(),
                 theme=_pick(raw.get("theme"), list(THEMES), "teal"))'''
    stick = '''    elif tpl == "stick_figure":
        p = dict(
            expression=_pick(raw.get("expression"), ["neutral", "scared", "determined", "zombie"], "neutral"),
            variant=_pick(raw.get("variant"), ["human", "bitten", "zombie"], "human"),
            bg=_pick(raw.get("bg"), BGS, "apocalypse")
        )
    else:
        p = dict(icon=_pick(raw.get("icon"), ICONS, "heart"), text=_clean_text(raw.get("text"), 24).upper(),
                 theme=_pick(raw.get("theme"), list(THEMES), "teal"))'''
    if old in src:
        src = src.replace(old, stick, 1); changes.append('normalize+stick')

# 5. scene_stick function + SCENE_FN register
if 'def scene_stick' not in src:
    old = 'SCENE_FN = {"character_talk": scene_talk, "xray_body": scene_xray, "bloodstream": scene_blood, "big_stat": scene_stat,\n            "graph": scene_graph, "timer": scene_timer, "icon_hero": scene_icon}'
    new = '''def scene_stick(ctx, t, dur, p, cam, si):
    W, H, U = ctx.W, ctx.H, ctx.U
    kind = p.get("bg", "apocalypse")
    base = _static_bg(ctx, kind)
    M = np.float32([[1, 0, -cam[1] * 0.6], [0, 1, -cam[2] * 0.6]])
    img = cv2.warpAffine(base, M, (W, H), borderMode=cv2.BORDER_REFLECT101)
    cx = W / 2 + 4 * U * math.sin(t * 0.8 + si)
    bob = 5 * U * math.sin(t * 4 + si * 2)
    swing = 14 + 4 * math.sin(t * 5 + si)
    variant = p.get("variant", "human")
    expr = p.get("expression", "neutral")
    if variant == "zombie":
        body_col = bgr(80, 200, 100); face_col = bgr(110, 210, 130)
    elif variant == "bitten":
        body_col = bgr(35, 35, 40); face_col = bgr(230, 190, 165)
    else:
        body_col = bgr(35, 35, 40); face_col = bgr(230, 190, 165)
    R = 0.065 * H
    head_cy = 0.16 * H + R + bob
    shoulder_y = 0.35 * H + bob
    hip_y = 0.55 * H + bob
    feet_y = 0.68 * H + bob
    leg_swing = math.sin(t * 4 + si) * 8
    for side in (-1, 1):
        angle = math.radians(10 + leg_swing * side)
        foot_x = cx + side * (0.02 * H) + math.sin(angle) * 0.13 * H
        capsule(img, (cx + side * 0.015 * H, hip_y), (foot_x, feet_y), int(0.022 * H), body_col)
    capsule(img, (cx, shoulder_y), (cx, hip_y), int(0.032 * H), body_col)
    if variant == "zombie":
        for side in (-1, 1):
            hand = (cx + side * 0.055 * H, shoulder_y + 0.04 * H + 3 * math.sin(t * 6 + side) * U)
            capsule(img, (cx + side * 0.02 * H, shoulder_y + 0.01 * H), hand, int(0.018 * H), body_col)
    elif expr == "scared":
        for side in (-1, 1):
            hand = (cx + side * 0.10 * H, shoulder_y - 0.06 * H + 5 * math.sin(t * 8 + side) * U)
            capsule(img, (cx + side * 0.02 * H, shoulder_y + 0.01 * H), hand, int(0.018 * H), body_col)
    else:
        for side in (-1, 1):
            hand = (cx + side * 0.10 * H, shoulder_y + 0.13 * H - abs(swing) * 0.3 * U)
            capsule(img, (cx + side * 0.02 * H, shoulder_y + 0.01 * H), hand, int(0.018 * H), body_col)
    ball(img, cx, head_cy, R, face_col, spec=0.35)
    eye_y = head_cy - 0.20 * R
    eye_dx = 0.40 * R
    for side in (-1, 1):
        ex = cx + side * eye_dx
        if variant == "zombie":
            sz = R * 0.18
            cv2.line(img, (int(ex-sz), int(eye_y-sz)), (int(ex+sz), int(eye_y+sz)), (200,30,30), max(2,int(R*0.08)), cv2.LINE_AA)
            cv2.line(img, (int(ex-sz), int(eye_y+sz)), (int(ex+sz), int(eye_y-sz)), (200,30,30), max(2,int(R*0.08)), cv2.LINE_AA)
        elif expr == "scared":
            ball(img, ex, eye_y, R * 0.22, bgr(250,250,250), spec=0.4)
            cv2.circle(img, (int(ex), int(eye_y + R*0.03)), max(2,int(R*0.10)), (20,20,25), -1, cv2.LINE_AA)
        else:
            cv2.circle(img, (int(ex), int(eye_y)), max(2,int(R*0.10)), (20,20,25), -1, cv2.LINE_AA)
    brow_y = eye_y - R * 0.25
    for side in (-1, 1):
        bx1 = cx + side * (R * 0.15); bx2 = cx + side * (R * 0.60)
        if expr == "scared":
            by1 = brow_y - R * 0.05; by2 = brow_y + R * 0.05
        elif variant == "zombie" or expr == "determined":
            by1 = brow_y + R * 0.05; by2 = brow_y - R * 0.05
        else:
            by1 = by2 = brow_y
        cv2.line(img, (int(bx1), int(by1)), (int(bx2), int(by2)), (30,30,30), max(2,int(R*0.06)), cv2.LINE_AA)
    mouth_y = head_cy + R * 0.40
    if variant == "zombie":
        pts = []
        for k in range(9):
            px = cx - R*0.35 + k*(R*0.70/8)
            py = mouth_y + (R*0.08 if k % 2 == 0 else -R*0.08)
            pts.append((int(px), int(py)))
        cv2.polylines(img, [np.array(pts, np.int32)], False, (200,30,30), max(2,int(R*0.08)), cv2.LINE_AA)
    elif expr == "scared":
        cv2.ellipse(img, (int(cx), int(mouth_y)), (int(R*0.20), int(R*0.26)), 0, 0, 360, (30,15,20), -1, cv2.LINE_AA)
    elif expr == "determined":
        cv2.line(img, (int(cx-R*0.30), int(mouth_y)), (int(cx+R*0.30), int(mouth_y)), (30,30,30), max(2,int(R*0.08)), cv2.LINE_AA)
    else:
        cv2.ellipse(img, (int(cx), int(mouth_y)), (int(R*0.25), int(R*0.08)), 0, 0, 180, (30,30,30), max(2,int(R*0.05)), cv2.LINE_AA)
    if variant == "bitten":
        bite_x = cx - 0.10 * H; bite_y = shoulder_y + 0.10 * H
        for k in range(4):
            a = math.radians(k * 20 - 30)
            cv2.circle(img, (int(bite_x + math.cos(a)*8*U), int(bite_y + math.sin(a)*8*U)), int(4*U), (30,20,200), -1, cv2.LINE_AA)
    return img


SCENE_FN = {"character_talk": scene_talk, "xray_body": scene_xray, "bloodstream": scene_blood, "big_stat": scene_stat,
            "graph": scene_graph, "timer": scene_timer, "icon_hero": scene_icon, "stick_figure": scene_stick}'''
    if old in src:
        src = src.replace(old, new, 1); changes.append('scene_stick+register')

p.write_text(src, encoding='utf-8')
print('PATCHES:')
for c in changes: print('  OK', c)
if not changes: print('  nothing to change (already patched)')