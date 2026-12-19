"""Render a spec to an MP4 plus stills.

  python3 render.py --spec examples/v8_engine.json --out out/v8

Pipeline: build one HTML shell (fonts inlined from ./fonts, no network), then
for each frame inject the SVG for that timestamp and screenshot the 360x640
stage, then encode at 1080x1920 with a nearest-neighbour 3x upscale. Same spec
-> same bytes on every run.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from design_system import LOGICAL_W, LOGICAL_H, OUTPUT_W, OUTPUT_H, FPS  # noqa: E402
from scene import Scene  # noqa: E402
import components as C  # noqa: E402
import svgkit as K  # noqa: E402
from design_system import TYPE  # noqa: E402
from validator import validate_spec  # noqa: E402


def font_css():
    """@font-face rules with absolute file:// URLs, so the page never touches
    the network and never depends on system fonts being installed."""
    src = open(os.path.join(HERE, "fonts", "fonts.css"), encoding="utf-8").read()
    base = "file://" + os.path.join(HERE, "fonts")
    return re.sub(r"url\('([^']+)'\)", lambda m: "url('%s/%s')" % (base, m.group(1)), src)


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:%(w)dpx;height:%(h)dpx;background:#08070B;overflow:hidden}
#stage{position:relative;width:%(w)dpx;height:%(h)dpx;overflow:hidden;
       -webkit-font-smoothing:antialiased}
svg{display:block;width:%(w)dpx;height:%(h)dpx;shape-rendering:crispEdges;
    text-rendering:geometricPrecision}
.hdr{width:%(w)dpx;text-align:center;padding:0 18px}
.cap{font-family:'Alexandria';font-weight:700;color:#F5E9B6;
     text-shadow:0 1px 0 rgba(4,3,8,.85);letter-spacing:0}
.cap .em{font-weight:800;color:#F5A93B;-webkit-text-stroke:1.1px #A8381C;
         paint-order:stroke}
.cap .strong{font-weight:800;color:#F5E9B6;-webkit-text-stroke:1.4px #A8381C;
             paint-order:stroke}
.badge{display:inline-block;margin-top:7px;padding:3px 9px 2px;
       border:1px solid #F2EE6E;background:rgba(8,7,11,.62);
       font-family:'Montserrat';font-weight:600;font-size:8.6px;
       line-height:10px;letter-spacing:2px;color:#F2EE6E;text-transform:uppercase}
""" % {"w": LOGICAL_W, "h": LOGICAL_H}


def html_shell():
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>%s\n%s</style>"
        "</head><body><div id='stage'></div>"
        "<div id='probe' style='position:absolute;left:0;top:0;width:0;height:0;"
        "overflow:hidden'></div>"
        "<script>window.__set=function(s){document.getElementById('stage')"
        ".innerHTML=s;};</script></body></html>" % (font_css(), CSS)
    )


PROBE_BOX = """(svg)=>{const el=document.getElementById('probe');
  el.innerHTML='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 640" '
   +'width="360" height="640">'+svg+'</svg>';
  const r=el.querySelector('svg').getBBox();
  return [r.x, r.y, r.x+r.width, r.y+r.height];}"""

PROBE_TEXT = """(svg)=>{const el=document.getElementById('probe');
  el.innerHTML='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 640" '
   +'width="360" height="640">'+svg+'</svg>';
  const t=el.querySelector('text');
  return t ? t.getComputedTextLength() : 0;}"""


def measure_parts(page, scene, t):
    """Ask the browser for the real bounding box of every part a label or a
    camera move names, and for the real width of every label's text. Nothing
    here is estimated: the boxes come from the same drawing the frames use."""
    page.evaluate("s => window.__set(s)", scene.frame(float(t)))
    for name in scene.wanted_parts():
        try:
            svg = scene.archetype.part_svg(name, scene.theta_at(t), float(t))
        except Exception:
            continue
        if not svg:
            continue
        try:
            box = page.evaluate(PROBE_BOX, svg)
        except Exception:
            continue
        if box and box[2] > box[0] and box[3] > box[1]:
            scene.part_boxes[name] = [round(float(v), 2) for v in box]
    fam, size, weight = TYPE["callout"][0], TYPE["callout"][1], TYPE["callout"][2]
    for i, c in enumerate(scene.spec.get("callouts", [])):
        if not isinstance(c, dict) or not c.get("box"):
            continue
        txt = C._esc(c.get("text", ""))
        for key, fs in ((str(i), size), (str(i) + "s", 9.0)):
            svg = K.text(0, 20, txt, fam, fs, weight, "#F5E9B6", "middle", rtl=True)
            try:
                w = page.evaluate(PROBE_TEXT, svg)
            except Exception:
                continue
            if w:
                scene.text_widths[key] = round(float(w), 2)
    return scene


def measure_time(spec):
    """Measure the parts when they are on screen and moving like they will be
    during the beat that names them."""
    times = []
    for c in spec.get("callouts", []) or []:
        if isinstance(c, dict) and c.get("start") is not None:
            times.append(float(c["start"]) + 0.4)
    for c in spec.get("camera", []) or []:
        if isinstance(c, dict) and c.get("start") is not None:
            times.append(float(c["start"]) + float(c.get("in", 0.5)))
    return min(times) if times else float(spec.get("duration", 8.0)) / 2.0


def scale_filter(out_w, out_h):
    """Integer multiples of the logical canvas upscale with nearest neighbour,
    which is what keeps the pixels crisp; anything else gets a clean resample."""
    if out_w % LOGICAL_W == 0 and out_h % LOGICAL_H == 0 and \
            out_w // LOGICAL_W == out_h // LOGICAL_H:
        return "scale=%d:%d:flags=neighbor" % (out_w, out_h)
    return "scale=%d:%d:flags=lanczos" % (out_w, out_h)


def still(spec, t, out_png, out_w=1080, out_h=1920):
    """One frame of a spec as a PNG, through the same path the video uses."""
    errs, _w = validate_spec(spec)
    if errs:
        raise ValueError("; ".join(errs[:3]))
    scene = Scene(spec)
    tmp = tempfile.mkdtemp(prefix="pxstill-")
    html_path = os.path.join(tmp, "s.html")
    open(html_path, "w", encoding="utf-8").write(html_shell())
    raw = os.path.join(tmp, "f.png")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--force-color-profile=srgb", "--disable-lcd-text"])
        pg = b.new_page(viewport={"width": LOGICAL_W, "height": LOGICAL_H},
                        device_scale_factor=1)
        pg.goto("file://" + html_path)
        pg.evaluate("document.fonts.ready.then(()=>true)")
        pg.wait_for_timeout(120)
        measure_parts(pg, scene, measure_time(spec))
        pg.evaluate("s => window.__set(s)", scene.frame(float(t)))
        pg.locator("#stage").screenshot(path=raw)
        b.close()
    os.makedirs(os.path.dirname(os.path.abspath(out_png)) or ".", exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw,
                    "-vf", scale_filter(int(out_w), int(out_h)), out_png], check=True)
    return out_png


def render(spec_path, out_dir, stills, preview=False, workers=1,
           out_w=None, out_h=None):
    spec = json.load(open(spec_path, encoding="utf-8"))
    errs, warns = validate_spec(spec)
    for w in warns:
        print("warn: %s" % w, file=sys.stderr)
    if errs:
        for e in errs:
            print("error: %s" % e, file=sys.stderr)
        raise SystemExit("spec rejected: %d error(s)" % len(errs))

    out_w = int(out_w or OUTPUT_W)
    out_h = int(out_h or OUTPUT_H)
    vf = scale_filter(out_w, out_h)
    scene = Scene(spec)
    os.makedirs(out_dir, exist_ok=True)
    fps = int(spec.get("fps", FPS))
    dur = float(spec["duration"])
    n = int(round(dur * fps))

    from playwright.sync_api import sync_playwright

    tmp = tempfile.mkdtemp(prefix="pxscene-")
    html_path = os.path.join(tmp, "scene.html")
    open(html_path, "w", encoding="utf-8").write(html_shell())

    frames = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--force-color-profile=srgb",
                                          "--disable-lcd-text"])
        page = browser.new_page(viewport={"width": LOGICAL_W, "height": LOGICAL_H},
                                device_scale_factor=1)
        page.goto("file://" + html_path)
        page.evaluate("document.fonts.ready.then(()=>true)")
        page.wait_for_timeout(120)
        stage = page.locator("#stage")

        # layout assertion: the header must clear the HUD panel
        page.evaluate("s => window.__set(s)", scene.frame(0.0))
        box = page.evaluate(
            "()=>{const h=document.querySelector('.hdr');"
            "return h?h.getBoundingClientRect().height:0}")
        if box and box > 78:
            print("warn: header block is %.0fpx tall, HUD starts at 112px" % box,
                  file=sys.stderr)

        measure_parts(page, scene, measure_time(spec))

        for i in range(n):
            t = i / float(fps)
            page.evaluate("s => window.__set(s)", scene.frame(t))
            path = os.path.join(tmp, "f%04d.png" % i)
            stage.screenshot(path=path)
            frames.append(path)
        for st in stills:
            i = min(n - 1, max(0, int(round(float(st) * fps))))
            dst = os.path.join(out_dir, "still_%s.png" % st)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", frames[i],
                            "-vf", vf, dst], check=True)
        browser.close()

    if preview:
        shutil.copy(frames[n // 2], os.path.join(out_dir, "preview.png"))
        return os.path.join(out_dir, "preview.png")

    mp4 = os.path.join(out_dir, "scene.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
           "-i", os.path.join(tmp, "f%04d.png"),
           "-vf", vf,
           "-c:v", "libx264", "-preset", "slow", "-crf", "16",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return mp4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default="out")
    ap.add_argument("--stills", default="", help="comma separated seconds")
    ap.add_argument("--out-w", type=int, default=None)
    ap.add_argument("--out-h", type=int, default=None)
    ap.add_argument("--preview", action="store_true", help="one mid frame only")
    a = ap.parse_args()
    stills = [s for s in a.stills.split(",") if s.strip()]
    res = render(a.spec, a.out, stills, preview=a.preview,
                 out_w=a.out_w, out_h=a.out_h)
    print(res)


if __name__ == "__main__":
    main()
