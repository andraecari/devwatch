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


def sub_ev(type_, t, sid="s1", **data):
    """subagent.started/finished as Claude Code really sends them: the id in session.agent_id too."""
    e = ev(type_, t, sid=sid, **data)
    e["session"]["agent_id"] = data.get("agent_id")
    return e


def agent_ev(type_, t, agent_id="a1", sid="s1", **data):
    e = ev(type_, t, sid=sid, **data)
    e["session"]["agent_id"] = agent_id
    return e


def test_background_subagent_lifecycle(api):
    api.send(ev("prompt.submitted", 0, title="Build it"),
             ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="List server modules", agent_type="Explore"),
             sub_ev("subagent.started", 2, agent_id="a1", agent_type="Explore"),
             ev("tool.finished", 3, tool="Agent", tool_use_id="tu1", agent_id="a1", background=True),
             ev("turn.completed", 4))
    api.send(agent_ev("tool.started", 5, tool="Read", summary="server/app/main.py"))
    s = api.session()
    assert s["status"] == "active"  # the main turn is over; the helper keeps going
    assert s["activity"] == {"tool": "Agent", "summary": "List server modules"}  # not overwritten by the helper
    [a] = s["subagents"]
    assert (a["agent_id"], a["agent_type"], a["label"], a["status"]) == ("a1", "Explore", "List server modules", "running")
    assert a["activity"] == {"tool": "Read", "summary": "server/app/main.py"}

    api.send(sub_ev("subagent.finished", 9, agent_id="a1", agent_type="Explore"))
    [a] = api.session()["subagents"]
    assert a["status"] == "done"


def test_foreground_subagent_done_when_agent_call_returns(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Run the tests", agent_type="general-purpose"),
             sub_ev("subagent.started", 2, agent_id="a1", agent_type="general-purpose"),
             agent_ev("tool.started", 3, tool="Bash", summary="pytest"))
    assert api.session()["subagents"][0]["status"] == "running"
    assert api.session()["status"] == "working"
    api.send(ev("tool.finished", 9, tool="Agent", tool_use_id="tu1", agent_id="a1"))
    [a] = api.session()["subagents"]
    assert (a["label"], a["status"]) == ("Run the tests", "done")


def test_parallel_subagents_matched_by_type_then_confirmed(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Explore hooks", agent_type="Explore"),
             ev("tool.started", 1, tool="Agent", tool_use_id="tu2", summary="Run tests", agent_type="general-purpose"),
             # they start in the opposite order
             sub_ev("subagent.started", 2, agent_id="b", agent_type="general-purpose"),
             sub_ev("subagent.started", 2, agent_id="a", agent_type="Explore"))
    labels = {a["agent_id"]: a["label"] for a in api.session()["subagents"]}
    assert labels == {"a": "Explore hooks", "b": "Run tests"}


def test_subagent_events_before_launch_are_merged(api):
    # out of order: the helper's own events land before the Agent call that started it
    api.send(agent_ev("tool.started", 3, agent_id="a1", tool="Grep"))
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Find the parser"),
             ev("tool.finished", 4, tool="Agent", tool_use_id="tu1", agent_id="a1", background=True))
    [a] = api.session()["subagents"]
    assert (a["agent_id"], a["label"], a["status"]) == ("a1", "Find the parser", "running")


def test_finished_subagents_clear_when_a_new_one_starts(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="First", agent_type="Explore"),
             ev("tool.started", 1, tool="Agent", tool_use_id="tu2", summary="Sibling", agent_type="Explore"),
             sub_ev("subagent.started", 2, agent_id="a1", agent_type="Explore"),
             sub_ev("subagent.started", 2, agent_id="a2", agent_type="Explore"),
             sub_ev("subagent.finished", 5, agent_id="a1", agent_type="Explore"))
    # same batch: the finished one stays while its sibling runs
    assert {a["label"]: a["status"] for a in api.session()["subagents"]} == {"First": "done", "Sibling": "running"}
    api.send(ev("tool.started", 9, tool="Agent", tool_use_id="tu3", summary="Next job", agent_type="test-runner"),
             sub_ev("subagent.started", 10, agent_id="a3", agent_type="test-runner"))
    assert {a["label"]: a["status"] for a in api.session()["subagents"]} == {"Sibling": "running", "Next job": "running"}


def test_finished_subagents_expire_after_5_minutes(api):
    api.send(sub_ev("subagent.started", -8 * 60, agent_id="old"), sub_ev("subagent.finished", -6 * 60, agent_id="old"))
    assert api.session()["subagents"] == []


def test_failed_launch_leaves_no_subagent(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Run tests", agent_type="test-runner"),
             ev("tool.failed", 2, tool="Agent", tool_use_id="tu1"))
    assert api.session()["subagents"] == []


def test_permission_request_inside_subagent_needs_you(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Clean up"),
             sub_ev("subagent.started", 2, agent_id="a1"),
             agent_ev("attention.approval_needed", 3, kind="permission_request", tool="Bash", summary="rm -rf build"))
    assert api.session()["status"] == "awaiting_approval"


def test_feed_marks_subagent_events(api):
    api.send(ev("tool.started", 1, tool="Agent", tool_use_id="tu1", summary="Look around", agent_type="Explore"),
             sub_ev("subagent.started", 2, agent_id="a1", agent_type="Explore"),
             agent_ev("tool.started", 3, tool="Read", summary="README.md"))
    top = api.state()["events"][0]
    assert (top["agent_id"], top["agent_type"], top["agent_label"]) == ("a1", "Explore", "Look around")


def test_hide_idle_session_until_it_changes(api):
    api.send(ev("session.started", 0, source="startup"))
    sid = api.session()["id"]
    assert api.session()["hidden"] is False
    assert api.client.post(f"/api/v1/sessions/{sid}/hide").status_code == 200
    assert api.session()["hidden"] is True
    api.send(ev("attention.input_needed", 5, kind="idle_prompt"))  # ignored, so it stays hidden
    assert api.session()["hidden"] is True
    api.send(ev("prompt.submitted", 10))
    s = api.session()
    assert (s["status"], s["hidden"]) == ("working", False)


def test_only_idle_sessions_can_be_hidden(api):
    api.send(ev("prompt.submitted", 0))
    sid = api.session()["id"]
    assert api.client.post(f"/api/v1/sessions/{sid}/hide").status_code == 409
    assert api.client.post("/api/v1/sessions/9999/hide").status_code == 404
    assert api.session()["hidden"] is False


def test_unhide(api):
    api.send(ev("session.started", 0, source="startup"))
    sid = api.session()["id"]
    api.client.post(f"/api/v1/sessions/{sid}/hide")
    assert api.client.post(f"/api/v1/sessions/{sid}/unhide").status_code == 200
    assert api.session()["hidden"] is False
