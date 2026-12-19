# Kairo runner

A public, workflow-only repository that runs Kairo's jobs on GitHub's free
runners while the code stays in a private repository.

Public repo = no minutes limit on standard runners.
Private code = nobody can read or copy the workshop.
Nothing sensitive ever enters this repo.

```
Worker (Kairo)                    GitHub                        Worker
  |                                 |                             |
  | 1. store login creds (encrypted, by job id) ----------------> Supabase
  |                                 |
  | 2. POST /dispatches             |
  |    {job_id, user_id, task_type} | run-job.yml starts
  |    (no credentials, ever) ----> |
  |                                 | 3. fetch creds (signed, once)
  |                                 | 4. checkout private repo (PAT)
  |                                 | 5. restore ffmpeg + deps cache
  |                                 | 6. run: python -m workshop.run
  |                                 | 7. POST /api/browser/callback
  |                                 |    hex HMAC-SHA256, same as the agent
```

The workflow never holds a password in the payload, never prints one, and the
callback it posts is the body `POST /api/browser/callback` in `worker_v3.js`
already verifies: `body.token` is the signature, `body.text` is the message the
user gets.

Arabic step-by-step checklist: [`docs/SETUP-AR.md`](docs/SETUP-AR.md).

---

## Before you start

You need:

- a GitHub account that owns `SALAH-KHAELD/kairo-workshop` (the private code)
- the Worker deployed, with `BROWSER_AGENT_SECRET` and `SUPABASE_KEY` already set
- 20 minutes, once

Do the steps in this order. Each one assumes the previous one is done.

---

## Step 1: create the public repository

1. GitHub -> **New repository**.
2. Name: `kairo-runner`. Visibility: **Public**.
3. Do **not** add a README, a `.gitignore` or a licence (they would be files in
   a repo that must contain only the workflow).
4. Push this folder into it:

```bash
git init
git add .
git commit -m "runner"
git branch -M main
git remote add origin https://github.com/SALAH-KHAELD/kairo-runner.git
git push -u origin main
```

What must end up in the repo, and nothing else:

```
.github/workflows/run-job.yml
scripts/        (public helper scripts, no secrets)
examples/       (the reference entrypoint, so the contract is visible)
tests/
README.md  SECURITY.md  docs/
```

If you ever add your workshop code here, the whole point of this design is
gone. The code lives in `kairo-workshop`, and this repo checks it out at run
time.

---

## Step 2: create two fine-grained tokens

Two tokens, two jobs, two very different powers. Do not reuse one for both.

**Token A: lets the workflow read the private code**

1. GitHub -> **Settings** -> **Developer settings** -> **Personal access
   tokens** -> **Fine-grained tokens** -> **Generate new token**.
2. Name: `kairo-runner-checkout`. Expiration: **90 days**.
3. Repository access: **Only select repositories** -> `kairo-workshop`.
4. Permissions: **Contents: Read-only**. Nothing else. (Metadata: Read is
   added automatically.)
5. Generate, copy the value once. It becomes the secret `PRIVATE_REPO_PAT`.

**Token B: lets the Worker start a run**

1. Same screen, name `kairo-dispatch`, expiration **90 days**.
2. Repository access: **Only select repositories** -> `kairo-runner` (the
   public one).
3. Permissions: **Contents: Read and write**.

Why Contents and not Actions: GitHub's API puts `repository_dispatch` under the
Contents permission, so a dispatch token always carries write on the repo it
dispatches to. That is exactly why token B must be scoped to `kairo-runner`,
which contains no code. If it were scoped to `kairo-workshop`, the Worker could
rewrite the code it is only supposed to trigger.

Token B replaces the `GITHUB_TOKEN` value in the Worker (or lives beside it as
`GITHUB_TOKEN_DISPATCH`).

Both tokens expire. Put a note in your calendar for day 85: regenerate, update
the secret, done. An expired token looks exactly like a broken pipeline.

---

## Step 3: add the secrets

Repo -> **Settings** -> **Secrets and variables** -> **Actions** -> **New
repository secret**. Six secrets, exact names:

| Secret | Value | Notes |
| --- | --- | --- |
| `PRIVATE_REPO` | `SALAH-KHAELD/kairo-workshop` | A secret, not a variable, so the repo name does not appear in public logs. |
| `PRIVATE_REPO_REF` | `main` | Branch or tag to run. |
| `PRIVATE_REPO_PAT` | `github_pat_...` | Token A. |
| `WORKER_BASE_URL` | `https://kairo-ai.rfael-pl.workers.dev` | No trailing slash needed. |
| `BROWSER_AGENT_SECRET` | the value already in the Worker | Same secret, same signature scheme. |
| `SCREENSHOT_HOSTS` | same value as the Worker's `SCREENSHOT_URL_HOSTS` | Comma separated. A screenshot URL from any other host is dropped. |

There are no repository *variables* in this design on purpose: a variable is
readable by anyone who can read the repo.

---

## Step 4: protect `main`

Repo -> **Settings** -> **Branches** -> **Add branch protection rule**.

- Branch name pattern: `main`
- **Require a pull request before merging** (0 approvals is fine for one person)
- **Do not allow bypassing the above settings**
- **Block force pushes**
- **Do not allow deletions**

This is the rule that matters most: nobody, including a stolen token, can edit
`run-job.yml` on `main` without a pull request you merge. The workflow is the
thing that holds the private PAT, so it is the thing worth protecting.

---

## Step 5: tighten Actions settings

Repo -> **Settings** -> **Actions** -> **General**:

- **Fork pull request workflows from outside collaborators**: *Disable actions*
  (or require approval). This repo has no `pull_request` trigger, so this is a
  second lock on the same door.
- **Workflow permissions**: *Read repository contents and packages
  permissions*. The workflow also sets `permissions:` itself.
- **Allow GitHub Actions to create and approve pull requests**: off.
- **Allow all actions and reusable workflows**: you can restrict this to
  *Allow select actions* and keep only `actions/*` if you want a third lock.
  Every action used here is first-party (`actions/checkout`,
  `actions/setup-python`, `actions/cache`) and pinned to a major version.

---

## Step 6: the Worker side

Three things in the Worker, all in `docs/worker-integration.md` with copy-paste
code:

1. **Store the credentials instead of dispatching them.** When `/login` (or the
   workshop button) creates a job, encrypt the username and password with
   `CREDS_KEY` and write them to `job_credentials` keyed by `job_id`. The
   dispatch payload then carries `job_id`, `user_id`, `task`, `params` and
   nothing else.
2. **Add `GET /api/job-credentials`** so the runner can fetch them once, with a
   signature and a 300 second window. It deletes the row before returning it, so
   a replay gets nothing.
3. **Keep `POST /api/browser/callback` exactly as it is.** Same body, same
   signature, same screenshot allowlist. The runner speaks the agent's protocol.

Worker environment variables to add:

| Variable | Value |
| --- | --- |
| `CREDS_KEY` | 32 random bytes, base64. `openssl rand -base64 32` |
| `GITHUB_TOKEN` | Token B (Contents: write on `kairo-runner`) |
| `GITHUB_REPO` | `SALAH-KHAELD/kairo-runner` (the public repo, not the code repo) |

---

## Step 7: first run

Dispatch by hand, with token B:

```bash
curl -sS -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer $GITHUB_TOKEN" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/SALAH-KHAELD/kairo-runner/dispatches \
  -d '{"event_type":"kairo_workshop_job","client_payload":{"job_id":"job_test_001","user_id":"7269019815","task_type":"smoke-test","description":"first run","callback_url":"https://<worker>/api/browser/callback"}}'
```

Then open **Actions** -> **run-job**. A first run takes about 90 seconds: the
checkout, the ffmpeg download, and the dependency install all happen once.

From the Worker:

```js
await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`, {
  method: "POST",
  headers: {
    accept: "application/vnd.github+json",
    authorization: `Bearer ${env.GITHUB_TOKEN}`,
    "content-type": "application/json",
    "x-github-api-version": "2022-11-28",
  },
  body: JSON.stringify({
    event_type: "kairo_workshop_job",
    client_payload: { job_id, user_id, platform, task_type, description, callback_url: `${origin}/api/browser/callback` },
  }),
});
```

Two limits worth knowing: `client_payload` accepts **at most 10 top-level
properties** (wrap your fields under one key if you ever need more), and the
payload is not a place for secrets, because it is stored with the run.

---

## The entrypoint contract

The workflow runs exactly one command inside the private repo:

```bash
.venv/bin/python -m workshop.run --job "$KAIRO_JOB_FILE" --out "$KAIRO_RESULT_FILE"
```

So the private repo must expose a module `workshop.run` with this CLI:

| Argument | Meaning |
| --- | --- |
| `--job PATH` | the dispatch payload. Read it. Never print it. |
| `--out PATH` | where to write the result JSON. Write it on success **and** failure. |
| `--creds PATH` | optional login credentials, already masked, mode 0600. May be absent. |
| exit `0` | success. Anything else is reported as a failure. |

The result file:

```json
{
  "status": "ok",
  "duration_ms": 4210,
  "outputs": {"video": "clip.mp4", "bytes": 18422},
  "screenshot_url": null,
  "error": null
}
```

`examples/workshop/run.py` is a working reference: it reads the payload, uses
the credentials without ever logging them, renders a clip with ffmpeg, and
always writes the result. Run it locally:

```bash
cd examples
KAIRO_OUT_DIR=/tmp/out python3 -m workshop.run --job sample-job.json --out /tmp/result.json
```

---

## Two changes in the private repo

Only two, and then the contract fits:

1. **Add `workshop/run.py`** (copy the shape of `examples/workshop/run.py`).
   Move your current script's body into `run_steps()`. If your code is already a
   function that takes a job dict and returns outputs, this is a 20-line
   wrapper: parse the arguments, call the function, write the result, return 0
   or 1.
2. **Add `requirements.txt`** at the repository root (or `pyproject.toml`). Its
   hash is the cache key, so pinned versions are what make the cache useful.
   Without the file the run still works, it just installs nothing and caches
   under an empty key.

Do not add a `.env` file, a token, or a password to the private repo either.
Everything sensitive arrives as an Actions secret or from the Worker.

---

## Login credentials

The password is never in the dispatch payload, never in the log, and never in
the result file.

1. The Worker encrypts the credentials with AES-256-GCM under `CREDS_KEY` and
   stores them in `job_credentials` by `job_id`.
2. The workflow calls `scripts/fetch_credentials.py`, which signs
   `credentials:<job_id>.<ts>` with `BROWSER_AGENT_SECRET` and fetches over TLS.
   The Worker checks the signature and the 300 second window, deletes the row,
   and returns the values once.
3. The script registers `::add-mask::` for every value before writing them to a
   `0600` file in `$RUNNER_TEMP`. Nothing is printed.
4. The job reads the file, uses the values, and the file is deleted before the
   callback step runs.
5. `workshop.run` also adds them to its own redactor, so an accidental f-string
   still prints `***`.

If the job needs no login, the Worker answers `404` and the runner continues
without credentials.

---

## If a secret leaks

Treat it as an incident, in this order:

1. **Rotate first.** Password: change it at the site, then the stored copy is
   worthless. Token: revoke it in GitHub -> Developer settings and issue a new
   one; update the secret. `BROWSER_AGENT_SECRET`: rotate it in the Worker and
   in GitHub Secrets at the same time, or callbacks start failing.
2. **Then delete the run.** Actions -> the run -> **...** -> **Delete run and
   logs**. Deleting the run removes its logs from the public page. Do not rely
   on this instead of rotating: a log can be cached, mirrored or scraped in the
   seconds before you delete it.
3. **Check what else was in the log** and whether the leaked value gave access
   to anything beyond the one job.
4. Write down what happened. A leak you do not understand will happen again.

`SECURITY.md` has the full list of what public logs mean and how the layers fit.

---

## Local testing

No secrets, no network:

```bash
python3 tests/test_signature.py     # signing vectors, allowlist, payload rules
```

With `actionlint` installed:

```bash
actionlint .github/workflows/run-job.yml
```

To see the callback body the runner would post, without sending it:

```bash
python3 scripts/notify.py --job examples/sample-job.json --result /tmp/result.json --dry-run
```

The signature vector in `tests/test_signature.py` is the contract with the
Worker: the same inputs must produce
`b019b42aaae01fed640ac022fb6a3dbb60174cfaf9333e04ecc049fadaa23755`. If the
Worker computes something else, one of the two message formats moved.

---

## Limits you should know

- **Minutes.** Public repos run on GitHub-hosted standard runners without a
  minutes limit. If this repo ever becomes private, the 2,000 minutes/month cap  
  applies again (roughly 1,000 jobs at two minutes each).
- **Exactly-once is not a GitHub feature.** The `concurrency` group stops two
  runs of the same job id from running at the same time. It does not stop a
  second dispatch after the first one finished. The Worker should treat a
  callback for a job it has already completed as a duplicate and ignore it.
- **Every log line is public.** The log of a public repo can be read by anyone
  on the internet, including lines the runner prints about a failure.
- **No persistent disk.** Each run starts from an empty machine; the caches are
  the only thing that survives. If a restored `.venv` is ever broken (a Python
  image change is the usual cause), delete that cache in **Actions** ->
  **Caches** and bump the `-v1-` in the cache key.
- **15 minute cap** in `run-job.yml` (`timeout-minutes`). Raise it if a real job
  needs longer; a stuck job costs 15 minutes, not 6 hours.
- **A PAT expiry looks like an outage.** Day 85: rotate both tokens.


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
