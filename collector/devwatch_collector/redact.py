"""Turn raw tool input into short, safe summaries.

Over-redacting is fine; leaking is a bug. Add any missed secret to tests/test_redact.py.
"""

from __future__ import annotations

import re
import unicodedata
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
    r"(\s*:\s*)(\"[^\"]*\"?|'[^']*'?|[^'\"\n]*)"
)
_BEARER = re.compile(r"(?i)\b(bearer|basic)(\s+)[A-Za-z0-9._~+/=\-]{6,}")
_SECRET_FLAG = re.compile(
    r"(?i)(--?[A-Za-z0-9_\-]*(?:token|key|secret|passw|pass|pwd|auth|credential|bearer)"
    r"[A-Za-z0-9_\-]*)(=(?:\"[^\"]*\"|'[^']*'|\S*)|\s+(?:\"[^\"]*\"|'[^']*'|(?!-)\S+))"
)
# key=value / key: value / "key": "value" where the key name says it's a secret
_SECRET_KV = re.compile(
    r"(?i)([\"']?\b[A-Za-z0-9_\-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)"
    r"[A-Za-z0-9_\-]*[\"']?)(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&}\"']+)"
)
_ENV_ASSIGN = re.compile(
    r"(^|[\s;|(`\"',=])((?:export\s+)?[A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|[^\s;&|)`\"',]*)"
)
_USER_PASS = re.compile(r"((?:^|\s)(?:-u|--user)(?:\s+|=)[\"']?[^\s:\"']+:)(\S+)")  # curl -u user:pass
_PASSWORD_P_TOOLS = re.compile(r"\b(mysql|mariadb|mysqldump|sshpass)\b")
_DASH_P = re.compile(r"(\s-p)(\s*)(?!-)\S+")
_LONG_RANDOM = re.compile(r"[A-Za-z0-9+/=_\-]{32,}")

FILE_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}


def _visible(text: str) -> str:
    """Drop control and invisible formatting characters (NUL, zero-width, right-to-left override, ...)."""
    return "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf") or c in "\t\n")


def _mask_secrets(text: str) -> str:
    """Every masking rule, shared by commands and model-written labels."""
    text = _KNOWN_TOKENS.sub(MASK, text)
    text = _URL_CREDENTIALS.sub(r"\1" + MASK + "@", text)
    text = _SECRET_HEADER.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    text = _BEARER.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    text = _USER_PASS.sub(r"\1" + MASK, text)
    text = _SECRET_FLAG.sub(_mask_flag, text)
    text = _SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    text = _ENV_ASSIGN.sub(lambda m: m.group(1) + m.group(2) + "=" + MASK, text)
    if _PASSWORD_P_TOOLS.search(text):
        text = _DASH_P.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    return _LONG_RANDOM.sub(_mask_if_random, text)


def redact_command(command: str) -> str:
    """Return a shell command with likely secrets replaced by ***."""
    if not command:
        return ""
    command = _visible(command)
    text = command.strip().splitlines()[0] if command.strip() else ""
    heredoc = text.find("<<")
    if heredoc != -1:
        text = text[: heredoc + 2] + " " + MASK
    text = _mask_secrets(text)
    if len(text) > MAX_COMMAND:
        text = text[: MAX_COMMAND - 1] + "…"
    return text


def _mask_flag(match: re.Match) -> str:
    flag, rest = match.group(1), match.group(2)
    separator = "=" if rest.startswith("=") else rest[: len(rest) - len(rest.lstrip())]
    return flag + separator + MASK


def _mask_if_random(match: re.Match) -> str:
    word = match.group(0)
    if word.startswith(("/", "~/", "./")):  # a file path, not a secret
        return word
    has_digit = any(c.isdigit() for c in word)
    has_alpha = any(c.isalpha() for c in word)
    if "/" in word:  # base64 secrets can contain "/"; paths rarely mix upper, lower and digits
        mixed = any(c.isupper() for c in word) and any(c.islower() for c in word)
        return MASK if has_digit and mixed else word
    return MASK if has_digit and has_alpha else word


def short_text(value, limit: int = MAX_TEXT) -> str | None:
    """Model-written labels (e.g. a Bash description). Single line, secrets masked, truncated."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = " ".join(_visible(value).split())
    # same masking as commands: these labels are written by the model and can quote anything
    text = _mask_secrets(text)
    if not text:
        return None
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
    elif tool in ("Agent", "Task"):
        # Claude's short description of the subagent's job; never the prompt it was given.
        out["summary"] = short_text(ti.get("description"))
        out["agent_type"] = short_text(ti.get("subagent_type"), 40)
    return {k: v for k, v in out.items() if v}
