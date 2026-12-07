import unittest

# Fake secrets, assembled at runtime so secret scanners don't flag this file.
def fake(*parts):
    return "".join(parts)


from devwatch_collector.redact import display_path, redact_command, short_text, tool_summary

# Each command contains a secret that must not survive redaction.
SECRET_COMMANDS = [
    (fake("GITHUB_TOKEN=gh", "p_abcdefghijklmnopqrstuvwxyz0123 gh pr list"), "ghp_abcdef"),
    (fake("export OPENAI_API_KEY=s", "k-proj-abc123def456ghi789jkl"), "proj-abc123"),
    ("export DB_PASSWORD='correct horse battery'", "correct horse"),
    ('API_KEY="hunter2" ./run.sh', "hunter2"),
    (fake("curl -H 'Authoriz", "ation: Bearer abc.def.ghi' https://api.example.com"), "abc.def.ghi"),
    (fake('curl -H "X-Api', '-Key: 9f8e7d6c5b4a" https://api.example.com'), "9f8e7d6c5b4a"),
    ("curl https://admin:s3cretpass@example.com/api", "s3cretpass"),
    (fake("git clone https://oauth2:gl", "pat-abcdefghij1234567890@gitlab.com/x/y.git"), "abcdefghij1234567890"),
    ("mytool --api-key abc123xyz deploy", "abc123xyz"),
    ("mytool --token=abc123xyz deploy", "abc123xyz"),
    ("mytool --password hunter2", "hunter2"),
    ("docker login -u me --password-stdin --password p4ss", "p4ss"),
    ("mysql -u root -pS3cr3t mydb", "S3cr3t"),
    ("aws configure set aws_access_key_id AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
    ("http POST api.test/x token==x eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig123abc", "eyJhbGci"),
    (fake("slack-cli send xo", "xb-123456789012-abcdefghij"), "123456789012-abc"),
    ("node seed.js 7f3a9c2e8b1d4f6a0e5c7b9d2a4f6e8c1b3d5a7f", "7f3a9c2e8b1d"),
    ("echo hi\ncurl -d secret=topsecret https://x", "topsecret"),
    ("cat <<EOF > .env\nSECRET=abc\nEOF", "SECRET=abc"),
    ("psql postgres://app:dbpass99@localhost/app", "dbpass99"),
    (fake("npm config set //registry.npmjs.org/:_authToken np", "m_abcdefghijklmnopqrstuvwxyz0123456789"), "abcdefghijklmnop"),
]

SAFE_COMMANDS = [
    "npm run test",
    "git status",
    "git commit -m 'Fix login redirect'",
    "pytest -q tests/test_api.py",
    "ls -la src/components",
    "docker compose up -d",
    "cd ~/Projects/devwatch && git log --oneline -5",
]


class RedactCommandTest(unittest.TestCase):
    def test_secrets_never_survive(self):
        for command, secret in SECRET_COMMANDS:
            with self.subTest(command=command):
                self.assertNotIn(secret, redact_command(command))

    def test_ordinary_commands_unchanged(self):
        for command in SAFE_COMMANDS:
            with self.subTest(command=command):
                self.assertEqual(redact_command(command), command)

    def test_keeps_useful_shape(self):
        self.assertEqual(
            redact_command(fake("GITHUB_TOKEN=gh", "p_abcdefghijklmnopqrstuvwxyz0123 gh pr list")),
            "GITHUB_TOKEN=*** gh pr list",
        )
        self.assertEqual(redact_command("mytool --api-key abc123 deploy"), "mytool --api-key *** deploy")

    def test_only_first_line(self):
        self.assertEqual(redact_command("echo one\necho two"), "echo one")

    def test_truncates(self):
        out = redact_command("echo " + "word " * 100)
        self.assertLessEqual(len(out), 160)
        self.assertTrue(out.endswith("…"))

    def test_empty(self):
        self.assertEqual(redact_command(""), "")
        self.assertEqual(redact_command("   \n  "), "")


class SummaryTest(unittest.TestCase):
    def test_file_path_relative_to_repo(self):
        self.assertEqual(display_path("/r/demo/src/a.ts", "/r/demo"), "src/a.ts")
        self.assertEqual(display_path("/elsewhere/a.ts", "/r/demo"), "/elsewhere/a.ts")

    def test_webfetch_domain_only(self):
        s = tool_summary("WebFetch", {"url": "https://docs.example.com/p?token=abc"}, None)
        self.assertEqual(s, {"summary": "docs.example.com"})

    def test_unknown_tool_gives_nothing(self):
        self.assertEqual(tool_summary("WebSearch", {"query": "my private search"}, None), {})
        self.assertEqual(tool_summary("Grep", {"pattern": "password"}, None), {})

    def test_mcp_tool_gives_nothing(self):
        self.assertEqual(tool_summary("mcp__github__create_issue", {"body": "x"}, None), {})

    def test_bash_description(self):
        s = tool_summary("Bash", {"command": "npm test", "description": "Run the\n test suite"}, None)
        self.assertEqual(s, {"summary": "npm test", "description": "Run the test suite"})

    def test_short_text_masks_tokens(self):
        self.assertEqual(short_text(fake("use gh", "p_abcdefghijklmnopqrstuvwxyz0123 now")), "use *** now")
        self.assertIsNone(short_text(None))


if __name__ == "__main__":
    unittest.main()
