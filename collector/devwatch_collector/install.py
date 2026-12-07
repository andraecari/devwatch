"""install / update / uninstall.

install registers with the server, then runs update. update copies the collector to
~/.devwatch/collector (the hooks run that copy, so editing the repo can't break live
sessions), points the hooks at it and sets up the minute timer.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import config, machine, paths, transport

SOURCE = Path(__file__).resolve().parent  # the devwatch_collector package being run
MARKER = "devwatch.py"  # how we recognize our own hook entries
ASYNC_EVENTS = [
    "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "PermissionRequest", "Notification", "Stop", "StopFailure", "SubagentStart", "SubagentStop",
]
SYNC_EVENTS = ["SessionEnd"]  # a background process might be killed as Claude Code exits
LAUNCHD_LABEL = "com.devwatch.collector"


def claude_settings_path() -> Path:
    return Path.home() / ".claude" / "settings.json"


def _quote(value: str) -> str:
    return f'"{value}"' if " " in value else value


def runtime_dir() -> Path:
    return paths.home() / "collector"


def launcher() -> Path:
    return runtime_dir() / "devwatch.py"


def copy_runtime() -> None:
    """Swap in a fresh copy of the collector, keeping the window without one tiny."""
    target = runtime_dir()
    fresh, old = target.with_name("collector.new"), target.with_name("collector.old")
    for leftover in (fresh, old):
        shutil.rmtree(leftover, ignore_errors=True)
    shutil.copytree(SOURCE, fresh / "devwatch_collector", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(SOURCE.parent / "devwatch.py", fresh / "devwatch.py")
    if target.exists():
        os.replace(target, old)
    os.replace(fresh, target)
    shutil.rmtree(old, ignore_errors=True)


def hook_command() -> str:
    return f"{_quote(sys.executable)} {_quote(str(launcher()))} hook"


def _is_ours(handler: dict) -> bool:
    return MARKER in handler.get("command", "")


def remove_hooks(settings: dict) -> dict:
    hooks = settings.get("hooks", {})
    for event in list(hooks):
        groups = []
        for group in hooks[event]:
            kept = [h for h in group.get("hooks", []) if not _is_ours(h)]
            if kept:
                groups.append(dict(group, hooks=kept))
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    if not hooks:
        settings.pop("hooks", None)
    return settings


def add_hooks(settings: dict, command: str) -> dict:
    settings = remove_hooks(settings)
    hooks = settings.setdefault("hooks", {})
    for event in ASYNC_EVENTS:
        hooks.setdefault(event, []).append({"hooks": [{"type": "command", "command": command, "async": True}]})
    for event in SYNC_EVENTS:
        hooks.setdefault(event, []).append({"hooks": [{"type": "command", "command": command, "timeout": 5}]})
    return settings


def update_settings(change) -> Path | None:
    """Apply change(settings) to ~/.claude/settings.json after backing it up."""
    path = claude_settings_path()
    settings = {}
    backup = None
    if path.exists():
        settings = json.loads(path.read_text(encoding="utf-8"))
        backup = path.with_name("settings.json.devwatch-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(change(settings), indent=2) + "\n", encoding="utf-8")
    return backup


def hooks_installed() -> bool:
    try:
        settings = json.loads(claude_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return any(_is_ours(h) for groups in settings.get("hooks", {}).values()
               for g in groups for h in g.get("hooks", []))


# --- scheduler (macOS for now) ---

def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / (LAUNCHD_LABEL + ".plist")


def install_scheduler() -> str:
    if sys.platform != "darwin":
        return "not set up on this OS yet (no heartbeat; hooks still work)"
    plist = _plist_path()
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LAUNCHD_LABEL}</string>
  <key>ProgramArguments</key>
  <array><string>{sys.executable}</string><string>{launcher()}</string><string>tick</string></array>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>/dev/null</string>
  <key>StandardErrorPath</key><string>/dev/null</string>
</dict>
</plist>
""")
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", domain, str(plist)], capture_output=True)
    result = subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True, text=True)
    if result.returncode != 0:
        return "launchd failed: " + (result.stderr.strip() or str(result.returncode))
    return f"launchd agent {LAUNCHD_LABEL} (every 60s)"


def uninstall_scheduler() -> None:
    if sys.platform != "darwin":
        return
    plist = _plist_path()
    if plist.exists():
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(plist)], capture_output=True)
        plist.unlink()


def scheduler_installed() -> bool:
    return sys.platform == "darwin" and _plist_path().exists()


# --- commands ---

def install(server_url: str, enroll_token: str, name: str | None) -> None:
    cfg = config.load()
    registration = dict(machine.info(), machine_id=cfg["machine_id"], name=name or machine.default_name())
    result = transport.post(server_url, "/api/v1/machines/register", registration, enroll_token, timeout=10)
    cfg.update(server_url=server_url.rstrip("/"), token=result["token"], name=registration["name"])
    config.save(cfg)
    print("Registered {} as {} with {}".format(registration["name"], cfg["machine_id"], cfg["server_url"]))
    update()


def update() -> None:
    copy_runtime()
    print("Copied the collector to", runtime_dir())
    backup = update_settings(lambda s: add_hooks(s, hook_command()))
    print("Hooks in {}{}".format(claude_settings_path(), f" (backup: {backup})" if backup else ""))
    print("Scheduler:", install_scheduler())
    sent = transport.flush(config.load(), budget=10)
    print(f"Sent {sent} queued event(s). New and already-open Claude Code sessions will report.")


def uninstall() -> None:
    backup = update_settings(remove_hooks) if claude_settings_path().exists() else None
    uninstall_scheduler()
    shutil.rmtree(runtime_dir(), ignore_errors=True)
    print("Removed DevWatch hooks{} and the scheduler. Config and queue are left in {}".format(
        f" (backup: {backup})" if backup else "", paths.home()))
