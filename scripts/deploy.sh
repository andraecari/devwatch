#!/bin/sh
# Copy the server and dashboard to the homelab and rebuild the container.
# The first run creates .env there with a random enroll token and dashboard password.
# data/ and .env are never overwritten.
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

ssh "$HOST" "cd $DIR && mkdir -p data && \
  ([ -f .env ] || (cp .env.example .env && chmod 600 .env && \
    sed -i \"s/^DEVWATCH_ENROLL_TOKEN=\$/DEVWATCH_ENROLL_TOKEN=\$(openssl rand -hex 24)/; s/^DEVWATCH_DASHBOARD_PASSWORD=\$/DEVWATCH_DASHBOARD_PASSWORD=\$(openssl rand -hex 3)-\$(openssl rand -hex 3)-\$(openssl rand -hex 3)/\" .env)) && \
  docker compose up -d --build && \
  for i in \$(seq 20); do curl -fsS http://127.0.0.1:8420/api/v1/health 2>/dev/null && echo && exit 0; sleep 1; done; echo \"server did not come up\" >&2; exit 1"
