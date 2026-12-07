"""Command line.

    hook       read a Claude Code hook payload from stdin, queue and send (prints nothing, exits 0)
    tick       heartbeat, git refresh and send; run every minute by the scheduler
    install    --server URL [--name NAME]; enroll token from --enroll-token or DEVWATCH_ENROLL_TOKEN
    update     re-copy the collector after changing it (no re-registration)
    uninstall  remove hooks and the scheduler
    status     show config, queue, server reachability
    queue      show queued events
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import log, spool


def cmd_hook() -> None:
    """Never prints and never fails: Claude adds hook stdout to its context."""
    try:
        raw = sys.stdin.read()
        from . import config, hook, transport

        hook.handle(json.loads(raw))
        transport.flush(config.load(), budget=2.0)
    except Exception as exc:
        log.error("hook failed", exc)
    sys.exit(0)


def cmd_tick() -> None:
    try:
        from . import tick

        tick.run()
    except Exception as exc:
        log.error("tick failed", exc)


def cmd_status() -> None:
    from . import config, install, paths

    cfg = config.load()
    print("machine     {} ({})".format(cfg.get("name") or "-", cfg["machine_id"]))
    print("server      {}".format(cfg.get("server_url") or "not registered"))
    print("hooks       {}".format("installed, running " + str(install.launcher()) if install.hooks_installed() else "not installed"))
    print("scheduler   {}".format("installed" if install.scheduler_installed() else "not installed"))
    print(f"queue       {len(spool.pending())} event(s)")
    if cfg.get("server_url"):
        try:
            import urllib.request

            with urllib.request.urlopen(cfg["server_url"] + "/api/v1/health", timeout=3) as r:
                print(f"reachable   yes ({r.status})")
        except Exception as exc:
            print(f"reachable   no ({exc})")
    try:
        lines = paths.log_file().read_text(encoding="utf-8").strip().splitlines()
        errors = [l for l in lines if l[:4].isdigit()]
        if errors:
            print(f"last error  {errors[-1][:160]}")
    except OSError:
        pass


def cmd_queue(limit: int) -> None:
    files = spool.pending()
    print(f"{len(files)} queued event(s)")
    for _, event in spool.read(files[-limit:]):
        session = (event.get("session") or {}).get("provider_session_id", "")[:8]
        project = (event.get("project") or {}).get("name", "")
        print("  {}  {:<26} {:<16} {:<8} {}".format(
            event["occurred_at"][11:23], event["type"], project, session,
            json.dumps(event.get("data", {}), ensure_ascii=False)[:120],
        ))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="devwatch")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hook")
    sub.add_parser("tick")
    i = sub.add_parser("install")
    i.add_argument("--server", required=True, help="e.g. http://homelab:8420")
    i.add_argument("--enroll-token", default=os.environ.get("DEVWATCH_ENROLL_TOKEN"))
    i.add_argument("--name", help="display name for this machine (default: short hostname)")
    sub.add_parser("update")
    sub.add_parser("uninstall")
    sub.add_parser("status")
    q = sub.add_parser("queue")
    q.add_argument("-n", type=int, default=20, help="how many recent events to show")
    args = parser.parse_args(argv)

    if args.command == "hook":
        cmd_hook()
    elif args.command == "tick":
        cmd_tick()
    elif args.command == "install":
        if not args.enroll_token:
            parser.error("--enroll-token or DEVWATCH_ENROLL_TOKEN is required")
        from . import install, transport

        try:
            install.install(args.server, args.enroll_token, args.name)
        except transport.SendError as exc:
            sys.exit(f"Registration failed: {exc}")
    elif args.command == "update":
        from . import config, install

        if not config.load().get("token"):
            sys.exit("Not registered yet. Run install first.")
        install.update()
    elif args.command == "uninstall":
        from . import install

        install.uninstall()
    elif args.command == "status":
        cmd_status()
    elif args.command == "queue":
        cmd_queue(args.n)
