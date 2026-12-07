"""Error log. Hook mode must never print, so problems go here instead."""

from __future__ import annotations

import os
import traceback
from datetime import datetime, timezone

from . import paths

MAX_BYTES = 1_000_000


def error(message: str, exc: BaseException | None = None) -> None:
    try:
        path = paths.log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_BYTES:
            os.replace(path, path.with_suffix(".log.1"))
        line = f"{datetime.now(timezone.utc).isoformat()} {message}"
        if exc is not None:
            line += "\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with open(path, "a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")
    except Exception:
        pass
