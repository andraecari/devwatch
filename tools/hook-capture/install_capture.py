"""Add or remove the M1 capture hooks in ~/.claude/settings.json.

    python3 install_capture.py            # add hooks (backs up settings first)
    python3 install_capture.py --remove   # remove only the capture hooks
    python3 install_capture.py --dry-run  # print the resulting settings, change nothing

Other hooks in settings.json are left untouched.
"""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

SETTINGS = Path.home() / ".claude" / "settings.json"
SCRIPT = Path(__file__).resolve().parent / "capture.py"
MARKER = "hook-capture"

ASYNC_EVENTS = [
    "SessionStart",
    "UserPromptSubmit",
    "PreToolUse",
    "PostToolUse",
    "PostToolUseFailure",
    "PermissionRequest",
    "PermissionDenied",
    "Notification",
    "Stop",
    "StopFailure",
    "SubagentStart",
    "SubagentStop",
    "CwdChanged",
    "PreCompact",
    "PostCompact",
]
SYNC_EVENTS = ["SessionEnd"]  # may be killed on exit if async; runs fast either way


def _quote(path):
    s = str(path)
    return f'"{s}"' if " " in s else s


def _command():
    return f"{_quote(sys.executable)} {_quote(SCRIPT)}"


def _is_ours(handler):
    cmd = handler.get("command", "")
    return MARKER in cmd and "capture.py" in cmd


def remove_hooks(settings):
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


def add_hooks(settings):
    settings = remove_hooks(settings)  # makes re-running safe
    hooks = settings.setdefault("hooks", {})
    cmd = _command()
    for event in ASYNC_EVENTS:
        hooks.setdefault(event, []).append(
            {"hooks": [{"type": "command", "command": cmd, "async": True}]}
        )
    for event in SYNC_EVENTS:
        hooks.setdefault(event, []).append(
            {"hooks": [{"type": "command", "command": cmd, "timeout": 5}]}
        )
    return settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    settings = {}
    if SETTINGS.exists():
        try:
            settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except ValueError as e:
            sys.exit(f"Could not parse {SETTINGS}: {e}. Nothing changed.")

    settings = remove_hooks(settings) if args.remove else add_hooks(settings)
    text = json.dumps(settings, indent=2) + "\n"

    if args.dry_run:
        print(text)
        return

    if SETTINGS.exists():
        backup = SETTINGS.with_name(
            "settings.json.devwatch-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        )
        shutil.copy2(SETTINGS, backup)
        print("Backed up settings to", backup)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(text, encoding="utf-8")
    print("Removed capture hooks." if args.remove else "Installed capture hooks:", _command())
    if not args.remove:
        print("Start a new Claude Code session to pick them up.")


if __name__ == "__main__":
    main()
