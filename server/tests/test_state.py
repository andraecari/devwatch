import sqlite3
from datetime import datetime, timedelta, timezone

from app.read import prune

from conftest import at, ev


def test_normal_turn(api):
    api.send(ev("session.started", 0, source="startup", model="claude-opus-5-5"))
    s = api.session()
    assert (s["status"], s["status_source"], s["model"]) == ("idle", "confirmed", "claude-opus-5-5")

    api.send(ev("prompt.submitted", 1, length=40, title="Fix login bug"))
    api.send(ev("tool.started", 2, tool="Bash", summary="npm test", description="Run tests"))
    s = api.session()
    assert s["status"] == "working"
    assert s["title"] == "Fix login bug"
    assert s["activity"] == {"tool": "Bash", "summary": "npm test", "description": "Run tests"}

    api.send(ev("tool.finished", 3, tool="Bash"), ev("turn.completed", 4))
    s = api.session()
    assert s["status"] == "active"  # just finished, your turn
    assert s["activity"]["summary"] == "npm test"  # most recent activity is kept


def test_approval_then_continue(api):
    api.send(ev("tool.started", 1, tool="Bash", summary="rm -rf build"))
    api.send(ev("attention.approval_needed", 2, kind="permission_request", tool="Bash", summary="rm -rf build"))
    s = api.session()
    assert s["status"] == "awaiting_approval"
    assert s["attention"] == {"kind": "permission_request", "tool": "Bash", "summary": "rm -rf build"}
    api.send(ev("tool.finished", 9, tool="Bash"))
    s = api.session()
    assert (s["status"], s["attention"]) == ("working", None)


def test_idle_prompt_does_not_need_attention(api):
    api.send(ev("turn.completed", 1), ev("attention.input_needed", 61, kind="idle_prompt"))
    assert api.session()["status"] == "active"


def test_elicitation_needs_input(api):
    api.send(ev("attention.input_needed", 1, kind="elicitation_dialog"))
    assert api.session()["status"] == "awaiting_input"


def test_out_of_order_does_not_regress(api):
    # turn.completed arrives before the tool.finished that happened earlier
    api.send(ev("turn.completed", 10))
    api.send(ev("tool.finished", 9, tool="Bash"))
    s = api.session()
    assert s["status"] == "active"
    assert s["last_event_at"] == at(10).replace("+00:00", "")[:19] + ".000Z"


def test_session_without_start_event(api):
    # sessions already open when hooks were installed never send session.started
    api.send(ev("tool.started", 5, sid="old", tool="Read", summary="README.md"))
    s = api.session("old")
    assert s["status"] == "working"
    assert s["started_at"] == at(5)[:19] + ".000Z"


def test_first_event_without_status_is_inferred(api):
    api.send(ev("attention.input_needed", 5, sid="quiet", kind="idle_prompt"))
    s = api.session("quiet")
    assert (s["status"], s["status_source"]) == ("idle", "inferred")


def test_end_and_resume(api):
    api.send(ev("session.started", 0, source="startup"), ev("session.ended", 5, reason="prompt_input_exit"))
    s = api.session()
    assert (s["status"], s["end_reason"]) == ("ended", "prompt_input_exit")
    assert s["ended_at"]
    api.send(ev("session.started", 100, source="resume"))
    s = api.session()
    assert (s["status"], s["ended_at"], s["end_reason"]) == ("idle", None, None)


def test_active_turns_idle_after_a_while(api):
    api.send(ev("turn.completed", -6 * 60, sid="earlier"), ev("turn.completed", 1, sid="just-now"))
    assert api.session("just-now")["status"] == "active"
    s = api.session("earlier")
    assert (s["status"], s["status_source"]) == ("idle", "confirmed")


def test_new_session_is_idle_not_active(api):
    api.send(ev("session.started", 1, source="startup"))
    assert api.session()["status"] == "idle"


def test_turn_failed(api):
    api.send(ev("turn.failed", 1, error="rate_limit"))
    s = api.session()
    assert (s["status"], s["attention"]) == ("error", {"error": "rate_limit"})


def test_stale_working_session(api):
    # stale after 10 minutes of silence; this one is 15 minutes old
    api.send(ev("tool.started", -15 * 60, tool="Bash"), ev("machine.heartbeat", 1, sid=None, project=None))
    s = api.session()
    assert (s["status"], s["status_source"], s["stale_reason"]) == ("stale", "inferred", "silent")


def test_recent_working_session_not_stale(api):
    now = datetime.now(timezone.utc)
    e = ev("tool.started", 0, tool="Bash")
    e["occurred_at"] = (now - timedelta(minutes=2)).isoformat()
    api.send(e)
    assert api.session()["status"] == "working"


def test_projects_shared_across_machines(api):
    api.register("m_pc0000001", "desktop")
    api.send(ev("turn.completed", 1, sid="mac-s"))
    api.send(ev("turn.completed", 2, sid="pc-s", machine_id="m_pc0000001"), machine_id="m_pc0000001")
    st = api.state()
    assert len(st["projects"]) == 1
    assert {s["machine_id"] for s in st["sessions"]} == {"m_mac000001", "m_pc0000001"}


def test_session_follows_project_key_change(api):
    # e.g. the repo gets its first commit or a remote, so the collector's project key changes
    api.send(ev("prompt.submitted", 1, project="path:m_mac000001:/x/demo"))
    api.send(ev("tool.started", 2, project="github.com/me/demo", tool="Read"))
    st = api.state()
    [s] = st["sessions"]
    assert next(p for p in st["projects"] if p["id"] == s["project_id"])["key"] == "github.com/me/demo"


def test_git_snapshot_keeps_newest(api):
    api.send(ev("git.snapshot", 10, branch="feature", changed_files=3))
    api.send(ev("git.snapshot", 5, branch="main", changed_files=0))  # older, arrives late
    [project] = api.state()["projects"]
    [repo] = project["repos"]
    assert (repo["branch"], repo["changed_files"], repo["machine_id"]) == ("feature", 3, "m_mac000001")


def test_feed_newest_first_without_noise(api):
    api.send(ev("prompt.submitted", 1), ev("tool.started", 2, tool="Read"),
             ev("tool.finished", 3, tool="Read"), ev("git.snapshot", 3, branch="main"),
             ev("turn.completed", 4))
    types = [e["type"] for e in api.state()["events"]]
    assert types == ["turn.completed", "tool.started", "prompt.submitted"]


def test_sessions_on_offline_machine_are_guesses(api, tmp_path):
    api.send(ev("turn.completed", 1))
    assert api.session()["status"] == "active"
    db = sqlite3.connect(tmp_path / "test.db")
    db.execute("UPDATE machines SET last_seen_at = '2020-01-01T00:00:00.000Z'")
    db.commit()
    s = api.session()
    assert (s["status"], s["status_source"], s["stale_reason"]) == ("stale", "inferred", "offline")
    assert api.state()["machines"][0]["online"] is False


def test_long_silent_sessions_are_hidden(api):
    api.send(ev("turn.completed", -13 * 3600, sid="old"), ev("turn.completed", 1, sid="new"))
    assert [s["provider_session_id"] for s in api.state()["sessions"]] == ["new"]


def test_prune_drops_old_events_and_sessions(api, tmp_path):
    api.send(ev("turn.completed", -31 * 86400, sid="ancient"), ev("turn.completed", 1, sid="new"))
    db = sqlite3.connect(tmp_path / "test.db")
    db.execute("UPDATE events SET received_at = '2020-01-01T00:00:00.000Z' WHERE session_id ="
               " (SELECT id FROM sessions WHERE provider_session_id = 'ancient')")
    db.commit()
    db.isolation_level = None
    prune(db, datetime.now(timezone.utc))
    assert db.execute("SELECT provider_session_id FROM sessions").fetchall() == [("new",)]
    assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 1


def test_prune_drops_forgotten_projects(api, tmp_path):
    api.send(ev("git.snapshot", -40 * 86400, project="path:old", branch="main"), ev("turn.completed", 1))
    db = sqlite3.connect(tmp_path / "test.db")
    db.isolation_level = None
    prune(db, datetime.now(timezone.utc))
    assert [r[0] for r in db.execute("SELECT key FROM projects")] == ["github.com/me/demo"]
    assert db.execute("SELECT count(*) FROM repo_states").fetchone()[0] == 0
