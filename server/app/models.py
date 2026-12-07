"""Incoming event format. Mirrors schema/event.v1.json."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EventType = Literal[
    "session.started",
    "session.ended",
    "prompt.submitted",
    "tool.started",
    "tool.finished",
    "tool.failed",
    "attention.approval_needed",
    "attention.input_needed",
    "turn.completed",
    "turn.failed",
    "subagent.started",
    "subagent.finished",
    "git.snapshot",
    "machine.heartbeat",
]
SESSION_TYPES = ("session.", "prompt.", "tool.", "attention.", "turn.", "subagent.")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionRef(Strict):
    provider_session_id: str = Field(min_length=1, max_length=128)
    cwd: str | None = Field(default=None, max_length=1024)
    agent_id: str | None = Field(default=None, max_length=128)


class ProjectRef(Strict):
    key: str = Field(min_length=1, max_length=512)
    name: str = Field(min_length=1, max_length=256)
    worktree_path: str | None = Field(default=None, max_length=1024)


class Event(Strict):
    schema_version: Literal[1]
    event_id: UUID
    occurred_at: datetime
    type: EventType
    provider: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=32)
    machine_id: str = Field(min_length=1, max_length=64)
    session: SessionRef | None = None
    project: ProjectRef | None = None
    data: dict = Field(default_factory=dict)

    @field_validator("occurred_at")
    @classmethod
    def needs_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("occurred_at must include a timezone")
        return value

    @model_validator(mode="after")
    def session_required(self) -> Event:
        if self.type.startswith(SESSION_TYPES) and self.session is None:
            raise ValueError(f"{self.type} requires session")
        return self


class Registration(Strict):
    machine_id: str = Field(pattern=r"^m_[A-Za-z0-9]{6,40}$")
    name: str = Field(min_length=1, max_length=64)
    hostname: str | None = Field(default=None, max_length=255)
    os: str | None = Field(default=None, max_length=32)
    os_version: str | None = Field(default=None, max_length=128)
    collector_version: str | None = Field(default=None, max_length=32)


def iso(value: datetime) -> str:
    """Fixed-width UTC string, so string comparison in SQL matches time order."""
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def now_iso() -> str:
    return iso(datetime.now(timezone.utc))
