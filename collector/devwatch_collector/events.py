"""Build normalized v1 event envelopes (format: schema/event.v1.json)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

SCHEMA_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def envelope(
    type_: str,
    provider: str,
    machine_id: str,
    occurred_at: str,
    data: dict | None = None,
    session: dict | None = None,
    project: dict | None = None,
) -> dict:
    event = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(uuid.uuid4()),
        "occurred_at": occurred_at,
        "type": type_,
        "provider": provider,
        "machine_id": machine_id,
        "data": {k: v for k, v in (data or {}).items() if v is not None},
    }
    if session:
        event["session"] = session
    if project:
        event["project"] = project
    return event
