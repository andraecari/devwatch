"""Tick mode, run every minute by the OS scheduler: heartbeat, git refresh, send the queue."""

from __future__ import annotations

import time

from . import config, events, gitinfo, machine, spool, state, transport
from .hook import git_event

REFRESH_REPOS_SEEN_WITHIN = 2 * 3600  # catch commits and edits made outside Claude


def run() -> None:
    cfg = config.load()
    now = events.utc_now()
    spool.put(events.envelope(
        "machine.heartbeat", "devwatch", cfg["machine_id"], now,
        data=dict(machine.info(), queue_depth=len(spool.pending())),
    ))

    st = state.load()
    seen = {}
    for entry in st.get("projects", {}).values():
        project = entry.get("project") or {}
        if project.get("root") and time.time() - entry.get("at", 0) < REFRESH_REPOS_SEEN_WITHIN:
            seen[project["root"]] = project
    last = st.setdefault("git_snapshots", {})
    for root, project in seen.items():
        snap = gitinfo.snapshot(root)
        if snap is None:
            continue
        last[root] = time.time()
        spool.put(git_event(project, snap, cfg["machine_id"], now))
    state.save(st)
    spool.enforce_cap()
    transport.flush(cfg, budget=20)
