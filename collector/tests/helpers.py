from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

# Fixtures are hook payloads with fake paths. Anything that must never be sent contains "LEAK".
REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "schema" / "fixtures" / "claude_code"
SCHEMA = REPO / "schema" / "event.v1.json"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))


def all_fixtures() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("*.json"))}


def git(cwd, *args) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
         "-c", "init.defaultBranch=main", *args],
        cwd=str(cwd), check=True, capture_output=True, text=True,
    ).stdout


class TempHomeCase(unittest.TestCase):
    """Points DEVWATCH_HOME at a temp dir and gives each test a scratch dir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="devwatch-test-")).resolve()
        self.devwatch_home = self.tmp / "devwatch-home"
        self._old = os.environ.get("DEVWATCH_HOME")
        os.environ["DEVWATCH_HOME"] = str(self.devwatch_home)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("DEVWATCH_HOME", None)
        else:
            os.environ["DEVWATCH_HOME"] = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_repo(self, name="demo", remote=None, commit=True) -> Path:
        repo = self.tmp / name
        repo.mkdir()
        git(repo, "init", "-q")
        if remote:
            git(repo, "remote", "add", "origin", remote)
        if commit:
            (repo / "README.md").write_text("hello\n")
            git(repo, "add", "README.md")
            git(repo, "commit", "-q", "-m", "Initial commit")
        return repo


def check_schema(test: unittest.TestCase, event: dict) -> None:
    """Minimal structural check against schema/event.v1.json (no third-party validator)."""
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    props = schema["properties"]
    test.assertEqual(set(event) - set(props), set(), "unknown top-level keys")
    for key in schema["required"]:
        test.assertIn(key, event)
    test.assertIn(event["type"], props["type"]["enum"])
    test.assertTrue(event["occurred_at"].endswith("Z"))
    for section in ("session", "project"):
        if section in event:
            allowed = set(props[section]["properties"])
            test.assertEqual(set(event[section]) - allowed, set(), section + " has unknown keys")
            for key in props[section]["required"]:
                test.assertTrue(event[section].get(key), section + "." + key)
    if event["type"].split(".")[0] in ("session", "prompt", "tool", "attention", "turn", "subagent"):
        test.assertIn("session", event)
