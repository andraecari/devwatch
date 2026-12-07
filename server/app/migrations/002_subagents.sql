-- Subagents a session started. A row is created when the main session calls the Agent tool
-- (status 'launching', agent_id not known yet) or when a subagent first reports in, and the two
-- are joined once Claude Code links them (SubagentStart, or the Agent tool's result).
CREATE TABLE subagents (
    id            INTEGER PRIMARY KEY,
    session_id    INTEGER NOT NULL REFERENCES sessions(id),
    agent_id      TEXT,
    agent_type    TEXT,
    label         TEXT,             -- the Agent tool's description of the job
    tool_use_id   TEXT,             -- the Agent tool call that started it
    status        TEXT NOT NULL,    -- launching | running | done
    activity      TEXT,             -- JSON {tool, summary, description} of its latest tool call
    activity_at   TEXT,
    started_at    TEXT NOT NULL,
    ended_at      TEXT,
    last_event_at TEXT NOT NULL
);
CREATE UNIQUE INDEX subagents_agent ON subagents(session_id, agent_id);
CREATE INDEX subagents_tool_use ON subagents(session_id, tool_use_id);

ALTER TABLE events ADD COLUMN agent_id TEXT;
