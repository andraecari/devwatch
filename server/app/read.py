"""The current state the dashboard shows, plus pruning of old data."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta

from .models import iso

ONLINE_WITHIN = timedelta(minutes=3)
SHOW_SESSIONS_FOR = timedelta(hours=12)  # idle sessions silent longer than this were likely closed
SHOW_FINISHED_SUBAGENTS_FOR = timedelta(minutes=5)  # or until the session starts another subagent
LOST_SUBAGENT_AFTER = timedelta(hours=1)  # running but silent this long: its stop event never came
FEED_SIZE = 100
KEEP_FOR = timedelta(days=30)


def read_state(conn: sqlite3.Connection, now: datetime, stale_after: timedelta,
               active_for: timedelta = timedelta(minutes=5)) -> dict:
    online_since = iso(now - ONLINE_WITHIN)
    stale_before = iso(now - stale_after)
    active_since = iso(now - active_for)

    machines = [
        dict(r, online=bool(r["last_seen_at"] and r["last_seen_at"] >= online_since))
        for r in map(dict, conn.execute(
            "SELECT id, name, hostname, os, os_version, collector_version, last_seen_at"
            " FROM machines ORDER BY name"))
    ]
    online = {m["id"] for m in machines if m["online"]}

    repos: dict[int, list] = {}
    for r in conn.execute("SELECT project_id, machine_id, worktree_path, data, captured_at FROM repo_states"):
        repos.setdefault(r["project_id"], []).append({
            "machine_id": r["machine_id"],
            "worktree_path": r["worktree_path"] or None,
            "captured_at": r["captured_at"],
            **json.loads(r["data"]),
        })
    projects = [
        dict(r, repos=repos.get(r["id"], []))
        for r in map(dict, conn.execute(
            "SELECT id, key, name, first_seen_at, last_activity_at FROM projects ORDER BY last_activity_at DESC"))
    ]

    sessions = []
    for r in conn.execute("SELECT * FROM sessions WHERE last_event_at >= ? ORDER BY last_event_at DESC",
                          (iso(now - SHOW_SESSIONS_FOR),)):
        s = dict(r)
        s["activity"] = json.loads(s["activity"]) if s["activity"] else None
        s["attention"] = json.loads(s["attention"]) if s["attention"] else None
        s["stale_reason"] = None
        s["hidden"] = bool(s.pop("hidden_at"))
        if s["status"] != "ended":
            # Guesses, shown as such: the machine went away (lid closed, asleep, off), or a
            # "working" session went silent (Esc sends nothing, or the terminal was killed).
            if s["machine_id"] not in online:
                s["stale_reason"] = "offline"
            elif s["status"] == "working" and s["last_event_at"] < stale_before:
                s["stale_reason"] = "silent"
            if s["stale_reason"]:
                s["status"], s["status_source"] = "stale", "inferred"
            elif s["status"] == "active" and s["status_at"] < active_since:
                s["status"] = "idle"  # finished a while ago and no new prompt
        sessions.append(s)

    subagents: dict[int, list] = {}
    for r in conn.execute(
            "SELECT * FROM subagents WHERE (status = 'done' AND ended_at >= ?"
            # a finished subagent goes away once the session starts a new one
            "   AND ended_at >= (SELECT max(started_at) FROM subagents s2 WHERE s2.session_id = subagents.session_id))"
            " OR (status != 'done' AND last_event_at >= ?) ORDER BY started_at",
            (iso(now - SHOW_FINISHED_SUBAGENTS_FOR), iso(now - LOST_SUBAGENT_AFTER))):
        done = r["status"] == "done"
        subagents.setdefault(r["session_id"], []).append({
            "agent_id": r["agent_id"] or "launch-{}".format(r["id"]),
            "agent_type": r["agent_type"] or "subagent",
            "label": r["label"],
            "status": "done" if done else "running",
            "activity": json.loads(r["activity"]) if r["activity"] else None,
            "status_at": r["ended_at"] if done else r["started_at"],
        })
    for s in sessions:
        s["subagents"] = subagents.get(s["id"], [])

    feed = [
        dict(r, data=json.loads(r["data"]))
        for r in map(dict, conn.execute(
            "SELECT e.event_id, e.type, e.machine_id, e.occurred_at, e.data, p.name AS project_name,"
            " e.agent_id, sa.agent_type, sa.label AS agent_label"
            " FROM events e LEFT JOIN projects p ON p.id = e.project_id"
            " LEFT JOIN subagents sa ON sa.session_id = e.session_id AND sa.agent_id = e.agent_id"
            " WHERE e.type NOT IN ('git.snapshot', 'machine.heartbeat', 'tool.finished')"
            " ORDER BY e.occurred_at DESC LIMIT ?", (FEED_SIZE,)))
    ]
    return {"now": iso(now), "machines": machines, "projects": projects, "sessions": sessions, "events": feed}


def prune(conn: sqlite3.Connection, now: datetime) -> None:
    """Drop events, sessions and projects untouched for KEEP_FOR. Machines stay."""
    cutoff = iso(now - KEEP_FOR)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("DELETE FROM events WHERE received_at < ?", (cutoff,))
        conn.execute("DELETE FROM events WHERE session_id IN (SELECT id FROM sessions WHERE last_event_at < ?)",
                     (cutoff,))
        conn.execute("DELETE FROM subagents WHERE session_id IN (SELECT id FROM sessions WHERE last_event_at < ?)",
                     (cutoff,))
        conn.execute("DELETE FROM sessions WHERE last_event_at < ?", (cutoff,))
        stale = "SELECT id FROM projects WHERE last_activity_at < ? AND id NOT IN (SELECT project_id FROM sessions WHERE project_id IS NOT NULL)"
        conn.execute(f"DELETE FROM events WHERE project_id IN ({stale})", (cutoff,))
        conn.execute(f"DELETE FROM repo_states WHERE project_id IN ({stale})", (cutoff,))
        conn.execute(f"DELETE FROM projects WHERE id IN ({stale})", (cutoff,))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
