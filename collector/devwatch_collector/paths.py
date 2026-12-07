"""Locations of the collector's files. DEVWATCH_HOME overrides ~/.devwatch (used by tests)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def home() -> Path:
    override = os.environ.get("DEVWATCH_HOME")
    return Path(override) if override else Path.home() / ".devwatch"


def config_file() -> Path:
    return home() / "config.json"


def queue_dir() -> Path:
    return home() / "queue"


def state_file() -> Path:
    return home() / "state.json"


def log_file() -> Path:
    return home() / "collector.log"


def write_json_atomic(path: Path, data, private: bool = False) -> None:
    """Write JSON so readers never see a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        if private:
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def tilde(path: str | None) -> str | None:
    """Replace the home directory prefix with ~ for display."""
    if not path:
        return path
    user_home = str(Path.home())
    if path == user_home:
        return "~"
    for sep in ("/", "\\"):
        if path.startswith(user_home + sep):
            return "~" + path[len(user_home):]
    return path
