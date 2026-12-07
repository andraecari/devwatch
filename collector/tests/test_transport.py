import contextlib
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from devwatch_collector import config, hook, install, spool, tick, transport

from helpers import TempHomeCase, fixture


class FakeServer:
    """Minimal stand-in for the DevWatch API."""

    def __init__(self, status=200, token="dw_machine"):
        self.status, self.token, self.received = status, token, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/v1/machines/register":
                    reply = {"machine_id": body["machine_id"], "token": outer.token}
                    status = 200 if self.headers.get("Authorization") == "Bearer enroll" else 401
                else:
                    outer.received.extend(body["events"])
                    status = outer.status
                    reply = {"accepted": len(body["events"]), "duplicates": 0, "rejected": []}
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TransportTest(TempHomeCase):
    def setUp(self):
        super().setUp()
        self.server = FakeServer()
        self.addCleanup(self.server.close)

    def registered(self, url=None):
        cfg = config.load()
        cfg.update(server_url=url or self.server.url, token="dw_machine")
        config.save(cfg)
        return cfg

    def queue_some(self, n=3):
        repo = self.make_repo()
        for _ in range(n):
            p = fixture("notification_idle")
            p["cwd"] = str(repo)
            hook.handle(p)

    def test_flush_sends_and_empties_queue(self):
        self.queue_some(3)
        self.assertEqual(transport.flush(self.registered()), 3)
        self.assertEqual(spool.pending(), [])
        self.assertEqual(len(self.server.received), 3)

    def test_server_down_keeps_queue(self):
        self.queue_some(2)
        cfg = self.registered(url="http://127.0.0.1:9")  # nothing listens on port 9
        self.assertEqual(transport.flush(cfg, budget=1), 0)
        self.assertEqual(len(spool.pending()), 2)
        self.assertIn("unreachable", (self.devwatch_home / "collector.log").read_text())

    def test_auth_error_keeps_queue(self):
        self.server.status = 401
        self.queue_some(1)
        self.assertEqual(transport.flush(self.registered()), 0)
        self.assertEqual(len(spool.pending()), 1)

    def test_unregistered_does_nothing(self):
        self.queue_some(1)
        self.assertEqual(transport.flush(config.load()), 0)
        self.assertEqual(self.server.received, [])

    def test_busy_lock_skips(self):
        self.queue_some(1)
        (self.devwatch_home / "send.lock").touch()
        self.assertEqual(transport.flush(self.registered()), 0)
        os.utime(self.devwatch_home / "send.lock", (0, 0))  # stale lock is taken over
        self.assertEqual(transport.flush(self.registered()), 1)

    def test_tick_sends_heartbeat_and_git(self):
        self.queue_some(1)
        self.server.received.clear()
        self.registered()
        spool.remove(spool.pending())
        tick.run()
        types = sorted(e["type"] for e in self.server.received)
        self.assertEqual(types, ["git.snapshot", "machine.heartbeat"])
        hb = next(e for e in self.server.received if e["type"] == "machine.heartbeat")
        self.assertIn("os_version", hb["data"])


class InstallTest(TempHomeCase):
    def setUp(self):
        super().setUp()
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.tmp)  # ~/.claude/settings.json goes to the temp dir
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self._home))
        self.settings = Path(self.tmp) / ".claude" / "settings.json"
        self.settings.parent.mkdir()
        self.settings.write_text(json.dumps({
            "theme": "dark",
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]},
        }))
        # never touch the real launchd in tests
        for name, fake in (("install_scheduler", lambda: "skipped"), ("uninstall_scheduler", lambda: None)):
            original = getattr(install, name)
            setattr(install, name, fake)
            self.addCleanup(setattr, install, name, original)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def test_install_registers_and_adds_hooks(self):
        install.install(self.server.url, "enroll", "testbox")
        cfg = config.load()
        self.assertEqual((cfg["token"], cfg["name"]), ("dw_machine", "testbox"))
        settings = json.loads(self.settings.read_text())
        self.assertEqual(settings["theme"], "dark")
        self.assertEqual(len(settings["hooks"]["Stop"]), 2)  # mine + theirs
        self.assertTrue(settings["hooks"]["Stop"][1]["hooks"][0]["async"])
        self.assertEqual(settings["hooks"]["SessionEnd"][0]["hooks"][0]["timeout"], 5)
        self.assertTrue(install.hooks_installed())
        # hooks run a copy in ~/.devwatch, not the repo
        command = settings["hooks"]["Stop"][1]["hooks"][0]["command"]
        self.assertIn(str(self.devwatch_home / "collector" / "devwatch.py"), command)
        self.assertTrue((self.devwatch_home / "collector" / "devwatch_collector" / "hook.py").exists())

    def test_reinstall_does_not_duplicate(self):
        install.install(self.server.url, "enroll", "testbox")
        install.install(self.server.url, "enroll", "testbox")
        settings = json.loads(self.settings.read_text())
        self.assertEqual(len(settings["hooks"]["Stop"]), 2)

    def test_bad_enroll_token(self):
        with self.assertRaises(transport.SendError):
            install.install(self.server.url, "wrong", "testbox")
        self.assertFalse(install.hooks_installed())

    def test_uninstall_restores_other_hooks(self):
        original = json.loads(self.settings.read_text())
        install.install(self.server.url, "enroll", "testbox")
        install.uninstall()
        self.assertEqual(json.loads(self.settings.read_text()), original)
        self.assertFalse((self.devwatch_home / "collector").exists())

    def test_installed_copy_runs(self):
        install.install(self.server.url, "enroll", "testbox")
        install.update()  # swapping in a fresh copy over an existing one
        import subprocess, sys
        p = fixture("notification_idle")
        p["cwd"] = str(self.tmp)
        result = subprocess.run([sys.executable, str(install.launcher()), "hook"], input=json.dumps(p),
                                capture_output=True, text=True, timeout=30,
                                env=dict(os.environ, DEVWATCH_HOME=str(self.devwatch_home)))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(len(self.server.received), 1)
