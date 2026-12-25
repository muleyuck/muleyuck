# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "brotli==1.2.1",
#   "fonttools==4.69.1",
#   "uharfbuzz==0.57.0",
# ]
# ///
"""Build profile-light.svg and profile-dark.svg.

    uv run scripts/build_profile.py

GitHub loads the SVG through <img>, which cannot fetch external fonts, so the
fonts are subset to the glyphs in use and embedded as WOFF2. Glyph positions
come from HarfBuzz so the per-letter animation and the underlines line up with
the real (kerned) text. Source fonts are downloaded from google/fonts at a
pinned commit into .cache/fonts/.
"""

import base64
import io
import pathlib
import urllib.parse
import urllib.request

import uharfbuzz as hb
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "fonts"
FONTS_COMMIT = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
FONT_PATHS = {
    "fraunces": "ofl/fraunces/Fraunces[SOFT,WONK,opsz,wght].ttf",
    "geist": "ofl/geist/Geist[wght].ttf",
    "geist_mono": "ofl/geistmono/GeistMono[wght].ttf",
}

THEMES = {
    "light": dict(bg="#f6f8fa", line="#d0d7de", ink="#1f2328", sub="#57606a", faint="#8c959f", accent="#8250df"),
    "dark": dict(bg="#161b22", line="#30363d", ink="#e6edf3", sub="#9da7b3", faint="#6e7681", accent="#b392f0"),
}

NAME = "muleyuck"
STACK = "TypeScript · Go · Rust · Lua"
# ("b", text) is body text in Geist; ("e", text) is emphasised in Fraunces with an underline.
LINES = [
    [("b", "I build "), ("e", "web applications"), ("b", " for work,")],
    [("b", "and developer tools for the "), ("e", "terminal"), ("b", " on the side.")],
]
TITLE = "muleyuck — I build web applications for work, and developer tools for the terminal on the side."

HEIGHT = 280
X0, NAME_Y = 56, 160
NAME_SIZE, NAME_TRACK = 100, -0.03
BODY_SIZE, EM_SIZE = 18, 21


def font_file(key):
    path = CACHE / pathlib.Path(FONT_PATHS[key]).name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://raw.githubusercontent.com/google/fonts/{FONTS_COMMIT}/{urllib.parse.quote(FONT_PATHS[key])}"
        with urllib.request.urlopen(url) as res:
            path.write_bytes(res.read())
    return path


def instance(key, axes):
    font = instancer.instantiateVariableFont(TTFont(font_file(key)), axes)
    font.recalcTimestamp = False  # keep the source font's date so rebuilds are byte-identical
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def face(family, data, text):
    font = TTFont(io.BytesIO(data), recalcTimestamp=False)
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern"]
    subsetter = subset.Subsetter(opts)
    subsetter.populate(text=text)
    subsetter.subset(font)
    buf = io.BytesIO()
    font.flavor = "woff2"
    font.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{b64}) format('woff2')}}"


def advances(data, text, size, track=0.0):
    """x offset of each glyph and the total advance, shaped with kerning."""
    font = hb.Font(hb.Face(hb.Blob(data)))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True})
    xs, x = [], 0.0
    for pos in buf.glyph_positions:
        xs.append(x)
        x += pos.x_advance * size / font.face.upem + track
    return xs, x


def width(data, text, size):
    return advances(data, text, size)[1]


def build(c, fonts):
    name, em, body, mono = fonts["name"], fonts["em"], fonts["body"], fonts["mono"]
    xs, _ = advances(name, NAME, NAME_SIZE, NAME_TRACK * NAME_SIZE)
    # After an in-page (Turbo) navigation on GitHub, Chrome can freeze the SVG on its first
    # frame. Keep the letters visible there, and hide them only from 1ms until they fade in.
    letters = "".join(
        f'<text class="ch" style="animation:hide {0.2 + i * 0.09:.2f}s .001s,soft 1.6s cubic-bezier(.22,1,.36,1) {0.2 + i * 0.09:.2f}s" x="{X0 - 4 + x:.2f}" y="{NAME_Y}">{ch}</text>'
        for i, (ch, x) in enumerate(zip(NAME, xs))
    )
    texts, unders, body_chars, em_chars = [], [], "", ""
    for li, parts in enumerate(LINES):
        y = 210 + li * 30
        x = X0
        spans = []
        for kind, t in parts:
            if kind == "b":
                spans.append(f'<tspan class="body">{t}</tspan>')
                x += width(body, t, BODY_SIZE)
                body_chars += t
            else:
                w = width(em, t, EM_SIZE)
                spans.append(f'<tspan class="em">{t}</tspan>')
                em_chars += t
                # stop the underline before trailing punctuation
                tw = w - (width(em, t[-1], EM_SIZE) if t[-1] in ".," else 0)
                unders.append(
                    f'<line stroke="{c["accent"]}" stroke-width="1.5" x1="{x:.1f}" y1="{y + 8}" x2="{x + tw:.1f}" y2="{y + 8}"/>'
                )
                x += w
        texts.append(f'<text x="{X0}" y="{y}">{"".join(spans)}</text>')
    css = f"""{face('S', name, NAME)}{face('SE', em, em_chars)}{face('G', body, body_chars)}{face("M", mono, STACK + ' ·')}
.lab{{font:12px 'M';fill:{c['faint']};letter-spacing:.18em}}.stack{{font:12px 'M';fill:{c['faint']}}}
.ch{{font:100px 'S';fill:{c['ink']}}}
@keyframes hide{{from,to{{opacity:0}}}}@keyframes soft{{from{{opacity:0;filter:blur(2.5px);transform:translateY(10px)}}}}
.body{{font:{BODY_SIZE}px 'G';fill:{c['sub']}}}.em{{font:{EM_SIZE}px 'SE';fill:{c['ink']}}}.fld{{font:13px 'M';fill:{c['sub']}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{HEIGHT}" viewBox="0 0 840 {HEIGHT}" role="img" aria-labelledby="title"><title id="title">{TITLE}</title>
<style>{css}</style>
<rect x=".5" y=".5" width="839" height="{HEIGHT - 1}" rx="16" fill="{c['bg']}" stroke="{c['line']}"/>
<text class="stack" x="{X0}" y="62">{STACK}</text>
{letters}
{''.join(texts)}{''.join(unders)}
</svg>
"""


def main():
    fonts = {
        "name": instance("fraunces", {"wght": 500, "opsz": 144, "SOFT": 0, "WONK": 0}),
        "em": instance("fraunces", {"wght": 500, "opsz": 24, "SOFT": 0, "WONK": 0}),
        "body": instance("geist", {"wght": 400}),
        "mono": instance("geist_mono", {"wght": 500}),
    }
    for mode, colors in THEMES.items():
        (ROOT / f"profile-{mode}.svg").write_text(build(colors, fonts))


if __name__ == "__main__":
    main()
