#!/usr/bin/env python3
"""Post this job's result to the Worker's callback route.

The route this posts to is the one worker_v3.js actually verifies, quoted here
so the contract lives next to the code that has to satisfy it:

    if (request.method === "POST" && url.pathname === "/api/browser/callback") {
      const secret = safeEnv(env, "BROWSER_AGENT_SECRET");
      ...
      if (!body.job_id || typeof body.job_id !== "string" || !body.user_id || !body.ts || !body.token) {
        return Response.json({ error: "Missing required callback fields" }, { status: 400 });
      }
      ...crypto.subtle.sign("HMAC", key, enc.encode(`callback:${body.job_id}.${body.user_id}.${body.ts}`))
      const fresh = Math.abs(Math.floor(Date.now() / 1000) - Number(body.ts)) <= 300;
      if (!fresh || !constantTimeEqual(hex, String(body.token || "").toLowerCase())) {
        return Response.json({ error: "Bad signature" }, { status: 401 });
      }
      ...
      } else if (body.text) {
        await deliverToUserBestPlatform(env, user, `🖥️ **تحديث المتصفح السحابي:**\n${body.text}`);

What that means for this script:

    POST {WORKER_ORIGIN}/api/browser/callback
    content-type: application/json

    {
      "job_id": "...",
      "user_id": "...",
      "ts": 1766000000,                 # unix seconds, |now - ts| <= 300
      "token": "<hex HMAC-SHA256>",     # keyed with BROWSER_AGENT_SECRET
      "text": "...",                    # the only field that becomes the message
      "status": "ok" | "error",         # ignored by the Worker, kept for the record
      "duration_ms": 4210,              # ignored
      "result": {...} | null,           # ignored
      "error": "short message" | null,  # ignored, but folded into text
      "screenshot_url": "https://..." | null
    }

The signature is in the body, as body.token. The Worker does not read an
x-kairo-signature header on this route, so sending one only invites the
mistake of believing it is what authenticates the call.

body.text is what the user receives. If body.screenshot_url is present, its
host is allowlisted and the user has a Telegram id, the Worker sends it as a
photo with body.text as the caption instead.

The screenshot URL is only sent when its host is on SCREENSHOT_HOSTS (the same
allowlist the Worker keeps in SCREENSHOT_URL_HOSTS). Anything else is dropped
and reported, because an unsigned-in URL from a runner is a redirect waiting
to happen.

Nothing here prints a secret, a signature or a payload.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kairo_sign import sign_callback  # noqa: E402

TIMEOUT_SECONDS = 20
ATTEMPTS = 3
BACKOFF_SECONDS = (1, 3)
MAX_RESULT_BYTES = 256 * 1024
MAX_ERROR_CHARS = 400
MAX_TEXT_CHARS = 900

CALLBACK_PATH = "/api/browser/callback"


def load_json(path: str):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, OSError):
        return None


def allowed_host(url: str, allowlist: list[str]) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https" or not parts.hostname:
        return False
    host = parts.hostname.lower()
    for entry in allowlist:
        entry = entry.strip().lower()
        if not entry:
            continue
        if entry.startswith("*."):
            if host.endswith(entry[1:]) and host != entry[2:]:
                return True
        elif host == entry:
            return True
    return False


def pick_screenshot(result, allowlist: list[str]) -> str | None:
    if not isinstance(result, dict):
        return None
    url = result.get("screenshot_url")
    if not isinstance(url, str) or not url.strip():
        return None
    url = url.strip()
    if not allowlist:
        print("callback: screenshot dropped (SCREENSHOT_HOSTS is not set)")
        return None
    if not allowed_host(url, allowlist):
        print("callback: screenshot dropped (host not on SCREENSHOT_HOSTS)")
        return None
    return url


def shrink(result):
    """Keep the result inside a size the Worker will accept."""
    if result is None:
        return None
    try:
        encoded = json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    if len(encoded.encode("utf-8")) <= MAX_RESULT_BYTES:
        return result
    return {"truncated": True, "note": "result was too large to post"}


def build_text(job: dict, status: str, error, duration_ms, result) -> str:
    """The message the Worker sends on. Arabic, like the rest of Kairo's text."""
    label = str(job.get("task_type") or job.get("task") or "المهمة").strip()[:80]

    if status == "ok":
        text = f"✅ خلصت: {label}"
        if isinstance(duration_ms, int) and duration_ms >= 0:
            text += f" ({round(duration_ms / 1000)} ثانية)"
        outputs = result.get("outputs") if isinstance(result, dict) else None
        if isinstance(outputs, dict):
            name = outputs.get("video")
            if isinstance(name, str) and name.strip():
                text += f"\n🎬 الملف: {name.strip()[:80]}"
        return text[:MAX_TEXT_CHARS]

    text = f"⚠️ المهمة وقفت: {label}"
    if isinstance(error, str) and error.strip():
        text += f"\n{error.strip()[:MAX_ERROR_CHARS]}"
    return text[:MAX_TEXT_CHARS]


def build_body(job: dict, result, outcome: str, allowlist: list[str], ts: int | None = None) -> dict:
    status = "ok"
    error = None

    if outcome != "success":
        status = "error"
        error = {
            "failure": "the job exited with an error",
            "skipped": "the job did not start (an earlier step failed)",
            "cancelled": "the run was cancelled",
        }.get(outcome, f"run outcome: {outcome}")

    if isinstance(result, dict):
        if result.get("status") == "error":
            status = "error"
            if isinstance(result.get("error"), str) and result["error"].strip():
                error = result["error"].strip()
        elif result.get("status") == "ok" and outcome == "success":
            status = "ok"
            error = None

    if isinstance(error, str):
        error = error[:MAX_ERROR_CHARS]

    duration = None
    if isinstance(result, dict):
        value = result.get("duration_ms")
        if isinstance(value, int) and value >= 0:
            duration = value

    body = {
        "job_id": str(job.get("job_id") or "").strip(),
        "user_id": str(job.get("user_id") or "").strip(),
        "ts": int(ts if ts is not None else time.time()),
        # Filled in by post(): hex HMAC-SHA256 of "callback:<job_id>.<user_id>.<ts>".
        "token": "",
        # The one field the Worker turns into the user's message.
        "text": build_text(job, status, error, duration, result),
        # Extra fields: the Worker ignores these, and they stay for the record.
        "status": status,
        "duration_ms": duration,
        "result": shrink(result),
        "error": error,
        "screenshot_url": pick_screenshot(result, allowlist),
    }
    return body


HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")


def resolve_origin(job: dict, override: str | None) -> str:
    """Where to post.

    --base-url wins (local testing), then WORKER_BASE_URL, then the origin the
    Worker put in the dispatch payload. The configured secret is preferred over
    the payload so a placeholder or a typo in a hand-made dispatch cannot send
    the callback somewhere else.
    """
    if override and override.strip():
        return override.strip().rstrip("/")

    configured = (os.environ.get("WORKER_BASE_URL") or "").strip().rstrip("/")
    if configured:
        return configured

    payload_url = job.get("callback_url")
    if isinstance(payload_url, str):
        parts = urllib.parse.urlsplit(payload_url.strip())
        host = (parts.hostname or "").lower()
        if parts.scheme == "https" and host and HOST_RE.match(host):
            if parts.path and parts.path != CALLBACK_PATH:
                print(f"callback: payload names {parts.path}, posting to {CALLBACK_PATH} (the route that checks body.token)")
            return f"https://{parts.netloc.lower()}"
    return ""


def post(url: str, body: dict, secret: str, _retried: bool = False) -> None:
    body["token"] = sign_callback(secret, body["job_id"], body["user_id"], body["ts"])
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "content-type": "application/json",
            "accept": "application/json",
            "user-agent": "kairo-runner/1",
        },
    )

    last_error = None
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                print(f"callback: delivered ({response.status})")
                return
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                payload = json.loads(exc.read() or b"{}")
                if isinstance(payload, dict) and isinstance(payload.get("error"), str):
                    detail = f": {payload['error'][:120]}"
            except (json.JSONDecodeError, OSError, ValueError):
                detail = ""
            last_error = f"HTTP {exc.code}{detail}"
            if exc.code == 401 and not _retried:
                # A stale timestamp is the one 401 a fresh ts can fix.
                body["ts"] = int(time.time())
                return post(url, body, secret, _retried=True)
            if exc.code < 500:
                raise SystemExit(f"callback: rejected by the Worker ({exc.code}{detail})") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = type(exc).__name__
        if attempt < len(BACKOFF_SECONDS):
            time.sleep(BACKOFF_SECONDS[attempt])

    raise SystemExit(f"callback: delivery failed after {ATTEMPTS} attempts ({last_error})")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, help="path to the dispatch payload")
    parser.add_argument("--result", help="path to the result written by the job")
    parser.add_argument("--outcome", default="success", help="the run step's outcome")
    parser.add_argument("--base-url", help="override the Worker origin (local testing)")
    parser.add_argument("--dry-run", action="store_true", help="print the body, send nothing")
    args = parser.parse_args()

    job = load_json(args.job)
    if not isinstance(job, dict) or not job.get("job_id") or not job.get("user_id"):
        print("callback: no usable payload, nothing to send")
        return 0

    result = load_json(args.result) if args.result else None
    allowlist = [part for part in (os.environ.get("SCREENSHOT_HOSTS") or "").split(",") if part.strip()]
    body = build_body(job, result, args.outcome, allowlist)

    if args.dry_run:
        shown = {**body, "token": "<hex hmac of callback:<job_id>.<user_id>.<ts>>"}
        print(json.dumps(shown, ensure_ascii=False, indent=2))
        return 0

    origin = resolve_origin(job, args.base_url)
    secret = (os.environ.get("BROWSER_AGENT_SECRET") or "").strip()
    if not origin or not secret:
        print("callback: skipped (no Worker origin or BROWSER_AGENT_SECRET is not set)")
        return 1

    post(f"{origin}{CALLBACK_PATH}", body, secret)
    return 0


if __name__ == "__main__":
    sys.exit(main())
