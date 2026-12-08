# -*- coding: utf-8 -*-
"""
==============================================================================
 Blade of Aralan  /  تیغه آرالان      (version 2: pixel-art top-down edition)
 Python + Pygame, everything in ONE file. All graphics & sounds are made by code.

 Install :  pip install pygame-ce arabic-reshaper python-bidi
 Run     :  python main.py

 NEW in this version
   * Pixel-art graphics (320x180, 16px tiles, outlined sprites, day/night tint, glows)
   * Language selection: Persian / English          * 3 difficulty levels
   * Longer story: 9 chapters + 3 side areas + wedding epilogue
   * Return to the village from ANY chapter (Pause menu -> "Return to village")
     to spend coins: blacksmith upgrades, recruit soldiers, heal, read the library

 Controls
   WASD / arrows ... move            J / left click ... attack (3-hit combo)
   K / right click . heavy attack    Space ............ dash (J during dash = dash attack)
   L / Shift ....... block (hold) / parry (tap before a hit)
   E / Enter ....... talk / interact / enter buildings
   F ............... army command   Esc / P ........... pause    F11 ... fullscreen
==============================================================================
"""
import os
import sys
import json
import math
import random
import time
import array

# ---- platform detection (Android / forced touch mode) ---------------------------------------
IS_ANDROID = ("ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ or hasattr(sys, "getandroidapilevel"))
FORCE_MOBILE = IS_ANDROID or ("--mobile" in sys.argv) or os.environ.get("ARALAN_MOBILE") == "1"
if FORCE_MOBILE:
    os.environ.setdefault("SDL_TOUCH_MOUSE_EVENTS", "0")      # we translate touches ourselves

import pygame

try:
    import arabic_reshaper
    try:
        from bidi import get_display
    except Exception:
        from bidi.algorithm import get_display
    HAVE_RTL = True
except Exception:
    HAVE_RTL = False
    print("[!] arabic_reshaper / python-bidi missing -> pip install arabic-reshaper python-bidi")

GAME_TITLE = "Blade of Aralan"
GAME_TITLE_FA = "تیغه آرالان"
SW, SH = 1280, 720                 # window (logical) size
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    GAME_DIR = os.path.dirname(sys.executable)            # PyInstaller .exe
else:
    GAME_DIR = BASE_DIR


def _save_root():
    p = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_ARGUMENT")   # Android: private writable dir
    return p if p else GAME_DIR


SAVE_DIR = os.path.join(_save_root(), "aralan_saves")
LANG = "fa"
FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def TT(fa_text, en_text):
    """A bilingual string (Persian, English)."""
    return (fa_text, en_text)


def L(x):
    if isinstance(x, tuple):
        return x[0] if LANG == "fa" else x[1]
    return x


def set_lang(code):
    global LANG
    LANG = code if code in ("fa", "en") else "fa"
    Fonts.texts.clear()


def num(n):
    return str(n).translate(FA_DIGITS) if LANG == "fa" else str(n)


def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


def norm(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-6 else (0.0, 0.0)


class NullAudio:
    def play(self, name):
        pass


AUDIO = NullAudio()
G = None


def shape(text):
    if LANG != "fa" or not HAVE_RTL or not text:
        return text
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


class Fonts:
    path = None
    fonts = {}
    texts = {}

    @classmethod
    def init(cls):
        dirs = [BASE_DIR, GAME_DIR, getattr(sys, "_MEIPASS", BASE_DIR), os.getcwd()]
        cands = [os.path.join(d, n) for d in dirs for n in
                 ("Vazirmatn-Regular.ttf", "Vazirmatn.ttf", "Vazir.ttf", "Sahel.ttf", "font.ttf")]
        for name in ("vazirmatn", "vazir", "tahoma", "segoeui", "arial", "notosansarabic",
                     "notosansarabicui", "dejavusans", "geezapro", "arialunicodems"):
            try:
                p = pygame.font.match_font(name)
            except Exception:
                p = None
            if p:
                cands.append(p)
        cands += ["/system/fonts/NotoNaskhArabic-Regular.ttf", "/system/fonts/NotoNaskhArabicUI-Regular.ttf",
                  "/system/fonts/NotoSansArabic-Regular.ttf", "/system/fonts/DroidSansArabic.ttf",
                  r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\arial.ttf",
                  "/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/GeezaPro.ttc",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                  "/usr/share/fonts/TTF/DejaVuSans.ttf",
                  "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"]
        for p in cands:
            if p and os.path.exists(p):
                cls.path = p
                break

    @classmethod
    def get(cls, size):
        key = (size, LANG)
        f = cls.fonts.get(key)
        if f is None:
            path = cls.path
            if LANG == "en" and IS_ANDROID:                       # Latin text: Android's Roboto looks best
                for q in ("/system/fonts/Roboto-Regular.ttf", "/system/fonts/DroidSans.ttf"):
                    if os.path.exists(q) and not (cls.path and "Vazir" in cls.path):
                        path = q
                        break
            try:
                f = pygame.font.Font(path, size)
            except Exception:
                f = pygame.font.Font(None, size)
            cls.fonts[key] = f
        return f




def render_text(text, size, color, cache=True):
    text = L(text)
    key = (text, size, color, LANG)
    if cache and key in Fonts.texts:
        return Fonts.texts[key]
    img = Fonts.get(size).render(shape(text), True, color)
    if cache:
        if len(Fonts.texts) > 800:
            Fonts.texts.clear()
        Fonts.texts[key] = img
    return img


_MIRROR = {"topright": "topleft", "topleft": "topright", "midright": "midleft", "midleft": "midright",
           "bottomright": "bottomleft", "bottomleft": "bottomright"}


def draw_text(surf, text, size, color, pos, anchor="center", shadow=True, cache=True, mirror=True, shcol=(34, 22, 24)):
    """Text drawn in 'right-to-left design' coordinates; mirrored automatically for English."""
    x, y = pos
    if mirror and LANG != "fa":
        x = SW - x
        anchor = _MIRROR.get(anchor, anchor)
    img = render_text(text, size, color, cache)
    r = img.get_rect()
    setattr(r, anchor, (int(x), int(y)))
    if shadow:
        surf.blit(render_text(text, size, shcol, cache), (r.x + 2, r.y + 2))
    surf.blit(img, r)
    return r


def wrap_text(text, size, max_w):
    text = L(text)
    font = Fonts.get(size)
    lines, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if cur and font.size(shape(t))[0] > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def mrect(x, y, w, h):
    """mirror a rect (RTL design) for English"""
    return pygame.Rect(x if LANG == "fa" else SW - x - w, y, w, h)


# ----------------------------------------------------------------------------
#  Procedural audio (no external files)
# ----------------------------------------------------------------------------
class Audio:
    def __init__(self, settings):
        self.settings = settings
        self.ok = False
        self.sounds = {}
        self.music = None
        self.music_ch = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            info = pygame.mixer.get_init()
            if info and info[1] == -16:
                self.rate, self.ch = info[0], info[2]
                self.ok = True
        except Exception:
            self.ok = False
        if self.ok:
            try:
                self.build()
            except Exception as e:
                print("audio build failed:", e)
                self.ok = False

    def raw(self, f0, f1, dur, vol=0.4, wave="square", noise=0.0, decay=2.5):
        n = max(1, int(self.rate * dur))
        buf = array.array("h")
        ph = 0.0
        for i in range(n):
            t = i / n
            ph += (f0 + (f1 - f0) * t) / self.rate
            if wave == "square":
                s = 1.0 if (ph % 1.0) < 0.5 else -1.0
            elif wave == "saw":
                s = 2.0 * (ph % 1.0) - 1.0
            else:
                s = math.sin(2 * math.pi * ph)
            if noise:
                s = s * (1.0 - noise) + (random.random() * 2 - 1) * noise
            v = int(s * vol * ((1.0 - t) ** decay) * 32000)
            buf.append(v)
            if self.ch == 2:
                buf.append(v)
        return buf

    def snd(self, *a, **k):
        return pygame.mixer.Sound(buffer=self.raw(*a, **k).tobytes())

    def build(self):
        S = self.sounds
        S["swing"] = self.snd(600, 180, 0.12, 0.25, "sine", 0.6)
        S["hit"] = self.snd(220, 70, 0.15, 0.5, "square", 0.5)
        S["heavy"] = self.snd(150, 40, 0.28, 0.6, "square", 0.6)
        S["parry"] = self.snd(1300, 2100, 0.14, 0.35, "square", 0.1)
        S["block"] = self.snd(300, 200, 0.1, 0.4, "square", 0.4)
        S["hurt"] = self.snd(320, 90, 0.22, 0.45, "saw", 0.2)
        S["coin"] = self.snd(900, 1500, 0.1, 0.3, "square", 0.0, 1.5)
        S["click"] = self.snd(650, 650, 0.04, 0.25, "square", 0.0, 1.0)
        S["bow"] = self.snd(900, 300, 0.1, 0.25, "sine", 0.5)
        S["dash"] = self.snd(300, 900, 0.14, 0.2, "sine", 0.7)
        S["die"] = self.snd(260, 50, 0.35, 0.5, "saw", 0.3)
        S["win"] = self.snd(500, 1000, 0.5, 0.35, "square", 0.0, 1.0)
        # tiny looping melody (A minor arpeggio)
        notes = [220, 262, 330, 262, 196, 247, 294, 247, 175, 220, 262, 220, 196, 247, 330, 294]
        mus = array.array("h")
        for i, f in enumerate(notes * 2):
            mus.extend(self.raw(f, f, 0.32, 0.28, "sine", 0.0, 1.6))
        self.music = pygame.mixer.Sound(buffer=mus.tobytes())

    def apply(self):
        if not self.ok:
            return
        m = self.settings["master"]
        if self.music_ch:
            self.music_ch.set_volume(m * 0.35)

    def start_music(self):
        if not self.ok or self.music is None:
            return
        try:
            self.music_ch = self.music.play(loops=-1)
            self.apply()
        except Exception:
            pass

    def play(self, name):
        if not self.ok:
            return
        s = self.sounds.get(name)
        if s:
            s.set_volume(clamp(self.settings["master"] * self.settings["sfx"], 0, 1))
            s.play()




# ----------------------------------------------------------------------------
#  Settings, difficulty, save slots
# ----------------------------------------------------------------------------
DEFAULT_SETTINGS = {"master": 0.7, "sfx": 0.8, "fullscreen": False, "fps": False, "lang": "fa", "lang_set": False, "diff": 1, "touch": 0}
DIFFS = [
    dict(key="easy", name=TT("آسان", "Easy"), hp=0.7, dmg=0.6, coins=1.3, spd=0.92,
         desc=TT("دشمنان ضعیف‌تر؛ مناسب برای لذت بردن از داستان.", "Weaker enemies; enjoy the story.")),
    dict(key="normal", name=TT("معمولی", "Normal"), hp=1.0, dmg=1.0, coins=1.0, spd=1.0,
         desc=TT("تجربه‌ی متعادل بازی.", "The balanced experience.")),
    dict(key="hard", name=TT("سخت", "Hard"), hp=1.45, dmg=1.5, coins=0.85, spd=1.12,
         desc=TT("دشمنان قوی، سریع و کشنده.", "Tough, fast and deadly enemies.")),
]


def diff():
    return DIFFS[G.settings["diff"]] if G else DIFFS[1]


class SaveManager:
    def __init__(self):
        try:
            os.makedirs(SAVE_DIR, exist_ok=True)
        except Exception:
            pass

    def path(self, slot):
        return os.path.join(SAVE_DIR, "slot%d.json" % (slot + 1))

    def read(self, slot):
        try:
            with open(self.path(slot), "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def write(self, slot, data):
        try:
            with open(self.path(slot), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            return True
        except Exception:
            return False

    def latest(self):
        best, bt = None, -1
        for i in range(3):
            d = self.read(i)
            if d and d.get("time", 0) > bt:
                best, bt = i, d.get("time", 0)
        return best

    def load_settings(self):
        s = dict(DEFAULT_SETTINGS)
        try:
            with open(os.path.join(SAVE_DIR, "settings.json"), "r", encoding="utf-8") as f:
                s.update(json.load(f))
        except Exception:
            pass
        return s

    def save_settings(self, s):
        try:
            with open(os.path.join(SAVE_DIR, "settings.json"), "w", encoding="utf-8") as f:
                json.dump(s, f)
        except Exception:
            pass

import math, random, pygame
W, H = 320, 180
SCALE = 4
T = 16
def C(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_c(a, b, t):
    return tuple(int(lerp(a[i], b[i], t)) for i in range(3))


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def darken(c, f=.7):
    return tuple(int(v * f) for v in c)


def lighten(c, f=.3):
    return tuple(int(v + (255 - v) * f) for v in c)


def keyframe(keys, h):
    for i in range(len(keys) - 1):
        h0, c0 = keys[i]
        h1, c1 = keys[i + 1]
        if h0 <= h <= h1:
            return lerp_c(c0, c1, (h - h0) / (h1 - h0))
    return keys[-1][1]


OUT = C('2a1c2b')
TINT_KEYS = [(0, C('3c4678')), (5, C('465082')), (6.5, C('fab091')), (8, C('fff0dc')),
             (12, C('ffffff')), (16, C('fffaeb')), (18, C('ffb982')), (19.5, C('aa7896')),
             (21, C('464e7d')), (24, C('3c4678'))]
SKY_KEYS = [(0, C('121a3c')), (5, C('1c2650')), (6.5, C('ffb084')), (8, C('9ad0f5')),
            (12, C('7cc4f8')), (16, C('8ccaf5')), (18, C('ff9b6a')), (19.5, C('7a4a78')),
            (21, C('1c2650')), (24, C('121a3c'))]


def mk(w, h):
    return pygame.Surface((w, h), pygame.SRCALPHA)


def rect(s, c, x, y, w, h):
    s.fill(c, (x, y, w, h))


def px(s, c, x, y):
    if 0 <= x < s.get_width() and 0 <= y < s.get_height():
        s.set_at((x, y), c)


def outlined(s, col=OUT):
    w, h = s.get_size()
    o = mk(w + 2, h + 2)
    o.blit(s, (1, 1))
    src = o.copy()
    for y in range(h + 2):
        for x in range(w + 2):
            if src.get_at((x, y))[3] == 0:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w + 2 and 0 <= ny < h + 2 and src.get_at((nx, ny))[3] > 128:
                        o.set_at((x, y), col)
                        break
    return o


G_BASE, G_A, G_B, G_TUFT = C('9aa857'), C('8a9a4c'), C('aab862'), C('6f8038')
F_BASE, F_A, F_B, F_TUFT = C('5f8a4a'), C('527a42'), C('6e9a54'), C('3d6a36')
D_BASE, D_A, D_B, D_DARK = C('e0c48c'), C('ccae76'), C('eed6a2'), C('b4965e')
WATER, WATER_L, WATER_D = C('3fb0b8'), C('9be6e4'), C('2e8fa0')
RIM_D, RIM_L = C('8a7a5a'), C('c8b88a')
BOOKCOLS = [C('b5483c'), C('3f6fb0'), C('d9a441'), C('4f9a64'), C('8a5fa8'), C('d96f4c'),
            C('e6d8b4'), C('2f4f6f')]


def grass_tile(rng, base, a, b, tuft):
    s = pygame.Surface((T, T))
    s.fill(base)
    for _ in range(18):
        s.set_at((rng.randrange(T), rng.randrange(T)), rng.choice((a, b)))
    for _ in range(rng.randint(0, 2)):
        x, y = rng.randrange(1, T - 2), rng.randrange(2, T)
        s.set_at((x, y), tuft)
        s.set_at((x, y - 1), tuft)
        s.set_at((x + 1, y - 1), tuft)
    return s


def dirt_tile(rng):
    s = pygame.Surface((T, T))
    s.fill(D_BASE)
    for _ in range(14):
        s.set_at((rng.randrange(T), rng.randrange(T)), rng.choice((D_A, D_B)))
    for _ in range(rng.randint(0, 2)):
        x, y = rng.randrange(1, T - 2), rng.randrange(1, T - 2)
        s.set_at((x, y), C('8d8d8a'))
        s.set_at((x + 1, y), C('b4b4ae'))
    return s



PLAYER_PAL = dict(skin=C('f3c7a0'), skin_d=C('d99f7a'), hair=C('6b3f2a'), hair_h=C('9a653f'),
                  shirt=C('3f8fa6'), shirt_d=C('2f6f86'), scarf=C('d9534f'), scarf_d=C('a83a3a'),
                  pants=C('4a4575'), boots=C('4b2f23'), eye=C('2a1c2b'), blush=C('ec9a8a'),
                  glasses=None, style='short')
LIBRARIAN_PAL = dict(skin=C('f0c4a0'), skin_d=C('d49b78'), hair=C('b3aebf'), hair_h=C('dedae8'),
                     shirt=C('8a5fa8'), shirt_d=C('6d4688'), scarf=C('e8d9a0'), scarf_d=C('c4b378'),
                     pants=C('3e3a52'), boots=C('3a2a2a'), eye=C('2a1c2b'), blush=C('ec9a8a'),
                     glasses=C('9fd4ee'), style='bun')
_char_cache = {}


def char_sprite(name, p, d, f, b, blink):
    key = (name, d, f, b, blink)
    if key in _char_cache:
        return _char_cache[key]
    flip = d == 'right'
    dd = 'left' if flip else d
    s = mk(16, 25)

    def r(c, x, y, w, h):
        rect(s, c, x, y + 1, w, h)

    def q(c, x, y):
        px(s, c, x, y + 1)

    o = [2, 0, -2, 0][f] if f >= 0 else 0
    if dd in ('down', 'up'):
        L = 1 if o > 0 else 0
        Rr = 1 if o < 0 else 0
        r(p['pants'], 5, 17 - L, 3, 4)
        r(p['boots'], 5, 21 - L, 3, 2)
        r(p['pants'], 8, 17 - Rr, 3, 4)
        r(p['boots'], 8, 21 - Rr, 3, 2)
        r(p['pants'], 5, 15, 6, 2)
        al = -1 if o > 0 else (1 if o < 0 else 0)
        r(p['shirt'], 4, 11 + b, 8, 5)
        r(p['shirt_d'], 4, 15 + b, 8, 1)
        r(p['shirt'], 2, 12 + b + al, 2, 4)
        r(p['skin'], 2, 16 + b + al, 2, 1)
        r(p['shirt'], 12, 12 + b - al, 2, 4)
        r(p['skin'], 12, 16 + b - al, 2, 1)
        if dd == 'down':
            r(p['skin'], 5, 5 + b, 6, 5)
            r(p['hair'], 4, 2 + b, 8, 3)
            r(p['hair'], 4, 5 + b, 1, 3)
            r(p['hair'], 11, 5 + b, 1, 3)
            r(p['hair'], 5, 5 + b, 6, 1)
            q(p['hair'], 5, 6 + b)
            q(p['hair'], 6, 6 + b)
            q(p['hair'], 10, 6 + b)
            r(p['hair_h'], 6, 3 + b, 3, 1)
            if p['style'] == 'bun':
                r(p['hair'], 6, 0 + b, 4, 2)
                r(p['hair_h'], 7, 0 + b, 1, 1)
            else:
                q(p['hair'], 7, 1 + b)
                q(p['hair'], 8, 1 + b)
                q(p['hair'], 8, 0 + b)
            if p['glasses']:
                r(p['glasses'], 5, 7 + b, 6, 1)
            ec = p['skin_d'] if blink else p['eye']
            q(ec, 6, 7 + b)
            q(ec, 9, 7 + b)
            q(p['blush'], 5, 8 + b)
            q(p['blush'], 10, 8 + b)
            q(p['skin_d'], 7, 9 + b)
            q(p['skin_d'], 8, 9 + b)
        else:
            r(p['hair'], 4, 2 + b, 8, 8)
            q((0, 0, 0, 0), 4, 2 + b)
            q((0, 0, 0, 0), 11, 2 + b)
            r(p['hair_h'], 6, 3 + b, 3, 1)
            r(p['hair_h'], 5, 5 + b, 1, 2)
            if p['style'] == 'bun':
                r(p['hair'], 6, 0 + b, 4, 2)
            else:
                q(p['hair'], 7, 1 + b)
                q(p['hair'], 8, 1 + b)
        r(p['scarf'], 4, 10 + b, 8, 2)
        r(p['scarf_d'], 4, 11 + b, 8, 1)
        if dd == 'down':
            r(p['scarf'], 9, 12 + b, 2, 3)
            r(p['scarf_d'], 9, 14 + b, 2, 1)
    else:  # left
        la = 1 if o < 0 else 0
        lb = 1 if o > 0 else 0
        r(p['pants'], 7 + o, 17 - lb, 3, 4)
        r(p['boots'], 7 + o, 21 - lb, 3, 2)
        r(p['pants'], 6 - o, 17 - la, 3, 4)
        r(p['boots'], 5 - o, 21 - la, 4, 2)
        r(p['pants'], 6, 15, 5, 2)
        r(p['shirt'], 5, 11 + b, 6, 5)
        r(p['shirt_d'], 5, 15 + b, 6, 1)
        ax = 7 + o // 2
        r(p['shirt'], ax, 12 + b, 2, 4)
        r(p['skin'], ax, 16 + b, 2, 1)
        r(p['skin'], 4, 5 + b, 4, 5)
        r(p['hair'], 4, 2 + b, 8, 3)
        r(p['hair'], 8, 5 + b, 4, 5)
        r(p['hair'], 4, 5 + b, 3, 1)
        r(p['hair_h'], 6, 3 + b, 3, 1)
        if p['style'] == 'bun':
            r(p['hair'], 7, 0 + b, 4, 2)
        else:
            q(p['hair'], 6, 1 + b)
            q(p['hair'], 7, 1 + b)
        q(p['skin'], 3, 8 + b)
        if p['glasses']:
            r(p['glasses'], 3, 7 + b, 3, 1)
        q(p['skin_d'] if blink else p['eye'], 5, 7 + b)
        q(p['blush'], 6, 8 + b)
        q(p['skin_d'], 5, 9 + b)
        r(p['scarf'], 5, 10 + b, 6, 2)
        r(p['scarf_d'], 5, 11 + b, 6, 1)
        r(p['scarf_d'], 11, 11 + b + (f & 1 if f >= 0 else 0), 2, 3)
    if flip:
        s = pygame.transform.flip(s, True, False)
    s = outlined(s)
    _char_cache[key] = s
    return s


CHAR_ANCHOR = (9, 25)
_shadow = {}


def shadow_surf(w, h, a=70):
    k = (w, h, a)
    if k not in _shadow:
        s = mk(w, h)
        pygame.draw.ellipse(s, (20, 10, 30, a), (0, 0, w, h))
        _shadow[k] = s
    return _shadow[k]



STEEL, STEEL_L, STEEL_D, STEEL_DD = C('9ca6bc'), C('e2e8f4'), C('646e8a'), C('3e455f')
MAIL, MAIL_L, MAIL_D = C('7e89a5'), C('a8b3cb'), C('59637f')
WHITE, WHITE_D, WHITE_DD = C('f2ecdd'), C('d2c9b3'), C('b3a98f')
RED, RED_D, RED_L = C('cf3a3a'), C('962a32'), C('ee6c5c')
CAPE, CAPE_D, CAPE_L = C('3a58ac'), C('263c80'), C('6082d4')
GOLD, GOLD_D = C('f2c456'), C('b98a32')
LEATHER, LEATHER_D, LEATHER_L = C('7c4c2e'), C('54321e'), C('9d6c42')
SKIN, SKIN_D, BEARD, EYE = C('e8b48c'), C('c68c66'), C('5c3a28'), C('221828')
BLADE, BLADE_D = C('eef2fa'), C('a0acc6')

def line_pts(x0, y0, x1, y1):
    pts = []; dx = abs(x1 - x0); dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1; sy = 1 if y0 < y1 else -1; err = dx + dy
    while True:
        pts.append((x0, y0))
        if x0 == x1 and y0 == y1: break
        e2 = 2 * err
        if e2 >= dy: err += dy; x0 += sx
        if e2 <= dx: err += dx; y0 += sy
    return pts

KW, KH, KOX, KOY = 44, 52, 22, 48
KANCHOR = (KOX + 1, KOY + 1)
ATK_THETA = {'down': [225, 250, 310, 20, 60, 80], 'left': [320, 285, 235, 190, 150, 130],
             'up': [120, 150, 200, 250, 290, 310]}
SHOULDER = {'down': (-7, -16), 'left': (1, -16), 'up': (7, -16)}
FACE_ANG = {'down': 90, 'left': 180, 'up': 270, 'right': 0}

def _tools(s):
    def R(c, x, y, w, h): s.fill(c, (KOX + x, KOY + y, w, h))
    def P(c, x, y):
        X, Y = KOX + x, KOY + y
        if 0 <= X < KW and 0 <= Y < KH: s.set_at((X, Y), c)
    def LN(c, x0, y0, x1, y1):
        for (x, y) in line_pts(x0, y0, x1, y1): P(c, x, y)
    def PG(c, pts, w=0):
        pygame.draw.polygon(s, c, [(KOX + x, KOY + y) for x, y in pts], w)
    return R, P, LN, PG

def mailfill(R, P, x, y, w, h, base=MAIL, hi=MAIL_L):
    R(base, x, y, w, h)
    for j in range(h):
        for i in range(w):
            if (i + j) % 2 == 0: P(hi, x + i, y + j)

def knight_frame(d, mode='idle', f=0, run=False, blink=False, glint=False):
    flip = d == 'right'; dd = 'left' if flip else d
    cs, ls, bs, hs, ss = (mk(KW, KH) for _ in range(5))
    cR, cP, cLN, cPG = _tools(cs); lR, lP, lLN, lPG = _tools(ls)
    bR, bP, bLN, bPG = _tools(bs); hR, hP, hLN, hPG = _tools(hs); sR, sP, sLN, sPG = _tools(ss)
    b = 0; lx = ly = 0; yA = yB = 0; liftA = liftB = 0; oA = oB = 0; arm = 0
    cph = pph = 0.0; tout = 0.0; theta = None; block = False; ph = 0
    fwd = {'down': (0, 1), 'up': (0, -1), 'left': (-1, 0)}[dd]
    if mode == 'idle':
        ph = 2 * math.pi * f / 4; b = [0, 0, -1, -1][f % 4]
        cph = ph * .5; pph = ph * .5 + 1; tout = 0.0
    elif mode == 'walk':
        ph = 2 * math.pi * f / 8; amp = 3 if run else 2
        yA = round(math.sin(ph) * amp); yB = -yA
        liftA = 1 if math.cos(ph) > .3 else 0; liftB = 1 if math.cos(ph) < -.3 else 0
        oA = -round(math.sin(ph) * amp * 1.4); oB = -oA
        b = -(2 if run else 1) if abs(math.sin(ph)) < .6 else 0
        arm = round(math.sin(ph) * (2 if run else 1.2))
        cph = ph - 1.0; pph = ph - 1.6; tout = .95 if run else .4
        if run: lx, ly = fwd[0], fwd[1]
    elif mode == 'attack':
        yA, yB, oA, oB = 2, -2, -3, 2
        lean = [-1, -1, 0, 1, 1, 0][f]
        lx, ly = fwd[0] * lean, fwd[1] * lean
        cph = f * .9; pph = f * 1.1; tout = .7 if 2 <= f <= 4 else .3
        theta = ATK_THETA[dd][f]
    elif mode == 'block':
        block = True; b = 1; yA, yB, oA, oB = 1, -1, -2, 2
        cph = f * 1.3; pph = f * 1.3
    elif mode == 'salute':
        theta = 268; cph = pph = f * .8
    sword_out = theta is not None
    # ------------------------------------------------------------ sword
    if sword_out:
        sx, sy = SHOULDER[dd]; th = math.radians(theta); c_, s_ = math.cos(th), math.sin(th)
        horiz = abs(c_) > abs(s_); po = (0, 1) if horiz else (1, 0)
        hx, hy = sx + round(5 * c_), sy + round(5 * s_)
        for k in (-1, 0, 1):
            sLN(MAIL_D if k else MAIL, sx + po[0] * k, sy + po[1] * k, hx + po[0] * k, hy + po[1] * k)
        ex, ey = hx + round(3 * c_), hy + round(3 * s_)
        tx, ty = hx + round(17 * c_), hy + round(17 * s_)
        for k, col in ((-1, STEEL_DD), (2, STEEL_DD)):
            sLN(col, ex + po[0] * k, ey + po[1] * k, tx + round(c_ * -2) + po[0] * k, ty + round(s_ * -2) + po[1] * k)
        sLN(BLADE_D, ex + po[0], ey + po[1], tx, ty)
        sLN(BLADE, ex, ey, tx, ty)
        sP(STEEL_L, tx, ty)
        sR(LEATHER_D, hx - 1, hy - 1, 3, 3); sP(LEATHER_L, hx, hy)
        gx, gy = hx + round(c_ * 2), hy + round(s_ * 2)
        for k in range(-3, 4):
            sP(GOLD if k % 2 == 0 else GOLD_D, gx + po[0] * k, gy + po[1] * k)
            sP(GOLD_D, gx + po[0] * k - round(c_), gy + po[1] * k - round(s_))
        sP(GOLD, round(hx - c_ * 2), round(hy - s_ * 2)); sP(GOLD_D, round(hx - c_ * 3), round(hy - s_ * 3))
    sword_back = sword_out and math.sin(math.radians(theta)) < -0.05
    # ------------------------------------------------------------ DOWN
    if dd == 'down':
        hemL = 7 + round(math.sin(cph) * 1.5 * (1 + tout)); hemR = 7 + round(math.sin(cph + 1.7) * 1.5 * (1 + tout))
        cR(CAPE, -8, -19, 16, 4); cR(CAPE_L, -8, -19, 16, 1)
        cR(CAPE_D, -8, -15, 3, hemL); cR(CAPE_D, 5, -15, 3, hemR)
        cR(CAPE, -8, -15, 1, hemL); cR(CAPE_L, 7, -15, 1, hemR)
        cR(GOLD, -8, -15 + hemL, 3, 1); cR(GOLD, 5, -15 + hemR, 3, 1)
        if not sword_out:  # hilt over right shoulder
            cR(LEATHER_D, 7, -27, 2, 6); cR(GOLD, 5, -23, 6, 1); cP(GOLD, 7, -28); cP(GOLD, 8, -28); cR(GOLD_D, 5, -22, 6, 1)
        for x, yo_, lf in ((-5, yA, liftA), (1, yB, liftB)):
            yo = yo_ - lf
            mailfill(lR, lP, x, -9, 4, 6 + yo, MAIL_D, MAIL)
            lR(LEATHER, x, -3 + yo, 4, 3); lR(LEATHER_L, x, -3 + yo, 4, 1); lR(LEATHER_D, x, -1 + yo, 4, 1)
            lP(GOLD, x + 1, -2 + yo)
        mailfill(bR, bP, -6, -18, 12, 10)
        bR(WHITE, -5, -18, 10, 11); bR(WHITE_D, 3, -18, 2, 11); bR(WHITE_DD, -5, -8, 10, 1)
        sk = 1 if mode == 'walk' else 0
        bR(WHITE, -5 - sk, -7, 10 + 2 * sk, 2); bR(WHITE_D, -5 - sk, -6, 10 + 2 * sk, 1); bR(WHITE_DD, -1, -7, 2, 2)
        bR(RED, -1, -17, 2, 7); bR(RED, -4, -15, 8, 2); bR(RED_D, 0, -16, 1, 6); bR(RED_D, 1, -14, 3, 1); bP(RED_L, -1, -17)
        bR(LEATHER, -6, -10, 12, 2); bR(LEATHER_D, -6, -9, 12, 1); bR(GOLD, -1, -10, 2, 2)
        if not sword_out:
            bR(MAIL, -9, -17 + arm, 3, 7); bR(MAIL_L, -9, -17 + arm, 1, 7); bR(LEATHER, -9, -10 + arm, 3, 3); bR(LEATHER_L, -9, -10 + arm, 3, 1)
        bR(STEEL, -10, -20, 5, 4); bR(STEEL_L, -10, -20, 5, 1); bR(STEEL_D, -10, -17, 5, 1); bP(STEEL_L, -10, -19)
        bR(STEEL, 5, -20, 5, 4); bR(STEEL_D, 5, -20, 5, 1); bR(STEEL_D, 9, -19, 1, 3); bR(STEEL_L, 5, -19, 1, 2)
        if block:
            sh = [(-7, -26), (6, -26), (6, -15), (0, -4), (-1, -4), (-7, -15)]
            bPG(GOLD_D, sh); bPG(RED, [(-6, -25), (5, -25), (5, -16), (0, -6), (-1, -6), (-6, -16)])
            bR(WHITE, -1, -24, 2, 16); bR(WHITE, -5, -19, 10, 2); bP(STEEL_L, -1, -18); bP(STEEL, 0, -18)
            bR(RED_D, 3, -23, 2, 8)
        else:
            sh = [(3, -21), (12, -21), (12, -13), (8, -4), (7, -4), (3, -13)]
            bPG(GOLD_D, sh); bPG(RED, [(4, -20), (11, -20), (11, -14), (8, -6), (7, -6), (4, -14)])
            bR(WHITE, 7, -19, 2, 11); bR(WHITE, 4, -16, 7, 2); bP(STEEL_L, 7, -15); bP(STEEL, 8, -15); bR(RED_D, 10, -19, 1, 5); bR(GOLD, 3, -21, 9, 1)
        sw = round(math.sin(pph) * 1.3)
        mailfill(hR, hP, -6, -25, 12, 7)
        hR(STEEL, -5, -31, 10, 6); hR(STEEL_L, -4, -31, 5, 1); hR(STEEL_L, -5, -30, 1, 3); hR(STEEL_D, 3, -30, 2, 5); hR(STEEL_DD, -6, -26, 12, 1)
        hR(SKIN, -4, -25, 8, 5); hR(SKIN_D, 3, -25, 1, 5)
        hR(STEEL, -1, -26, 2, 6); hR(STEEL_L, -1, -26, 1, 6)
        ec = SKIN_D if blink else EYE
        hR(ec, -3, -24, 1, 2); hR(ec, 2, -24, 1, 2)
        if not blink: hP(WHITE, -4, -23); hP(WHITE, 3, -23)
        hP(BEARD, -3, -25); hP(BEARD, 2, -25); hP(RED_D, 3, -22)
        hR(BEARD, -4, -21, 8, 2); hR(MAIL_D, -4, -19, 8, 1); hP(SKIN_D, -1, -21); hP(SKIN_D, 0, -21)
        hR(RED_D, -2, -33, 4, 2); hR(RED, -2, -34, 4, 3); hR(RED_L, -1 + sw, -36, 2, 2); hP(RED, -3 + sw, -34); hP(RED_L, -2, -34)
        if glint: hR(STEEL_L, -3, -30, 1, 1); hR(WHITE, -4, -30, 3, 1); hR(WHITE, -3, -31, 1, 3)
        order = [(cs, 0)] + ([(ss, 1)] if sword_back else []) + [(ls, 0), (bs, 1), (hs, 1)] + ([(ss, 1)] if sword_out and not sword_back else [])
    # ------------------------------------------------------------ UP
    elif dd == 'up':
        for x, yo_, lf in ((-5, yA, liftA), (1, yB, liftB)):
            yo = yo_ - lf
            mailfill(lR, lP, x, -9, 4, 6 + yo, MAIL_D, MAIL)
            lR(LEATHER, x, -3 + yo, 4, 3); lR(LEATHER_L, x, -3 + yo, 4, 1); lR(LEATHER_D, x, -1 + yo, 4, 1)
        mailfill(bR, bP, -6, -18, 12, 10); bR(WHITE, -5, -18, 10, 10); bR(WHITE_D, -5, -18, 2, 10)
        bR(LEATHER, -6, -10, 12, 2)
        bR(MAIL, -9, -17 - arm, 3, 7); bR(LEATHER, -9, -10 - arm, 3, 3)
        bR(MAIL, 6, -17 + arm, 3, 7); bR(LEATHER, 6, -10 + arm, 3, 3)
        bR(STEEL, -10, -20, 5, 4); bR(STEEL_L, -10, -20, 5, 1); bR(STEEL, 5, -20, 5, 4); bR(STEEL_D, 5, -20, 5, 1)
        if block:
            bPG(GOLD_D, [(-7, -28), (6, -28), (6, -19), (-7, -19)]); bR(RED, -6, -27, 12, 7); bR(WHITE, -1, -27, 2, 7)
        else:
            bPG(GOLD_D, [(-14, -20), (-8, -20), (-8, -13), (-11, -5), (-12, -5), (-14, -13)])
            bPG(RED, [(-13, -19), (-9, -19), (-9, -13), (-11, -7), (-12, -7), (-13, -13)])
            bR(WHITE, -12, -17, 1, 8); bR(WHITE, -13, -14, 3, 1)
        top = -19; wv = 1.6 * (1 + tout * 1.4)
        for x in range(-8, 8):
            yt = top if -7 <= x <= 6 else top + 4
            hem = -4 + round(math.sin(cph + x * .75) * wv) - (1 if tout > .6 else 0)
            fold = ((x + 8) // 3) % 2
            col = CAPE_D if fold else CAPE
            if x < -4: col = CAPE if fold else CAPE_L
            cR(col, x, yt, 1, hem - yt)
            cP(GOLD, x, hem) if (x % 2 == 0) else cP(GOLD_D, x, hem)
        cR(CAPE_L, -7, -19, 14, 1); cR(GOLD, -7, -19, 14, 1)
        cLN(LEATHER_D, -5, -7, 5, -21); cLN(LEATHER, -4, -7, 6, -21); cP(GOLD, -5, -6); cP(GOLD, -4, -6)
        if not sword_out:
            cR(LEATHER_D, 6, -26, 2, 4); cR(GOLD, 4, -23, 6, 1); cP(GOLD, 6, -27); cP(GOLD, 7, -27)
        sw = round(math.sin(pph) * 1.3)
        mailfill(hR, hP, -6, -25, 12, 7); hR(STEEL, -5, -31, 10, 7); hR(STEEL_L, -4, -31, 4, 1); hR(STEEL_D, 3, -30, 2, 6)
        hR(STEEL_DD, -6, -26, 12, 1); hP(STEEL_L, -3, -28); hP(STEEL_L, 2, -28); hP(STEEL_L, 0, -26)
        hR(RED, -1, -33, 2, 3); hR(RED, -1, -30, 2, 6); hR(RED_D, 0, -30, 1, 6); hR(RED, -1 + sw // 1, -24, 2, 6); hR(RED_D, 0 + sw, -20, 1, 2)
        if glint: hR(WHITE, -4, -30, 3, 1); hR(WHITE, -3, -31, 1, 3)
        order = ([(ss, 1)] if sword_back else []) + [(ls, 0), (bs, 1), (cs, 1), (hs, 1)] + ([(ss, 1)] if sword_out and not sword_back else [])
    # ------------------------------------------------------------ LEFT
    else:
        L = 5 + int(6 * tout); wv = 1.5
        for i in range(L):
            x = 4 + i; yt = -19 + i // 2 + (1 if i else 0)
            hem = -4 - int(8 * tout * (i / max(1, L))) + round(math.sin(cph - i * .6) * wv * (.4 + tout))
            fold = (i // 2) % 2
            cR(CAPE_D if fold else CAPE, x, yt, 1, max(1, hem - yt))
            cP(GOLD, x, hem)
        cR(CAPE_L, 3, -19, 3, 1); cR(GOLD, 3, -19, 1, 1)
        cLN(LEATHER_D, 3, -7, 5, -21); cLN(LEATHER, 4, -7, 6, -21); cP(GOLD, 3, -6)
        if not sword_out:
            cR(LEATHER_D, 7, -26, 2, 4); cR(GOLD, 5, -22, 6, 1); cP(GOLD, 7, -27); cP(GOLD, 8, -27)
        for o, lf, near in ((oB, liftB, False), (oA, liftA, True)):
            col = MAIL if near else MAIL_D
            mailfill(lR, lP, -2 + o, -9, 4, 6 - lf, col, MAIL_L if near else MAIL)
            lR(LEATHER if near else LEATHER_D, -3 + o, -3 - lf, 6, 3); lR(LEATHER_L if near else LEATHER, -3 + o, -3 - lf, 6, 1)
            lR(LEATHER_D, -3 + o, -1 - lf, 6, 1)
        if not sword_out:
            bR(MAIL_D, 3, -17 - arm, 3, 7); bR(LEATHER_D, 3, -10 - arm, 3, 3)
        mailfill(bR, bP, -4, -18, 9, 10); bR(WHITE, -3, -18, 7, 10); bR(WHITE_D, 2, -18, 3, 10); bR(WHITE_DD, -3, -9, 7, 1)
        sk = 1 if mode == 'walk' else 0
        bR(WHITE_D, -3 + sk, -8, 6, 1)
        bR(RED, -3, -13, 7, 1)
        bR(LEATHER, -4, -10, 9, 2); bR(LEATHER_D, -4, -9, 9, 1); bR(GOLD, -2, -10, 2, 2)
        bR(STEEL, -3, -20, 6, 4); bR(STEEL_L, -3, -20, 6, 1); bR(STEEL_D, -3, -17, 6, 1)
        if block:
            bPG(GOLD_D, [(-10, -26), (-1, -26), (-1, -15), (-5, -4), (-6, -4), (-10, -15)])
            bPG(RED, [(-9, -25), (-2, -25), (-2, -16), (-5, -6), (-6, -6), (-9, -16)])
            bR(WHITE, -6, -24, 2, 16); bR(WHITE, -9, -19, 7, 2); bP(STEEL_L, -6, -18); bP(STEEL, -5, -18)
        else:
            bPG(GOLD_D, [(-8, -21), (1, -21), (1, -13), (-3, -4), (-4, -4), (-8, -13)])
            bPG(RED, [(-7, -20), (0, -20), (0, -14), (-3, -6), (-4, -6), (-7, -14)])
            bR(WHITE, -4, -19, 2, 11); bR(WHITE, -7, -16, 7, 2); bP(STEEL_L, -4, -15); bP(STEEL, -3, -15); bR(RED_D, -1, -19, 1, 5); bR(GOLD, -8, -21, 9, 1)
        pl = 5 + int(8 * tout); sw = 1.2
        mailfill(hR, hP, -1, -25, 6, 7); hR(MAIL_D, -4, -19, 9, 1)
        hR(STEEL, -4, -31, 9, 6); hR(STEEL_L, -4, -31, 6, 1); hR(STEEL_L, -4, -30, 1, 3); hR(STEEL_D, 3, -30, 2, 5)
        hR(STEEL_DD, -5, -26, 10, 1)
        hR(SKIN, -5, -25, 4, 5); hR(SKIN_D, -2, -25, 1, 5); hR(STEEL, -6, -27, 1, 6); hR(STEEL_L, -6, -27, 1, 2)
        hR(SKIN_D if blink else EYE, -4, -24, 1, 2)
        if not blink: hP(WHITE, -5, -23)
        hP(BEARD, -4, -25); hP(RED_D, -2, -22)
        hR(BEARD, -5, -21, 4, 2); hR(MAIL_D, -4, -19, 4, 1)
        for i in range(pl):
            x = 1 + i; y = -33 + int(i * .45) + round(math.sin(pph - i * .8) * sw)
            hR(RED if i < pl - 2 else RED_D, x, y, 1, 3 if i < pl - 3 else 2)
            if i % 2 == 0: hP(RED_L, x, y)
        hR(RED, -1, -34, 4, 3); hR(RED_L, 0, -34, 2, 1)
        if glint: hR(WHITE, -4, -30, 3, 1); hR(WHITE, -3, -31, 1, 3)
        order = [(cs, 1)] + ([(ss, 1)] if sword_back else []) + [(ls, 0), (bs, 1), (hs, 1)] + ([(ss, 1)] if sword_out and not sword_back else [])
    out = mk(KW, KH)
    for surf, attach in order:
        out.blit(surf, (lx, ly + b) if attach else (0, 0))
    if flip: out = pygame.transform.flip(out, True, False)
    return outlined(out)



def sway_frames(base, n=8, amp=1.6, solid_h=16):
    w, h = base.get_size()
    frames = []
    for f in range(n):
        s = mk(w, h)
        for y in range(h):
            k = max(0.0, (h - solid_h - y) / (h - solid_h))
            off = round(math.sin(2 * math.pi * f / n) * amp * k)
            s.blit(base, (off, y), (0, y, w, 1))
        frames.append(s)
    return frames


def make_oak(seed, pal):
    r = random.Random(seed)
    w, h = 36, 52
    s = mk(w, h)
    cx = w // 2
    tr, trd, trl = C('7a5232'), C('5a3a24'), C('96683f')
    rect(s, tr, cx - 3, h - 18, 7, 18)
    rect(s, trd, cx + 1, h - 18, 3, 18)
    rect(s, trl, cx - 3, h - 18, 1, 16)
    rect(s, tr, cx - 5, h - 3, 3, 3)
    rect(s, trd, cx + 3, h - 3, 3, 3)
    dark, mid, light, hi = pal
    blobs = [(cx + r.randint(-9, 9), 20 + r.randint(-8, 6), r.randint(7, 10)) for _ in range(8)]
    blobs.append((cx, 18, 11))
    for bx, by, br in blobs:
        pygame.draw.circle(s, dark, (bx, by + 1), br)
    for bx, by, br in blobs:
        pygame.draw.circle(s, mid, (bx - 1, by - 1), br - 2)
    for bx, by, br in blobs:
        pygame.draw.circle(s, light, (bx - 2, by - 3), max(2, br - 5))
    for _ in range(46):
        x, y = r.randint(cx - 14, cx + 14), r.randint(4, 32)
        c = s.get_at((x, y))
        if c[3] == 0:
            continue
        c3 = c[:3]
        if c3 == mid:
            px(s, light if r.random() < .6 else dark, x, y)
        elif c3 == light:
            px(s, hi, x, y)
            px(s, hi, x + 1, y)
    return sway_frames(outlined(s))


def make_pine(seed, pal):
    r = random.Random(seed)
    w, h = 30, 56
    s = mk(w, h)
    cx = 15
    rect(s, C('6a4529'), cx - 2, 44, 5, 12)
    rect(s, C('4e301c'), cx + 1, 44, 2, 12)
    dark, mid, light, hi = pal
    for top, wid, bot in ((3, 9, 22), (13, 12, 34), (24, 14, 47)):
        pygame.draw.polygon(s, dark, [(cx, top), (cx - wid, bot), (cx + wid, bot)])
        pygame.draw.polygon(s, mid, [(cx - 1, top + 2), (cx - wid + 2, bot - 2), (cx + wid - 5, bot - 2)])
        pygame.draw.polygon(s, light, [(cx - 2, top + 4), (cx - wid + 4, bot - 4), (cx - 3, bot - 4)])
        for x in range(cx - wid, cx + wid, 4):
            px(s, (0, 0, 0, 0), x + r.randint(0, 2), bot)
    for _ in range(18):
        x, y = r.randint(cx - 10, cx + 10), r.randint(8, 44)
        if s.get_at((x, y))[3]:
            px(s, hi, x, y)
    return sway_frames(outlined(s), solid_h=14)


def make_flower(col):
    out = []
    for f in range(2):
        s = mk(7, 9)
        rect(s, C('3f8a3c'), 3, 4 + f, 1, 5 - f)
        px(s, C('5aaa4a'), 2, 7)
        px(s, C('5aaa4a'), 4, 6)
        hx = 3 + f
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            px(s, col, hx + dx, 2 + dy)
        px(s, C('ffe36a'), hx, 2)
        out.append(s)
    return out


def make_tuft():
    out = []
    for f in range(2):
        s = mk(7, 6)
        for i, x in enumerate((1, 3, 5)):
            px(s, G_TUFT, x + (f if i != 1 else -f), 1)
            rect(s, G_TUFT, x, 2, 1, 4)
            px(s, C('9ad46a'), x, 3)
        out.append(s)
    return out


def make_fern():
    out = []
    for f in range(2):
        s = mk(16, 12)
        for k, ang in enumerate((-70, -40, -10, 10, 40, 70)):
            for i in range(1, 8):
                x = 8 + int(math.sin(math.radians(ang)) * i * 1.05) + (f if i > 4 else 0)
                y = 11 - int(math.cos(math.radians(ang)) * i * .9)
                px(s, C('3e8a3c') if i % 2 else C('59a54a'), x, y)
                px(s, C('2d6e2f'), x, y + 1)
        out.append(outlined(s))
    return out


def make_bush(berry=False):
    s = mk(20, 15)
    r = random.Random(5 if berry else 9)
    for dx, dy, rad in ((6, 8, 6), (13, 8, 6), (10, 6, 7)):
        pygame.draw.circle(s, C('2f7a3a'), (dx, dy + 1), rad)
    for dx, dy, rad in ((6, 8, 6), (13, 8, 6), (10, 6, 7)):
        pygame.draw.circle(s, C('3f9a46'), (dx - 1, dy - 1), rad - 2)
    for dx, dy, rad in ((6, 8, 6), (13, 8, 6), (10, 6, 7)):
        pygame.draw.circle(s, C('62bd55'), (dx - 2, dy - 3), max(1, rad - 5))
    for _ in range(10):
        px(s, C('8edb6a'), r.randint(4, 15), r.randint(2, 9))
    if berry:
        for _ in range(7):
            px(s, C('e8485a'), r.randint(4, 16), r.randint(5, 11))
    return outlined(s)


def make_rock():
    s = mk(14, 10)
    pygame.draw.ellipse(s, C('7c7c84'), (0, 2, 14, 8))
    pygame.draw.ellipse(s, C('9a9aa2'), (1, 1, 11, 6))
    pygame.draw.ellipse(s, C('b6b6bc'), (2, 1, 5, 3))
    px(s, C('66666e'), 9, 6)
    return outlined(s)


def make_log():
    s = mk(26, 12)
    rect(s, C('7a5232'), 2, 2, 22, 8)
    rect(s, C('96683f'), 2, 2, 22, 2)
    rect(s, C('5a3a24'), 2, 8, 22, 2)
    pygame.draw.ellipse(s, C('d8b078'), (0, 1, 6, 10))
    pygame.draw.ellipse(s, C('b88a54'), (1, 3, 3, 6))
    for x in (9, 14, 18):
        px(s, C('5a3a24'), x, 5)
    px(s, C('4f9a3a'), 12, 2)
    px(s, C('4f9a3a'), 13, 1)
    return outlined(s)


def make_stump():
    s = mk(14, 11)
    rect(s, C('7a5232'), 1, 4, 12, 6)
    pygame.draw.ellipse(s, C('7a5232'), (0, 8, 14, 3))
    pygame.draw.ellipse(s, C('d8b078'), (0, 1, 14, 7))
    pygame.draw.ellipse(s, C('b88a54'), (3, 2, 8, 5))
    pygame.draw.ellipse(s, C('d8b078'), (5, 3, 4, 3))
    return outlined(s)


def make_bench():
    s = mk(30, 16)
    rect(s, C('5a3a24'), 3, 9, 3, 6)
    rect(s, C('5a3a24'), 24, 9, 3, 6)
    rect(s, C('8a5a34'), 1, 1, 28, 4)
    rect(s, C('a87444'), 1, 1, 28, 1)
    rect(s, C('6a4224'), 1, 4, 28, 1)
    rect(s, C('8a5a34'), 1, 7, 28, 4)
    rect(s, C('a87444'), 1, 7, 28, 1)
    rect(s, C('6a4224'), 1, 10, 28, 1)
    return outlined(s)


def make_sign(lines):
    s = mk(24, 28)
    rect(s, C('6a4224'), 11, 8, 3, 20)
    rect(s, C('b88a54'), 1, 2, 22, 9)
    rect(s, C('d8b078'), 1, 2, 22, 1)
    rect(s, C('8a5a34'), 1, 10, 22, 1)
    px(s, C('4a2f22'), 3, 5)
    px(s, C('4a2f22'), 20, 5)
    for i in range(5):
        px(s, C('4a2f22'), 6 + i * 3, 6)
    px(s, C('4a2f22'), 4, 6)
    px(s, C('4a2f22'), 19, 6)
    return outlined(s)


def make_shelf(seed, w=32, h=48, rows=4):
    r = random.Random(seed)
    s = mk(w, h)
    wood, wood_d, wood_l, back = C('7b4e2e'), C('5a3820'), C('9a6a40'), C('3b2518')
    rect(s, wood, 0, 0, w, h)
    rect(s, back, 2, 3, w - 4, h - 7)
    rh = (h - 7) // rows
    for i in range(rows):
        y0 = 3 + i * rh
        plank = y0 + rh - 3
        x = 3
        while x < w - 4:
            if r.random() < .1:
                x += r.randint(1, 3)
                continue
            bw = r.randint(2, 4)
            bh = r.randint(max(4, rh - 9), rh - 4)
            col = r.choice(BOOKCOLS)
            rect(s, col, x, plank - bh, bw, bh)
            rect(s, lighten(col, .35), x, plank - bh, 1, bh)
            rect(s, darken(col, .7), x + bw - 1, plank - bh, 1, bh)
            if bh > 6:
                rect(s, C('f0d890'), x, plank - bh + 2, bw, 1)
            x += bw
        rect(s, wood_l, 2, plank, w - 4, 1)
        rect(s, wood_d, 2, plank + 1, w - 4, 2)
    rect(s, wood_l, 0, 0, w, 1)
    rect(s, wood_d, 0, h - 4, w, 4)
    rect(s, wood_l, 0, h - 4, w, 1)
    rect(s, wood_l, 0, 0, 1, h)
    rect(s, wood_d, w - 1, 0, 1, h)
    return outlined(s)


def make_table():
    frames = []
    for f in range(3):
        s = mk(42, 30)
        pygame.draw.ellipse(s, C('5a3820'), (0, 6, 42, 22))
        pygame.draw.ellipse(s, C('8a5a34'), (0, 4, 42, 20))
        pygame.draw.ellipse(s, C('e8dcc0'), (3, 6, 36, 15))
        pygame.draw.ellipse(s, C('c9b896'), (3, 6, 36, 15), 1)
        pygame.draw.ellipse(s, C('a83a3a'), (8, 9, 26, 9), 1)
        # books
        rect(s, C('3f6fb0'), 8, 8, 10, 3)
        rect(s, C('d9a441'), 9, 6, 9, 2)
        rect(s, C('b5483c'), 8, 5, 8, 2)
        rect(s, C('f0e6d0'), 9, 6, 6, 1)
        # open book
        rect(s, C('f6f0e0'), 19, 12, 7, 5)
        rect(s, C('f6f0e0'), 27, 12, 7, 5)
        rect(s, C('c9b896'), 26, 12, 1, 5)
        for yy in (13, 15):
            rect(s, C('9a8a6a'), 20, yy, 5, 1)
            rect(s, C('9a8a6a'), 28, yy, 5, 1)
        # candle
        rect(s, C('d9a441'), 33, 12, 5, 2)
        rect(s, C('f6f0e0'), 34, 7, 3, 6)
        px(s, C('4a2f22'), 35, 6)
        if f == 0:
            px(s, C('ffd45a'), 35, 5)
            px(s, C('ff9a3a'), 35, 4)
        elif f == 1:
            px(s, C('ffd45a'), 35, 5)
            px(s, C('ff9a3a'), 35, 4)
            px(s, C('ff9a3a'), 36, 3)
        else:
            px(s, C('ffd45a'), 35, 5)
            px(s, C('ff9a3a'), 35, 4)
            px(s, C('ff9a3a'), 34, 3)
        frames.append(outlined(s))
    return frames


def make_chair(flip):
    s = mk(14, 20)
    rect(s, C('5a3820'), 3, 14, 2, 5)
    rect(s, C('5a3820'), 10, 14, 2, 5)
    rect(s, C('8a5a34'), 0, 0, 3, 14)
    rect(s, C('a87444'), 0, 0, 1, 14)
    rect(s, C('8a5a34'), 2, 9, 11, 5)
    rect(s, C('b5483c'), 3, 8, 9, 3)
    rect(s, C('d96f4c'), 3, 8, 9, 1)
    if flip:
        s = pygame.transform.flip(s, True, False)
    return outlined(s)


def make_armchair():
    s = mk(26, 24)
    rect(s, C('4a2f22'), 3, 20, 3, 3)
    rect(s, C('4a2f22'), 20, 20, 3, 3)
    rect(s, C('2f6a4a'), 3, 1, 20, 12)
    rect(s, C('4a8a62'), 4, 2, 18, 3)
    rect(s, C('2f6a4a'), 0, 8, 6, 13)
    rect(s, C('2f6a4a'), 20, 8, 6, 13)
    rect(s, C('4a8a62'), 0, 8, 6, 2)
    rect(s, C('4a8a62'), 20, 8, 6, 2)
    rect(s, C('3d7a58'), 5, 12, 16, 8)
    rect(s, C('5a9a72'), 5, 12, 16, 2)
    rect(s, C('245a3c'), 5, 19, 16, 1)
    px(s, C('d9a441'), 13, 5)
    px(s, C('d9a441'), 9, 6)
    px(s, C('d9a441'), 17, 6)
    return outlined(s)


def make_plant():
    out = []
    for f in range(2):
        s = mk(18, 30)
        rect(s, C('b5603c'), 4, 20, 10, 9)
        rect(s, C('d9805a'), 4, 20, 10, 2)
        rect(s, C('8a4228'), 4, 27, 10, 2)
        rect(s, C('4a3020'), 5, 20, 8, 2)
        for ang, ln in ((-60, 14), (-30, 17), (0, 18), (30, 16), (60, 13), (-85, 9), (85, 9)):
            for i in range(2, ln):
                x = 9 + int(math.sin(math.radians(ang)) * i * .9) + (f if i > ln // 2 else 0)
                y = 20 - int(math.cos(math.radians(ang)) * i)
                px(s, C('3f9a4a'), x, y)
                px(s, C('5ac060'), x + 1, y)
                px(s, C('2a7a3a'), x, y + 1)
        out.append(outlined(s))
    return out


def make_books_pile():
    s = mk(18, 14)
    rect(s, C('3f6fb0'), 1, 8, 14, 4)
    rect(s, C('f0e6d0'), 2, 9, 12, 1)
    rect(s, C('b5483c'), 3, 4, 12, 4)
    rect(s, C('f0e6d0'), 4, 5, 10, 1)
    rect(s, C('4f9a64'), 2, 1, 10, 3)
    rect(s, C('f0e6d0'), 3, 2, 8, 1)
    return outlined(s)


def make_desk():
    s = mk(56, 30)
    rect(s, C('5a3820'), 1, 14, 54, 14)
    rect(s, C('7b4e2e'), 2, 15, 52, 12)
    for x in (4, 22, 40):
        rect(s, C('5a3820'), x, 17, 12, 8)
        rect(s, C('9a6a40'), x + 1, 18, 10, 6)
        rect(s, C('d9a441'), x + 5, 20, 2, 1)
    rect(s, C('9a6a40'), 0, 10, 56, 5)
    rect(s, C('b88a54'), 0, 10, 56, 1)
    rect(s, C('5a3820'), 0, 14, 56, 1)
    # ledger, bell, little lamp
    rect(s, C('b5483c'), 6, 6, 12, 5)
    rect(s, C('f0e6d0'), 7, 7, 10, 2)
    rect(s, C('d9a441'), 26, 6, 6, 4)
    px(s, C('f0d870'), 29, 4)
    rect(s, C('3e3e4a'), 44, 3, 2, 8)
    pygame.draw.polygon(s, C('4a8a62'), [(40, 4), (50, 4), (48, 0), (42, 0)])
    return outlined(s)


def make_bed():
    s = mk(34, 40)
    rect(s, C('5a3820'), 0, 0, 34, 6)
    rect(s, C('7b4e2e'), 0, 0, 34, 4)
    rect(s, C('9a6a40'), 0, 0, 34, 1)
    rect(s, C('5a3820'), 0, 6, 3, 33)
    rect(s, C('5a3820'), 31, 6, 3, 33)
    rect(s, C('e8e0d0'), 3, 6, 28, 33)
    pygame.draw.rect(s, C('f6f0e6'), (5, 8, 11, 8))
    pygame.draw.rect(s, C('f6f0e6'), (18, 8, 11, 8))
    pygame.draw.rect(s, C('d8d0c0'), (5, 14, 11, 2))
    pygame.draw.rect(s, C('d8d0c0'), (18, 14, 11, 2))
    rect(s, C('b5483c'), 3, 18, 28, 20)
    for yy in range(18, 38, 5):
        for xx in range(3, 31, 5):
            rect(s, C('d96f4c') if (xx + yy) // 5 % 2 else C('8a2f30'), xx, yy, 5, 5)
    rect(s, C('f0e6d0'), 3, 18, 28, 2)
    rect(s, C('5a3820'), 0, 36, 34, 4)
    return outlined(s)


def wood_floor(w, h, seed, base, dark):
    s = pygame.Surface((w, h))
    r = random.Random(seed)
    y = 0
    while y < h:
        col = lerp_c(base, dark, r.random() * .3)
        rect(s, col, 0, y, w, 8)
        rect(s, darken(col, .82), 0, y + 7, w, 1)
        rect(s, lighten(col, .08), 0, y, w, 1)
        x = r.randint(0, 40)
        while x < w:
            rect(s, darken(col, .8), x, y, 1, 8)
            x += r.randint(90, 170)
        for _ in range(w // 8):
            px(s, darken(col, .9), r.randrange(w), y + r.randint(1, 6))
        y += 8
    return s


def make_rug(w, h, c1, c2, c3):
    s = mk(w, h)
    pygame.draw.ellipse(s, c1, (0, 0, w, h))
    pygame.draw.ellipse(s, c3, (3, 3, w - 6, h - 6))
    pygame.draw.ellipse(s, c2, (6, 6, w - 12, h - 12))
    pygame.draw.ellipse(s, c1, (12, 11, w - 24, h - 22))
    pygame.draw.ellipse(s, c3, (16, 14, w - 32, h - 28))
    pygame.draw.ellipse(s, c2, (22, 18, w - 44, h - 36))
    for i in range(0, 360, 20):
        a = math.radians(i)
        px(s, c3, int(w / 2 + math.cos(a) * (w / 2 - 8)), int(h / 2 + math.sin(a) * (h / 2 - 7)))
    return s


def make_tent(accent):
    w, h = 50, 40
    s = mk(w, h)
    cx = 25
    pygame.draw.polygon(s, C('efe6cf'), [(2, 38), (cx, 4), (48, 38)])
    pygame.draw.polygon(s, C('d6caae'), [(cx, 4), (48, 38), (cx, 38)])
    for k in range(-5, 6, 2):
        for (x, y) in line_pts(cx, 5, cx + k * 4, 38):
            px(s, accent, x, y)
    pygame.draw.polygon(s, C('3a2a24'), [(18, 38), (cx, 20), (32, 38)])
    pygame.draw.polygon(s, C('1c1214'), [(21, 38), (cx, 25), (29, 38)])
    rect(s, C('efe6cf'), cx - 8, 36, 4, 2)
    rect(s, C('c9a441'), cx - 1, 0, 2, 6)
    pygame.draw.polygon(s, C('cf3a3a'), [(cx + 1, 0), (cx + 8, 2), (cx + 1, 4)])
    rect(s, C('cf3a3a'), cx - 1, 13, 2, 6)
    rect(s, C('cf3a3a'), cx - 3, 15, 6, 2)
    for x, y in ((0, 38), (49, 38)):
        rect(s, C('6a4224'), x, y - 3, 1, 4)
    return outlined(s)



def make_campfire():
    out = []
    for f in range(4):
        s = mk(24, 26)
        for i in range(10):
            a = i / 10 * math.tau
            pygame.draw.circle(s, C('8a8478') if i % 2 else C('a8a296'), (12 + int(math.cos(a) * 9), 21 + int(math.sin(a) * 3)), 2)
        pygame.draw.line(s, C('5a3a24'), (6, 22), (18, 19), 3)
        pygame.draw.line(s, C('6e4a2e'), (6, 19), (18, 22), 3)
        top = [8, 6, 9, 7][f]
        pygame.draw.polygon(s, C('e8602a'), [(7, 21), (9 + f % 2, top + 6), (11, top + 9), (13, top), (15, top + 8), (17, 21)])
        pygame.draw.polygon(s, C('ffb43a'), [(9, 21), (11, top + 10), (13, top + 4 + f % 2), (15, 21)])
        pygame.draw.polygon(s, C('fff0a0'), [(11, 21), (12, top + 13), (14, 21)])
        out.append(outlined(s))
    return out



def make_torch():
    out = []
    for f in range(3):
        s = mk(10, 34)
        rect(s, C('5a3a24'), 4, 10, 2, 22)
        rect(s, C('2e2e38'), 2, 31, 6, 3)
        rect(s, C('3e3e4a'), 2, 8, 6, 3)
        rect(s, C('2e2e38'), 1, 7, 8, 1)
        top = [2, 1, 2][f]
        pygame.draw.polygon(s, C('e8602a'), [(3, 8), (4, top + 3), (5, top + f % 2), (6, top + 3), (7, 8)])
        pygame.draw.polygon(s, C('ffc03a'), [(4, 8), (5, top + 4), (6, 8)])
        out.append(outlined(s))
    return out



def make_dummy():
    s = mk(22, 38)
    rect(s, C('6a4224'), 10, 14, 3, 22)
    rect(s, C('8a5a34'), 10, 14, 1, 22)
    rect(s, C('6a4224'), 2, 17, 18, 3)
    rect(s, C('8a5a34'), 2, 17, 18, 1)
    pygame.draw.ellipse(s, C('d8c08a'), (5, 13, 12, 15))
    pygame.draw.ellipse(s, C('b89c68'), (11, 14, 6, 13))
    pygame.draw.circle(s, C('f2ecdd'), (11, 21), 5)
    pygame.draw.circle(s, C('cf3a3a'), (11, 21), 4)
    pygame.draw.circle(s, C('f2ecdd'), (11, 21), 2)
    px(s, C('cf3a3a'), 11, 21)
    rect(s, C('7a5a3a'), 5, 27, 12, 2)
    pygame.draw.ellipse(s, C('d8c08a'), (6, 3, 10, 10))
    pygame.draw.ellipse(s, C('9aa3b8'), (5, 1, 12, 7))
    rect(s, C('646e8a'), 5, 6, 12, 1)
    px(s, C('3a2a24'), 8, 9)
    px(s, C('3a2a24'), 13, 9)
    rect(s, C('8a8478'), 6, 35, 10, 3)
    return outlined(s)



def make_jar(broken=False):
    if broken:
        s = mk(16, 8)
        for x, y, wd in ((1, 4, 5), (6, 5, 4), (10, 3, 5), (4, 2, 3)):
            rect(s, C('c4693c'), x, y, wd, 3)
            rect(s, C('8e4a2c'), x, y + 2, wd, 1)
            rect(s, C('e48c56'), x, y, wd, 1)
        return outlined(s)
    s = mk(14, 16)
    pygame.draw.ellipse(s, C('8e4a2c'), (1, 4, 12, 12))
    pygame.draw.ellipse(s, C('c4693c'), (1, 3, 11, 11))
    pygame.draw.ellipse(s, C('e48c56'), (3, 5, 4, 5))
    rect(s, C('c4693c'), 4, 1, 6, 4)
    rect(s, C('8e4a2c'), 3, 1, 8, 2)
    rect(s, C('e0b070'), 2, 8, 10, 2)
    for x in range(2, 12, 2):
        px(s, C('8e4a2c'), x, 9)
    return outlined(s)



def make_hay():
    s = mk(26, 18)
    r = random.Random(2)
    rect(s, C('d8b84a'), 1, 3, 24, 13)
    rect(s, C('e8cc66'), 1, 3, 24, 2)
    rect(s, C('b8982e'), 1, 14, 24, 2)
    for _ in range(50):
        x, y = r.randint(2, 23), r.randint(4, 14)
        px(s, r.choice((C('f0dc80'), C('b8982e'), C('a8862a'))), x, y)
        px(s, r.choice((C('f0dc80'), C('b8982e'))), x + 1, y)
    rect(s, C('7a5a2a'), 7, 3, 1, 13)
    rect(s, C('7a5a2a'), 18, 3, 1, 13)
    for x, y in ((0, 2), (24, 3), (3, 1), (20, 1)):
        px(s, C('e8cc66'), x, y)
    return outlined(s)



def make_well():
    s = mk(34, 44)
    pygame.draw.ellipse(s, C('8a8478'), (2, 24, 30, 16))
    pygame.draw.ellipse(s, C('b8b2a2'), (2, 22, 30, 15))
    pygame.draw.ellipse(s, C('2a3a4a'), (7, 25, 20, 9))
    pygame.draw.ellipse(s, C('4a8aa0'), (9, 27, 16, 6))
    for x in range(4, 30, 5):
        rect(s, C('8a8478'), x, 32, 1, 6)
    rect(s, C('6a4224'), 4, 6, 3, 24)
    rect(s, C('6a4224'), 27, 6, 3, 24)
    rect(s, C('8a5a34'), 4, 6, 1, 24)
    rect(s, C('6a4224'), 3, 8, 28, 3)
    pygame.draw.polygon(s, C('c4693c'), [(0, 9), (17, 0), (34, 9)])
    pygame.draw.polygon(s, C('8e4a2c'), [(17, 0), (34, 9), (17, 9)])
    rect(s, C('e48c56'), 6, 5, 6, 1)
    rect(s, C('b8a888'), 17, 11, 1, 10)
    rect(s, C('7a5a3a'), 14, 20, 7, 5)
    rect(s, C('5a3a24'), 14, 20, 7, 1)
    return outlined(s)



def make_banner_pole():
    out = []
    for f in range(4):
        s = mk(24, 48)
        rect(s, C('6a4224'), 3, 2, 3, 46)
        rect(s, C('c9a441'), 2, 0, 5, 3)
        rect(s, C('6a4224'), 3, 6, 16, 2)
        cloth = mk(14, 24)
        rect(cloth, C('f2ecdd'), 0, 0, 14, 24)
        rect(cloth, C('d2c9b3'), 10, 0, 4, 24)
        rect(cloth, C('cf3a3a'), 6, 3, 2, 14)
        rect(cloth, C('cf3a3a'), 2, 8, 10, 2)
        pygame.draw.polygon(cloth, (0, 0, 0, 0), [(0, 24), (7, 18), (14, 24)])
        rect(cloth, C('c9a441'), 0, 0, 14, 1)
        for y in range(24):
            off = round(math.sin(f * math.pi / 2 + y * .28) * 1.6 * (y / 24 + .2))
            s.blit(cloth, (5 + off, 8 + y), (0, y, 14, 1))
        out.append(outlined(s))
    return out



def make_notice_board():
    s = mk(26, 30)
    rect(s, C('6a4224'), 3, 12, 3, 18)
    rect(s, C('6a4224'), 20, 12, 3, 18)
    rect(s, C('8a5a34'), 0, 2, 26, 16)
    rect(s, C('5a3820'), 0, 17, 26, 2)
    for x, y, wd, hh in ((2, 4, 8, 10), (12, 4, 5, 6), (18, 5, 6, 11), (12, 11, 5, 5)):
        rect(s, C('eadcb4'), x, y, wd, hh)
        for yy in range(y + 2, y + hh - 1, 2):
            rect(s, C('8a7a5a'), x + 1, yy, wd - 2, 1)
        px(s, C('cf3a3a'), x + wd // 2, y)
    return outlined(s)



def make_weapon_rack():
    s = mk(34, 28)
    rect(s, C('5a3a24'), 1, 10, 3, 18)
    rect(s, C('5a3a24'), 30, 10, 3, 18)
    rect(s, C('7a4a2a'), 0, 12, 34, 3)
    rect(s, C('7a4a2a'), 0, 22, 34, 3)
    for i, x in enumerate((6, 11, 16)):
        rect(s, C('8a5a34'), x, 0, 1, 24)
        pygame.draw.polygon(s, C('c8d0e0'), [(x - 1, 4), (x, 0), (x + 2, 4)])
    for x in (21, 26):
        rect(s, C('c8d0e0'), x, 4, 2, 17)
        rect(s, C('e8eef8'), x, 4, 1, 17)
        rect(s, C('c9a441'), x - 2, 17, 6, 2)
        rect(s, C('5a3a24'), x, 19, 2, 4)
    pygame.draw.polygon(s, C('cf3a3a'), [(2, 14), (10, 14), (10, 19), (6, 26), (2, 19)])
    rect(s, C('f2ecdd'), 5, 15, 2, 8)
    rect(s, C('f2ecdd'), 3, 18, 6, 2)
    return outlined(s)



def make_armor_stand():
    s = mk(20, 40)
    rect(s, C('5a3a24'), 9, 22, 2, 14)
    rect(s, C('4a2e1c'), 3, 37, 14, 3)
    mailfill(lambda c, x, y, w, h: rect(s, c, x, y, w, h), lambda c, x, y: px(s, c, x, y), 4, 12, 12, 11, C('7e89a5'), C('a8b3cb'))
    rect(s, C('f2ecdd'), 5, 12, 10, 14)
    rect(s, C('d2c9b3'), 12, 12, 3, 14)
    rect(s, C('cf3a3a'), 9, 13, 2, 11)
    rect(s, C('cf3a3a'), 6, 16, 8, 2)
    rect(s, C('7c4c2e'), 4, 22, 12, 2)
    rect(s, C('9ca6bc'), 1, 11, 5, 4)
    rect(s, C('9ca6bc'), 14, 11, 5, 4)
    rect(s, C('e2e8f4'), 1, 11, 5, 1)
    rect(s, C('9ca6bc'), 6, 1, 8, 8)
    rect(s, C('e2e8f4'), 6, 1, 4, 1)
    rect(s, C('646e8a'), 6, 6, 8, 1)
    rect(s, C('3e455f'), 8, 6, 4, 2)
    rect(s, C('cf3a3a'), 9, 0, 2, 3)
    return outlined(s)



def make_candelabra():
    out = []
    for f in range(3):
        s = mk(18, 46)
        rect(s, C('3a3a46'), 8, 14, 2, 30)
        rect(s, C('2a2a34'), 4, 42, 10, 4)
        rect(s, C('3a3a46'), 2, 12, 14, 2)
        rect(s, C('3a3a46'), 2, 10, 2, 3)
        rect(s, C('3a3a46'), 14, 10, 2, 3)
        rect(s, C('3a3a46'), 8, 8, 2, 4)
        for x in (2, 8, 14):
            rect(s, C('f2ecdd'), x, 5 if x == 8 else 7, 2, 4 if x == 8 else 4)
            top = 3 if x == 8 else 5
            fl = [0, 1, 0][(f + x) % 3]
            rect(s, C('ffb43a'), x, top - fl, 2, 2)
            px(s, C('fff0a0'), x, top - fl)
        out.append(outlined(s))
    return out



def make_barrel():
    s = mk(16, 20)
    pygame.draw.ellipse(s, C('5a3a24'), (0, 14, 16, 6))
    rect(s, C('7a4a2a'), 0, 4, 16, 13)
    pygame.draw.ellipse(s, C('7a4a2a'), (0, 14, 16, 6))
    pygame.draw.ellipse(s, C('a07040'), (0, 1, 16, 7))
    pygame.draw.ellipse(s, C('7a5030'), (2, 2, 12, 5))
    for y in (6, 14):
        rect(s, C('4a4a58'), 0, y, 16, 2)
    rect(s, C('a06a3a'), 3, 4, 1, 12)
    rect(s, C('5a3820'), 12, 4, 1, 12)
    return outlined(s)



def make_fireplace():
    out = []
    for f in range(4):
        s = mk(38, 40)
        rect(s, C('7a7a82'), 0, 4, 38, 36)
        for yy in range(6, 38, 6):
            rect(s, C('5e5e66'), 0, yy, 38, 1)
            for xx in range((yy // 6 % 2) * 5, 38, 10):
                rect(s, C('5e5e66'), xx, yy - 6, 1, 6)
        rect(s, C('5a3820'), 0, 0, 38, 5)
        rect(s, C('9a6a40'), 0, 0, 38, 1)
        rect(s, C('1a1014'), 7, 12, 24, 26)
        pygame.draw.ellipse(s, C('1a1014'), (7, 8, 24, 12))
        rect(s, C('5a3820'), 10, 32, 18, 4)
        rect(s, C('3e2414'), 12, 34, 14, 3)
        fl = [(19, 18, 9), (19, 20, 11), (19, 17, 10), (19, 19, 8)][f]
        cx_, top, hgt = fl
        pygame.draw.polygon(s, C('e8602a'), [(cx_ - 7, 34), (cx_ - 3 + f % 2, top + 6), (cx_ - 1, top + 11 - f % 3), (cx_ + 2, top), (cx_ + 5, top + 8), (cx_ + 8, 34)])
        pygame.draw.polygon(s, C('ffb43a'), [(cx_ - 4, 34), (cx_ - 1, top + 12), (cx_ + 2, top + 5 + f % 2), (cx_ + 5, 34)])
        pygame.draw.polygon(s, C('fff0a0'), [(cx_ - 2, 34), (cx_, top + 18), (cx_ + 3, 34)])
        # mantel items
        rect(s, C('f6f0e0'), 5, 0, 2, 0)
        out.append(outlined(s))
    return out


def make_window_frame(gw, gh, curtain=C('b5483c')):
    w, h = gw + 6, gh + 9
    s = mk(w, h)
    wood, wood_l = C('7b4e2e'), C('9a6a40')
    rect(s, wood, 0, 0, w, h)
    rect(s, wood_l, 0, 0, w, 1)
    s.fill((0, 0, 0, 0), (3, 3, gw, gh))
    rect(s, wood, 3 + gw // 2 - 1, 3, 2, gh)
    rect(s, wood, 3, 3 + gh // 2 - 1, gw, 2)
    rect(s, wood_l, 0, h - 5, w, 2)
    rect(s, C('5a3820'), 0, h - 3, w, 3)
    for side in (0, 1):
        x0 = 3 if side == 0 else w - 3 - 6
        rect(s, curtain, x0, 3, 6, gh - 4)
        for xx in (x0 + 1, x0 + 3, x0 + 5):
            rect(s, darken(curtain, .75), xx, 3, 1, gh - 4)
        rect(s, lighten(curtain, .3), x0, 3, 6, 1)
    return s


GLOW_KINDS = {'lamp': (30, (255, 190, 100)), 'window': (28, (255, 200, 110)), 'candle': (26, (255, 180, 90)),
              'fire': (50, (255, 140, 60)), 'firefly': (7, (190, 255, 120))}

_glow = {}

def glow(kind, level):
    k = (kind, level)
    if k not in _glow:
        r, col = GLOW_KINDS[kind]
        s = pygame.Surface((r * 2, r * 2))
        s.fill((0, 0, 0))
        for y in range(r * 2):
            for x in range(r * 2):
                d = math.hypot(x - r + .5, y - r + .5) / r
                if d < 1:
                    i = (1 - d) ** 1.6 * level / 8
                    i = round(i * 6) / 6
                    s.set_at((x, y), (int(col[0] * i * .8), int(col[1] * i * .8), int(col[2] * i * .8)))
        _glow[k] = s
    return _glow[k]

def make_vignette():
    s = mk(W, H)
    for y in range(H):
        for x in range(W):
            dx, dy = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
            d = math.sqrt(dx * dx * .8 + dy * dy)
            a = clamp((d - .72) / .6, 0, 1)
            a = round(a * 9) / 9
            if a > 0:
                s.set_at((x, y), (20, 10, 30, int(a * 70)))
    return s




# ============================================================================
#  ART: tiles, buildings, props, characters (pixel art drawn with code)
# ============================================================================
T_GRASS, T_PATH, T_WATER, T_MUD, T_STONE, T_CARPET, T_WOOD, T_DARK, T_SAND = range(9)
_tile_cache = {}


def make_tile(kind, v):
    key = (kind, v)
    if key in _tile_cache:
        return _tile_cache[key]
    rng = random.Random(kind * 977 + v * 31 + 7)
    if kind == T_GRASS:
        s = grass_tile(rng, G_BASE, G_A, G_B, G_TUFT)
    elif kind == T_PATH:
        s = dirt_tile(rng)
    elif kind == T_SAND:
        s = pygame.Surface((T, T))
        s.fill(C('e6d49a'))
        for _ in range(16):
            s.set_at((rng.randrange(T), rng.randrange(T)), rng.choice((C('d4c084'), C('f0e0ac'))))
    elif kind == T_MUD:
        s = pygame.Surface((T, T))
        s.fill(C('6a6a44'))
        for _ in range(20):
            s.set_at((rng.randrange(T), rng.randrange(T)), rng.choice((C('585838'), C('7c7c52'))))
        for _ in range(rng.randint(0, 2)):
            x, y = rng.randrange(2, 12), rng.randrange(2, 12)
            pygame.draw.ellipse(s, C('4a4a30'), (x, y, 4, 2))
            s.set_at((x + 1, y), C('8a8a5e'))
    elif kind in (T_STONE, T_DARK):
        light = kind == T_STONE
        base = C('9a9aa6') if light else C('5c5c70')
        mort = C('74747f') if light else C('44445a')
        hi = C('b4b4c0') if light else C('74748a')
        s = pygame.Surface((T, T))
        s.fill(base)
        pygame.draw.line(s, mort, (0, 15), (15, 15))
        pygame.draw.line(s, mort, (15, 0), (15, 15))
        pygame.draw.line(s, hi, (0, 0), (14, 0))
        pygame.draw.line(s, hi, (0, 0), (0, 14))
        for _ in range(6):
            s.set_at((rng.randrange(1, 14), rng.randrange(1, 14)), rng.choice((mort, hi)))
    elif kind == T_CARPET:
        s = pygame.Surface((T, T))
        s.fill(C('a8303a'))
        for x in range(0, T, 4):
            pygame.draw.line(s, C('94262f'), (x, 0), (x, 15))
        pygame.draw.line(s, C('e0b048'), (0, 1), (15, 1))
        pygame.draw.line(s, C('e0b048'), (0, 14), (15, 14))
        pygame.draw.line(s, C('7a1c24'), (0, 0), (15, 0))
        s.set_at((8, 8), C('e0b048'))
        s.set_at((7, 8), C('d8a040'))
        s.set_at((9, 8), C('d8a040'))
    elif kind == T_WOOD:
        s = pygame.Surface((T, T))
        s.fill(C('b88a54'))
        for y in range(0, T, 4):
            pygame.draw.line(s, C('8a5a34'), (0, y + 3), (15, y + 3))
            pygame.draw.line(s, C('cfa066'), (0, y), (15, y))
        for y in range(0, T, 4):
            s.set_at((rng.randrange(T), y + 1), C('9a6a40'))
            s.set_at((rng.randrange(T), y + 2), C('9a6a40'))
    else:  # water frames (v = animation frame)
        s = pygame.Surface((T, T))
        s.fill(WATER)
        pygame.draw.rect(s, WATER_D, (0, 8, T, 8))
        for k in range(3):
            x = (k * 6 + v * 4) % T
            y = (k * 5 + 3) % T
            pygame.draw.line(s, WATER_L, (x, y), (min(15, x + 4), y))
    _tile_cache[key] = s
    return s


# ---- wall blocks / buildings ------------------------------------------------------
_wall_cache = {}


def make_wallblock(style, cap):
    key = (style, cap)
    if key in _wall_cache:
        return _wall_cache[key]
    pals = {"stone": (C('8e8ea0'), C('a8a8ba'), C('6a6a7e'), C('c4c4d2')),
            "dark": (C('62627a'), C('78788e'), C('48485e'), C('8e8ea6')),
            "brick": (C('9a6a5a'), C('b4806c'), C('74503f'), C('cc9a84')),
            "wood": (C('8a5a34'), C('a87444'), C('6a4224'), C('c08a54'))}
    base, lt, dk, top = pals.get(style, pals["stone"])
    h = 16 + (8 if cap else 0)
    s = mk(T, h)
    y0 = 8 if cap else 0
    if cap:
        rect(s, top, 0, 0, T, 8)
        rect(s, lt, 0, 0, T, 1)
        rect(s, dk, 0, 7, T, 1)
    rect(s, base, 0, y0, T, 16)
    if style == "wood":
        for x in range(0, T, 4):
            rect(s, dk, x, y0, 1, 16)
        rect(s, lt, 0, y0, T, 1)
    else:
        for r_ in range(4):
            yy = y0 + r_ * 4
            rect(s, dk, 0, yy + 3, T, 1)
            rect(s, lt, 0, yy, T, 1)
            off = 8 if r_ % 2 else 0
            rect(s, dk, (off + 4) % T, yy, 1, 3)
            rect(s, dk, (off + 12) % T, yy, 1, 3)
    rect(s, dk, 0, h - 1, T, 1)
    _wall_cache[key] = s
    return s


def make_building(wt, ht, style, accent, door_col=None, sign=None):
    """Top-down 3/4 building: roof on top, facade (windows + door) in the last row."""
    key = ("bld", wt, ht, style, accent, door_col, sign)
    if key in _wall_cache:
        return _wall_cache[key]
    pals = {"stone": (C('b4a89a'), C('9a8e80'), C('d0c6b8'), C('b05a3a'), C('8a4228'), C('d87c54')),
            "wood": (C('b48458'), C('8e6440'), C('d0a074'), C('6a7a8a'), C('4e5c6a'), C('94a4b4')),
            "plaster": (C('e2d0a8'), C('c4ae82'), C('f2e6c4'), C('c4693c'), C('8e4a2c'), C('e48c56')),
            "canvas": (C('efe6cf'), C('d6caae'), C('fff6dc'), accent, darken(accent, .7), lighten(accent, .25)),
            "castle": (C('9a9aae'), C('74748a'), C('b8b8cc'), C('4e4e6a'), C('36364e'), C('6a6a88'))}
    wall, wall_d, wall_l, roof, roof_d, roof_l = pals.get(style, pals["plaster"])
    Wp, Hp = wt * T, ht * T + 12
    s = mk(Wp, Hp)
    fh = 20
    ry1 = Hp - fh + 4
    # roof
    for y in range(0, ry1):
        row = y % 5
        for x in range(Wp):
            c = roof
            if row == 4:
                c = roof_d
            elif row == 0:
                c = roof_l
            if (x + (4 if (y // 5) % 2 else 0)) % 8 == 0 and row < 4:
                c = roof_d
            s.set_at((x, y), c)
    if style == "castle":
        for x in range(0, Wp, 8):
            rect(s, wall_l, x, 0, 5, 3)
            rect(s, wall_d, x, 3, 5, 1)
    else:
        rect(s, roof_l, 0, 0, Wp, 1)
        rect(s, roof_d, 0, ry1 - 2, Wp, 2)
    # facade
    rect(s, wall, 0, ry1, Wp, fh)
    rect(s, wall_l, 0, ry1, Wp, 1)
    for x in range(0, Wp, 8):
        rect(s, wall_d, x, ry1 + 1, 1, fh - 1)
    rect(s, wall_d, 0, Hp - 3, Wp, 3)
    rect(s, shade_c(wall_d, .8), 0, Hp - 1, Wp, 1)
    # door (middle of facade by default) and windows
    dcol = door_col if door_col is not None else C('6e4428')
    dx = (wt // 2) * T + 2
    rect(s, C('4a2f22'), dx - 1, ry1 + 4, 14, fh - 3)
    rect(s, dcol, dx, ry1 + 5, 12, fh - 4)
    pygame.draw.circle(s, dcol, (dx + 6, ry1 + 6), 6)
    rect(s, shade_c(dcol, .75), dx + 6, ry1 + 5, 1, fh - 4)
    px(s, GOLD, dx + 9, ry1 + 13)
    for col in range(wt):
        if col == wt // 2:
            continue
        wx = col * T + 4
        rect(s, C('4a2f22'), wx - 1, ry1 + 4, 10, 9)
        rect(s, C('ffd67a'), wx, ry1 + 5, 8, 7)
        rect(s, C('5a3a28'), wx + 3, ry1 + 5, 1, 7)
        rect(s, C('5a3a28'), wx, ry1 + 8, 8, 1)
    if sign == "anvil":
        rect(s, C('3a3a46'), 3, ry1 - 8, 9, 4)
        rect(s, C('5a5a6a'), 2, ry1 - 10, 11, 2)
    elif sign == "book":
        rect(s, C('f2e6c4'), 4, ry1 - 10, 9, 7)
        rect(s, C('4a6fb0'), 4, ry1 - 10, 2, 7)
    elif sign == "sword":
        rect(s, C('d8dce8'), 7, ry1 - 12, 2, 9)
        rect(s, GOLD, 4, ry1 - 6, 8, 2)
    elif sign == "cross":
        rect(s, C('cf3a3a'), 7, ry1 - 12, 3, 9)
        rect(s, C('cf3a3a'), 4, ry1 - 9, 9, 3)
    if style in ("plaster", "stone", "wood") and wt >= 3:
        rect(s, C('8a7a6a'), Wp - 14, 2, 8, 12)
        rect(s, C('6e6054'), Wp - 15, 1, 10, 2)
    if style == "castle":
        for tx in (0, Wp - 14):
            rect(s, wall, tx, 4, 14, Hp - 4)
            rect(s, wall_l, tx, 4, 14, 1)
            for y in range(8, Hp - 6, 6):
                rect(s, wall_d, tx, y, 14, 1)
            rect(s, C('2a2a3a'), tx + 5, 14, 4, 7)
            for x in range(0, 14, 5):
                rect(s, wall_l, tx + x, 0, 4, 4)
    im = outlined(s)
    _wall_cache[key] = im
    return im


def shade_c(c, f):
    return tuple(int(v * f) for v in c)


# ---- prop sprite catalogue ----------------------------------------------------------------
_prop_cache = {}
OAK_PALS = [(C('3e5a3a'), C('5e7e52'), C('86a46c'), C('b4cc94')), (C('46603c'), C('688456'), C('90ac70'), C('c0d49a')),
            (C('2f6a3a'), C('4a8c4c'), C('72b062'), C('a2d482'))]
PINE_PAL = (C('1c4a3c'), C('2c6a4e'), C('3e8a62'), C('6cae84'))
DEAD_PAL = (C('2a2a22'), C('3e3e30'), C('56563e'), C('6e6e50'))


def make_dead_tree(seed):
    r = random.Random(seed)
    s = mk(30, 46)
    rect(s, C('4a4034'), 13, 18, 5, 28)
    rect(s, C('362e26'), 16, 18, 2, 28)
    rect(s, C('6a5a48'), 13, 18, 1, 26)
    for (x0, y0, x1, y1) in ((15, 24, 4, 10), (15, 20, 26, 6), (14, 30, 3, 26), (16, 34, 27, 22), (15, 16, 15, 2)):
        for (x, y) in line_pts(x0, y0, x1, y1):
            rect(s, C('4a4034'), x, y, 2, 2)
        px(s, C('6a5a48'), x1, y1)
    for _ in range(4):
        x, y = r.randint(6, 24), r.randint(4, 24)
        px(s, C('5c6a3c'), x, y)
    return outlined(s)


def make_reed():
    out = []
    for f in range(2):
        s = mk(14, 16)
        for i, x in enumerate((2, 5, 8, 11)):
            hh = 9 + (i % 2) * 3
            rect(s, C('6a8a3a'), x + (f if i % 2 else 0), 16 - hh, 1, hh)
            rect(s, C('7a4e2c'), x + (f if i % 2 else 0), 16 - hh - 2, 2, 3)
        out.append(outlined(s))
    return out


def make_crate():
    s = mk(16, 18)
    rect(s, C('a87444'), 0, 3, 16, 15)
    rect(s, C('c08a54'), 0, 3, 16, 3)
    rect(s, C('6a4224'), 0, 3, 16, 1)
    rect(s, C('6a4224'), 0, 17, 16, 1)
    rect(s, C('6a4224'), 0, 3, 2, 15)
    rect(s, C('6a4224'), 14, 3, 2, 15)
    for (x0, y0, x1, y1) in ((2, 6, 13, 16), (13, 6, 2, 16)):
        for (x, y) in line_pts(x0, y0, x1, y1):
            px(s, C('7c5230'), x, y)
    return outlined(s)


def make_chest(opened=False):
    s = mk(18, 16)
    rect(s, C('7c4c2e'), 1, 6, 16, 9)
    rect(s, C('9d6c42'), 1, 6, 16, 2)
    rect(s, C('54321e'), 1, 13, 16, 2)
    if opened:
        rect(s, C('4a2f22'), 1, 2, 16, 4)
        rect(s, GOLD, 4, 6, 10, 2)
        rect(s, C('ffe08a'), 6, 5, 3, 2)
    else:
        rect(s, C('8a5a34'), 1, 1, 16, 6)
        rect(s, C('a87444'), 1, 1, 16, 2)
    rect(s, GOLD_D, 1, 8, 16, 1)
    rect(s, GOLD, 8, 7, 3, 4)
    return outlined(s)


def make_anvil():
    s = mk(22, 18)
    rect(s, C('3a3a46'), 6, 10, 10, 6)
    rect(s, C('2a2a34'), 4, 14, 14, 4)
    rect(s, C('5a5a6a'), 2, 4, 18, 6)
    rect(s, C('8a8a9e'), 2, 4, 18, 2)
    rect(s, C('3a3a46'), 0, 5, 3, 3)
    return outlined(s)


def make_furnace():
    out = []
    for f in range(3):
        s = mk(30, 40)
        rect(s, C('8a8a98'), 2, 8, 26, 32)
        rect(s, C('a8a8b8'), 2, 8, 26, 3)
        for y in range(12, 38, 5):
            rect(s, C('6a6a78'), 2, y, 26, 1)
        rect(s, C('5a5a68'), 9, 0, 12, 10)
        rect(s, C('2a2a34'), 7, 20, 16, 14)
        rect(s, C('e8602a'), 9, 24 - f % 2, 12, 10)
        rect(s, C('ffb43a'), 11, 27 - f % 2, 8, 7)
        rect(s, C('fff0a0'), 13, 30, 4, 4)
        out.append(outlined(s))
    return out


def make_pillar():
    s = mk(16, 44)
    rect(s, C('8a8aa0'), 2, 6, 12, 36)
    rect(s, C('b4b4c8'), 2, 6, 3, 36)
    rect(s, C('646478'), 11, 6, 3, 36)
    rect(s, C('a0a0b6'), 0, 2, 16, 5)
    rect(s, C('c8c8dc'), 0, 2, 16, 1)
    rect(s, C('a0a0b6'), 0, 40, 16, 4)
    rect(s, C('646478'), 0, 43, 16, 1)
    return outlined(s)


def make_brazier():
    out = []
    for f in range(4):
        s = mk(18, 30)
        rect(s, C('3a3a46'), 7, 16, 4, 12)
        rect(s, C('2a2a34'), 3, 26, 12, 3)
        pygame.draw.polygon(s, C('4a4a58'), [(2, 12), (16, 12), (13, 18), (5, 18)])
        rect(s, C('5a5a6a'), 2, 11, 14, 2)
        top = [2, 0, 3, 1][f]
        pygame.draw.polygon(s, C('e8602a'), [(4, 12), (6, top + 6), (9, top + 1), (12, top + 6), (14, 12)])
        pygame.draw.polygon(s, C('ffb43a'), [(6, 12), (9, top + 5), (12, 12)])
        pygame.draw.polygon(s, C('fff0a0'), [(8, 12), (9, top + 8), (10, 12)])
        out.append(outlined(s))
    return out


def make_cage():
    s = mk(26, 34)
    rect(s, C('3a3a46'), 0, 30, 26, 4)
    rect(s, C('3a3a46'), 0, 0, 26, 4)
    for x in range(2, 26, 4):
        rect(s, C('6a6a7e'), x, 4, 2, 26)
        rect(s, C('9a9ab2'), x, 4, 1, 26)
    rect(s, C('4a4a5a'), 0, 14, 26, 2)
    return outlined(s)


def make_gate_post():
    s = mk(14, 36)
    rect(s, C('8a8aa0'), 2, 6, 10, 30)
    rect(s, C('b4b4c8'), 2, 6, 2, 30)
    rect(s, C('a0a0b6'), 0, 2, 14, 5)
    rect(s, C('cf3a3a'), 4, 10, 6, 10)
    pygame.draw.polygon(s, C('cf3a3a'), [(4, 20), (10, 20), (7, 25)])
    return outlined(s)


def make_altar():
    s = mk(30, 30)
    rect(s, C('9a9ab2'), 3, 12, 24, 18)
    rect(s, C('c4c4d8'), 3, 12, 24, 3)
    rect(s, C('6a6a82'), 3, 27, 24, 3)
    rect(s, C('b4b4cc'), 0, 8, 30, 5)
    rect(s, C('fff0b0'), 12, 2, 6, 7)
    rect(s, C('ffc03a'), 13, 0, 4, 4)
    return outlined(s)


def make_crystal(red=True):
    out = []
    for f in range(3):
        s = mk(26, 40)
        c1, c2, c3 = (C('7a1a5a'), C('b02a8a'), C('e060c0')) if red else (C('2a3a7a'), C('4a6ad0'), C('8aaaff'))
        pygame.draw.polygon(s, c1, [(13, 0), (22, 14), (18, 36), (8, 36), (4, 14)])
        pygame.draw.polygon(s, c2, [(13, 3), (19, 14), (15, 33), (10, 33), (8, 14)])
        pygame.draw.polygon(s, c3, [(13, 5), (13, 14 + f), (11, 30)])
        rect(s, C('2a2230'), 3, 36, 20, 4)
        out.append(outlined(s))
    return out


def get_sprite(kind, v=0):
    """returns (frames, anchor, fps, glows, shadow)"""
    key = (kind, v)
    if key in _prop_cache:
        return _prop_cache[key]
    fr, anc, fps, gl, sh = None, None, 0, (), None
    one = lambda im: [im]
    if kind == "oak":
        fr, fps, sh = make_oak(v, OAK_PALS[v % 3]), 1.2, (22, 7)
    elif kind == "pine":
        fr, fps, sh = make_pine(v, PINE_PAL), 1.2, (18, 6)
    elif kind == "dead":
        fr, sh = one(make_dead_tree(v)), (18, 6)
    elif kind == "bush":
        fr, sh = one(make_bush(v % 2 == 1)), (16, 5)
    elif kind == "rock":
        fr, sh = one(make_rock()), (12, 4)
    elif kind == "flowers":
        fr, fps = make_flower([C('e8485a'), C('ffe36a'), C('b48cf0'), C('ffffff')][v % 4]), 1.5
    elif kind == "tuft":
        fr, fps = make_tuft(), 1.5
    elif kind == "fern":
        fr, fps = make_fern(), 1.3
    elif kind == "reed":
        fr, fps = make_reed(), 1.4
    elif kind == "barrel":
        fr, sh = one(make_barrel()), (16, 5)
    elif kind == "crate":
        fr, sh = one(make_crate()), (16, 5)
    elif kind == "chest":
        fr, sh = one(make_chest(v == 1)), (16, 5)
    elif kind == "anvil":
        fr, sh = one(make_anvil()), (20, 6)
    elif kind == "furnace":
        fr, fps, gl, sh = make_furnace(), 6, [(0, -14, "fire")], (28, 6)
    elif kind == "rack":
        fr, sh = one(make_weapon_rack()), (32, 6)
    elif kind == "banner":
        fr, fps, sh = make_banner_pole(), 3, (8, 4)
    elif kind == "armor":
        fr, sh = one(make_armor_stand()), (16, 5)
    elif kind == "torch":
        fr, fps, gl = make_torch(), 7, [(0, -27, "lamp")]
    elif kind == "brazier":
        fr, fps, gl, sh = make_brazier(), 8, [(0, -20, "fire")], (16, 5)
    elif kind == "campfire":
        fr, fps, gl, sh = make_campfire(), 8, [(0, -8, "fire")], (22, 6)
    elif kind == "dummy":
        fr, sh = one(make_dummy()), (18, 5)
    elif kind == "sign":
        fr, sh = one(make_sign(["x"])), (14, 4)
    elif kind == "bench":
        fr, sh = one(make_bench()), (28, 5)
    elif kind == "well":
        fr, sh = one(make_well()), (30, 6)
    elif kind == "hay":
        fr, sh = one(make_hay()), (24, 5)
    elif kind == "stump":
        fr, sh = one(make_stump()), (12, 4)
    elif kind == "table":
        fr, fps, gl, sh = make_table(), 7, [(14, -26, "candle")], (38, 6)
    elif kind == "bed":
        fr, sh = one(make_bed()), (32, 6)
    elif kind == "shelf":
        fr, sh = one(make_shelf(v, 34, 50, 4)), (30, 5)
    elif kind == "plant":
        fr, fps = make_plant(), 1.4
    elif kind == "candle":
        fr, fps, gl = make_candelabra(), 6, [(-7, -42, "candle"), (0, -43, "candle"), (7, -42, "candle")]
    elif kind == "tent":
        fr, sh = one(make_tent(C('cf3a3a') if v == 0 else C('3a58ac'))), (46, 7)
    elif kind == "pillar":
        fr, sh = one(make_pillar()), (16, 5)
    elif kind == "cage":
        fr, sh = one(make_cage()), (24, 5)
    elif kind == "gatepost":
        fr, sh = one(make_gate_post()), (14, 4)
    elif kind == "altar":
        fr, fps, gl, sh = one(make_altar()), 0, [(0, -26, "lamp")], (28, 6)
    elif kind == "crystal":
        fr, fps, gl, sh = make_crystal(v == 0), 3, [(0, -20, "fire")], (22, 6)
    elif kind == "desk":
        fr, sh = one(make_desk()), (54, 6)
    elif kind == "armchair":
        fr, sh = one(make_armchair()), (24, 5)
    elif kind == "books":
        fr = one(make_books_pile())
    elif kind == "fireplace":
        fr, fps, gl = make_fireplace(), 6, [(0, -14, "fire")]
    else:
        raise KeyError(kind)
    w, h = fr[0].get_size()
    anc = (w // 2, h)
    res = (fr, anc, fps, gl, sh)
    _prop_cache[key] = res
    return res


# ---- characters -----------------------------------------------------------------------------------
def npc_pal(shirt, hair, scarf, skin='f3c7a0', style='short', glasses=None, pants='3e3a52'):
    return dict(skin=C(skin), skin_d=darken(C(skin), .85), hair=C(hair), hair_h=lighten(C(hair), .25),
                shirt=C(shirt), shirt_d=darken(C(shirt), .78), scarf=C(scarf), scarf_d=darken(C(scarf), .8),
                pants=C(pants), boots=C('3a2a2a'), eye=C('2a1c2b'), blush=C('ec9a8a'), glasses=glasses, style=style)


NPC_PALS = {
    "commander": npc_pal('b88a32', 'c8c8d0', 'cf3a3a', 'e8b48c', 'short', None, '4a4a5a'),
    "smith": npc_pal('9a6a44', '3a2418', '5a4a44', 'e0a880', 'short', None, '4a3a30'),
    "trainer": npc_pal('3f6fb0', '6a4a30', 'e8e4d8', 'f0c4a0', 'short', None, '3a3a5a'),
    "scholar": dict(LIBRARIAN_PAL),
    "healer": npc_pal('ece8e8', '8a5a3a', 'cf3a3a', 'f3c7a0', 'bun', None, '9a8a8a'),
    "villager": npc_pal('6a8a50', '7a5a3a', 'd9a441', 'f0c4a0', 'short'),
    "villager2": npc_pal('c46a50', '3a2a20', 'e8d8a0', 'e0a880', 'bun'),
    "guard": npc_pal('8a94b0', '5a5a66', '3a58ac', 'e8b48c', 'short', None, '4a4a5a'),
    "princess": npc_pal('d85aa8', 'b8782a', 'f2c456', 'f8d4b0', 'bun', None, 'b84a90'),
    "wounded": npc_pal('6a6a7a', '4a3a30', '8a2a2a', 'd8a888', 'short'),
    "seer": npc_pal('5a4a8a', 'e8e8f0', 'c4b0e8', 'e8c4a0', 'bun', None, '4a3a6a'),
    "hermit": npc_pal('7a6a4a', 'd8d8d8', 'a08a5a', 'e0b890', 'bun', None, '5a4a3a'),
    "prisoner": npc_pal('8a8a7a', '5a4a3a', '6a6a5a', 'd8b090', 'short'),
    "soldier": npc_pal('5a5a72', '7a7a8e', '5a3a6a', 'e0b890', 'short', None, '3a3a50'),
    "archer": npc_pal('4e7a3a', '3a5a2a', '2a4a22', 'e0b890', 'short', None, '3a4a2a'),
    "shield": npc_pal('7a6446', '8a8a96', '3a3a44', 'd8a880', 'short', None, '4a3a2a'),
    "ally": npc_pal('d0d4e0', 'b0b6c8', 'cf3a3a', 'e8b48c', 'short', None, '5a5a70'),
    "captain": npc_pal('3a3646', '5a5a6a', '8a2a36', 'd0a080', 'short', None, '2a2a38'),
    "minister": npc_pal('6a3a8a', 'c8c0d0', 'b08ad0', 'e0c0a0', 'bun', None, '3a2a50'),
    "vorkan": npc_pal('1e1c28', '5a1a2a', '8a1a2a', 'b89080', 'short', None, '14121c'),
    "warden": npc_pal('5a6a4a', '4a3a28', '3a3a2a', 'c89a78', 'short', None, '3a3a2a'),
    "jailer": npc_pal('6a4a3a', '2a1a14', '3a2a24', 'c08a68', 'short', None, '3a2a22'),
}
_ncache = {}


def npc_frame(name, d, f=-1, b=0, blink=False):
    return char_sprite(name, NPC_PALS[name], d, f, b, blink)


def _sw(s, col, p0, p1):
    for (x, y) in line_pts(p0[0], p0[1], p1[0], p1[1]):
        px(s, col, x, y)


def gear_overlay(base, kind, d, raised=False):
    """Weapon/shield/helmet detail on top of a 16x25 outlined NPC sprite (size 18x27)."""
    s = base.copy()
    flip = d == 'right'
    dd = 'left' if flip else d
    if flip:
        s = pygame.transform.flip(s, True, False)
    steel, steel_d, steel_l = C('b8c0d4'), C('7a849c'), C('e8eef8')
    if kind in ("soldier", "captain", "vorkan", "ally", "warden", "jailer", "shield"):
        # helmet crest
        if dd == 'down':
            rect(s, steel_d, 5, 3, 8, 3)
            rect(s, steel_l, 6, 3, 3, 1)
            px(s, C('cf3a3a') if kind in ("soldier", "ally") else C('3a3a46'), 9, 2)
        elif dd == 'left':
            rect(s, steel_d, 5, 3, 8, 3)
            rect(s, steel_l, 6, 3, 3, 1)
        else:
            rect(s, steel_d, 5, 3, 8, 3)
    if dd == 'down':
        wx, wy = 14, 12
    elif dd == 'up':
        wx, wy = 3, 12
    else:
        wx, wy = 4, 12
    if kind in ("soldier", "ally", "captain", "vorkan", "minister"):
        if kind == "minister":
            _sw(s, C('7a5a3a'), (wx, wy + 8), (wx, wy - 6))
            pygame.draw.circle(s, C('c070f0'), (wx, wy - 7), 2)
        elif raised:
            _sw(s, steel_l, (wx, wy), (wx, wy - 9))
            rect(s, GOLD, wx - 2, wy, 5, 1)
        else:
            _sw(s, steel_l, (wx, wy + 1), (wx - (3 if dd == 'left' else -3 if dd == 'down' else 0), wy + 9))
            rect(s, GOLD, wx - 1, wy, 3, 1)
    elif kind == "archer":
        for yy in range(-6, 7):
            px(s, C('7a5232'), wx + int(2 - abs(yy) * .3), wy + yy)
        _sw(s, C('e8e4d8'), (wx + 2, wy - 6), (wx + 2, wy + 6))
    elif kind in ("warden", "jailer"):
        _sw(s, C('6a4224'), (wx, wy + 8), (wx, wy - 8))
        rect(s, C('5a5a6a'), wx - 3, wy - 10, 7, 5)
    if kind in ("shield",):
        sx = 1 if dd == 'down' else (11 if dd == 'left' else 1)
        rect(s, C('54321e'), sx + 1, 11, 7, 8)
        rect(s, C('9a9aa8'), sx + 1, 11, 7, 1)
        rect(s, C('cfcfdc'), sx + 3, 13, 3, 3)
    if kind in ("ally",):
        rect(s, C('cf3a3a'), 7, 12, 2, 4)
    if flip:
        s = pygame.transform.flip(s, True, False)
    return s


_ecache = {}


def enemy_frame(kind, d, f, raised=False, boss=False):
    key = (kind, d, f, raised)
    if key in _ecache:
        return _ecache[key]
    pal = {"soldier": "soldier", "archer": "archer", "shield": "shield", "ally": "ally", "captain": "captain",
           "minister": "minister", "vorkan": "vorkan", "warden": "warden", "jailer": "jailer"}[kind]
    base = char_sprite("e_" + pal, NPC_PALS[pal], d, f, 0, False)
    im = gear_overlay(base, kind, d, raised)
    if kind in ("captain", "warden", "jailer", "vorkan"):
        im = pygame.transform.scale(im, (im.get_width() * 2 - 4, im.get_height() * 2 - 4)) if kind != "jailer" else pygame.transform.scale(im, (int(im.get_width() * 1.6), int(im.get_height() * 1.6)))
    elif kind == "minister":
        im = pygame.transform.scale(im, (int(im.get_width() * 1.25), int(im.get_height() * 1.25)))
    _ecache[key] = im
    return im


def make_wolf_frames():
    fr = []
    body, dk, lt, belly = C('7a7a86'), C('55555f'), C('a8a8b4'), C('c8c8d2')
    for f in range(4):
        s = mk(24, 14)
        rect(s, body, 6, 3, 13, 6)
        rect(s, belly, 8, 8, 8, 1)
        rect(s, lt, 7, 3, 11, 1)
        rect(s, body, 0, 3, 7, 5)
        rect(s, body, 0, 1, 2, 3)
        rect(s, body, 4, 1, 2, 3)
        rect(s, dk, 0, 6, 3, 2)
        px(s, C('ffe060'), 2, 4)
        rect(s, C('e8e4d8'), 1, 8, 1, 1)
        rect(s, body, 18, 3, 4, 3)
        px(s, body, 22 - (f % 2), 2)
        for xx, lf in zip((6, 9, 15, 18), ([1, 0, 0, 1], [0, 0, 0, 0], [0, 1, 1, 0], [0, 0, 0, 0])[f]):
            rect(s, dk, xx, 9, 2, 4 - lf)
        fr.append(outlined(s))
    return fr


def make_beast_frames():
    out = []
    for f in range(4):
        s = mk(54, 44)
        sw = [0, 1, 0, -1][f]
        for i in range(5):
            rect(s, C('2e5a36'), 6 + i * 9 + (sw if i % 2 else -sw), 34, 4, 10)
        pygame.draw.ellipse(s, C('3a7442'), (2, 8 + sw, 50, 32))
        pygame.draw.ellipse(s, C('4e9054'), (6, 10 + sw, 28, 14))
        pygame.draw.ellipse(s, C('6aae64'), (9, 11 + sw, 12, 6))
        for bx, by in ((8, 22), (40, 16), (24, 12), (44, 28), (10, 32)):
            pygame.draw.circle(s, C('5c8438'), (bx, by + sw), 3)
        for ex in (16, 33):
            pygame.draw.circle(s, C('ffe060'), (ex, 22 + sw), 4)
            pygame.draw.circle(s, C('201818'), (ex + 1, 23 + sw), 2)
        pygame.draw.ellipse(s, C('3a1420'), (16, 30 + sw, 22, 8))
        for k in range(5):
            rect(s, C('f0ecd0'), 18 + k * 4, 30 + sw, 2, 3)
        out.append(outlined(s))
    return out


# ---- player sprite cache -------------------------------------------------------------------------------
ATK_FPS = 14
_kcache = {}


def knight_sprite(d, mode, f, run=False, blink=False, glint=False):
    key = (d, mode, f, run, blink, glint)
    if key not in _kcache:
        _kcache[key] = knight_frame(d, mode, f, run, blink, glint)
    return _kcache[key]



# ============================================================================
#  WORLD: props, NPCs, levels (tile coordinates, 1 tile = 16 pixels)
# ============================================================================
class Prop:
    def __init__(self, kind, x, y, v=0, frames=None, anchor=None, fps=0, glows=(), shadow=None, use=None,
                 label=None, flat=False, invisible=False):
        self.kind, self.x, self.y, self.v = kind, x, y, v
        if frames is None:
            frames, anchor, fps, glows, shadow = get_sprite(kind, v)
        self.frames = frames
        w, h = frames[0].get_size()
        self.anchor = anchor or (w // 2, h)
        self.fps, self.glows, self.shadow = fps, glows, shadow
        self.use, self.label, self.flat, self.invisible = use, label, flat, invisible
        self.sort_y = y * T
        self.phase = random.random() * 6
        self.opened = False

    def img(self, t):
        if len(self.frames) == 1:
            return self.frames[0]
        return self.frames[int(t * self.fps + self.phase) % len(self.frames)]

    def visible(self, cx, cy):
        w, h = self.frames[0].get_size()
        x0, y0 = self.x * T - self.anchor[0] - cx, self.y * T - self.anchor[1] - cy
        return x0 < W and y0 < H and x0 + w > 0 and y0 + h > 0

    def draw_shadow(self, cv, cx, cy):
        if self.shadow and not self.invisible:
            w, h = self.shadow
            cv.blit(shadow_surf(w, h), (self.x * T - w // 2 - cx, self.y * T - h // 2 - cy))

    def draw(self, cv, cx, cy, t):
        if self.invisible:
            return
        cv.blit(self.img(t), (int(self.x * T) - self.anchor[0] - cx, int(self.y * T) - self.anchor[1] - cy))

    def interact_pos(self):
        return (self.x, self.y)


class Actor:
    radius = 0.3

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.face = (0.0, 1.0)
        self.dir = "down"
        self.hp = self.max_hp = 1
        self.dead = False
        self.kbx = self.kby = 0.0
        self.walk = 0.0
        self.moving = False
        self.flash = 0.0
        self.anim = random.random() * 10

    @property
    def sort_y(self):
        return self.y * T

    def move(self, lvl, dx, dy):
        nx = self.x + dx
        if not lvl.blocked(nx, self.y, self.radius):
            self.x = nx
        ny = self.y + dy
        if not lvl.blocked(self.x, ny, self.radius):
            self.y = ny

    def set_face(self, fx, fy):
        if abs(fx) + abs(fy) < 1e-6:
            return
        self.face = norm(fx, fy)
        if abs(fx) > abs(fy):
            self.dir = "right" if fx > 0 else "left"
        else:
            self.dir = "down" if fy > 0 else "up"

    def decay_kb(self, lvl, dt):
        if abs(self.kbx) + abs(self.kby) > 0.05:
            self.move(lvl, self.kbx * dt, self.kby * dt)
            f = max(0.0, 1.0 - 9.0 * dt)
            self.kbx *= f
            self.kby *= f

    def draw_shadow(self, cv, cx, cy):
        cv.blit(shadow_surf(14, 5), (self.x * T - 7 - cx, self.y * T - 3 - cy))


class NPC(Actor):
    def __init__(self, pal, x, y, name, script=None, mark=True):
        super().__init__(x, y)
        self.pal, self.name, self.script, self.mark = pal, name, script, mark
        self.phase = random.random() * 4

    def update(self, dt, player):
        self.anim += dt
        if dist(self.x, self.y, player.x, player.y) < 3.2:
            self.set_face(player.x - self.x, player.y - self.y)

    def draw(self, cv, cx, cy, t):
        tt = t + self.phase
        b = -1 if int(tt * 1.2) % 2 else 0
        sp = npc_frame(self.pal, self.dir, -1, b, tt % 4.0 < .12)
        px_, py_ = int(self.x * T), int(self.y * T)
        cv.blit(sp, (px_ - CHAR_ANCHOR[0] - cx, py_ - CHAR_ANCHOR[1] - cy))
        if self.mark and self.script:
            by = -34 + int(math.sin(t * 4) * 1.5)
            text(cv, "!", px_ - 2 - cx, py_ + by - cy, C('ffd84a'))


class Level:
    interior = False

    def __init__(self, lid, w, h, name, hour=11.0, indoor=False):
        self.id, self.w, self.h, self.name = lid, w, h, name
        self.hour, self.indoor = hour, indoor
        self.tiles = [[T_GRASS] * w for _ in range(h)]
        self.props, self.flat, self.npcs, self.enemies, self.allies = [], [], [], [], []
        self.projectiles, self.fx, self.pickups = [], [], []
        self.solid, self.occ, self.keep, self.walls = set(), set(), set(), {}
        self.portals, self.labels, self.needs, self.glow_extra = [], [], [], []
        self.exit_zone, self.exit_kind, self.exit_label = None, "chapter", ""
        self.spawn = (w / 2.0, h / 2.0)
        self.intro = None
        self.intro_done = False
        self.boss_lines = None
        self.stats = {"dummy": 0, "combo": 0, "parry": 0}
        self.rng = random.Random(sum(ord(c) for c in lid) * 7 + 3)
        self.ground = None
        self.water = []
        self.fog = False
        self.flies = False
        self.tint_fixed = None
        self.hub = False

    # ---- construction ---------------------------------------------------------------
    def fill(self, x, y, w, h, t):
        for j in range(max(0, y), min(self.h, y + h)):
            for i in range(max(0, x), min(self.w, x + w)):
                self.tiles[j][i] = t

    def fill_circle(self, cx, cy, r, t):
        for j in range(int(cy - r - 1), int(cy + r + 2)):
            for i in range(int(cx - r - 1), int(cx + r + 2)):
                if 0 <= i < self.w and 0 <= j < self.h and (i - cx) ** 2 + (j - cy) ** 2 <= r * r:
                    self.tiles[j][i] = t

    def keep_rect(self, x, y, w, h):
        for j in range(int(y), int(y + h) + 1):
            for i in range(int(x), int(x + w) + 1):
                self.keep.add((i, j))

    def add(self, p, solid=False):
        (self.flat if p.flat else self.props).append(p)
        if solid:
            self.solid.add((int(p.x), int(p.y - 0.01)))
        self.occ.add((int(p.x), int(p.y - 0.01)))
        return p

    def place(self, kind, cx, cy, v=0, solid=True, **kw):
        return self.add(Prop(kind, cx + 0.5, cy + 0.92, v, **kw), solid)

    def tree(self, cx, cy, sub=None):
        sub = sub or self.rng.choice(("oak", "oak", "pine"))
        return self.place(sub, cx, cy, self.rng.randint(0, 5), True)

    def deco(self, kind, cx, cy, solid=False, v=0, **kw):
        return self.place(kind, cx, cy, v, solid, **kw)

    def wall(self, cx, cy, style="stone"):
        self.walls[(cx, cy)] = style
        self.solid.add((cx, cy))
        self.occ.add((cx, cy))

    def wall_rect(self, x, y, w, h, style="stone"):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.wall(i, j, style)

    def torch(self, cx, cy):
        return self.add(Prop("torch", cx + 0.5, cy + 1.05, 0), False)

    def free(self, x, y, grass_only=True):
        if not (0 <= x < self.w and 0 <= y < self.h):
            return False
        for pt in self.portals:
            rx, ry, rw, rh = pt["rect"]
            if rx - 1 <= x <= rx + rw and ry - 1 <= y <= ry + rh:
                return False
        if self.exit_zone:
            rx, ry, rw, rh = self.exit_zone
            if rx - 1 <= x <= rx + rw and ry - 1 <= y <= ry + rh:
                return False
        if abs(x - self.spawn[0]) < 3 and abs(y - self.spawn[1]) < 3:
            return False
        for e in self.enemies:
            if abs(x - e.x) < 1.6 and abs(y - e.y) < 1.6:
                return False
        for n in self.npcs:
            if abs(x - n.x) < 1.6 and abs(y - n.y) < 1.6:
                return False
        if (x, y) in self.occ or (x, y) in self.keep or (x, y) in self.solid:
            return False
        t = self.tiles[y][x]
        return t in ((T_GRASS, T_MUD) if grass_only else (T_GRASS, T_MUD, T_PATH, T_STONE, T_DARK, T_SAND, T_WOOD))

    def scatter(self, n, fn, margin=0):
        k = 0
        for _ in range(n * 12):
            if k >= n:
                break
            x = self.rng.randint(margin, self.w - 1 - margin)
            y = self.rng.randint(margin, self.h - 1 - margin)
            if self.free(x, y):
                fn(x, y)
                k += 1

    def building(self, x, y, w, h, style, accent=None, interior=None, label=None, sign=None, door_col=None):
        im = make_building(w, h, style, accent or C('cf3a3a'), door_col, sign)
        p = Prop("building", x + w / 2.0, y + h, frames=[im], anchor=(im.get_width() // 2, im.get_height()),
                 shadow=(w * T, 8))
        self.add(p)
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.solid.add((i, j))
                self.occ.add((i, j))
        for j in range(y - 1, y + h + 1):
            for i in range(x - 1, x + w + 1):
                self.keep.add((i, j))
        if interior:
            dxc = x + w // 2 + 0.5
            d = Prop("door", dxc, y + h + 0.35, frames=[mk(2, 2)], invisible=True, label=label,
                     use=(lambda name: (lambda game: game.enter_interior(name)))(interior))
            self.add(d)
        if label:
            self.labels.append((x + w / 2.0, y + h - 0.2, label, 0))
        return p

    def add_npc(self, pal, x, y, name, script=None, mark=True):
        n = NPC(pal, x, y, name, script, mark)
        self.npcs.append(n)
        return n

    def spawn_enemy(self, kind, x, y):
        e = Enemy(kind, x, y)
        e.lvl = self
        self.enemies.append(e)
        return e

    def finalize(self):
        # wall sprites
        for (cx, cy), st in self.walls.items():
            cap = (cx, cy - 1) not in self.walls
            im = make_wallblock(st, cap)
            self.add(Prop("wall", cx + 0.5, cy + 1.0, frames=[im], anchor=(8, im.get_height())), False)
        # ground
        self.ground = pygame.Surface((self.w * T, self.h * T))
        self.ground.fill((10, 8, 14))
        rng = random.Random(5)
        self.water = []
        for j in range(self.h):
            for i in range(self.w):
                k = self.tiles[j][i]
                if k == T_WATER:
                    self.water.append((i, j))
                    self.ground.blit(make_tile(T_WATER, 0), (i * T, j * T))
                else:
                    self.ground.blit(make_tile(k, rng.randint(0, 5)), (i * T, j * T))
        for (i, j) in self.water:
            if j > 0 and self.tiles[j - 1][i] != T_WATER:
                pygame.draw.line(self.ground, C('d8f4ee'), (i * T, j * T), (i * T + 15, j * T))
                pygame.draw.line(self.ground, C('7a7a54'), (i * T, j * T - 1), (i * T + 15, j * T - 1))
        self.props.sort(key=lambda p: p.sort_y)

    # ---- queries --------------------------------------------------------------------------
    def tile_at(self, x, y):
        i, j = int(x), int(y)
        if 0 <= i < self.w and 0 <= j < self.h:
            return self.tiles[j][i]
        return T_STONE

    def blocked(self, x, y, r):
        if x - r < 0 or y - r < 0 or x + r > self.w or y + r > self.h:
            return True
        x1 = min(int(x + r), self.w - 1)
        y1 = min(int(y + r), self.h - 1)
        for cy in range(int(y - r), y1 + 1):
            for cx in range(int(x - r), x1 + 1):
                if (cx, cy) in self.solid or self.tiles[cy][cx] == T_WATER:
                    return True
        return False

    def blocked_solid(self, x, y):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return True
        return (int(x), int(y)) in self.solid

    def in_rect(self, r, x, y):
        return r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]

    def needs_met(self):
        for n, msg in self.needs:
            if n == "clear":
                if any((not e.dead) and e.kind not in ("dummy", "spar") for e in self.enemies):
                    return False, msg
            elif n == "boss":
                if not G.flags.get("boss_" + self.id):
                    return False, msg
            elif n.startswith("flag:"):
                if not G.flags.get(n[5:]):
                    return False, msg
        return True, ""

    # ---- update ----------------------------------------------------------------------------
    def update(self, dt, game):
        p = game.player
        for n in self.npcs:
            n.update(dt, p)
        for e in self.enemies:
            e.update(dt, self, game)
        self.enemies = [e for e in self.enemies if not e.dead]
        for a in self.allies:
            a.update(dt, self, game)
        self.allies = [a for a in self.allies if not a.dead]
        for pr in self.projectiles:
            pr.update(dt, self, p)
        self.projectiles = [x for x in self.projectiles if not x.dead]
        for pk in self.pickups:
            pk.update(dt, self, p)
        self.pickups = [x for x in self.pickups if not x.dead]
        self.fx = [f for f in self.fx if f.update(dt)]


class Interior(Level):
    interior = True

    def __init__(self, lid, w, h, name, wall="wood", floor=T_WOOD):
        Level.__init__(self, lid, w, h, name, 12.0, True)
        self.fill(0, 0, w, h, floor)
        for x in range(w):
            self.wall(x, 0, wall)
            self.wall(x, 1, wall)
        for y in range(2, h):
            self.wall(0, y, wall)
            self.wall(w - 1, y, wall)
        for x in range(w):
            if not (w // 2 - 1 <= x <= w // 2):
                self.wall(x, h - 1, wall)
        self.exit_zone = (w // 2 - 1.0, h - 1.1, 2.0, 1.1)
        self.exit_kind = "door"
        self.spawn = (w / 2.0, h - 2.4)
        self.labels.append((w / 2.0, h - 1.0, TT("درب خروج", "Exit"), 0))
        self.keep_rect(w // 2 - 2, h - 4, 4, 4)
        self.tint_fixed = (236, 214, 190)



# ============================================================================
#  ENTITIES: effects, projectiles, pickups, player, enemies, allies
# ============================================================================
FONT = None


def init_fonts():
    global FONT
    FONT = pygame.font.Font(None, 15)


def text(surf, s, x, y, col=(255, 255, 255), shadow=OUT):
    if FONT is None:
        return
    if shadow:
        surf.blit(FONT.render(s, False, shadow), (x + 1, y + 1))
    surf.blit(FONT.render(s, False, col), (x, y))


class Fx:
    def __init__(self, kind, x, y, life=0.3, **kw):
        self.kind, self.x, self.y = kind, x, y
        self.life = self.max = life
        self.__dict__.update(kw)
        if kind in ("spark", "poof"):
            self.parts = []
            for _ in range(kw.get("n", 8)):
                a = random.random() * 6.283
                s = random.uniform(8, 36) if kind == "spark" else random.uniform(4, 16)
                self.parts.append([0.0, 0.0, math.cos(a) * s, math.sin(a) * s * 0.7 - 8])

    @property
    def sort_y(self):
        return self.y * T + (999 if self.kind == "text" else 0)

    def update(self, dt):
        self.life -= dt
        if self.kind in ("spark", "poof"):
            for p in self.parts:
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                p[3] += 50 * dt
        return self.life > 0

    def draw_shadow(self, cv, cx, cy):
        pass

    def draw(self, cv, cx, cy, t):
        gx, gy = self.x * T - cx, self.y * T - cy
        p = 1.0 - self.life / self.max
        if self.kind == "slash":
            r = self.r * T * 0.9
            a0, a1 = self.ang - 1.1, self.ang + 1.1
            n = max(2, int(9 * min(1.0, p * 2.2 + 0.25)))
            pts = [(gx + math.cos(lerp(a0, a1, i / 8.0)) * r, gy - 9 + math.sin(lerp(a0, a1, i / 8.0)) * r * 0.85) for i in range(n)]
            if len(pts) >= 2:
                pygame.draw.lines(cv, self.color, False, pts, 3)
                pygame.draw.lines(cv, (255, 255, 255), False, pts, 1)
        elif self.kind in ("spark", "poof"):
            for q in self.parts:
                col = self.color
                sz = 1 if self.kind == "spark" else (2 if p < 0.5 else 1)
                cv.fill(col, (int(gx + q[0]), int(gy - 8 + q[1]), sz, sz))
        elif self.kind == "text":
            text(cv, self.txt, int(gx - len(self.txt) * 2), int(gy - 26 - p * 14), self.color)
        elif self.kind == "ring":
            rr = self.r * T * (1.0 if self.fill_t else (0.3 + 0.7 * p))
            rect_ = pygame.Rect(int(gx - rr), int(gy - rr * 0.6), int(rr * 2), int(rr * 1.2))
            pygame.draw.ellipse(cv, self.color, rect_, 1)
            if self.fill_t:
                k = p
                inner = pygame.Rect(int(gx - rr * k), int(gy - rr * 0.6 * k), int(rr * 2 * k), int(rr * 1.2 * k))
                if inner.w > 2:
                    pygame.draw.ellipse(cv, self.color, inner, 1)


class Pickup:
    def __init__(self, x, y):
        self.x, self.y, self.t = x, y, random.random() * 6
        self.dead = False

    @property
    def sort_y(self):
        return self.y * T

    def update(self, dt, lvl, player):
        self.t += dt
        if dist(self.x, self.y, player.x, player.y) < 0.75 and not player.dead:
            player.heal(30)
            AUDIO.play("coin")
            lvl.fx.append(Fx("text", self.x, self.y, 0.9, txt="+30", color=(120, 255, 140)))
            self.dead = True

    def draw_shadow(self, cv, cx, cy):
        cv.blit(shadow_surf(8, 3), (self.x * T - 4 - cx, self.y * T - 1 - cy))

    def draw(self, cv, cx, cy, t):
        gx, gy = int(self.x * T - cx), int(self.y * T - cy - 6 - math.sin(self.t * 4) * 2)
        c = C('dc3250')
        for (x, y) in ((-3, -3), (-2, -3), (-3, -2), (-2, -2), (1, -3), (2, -3), (1, -2), (2, -2), (-3, -1), (-2, -1), (-1, -1), (0, -1), (1, -1), (2, -1), (-2, 0), (-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1)):
            cv.fill(c, (gx + x, gy + y, 1, 1))
        cv.fill(C('ffb4c0'), (gx - 2, gy - 3, 1, 1))


class Projectile:
    def __init__(self, x, y, dx, dy, speed, dmg, owner="enemy", kind="arrow", life=2.5):
        self.x, self.y = x, y
        self.vx, self.vy = dx * speed, dy * speed
        self.dmg, self.owner, self.kind, self.life = dmg, owner, kind, life
        self.dead = False
        self.src = None

    @property
    def sort_y(self):
        return self.y * T

    def update(self, dt, lvl, player):
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.life <= 0 or lvl.blocked_solid(self.x, self.y):
            self.dead = True
            return
        if self.owner == "enemy":
            for a in [player] + lvl.allies:
                if not a.dead and dist(self.x, self.y, a.x, a.y) < 0.5:
                    a.hurt(self.dmg, self.x - self.vx * 0.1, self.y - self.vy * 0.1, self.src, 1.5, True)
                    self.dead = True
                    return

    def draw_shadow(self, cv, cx, cy):
        pass

    def draw(self, cv, cx, cy, t):
        gx, gy = self.x * T - cx, self.y * T - cy - 9
        if self.kind == "arrow":
            n = norm(self.vx, self.vy)
            x0, y0, x1, y1 = gx - n[0] * 6, gy - n[1] * 6, gx + n[0] * 3, gy + n[1] * 3
            pygame.draw.line(cv, C('d8c08a'), (x0, y0), (x1, y1), 1)
            cv.fill(C('eef2fa'), (int(x1), int(y1), 2, 2))
            cv.fill(C('cf3a3a'), (int(x0), int(y0), 1, 1))
        else:
            r = 3 + int(math.sin(t * 20))
            pygame.draw.circle(cv, C('9a3adc'), (int(gx), int(gy)), r + 1)
            pygame.draw.circle(cv, C('e8a0ff'), (int(gx), int(gy)), r - 1)
            cv.fill((255, 255, 255), (int(gx), int(gy), 1, 1))


# ---- Player -----------------------------------------------------------------------------------------
class Player(Actor):
    radius = 0.3
    FPS = {"l0": 14, "l1": 14, "l2": 11, "heavy": 8, "dashatk": 14}
    HIT_F = 3

    def __init__(self):
        super().__init__(0, 0)
        self.coins = 0
        self.sword = self.armor = self.shield = self.banner = self.army = 0
        self.lvl = None
        self.recalc()
        self.hp = self.max_hp
        self.reset_state()

    def recalc(self):
        self.max_hp = 100 + 25 * self.armor

    def reset_state(self):
        self.state = "idle"
        self.st = 0.0
        self.atk_kind = "l0"
        self.hit_done = True
        self.combo = 0
        self.combo_win = 0.0
        self.buffer = None
        self.dash_cd = self.parry_cd = self.parry_t = self.inv = 0.0
        self.blocking = False
        self.dash_dir = (0.0, 1.0)
        self.dead = False
        self.kbx = self.kby = 0.0
        self.blink_t, self.glint_t = 3.0, 4.0
        self.run_anim = 0.0

    def to_dict(self):
        return dict(hp=self.hp, coins=self.coins, sword=self.sword, armor=self.armor,
                    shield=self.shield, banner=self.banner, army=self.army)

    def from_dict(self, d):
        self.coins = d.get("coins", 0)
        self.sword = d.get("sword", 0)
        self.armor = d.get("armor", 0)
        self.shield = d.get("shield", 0)
        self.banner = d.get("banner", 0)
        self.army = d.get("army", 0)
        self.recalc()
        self.hp = clamp(d.get("hp", self.max_hp), 1, self.max_hp)
        self.reset_state()

    def army_cap(self):
        return 3 + self.banner

    def heal(self, n):
        self.hp = min(self.max_hp, self.hp + n)

    def busy(self):
        return self.state in ("attack", "dash")

    def aim_assist(self):
        best, bd = None, 2.8
        for e in self.lvl.enemies:
            if e.dead:
                continue
            d = dist(self.x, self.y, e.x, e.y)
            if d < bd:
                n = norm(e.x - self.x, e.y - self.y)
                if n[0] * self.face[0] + n[1] * self.face[1] > -0.25 or d < 1.6:
                    best, bd = e, d
        if best:
            self.set_face(best.x - self.x, best.y - self.y)

    def start(self, kind):
        self.aim_assist()
        self.state, self.atk_kind = "attack", kind
        self.st, self.hit_done = 0.0, False
        self.combo_win = 0.0
        AUDIO.play("heavy" if kind == "heavy" else "swing")

    def atk_dur(self):
        return 6.0 / self.FPS[self.atk_kind]

    def press_attack(self):
        if self.dead:
            return
        if self.state == "dash":
            self.start("dashatk")
        elif self.state == "attack":
            if self.st / self.atk_dur() > 0.55:
                self.buffer = "light"
        elif self.state in ("idle", "walk"):
            self.combo = (self.combo + 1) % 3 if self.combo_win > 0 else 0
            self.start("l%d" % self.combo)

    def press_heavy(self):
        if self.dead:
            return
        if self.state in ("idle", "walk"):
            self.start("heavy")
        elif self.state == "attack" and self.st / self.atk_dur() > 0.55:
            self.buffer = "heavy"

    def press_dash(self, move_vec):
        if self.dead or self.dash_cd > 0 or self.state == "dash":
            return
        if self.state == "attack" and self.st / self.atk_dur() < 0.6:
            return
        v = move_vec if (abs(move_vec[0]) + abs(move_vec[1])) > 0.01 else self.face
        self.dash_dir = norm(*v)
        self.set_face(*self.dash_dir)
        self.state, self.st = "dash", 0.0
        self.dash_cd = 0.75
        self.inv = max(self.inv, 0.28)
        AUDIO.play("dash")

    def press_parry(self):
        if self.dead or self.parry_cd > 0 or self.busy():
            return
        self.parry_t = 0.17 + 0.03 * self.shield
        self.parry_cd = 0.6
        AUDIO.play("click")

    def apply_hit(self):
        lvl = self.lvl
        k = self.atk_kind
        base = (10 + 3 * self.sword)
        mult = {"l0": 1.0, "l1": 1.0, "l2": 1.7, "heavy": 2.4, "dashatk": 1.9}[k]
        reach = {"heavy": 1.9, "dashatk": 2.0}.get(k, 1.55)
        arc = -0.05 if k == "heavy" else 0.2
        hit = False
        for e in list(lvl.enemies):
            if e.dead:
                continue
            d = dist(self.x, self.y, e.x, e.y)
            if d <= reach + e.radius:
                n = norm(e.x - self.x, e.y - self.y)
                if n[0] * self.face[0] + n[1] * self.face[1] >= arc or d < 0.7:
                    dmg = base * mult * random.uniform(0.92, 1.08)
                    kb = {"l2": 4.5, "heavy": 6.0, "dashatk": 5.0}.get(k, 2.5)
                    e.take_damage(dmg, self.x, self.y, kb, k in ("heavy", "dashatk"))
                    hit = True
        ang = math.atan2(self.face[1], self.face[0])
        col = (255, 235, 170) if k in ("l2", "heavy") else (225, 235, 255)
        lvl.fx.append(Fx("slash", self.x, self.y, 0.18, ang=ang, r=reach, color=col))
        if hit:
            AUDIO.play("heavy" if k in ("heavy", "l2") else "hit")
            G.hitstop = 0.06 if k in ("heavy", "l2") else 0.035
            G.shake = 0.2 if k in ("heavy", "l2") else 0.1
            if k == "l2":
                lvl.stats["combo"] += 1
        if k == "heavy":
            G.shake = max(G.shake, 0.18)

    def hurt(self, dmg, sx, sy, attacker=None, kb=2.0, can_parry=True):
        if self.dead or self.inv > 0:
            return False
        lvl = self.lvl
        toward = norm(sx - self.x, sy - self.y)
        facing = self.face[0] * toward[0] + self.face[1] * toward[1] > -0.15
        if can_parry and self.parry_t > 0 and facing:
            if attacker is not None and hasattr(attacker, "stun_for"):
                attacker.stun_for(1.5)
            lvl.stats["parry"] += 1
            self.inv = 0.35
            self.parry_t = 0
            lvl.fx.append(Fx("spark", self.x + toward[0] * 0.6, self.y + toward[1] * 0.6, 0.35, color=(255, 220, 120), n=12))
            lvl.fx.append(Fx("text", self.x, self.y, 1.0, txt="PARRY", color=(255, 230, 120)))
            AUDIO.play("parry")
            G.hitstop = 0.09
            G.shake = 0.2
            self.heal(4)
            return False
        if dmg <= 0:
            return False
        blocked = self.blocking and facing and self.state in ("idle", "walk")
        if blocked:
            dmg *= max(0.15, 0.42 - 0.05 * self.shield)
            kb *= 0.4
            AUDIO.play("block")
            lvl.fx.append(Fx("spark", self.x + toward[0] * 0.5, self.y + toward[1] * 0.5, 0.25, color=(230, 230, 250), n=6))
        dmg *= max(0.3, 1.0 - 0.07 * self.armor) * diff()["dmg"]
        self.hp -= dmg
        self.flash = 0.15
        self.inv = 0.25 if blocked else 0.55
        self.kbx, self.kby = -toward[0] * kb, -toward[1] * kb
        if not blocked:
            AUDIO.play("hurt")
            G.shake = 0.25
            if self.state == "attack" and self.atk_kind != "heavy":
                self.state, self.buffer = "idle", None
        lvl.fx.append(Fx("text", self.x, self.y, 0.8, txt=str(int(dmg)), color=(255, 100, 100)))
        if self.hp <= 0:
            self.hp, self.dead = 0, True
            AUDIO.play("die")
        return True

    def update(self, dt, lvl, keys):
        self.lvl = lvl
        self.anim += dt
        self.flash = max(0, self.flash - dt)
        self.inv = max(0, self.inv - dt)
        self.parry_t = max(0, self.parry_t - dt)
        self.parry_cd = max(0, self.parry_cd - dt)
        self.dash_cd = max(0, self.dash_cd - dt)
        self.combo_win = max(0, self.combo_win - dt)
        self.blink_t -= dt
        if self.blink_t < -0.14:
            self.blink_t = random.uniform(2.5, 5)
        self.glint_t -= dt
        if self.glint_t < -0.5:
            self.glint_t = random.uniform(4, 8)
        if self.dead:
            return
        mv = self.move_vec(keys)
        tc = G.touch if (G and getattr(G, "touch", None) and G.touch.enabled) else None
        if tc is not None:
            tv = tc.move_vec()
            if tv != (0.0, 0.0):
                mv = tv
        self.blocking = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_l] or (tc is not None and tc.block_held)) and not self.busy()
        self.moving = False
        if self.state == "attack":
            self.st += dt
            p = self.st / self.atk_dur()
            sp = 6.0 if self.atk_kind == "dashatk" else (1.8 if p < 0.5 else 0.0)
            self.move(lvl, self.face[0] * sp * dt, self.face[1] * sp * dt)
            if not self.hit_done and int(self.st * self.FPS[self.atk_kind]) >= self.HIT_F:
                self.hit_done = True
                self.apply_hit()
            if p >= 1.0:
                self.state = "idle"
                self.combo_win = 0.55 if self.atk_kind.startswith("l") else 0.0
                b, self.buffer = self.buffer, None
                if b == "light":
                    self.press_attack()
                elif b == "heavy":
                    self.press_heavy()
        elif self.state == "dash":
            self.st += dt
            self.move(lvl, self.dash_dir[0] * 9.5 * dt, self.dash_dir[1] * 9.5 * dt)
            self.run_anim += dt * 16
            if random.random() < 0.6:
                lvl.fx.append(Fx("poof", self.x, self.y, 0.25, color=(230, 215, 185), n=2))
            if self.st >= 0.2:
                self.state = "idle"
        else:
            spd = 3.6 * (0.5 if self.blocking else 1.0)
            if lvl.tile_at(self.x, self.y) == T_MUD:
                spd *= 0.72
            if abs(mv[0]) + abs(mv[1]) > 0.01:
                self.moving = True
                if not self.blocking:
                    self.set_face(*mv)
                else:
                    pass
                self.move(lvl, mv[0] * spd * dt, mv[1] * spd * dt)
                self.walk += dt * 9
                self.state = "walk"
            else:
                self.state = "idle"
        self.decay_kb(lvl, dt)

    @staticmethod
    def move_vec(keys):
        sx = (1 if (keys[pygame.K_d] or keys[pygame.K_RIGHT]) else 0) - (1 if (keys[pygame.K_a] or keys[pygame.K_LEFT]) else 0)
        sy = (1 if (keys[pygame.K_s] or keys[pygame.K_DOWN]) else 0) - (1 if (keys[pygame.K_w] or keys[pygame.K_UP]) else 0)
        if sx == 0 and sy == 0:
            return (0.0, 0.0)
        return norm(sx, sy)

    def sprite(self, t):
        blink, glint = self.blink_t < 0, self.glint_t < 0
        if self.state == "attack":
            return knight_sprite(self.dir, "attack", min(5, int(self.st * self.FPS[self.atk_kind])))
        if self.blocking or self.parry_t > 0:
            return knight_sprite(self.dir, "block", int(t * 3) % 2, blink=blink)
        if self.state == "dash":
            return knight_sprite(self.dir, "walk", int(self.run_anim) % 8, run=True)
        if self.moving:
            return knight_sprite(self.dir, "walk", int(self.walk) % 8)
        return knight_sprite(self.dir, "idle", int(t * 2.2) % 4, blink=blink, glint=glint)

    def draw_shadow(self, cv, cx, cy):
        cv.blit(shadow_surf(18, 6, 85), (self.x * T - 9 - cx, self.y * T - 3 - cy))

    def draw(self, cv, cx, cy, t):
        if self.inv > 0.3 and int(t * 24) % 2 == 0 and self.flash > 0:
            return
        img = self.sprite(t)
        if self.flash > 0:
            img = img.copy()
            img.fill((90, 90, 90, 0), special_flags=pygame.BLEND_RGB_ADD)
        ax = 22 if self.dir == "right" else 23
        cv.blit(img, (int(self.x * T) - ax - cx, int(self.y * T) - 49 - cy))


# ---- Enemies ---------------------------------------------------------------------------------------------
ENEMY = {
    "soldier": dict(name=TT("سرباز", "Soldier"), hp=42, spd=1.8, dmg=9, moves=["slash"], aggro=7, coins=(4, 8)),
    "archer": dict(name=TT("کماندار", "Archer"), hp=28, spd=1.6, dmg=8, moves=["shoot"], aggro=10, coins=(5, 9), keep=5.0),
    "shield": dict(name=TT("سپردار", "Shieldman"), hp=78, spd=1.15, dmg=11, moves=["slash"], aggro=7, coins=(8, 14), block=True),
    "wolf": dict(name=TT("گرگ", "Wolf"), hp=30, spd=2.9, dmg=8, moves=["bite"], aggro=8, coins=(3, 6), sprite="wolf"),
    "beast": dict(name=TT("غول باتلاق", "Swamp Beast"), hp=380, spd=1.3, dmg=16, moves=["slash", "slam", "charge"], aggro=18,
                  coins=(120, 150), sprite="beast", boss=True, radius=0.7),
    "warden": dict(name=TT("نگهبان پل — گور", "Bridge Warden Gor"), hp=460, spd=1.5, dmg=17, moves=["slash", "slam", "charge"], aggro=18,
                   coins=(140, 170), boss=True, radius=0.55),
    "captain": dict(name=TT("سردار گاران", "Captain Garan"), hp=450, spd=1.8, dmg=15, moves=["slash", "slash", "charge", "slam"], aggro=18,
                    coins=(150, 190), boss=True, radius=0.5),
    "jailer": dict(name=TT("زندانبان سیاه", "The Black Jailer"), hp=520, spd=1.5, dmg=18, moves=["slash", "slam", "charge", "summon"], aggro=18,
                   coins=(160, 200), boss=True, radius=0.5),
    "minister": dict(name=TT("وزیر شاپور", "Minister Shapur"), hp=420, spd=1.7, dmg=13, moves=["orbs", "orbs", "slash", "slam"], aggro=18,
                     coins=(170, 210), boss=True, radius=0.4, keep=3.2),
    "vorkan": dict(name=TT("ورکان", "Vorkan"), hp=1100, spd=1.9, dmg=18, moves=["slash", "slam", "charge", "orbs", "summon"], aggro=24,
                   coins=(300, 300), boss=True, radius=0.6),
    "dummy": dict(name=TT("آدمک", "Dummy"), hp=99999, spd=0, dmg=0, moves=[], aggro=0, coins=(0, 0), sprite="post"),
    "spar": dict(name=TT("آدمک ضربه‌زن", "Sparring Post"), hp=99999, spd=0, dmg=0, moves=["smash"], aggro=6, coins=(0, 0), sprite="post"),
}
MOVES = {
    "slash": dict(wind=0.45, rec=0.6, rng=1.35),
    "bite": dict(wind=0.32, rec=0.85, rng=3.2),
    "shoot": dict(wind=0.65, rec=0.95, rng=9.0),
    "slam": dict(wind=0.95, rec=1.0, rng=3.4),
    "charge": dict(wind=0.65, rec=0.9, rng=10.0, min=3.0),
    "orbs": dict(wind=0.75, rec=1.0, rng=10.0, min=2.5),
    "summon": dict(wind=1.1, rec=1.3, rng=14.0, min=0.0),
    "smash": dict(wind=0.9, rec=1.3, rng=2.4),
}
_wolf_fr = None
_beast_fr = None


class Enemy(Actor):
    def __init__(self, kind, x, y):
        super().__init__(x, y)
        self.kind = kind
        self.spec = ENEMY[kind]
        self.hp = self.max_hp = max(1, int(self.spec["hp"] * (diff()["hp"] if self.spec["hp"] < 9000 else 1)))
        self.radius = self.spec.get("radius", 0.3)
        self.boss = self.spec.get("boss", False)
        self.state, self.st, self.cool = "idle", 0.0, random.uniform(0.3, 1.0)
        self.alert = False
        self.stun = 0.0
        self.swing = 0.0
        self.move_name = None
        self.cdir = (0.0, 1.0)
        self.hit_done = False
        self.enraged = False
        self.lvl = None
        self.dir = "down"

    def stun_for(self, t):
        if self.kind in ("dummy",):
            return
        self.stun = t
        self.state, self.cool = "idle", 0.5
        self.lvl.fx.append(Fx("text", self.x, self.y, 1.0, txt="STUN", color=(150, 220, 255)))

    def targets(self, player):
        return [player] + self.lvl.allies

    def pick_target(self, player):
        best, bd = None, 1e9
        for c in self.targets(player):
            if c.dead:
                continue
            d = dist(self.x, self.y, c.x, c.y)
            if d < bd:
                best, bd = c, d
        if best is None:
            return None, 0
        if not self.alert:
            if bd <= self.spec["aggro"]:
                self.alert = True
            else:
                return None, bd
        return best, bd

    def take_damage(self, dmg, sx, sy, kb=2.0, heavy=False):
        if self.dead:
            return False
        lvl = self.lvl
        d = norm(sx - self.x, sy - self.y)
        if self.kind in ("dummy", "spar"):
            self.flash = 0.15
            lvl.stats["dummy"] += 1
            self.kbx, self.kby = -d[0] * kb * 0.2, -d[1] * kb * 0.2
            lvl.fx.append(Fx("text", self.x, self.y, 0.7, txt=str(int(dmg)), color=(255, 255, 255)))
            return True
        if self.spec.get("block") and self.state in ("idle", "rec") and not heavy and self.stun <= 0:
            if self.face[0] * d[0] + self.face[1] * d[1] > 0.3:
                dmg *= 0.2
                kb *= 0.3
                AUDIO.play("block")
                lvl.fx.append(Fx("spark", self.x + d[0] * 0.5, self.y + d[1] * 0.5, 0.25, color=(230, 230, 240), n=7))
        self.hp -= dmg
        self.flash = 0.12
        self.alert = True
        res = 0.75 if self.boss else 0.0
        self.kbx, self.kby = -d[0] * kb * (1 - res), -d[1] * kb * (1 - res)
        lvl.fx.append(Fx("text", self.x, self.y, 0.8, txt=str(int(dmg)), color=(255, 232, 150)))
        if not self.boss and self.state == "wind" and (heavy or dmg >= 12):
            self.state, self.cool = "idle", 0.6
        if self.boss and not self.enraged and self.hp < self.max_hp * 0.5:
            self.enraged = True
            lvl.fx.append(Fx("text", self.x, self.y, 1.6, txt="RAGE!", color=(255, 80, 60)))
            G.shake = 0.3
            G.toast(TT("باس خشمگین شد!", "The boss is enraged!"))
        if self.hp <= 0:
            self.die()
        return True

    def die(self):
        self.dead = True
        lvl = self.lvl
        c = int(random.randint(*self.spec["coins"]) * diff()["coins"])
        if c:
            G.player.coins += c
            AUDIO.play("coin")
            lvl.fx.append(Fx("text", self.x, self.y - 0.4, 1.2, txt="+%d" % c, color=(255, 214, 90)))
        lvl.fx.append(Fx("poof", self.x, self.y, 0.5, color=(220, 210, 200), n=14))
        AUDIO.play("die")
        if not self.boss and random.random() < 0.22:
            lvl.pickups.append(Pickup(self.x, self.y))
        if self.boss:
            G.shake = 0.5
            G.boss_dead(lvl, self)

    def choose_move(self, d):
        ok = []
        for m in self.spec["moves"]:
            mv = MOVES[m]
            if mv.get("min", 0) <= d <= mv["rng"]:
                if m == "summon" and len(self.lvl.enemies) > 6:
                    continue
                ok.append(m)
        return random.choice(ok) if ok else None

    def begin(self, m, tg):
        mv = MOVES[m]
        self.move_name, self.state = m, "wind"
        self.st = mv["wind"] / (1.25 if self.enraged else 1.0)
        self.hit_done = False
        self.cdir = norm(tg.x - self.x, tg.y - self.y)
        self.set_face(*self.cdir)
        if m == "slam":
            self.lvl.fx.append(Fx("ring", self.x, self.y, self.st, r=2.5, color=(255, 70, 60), fill_t=True))
        elif m == "charge":
            self.lvl.fx.append(Fx("ring", self.x + self.cdir[0] * 2, self.y + self.cdir[1] * 2, self.st, r=1.0, color=(255, 120, 60), fill_t=True))

    def dmg(self, mult=1.0):
        return self.spec["dmg"] * mult * diff()["dmg"] * (1.2 if self.enraged else 1.0)

    def melee_hit(self, reach, arc=0.1, can_parry=True, dmg_mult=1.0, kb=3.0):
        for tg in self.targets(G.player):
            if tg.dead:
                continue
            d = dist(self.x, self.y, tg.x, tg.y)
            if d <= reach + tg.radius:
                n = norm(tg.x - self.x, tg.y - self.y)
                if n[0] * self.face[0] + n[1] * self.face[1] >= arc or d < 0.6:
                    tg.hurt(self.dmg(dmg_mult), self.x, self.y, self, kb, can_parry)

    def strike(self, tg):
        m, lvl = self.move_name, self.lvl
        self.state, self.st = "rec", MOVES[m]["rec"]
        if m == "slash":
            self.swing = 0.22
            AUDIO.play("swing")
            self.melee_hit(MOVES["slash"]["rng"] + (0.4 if self.boss else 0.0))
        elif m == "smash":
            self.swing = 0.25
            AUDIO.play("swing")
            self.melee_hit(MOVES["smash"]["rng"], -1.0)
        elif m == "bite":
            self.state, self.st = "lunge", 0.28
        elif m == "charge":
            self.state, self.st = "charge", 0.6
        elif m == "shoot":
            d = norm(tg.x - self.x, tg.y - self.y)
            pr = Projectile(self.x + d[0] * 0.4, self.y + d[1] * 0.4, d[0], d[1], 8.0, self.dmg(), "enemy", "arrow")
            pr.src = self
            lvl.projectiles.append(pr)
            AUDIO.play("bow")
            self.swing = 0.2
        elif m == "slam":
            G.shake = 0.25
            AUDIO.play("heavy")
            lvl.fx.append(Fx("ring", self.x, self.y, 0.35, r=2.6, color=(255, 200, 120), fill_t=False))
            for t2 in self.targets(G.player):
                if not t2.dead and dist(self.x, self.y, t2.x, t2.y) < 2.6 + t2.radius:
                    t2.hurt(self.dmg(1.3), self.x, self.y, self, 5.0, False)
        elif m == "orbs":
            n = 5 if self.enraged else 3
            base = math.atan2(tg.y - self.y, tg.x - self.x)
            for i in range(n):
                a = base + (i - (n - 1) / 2.0) * 0.32
                pr = Projectile(self.x, self.y, math.cos(a), math.sin(a), 5.0, self.dmg(), "enemy", "orb", 4.0)
                pr.src = self
                lvl.projectiles.append(pr)
            AUDIO.play("bow")
        elif m == "summon":
            for i in range(2):
                a = random.random() * 6.28
                px_, py_ = self.x + math.cos(a) * 2.2, self.y + math.sin(a) * 2.2
                if not lvl.blocked(px_, py_, 0.3):
                    e = lvl.spawn_enemy("soldier", px_, py_)
                    e.alert = True
                    lvl.fx.append(Fx("poof", px_, py_, 0.5, color=(170, 80, 220), n=12))
            AUDIO.play("heavy")

    def update(self, dt, lvl, game):
        self.lvl = lvl
        self.anim += dt
        self.flash = max(0, self.flash - dt)
        self.swing = max(0, self.swing - dt)
        self.decay_kb(lvl, dt)
        if self.kind == "dummy":
            return
        if self.stun > 0:
            self.stun -= dt
            self.moving = False
            return
        player = game.player
        tg, d = self.pick_target(player)
        if tg is None:
            self.moving = False
            return
        spd = self.spec["spd"] * (1.3 if self.enraged else 1.0) * diff()["spd"]
        self.moving = False
        st = self.state
        if st == "idle":
            if self.kind != "spar":
                self.set_face(tg.x - self.x, tg.y - self.y)
            self.cool -= dt
            keep = self.spec.get("keep")
            mx = my = 0.0
            n = norm(tg.x - self.x, tg.y - self.y)
            if keep:
                if d < keep - 1.0:
                    mx, my = -n[0], -n[1]
                elif d > keep + 1.5:
                    mx, my = n
            elif d > 1.0 and spd > 0:
                mx, my = n
            for o in lvl.enemies:
                if o is not self and not o.dead:
                    od = dist(self.x, self.y, o.x, o.y)
                    if 0.01 < od < 0.8:
                        mx += (self.x - o.x) / od * 0.7
                        my += (self.y - o.y) / od * 0.7
            if mx or my:
                mx, my = norm(mx, my)
                self.move(lvl, mx * spd * dt, my * spd * dt)
                self.walk += dt * 9
                self.moving = True
            if self.cool <= 0:
                m = self.choose_move(d)
                if m:
                    self.begin(m, tg)
        elif st == "wind":
            self.st -= dt
            if self.move_name in ("shoot", "orbs"):
                self.set_face(tg.x - self.x, tg.y - self.y)
            if self.st <= 0:
                self.strike(tg)
        elif st == "lunge" or st == "charge":
            self.st -= dt
            sp2 = (8.5 if st == "charge" else 7.5) * diff()["spd"]
            self.move(lvl, self.cdir[0] * sp2 * dt, self.cdir[1] * sp2 * dt)
            self.moving = True
            self.walk += dt * 14
            if not self.hit_done:
                for t2 in self.targets(player):
                    if not t2.dead and dist(self.x, self.y, t2.x, t2.y) < 0.8 + self.radius:
                        self.hit_done = True
                        t2.hurt(self.dmg(1.4 if st == "charge" else 1.0), self.x, self.y, self, 4.0, st != "charge")
                        break
            if self.st <= 0:
                self.state, self.st = "rec", MOVES[self.move_name]["rec"]
        elif st == "rec":
            self.st -= dt
            if self.st <= 0:
                self.state = "idle"
                self.cool = random.uniform(0.3, 0.9) * (0.55 if self.enraged else 1.0)

    # ---- drawing -----------------------------------------------------------------------------------
    def draw_shadow(self, cv, cx, cy):
        w = 26 if self.boss else 14
        cv.blit(shadow_surf(w, max(5, w // 3)), (self.x * T - w // 2 - cx, self.y * T - 3 - cy))

    def draw(self, cv, cx, cy, t):
        global _wolf_fr, _beast_fr
        gx, gy = int(self.x * T) - cx, int(self.y * T) - cy
        if gx < -60 or gx > W + 60 or gy < -20 or gy > H + 80:
            return
        sp = self.spec.get("sprite")
        winding = self.state == "wind"
        img, anc = None, (0, 0)
        if sp == "wolf":
            if _wolf_fr is None:
                _wolf_fr = make_wolf_frames()
            img = _wolf_fr[int(self.walk * 1.2) % 4 if self.moving else 0]
            if self.face[0] > 0.1:
                img = pygame.transform.flip(img, True, False)
            anc = (img.get_width() // 2, img.get_height() - 1)
        elif sp == "beast":
            if _beast_fr is None:
                _beast_fr = make_beast_frames()
            img = _beast_fr[int(t * 3) % 4]
            anc = (img.get_width() // 2, img.get_height() - 2)
        elif sp == "post":
            img = get_sprite("dummy")[0][0]
            anc = (img.get_width() // 2, img.get_height())
            if self.kind == "spar" and (winding or self.swing > 0):
                col = C('ff6a5a') if winding else C('ffffff')
                pygame.draw.line(cv, col, (gx - 12, gy - 24), (gx + 12, gy - 24 + (4 if winding else 0)), 2)
        else:
            fr = int(self.walk * 0.9) % 4 if self.moving else -1
            kind = self.kind
            img = enemy_frame(kind, self.dir, fr, raised=winding)
            anc = (img.get_width() // 2, img.get_height() - 2)
        if self.flash > 0 and img is not None:
            img = img.copy()
            img.fill((110, 110, 110, 0), special_flags=pygame.BLEND_RGB_ADD)
        if img is not None:
            cv.blit(img, (gx - anc[0], gy - anc[1]))
        if winding and self.kind not in ("dummy",):
            text(cv, "!", gx - 2, gy - anc[1] - 12, C('ff4a3a'))
        if self.stun > 0:
            for i in range(3):
                a = t * 6 + i * 2.1
                cv.fill(C('ffe878'), (int(gx + math.cos(a) * 7), int(gy - anc[1] - 3 + math.sin(a) * 2), 2, 2))
        if self.kind not in ("dummy", "spar") and self.hp < self.max_hp and not self.boss:
            w_ = 14
            cv.fill(OUT, (gx - w_ // 2 - 1, gy - anc[1] - 6, w_ + 2, 4))
            cv.fill(C('cf3a3a'), (gx - w_ // 2, gy - anc[1] - 5, int(w_ * self.hp / self.max_hp), 2))


class Ally(Actor):
    radius = 0.3

    def __init__(self, x, y, idx, player):
        super().__init__(x, y)
        self.idx = idx
        self.max_hp = self.hp = 50 + 12 * player.banner
        self.dmg = 8 + 2 * player.banner
        self.cd = random.random()
        self.swing = 0.0

    def hurt(self, dmg, sx, sy, attacker=None, kb=2.0, can_parry=True):
        if self.dead:
            return False
        self.hp -= dmg
        self.flash = 0.12
        n = norm(sx - self.x, sy - self.y)
        self.kbx, self.kby = -n[0] * kb, -n[1] * kb
        if self.hp <= 0:
            self.dead = True
            G.player.army = max(0, G.player.army - 1)
            G.player.lvl.fx.append(Fx("poof", self.x, self.y, 0.5, color=(200, 200, 210), n=10))
            G.toast(TT("یکی از سربازانت سقوط کرد!", "One of your soldiers has fallen!"))
        return True

    def update(self, dt, lvl, game):
        self.anim += dt
        self.flash = max(0, self.flash - dt)
        self.swing = max(0, self.swing - dt)
        self.cd -= dt
        self.decay_kb(lvl, dt)
        p = game.player
        reach = 12.0 if game.army_mode == "charge" else 3.8
        tgt, bd = None, reach
        for e in lvl.enemies:
            if e.dead or e.kind in ("dummy", "spar"):
                continue
            d = dist(self.x, self.y, e.x, e.y)
            if d < bd:
                tgt, bd = e, d
        self.moving = False
        if tgt:
            n = norm(tgt.x - self.x, tgt.y - self.y)
            self.set_face(*n)
            if bd > 1.1:
                self.move(lvl, n[0] * 2.7 * dt, n[1] * 2.7 * dt)
                self.walk += dt * 10
                self.moving = True
            elif self.cd <= 0:
                self.cd = 0.95
                self.swing = 0.25
                AUDIO.play("swing")
                tgt.take_damage(self.dmg, self.x, self.y, 1.5)
        else:
            a = (self.idx + 1) * 2.4 + math.pi
            tx, ty = p.x + math.cos(a) * 1.9, p.y + math.sin(a) * 1.9
            d = dist(self.x, self.y, tx, ty)
            if d > 0.5:
                n = norm(tx - self.x, ty - self.y)
                sp = 2.6 if d < 5 else 4.5
                self.move(lvl, n[0] * sp * dt, n[1] * sp * dt)
                self.set_face(*n)
                self.walk += dt * 10
                self.moving = True
            if d > 9:
                self.x, self.y = p.x, p.y

    def draw(self, cv, cx, cy, t):
        gx, gy = int(self.x * T) - cx, int(self.y * T) - cy
        fr = int(self.walk * 0.9) % 4 if self.moving else -1
        img = enemy_frame("ally", self.dir, fr, raised=self.swing > 0.1)
        if self.flash > 0:
            img = img.copy()
            img.fill((110, 110, 110, 0), special_flags=pygame.BLEND_RGB_ADD)
        cv.blit(img, (gx - 9, gy - 25))



# ============================================================================
#  STORY TEXTS (Persian / English) and level builders
# ============================================================================
ARIAN = TT("آریان", "Arian")
LIANA = TT("لیانا", "Liana")
BAHRAM = TT("سردار بهرام", "Commander Bahram")
RUSTAM = TT("آهنگر رستم", "Blacksmith Rustam")
SOHRAB = TT("مربی سهراب", "Trainer Sohrab")
PEYMAN = TT("گروهبان پیمان", "Sergeant Peyman")
LIBR = TT("کتابدار پیر", "Old Librarian")
AZAR = TT("درمانگر آذر", "Healer Azar")
GUARD = TT("نگهبان", "Guard")
GARAN = TT("سردار گاران", "Captain Garan")
SHAPUR = TT("وزیر شاپور", "Minister Shapur")
VORKAN = TT("ورکان", "Vorkan")
GOR = TT("گور، نگهبان پل", "Gor the Warden")
SEER = TT("پیشگو ماهان", "Seer Mahan")
HERMIT = TT("زاهد پرویز", "Hermit Parviz")
WOUNDED = TT("سرباز زخمی", "Wounded Soldier")

INTRO_LINES = [
    TT("در سرزمین آرالان، روزگاری تیغه‌ای بود که تاریکی را از مرزهای پادشاهی دور نگه می‌داشت.",
       "In the land of Aralan there was once a blade that kept the darkness from the borders of the kingdom."),
    TT("اما شبی، ورکان، فرمانروای سایه‌ها، از دل کوه‌ها برخاست...", "But one night Vorkan, lord of shadows, rose from the heart of the mountains..."),
    TT("و لیانا، شاهدخت سرزمین، را به دژ خاکستری برد.", "and carried Princess Liana off to the Gray Fortress."),
    TT("تنها یک شوالیه مانده است: آریان. تیغه‌ای در دست و دلی که تسلیم نمی‌شود.",
       "Only one knight remains: Arian. A blade in his hand, a heart that will not yield."),
    TT("راهی بس دراز در پیش است: از جنگل و باتلاق، از پل استخوان‌ها و زندان‌های تاریک، تا سالن تخت ورکان.",
       "A long road lies ahead: through forest and swamp, across the Bridge of Bones and the dark dungeons, to Vorkan's throne."),
]
CHAPTERS = [
    dict(id="village", title=TT("دهکده‌ی آرالان", "Aralan Village"),
         text=TT("دود از بام‌ها برمی‌خیزد و دهکده در سکوتی سنگین فرو رفته است. پیش از آنکه راهی شوی، با سردار بهرام سخن بگو و نیرو بگیر.",
                 "Smoke rises from the rooftops and the village sinks into a heavy silence. Before you leave, speak with Commander Bahram and gather your strength.")),
    dict(id="forest", title=TT("جنگل سایه‌ها", "Forest of Shadows"),
         text=TT("درختان کهن راه را بر آفتاب بسته‌اند. گرگ‌ها و سربازان ورکان در تاریکی کمین کرده‌اند.",
                 "Ancient trees shut out the sun. Vorkan's wolves and soldiers lie in ambush in the dark.")),
    dict(id="swamp", title=TT("باتلاق سیاه", "The Black Swamp"),
         text=TT("مه، بوی گندیدگی و صدای پای چیزی بزرگ. ردپای ورکان بر گل‌ولای مانده است.",
                 "Mist, the stench of rot and the footsteps of something huge. Vorkan's tracks are pressed into the mud.")),
    dict(id="bridge", title=TT("پل استخوان‌ها", "The Bridge of Bones"),
         text=TT("رودی خروشان گذرگاه کوهستان را می‌شکافد و تنها یک پل سنگی آن را می‌پیوندد؛ پلی که نگهبانی غول‌پیکر دارد.",
                 "A raging river cuts the mountain pass, joined only by an old stone bridge, and a giant guards it.")),
    dict(id="fort", title=TT("دروازه‌ی دژ خاکستری", "Gate of the Gray Fortress"),
         text=TT("دیوارهای بلند و پرچم‌های سیاه. این‌جا خانه‌ی ترس است؛ و جایی که لیانا در بند است.",
                 "High walls and black banners. This is the house of fear, and the place where Liana is held captive.")),
    dict(id="hall", title=TT("تالارهای سنگی", "The Stone Halls"),
         text=TT("مشعل‌ها می‌سوزند و سایه‌ها زمزمه می‌کنند. در این تالارها، حقیقتی پنهان است.",
                 "Torches burn and shadows whisper. A truth lies hidden in these halls.")),
    dict(id="dungeon", title=TT("زندان‌های تاریک", "The Dark Dungeons"),
         text=TT("پله‌ها پایین می‌روند، به جایی که دژ زندانیانش را فراموش می‌کند. شاید کسی آن پایین، راز ورکان را بداند.",
                 "The stairs lead down to where the fortress forgets its prisoners. Perhaps someone down there knows Vorkan's secret.")),
    dict(id="tower", title=TT("برج خیانت", "Tower of Treason"),
         text=TT("هر پله راز تازه‌ای دارد. کسی از دربار خودمان دروازه را به روی دشمن گشوده است.",
                 "Every stair holds a new secret. Someone from our own court opened the gate to the enemy.")),
    dict(id="final", title=TT("نبرد پایانی", "The Final Battle"),
         text=TT("سالن تخت تاریکی. همه‌چیز به این یک نبرد ختم می‌شود: تیغه‌ی آرالان در برابر ورکان.",
                 "The throne hall of darkness. Everything ends in this one battle: the Blade of Aralan against Vorkan.")),
]
ENDING_LINES = [
    TT("ورکان فرو افتاد و بلور سیاه در سکوت خرد شد.", "Vorkan fell, and the black crystal shattered in silence."),
    TT("آریان زنجیرهای لیانا را شکست و او را به آغوش آرالان بازگرداند.", "Arian broke Liana's chains and carried her home to Aralan."),
    TT("وزیر خائن به دست عدالت سپرده شد و پادشاهی دوباره نفس کشید.", "The traitor minister was given to justice and the kingdom breathed again."),
    TT("پیشگو ماهان، سردار بهرام و همه‌ی سربازان وفادار، در مراسمی ساده به آریان درود فرستادند.",
       "Seer Mahan, Commander Bahram and every loyal soldier saluted Arian in a simple ceremony."),
    TT("و در بهاری که بر خرابه‌ها گل نشست، آریان و لیانا برای همیشه با هم پیمان بستند.",
       "And in the spring when flowers grew over the ruins, Arian and Liana were wed forever."),
    TT("تیغه‌ی آرالان به غلاف رفت... و افسانه‌اش بر زبان‌ها ماند.", "The Blade of Aralan returned to its sheath... and its legend lived on in every tongue."),
]
HINTS = [
    TT("بهرام می‌گوید پس از آهنگری، پادگان و درمانگر، از دروازه‌ی شرقی به جنگل برو.", "Visit the smithy, the barracks and the healer, then take the east gate to the forest."),
    TT("در جنگل، یک اردوگاه مرتد مخفی است که صندوق‌های سکه دارد.", "Deep in the forest hides a bandit camp with chests of coins."),
    TT("باتلاق پر از کماندار است؛ زره‌ی قوی‌تر و ارتش بزرگ‌تر کمک می‌کند.", "The swamp is full of archers. Stronger armor and a bigger army will help."),
    TT("گور، نگهبان پل، فقط به ضربه‌های سنگین و جاخالی کردن اجازه‌ی نزدیک شدن می‌دهد.", "Gor the Warden is slow but brutal. Dodge, then strike."),
    TT("پیش از ورود به دژ، با سرباز زخمی در تالار ورودی صحبت کن.", "Before entering the fortress, speak with the wounded soldier in the entrance hall."),
    TT("سردار گاران زمین را می‌لرزاند؛ سپر را ارتقا بده تا پاری راحت‌تر شود.", "Captain Garan shakes the ground. Upgrade your shield to make parrying easier."),
    TT("در زندان به دنبال پیشگوی دربند باش؛ او از ورکان بیشتر از همه می‌داند.", "Seek the imprisoned seer in the dungeons; he knows Vorkan best."),
    TT("شاپور از دور طلسم می‌فرستد. نزدیک شو و پاری کن.", "Shapur hurls spells from afar. Stay close and parry."),
    TT("همه‌ی سکه‌هایت را خرج کن. نبرد پایانی طولانی است.", "Spend all your coins. The final battle is long."),
]


def make_path(rng, start, end, w, h):
    x, y = start
    pts = []
    for _ in range(900):
        pts.append((x, y))
        dx, dy = end[0] - x, end[1] - y
        if abs(dx) + abs(dy) <= 1:
            break
        if (rng.random() < 0.5 and dx != 0) or dy == 0:
            x += 1 if dx > 0 else -1
        else:
            y += 1 if dy > 0 else -1
        if rng.random() < 0.18:
            x = clamp(x + rng.choice((-1, 1)), 2, w - 3)
            y = clamp(y + rng.choice((-1, 1)), 2, h - 3)
    return pts


def carve(L, pts, tile=T_PATH, r=1):
    for (x, y) in pts:
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if 0 <= x + dx < L.w and 0 <= y + dy < L.h:
                    L.tiles[y + dy][x + dx] = tile
                    L.keep.add((x + dx, y + dy))


def ring_trees(L, kind=None, ring=1, prob=1.0):
    for i in range(L.w):
        for j in range(L.h):
            if (min(i, j, L.w - 1 - i, L.h - 1 - j) < ring) and L.free(i, j) and L.rng.random() < prob:
                L.tree(i, j, kind)


def castle_border(L, style="stone", gap_right=None, torch_every=5):
    for x in range(L.w):
        L.wall(x, 0, style)
        L.wall(x, 1, style)
    for y in range(2, L.h):
        L.wall(0, y, style)
        if not (gap_right and gap_right[0] <= y <= gap_right[1]):
            L.wall(L.w - 1, y, style)
    for x in range(1, L.w - 1):
        L.wall(x, L.h - 1, style)
    for x in range(3, L.w - 2, torch_every):
        L.torch(x, 1)


def dlg(lines, cb=None):
    G.dialog(lines, cb)


# ---- village (chapter 1 and the hub you can return to from any chapter) ---------------------------
def build_village(hub=False):
    L = Level("hub" if hub else "village", 34, 30, TT("دهکده‌ی آرالان", "Aralan Village"), 11.0)
    L.hub = hub
    L.fill(0, 14, 34, 2, T_PATH)
    L.fill(16, 3, 2, 27, T_PATH)
    L.fill(12, 11, 10, 8, T_PATH)
    L.fill(25, 19, 7, 6, T_SAND)
    L.fill(26, 20, 5, 4, T_WATER)
    L.spawn = (16.5, 21.5) if not hub else (29.0, 15.0)
    L.building(5, 5, 4, 3, "stone", C('b05a3a'), "smithy", TT("آهنگری", "Smithy"), "anvil")
    L.building(21, 4, 5, 4, "wood", None, "barracks", TT("پادگان", "Barracks"), "sword")
    L.building(5, 18, 4, 3, "plaster", None, "library", TT("کتابخانه", "Library"), "book")
    tent = L.add(Prop("tent", 25.5, 11.0, 0))
    for (i, j) in ((24, 9), (25, 9), (26, 9), (24, 10), (25, 10), (26, 10)):
        L.solid.add((i, j))
        L.occ.add((i, j))
    L.keep_rect(23, 8, 5, 5)
    L.add(Prop("door", 25.5, 11.5, frames=[mk(2, 2)], invisible=True, label=TT("خیمه‌ی درمانگر", "Healer's Tent"),
               use=lambda game: game.enter_interior("tent")))
    L.labels.append((25.5, 11.0, TT("خیمه‌ی درمانگر", "Healer's Tent"), 0))
    L.building(9, 1, 3, 3, "plaster", C('3a58ac'))
    L.building(27, 3, 3, 3, "plaster", C('cf3a3a'))
    L.building(1, 22, 3, 3, "wood", None)
    L.keep_rect(12, 11, 10, 8)
    L.keep_rect(14, 26, 6, 4)
    L.keep_rect(30, 12, 4, 6)
    for (x, y) in ((13, 11), (20, 11), (13, 18), (20, 18)):
        L.deco("banner", x, y, True)
    L.deco("well", 17, 13, True)
    L.deco("barrel", 9, 8, True)
    L.deco("barrel", 4, 9, True)
    L.deco("crate", 10, 8, True)
    L.deco("hay", 3, 20, True)
    L.deco("rock", 29, 26, True)
    L.deco("sign", 15, 25, True)
    L.deco("bench", 19, 12, True)
    L.labels.append((17.0, 28.4, TT("محوطه‌ی تمرین", "Training Yard"), 0))
    L.portals.append(dict(rect=(15, 27, 4, 3), to="training", spawn=(11.0, 17.5), ret=(16.5, 25.0)))
    L.exit_zone = (31.4, 13.2, 2.6, 3.6)
    L.exit_kind = "hub_gate" if hub else "chapter"
    L.deco("gatepost", 31, 13, True)
    L.deco("gatepost", 31, 17, True)
    if hub:
        L.labels.append((32.6, 15.0, TT("بازگشت به سفر", "Back to the journey"), 0))
    else:
        L.labels.append((32.6, 15.0, TT("دروازه‌ی شرقی", "East Gate"), 0))
        L.needs = [("flag:commander", TT("ابتدا با سردار بهرام سخن بگو.", "Speak with Commander Bahram first."))]

    def commander():
        if hub:
            ch = CHAPTERS[min(G.chapter, len(CHAPTERS) - 1)]["title"]
            dlg([(BAHRAM, TT("آریان! برگشتی. سکه‌هایت را خرج کن؛ آهنگری، پادگان و درمانگر در خدمت توست.",
                             "Arian! You are back. Spend your coins; the smithy, barracks and healer are at your service.")),
                 (BAHRAM, TT("هدف بعدی‌ات: «%s». از دروازه‌ی شرقی به همان‌جا برمی‌گردی." % ch[0],
                             "Your next target: \"%s\". The east gate takes you right back there." % ch[1]))])
            return
        if G.flags.get("commander"):
            dlg([(BAHRAM, TT("دروازه‌ی شرقی باز است، آریان. تیغه‌ی آرالان همراه تو باد.", "The east gate is open, Arian. May the Blade of Aralan go with you."))])
            return
        dlg([(BAHRAM, TT("آریان! ورکان شاهدخت لیانا را به دژ خاکستری برده است.", "Arian! Vorkan has taken Princess Liana to the Gray Fortress.")),
             (ARIAN, TT("پس راهم روشن است. هر چه لازم باشد، او را برمی‌گردانم.", "Then my road is clear. Whatever it takes, I will bring her back.")),
             (BAHRAM, TT("راه دراز است: جنگل، باتلاق، پل استخوان‌ها... هر بار که سکه جمع کردی، می‌توانی به دهکده برگردی و نیرو بگیری.",
                         "The road is long: forest, swamp, the Bridge of Bones... Whenever you gather coins, you may return to the village to resupply.")),
             (BAHRAM, TT("از منوی توقف «بازگشت به دهکده» را بزن. پیش از رفتن، نزد آهنگر برو و در پادگان سرباز بگیر.",
                         "Use \"Return to village\" in the pause menu. Before you go, visit the smith and recruit soldiers in the barracks.")),
             (BAHRAM, TT("مربی سهراب در محوطه‌ی تمرین کمبو و پاری را یادت می‌دهد. دروازه‌ی شرقی را برایت باز می‌کنم.",
                         "Trainer Sohrab teaches combos and parrying in the training yard. I will open the east gate for you."))],
            lambda: (G.set_flag("commander"), G.toast(TT("دروازه‌ی شرقی باز شد", "The east gate is open"))))

    def trainer_v():
        dlg([(SOHRAB, TT("شمشیر بدون نظم، فقط آهن است. به محوطه‌ی تمرین در جنوب دهکده بیا؛ آن‌جا کمبو و پاری را نشانت می‌دهم.",
                         "A sword without discipline is only iron. Come to the training yard south of the village; I will show you combos and parrying."))])

    def farmer():
        dlg([(TT("کشاورز", "Farmer"), TT("ورکان گله‌ام را هم برد... اما تا وقتی تو هستی، امید هست آریان.", "Vorkan took my herd too... but while you live, there is hope, Arian."))])

    def woman():
        dlg([(TT("زن دهکده", "Villager"), TT("شب‌ها از دژ خاکستری صدای زنجیر می‌آید. خدا نگهدارت، شوالیه.", "At night we hear chains from the Gray Fortress. God keep you, knight."))])

    def guard():
        if hub or G.flags.get("commander"):
            dlg([(GUARD, TT("موفق باشی، شوالیه!", "Good luck, knight!"))])
        else:
            dlg([(GUARD, TT("دروازه را فقط به فرمان سردار بهرام باز می‌کنیم.", "We open the gate only on Commander Bahram's order."))])

    L.add_npc("commander", 18.6, 12.6, BAHRAM, commander)
    L.add_npc("trainer", 13.6, 16.6, SOHRAB, trainer_v)
    L.add_npc("villager", 11.0, 24.0, TT("کشاورز", "Farmer"), farmer)
    L.add_npc("villager2", 22.0, 21.0, TT("زن دهکده", "Villager"), woman)
    L.add_npc("guard", 30.3, 12.6, GUARD, guard, False)
    L.add_npc("guard", 30.3, 17.6, GUARD, guard, False)
    ring_trees(L, None, 2, 0.8)
    L.scatter(34, lambda x, y: L.tree(x, y), 0)
    L.scatter(18, lambda x, y: L.deco("flowers", x, y, False, L.rng.randint(0, 3)))
    L.scatter(14, lambda x, y: L.deco("tuft", x, y))
    L.scatter(10, lambda x, y: L.deco("bush", x, y, True, L.rng.randint(0, 1)))
    L.scatter(6, lambda x, y: L.deco("rock", x, y, True))
    return L


# ---- chapter 2: forest --------------------------------------------------------------------------------
def build_forest():
    L = Level("forest", 40, 40, TT("جنگل سایه‌ها", "Forest of Shadows"), 17.8)
    L.flies = True
    rng = L.rng
    pts = make_path(rng, (3, 36), (36, 4), L.w, L.h)
    carve(L, pts)
    L.spawn = (3.5, 36.5)
    L.exit_zone = (35.5, 2.0, 3.5, 3.5)
    L.labels.append((37.2, 3.8, TT("ادامه‌ی راه", "Onward"), 0))
    L.needs = [("clear", TT("ابتدا دشمنان جنگل را شکست بده.", "Defeat the enemies of the forest first."))]
    ci = int(len(pts) * 0.45)
    px_, py_ = pts[ci]
    rx, ry = max(2, px_ - 7), max(2, py_ - 1)
    L.keep_rect(rx - 3, ry - 3, 9, 9)
    L.fill(rx - 1, ry - 1, 5, 5, T_PATH)
    L.deco("sign", rx - 1, ry - 2, True)
    L.portals.append(dict(rect=(rx, ry, 3, 3), to="camp", spawn=(11.5, 17.0), ret=(rx + 1.5, ry + 4.5)))
    L.labels.append((rx + 1.5, ry + 1.5, TT("اردوگاه مرتدان", "Bandit Camp"), 0))
    for k in range(rx + 3, px_):
        L.tiles[ry + 1][k] = T_PATH
        L.keep.add((k, ry + 1))
    L.keep_rect(0, 33, 8, 7)
    kinds = ["wolf", "wolf", "soldier", "wolf", "archer", "soldier", "wolf", "soldier", "wolf", "archer", "soldier", "wolf", "soldier", "wolf"]
    for n, kd in enumerate(kinds):
        idx = int(len(pts) * (0.16 + 0.8 * n / (len(kinds) - 1.0)))
        ex, ey = pts[min(idx, len(pts) - 1)]
        L.spawn_enemy(kd, ex + 0.5 + rng.uniform(-0.6, 0.6), ey + 0.5 + rng.uniform(-0.6, 0.6))
    # a dropped satchel: first hint of the traitor
    sx_, sy_ = pts[int(len(pts) * 0.72)]
    sat = L.deco("crate", sx_ + 2, sy_ + 2, True, 0, label=TT("کیف دیده‌بان", "Scout's satchel"))

    def satchel(game):
        if game.flags.get("letter"):
            game.toast(TT("چیزی دیگر در کیف نیست.", "Nothing else in the satchel."))
            return
        game.dialog([(ARIAN, TT("نامه‌ای با مهر سلطنتی... «دروازه‌ی شمالی تا طلوع باز می‌ماند. — ش.»", "A letter with a royal seal... \"The north gate stays open until dawn. - S.\"")),
                     (ARIAN, TT("مهر وزیر شاپور؟ پس ورکان از داخل دربار یاری می‌گیرد...", "Minister Shapur's seal? Then Vorkan is helped from inside the court..."))],
                    lambda: game.set_flag("letter"))
    sat.use = satchel
    ring_trees(L, None, 2, 0.95)
    L.scatter(330, lambda x, y: L.tree(x, y), 1)
    L.scatter(22, lambda x, y: L.deco("bush", x, y, True, L.rng.randint(0, 1)))
    L.scatter(20, lambda x, y: L.deco("flowers", x, y, False, L.rng.randint(0, 3)))
    L.scatter(18, lambda x, y: L.deco("fern", x, y))
    L.scatter(14, lambda x, y: L.deco("rock", x, y, True))
    L.scatter(6, lambda x, y: L.deco("stump", x, y, True))
    L.intro = [(ARIAN, TT("سکوت جنگل غیرعادی است... گرگ‌ها بو می‌کشند.", "The silence of the forest is unnatural... the wolves are scenting me."))]
    return L


def build_camp():
    L = Level("camp", 24, 24, TT("اردوگاه مرتدان", "Bandit Camp"), 18.5)
    L.fill(7, 7, 10, 10, T_SAND)
    L.spawn = (11.5, 19.5)
    L.keep_rect(4, 4, 16, 18)
    L.portals.append(dict(rect=(10, 21, 3, 2.8), to="back"))
    L.labels.append((11.5, 22.4, TT("بازگشت به جنگل", "Back to the forest"), 0))
    L.deco("campfire", 11, 11, True)
    for (x, y, v) in ((6, 8, 0), (15, 8, 1), (15, 15, 0)):
        L.add(Prop("tent", x + 1.5, y + 1.0, v))
        for i in range(x, x + 3):
            for j in range(y - 1, y + 1):
                L.solid.add((i, j))
                L.occ.add((i, j))
    for (x, y) in ((9, 13), (13, 9)):
        c = L.deco("chest", x, y, True, 0, label=TT("صندوق", "Chest"))

        def open_chest(game, c=c):
            if c.opened:
                game.toast(TT("صندوق خالی است.", "The chest is empty."))
                return
            c.opened = True
            c.frames = get_sprite("chest", 1)[0]
            amt = int(60 * diff()["coins"])
            game.player.coins += amt
            AUDIO.play("coin")
            game.toast(TT("%s سکه پیدا کردی!" % num(amt), "You found %d coins!" % amt))
        c.use = open_chest
    for (kd, x, y) in (("soldier", 9.5, 9.5), ("soldier", 14.5, 12.5), ("archer", 6.5, 12.5), ("archer", 17.5, 9.5),
                       ("shield", 11.5, 13.5), ("wolf", 13.5, 7.5)):
        L.spawn_enemy(kd, x, y)
    ring_trees(L, None, 2, 0.95)
    L.scatter(50, lambda x, y: L.tree(x, y), 1)
    L.scatter(8, lambda x, y: L.deco("rock", x, y, True))
    return L


def build_training():
    L = Level("training", 22, 22, TT("محوطه‌ی تمرین", "Training Yard"), 11.0)
    L.fill(0, 0, 22, 22, T_SAND)
    L.spawn = (11.0, 17.5)
    for i in range(22):
        L.wall(i, 0, "wood")
        if not (8 <= i <= 13):
            L.wall(i, 21, "wood")
    for j in range(1, 21):
        L.wall(0, j, "wood")
        L.wall(21, j, "wood")
    L.portals.append(dict(rect=(8.5, 19.2, 5, 2.4), to="back"))
    L.labels.append((11.0, 20.6, TT("بازگشت به دهکده", "Back to the village"), 0))
    for x in (5, 8, 11, 14, 17):
        L.spawn_enemy("dummy", x + 0.5, 4.5)
    for x in (8, 14):
        L.spawn_enemy("spar", x + 0.5, 10.5)
    L.deco("rack", 3, 14, True)
    L.deco("rack", 18, 14, True)
    L.deco("banner", 2, 3, True)
    L.deco("banner", 19, 3, True)
    L.labels.append((11.5, 4.5, TT("آدمک‌های کمبو", "Combo dummies"), 0))
    L.labels.append((11.0, 10.5, TT("آدمک‌های پاری", "Parry posts"), 0))

    def trainer():
        st = L.stats
        if G.flags_global.get("trained"):
            dlg([(SOHRAB, TT("تو دیگر شاگرد نیستی، آریان. برو و لیانا را برگردان.", "You are no longer a student, Arian. Go and bring Liana back."))])
            return
        dlg([(SOHRAB, TT("خوش آمدی آریان. با کلید J پشت‌سرهم ضربه بزن؛ ضربه‌ی سوم کمبوست و سنگین‌تر فرود می‌آید.", "Welcome, Arian. Press J repeatedly; the third hit is a combo and lands harder.")),
             (SOHRAB, TT("K ضربه‌ی سنگین است. با Space جاخالی بده و وسط دش، J بزن.", "K is a heavy strike. Dash with Space and press J mid-dash.")),
             (SOHRAB, TT("پاری مهم‌ترین هنر است: درست لحظه‌ی برخورد ضربه‌ی دشمن، L یا Shift را بزن. آدمک ضربه‌زن را امتحان کن.",
                         "Parrying is the greatest art: tap L or Shift just as the enemy's blow lands. Try the sparring post.")),
             (SOHRAB, TT("سه کمبو و سه پاری؛ بعد پاداش می‌گیری. تا الان: کمبو %s از ۳، پاری %s از ۳." % (num(min(3, st["combo"])), num(min(3, st["parry"]))),
                         "Three combos and three parries earn a reward. So far: combos %d/3, parries %d/3." % (min(3, st["combo"]), min(3, st["parry"]))))])
    L.add_npc("trainer", 11.0, 16.0, SOHRAB, trainer)
    return L


def build_shrine():
    L = Level("shrine", 18, 16, TT("معبد ویران", "Ruined Shrine"), 19.0)
    L.fill(0, 0, 18, 16, T_GRASS)
    L.fill(6, 4, 6, 7, T_STONE)
    L.spawn = (9.0, 13.5)
    L.keep_rect(5, 3, 8, 9)
    L.portals.append(dict(rect=(7, 14.2, 4, 1.8), to="back"))
    L.labels.append((9.0, 15.2, TT("بازگشت", "Return"), 0))
    L.deco("altar", 8, 5, True)
    L.deco("pillar", 6, 5, True)
    L.deco("pillar", 11, 5, True)
    L.deco("brazier", 7, 9, True)
    L.deco("brazier", 10, 9, True)

    def hermit():
        if G.flags_global.get("blessed"):
            dlg([(HERMIT, TT("تیغه فقط به دستی می‌درخشد که برای دیگران بجنگد. به یاد داشته باش.", "The blade shines only for the hand that fights for others. Remember it."))])
            return
        dlg([(HERMIT, TT("آریان... آرالان در خوابم آمد. شنیده‌ام ورکان قلبش را در بلوری سیاه پنهان کرده است.", "Arian... Aralan came to me in a dream. They say Vorkan hides his heart in a black crystal.")),
             (HERMIT, TT("فقط تیغه‌ی تو می‌تواند آن را بشکند. بگذار برکتی به تو بدهم.", "Only your blade can break it. Let me give you a blessing."))],
            lambda: (G.flags_global.__setitem__("blessed", True), G.player.heal(9999),
                     setattr(G.player, "coins", G.player.coins + int(80 * diff()["coins"])), AUDIO.play("win"),
                     G.toast(TT("برکت دریافت کردی: سلامتی کامل و سکه!", "Blessed: full health and coins!"))))
    L.add_npc("seer", 9.0, 8.0, HERMIT, hermit)
    ring_trees(L, None, 2, 0.95)
    L.scatter(30, lambda x, y: L.tree(x, y), 1)
    L.scatter(10, lambda x, y: L.deco("flowers", x, y, False, L.rng.randint(0, 3)))
    L.scatter(6, lambda x, y: L.deco("rock", x, y, True))
    return L


# ---- chapter 3: swamp --------------------------------------------------------------------------------------
def build_swamp():
    L = Level("swamp", 36, 36, TT("باتلاق سیاه", "The Black Swamp"), 21.5)
    L.fog = True
    rng = L.rng
    L.fill(0, 0, 36, 36, T_MUD)
    for _ in range(16):
        L.fill_circle(rng.randint(3, 33), rng.randint(3, 33), rng.randint(2, 4), T_WATER)
    pts = make_path(rng, (3, 32), (28, 8), L.w, L.h)
    carve(L, pts, T_PATH, 1)
    L.fill(25, 2, 9, 9, T_PATH)
    L.keep_rect(24, 1, 11, 11)
    L.keep_rect(0, 29, 8, 7)
    L.spawn = (3.5, 32.5)
    L.fill(0, 0, 36, 1, T_WATER)
    L.exit_zone = (33.0, 4.0, 3.0, 4.0)
    L.labels.append((34.5, 6.0, TT("ادامه‌ی راه", "Onward"), 0))
    L.needs = [("boss", TT("غول باتلاق هنوز زنده است.", "The Swamp Beast still lives."))]
    kinds = ["archer", "soldier", "wolf", "archer", "soldier", "archer", "wolf", "soldier", "archer"]
    for n, kd in enumerate(kinds):
        idx = int(len(pts) * (0.2 + 0.7 * n / (len(kinds) - 1.0)))
        ex, ey = pts[min(idx, len(pts) - 1)]
        L.spawn_enemy(kd, ex + 0.5, ey + 0.5)
    L.spawn_enemy("beast", 29.5, 6.5)
    for i in range(L.w):
        for j in range(L.h):
            if L.tiles[j][i] == T_WATER and 0 < j and (i + j) % 3 == 0 and rng.random() < 0.3 and (i, j) not in L.occ:
                L.deco("reed", i, j)
    ring_trees(L, "dead", 1, 0.7)
    L.scatter(70, lambda x, y: L.tree(x, y, "dead"), 1)
    L.scatter(14, lambda x, y: L.deco("rock", x, y, True))
    L.intro = [(ARIAN, TT("ردپاهای بزرگ... چیزی در این مه پرسه می‌زند.", "Huge tracks... something prowls in this mist."))]
    L.boss_lines = [(ARIAN, TT("هر چه بود، دیگر نفس نمی‌کشد.", "Whatever it was, it no longer breathes.")),
                    (ARIAN, TT("کوه‌ها در دوردست پیدایند. گذرگاهی در آن‌جاست؛ جایی که باید از رود بگذرم.", "The mountains rise ahead. A pass lies there, where I must cross a river."))]
    return L


# ---- chapter 4 (new): bridge of bones ---------------------------------------------------------------------
def build_bridge():
    L = Level("bridge", 44, 26, TT("پل استخوان‌ها", "The Bridge of Bones"), 15.0)
    rng = L.rng
    L.fill(19, 0, 6, 26, T_WATER)
    L.fill(0, 12, 19, 2, T_PATH)
    L.fill(25, 12, 19, 2, T_PATH)
    L.fill(19, 11, 6, 4, T_WOOD)
    L.fill(27, 9, 8, 8, T_STONE)
    L.spawn = (3.5, 12.8)
    L.keep_rect(0, 9, 8, 7)
    L.keep_rect(17, 9, 10, 7)
    L.keep_rect(27, 9, 8, 8)
    L.exit_zone = (41.2, 10.5, 2.8, 5)
    L.labels.append((42.6, 13.0, TT("گذرگاه کوهستان", "Mountain pass"), 0))
    L.needs = [("boss", TT("گور، نگهبان پل، راه را بسته است.", "Gor the Warden blocks the way."))]
    L.portals.append(dict(rect=(7, 3, 3, 3), to="shrine", spawn=(9.0, 13.0), ret=(8.5, 7.5)))
    L.labels.append((8.5, 4.5, TT("معبد ویران", "Ruined Shrine"), 0))
    L.keep_rect(5, 1, 7, 7)
    L.deco("sign", 6, 6, True)
    for (kd, x, y) in (("soldier", 9.5, 12.0), ("wolf", 11.5, 13.0), ("archer", 7.5, 5.5), ("soldier", 14.5, 12.8), ("wolf", 5.5, 16.5),
                       ("archer", 14.5, 19.5), ("shield", 28.5, 11.5), ("shield", 28.5, 14.5), ("archer", 33.5, 8.5), ("archer", 33.5, 17.0),
                       ("soldier", 36.5, 12.8), ("warden", 38.5, 12.8)):
        L.spawn_enemy(kd, x, y)
    ring_trees(L, "pine", 1, 0.9)
    L.scatter(90, lambda x, y: L.tree(x, y, "pine"), 1)
    L.scatter(40, lambda x, y: L.deco("rock", x, y, True))
    L.scatter(14, lambda x, y: L.deco("tuft", x, y))
    L.scatter(10, lambda x, y: L.deco("bush", x, y, True, 0))
    L.intro = [(ARIAN, TT("پلی قدیمی روی رودی خروشان... و غولی که آن را نگهبانی می‌کند.", "An ancient bridge over a roaring river... and a giant guarding it."))]
    L.boss_lines = [(GOR, TT("تو... از پلم گذشتی... پیش‌تر از تو هیچ‌کس...", "You... crossed my bridge... no one before you ever...")),
                    (ARIAN, TT("بخواب، نگهبان. من فقط عبور می‌کنم تا لیانا را برگردانم.", "Rest, warden. I only pass through to bring Liana back."))]
    return L


# ---- chapter 5: fortress gate -----------------------------------------------------------------------------------
def build_fort():
    L = Level("fort", 36, 28, TT("دروازه‌ی دژ خاکستری", "Gate of the Gray Fortress"), 19.6)
    L.fill(0, 0, 36, 28, T_STONE)
    L.fill(16, 8, 3, 20, T_DARK)
    L.fill(0, 17, 36, 2, T_DARK)
    castle_border(L, "dark", (12, 17))
    L.building(11, 2, 12, 5, "castle", None, "hall_in", TT("تالار ورودی", "Entrance Hall"))
    L.spawn = (4.5, 23.5)
    L.keep_rect(0, 20, 8, 8)
    L.keep_rect(15, 7, 4, 21)
    L.exit_zone = (33.2, 12.4, 2.8, 4.6)
    L.labels.append((34.6, 14.8, TT("دروازه‌ی آهنین", "Iron Gate"), 0))
    L.needs = [("clear", TT("نگهبانان دژ هنوز زنده‌اند.", "The fortress guards still stand.")),
               ("flag:learned", TT("در تالار ورودی کسی منتظر توست.", "Someone waits for you in the entrance hall."))]
    for (x, y) in ((8, 9), (8, 14), (26, 9), (26, 14), (8, 22), (28, 22)):
        L.deco("pillar", x, y, True)
    for (x, y) in ((6, 11), (24, 11), (30, 20), (12, 22)):
        L.deco("brazier", x, y, True)
    for (x, y) in ((3, 4), (7, 4), (29, 4), (33, 4)):
        L.deco("banner", x, y, True)
    for (x, y) in ((22, 19), (23, 19), (10, 13), (30, 15)):
        L.deco("crate", x, y, True)
    for (kd, x, y) in (("soldier", 12.5, 10.5), ("soldier", 20.5, 10.5), ("shield", 24.5, 12.5), ("archer", 28.5, 9.5),
                       ("soldier", 12.5, 20.5), ("shield", 22.5, 22.5), ("archer", 30.5, 16.5), ("soldier", 28.5, 24.5),
                       ("shield", 17.5, 14.5), ("archer", 10.5, 15.5)):
        L.spawn_enemy(kd, x, y)
    L.intro = [(ARIAN, TT("دژ خاکستری... لیانا همین‌جاست. باید از میان نگهبانان بگذرم.", "The Gray Fortress... Liana is here. I must pass the guards.")),
               (ARIAN, TT("شاید در تالار ورودی کسی بتواند از رازهای این دژ بگوید.", "Perhaps someone in the entrance hall can tell me the fortress's secrets."))]
    return L


# ---- chapter 6: stone halls -----------------------------------------------------------------------------------------
def build_hall():
    L = Level("hall", 44, 24, TT("تالارهای سنگی", "The Stone Halls"), 12.0, True)
    L.tint_fixed = (150, 140, 175)
    L.fill(0, 0, 44, 24, T_DARK)
    L.fill(1, 11, 43, 3, T_CARPET)
    castle_border(L, "dark", (10, 14), 4)
    for xd in (14, 29):
        for y in range(2, 23):
            if not (9 <= y <= 14):
                L.wall(xd, y, "dark")
    L.spawn = (3.5, 12.5)
    L.keep_rect(1, 8, 5, 8)
    for x in range(4, 42, 4):
        if x not in (12, 16, 28, 32):
            L.deco("pillar", x, 8, True)
            L.deco("pillar", x, 16, True)
    for x in (8, 22, 36):
        L.deco("brazier", x, 5, True)
        L.deco("brazier", x, 19, True)
    L.exit_zone = (41.2, 10.6, 2.8, 3.4)
    L.labels.append((42.6, 12.3, TT("پلکان به زیر", "Stairs down"), 0))
    L.needs = [("boss", TT("سردار گاران هنوز نگهبان است.", "Captain Garan still keeps guard."))]
    for (kd, x, y) in (("soldier", 7.5, 5.5), ("soldier", 9.5, 18.5), ("archer", 11.5, 12.5),
                       ("shield", 20.5, 5.5), ("shield", 23.5, 17.5), ("soldier", 19.5, 12.5), ("archer", 25.5, 6.5),
                       ("archer", 25.5, 18.5), ("soldier", 33.5, 6.5), ("soldier", 33.5, 18.5), ("captain", 38.5, 12.5)):
        L.spawn_enemy(kd, x, y)
    L.intro = [(ARIAN, TT("تالارهای سنگی... مشعل‌ها هنوز روشن‌اند، انگار کسی منتظر من بوده.", "The stone halls... the torches still burn, as if someone expected me."))]
    L.boss_lines = [(GARAN, TT("ما برای پادشاهی می‌جنگیدیم... تا وزیر بهای وفاداری‌مان را تعیین کرد.", "We fought for the kingdom... until the minister set the price of our loyalty.")),
                    (ARIAN, TT("یعنی شاپور پشت همه‌چیز است؟", "So Shapur is behind everything?")),
                    (GARAN, TT("او در برج بالاست... اما اول زیر زمین برو: پیشگو ماهان در بند است. او راز ورکان را می‌داند.",
                               "He waits in the tower above... but first go below: Seer Mahan is in chains. He knows Vorkan's secret."))]
    return L


# ---- chapter 7 (new): dungeons --------------------------------------------------------------------------------------
def build_dungeon():
    L = Level("dungeon", 40, 28, TT("زندان‌های تاریک", "The Dark Dungeons"), 12.0, True)
    L.tint_fixed = (120, 120, 150)
    L.fill(0, 0, 40, 28, T_DARK)
    castle_border(L, "dark", None, 5)
    for y in range(2, 27):
        if not (11 <= y <= 15):
            L.wall(19, y, "dark")
            L.wall(20, y, "dark")
    L.spawn = (3.5, 14.0)
    L.keep_rect(1, 11, 5, 6)
    for (x, y) in ((6, 4), (11, 4), (6, 23), (11, 23), (26, 4), (31, 4), (26, 23), (31, 23)):
        L.deco("cage", x, y, True)
    for (x, y) in ((9, 9), (14, 18), (24, 9), (30, 18), (14, 9), (28, 14)):
        L.deco("pillar", x, y, True)
    for (x, y) in ((4, 8), (16, 20), (23, 20), (35, 8)):
        L.deco("brazier", x, y, True)
    for (x, y) in ((12, 14), (25, 13), (32, 22)):
        L.deco("crate", x, y, True)
    pr = [("prisoner", 6.5, 4.0, TT("زندانی", "Prisoner"), TT("تو... آریان؟ مراقب زندانبان باش، او کلیدهای تمام این زیرزمین را دارد.", "You... Arian? Beware the jailer; he holds every key of this place.")),
          ("prisoner", 11.5, 23.0, TT("زندانی", "Prisoner"), TT("شب‌ها صدای آواز یک زن از بالا می‌آید... شاهدخت است، حتماً.", "At night I hear a woman singing from above... it must be the princess.")),
          ("prisoner", 26.5, 4.0, TT("زندانی", "Prisoner"), TT("ورکان هر که را که ترسید، در سکوت این‌جا فرستاد.", "Vorkan sends here everyone who ever feared him, in silence."))]
    for (pal, x, y, nm, line) in pr:
        L.add_npc(pal, x, y, nm, (lambda nm=nm, line=line: dlg([(nm, line)])))
    L.exit_zone = (37.2, 11.5, 2.8, 4.0)
    L.labels.append((38.6, 13.5, TT("پلکان برج", "Tower stairs"), 0))
    L.needs = [("boss", TT("زندانبان سیاه کلیدها را دارد.", "The Black Jailer holds the keys.")),
               ("flag:seer", TT("با پیشگو ماهان سخن بگو.", "Speak with Seer Mahan."))]
    for (kd, x, y) in (("soldier", 8.5, 9.5), ("shield", 11.5, 12.5), ("archer", 14.5, 5.5), ("soldier", 9.5, 19.5), ("archer", 15.5, 22.5),
                       ("soldier", 24.5, 7.5), ("shield", 27.5, 12.5), ("soldier", 24.5, 19.5), ("archer", 33.5, 9.5), ("archer", 33.5, 19.5),
                       ("shield", 30.5, 14.5), ("jailer", 34.5, 14.0)):
        L.spawn_enemy(kd, x, y)

    def seer():
        if G.flags.get("seer"):
            dlg([(SEER, TT("برو، آریان. برج و سپس تخت. من دعایت می‌کنم.", "Go, Arian. The tower, then the throne. I will pray for you."))])
            return
        if not G.flags.get("boss_dungeon"):
            dlg([(SEER, TT("زندانبان هنوز زنده است. نمی‌توانم از این قفس بیرون بیایم.", "The jailer still lives. I cannot leave this cage."))])
            return
        dlg([(SEER, TT("آریان... تیغه‌ی آرالان در دست توست. بشنو: ورکان انسان نیست؛ سایه‌ای‌ست که در بلوری سیاه، در سالن تخت، زندانی است.",
                       "Arian... the Blade of Aralan is in your hand. Hear me: Vorkan is no man; he is a shadow bound in a black crystal in the throne hall.")),
             (SEER, TT("وزیر شاپور او را آزاد کرد، به قیمت خون پادشاه. بلور را بشکن تا سایه بمیرد.", "Minister Shapur freed him at the price of the king's blood. Shatter the crystal and the shadow dies.")),
             (ARIAN, TT("و لیانا؟", "And Liana?")),
             (SEER, TT("زنده است. ورکان او را برای مراسمی تاریک نگه داشته. عجله کن.", "She lives. Vorkan keeps her for a dark ritual. Hurry."))],
            lambda: (G.set_flag("seer"), G.toast(TT("راز بلور سیاه را فهمیدی!", "You learned the secret of the black crystal!"))))
    L.deco("cage", 36, 12, True)
    L.add_npc("seer", 36.5, 12.4, SEER, seer)
    L.intro = [(ARIAN, TT("بوی نم و زنجیر... این‌جا جایی‌ست که دژ فراموش‌شده‌هایش را پنهان می‌کند.", "The smell of damp and chains... this is where the fortress hides its forgotten.")),
               (ARIAN, TT("گاران گفت پیشگو ماهان این پایین است. باید او را پیدا کنم.", "Garan said Seer Mahan is down here. I must find him."))]
    L.boss_lines = [(TT("زندانبان سیاه", "The Black Jailer"), TT("کلیدها... سنگین... بودند...", "The keys... were... so heavy...")),
                    (ARIAN, TT("حالا نوبت پیشگو.", "Now for the seer."))]
    return L


# ---- chapter 8: tower of treason ---------------------------------------------------------------------------------------
def build_tower():
    L = Level("tower", 34, 26, TT("برج خیانت", "Tower of Treason"), 22.0, True)
    L.tint_fixed = (150, 120, 180)
    L.fill(0, 0, 34, 26, T_DARK)
    L.fill(1, 12, 33, 2, T_CARPET)
    L.fill(16, 2, 2, 24, T_CARPET)
    L.fill(14, 10, 6, 6, T_STONE)
    castle_border(L, "dark", (11, 14), 4)
    L.spawn = (3.5, 12.5)
    L.keep_rect(1, 9, 5, 7)
    for (x, y) in ((6, 6), (6, 19), (11, 6), (11, 19), (22, 6), (22, 19), (27, 6), (27, 19)):
        L.deco("pillar", x, y, True)
    for (x, y) in ((9, 13), (24, 11), (15, 4), (19, 22)):
        L.deco("brazier", x, y, True)
    L.exit_zone = (31.2, 10.8, 2.8, 3.4)
    L.labels.append((32.6, 12.5, TT("سالن تخت", "Throne hall"), 0))
    L.needs = [("boss", TT("وزیر شاپور هنوز بر جا ایستاده است.", "Minister Shapur still stands."))]
    for (kd, x, y) in (("soldier", 9.5, 8.5), ("archer", 12.5, 20.5), ("shield", 14.5, 6.5), ("soldier", 20.5, 18.5),
                       ("archer", 21.5, 5.5), ("shield", 24.5, 14.5), ("soldier", 26.5, 20.5), ("minister", 29.5, 12.5)):
        L.spawn_enemy(kd, x, y)
    L.intro = [(ARIAN, TT("هر پله بوی خیانت می‌دهد. شاپور، منتظرم باش.", "Every stair reeks of treason. Shapur, wait for me."))]
    L.boss_lines = [(SHAPUR, TT("تو نمی‌فهمی، شوالیه. ورکان قدرتی است که پادشاهی را از پوسیدگی نجات می‌دهد!", "You do not understand, knight. Vorkan is the power that saves the kingdom from rot!")),
                    (ARIAN, TT("قدرتی که با خیانت بیاید، با خون پایان می‌یابد.", "Power that comes by treason ends in blood.")),
                    (SHAPUR, TT("او... در سالن تخت... منتظر توست... بلور... هرگز نمی‌شکند...", "He... waits in the throne hall... the crystal... will never break..."))]
    return L


# ---- chapter 9: final -------------------------------------------------------------------------------------------------------
def build_final():
    L = Level("final", 28, 28, TT("سالن تخت ورکان", "Vorkan's Throne Hall"), 23.0, True)
    L.tint_fixed = (170, 110, 140)
    L.fill(0, 0, 28, 28, T_DARK)
    L.fill(13, 2, 2, 26, T_CARPET)
    L.fill(1, 13, 26, 2, T_CARPET)
    L.fill_circle(14, 14, 4, T_STONE)
    castle_border(L, "dark", None, 4)
    L.spawn = (14.0, 24.5)
    for (x, y) in ((5, 6), (5, 10), (5, 17), (5, 22), (22, 6), (22, 10), (22, 17), (22, 22)):
        L.deco("pillar", x, y, True)
    for (x, y) in ((9, 9), (18, 9), (9, 18), (18, 18), (12, 4), (16, 4), (9, 24), (18, 24)):
        L.deco("brazier", x, y, True)
    L.deco("crystal", 13, 4, True, 0)
    L.deco("cage", 22, 3, True)
    L.add_npc("princess", 22.5, 3.4, LIANA, None, False)
    L.needs = [("boss", TT("ورکان هنوز زنده است.", "Vorkan still lives."))]
    L.spawn_enemy("vorkan", 14.5, 9.5)
    L.intro = [(VORKAN, TT("تیغه‌ی آرالان... سال‌ها منتظر شکستن آن بودم.", "The Blade of Aralan... for years I waited to break it.")),
               (LIANA, TT("آریان! او قوی‌تر از آن است که فکر می‌کنی!", "Arian! He is stronger than you think!")),
               (ARIAN, TT("قوی‌تر یا نه، تا آخرین نفس می‌ایستم.", "Stronger or not, I will stand to my last breath.")),
               (VORKAN, TT("بلور سیاه نیروی من است. تا وقتی می‌تپد، من نمی‌میرم!", "The black crystal is my strength. While it beats, I cannot die!"))]
    L.boss_lines = [(VORKAN, TT("ممکن... نیست... تیغه...", "Impossible... the blade...")),
                    (LIANA, TT("آریان! تو موفق شدی!", "Arian! You did it!")),
                    (ARIAN, TT("هیچ زنجیری نمی‌تواند تو را از من دور نگه دارد، لیانا.", "No chain can keep you from me, Liana."))]
    return L


# ---- interiors -----------------------------------------------------------------------------------------------------------------
def build_smithy():
    L = Interior("smithy", 11, 9, TT("آهنگری", "Smithy"), "stone", T_STONE)
    L.deco("furnace", 2, 2, True)
    L.deco("anvil", 5, 4, True)
    L.deco("rack", 7, 2, True)
    L.deco("rack", 9, 2, True)
    L.deco("barrel", 1, 6, True)
    L.deco("barrel", 1, 7, True)
    L.deco("crate", 9, 6, True)

    def smith():
        dlg([(RUSTAM, TT("فولاد هرگز دروغ نمی‌گوید، آریان. سکه بیاور تا تیغه‌ات را تیزتر کنم.", "Steel never lies, Arian. Bring coin and I will sharpen your blade."))], G.open_shop)
    L.add_npc("smith", 6.5, 5.5, RUSTAM, smith)
    return L


def build_library():
    L = Interior("library", 11, 10, TT("کتابخانه", "Library"), "wood", T_WOOD)
    for x in (1, 3, 5, 7):
        L.deco("shelf", x, 2, True, x)
    L.deco("desk", 6, 6, True)
    L.deco("candle", 9, 5, True)
    L.deco("armchair", 2, 6, True)
    L.deco("books", 9, 8)

    def lib():
        hint = HINTS[min(G.chapter, len(HINTS) - 1)]
        dlg([(LIBR, TT("در کتاب‌های کهن آمده است: تیغه‌ی آرالان فقط برای کسی می‌درخشد که برای دیگران بجنگد.", "The old books say: the Blade of Aralan shines only for one who fights for others.")),
             (LIBR, TT("می‌گویند ورکان را سایه‌ای از درون دربار یاری می‌کرد... کسی که کلیدهای دژ را می‌شناخت.", "They say a shadow within the court aided Vorkan... someone who knew the fortress keys.")),
             (LIBR, hint)])
    L.add_npc("scholar", 4.5, 5.5, LIBR, lib)
    return L


def build_barracks():
    L = Interior("barracks", 12, 9, TT("پادگان", "Barracks"), "wood", T_WOOD)
    for x in (1, 4, 7, 10):
        L.deco("bed", x, 2, True)
    L.deco("rack", 1, 5, True)
    L.deco("armor", 10, 5, True)
    L.deco("armor", 10, 7, True)
    L.deco("barrel", 1, 7, True)

    def sgt():
        dlg([(PEYMAN, TT("سربازان آماده‌اند. با پرچمی که بالاتر ببری، ارتش بزرگ‌تر و محکم‌تر می‌شود.", "The soldiers are ready. The higher your banner flies, the larger and stronger your army grows."))], G.open_barracks)
    L.add_npc("commander", 6.5, 5.0, PEYMAN, sgt)
    return L


def build_tent():
    L = Interior("tent", 9, 8, TT("خیمه‌ی درمانگر", "Healer's Tent"), "wood", T_SAND)
    L.deco("bed", 1, 2, True)
    L.deco("bed", 4, 2, True)
    L.deco("plant", 7, 3, True)
    L.deco("candle", 7, 5, True)

    def healer():
        if G.flags.get("healed"):
            dlg([(AZAR, TT("امروز بیش از این کاری از دستم برنمی‌آید؛ کمی استراحت کن.", "I can do no more today; rest a little."))])
        else:
            dlg([(AZAR, TT("زخم‌هایت را ببند، شوالیه. نور آرالان با توست.", "Let me bind your wounds, knight. The light of Aralan is with you."))],
                lambda: (G.player.heal(9999), G.flags.__setitem__("healed", True), G.toast(TT("سلامتی کامل شد", "Health fully restored"))))
    L.add_npc("healer", 4.5, 5.0, AZAR, healer)
    return L


def build_hall_in():
    L = Interior("hall_in", 11, 10, TT("تالار ورودی", "Entrance Hall"), "dark", T_STONE)
    L.fill(4, 2, 3, 8, T_CARPET)
    L.deco("pillar", 2, 5, True)
    L.deco("pillar", 8, 5, True)
    L.deco("brazier", 2, 8, True)
    L.deco("brazier", 8, 8, True)
    for x in (3, 7):
        L.torch(x, 1)

    def wounded():
        dlg([(WOUNDED, TT("آریان... آمده‌ای... دیر، اما آمده‌ای.", "Arian... you came... late, but you came.")),
             (WOUNDED, TT("کسی از درون دربار شب دروازه را گشود. نامش را شنیدم: وزیر شاپور.", "Someone inside the court opened the gate by night. I heard the name: Minister Shapur.")),
             (ARIAN, TT("شاپور؟ مشاور پادشاه؟", "Shapur? The king's own counselor?")),
             (WOUNDED, TT("او با ورکان پیمان بسته. در تالارهای سنگی سردار گاران نگهبان است. برو... و لیانا را نجات بده.",
                          "He made a pact with Vorkan. In the stone halls Captain Garan stands guard. Go... and save Liana."))],
            lambda: (G.set_flag("learned"), G.toast(TT("راز خیانت را فهمیدی!", "You learned the secret of the treason!"))))
    L.add_npc("wounded", 5.5, 4.2, WOUNDED, wounded)
    return L


BUILDERS = {
    "village": lambda: build_village(False), "hub": lambda: build_village(True), "forest": build_forest, "swamp": build_swamp,
    "bridge": build_bridge, "fort": build_fort, "hall": build_hall, "dungeon": build_dungeon, "tower": build_tower, "final": build_final,
    "training": build_training, "camp": build_camp, "shrine": build_shrine,
    "smithy": build_smithy, "library": build_library, "barracks": build_barracks, "tent": build_tent, "hall_in": build_hall_in,
}



# ============================================================================
#  UI helpers (parchment boxes, menus) and rendering of the world
# ============================================================================
BOX_OUT, BOX_MID, BOX_FILL, BOX_TXT = (74, 47, 34), (201, 168, 119), (246, 234, 208), (74, 47, 34)
CREAM = (252, 240, 214)
GOLDC = (240, 200, 90)
UPGRADES = [
    ("sword", TT("ارتقای شمشیر", "Sword upgrade"), TT("افزایش آسیب همه‌ی ضربات", "Raises the damage of every strike")),
    ("armor", TT("ارتقای زره", "Armor upgrade"), TT("سلامتی بیشتر و کاهش آسیب دریافتی", "More health and less damage taken")),
    ("shield", TT("ارتقای سپر", "Shield upgrade"), TT("پنجره‌ی پاری بزرگ‌تر و بلاک قوی‌تر", "Wider parry window and stronger block")),
    ("banner", TT("ارتقای پرچم ارتش", "Army banner upgrade"), TT("ظرفیت ارتش بیشتر و سربازان قوی‌تر", "A larger, stronger army")),
]
MAX_UP = 8


def pbox(s, rect, fill=BOX_FILL, out=BOX_OUT, mid=BOX_MID, alpha=None):
    r = pygame.Rect(rect)
    if alpha is not None:
        tmp = pygame.Surface(r.size, pygame.SRCALPHA)
        tmp.fill(out + (alpha,))
        pygame.draw.rect(tmp, fill + (alpha,), (4, 4, r.w - 8, r.h - 8))
        s.blit(tmp, r.topleft)
        pygame.draw.rect(s, mid, r.inflate(-12, -12), 2)
        return
    pygame.draw.rect(s, out, r)
    pygame.draw.rect(s, mid, r.inflate(-8, -8))
    pygame.draw.rect(s, fill, r.inflate(-16, -16))


class State:
    transparent = False

    def __init__(self, g):
        self.g = g

    def event(self, e):
        pass

    def update(self, dt):
        pass

    def draw(self, s):
        pass


class ListMenu:
    def __init__(self, items, cx=640, y0=340, gap=62, size=32, width=620, dark=False):
        self.items, self.cx, self.y0, self.gap, self.size, self.width, self.dark = items, cx, y0, gap, size, width, dark
        self.sel = 0
        self.fix(1)

    def on(self, i):
        e = self.items[i].get("enabled", True)
        return e() if callable(e) else e

    def label(self, i):
        l = self.items[i]["label"]
        return l() if callable(l) else l

    def fix(self, d):
        n = len(self.items)
        for _ in range(n):
            if self.on(self.sel):
                return
            self.sel = (self.sel + d) % n

    def rect(self, i):
        return pygame.Rect(self.cx - self.width // 2, self.y0 + i * self.gap - self.gap // 2 + 4, self.width, self.gap - 8)

    def activate(self):
        it = self.items[self.sel]
        if it.get("fn") and (self.on(self.sel) or it.get("always")):
            AUDIO.play("click")
            it["fn"]()

    def event(self, e):
        n = len(self.items)
        if e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % n
                self.fix(-1)
                AUDIO.play("click")
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % n
                self.fix(1)
                AUDIO.play("click")
            elif e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e, pygame.K_KP_ENTER):
                self.activate()
            elif e.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                adj = self.items[self.sel].get("adjust")
                if adj:
                    adj(-1 if e.key in (pygame.K_LEFT, pygame.K_a) else 1)
                    AUDIO.play("click")
        elif e.type == pygame.MOUSEMOTION:
            for i in range(n):
                if self.rect(i).collidepoint(e.pos) and (self.on(i) or self.items[i].get("always")):
                    self.sel = i
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i in range(n):
                if self.rect(i).collidepoint(e.pos) and (self.on(i) or self.items[i].get("always")):
                    self.sel = i
                    adj = self.items[i].get("adjust")
                    if adj:
                        AUDIO.play("click")
                        adj(-1 if e.pos[0] < self.rect(i).centerx else 1)
                    else:
                        self.activate()
                    break

    def draw(self, s):
        for i in range(len(self.items)):
            r = self.rect(i)
            en = self.on(i)
            if i == self.sel:
                pygame.draw.rect(s, BOX_OUT, r)
                pygame.draw.rect(s, GOLDC, r.inflate(-8, -8))
                col, sh = BOX_TXT, (255, 238, 170)
            else:
                pygame.draw.rect(s, BOX_OUT if not self.dark else (40, 28, 30), r)
                pygame.draw.rect(s, BOX_FILL if en else (190, 180, 160), r.inflate(-8, -8))
                col, sh = (BOX_TXT if en else (140, 126, 110)), (255, 250, 236)
            draw_text(s, self.label(i), self.size, col, r.center, "center", True, cache=not callable(self.items[i]["label"]), shcol=sh)


def tint_for(lvl):
    if lvl.tint_fixed:
        return lvl.tint_fixed
    return keyframe(TINT_KEYS, lvl.hour)


_fog_surf = None


def fog_surface():
    global _fog_surf
    if _fog_surf is None:
        s = pygame.Surface((W * 2, H), pygame.SRCALPHA)
        rr = random.Random(4)
        for _ in range(26):
            x, y, w_, h_ = rr.randrange(W * 2), rr.randrange(H), rr.randint(40, 110), rr.randint(14, 34)
            pygame.draw.ellipse(s, (170, 210, 170, 36), (x, y, w_, h_))
            pygame.draw.ellipse(s, (190, 230, 190, 30), (x + 10, y + 4, w_ - 20, h_ - 8))
        _fog_surf = s
    return _fog_surf


_vig = None


def render_world(g, cv):
    global _vig
    lvl, p, t = g.level, g.player, g.time
    ph = int(p.x * T), int(p.y * T)
    cx = clamp(ph[0] - W // 2, 0, max(0, lvl.w * T - W))
    cy = clamp(ph[1] - H // 2 - 6, 0, max(0, lvl.h * T - H))
    if lvl.w * T < W:
        cx = -(W - lvl.w * T) // 2
    if lvl.h * T < H:
        cy = -(H - lvl.h * T) // 2
    if g.shake > 0:
        cx += random.randint(-2, 2)
        cy += random.randint(-1, 1)
    g.cam = (cx, cy)
    cv.fill((10, 8, 14))
    cv.blit(lvl.ground, (-cx, -cy))
    fr = int(t * 3) % 4
    wt = make_tile(T_WATER, fr)
    for (i, j) in lvl.water:
        x0, y0 = i * T - cx, j * T - cy
        if -T < x0 < W and -T < y0 < H:
            cv.blit(wt, (x0, y0))
    k = 0.6 + 0.4 * math.sin(t * 4)
    if lvl.exit_zone:
        ok, _ = lvl.needs_met()
        col = tuple(int(v * k) for v in ((255, 220, 90) if ok else (200, 80, 70)))
        ex, ey, ew, eh = lvl.exit_zone
        r_ = pygame.Rect(int(ex * T - cx), int(ey * T - cy), int(ew * T), int(eh * T))
        pygame.draw.rect(cv, col, r_, 1)
        for yy in range(r_.y + 3, r_.bottom - 3, 5):
            cv.fill(col, (r_.x + r_.w // 2 - 2 + int(math.sin(t * 5 + yy) * 1), yy, 4, 1))
    for pt in lvl.portals:
        ex, ey, ew, eh = pt["rect"]
        r_ = pygame.Rect(int(ex * T - cx), int(ey * T - cy), int(ew * T), int(eh * T))
        col = tuple(int(v * k) for v in (120, 210, 255))
        pygame.draw.rect(cv, col, r_, 1)
        pygame.draw.rect(cv, col, r_.inflate(-6, -6), 1)
    items = []
    for pr in lvl.flat:
        items.append((pr.sort_y, pr))
    for pr in lvl.props:
        if pr.visible(cx, cy):
            items.append((pr.sort_y, pr))
    for n in lvl.npcs:
        items.append((n.sort_y, n))
    for e in lvl.enemies:
        items.append((e.sort_y, e))
    for a in lvl.allies:
        items.append((a.sort_y, a))
    for pk in lvl.pickups:
        items.append((pk.sort_y, pk))
    for pj in lvl.projectiles:
        items.append((pj.sort_y, pj))
    for f in lvl.fx:
        items.append((f.sort_y, f))
    items.append((p.sort_y, p))
    items.sort(key=lambda a: a[0])
    for _, o in items:
        o.draw_shadow(cv, cx, cy) if hasattr(o, "draw_shadow") else None
    for _, o in items:
        o.draw(cv, cx, cy, t)
    # ---- lighting: tint multiply, glows, vignette --------------------------------------------
    tn = tint_for(lvl)
    cv.fill(tn, special_flags=pygame.BLEND_MULT)
    dark = clamp((255 - (tn[0] + tn[1] + tn[2]) / 3.0) / 110.0, 0.0, 1.0)
    glv = 6 if lvl.indoor else int(round(8 * dark))
    if glv > 0:
        for pr in lvl.props:
            if pr.glows and pr.visible(cx, cy):
                for (dx, dy, kind) in pr.glows:
                    gl = glow(kind, glv)
                    r_ = gl.get_width() // 2
                    cv.blit(gl, (int(pr.x * T) + dx - r_ - cx, int(pr.y * T) + dy - r_ - cy), special_flags=pygame.BLEND_ADD)
        if lvl.flies and dark > 0.15:
            for i in range(16):
                fx_ = (math.sin(t * 0.5 + i * 7.1) * 90 + i * 37) % (lvl.w * T)
                fy_ = (math.cos(t * 0.4 + i * 3.3) * 60 + i * 61) % (lvl.h * T)
                gx, gy = int(fx_ - cx), int(fy_ - cy)
                if 0 < gx < W and 0 < gy < H:
                    cv.blit(glow("firefly", max(2, glv)), (gx - 7, gy - 7), special_flags=pygame.BLEND_ADD)
                    cv.fill((200, 255, 130), (gx, gy, 1, 1))
        pg = glow("lamp", max(2, glv // 2 + 1))
        r_ = pg.get_width() // 2
        cv.blit(pg, (ph[0] - r_ - cx, ph[1] - 10 - r_ - cy), special_flags=pygame.BLEND_ADD)
    if lvl.fog:
        fs = fog_surface()
        off = int(t * 6) % (W * 2)
        cv.blit(fs, (-off, 0))
        cv.blit(fs, (W * 2 - off, 0))
    if _vig is None:
        _vig = make_vignette()
    cv.blit(_vig, (0, 0))



# ============================================================================
#  STATES: language / title / menus / dialog / shop / pause / world / ending
# ============================================================================
SPEAKER_SPR = {}


def speaker_sprite(spk):
    name = spk[1] if isinstance(spk, tuple) else spk
    m = {"Arian": ("k", None), "Commander Bahram": ("n", "commander"), "Blacksmith Rustam": ("n", "smith"), "Trainer Sohrab": ("n", "trainer"),
         "Sergeant Peyman": ("n", "commander"), "Old Librarian": ("n", "scholar"), "Healer Azar": ("n", "healer"), "Farmer": ("n", "villager"),
         "Villager": ("n", "villager2"), "Guard": ("n", "guard"), "Wounded Soldier": ("n", "wounded"), "Captain Garan": ("n", "captain"),
         "Minister Shapur": ("n", "minister"), "Vorkan": ("n", "vorkan"), "Liana": ("n", "princess"), "Seer Mahan": ("n", "seer"),
         "Hermit Parviz": ("n", "hermit"), "Gor the Warden": ("n", "warden"), "Prisoner": ("n", "prisoner"), "The Black Jailer": ("n", "jailer")}
    k = m.get(name)
    if not k:
        return None
    if k[0] == "k":
        return knight_sprite("down", "idle", 0)
    return npc_frame(k[1], "down", -1)


def scene_backdrop(cv, t, dawn=False):
    for y in range(0, H, 2):
        k = y / float(H)
        c = lerp_c(C('f6b87a'), C('8ac4f0'), 1 - k) if dawn else lerp_c(C('121a3c'), C('4a3a68'), k)
        cv.fill(c, (0, y, W, 2))
    rr = random.Random(2)
    if not dawn:
        for i in range(50):
            x, y = rr.randrange(W), rr.randrange(100)
            if (int(t * 2) + i) % 5:
                cv.set_at((x, y), (230, 230, 255))
        pygame.draw.circle(cv, C('f0ecd0'), (250, 34), 13)
        pygame.draw.circle(cv, C('d8d2b0'), (246, 31), 3)
    else:
        pygame.draw.circle(cv, C('fff0b0'), (160, 80), 22)
    base = C('2a2640') if not dawn else C('7a6a90')
    pygame.draw.polygon(cv, base, [(0, 130), (30, 96), (60, 124), (95, 84), (130, 120), (165, 98), (210, 130), (0, 134)])
    cb = C('1c1a30') if not dawn else C('6a5a80')
    cv.fill(cb, (215, 70, 80, 64))
    for i in range(6):
        cv.fill(cb, (215 + i * 14, 62, 8, 8))
    cv.fill(cb, (240, 36, 18, 34))
    pygame.draw.polygon(cv, cb, [(238, 36), (260, 36), (249, 20)])
    if int(t) % 3:
        cv.fill(C('ffd070'), (247, 50, 3, 5))
    gc = C('1e3a2e') if not dawn else C('5a9a52')
    pygame.draw.polygon(cv, gc, [(0, H), (0, 148), (100, 154), (210, 148), (W, 156), (W, H)])


def title_screen(g, s, t):
    cv = g.canvas
    scene_backdrop(cv, t)
    k = knight_sprite("down", "idle", int(t * 2.2) % 4, glint=int(t) % 4 == 0)
    k = pygame.transform.scale(k, (k.get_width() * 2, k.get_height() * 2))
    cv.blit(k, (70, 156 - k.get_height()))
    pygame.transform.scale(cv, (SW, SH), s)
    f = pygame.font.Font(None, 118)
    f.set_bold(True)
    img = f.render(GAME_TITLE, True, GOLDC)
    sh = f.render(GAME_TITLE, True, BOX_OUT)
    r = img.get_rect(center=(640, 150))
    for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5), (6, 6)):
        s.blit(sh, (r.x + dx, r.y + dy))
    s.blit(img, r)
    draw_text(s, "تیغه آرالان" if LANG == "fa" else "A pixel-art adventure", 58 if LANG == "fa" else 30, CREAM, (640, 238), mirror=False)


class LanguageState(State):
    def __init__(self, g, first=True):
        super().__init__(g)
        self.first = first
        self.t = 0.0
        self.menu = ListMenu([dict(label="فارسی", fn=lambda: self.pick("fa")), dict(label="English", fn=lambda: self.pick("en"))],
                             640, 420, 80, 40, 520)

    def pick(self, code):
        g = self.g
        g.settings["lang"], g.settings["lang_set"] = code, True
        set_lang(code)
        g.save.save_settings(g.settings)
        if self.first:
            g.to_menu()
        else:
            g.pop()

    def event(self, e):
        self.menu.event(e)

    def update(self, dt):
        self.t += dt

    def draw(self, s):
        title_screen(self.g, s, self.t)
        draw_text(s, "Language / زبان", 34, CREAM, (640, 330), mirror=False)
        self.menu.draw(s)


class TitleState(State):
    pass


class MenuState(State):
    def __init__(self, g):
        super().__init__(g)
        self.t = 0.0
        has = g.save.latest() is not None
        self.menu = ListMenu([
            dict(label=TT("بازی جدید", "New Game"), fn=lambda: g.push(SlotState(g, "new"))),
            dict(label=TT("ادامه", "Continue"), fn=self.cont, enabled=has),
            dict(label=TT("بارگذاری", "Load Game"), fn=lambda: g.push(SlotState(g, "load"))),
            dict(label=TT("تنظیمات", "Settings"), fn=lambda: g.push(SettingsState(g))),
            dict(label=TT("خروج", "Quit"), fn=g.quit),
        ], 640, 400, 58, 30, 420)

    def cont(self):
        s = self.g.save.latest()
        if s is not None:
            self.g.load_game(s)

    def event(self, e):
        self.menu.event(e)

    def update(self, dt):
        self.t += dt

    def draw(self, s):
        title_screen(self.g, s, self.t)
        self.menu.draw(s)


class SlotState(State):
    def __init__(self, g, mode):
        super().__init__(g)
        self.mode, self.sel = mode, 0

    def rect(self, i):
        return pygame.Rect(240, 190 + i * 150, 800, 130)

    def choose(self):
        g = self.g
        if self.mode == "new":
            g.push(DifficultyState(g, self.sel))
        elif g.save.read(self.sel):
            g.load_game(self.sel)
        else:
            g.toast(TT("این اسلات خالی است.", "This slot is empty."))

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.g.pop()
            elif e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % 3
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % 3
            elif e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                self.choose()
        elif e.type == pygame.MOUSEMOTION:
            for i in range(3):
                if self.rect(i).collidepoint(e.pos):
                    self.sel = i
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i in range(3):
                if self.rect(i).collidepoint(e.pos):
                    self.sel = i
                    self.choose()

    def draw(self, s):
        s.fill((34, 24, 30))
        draw_text(s, TT("بازی جدید — یک اسلات انتخاب کن", "New Game - choose a slot") if self.mode == "new" else TT("بارگذاری بازی", "Load Game"), 42, CREAM, (640, 100))
        for i in range(3):
            r = self.rect(i)
            pbox(s, r, BOX_FILL if i != self.sel else (255, 238, 170))
            d = self.g.save.read(i)
            draw_text(s, TT("اسلات %s" % num(i + 1), "Slot %d" % (i + 1)), 32, BOX_TXT, (r.right - 36, r.top + 22), "topright", False)
            if d:
                ch = clamp(d.get("chapter", 0), 0, len(CHAPTERS) - 1)
                draw_text(s, TT("چپتر %s — %s" % (num(ch + 1), CHAPTERS[ch]["title"][0]), "Chapter %d - %s" % (ch + 1, CHAPTERS[ch]["title"][1])), 26, BOX_TXT, (r.right - 36, r.top + 64), "topright", False)
                pl = d.get("player", {})
                dn = DIFFS[clamp(d.get("settings", {}).get("diff", 1), 0, 2)]["name"]
                info = TT("سکه: %s   ارتش: %s   سختی: %s" % (num(pl.get("coins", 0)), num(pl.get("army", 0)), dn[0]),
                          "Coins: %d   Army: %d   Difficulty: %s" % (pl.get("coins", 0), pl.get("army", 0), dn[1]))
                draw_text(s, info, 22, (120, 90, 70), (r.right - 36, r.top + 98), "topright", False)
            else:
                draw_text(s, TT("خالی", "Empty"), 28, (140, 120, 100), r.center, "center", False)
        if self.mode == "new" and self.g.save.read(self.sel):
            draw_text(s, TT("هشدار: اسلات انتخابی بازنویسی می‌شود.", "Warning: the selected slot will be overwritten."), 22, (255, 140, 110), (640, 660))
        draw_text(s, "Esc", 20, (200, 190, 170), (640, 692))


class DifficultyState(State):
    def __init__(self, g, slot):
        super().__init__(g)
        self.slot = slot
        self.menu = ListMenu([dict(label=(lambda i=i: DIFFS[i]["name"]), fn=(lambda i=i: self.pick(i))) for i in range(3)], 640, 300, 84, 38, 520)
        self.menu.sel = g.settings.get("diff", 1)

    def pick(self, i):
        self.g.settings["diff"] = i
        self.g.save.save_settings(self.g.settings)
        self.g.new_game(self.slot)

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.g.pop()
        else:
            self.menu.event(e)

    def draw(self, s):
        s.fill((34, 24, 30))
        draw_text(s, TT("درجه‌ی سختی", "Select difficulty"), 50, CREAM, (640, 110))
        self.menu.draw(s)
        pbox(s, (260, 520, 760, 110))
        draw_text(s, DIFFS[self.menu.sel]["desc"], 26, BOX_TXT, (640, 575), "center", False)


class SettingsState(State):
    def __init__(self, g, in_game=False):
        super().__init__(g)
        st = g.settings

        def vol(key):
            def adj(d):
                st[key] = round(clamp(st[key] + 0.1 * d, 0, 1), 2)
                g.apply_settings()
            return adj

        def tog(key):
            def f(d=0):
                st[key] = not st[key]
                g.apply_settings()
            return f

        def lang(d=0):
            set_lang("en" if st["lang"] == "fa" else "fa")
            st["lang"] = LANG
            g.apply_settings()

        def tch(d):
            st["touch"] = (st.get("touch", 0) + (1 if d >= 0 else -1)) % 3
            g.apply_settings()

        def dif(d):
            st["diff"] = (st["diff"] + (1 if d >= 0 else -1)) % 3
            g.apply_settings()
        self.menu = ListMenu([
            dict(label=lambda: (("صدای کلی: " + num(int(st["master"] * 100)) + "٪") if LANG == "fa" else "Master volume: %d%%" % int(st["master"] * 100)), adjust=vol("master"), fn=lambda: None),
            dict(label=lambda: (("جلوه‌های صوتی: " + num(int(st["sfx"] * 100)) + "٪") if LANG == "fa" else "Sound effects: %d%%" % int(st["sfx"] * 100)), adjust=vol("sfx"), fn=lambda: None),
            dict(label=lambda: ("تمام‌صفحه: " + ("روشن" if st["fullscreen"] else "خاموش")) if LANG == "fa" else "Fullscreen: " + ("on" if st["fullscreen"] else "off"), adjust=tog("fullscreen"), fn=tog("fullscreen")),
            dict(label=lambda: ("نمایش FPS: " + ("روشن" if st["fps"] else "خاموش")) if LANG == "fa" else "Show FPS: " + ("on" if st["fps"] else "off"), adjust=tog("fps"), fn=tog("fps")),
            dict(label=lambda: ("زبان: فارسی  (English)" if LANG == "fa" else "Language: English  (فارسی)"), adjust=lang, fn=lang),
            dict(label=lambda: ("سختی: " + DIFFS[st["diff"]]["name"][0]) if LANG == "fa" else "Difficulty: " + DIFFS[st["diff"]]["name"][1], adjust=dif, fn=lambda: dif(1)),
            dict(label=lambda: (("کنترل لمسی: " + ["خودکار", "روشن", "خاموش"][st.get("touch", 0)]) if LANG == "fa" else "Touch controls: " + ["auto", "on", "off"][st.get("touch", 0)]), adjust=tch, fn=lambda: tch(1)),
            dict(label=TT("بازگشت", "Back"), fn=self.back),
        ], 640, 205, 60, 28, 700)

    def back(self):
        self.g.save.save_settings(self.g.settings)
        self.g.pop()

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.back()
        else:
            self.menu.event(e)

    def draw(self, s):
        s.fill((34, 24, 30))
        draw_text(s, TT("تنظیمات", "Settings"), 52, CREAM, (640, 100))
        self.menu.draw(s)
        draw_text(s, TT("با کلیدهای جهت‌دار مقدار را تغییر بده", "Use the arrow keys to change a value"), 20, (200, 190, 170), (640, 685))


class HelpState(State):
    ROWS = [("W A S D", TT("حرکت", "Move")), ("J / Click", TT("ضربه و کمبو (سه ضربه‌ی پیاپی)", "Attack and combo (3 hits)")),
            ("K / R-Click", TT("ضربه‌ی سنگین", "Heavy attack")), ("Space", TT("دش (وسط دش J = حمله‌ی دویدن)", "Dash (J mid-dash = dash attack)")),
            ("L / Shift", TT("بلاک (نگه‌داشتن) / پاری (لحظه‌ی برخورد)", "Block (hold) / parry (just before a hit)")),
            ("E / Enter", TT("گفتگو، ورود به ساختمان، صندوق", "Talk, enter buildings, open chests")),
            ("F", TT("فرمان ارتش: دنبال‌کردن / حمله", "Army: follow / charge")),
            ("V", TT("بازگشت به دهکده (خرج سکه‌ها)", "Return to the village (spend coins)")),
            ("Esc", TT("توقف", "Pause")), ("F11", TT("تمام‌صفحه", "Fullscreen"))]

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self.g.pop()

    def draw(self, s):
        s.fill((34, 24, 30))
        draw_text(s, TT("راهنمای کلیدها", "Controls"), 50, CREAM, (640, 80))
        pbox(s, (180, 130, 920, 520))
        for i, (k, d) in enumerate(self.ROWS):
            y = 180 + i * 46
            draw_text(s, d, 26, BOX_TXT, (1040, y), "midright", False)
            draw_text(s, k, 26, (150, 90, 40), (260, y), "midleft", False, mirror=True)
        draw_text(s, TT("برای بازگشت کلیدی را فشار بده", "Press any key to return"), 20, (200, 190, 170), (640, 690))


class IntroState(State):
    def __init__(self, g):
        super().__init__(g)
        self.i, self.chars, self.hold, self.fade = 0, 0.0, 0.0, 0.0

    def cur(self):
        return L(INTRO_LINES[self.i])

    def finish_line(self):
        return self.i >= len(INTRO_LINES) or self.chars >= len(self.cur())

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                self.i = len(INTRO_LINES)
            elif not self.finish_line():
                self.chars = len(self.cur())
            else:
                self.hold = 99

    def update(self, dt):
        if self.i >= len(INTRO_LINES):
            self.fade += dt
            if self.fade > 0.8:
                self.g.set(ChapterCardState(self.g, 0))
            return
        if not self.finish_line():
            self.chars += dt * 28
        else:
            self.hold += dt
            if self.hold > 1.3:
                self.i += 1
                self.chars, self.hold = 0.0, 0.0

    def draw(self, s):
        s.fill((8, 6, 12))
        n = min(self.i + 1, len(INTRO_LINES))
        for k in range(n):
            full = L(INTRO_LINES[k])
            y = 110 + k * 108
            lines = wrap_text(full, 30, 1000)
            shown = int(self.chars) if k == self.i else 10 ** 6
            col = CREAM if k == self.i else (150, 140, 130)
            acc = 0
            for j, ln in enumerate(lines):
                part = ln[:max(0, shown - acc)]
                acc += len(ln) + 1
                if part:
                    draw_text(s, part, 30, col, (1140, y + j * 42), "topright", True, k != self.i or shown >= 10 ** 6)
        if self.i >= len(INTRO_LINES):
            ov = pygame.Surface((SW, SH))
            ov.set_alpha(int(255 * clamp(self.fade / 0.8, 0, 1)))
            s.blit(ov, (0, 0))
        draw_text(s, TT("کلیدی را برای ادامه فشار بده", "Press a key to continue"), 18, (120, 110, 110), (640, 696))


class ChapterCardState(State):
    def __init__(self, g, idx):
        super().__init__(g)
        self.idx, self.t, self.chars = idx, 0.0, 0.0
        self.ch = CHAPTERS[idx]

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN) and self.t > 1.0:
            if self.chars < len(L(self.ch["text"])):
                self.chars = len(L(self.ch["text"]))
            else:
                self.t = max(self.t, 5.0)

    def update(self, dt):
        self.t += dt
        if self.t > 1.2:
            self.chars += dt * 36
        if self.t > 5.6:
            self.g.begin_chapter(self.idx)

    def draw(self, s):
        s.fill((8, 6, 12))
        a = clamp(self.t / 0.9, 0, 1) * (1.0 - clamp((self.t - 4.9) / 0.7, 0, 1))
        c = lambda col: tuple(int(v * a) for v in col)
        draw_text(s, TT("چپتر %s" % num(self.idx + 1), "Chapter %d" % (self.idx + 1)), 38, c((200, 170, 110)), (640, 180), shadow=False, mirror=False)
        draw_text(s, self.ch["title"], 64, c(GOLDC), (640, 262), shadow=False, mirror=False)
        pygame.draw.line(s, c((200, 170, 110)), (400, 320), (880, 320), 3)
        shown, acc = int(self.chars), 0
        for j, ln in enumerate(wrap_text(self.ch["text"], 28, 860)):
            part = ln[:max(0, shown - acc)]
            acc += len(ln) + 1
            if part:
                draw_text(s, part, 28, c(CREAM), (1060, 370 + j * 44), "topright", False, False)


class DialogState(State):
    transparent = True

    def __init__(self, g, lines, cb=None):
        super().__init__(g)
        self.lines, self.cb, self.i, self.chars, self.t = lines, cb, 0, 0.0, 0.0
        self.wrapped = [wrap_text(tx, 27, 790) for (_, tx) in lines]

    def total(self):
        return len(L(self.lines[self.i][1]))

    def finish(self):
        self.g.pop()
        if self.cb:
            self.cb()

    def advance(self):
        if self.chars < self.total():
            self.chars = self.total()
        else:
            AUDIO.play("click")
            self.i += 1
            self.chars = 0.0
            if self.i >= len(self.lines):
                self.finish()

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.advance()
            elif e.key == pygame.K_ESCAPE:
                self.finish()
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.advance()

    def update(self, dt):
        self.t += dt
        if self.i < len(self.lines) and self.chars < self.total():
            self.chars += dt * 55

    def draw(self, s):
        if self.i >= len(self.lines):
            return
        pbox(s, (50, 470, 1180, 226))
        spk, tx = self.lines[self.i]
        spr = speaker_sprite(spk)
        if spr is not None:
            big = pygame.transform.scale(spr, (spr.get_width() * 4, spr.get_height() * 4))
            bx = 80 if LANG == "fa" else SW - 80 - big.get_width()
            s.blit(big, (bx, 470 + 226 - 24 - big.get_height()))
        pbox(s, mrect(930, 446, 300, 46), (255, 238, 170))
        draw_text(s, spk, 28, BOX_TXT, (1080, 469), "center", False)
        shown, acc = int(self.chars), 0
        for j, ln in enumerate(self.wrapped[self.i]):
            part = ln[:max(0, shown - acc)]
            acc += len(ln) + 1
            if part:
                draw_text(s, part, 27, BOX_TXT, (1196, 512 + j * 40), "topright", False, False)
        if self.chars >= self.total() and int(self.t * 2) % 2 == 0:
            draw_text(s, "▼", 24, (150, 90, 40), (330, 668), "midleft", False)


class PauseState(State):
    transparent = True

    def __init__(self, g):
        super().__init__(g)
        self.menu = ListMenu([
            dict(label=TT("ادامه‌ی بازی", "Resume"), fn=g.pop),
            dict(label=self.village_label, fn=self.village, always=True),
            dict(label=TT("ذخیره‌ی بازی", "Save game"), fn=self.save),
            dict(label=TT("تنظیمات", "Settings"), fn=lambda: g.push(SettingsState(g))),
            dict(label=TT("راهنمای کلیدها", "Controls"), fn=lambda: g.push(HelpState(g))),
            dict(label=TT("منوی اصلی", "Main menu"), fn=g.to_menu),
        ], 640, 250, 62, 30, 520)

    def village_label(self):
        if self.g.level and self.g.level.id == "hub":
            return TT("بازگشت به سفر", "Return to the journey")
        return TT("بازگشت به دهکده", "Return to village")

    def village(self):
        ok, why = self.g.can_visit_village()
        if not ok:
            self.g.toast(why)
            return
        self.g.pop()
        self.g.visit_village()

    def save(self):
        self.g.toast(TT("بازی ذخیره شد.", "Game saved.") if self.g.save_now() else TT("ذخیره ناموفق بود!", "Save failed!"))

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_p):
            self.g.pop()
        else:
            self.menu.event(e)

    def draw(self, s):
        ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
        ov.fill((20, 10, 20, 170))
        s.blit(ov, (0, 0))
        draw_text(s, TT("توقف", "Paused"), 54, CREAM, (640, 150))
        self.menu.draw(s)
        ok, why = self.g.can_visit_village()
        if not ok:
            draw_text(s, why, 20, (255, 190, 150), (640, 650))


class ShopState(State):
    transparent = True

    def __init__(self, g):
        super().__init__(g)
        items = []
        for key, title, desc in UPGRADES:
            items.append(dict(label=(lambda k=key, t=title: self.lab(k, t)), fn=(lambda k=key: self.buy(k)),
                              enabled=(lambda k=key: getattr(g.player, k) < MAX_UP)))
        items.append(dict(label=TT("خروج", "Leave"), fn=g.pop))
        self.menu = ListMenu(items, 640, 250, 62, 28, 900)

    def cost(self, k):
        return 40 + 30 * getattr(self.g.player, k)

    def lab(self, k, t):
        lv = getattr(self.g.player, k)
        if lv >= MAX_UP:
            return TT("%s — سطح %s از %s (کامل)" % (t[0], num(lv), num(MAX_UP)), "%s - level %d/%d (max)" % (t[1], lv, MAX_UP))
        return TT("%s — سطح %s — %s سکه" % (t[0], num(lv), num(self.cost(k))), "%s - level %d - %d coins" % (t[1], lv, self.cost(k)))

    def buy(self, k):
        p = self.g.player
        c = self.cost(k)
        if getattr(p, k) >= MAX_UP:
            return
        if p.coins < c:
            self.g.toast(TT("سکه‌ی کافی نداری!", "Not enough coins!"))
            return
        p.coins -= c
        setattr(p, k, getattr(p, k) + 1)
        p.recalc()
        if k == "armor":
            p.heal(25)
        AUDIO.play("coin")
        self.g.toast(TT("ارتقا انجام شد!", "Upgraded!"))

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.g.pop()
        else:
            self.menu.event(e)

    def draw(self, s):
        ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
        ov.fill((20, 10, 20, 190))
        s.blit(ov, (0, 0))
        pbox(s, (140, 80, 1000, 560), (240, 224, 196))
        draw_text(s, TT("آهنگری رستم", "Rustam's Smithy"), 46, BOX_TXT, (640, 140), "center", False)
        draw_text(s, TT("سکه‌ها: %s" % num(self.g.player.coins), "Coins: %d" % self.g.player.coins), 28, (150, 90, 40), (1060, 190), "midright", False)
        self.menu.draw(s)
        if self.menu.sel < len(UPGRADES):
            draw_text(s, UPGRADES[self.menu.sel][2], 24, (80, 100, 140), (640, 590), "center", False)


class BarracksState(State):
    transparent = True

    def __init__(self, g):
        super().__init__(g)
        self.menu = ListMenu([
            dict(label=TT("استخدام یک سرباز (۲۵ سکه)", "Recruit a soldier (25 coins)"), fn=self.recruit),
            dict(label=lambda: TT("فرمان ارتش: " + ("حمله به دشمنان" if g.army_mode == "charge" else "دنبال‌کردن"),
                                  "Army command: " + ("charge" if g.army_mode == "charge" else "follow")), fn=self.mode),
            dict(label=TT("خروج", "Leave"), fn=g.pop),
        ], 640, 300, 66, 28, 760)

    def recruit(self):
        p = self.g.player
        if p.army >= p.army_cap():
            self.g.toast(TT("ظرفیت ارتش پر است. پرچم را ارتقا بده.", "Army is full. Upgrade the banner."))
        elif p.coins < 25:
            self.g.toast(TT("سکه‌ی کافی نداری!", "Not enough coins!"))
        else:
            p.coins -= 25
            p.army += 1
            AUDIO.play("coin")
            self.g.toast(TT("یک سرباز به ارتش پیوست!", "A soldier joined your army!"))

    def mode(self):
        self.g.army_mode = "charge" if self.g.army_mode == "follow" else "follow"

    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.g.pop()
        else:
            self.menu.event(e)

    def draw(self, s):
        ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
        ov.fill((20, 10, 20, 190))
        s.blit(ov, (0, 0))
        pbox(s, (190, 100, 900, 500), (240, 224, 196))
        p = self.g.player
        draw_text(s, TT("پادگان آرالان", "Aralan Barracks"), 46, BOX_TXT, (640, 160), "center", False)
        draw_text(s, TT("ارتش: %s از %s    سکه: %s" % (num(p.army), num(p.army_cap()), num(p.coins)),
                        "Army: %d of %d    Coins: %d" % (p.army, p.army_cap(), p.coins)), 28, (150, 90, 40), (640, 230), "center", False)
        self.menu.draw(s)
        draw_text(s, TT("در میدان نبرد با کلید F فرمان ارتش را عوض کن.", "In battle, press F to change the army command."), 22, (80, 100, 140), (640, 540), "center", False)


class FadeState(State):
    transparent = True

    def __init__(self, g, cb):
        super().__init__(g)
        self.cb, self.t, self.done = cb, 0.0, False

    def update(self, dt):
        self.t += dt
        if not self.done and self.t >= 0.25:
            self.done = True
            self.cb()
        if self.t >= 0.5:
            self.g.pop_state(self)

    def draw(self, s):
        a = 1.0 - abs(self.t - 0.25) / 0.25
        ov = pygame.Surface((SW, SH))
        ov.set_alpha(int(255 * clamp(a, 0, 1)))
        s.blit(ov, (0, 0))


class GameOverState(State):
    transparent = True

    def __init__(self, g):
        super().__init__(g)
        self.t = 0.0
        self.menu = ListMenu([dict(label=TT("تلاش دوباره", "Try again"), fn=g.retry_chapter), dict(label=TT("منوی اصلی", "Main menu"), fn=g.to_menu)], 640, 420, 66, 34, 460)

    def event(self, e):
        if self.t > 0.6:
            self.menu.event(e)

    def update(self, dt):
        self.t += dt

    def draw(self, s):
        ov = pygame.Surface((SW, SH), pygame.SRCALPHA)
        ov.fill((60, 8, 20, int(205 * clamp(self.t / 0.8, 0, 1))))
        s.blit(ov, (0, 0))
        draw_text(s, TT("آریان سقوط کرد...", "Arian has fallen..."), 62, (255, 120, 120), (640, 230))
        draw_text(s, TT("اما تیغه‌ی آرالان هنوز خاموش نشده است.", "But the Blade of Aralan is not yet extinguished."), 26, CREAM, (640, 300))
        pen = {0: 0, 1: 10, 2: 25}[self.g.settings["diff"]]
        if pen:
            draw_text(s, TT("جریمه: %s٪ از سکه‌ها" % num(pen), "Penalty: %d%% of your coins" % pen), 22, (255, 200, 150), (640, 345))
        if self.t > 0.6:
            self.menu.draw(s)


class EndingState(State):
    def __init__(self, g):
        super().__init__(g)
        self.t, self.i, self.chars, self.hold, self.done = 0.0, 0, 0.0, 0.0, False
        AUDIO.play("win")

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            if self.done:
                self.g.to_menu()
            elif self.i < len(ENDING_LINES):
                if self.chars < len(L(ENDING_LINES[self.i])):
                    self.chars = len(L(ENDING_LINES[self.i]))
                else:
                    self.hold = 99

    def update(self, dt):
        self.t += dt
        if self.done:
            return
        if self.i >= len(ENDING_LINES):
            self.done = True
            return
        if self.chars < len(L(ENDING_LINES[self.i])):
            self.chars += dt * 24
        else:
            self.hold += dt
            if self.hold > 2.4:
                self.i += 1
                self.chars, self.hold = 0.0, 0.0

    def draw(self, s):
        cv = self.g.canvas
        scene_backdrop(cv, self.t, True)
        k = pygame.transform.scale(knight_sprite("right", "idle", int(self.t * 2.2) % 4), (92, 108))
        pr = pygame.transform.scale(npc_frame("princess", "left", -1), (54, 81))
        cv.blit(k, (90, 150 - k.get_height()))
        cv.blit(pr, (170, 152 - pr.get_height()))
        for i in range(7):
            hx = 150 + math.sin(self.t * 1.3 + i * 1.7) * 26
            hy = 100 - ((self.t * 14 + i * 19) % 80)
            for (dx, dy) in ((-2, 0), (-1, -1), (1, -1), (2, 0), (-1, 0), (0, 0), (1, 0), (0, 1)):
                cv.fill(C('e8486a'), (int(hx) + dx, int(hy) + dy, 1, 1))
        pygame.transform.scale(cv, (SW, SH), s)
        ov = pygame.Surface((SW, 190), pygame.SRCALPHA)
        ov.fill((20, 10, 20, 180))
        s.blit(ov, (0, SH - 190))
        if self.done:
            draw_text(s, TT("پایان", "The End"), 80, GOLDC, (640, 560))
            draw_text(s, GAME_TITLE_FA + " — " + GAME_TITLE if LANG == "fa" else GAME_TITLE, 28, CREAM, (640, 625), mirror=False)
            draw_text(s, TT("برای بازگشت به منو کلیدی را فشار بده", "Press a key to return to the menu"), 20, (200, 190, 170), (640, 676))
        elif self.i < len(ENDING_LINES):
            full = L(ENDING_LINES[self.i])
            shown, acc = int(self.chars), 0
            for j, part in enumerate(wrap_text(full, 32, 1000)):
                p_ = part[:max(0, shown - acc)]
                acc += len(part) + 1
                if p_:
                    draw_text(s, p_, 32, CREAM, (1140, 570 + j * 44), "topright", True, False)



# ============================================================================
#  TOUCH CONTROLS (phones / tablets): joystick circle + attack, heavy, parry, dodge
#  Shown automatically on Android (or after the first finger touch); hidden on PC.
#  Settings -> "Touch controls": Auto / On / Off.     Test on PC:  python main.py --mobile
# ============================================================================
_TCACHE = {}


def circle_surf(r, col, alpha, ring=True):
    key = (r, col, alpha, ring)
    s = _TCACHE.get(key)
    if s is None:
        s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(s, col + (alpha,), (r + 2, r + 2), r)
        if ring:
            pygame.draw.circle(s, (255, 255, 255, min(255, alpha + 90)), (r + 2, r + 2), r, 3)
        _TCACHE[key] = s
    return s


class TouchControls:
    STICK_R = 105
    DEFAULT_BASE = (190, 538)
    BTN = {"attack": (1112, 538, 72), "heavy": (962, 622, 54), "parry": (996, 438, 54), "dodge": (1196, 392, 54),
           "interact": (840, 586, 46), "army": (1228, 238, 32), "pause": (640, 46, 30)}
    COLORS = {"attack": (220, 70, 70), "heavy": (232, 140, 50), "parry": (70, 140, 230), "dodge": (80, 200, 110),
              "interact": (240, 210, 90), "army": (170, 110, 220), "pause": (200, 200, 210)}
    LABELS = {"attack": TT("ضربه", "Attack"), "heavy": TT("ضربه سنگین", "Heavy"), "parry": TT("پری", "Parry"),
              "dodge": TT("جاخالی", "Dodge"), "interact": TT("تعامل", "Use"), "army": TT("ارتش", "Army")}

    def __init__(self, g):
        self.g = g
        self.seen = False
        self.fingers = {}
        self.base = list(self.DEFAULT_BASE)
        self.stick = (0.0, 0.0)
        self.block_held = False
        self.last_finger_t = -9.0

    @property
    def enabled(self):
        m = self.g.settings.get("touch", 0)
        return m == 1 or (m == 0 and (FORCE_MOBILE or self.seen))

    def recent(self):
        return self.g.time - self.last_finger_t < 0.45

    def reset(self):
        self.fingers.clear()
        self.stick = (0.0, 0.0)
        self.block_held = False
        self.base = list(self.DEFAULT_BASE)

    def move_vec(self):
        sx, sy = self.stick
        m = math.hypot(sx, sy)
        if m < 0.22:
            return (0.0, 0.0)
        return (sx / m, sy / m)

    def to_logical(self, e):
        try:
            ww, wh = pygame.display.get_window_size()
        except Exception:
            ww, wh = SW, SH
        sc = min(ww / float(SW), wh / float(SH))
        ox, oy = (ww - SW * sc) / 2.0, (wh - SH * sc) / 2.0
        return (e.x * ww - ox) / sc, (e.y * wh - oy) / sc

    def visible_buttons(self):
        g = self.g
        ws = g.stack[-1]
        names = ["attack", "heavy", "parry", "dodge", "pause"]
        if isinstance(ws, WorldState):
            if ws.nearest_interact():
                names.append("interact")
            if g.level and not g.level.interior and g.player.army > 0:
                names.append("army")
        return names

    def hit_button(self, x, y):
        best, bd = None, 1e9
        for n in self.visible_buttons():
            cx, cy, r = self.BTN[n]
            d = math.hypot(x - cx, y - cy)
            if d <= r * 1.3 and d < bd:
                best, bd = n, d
        return best

    def post_mouse(self, kind, x, y):
        kw = dict(pos=(int(x), int(y)), synth=True)
        if kind == pygame.MOUSEMOTION:
            kw.update(rel=(0, 0), buttons=(0, 0, 0))
        else:
            kw.update(button=1)
        pygame.event.post(pygame.event.Event(kind, **kw))

    def start_stick(self, x, y):
        if math.hypot(x - self.base[0], y - self.base[1]) > self.STICK_R * 1.6:
            self.base = [x, y]
        self.update_stick(x, y)

    def update_stick(self, x, y):
        dx, dy = x - self.base[0], y - self.base[1]
        d = math.hypot(dx, dy)
        R = float(self.STICK_R)
        if d > R:
            dx, dy = dx * R / d, dy * R / d
        self.stick = (dx / R, dy / R)

    def handle(self, e):
        g = self.g
        self.last_finger_t = g.time
        self.seen = True
        x, y = self.to_logical(e)
        top = g.stack[-1]
        play = self.enabled and isinstance(top, WorldState) and not g.player.dead
        fid = getattr(e, "finger_id", 0)
        if e.type == pygame.FINGERDOWN:
            if play:
                name = self.hit_button(x, y)
                if name:
                    self.fingers[fid] = name
                    if name == "parry":
                        self.block_held = True
                    top.touch_action(name)
                elif x < SW * 0.5:
                    self.fingers[fid] = "stick"
                    self.start_stick(x, y)
                else:
                    self.fingers[fid] = None
            else:
                self.post_mouse(pygame.MOUSEMOTION, x, y)
                self.post_mouse(pygame.MOUSEBUTTONDOWN, x, y)
        elif e.type == pygame.FINGERMOTION:
            if self.fingers.get(fid) == "stick":
                self.update_stick(x, y)
            elif not play and not self.fingers:
                self.post_mouse(pygame.MOUSEMOTION, x, y)
        elif e.type == pygame.FINGERUP:
            k = self.fingers.pop(fid, "none")
            if k == "stick":
                self.stick = (0.0, 0.0)
                self.base = list(self.DEFAULT_BASE)
            elif k == "parry":
                self.block_held = False
            elif k == "none" and not play:
                self.post_mouse(pygame.MOUSEBUTTONUP, x, y)

    # ---- drawing -------------------------------------------------------------------------
    def icon(self, s, name, cx, cy, r):
        w = (255, 255, 255)
        k = r / 60.0
        if name == "attack":
            pygame.draw.line(s, w, (cx - 20 * k, cy + 22 * k), (cx + 22 * k, cy - 24 * k), max(3, int(7 * k)))
            pygame.draw.line(s, (255, 214, 90), (cx - 22 * k, cy + 6 * k), (cx - 6 * k, cy + 22 * k), max(3, int(6 * k)))
            pygame.draw.line(s, (255, 214, 90), (cx - 20 * k, cy + 22 * k), (cx - 28 * k, cy + 30 * k), max(3, int(6 * k)))
        elif name == "heavy":
            pygame.draw.line(s, w, (cx - 18 * k, cy + 22 * k), (cx + 20 * k, cy - 22 * k), max(4, int(10 * k)))
            pygame.draw.line(s, (255, 214, 90), (cx - 22 * k, cy + 6 * k), (cx - 6 * k, cy + 22 * k), max(3, int(6 * k)))
            pygame.draw.arc(s, w, (cx - 26 * k, cy - 26 * k, 52 * k, 52 * k), 0.4, 2.2, 3)
        elif name == "parry":
            pts = [(cx - 20 * k, cy - 22 * k), (cx + 20 * k, cy - 22 * k), (cx + 20 * k, cy + 2 * k), (cx, cy + 26 * k), (cx - 20 * k, cy + 2 * k)]
            pygame.draw.polygon(s, w, pts)
            pygame.draw.polygon(s, (60, 110, 200), [(cx - 12 * k, cy - 14 * k), (cx + 12 * k, cy - 14 * k), (cx + 12 * k, cy), (cx, cy + 16 * k), (cx - 12 * k, cy)])
        elif name == "dodge":
            for i in range(2):
                ox = (i - 0.5) * 22 * k
                pygame.draw.lines(s, w, False, [(cx + ox - 8 * k, cy - 18 * k), (cx + ox + 8 * k, cy), (cx + ox - 8 * k, cy + 18 * k)], max(3, int(7 * k)))
        elif name == "pause":
            pygame.draw.rect(s, w, (cx - 9, cy - 11, 6, 22))
            pygame.draw.rect(s, w, (cx + 3, cy - 11, 6, 22))
        else:
            draw_text(s, "E" if name == "interact" else "F", int(40 * k), w, (cx, cy), "center", True, True, False)

    def draw(self, s):
        if not self.enabled:
            return
        down = set(v for v in self.fingers.values() if v and v != "stick")
        bx, by = self.base
        R = self.STICK_R
        s.blit(circle_surf(R, (255, 255, 255), 50), (bx - R - 2, by - R - 2))
        sx, sy = self.stick
        kx, ky = bx + sx * R, by + sy * R
        active = "stick" in self.fingers.values()
        s.blit(circle_surf(48, (255, 255, 255), 150 if active else 95), (kx - 50, ky - 50))
        for n in self.visible_buttons():
            cx, cy, r = self.BTN[n]
            col = self.COLORS[n]
            s.blit(circle_surf(r, col, 190 if n in down else 105), (cx - r - 2, cy - r - 2))
            self.icon(s, n, cx, cy, r)
            if n in self.LABELS:
                draw_text(s, self.LABELS[n], 18, (255, 255, 255), (cx, cy + r + 14), "center", True, True, False)


class WorldState(State):
    def __init__(self, g):
        super().__init__(g)
        self.death_t = 0.0
        self.area_t = 3.0
        self.hint_t = 14.0

    def nearest_interact(self):
        g, lvl, p = self.g, self.g.level, self.g.player
        best, bd = None, 99.0
        for n in lvl.npcs:
            if n.script:
                d = dist(p.x, p.y, n.x, n.y)
                if d < 1.9 and d < bd:
                    best, bd = (n.script, TT("گفتگو", "Talk"), n.x, n.y), d
        for pr in lvl.props:
            if pr.use:
                ix, iy = pr.interact_pos()
                d = dist(p.x, p.y, ix, iy)
                lim = 1.7 if pr.kind == "door" else 1.8
                if d < lim and d < bd:
                    lab = pr.label
                    if pr.kind == "door" and lab:
                        txt = TT("ورود: " + lab[0], "Enter: " + lab[1])
                    else:
                        txt = lab or TT("تعامل", "Use")
                    best, bd = ((lambda pr=pr: pr.use(g)), txt, pr.x, pr.y), d
        return best

    def event(self, e):
        g, p = self.g, self.g.player
        if e.type == pygame.KEYDOWN:
            k = e.key
            if k in (pygame.K_ESCAPE, pygame.K_p):
                g.push(PauseState(g))
            elif k == pygame.K_j:
                p.press_attack()
            elif k == pygame.K_k:
                p.press_heavy()
            elif k == pygame.K_SPACE:
                p.press_dash(Player.move_vec(pygame.key.get_pressed()))
            elif k in (pygame.K_l, pygame.K_LSHIFT):
                p.press_parry()
            elif k in (pygame.K_e, pygame.K_RETURN):
                it = self.nearest_interact()
                if it and not p.dead:
                    it[0]()
            elif k == pygame.K_v:
                ok, why = g.can_visit_village()
                if ok:
                    g.visit_village()
                else:
                    g.toast(why)
            elif k == pygame.K_f:
                g.army_mode = "charge" if g.army_mode == "follow" else "follow"
                g.toast(TT("فرمان ارتش: " + ("حمله!" if g.army_mode == "charge" else "دنبال‌کردن"),
                           "Army command: " + ("charge!" if g.army_mode == "charge" else "follow")))
        elif e.type == pygame.MOUSEBUTTONDOWN and not g.touch.enabled:
            if e.button == 1:
                p.press_attack()
            elif e.button == 3:
                p.press_heavy()

    def touch_action(self, name):
        g, p = self.g, self.g.player
        if p.dead:
            return
        if name == "attack":
            p.press_attack()
        elif name == "heavy":
            p.press_heavy()
        elif name == "dodge":
            tv = g.touch.move_vec()
            p.press_dash(tv if tv != (0.0, 0.0) else Player.move_vec(pygame.key.get_pressed()))
        elif name == "parry":
            p.press_parry()
        elif name == "interact":
            it = self.nearest_interact()
            if it:
                it[0]()
        elif name == "army":
            g.army_mode = "charge" if g.army_mode == "follow" else "follow"
            g.toast(TT("فرمان ارتش: " + ("حمله!" if g.army_mode == "charge" else "دنبال‌کردن"),
                       "Army command: " + ("charge!" if g.army_mode == "charge" else "follow")))
        elif name == "pause":
            g.push(PauseState(g))

    def update(self, dt):
        g = self.g
        lvl, p = g.level, g.player
        self.area_t = max(0.0, self.area_t - dt)
        self.hint_t = max(0.0, self.hint_t - dt)
        if g.hitstop > 0:
            g.hitstop -= dt
            return
        p.update(dt, lvl, pygame.key.get_pressed())
        lvl.update(dt, g)
        if p.dead:
            self.death_t += dt
            if self.death_t > 1.4:
                self.death_t = 0.0
                g.push(GameOverState(g))
            return
        for pt in lvl.portals:
            if lvl.in_rect(pt["rect"], p.x, p.y):
                g.use_portal(pt)
                return
        if lvl.exit_zone and lvl.in_rect(lvl.exit_zone, p.x, p.y):
            if lvl.exit_kind == "door":
                g.exit_interior()
                return
            if lvl.exit_kind == "hub_gate":
                g.leave_hub()
                return
            ok, msg = lvl.needs_met()
            if ok:
                g.complete_chapter()
                return
            g.toast(msg)
        if lvl.id == "training" and not g.flags_global.get("trained") and lvl.stats["combo"] >= 3 and lvl.stats["parry"] >= 3:
            g.flags_global["trained"] = True
            amt = int(60 * diff()["coins"])
            p.coins += amt
            AUDIO.play("coin")
            g.dialog([(SOHRAB, TT("عالی بود، آریان! کمبو و پاری هر دو در دستان توست.", "Excellent, Arian! Combos and parries are both yours now.")),
                      (SOHRAB, TT("این %s سکه پاداش توست. حالا برو آهنگر را ببین." % num(amt), "Here are %d coins as your reward. Now go see the smith." % amt))])

    # ---- drawing ----------------------------------------------------------------------
    def to_screen(self, x, y, lift=0):
        cx, cy = self.g.cam
        return int((x * T - cx) * 4), int((y * T - cy - lift) * 4)

    def draw(self, s):
        g = self.g
        render_world(g, g.canvas)
        pygame.transform.scale(g.canvas, (SW, SH), s)
        self.draw_labels(s)
        self.draw_hud(s)

    def draw_labels(self, s):
        g, lvl, p = self.g, self.g.level, self.g.player
        for (x, y, tx, lift) in lvl.labels:
            if dist(p.x, p.y, x, y) < 12:
                sx, sy = self.to_screen(x, y, lift - 8)
                if 0 < sx < SW and 0 < sy < SH:
                    draw_text(s, tx, 22, (255, 240, 190), (sx, sy), "center", True, mirror=False)
        for n in lvl.npcs:
            if dist(p.x, p.y, n.x, n.y) < 3.6:
                sx, sy = self.to_screen(n.x, n.y, 36)
                draw_text(s, n.name, 20, (230, 240, 255), (sx, sy), "center", True, mirror=False)
        it = self.nearest_interact()
        if it and not p.dead:
            sx, sy = self.to_screen(it[2], it[3], 48)
            w_ = render_text(it[1], 22, BOX_TXT).get_width()
            r = pygame.Rect(0, 0, w_ + 74, 40)
            r.center = (sx, sy)
            pbox(s, r, (255, 238, 170))
            pygame.draw.rect(s, BOX_OUT, (r.left + 10, r.top + 8, 24, 24))
            draw_text(s, "E", 20, CREAM, (r.left + 22, r.centery), "center", False, mirror=False)
            draw_text(s, it[1], 22, BOX_TXT, (r.left + 46 + w_ // 2, r.centery), "center", False, mirror=False)

    def draw_hud(self, s):
        g = self.g
        p, lvl = g.player, g.level
        # health / coins / army (top-right in Persian, top-left in English)
        box = mrect(SW - 372, 14, 358, 96)
        pbox(s, box, (60, 44, 48), BOX_OUT, BOX_MID, 225)
        bx = box.x
        bar = pygame.Rect(bx + 16, 26, 326, 26)
        pygame.draw.rect(s, (30, 14, 20), bar.inflate(4, 4))
        pygame.draw.rect(s, (110, 26, 38), bar)
        w_ = int(bar.w * clamp(p.hp / float(p.max_hp), 0, 1))
        pygame.draw.rect(s, (214, 58, 70), (bar.x, bar.y, w_, bar.h))
        pygame.draw.rect(s, (255, 140, 150), (bar.x, bar.y, w_, 6))
        draw_plain = lambda txt, sz, col, pos, anc: draw_text(s, txt, sz, col, pos, anc, True, True, False)
        draw_plain("%d / %d" % (int(math.ceil(p.hp)), p.max_hp), 20, CREAM, bar.center, "center")
        pygame.draw.circle(s, GOLDC, (bx + 30, 78), 11)
        pygame.draw.circle(s, (170, 120, 30), (bx + 30, 78), 11, 2)
        draw_plain(str(p.coins), 24, GOLDC, (bx + 50, 78), "midleft")
        if not lvl.interior:
            draw_text(s, TT("ارتش: %s/%s" % (num(p.army), num(p.army_cap())), "Army: %d/%d" % (p.army, p.army_cap())), 20, (190, 215, 255), (bx + 342, 78), "midright", True, True, False)
        # chapter + objective
        ch = CHAPTERS[min(g.chapter, len(CHAPTERS) - 1)]
        obox = mrect(14, 14, 560, 96)
        pbox(s, obox, (60, 44, 48), BOX_OUT, BOX_MID, 225)
        ttl = TT("چپتر %s — %s" % (num(g.chapter + 1), ch["title"][0]), "Chapter %d - %s" % (g.chapter + 1, ch["title"][1]))
        draw_text(s, ttl, 24, CREAM, (14 + 540, 22), "topright", True)
        draw_text(s, lvl.name, 19, (200, 190, 220), (14 + 540, 52), "topright", True)
        ok, msg = lvl.needs_met() if lvl.needs else (True, "")
        obj = msg if not ok else (TT("به سمت خروج برو.", "Head for the exit.") if lvl.exit_zone else None)
        if lvl.interior:
            obj = TT("برای خروج به درب پایین برو.", "Walk to the door below to leave.")
        if lvl.id == "hub":
            obj = TT("سکه‌هایت را خرج کن، سپس از دروازه برگرد.", "Spend your coins, then take the gate back.")
        if obj:
            draw_text(s, TT("هدف: " + L(obj) if LANG == "fa" else "", "Goal: " + L(obj) if LANG != "fa" else ""), 19, GOLDC, (14 + 540, 76), "topright", True)
        for e in lvl.enemies:
            if e.boss and e.alert and not e.dead:
                bw = 640
                r = pygame.Rect(SW // 2 - bw // 2, SH - 60, bw, 22)
                pygame.draw.rect(s, BOX_OUT, r.inflate(10, 10))
                pygame.draw.rect(s, (90, 20, 36), r)
                pygame.draw.rect(s, (214, 58, 70), (r.x, r.y, int(bw * clamp(e.hp / float(e.max_hp), 0, 1)), r.h))
                pygame.draw.rect(s, (255, 150, 160), (r.x, r.y, int(bw * clamp(e.hp / float(e.max_hp), 0, 1)), 5))
                draw_text(s, e.spec["name"], 24, CREAM, (SW // 2, SH - 84), "center", True, mirror=False)
                break
        if self.area_t > 0 and g.state_depth_ok():
            a = clamp(min(self.area_t, 1.0), 0, 1)
            r = pygame.Rect(0, 0, 560, 62)
            r.center = (SW // 2, 140)
            if a > 0.2:
                pbox(s, r, (255, 238, 170))
                draw_text(s, lvl.name, 34, BOX_TXT, r.center, "center", False, mirror=False)
        if self.hint_t > 0 and g.touch.enabled:
            draw_text(s, TT("با دایره‌ی چپ حرکت کن • دکمه‌ها: ضربه، ضربه سنگین، پری، جاخالی", "Move with the left circle - buttons: attack, heavy, parry, dodge"),
                      20, CREAM, (SW // 2, SH - 16), "center", True, mirror=False)
        elif self.hint_t > 0:
            draw_text(s, TT("WASD حرکت • J ضربه • K سنگین • Space دش • L پاری • E تعامل • V دهکده • Esc توقف",
                            "WASD move • J attack • K heavy • Space dash • L parry • E interact • V village • Esc pause"), 20, CREAM, (SW // 2, SH - 20), "center", True, mirror=False)
        if g.settings["fps"]:
            draw_text(s, "FPS " + str(int(g.clock.get_fps())), 18, (150, 255, 150), (SW // 2, 8), "midtop", True, False, False)


# ============================================================================
#  GAME (state machine, worlds, chapters, village hub, saves)
# ============================================================================
class Game:
    def __init__(self):
        global G, AUDIO
        G = self
        pygame.init()
        self.save = SaveManager()
        self.settings = self.save.load_settings()
        set_lang(self.settings.get("lang", "fa"))
        Fonts.init()
        init_fonts()
        self.fs = bool(self.settings["fullscreen"])
        flags = pygame.SCALED | (pygame.FULLSCREEN if (self.fs or FORCE_MOBILE) else 0)
        try:
            self.screen = pygame.display.set_mode((SW, SH), flags)
        except Exception:
            self.screen = pygame.display.set_mode((SW, SH))
            self.fs = False
        pygame.display.set_caption(GAME_TITLE + " - " + GAME_TITLE_FA)
        self.clock = pygame.time.Clock()
        self.canvas = pygame.Surface((W, H))
        self.audio = Audio(self.settings)
        AUDIO = self.audio
        self.audio.start_music()
        self.player = Player()
        self.touch = TouchControls(self)
        self.flags, self.flags_global, self.levels = {}, {}, {}
        self.level = None
        self.slot = None
        self.chapter = 0
        self.army_mode = "follow"
        self.return_stack, self.side_return, self.hub_return = [], None, None
        self.toasts = []
        self.hitstop, self.shake, self.time = 0.0, 0.0, 0.0
        self.cam = (0, 0)
        self.snapshot = None
        self.running = True
        self.stack = [LanguageState(self, True) if not self.settings.get("lang_set") else MenuState(self)]

    def state_depth_ok(self):
        return isinstance(self.stack[-1], WorldState)

    # ---- state machine ------------------------------------------------------------------------
    def push(self, st):
        self.stack.append(st)

    def pop(self):
        if len(self.stack) > 1:
            self.stack.pop()

    def pop_state(self, st):
        if st in self.stack:
            self.stack.remove(st)

    def set(self, st):
        self.stack = [st]

    def quit(self):
        self.running = False

    def to_menu(self):
        self.set(MenuState(self))

    def dialog(self, lines, cb=None):
        self.push(DialogState(self, lines, cb))

    def toast(self, text_, t=2.6):
        for x in self.toasts:
            if x[0] == text_:
                x[1] = max(x[1], 1.0)
                return
        self.toasts.append([text_, t])

    def set_flag(self, name):
        self.flags[name] = True

    def open_shop(self):
        self.push(ShopState(self))

    def open_barracks(self):
        self.push(BarracksState(self))

    def transition(self, cb):
        self.push(FadeState(self, cb))

    def apply_settings(self):
        self.audio.apply()
        if bool(self.settings["fullscreen"]) != self.fs:
            try:
                pygame.display.toggle_fullscreen()
                self.fs = bool(self.settings["fullscreen"])
            except Exception:
                self.settings["fullscreen"] = self.fs
        self.save.save_settings(self.settings)

    # ---- worlds ---------------------------------------------------------------------------------
    def get_level(self, lid):
        lv = self.levels.get(lid)
        if lv is None:
            lv = BUILDERS[lid]()
            lv.finalize()
            self.levels[lid] = lv
        return lv

    def enter_level(self, lid, spawn=None):
        lvl = self.get_level(lid)
        self.level = lvl
        p = self.player
        p.lvl = lvl
        p.x, p.y = spawn or lvl.spawn
        p.state, p.buffer, p.kbx, p.kby = "idle", None, 0.0, 0.0
        p.dir, p.face = "down", (0.0, 1.0)
        lvl.projectiles = []
        lvl.allies = []
        if not lvl.interior:
            p.army = min(p.army, p.army_cap())
            for i in range(p.army):
                a = Ally(p.x + math.cos(i * 2.4) * 1.5, p.y + math.sin(i * 2.4) * 1.5, i, p)
                if lvl.blocked(a.x, a.y, a.radius):
                    a.x, a.y = p.x, p.y
                lvl.allies.append(a)
        for st in self.stack:
            if isinstance(st, WorldState):
                st.area_t = 3.0
        if lvl.intro and not lvl.intro_done:
            lvl.intro_done = True
            self.dialog(lvl.intro)

    def enter_interior(self, name):
        self.return_stack.append((self.level.id, self.player.x, self.player.y))
        self.transition(lambda: self.enter_level(name))

    def exit_interior(self):
        if self.return_stack:
            lid, x, y = self.return_stack.pop()
        else:
            lid, x, y = CHAPTERS[self.chapter]["id"], None, None
        self.transition(lambda: self.enter_level(lid, (x, y) if x is not None else None))

    def use_portal(self, pt):
        if pt["to"] == "back":
            if self.side_return:
                lid, x, y = self.side_return
            else:
                lid, x, y = CHAPTERS[self.chapter]["id"], None, None
            self.transition(lambda: self.enter_level(lid, (x, y) if x is not None else None))
        else:
            self.side_return = (self.level.id, pt["ret"][0], pt["ret"][1])
            self.transition(lambda: self.enter_level(pt["to"], pt["spawn"]))

    def boss_dead(self, lvl, e):
        self.flags["boss_" + lvl.id] = True
        lines = lvl.boss_lines
        if lvl.id == "final":
            self.dialog(lines, self.start_ending)
        elif lines:
            self.dialog(lines, lambda: self.toast(TT("مسیر پیش رو باز شد!", "The way ahead is open!")))

    # ---- the village hub (reachable from every chapter) --------------------------------------------
    def can_visit_village(self):
        lvl, p = self.level, self.player
        if lvl is None:
            return False, ""
        if lvl.id == "hub":
            return True, ""
        if lvl.interior:
            return False, TT("ابتدا از ساختمان بیرون بیا.", "Step outside the building first.")
        if lvl.id == "village":
            return False, TT("تو همین حالا در دهکده‌ای.", "You are already in the village.")
        for e in lvl.enemies:
            if not e.dead and e.alert and e.kind not in ("dummy", "spar") and dist(e.x, e.y, p.x, p.y) < 14:
                return False, TT("دشمنان نزدیک‌اند! نمی‌توانی برگردی.", "Enemies are close! You cannot leave now.")
        return True, ""

    def visit_village(self):
        lvl, p = self.level, self.player
        if lvl.id == "hub":
            self.leave_hub()
            return
        self.hub_return = (lvl.id, p.x, p.y)
        self.toast(TT("به دهکده برگشتی؛ سکه‌هایت را خرج کن.", "Back in the village - spend your coins."))
        self.transition(lambda: self.enter_level("hub", (29.0, 15.0)))

    def leave_hub(self):
        if not self.hub_return:
            self.hub_return = (CHAPTERS[self.chapter]["id"], None, None)
        lid, x, y = self.hub_return
        self.snapshot = self.player.to_dict()
        self.transition(lambda: self.enter_level(lid, (x, y) if x is not None else None))

    # ---- chapters & saves ------------------------------------------------------------------------------
    def new_game(self, slot):
        self.slot = slot
        self.player = Player()
        self.flags_global = {}
        self.army_mode = "follow"
        self.set(IntroState(self))

    def load_game(self, slot):
        d = self.save.read(slot)
        if not d:
            self.toast(TT("اسلات خالی است.", "The slot is empty."))
            return
        self.slot = slot
        self.player = Player()
        self.player.from_dict(d.get("player", {}))
        self.flags_global = d.get("flags_global", {})
        st = d.get("settings", {})
        for k in ("diff",):
            if k in st:
                self.settings[k] = st[k]
        self.apply_settings()
        self.set(ChapterCardState(self, clamp(d.get("chapter", 0), 0, len(CHAPTERS) - 1)))

    def save_now(self):
        if self.slot is None:
            self.slot = 0
        data = dict(version=2, time=time.time(), chapter=self.chapter, player=self.player.to_dict(),
                    flags_global=self.flags_global, settings=self.settings)
        return self.save.write(self.slot, data)

    def begin_chapter(self, idx):
        self.chapter = idx
        self.levels, self.flags = {}, {}
        self.return_stack, self.side_return, self.hub_return = [], None, None
        p = self.player
        p.recalc()
        p.hp = p.max_hp
        p.reset_state()
        self.snapshot = p.to_dict()
        self.save_now()
        self.set(WorldState(self))
        self.enter_level(CHAPTERS[idx]["id"])
        if idx >= 1:
            self.toast(TT("با کلید V یا منوی توقف می‌توانی به دهکده برگردی.", "Press V or use the pause menu to return to the village."), 5.0)

    def retry_chapter(self):
        p = self.player
        pen = {0: 0.0, 1: 0.10, 2: 0.25}[self.settings["diff"]]
        p.coins = int(p.coins * (1 - pen))
        self.begin_chapter(self.chapter)

    def complete_chapter(self):
        AUDIO.play("win")
        nxt = self.chapter + 1
        if nxt >= len(CHAPTERS):
            self.start_ending()
        else:
            self.set(ChapterCardState(self, nxt))

    def start_ending(self):
        self.set(EndingState(self))

    # ---- main loop -----------------------------------------------------------------------------------------
    def run(self):
        while self.running:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            self.time += dt
            self.shake = max(0.0, self.shake - dt)
            for e in pygame.event.get():
                if e.type in (pygame.FINGERDOWN, pygame.FINGERUP, pygame.FINGERMOTION):
                    self.touch.handle(e)
                    continue
                if e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION) and not getattr(e, "synth", False) and self.touch.recent():
                    continue                       # ignore the mouse events SDL emulates from touches
                if e.type == pygame.KEYDOWN and e.key == getattr(pygame, "K_AC_BACK", -12345):
                    e.key = pygame.K_ESCAPE        # Android back button = pause
                if e.type == pygame.QUIT:
                    self.running = False
                elif e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
                    self.settings["fullscreen"] = not self.settings["fullscreen"]
                    self.apply_settings()
                elif self.stack:
                    self.stack[-1].event(e)
            if not self.stack:
                break
            self.stack[-1].update(dt)
            for t_ in self.toasts:
                t_[1] -= dt
            self.toasts = [t_ for t_ in self.toasts if t_[1] > 0]
            i = len(self.stack) - 1
            while i > 0 and self.stack[i].transparent:
                i -= 1
            for st in list(self.stack[i:]):
                st.draw(self.screen)
            if not isinstance(self.stack[-1], WorldState):
                self.touch.reset()
            elif self.touch.enabled:
                self.touch.draw(self.screen)
            y = 170
            for t_ in self.toasts:
                a = clamp(t_[1] / 0.5, 0, 1)
                if a > 0:
                    r = render_text(t_[0], 24, BOX_TXT).get_rect()
                    box = pygame.Rect(0, 0, r.w + 50, 46)
                    box.center = (SW // 2, y)
                    pbox(self.screen, box, (255, 238, 170))
                    draw_text(self.screen, t_[0], 24, BOX_TXT, box.center, "center", False, mirror=False)
                    y += 54
            pygame.display.flip()
        pygame.quit()


def main():
    try:
        pygame.mixer.pre_init(22050, -16, 1, 512)
    except Exception:
        pass
    Game().run()


if __name__ == "__main__":
    main()
