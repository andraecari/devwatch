"""Turn raw tool input into short, safe summaries.

Over-redacting is fine; leaking is a bug. Add any missed secret to tests/test_redact.py.
"""

from __future__ import annotations

import re
from pathlib import PurePath
from urllib.parse import urlparse

from .paths import tilde

MASK = "***"
MAX_COMMAND = 160
MAX_TEXT = 100

_KNOWN_TOKENS = re.compile(
    r"(?:"
    r"sk-[A-Za-z0-9_\-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|glpat-[A-Za-z0-9_\-]{20,}"
    r"|xox[abprs]-[A-Za-z0-9\-]{10,}"
    r"|A(?:KIA|SIA)[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|AIza[0-9A-Za-z_\-]{30,}"
    r")"
)
_URL_CREDENTIALS = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*://)[^/\s@'\"]+@")
_SECRET_HEADER = re.compile(
    r"(?i)\b((?:proxy-)?authorization|x-api-key|api-key|x-auth-token|cookie|private-token)"
    r"(\s*:\s*)[^'\"\n]*"
)
_SECRET_FLAG = re.compile(
    r"(?i)(--?[A-Za-z0-9_\-]*(?:token|key|secret|passw|pass|pwd|auth|credential|bearer)"
    r"[A-Za-z0-9_\-]*)(=(?:\"[^\"]*\"|'[^']*'|\S*)|\s+(?:\"[^\"]*\"|'[^']*'|(?!-)\S+))"
)
_ENV_ASSIGN = re.compile(
    r"(^|[\s;&|(])((?:export\s+)?[A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|[^\s;&|)]*)"
)
_MYSQL_PASSWORD = re.compile(r"(\s-p)(?!\s)\S+")
_LONG_RANDOM = re.compile(r"[A-Za-z0-9+=_\-]{32,}")

FILE_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}


def redact_command(command: str) -> str:
    """Return a shell command with likely secrets replaced by ***."""
    if not command:
        return ""
    text = command.strip().splitlines()[0] if command.strip() else ""
    heredoc = text.find("<<")
    if heredoc != -1:
        text = text[: heredoc + 2] + " " + MASK

    text = _KNOWN_TOKENS.sub(MASK, text)
    text = _URL_CREDENTIALS.sub(r"\1" + MASK + "@", text)
    text = _SECRET_HEADER.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    text = _SECRET_FLAG.sub(_mask_flag, text)
    text = _ENV_ASSIGN.sub(lambda m: m.group(1) + m.group(2) + "=" + MASK, text)
    if re.search(r"\b(mysql|mariadb|mysqldump)\b", text):
        text = _MYSQL_PASSWORD.sub(r"\1" + MASK, text)
    text = _LONG_RANDOM.sub(_mask_if_random, text)

    if len(text) > MAX_COMMAND:
        text = text[: MAX_COMMAND - 1] + "…"
    return text


def _mask_flag(match: re.Match) -> str:
    flag, rest = match.group(1), match.group(2)
    separator = "=" if rest.startswith("=") else rest[: len(rest) - len(rest.lstrip())]
    return flag + separator + MASK


def _mask_if_random(match: re.Match) -> str:
    word = match.group(0)
    has_digit = any(c.isdigit() for c in word)
    has_alpha = any(c.isalpha() for c in word)
    return MASK if has_digit and has_alpha else word


def short_text(value, limit: int = MAX_TEXT) -> str | None:
    """Model-written labels (e.g. a Bash description). Single line, secrets masked, truncated."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = " ".join(value.split())
    text = _KNOWN_TOKENS.sub(MASK, text)
    text = _URL_CREDENTIALS.sub(r"\1" + MASK + "@", text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def display_path(path: str | None, repo_root: str | None) -> str | None:
    if not path:
        return None
    if repo_root:
        try:
            return PurePath(path).relative_to(repo_root).as_posix()
        except ValueError:
            pass
    return tilde(path)


def tool_summary(tool: str, tool_input, repo_root: str | None) -> dict:
    """Return {"summary": ..., "description": ...} with only allowlisted, sanitized values."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    out: dict = {}
    if tool in FILE_TOOLS:
        out["summary"] = display_path(ti.get("file_path") or ti.get("notebook_path"), repo_root)
    elif tool in SHELL_TOOLS:
        out["summary"] = redact_command(ti.get("command") or "") or None
        out["description"] = short_text(ti.get("description"))
    elif tool == "WebFetch":
        out["summary"] = urlparse(ti.get("url") or "").hostname
    return {k: v for k, v in out.items() if v}
