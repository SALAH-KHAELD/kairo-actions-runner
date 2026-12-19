#!/usr/bin/env python3
"""Reference entrypoint for the Kairo runner.

The workflow runs exactly one command inside the private repo:

    .venv/bin/python -m workshop.run --job "$KAIRO_JOB_FILE" --out "$KAIRO_RESULT_FILE"

So the private repo needs a module called `workshop.run` with this CLI. Copy
this file's shape, keep the argument handling and the result writing, and put
your real work inside `run_steps()`. Nothing else in the runner has to change.

Contract
--------
--job PATH     the dispatch payload, written by the workflow. Read it. Never
               print it: it carries user-supplied text and the run log is
               public.
--out PATH     where to write the result JSON. Write it on success AND on
               failure, because the workflow posts this file to the Worker.
--creds PATH   optional login credentials fetched for this job id. The file
               may be absent, or {"present": false} when the job needs no
               login.
exit 0         success. Any other exit code is a failure and is reported as
               one.

Result file (read by scripts/notify.py):

    {
      "status": "ok" | "error",
      "duration_ms": 4210,
      "outputs": {"video": "clip.mp4", "bytes": 18422},
      "screenshot_url": "https://... or null",
      "error": "short message or null"
    }

Three habits this file demonstrates, and every real entrypoint needs:

  * credentials are read from the file, masked on arrival, and never logged,
    echoed, written to the result, or put in a command line;
  * every log line goes through the redactor, so an accidental f-string of a
    secret still does not reach the public log;
  * a failure produces a short error message, never a traceback with values.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

MAX_ERROR_CHARS = 400
LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_\-]{48,}")


class Redactor:
    """Replaces known secret values, and anything that looks like a token."""

    def __init__(self) -> None:
        self._values: set[str] = set()

    def add(self, value) -> None:
        if value is None:
            return
        text = str(value)
        if len(text) >= 4:
            self._values.add(text)

    def __call__(self, text) -> str:
        out = str(text)
        for value in sorted(self._values, key=len, reverse=True):
            out = out.replace(value, "***")
        return LONG_TOKEN_RE.sub("***", out)


def log(redact: Redactor, message: str) -> None:
    print(f"[kairo] {redact(message)}", flush=True)


def load_json(path: str | None):
    if not path or not Path(path).is_file():
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return None


def render_clip(target: Path, seconds: int, redact: Redactor) -> Path | None:
    """Render a placeholder clip with ffmpeg.

    Your real code replaces this. It stays here because it proves the toolchain
    (ffmpeg on PATH, a writable output directory) inside the runner.
    """
    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi",
        "-i", f"color=c=0x101820:s=1280x720:d={seconds}",
        "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "veryfast",
        "-movflags", "+faststart",
        str(target),
    ]
    log(redact, f"render: {seconds}s clip")
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    except FileNotFoundError:
        log(redact, "render: ffmpeg is not on PATH, skipping the clip")
        return None
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else f"exit {completed.returncode}"
        raise RuntimeError(f"ffmpeg failed: {redact(tail)[:200]}")
    if not target.is_file() or target.stat().st_size == 0:
        raise RuntimeError("ffmpeg produced no output")
    return target


def run_steps(job: dict, credentials: dict, out_dir: Path, redact: Redactor) -> dict:
    """The actual work. Replace this function with yours."""
    task = str(job.get("task") or job.get("kind") or "job")
    params = job.get("params") or {}
    try:
        seconds = int(params.get("duration_s", 2))
    except (TypeError, ValueError):
        seconds = 2
    seconds = max(1, min(30, seconds))

    log(redact, f"task: {task}")
    log(redact, f"login: {'yes' if credentials.get('present') else 'no'}")

    out_dir.mkdir(parents=True, exist_ok=True)
    clip = render_clip(out_dir / "clip.mp4", seconds, redact)

    outputs: dict = {"video": None, "bytes": 0}
    if clip is not None:
        digest = hashlib.sha256(clip.read_bytes()).hexdigest()[:12]
        outputs = {"video": clip.name, "bytes": clip.stat().st_size, "sha256_12": digest}
        log(redact, f"render: {outputs['bytes']} bytes, sha256 {digest}")

    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="run one Kairo job")
    parser.add_argument("--job", required=True, help="path to the dispatch payload")
    parser.add_argument("--out", required=True, help="path to write the result JSON")
    parser.add_argument("--creds", default=os.environ.get("KAIRO_CREDS_FILE"),
                        help="path to the credentials file, if the job needs a login")
    args = parser.parse_args(argv)

    redact = Redactor()
    redact.add(os.environ.get("BROWSER_AGENT_SECRET"))
    redact.add(os.environ.get("PRIVATE_REPO_PAT"))

    started = time.time()
    result: dict = {
        "status": "error",
        "outputs": {},
        "screenshot_url": None,
        "error": None,
    }

    try:
        job = load_json(args.job)
        if not isinstance(job, dict):
            raise RuntimeError("the job payload could not be read")

        credentials = load_json(args.creds) or {"present": False}
        if credentials.get("present"):
            redact.add(credentials.get("username"))
            redact.add(credentials.get("password"))
            for value in (credentials.get("fields") or {}).values():
                redact.add(value)

        out_dir = Path(os.environ.get("KAIRO_OUT_DIR") or "out")
        result["outputs"] = run_steps(job, credentials, out_dir, redact)
        result["status"] = "ok"
    except Exception as exc:  # noqa: BLE001 - a short message is the point
        message = f"{type(exc).__name__}: {exc}"
        result["error"] = redact(message)[:MAX_ERROR_CHARS]
        log(redact, f"failed: {result['error']}")
    finally:
        result["duration_ms"] = int((time.time() - started) * 1000)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False)
            handle.write("\n")
        log(redact, f"result: {result['status']} in {result['duration_ms']} ms")

    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
