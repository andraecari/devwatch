# DevWatch

A live dashboard for your Claude Code sessions. It shows which sessions are running and on which machine, what Claude is working on, which ones are waiting on you, and the git state of each repo. It just watches: the only thing you can change from it is which sessions it shows.

![DevWatch dashboard](assets/screenshot.png)

I built it because I use Claude Code on a few machines, usually with more than one session going, and I wanted a spare monitor on my workbench to show what all of them are doing without checking each terminal. But it doesn't need any of that. You can run the server on the same laptop you code on and keep the dashboard open on your phone.

It's early but it works. See [Status](#status).

## How it works

```
Your machines (Mac, Linux, ...)                   Server (Docker, anywhere)
  Claude Code hooks ─► collector script ─► queue ──► FastAPI + SQLite ──► dashboard in any browser
                       (sanitizes, reads git)                             (monitor, laptop, phone)
```

Claude Code has [hooks](https://code.claude.com/docs/en/hooks) that run a command when things happen: a session starts, you send a prompt, a tool runs, Claude needs approval, Claude finishes. The installer adds one hook entry per event to `~/.claude/settings.json`, so every project gets picked up without any per-project setup.

Each hook runs a small Python script in the background (`"async": true`), so it never slows Claude down. The script throws away everything sensitive, reads the repo's git status, and saves the event to a local queue. Then it tries to send the queue to the server. If the server's down or unreachable, events wait in the queue until they can be sent.

A once-a-minute scheduled task (launchd on the Mac) sends a heartbeat, refreshes git status and retries anything still queued, so the dashboard can tell an idle machine from one that's off.

It doesn't use any Claude usage. The hooks just run a local script, and the server never talks to Anthropic.

## What it can and can't see

Hooks report most things directly. The rest has to be guessed, and the dashboard shows which is which: a solid dot means an event confirmed it, a hollow ring means it's a guess.

| Status | Comes from |
|---|---|
| Working | You sent a prompt, or a tool started or finished |
| Needs approval | A permission request |
| Needs input | Claude is asking you something |
| Active | Claude just finished and it's your turn. Lasts 5 minutes (`DEVWATCH_ACTIVE_MINUTES`) |
| Idle | Finished a while ago, or a new session with no prompt yet |
| Error | The turn failed (rate limit, API error) |
| Ended | The session closed. It leaves the board, and its project moves to the Recent row |
| Machine offline (guessed) | The machine's heartbeat stopped, e.g. the laptop lid is closed |
| No updates (guessed) | Working, then silence for 15 minutes. Usually an Esc interrupt (which doesn't seem to send anything) or a killed terminal |

Subagents show up on their own. When a session starts one, it appears as a small tile under that session with its type, the job it was given and what it's doing right now, joined to the session by a line. Running ones are green and always shown. Finished ones stay, greyed out with their name, until the session starts another subagent or 5 minutes pass. Their tool calls are tagged in the activity feed too.

Sessions that have been quiet for 12 hours drop off the board too, since a terminal closed without exiting never says it ended.

An idle session you don't care about, like a Claude Desktop chat you left open, can be hidden with its Hide button. The session itself isn't touched. It comes back on its own the moment it does anything (a prompt, a tool, a question), and the "N hidden" link in the header shows hidden ones so you can unhide them. Otherwise it drops off after 12 hours like any other quiet session.

Each project is a tile, colored by its most urgent session: amber needs you, red is an error, green is working, blue is active. Anything that needs you also gets a slim strip across the top. There's a List layout too, and an S/M/L size switch: L fits two tiles per row, S and M fit more. Next to it, the small and big A make just the text smaller or bigger without changing the layout (on phones too). They sit at the bottom of the side column (phones get the A buttons in the header) and are remembered per browser, or set them in the URL (`?layout=list`, `?size=m`, `?text=1.3`).

There's no progress bar, because Claude Code doesn't report progress. The best it can honestly say is "working since 14:02, last ran `npm test`".

## What leaves your machine

Only a short list of fields is copied out of each hook event. Everything else is dropped.

- **Sent:** session id, project, working directory (with `~` for home), tool names, file paths relative to the repo, Bash commands with secrets masked, Claude's one-line description of each command, Claude Code's session title, the domain of a fetched URL, prompt length, and git status.
- **Never sent:** prompt text, tool output, file contents, Claude's replies, environment variables, transcript paths.

The Bash redactor masks env assignments, secret-looking flags (`--token`, `--password`, ...), auth headers, credentials in URLs, known token formats (GitHub, OpenAI, AWS, Slack, JWTs...) and long random strings. It hides more than it strictly needs to, which is fine. Its tests have a list of real-looking secrets that must never get through.

## Same project, different machines

A project is identified by its `origin` remote, like `github.com/me/repo`, so the same repo on two machines shows up as one project. Without a remote it falls back to the repo's first commit, which is the same in every clone, and outside git it uses the folder path. Git worktrees count as the same project, tracked separately by branch.

## Setup

There are three pieces: the server, the collector on each machine you code on, and a browser to look at it.

### 1. Server

It's one Docker container. Run it wherever suits you.

**On the machine you code on.** From this repo:

```sh
./scripts/init-env.sh        # creates .env with an enroll token and a dashboard password, and prints the password
docker compose up -d --build
```

The dashboard is now at http://localhost:8420. It's only up while that machine is awake.

**On another machine over SSH** (a home server, a Raspberry Pi, anything with Docker):

```sh
echo "DEVWATCH_HOST=me@homelab" > .deploy.env    # git-ignored
./scripts/deploy.sh
```

That copies the server to `~/apps/devwatch` on that machine, runs `init-env.sh` there and starts the container. Run it again to update. Either way, the database lives in `data/` and the secrets in `.env`, and updates never touch them.

### 2. Each machine you code on

It needs Python 3.9+ and git, which macOS already has. Clone this repo and install with the enroll token from the server's `.env`:

```sh
export DEVWATCH_ENROLL_TOKEN=...   # DEVWATCH_ENROLL_TOKEN from the server's .env
python3 collector/devwatch.py install --server http://localhost:8420 --name macbook
python3 collector/devwatch.py status
```

Use the server's address instead of `localhost` if it's on another machine. `install` does this:

- registers the machine and saves its own token in `~/.devwatch/config.json`
- copies the collector to `~/.devwatch/collector/`. The hooks run that copy, so editing the repo can't break live sessions
- adds the hooks to `~/.claude/settings.json`, after backing it up. Other hooks are left alone
- sets up the once-a-minute heartbeat (launchd on the Mac; Linux and Windows aren't done yet)

Claude Code picks up the hooks right away, even in sessions that are already open. If you installed an older version, run `python3 collector/devwatch.py update` once to get the newer hooks (subagents need two extra ones). After changing the collector, `python3 collector/devwatch.py update` copies the new version in without registering again. `uninstall` takes everything back out but leaves the config and queue.

### 3. Looking at it

Open the server's address in any browser and log in with `DEVWATCH_DASHBOARD_PASSWORD` from the server's `.env`. The login lasts a year. Changing the password logs every browser out.

- **On a phone at home:** use the server machine's local IP, like `http://192.168.1.20:8420` (`ipconfig getifaddr en0` on a Mac). Phone and server need to be on the same Wi-Fi. "Add to Home Screen" makes it open like an app.
- **On a phone anywhere:** put both on [Tailscale](https://tailscale.com) and use the server's Tailscale name. That's what I do.
- **On a dedicated monitor:** open it fullscreen at 100% zoom. Text size follows the window width, so it looks the same on a laptop, a 1080p monitor or a 4K TV.

Don't expose it straight to the internet. It's meant for a home network or a tailnet. If you do put it behind a reverse proxy, use HTTPS; the login cookie switches to secure automatically.

## Repo layout

```
collector/   Python 3.9+, standard library only, so nothing to install on each machine
  devwatch.py                  command line: install, update, status, plus what the hooks call
  devwatch_collector/
    providers/claude_code.py   the only Claude-specific code (Codex etc. would go next to it)
    redact.py  gitinfo.py  spool.py  hook.py  ...
  tests/
schema/      event.v1.json (the event format) and fixtures/ (sample hook payloads)
server/      FastAPI + SQLite, runs in Docker
web/         React + TypeScript + Tailwind dashboard, built into the server image
tools/hook-capture/   temporary: logs raw hook payloads to see what Claude Code really sends
scripts/     init-env.sh, deploy.sh
```

## Development

```sh
cd collector && python3 -m unittest discover -s tests -t tests      # collector tests
docker build -q -f server/Dockerfile --target test -t devwatch-server-test . && docker run --rm devwatch-server-test   # server tests, in Docker
cd web && npm install && npm run dev                                 # dashboard; set DEVWATCH_SERVER in web/.env.local
python3 collector/devwatch.py queue                                  # what's waiting to be sent
```

Server tests run in Docker so nothing server-related needs installing on your machine.

The repo also has three Claude Code subagents in `.claude/agents/` that I use while working on it. Claude Code picks them up in any new session opened in this folder:

- `test-runner` runs the three test suites and reports the first real failure.
- `redaction-reviewer` checks collector changes for anything that could leak off the machine, and tries to break the redactor.
- `capture-analyst` answers questions about what hooks actually send, from the local hook capture, without quoting prompts.

### Hook capture (temporary)

While building the collector I ran a script that logs every raw hook payload to `~/.devwatch/capture/`, to see what Claude Code actually sends. The files include the start of your prompts, so they never leave the machine. It goes away once the open questions below are answered.

```sh
python3 tools/hook-capture/install_capture.py            # backs up settings.json first
python3 tools/hook-capture/summarize.py                  # what came in
python3 tools/hook-capture/install_capture.py --remove   # take it out
```

## Status

Working on macOS, with the server anywhere Docker runs:

- [x] Collector: hooks, secret masking, git status, local queue, heartbeat
- [x] Server: machine registration, event ingestion, session state, 30 days of history
- [x] Dashboard: live, password-protected, works on a big monitor or a phone
- [x] Subagents: what each one is doing, under the session that started it
- [ ] Linux heartbeat (systemd timer)
- [ ] Windows

Still to figure out from the capture: whether closing a terminal window sends `SessionEnd`, and what Esc sends, if anything.

Later, maybe: token and cost numbers, other agents like Codex.
