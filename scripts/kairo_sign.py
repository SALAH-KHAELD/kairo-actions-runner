"""The one place the Kairo callback / credential signatures are defined.

Both directions use hex HMAC-SHA256 over a short, unambiguous message, keyed
with BROWSER_AGENT_SECRET, the same secret the browser agent already uses:

    callback     ->  "callback:<job_id>.<user_id>.<ts>"
    credentials  ->  "credentials:<job_id>.<ts>"

`ts` is Unix seconds. The Worker accepts a signature only while
|now - ts| <= 300 seconds.

Where each signature travels (worker_v3.js reads them in different places):

    callback     ->  the request body, as body.token (lowercase hex)
    credentials  ->  the x-kairo-signature header on GET /api/job-credentials

If the browser agent ever signs a different message, change it here and in the
Worker together. Nothing else in this repo knows the format.
"""

from __future__ import annotations

import hashlib
import hmac

CALLBACK_PREFIX = "callback"
CREDENTIALS_PREFIX = "credentials"
MAX_SKEW_SECONDS = 300


def hmac_hex(secret: str, message: str) -> str:
    """Lowercase hex HMAC-SHA256 of `message` keyed with `secret`."""
    if not secret:
        raise ValueError("empty signing secret")
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def callback_message(job_id: str, user_id: str, ts: int) -> str:
    return f"{CALLBACK_PREFIX}:{job_id}.{user_id}.{int(ts)}"


def credentials_message(job_id: str, ts: int) -> str:
    return f"{CREDENTIALS_PREFIX}:{job_id}.{int(ts)}"


def sign_callback(secret: str, job_id: str, user_id: str, ts: int) -> str:
    return hmac_hex(secret, callback_message(job_id, user_id, ts))


def sign_credentials(secret: str, job_id: str, ts: int) -> str:
    return hmac_hex(secret, credentials_message(job_id, ts))


def safe_equal(a: str, b: str) -> bool:
    """Constant-time compare for hex signatures."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
