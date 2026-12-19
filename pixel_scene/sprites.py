"""Sprite stage: parts drawn by an image model, assembled and animated by code.

The image model only ever makes one thing: a pixel-art part on a flat magenta
ground, with no text, numbers or arrows. Everything with words or motion is
still drawn by the renderer. Each part is keyed, cropped, snapped to the
channel palette and resized to its exact logical footprint once, then cached by
hash, so a re-render of the same spec is byte-identical and needs no network.

If a sprite is missing, or no provider is configured, the archetype keeps
drawing that part in code. A job never dies on artwork.

  python3 sprites.py mechanical_cutaway                 # build (needs a provider)
  python3 sprites.py --ingest v8_bank /path/src.png     # process an image you have
"""

import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "sprites")

from design_system import PALETTE as P                        # noqa: E402

# Eight tones, not twenty four. The castings are steel plus one brass accent;
# snapping to the whole palette keeps every soft edge the model drew, and that
# softness is what read as noise at 360 px.
SPRITE_PALETTE = [
    P["ink_950"], P["steel_800"], P["steel_600"], P["steel_400"],
    P["steel_200"], P["cream_dim"], P["amber"], P["brass"],
]

# One palette per subject, not one for the channel. Snapping a tooth to the
# machine's steel tones turned the gum and the pulp into more beige: eight
# tones is only tight if they are the right eight.
TOOTH_PALETTE = [
    P["ink_950"], P["rust_deep"], P["rust"], P["rose_deep"],
    P["rose"], P["cream_dim"], P["cream"], P["white"],
]

PALETTES = {"mechanical_cutaway": SPRITE_PALETTE,
            "electric_toothbrush": TOOTH_PALETTE}

KEY = (255, 0, 255)
KEY_TOL = 96

NO_TEXT = ("no text, no numbers, no arrows, no hud, single object centred, "
           "plain solid magenta background, no shadow")

MANIFEST = {
    "mechanical_cutaway": [
        {"name": "bank", "size": (146, 68), "aspect": "3:2",
         "variants": [("v8_bank_L", 120), ("v8_bank_R", 60)],
         "prompt": ("pixel art sprite, 8-bit, side view of a solid cast "
                    "aluminium engine block section, ribbed casting with bolt "
                    "bosses, cooling fins and a machined top face, no holes, no "
                    "bores, dark gunmetal steel with cream and amber highlights, "
                    "chunky pixels, thick one pixel dark outline, flat colours, "
                    + NO_TEXT)},
        {"name": "crankcase", "size": (104, 66), "aspect": "3:2",
         "variants": [],
         "prompt": ("pixel art sprite, 8-bit, side view of an engine crankcase "
                    "and oil pan casting, dark gunmetal steel with a brass "
                    "nameplate and bolt bosses, chunky pixels, thick one pixel "
                    "dark outline, flat colours, " + NO_TEXT)},
        {"name": "flywheel", "size": (68, 68), "aspect": "1:1",
         "variants": [], "pivot": "brass",
         "prompt": ("pixel art sprite, 8-bit, front view of an engine flywheel "
                    "with six spokes and a brass hub, dark steel with cream rim "
                    "highlights, chunky pixels, thick one pixel dark outline, "
                    "flat colours, " + NO_TEXT)},
    ],
    "electric_toothbrush": [
        {"name": "tooth", "size": (88, 102), "aspect": "3:4",
         "variants": [], "profile": True,
         "prompt": ("pixel art sprite, 8-bit, side cross section of an upper "
                    "molar tooth: pink gum at the top, two roots going up into "
                    "the gum, white enamel crown below with the chewing surface "
                    "at the bottom edge, cream dentine, dark red pulp, chunky "
                    "pixels, thick one pixel dark outline, flat colours, "
                    + NO_TEXT)},
    ],
}


def provider_local(prompt, out_name, aspect="1:1"):
    res = subprocess.run(["tools", "image", "create", "--prompt", prompt,
                          "--aspect-ratio", aspect, "--image-size", "1K",
                          "--output-filename", out_name, "--json"],
                         capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip()[:200])
    return json.loads(res.stdout)["images"][0]["file_path"]


def provider_pollinations(prompt, out_name, aspect="1:1"):
    w, h = {"1:1": (1024, 1024), "3:2": (1200, 800),
            "2:3": (800, 1200)}.get(aspect, (1024, 1024))
    url = ("https://image.pollinations.ai/prompt/%s?width=%d&height=%d&nologo=true"
           % (urllib.parse.quote(prompt), w, h))
    with urllib.request.urlopen(url, timeout=120) as r:
        raw = r.read()
    path = os.path.join("/tmp", out_name)
    with open(path, "wb") as f:
        f.write(raw)
    return path


PROVIDERS = {"local": provider_local, "pollinations": provider_pollinations}


def provider():
    name = os.environ.get("PIXEL_IMAGE_PROVIDER", "").strip()
    if name in PROVIDERS:
        return PROVIDERS[name]
    if os.environ.get("PIXEL_SPRITES") == "1":
        return provider_pollinations
    return None


def _is_key(c):
    return abs(c[0] - KEY[0]) < KEY_TOL and abs(c[1] - KEY[1]) < KEY_TOL \
        and abs(c[2] - KEY[2]) < KEY_TOL


def _nearest(rgb, pal):
    best, bd = pal[0], 1 << 30
    for c in pal:
        d = (rgb[0] - c[0]) ** 2 + (rgb[1] - c[1]) ** 2 + (rgb[2] - c[2]) ** 2
        if d < bd:
            best, bd = c, d
    return best


def _pivot_shift(im, mode):
    """Offset that moves the art's pivot to the canvas centre. The flywheel
    has to spin about its hub, so the hub, not the bounding box, is the pivot."""
    if mode != "brass":
        return (0, 0)
    px = im.load()
    w, h = im.size
    xs = ys = n = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 110 and abs(r - 192) < 45 and abs(g - 138) < 45 and abs(b - 74) < 50:
                xs += x
                ys += y
                n += 1
    if n < 6:
        return (0, 0)
    return (w / 2.0 - xs / float(n), h / 2.0 - ys / float(n))


def _profile(im):
    """Bottom-most opaque pixel per column: the surface a bristle must meet.
    Measured off the sprite's own pixels, never assumed from its bounding box."""
    px = im.load()
    w, h = im.size
    out = []
    for x in range(w):
        yy = h - 1
        while yy >= 0 and px[x, yy][3] <= 110:
            yy -= 1
        out.append(yy if yy >= 0 else h - 1)
    return out


def process(src_path, size, rotate=0, pivot=None, profile=False, pal=None):
    from PIL import Image
    im = Image.open(src_path).convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if _is_key((r, g, b)):
                px[x, y] = (0, 0, 0, 0)
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im = im.resize(size, Image.BOX)
    dx, dy = _pivot_shift(im, pivot)
    if abs(dx) >= 0.5 or abs(dy) >= 0.5:
        shifted = Image.new("RGBA", im.size, (0, 0, 0, 0))
        shifted.paste(im, (int(round(dx)), int(round(dy))))
        im = shifted
    if rotate:
        im = im.rotate(rotate, expand=True, resample=Image.NEAREST)
    pal = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
           for c in (pal or SPRITE_PALETTE)]
    px = im.load()
    for y in range(im.size[1]):
        for x in range(im.size[0]):
            r, g, b, a = px[x, y]
            if a < 110:
                px[x, y] = (0, 0, 0, 0)
            else:
                nr, ng, nb = _nearest((r, g, b), pal)
                px[x, y] = (nr, ng, nb, 255)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue(), im.size, (_profile(im) if profile else None)


def cache_key(name, prompt, size, pal=None):
    h = hashlib.sha256()
    for part in (name, prompt, str(size), str(pal or SPRITE_PALETTE)):
        h.update(part.encode())
    return h.hexdigest()[:16]


def _index_path():
    return os.path.join(CACHE, "index.json")


def load_index():
    try:
        with open(_index_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_index(index):
    os.makedirs(CACHE, exist_ok=True)
    with open(_index_path(), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, sort_keys=True)


def sprite(name):
    e = load_index().get(name)
    if not e or not os.path.exists(e["path"]):
        return None
    with open(e["path"], "rb") as f:
        uri = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return uri, int(e["w"]), int(e["h"])


def profile(name):
    e = load_index().get(name)
    return e.get("profile") if e else None


def have(archetype):
    return all(load_index().get(p["name"]) for p in MANIFEST.get(archetype, []))


def _emit(part, src, index, pal=None):
    for name, rot in [(part["name"], 0)] + part["variants"]:
        png, size, prof = process(src, part["size"], rot, part.get("pivot"),
                                  part.get("profile", False), pal)
        out = os.path.join(CACHE, "%s_%s.png"
                           % (name, cache_key(name, part["prompt"], part["size"],
                                              pal)))
        os.makedirs(CACHE, exist_ok=True)
        with open(out, "wb") as f:
            f.write(png)
        index[name] = {"path": out, "w": size[0], "h": size[1], "bytes": len(png)}
        if prof:
            index[name]["profile"] = prof


def build_set(archetype, force=False, prov=None, log=print):
    prov = prov or provider()
    if prov is None:
        raise RuntimeError("no image provider: set PIXEL_IMAGE_PROVIDER=local "
                           "or pollinations, or pass prov=")
    index = load_index()
    for part in MANIFEST.get(archetype, []):
        names = [part["name"]] + [v[0] for v in part["variants"]]
        if not force and all(index.get(n) and os.path.exists(index[n]["path"])
                             for n in names):
            log("cached %s" % ", ".join(names))
            continue
        src = prov(part["prompt"], "sprite_%s.png" % part["name"],
                   part.get("aspect", "1:1"))
        log("generated %s" % part["name"])
        _emit(part, src, index, PALETTES.get(archetype))
    save_index(index)
    return index


def ingest(name, src_path, log=print):
    for arch, parts in MANIFEST.items():
        for part in parts:
            names = [part["name"]] + [v[0] for v in part["variants"]]
            if name in names:
                index = load_index()
                _emit(part, src_path, index, PALETTES.get(arch))
                save_index(index)
                log("ingested %s from %s" % (", ".join(names), src_path))
                return index
    raise KeyError("no manifest part called %r" % name)


if __name__ == "__main__":
    if "--ingest" in sys.argv:
        i = sys.argv.index("--ingest")
        ingest(sys.argv[i + 1], sys.argv[i + 2])
    else:
        arch = sys.argv[1] if len(sys.argv) > 1 else "mechanical_cutaway"
        idx = build_set(arch, force="--force" in sys.argv)
        for k, v in sorted(idx.items()):
            print(k, v["w"], "x", v["h"], v["bytes"], "bytes")
