"""Local event queue: one JSON file per event, oldest first. Survives the server being down."""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import paths

MAX_EVENTS = 10_000


def put(event: dict) -> Path:
    directory = paths.queue_dir()
    stamp = event["occurred_at"].replace(":", "").replace("-", "").replace(".", "")
    path = directory / "{}-{}.json".format(stamp, event["event_id"])
    paths.write_json_atomic(path, event)
    return path


def pending(limit: int | None = None) -> list[Path]:
    directory = paths.queue_dir()
    try:
        files = sorted(p for p in directory.iterdir() if p.suffix == ".json" and not p.name.startswith("."))
    except FileNotFoundError:
        return []
    return files[:limit] if limit else files


def read(path_list: list[Path]) -> list[tuple[Path, dict]]:
    """Load queued events, deleting any that are unreadable."""
    out = []
    for path in path_list:
        try:
            out.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except FileNotFoundError:
            continue  # another process already sent it
        except ValueError:
            remove([path])
    return out


def remove(path_list: list[Path]) -> None:
    for path in path_list:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def enforce_cap(max_events: int = MAX_EVENTS) -> int:
    """Drop the oldest events beyond the cap. Returns how many were dropped."""
    files = pending()
    excess = len(files) - max_events
    if excess > 0:
        remove(files[:excess])
        return excess
    return 0
