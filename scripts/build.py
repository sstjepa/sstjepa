"""Redraws the profile: reads profile.json and public GitHub data, writes assets/*.svg and README.md.

Run locally with: GITHUB_TOKEN=$(gh auth token) python scripts/build.py
"""
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

ENAMEL = "#0F5E68"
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
}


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


def coin(cx, cy, r, thick):
    """A gold coin seen from slightly above."""
    return (f'<ellipse cx="{cx}" cy="{cy + thick}" rx="{r:.1f}" ry="{r * .3:.1f}" fill="#8A5C04"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{r:.1f}" ry="{r * .3:.1f}" fill="url(#lemon)" stroke="#9A6A08" stroke-width="1"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{r * .73:.1f}" ry="{r * .19:.1f}" fill="none" stroke="#9A6A08" stroke-opacity=".7" stroke-width="{r / 20:.1f}"/>')


def tray(x, y, w, h):
    """The payout tray. It is empty until the reels stop, then the coins drop in one by one."""
    out = bezel(x, y, w, h, 7, 16, "tray") + rect(x, y, w, h * .6, "url(#drop)", 8)
    out += f'<clipPath id="well">{rect(x, y, w, h, "#000", 8)}</clipPath><g clip-path="url(#well)">'
    for i, (at, up) in enumerate([(-104, 0), (-52, 1), (2, 0), (56, 1), (108, -2), (-70, 9), (-20, 10), (36, 9), (-38, 19)]):
        cx, cy = x + w / 2 + at, y + h - 7 - up
        out += f'<g class="coin" style="animation-delay:{3.5 + i * .11:.2f}s">{coin(cx, cy, 30, 5)}</g>'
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
    "light": {"text": INK, "second": "#43545A", "muted": "#5F7076", "line": "#D5DDDC", "empty": "#E3E9E7", "accent": ENAMEL, "page": "#FFFFFF"},
    "dark": {"text": "#EDF2F1", "second": "#B4C1C3", "muted": "#8D9DA1", "line": "#2B363A", "empty": "#1F292D", "accent": "#62BAC4", "page": "#0D1117"},
}


def toolbox(tools, theme, phone):
    """Every tool as its logo on a piece of reel paper. Groups wrap to the next row when they do not fit."""
    width, pitch, size, between, text = (400, 80, 60, 12, 15) if phone else (1000, 70, 58, 30, 15)
    body, x, y = SLAB.draw("Toolbox", 0, 28, 24, theme["text"]), 0, 48
    for group, names in tools.items():
        names = names.split(", ")
        if x and x + len(names) * pitch - (pitch - size) > width:
            x, y = 0, y + 148
        body += TEXT.draw(group, x, y + 20, 17, theme["muted"])
        for name in names:
            logo = LOGOS.get(name)
            body += rect(x + .75, y + 34.75, size - 1.5, size - 1.5, PAPER, 10, f'stroke="{theme["line"]}" stroke-width="1.5"')
            if logo:
                body += f'<path transform="translate({x + size / 2 - 16.8:.1f} {y + 34 + size / 2 - 16.8:.1f}) scale(1.4)" d="{logo["path"]}" fill="{logo["color"]}"/>'
            else:
                body += SLAB.draw(name[:1], x + size / 2, y + 34 + size / 2 + 11, 30, LEAF, "middle")
            for i, line in enumerate(TEXT.wrap(name, text, pitch - 2)):
                wide = TEXT.width(line, text)
                fit = min(1, (pitch - 11) / wide)  # a long name shrinks to clear its neighbour and never starts outside the picture
                body += TEXT.draw(line, max(x + size / 2, wide * fit / 2), y + 34 + size + 20 + i * 17, round(text * fit, 1), theme["second"], "middle")
            x += pitch
        x += between
    return svg(width, y + 134, body)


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
    top = sorted(sizes.items(), key=lambda item: -item[1])[:3]
    return [(name, size / total) for name, size in top if size / total >= .01]


def language_bar(shares, x, y, width, size, theme):
    """One bar for all public code. The most used language leads in the accent."""
    colors = [theme["accent"], LEMON, CHERRY]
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


def monthly(days, moved):
    """Contributions in each of the last 12 calendar months, oldest first, after move_coins from profile.json."""
    sums = {}
    for day, count in days:
        sums[day.year, day.month] = sums.get((day.year, day.month), 0) + count
    return [(date(year, month, 1).strftime("%b"), max(0, count + moved.get(f"{year}-{month:02}", 0))) for (year, month), count in sorted(sums.items())[-12:]]


def coin_chart(months, x, y, width, tall, size, theme):
    """A stack of coins for every month. When a stack would get too tall, a coin is worth more."""
    worth = max(1, -(-max(count for _, count in months) // 14))
    step, base, thick = width / len(months), y + tall, (tall - 72) / 14
    body = SLAB.draw("Coins by month", x, y + 28, 24, theme["text"])
    body += TEXT.draw(f"1 coin is {worth} contribution" + ("" if worth == 1 else "s"), x + width, y + 27, size, theme["muted"], "end")
    for i, (name, count) in enumerate(months):
        cx = round(x + step * (i + .5), 1)
        stack = -(-count // worth)
        body += f'<ellipse cx="{cx}" cy="{base + 2}" rx="{step * .43:.1f}" ry="6" fill="{theme["empty"]}"/>'
        for level in range(stack):
            body += coin(cx, round(base - thick * (level + .5), 1), step * .39, round(thick * .65, 1))
        if count:
            body += SEMI.draw(str(count), cx, base - 14 - stack * thick, size, theme["text"], "middle")
        body += TEXT.draw(name, cx, base + 30, 15, theme["muted"], "middle")
    return body


def stats(days, months, total, since, repos, theme, phone):
    streak = len(current_streak(days))
    live = [("Public projects", str(len(repos))), ("Contributions in 12 months", f"{total:,}"),
            ("Current streak", f"{streak} day" + ("" if streak == 1 else "s")), ("On GitHub since", since)]
    shares = language_shares(repos)
    width, size, step = (400, 17, 32) if phone else (440, 19, 36)
    body = SLAB.draw("On GitHub", 0, 28, 24, theme["text"]) + leaders(live, 0, 72, width, size, step, theme)
    if shares:
        body += language_bar(shares, 0, 72 + step * 3 + 20, width, size - 1, theme)
    body += coin_chart(months, 0, 262, 400, 176, 16, theme) if phone else coin_chart(months, 500, 0, 500, 212, 18, theme)
    return svg(400 if phone else 1000, 476 if phone else 252, body, ball("lemon", "#FFF0A6", LEMON, "#B97F06"))


# ---------- buttons ----------

LOGOS = json.loads((ROOT / "scripts/logos.json").read_text())  # from simple-icons (CC0), in a 24 x 24 box


def button(label, handle, index, phone):
    """A push button from the machine: a cap of reel paper set into a piece of the cabinet.
    Four buttons share one line edge to edge, so each image carries its part of the gaps."""
    slot, height, gap, side = (100, 98, 8, 6) if phone else (250, 84, 16, 8)
    left, width = index * gap / 4 + side, slot - gap * 3 / 4 - side * 2
    top, tall = side, height - side * 2
    body = rect(left - side, 0, width + side * 2, height, "url(#edge)", 14) + rect(left - side + 2, 2, width + side * 2 - 4, height - 4, "url(#enamel)", 12)
    body += rect(left, top, width, tall, "#0A1215", 7)
    body += rect(left + 1.5, top + 1.5, width - 3, tall - 3, "#A3ABA3", 6) + rect(left + 1.5, top + 1.5, width - 3, tall - 7, "url(#cap)", 6)
    logo = LOGOS.get(label)
    if phone:
        middle = left + width / 2
        if logo:
            body += f'<path transform="translate({middle - 12:.1f} {top + 13})" d="{logo["path"]}" fill="{INK}"/>'
        body += SEMI.draw(label, middle, top + 56, 15, INK, "middle") + TEXT.draw(handle, middle, top + 74, 14.5, "#43545A", "middle")
    else:
        text_x = left + (66 if logo else 20)
        if logo:
            body += f'<path transform="translate({left + 19:.1f} {top + tall / 2 - 17:.1f}) scale(1.3)" d="{logo["path"]}" fill="{INK}"/>'
        body += SLAB.draw(label, text_x, top + 30, 20, INK) + TEXT.draw(handle, text_x, top + 52, 19, "#43545A")
    return svg(slot, height, body, HERO_DEFS + gradient("cap", (0, "#FFFFFF", 1), (.5, PAPER, 1), (1, "#E3E7DF", 1)))


# ---------- project cards: each picture shows what the project does, in a 480 x 180 box ----------

def map_art():
    """City Slagalica: a quiz unlocks when you come within its circle."""
    street = "M-10 52L500 20M-10 150L500 118M70-10L104 190M190-10L214 190M330-10L352 190M430-10L446 190"
    def pin(x, y, size, fill):
        return (f'<ellipse cx="{x}" cy="{y}" rx="{size * .3:.0f}" ry="{size * .1:.0f}" fill="{INK}" opacity=".25"/>'
                f'<g transform="translate({x} {y}) scale({size / 60:.2f})"><path d="M0 0C-16-22-24-31-24-43A24 24 0 0 1 24-43C24-31 16-22 0 0Z" fill="{fill}"/>'
                f'<circle cy="-43" r="9" fill="{PAPER}"/></g>')
    return (rect(0, 0, 480, 180, "#E4E8DA") + rect(112, 52, 76, 78, "#A9CFA4", 6) + rect(362, 34, 62, 76, "#A9CFA4", 6)
            + '<path d="M-10 108C80 70 130 160 250 150S400 150 500 60" fill="none" stroke="#8CC3CB" stroke-width="24"/>'
            + f'<path d="{street}" stroke="#C9D0C2" stroke-width="15"/><path d="{street}" stroke="#fff" stroke-width="11"/>'
            + f'<circle cx="262" cy="112" r="58" fill="{ENAMEL}" fill-opacity=".16" stroke="{ENAMEL}" stroke-width="2.5" stroke-dasharray="7 6"/>'
            + pin(122, 70, 30, "#7C898D") + pin(392, 146, 30, "#7C898D") + pin(262, 112, 74, "url(#cherry)")
            + f'<circle cx="226" cy="132" r="11" fill="#fff"/><circle cx="226" cy="132" r="7.5" fill="{ENAMEL}"/>')


def photo_art():
    """MMS: the same picture before and after the Invert filter."""
    def scene(sky, sun, back, front, ground):
        return (rect(0, 0, 480, 180, sky) + f'<circle cx="240" cy="58" r="30" fill="{sun}"/><path d="M-10 180L90 62L160 128L250 74L350 150L420 96L500 170V190H-10Z" fill="{back}"/>'
                f'<path d="M-10 190V150L70 116L170 164L300 112L400 158L500 128V190Z" fill="{front}"/><path d="M-10 166Q240 142 500 170V190H-10Z" fill="{ground}"/>')
    colors = ["#9FD3DA", LEMON, "#5A8F99", LEAF, "#1F6B43"]
    inverted = ["#" + "".join(f"{255 - int(c[i:i + 2], 16):02X}" for i in (1, 3, 5)) for c in colors]
    return (scene(*colors) + f'<clipPath id="after">{rect(240, 0, 240, 180, "#000")}</clipPath><g clip-path="url(#after)">{scene(*inverted)}</g>'
            + f'{rect(238, 0, 4, 180, PAPER)}<circle cx="240" cy="116" r="17" fill="{PAPER}"/>'
            + f'<path d="M234 109l-7 7 7 7M246 109l7 7-7 7" fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')


def atoll_art():
    """Atoll: green has joined two islands with a chain of stones."""
    green = {(-4, 2), (-3, 1), (-2, 1), (-1, 0), (0, 0), (1, -1), (2, -1), (3, -2), (4, -2)}
    red = {(-2, 0), (-1, 1), (0, -1), (1, 0), (2, -2), (0, 1), (-3, 2), (3, -1)}
    out = rect(0, 0, 480, 180, "url(#enamel)")
    for q in range(-7, 8):
        for r in range(-8, 9):
            x, y = 240 + q * 36, 90 + 41.6 * (r + q / 2)
            if not -30 < y < 210:
                continue
            island = (LEAF if (q, r) in {(-5, 2), (-5, 3), (5, -2), (5, -3)} else CHERRY if (q, r) in {(-5, 1), (-5, 4), (5, -4), (5, -1)}
                      else ENAMEL_LIGHT if abs(q) > 5 else PAPER)
            points = " ".join(f"{x + 22 * a:.1f},{y + 22 * b:.1f}" for a, b in [(1, 0), (.5, .866), (-.5, .866), (-1, 0), (-.5, -.866), (.5, -.866)])
            out += f'<polygon points="{points}" fill="{island}"/>'
            if (q, r) in green | red:
                out += (f'<circle cx="{x + 1}" cy="{y + 3:.1f}" r="14" fill="{INK}" opacity=".3"/>'
                        f'<circle cx="{x}" cy="{y:.1f}" r="14" fill="url(#{"leaf" if (q, r) in green else "cherry"})"/>')
    return out


def cipher_art():
    """ZI: plain text on the left, the start of the same lines after RC4 with the key "sstjepa" on the right."""
    plain = ["I build", "software", "from Nis", "Serbia"]
    secret = ["C2 EC 77 16 28", "4C 6A CB 2B BA", "20 69 AE 2C 7B", "25 A4 4A 14 FE"]
    out = rect(0, 0, 480, 180, "url(#belly)")
    for i, (before, after) in enumerate(zip(plain, secret)):
        out += SEMI.draw(before, 164, 48 + i * 34, 22, PAPER, "end") + SEMI.draw(after, 316, 48 + i * 34, 20, "#62BAC4")
    return out + (f'<path d="M208 88V64a32 32 0 0 1 64 0V88" fill="none" stroke="#5D6B71" stroke-width="16"/>'
                  f'<path d="M208 88V64a32 32 0 0 1 64 0V88" fill="none" stroke="#D3DCDD" stroke-width="10"/>'
                  f'{rect(192, 80, 96, 74, "#8A5C04", 12)}{rect(192, 80, 96, 69, "url(#lemon)", 12)}'
                  f'<circle cx="240" cy="108" r="9" fill="{INK}"/><path d="M240 108v22" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>')


def reel_art(project):
    """Any other project: a reel that stopped on the logo of its language, or on its own first letter."""
    logo = LOGOS.get(project["tech"].split(", ")[0])
    def stop(y):
        if logo:
            return f'<path transform="translate(196.8 {y - 43.2:.1f}) scale(3.6)" d="{logo["path"]}" fill="{logo["color"]}"/>'
        return SLAB.draw(project["title"][:1].upper(), 240, y + 38, 106, LEAF, "middle")
    return rect(0, 0, 480, 180, PAPER) + stop(-22) + stop(90) + stop(202) + rect(0, 0, 480, 180, "url(#drum)")


ART = {"pin": map_art, "picture": photo_art, "hexes": atoll_art, "lock": cipher_art}


def heading(text, theme, phone):
    return svg(400 if phone else 1000, 36, SLAB.draw(text, 0, 28, 24, theme["text"]))


def project_card(project, index, theme, phone):
    """Half a row wide. Phones get the picture, the name and the tools."""
    slot, height, gap, art, pad = (200, 236, 12, 108, 12) if phone else (500, 340, 20, 176, 20)
    x, width = index % 2 * gap / 2, slot - gap / 2
    draw = ART.get(project.get("symbol"))
    action, color = ("View code", theme["accent"]) if project["url"] else ("Private for now", theme["muted"])
    body = (f'<clipPath id="card">{rect(x, 0, width, height - gap, "#000", 14)}</clipPath><g clip-path="url(#card)">'
            f'<svg x="{x}" y="0" width="{width}" height="{art}" viewBox="0 0 480 180" preserveAspectRatio="xMidYMid slice">{draw() if draw else reel_art(project)}</svg></g>')
    body += rect(x + .75, .75, width - 1.5, height - gap - 1.5, "none", 13.25, f'stroke="{theme["line"]}" stroke-width="1.5"')
    left, inside, bottom = x + pad, width - pad * 2, height - gap - (16 if phone else 20)
    title = min(18 if phone else 24, inside / SLAB.width(project["title"], 1))
    body += SLAB.draw(project["title"], left, art + (28 if phone else 38), title, theme["text"])
    if phone:
        for i, line in enumerate(clip(TEXT.wrap(project["tech"], 15, inside), 2)):
            body += TEXT.draw(line, left, art + 52 + i * 19, 15, theme["second"])
        return svg(slot, height, body + SEMI.draw(action, left, bottom, 15, color), HERO_DEFS)
    text = "".join(c for c in project["text"] if ord(c) in TEXT.cmap)  # a description may hold emoji
    for i, line in enumerate(clip(TEXT.wrap(text, 19, inside), 2)):
        body += TEXT.draw(line, left, art + 68 + i * 25, 19, theme["second"])
    body += TEXT.draw(project["tech"], left, bottom, 17, theme["muted"]) + SEMI.draw(action, x + width - pad, bottom, 18, color, "end")
    return svg(slot, height, body, HERO_DEFS)


def clip(lines, most):
    return lines if len(lines) <= most else [*lines[:most - 1], lines[most - 1].rstrip(",.") + "…"]


def current_name(login, repo):
    """GitHub redirects the old name of a renamed repo. A private repo is not found and keeps the name it has."""
    request = urllib.request.Request(f"https://api.github.com/repos/{login}/{repo}",
                                     headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            found = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        return repo
    return repo if found["private"] else found["name"]


def collect_projects(login, pinned, repos):
    """Pinned projects first, linked once their repo is public; then every other public repo."""
    public = {r["name"]: r for r in repos}
    pinned = [p if p["repo"] in public else {**p, "repo": current_name(login, p["repo"])} for p in pinned]
    projects = [{**p, "url": public.pop(p["repo"], {}).get("url")} for p in pinned]
    for repo in public.values():
        projects.append({
            "repo": repo["name"],
            "title": re.sub(r"[-_]+", " ", repo["name"]),
            "text": repo["description"] or "",
            "tech": (repo["primaryLanguage"] or {}).get("name", ""),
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
    projects = collect_projects(profile["login"], profile["projects"], repos)
    months = monthly(days, profile["move_coins"])

    files = {"hero": hero(profile), "hero-phone": hero_phone(profile)}
    handle = f"@{profile['login']}"
    for i, (label, _) in enumerate(profile["links"]):
        files[f"link-{label.lower()}"] = button(label, handle, i, False)
        files[f"link-{label.lower()}-phone"] = button(label, handle, i, True)
    for mode, theme in THEMES.items():
        for size, phone in (("", False), ("-phone", True)):
            files[f"toolbox{size}-{mode}"] = toolbox(profile["tools"], theme, phone)
            files[f"stats{size}-{mode}"] = stats(days, months, total, since, repos, theme, phone)
            files[f"projects{size}-{mode}"] = heading("Projects", theme, phone)
            for i, p in enumerate(projects):
                files[f"project-{p['repo']}{size}-{mode}"] = project_card(p, i, theme, phone)
    for old in ASSETS.glob("*.svg"):
        if old.name != "icon.svg":
            old.unlink()
    for name, content in files.items():
        (ASSETS / f"{name}.svg").write_text(content)

    links = "".join(f'<a href="{escape(url)}">{picture("link-" + label.lower(), f"{label} {handle}", False, "24.9%")}</a>'
                    for label, url in profile["links"])
    cards = ""
    for p in projects:
        card = picture(f"project-{p['repo']}", f"{p['title']}: {p['text']}. {p['tech']}", width="49.9%")
        cards += f'<a href="{escape(p["url"])}">{card}</a>' if p["url"] else card
    tools = ". ".join(f"{label}: {value}" for label, value in profile["tools"].items())
    summary = f"{len(repos)} public projects, {total} contributions in the last 12 months"
    (ROOT / "README.md").write_text(f"""<!-- Generated by scripts/build.py. Edit profile.json instead. -->
<a href="https://github.com/{profile["login"]}" title="Spin again">{picture("hero", ". ".join([" ".join(profile["name"]), *profile["about"]]), False)}</a>

<p>{links}</p>

{picture("toolbox", tools)}

{picture("stats", summary)}

{picture("projects", "Projects")}
{cards}

<sub>Redrawn twice a day by a GitHub Action</sub>
""")


if __name__ == "__main__":
    main()
