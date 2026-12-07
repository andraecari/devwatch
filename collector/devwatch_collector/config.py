"""Collector config: machine id (created locally on first run), server URL and token."""

from __future__ import annotations

import json
import os
import time
import uuid

from . import paths


def load() -> dict:
    """Return the config, creating it with a new machine id if it doesn't exist.

    Several hook processes can start at once, so creation uses O_EXCL: whichever
    process wins writes the id, and the others read it.
    """
    path = paths.config_file()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass

    path.parent.mkdir(parents=True, exist_ok=True)
    config = {"machine_id": "m_" + uuid.uuid4().hex[:16], "server_url": None, "token": None}
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _read_when_ready(path)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
    return config


def _read_when_ready(path, attempts: int = 20) -> dict:
    for _ in range(attempts):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:  # the other process is still writing
            time.sleep(0.01)
    return json.loads(path.read_text(encoding="utf-8"))


def save(config: dict) -> None:
    paths.write_json_atomic(paths.config_file(), config, private=True)
