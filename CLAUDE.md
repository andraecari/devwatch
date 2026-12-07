# DevWatch

Read-only live dashboard for Claude Code sessions, viewable from any browser (big monitor or phone). Hooks run a collector script on
each dev machine, which queues sanitized events and sends them to a FastAPI server. A React
dashboard shows them live. `README.md` covers how it works and what's built so far. Machine-specific notes (hostnames, SSH) go in
`CLAUDE.local.md`, which is git-ignored.

## Hard rules

- **Hook mode prints nothing to stdout.** Claude adds hook stdout to its context, which costs tokens.
- **Hook mode always exits 0 and never raises.** Errors go to `~/.devwatch/collector.log`.
- **Hook mode is fast.** Queue first, then send with a short timeout. Git calls time out after 2s.
- **Only `command` hooks, with `"async": true`** (except `SessionEnd`: sync, `"timeout": 5`).
  Never `prompt` or `agent` hooks, because they spend model usage.
- **Collector: Python 3.9+, standard library only.** Use `from __future__ import annotations`.
- **Allowlist, not blocklist.** Only copy fields known to be safe. Never send prompt text, tool output,
  `last_assistant_message`, file contents, env vars or transcript paths. Bash commands go through
  `redact.py`; any secret it misses is a bug, so add it to `tests/test_redact.py`.
- **Confirmed vs guessed.** Session status carries whether it was confirmed by an event or inferred
  from a timeout. No made-up progress numbers.
- **Claude-specific code stays in `collector/devwatch_collector/providers/claude_code.py`.** The server
  and web app only see normalized events.
- **The event format is `schema/event.v1.json`.** Change it, the fixtures and the tests together. Additive changes only within v1.
- Sessions can show up without a `SessionStart` (hooks load into sessions that were already open), so the
  server creates a session from whatever event it sees first.

## Next and not yet

Not yet: other providers, remote control, orchestration, OpenTelemetry. Keep the `provider` field,
but don't build those.

## Subagents

- How they're tracked: the main session's Agent tool call (description = label) creates a `subagents` row,
  `SubagentStart` gives it an `agent_id`, and the Agent tool's result (`tool_response.agentId`) confirms the link.
  Events from inside a subagent carry `session.agent_id` and update only the subagent, except attention events.
- This repo's own subagents live in `.claude/agents/`: `test-runner` (run before committing), `redaction-reviewer`
  (run on any collector change), `capture-analyst` (ask it before designing around hook behaviour). They load when
  a session starts, so a session that created or changed one needs restarting before it can use it.

## Conventions

- Collector tests use `unittest` so they run on a bare Python. The server can use pytest.
- Server: FastAPI + Pydantic, plain `sqlite3` with numbered SQL migrations, no ORM.
- Web: Tailwind only, no component library. Dark, readable from across a room.
- UTC ISO 8601 everywhere except the UI.
- Keep it small. Don't add docs files; update the README instead.

## Commands

- Collector tests: `cd collector && python3 -m unittest discover -s tests -t tests`
- Queued events: `python3 collector/devwatch.py queue`
- Hook capture: `python3 tools/hook-capture/summarize.py`
- Server tests (Docker, never install server deps on the Mac):
  `docker build -q -f server/Dockerfile --target test -t devwatch-server-test . && docker run --rm devwatch-server-test`
- Deploy to the homelab (`~/apps/devwatch`, port 8420): `./scripts/deploy.sh` (host from `.deploy.env`)
- Dashboard dev server: `cd web && npm run dev` (server from `web/.env.local`)
- Collector on this machine: `python3 collector/devwatch.py status`. The hooks run an installed copy in
  `~/.devwatch/collector/`, so after changing `collector/`, run `python3 collector/devwatch.py update` to use it.
