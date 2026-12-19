## Where each file goes

Everything below goes into the **kairo-actions-runner** repo (private). Nothing in this package goes into **kairo-workshop** (public). The whole `pixel_scene/` folder sits next to `video_maker.py` at the root of the runner.

Unzip at the runner's root and every path below lands where it belongs.

| path in the runner repo | repo | new or replaces | what it is |
|---|---|---|---|
| `pixel_scene/INTEGRATION.md` | kairo-actions-runner | new | seam, phases, sprites, camera, labels, music, file table |
| `pixel_scene/PROMPT.md` | kairo-actions-runner | new | the one copy-paste system prompt block |
| `pixel_scene/README.md` | kairo-actions-runner | new | what the system is, module by module |
| `pixel_scene/__init__.py` | kairo-actions-runner | new |  |
| `pixel_scene/api.py` | kairo-actions-runner | new |  |
| `pixel_scene/archetypes/__init__.py` | kairo-actions-runner | new | makes `archetypes` a package |
| `pixel_scene/archetypes/electric_toothbrush.py` | kairo-actions-runner | new | archetype: electric toothbrush |
| `pixel_scene/archetypes/generic_diagram.py` | kairo-actions-runner | new | archetype: generic diagram |
| `pixel_scene/archetypes/mechanical_cutaway.py` | kairo-actions-runner | new | archetype: mechanical cutaway |
| `pixel_scene/audio.py` | kairo-actions-runner | new |  |
| `pixel_scene/bitmap_font.py` | kairo-actions-runner | new |  |
| `pixel_scene/board.py` | kairo-actions-runner | new |  |
| `pixel_scene/cache/sprites/crankcase_292143f86f814b27.png` | kairo-actions-runner | new | cached sprite: crankcase |
| `pixel_scene/cache/sprites/flywheel_448a40a1ff7175f9.png` | kairo-actions-runner | new | cached sprite: flywheel |
| `pixel_scene/cache/sprites/index.json` | kairo-actions-runner | new | sprite cache index (path, size, hash) |
| `pixel_scene/cache/sprites/tooth_51c047c519c6ffbc.png` | kairo-actions-runner | new | cached sprite: tooth |
| `pixel_scene/components.py` | kairo-actions-runner | new |  |
| `pixel_scene/design_system.py` | kairo-actions-runner | new |  |
| `pixel_scene/examples/ram_diagram.json` | kairo-actions-runner | new | worked example: the generic catch-all |
| `pixel_scene/examples/tb_camera.json` | kairo-actions-runner | new | worked example: two camera push-ins |
| `pixel_scene/examples/tb_labels.json` | kairo-actions-runner | new | worked example: framed labels on parts |
| `pixel_scene/examples/toothbrush.json` | kairo-actions-runner | new | worked example: toothbrush |
| `pixel_scene/examples/toothbrush_sprites.json` | kairo-actions-runner | new | worked example: toothbrush with the sprite tooth |
| `pixel_scene/examples/v8_engine.json` | kairo-actions-runner | new | worked example: V8, code geometry |
| `pixel_scene/examples/v8_sprites.json` | kairo-actions-runner | new | worked example: V8 with sprite parts |
| `pixel_scene/fonts/alexandria-700-arabic.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/alexandria-700-latin-ext.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/alexandria-700-latin.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/alexandria-800-arabic.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/alexandria-800-latin-ext.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/alexandria-800-latin.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/fonts.css` | kairo-actions-runner | new | font-face rules, rewritten to file:// at render time |
| `pixel_scene/fonts/montserrat-500-latin-ext.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/montserrat-500-latin.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/montserrat-600-latin-ext.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/montserrat-600-latin.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/montserrat-700-latin-ext.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/fonts/montserrat-700-latin.woff2` | kairo-actions-runner | new | bundled font (no network at render time) |
| `pixel_scene/mechanical.py` | kairo-actions-runner | new |  |
| `pixel_scene/pixel_bridge.py` | kairo-actions-runner | new |  |
| `pixel_scene/preview.py` | kairo-actions-runner | new |  |
| `pixel_scene/render.py` | kairo-actions-runner | new |  |
| `pixel_scene/scene.py` | kairo-actions-runner | new |  |
| `pixel_scene/spec_schema.json` | kairo-actions-runner | new | JSON schema of a scene spec |
| `pixel_scene/sprites.py` | kairo-actions-runner | new |  |
| `pixel_scene/svgkit.py` | kairo-actions-runner | new |  |
| `pixel_scene/test_labels.py` | kairo-actions-runner | new | per-frame assertion: label boxes never touch a part |
| `pixel_scene/test_phases.py` | kairo-actions-runner | new | two-phase test (board, then render) |
| `pixel_scene/test_seam.py` | kairo-actions-runner | new | end-to-end seam test (routing, render, mux) |
| `pixel_scene/toothbrush.py` | kairo-actions-runner | new |  |
| `pixel_scene/validator.py` | kairo-actions-runner | new |  |
| `video_maker.py` | kairo-actions-runner | replaces | the patched runner: pixel import, archetype routing, two phases, music question |

`video_maker.py` is the only file that replaces an existing one, and it replaces it whole: diff it against your copy before committing if you have local edits. Everything under `pixel_scene/` is new. The folder is self-contained (fonts, sprite cache and examples included), so a render needs no network and no extra files.

## What runs when

| phase | dispatch carries | what runs | output | job status |
|---|---|---|---|---|
| 1 board | `topic` | plan, one spec per scene, one still per scene through the real renderer, board image | board PNG + specs saved | `awaiting_approval` |
| 2 render | `job_id` + approved `specs` | render each spec, concat, mux audio | `final.mp4` | `done` |
| either | | the topic cannot be done | one Arabic line, no video | `cannot` |

Nothing is rendered in phase 1 except the board stills, and those come from the
same `render.still()` the video uses, so the board cannot disagree with the
video.

## Where the specs live between the two phases

Your Worker already keys jobs by `job_id` and Supabase is the store. Only these
columns are new; everything else stays as it is.

| column | type | written in | notes |
|---|---|---|---|
| `job_id` | `text` primary key | phase 1 | your existing key |
| `status` | `text` | both | `planning` / `awaiting_approval` / `rendering` / `done` / `cannot` / `failed` |
| `topic` | `text` | phase 1 | what he asked for |
| `plan` | `jsonb` | phase 1 | the plan, including the chosen `archetype` |
| `specs` | `jsonb` | phase 1 | array, one scene spec per segment, in order. This is the thing he approves |
| `board_url` | `text` | phase 1 | the board PNG in storage |
| `specs_hash` | `text` | phase 1 | sha256 of `specs`, so phase 2 can prove it renders the approved set |
| `reason` | `text` | on `cannot` | one short Arabic reason, also sent to him |
| `created_at` / `updated_at` | `timestamptz` | both | |

Locally, `jobs/<job_id>.json` holds `{job_id, status, topic, plan, specs,
specs_hash}` so the seam can be tested without Supabase. Same shape, so moving
it to the table is a copy.

## Phase 1 result (what the Worker stores and what he sees)

```json
{
  "status": "awaiting_approval",
  "job_id": "JOB-8f21",
  "scenes": 2,
  "board_url": "https://.../board_JOB-8f21.png",
  "specs_hash": "9f2c...",
  "specs": [ { "archetype": "electric_toothbrush", "...": "..." } ]
}
```

He gets the board image with the line «تمام» يبدأ التصوير · «عدّل كذا» نعدّل
ونبعت البورد تاني, and nothing else.

## Phase 2 dispatch payload

| field | required | notes |
|---|---|---|
| `job_id` | yes | the job being rendered |
| `specs` | yes | the approved array, verbatim from the row. Not regenerated |
| `specs_hash` | no | if present and it does not match the stored hash, reject as stale and rebuild the board |
| `audio` | no | per-scene mp3 URLs, if the Worker already made the narration |
| `aspect` | no | `9:16` default, renders at 720x1280; `1080x1920` also exact |

An edit is a patch to `specs` (one scene changed, or one field), then either a
re-render or a fresh board if he asked to see it again. The board is rebuilt
from the patched specs by the same call, so the two can never drift.

## The cannot outcome

A clean result, not an exception:

```json
{
  "status": "cannot",
  "reason": "مفيش archetype قريب من الموضوع ده",
  "message": "مش هقدر أعمل الفيديو ده بسبب إن مفيش قالب قريب من الموضوع"
}
```

The Worker sets `status = cannot`, stores `reason`, and sends `message`. Exit
code 0. He gets one line, not a stack trace.

## Routing rule, in one line

أي طلب فيديو بيكسل بياخد archetype على طول: الأقرب للموضوع، ولو مفيش ماكينة
مطابقة يبقى `generic_diagram`، ومفيش رجوع لسلايد نص.


## Sprite stage (behind a flag, off by default)

Parts can come from an image model instead of being drawn as geometry. The
model only makes a part on a flat magenta ground with no text; the renderer
keys it, snaps it to a tight palette, resizes it to its exact logical
footprint and caches it by hash. Everything with words or motion stays
code-drawn.

**The choice is per part, not per machine.** A part earns a sprite when it is
one large mass whose silhouette is the whole story. A part stays code when
anything moving has to register against it, because a sprite is a fixed
picture and cannot line up with a bore, a pivot or a shaft.

| archetype | sprite parts | code parts | why |
|---|---|---|---|
| mechanical_cutaway | none by default | banks, bores, pistons, crank, valves | the sprite flywheel reads muddier than the code wheel at full size, and the crankcase sprite's top face is ragged by up to 30 logical px, so the code banks cannot sit on it |
| electric_toothbrush | `tooth` | gum line, handle, motor, shaft, head, bristles | the tooth is one organic mass; the model draws enamel, dentine, pulp and gum better than a polygon can. Bristles still register to it: the renderer reads the sprite's bottom-most opaque pixel per column and drives the bristle tips from that measured surface |

| item | value |
|---|---|
| switch | `machine.sprites: true` plus `machine.sprite_parts: ["tooth"]` (or `["crankcase","flywheel"]` for the V8) |
| part names | `crankcase`, `flywheel`, `tooth`; `bank` exists in the manifest but is not used (see the table above) |
| palette | one palette per subject, 8 tones: the V8 uses steel + brass, the tooth uses ink/rust/rose/cream/white. Snapping a tooth to the machine palette turned the gum and the pulp into more beige |
| image calls per video | 3 for the V8 set, 1 for the tooth: once per archetype, then 0 (cached by prompt + palette hash) |
| generation time | 17 to 25 s per call, so about 60 s once, then 0 |
| render time | unchanged, 27 s for 8 s at 1080x1920 (sprites are inlined as data URIs, about 40 KB) |
| determinism | sprites are files named by hash, so a re-render of the same spec is byte-identical |
| degradation | a missing sprite, a missing provider or a render error falls back to the code-drawn part; the job never dies on artwork |
| provider | `PIXEL_IMAGE_PROVIDER=local` (worker's image tool) or `pollinations`; or pass your own `prov=` to `sprites.build_set`. Note: `pollinations` returned HTTP 402 from our runner, so in this repo use the Worker's own image tool |
| build | `python3 sprites.py electric_toothbrush`, or `python3 sprites.py --ingest tooth /path/src.png` for an image you already have |
| pivot | a spinning sprite is centred on its hub, measured as the centroid of its brass pixels (the V8 wheel: 0.5 logical px from centre), never its bounding box |

### What the sprite stage actually buys, measured

At full size, on the V8, the code geometry wins: the sprite flywheel's rim
reads broken and the crankcase sprite muddies the silhouette behind the wheel.
On the toothbrush, the sprite tooth is a clear gain: real cusps, an enamel
band, dentine and pulp, and a gum that reads as tissue, where the code version
was a beige slab with a red bar. So the sprite budget belongs on organic
subjects, not machined ones.

## Camera and labels (in the spec, so the model controls them)

```json
"camera": [
  {"anchor": "tooth", "zoom": 1.6, "start": 5.5, "in": 0.5, "hold": 0.95, "out": 0.55}
],
"callouts": [
  {"text": "الشعيرات", "part": "bristles", "box": true, "side": "right",
   "start": 5.6, "end": 6.9}
]
```

| item | behaviour |
|---|---|
| what zooms | the machine group only, with an SVG `translate/scale` about the anchor point. Caption, badge, HUD panel, stage bar and watermark are drawn after it, at fixed size and position, and the HUD keeps reading live through the move |
| clipping | the stage is clipped to the stage window, so a push-in can never draw over the furniture |
| subject never cut | the scale is capped so the anchored part can fit the stage window at all, and the transform is then shifted so that part's measured box sits fully inside it, with a 6px margin. Parts around it are kept in frame too when the zoom still stays at 1.25 or more |
| easing | ease-out in, hold, ease-in out; the scale is a pure function of time, so a frame is reproducible |
| label placement | measured, not guessed: the render pass asks Chromium for each part's real bounding box (`getBBox` on that part's own drawing) and for the real width of the label text, then places the box beside that box |
| label rules | a box never sits on a part, and never on another label. Candidates are tried in order: the requested side, the opposite side, above, below, always clear of every measured part. If none fit, the box shrinks one type step (10px to 9px, height 16 to 14) and the same search runs again. If that still fails, the nearest empty patch of the stage window is used with a longer leader. Only then is the label dropped, rather than drawn over something. It is clamped to the stage window, so it cannot reach the caption or the HUD |
| two at once | the newer beat takes its side; the other flips or shrinks; if nothing is free the older label leaves the screen |
| validator | rejects an anchor that is not a part, a zoom outside 1.05..2.5, overlapping or overrunning moves, and any move whose zoom would show past the machine's own area |
| no browser | `api.py` renders without a measurement pass; it falls back to the declared anchor points |

## Music

The bed is synthesised in code (`pixel_scene/audio.py`): square, triangle and
noise voices, three moods, no samples, no network, seeded so it is identical on
every run.

| item | behaviour |
|---|---|
| moods | `calm`, `driving`, `tense`, or `off` |
| spec key | `"music": {"mood": "calm", "gain_db": -14, "duck_db": -10, "duck_attack_ms": 20, "duck_release_ms": 140}` |
| level | the bed sits about 12 dB under the narration in the gaps and about 22 dB under it while the voice is present |
| ducking | measured from the narration itself, 20 ms RMS windows, smoothed by the attack and release above. Never a fixed schedule |
| clipping | if the sum would clip the bed is lowered again and the voice is left alone. The finished mix is peak-limited, never normalised up |
| cost | about 0.3 s to synthesise 8 s of bed, plus one decode/encode pass |
| default | off. The bed only plays if the user said yes on the board |

The phase-1 board asks it in the message and on the board footer:

> 🎵 أحط موسيقي تحت الفيديو؟ «أيوه» أو «لأ» (لو مردّتش، الفيديو يطلع من غير موسيقي)

The answer is stored on the job as `music.answer` (true/false/null) and phase 2
reads it. `video_maker.set_music_answer(job_id, reply_text)` parses the Arabic
yes/no and saves it; nothing is rendered with music until that is true.
