#!/usr/bin/env python3
"""Check the dispatch payload before a single line of job code runs.

Two jobs:

1. job_id and user_id must be present and shaped the way the runner needs
   them (the job_id also goes into a concurrency group and a temp filename).
2. The payload must not carry credentials. Login details are fetched at run
   time from the Worker, never dispatched. If a credential-looking field
   appears, the run stops here and the callback reports the reason, so the
   mistake surfaces instead of leaking into a public log.

Only field *names* are printed. Never values.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
USER_ID_RE = re.compile(r"^[A-Za-z0-9_:+@.-]{1,64}$")

# Substrings that mean "this field should not be in a dispatch payload".
FORBIDDEN = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "credential",
    "otp",
    "cookie",
    "session",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "token",
)


def walk_keys(node, path=""):
    """Yield dotted key paths for every dict key in the payload."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}" if path else str(key)
            yield here
            yield from walk_keys(value, here)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_keys(value, f"{path}[{index}]")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, help="path to the dispatch payload")
    args = parser.parse_args()

    try:
        with open(args.job, encoding="utf-8") as handle:
            job = json.load(handle)
    except json.JSONDecodeError as exc:
        print(f"payload check: not valid JSON (line {exc.lineno})")
        return 1
    except OSError as exc:
        print(f"payload check: cannot read the payload ({exc.strerror})")
        return 1

    if not isinstance(job, dict):
        print("payload check: payload must be a JSON object")
        return 1

    problems = []
    job_id = str(job.get("job_id") or "").strip()
    user_id = str(job.get("user_id") or "").strip()

    if not job_id:
        problems.append("job_id is missing")
    elif not JOB_ID_RE.match(job_id):
        problems.append("job_id must be 6-64 characters of A-Z, a-z, 0-9, _ or -")

    if not user_id:
        problems.append("user_id is missing")
    elif not USER_ID_RE.match(user_id):
        problems.append("user_id has characters the runner will not accept")

    offenders = sorted({path for path in walk_keys(job) if any(word in path.lower() for word in FORBIDDEN)})
    if offenders:
        problems.append(
            "payload carries credential-like field(s): "
            + ", ".join(offenders)
            + " - credentials must be fetched at run time, never dispatched"
        )

    if problems:
        for problem in problems:
            print(f"payload check: {problem}")
        return 1

    print("payload check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
