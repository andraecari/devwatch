from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ENROLL = "test-enroll-token"
T0 = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(microsecond=0)


def at(seconds: float) -> str:
    return (T0 + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


class Api:
    def __init__(self, client: TestClient):
        self.client = client
        self.tokens: dict[str, str] = {}

    def register(self, machine_id="m_mac000001", name="macbook"):
        r = self.client.post("/api/v1/machines/register",
                             json={"machine_id": machine_id, "name": name, "os": "Darwin"},
                             headers={"Authorization": "Bearer " + ENROLL})
        assert r.status_code == 200, r.text
        self.tokens[machine_id] = r.json()["token"]
        return r.json()["token"]

    def send(self, *events, machine_id="m_mac000001"):
        r = self.client.post("/api/v1/events", json={"events": list(events)},
                             headers={"Authorization": "Bearer " + self.tokens[machine_id]})
        assert r.status_code == 200, r.text
        return r.json()

    def state(self):
        return self.client.get("/api/v1/state").json()

    def session(self, sid="s1"):
        return next(s for s in self.state()["sessions"] if s["provider_session_id"] == sid)


def ev(type_, t=0, sid="s1", machine_id="m_mac000001", project="github.com/me/demo", **data):
    e = {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "occurred_at": at(t),
        "type": type_,
        "provider": "devwatch" if type_ in ("git.snapshot", "machine.heartbeat") else "claude_code",
        "machine_id": machine_id,
        "data": data,
    }
    if sid and not type_.startswith(("git.", "machine.")):
        e["session"] = {"provider_session_id": sid, "cwd": "~/Projects/demo", "agent_id": None}
    if project:
        e["project"] = {"key": project, "name": project.rsplit("/", 1)[-1], "worktree_path": None}
    return e


@pytest.fixture
def api(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"), enroll_token=ENROLL, stale_after_minutes=10)
    with TestClient(app) as client:
        a = Api(client)
        a.register()
        yield a
