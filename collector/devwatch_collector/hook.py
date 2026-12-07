"""Hook mode: one raw payload in, normalized events into the local queue."""

from __future__ import annotations

import time

from . import config, events, gitinfo, spool, state
from .paths import tilde
from .providers import claude_code

GIT_THROTTLE = 15  # seconds between snapshots of the same repo after edits
FORCE_SNAPSHOT = {"session.started", "turn.completed"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "PowerShell"}


def resolve_project(cwd: str, machine_id: str, st: dict) -> dict:
    cache = st.setdefault("projects", {})
    hit = cache.get(cwd)
    if isinstance(hit, dict) and time.time() - hit.get("at", 0) < state.PROJECT_TTL:
        return hit["project"]
    project = gitinfo.identify(cwd, machine_id)
    cache[cwd] = {"at": time.time(), "project": project}
    return project


def wants_snapshot(items: list[dict]) -> tuple[bool, bool]:
    """Return (snapshot, force)."""
    force = any(i["type"] in FORCE_SNAPSHOT for i in items)
    after_write = any(
        i["type"] == "tool.finished" and i["data"].get("tool") in WRITE_TOOLS for i in items
    )
    return force or after_write, force


def handle(payload: dict, provider=claude_code, occurred_at: str | None = None) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    occurred_at = occurred_at or events.utc_now()
    cfg = config.load()
    machine_id = cfg["machine_id"]
    st = state.load()

    session = provider.session_of(payload)
    cwd = provider.cwd_of(payload)
    project = resolve_project(cwd, machine_id, st) if cwd else None
    items = provider.convert(payload, repo_root=project["root"] if project else None)
    if not items:
        state.save(st)
        return []

    wire_session = dict(session, cwd=tilde(cwd)) if session else None
    wire_project = to_wire(project) if project else None
    out = [
        events.envelope(
            i["type"], provider.NAME, machine_id, occurred_at,
            data=i["data"], session=wire_session, project=wire_project,
        )
        for i in items
    ]

    take, force = wants_snapshot(items)
    if take and project and project["root"]:
        snap = maybe_snapshot(project, st, force)
        if snap is not None:
            out.append(git_event(project, snap, machine_id, occurred_at))

    for event in out:
        spool.put(event)
    spool.enforce_cap()
    state.save(st)
    return out


def to_wire(project: dict) -> dict:
    return {"key": project["key"], "name": project["name"], "worktree_path": tilde(project.get("worktree_path"))}


def git_event(project: dict, snap: dict, machine_id: str, occurred_at: str) -> dict:
    data = dict(snap, is_worktree=project.get("is_worktree", False))
    return events.envelope("git.snapshot", "devwatch", machine_id, occurred_at, data=data, project=to_wire(project))


def maybe_snapshot(project: dict, st: dict, force: bool) -> dict | None:
    root = project["root"]
    last = st.setdefault("git_snapshots", {})
    now = time.time()
    if not force and now - float(last.get(root, 0)) < GIT_THROTTLE:
        return None
    last[root] = now
    return gitinfo.snapshot(root)
