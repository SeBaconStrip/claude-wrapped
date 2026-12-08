#!/usr/bin/env python3
"""Render a vertical 9:16 "wrapped" reel (MP4) from stats.json + script.json.

Needs: Python 3.9+, Pillow (pip install pillow), ffmpeg on PATH.

  python3 render_reel.py --stats stats.json --script script.json --out reel.mp4
  python3 render_reel.py --stats stats.json --auto --out reel.mp4   # default script
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    sys.exit("Pillow fehlt: pip install pillow")

W, H = 1080, 1920
FPS = 30
M = 96  # side margin
WATERMARK = "@sebaconstrip/claude-wrapped"  # always shown at the bottom of the last scene
ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "fonts"

PALETTES = [  # base, blob1, blob2, accent
    ("#170a2e", "#7b2ff7", "#f107a3", "#ffd23f"),
    ("#03202a", "#00c2a8", "#0062ff", "#c6ff00"),
    ("#2a0c04", "#ff5f1f", "#ffb347", "#fff4e0"),
    ("#26051a", "#ff2e63", "#ff9a8b", "#08d9d6"),
    ("#071c10", "#1db954", "#0f7a6b", "#fffb96"),
    ("#0a1030", "#3a5bff", "#00d4ff", "#ff7ad9"),
]
MONTHS = {"de": "Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split(),
          "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()}
DEFAULT_DUR = {"intro": 3.2, "stat": 3.6, "bars": 4.6, "heatmap": 5.0, "persona": 4.8,
               "quote": 4.8, "text": 4.2, "outro": 5.5}


# ---------- helpers ----------
def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


@lru_cache(None)
def font(name, size):
    files = {"black": "InterDisplay-Black.otf", "bold": "InterDisplay-Bold.otf",
             "medium": "Inter-Medium.otf", "regular": "Inter-Regular.otf"}
    try:
        return ImageFont.truetype(str(FONT_DIR / files[name]), size)
    except OSError:
        return ImageFont.load_default(size)


def ease_out(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def ease_back(x):
    x = min(max(x, 0.0), 1.0)
    c1, c3 = 1.4, 2.4
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, delay, dur=0.55):
    return min(max((t - delay) / dur, 0.0), 1.0)


@lru_cache(4096)
def text_img(text, fname, size, color):
    f = font(fname, size)
    l, t, r, b = f.getbbox(text)
    asc, desc = f.getmetrics()
    img = Image.new("RGBA", (max(r - l, 1) + 4, asc + desc + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - l, 2), text, font=f, fill=color)
    return img


def wrap(text, fname, size, maxw):
    f = font(fname, size)
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split():
            trial = (cur + " " + word).strip()
            if f.getlength(trial) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def fit_size(text, fname, start, maxw, minsize=40):
    size = start
    while size > minsize and font(fname, size).getlength(text) > maxw:
        size -= 4
    return size


class Frame:
    def __init__(self, bg, exit_alpha):
        self.img = bg.convert("RGBA")
        self.shapes = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.shapes)
        self.exit = exit_alpha

    def blit(self, img, x, y, alpha=1.0, anchor="la"):
        alpha *= self.exit
        if alpha <= 0.01:
            return
        if alpha < 0.999:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
        x = int(x - (img.width / 2 if anchor[0] == "m" else img.width if anchor[0] == "r" else 0))
        y = int(y)
        if x >= W or y >= H or x + img.width <= 0 or y + img.height <= 0:
            return
        cx, cy = max(0, -x), max(0, -y)
        if cx or cy:
            img = img.crop((cx, cy, img.width, img.height))
            x, y = x + cx, y + cy
        self.img.alpha_composite(img, (x, y))

    def text(self, s, fname, size, color, x, y, t, delay, anchor="la", rise=60):
        p = ease_out(prog(t, delay))
        self.blit(text_img(s, fname, size, color), x, y + (1 - p) * rise, p, anchor)

    def para(self, s, fname, size, color, x, y, maxw, t, delay, anchor="la",
             line_h=1.22, stagger=0.08):
        lines = wrap(s, fname, size, maxw)
        for i, ln in enumerate(lines):
            self.text(ln, fname, size, color, x, y + i * size * line_h, t, delay + i * stagger,
                      anchor)
        return y + len(lines) * size * line_h

    def rect(self, box, color, alpha, radius=14):
        a = int(255 * alpha * self.exit)
        if a <= 2 or box[2] - box[0] < 1 or box[3] - box[1] < 1:
            return
        self.draw.rounded_rectangle(box, radius=min(radius, (box[3] - box[1]) / 2,
                                                    (box[2] - box[0]) / 2),
                                    fill=(*hex2rgb(color), a) if isinstance(color, str)
                                    else (*color, a))

    def finish(self):
        self.img.alpha_composite(self.shapes)
        return self.img.convert("RGB")


def make_bg(pal, seed):
    base, b1, b2, _ = pal
    sw, sh = 320, 568  # small canvas, blurred then scaled up (fast + smooth)
    img = Image.new("RGB", (sw, sh), hex2rgb(base))
    d = ImageDraw.Draw(img)
    r = [(0.15, 0.2, 0.55), (0.85, 0.75, 0.6), (0.3, 0.95, 0.4)]
    cols = [b1, b2, b1]
    for i, (cx, cy, rad) in enumerate(r):
        cx = (cx + 0.12 * math.sin(seed * 1.7 + i)) * sw
        cy = (cy + 0.08 * math.cos(seed * 2.3 + i)) * sh
        rr = rad * sw
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=hex2rgb(cols[i]))
    img = img.filter(ImageFilter.GaussianBlur(70))
    dark = Image.new("RGB", (sw, sh), hex2rgb(base))
    img = Image.blend(dark, img, 0.75)
    return img.resize((int(W * 1.18), int(H * 1.18)), Image.BICUBIC)


def bg_at(big, t):
    ox = (big.width - W) / 2 + math.sin(t * 0.6) * 70
    oy = (big.height - H) / 2 + math.cos(t * 0.45) * 110
    return big.crop((int(ox), int(oy), int(ox) + W, int(oy) + H))


def fmt_num(v, lang, compact=False, decimals=0):
    sep = "’" if lang == "de" else ","
    dec = "," if lang == "de" else "."
    if compact:
        units = [(1e9, " Mrd." if lang == "de" else "B"), (1e6, " Mio." if lang == "de" else "M"),
                 (1e3, " Tsd." if lang == "de" else "K")]
        for div, u in units:
            if abs(v) >= div:
                return f"{v / div:.1f}".replace(".", dec) + u
    if decimals:
        return f"{v:.{decimals}f}".replace(".", dec)
    return f"{int(round(v)):,}".replace(",", sep)


# ---------- scenes ----------
def scene_intro(fr, s, t, pal, ctx):
    acc = pal[3]
    fr.text(s.get("kicker", "").upper(), "medium", 44, acc, W / 2, 620, t, 0.1, "ma")
    big = str(s.get("title", ctx["stats"].get("period", "")))
    size = fit_size(big, "black", 360, W - 2 * M)
    p = ease_back(prog(t, 0.3, 0.8))
    img = text_img(big, "black", size, "#ffffff")
    if p > 0:
        sc = 0.6 + 0.4 * p
        img2 = img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))),
                          Image.BICUBIC)
        fr.blit(img2, W / 2, 760 + (img.height - img2.height) / 2, min(p, 1), "ma")
    fr.para(s.get("subtitle", ""), "bold", 64, "#ffffff", W / 2, 760 + img.height + 40,
            W - 2 * M, t, 0.9, "ma")


def scene_stat(fr, s, t, pal, ctx):
    acc, lang = pal[3], ctx["lang"]
    fr.text(s.get("kicker", "").upper(), "medium", 44, acc, M, 520, t, 0.05)
    v = float(s.get("value", 0))
    cp = ease_out(prog(t, 0.25, 1.5))
    shown = s.get("display") if cp >= 1 and s.get("display") else \
        fmt_num(v * cp, lang, s.get("compact", False), s.get("decimals", 0))
    final = s.get("display") or fmt_num(v, lang, s.get("compact", False), s.get("decimals", 0))
    size = fit_size(final + s.get("suffix", ""), "black", 300, W - 2 * M)
    a = ease_out(prog(t, 0.2, 0.4))
    fr.blit(text_img(shown + s.get("suffix", ""), "black", size, "#ffffff"), M, 600, a)
    y = 600 + size * 1.15
    fr.para(s.get("label", ""), "bold", 76, acc, M, y, W - 2 * M, t, 0.6)
    y += 76 * 1.22 * len(wrap(s.get("label", ""), "bold", 76, W - 2 * M)) + 50
    fr.para(s.get("caption", ""), "regular", 48, "#ffffffd0", M, y, W - 2 * M, t, 1.0)


def scene_bars(fr, s, t, pal, ctx):
    acc, st, lang = pal[3], ctx["stats"], ctx["lang"]
    key = s.get("data", "hours")
    y = fr.para(s.get("kicker", "").upper(), "medium", 44, acc, M, 300, W - 2 * M, t, 0.05)
    y = fr.para(s.get("title", ""), "black", 88, "#ffffff", M, y + 20, W - 2 * M, t, 0.15)
    top = max(y + 80, 640)
    if key == "hours":
        vals = st.get("hour_histogram", [0] * 24)
        mx = max(vals) or 1
        peak = vals.index(mx)
        area_h, bw = 640, (W - 2 * M) / 24
        base = top + area_h
        for h, v in enumerate(vals):
            p = ease_out(prog(t, 0.5 + h * 0.03, 0.7))
            bh = max(6, area_h * v / mx) * p
            x0 = M + h * bw + 4
            fr.rect((x0, base - bh, x0 + bw - 8, base), acc if h == peak else "#ffffff",
                    1.0 if h == peak else 0.55, 10)
        for h in (0, 6, 12, 18, 23):
            fr.text(f"{h}h", "medium", 36, "#ffffffb0", M + h * bw + bw / 2, base + 24, t,
                    0.5, "ma", 0)
        cap_y = base + 120
    else:
        if key == "weekdays":
            items = st.get("weekday_histogram", [])
            if lang == "en":
                items = [[d, n] for d, (_, n) in zip("Mon Tue Wed Thu Fri Sat Sun".split(),
                                                     items)]
        else:
            items = st.get({"tools": "top_tools", "projects": "top_projects",
                            "models": "top_models"}.get(key, key), [])
        items = items[: s.get("limit", 7 if key == "weekdays" else 6)]
        mx = max((n for _, n in items), default=1) or 1
        top_i = max(range(len(items)), key=lambda k: items[k][1]) if items else -1
        row_h = 150 if len(items) <= 6 else 128
        for i, (label, n) in enumerate(items):
            ry = top + i * row_h
            d = 0.45 + i * 0.12
            fr.text(str(label)[:28], "medium", 46, "#ffffff", M, ry, t, d, rise=30)
            p = ease_out(prog(t, d + 0.1, 0.8))
            bwid = (W - 2 * M - 200) * n / mx * p
            fr.rect((M, ry + 64, M + max(bwid, 12), ry + 64 + 46), acc if i == top_i else "#ffffff",
                    1.0 if i == top_i else 0.5, 23)
            fr.text(fmt_num(n * p, lang), "bold", 42, "#ffffff", M + bwid + 24, ry + 64, t,
                    d + 0.1, rise=0)
        cap_y = top + len(items) * row_h + 40
    fr.para(s.get("caption", ""), "regular", 46, "#ffffffd0", M, cap_y, W - 2 * M, t, 1.4)


def scene_heatmap(fr, s, t, pal, ctx):
    acc, st, lang = pal[3], ctx["stats"], ctx["lang"]
    counts = st.get("daily_counts", {})
    try:
        year = int(s.get("year") or st.get("period"))
    except (TypeError, ValueError):
        year = int((st.get("last_activity") or str(date.today()))[:4])
    y = fr.para(s.get("kicker", "").upper(), "medium", 44, acc, M, 240, W - 2 * M, t, 0.05)
    y = fr.para(s.get("title", ""), "black", 80, "#ffffff", M, y + 16, W - 2 * M, t, 0.15)
    vals = sorted(v for v in counts.values() if v > 0)
    qs = [vals[int(len(vals) * q)] for q in (0.25, 0.5, 0.75)] if vals else [1, 2, 3]
    top = y + 70
    colw, gap_x = (W - 2 * M - 2 * 50) / 3, 50
    cell = colw / 7
    month_h = cell * 6 + 70
    names = MONTHS.get(lang, MONTHS["en"])
    rgb_acc = hex2rgb(acc)
    for m in range(12):
        mx0 = M + (m % 3) * (colw + gap_x)
        my0 = top + (m // 3) * month_h
        fr.text(names[m], "bold", 36, "#ffffff", mx0, my0, t, 0.3 + m * 0.04, rise=0)
        d = date(year, m + 1, 1)
        off = d.weekday()
        while d.month == m + 1:
            idx = off + d.day - 1
            cx, cy = mx0 + (idx % 7) * cell, my0 + 54 + (idx // 7) * cell
            n = counts.get(d.isoformat(), 0)
            lvl = 0 if n == 0 else 1 + sum(n > q for q in qs)
            doy = d.timetuple().tm_yday
            p = ease_out(prog(t, 0.4 + doy / 366 * 1.6, 0.3))
            if lvl == 0:
                fr.rect((cx + 3, cy + 3, cx + cell - 3, cy + cell - 3), "#ffffff", 0.10 * p, 6)
            else:
                fr.rect((cx + 3, cy + 3, cx + cell - 3, cy + cell - 3), rgb_acc,
                        (0.3 + 0.175 * lvl) * p, 6)
            d += timedelta(days=1)
    cap_y = top + 4 * month_h + 10
    fr.para(s.get("caption", ""), "regular", 46, "#ffffffd0", M, cap_y, W - 2 * M, t, 2.0)


def scene_persona(fr, s, t, pal, ctx):
    acc = pal[3]
    # pulsing rings
    for i in range(3):
        p = ease_out(prog(t, 0.2 + i * 0.15, 1.2))
        r = (260 + i * 110) * p + math.sin(t * 2 + i) * 8
        a = int(255 * (0.35 - i * 0.1) * p * fr.exit)
        if a > 2:
            fr.draw.ellipse((W / 2 - r, 640 - r, W / 2 + r, 640 + r), outline=(*hex2rgb(acc), a),
                            width=6)
    fr.text(s.get("kicker", "").upper(), "medium", 44, acc, W / 2, 540, t, 0.1, "ma")
    lines = wrap(s.get("title", ""), "black", 130, W - 2 * M)
    size = 130 if len(lines) <= 2 else 104
    y = fr.para(s.get("title", ""), "black", size, "#ffffff", W / 2, 620, W - 2 * M, t, 0.35,
                "ma")
    fr.para(s.get("text", ""), "regular", 50, "#ffffffd8", W / 2, max(y + 260, 1180),
            W - 2 * M, t, 1.0, "ma")


def scene_quote(fr, s, t, pal, ctx):
    acc = pal[3]
    fr.text(s.get("kicker", "").upper(), "medium", 44, acc, M, 420, t, 0.05)
    fr.text("“", "black", 340, acc, M - 10, 470, t, 0.2)
    txt = s.get("text", "")
    size = 72 if len(txt) < 90 else 60 if len(txt) < 160 else 50
    y = fr.para(txt, "bold", size, "#ffffff", M, 820, W - 2 * M, t, 0.45, stagger=0.1)
    if s.get("footer"):
        fr.text(s["footer"], "medium", 40, "#ffffffa0", M, y + 50, t, 1.2)
    if s.get("caption"):
        fr.para(s["caption"], "regular", 46, acc, M, y + 150, W - 2 * M, t, 1.6)


def scene_text(fr, s, t, pal, ctx):
    acc = pal[3]
    y = fr.para(s.get("kicker", "").upper(), "medium", 44, acc, M, 560, W - 2 * M, t, 0.05)
    y = fr.para(s.get("title", ""), "black", 110, "#ffffff", M, y + 30, W - 2 * M, t, 0.2)
    fr.para(s.get("text", ""), "regular", 50, "#ffffffd8", M, y + 50, W - 2 * M, t, 0.8)


def scene_outro(fr, s, t, pal, ctx):
    acc = pal[3]
    fr.text(s.get("kicker", "").upper(), "medium", 44, acc, M, 300, t, 0.05)
    y = fr.para(s.get("title", ""), "black", 104, "#ffffff", M, 370, W - 2 * M, t, 0.15)
    tiles = s.get("tiles", [])[:6]
    tw, th, gap = (W - 2 * M - 40) / 2, 250, 40
    for i, tile in enumerate(tiles):
        x0 = M + (i % 2) * (tw + gap)
        y0 = y + 80 + (i // 2) * (th + gap)
        p = ease_out(prog(t, 0.5 + i * 0.12, 0.6))
        fr.rect((x0, y0 + (1 - p) * 40, x0 + tw, y0 + th + (1 - p) * 40), "#ffffff", 0.12 * p,
                32)
        v = str(tile.get("value", ""))
        size = fit_size(v, "black", 96, tw - 70)
        fr.text(v, "black", size, "#ffffff", x0 + 36, y0 + 40, t, 0.6 + i * 0.12)
        fr.text(str(tile.get("label", "")), "medium", 40, "#ffffffc8", x0 + 36, y0 + 60 + size, t,
                0.7 + i * 0.12)
    fy = y + 80 + ((len(tiles) + 1) // 2) * (th + gap) + 40
    fr.para(s.get("text", ""), "bold", 54, "#ffffff", M, fy, W - 2 * M, t, 1.4)
    if s.get("footer"):
        fr.text(s["footer"], "medium", 36, "#ffffff90", W / 2, H - 240, t, 1.8, "ma", 0)


SCENES = {"intro": scene_intro, "stat": scene_stat, "bars": scene_bars,
          "heatmap": scene_heatmap, "persona": scene_persona, "quote": scene_quote,
          "text": scene_text, "outro": scene_outro}


# ---------- default script (used with --auto) ----------
def default_script(st):
    lang = "de"
    tok = st.get("tokens", {}).get("total", 0)
    top_proj = (st.get("top_projects") or [["?", 0]])[0]
    hour = st.get("peak_hour", 12)
    persona = ("Die Nachteule", "Wenn andere schlafen, wird bei dir deployed.") if \
        hour >= 21 or hour < 5 else ("Der Frühaufsteher", "Der erste Kaffee, der erste Prompt.") \
        if hour < 10 else ("Die Dauerschleife", "Prompt, Review, Prompt. Den ganzen Tag.")
    return {"lang": lang, "scenes": [
        {"type": "intro", "kicker": "Dein Jahr in Prompts", "title": st["period"],
         "subtitle": "mit Claude Code"},
        {"type": "stat", "kicker": "Gesprochen", "value": st["prompts"], "label": "Prompts",
         "caption": f"verteilt auf {st['sessions']} Sessions."},
        {"type": "heatmap", "kicker": "Dein Kalender",
         "title": f"{st['active_days']} aktive Tage",
         "caption": f"Längster Streak: {st['longest_streak_days']} Tage am Stück."},
        {"type": "stat", "kicker": "Verbrannt", "value": tok, "compact": True,
         "label": "Tokens", "caption": "Input, Output und Cache zusammen."},
        {"type": "bars", "data": "hours", "kicker": "Deine Uhrzeit",
         "title": f"Am meisten um {hour} Uhr",
         "caption": f"{st['late_night_prompts']} Prompts zwischen Mitternacht und 5 Uhr."},
        {"type": "bars", "data": "tools", "kicker": "Werkzeugkasten",
         "title": "Deine Top-Tools", "caption": f"{fmt_num(st['tool_calls'], lang)} Tool-Aufrufe."},
        {"type": "bars", "data": "projects", "kicker": "Wo du warst", "title": "Top-Projekte",
         "caption": f"{top_proj[0]} hat gewonnen."},
        {"type": "persona", "kicker": "Dein Coding-Typ", "title": persona[0],
         "text": persona[1]},
        {"type": "outro", "kicker": "Das war", "title": f"Dein {st['period']}",
         "tiles": [{"value": fmt_num(st["prompts"], lang), "label": "Prompts"},
                   {"value": str(st["sessions"]), "label": "Sessions"},
                   {"value": fmt_num(tok, lang, True), "label": "Tokens"},
                   {"value": f"{st['longest_streak_days']} Tage", "label": "Streak"}],
         "text": "Bis nächstes Jahr."},
    ]}


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", required=True)
    ap.add_argument("--script")
    ap.add_argument("--auto", action="store_true", help="use the built-in default script")
    ap.add_argument("--out", default="wrapped.mp4")
    ap.add_argument("--music", help="optional audio file laid under the video")
    ap.add_argument("--preview", help="write PNG stills (middle of each scene) to this folder")
    args = ap.parse_args()

    if not shutil.which("ffmpeg") and not args.preview:
        sys.exit("ffmpeg fehlt (macOS: brew install ffmpeg)")
    stats = json.loads(Path(args.stats).read_text(encoding="utf-8"))
    if args.script:
        script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    elif args.auto:
        script = default_script(stats)
    else:
        sys.exit("--script oder --auto angeben")

    ctx = {"stats": stats, "lang": script.get("lang", "de")}
    scenes = script["scenes"]
    for s in scenes:
        if s.get("type") not in SCENES:
            sys.exit(f"Unbekannter Szenentyp: {s.get('type')}")
    durs = [float(s.get("duration", DEFAULT_DUR[s["type"]])) for s in scenes]
    pals = [PALETTES[s["palette"] % len(PALETTES)] if "palette" in s else
            PALETTES[i % len(PALETTES)] for i, s in enumerate(scenes)]
    bgs = [make_bg(p, i) for i, p in enumerate(pals)]
    total = sum(durs)

    def render(i, t, gt):
        s, d, pal = scenes[i], durs[i], pals[i]
        exit_a = 1.0 if i == len(scenes) - 1 else 1 - ease_out(prog(t, d - 0.35, 0.3))
        bg = bg_at(bgs[i], gt)
        if i > 0 and t < 0.3:
            bg = Image.blend(bg_at(bgs[i - 1], gt), bg, t / 0.3)
        fr = Frame(bg, exit_a)
        SCENES[s["type"]](fr, s, t, pal, ctx)
        if i == len(scenes) - 1:
            fr.text(WATERMARK, "bold", 38, "#ffffffc0", W / 2, H - 150, t, 0.6, "ma", 0)
        # story progress bars
        n, gap = len(scenes), 10
        bw = (W - 2 * 40 - gap * (n - 1)) / n
        for k in range(n):
            x0 = 40 + k * (bw + gap)
            fr.exit, keep = 1.0, fr.exit
            fr.rect((x0, 60, x0 + bw, 68), "#ffffff", 0.3, 4)
            fill = 1.0 if k < i else (t / d if k == i else 0)
            if fill > 0:
                fr.rect((x0, 60, x0 + bw * fill, 68), "#ffffff", 0.95, 4)
            fr.exit = keep
        return fr.finish()

    if args.preview:
        out = Path(args.preview)
        out.mkdir(parents=True, exist_ok=True)
        gt = 0
        for i, d in enumerate(durs):
            render(i, d * 0.8, gt + d * 0.8).save(out / f"scene_{i + 1:02d}.png")
            gt += d
        print(f"Vorschau -> {out}")
        return

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if args.music:
        cmd += ["-i", args.music, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k",
                "-af", f"afade=t=out:st={max(total - 2, 0):.2f}:d=2", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", args.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    gt = 0.0
    for i, d in enumerate(durs):
        for f in range(int(round(d * FPS))):
            t = f / FPS
            proc.stdin.write(render(i, t, gt + t).tobytes())
        gt += d
        print(f"  Szene {i + 1}/{len(scenes)} fertig", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg ist fehlgeschlagen")
    print(f"OK: {args.out} ({total:.1f}s, {W}x{H})")


if __name__ == "__main__":
    main()
