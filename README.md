# DevWatch

I use Claude Code on a few machines (a MacBook, a Windows desktop, and sometimes my Ubuntu homelab), usually with more than one session going. DevWatch is a dashboard for a spare monitor on my workbench that shows what all of those sessions are doing, so I don't have to go check each terminal.

It shows which sessions are running and where, what Claude is working on, which sessions are waiting on me, and the git state of each repo. It's read-only. It just watches.

It's early but it works. See [Status](#status).

## How it works

```
Mac / Windows / Linux                              Homelab (Docker)
  Claude Code hooks ─► collector script ─► queue ──► FastAPI + SQLite ──► browser dashboard
                       (sanitizes, reads git)        (over Tailscale)      (live via SSE)
```

Claude Code has [hooks](https://code.claude.com/docs/en/hooks) that run a command when things happen: a session starts, you send a prompt, a tool runs, Claude needs approval, Claude finishes. I add one hook entry per event to `~/.claude/settings.json`, so every project gets picked up without any per-project setup.

Each hook runs a small Python script in the background (`"async": true`), so it never slows Claude down. The script throws away everything sensitive, reads the repo's git status, and saves the event to a local queue. Then it tries to send the queue to the server. If the server's down or the laptop isn't home, events wait in the queue until they can be sent.

A once-a-minute scheduled task (launchd on the Mac) sends a heartbeat, refreshes git status and retries anything still queued, so the dashboard can tell an idle machine from one that's off.

It doesn't use any Claude usage. The hooks just run a local script, and the server never talks to Anthropic.

## What it can and can't see

Hooks report most things directly. The rest has to be guessed, and the dashboard will show which is which.

| Status | Comes from |
|---|---|
| Working | You sent a prompt, or a tool started or finished |
| Waiting for approval | A permission request |
| Waiting for input | Claude Code's "waiting for your input" notification |
| Idle | Claude finished responding |
| Error | The turn failed (rate limit, API error) |
| Ended | The session closed |
| Machine offline (guessed) | The machine's heartbeat stopped, e.g. the laptop lid is closed |
| No updates (guessed) | Working, then silence for 15 minutes. Usually an Esc interrupt (which doesn't seem to send anything) or a killed terminal |

Sessions that have been quiet for 12 hours drop off the board, since a terminal closed without exiting never says it ended.

There's no progress bar, because Claude Code doesn't report progress. The best it can honestly say is "working since 14:02, last ran `npm test`".

## What leaves my machine

Only a short list of fields is copied out of each hook event. Everything else is dropped.

- **Sent:** session id, project, working directory (with `~` for home), tool names, file paths relative to the repo, Bash commands with secrets masked, Claude's one-line description of each command, Claude Code's session title, the domain of a fetched URL, prompt length, and git status.
- **Never sent:** prompt text, tool output, file contents, Claude's replies, environment variables, transcript paths.

The Bash redactor masks env assignments, secret-looking flags (`--token`, `--password`, ...), auth headers, credentials in URLs, known token formats (GitHub, OpenAI, AWS, Slack, JWTs...) and long random strings. It hides more than it strictly needs to, which is fine. Its tests have a list of real-looking secrets that must never get through.

## Same project, different machines

A project is identified by its `origin` remote, like `github.com/me/repo`, so the same repo on my Mac and my PC shows up as one project. Without a remote it falls back to the repo's first commit, which is the same in every clone, and outside git it uses the folder path. Git worktrees count as the same project, tracked separately by branch.

## Repo layout

```
collector/   Python 3.9+, standard library only, so nothing to install on each machine
  devwatch.py                  command line: install, update, status, plus what the hooks call
  devwatch_collector/
    providers/claude_code.py   the only Claude-specific code (Codex etc. would go next to it)
    redact.py  gitinfo.py  spool.py  hook.py  ...
  tests/
schema/      event.v1.json (the event format) and fixtures/ (sample hook payloads)
tools/hook-capture/   temporary: logs raw hook payloads so I can see what Claude Code really sends
server/      FastAPI + SQLite, runs in Docker
web/         React + TypeScript + Tailwind dashboard, built into the server image
compose.yml  what runs on the homelab
scripts/deploy.sh
```

## Setup

There are three pieces: the server on the homelab, the collector on each machine I code on, and a browser on the workbench.

### 1. Server (homelab)

From this repo on the Mac, with the homelab's SSH login in a git-ignored `.deploy.env`:

```sh
echo "DEVWATCH_HOST=me@homelab" > .deploy.env
./scripts/deploy.sh
```

That copies the server and dashboard to `~/apps/devwatch` on the homelab (over SSH), builds the Docker image there and starts it on port 8420. The first run also creates `~/apps/devwatch/.env` with a random enroll token and dashboard password. The database lives in `~/apps/devwatch/data`. Neither gets touched by later deploys, so updating is just running the script again.

### 2. Each machine I code on

The machine needs Python 3.9+ and git, which macOS already has. Clone this repo, grab the enroll token from the homelab, and install:

```sh
export DEVWATCH_ENROLL_TOKEN=$(ssh me@homelab "grep ^DEVWATCH_ENROLL_TOKEN= ~/apps/devwatch/.env | cut -d= -f2")
python3 collector/devwatch.py install --server http://homelab:8420 --name macbook-air
python3 collector/devwatch.py status
```

`install` does this:

- registers the machine and saves its own token in `~/.devwatch/config.json`
- copies the collector to `~/.devwatch/collector/`. The hooks run that copy, so editing the repo can't break live sessions
- adds the hooks to `~/.claude/settings.json`, after backing it up. Other hooks are left alone
- sets up the once-a-minute heartbeat (launchd on the Mac; Windows and Linux aren't done yet)

Claude Code picks up the hooks right away, even in sessions that are already open. After changing the collector, `python3 collector/devwatch.py update` copies the new version in without registering again. `uninstall` takes everything back out but leaves the config and queue.

### 3. Workbench

Open http://homelab:8420 in a browser, log in with the password from the homelab `.env` (`DEVWATCH_DASHBOARD_PASSWORD`), and make it fullscreen. The login lasts a year. Changing the password logs every browser out.

## Development

```sh
cd collector && python3 -m unittest discover -s tests -t tests      # collector tests
docker build -q -f server/Dockerfile --target test -t devwatch-server-test . && docker run --rm devwatch-server-test   # server tests, in Docker
cd web && npm install && npm run dev                                 # dashboard; set DEVWATCH_SERVER in web/.env.local
python3 collector/devwatch.py queue                                  # what's waiting to be sent
```

Server tests run in Docker so nothing server-related gets installed on the Mac.

### Hook capture (temporary)

While building the collector I ran a script that logs every raw hook payload to `~/.devwatch/capture/`, to see what Claude Code actually sends. The files include the start of my prompts, so they never leave the machine. It goes away once the open questions below are answered.

```sh
python3 tools/hook-capture/summarize.py                  # what came in
python3 tools/hook-capture/install_capture.py --remove   # take it out
```

## Status

Working on the Mac, with the server on the homelab:

- [x] Collector: hooks, secret masking, git status, local queue, heartbeat
- [x] Server: machine registration, event ingestion, session state, 30 days of history
- [x] Dashboard: live, password-protected
- [ ] Windows (on hold, I mostly use the Mac right now)
- [ ] Linux heartbeat (systemd timer)

Still to figure out from the capture: whether closing a terminal window sends `SessionEnd`, and what Esc sends, if anything.

Later, maybe: token and cost numbers, other agents like Codex, subagent tracking.
