"""Apply events to the current state of machines, projects, sessions and repos.

Events can arrive out of order (each hook is a separate process) and more than once
(the collector retries). So:
- duplicates are detected by event_id and skipped,
- a session's status only changes if the event is at least as new as the one that set it,
- git snapshots only replace older snapshots.
"""

from __future__ import annotations

import json
import sqlite3

from .models import Event, iso

ATTENTION_KINDS_IGNORED = {"idle_prompt"}  # "waiting for your input" after a finished turn = idle


def _json(value) -> str | None:
    return json.dumps(value, separators=(",", ":")) if value is not None else None


def transition(event: Event) -> dict | None:
    """Session columns an event sets, or None if it doesn't change status."""
    t, d = event.type, event.data
    if t == "session.started":
        return {"status": "idle", "attention": None}
    if t in ("prompt.submitted", "tool.started", "tool.finished", "tool.failed"):
        return {"status": "working", "attention": None}
    if t == "attention.approval_needed":
        return {"status": "awaiting_approval",
                "attention": _json(_pick(d, "kind", "tool", "summary", "description"))}
    if t == "attention.input_needed":
        if d.get("kind") in ATTENTION_KINDS_IGNORED:
            return None
        return {"status": "awaiting_input", "attention": _json(_pick(d, "kind"))}
    if t == "turn.completed":
        # "Active": Claude just finished and it's your turn. read.py turns it into idle after a few minutes.
        return {"status": "active", "attention": None}
    if t == "turn.failed":
        return {"status": "error", "attention": _json(_pick(d, "error"))}
    if t == "session.ended":
        return {"status": "ended", "attention": None, "end_reason": d.get("reason")}
    return None


def _pick(data: dict, *keys) -> dict:
    return {k: data[k] for k in keys if data.get(k) is not None}


def apply(conn: sqlite3.Connection, event: Event, received_at: str) -> bool:
    """Store and apply one event. Returns False if it was a duplicate."""
    occurred = iso(event.occurred_at)
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM events WHERE event_id = ?", (str(event.event_id),)).fetchone():
            conn.execute("ROLLBACK")
            return False

        conn.execute(
            "UPDATE machines SET last_seen_at = max(coalesce(last_seen_at, ''), ?) WHERE id = ?",
            (received_at, event.machine_id),
        )
        if event.type == "machine.heartbeat":
            d = event.data
            conn.execute(
                "UPDATE machines SET hostname = coalesce(?, hostname), os = coalesce(?, os),"
                " os_version = coalesce(?, os_version), collector_version = coalesce(?, collector_version)"
                " WHERE id = ?",
                (d.get("hostname"), d.get("os"), d.get("os_version"), d.get("collector_version"),
                 event.machine_id),
            )

        project_id = _upsert_project(conn, event, occurred) if event.project else None
        session_id = _upsert_session(conn, event, occurred, project_id) if event.session else None

        if event.type == "git.snapshot" and project_id is not None:
            conn.execute(
                "INSERT INTO repo_states (project_id, machine_id, worktree_path, data, captured_at)"
                " VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT (project_id, machine_id, worktree_path) DO UPDATE SET"
                " data = excluded.data, captured_at = excluded.captured_at"
                " WHERE excluded.captured_at >= repo_states.captured_at",
                (project_id, event.machine_id, event.project.worktree_path or "",
                 _json(event.data), occurred),
            )

        conn.execute(
            "INSERT INTO events (event_id, type, machine_id, session_id, project_id, occurred_at,"
            " received_at, data) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (str(event.event_id), event.type, event.machine_id, session_id, project_id, occurred,
             received_at, _json(event.data)),
        )
        conn.execute("COMMIT")
        return True
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _upsert_project(conn, event: Event, occurred: str) -> int:
    p = event.project
    return conn.execute(
        "INSERT INTO projects (key, name, first_seen_at, last_activity_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (key) DO UPDATE SET name = excluded.name,"
        " first_seen_at = min(projects.first_seen_at, excluded.first_seen_at),"
        " last_activity_at = max(projects.last_activity_at, excluded.last_activity_at)"
        " RETURNING id",
        (p.key, p.name, occurred, occurred),
    ).fetchone()[0]


def _upsert_session(conn, event: Event, occurred: str, project_id: int | None) -> int:
    s = event.session
    change = transition(event)
    row = conn.execute(
        "SELECT id, status_at, activity_at FROM sessions WHERE provider = ? AND provider_session_id = ?",
        (event.provider, s.provider_session_id),
    ).fetchone()

    if row is None:
        # First time we hear of this session. It may have been open before hooks were
        # installed, so there's no guarantee the first event is session.started.
        status = change["status"] if change else "idle"
        session_id = conn.execute(
            "INSERT INTO sessions (provider, provider_session_id, machine_id, project_id, cwd,"
            " worktree_path, status, status_source, status_at, started_at, last_event_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (event.provider, s.provider_session_id, event.machine_id, project_id, s.cwd,
             event.project.worktree_path if event.project else None, status,
             "confirmed" if change else "inferred", occurred, occurred, occurred),
        ).fetchone()[0]
        status_at, activity_at = None, None
    else:
        session_id, status_at, activity_at = row["id"], row["status_at"], row["activity_at"]

    # A project's key can change mid-session (first commit, remote added), so follow the latest.
    conn.execute(
        "UPDATE sessions SET last_event_at = max(last_event_at, ?), started_at = min(started_at, ?),"
        " project_id = coalesce(?, project_id), cwd = coalesce(?, cwd) WHERE id = ?",
        (occurred, occurred, project_id, s.cwd, session_id),
    )

    title = event.data.get("title")
    model = event.data.get("model")
    if title or model:
        conn.execute(
            "UPDATE sessions SET title = coalesce(?, title), model = coalesce(?, model) WHERE id = ?",
            (title, model, session_id),
        )

    if event.type == "tool.started" and (activity_at is None or occurred >= activity_at):
        activity = _pick(event.data, "tool", "summary", "description")
        conn.execute(
            "UPDATE sessions SET activity = ?, activity_at = ? WHERE id = ?",
            (_json(activity), occurred, session_id),
        )

    if change and (status_at is None or occurred >= status_at):
        ended = change["status"] == "ended"
        conn.execute(
            "UPDATE sessions SET status = ?, status_source = 'confirmed', status_at = ?,"
            " attention = ?, ended_at = ?, end_reason = ? WHERE id = ?",
            (change["status"], occurred, change["attention"], occurred if ended else None,
             change.get("end_reason") if ended else None, session_id),
        )
    return session_id
