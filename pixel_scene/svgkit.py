"""Small SVG + math helpers shared by every component and archetype.

Determinism rules for this whole package:
  * no Math.random anywhere; randomness comes from mulberry32(seed)
  * every coordinate that ends up on screen is snapped to the logical pixel grid
  * no external assets, no gradients with many stops except the vignette
"""

import math
import re

from design_system import PALETTE, LOGICAL_W, LOGICAL_H

# ---------------------------------------------------------------- math


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out(t, p=3.0):
    return 1 - (1 - clamp(t)) ** p


def ease_in(t, p=2.0):
    return clamp(t) ** p


def ease_out_back(t, s=1.70158):
    t = clamp(t) - 1
    return 1 + t * t * ((s + 1) * t + s)


def ease_out_elastic(t):
    t = clamp(t)
    if t in (0.0, 1.0):
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * (2 * math.pi) / 3) + 1


def window(t, start, dur, fade=0.25):
    """0..1 envelope: rises over `fade` at start, falls over `fade` at end."""
    if t < start or t > start + dur:
        return 0.0
    a = clamp((t - start) / max(fade, 1e-6))
    b = clamp((start + dur - t) / max(fade, 1e-6))
    return min(a, b)


def mulberry32(seed):
    """Deterministic PRNG. Same seed -> same stream, on every machine."""
    state = [seed & 0xFFFFFFFF]

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = state[0]
        t = (t ^ (t >> 15)) * (t | 1) & 0xFFFFFFFF
        t ^= t + ((t ^ (t >> 7)) * (t | 61) & 0xFFFFFFFF)
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return rnd


def snap(v):
    return float(int(round(v)))


def f(n):
    """Compact number formatting for SVG attributes."""
    if n == int(n):
        return str(int(n))
    return ("%.2f" % n).rstrip("0").rstrip(".")


# ---------------------------------------------------------------- primitives


def rect(x, y, w, h, fill="none", stroke=None, sw=1, opacity=None, cls=None, extra=""):
    a = ['<rect x="%s" y="%s" width="%s" height="%s" fill="%s"'
         % (f(x), f(y), f(w), f(h), fill)]
    if stroke:
        a.append(' stroke="%s" stroke-width="%s"' % (stroke, f(sw)))
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if cls:
        a.append(' class="%s"' % cls)
    if extra:
        a.append(" " + extra)
    a.append("/>")
    return "".join(a)


def poly(points, fill="none", stroke=None, sw=1, opacity=None, cls=None, extra=""):
    pts = " ".join("%s,%s" % (f(p[0]), f(p[1])) for p in points)
    a = ['<polygon points="%s" fill="%s"' % (pts, fill)]
    if stroke:
        a.append(' stroke="%s" stroke-width="%s" stroke-linejoin="miter"' % (stroke, f(sw)))
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if cls:
        a.append(' class="%s"' % cls)
    if extra:
        a.append(" " + extra)
    a.append("/>")
    return "".join(a)


def line(x1, y1, x2, y2, stroke, sw=1, opacity=None, dash=None, cap="butt", cls=None):
    a = ['<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"'
         % (f(x1), f(y1), f(x2), f(y2), stroke, f(sw))]
    if dash:
        a.append(' stroke-dasharray="%s"' % dash)
    if cap != "butt":
        a.append(' stroke-linecap="%s"' % cap)
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if cls:
        a.append(' class="%s"' % cls)
    a.append("/>")
    return "".join(a)


def pline(points, stroke, sw=1, opacity=None, dash=None, cls=None):
    pts = " ".join("%s,%s" % (f(p[0]), f(p[1])) for p in points)
    a = ['<polyline points="%s" fill="none" stroke="%s" stroke-width="%s" '
         'stroke-linejoin="miter" stroke-linecap="butt"' % (pts, stroke, f(sw))]
    if dash:
        a.append(' stroke-dasharray="%s"' % dash)
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if cls:
        a.append(' class="%s"' % cls)
    a.append("/>")
    return "".join(a)


def circle(cx, cy, r, fill="none", stroke=None, sw=1, opacity=None, cls=None):
    a = ['<circle cx="%s" cy="%s" r="%s" fill="%s"'
         % (f(cx), f(cy), f(r), fill)]
    if stroke:
        a.append(' stroke="%s" stroke-width="%s"' % (stroke, f(sw)))
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if cls:
        a.append(' class="%s"' % cls)
    a.append("/>")
    return "".join(a)


# النص العربي بس هو اللي محتاج bidi-override. النص اللاتيني لو خد direction=rtl
# مع unicode-bidi:bidi-override بيتقلب حرف حرف («Faster Charging» -> «gnigrahC retsaF»).
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def _needs_rtl(s):
    return bool(_ARABIC_RE.search(str(s)))


def text(x, y, s, family, size, weight=400, fill=None, anchor="middle",
         ls=None, opacity=None, cls=None, rtl=False, shadow=None, sw=None):
    """SVG text. Arabic passes rtl=True so Chromium shapes and orders it."""
    fill = fill or PALETTE["cream"]
    a = ['<text x="%s" y="%s" font-family="%s" font-size="%s" font-weight="%s" '
         'fill="%s" text-anchor="%s"' % (f(x), f(y), family, f(size), weight, fill, anchor)]
    if ls:
        a.append(' letter-spacing="%s"' % f(ls))
    if opacity is not None:
        a.append(' opacity="%s"' % f(opacity))
    if rtl and _needs_rtl(s):
        a.append(' direction="rtl" unicode-bidi="bidi-override"')
    if sw:
        a.append(' stroke-width="%s" paint-order="stroke" stroke-linejoin="round"' % f(sw))
    if cls:
        a.append(' class="%s"' % cls)
    if shadow:
        a.append(' style="paint-order:stroke"')
    a.append(">")
    a.append(s)
    a.append("</text>")
    return "".join(a)


# ---------------------------------------------------------------- dither

_BAYER = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


def dither_defs(colors):
    """4-step ordered-dither patterns for each colour, at 25/50/75/100%.

    Pixel-art gradients in the reference are built from these, never from a
    smooth gradient: that is what keeps the palette feeling limited.
    """
    out = []
    for key, col in colors.items():
        for lvl in (1, 2, 3, 4):
            pid = "d-%s-%d" % (key, lvl)
            cells = []
            thr = lvl * 4
            for r in range(4):
                for c in range(4):
                    if _BAYER[r][c] < thr:
                        cells.append('<rect x="%d" y="%d" width="1" height="1"/>' % (c, r))
            out.append(
                '<pattern id="%s" width="4" height="4" patternUnits="userSpaceOnUse">'
                '<g fill="%s">%s</g></pattern>' % (pid, col, "".join(cells))
            )
    return "".join(out)


def dither(color_key, level):
    return "url(#d-%s-%d)" % (color_key, max(1, min(4, level)))


def dot_grid_defs(colors):
    """The faint 1px dot grid that sits on every ground in the reference."""
    out = []
    for key, col, step in colors:
        out.append(
            '<pattern id="grid-%s" width="%d" height="%d" patternUnits="userSpaceOnUse">'
            '<rect x="0" y="0" width="1" height="1" fill="%s"/></pattern>'
            % (key, step, step, col)
        )
    return "".join(out)


def vignette_defs():
    return (
        '<radialGradient id="vig" cx="50%" cy="46%" r="62%">'
        '<stop offset="0%" stop-color="#000000" stop-opacity="0"/>'
        '<stop offset="62%" stop-color="#000000" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#000000" stop-opacity="0.62"/>'
        '</radialGradient>'
    )


def ground_texture(seed=7, step=4, opacity=0.5):
    """Ground = flat ink + dot grid + a soft vignette. No noise, no blur."""
    return (
        rect(0, 0, LOGICAL_W, LOGICAL_H, PALETTE["ink_900"])
        + rect(0, 0, LOGICAL_W, LOGICAL_H, "url(#grid-dot)", opacity=opacity)
        + rect(0, 0, LOGICAL_W, LOGICAL_H, "url(#vig)")
    )
