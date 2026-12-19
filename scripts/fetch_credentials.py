#!/usr/bin/env python3
"""Fetch this job's login credentials from the Worker, once.

Why they are not in the dispatch payload: GitHub keeps the dispatch payload in
the run's event data, and this repo is public, so a password in the payload is
a password in a public place. Instead the Worker stores the credentials
encrypted under the job id, and this script pulls them over TLS with a signed,
single-use request.

Request
    GET {WORKER_BASE_URL}/api/job-credentials?job_id=<id>&ts=<unix seconds>
    x-kairo-timestamp: <unix seconds>
    x-kairo-signature: hex HMAC-SHA256 of "credentials:<job_id>.<ts>"
                       keyed with BROWSER_AGENT_SECRET

Responses
    200  {"username": "...", "password": "...", "fields": {...}}
    404  this job needs no login, or the credentials were already used
    401  signature rejected or timestamp outside the 300 second window

Every value is masked with ::add-mask:: the moment it arrives, before it is
written anywhere, so a later accidental echo cannot print it.

The output file is always written:
    {"present": true, "username": "...", "password": "...", "fields": {...}}
    {"present": false}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kairo_sign import sign_credentials  # noqa: E402

TIMEOUT_SECONDS = 20
ATTEMPTS = 3
BACKOFF_SECONDS = (1, 3)


def mask(value) -> None:
    """Register a value with the Actions log masker.

    The runner swallows these lines; they never reach the public log. Only the
    exact string is hidden, which is why nothing here prints a value either.
    """
    if value is None:
        return
    text = str(value)
    if not text.strip():
        return
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    for line in text.splitlines():
        line = line.strip()
        if line:
            print(f"::add-mask::{line}", flush=True)


def write_private_json(path: str, payload: dict) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
        handle.write("\n")


def request_credentials(base_url: str, job_id: str, secret: str) -> dict:
    ts = int(time.time())
    signature = sign_credentials(secret, job_id, ts)
    query = urllib.parse.urlencode({"job_id": job_id, "ts": ts})
    url = f"{base_url.rstrip('/')}/api/job-credentials?{query}"

    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "accept": "application/json",
            "x-kairo-timestamp": str(ts),
            "x-kairo-signature": signature,
            "user-agent": "kairo-runner/1",
        },
    )

    last_error = None
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read()
                return {"present": True, **(json.loads(raw) if raw else {})}
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {"present": False}
            if exc.code in (401, 403):
                # A bad signature will not fix itself. Do not retry.
                raise SystemExit(f"credentials: rejected by the Worker ({exc.code})") from None
            if exc.code == 503:
                # The Worker has no CREDS_KEY (or its store is down). A workshop
                # job that needs no login must still run, so warn and continue
                # instead of failing the whole job.
                print("credentials: Worker reports the credential store is not configured (503); continuing without a login")
                return {"present": False}
            last_error = f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = type(exc).__name__
        if attempt < len(BACKOFF_SECONDS):
            time.sleep(BACKOFF_SECONDS[attempt])

    raise SystemExit(f"credentials: fetch failed after {ATTEMPTS} attempts ({last_error})")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, help="path to the dispatch payload")
    parser.add_argument("--out", required=True, help="where to write the credentials file")
    args = parser.parse_args()

    base_url = (os.environ.get("WORKER_BASE_URL") or "").strip()
    secret = (os.environ.get("BROWSER_AGENT_SECRET") or "").strip()

    if not base_url or not secret:
        write_private_json(args.out, {"present": False})
        print("credentials: skipped (WORKER_BASE_URL or BROWSER_AGENT_SECRET is not set)")
        return 0

    with open(args.job, encoding="utf-8") as handle:
        job = json.load(handle)
    job_id = str(job.get("job_id") or "").strip()
    if not job_id:
        write_private_json(args.out, {"present": False})
        print("credentials: skipped (payload has no job_id)")
        return 0

    credentials = request_credentials(base_url, job_id, secret)

    if not credentials.get("present"):
        write_private_json(args.out, {"present": False})
        print("credentials: none for this job")
        return 0

    # Mask before the values are written, read, or touched again.
    mask(credentials.get("username"))
    mask(credentials.get("password"))
    for value in (credentials.get("fields") or {}).values():
        mask(value)

    write_private_json(args.out, credentials)
    count = 1 + int(bool(credentials.get("password"))) + len(credentials.get("fields") or {})
    print(f"credentials: fetched ({count} value(s), masked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
