"""M1 test run: append each raw Claude Code hook payload to a local JSONL file.

Called by Claude Code as a command hook. Prints nothing and always exits 0.
Output: ~/.devwatch/capture/hooks-YYYY-MM-DD.jsonl (stays on this machine).
"""

import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

MAX_STRING = 500  # long strings (prompts, tool output) are cut to keep the file small


def _truncate(value):
    if isinstance(value, str) and len(value) > MAX_STRING:
        return value[:MAX_STRING] + f"...[{len(value)} chars]"
    if isinstance(value, dict):
        return {k: _truncate(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_truncate(v) for v in value]
    return value


def main():
    started = time.perf_counter()
    now = datetime.now(timezone.utc)
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {"_unparsed": raw[:MAX_STRING]}

    record = {
        "captured_at": now.isoformat(),
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "platform": platform.system(),
        "python": platform.python_version(),
        "claude_project_dir": os.environ.get("CLAUDE_PROJECT_DIR"),
        "payload": _truncate(payload),
    }

    out_dir = Path.home() / ".devwatch" / "capture"
    out_dir.mkdir(parents=True, exist_ok=True)
    record["script_ms"] = round((time.perf_counter() - started) * 1000, 1)
    out_file = out_dir / "hooks-{}.jsonl".format(now.strftime("%Y-%m-%d"))
    with open(out_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # never disturb the Claude session
        pass
    sys.exit(0)
