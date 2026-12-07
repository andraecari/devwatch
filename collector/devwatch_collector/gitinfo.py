"""Project identity and git status, read with the git CLI. Every call has a short timeout."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

TIMEOUT = 2.0
MAX_SUBJECT = 120


def run_git(args: list[str], cwd: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def normalize_remote(url: str) -> str | None:
    """github.com/owner/repo from any common remote URL form, without credentials."""
    url = url.strip()
    if not url:
        return None
    scp = re.match(r"^(?:[^@/]+@)?([^:/]+):(?!//)(.+)$", url)  # git@github.com:owner/repo.git
    if scp and "://" not in url:
        host, path = scp.group(1), scp.group(2)
    else:
        m = re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)$", url)
        if not m:
            return None  # local path remote; can't be matched across machines
        host, path = m.group(1), m.group(2)
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    if not path:
        return None
    return f"{host.lower()}/{path}"


def identify(cwd: str, machine_id: str) -> dict:
    """Return {key, name, root, worktree_path, is_worktree} for a working directory."""
    out = run_git(["rev-parse", "--show-toplevel", "--git-dir", "--git-common-dir"], cwd)
    lines = out.splitlines() if out else []
    if len(lines) < 3:
        return {
            "key": f"path:{machine_id}:{cwd}",
            "name": Path(cwd).name or cwd,
            "root": None,
            "worktree_path": None,
            "is_worktree": False,
        }

    root = os.path.normpath(lines[0])
    git_dir = os.path.normpath(os.path.join(cwd, lines[1]))
    common_dir = os.path.normpath(os.path.join(cwd, lines[2]))
    is_worktree = os.path.normcase(git_dir) != os.path.normcase(common_dir)
    # For a worktree, the main repo is the parent of the common .git dir.
    main_root = os.path.dirname(common_dir) if is_worktree else root

    remote = run_git(["config", "--get", "remote.origin.url"], cwd)
    key = normalize_remote(remote) if remote else None
    if key:
        name = key.rsplit("/", 1)[-1]
    else:
        roots = run_git(["rev-list", "--max-parents=0", "HEAD"], cwd)
        first = sorted(roots.split())[0] if roots and roots.split() else None
        key = "git-root:" + first if first else f"path:{machine_id}:{main_root}"
        name = Path(main_root).name

    return {
        "key": key,
        "name": name,
        "root": root,
        "worktree_path": root if is_worktree else None,
        "is_worktree": is_worktree,
    }


def snapshot(root: str) -> dict | None:
    """Branch, change counts and last commit for a repo or worktree root."""
    status = run_git(["status", "--porcelain=v2", "--branch", "--untracked-files=all"], root)
    if status is None:
        return None

    data = {
        "branch": None,
        "detached": False,
        "ahead": None,
        "behind": None,
        "staged": 0,
        "unstaged": 0,
        "untracked": 0,
        "changed_files": 0,
        "last_commit": None,
    }
    for line in status.splitlines():
        if line.startswith("# branch.head "):
            head = line[len("# branch.head "):]
            data["detached"] = head == "(detached)"
            data["branch"] = None if data["detached"] else head
        elif line.startswith("# branch.ab "):
            m = re.match(r"# branch\.ab \+(\d+) -(\d+)", line)
            if m:
                data["ahead"], data["behind"] = int(m.group(1)), int(m.group(2))
        elif line[:2] in ("1 ", "2 "):
            xy = line[2:4]
            data["changed_files"] += 1
            if xy[0] != ".":
                data["staged"] += 1
            if xy[1] != ".":
                data["unstaged"] += 1
        elif line.startswith("u "):  # merge conflict
            data["changed_files"] += 1
            data["unstaged"] += 1
        elif line.startswith("? "):
            data["changed_files"] += 1
            data["untracked"] += 1

    log = run_git(["log", "-1", "--format=%H%x00%s%x00%cI"], root)
    if log and log.count("\x00") >= 2:
        sha, subject, at = log.rstrip("\n").split("\x00", 2)
        if len(subject) > MAX_SUBJECT:
            subject = subject[: MAX_SUBJECT - 1] + "…"
        data["last_commit"] = {"sha": sha, "subject": subject, "at": at}
    return data
