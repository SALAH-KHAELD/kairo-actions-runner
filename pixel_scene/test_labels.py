"""Sweep every frame of a spec and assert the label rules hold.

For each frame of each example spec that has callouts, this builds the frame
exactly as the renderer does and checks, in logical pixels:

  * every label box is disjoint from the part it names;
  * every label box is disjoint from every other measured part;
  * no two label boxes overlap;
  * every label box is inside the stage window;
  * every drawn label carries its box (a label is never text on its own);
  * every active callout is either placed or dropped, never half-drawn.

Run: python3 test_labels.py            (all example specs with callouts)
     python3 test_labels.py examples/tb_camera.json
Exit code is non-zero if any frame fails, so a bad frame fails the build
instead of shipping.
"""

import glob
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import components as C                       # noqa: E402
from design_system import LAYOUT, LOGICAL_W, LOGICAL_H  # noqa: E402
from render import html_shell, measure_parts, measure_time  # noqa: E402
from scene import Scene                      # noqa: E402
import svgkit as K                           # noqa: E402

WINDOW = (LAYOUT["frame_inset"] + 2, LAYOUT["stage_top"] - 6,
          LOGICAL_W - LAYOUT["frame_inset"] - 2, LAYOUT["stage_bottom"] + 4)


def _inside(rect, bounds, tol=0.5):
    x, y, w, h = rect
    return (x >= bounds[0] - tol and y >= bounds[1] - tol and
            x + w <= bounds[2] + tol and y + h <= bounds[3] + tol)


def check_spec(path, page, fps=10):
    spec = json.load(open(path, encoding="utf-8"))
    scene = Scene(spec)
    measure_parts(page, scene, measure_time(spec))
    dur = float(spec["duration"])
    n = int(round(dur * fps))
    fails = []
    placed = dropped = 0
    for i in range(n + 1):
        t = min(dur - 0.001, i / float(fps))
        svg = scene.frame(t)
        labels = getattr(scene, "debug_labels", [])
        lost = getattr(scene, "debug_dropped", [])
        active = [c for c in spec.get("callouts", [])
                  if K.window(t, c["start"], c["end"] - c["start"], fade=0.3) > 0.001]
        if len(labels) + len(lost) != len(active):
            fails.append("t=%.2f: %d active callouts, %d placed, %d dropped"
                         % (t, len(active), len(labels), len(lost)))
        if svg.count("data-label=") != len(labels):
            fails.append("t=%.2f: %d label groups in the frame for %d placed"
                         % (t, svg.count("data-label="), len(labels)))
        for lb in labels:
            placed += 1
            r = lb["rect"]
            if not _inside(r, WINDOW):
                fails.append("t=%.2f label %d: box %s outside the stage"
                             % (t, lb["i"], r))
            if C.boxes_overlap(r, lb["part"], pad=0):
                fails.append("t=%.2f label %d: box %s covers its own part %s"
                             % (t, lb["i"], r, lb["part"]))
            for pb in lb["parts"]:
                if C.boxes_overlap(r, pb, pad=0):
                    fails.append("t=%.2f label %d: box %s covers a part %s"
                                 % (t, lb["i"], r, pb))
        for a in range(len(labels)):
            for b in range(a + 1, len(labels)):
                if C.boxes_overlap(labels[a]["rect"], labels[b]["rect"], pad=0):
                    fails.append("t=%.2f: labels %d and %d overlap (%s, %s)"
                                 % (t, labels[a]["i"], labels[b]["i"],
                                    labels[a]["rect"], labels[b]["rect"]))
        dropped += len(lost)
        # a label group must contain its box: a rect with a stroke
        for m in re.finditer(r'<g opacity="[\d.]+" data-label="(\d+)">(.*?)</g>',
                             svg, re.S):
            if "<rect" not in m.group(2):
                fails.append("t=%.2f label %s: drawn without a box"
                             % (t, m.group(1)))
    return fails, placed, dropped


def main():
    specs = sys.argv[1:] or sorted(glob.glob(os.path.join(HERE, "examples", "*.json")))
    specs = [s for s in specs
             if json.load(open(s, encoding="utf-8")).get("callouts")]
    if not specs:
        print("no specs with callouts found")
        return 1
    tmp = tempfile.mkdtemp(prefix="pxlabels-")
    html = os.path.join(tmp, "s.html")
    open(html, "w", encoding="utf-8").write(html_shell())
    from playwright.sync_api import sync_playwright
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": LOGICAL_W, "height": LOGICAL_H},
                          device_scale_factor=1)
        page.goto("file://" + html)
        page.wait_for_timeout(150)
        for s in specs:
            fails, placed, dropped = check_spec(s, page)
            name = os.path.relpath(s, HERE)
            if fails:
                bad += 1
                print("FAIL %s  (%d frames bad, %d label placements, %d dropped)"
                      % (name, len(fails), placed, dropped))
                for f in fails[:12]:
                    print("   ", f)
            else:
                print("ok   %s  (%d label placements, %d dropped, 0 violations)"
                      % (name, placed, dropped))
        b.close()
    print("ALL LABEL CHECKS PASSED" if not bad else "%d SPEC(S) FAILED" % bad)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
