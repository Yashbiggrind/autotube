"""anim_core.py - drawing helpers, backgrounds and emoji stickers for make_anim.py"""
import math, os, random, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter


class _R:
    pass


R = _R()


def set_res(w, h, ss=2):
    R.W, R.H, R.SS = w, h, ss
    R.S = ss * w / 1080.0            # canvas pixels per design unit (design space is 1080 x 1920)
    R.CW, R.CH = int(w * ss), int(h * ss)


set_res(1080, 1920, 2)


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease_out_cubic(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out_back(x):
    x = clamp01(x)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease_out_bounce(x):
    x = clamp01(x)
    n1, d1 = 7.5625, 2.75
    if x < 1 / d1:
        return n1 * x * x
    if x < 2 / d1:
        x -= 1.5 / d1
        return n1 * x * x + 0.75
    if x < 2.5 / d1:
        x -= 2.25 / d1
        return n1 * x * x + 0.9375
    x -= 2.625 / d1
    return n1 * x * x + 0.984375


class UD:
    """Draw with design units (1080x1920 space) on a PIL image, with an origin offset."""

    def __init__(self, img, ox=0.0, oy=0.0):
        self.im = img
        self.d = ImageDraw.Draw(img, "RGBA") if img.mode == "RGB" else ImageDraw.Draw(img)
        self.ox, self.oy = ox, oy

    def P(self, x, y):
        return ((x + self.ox) * R.S, (y + self.oy) * R.S)

    def _w(self, w):
        return max(1, int(round(w * R.S)))

    def ellipse(self, cx, cy, rx, ry, fill=None, outline=None, width=0):
        box = [*self.P(cx - rx, cy - ry), *self.P(cx + rx, cy + ry)]
        if outline:
            self.d.ellipse(box, fill=fill, outline=outline, width=self._w(width))
        else:
            self.d.ellipse(box, fill=fill)

    def poly(self, pts, fill):
        self.d.polygon([self.P(*p) for p in pts], fill=fill)

    def line(self, pts, fill, width, caps=True):
        P = [self.P(*p) for p in pts]
        w = self._w(width)
        self.d.line(P, fill=fill, width=w, joint="curve")
        if caps:
            r = w / 2.0
            for (x, y) in (P[0], P[-1]):
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def arc(self, x0, y0, x1, y1, a0, a1, fill, width):
        self.d.arc([*self.P(x0, y0), *self.P(x1, y1)], a0, a1, fill=fill, width=self._w(width))

    def chord(self, x0, y0, x1, y1, a0, a1, fill):
        self.d.chord([*self.P(x0, y0), *self.P(x1, y1)], a0, a1, fill=fill)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=None, width=0):
        box = [*self.P(x0, y0), *self.P(x1, y1)]
        if outline:
            self.d.rounded_rectangle(box, radius=r * R.S, fill=fill, outline=outline, width=self._w(width))
        else:
            self.d.rounded_rectangle(box, radius=r * R.S, fill=fill)


def star_pts(cx, cy, r, n=5, inner=0.45, rot=-90):
    pts = []
    for i in range(n * 2):
        ang = math.radians(rot + i * 180.0 / n)
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    return pts


# ------------------------------------------------------------------ fonts
FONT_FILES = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"]
_fcache = {}


def get_font(px):
    px = max(8, int(px))
    if px in _fcache:
        return _fcache[px]
    for p in FONT_FILES:
        if os.path.exists(p):
            try:
                _fcache[px] = ImageFont.truetype(p, px)
                return _fcache[px]
            except OSError:
                pass
    _fcache[px] = ImageFont.load_default()
    return _fcache[px]


# ------------------------------------------------------------------ backgrounds
BGS = {
    "sky": ("#4cb8ff", "#dff6ff", "clouds"),
    "sunset": ("#ff8a5c", "#ffd9a0", "clouds"),
    "night": ("#0e1238", "#3a2a70", "stars"),
    "ocean": ("#27a9e1", "#0a3f7a", "bubbles"),
    "space": ("#080418", "#2b1166", "stars"),
    "forest": ("#9be3a0", "#2e8b57", "fireflies"),
    "city": ("#ff7eb6", "#6a5cff", "stars"),
    "candy": ("#ffc4e1", "#c5f0ff", "confetti"),
}
CONF = [(255, 107, 129), (255, 209, 102), (6, 214, 160), (17, 138, 178), (239, 71, 111), (255, 255, 255)]


def gradient(top, bot):
    t = np.linspace(0, 1, R.CH)[:, None, None]
    a = np.array(hexrgb(top), dtype=np.float32)[None, None, :] * (1 - t) + \
        np.array(hexrgb(bot), dtype=np.float32)[None, None, :] * t
    arr = np.broadcast_to(a, (R.CH, R.CW, 3)).astype(np.uint8)
    return Image.fromarray(np.ascontiguousarray(arr))


def make_bg(name, seed):
    if name not in BGS:
        name = "sky"
    top, bot, kind = BGS[name]
    rng = random.Random(seed)
    img = gradient(top, bot)
    u = UD(img)
    if name == "sky":
        for r, a in ((200, 50), (160, 70), (125, 90)):
            u.ellipse(880, 300, r, r, fill=(255, 240, 150, a))
        u.ellipse(880, 300, 88, 88, fill=(255, 226, 90, 255))
    elif name == "sunset":
        for r, a in ((380, 40), (320, 60), (270, 90)):
            u.ellipse(540, 980, r, r, fill=(255, 220, 140, a))
        u.ellipse(540, 980, 230, 230, fill=(255, 236, 150, 255))
        for cx, cy, rx, ry in ((120, 1500, 420, 260), (900, 1520, 460, 280)):
            u.ellipse(cx, cy, rx, ry, fill=(122, 70, 140, 255))
    elif name == "night":
        u.ellipse(850, 330, 100, 100, fill=(255, 250, 220, 255))
        c = img.getpixel((int(880 * R.S), int(310 * R.S)))
        u.ellipse(885, 305, 88, 88, fill=c + (255,))
    elif name == "ocean":
        for i in range(5):
            x = 150 + i * 220
            u.poly([(x, 0), (x + 90, 0), (x + 450, 1920), (x - 160, 1920)], fill=(255, 255, 255, 20))
    elif name == "space":
        u.ellipse(790, 420, 135, 135, fill=(255, 150, 120, 255))
        u.ellipse(750, 390, 55, 40, fill=(255, 190, 150, 255))
        u.d.arc([*u.P(560, 360), *u.P(1020, 470)], 0, 360, fill=(255, 220, 180, 255), width=u._w(14))
        u.ellipse(190, 740, 62, 62, fill=(170, 120, 255, 255))
    elif name == "forest":
        for x in (90, 260, 840, 990, 560):
            h = rng.uniform(450, 700)
            for k in range(3):
                w = 230 - k * 45
                y1 = 1350 - h * (k * 0.28)
                u.poly([(x - w / 2, y1), (x + w / 2, y1), (x, y1 - h * 0.45)], fill=(30, 110, 70, 255))
            u.rrect(x - 18, 1350, x + 18, 1480, 4, fill=(80, 52, 30, 255))
    elif name == "city":
        x = -20
        while x < 1100:
            w = rng.uniform(90, 170)
            h = rng.uniform(300, 700)
            u.rrect(x, 1500 - h, x + w, 1500, 4, fill=(62, 44, 130, 255))
            for wy in range(int(1500 - h + 30), 1480, 56):
                for wx in range(int(x + 16), int(x + w - 20), 38):
                    if rng.random() < 0.55:
                        u.rrect(wx, wy, wx + 16, wy + 24, 2, fill=(255, 220, 120, 255))
            x += w + rng.uniform(4, 22)
    elif name == "candy":
        for _ in range(14):
            r = rng.uniform(60, 200)
            u.ellipse(rng.uniform(0, 1080), rng.uniform(0, 1500), r, r, fill=(255, 255, 255, 80))
    n = {"clouds": 5, "stars": 45, "bubbles": 22, "confetti": 34, "fireflies": 16}[kind]
    parts = [dict(x=rng.uniform(0, 1080), y=rng.uniform(0, 1500), s=rng.uniform(0.6, 1.5),
                  v=rng.uniform(0.5, 1.5), ph=rng.uniform(0, 6.28), c=rng.choice(CONF)) for _ in range(n)]
    return img, kind, parts


def draw_particles(img, kind, parts, t):
    u = UD(img)
    d = u.d
    for p in parts:
        if kind == "clouds":
            x = (p["x"] + t * 20 * p["v"]) % 1600 - 260
            y = 120 + (p["y"] % 650)
            s = p["s"]
            for dx, dy, r in ((0, 0, 70), (70, -25, 80), (145, 0, 65), (70, 20, 70)):
                u.ellipse(x + dx * s, y + dy * s, r * s, r * s * 0.8, fill=(255, 255, 255, 215))
        elif kind == "stars":
            a = int(110 + 145 * (0.5 + 0.5 * math.sin(t * 2.2 * p["v"] + p["ph"])))
            r = 5 + 7 * p["s"]
            u.poly(star_pts(p["x"], p["y"] % 1200, r, 4, 0.35, 0), fill=(255, 255, 240, a))
        elif kind == "bubbles":
            y = (p["y"] + 1700 - t * 60 * p["v"]) % 1750 - 80
            x = p["x"] + math.sin(t * 1.3 + p["ph"]) * 22
            r = 14 + 26 * p["s"]
            u.ellipse(x, y, r, r, fill=(255, 255, 255, 40), outline=(255, 255, 255, 170), width=3)
        elif kind == "confetti":
            y = (p["y"] + t * 120 * p["v"]) % 1800 - 60
            x = p["x"] + math.sin(t * 2 + p["ph"]) * 30
            a = t * 3 * p["v"] + p["ph"]
            w, h = 22 * p["s"], 11 * p["s"]
            pts = [(x + math.cos(a) * w - math.sin(a) * h, y + math.sin(a) * w + math.cos(a) * h),
                   (x - math.cos(a) * w - math.sin(a) * h, y - math.sin(a) * w + math.cos(a) * h),
                   (x - math.cos(a) * w + math.sin(a) * h, y - math.sin(a) * w - math.cos(a) * h),
                   (x + math.cos(a) * w + math.sin(a) * h, y + math.sin(a) * w - math.cos(a) * h)]
            u.poly(pts, fill=p["c"] + (235,))
        elif kind == "fireflies":
            x = p["x"] + math.sin(t * 0.8 * p["v"] + p["ph"]) * 60
            y = (p["y"] % 1300) + math.cos(t * 0.7 * p["v"] + p["ph"]) * 50
            a = int(60 + 150 * (0.5 + 0.5 * math.sin(t * 3 + p["ph"])))
            u.ellipse(x, y, 16, 16, fill=(255, 245, 140, a // 3))
            u.ellipse(x, y, 7, 7, fill=(255, 250, 190, a))


# ------------------------------------------------------------------ emoji stickers
NOTO = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/png/512/emoji_u%s.png"
TWEMOJI = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/%s.png"
EMOJI_FONTS = ["C:/Windows/Fonts/seguiemj.ttf", "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
               "/System/Library/Fonts/Apple Color Emoji.ttc"]
CACHE_DIR = os.path.abspath("emoji_cache")
_sprites = {}


def emoji_key(ch):
    return "_".join("%x" % ord(c) for c in ch if ord(c) != 0xFE0F)


def _from_font(ch, sizes):
    for p in EMOJI_FONTS:
        if not os.path.exists(p):
            continue
        for size in sizes:
            try:
                f = ImageFont.truetype(p, size)
                im = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((size // 2, size // 4), ch, font=f, embedded_color=True)
            except Exception:
                continue
            bb = im.getbbox()
            if not bb:
                continue
            im = im.crop(bb)
            a = np.array(im)
            m = a[..., 3] > 128
            if m.sum() < 50 or a[..., :3][m].std(axis=0).mean() < 10:
                continue                      # empty or single-colour glyph: not a colour emoji
            return im
    return None


def _download(urls):
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read()
            if data[:4] == b"\x89PNG":
                import io
                return Image.open(io.BytesIO(data)).convert("RGBA")
        except Exception:
            continue
    return None


def _fallback_badge(ch):
    im = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon(star_pts(256, 262, 240, 5, 0.5), fill=(255, 200, 60, 255))
    d.polygon(star_pts(256, 262, 170, 5, 0.5), fill=(255, 230, 120, 255))
    return im


def _stickerize(img):
    side = 460
    img = img.copy()
    img.thumbnail((side, side), Image.LANCZOS)
    pad = 40
    base = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    base.paste(img, (pad, pad), img)
    a = base.getchannel("A")
    dil = a.filter(ImageFilter.MaxFilter(23))
    white = Image.new("RGBA", base.size, (255, 255, 255, 255))
    white.putalpha(dil)
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 255))
    shadow.putalpha(dil.filter(ImageFilter.GaussianBlur(10)).point(lambda p: int(p * 0.33)))
    out = Image.new("RGBA", base.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, (0, 12))
    out.alpha_composite(white)
    out.alpha_composite(base)
    return out


def get_sprite(ch):
    """Return a sticker-style RGBA image for an emoji (cached on disk in .\\emoji_cache)."""
    key = emoji_key(ch)
    if key in _sprites:
        return _sprites[key]
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, key + ".png")
    im = None
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:
            im = None
    if im is None:
        im = _from_font(ch, (256, 160))
        if im is None:
            parts = key.split("_")
            names = [key, "_".join(parts[:1] + ["fe0f"] + parts[1:])]
            im = _download([NOTO % n for n in names] + [TWEMOJI % key.replace("_", "-")])
        if im is None:
            im = _from_font(ch, (109,))
        if im is not None:
            try:
                im.save(path)
            except Exception:
                pass
    if im is None:
        im = _fallback_badge(ch)
    _sprites[key] = _stickerize(im)
    return _sprites[key]
