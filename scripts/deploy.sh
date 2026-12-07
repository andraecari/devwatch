#!/bin/sh
# Run the server on another machine over SSH: copies the server and dashboard there and
# rebuilds the container. The first run creates .env there (see init-env.sh).
# data/ and .env on that machine are never overwritten.
set -eu
cd "$(dirname "$0")/.."
# Personal settings live in .deploy.env (git-ignored), e.g. DEVWATCH_HOST=me@homelab
[ -f .deploy.env ] && . ./.deploy.env
HOST="${DEVWATCH_HOST:?Set DEVWATCH_HOST (e.g. me@homelab) in .deploy.env or the environment}"
DIR="${DEVWATCH_DIR:-apps/devwatch}"

rsync -az --delete \
  --exclude .git --exclude data --exclude .env --exclude __pycache__ --exclude node_modules \
  --exclude collector --exclude tools --exclude schema \
  ./ "$HOST:$DIR/"

ssh "$HOST" "cd $DIR && sh scripts/init-env.sh && docker compose up -d --build && \
  for i in \$(seq 20); do curl -fsS http://127.0.0.1:8420/api/v1/health 2>/dev/null && echo && exit 0; sleep 1; done; echo \"server did not come up\" >&2; exit 1"
