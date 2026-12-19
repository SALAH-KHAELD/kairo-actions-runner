# pixel_scene

A scene renderer for the pixel-art explainer channel. Drop this folder next to
`video_maker.py` and use it instead of `generate_scene_html` for scenes that
should look like the reference set.

The language model never writes HTML. It fills a JSON spec; this package draws
the scene in code, deterministically, offline.

```
python3 render.py --spec examples/v8_engine.json --out out/v8 --stills 1.2,3.6,6.9
```

Needs: python3, playwright + chromium, ffmpeg. No network at render time.

## The design system

Extracted from the reference clips (V8 cutaway, engine still, sleep-paralysis
short). All of it lives in `design_system.py`.

**Ground.** Near-black violet charcoal, never pure black: `ink_900 #0E0D11`,
panels `ink_850`, wells `ink_950`. A 1px dot grid at 4px pitch sits on top,
plus a soft vignette. Machine steel runs `steel_800..steel_200`
(`#1A2126` → `#8D9CA3`), sampled from the reference castings.

**Ink.** One cream for all type (`#F5E9B6`), one lemon for the badge
(`#F2EE6E`), one amber for highlights and numbers (`#F5A93B`), one rust for
outlines on emphasised type (`#A8381C`), one teal for the cold phase
(`#79C3D8`), brass for rails (`#C08A4A`). Nine colours carry the whole frame.

**Type.** Arabic: Alexandria 700/800 (bundled, 26 KB subset). Latin: Montserrat
500/600, letterspaced 2px, uppercase for the badge. Numbers are not a font at
all: `bitmap_font.py` draws a 5x7 face as rects, so digits are crisp at every
scale and identical on every machine. Scale: caption 20/26, badge 8.6,
HUD label 7.4, phase 12, callout 10, title 27/32.

**Layout.** 360x640 logical, 20px margins, everything on a 4px grid. Caption at
the top with inline emphasis, English badge directly under it, HUD panel below
that, stage 208..468, firing row 474, phase bar 504, watermark 616, 1px inner
rule at inset 9.

**Illustration.** Flat shapes, 2px dark outlines (`ink_950`), 25/50/75/100%
ordered-dither ramps instead of gradients, no photorealism, no antialiased
edges on geometry. The frame is rendered at 360x640 and upscaled 3x with
nearest neighbour to 1080x1920; that upscale is what produces the pixel
stair-stepping on shapes and on type.

**Furniture** (`components.py`, all parameterised): caption block, badge, HUD
panel (framed, inset graph well with dotted grid, traces, bitmap readings,
small-caps labels), slow-mo chip, firing-order row, phase bar (four segments,
RTL, per-phase colour, playhead), callout (leader + elbow + terminal), title
card (cream fill, rust outline, hard shadow), watermark, inner frame.

## The archetype

`archetypes/mechanical_cutaway.py` draws a V engine in code:
eight cylinders, four crank throws, two rods per throw, slider-crank piston
motion, valves that open on the right stroke, phase-coloured combustion
chambers with dither ramps, spark and residual glow on the power stroke, a
spoked flywheel, a cast crankcase with a nameplate, fuel rails, brackets.
Geometry and kinematics are in `mechanical.py`.

Nothing is random: jitter comes from `mulberry32(seed)`, and the crank angle at
time *t* comes from integrating `rpm * 6 / slowmo_factor`, so the slow-motion
chip reports the motion that is actually on screen.

## The spec

`spec_schema.json` (JSON Schema draft-07) documents it; `validator.py`
enforces it in pure stdlib and rejects anything the archetype cannot render:
wrong firing order, a slow-mo list that leaves a gap, more than three callouts,
a callout anchored outside the stage, a caption over 96 characters, a title
line over 26, a badge that is not ASCII, markup characters in text.

```
python3 validator.py examples/v8_engine.json     # OK / list of errors
python3 validator.py                              # prints what the model may choose
```

Caption emphasis is inline markup: `*word*` renders amber with a rust stroke,
`**word**` renders cream with a heavier rust stroke. The reference colours
words inside the sentence, never a separate line.

## Wiring it into video_maker.py

Its plan and script stages stay untouched. Only the scene step changes:

```python
from pixel_scene.render import render as render_scene
spec = llm_scene_spec(seg, plan)        # returns a dict matching spec_schema.json
mp4 = render_scene_dict(spec, f"seg_{i}.mp4")
```

`render.render()` takes a path; `pixel_scene/api.py` has `render_dict()` if you
already hold a dict. The output is a silent 1080x1920 H.264 clip that concats
with the existing audio track exactly like the current segments.

## Adding an archetype

1. Subclass or copy `MechanicalCutaway`: implement `defs()` (dither + grid
   patterns), `machine_svg(theta, t)` (the drawing), and expose
   `self.engine` only if the HUD needs live values.
2. Register it in `scene.py`: `ARCHETYPES = {"mechanical_cutaway": ..., "your_key": YourClass}`.
3. Add it to `validator.ARCHETYPES` with the `machine_keys` it accepts, so the
   validator can reject values it cannot render.
4. Add a branch to the schema's `archetype` enum.
5. Write an example spec in `examples/`.

The furniture (caption, badge, HUD, phase bar, firing row, callouts, title,
watermark, frame) is shared and comes free. An archetype only supplies the
stage between y=208 and y=468 and the values that feed the HUD.

## What is still missing versus the reference

- **Depth and hand-placed detail.** The reference is drawn as a 3/4 object with
  overlapping plates, brackets and hoses placed by eye. This one is
  orthographic and symmetric; it reads as an engine, not as a photographed one.
- **Fire.** The reference has large dithered flames leaving the exhaust ports
  and blowing past the frame. Here combustion stays inside the bore.
- **Camera.** No push-in, no shake on the firing stroke, no parallax.
- **Title card weight.** The reference's end card is larger and lands with a
  heavier bounce.
- **Audio.** None. It expects the narration track from video_maker.
- **Biology archetype.** Not built (muscle fibre / mitochondria, same HUD).

## Camera, labels and music

- **Camera.** `spec["camera"]` is a list of push-ins on named parts. Only the
  machine group is transformed, about the anchor point, and it is clipped to
  the stage window; the caption, badge, HUD, stage bar and watermark are drawn
  after it and never move or scale. The HUD keeps reading live through a move.
- **Labels.** A callout can name a part instead of giving coordinates
  (`{"text", "part", "box": true, "side": "right"}`). The render pass asks
  Chromium for that part's real bounding box and for the label's real text
  width, then places the framed box beside it: never over the part, never over
  the caption or HUD, never on top of another label, inside the frame at full
  zoom. If nothing fits the label is dropped rather than drawn over something.
- **Music.** `spec["music"]` picks a mood (`calm`, `driving`, `tense`, `off`)
  and the ducking numbers. The bed is synthesised in `audio.py` (square,
  triangle, noise; no samples, no network), ducked under the narration from a
  measured envelope, and peak-limited so it can never clip the voice. It only
  plays when the user answered yes to the music question on the board.

Files: `audio.py` (chiptune synth + ducking mixer), `scene.py` (camera and
label placement), `components.py` (framed label box and its placement search),
`validator.py` (camera, label and music rules), `render.py` (the measurement
pass), `examples/tb_camera.json`, `examples/tb_labels.json`.
