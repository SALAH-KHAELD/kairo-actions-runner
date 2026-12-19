#!/usr/bin/env python3
"""Local checks for the signing contract and the payload rules.

Run it with no dependencies:

    python3 tests/test_signature.py

It does not touch the network and needs no secrets. The fixed vector is the
point: the same job id, user id and timestamp must produce the same hex string
here, in the browser agent and in the Worker. If the Worker disagrees, the
message format in scripts/kairo_sign.py is what changed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import kairo_sign  # noqa: E402
import notify  # noqa: E402
import validate_payload  # noqa: E402

FAILURES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"ok    {name}")
    else:
        print(f"FAIL  {name}{(': ' + detail) if detail else ''}")
        FAILURES.append(name)


def main() -> int:
    secret = "test-secret-do-not-use"
    job_id = "job_test_001"
    user_id = "7269019815"
    ts = 1766000000

    # The published vector. Same inputs in the Worker must give the same hex.
    check(
        "callback message format",
        kairo_sign.callback_message(job_id, user_id, ts) == f"callback:{job_id}.{user_id}.{ts}",
        kairo_sign.callback_message(job_id, user_id, ts),
    )
    check(
        "callback signature vector",
        kairo_sign.sign_callback(secret, job_id, user_id, ts)
        == "b019b42aaae01fed640ac022fb6a3dbb60174cfaf9333e04ecc049fadaa23755",
        kairo_sign.sign_callback(secret, job_id, user_id, ts),
    )
    check(
        "credentials message format",
        kairo_sign.credentials_message(job_id, ts) == f"credentials:{job_id}.{ts}",
    )
    check(
        "credentials signature vector",
        kairo_sign.sign_credentials(secret, job_id, ts)
        == "d464f32ca554511c05e3ecd4a84d9dada84f603835ba701bb85986e4dbf184d6",
        kairo_sign.sign_credentials(secret, job_id, ts),
    )

    # A signature has to move when any one field moves.
    base = kairo_sign.sign_callback(secret, job_id, user_id, ts)
    check("job id is signed", kairo_sign.sign_callback(secret, "job_test_002", user_id, ts) != base)
    check("user id is signed", kairo_sign.sign_callback(secret, job_id, "7269019816", ts) != base)
    check("timestamp is signed", kairo_sign.sign_callback(secret, job_id, user_id, ts + 1) != base)
    check("secret is the key", kairo_sign.sign_callback("other", job_id, user_id, ts) != base)
    check("callback and credentials differ", kairo_sign.sign_credentials(secret, job_id, ts) != base)
    check("hex is lowercase and 64 chars", len(base) == 64 and base == base.lower())

    # Screenshot allowlist: fail closed, https only, exact host or wildcard.
    hosts = ["img.kairo.example", "*.cdn.kairo.example"]
    check("allowlisted host passes", notify.allowed_host("https://img.kairo.example/a.png", hosts))
    check("wildcard subdomain passes", notify.allowed_host("https://x.cdn.kairo.example/a.png", hosts))
    check("apex under wildcard fails", not notify.allowed_host("https://cdn.kairo.example/a.png", hosts))
    check("unknown host fails", not notify.allowed_host("https://evil.example/a.png", hosts))
    check("http fails", not notify.allowed_host("http://img.kairo.example/a.png", hosts))
    check("empty allowlist drops", notify.pick_screenshot({"screenshot_url": "https://img.kairo.example/a.png"}, []) is None)
    check(
        "allowlisted screenshot survives",
        notify.pick_screenshot({"screenshot_url": "https://img.kairo.example/a.png"}, hosts)
        == "https://img.kairo.example/a.png",
    )

    # The callback route and the fields the Worker actually reads.
    check("callback path is the verified route", notify.CALLBACK_PATH == "/api/browser/callback")
    check(
        "origin comes from the dispatch payload",
        notify.resolve_origin({"callback_url": "https://kairo.example/api/workshop/callback"}, None) == "https://kairo.example",
    )
    check(
        "an explicit --base-url wins",
        notify.resolve_origin({"callback_url": "https://kairo.example/api/workshop/callback"}, "http://127.0.0.1:8080") == "http://127.0.0.1:8080",
    )
    check("a plain-http payload url is not trusted", notify.resolve_origin({"callback_url": "http://kairo.example/x"}, None) == "")
    check("a placeholder host is not trusted", notify.resolve_origin({"callback_url": "https://<worker>/api/browser/callback"}, None) == "")
    os.environ["WORKER_BASE_URL"] = "https://configured.example"
    check(
        "the configured origin beats the payload",
        notify.resolve_origin({"callback_url": "https://other.example/api/browser/callback"}, None) == "https://configured.example",
    )
    del os.environ["WORKER_BASE_URL"]

    # Callback body: a failed step is reported as an error, and no credential
    # field ever appears in the body.
    job = {"job_id": job_id, "user_id": user_id, "task_type": "video_or_code"}
    failed = notify.build_body(job, {"status": "ok"}, "failure", hosts)
    check("failed run reports error", failed["status"] == "error" and failed["error"])
    skipped = notify.build_body(job, None, "skipped", hosts)
    check("skipped run reports error", skipped["status"] == "error")
    ok = notify.build_body(job, {"status": "ok", "duration_ms": 10}, "success", hosts)
    check("successful run reports ok", ok["status"] == "ok" and ok["error"] is None)
    check("body has no credential keys", not any(k in json.dumps(ok).lower() for k in ("password", "secret")))
    check("body keeps the timestamp", isinstance(ok["ts"], int) and ok["ts"] > 1_700_000_000)

    # The signature travels in the body, because that is where the Worker reads it.
    check("body carries the token field", "token" in ok and ok["token"] == "")
    ok["token"] = kairo_sign.sign_callback(secret, ok["job_id"], ok["user_id"], ok["ts"])
    check("token is the callback signature", ok["token"] == kairo_sign.sign_callback(secret, job_id, user_id, ok["ts"]))
    check("token is 64 lowercase hex", len(ok["token"]) == 64 and ok["token"] == ok["token"].lower())

    # body.text is the message the Worker sends; result/error are only records.
    check("body carries text", isinstance(ok["text"], str) and ok["text"].strip() != "")
    check("text names the task", "video_or_code" in ok["text"])
    broken_text = notify.build_body(job, {"status": "error", "error": "ffmpeg failed"}, "failure", hosts)
    check("a failure's text carries the reason", "ffmpeg failed" in broken_text["text"])
    check("text stays inside the limit", len(broken_text["text"]) <= notify.MAX_TEXT_CHARS)

    # The Worker ignores these, but they must survive for the record.
    for field in ("status", "duration_ms", "result", "error", "screenshot_url"):
        check(f"body keeps {field}", field in ok)

    # Payload validation, through the real CLI.
    import subprocess

    sample = json.loads((ROOT / "examples" / "sample-job.json").read_text(encoding="utf-8"))
    validator = str(ROOT / "scripts" / "validate_payload.py")
    with tempfile.TemporaryDirectory() as tmp:
        good = Path(tmp) / "job.json"
        good.write_text(json.dumps(sample), encoding="utf-8")
        accepted = subprocess.run([sys.executable, validator, "--job", str(good)], capture_output=True, text=True)
        check("sample payload is accepted", accepted.returncode == 0, accepted.stdout.strip())

        leaky = Path(tmp) / "leaky.json"
        leaky.write_text(json.dumps({**sample, "login": {"password": "x"}}), encoding="utf-8")
        refused = subprocess.run([sys.executable, validator, "--job", str(leaky)], capture_output=True, text=True)
        check("a dispatched password is refused", refused.returncode == 1)
        check("the refusal names the field, not the value", "login.password" in refused.stdout and "x" not in refused.stdout.split("field(s):")[1][:40], refused.stdout.strip())

        broken = Path(tmp) / "broken.json"
        broken.write_text(json.dumps({"user_id": user_id}), encoding="utf-8")
        missing = subprocess.run([sys.executable, validator, "--job", str(broken)], capture_output=True, text=True)
        check("a payload without a job id is refused", missing.returncode == 1 and "job_id" in missing.stdout)

        check("bad job id is rejected", not validate_payload.JOB_ID_RE.match("job id with spaces"))
        check("long job id is rejected", not validate_payload.JOB_ID_RE.match("j" * 65))

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
