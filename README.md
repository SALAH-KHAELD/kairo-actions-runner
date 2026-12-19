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
2. Name: `kairo-actions-runner`. Visibility: **Public**.
3. Do **not** add a README, a `.gitignore` or a licence (they would be files in
   a repo that must contain only the workflow).
4. Push this folder into it:

```bash
git init
git add .
git commit -m "runner"
git branch -M main
git remote add origin https://github.com/SALAH-KHAELD/kairo-actions-runner.git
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
2. Repository access: **Only select repositories** -> `kairo-actions-runner` (the
   public one).
3. Permissions: **Contents: Read and write**.

Why Contents and not Actions: GitHub's API puts `repository_dispatch` under the
Contents permission, so a dispatch token always carries write on the repo it
dispatches to. That is exactly why token B must be scoped to `kairo-actions-runner`,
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
| `GITHUB_TOKEN` | Token B (Contents: write on `kairo-actions-runner`) |
| `GITHUB_REPO` | `SALAH-KHAELD/kairo-actions-runner` (the public repo, not the code repo) |

---

## Step 7: first run

Dispatch by hand, with token B:

```bash
curl -sS -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer $GITHUB_TOKEN" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/SALAH-KHAELD/kairo-actions-runner/dispatches \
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

## Three changes in the private repo

Only three, and then the contract fits:

1. **Add `workshop/run.py`** (copy the shape of `examples/workshop/run.py`).
   Move your current script's body into `run_steps()`. If your code is already a
   function that takes a job dict and returns outputs, this is a 20-line
   wrapper: parse the arguments, call the function, write the result, return 0
   or 1.
2. **Add `requirements.txt`** at the repository root (or `pyproject.toml`). Its
   hash is the cache key, so pinned versions are what make the cache useful.
   Without the file the run still works, it just installs nothing and caches
   under an empty key.
3. **Put `video_maker.py` and `scene_guard.py` at the repository root**, next to
   `workshop/`. `workshop/run.py` finds the maker at the root and puts its folder
   on `sys.path`, so `scene_guard.py` has to sit in that same folder or the
   import fails. See "When a scene renders blank" below.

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

## When a scene renders blank

The maker records each scene from an HTML page in headless Chromium. Three things
have broken it before, and all three now fail the run instead of shipping a bad
video:

- **The page has no sized root.** If the model's HTML never sets a height on
  `html`/`body`, the body computes to 0 px: any background has no area to paint,
  so you get a white page with every element collapsed into a small cluster in
  the middle. `scene_guard.py` injects `html,body{width:Wpx;height:Hpx}` before
  the page loads, so this cannot happen.
- **No Arabic font on the runner.** The image is not guaranteed to carry one, and
  a webfont from a CDN does not resolve with no egress. The workflow installs
  `fonts-noto-core`, and a self-test renders two Arabic strings before the LLM is
  even called and fails the run if they come out identical.
- **A scene whose script throws.** A JS error used to record whatever half-built
  DOM existed and report success. Page errors, console errors and failed
  stylesheet or font requests now raise and fail the job.

On top of that, a blank gate measures nine frames of every scene and of the
assembled `final.mp4`: content smaller than 3% of the frame, a static frame, or a
uniform frame rejects the video. The thresholds can be overridden with
`KAIRO_SCENE_GUARD_MIN_INK` and `KAIRO_SCENE_GUARD_MIN_BBOX`.

`docs/SCENE-FIX.md` has the full diagnosis, the measured numbers, and the local
harness that produced them.
