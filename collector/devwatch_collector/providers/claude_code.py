"""Claude Code hook payloads -> normalized items.

Only fields named here are ever read. Anything else in the payload (prompt text,
tool_response, last_assistant_message, transcript paths) is ignored.
"""

from __future__ import annotations

import re

from ..redact import short_text, tool_summary

NAME = "claude_code"

AGENT_TOOLS = {"Agent", "Task"}
_AGENT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ID = re.compile(r"[A-Za-z0-9_.:\-]{1,128}")          # session ids, tool_use ids, tool names
_WORD = re.compile(r"[A-Za-z0-9_.\-]{1,40}")           # enum-like values: source, reason, error
_MODEL = re.compile(r"[A-Za-z0-9_.:\[\]\-]{1,64}")
APPROVAL_NOTIFICATIONS = {"permission_prompt"}
INPUT_NOTIFICATIONS = {"idle_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"}


def session_of(payload: dict) -> dict | None:
    sid = _match(_ID, payload.get("session_id"))
    if sid is None:
        return None
    return {"provider_session_id": sid, "agent_id": _agent_id(payload.get("agent_id"))}


def cwd_of(payload: dict) -> str | None:
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd or len(cwd) > 1024:
        return None
    return "".join(ch for ch in cwd if ch.isprintable())


def _model(value) -> str | None:
    if isinstance(value, dict):
        value = value.get("id") or value.get("display_name")
    return _match(_MODEL, value)


def _match(pattern: re.Pattern, value) -> str | None:
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def _agent_id(value) -> str | None:
    return _match(_AGENT_ID, value)


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def convert(payload: dict, repo_root: str | None = None) -> list[dict]:
    event = payload.get("hook_event_name")
    if session_of(payload) is None or not isinstance(event, str):
        return []

    def item(type_: str, **data) -> list[dict]:
        return [{"type": type_, "data": data}]

    tool = _match(_ID, payload.get("tool_name"))
    tool_use_id = _match(_ID, payload.get("tool_use_id"))

    if event == "SessionStart":
        return item(
            "session.started",
            source=_match(_WORD, payload.get("source")),
            model=_model(payload.get("model")),
            title=short_text(payload.get("session_title")),
        )
    if event == "SessionEnd":
        return item("session.ended", reason=_match(_WORD, payload.get("reason")))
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
            tool_use_id=tool_use_id,
            **tool_summary(tool, payload.get("tool_input"), repo_root),
        )
    if event == "PostToolUse" and tool:
        extra = {}
        if tool in AGENT_TOOLS:
            # Links the Agent call (and its description) to the subagent it started.
            response = payload.get("tool_response") if isinstance(payload.get("tool_response"), dict) else {}
            extra = {
                "agent_id": _agent_id(response.get("agentId")),
                "background": response.get("status") == "async_launched" or None,
            }
        return item(
            "tool.finished",
            tool=tool,
            tool_use_id=tool_use_id,
            duration_ms=_int(payload.get("duration_ms")),
            **extra,
        )
    if event == "PostToolUseFailure" and tool:
        return item(
            "tool.failed",
            tool=tool,
            tool_use_id=tool_use_id,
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
    if event == "SubagentStart":
        return item("subagent.started", agent_id=_agent_id(payload.get("agent_id")),
                    agent_type=short_text(payload.get("agent_type"), 40))
    if event == "SubagentStop":
        return item("subagent.finished", agent_id=_agent_id(payload.get("agent_id")),
                    agent_type=short_text(payload.get("agent_type"), 40))
    if event == "Stop":
        return item("turn.completed")
    if event == "StopFailure":
        return item("turn.failed", error=_match(_WORD, payload.get("error")))
    return []
