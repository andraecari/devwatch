"""DevWatch API.

    POST /api/v1/machines/register   enroll token  -> machine token
    POST /api/v1/events              machine token -> store and apply a batch
    GET  /api/v1/state               current machines, projects, sessions, recent events
    GET  /api/v1/stream              the same state as server-sent events, on every change and every 15s
    POST /api/v1/sessions/{id}/hide  take an idle session off the board (back on its next status change)
    POST /api/v1/sessions/{id}/unhide
    GET  /api/v1/session             is a dashboard password needed, and is this browser logged in
    POST /api/v1/login | /logout     dashboard password -> long-lived cookie
    GET  /api/v1/health
Everything else serves the built dashboard (web/dist).
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ValidationError

from . import auth, db, state
from .models import Event, Registration, now_iso
from .read import prune, read_state

MAX_BATCH = 500
MAX_BODY = 2_000_000
PRUNE_EVERY = timedelta(hours=1)
STREAM_EVERY = 15  # seconds; also how often stale/online is re-evaluated on screen
COOKIE = "devwatch"
COOKIE_MAX_AGE = 365 * 24 * 3600


class Login(BaseModel):
    password: str


def create_app(db_path: str | None = None, enroll_token: str | None = None,
               stale_after_minutes: int | None = None, dashboard_password: str | None = None,
               static_dir: str | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("DEVWATCH_DB", "devwatch.db")
    enroll_token = enroll_token if enroll_token is not None else os.environ.get("DEVWATCH_ENROLL_TOKEN", "")
    password = (dashboard_password if dashboard_password is not None
                else os.environ.get("DEVWATCH_DASHBOARD_PASSWORD", ""))
    # The cookie is derived from the password, so changing the password logs everyone out.
    session_value = hmac.new(password.encode(), b"devwatch-dashboard-v1", hashlib.sha256).hexdigest()
    static = Path(static_dir or os.environ.get("DEVWATCH_STATIC", "static"))
    stale_after = timedelta(minutes=stale_after_minutes or int(os.environ.get("DEVWATCH_STALE_MINUTES", "15")))
    active_for = timedelta(minutes=float(os.environ.get("DEVWATCH_ACTIVE_MINUTES", "5")))

    conn = db.connect(db_path)
    db.migrate(conn)
    lock = threading.Lock()  # one shared connection; FastAPI runs sync handlers in threads
    app = FastAPI(title="DevWatch", docs_url=None, redoc_url=None)
    app.state.changed = None  # asyncio.Event, created lazily inside the event loop
    app.state.pruned_at = datetime.min.replace(tzinfo=timezone.utc)

    def notify_changed() -> None:
        if app.state.changed is not None:
            app.state.changed.set()
            app.state.changed = None

    def logged_in(request: Request) -> bool:
        return not password or auth.same(request.cookies.get(COOKIE, ""), session_value)

    def require_viewer(request: Request) -> None:
        if not logged_in(request):
            raise HTTPException(401, "Log in to view the dashboard")

    @app.get("/api/v1/session")
    def session(request: Request):
        return {"password_required": bool(password), "logged_in": logged_in(request)}

    @app.post("/api/v1/login")
    async def login(body: Login, request: Request, response: Response):
        if not password:
            return {"ok": True}
        if not auth.same(body.password, password):
            await asyncio.sleep(1)  # slow down guessing
            raise HTTPException(401, "Wrong password")
        response.set_cookie(COOKIE, session_value, max_age=COOKIE_MAX_AGE, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")
        return {"ok": True}

    @app.post("/api/v1/logout")
    def logout(response: Response):
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/v1/health")
    def health():
        return {"ok": True}

    @app.post("/api/v1/machines/register")
    def register(body: Registration, authorization: str | None = Header(default=None)):
        token = auth.bearer(authorization)
        if not enroll_token:
            raise HTTPException(503, "Registration is disabled: DEVWATCH_ENROLL_TOKEN is not set")
        if not token or not auth.same(token, enroll_token):
            raise HTTPException(401, "Invalid enroll token")
        machine_token = auth.new_token()
        with lock:
            # Re-registering the same machine (e.g. reinstall) replaces its token.
            conn.execute(
                "INSERT INTO machines (id, name, hostname, os, os_version, collector_version,"
                " token_hash, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET name = excluded.name, hostname = excluded.hostname,"
                " os = excluded.os, os_version = excluded.os_version,"
                " collector_version = excluded.collector_version, token_hash = excluded.token_hash",
                (body.machine_id, body.name, body.hostname, body.os, body.os_version,
                 body.collector_version, auth.hash_token(machine_token), now_iso()),
            )
        return {"machine_id": body.machine_id, "token": machine_token}

    @app.post("/api/v1/events")
    async def ingest(request: Request, authorization: str | None = Header(default=None)):
        token = auth.bearer(authorization)
        if not token:
            raise HTTPException(401, "Missing machine token")
        with lock:
            row = conn.execute("SELECT id FROM machines WHERE token_hash = ?",
                               (auth.hash_token(token),)).fetchone()
        if row is None:
            raise HTTPException(401, "Unknown machine token")
        machine_id = row["id"]

        body = await request.body()
        if len(body) > MAX_BODY:
            raise HTTPException(413, "Batch too large")
        try:
            raw = json.loads(body)
            items = raw["events"]
            assert isinstance(items, list)
        except Exception:
            raise HTTPException(422, 'Body must be {"events": [...]}') from None
        if len(items) > MAX_BATCH:
            raise HTTPException(413, f"At most {MAX_BATCH} events per batch")

        accepted = duplicates = 0
        rejected = []
        received_at = now_iso()
        for item in items:
            event_id = item.get("event_id") if isinstance(item, dict) else None
            try:
                event = Event.model_validate(item)
            except ValidationError as exc:
                rejected.append({"event_id": event_id, "error": _short_error(exc)})
                continue
            if event.machine_id != machine_id:
                rejected.append({"event_id": event_id, "error": "machine_id does not match token"})
                continue
            with lock:
                if state.apply(conn, event, received_at):
                    accepted += 1
                else:
                    duplicates += 1
        if accepted:
            notify_changed()
        now = datetime.now(timezone.utc)
        if now - app.state.pruned_at > PRUNE_EVERY:
            app.state.pruned_at = now
            with lock:
                prune(conn, now)
        return {"accepted": accepted, "duplicates": duplicates, "rejected": rejected}

    def snapshot() -> dict:
        with lock:
            return read_state(conn, datetime.now(timezone.utc), stale_after, active_for)

    @app.get("/api/v1/state")
    def current_state(request: Request):
        require_viewer(request)
        return snapshot()

    @app.post("/api/v1/sessions/{session_id}/hide")
    def hide(session_id: int, request: Request):
        """Take an idle session off the board. It comes back on its next status change."""
        require_viewer(request)
        s = next((s for s in snapshot()["sessions"] if s["id"] == session_id), None)
        if s is None:
            raise HTTPException(404, "No such session")
        if s["status"] != "idle":
            raise HTTPException(409, "Only idle sessions can be hidden")
        with lock:
            conn.execute("UPDATE sessions SET hidden_at = ? WHERE id = ?", (now_iso(), session_id))
        notify_changed()
        return {"ok": True}

    @app.post("/api/v1/sessions/{session_id}/unhide")
    def unhide(session_id: int, request: Request):
        require_viewer(request)
        with lock:
            conn.execute("UPDATE sessions SET hidden_at = NULL WHERE id = ?", (session_id,))
        notify_changed()
        return {"ok": True}

    @app.get("/api/v1/stream")
    async def stream(request: Request):
        require_viewer(request)

        async def events():
            while not await request.is_disconnected():
                yield "data: {}\n\n".format(json.dumps(snapshot(), separators=(",", ":")))
                if app.state.changed is None:
                    app.state.changed = asyncio.Event()
                try:
                    await asyncio.wait_for(app.state.changed.wait(), STREAM_EVERY)
                    await asyncio.sleep(0.3)  # let a burst of hook events land together
                except asyncio.TimeoutError:
                    pass

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    if (static / "index.html").exists():
        root = static.resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def dashboard(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            file = (root / path).resolve()
            if path and file.is_file() and root in file.parents:
                return FileResponse(file)
            return FileResponse(root / "index.html")

    return app


def _short_error(exc: ValidationError) -> str:
    first = exc.errors()[0]
    where = ".".join(str(p) for p in first.get("loc", ()))
    return "{}: {}".format(where, first.get("msg")) if where else str(first.get("msg"))
