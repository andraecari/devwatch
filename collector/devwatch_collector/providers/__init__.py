"""Provider integrations. Each module turns one tool's raw hook payloads into normalized items.

A provider module exposes:
    NAME: str
    session_of(payload) -> dict | None      # {"provider_session_id", "agent_id"}
    cwd_of(payload) -> str | None
    convert(payload, repo_root) -> list[Item]
where Item is {"type": str, "data": dict}.
"""
