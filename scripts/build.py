"""Redraws the profile: reads profile.json and public GitHub data, writes assets/*.svg and README.md.

Run locally with: GITHUB_TOKEN=$(gh auth token) python scripts/build.py
"""
import json
import os
import re
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

ENAMEL, CHROME = "#0F5E68", "#D3DCDD"
PAPER, INK = "#FBFCF7", "#14262B"
ENAMEL_LIGHT = "#2C7F89"
CHERRY, LEMON, LEAF, PLUM = "#D62839", "#F6C62F", "#2F8F5B", "#6C3A8E"

# ---------- data ----------

QUERY = """query($login: String!) { user(login: $login) {
  createdAt
  contributionsCollection { contributionCalendar { totalContributions
    weeks { contributionDays { date contributionCount } } } }
  repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER,
               orderBy: {field: PUSHED_AT, direction: DESC}) {
    nodes { name description url primaryLanguage { name }
      languages(first: 20) { edges { size node { name } } } } } } }"""


def fetch(login):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API: {body['errors']}")
    user = body["data"]["user"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [(date.fromisoformat(d["date"]), d["contributionCount"])
            for week in calendar["weeks"] for d in week["contributionDays"]]
    repos = [r for r in user["repositories"]["nodes"] if r["name"] != login]
    return days, calendar["totalContributions"], user["createdAt"][:4], repos


def current_streak(days):
    """Dates of the running streak. A day that is not over yet does not break it."""
    past = days[:-1] if days[-1][1] == 0 else days
    streak = []
    for day, count in reversed(past):
        if count == 0:
            break
        streak.append(day)
    return streak


# ---------- drawing ----------

class Font:
    def __init__(self, file):
        font = TTFont(ROOT / "scripts/fonts" / file)
        self.glyphs, self.cmap = font.getGlyphSet(), font.getBestCmap()
        self.units = font["head"].unitsPerEm

    def width(self, text, size):
        return sum(self.glyphs[self.cmap[ord(c)]].width for c in text) * size / self.units

    def draw(self, text, x, y, size, fill, anchor="start", extra=""):
        """Text as outlines, because images on GitHub cannot load fonts."""
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * self.width(text, size)
        scale, pen_x, out = size / self.units, 0, []
        for c in text:
            glyph = self.glyphs[self.cmap[ord(c)]]
            pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.0f}")
            glyph.draw(pen)
            if pen.getCommands():
                out.append(f'<path transform="translate({pen_x:.0f})" d="{pen.getCommands()}"/>')
            pen_x += glyph.width
        return (f'<g transform="translate({x:.1f} {y:.1f}) scale({scale:.4f} {-scale:.4f})" '
                f'fill="{fill}" {extra}>{"".join(out)}</g>')

    def wrap(self, text, size, width):
        lines = [""]
        for word in text.split():
            candidate = f"{lines[-1]} {word}".strip()
            if self.width(candidate, size) > width and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = candidate
        return lines


SLAB, TEXT, SEMI = Font("AlfaSlabOne-Regular.ttf"), Font("Barlow-Medium.ttf"), Font("Barlow-SemiBold.ttf")


def rect(x, y, w, h, fill, r=0, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" {extra}/>'


def hexagon(cx, cy, r, fill):
    points = " ".join(f"{cx + r * a:.1f},{cy + r * b:.1f}" for a, b in
                      [(0, -1), (.866, -.5), (.866, .5), (0, 1), (-.866, .5), (-.866, -.5)])
    return f'<polygon points="{points}" fill="{fill}"/>'


OUTLINE = f'stroke="{INK}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"'

# Every symbol is drawn in a 100 x 100 box.
SYMBOLS = {
    "cherry": f'<g {OUTLINE}><path d="M34 62C36 40 46 24 62 14M70 66C72 44 70 28 62 14" fill="none"/>'
              f'<path d="M62 14C74 6 88 10 94 22C82 28 70 26 62 14Z" fill="{LEAF}"/>'
              f'<circle cx="31" cy="72" r="19" fill="{CHERRY}"/><circle cx="71" cy="76" r="19" fill="{CHERRY}"/></g>'
              f'<path d="M20 70a11 11 0 0 1 9-10M60 74a11 11 0 0 1 9-10" fill="none" stroke="#fff" '
              f'stroke-width="4" stroke-linecap="round"/>',
    "lemon": f'<g transform="rotate(-28 50 50)"><path d="M6 50C12 46 14 44 18 38C30 16 70 16 82 38C86 44 88 46 94 50'
             f'C88 54 86 56 82 62C70 84 30 84 18 62C14 56 12 54 6 50Z" fill="{LEMON}" {OUTLINE}/>'
             f'<path d="M30 40C36 31 46 28 56 29" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/></g>',
    "bell": f'<g {OUTLINE}><circle cx="50" cy="82" r="10" fill="{CHERRY}"/>'
            f'<path d="M50 10C70 10 76 28 77 46C78 62 82 68 90 76H10C18 68 22 62 23 46C24 28 30 10 50 10Z" fill="{LEMON}"/>'
            f'<path d="M24 58H76" fill="none"/></g>',
    "plum": f'<g {OUTLINE}><path d="M50 26C52 18 56 12 62 8" fill="none"/>'
            f'<path d="M54 22C62 10 78 8 88 16C80 28 66 30 54 22Z" fill="{LEAF}"/>'
            f'<circle cx="50" cy="60" r="33" fill="{PLUM}"/></g>'
            f'<path d="M28 58a22 22 0 0 1 14-18" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>',
    "seven": SLAB.draw("7", 50, 86, 104, CHERRY, "middle",
                       f'stroke="{INK}" stroke-width="80" stroke-linejoin="round" paint-order="stroke"'),
    "pin": f'<g {OUTLINE}><path d="M6 58L34 48L66 58L94 48V84L66 94L34 84L6 94Z" fill="{LEAF}"/>'
           f'<path d="M34 48V84M66 58V94" fill="none"/>'
           f'<path d="M50 74C34 54 26 44 26 32A24 24 0 0 1 74 32C74 44 66 54 50 74Z" fill="{CHERRY}"/>'
           f'<circle cx="50" cy="32" r="9" fill="{PAPER}"/></g>',
    "picture": f'<g {OUTLINE}><rect x="6" y="14" width="88" height="72" rx="6" fill="{LEMON}"/>'
               f'<rect x="17" y="25" width="66" height="50" fill="{PAPER}"/>'
               f'<path d="M17 75L38 46L52 62L62 52L83 75Z" fill="{LEAF}"/><circle cx="66" cy="39" r="7" fill="{CHERRY}"/></g>',
    "hexes": f'<g {OUTLINE}>' + "".join(
        hexagon(50 + dx * 27.7, 50 + dy * 24, 16, fill) for dx, dy, fill in
        [(0, 0, CHERRY), (1, 0, PAPER), (-1, 0, CHERRY), (.5, -1, LEAF), (-.5, -1, PAPER), (.5, 1, CHERRY), (-.5, 1, LEAF)]) + "</g>",
    "lock": f'<g {OUTLINE}><path d="M28 48V34A22 22 0 0 1 72 34V48" fill="none" stroke-width="13"/>'
            f'<path d="M28 48V34A22 22 0 0 1 72 34V48" fill="none" stroke="{CHROME}" stroke-width="6"/>'
            f'<rect x="16" y="44" width="68" height="48" rx="8" fill="{LEMON}"/>'
            f'<path d="M50 63V76" fill="none" stroke-width="9"/></g>',
}


def symbol(name, cx, cy, size):
    return f'<g transform="translate({cx - size / 2:.1f} {cy - size / 2:.1f}) scale({size / 100:.3f})">{SYMBOLS[name]}</g>'


def svg(width, height, body, defs="", style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
            f'<defs>{defs}</defs><style>{style}</style>{body}</svg>\n')


# ---------- hero: a machine lit from above, three reels that spin once and stop on the initials ----------

STRIPS = [["bell", "cherry", "lemon", "seven", "plum"], ["seven", "lemon", "bell", "plum", "cherry"],
          ["cherry", "plum", "seven", "lemon", "bell"]]
SPIN = 13  # symbols that pass before a reel stops


def gradient(name, *stops, across=False):
    """Stops are (offset, color, opacity). Runs top to bottom, or left to right when across."""
    return (f'<linearGradient id="{name}" x2="{int(across)}" y2="{int(not across)}">' + "".join(
        f'<stop offset="{at}" stop-color="{color}" stop-opacity="{alpha}"/>' for at, color, alpha in stops) + "</linearGradient>")


def ball(name, light, base, dark):
    return (f'<radialGradient id="{name}" cx=".36" cy=".28" r=".8"><stop offset="0" stop-color="{light}"/>'
            f'<stop offset=".42" stop-color="{base}"/><stop offset="1" stop-color="{dark}"/></radialGradient>')


ROUND = {CHERRY: "cherry", LEMON: "lemon", LEAF: "leaf", PLUM: "plum"}  # flat color to its lit version
METAL = [(0, "#FFFFFF", 1), (.2, "#C9D2D4", 1), (.46, "#F1F5F5", 1), (.52, "#7C898D", 1), (.78, "#C3CDCF", 1), (1, "#76848A", 1)]
HERO_DEFS = "".join([
    gradient("enamel", (0, "#2A8A95", 1), (.12, "#15707B", 1), (.55, ENAMEL, 1), (1, "#0A464E", 1)),
    gradient("belly", (0, "#0C4F58", 1), (1, "#07353C", 1)),
    gradient("metal", *METAL), gradient("edge", (0, "#A9B6BA", 1), (.5, "#7F8D92", 1), (1, "#57656B", 1)), gradient("rod", *METAL, across=True),
    gradient("top", (0, "#FFFFFF", 1), (1, "#C4CED0", 1)), gradient("bottom", (0, "#8E9BA0", 1), (1, "#5D6B71", 1)),
    gradient("left", (0, "#E9EEEE", 1), (1, "#A9B5B8", 1), across=True), gradient("right", (0, "#A3AFB3", 1), (1, "#DDE4E5", 1), across=True),
    gradient("drum", (0, "#0A1215", .8), (.07, "#0A1215", .42), (.18, "#0A1215", .13), (.32, "#0A1215", 0),
             (.68, "#0A1215", 0), (.82, "#0A1215", .14), (.93, "#0A1215", .44), (1, "#0A1215", .82)),
    gradient("rim", (0, "#0A1215", .42), (.05, "#0A1215", 0), (.95, "#0A1215", 0), (1, "#0A1215", .42), across=True),
    gradient("glass", (0, "#FFFFFF", .2), (.5, "#FFFFFF", .05), (1, "#FFFFFF", .02)),
    gradient("drop", (0, "#04181B", .5), (1, "#04181B", 0)),
    ball("cherry", "#FF8A84", CHERRY, "#7E0F1D"), ball("lemon", "#FFF0A6", LEMON, "#B97F06"),
    ball("leaf", "#7FD3A0", LEAF, "#14512F"), ball("plum", "#B585D8", PLUM, "#381850"),
])

HERO_STYLE = f"""
.reel {{ animation: spin cubic-bezier(.2,.65,.25,1.02) .55s backwards }}
@keyframes spin {{ from {{ transform: translateY(var(--from)) }} }}
.arm {{ animation: arm .9s ease-in-out .1s; transform-origin: 0 0 }}
@keyframes arm {{ 45% {{ transform: scaleY(-.75) }} }}
.ball {{ animation: ball .9s ease-in-out .1s }}
@keyframes ball {{ 45% {{ transform: translateY(234px) }} }}
.mark {{ animation: win .3s steps(1) 3.5s 4 }}
@keyframes win {{ 50% {{ fill: {LEMON} }} }}
.coin {{ animation: coin .5s backwards }}
@keyframes coin {{ from {{ transform: translateY(-60px); animation-timing-function: ease-in }}
60% {{ transform: none; animation-timing-function: ease-out }} 78% {{ transform: translateY(-5px); animation-timing-function: ease-in }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important }} }}"""


def lit(name, cx, cy, size, squash=1):
    """A symbol with volume. Squash flattens it where the drum curves away."""
    drawing = SYMBOLS[name].replace('stroke-width="4"', 'stroke-width="3"')
    for color, id in ROUND.items():
        drawing = drawing.replace(f'fill="{color}"', f'fill="url(#{id})"')
    return (f'<g transform="translate({cx - size / 2:.1f} {cy - size * squash / 2:.1f}) '
            f'scale({size / 100:.3f} {size * squash / 100:.3f})">{drawing}</g>')


def bezel(x, y, w, h, side, radius, name):
    """A mitred metal frame around the opening x, y, w, h: each side catches the light differently."""
    X, Y, R, B = x - side, y - side, x + w + side, y + h + side
    faces = [("top", f"M{X} {Y}H{R}L{x + w} {y}H{x}Z"), ("right", f"M{R} {Y}V{B}L{x + w} {y + h}V{y}Z"),
             ("bottom", f"M{R} {B}H{X}L{x} {y + h}H{x + w}Z"), ("left", f"M{X} {B}V{Y}L{x} {y}V{y + h}Z")]
    return (f'<clipPath id="{name}">{rect(X, Y, w + side * 2, h + side * 2, "#000", radius)}</clipPath>'
            + rect(X - 3, Y + 2, w + side * 2 + 6, h + side * 2 + 6, "#04181B", radius + 3, 'opacity=".38"')
            + f'<g clip-path="url(#{name})">' + "".join(f'<path d="{d}" fill="url(#{face})"/>' for face, d in faces) + "</g>"
            + rect(X + 1, Y + 1, w + side * 2 - 2, h + side * 2 - 2, "none", radius - 1, 'stroke="#fff" stroke-opacity=".55" stroke-width="1.5"')
            + rect(x, y, w, h, "#0A1215"))


def window(x, y, reel_w, height, letters):
    """The framed reels behind glass. Returns (defs, body)."""
    gap, cell = 8, height * .5
    total = reel_w * 3 + gap * 2
    middle = y + height / 2
    size = reel_w * .84 / max(SLAB.width(letter, 1) for letter in letters)
    defs, body = "", bezel(x - 6, y - 6, total + 12, height + 12, 14, 22, "frame")
    for i, letter in enumerate(letters):
        left = x + i * (reel_w + gap)
        center = left + reel_w / 2
        defs += f'<clipPath id="r{i}">{rect(left, y, reel_w, height, "#000", 4)}</clipPath>'
        strip = SLAB.draw(letter, center, middle + size * .355, size, INK, "middle")
        for step in [-1, *range(1, SPIN + 2)]:
            resting = abs(step) == 1
            strip += lit(STRIPS[i][step % 5], center, middle + step * cell * (.92 if resting else 1), cell * .74, .8 if resting else 1)
        body += (f'<g clip-path="url(#r{i})">{rect(left, y, reel_w, height, PAPER)}'
                 f'<g class="reel" style="--from:{-SPIN * cell:.0f}px;animation-duration:{1.7 + i * .6:.1f}s">{strip}</g>'
                 f'{rect(left, y, reel_w, height, "url(#drum)")}{rect(left, y, reel_w, height, "url(#rim)")}</g>')
    slant = height * .42
    defs += f'<clipPath id="pane">{rect(x - 6, y - 6, total + 12, height + 12, "#000", 8)}</clipPath>'
    body += (f'<g clip-path="url(#pane)">{rect(x - 6, y - 6, total + 12, 16, "url(#drop)")}'
             f'<path d="M{x + total * .5:.0f} {y - 6}h{total * .2:.0f}l{-slant:.0f} {height + 12}h{-total * .2:.0f}z'
             f'M{x + total * .74:.0f} {y - 6}h{total * .05:.0f}l{-slant:.0f} {height + 12}h{-total * .05:.0f}z" fill="url(#glass)"/></g>')
    for edge, way in ((x - 18, 1), (x + total + 18, -1)):
        d = f"M{edge} {middle - 15}l{25 * way} 15l{-25 * way} 15z"
        body += f'<path d="{d}" transform="translate(0 3)" fill="#0A1215" opacity=".45"/>'
        body += f'<path class="mark" d="{d}" fill="{CHERRY}" stroke="#7E0F1D" stroke-width="1.5" stroke-linejoin="round"/>'
    return defs, body


def paragraph(lines, x, y, size, width, fill, leading=1.35, font=TEXT):
    out = ""
    for line in lines:
        for row in font.wrap(line, size, width):
            out += font.draw(row, x, y, size, fill)
            y += size * leading
        y += size * .45
    return out


def cabinet(width, height, radius, belt):
    """Enamel body in a metal edge. Below the belt it steps back and holds the coin tray."""
    inner = rect(5, 5, width - 10, height - 10, "{}", radius - 5)
    return (rect(0, 0, width, height, "url(#edge)", radius) + inner.format("url(#enamel)")
            + f'<clipPath id="below">{rect(0, belt, width, height - belt, "#000")}</clipPath>'
            + f'<g clip-path="url(#below)">{inner.format("url(#belly)")}</g>'
            + rect(5, belt + 10, width - 10, 14, "url(#drop)") + rect(5, belt, width - 10, 10, "url(#metal)"))


def tray(x, y, w, h):
    """The payout tray. It is empty until the reels stop, then the coins drop in one by one."""
    out = bezel(x, y, w, h, 7, 16, "tray") + rect(x, y, w, h * .6, "url(#drop)", 8)
    out += f'<clipPath id="well">{rect(x, y, w, h, "#000", 8)}</clipPath><g clip-path="url(#well)">'
    for i, (at, up) in enumerate([(-104, 0), (-52, 1), (2, 0), (56, 1), (108, -2), (-70, 9), (-20, 10), (36, 9), (-38, 19)]):
        cx, cy = x + w / 2 + at, y + h - 7 - up
        out += (f'<g class="coin" style="animation-delay:{3.5 + i * .11:.2f}s"><ellipse cx="{cx}" cy="{cy + 5}" rx="30" ry="9" fill="#8A5C04"/>'
                f'<ellipse cx="{cx}" cy="{cy}" rx="30" ry="9" fill="url(#lemon)" stroke="#9A6A08" stroke-width="1"/>'
                f'<ellipse cx="{cx}" cy="{cy}" rx="22" ry="5.6" fill="none" stroke="#9A6A08" stroke-opacity=".7" stroke-width="1.5"/></g>')
    return out + "</g>"


def nameplate(profile, x, y, size, step):
    """The name in raised letters: a shadow below, then the face."""
    return "".join(SLAB.draw(part, x, y + i * step + drop, size, fill)
                   for drop, fill in ((3, "#07353C"), (0, PAPER)) for i, part in enumerate(profile["name"]))


def hero(profile):
    defs, reels = window(56, 52, 146, 288, profile["reels"])
    body = cabinet(930, 470, 34, 378) + reels + tray(113, 408, 340, 38)
    body += nameplate(profile, 556, 114, 52, 56) + paragraph(profile["about"], 556, 228, 23, 340, PAPER)
    for y in (412, 426, 440):  # pressed vents
        body += rect(556, y, 334, 6, "#04252A", 3) + rect(556, y + 5, 334, 1.5, ENAMEL_LIGHT, 0, 'opacity=".6"')
    # lever
    body += rect(930, 172, 20, 92, "url(#metal)", 4) + rect(940, 184, 30, 68, "url(#metal)", 9) + rect(947, 192, 16, 52, "#0A1215", 8)
    body += (f'<g transform="translate(955 218)">{rect(-6, -128, 12, 128, "url(#rod)", 6, 'class="arm"')}'
             f'<g class="ball"><circle cy="-134" r="25" fill="url(#cherry)"/>'
             f'<ellipse cx="-9" cy="-146" rx="7" ry="4.5" transform="rotate(-32 -9 -146)" fill="#fff" opacity=".85"/></g></g>')
    return svg(1000, 470, body, HERO_DEFS + defs, HERO_STYLE)


def hero_phone(profile):
    defs, reels = window(40, 40, 101, 196, profile["reels"])
    body = cabinet(400, 580, 26, 492) + reels + tray(60, 520, 280, 36)
    body += nameplate(profile, 26, 308, 41, 44) + paragraph(profile["about"], 26, 392, 19, 350, PAPER, 1.3)
    return svg(400, 580, body, HERO_DEFS + defs, HERO_STYLE)


# ---------- everything under the machine: quiet, in GitHub's light or dark theme ----------

THEMES = {
    "light": {"text": INK, "second": "#43545A", "muted": "#5F7076", "line": "#D5DDDC", "empty": "#EAEFED", "accent": ENAMEL, "page": "#FFFFFF"},
    "dark": {"text": "#EDF2F1", "second": "#B4C1C3", "muted": "#8D9DA1", "line": "#2B363A", "empty": "#1B2428", "accent": "#62BAC4", "page": "#0D1117"},
}
PAYS = [(1, "cherry", "1"), (2, "lemon", "2 or 3"), (4, "bell", "4 to 6"), (7, "seven", "7 or more")]


def symbol_for(count):
    return [name for least, name, _ in PAYS if count >= least][-1]


def tile(name, x, y, size, radius, theme):
    """A symbol on a piece of reel paper."""
    edge = f'stroke="{theme["line"]}" stroke-width="1.5"'
    return rect(x + .75, y + .75, size - 1.5, size - 1.5, PAPER, radius, edge) + symbol(name, x + size / 2, y + size / 2, size * .74)


def leaders(rows, x, y, width, size, step, theme):
    """Rows set like a pay table: label, dots, value."""
    out = ""
    for i, (label, value) in enumerate(rows):
        base = y + i * step
        out += TEXT.draw(label, x, base, size, theme["muted"])
        out += SEMI.draw(value, x + width, base, size, theme["text"], "end")
        start, end = x + TEXT.width(label, size) + 10, x + width - SEMI.width(value, size) - 10
        out += (f'<path d="M{end:.0f} {base - 2}H{start:.0f}" stroke="{theme["line"]}" stroke-width="3" '
                f'stroke-linecap="round" stroke-dasharray="0 9"/>')
    return out


def language_shares(repos):
    sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
    total = sum(sizes.values())
    top = sorted(sizes.items(), key=lambda item: -item[1])[:4]
    return [(name, size / total) for name, size in top if size / total >= .01]


def language_bar(shares, x, y, width, size, theme):
    """One bar for all public code. The most used language leads in the accent."""
    colors = [theme["accent"], LEMON, CHERRY, LEAF]
    out, left, label_x = "", x, x
    out += f'<clipPath id="bar">{rect(x, y, width, 12, "#000", 6)}</clipPath><g clip-path="url(#bar)">'
    out += rect(x, y, width, 12, theme["empty"])
    for (_, share), color in zip(shares, colors):
        out += rect(round(left, 1), y, round(share * width, 1), 12, color)
        left += share * width
        out += f'<path d="M{left:.1f} {y}v12" stroke="{theme["page"]}" stroke-width="3"/>' if left < x + width - 3 else ""
    out += "</g>"
    for (name, share), color in zip(shares, colors):
        text = f"{name} {share:.0%}"
        out += f'<circle cx="{label_x + 6:.1f}" cy="{y + 36}" r="6" fill="{color}"/>'
        out += TEXT.draw(text, label_x + 20, y + 42, size, theme["second"])
        label_x += 20 + TEXT.width(text, size) + 24
    return out


def day_cells(days, x, y, cell, gap, columns, theme):
    """The last 28 days, oldest first. Days with contributions show their symbol."""
    out = ""
    for i, (_, count) in enumerate(days[-28:]):
        left, top = round(x + i % columns * (cell + gap), 1), y + i // columns * (cell + gap)
        out += tile(symbol_for(count), left, top, cell, 6, theme) if count else rect(left, top, cell, cell, theme["empty"], 6)
    return out


def legend(x, y, size, theme):
    out = ""
    for _, name, label in PAYS:
        out += tile(name, x, y - 20, 28, 6, theme) + TEXT.draw(label, x + 36, y, size, theme["second"])
        x += 36 + TEXT.width(label, size) + 16
    return out


def stats(profile, days, total, since, repos, theme, phone):
    streak = len(current_streak(days))
    live = [("Public projects", str(len(repos))), ("Contributions in 12 months", f"{total:,}"),
            ("Current streak", f"{streak} day" + ("" if streak == 1 else "s")), ("On GitHub since", since)]
    tools, shares = list(profile["tools"].items()), language_shares(repos)
    heading = lambda text, x, y: SLAB.draw(text, x, y, 24, theme["text"])
    if phone:
        body = heading("Toolbox", 0, 28) + leaders(tools, 0, 66, 400, 17, 32, theme)
        body += heading("On GitHub", 0, 220) + leaders(live, 0, 258, 400, 17, 32, theme)
        body += heading("Last four weeks", 0, 412) + day_cells(days, 0, 432, 52, 6, 7, theme)
        body += legend(0, 690, 17, theme)
        height = 712
        if shares:
            body += heading("Public code", 0, 756) + language_bar(shares, 0, 776, 400, 17, theme)
            height = 836
        return svg(400, height, body)
    body = heading("Toolbox", 0, 28) + leaders(tools, 0, 72, 470, 19, 36, theme)
    body += heading("On GitHub", 530, 28) + leaders(live, 530, 72, 470, 19, 36, theme)
    body += heading("Last four weeks", 0, 244)
    legend_width = sum(36 + TEXT.width(label, 18) + 16 for _, _, label in PAYS) - 16
    body += legend(1000 - legend_width, 242, 18, theme) + day_cells(days, 0, 264, 32, 104 / 27, 28, theme)
    height = 304
    if shares:
        body += heading("Public code", 0, 360) + language_bar(shares, 0, 380, 1000, 18, theme)
        height = 436
    return svg(1000, height, body)


# ---------- buttons and project rows ----------

def button(label, index, phone):
    """Four buttons share one line edge to edge, so each image carries its part of the gaps."""
    slot, height, gap, size = (100, 56, 8, 16) if phone else (250, 68, 16, 22)
    left, width, face = index * gap / 4, slot - gap * 3 / 4, height - 12
    body = rect(left, 5, width, face, "#B98A0B", 12) + rect(left, 0, width, face, LEMON, 12)
    return svg(slot, height, body + SEMI.draw(label, left + width / 2, face / 2 + size * .35, size, INK, "middle"))


def projects_heading(theme, phone):
    return svg(400 if phone else 1000, 36, SLAB.draw("Projects", 0, 28, 24, theme["text"]))


def project_row(project, theme, phone):
    text = "".join(c for c in project["text"] if ord(c) in TEXT.cmap)  # a description may hold emoji
    action, color = ("View code", theme["accent"]) if project["url"] else ("Private for now", theme["muted"])
    width = 400 if phone else 1000
    text_x, text_width, size, most = (76, 324, 17, 3) if phone else (96, 760, 19, 1)
    lines = TEXT.wrap(text, size, text_width)
    if len(lines) > most:
        lines = [*lines[:most - 1], lines[most - 1].rstrip(",.") + "…"]
    title = min(23, (324 if phone else 480) / SLAB.width(project["title"], 1))
    body = rect(0, 0, width, 2, theme["line"])
    if phone:
        height = 100 + len(lines) * 24 + 26
        body += tile(project["symbol"], 0, 22, 60, 10, theme) + SLAB.draw(project["title"], text_x, 42, title, theme["text"])
        body += TEXT.draw(project["tech"], text_x, 68, 16, theme["muted"])
        for i, line in enumerate(lines):
            body += TEXT.draw(line, text_x, 96 + i * 24, size, theme["second"])
        body += SEMI.draw(action, text_x, 100 + len(lines) * 24, 16, color)
    else:
        height = 112
        body += tile(project["symbol"], 0, 20, 72, 12, theme) + SLAB.draw(project["title"], text_x, 50, title, theme["text"])
        body += TEXT.draw(project["tech"], 1000, 50, 18, theme["muted"], "end")
        for line in lines:
            body += TEXT.draw(line, text_x, 80, size, theme["second"])
        body += SEMI.draw(action, 1000, 80, 18, color, "end")
    return svg(width, height, body)


def collect_projects(pinned, repos):
    """Pinned projects first, linked once their repo is public; then every other public repo."""
    public = {r["name"]: r for r in repos}
    projects = [{**p, "url": public.pop(p["repo"], {}).get("url")} for p in pinned]
    for repo in public.values():
        projects.append({
            "repo": repo["name"],
            "title": re.sub(r"[-_]+", " ", repo["name"]),
            "text": repo["description"] or "",
            "tech": (repo["primaryLanguage"] or {}).get("name", ""),
            "symbol": "plum",
            "url": repo["url"],
        })
    return projects


# ---------- output ----------

def picture(name, alt, themed=True, width="100%"):
    """A picture never turns into a link to its own file, which GitHub does to a bare image."""
    sources = "".join(
        f'<source media="{media}" srcset="assets/{name}{suffix}.svg">' for media, suffix in
        ([("(prefers-color-scheme: dark) and (max-width: 600px)", "-phone-dark"), ("(max-width: 600px)", "-phone-light"),
          ("(prefers-color-scheme: dark)", "-dark")] if themed else [("(max-width: 600px)", "-phone")]))
    return (f'<picture>{sources}<img src="assets/{name}{"-light" if themed else ""}.svg" '
            f'width="{width}" alt="{escape(alt)}"></picture>')


def main():
    profile = json.loads((ROOT / "profile.json").read_text())
    days, total, since, repos = fetch(profile["login"])
    projects = collect_projects(profile["projects"], repos)

    files = {"hero": hero(profile), "hero-phone": hero_phone(profile)}
    for i, (label, _) in enumerate(profile["links"]):
        files[f"link-{label.lower()}"] = button(label, i, False)
        files[f"link-{label.lower()}-phone"] = button(label, i, True)
    for mode, theme in THEMES.items():
        for size, phone in (("", False), ("-phone", True)):
            files[f"stats{size}-{mode}"] = stats(profile, days, total, since, repos, theme, phone)
            files[f"projects{size}-{mode}"] = projects_heading(theme, phone)
            for p in projects:
                files[f"project-{p['repo']}{size}-{mode}"] = project_row(p, theme, phone)
    for old in ASSETS.glob("*.svg"):
        if old.name != "icon.svg":
            old.unlink()
    for name, content in files.items():
        (ASSETS / f"{name}.svg").write_text(content)

    links = "".join(f'<a href="{escape(url)}">{picture("link-" + label.lower(), f"{label} @{profile['login']}", False, "24.9%")}</a>'
                    for label, url in profile["links"])
    rows = []
    for p in projects:
        row = picture(f"project-{p['repo']}", f"{p['title']}: {p['text']}. {p['tech']}")
        rows.append(f'<a href="{escape(p["url"])}">{row}</a>' if p["url"] else row)
    tools = ". ".join(f"{label}: {value}" for label, value in profile["tools"].items())
    summary = f"{tools}. {len(repos)} public projects, {total} contributions in the last 12 months"
    (ROOT / "README.md").write_text(f"""<!-- Generated by scripts/build.py. Edit profile.json instead. -->
<a href="https://github.com/{profile["login"]}" title="Spin again">{picture("hero", ". ".join([" ".join(profile["name"]), *profile["about"]]), False)}</a>

<p>{links}</p>

{picture("stats", summary)}

{picture("projects", "Projects")}
{chr(10).join(rows)}

<sub>Redrawn twice a day by a GitHub Action</sub>
""")


if __name__ == "__main__":
    main()
