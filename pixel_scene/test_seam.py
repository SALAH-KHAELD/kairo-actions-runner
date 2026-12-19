"""End-to-end proof of the seam, with no network and no API keys.

It loads the patched video_maker.py, stubs the parts that need the internet
(TTS, requests), feeds it a canned plan and a canned spec the way the model
would, and runs the same calls the scene step makes.
"""

import json
import os
import subprocess
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

for name in ("edge_tts", "gtts", "requests"):
    if name not in sys.modules:
        mod = types.ModuleType(name)
        if name == "edge_tts":
            mod.Communicate = object
        if name == "gtts":
            mod.gTTS = object
        if name == "requests":
            mod.post = lambda *a, **k: types.SimpleNamespace(
                status_code=200, json=lambda: {}, raise_for_status=lambda: None)
            mod.get = mod.post
        sys.modules[name] = mod

import pixel_bridge as pixel                       # noqa: E402
import video_maker as vm                           # noqa: E402

PLAN = {
    "title": "إزاي فرشاة الأسنان الكهربائية بتشتغل",
    "engine": "code_studio",
    "archetype": "electric_toothbrush",
    "style": "pixel_art",
    "aspect_ratio": "9:16",
    "language": "ar",
    "segments": [{
        "badge": "OSCILLATING DRIVE",
        "caption": "الشعيرات بتفرش ٢٩٢ مرة في الثانية",
        "narration": "الشعيرات بتفرش مئات المرات في الثانية",
        "visual_idea": "cutaway of an electric toothbrush driving a brush head",
    }],
}

SPEC = json.load(open(os.path.join(HERE, "examples", "toothbrush.json"),
                      encoding="utf-8"))

print("pixel available:", pixel.AVAILABLE, pixel.archetypes())
print("video_maker wired to the bridge:", os.path.abspath(vm.pixel.__file__) == os.path.abspath(pixel.__file__))

seen = {}


def fake_plan_llm(prompt, **kw):
    seen["plan_prompt"] = prompt
    return json.dumps(PLAN, ensure_ascii=False)


vm.ask_llm = fake_plan_llm
plan = vm.generate_plan("ازاي فرشاة الاسنان الكهربائية بتشتغل")
assert plan["archetype"] == "electric_toothbrush", plan
assert "electric_toothbrush" in seen["plan_prompt"]
print("plan stage: archetype chosen and listed in the prompt  ok")

assert vm.pick_archetype({"style": "pixel_art", "archetype": "none"}) == "generic_diagram"
assert vm.pick_archetype({"style": "pixel_art", "archetype": "quantum"}) == "generic_diagram"
assert vm.pick_archetype({"style": "motion_graphics", "archetype": "none"}) == "none"
assert vm.pick_archetype(PLAN) == "electric_toothbrush"
print("routing: pixel always gets an archetype, generic as catch-all  ok")

safe = pixel.safe_spec({"narration": "الطلب بيتبعت للرام والمعالج بيرد والنتيجة على الشاشة",
                        "caption": "ازاي الرام بتشتغل", "badge": "ram"}, 6.2,
                       {"title": "ازاي الرامات بتشتغل"})
assert safe and safe["archetype"] == "generic_diagram", safe
print("safe spec: valid catch-all scene from the words  ok")

bad = dict(PLAN, archetype="quantum_toaster")
vm.ask_llm = lambda prompt, **kw: json.dumps(bad, ensure_ascii=False)
plan2 = vm.generate_plan("toaster")
assert plan2["archetype"] == "generic_diagram", plan2
print("unknown archetype on a pixel request lands on the catch-all  ok")

plain = dict(PLAN, style="motion_graphics", archetype="none")
vm.ask_llm = lambda prompt, **kw: json.dumps(plain, ensure_ascii=False)
plan3 = vm.generate_plan("a history story")
assert plan3["archetype"] == "none"
assert not pixel.wants(plan3["archetype"])
print("a non-pixel request keeps the ordinary HTML path  ok")

seg = PLAN["segments"][0]
dur = 6.4
spec, errs = pixel.check(SPEC, dur)
assert not errs, errs
out = os.path.join("/tmp", "seamtest")
os.makedirs(out, exist_ok=True)
mp4 = os.path.join(out, "seg_0.mp4")
thumb = os.path.join(out, "thumb_0.jpg")
ok = pixel.render(spec, mp4, thumb, 720, 1280, dur)
assert ok, "render failed"
size = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height,nb_frames",
                                "-of", "csv=p=0", mp4]).decode().strip()
print("rendered:", size, "thumb:", os.path.getsize(thumb), "bytes")
assert size.startswith("720,1280"), size

broken = json.loads(json.dumps(SPEC))
broken["machine"]["firing_order"] = [1, 2, 3]
spec_b, errs_b = pixel.check(broken, dur)
print("broken spec rejected:", bool(errs_b), errs_b[:1])
assert errs_b

subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                "anullsrc=r=44100:cl=mono", "-t", "%.2f" % dur,
                os.path.join(out, "silence.m4a")], check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-i",
                os.path.join(out, "silence.m4a"), "-c:v", "copy", "-c:a", "aac",
                "-shortest", os.path.join(out, "final.mp4")], check=True)
print("muxed final:", os.path.getsize(os.path.join(out, "final.mp4")), "bytes")
print("\nALL SEAM CHECKS PASSED")
