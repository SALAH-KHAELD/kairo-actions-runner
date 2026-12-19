"""Spec validation. Pure stdlib, no jsonschema dependency.

The contract: the language model may choose the archetype and fill values.
It may not invent components, move the layout, or write markup. Anything the
archetype cannot render is rejected here, before Playwright starts.
"""

import re

from design_system import LOGICAL_W, LOGICAL_H, PHASES, LAYOUT
from archetypes import mechanical_cutaway as _MC
from archetypes import electric_toothbrush as _TB
from archetypes import generic_diagram as _GD

MAX_CALLOUTS = 3
MAX_CAPTION_CHARS = 96
MAX_BADGE_CHARS = 24
MAX_TITLE_CHARS = 26
MAX_CALLOUT_CHARS = 14
MAX_LABEL_CHARS = 11
STAGE_Y = (200, 470)

# every archetype shares these machine keys
COMMON_MACHINE = {"slowmo"}


def _check_mechanical(m, e):
    fo = m.get("firing_order")
    if not isinstance(fo, list) or len(fo) != 8 or sorted(fo) != list(range(1, 9)):
        e.append("machine.firing_order must be a permutation of 1..8")
    rpm = m.get("rpm", 6600)
    if not _is_num(rpm) or not (0 <= float(rpm) <= 9000):
        e.append("machine.rpm must be between 0 and 9000")


def _check_generic(m, e):
    nodes = m.get("nodes")
    if not isinstance(nodes, list) or not (3 <= len(nodes) <= 5):
        e.append("machine.nodes must hold 3 to 5 objects")
        return
    for i, n in enumerate(nodes):
        if not isinstance(n, dict):
            e.append("machine.nodes[%d] must be an object" % i)
            continue
        lab = n.get("label", "")
        if not isinstance(lab, str) or not lab.strip() or len(lab) > 12:
            e.append("machine.nodes[%d].label must be 1..12 characters" % i)
        if n.get("tone", "amber") not in ("amber", "teal", "cream", "rust",
                                          "brass", "steel"):
            e.append("machine.nodes[%d].tone must be amber, teal, cream, rust, "
                     "brass or steel" % i)
    if m.get("layout", "chain") not in ("chain", "cycle", "column"):
        e.append("machine.layout must be chain, cycle or column")
    ps = m.get("pass_seconds", 2.6)
    if not _is_num(ps) or not (0.6 <= float(ps) <= 8):
        e.append("machine.pass_seconds must be between 0.6 and 8")


def _check_toothbrush(m, e):
    s = m.get("strokes_per_sec")
    if not _is_num(s) or not (1 <= float(s) <= 600):
        e.append("machine.strokes_per_sec must be between 1 and 600")
    a = m.get("amplitude_deg")
    if not _is_num(a) or not (1 <= float(a) <= 60):
        e.append("machine.amplitude_deg must be between 1 and 60")
    p = m.get("pressure_n", 1.6)
    if not _is_num(p) or not (0 <= float(p) <= 5):
        e.append("machine.pressure_n must be between 0 and 5")
    b = m.get("battery_pct", 82)
    if not _is_num(b) or not (0 <= float(b) <= 100):
        e.append("machine.battery_pct must be between 0 and 100")


ARCHETYPES = {
    "mechanical_cutaway": {
        "description": "V-configuration engine cross-section: pistons, rods, "
                       "crank, valves, combustion phases.",
        "machine_keys": {"firing_order", "rpm", "sprites", "sprite_parts"}
        | COMMON_MACHINE,
        "required": ["firing_order", "rpm"],
        "hud_sources": {"rpm", "bangs"},
        "check": _check_mechanical,
        "strip": "firing-order row",
        "anchors": _MC.ANCHORS,
        "stage_box": _MC.STAGE_BOX,
    },
    "generic_diagram": {
        "description": "Catch-all diagram: the model supplies 3-5 labelled "
                       "objects, the arrangement and the flow between them.",
        "machine_keys": {"nodes", "layout", "pass_seconds"} | COMMON_MACHINE,
        "required": ["nodes"],
        "hud_sources": {"nodes", "step", "flow", "pass"},
        "check": _check_generic,
        "strip": "step gauge",
        "anchors": _GD.ANCHORS,
        "stage_box": _GD.STAGE_BOX,
    },
    "electric_toothbrush": {
        "description": "Oscillating electric toothbrush cutaway: battery, "
                       "motor, shaft, oscillating head, bristles on a molar.",
        "machine_keys": {"strokes_per_sec", "amplitude_deg", "pressure_n",
                         "battery_pct", "sprites", "sprite_parts"}
                        | COMMON_MACHINE,
        "required": ["strokes_per_sec", "amplitude_deg"],
        "hud_sources": {"strokes", "amplitude", "pressure", "rpm", "battery"},
        "check": _check_toothbrush,
        "strip": "head-angle gauge",
        "anchors": _TB.ANCHORS,
        "stage_box": _TB.STAGE_BOX,
    },
}

_ALLOWED_TOP = {"version", "archetype", "duration", "fps", "seed", "theme",
                "header", "machine", "hud", "callouts", "title", "watermark",
                "camera", "music"}

MAX_CAMERA = 4
ZOOM_RANGE = (1.05, 2.5)


MUSIC_MOODS = ("calm", "driving", "tense", "off")


def _check_music(spec, e, w):
    mu = spec.get("music")
    if mu is None:
        return
    if not isinstance(mu, dict):
        e.append("music must be an object")
        return
    for k in mu:
        if k not in ("mood", "gain_db", "duck_db", "duck_attack_ms",
                     "duck_release_ms"):
            w.append("unknown music key %r" % k)
    mood = mu.get("mood", "off")
    if mood not in MUSIC_MOODS:
        e.append("music.mood must be one of %s" % ", ".join(MUSIC_MOODS))
    g = mu.get("gain_db", -14.0)
    if not _is_num(g) or not (-30 <= float(g) <= -6):
        e.append("music.gain_db must be between -30 and -6")
    d = mu.get("duck_db", -10.0)
    if not _is_num(d) or not (-24 <= float(d) <= 0):
        e.append("music.duck_db must be between -24 and 0")
    for k, lo, hi in (("duck_attack_ms", 5, 200), ("duck_release_ms", 40, 600)):
        v = mu.get(k, 20 if k == "duck_attack_ms" else 140)
        if not _is_num(v) or not (lo <= float(v) <= hi):
            e.append("music.%s must be between %d and %d" % (k, lo, hi))


def _stage_window():
    i = LAYOUT["frame_inset"] + 1
    return (i, LAYOUT["stage_top"], LOGICAL_W - i, LAYOUT["stage_bottom"])


def _check_camera(spec, ac, dur, e, w):
    """A camera move is legal only if the window it leaves on screen stays
    inside the machine's own art area. Otherwise the push-in would expose the
    empty ground behind the drawing and the stage would look like it slid off."""
    cams = spec.get("camera", [])
    if cams is None:
        return
    if not isinstance(cams, list):
        e.append("camera must be a list")
        return
    if len(cams) > MAX_CAMERA:
        e.append("at most %d camera moves per scene" % MAX_CAMERA)
    sb = ac["stage_box"]
    win = _stage_window()
    prev_end = -1.0
    for i, c in enumerate(cams):
        if not isinstance(c, dict):
            e.append("camera[%d] must be an object" % i)
            continue
        name = c.get("anchor")
        if name not in ac["anchors"]:
            e.append("camera[%d].anchor %r is not a part of %s; parts are %s"
                     % (i, name, spec.get("archetype"), sorted(ac["anchors"])))
            continue
        z = c.get("zoom")
        if not _is_num(z) or not (ZOOM_RANGE[0] <= float(z) <= ZOOM_RANGE[1]):
            e.append("camera[%d].zoom must be between %.2f and %.2f"
                     % (i, ZOOM_RANGE[0], ZOOM_RANGE[1]))
            continue
        s0 = c.get("start")
        a = c.get("in", 0.5)
        h = c.get("hold", 1.0)
        b = c.get("out", 0.5)
        for k, v in (("start", s0), ("in", a), ("hold", h), ("out", b)):
            if not _is_num(v) or float(v) < 0:
                e.append("camera[%d].%s must be a number >= 0" % (i, k))
                break
        else:
            end = float(s0) + float(a) + float(h) + float(b)
            if float(s0) < prev_end - 0.01:
                e.append("camera[%d] overlaps the previous move" % i)
            if end > dur + 0.01:
                e.append("camera[%d] ends at %.2f, past the %.2f clip"
                         % (i, end, dur))
            if float(h) <= 0:
                e.append("camera[%d] needs a hold above 0" % i)
            prev_end = end
        ax, ay = ac["anchors"][name]
        s = float(z)
        sx0 = ax + (win[0] - ax) / s
        sy0 = ay + (win[1] - ay) / s
        sx1 = ax + (win[2] - ax) / s
        sy1 = ay + (win[3] - ay) / s
        if sx0 < sb[0] or sy0 < sb[1] or sx1 > sb[2] or sy1 > sb[3]:
            e.append("camera[%d]: zoom %.2f on %r would push the stage outside "
                     "the frame (shows %.0f,%.0f..%.0f,%.0f, art is %.0f,%.0f"
                     "..%.0f,%.0f)" % (i, s, name, sx0, sy0, sx1, sy1,
                                       sb[0], sb[1], sb[2], sb[3]))
_ALLOWED_HEADER = {"captions", "badge"}
_ALLOWED_HUD = {"readings"}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _no_markup(s):
    return not re.search(r"[<>]", s or "")


def validate_spec(spec):
    """Return (errors, warnings). Empty errors means renderable."""
    e, w = [], []

    if not isinstance(spec, dict):
        return ["spec must be a JSON object"], w

    for k in spec:
        if k not in _ALLOWED_TOP:
            w.append("unknown top-level key %r (ignored)" % k)

    if spec.get("archetype") not in ARCHETYPES:
        e.append("archetype must be one of %s" % sorted(ARCHETYPES))
        return e, w

    dur = spec.get("duration")
    if not _is_num(dur) or not (4.0 <= float(dur) <= 20.0):
        e.append("duration must be a number between 4 and 20 seconds")
        dur = 8.0
    dur = float(dur)

    fps = spec.get("fps", 30)
    if fps not in (24, 25, 30, 60):
        e.append("fps must be 24, 25, 30 or 60")

    if spec.get("seed") is not None and not isinstance(spec["seed"], int):
        e.append("seed must be an integer")

    # ---- theme
    theme = spec.get("theme") or {}
    labels = theme.get("phase_labels", [p["label"] for p in PHASES])
    if not isinstance(labels, list) or len(labels) != 4:
        e.append("theme.phase_labels must be exactly 4 strings")
    else:
        for s in labels:
            if not isinstance(s, str) or not s.strip() or len(s) > 12:
                e.append("theme.phase_labels entries must be 1..12 characters")

    # ---- header
    header = spec.get("header")
    if not isinstance(header, dict):
        e.append("header block is required")
        header = {}
    for k in header:
        if k not in _ALLOWED_HEADER:
            w.append("unknown header key %r" % k)
    caps = header.get("captions")
    if not isinstance(caps, list) or not caps:
        e.append("header.captions must be a non-empty list")
        caps = []
    for i, c in enumerate(caps):
        if not isinstance(c, dict) or "text" not in c:
            e.append("captions[%d] needs a text" % i)
            continue
        t = c["text"]
        if not isinstance(t, str) or not t.strip():
            e.append("captions[%d].text is empty" % i)
        elif len(t) > MAX_CAPTION_CHARS:
            e.append("captions[%d] is %d chars; the caption block holds %d"
                     % (i, len(t), MAX_CAPTION_CHARS))
        if not _no_markup(t):
            e.append("captions[%d] must not contain < or >" % i)
        if t.count("*") % 2:
            e.append("captions[%d] has an unclosed * emphasis marker" % i)
        s, en = c.get("start", 0), c.get("end")
        if not _is_num(s) or not _is_num(en):
            e.append("captions[%d] needs numeric start and end" % i)
        elif not (0 <= float(s) < float(en) <= dur + 0.01):
            e.append("captions[%d] window %.2f..%.2f is outside 0..%.2f"
                     % (i, float(s), float(en), dur))
    badge = header.get("badge", "")
    if badge:
        if len(badge) > MAX_BADGE_CHARS:
            e.append("badge is longer than %d characters" % MAX_BADGE_CHARS)
        if not badge.isascii():
            e.append("badge must be Latin/ASCII (it is the English small-caps line)")
        if badge != badge.upper():
            w.append("badge will be rendered uppercase")

    # ---- machine
    m = spec.get("machine")
    if not isinstance(m, dict):
        e.append("machine block is required")
        m = {}
    ac = ARCHETYPES[spec["archetype"]]
    for k in m:
        if k not in ac["machine_keys"]:
            e.append("machine.%s is not something this archetype can render" % k)
    for k in ac["required"]:
        if k not in m:
            e.append("machine.%s is required for %s" % (k, spec["archetype"]))
    ac["check"](m, e)

    _check_camera(spec, ac, dur, e, w)
    _check_music(spec, e, w)

    segs = m.get("slowmo")
    if not isinstance(segs, list) or not segs:
        e.append("machine.slowmo must be a non-empty list of segments")
        segs = []
    prev_end = 0.0
    for i, s in enumerate(segs):
        if not isinstance(s, dict) or not _is_num(s.get("start")) \
                or not _is_num(s.get("end")) or not _is_num(s.get("factor")):
            e.append("slowmo[%d] needs numeric start, end and factor" % i)
            continue
        if float(s["start"]) > prev_end + 0.01:
            e.append("slowmo[%d] leaves a gap before %.2f" % (i, float(s["start"])))
        if float(s["end"]) <= float(s["start"]):
            e.append("slowmo[%d] ends before it starts" % i)
        if float(s["factor"]) < 1:
            e.append("slowmo[%d].factor must be 1 or greater" % i)
        prev_end = float(s["end"])
    if segs and abs(prev_end - dur) > 0.05:
        e.append("slowmo must cover the whole clip; last segment ends at %.2f "
                 "but duration is %.2f" % (prev_end, dur))

    # ---- hud
    hud = spec.get("hud")
    if not isinstance(hud, dict):
        e.append("hud block is required")
        hud = {}
    for k in hud:
        if k not in _ALLOWED_HUD:
            w.append("unknown hud key %r" % k)
    reads = hud.get("readings")
    if not isinstance(reads, list) or not (1 <= len(reads) <= 3):
        e.append("hud.readings must hold 1 to 3 readings")
        reads = []
    allowed_src = ac["hud_sources"] | {"literal"}
    for i, r in enumerate(reads):
        if not isinstance(r, dict):
            e.append("hud.readings[%d] must be an object" % i)
            continue
        lab = r.get("label", "")
        if not isinstance(lab, str) or not lab or len(lab) > MAX_LABEL_CHARS:
            e.append("hud.readings[%d].label must be 1..%d characters"
                     % (i, MAX_LABEL_CHARS))
        elif not lab.isascii():
            e.append("hud.readings[%d].label must be Latin/ASCII" % i)
        src = r.get("source", "literal")
        if src not in allowed_src:
            e.append("hud.readings[%d].source must be one of %s"
                     % (i, sorted(allowed_src)))
        if src == "literal" and "value" not in r:
            e.append("hud.readings[%d] needs a value when source is literal" % i)

    # ---- callouts
    cos = spec.get("callouts", [])
    if not isinstance(cos, list):
        e.append("callouts must be a list")
        cos = []
    if len(cos) > MAX_CALLOUTS:
        e.append("at most %d callouts fit on screen" % MAX_CALLOUTS)
    for i, c in enumerate(cos):
        if not isinstance(c, dict):
            e.append("callouts[%d] must be an object" % i)
            continue
        txt = c.get("text", "")
        if not isinstance(txt, str) or not txt.strip():
            e.append("callouts[%d].text is empty" % i)
        elif len(txt) > MAX_CALLOUT_CHARS:
            e.append("callouts[%d].text is longer than %d characters"
                     % (i, MAX_CALLOUT_CHARS))
        part = c.get("part")
        if part is not None:
            if part not in ac["anchors"]:
                e.append("callouts[%d].part %r is not a part of %s; parts are %s"
                         % (i, part, spec["archetype"], sorted(ac["anchors"])))
            if c.get("anchor") is None:
                c = dict(c)
                c["anchor"] = ac["anchors"].get(part, [180, 340])
            if c.get("label_at") is None and not c.get("box"):
                e.append("callouts[%d] needs a box or a label_at when it names "
                         "a part" % i)
        if c.get("box") not in (None, True, False, "frame", "badge"):
            e.append("callouts[%d].box must be true, false, \"frame\" or "
                     "\"badge\"" % i)
        if c.get("side") not in (None, "left", "right", "auto"):
            e.append("callouts[%d].side must be left, right or auto" % i)
        for key in ("anchor", "label_at"):
            if c.get(key) is None:
                continue
            pt = c.get(key)
            if not (isinstance(pt, list) and len(pt) == 2 and
                    all(_is_num(v) for v in pt)):
                e.append("callouts[%d].%s must be [x, y]" % (i, key))
                continue
            x, y = float(pt[0]), float(pt[1])
            if not (0 <= x <= LOGICAL_W and 0 <= y <= LOGICAL_H):
                e.append("callouts[%d].%s is off canvas" % (i, key))
            if key == "anchor" and not (STAGE_Y[0] <= y <= STAGE_Y[1]):
                e.append("callouts[%d].anchor must point into the stage "
                         "(y %d..%d)" % (i, STAGE_Y[0], STAGE_Y[1]))
        s, en = c.get("start", 0), c.get("end")
        if not _is_num(s) or not _is_num(en) or not (0 <= float(s) < float(en) <= dur + 0.01):
            e.append("callouts[%d] window is invalid" % i)

    # ---- title
    ti = spec.get("title")
    if ti is not None:
        if not isinstance(ti, dict):
            e.append("title must be an object")
        else:
            lines = ti.get("lines")
            if not isinstance(lines, list) or not (1 <= len(lines) <= 3):
                e.append("title.lines must hold 1 to 3 lines")
            else:
                for ln in lines:
                    if not isinstance(ln, str) or len(ln) > MAX_TITLE_CHARS:
                        e.append("each title line must be at most %d characters"
                                 % MAX_TITLE_CHARS)
            if not _is_num(ti.get("start")) or not (0 <= float(ti["start"]) < dur):
                e.append("title.start must be inside the clip")

    wm = spec.get("watermark", "")
    if wm and (not isinstance(wm, str) or len(wm) > 20 or not wm.isascii()):
        e.append("watermark must be ASCII, 20 characters or fewer")

    return e, w


def capabilities_text():
    """The menu the language model is allowed to choose from."""
    out = ["archetypes:"]
    for k, v in ARCHETYPES.items():
        out.append("  %s - %s" % (k, v["description"]))
        out.append("    machine keys: %s" % ", ".join(sorted(v["machine_keys"])))
        out.append("    hud sources: %s" % ", ".join(sorted(v["hud_sources"])))
        out.append("    strip under the stage: %s" % v["strip"])
        out.append("    anchors (use these for callout anchors): %s"
                   % ", ".join("%s=[%d,%d]" % (k, p[0], p[1])
                               for k, p in v.get("anchors", {}).items()))
    out.append("fixed components: caption (with *emphasis*), badge, HUD panel "
               "(graph + readings), slow-mo chip, instrument strip, stage bar, "
               "callouts, title card, watermark")
    out.append("you never write HTML or SVG; you fill values only")
    return "\n".join(out)


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) > 1:
        errs, warns = validate_spec(json.load(open(sys.argv[1], encoding="utf-8")))
        for x in warns:
            print("warn:", x)
        for x in errs:
            print("error:", x)
        print("OK" if not errs else "%d error(s)" % len(errs))
    else:
        print(capabilities_text())
