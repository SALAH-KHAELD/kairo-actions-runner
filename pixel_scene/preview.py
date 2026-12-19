"""Render specific timestamps to PNGs, for looking at a scene while building it.

  python3 preview.py examples/toothbrush.json 1.2,3.6 /downloads/prev
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from design_system import LOGICAL_W, LOGICAL_H          # noqa: E402
from render import html_shell                            # noqa: E402
from scene import Scene                                  # noqa: E402


def main():
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    times = [float(x) for x in sys.argv[2].split(",")]
    out = sys.argv[3] if len(sys.argv) > 3 else "/downloads/prev"
    os.makedirs(out, exist_ok=True)
    scene = Scene(spec)
    tmp = tempfile.mkdtemp(prefix="pxprev-")
    html_path = os.path.join(tmp, "s.html")
    open(html_path, "w", encoding="utf-8").write(html_shell())
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--force-color-profile=srgb", "--disable-lcd-text"])
        pg = b.new_page(viewport={"width": LOGICAL_W, "height": LOGICAL_H},
                        device_scale_factor=1)
        pg.goto("file://" + html_path)
        pg.evaluate("document.fonts.ready.then(()=>true)")
        pg.wait_for_timeout(150)
        stage = pg.locator("#stage")
        for t in times:
            pg.evaluate("s => window.__set(s)", scene.frame(t))
            raw = os.path.join(tmp, "t%.2f.png" % t)
            stage.screenshot(path=raw)
            dst = os.path.join(out, "t%.2f.png" % t)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw,
                            "-vf", "scale=1080:1920:flags=neighbor", dst], check=True)
            print(dst)
        b.close()


if __name__ == "__main__":
    main()
