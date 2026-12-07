CREATE TABLE machines (
    id                TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    hostname          TEXT,
    os                TEXT,
    os_version        TEXT,
    collector_version TEXT,
    token_hash        TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    last_seen_at      TEXT
);

CREATE TABLE projects (
    id               INTEGER PRIMARY KEY,
    key              TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    first_seen_at    TEXT NOT NULL,
    last_activity_at TEXT NOT NULL
);

CREATE TABLE sessions (
    id                  INTEGER PRIMARY KEY,
    provider            TEXT NOT NULL,
    provider_session_id TEXT NOT NULL,
    machine_id          TEXT NOT NULL REFERENCES machines(id),
    project_id          INTEGER REFERENCES projects(id),
    cwd                 TEXT,
    worktree_path       TEXT,
    title               TEXT,
    model               TEXT,
    status              TEXT NOT NULL,
    status_source       TEXT NOT NULL,   -- confirmed | inferred
    status_at           TEXT NOT NULL,   -- occurred_at of the event that set status
    activity            TEXT,            -- JSON {tool, summary, description} of the latest tool call
    activity_at         TEXT,
    attention           TEXT,            -- JSON {kind, tool, summary} while awaiting approval/input
    started_at          TEXT NOT NULL,
    ended_at            TEXT,
    end_reason          TEXT,
    last_event_at       TEXT NOT NULL,
    UNIQUE (provider, provider_session_id)
);

CREATE TABLE repo_states (
    project_id    INTEGER NOT NULL REFERENCES projects(id),
    machine_id    TEXT NOT NULL REFERENCES machines(id),
    worktree_path TEXT NOT NULL DEFAULT '',
    data          TEXT NOT NULL,         -- JSON from git.snapshot
    captured_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, machine_id, worktree_path)
);

CREATE TABLE events (
    id          INTEGER PRIMARY KEY,
    event_id    TEXT NOT NULL UNIQUE,
    type        TEXT NOT NULL,
    machine_id  TEXT NOT NULL,
    session_id  INTEGER REFERENCES sessions(id),
    project_id  INTEGER REFERENCES projects(id),
    occurred_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    data        TEXT NOT NULL
);
CREATE INDEX events_received ON events(received_at);
CREATE INDEX sessions_last_event ON sessions(last_event_at);
