# Worker integration

Everything here is written against `worker_v3.js` as it is deployed, not against
an imagined contract. The line references are from the file this repo was
matched to (`worker_v3`, 3333 lines).

## What the Worker actually does today

Three facts that decide the whole design:

1. **The route that checks an HMAC is `POST /api/browser/callback`**, and it
   reads the signature from **`body.token`**, not from a header:

   ```js
   if (!body.job_id || typeof body.job_id !== "string" || !body.user_id || !body.ts || !body.token) {
     return Response.json({ error: "Missing required callback fields" }, { status: 400 });
   }
   ...
   const mac = await crypto.subtle.sign("HMAC", key, enc.encode(`callback:${body.job_id}.${body.user_id}.${body.ts}`));
   const hex = [...new Uint8Array(mac)].map((b) => b.toString(16).padStart(2, "0")).join("");
   const fresh = Math.abs(Math.floor(Date.now() / 1000) - Number(body.ts)) <= 300;
   if (!fresh || !constantTimeEqual(hex, String(body.token || "").toLowerCase())) {
     return Response.json({ error: "Bad signature" }, { status: 401 });
   }
   ...
   } else if (body.text) {
     await deliverToUserBestPlatform(env, user, `🖥️ **تحديث المتصفح السحابي:**\n${body.text}`);
   ```

   `status`, `result`, `error` and `duration_ms` are ignored there. `text` is
   the message, and `screenshot_url` turns it into a photo caption when the
   host is allowlisted.

2. **`POST /api/workshop/callback` is a different route with a different
   check.** It has no HMAC and no timestamp; it compares `body.secret` with
   `WORKSHOP_SECRET` and returns 403 otherwise:

   ```js
   const secret = safeEnv(env, "WORKSHOP_SECRET");
   if (!secret) return Response.json({ error: "Workshop secret not configured" }, { status: 503 });
   const body = await request.json().catch(() => ({}));
   if (!constantTimeEqual(body.secret || "", secret)) return Response.json({ error: "Forbidden" }, { status: 403 });
   ```

   `triggerGitHubWorkshop()` used to put this path in the dispatch payload as
   `callback_url`. The runner posts to `/api/browser/callback` on the same
   origin instead, because that is the route that can verify `body.token`, and
   the patch below points `callback_url` at it.

3. **There is no `/api/job-credentials` route yet, and nothing writes
   `job_credentials` rows yet.** The route comes from
   `worker_v3-job-credentials.patch`; the writer is section 3 below.

---

## 1. Table for the credentials

```sql
create table if not exists public.job_credentials (
  job_id       text primary key,
  user_id      text not null,
  username     text,
  password_enc text not null,
  iv           text not null,
  fields       jsonb not null default '{}'::jsonb,
  created_at   timestamptz not null default now(),
  expires_at   timestamptz not null default now() + interval '30 minutes'
);

alter table public.job_credentials enable row level security;

-- No policies on purpose: with RLS on and no policy, only the service key
-- (which the Worker holds) can read or write. The anon key sees nothing.
```

Rows are deleted when the runner claims them, and `expires_at` keeps an
unclaimed row from living forever.

---

## 2. Apply the patch

`worker_v3-job-credentials.patch` adds three things to `worker_v3.js`:

- a `b64ToBytes()` helper next to `constantTimeEqual()`;
- `GET /api/job-credentials`, inserted after the browser callback block;
- `job_id` in the dispatch payload and `callback_url` pointing at
  `/api/browser/callback` in `triggerGitHubWorkshop()`.

```bash
patch -p1 < worker_v3-job-credentials.patch     # or: git apply worker_v3-job-credentials.patch
```

It applies cleanly to the file this repo was matched to, and it leaves
`event_type: "kairo_workshop_job"` alone — that is the value the workflow now
accepts.

---

## 3. Store the credentials, then dispatch without them

Where the Worker builds the job (the `/login` path and the workshop button),
store first and dispatch second. The payload must not contain a username or a
password.

```js
async function storeJobCredentials(env, { jobId, userId, username, password, fields = {} }) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await crypto.subtle.importKey(
    "raw",
    b64ToBytes(safeEnv(env, "CREDS_KEY")),
    { name: "AES-GCM" },
    false,
    ["encrypt"]
  );
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, new TextEncoder().encode(password));
  const b64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes)));

  const res = await fetch(`${sbUrl}/rest/v1/job_credentials?on_conflict=job_id`, {
    method: "POST",
    headers: sbHeaders(env, { Prefer: "return=minimal,resolution=merge-duplicates" }),
    body: JSON.stringify({
      job_id: jobId,
      user_id: userId,
      username,
      password_enc: b64(ct),
      iv: b64(iv),
      fields,
    }),
  });
  if (!res.ok) throw new Error(`storeJobCredentials failed: ${res.status}`);
}
```

The dispatch itself is `triggerGitHubWorkshop()`. With the patch it sends:

```json
{
  "event_type": "kairo_workshop_job",
  "client_payload": {
    "job_id": "<uuid>",
    "user_id": "...",
    "platform": "telegram",
    "task_type": "...",
    "description": "...",
    "callback_url": "https://<worker-origin>/api/browser/callback"
  }
}
```

No username, no password, ever. `job_id` is not optional: the workflow's
concurrency group, the payload validator and the signature all need it.

---

## 4. Serve the credentials once

The route the patch adds, quoted as it lands in the file:

```js
if (request.method === "GET" && url.pathname === "/api/job-credentials") {
  const credsKey = safeEnv(env, "CREDS_KEY");
  const secret = safeEnv(env, "BROWSER_AGENT_SECRET");
  if (!credsKey || !secret) return Response.json({ error: "Credentials not configured" }, { status: 503 });
  ...
  if (Math.abs(Math.floor(Date.now() / 1000) - Number(ts)) > 300) {
    return Response.json({ error: "Stale timestamp" }, { status: 401 });
  }
  ...crypto.subtle.sign("HMAC", key, enc.encode(`credentials:${jobId}.${ts}`))
  if (!constantTimeEqual(hex, String(request.headers.get("x-kairo-signature") || "").toLowerCase())) {
    return Response.json({ error: "Bad signature" }, { status: 401 });
  }
  // السحب بالحذف: أول طلب بيمسح الصف وياخده معاه، فأي طلب تاني بياخد 404.
  const cRes = await fetch(
    `${sbUrl}/rest/v1/job_credentials?job_id=eq.${encodeURIComponent(jobId)}&select=username,password_enc,iv,fields,expires_at`,
    { method: "DELETE", headers: sbHeaders(env) }
  );
```

Contract, as the runner expects it:

| Request | Response |
| --- | --- |
| `GET /api/job-credentials?job_id=<id>&ts=<unix seconds>` with `x-kairo-signature: hex HMAC-SHA256 of credentials:<job_id>.<ts>` | `200 {"username","password","fields"}` |
| the row is missing, already claimed, or expired | `404` with no body |
| `ts` outside 300 seconds | `401 {"error":"Stale timestamp"}` |
| wrong signature | `401 {"error":"Bad signature"}` |
| `CREDS_KEY` or `BROWSER_AGENT_SECRET` unset, or the key is not 32 bytes | `503 {"error":"Credentials not configured"}` |
| Supabase refused the delete | `503 {"error":"Store unavailable"}` |

Notes that matter:

- **Delete returns the row.** `sbHeaders()` already sends
  `Prefer: return=representation`, so the `DELETE` is the claim: whoever gets
  the row back is the only caller that will ever see the credentials. A
  select-then-delete leaves a window where two callers both win.
- **The signature covers `credentials:<job_id>.<ts>`.** Nothing else. The
  timestamp is what makes a captured request useless after 300 seconds.
- **Never log the response.** Not on success, not on failure. The route logs
  only the Supabase status when the delete itself fails.
- **The row is gone even if decryption fails.** That is the safe direction: the
  caller gets a 500, the secret does not stay claimable, and nothing is
  printed.

---

## 5. The callback

`scripts/notify.py` posts to `POST {origin}/api/browser/callback`. The origin
is `--base-url`, else `WORKER_BASE_URL`, else the origin of `callback_url` in
the dispatch payload. The path is always `/api/browser/callback`, even when the
payload names `/api/workshop/callback`, because that is the route that checks
`body.token`; the script prints a one-line note when it rewrites the path.

The body:

```json
{
  "job_id": "job_test_001",
  "user_id": "7269019815",
  "ts": 1766000000,
  "token": "<hex HMAC-SHA256 of callback:job_test_001.7269019815.1766000000>",
  "text": "✅ خلصت: video_or_code (4 ثانية)",
  "status": "ok",
  "duration_ms": 4210,
  "result": {"status": "ok", "outputs": {"video": "clip.mp4"}},
  "error": null,
  "screenshot_url": null
}
```

`token` and `text` are the two fields the Worker reads that the old build did
not send. `status`, `duration_ms`, `result` and `error` are kept for the record
and ignored by the Worker; `text` is built from them in `build_text()`, so a
failure reaches the user with its reason instead of arriving as silence.

Two more things to know about this route:

- **A duplicate callback is normal.** GitHub cannot promise a job runs exactly
  once. The Worker currently has no per-job status table, so a second callback
  for the same job sends a second message. If that matters, check the job's
  status before sending.
- **The Worker prefixes the message** with `🖥️ **تحديث المتصفح السحابي:**`.
  That is the browser agent's wording and it will show on workshop messages
  too, until the route grows a per-job label. It is cosmetic, not a bug in the
  runner.

---

## 6. Environment

| Name | Where | Value |
| --- | --- | --- |
| `CREDS_KEY` | Worker secret | `openssl rand -base64 32`, exactly 32 bytes |
| `GITHUB_TOKEN` | Worker secret | dispatch token, Contents: write on `kairo-runner` only |
| `GITHUB_REPO` | Worker var | `SALAH-KHAELD/kairo-runner` |
| `BROWSER_AGENT_SECRET` | Worker secret | already set; the same value goes into GitHub Secrets |
| `SCREENSHOT_URL_HOSTS` | Worker var | already set; the same value goes into GitHub Secrets as `SCREENSHOT_HOSTS` |
| `WORKSHOP_SECRET` | Worker secret | only for `/api/workshop/callback`, which the runner does not use |

---

## 7. Check it end to end

The runner repo ships a stand-in that imports the real Worker file and calls
its fetch handler with real requests, so the checks below run against the
Worker's own code:

```bash
node tests/worker_standin.mjs \
  --worker ../worker_v3.js \
  --base-worker ../worker_v3.orig.js \
  --repo .
```

`--base-worker` is optional: pass the unpatched file to confirm the
`/api/job-credentials` route is what the patch adds.

Then, against the deployed Worker:

1. From the Worker, create a job with a username and password, store them, and
   dispatch. The dispatch payload must show no credential fields.
2. In the run log, look for `credentials: fetched (2 value(s), masked)`. The
   values themselves must not appear anywhere in the log.
3. Check `job_credentials`: the row is gone.
4. The Worker should have received one callback with `200` and a `text` the
   user actually got.
5. Run the same job id again: the credential fetch returns `404`, and the job
   runs without a login. That is the single-use rule working.
6. Dispatch the same payload with `token` removed: the Worker answers
   `400 {"error":"Missing required callback fields"}` and sends nothing.
