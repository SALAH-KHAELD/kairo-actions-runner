"""The storyboard: one still per scene, composed as a board in the channel style.

The stills come from the same code path the video uses, so the board is the
truth about what will be rendered, not a mock of it.
"""

import html
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from design_system import PALETTE as P                       # noqa: E402
from render import font_css, still                            # noqa: E402
from scene import Scene                                       # noqa: E402


def motion_note(spec):
    a = spec.get("archetype")
    m = spec.get("machine") or {}
    if a == "mechanical_cutaway":
        return "الكرنك بيلف و ٨ بساتم بتولّع بترتيب الإشعال"
    if a == "electric_toothbrush":
        return "الشعيرات بتفرش %d مرة في الثانية على سطح الضرس" % int(
            m.get("strokes_per_sec", 0))
    if a == "generic_diagram":
        return "نبضة ماشية على المسار بين %d مراحل" % len(m.get("nodes") or [])
    return ""


def slowmo_note(spec):
    segs = (spec.get("machine") or {}).get("slowmo") or []
    if not segs:
        return ""
    lo = min(float(s["factor"]) for s in segs)
    hi = max(float(s["factor"]) for s in segs)
    if lo == hi:
        return "ابطاء ×%d" % lo
    return "ابطاء ×%d ← ×%d" % (lo, hi)


def readings(spec):
    try:
        sc = Scene(spec)
        return [(str(v), l) for v, l, _c in sc._readings()]
    except Exception:
        return []


def _cap(text):
    t = html.escape(text or "")
    t = re.sub(r"\*\*(.+?)\*\*", r'<b class="strong">\1</b>', t)
    t = re.sub(r"\*(.+?)\*", r'<b class="em">\1</b>', t)
    return t


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1920px;background:%(ink)s;color:%(cream)s;
     font-family:'Alexandria',sans-serif;overflow:hidden;position:relative}
body:before{content:"";position:absolute;inset:0;
  background-image:radial-gradient(%(dot)s 1.5px, transparent 1.5px);
  background-size:12px 12px;opacity:.55}
.frame{position:absolute;inset:18px;border:1px solid %(line)s}
.wrap{position:relative;padding:44px 40px 0}
.kick{font-family:'Montserrat';font-weight:600;font-size:15px;letter-spacing:6px;
      color:%(lemon)s}
h1{font-size:40px;font-weight:800;line-height:1.25;margin:10px 0 6px;color:%(cream)s}
.meta{font-family:'Montserrat';font-weight:500;font-size:14px;letter-spacing:2px;
      color:%(steel)s}
.grid{display:grid;gap:22px;margin-top:26px}
.c2{grid-template-columns:1fr 1fr}
.c1{grid-template-columns:1fr;justify-items:center}
figure{background:%(panel)s;border:1px solid %(line)s;padding:10px 10px 12px;
       position:relative}
.shot{position:relative;line-height:0;border:1px solid %(line2)s;
      max-width:%(shotw)dpx;margin:0 auto}
.shot img{width:100%%;display:block}
.num{position:absolute;top:10px;left:10px;background:%(amber)s;color:%(ink)s;
     font-family:'Montserrat';font-weight:700;font-size:20px;padding:3px 9px 2px;
     letter-spacing:1px}
.badge{position:absolute;top:10px;right:10px;border:1px solid %(lemon)s;
       background:rgba(8,7,11,.7);color:%(lemon)s;font-family:'Montserrat';
       font-weight:600;font-size:12px;letter-spacing:2px;padding:4px 8px 3px;
       text-transform:uppercase}
figcaption{padding:12px 4px 0}
.cap{font-size:21px;font-weight:700;line-height:1.4;color:%(cream)s;direction:rtl;
     text-align:right}
.cap .em{color:%(amber)s;-webkit-text-stroke:.8px %(rust)s;paint-order:stroke}
.cap .strong{color:%(cream)s;-webkit-text-stroke:1px %(rust)s;paint-order:stroke}
.cap .more{color:%(steel)s;font-family:'Montserrat';font-size:15px;
           font-weight:600;letter-spacing:1px}
.row{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;direction:rtl}
.chip{font-family:'Montserrat';font-weight:500;font-size:12px;letter-spacing:1px;
      color:%(cream)s;border:1px solid %(line2)s;padding:3px 7px 2px;background:%(ink)s}
.chip b{color:%(amber)s;font-weight:700}
.callout{color:%(cream)s;border-color:%(rust)s;font-family:'Alexandria';
         font-size:14px;font-weight:700;direction:rtl}
.note{margin-top:10px;font-size:15px;color:%(amber)s;direction:rtl;text-align:right}
.slow{font-family:'Montserrat';font-size:12px;letter-spacing:1px;color:%(steel)s;
      margin-top:4px;direction:ltr;text-align:left}
footer{position:absolute;left:40px;right:40px;bottom:40px;display:flex;
       justify-content:space-between;align-items:center;
       font-family:'Montserrat';font-size:13px;letter-spacing:2px;color:%(steel)s}
footer .go{color:%(cream)s;font-family:'Alexandria';font-size:18px;font-weight:700;
           direction:rtl;letter-spacing:0}
""" % {"shotw": 560, "ink": P["ink_900"], "panel": P["ink_800"], "line": P["ink_600"],
       "line2": P["ink_500"], "dot": P["ink_700"], "cream": P["cream"],
       "amber": P["amber"], "lemon": P["lemon"], "rust": P["rust"],
       "steel": P["steel_300"]}


def board_html(cells, title, job_id, total, music=True):
    figs = []
    for i, c in enumerate(cells):
        chips = "".join('<span class="chip callout">%s</span>' % html.escape(x)
                        for x in c["callouts"])
        hud = "".join('<span class="chip"><b>%s</b> %s</span>'
                      % (html.escape(v), html.escape(l)) for v, l in c["hud"])
        figs.append(
            '<figure><div class="shot"><img src="%s"><div class="num">%02d</div>'
            '%s</div><figcaption><div class="cap">%s</div>'
            '<div class="row">%s%s</div><div class="note">%s</div>'
            '<div class="slow">%s</div></figcaption></figure>'
            % (c["img"], i + 1,
               '<div class="badge">%s</div>' % html.escape(c["badge"]) if c["badge"] else "",
               c["caption"], chips, hud, html.escape(c["note"]),
               html.escape(c["slow"])))
    n = len(cells)
    cls = "c1" if n <= 2 else "c2"
    shotw = 520 if n == 1 else (380 if n == 2 else 420)
    return ("<!DOCTYPE html><html dir='rtl'><head><meta charset='utf-8'><style>%s\n%s"
            "</style></head><body><div class='frame'></div><div class='wrap'>"
            "<div class='kick'>STORYBOARD</div><h1>%s</h1>"
            "<div class='meta'>%s · %d SCENES · %.0fs</div>"
            "<div class='grid %s'>%s</div></div>"
            "<footer><span>%s</span><span class='go'>«تمام» يبدأ التصوير · "
            "«عدّل كذا» نعدّل%s</span></footer></body></html>"
            % (font_css(), CSS.replace("max-width:560px", "max-width:%dpx" % shotw),
               html.escape(title or "فيديو بيكسل"),
               html.escape(job_id or "JOB"), len(cells), total, cls, "".join(figs),
               "KAIRO PIXEL STUDIO",
               " · «أحط موسيقي؟» أيوه / لأ" if music else ""))


def build(specs, out_png, title="", job_id="", board=None, music=True):
    """specs: list of scene specs. Writes the board PNG. Returns its path."""
    tmp = tempfile.mkdtemp(prefix="pxboard-")
    cells = []
    total = 0.0
    for i, spec in enumerate(specs):
        dur = float(spec.get("duration", 8.0))
        total += dur
        shot = os.path.join(tmp, "s%d.png" % i)
        still(spec, dur * 0.45, shot)
        hdr = spec.get("header") or {}
        caps = hdr.get("captions") or []
        t_shot = dur * 0.45
        act = [c for c in caps if c["start"] <= t_shot < c["end"]] or caps
        cap = _cap(act[0]["text"]) if act else ""
        if len(caps) > 1:
            cap += ' <span class="more">+%d</span>' % (len(caps) - 1)
        cells.append({
            "img": "file://" + os.path.abspath(shot),
            "badge": hdr.get("badge", ""),
            "caption": cap,
            "callouts": [c.get("text", "") for c in spec.get("callouts") or []],
            "hud": readings(spec),
            "note": motion_note(spec),
            "slow": slowmo_note(spec),
        })
    doc = board_html(cells, title, job_id, total, music=music)
    path = os.path.join(tmp, "board.html")
    open(path, "w", encoding="utf-8").write(doc)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--force-color-profile=srgb", "--disable-lcd-text"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        pg.goto("file://" + path)
        pg.evaluate("document.fonts.ready.then(()=>true)")
        pg.wait_for_timeout(250)
        pg.screenshot(path=out_png)
        b.close()
    return out_png


if __name__ == "__main__":
    specs = [json.load(open(a, encoding="utf-8")) for a in sys.argv[1:-1]]
    out = sys.argv[-1]
    print(build(specs, out, title="إزاي فرشاة الأسنان الكهربائية بتشتغل",
                job_id="JOB-8f21"))
