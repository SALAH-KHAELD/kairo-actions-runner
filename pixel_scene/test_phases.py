"""Phase 1 (board, no video) then phase 2 (render the approved specs)."""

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

import video_maker as vm                            # noqa: E402

PLAN = {
    "title": "ازاي فرشاة الاسنان الكهربائية بتشتغل",
    "engine": "code_studio",
    "archetype": "electric_toothbrush",
    "style": "pixel_art",
    "aspect_ratio": "9:16",
    "language": "ar",
    "segments": [{"badge": "OSCILLATING DRIVE", "caption": "الشعيرات بتفرش",
                  "narration": "الشعيرات بتفرش مئات المرات في الثانية",
                  "visual_idea": "cutaway of an electric toothbrush"}],
}
SPEC = json.load(open(os.path.join(HERE, "examples", "toothbrush.json"),
                      encoding="utf-8"))


async def fake_voice(text, lang, out_mp3):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", "6.4", out_mp3], check=True)


vm.make_voice = fake_voice


def fake_llm(prompt, **kw):
    if "مخرج" in prompt or "director" in prompt:
        return json.dumps(PLAN, ensure_ascii=False)
    return json.dumps(SPEC, ensure_ascii=False)


vm.ask_llm = fake_llm
os.makedirs(vm.JOB_DIR, exist_ok=True)

os.environ["PIXEL_PHASE"] = "board"
os.environ["JOB_ID"] = "JOB-TEST1"
vm.PHASE, vm.JOB_ID = "board", "JOB-TEST1"
vm.main()
job = json.load(open(os.path.join(vm.JOB_DIR, "JOB-TEST1.json"), encoding="utf-8"))
assert job["status"] == "awaiting_approval", job["status"]
assert job["specs"] and job["specs"][0]["archetype"] == "electric_toothbrush"
assert os.path.exists("board.png"), "no board"
assert not os.path.exists("final.mp4"), "phase 1 must not render a video"
print("phase 1: board built, specs saved, no video  ok")

os.environ["PIXEL_PHASE"] = "render"
vm.PHASE = "render"
for f in ("final.mp4", "seg_0.mp4"):
    if os.path.exists(f):
        os.remove(f)
vm.main()
assert os.path.exists("final.mp4"), "phase 2 produced no video"
out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                               "stream=width,height,codec_type", "-of", "csv=p=0",
                               "final.mp4"]).decode()
job = json.load(open(os.path.join(vm.JOB_DIR, "JOB-TEST1.json"), encoding="utf-8"))
assert job["status"] == "done"
print("phase 2: video rendered from the stored specs  ok")
print(out.strip())
print("\nBOTH PHASES OK")
