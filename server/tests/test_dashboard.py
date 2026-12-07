import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>dashboard</html>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    app = create_app(db_path=str(tmp_path / "t.db"), enroll_token="e", dashboard_password="hunter2",
                     static_dir=str(static))
    with TestClient(app) as c:
        yield c


def test_state_needs_login(client):
    assert client.get("/api/v1/state").status_code == 401
    assert client.get("/api/v1/stream").status_code == 401
    assert client.get("/api/v1/session").json() == {"password_required": True, "logged_in": False}


def test_wrong_password(client):
    assert client.post("/api/v1/login", json={"password": "nope"}).status_code == 401
    assert client.get("/api/v1/state").status_code == 401


def test_login_and_logout(client):
    r = client.post("/api/v1/login", json={"password": "hunter2"})
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower()
    assert "secure" not in r.headers["set-cookie"].lower()  # plain http on a home network
    assert client.get("/api/v1/state").status_code == 200
    assert client.get("/api/v1/session").json()["logged_in"] is True
    client.post("/api/v1/logout")
    assert client.get("/api/v1/state").status_code == 401


def test_cookie_is_secure_over_https(tmp_path):
    app = create_app(db_path=str(tmp_path / "t.db"), enroll_token="e", dashboard_password="pw")
    with TestClient(app, base_url="https://devwatch.example") as c:
        r = c.post("/api/v1/login", json={"password": "pw"})
        assert "secure" in r.headers["set-cookie"].lower()


def test_collector_endpoints_unaffected(client):
    r = client.post("/api/v1/machines/register", json={"machine_id": "m_abc123", "name": "x"},
                    headers={"Authorization": "Bearer e"})
    assert r.status_code == 200


def test_serves_dashboard(client):
    assert client.get("/").text == "<html>dashboard</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/some/route").text == "<html>dashboard</html>"  # SPA fallback
    assert client.get("/../../etc/passwd").text == "<html>dashboard</html>"
    assert client.get("/api/v1/nope").status_code == 404


def test_no_password_means_open(tmp_path):
    app = create_app(db_path=str(tmp_path / "t.db"), enroll_token="e", dashboard_password="")
    with TestClient(app) as c:
        assert c.get("/api/v1/state").status_code == 200


def test_hide_needs_login(client):
    assert client.post("/api/v1/sessions/1/hide").status_code == 401
    assert client.post("/api/v1/sessions/1/unhide").status_code == 401
