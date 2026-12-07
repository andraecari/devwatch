"""Summarize captured hook events: counts, script timing, and a per-session timeline.

    python3 summarize.py                 # all capture files
    python3 summarize.py --session abc   # one session (prefix match)
    python3 summarize.py --no-timeline   # counts only
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

CAPTURE_DIR = Path.home() / ".devwatch" / "capture"


def detail(p):
    event = p.get("hook_event_name", "?")
    if event in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "PermissionDenied"):
        extra = p.get("tool_name", "")
        if p.get("is_interrupt"):
            extra += " (interrupt)"
        return extra
    if event == "Notification":
        return "{} | {}".format(p.get("notification_type"), p.get("message", ""))[:100]
    if event == "SessionStart":
        return "source={} model={}".format(p.get("source"), p.get("model"))
    if event == "SessionEnd":
        return "reason={}".format(p.get("reason"))
    if event == "StopFailure":
        return "error={}".format(p.get("error"))
    if event == "UserPromptSubmit":
        return "prompt_len={}".format(len(p.get("prompt") or ""))
    if event in ("SubagentStart", "SubagentStop"):
        return "agent_type={}".format(p.get("agent_type"))
    return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session")
    parser.add_argument("--no-timeline", action="store_true")
    args = parser.parse_args()

    records = []
    for f in sorted(CAPTURE_DIR.glob("hooks-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    if not records:
        print("No captures in", CAPTURE_DIR)
        return

    records.sort(key=lambda r: r["captured_at"])
    counts = Counter(r["payload"].get("hook_event_name", "?") for r in records)
    times = [r.get("script_ms", 0) for r in records]
    print("{} events, {} sessions".format(
        len(records), len({r["payload"].get("session_id") for r in records})))
    print(f"script time: max {max(times):.1f} ms, avg {sum(times) / len(times):.1f} ms")
    for name, n in counts.most_common():
        print(f"  {name:<22} {n}")

    if args.no_timeline:
        return
    by_session = defaultdict(list)
    for r in records:
        by_session[r["payload"].get("session_id", "?")].append(r)
    for sid, items in by_session.items():
        if args.session and not str(sid).startswith(args.session):
            continue
        p0 = items[0]["payload"]
        print("\n== session {}  cwd={}  ({})".format(sid, p0.get("cwd"), items[0]["platform"]))
        for r in items:
            p = r["payload"]
            agent = " [agent {}]".format(p["agent_id"][:8]) if p.get("agent_id") else ""
            print("  {}  {:<20} {}{}".format(
                r["captured_at"][11:23], str(p.get("hook_event_name", "?")), detail(p), agent))


if __name__ == "__main__":
    main()
