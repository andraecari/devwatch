"""Claude Code hook payloads -> normalized items.

Only fields named here are ever read. Anything else in the payload (prompt text,
tool_response, last_assistant_message, transcript paths) is ignored.
"""

from __future__ import annotations

from ..redact import short_text, tool_summary

NAME = "claude_code"

APPROVAL_NOTIFICATIONS = {"permission_prompt"}
INPUT_NOTIFICATIONS = {"idle_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"}


def session_of(payload: dict) -> dict | None:
    sid = payload.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    agent_id = payload.get("agent_id")
    return {"provider_session_id": sid, "agent_id": agent_id if isinstance(agent_id, str) else None}


def cwd_of(payload: dict) -> str | None:
    cwd = payload.get("cwd")
    return cwd if isinstance(cwd, str) and cwd else None


def _model(value) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("id") or value.get("display_name")
    return None


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def convert(payload: dict, repo_root: str | None = None) -> list[dict]:
    event = payload.get("hook_event_name")
    if session_of(payload) is None or not isinstance(event, str):
        return []

    def item(type_: str, **data) -> list[dict]:
        return [{"type": type_, "data": data}]

    tool = payload.get("tool_name") if isinstance(payload.get("tool_name"), str) else None

    if event == "SessionStart":
        return item(
            "session.started",
            source=payload.get("source"),
            model=_model(payload.get("model")),
            title=short_text(payload.get("session_title")),
        )
    if event == "SessionEnd":
        return item("session.ended", reason=payload.get("reason"))
    if event == "UserPromptSubmit":
        prompt = payload.get("prompt")
        return item(
            "prompt.submitted",
            length=len(prompt) if isinstance(prompt, str) else None,
            title=short_text(payload.get("session_title")),
        )
    if event == "PreToolUse" and tool:
        return item(
            "tool.started",
            tool=tool,
            tool_use_id=payload.get("tool_use_id"),
            **tool_summary(tool, payload.get("tool_input"), repo_root),
        )
    if event == "PostToolUse" and tool:
        return item(
            "tool.finished",
            tool=tool,
            tool_use_id=payload.get("tool_use_id"),
            duration_ms=_int(payload.get("duration_ms")),
        )
    if event == "PostToolUseFailure" and tool:
        return item(
            "tool.failed",
            tool=tool,
            tool_use_id=payload.get("tool_use_id"),
            interrupted=payload.get("is_interrupt") is True or None,
            duration_ms=_int(payload.get("duration_ms")),
        )
    if event == "PermissionRequest" and tool:
        return item(
            "attention.approval_needed",
            tool=tool,
            kind="permission_request",
            **tool_summary(tool, payload.get("tool_input"), repo_root),
        )
    if event == "Notification":
        kind = payload.get("notification_type")
        if kind in APPROVAL_NOTIFICATIONS:
            return item("attention.approval_needed", kind=kind)
        if kind in INPUT_NOTIFICATIONS:
            return item("attention.input_needed", kind=kind)
        return []
    if event == "Stop":
        return item("turn.completed")
    if event == "StopFailure":
        return item("turn.failed", error=payload.get("error"))
    return []
