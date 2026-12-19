#!/usr/bin/env python3
"""Kairo runner entrypoint for Salah's video maker.

The public workflow runs one command inside the private repo:

    .venv/bin/python -m workshop.run --job "$KAIRO_JOB_FILE" --out "$KAIRO_RESULT_FILE"

This module does not reimplement the video pipeline. It drives the existing
`video_maker.py` through its real entrypoint (`main()`), after handing it the
job through the environment it already reads:

    TASK_PROMPT          the job's description (what the video is about)
    CHAT_ID              where Telegram delivery goes
    TELEGRAM_BOT_TOKEN   the bot that sends it
    GITHUB_TOKEN         video_maker reads this as its Cloudflare AI token

Contract (see docs/SHIM.md):

  --job PATH    dispatch payload. Read, never printed.
  --out PATH    result JSON. Written on success AND failure.
  --creds PATH  optional credentials file fetched for this job id.
  exit 0        success. Anything else is a failure and goes red.

The video is delivered by video_maker itself over Telegram; the runner callback
only carries text. That is why CHAT_ID and TELEGRAM_BOT_TOKEN must be present.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

MAX_ERROR_CHARS = 400
MAX_SUMMARY_CHARS = 300
LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_\-]{48,}")
VIDEO_NAME = "final.mp4"
BOARD_NAME = "board.png"

# Keys we look for in creds["fields"] (the Worker's free-form bag) or the env.
BOT_TOKEN_KEYS = ("telegram_bot_token", "TELEGRAM_BOT_TOKEN", "bot_token", "tg_bot_token")
CF_TOKEN_KEYS = ("cloudflare_ai_token", "cf_ai_token", "cloudflare_token", "CLOUDFLARE_AI_TOKEN")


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


class RedactingStream:
    """stdout/stderr wrapper: the run log is public, so redact at the source."""

    def __init__(self, stream, redact: Redactor) -> None:
        self._stream = stream
        self._redact = redact

    def write(self, text) -> int:
        return self._stream.write(self._redact(text))

    def flush(self) -> None:
        self._stream.flush()

    def isatty(self) -> bool:
        return False

    def fileno(self):
        return self._stream.fileno()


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


def first_value(sources: dict, keys: tuple[str, ...]) -> tuple[str, str | None]:
    """Return (value, where it came from) for the first key that has a value."""
    for key in keys:
        for source_name, source in sources.items():
            if not hasattr(source, "get"):
                continue
            value = source.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip(), f"{source_name}:{key}"
    return "", None


def resolve_topic(job: dict) -> str:
    params = job.get("params") if isinstance(job.get("params"), dict) else {}
    for value in (params.get("topic"), job.get("description"), params.get("description")):
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def resolve_chat_id(job: dict) -> str:
    params = job.get("params") if isinstance(job.get("params"), dict) else {}
    for value in (job.get("chat_id"), params.get("chat_id"), params.get("telegram_chat_id")):
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    # On Telegram the user id is the private chat id, which is what the Worker
    # dispatches today.
    if str(job.get("platform") or "").lower() == "telegram":
        user_id = job.get("user_id")
        if isinstance(user_id, (str, int)) and str(user_id).strip():
            return str(user_id).strip()
    return ""


def newest_job() -> dict:
    """The job record video_maker just saved, or {} if it wrote none."""
    files = sorted(Path("jobs").glob("*.json"), key=lambda f: f.stat().st_mtime)
    if not files:
        return {}
    try:
        with open(files[-1], encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def find_maker() -> Path:
    candidates = []
    override = os.environ.get("VIDEO_MAKER_PATH")
    if override:
        candidates.append(Path(override))
    root = repo_root()
    candidates.extend([root / "video_maker.py", Path.cwd() / "video_maker.py"])
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise RuntimeError(
        "video_maker.py مش موجود في جذر الريبو — حطّه جنب مجلد workshop/"
    )


def load_maker(redact: Redactor):
    """Import video_maker as a module. Env must already be set: it reads at import."""
    path = find_maker()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("video_maker", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError("مش قادر أحمّل video_maker.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["video_maker"] = module
    spec.loader.exec_module(module)
    log(redact, f"maker: loaded {path.name}")
    return module


def preflight(redact: Redactor) -> None:
    """Fail with a short, actionable reason instead of a deep traceback."""
    import shutil

    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            raise RuntimeError(
                f"{binary} مش على PATH — المشغّل بيثبّت ffmpeg، اتأكد من خطوة install-ffmpeg"
            )

    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / ".cache" / "ms-playwright")
    base = Path(browsers)
    has_chromium = base.is_dir() and any(base.glob("chromium-*"))
    if not has_chromium:
        raise RuntimeError(
            "متصفح Playwright مش متثبت — محتاج خطوة `playwright install --with-deps chromium` في الوركفلو (docs/SHIM.md)"
        )
    log(redact, "preflight: ffmpeg + ffprobe + chromium ok")


def disable_delivery(maker, redact: Redactor, reason: str) -> None:
    """Keep the render, skip the Telegram send (no token / local dry run)."""

    def noop(*_args, **_kwargs):
        return None

    maker.tg_msg = noop
    maker.tg_photo = noop
    maker.tg_video = noop
    log(redact, f"telegram: skipped ({reason})")


def run_steps(job: dict, credentials: dict, out_dir: Path, redact: Redactor, deliver: bool) -> dict:
    started = time.time()
    fields = credentials.get("fields") if isinstance(credentials.get("fields"), dict) else {}
    sources = {"env": os.environ, "creds": fields}

    topic = resolve_topic(job)
    chat_id = resolve_chat_id(job)
    bot_token, bot_source = first_value(sources, BOT_TOKEN_KEYS)
    cf_token, cf_source = first_value(sources, CF_TOKEN_KEYS)

    log(redact, f"job: {str(job.get('job_id') or '?')[:32]} task={str(job.get('task_type') or job.get('task') or '?')[:40]}")
    log(redact, f"topic: {len(topic)} chars")
    if not topic:
        # Rendering video_maker's built-in default topic would be a silently
        # wrong video, so a payload without a description is a failure.
        raise RuntimeError("الـ job مفيهوش description (موضوع الفيديو)")
    log(redact, f"chat_id: {'set' if chat_id else 'missing'}")
    log(redact, f"bot token: {bot_source or 'missing'}")
    log(redact, f"cloudflare token: {cf_source or ('env:GITHUB_TOKEN' if os.environ.get('GITHUB_TOKEN') else 'missing')}")

    # video_maker reads these at import time, so they must be set first.
    if topic:
        os.environ["TASK_PROMPT"] = topic
    os.environ["CHAT_ID"] = chat_id
    if bot_token:
        os.environ["TELEGRAM_BOT_TOKEN"] = bot_token
    if cf_token and not os.environ.get("GITHUB_TOKEN", "").strip():
        # video_maker calls Cloudflare AI with os.environ["GITHUB_TOKEN"].
        os.environ["GITHUB_TOKEN"] = cf_token

    # Phase 2: the approved specs ride the dispatch payload. The previous run's
    # temp dir is gone by now, so the job file has to be rebuilt before
    # video_maker is imported: it reads PIXEL_PHASE and JOB_ID at import time.
    approved_specs = job.get("specs") if isinstance(job.get("specs"), list) else []
    requested_phase = str(job.get("phase") or job.get("pixel_phase") or "").strip().lower()
    job_id = str(job.get("job_id") or "").strip()
    render_phase = bool(approved_specs) and requested_phase == "render" and bool(job_id)
    if render_phase:
        os.environ["PIXEL_PHASE"] = "render"
        os.environ["JOB_ID"] = job_id
        log(redact, f"phase render requested for {job_id[:32]} with {len(approved_specs)} scenes")
    else:
        os.environ.setdefault("PIXEL_PHASE", "board")

    maker = load_maker(redact)

    out_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(out_dir)
    preflight(redact)

    if render_phase:
        record = {
            "job_id": job_id,
            "status": "approved",
            "topic": topic,
            "plan": job.get("plan") if isinstance(job.get("plan"), dict) else {"style": "pixel_art", "segments": []},
            "specs": approved_specs,
            "specs_hash": str(job.get("specs_hash") or ""),
            "durations": job.get("durations") if isinstance(job.get("durations"), list) else [],
            "music": job.get("music") if isinstance(job.get("music"), dict) else {"asked": True, "answer": None},
        }
        Path("jobs").mkdir(parents=True, exist_ok=True)
        with open(Path("jobs") / f"{job_id}.json", "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False)
        log(redact, f"phase render: {len(approved_specs)} approved scenes restored")

    delivery = "telegram"
    if not deliver:
        disable_delivery(maker, redact, "disabled by --no-deliver")
        delivery = "skipped"
    elif not chat_id or not bot_token:
        disable_delivery(maker, redact, "no chat id or bot token")
        delivery = "skipped"

    try:
        maker.main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if code:
            raise RuntimeError(f"video_maker وقف بكود {code}") from None

    video = Path(VIDEO_NAME)
    if not video.is_file():
        # Phase 1 of the pixel flow ends with a board and no video: the user
        # approves the board first, and only then does the render run. That is
        # a normal outcome, not a failed job.
        board = Path(BOARD_NAME)
        if board.is_file() and board.stat().st_mtime >= started - 2:
            record = newest_job()
            log(redact, f"phase 1: board built, {board.stat().st_size} bytes, "
                        f"{len(record.get('specs') or [])} specs saved, no video yet")
            return {
                "video": "",
                "bytes": 0,
                "path": "",
                "sha256_12": "",
                "segments": 0,
                "delivery": delivery,
                "phase": "board",
                "job_id": str(record.get("job_id") or ""),
                "specs": record.get("specs") or [],
                "plan": record.get("plan") or {},
                "durations": record.get("durations") or [],
                "specs_hash": record.get("specs_hash") or "",
                "summary": "البورد جاهز واتبعت على تليجرام — «تمام» يبدأ التصوير، أو «عدّل كذا» نعدّل ونبعت البورد تاني",
            }
        raise RuntimeError(f"{VIDEO_NAME} مش موجود بعد التشغيل، ومفيش بورد كمان — البوت بعت السبب على تليجرام")
    if video.stat().st_mtime < started - 2:
        raise RuntimeError(f"{VIDEO_NAME} قديم — التشغيل ما كتبش ملف جديد")

    size = video.stat().st_size
    digest = hashlib.sha256(video.read_bytes()).hexdigest()[:12]
    mb = size / (1024 * 1024)
    segments = len(list(Path.cwd().glob("seg_*.mp4")))

    if delivery == "telegram":
        summary = f"فيديو {segments or '?'} مشاهد جاهز ({mb:.1f} ميجا) واتبعت على تليجرام"
    else:
        summary = f"فيديو {segments or '?'} مشاهد جاهز ({mb:.1f} ميجا) — التسليم على تليجرام اتخطى"

    log(redact, f"output: {size} bytes, sha256 {digest}")

    return {
        "phase": "render",
        "video": VIDEO_NAME,
        "bytes": size,
        "path": str(video.resolve()),
        "sha256_12": digest,
        "segments": segments,
        "delivery": delivery,
        "summary": summary[:MAX_SUMMARY_CHARS],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="run one Kairo video job")
    parser.add_argument("--job", required=True, help="path to the dispatch payload")
    parser.add_argument("--out", required=True, help="path to write the result JSON")
    parser.add_argument("--creds", default=os.environ.get("KAIRO_CREDS_FILE"),
                        help="path to the credentials file, if the job needs one")
    parser.add_argument("--no-deliver", action="store_true",
                        help="render only, do not send to Telegram (local testing)")
    args = parser.parse_args(argv)

    redact = Redactor()
    for name in ("BROWSER_AGENT_SECRET", "PRIVATE_REPO_PAT", "TELEGRAM_BOT_TOKEN",
                 "GITHUB_TOKEN", "CLOUDFLARE_AI_TOKEN", "CF_AI_TOKEN"):
        redact.add(os.environ.get(name))

    started = time.time()
    result: dict = {
        "status": "error",
        "outputs": {},
        "screenshot_url": None,
        "summary": None,
        "error": None,
    }

    stdout, stderr = sys.stdout, sys.stderr
    sys.stdout = RedactingStream(stdout, redact)
    sys.stderr = RedactingStream(stderr, redact)
    try:
        job = load_json(args.job)
        if not isinstance(job, dict):
            raise RuntimeError("ملف الـ job مش مقروء")

        credentials = load_json(args.creds) or {"present": False}
        if not isinstance(credentials, dict):
            credentials = {"present": False}
        if credentials.get("present"):
            redact.add(credentials.get("username"))
            redact.add(credentials.get("password"))
            for value in (credentials.get("fields") or {}).values():
                redact.add(value)

        out_dir = Path(os.environ.get("KAIRO_OUT_DIR") or "out")
        outputs = run_steps(job, credentials, out_dir, redact, deliver=not args.no_deliver)
        result["outputs"] = outputs
        result["summary"] = outputs.get("summary")
        result["status"] = "ok"
    except Exception as exc:  # noqa: BLE001 - a short message is the point
        message = f"{type(exc).__name__}: {exc}"
        result["error"] = redact(message)[:MAX_ERROR_CHARS]
        log(redact, f"failed: {result['error']}")
    finally:
        result["duration_ms"] = int((time.time() - started) * 1000)
        try:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False)
                handle.write("\n")
        except OSError as exc:
            sys.stdout, sys.stderr = stdout, stderr
            print(f"[kairo] could not write the result file: {exc}", flush=True)
            return 1
        sys.stdout, sys.stderr = stdout, stderr
        log(redact, f"result: {result['status']} in {result['duration_ms']} ms")

    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
