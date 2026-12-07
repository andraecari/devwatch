"""Send queued events to the server.

Many hook processes can run at once, so only one sends at a time (lock file). Whoever
holds the lock keeps sending until the queue is empty, and checks once more after
releasing it so an event queued meanwhile isn't left behind.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from . import __version__, log, paths, spool

BATCH = 200
REQUEST_TIMEOUT = 2.0
LOCK_STALE_AFTER = 30


class SendError(Exception):
    pass


def post(server_url: str, path: str, body: dict, token: str | None, timeout: float = REQUEST_TIMEOUT) -> dict:
    request = urllib.request.Request(
        server_url.rstrip("/") + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "devwatch-collector/" + __version__,
            **({"Authorization": "Bearer " + token} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise SendError(f"HTTP {exc.code} from {path}: {detail}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise SendError(f"{server_url} unreachable: {exc}") from None


def flush(config: dict, budget: float = 2.0) -> int:
    """Send as much of the queue as fits in the time budget. Returns events sent."""
    if not config.get("server_url") or not config.get("token"):
        return 0
    deadline = time.monotonic() + budget
    sent = 0
    for _ in range(2):  # second pass: anything queued while we held the lock
        if not _acquire():
            return sent
        try:
            sent += _send_all(config, deadline)
        finally:
            _release()
        if not spool.pending(limit=1) or time.monotonic() >= deadline:
            break
    return sent


def _send_all(config: dict, deadline: float) -> int:
    sent = 0
    while time.monotonic() < deadline:
        batch = spool.read(spool.pending(limit=BATCH))
        if not batch:
            break
        timeout = max(0.5, min(REQUEST_TIMEOUT, deadline - time.monotonic()))
        try:
            result = post(config["server_url"], "/api/v1/events",
                          {"events": [e for _, e in batch]}, config["token"], timeout)
        except SendError as exc:
            log.error(str(exc))
            break
        # accepted, duplicate and rejected events are all done with
        spool.remove([p for p, _ in batch])
        sent += len(batch)
        for item in result.get("rejected") or []:
            log.error("server rejected event {}: {}".format(item.get("event_id"), item.get("error")))
    return sent


def _lock_path():
    return paths.home() / "send.lock"


def _acquire() -> bool:
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if time.time() - path.stat().st_mtime > LOCK_STALE_AFTER:
            os.unlink(path)  # left behind by a killed process
    except FileNotFoundError:
        pass
    try:
        os.close(os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except FileExistsError:
        return False


def _release() -> None:
    try:
        os.unlink(_lock_path())
    except FileNotFoundError:
        pass
