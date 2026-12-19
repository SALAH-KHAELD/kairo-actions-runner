"""Thin integration shim for video_maker.py."""

import json
import os
import tempfile

from render import render as _render


def render_dict(spec, out_dir, stills=()):
    """Render an in-memory spec dict. Returns the mp4 path."""
    os.makedirs(out_dir, exist_ok=True)
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    try:
        return _render(path, out_dir, list(stills))
    finally:
        os.unlink(path)
