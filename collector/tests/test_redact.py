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

    def test_agent_summary_allowlist(self):
        out = tool_summary("Agent", {"description": "List modules", "subagent_type": "Explore",
                                     "prompt": "secret prompt"}, None)
        self.assertEqual(out, {"summary": "List modules", "agent_type": "Explore"})

    def test_short_text_masks_random_and_assignments(self):
        self.assertNotIn("3f9a3f9a", short_text("Rotate key " + fake("3f9a" * 5, "3f9a" * 5)))
        self.assertNotIn("s3cr3t", short_text(fake("Use DB_PASS", "WORD=s3cr3tValue to connect")))
        self.assertNotIn("LONGtoken", short_text(fake("Test Authorization: Bearer abcDEF", "1234567890xyzLONGtoken")))

    def test_short_text_strips_control_characters(self):
        self.assertEqual(short_text("run\x00 tests\u202e now"), "run tests now")

    def test_agent_type_bounded(self):
        self.assertLessEqual(len(tool_summary("Task", {"subagent_type": "y" * 500}, None)["agent_type"]), 40)

    def test_short_text_more_secrets(self):
        cases = [
            (fake("Login with --password hun", "ter2Pw"), "ter2Pw"),
            (fake("Set `API_KEY=abc123", "def` in env"), "abc123def"),
            (fake('Set "API_KEY=abc123', 'def" in env'), "abc123def"),
            (fake('Call with Authorization: "Bearer shortTok', 'en99"'), "shortToken99"),
            (fake("Use Bearer shortTok", "en99 header"), "shortToken99"),
            (fake("Use key wJalrXUtnFEMI/K7MDENG/bPxRfiCY", "EXAMPLEKEY"), "EXAMPLEKEY"),
            (fake("Fetch https://x.io/?api_key=abc123", "def456"), "abc123def456"),
            (fake("mysql -pHun", "ter2Pw db"), "ter2Pw"),
            (fake("Use token: abc123", "def456"), "abc123def456"),
        ]
        for text, secret in cases:
            with self.subTest(text=text):
                self.assertNotIn(secret, short_text(text) or "")

    def test_command_more_secrets(self):
        cases = [
            (fake("curl -u admin:hun", "ter2Pw https://api.x.io"), "ter2Pw"),
            (fake("curl --user admin:hun", "ter2Pw https://api.x.io"), "ter2Pw"),
            (fake("curl https://api.x.io/v1?access_tok", "en=abc123def456 -o out"), "abc123def456"),
            (fake('curl "https://api.x.io/v1?api_key=abc123', 'def456"'), "abc123def456"),
            (fake('docker run -e "API_KEY=abc123', 'def" img'), "abc123def"),
            (fake("docker run --env=API_KEY=abc123", "def img"), "abc123def"),
            (fake("aws configure set aws_secret_access_key wJalrXUtnFEMI/K7MDENG/bPxRfiCY", "EXAMPLEKEY"), "EXAMPLEKEY"),
            (fake('curl -d {"password":"hun', 'ter2Pw"} https://x.io'), "ter2Pw"),
            (fake('curl -H Authorization:"Bearer shortTok', 'en99" https://x.io'), "shortToken99"),
            (fake("sshpass -p hun", "ter2Pw ssh host"), "ter2Pw"),
            (fake("echo gh\u200bp_abcdefghijklmnopqrstuvwxyz", "0123"), "abcdefghijklmnop"),
        ]
        for cmd, secret in cases:
            with self.subTest(cmd=cmd):
                self.assertNotIn(secret, redact_command(cmd))

    def test_common_commands_not_overmasked(self):
        for cmd in ['docker run --rm -v "$PWD":/io img', "cd /private/tmp/claude-501/-Users-me-Projects-x/6fdba3db-82b1-4d2c-8640",
                    'node shot.mjs "http://127.0.0.1:8421/?size=l&layout=tiles" out.png']:
            with self.subTest(cmd=cmd):
                self.assertEqual(redact_command(cmd), cmd)

    def test_paths_kept(self):
        self.assertEqual(redact_command("cat /Users/me/Projects/devwatch/collector/devwatch_collector/hook.py"),
                         "cat /Users/me/Projects/devwatch/collector/devwatch_collector/hook.py")

    def test_short_text_masks_tokens(self):
        self.assertEqual(short_text(fake("use gh", "p_abcdefghijklmnopqrstuvwxyz0123 now")), "use *** now")
        self.assertIsNone(short_text(None))


if __name__ == "__main__":
    unittest.main()
