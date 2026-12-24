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

ENAMEL, ENAMEL_DARK, CHROME = "#0F5E68", "#0A434B", "#D3DCDD"
PAPER, INK = "#FBFCF7", "#14262B"
CHERRY, LEMON, LEAF, PLUM = "#D62839", "#F6C62F", "#2F8F5B", "#6C3A8E"

# ---------- data ----------

QUERY = """query($login: String!) { user(login: $login) {
  contributionsCollection { contributionCalendar { totalContributions
    weeks { contributionDays { date contributionCount } } } }
  repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER,
               orderBy: {field: PUSHED_AT, direction: DESC}) {
    nodes { name description url primaryLanguage { name } } } } }"""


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
    return days, calendar["totalContributions"], user["repositories"]["nodes"]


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


SLAB, TEXT, BOLD = Font("AlfaSlabOne-Regular.ttf"), Font("Barlow-Medium.ttf"), Font("Barlow-Bold.ttf")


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


SHADE = (f'<linearGradient id="shade" x2="0" y2="1"><stop offset="0" stop-color="{INK}" stop-opacity=".5"/>'
         f'<stop offset=".28" stop-color="{INK}" stop-opacity="0"/><stop offset=".72" stop-color="{INK}" stop-opacity="0"/>'
         f'<stop offset="1" stop-color="{INK}" stop-opacity=".5"/></linearGradient>')


def svg(width, height, body, defs="", style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
            f'<defs>{defs}</defs><style>{style}</style>{body}</svg>\n')


# ---------- hero: three reels that spin once and stop on the initials ----------

STRIPS = [["bell", "cherry", "lemon", "seven", "plum"], ["seven", "lemon", "bell", "plum", "cherry"],
          ["cherry", "plum", "seven", "lemon", "bell"]]
SPIN = 10  # symbols that pass before a reel stops

HERO_STYLE = f"""
.reel {{ animation: spin cubic-bezier(.2,.65,.25,1.02) .55s backwards }}
@keyframes spin {{ from {{ transform: translateY(var(--from)) }} }}
.arm {{ animation: arm .9s ease-in-out .1s; transform-origin: 0 0 }}
@keyframes arm {{ 45% {{ transform: scaleY(-.75) }} }}
.ball {{ animation: ball .9s ease-in-out .1s }}
@keyframes ball {{ 45% {{ transform: translateY(234px) }} }}
.mark {{ animation: win .3s steps(1) 3.5s 4 }}
@keyframes win {{ 50% {{ fill: {LEMON} }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important }} }}"""


def window(x, y, reel_w, height, letters):
    """The chrome-framed reels. Returns (defs, body)."""
    gap, cell = 8, height * .62
    total = reel_w * 3 + gap * 2
    middle = y + height / 2
    size = min(cell * 1.04, reel_w * .84 / max(SLAB.width(letter, 1) for letter in letters))
    defs, body = SHADE, rect(x - 16, y - 16, total + 32, height + 32, CHROME, 22)
    body += rect(x - 6, y - 6, total + 12, height + 12, INK, 12)
    for i, letter in enumerate(letters):
        left = x + i * (reel_w + gap)
        center = left + reel_w / 2
        defs += f'<clipPath id="r{i}">{rect(left, y, reel_w, height, "#000", 6)}</clipPath>'
        strip = SLAB.draw(letter, center, middle + size * .355, size, INK, "middle")
        for step in [-1, *range(1, SPIN + 2)]:
            strip += symbol(STRIPS[i][step % 5], center, middle + step * cell, cell * .72)
        body += (f'<g clip-path="url(#r{i})">{rect(left, y, reel_w, height, PAPER)}'
                 f'<g class="reel" style="--from:{-SPIN * cell:.0f}px;animation-duration:{1.7 + i * .6:.1f}s">{strip}</g>'
                 f'{rect(left, y, reel_w, height, "url(#shade)")}</g>')
    for edge, way in ((x - 16, 1), (x + total + 16, -1)):
        body += f'<path class="mark" d="M{edge} {middle - 15}l{24 * way} 15l{-24 * way} 15z" fill="{CHERRY}"/>'
    return defs, body


def paragraph(lines, x, y, size, width, fill, leading=1.35, font=TEXT):
    out = ""
    for line in lines:
        for row in font.wrap(line, size, width):
            out += font.draw(row, x, y, size, fill)
            y += size * leading
        y += size * .45
    return out


def hero(profile):
    defs, reels = window(56, 56, 146, 288, profile["reels"])
    body = rect(0, 0, 930, 400, ENAMEL, 34) + reels
    for i, part in enumerate(profile["name"]):
        body += SLAB.draw(part, 556, 118 + i * 56, 52, PAPER)
    body += paragraph(profile["about"], 556, 232, 23, 340, PAPER)
    # lever
    body += rect(930, 176, 22, 84, CHROME, 5) + rect(944, 196, 22, 44, INK, 8)
    body += (f'<g transform="translate(955 218)">{rect(-6, -128, 12, 128, CHROME, 6, 'class="arm"')}'
             f'<g class="ball"><circle cy="-134" r="25" fill="{CHERRY}"/><path d="M-13 -137a14 14 0 0 1 10-12" fill="none" stroke="#fff" '
             f'stroke-width="5" stroke-linecap="round"/></g></g>')
    return svg(1000, 400, body, defs, HERO_STYLE)


def hero_phone(profile):
    defs, reels = window(40, 40, 101, 196, profile["reels"])
    body = rect(0, 0, 400, 500, ENAMEL, 26) + reels
    for i, part in enumerate(profile["name"]):
        body += SLAB.draw(part, 26, 308 + i * 44, 41, PAPER)
    body += paragraph(profile["about"], 26, 394, 19, 350, PAPER, 1.3)
    return svg(400, 500, body, defs, HERO_STYLE)


# ---------- activity: the last four weeks on seven reels ----------

PAYS = [(1, "cherry", "1 contribution"), (2, "lemon", "2 or 3"), (4, "bell", "4 to 6"), (7, "seven", "7 or more")]


def symbol_for(count):
    return [name for least, name, _ in PAYS if count >= least][-1]


def grid(days, streak, x, y, w, h, gap):
    """Rows are weeks, Monday first. The running streak is lit."""
    counts, today = dict(days), days[-1][0]
    monday = today.toordinal() - today.weekday() - 21
    out = rect(x - 12, y - 12, 7 * w + 6 * gap + 24, 4 * h + 24, CHROME, 16)
    out += rect(x - 5, y - 5, 7 * w + 6 * gap + 10, 4 * h + 10, INK, 9)
    for column, label in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
        left = x + column * (w + gap)
        out += rect(left, y, w, 4 * h, PAPER, 5)
        for row in range(4):
            day = date.fromordinal(monday + row * 7 + column)
            cx, cy = left + w / 2, y + row * h + h / 2
            if day in streak:
                out += rect(left, y + row * h, w, h, LEMON, 5, 'fill-opacity=".45"')
            if counts.get(day):
                out += symbol(symbol_for(counts[day]), cx, cy, min(w, h) * .74)
            elif day <= today:
                out += f'<circle cx="{cx}" cy="{cy}" r="4" fill="{INK}" fill-opacity=".22"/>'
        out += rect(left, y, w, 4 * h, "url(#shade)", 5, 'opacity=".3"')
        out += TEXT.draw(label, left + w / 2, y + 4 * h + 38, 18, PAPER, "middle")
    return out


def counter(x, y, label, value):
    """A mechanical counter: one little window per digit."""
    out = ""
    for i, digit in enumerate(str(value).rjust(4)):
        out += rect(x + i * 32, y, 29, 42, INK, 5)
        out += BOLD.draw(digit.replace(" ", "0"), x + i * 32 + 14.5, y + 31, 29,
                         PAPER if digit != " " else "#4B6067", "middle")
    return out + TEXT.draw(label, x + 142, y + 28, 19, PAPER)


def activity(days, total, phone):
    streak = current_streak(days)
    counters = [("in the last 12 months", total), ("day in a row" if len(streak) == 1 else "days in a row", len(streak))]
    if phone:
        width, height = 400, 640
        body = rect(0, 0, width, height, ENAMEL, 26) + SLAB.draw("Last four weeks", 26, 54, 29, PAPER)
        body += grid(days, streak, 30, 88, 46, 54, 3)
        pays_at = [(26 + i % 2 * 186, 400 + i // 2 * 54) for i in range(4)]
        counters_at = [(26, 512), (26, 570)]
    else:
        width, height = 1000, 430
        body = rect(0, 0, width, height, ENAMEL, 34) + SLAB.draw("Last four weeks", 40, 66, 36, PAPER)
        body += grid(days, streak, 52, 106, 74, 66, 6)
        pays_at = [(656, 122 + i * 50) for i in range(4)]
        counters_at = [(656, 306), (656, 360)]
    for (_, name, label), (x, y) in zip(PAYS, pays_at):
        body += symbol(name, x + 20, y, 40) + TEXT.draw(label, x + 54, y + 7, 20, PAPER)
    for (label, value), (x, y) in zip(counters, counters_at):
        body += counter(x, y, label, value)
    return svg(width, height, body, SHADE)


# ---------- buttons and project cards ----------

def button(label):
    body = rect(0, 5, 190, 51, "#B98A0B", 14) + rect(0, 0, 190, 50, LEMON, 14)
    return svg(190, 68, body + BOLD.draw(label, 95, 33, 23, INK, "middle"))


def project_card(project):
    body = rect(0, 0, 490, 210, ENAMEL, 26) + rect(20, 22, 136, 166, CHROME, 16)
    body += rect(27, 29, 122, 152, PAPER, 9) + symbol(project["symbol"], 88, 105, 86)
    body += rect(27, 29, 122, 152, "url(#shade)", 9, 'opacity=".7"')
    body += SLAB.draw(project["title"], 178, 56, min(27, 292 / SLAB.width(project["title"], 1)), PAPER)
    text = "".join(c for c in project["text"] if ord(c) in TEXT.cmap)  # a description may hold emoji
    lines = TEXT.wrap(text, 18.5, 285)
    if len(lines) > 4:
        lines = [*lines[:3], lines[3] + "…"]
    for i, line in enumerate(lines):
        body += TEXT.draw(line, 178, 86 + i * 23.5, 18.5, PAPER)
    return svg(490, 224, body + BOLD.draw(project["tech"], 178, 184, 17.5, LEMON), SHADE)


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

def linked(url, image):
    return f'<a href="{escape(url)}">{image}</a>' if url else image


def responsive(name, alt):
    return (f'<picture><source media="(max-width: 600px)" srcset="assets/{name}-phone.svg">'
            f'<img src="assets/{name}.svg" width="100%" alt="{escape(alt)}"></picture>')


def main():
    profile = json.loads((ROOT / "profile.json").read_text())
    days, total, repos = fetch(profile["login"])
    projects = collect_projects(profile["projects"], [r for r in repos if r["name"] != profile["login"]])

    for old in ASSETS.glob("project-*.svg"):
        old.unlink()
    files = {"hero": hero(profile), "hero-phone": hero_phone(profile),
             "activity": activity(days, total, False), "activity-phone": activity(days, total, True)}
    files |= {f"link-{label.lower()}": button(label) for label, _ in profile["links"]}
    files |= {f"project-{p['repo']}": project_card(p) for p in projects}
    for name, content in files.items():
        (ASSETS / f"{name}.svg").write_text(content)

    links = "\n".join(linked(url, f'<img src="assets/link-{label.lower()}.svg" width="160" alt="{label}">')
                      for label, url in profile["links"])
    cards = "\n".join(linked(p["url"], f'<img src="assets/project-{p["repo"]}.svg" width="410" alt="'
                             + escape(f"{p['title']}: {p['text']} {p['tech']}") + '">') for p in projects)
    about = " ".join([" ".join(profile["name"]) + ".", *profile["about"]])
    summary = f"{total} contributions in the last 12 months, current streak in days: {len(current_streak(days))}"
    (ROOT / "README.md").write_text(f"""<!-- Generated by scripts/build.py. Edit profile.json instead. -->
{responsive("hero", about)}

<p align="center">
{links}
</p>

{responsive("activity", summary)}

<p align="center">
{cards}
</p>

<p align="center">{escape(profile["tools"])}</p>

<p align="center"><sub>A GitHub Action redraws this page twice a day.</sub></p>
""")


if __name__ == "__main__":
    main()
