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
AGENT_TOOLS = {"Agent", "Task"}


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

        if session_id is not None:
            _apply_subagent(conn, event, session_id, occurred)

        conn.execute(
            "INSERT INTO events (event_id, type, machine_id, session_id, project_id, occurred_at,"
            " received_at, data, agent_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(event.event_id), event.type, event.machine_id, session_id, project_id, occurred,
             received_at, _json(event.data), event.session.agent_id if event.session else None),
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
    # Events from inside a subagent update the subagent, not the main session's status or activity.
    # The exception is a request for your attention: that needs you whoever asked.
    inside = bool(s.agent_id)
    change = transition(event) if not inside or event.type.startswith("attention.") else None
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

    if event.type == "tool.started" and not inside and (activity_at is None or occurred >= activity_at):
        activity = _pick(event.data, "tool", "summary", "description")
        conn.execute(
            "UPDATE sessions SET activity = ?, activity_at = ? WHERE id = ?",
            (_json(activity), occurred, session_id),
        )

    if change and (status_at is None or occurred >= status_at):
        ended = change["status"] == "ended"
        conn.execute(
            # Any new status brings a hidden session back: hiding is only for a quiet, idle one.
            "UPDATE sessions SET status = ?, status_source = 'confirmed', status_at = ?,"
            " attention = ?, ended_at = ?, end_reason = ?, hidden_at = NULL WHERE id = ?",
            (change["status"], occurred, change["attention"], occurred if ended else None,
             change.get("end_reason") if ended else None, session_id),
        )
    return session_id


# --- subagents ---

def _apply_subagent(conn, event: Event, session_id: int, occurred: str) -> None:
    d = event.data
    agent_id = event.session.agent_id

    # Start and stop come with the subagent's own id in session.agent_id too, so handle them first.
    if event.type == "subagent.started" and (d.get("agent_id") or agent_id):
        row = _agent_row(conn, session_id, d.get("agent_id") or agent_id, occurred, d.get("agent_type"))
        conn.execute("UPDATE subagents SET agent_type = coalesce(agent_type, ?),"
                     " status = CASE status WHEN 'done' THEN 'done' ELSE 'running' END WHERE id = ?",
                     (d.get("agent_type"), row))
        return
    if event.type == "subagent.finished" and (d.get("agent_id") or agent_id):
        row = _agent_row(conn, session_id, d.get("agent_id") or agent_id, occurred, d.get("agent_type"))
        _finish(conn, row, occurred)
        return

    if agent_id:  # anything a subagent does keeps it alive and shows as its activity
        row = _agent_row(conn, session_id, agent_id, occurred)
        conn.execute("UPDATE subagents SET last_event_at = max(last_event_at, ?) WHERE id = ?", (occurred, row))
        if event.type == "tool.started":
            conn.execute(
                "UPDATE subagents SET activity = ?, activity_at = ? WHERE id = ?"
                " AND (activity_at IS NULL OR activity_at <= ?)",
                (_json(_pick(d, "tool", "summary", "description")), occurred, row, occurred),
            )
        return

    tool = d.get("tool")
    if event.type == "tool.started" and tool in AGENT_TOOLS:
        conn.execute(
            "INSERT INTO subagents (session_id, agent_type, label, tool_use_id, status, started_at, last_event_at)"
            " VALUES (?, ?, ?, ?, 'launching', ?, ?)",
            (session_id, d.get("agent_type"), d.get("summary"), d.get("tool_use_id"), occurred, occurred),
        )
    elif event.type in ("tool.finished", "tool.failed") and tool in AGENT_TOOLS:
        launch = conn.execute("SELECT id FROM subagents WHERE session_id = ? AND tool_use_id = ?",
                              (session_id, d.get("tool_use_id"))).fetchone()
        row = launch[0] if launch else None
        if d.get("agent_id"):  # the definite link between this Agent call and the subagent
            row = _link(conn, session_id, d["agent_id"], row, occurred)
        elif row is not None and event.type == "tool.failed":
            # The Agent call failed before any subagent started (e.g. unknown agent type): it never existed.
            gone = conn.execute("DELETE FROM subagents WHERE id = ? AND agent_id IS NULL", (row,)).rowcount
            if gone:
                return
        if row is not None and (event.type == "tool.failed" or not d.get("background")):
            _finish(conn, row, occurred)  # a foreground subagent is done when its Agent call returns


def _agent_row(conn, session_id: int, agent_id: str, occurred: str, agent_type: str | None = None) -> int:
    """The subagent's row, claiming the oldest unmatched launch if this is the first we hear of it."""
    found = conn.execute("SELECT id FROM subagents WHERE session_id = ? AND agent_id = ?",
                         (session_id, agent_id)).fetchone()
    if found:
        return found[0]
    launch = conn.execute(
        "SELECT id FROM subagents WHERE session_id = ? AND agent_id IS NULL AND status = 'launching'"
        " ORDER BY (agent_type IS ?) DESC, started_at LIMIT 1",
        (session_id, agent_type),
    ).fetchone()
    if launch:
        conn.execute("UPDATE subagents SET agent_id = ?, status = 'running' WHERE id = ?", (agent_id, launch[0]))
        return launch[0]
    return conn.execute(
        "INSERT INTO subagents (session_id, agent_id, agent_type, status, started_at, last_event_at)"
        " VALUES (?, ?, ?, 'running', ?, ?) RETURNING id",
        (session_id, agent_id, agent_type, occurred, occurred),
    ).fetchone()[0]


def _link(conn, session_id: int, agent_id: str, launch_row: int | None, occurred: str) -> int:
    """Join a launch (label, tool_use_id) with the subagent's own row when both exist."""
    found = conn.execute("SELECT id FROM subagents WHERE session_id = ? AND agent_id = ?",
                         (session_id, agent_id)).fetchone()
    if launch_row is None:
        return found[0] if found else _agent_row(conn, session_id, agent_id, occurred)
    if found is None:
        conn.execute("UPDATE subagents SET agent_id = ?, status = CASE status WHEN 'launching' THEN 'running'"
                     " ELSE status END WHERE id = ?", (agent_id, launch_row))
        return launch_row
    if found[0] == launch_row:
        return launch_row
    # The subagent reported in before the launch was matched (or matched the wrong launch): merge.
    keep = found[0]
    conn.execute(
        "UPDATE subagents SET label = coalesce((SELECT label FROM subagents WHERE id = ?), label),"
        " tool_use_id = (SELECT tool_use_id FROM subagents WHERE id = ?),"
        " agent_type = coalesce(agent_type, (SELECT agent_type FROM subagents WHERE id = ?)),"
        " started_at = min(started_at, (SELECT started_at FROM subagents WHERE id = ?)) WHERE id = ?",
        (launch_row, launch_row, launch_row, launch_row, keep),
    )
    conn.execute("DELETE FROM subagents WHERE id = ?", (launch_row,))
    return keep


def _finish(conn, row: int, occurred: str) -> None:
    conn.execute("UPDATE subagents SET status = 'done', ended_at = coalesce(ended_at, ?),"
                 " last_event_at = max(last_event_at, ?) WHERE id = ?", (occurred, occurred, row))
