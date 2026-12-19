# Scene rendering fix: diagnosis, files, integration


## What the frame actually shows

Measured from `final.mp4` (720x1280, 25 fps, 177 frames, 7.13 s). Sampled frames at
0/2.4/4.8/6.8 s: every one is a 720x1280 **white** page with a **55 x 280 px**
cluster in the middle (x 332-387, y 532-811), 0.37 % of the frame. Bounding box of
ink = 7.5 % of the width, 21.8 % of the height.

Zoomed at 8x, the glyphs inside those small dark boxes are **shaped, connected
Arabic** ("الرامات"), not tofu boxes. So a font with Arabic coverage *was* available
to that Chromium, either from a resolved Google Fonts link or from a system fallback.
Tofu is a real risk on a bare runner, but it is not what broke this video.

What broke it: **the page has no sized root**. Proven by rendering the same kind of
scene locally (a scene with `body{...}` styling and absolutely-centred content) and
reading the computed layout:

```
raw   : bodyRect [720, 0]   htmlBg none   corner pixel (255,255,255)
guarded: bodyRect [720, 1280]             corner pixel (11,18,32)
```

`body` computes to **height 0**. Consequences:

1. Any background the scene sets on `body` has zero area to paint, so the page falls
   back to the white canvas. That is the white page.
2. Everything that shrink-wraps or centres against the body collapses to content
   size, dead centre of the frame. That is the tiny cluster.

Nothing in the pipeline looks at any of this.

## Quoted lines (video_maker_v2.py as shipped)

Font:

```
143: - Use Noto Sans Arabic font (Google Fonts or system sans-serif), dir="rtl" for Arabic text.
147: - Return ONLY raw HTML starting with <!DOCTYPE html> and ending with </html>. No markdown.
156:     except Exception:
157:         pass
158:     return f"""<!DOCTYPE html><html dir="rtl"><head><meta charset="utf-8"><style>
```

The prompt invites a webfont from a CDN (line 143). A Google Fonts `<link>` in a
`file://` page blocks first paint until it resolves or times out, and fails silently
when it cannot resolve; nothing waits for it. The hardcoded fallback (line 158) asks
for `'Noto Sans Arabic'`, a family the runner image does not install, so it lands on
the generic `sans-serif` and per-glyph fallback decides whether you get Arabic or
tofu. And line 156 swallows any LLM/parse failure and returns the minimal template,
so a truncated model answer ships as a "scene" with no signal.

Sizing and verification:

```
184: def record_html_scene(html_path, out_mp4, thumb_path, w, h, dur):
190:         viewport={"width": w, "height": h},
191:         record_video_dir=vid_dir,
192:         record_video_size={"width": w, "height": h},
195:         page.goto(f"file://{os.path.abspath(html_path)}")
196:         page.wait_for_timeout(int(dur * 500))
198:         page.wait_for_timeout(int(dur * 500))
201:     webm = glob.glob(f"{vid_dir}/*.webm")[0]
```

Lines 190-192 size the **recording**, not the **page**. No CSS is injected, so the
model's own CSS decides the layout and its scale. Line 195-198 loads the page, sleeps,
screenshots and sleeps: no `document.fonts.ready`, no page-error listener, no console
listener, no check that anything was drawn. `page.goto` returns as soon as `load`
fires, which does not wait for webfonts. Line 201 raises `IndexError` (not a useful
error) if Playwright wrote no video.

JS failure is invisible: there is no `page.on("pageerror")` anywhere in the file, so
a scene whose script throws records whatever half-built DOM it managed to produce and
`main()` reports success to Telegram.

## Files

| File | What it does |
| --- | --- |
| `scene_guard.py` | The four guards. PIL only, no new deps. |
| `video_maker_v2.py` | His maker with the guards wired in. Same public functions and signature (`generate_scene_html`, `record_html_scene`, `main`), so `workshop.run` keeps working. |
| `blank_gate.py` | CLI + importable gate: `--video`, `--frames`, `--selftest`. Exit 1 = job fails. |
| `workflow-fonts-step.yml` | The step to paste into `run-job.yml`. |
| `testdata/scene_ram.html` | A normal Arabic scene (Google Fonts link, canvas, RTL). |
| `testdata/scene_broken.html` | A scene shaped like the broken output (absolute-centred cluster, no root height). |
| `verify_local.py`, `repro_broken.py` | The local harness that produced the evidence below. Not for the runner. |

## The four guards

**1. Font.** `fonts-noto-core` installs `/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf`,
family `Noto Sans Arabic`. (There is no `fonts-noto-arabic` package in noble; that name
404s on packages.ubuntu.com, `fonts-noto-core` is the one that carries the file.) The
scene document is rewritten before it is loaded: webfont `<link>`/`@import` removed,
`<meta charset>` ensured, `dir="rtl"` added when the scene has Arabic and no direction,
and one `<style id="kairo-scene-guard">` inserted at the top of `<head>` with
`html,body{width:Wpx;height:Hpx;...}` and `body{font-family:"Noto Sans Arabic",...}`.
Only html/body are touched, so the scene's own rules still win where it sets them.
Per-glyph fallback through fontconfig then covers any element naming a Latin-only font.

**2. Page errors.** `PageProbe` listens for `pageerror`, `console` type `error` and
`requestfailed`. An uncaught exception or a real console error raises
`scene_js_error` with the (redacted) message; a failed font/CSS request raises
`scene_font_request_failed`. Resource-load noise is filtered out.

**3. Blank gate.** Runs on every recorded scene inside `record_html_scene`, and again on
the assembled `final.mp4` before `tg_video`. Nine frames sampled with
`fps=9/duration,scale=160:-2`, then per frame:

- `ink` = share of pixels differing from the frame's modal colour by more than 16/255 on
  the max channel (the frame is downscaled to 160 px wide first).
- `bbox_area` = area of the bounding box of those ink pixels, as a share of the frame.
- `luma_std` = standard deviation of luminance.

Reject when any of these holds:

| Reason | Rule | Measured on the broken video |
| --- | --- | --- |
| `blank_scene` | max `ink` < 0.002 | 0.0051 (passes this one) |
| `uniform_frames` | min `luma_std` < 3.0 | 7.06 |
| `tiny_content` | median `bbox_area` < 0.03 | **0.0164** -> reject |
| `static_scene` | max consecutive-frame luma delta < 1.0 **and** median `ink` < 0.02 | 0.19 and 0.0050 -> also reject |

Two independent rules catch the shipped bad video, and the `tiny_content` margin is
1.8x. A real scene measures `bbox_area` 0.79 and `motion` 15.4. Thresholds are
overridable with `KAIRO_SCENE_GUARD_MIN_INK` / `KAIRO_SCENE_GUARD_MIN_BBOX` if a
legitimate scene ever trips it.

**4. Pre-render self-test.** At the top of `main()`, before the LLM call: one 300x140
page renders `أبتثجح` and `سشصضطظ` (same length, 44 px, shipped stack) in two 70 px
bands, screenshots once, and compares the bands. With a real Arabic font the bands
differ (`band_diff` 23.7); with no Arabic coverage both bands are the same run of
identical `.notdef` boxes and the difference is 0.0. Also fails if either band has no
ink at all. Costs ~1.5 s including the browser launch. The same probe runs inside every
scene render as an in-page canvas check, using whatever font the scene actually
resolves to.

Also fixed: the recorded webm starts with ~0.3 s of `about:blank` before the scene
loads; that lead-in is now measured and trimmed so the scene starts at 0.0 s.

## Workflow step

Paste after "Install Playwright system dependencies" in `run-job.yml` (contents of
`workflow-fonts-step.yml`):

```yaml
      - name: Install Arabic fonts
        run: |
          set -eu
          sudo apt-get update -qq
          sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
            fonts-noto-core
          fc-cache -f
          # Count only: this log is public.
          echo "arabic-capable families: $(fc-list :lang=ar | wc -l)"
```

If apt is unavailable on the runner, the equivalent is `mkdir -p ~/.fonts` plus a copy
of `NotoSansArabic-Regular.ttf` from the Noto release, then `fc-cache -f`. Either way
the self-test is what proves it worked.

## What was verified locally

Same code path (`record_html_scene`), real Chromium, a fontconfig with and without
Arabic, and CDN requests blocked to imitate a runner with no egress:

| Case | Result |
| --- | --- |
| self-test, Arabic installed | pass, `band_diff` 23.7 |
| self-test, no Arabic font | reject `selftest_tofu`, `band_diff` 0.0 |
| shipped path, CDN blocked, fonts installed | renders, gate pass, corner pixel dark, Arabic shaped |
| shipped path, no Arabic font | reject `arabic_tofu` |
| shipped path, scene JS throws | reject `scene_js_error: Cannot read properties of null` |
| old path, broken scene shape | white page, `body 720x0`, gate reject `tiny_content` (6.2 % x 7.8 %) |
| shipped path, broken scene shape | gate reject `blank_scene` |
| **`final.mp4` (the shipped bad video)** | **reject `tiny_content`, 7.5 % x 21.8 % box, area 1.6 %** |

Gate cost: 0.22 s per video. Self-test: 1.5 s.

## Still unverified

- The real `workshop/run.py` and `workshop/gate.py` are not in what I was given, so I
  could not confirm that a `SceneError` from the maker fails the job end to end. If
  `workshop.run` catches exceptions and still writes a success result, add
  `blank_gate.py --video <final.mp4>` as a step after "Run the job" (it exits 1).
- The runner image's actual font list was not inspectable from here. The shipped frame
  shows shaped Arabic, so it has some Arabic coverage; `fonts-noto-core` makes that
  deterministic and gives proper Arabic shaping instead of whatever fallback won.
- The exact scene HTML that produced `final.mp4` was not attached. The white page and
  the tiny centred cluster are reproduced from the same failure mode (unsized root),
  not from that exact file.
- The Cloudflare LLM path was not exercised (no token here), so the new prompt rule is
  not proven to change what the model emits; the guard fixes the output regardless.
- `fonts-noto-core` install time on the runner is estimated, not measured.
