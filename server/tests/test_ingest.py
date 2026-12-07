from conftest import ENROLL, ev


def test_register_needs_enroll_token(api):
    r = api.client.post("/api/v1/machines/register", json={"machine_id": "m_x123456", "name": "x"},
                        headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_reregister_replaces_token(api):
    old = api.tokens["m_mac000001"]
    new = api.register()
    assert new != old
    r = api.client.post("/api/v1/events", json={"events": []}, headers={"Authorization": "Bearer " + old})
    assert r.status_code == 401


def test_events_need_machine_token(api):
    r = api.client.post("/api/v1/events", json={"events": []})
    assert r.status_code == 401
    r = api.client.post("/api/v1/events", json={"events": []}, headers={"Authorization": "Bearer " + ENROLL})
    assert r.status_code == 401


def test_duplicates_are_skipped(api):
    e = ev("prompt.submitted", length=10)
    assert api.send(e) == {"accepted": 1, "duplicates": 0, "rejected": []}
    assert api.send(e) == {"accepted": 0, "duplicates": 1, "rejected": []}
    assert len(api.state()["events"]) == 1


def test_bad_events_rejected_individually(api):
    good = ev("turn.completed")
    no_session = ev("turn.completed", sid=None)
    wrong_type = dict(ev("turn.completed"), type="tool.exploded")
    extra_key = dict(ev("turn.completed"), secret="x")
    other_machine = ev("turn.completed", machine_id="m_other0001")
    out = api.send(good, no_session, wrong_type, extra_key, other_machine)
    assert out["accepted"] == 1
    assert len(out["rejected"]) == 4
    assert "machine_id" in out["rejected"][-1]["error"]


def test_body_must_have_events_list(api):
    r = api.client.post("/api/v1/events", json=[1, 2],
                        headers={"Authorization": "Bearer " + api.tokens["m_mac000001"]})
    assert r.status_code == 422


def test_machine_last_seen(api):
    api.send(ev("turn.completed"))
    [m] = api.state()["machines"]
    assert m["name"] == "macbook"
    assert m["online"] is True


def test_heartbeat_updates_machine(api):
    api.send(ev("machine.heartbeat", sid=None, project=None, hostname="mac.local",
                os_version="15.1", collector_version="0.1.0"))
    [m] = api.state()["machines"]
    assert (m["hostname"], m["os_version"], m["collector_version"]) == ("mac.local", "15.1", "0.1.0")
