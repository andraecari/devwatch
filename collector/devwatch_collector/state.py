"""Small local cache: project identity per cwd and git snapshot throttling.

Concurrent hook processes can overwrite each other's updates. That only costs an
extra git call, so there's no locking.
"""

from __future__ import annotations

import json
import time

from . import paths

PROJECT_TTL = 300  # seconds before re-checking a cwd's project identity
PRUNE_AFTER = 86400


def load() -> dict:
    try:
        data = json.loads(paths.state_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(state: dict) -> None:
    now = time.time()
    for section in ("projects", "git_snapshots"):
        entries = state.get(section, {})
        for key in [k for k, v in entries.items() if now - _ts(v) > PRUNE_AFTER]:
            del entries[key]
    paths.write_json_atomic(paths.state_file(), state)


def _ts(value) -> float:
    return value.get("at", 0) if isinstance(value, dict) else float(value or 0)
