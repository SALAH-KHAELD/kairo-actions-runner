"""The seam between video_maker.py and the pixel scene renderer.

video_maker calls this from its scene step. Everything here fails soft: if the
spec is bad, the module is missing, or a render raises, the caller gets False
and keeps its existing HTML path. A topic with no archetype still produces a
video.
"""

import json
import re
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from validator import validate_spec, capabilities_text, ARCHETYPES
    from render import render as _render
    AVAILABLE = True
    IMPORT_ERROR = ""
except Exception as exc:                      # pragma: no cover - defensive
    AVAILABLE = False
    IMPORT_ERROR = str(exc)
    ARCHETYPES = {}


# --------------------------------------------------------------------- intro
def archetypes():
    """Keys the plan stage may choose from."""
    return sorted(ARCHETYPES)


def catalogue():
    """One paragraph listing what exists, for the plan prompt."""
    if not AVAILABLE:
        return "none"
    return capabilities_text()


def wants(archetype):
    return bool(AVAILABLE and archetype and archetype in ARCHETYPES)


# ------------------------------------------------------------------- repair
def repair_spec(spec, duration):
    """Make a model-written spec fit the real audio length.

    The model never knows how long the narration will be, so the windows it
    writes are always approximate. This clamps them instead of rejecting the
    whole scene; anything structurally wrong is still caught by the validator.
    """
    if not isinstance(spec, dict):
        return None
    s = json.loads(json.dumps(spec))
    dur = max(4.0, min(20.0, float(duration)))
    s["duration"] = dur
    s.setdefault("version", 1)
    s.setdefault("fps", 30)

    m = s.get("machine")
    if not isinstance(m, dict):
        return None

    # slow motion: ordered, gapless, ending exactly at the clip end
    clean = []
    for g in m.get("slowmo") or []:
        try:
            a, b, f = float(g["start"]), float(g["end"]), float(g["factor"])
        except Exception:
            continue
        a = max(0.0, min(a, dur))
        b = max(a + 0.1, min(b, dur))
        if b <= a:
            continue
        clean.append({"start": a, "end": b, "factor": max(1.0, f)})
    clean.sort(key=lambda g: g["start"])
    if not clean:
        clean = [{"start": 0.0, "end": dur, "factor": 64.0}]
    fixed, prev = [], 0.0
    for g in clean:
        if g["start"] > prev + 0.02:
            fixed.append({"start": prev, "end": g["start"], "factor": g["factor"]})
        if g["end"] > prev:
            fixed.append({"start": max(g["start"], prev), "end": g["end"],
                          "factor": g["factor"]})
            prev = g["end"]
    if prev < dur - 0.02:
        fixed.append({"start": prev, "end": dur, "factor": fixed[-1]["factor"]})
    m["slowmo"] = fixed

    # captions & badge
    header = s.setdefault("header", {})
    raw_badge = str(header.get("badge") or "").strip()
    if raw_badge and not raw_badge.isascii():
        raw_badge = "".join(ch for ch in raw_badge if ord(ch) < 128).strip()
    header["badge"] = raw_badge[:24].upper()
    caps = []
    for c in header.get("captions") or []:
        try:
            a, b = float(c["start"]), float(c["end"])
        except Exception:
            continue
        a, b = max(0.0, a), min(dur, b)
        if b - a < 0.4 or not str(c.get("text", "")).strip():
            continue
        c = dict(c)
        c["start"], c["end"] = round(a, 2), round(b, 2)
        caps.append(c)
    if not caps:
        caps = [{"text": header.get("caption") or " ", "start": 0.2,
                 "end": max(0.8, dur - 0.4)}]
    header["captions"] = caps

    # callouts
    cos = []
    for c in s.get("callouts") or []:
        try:
            a, b = float(c["start"]), float(c["end"])
        except Exception:
            continue
        a, b = max(0.0, a), min(dur, b)
        if b - a < 0.5 or a >= dur - 0.2:
            continue
        c = dict(c)
        c["start"], c["end"] = round(a, 2), round(b, 2)
        cos.append(c)
    if cos:
        s["callouts"] = cos[:3]
    else:
        s.pop("callouts", None)

    # title card
    ti = s.get("title")
    if isinstance(ti, dict):
        try:
            st = float(ti.get("start", 0))
        except Exception:
            st = 0.0
        ti["start"] = round(max(0.0, min(st, dur - 0.9)), 2)

    # hud readings: keep the label, let the engine supply the value
    hud = s.get("hud") or {}
    if not hud.get("readings"):
        hud["readings"] = [{"label": "LIVE", "source": "literal", "value": "1"}]
    s["hud"] = hud
    return s


_KEEP = re.compile(r"[^\u0600-\u06FF\u0750-\u077F\w\s*.,:;!?()\-–—%/" + "'" + r"]")


def _clean_text(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"\s{2,}", " ", _KEEP.sub("", value)).strip()


def clean_spec_text(spec):
    """Drop characters the font has no glyph for: they render as empty boxes."""
    header = spec.get("header")
    if isinstance(header, dict):
        for cap in header.get("captions") or []:
            if isinstance(cap, dict) and "text" in cap:
                cap["text"] = _clean_text(cap["text"])
        if "badge" in header:
            header["badge"] = _clean_text(header["badge"])
    for co in spec.get("callouts") or []:
        if isinstance(co, dict) and "text" in co:
            co["text"] = _clean_text(co["text"])
    title = spec.get("title")
    if isinstance(title, dict) and isinstance(title.get("lines"), list):
        title["lines"] = [_clean_text(x) for x in title["lines"]]
    theme = spec.get("theme")
    if isinstance(theme, dict) and isinstance(theme.get("phase_labels"), list):
        theme["phase_labels"] = [_clean_text(x) for x in theme["phase_labels"]]
    return spec


def check(spec, duration):
    """Repair, then validate. Returns (spec, errors)."""
    fixed = repair_spec(spec, duration)
    if fixed is None:
        return None, ["spec is not an object with a machine block"]
    fixed = clean_spec_text(fixed)
    errs, _warns = validate_spec(fixed)
    return fixed, errs


# ------------------------------------------------------------------- render
def render(spec, out_mp4, thumb_path=None, w=1080, h=1920, duration=None,
           spec_path=None):
    """Render a validated spec to mp4 (+ one jpg thumbnail). True on success."""
    if not AVAILABLE:
        return False
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out_mp4)) or ".", exist_ok=True)
        if duration:
            spec, errs = check(spec, duration)
            if errs:
                print("pixel: spec rejected: %s" % "; ".join(errs[:4]), flush=True)
                return False
        tmp = spec_path or os.path.join(
            os.path.dirname(os.path.abspath(out_mp4)), "_pixel_spec.json")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False)
        _render(tmp, os.path.dirname(os.path.abspath(out_mp4)), [],
                out_w=int(w), out_h=int(h))
        produced = os.path.join(os.path.dirname(os.path.abspath(out_mp4)),
                                "scene.mp4")
        if os.path.abspath(produced) != os.path.abspath(out_mp4):
            os.replace(produced, out_mp4)
        if thumb_path:
            mid = float(spec.get("duration", 8.0)) * 0.45
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.2f" % mid,
                            "-i", out_mp4, "-frames:v", "1", thumb_path], check=True)
        return True
    except Exception as exc:
        print("pixel: render failed: %s" % exc, flush=True)
        return False


# --------------------------------------------------------- prompt for a spec
SPEC_RULES = """Return ONE json object, nothing else:
{
  "version": 1,
  "archetype": "<the archetype key>",
  "duration": <the exact duration you are given>,
  "fps": 30,
  "seed": <any integer>,
  "theme": {"phase_labels": ["<4 short Arabic labels>"]},
  "header": {
    "badge": "<LATIN UPPERCASE, max 24 chars>",
    "captions": [{"text": "<Arabic, max 96 chars, *key word* for amber>",
                  "start": <seconds>, "end": <seconds>}]
  },
  "machine": { ...the keys of the archetype, including "slowmo"... },
  "hud": {"readings": [{"label": "<LATIN, max 11 chars>", "source": "<a source the archetype has>"}]},
  "callouts": [{"text": "<Arabic, max 14 chars>", "anchor": [x, y], "label_at": [x, y],
                "start": <s>, "end": <s>}],
  "title": {"lines": ["<Arabic line>", "<Arabic line>"], "start": <s>},
  "watermark": "@WORKSHOP"
}"""


def spec_prompt(seg, archetype, duration, plan=None):
    """The per-segment prompt, for bots that generate the spec in its own call."""
    plan = plan or {}
    return (
        "You are writing a scene spec for a pixel-art explainer renderer.\n"
        "Topic: %s\nSegment caption: %s\nNarration: %s\nVisual idea: %s\n"
        "Archetype: %s\nDuration: %.2f seconds\n\n"
        "Available archetypes and their machine keys:\n%s\n\n"
        "%s\n\n"
        "Label quality (this is what makes a scene look designed, not generated):\n"
        "- generic_diagram nodes: every label names a real part or a real "
        "quantity, 2 to 3 Arabic words. Never a single abstract word "
        "(\u0646\u062a\u064a\u062c\u060c \u0623\u0645\u0646\u060c \u0639\u0644\u0649\u060c \u0628\u062f\u0648\u0646).\n"
        "- captions: one line that names the part and what it does, and carries "
        "the number from the narration when there is one.\n"
        "- callouts: 2 to 3 words naming a part you can point at.\n"
        "- do not reuse the segment caption as the whole visual: the caption "
        "says what happens, the drawing shows where.\n\n"
        "Hard rules (a spec that breaks one is rejected and the segment falls "
        "back to a plain slide):\n"
        "- machine.slowmo is a list of {start,end,factor} covering 0..duration "
        "with no gaps; factor >= 1.\n"
        "- captions and callouts must sit inside 0..duration.\n"
        "- at most 3 callouts; each anchor must be inside the stage, y between "
        "200 and 470.\n"
        "- hud.readings: 1 to 3, labels Latin, source from the archetype's list.\n"
        "- title: at most 3 lines of at most 26 characters.\n"
        "- never write HTML or SVG; values only.\n"
        % (plan.get("title", ""), seg.get("caption", ""), seg.get("narration", ""),
           seg.get("visual_idea", ""), archetype, duration,
           capabilities_text() if AVAILABLE else "", SPEC_RULES)
    )


def request_spec(seg, archetype, duration, ask_llm, plan=None):
    """Ask the bot's own LLM for a spec, repair and validate it.

    A rejected spec used to drop the scene to safe_spec, and safe_spec draws
    every topic as the same three-box flow — that is why every video looked
    identical. So the validator's own errors go back to the model once, and
    only a second failure falls back.
    """
    prompt = spec_prompt(seg, archetype, duration, plan)
    for attempt in range(2):
        try:
            raw = ask_llm(prompt, json_mode=True)
            text = (raw or "").strip()
            a, b = text.find("{"), text.rfind("}")
            spec = json.loads(text[a:b + 1])
            if not spec.get("archetype"):
                spec["archetype"] = archetype
            spec, errs = check(spec, duration)
            if not errs:
                return spec
            print("pixel: spec rejected: %s" % "; ".join(errs[:4]), flush=True)
            if attempt == 0:
                prompt = prompt + (
                    "\n\nYour previous answer was rejected by the validator:\n- "
                    + "\n- ".join(errs[:6])
                    + "\nReturn the same scene with exactly these fixed, and change nothing else."
                )
        except Exception as exc:
            print("pixel: spec request failed: %s" % exc, flush=True)
    return None


# ------------------------------------------------------------- safe spec
def safe_spec(seg, duration, plan=None):
    """A valid pixel scene built from the segment's own words.

    Used when the model fails to produce a usable spec for a pixel request.
    A pixel request never drops to a flat slide, so this lays the narration out
    as a three step flow in the catch-all archetype. It invents nothing: every
    word on screen comes from the segment or the plan.
    """
    plan = plan or {}
    dur = max(4.0, min(20.0, float(duration)))
    text = (seg.get("narration") or seg.get("caption") or "").strip()
    words = text.split()
    if not words:
        words = ["الشرح"]
    per = max(1, int(round(len(words) / 3.0)))
    chunks = [" ".join(words[i * per:(i + 1) * per]) for i in range(3)]
    if len(words) > 3 * per:
        chunks[2] = " ".join(words[2 * per:])
    chunks = [c for c in chunks if c.strip()] or [text[:60]]

    labels = []
    for c in chunks:
        w = c.split()
        labels.append((w[0] if w else "خطوة")[:12])
    while len(labels) < 3:
        labels.append("خطوة")
    phases = (labels + ["النتيجة", "الخلاصة"])[:4]

    caps = []
    n = max(1, len(chunks))
    for i, c in enumerate(chunks):
        a = 0.15 + (dur - 0.9) * i / float(n)
        b = 0.15 + (dur - 0.9) * (i + 1) / float(n)
        clean_c = c.replace("*", "").replace("<", "").replace(">", "").strip() or "الشرح"
        caps.append({"text": clean_c[:60], "start": round(a, 2), "end": round(b, 2)})

    title = None
    t = str(plan.get("title") or "").strip()
    if t:
        w = t.split()
        half = max(1, len(w) // 2)
        l1, l2 = " ".join(w[:half])[:26], " ".join(w[half:])[:26]
        title = {"lines": [l for l in (l1, l2) if l], "start": round(dur - 1.1, 2)}

    spec = {
        "version": 1,
        "archetype": "generic_diagram",
        "duration": dur,
        "fps": 30,
        "seed": 7,
        "theme": {"phase_labels": phases},
        "header": {
            "badge": ("".join(ch for ch in str(seg.get("badge") or "") if ord(ch) < 128).strip() or "HOW IT WORKS")[:24].upper(),
            "captions": caps,
        },
        "machine": {
            "nodes": [{"label": labels[i], "tone": ("teal", "amber", "cream")[i % 3]}
                      for i in range(3)],
            "layout": "chain",
            "pass_seconds": max(0.8, dur / 3.0),
            "slowmo": [{"start": 0.0, "end": dur, "factor": 2.0}],
        },
        "hud": {"readings": [
            {"label": "STEPS", "source": "nodes", "color": "cream"},
            {"label": "FLOW/S", "source": "flow", "color": "amber"},
            {"label": "STEP", "source": "step", "color": "teal"},
        ]},
        "watermark": "@WORKSHOP",
    }
    if title:
        spec["title"] = title
    fixed, errs = check(spec, dur)
    if errs:
        print("pixel: safe spec failed: %s" % "; ".join(errs[:3]), flush=True)
        return None
    return fixed
