#!/bin/sh
# Create .env with a random enroll token and dashboard password, unless it already exists.
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] && exit 0

rand() { od -An -tx1 -N"$1" /dev/urandom | tr -d ' \n'; }
token=$(rand 24)
password="$(rand 3)-$(rand 3)-$(rand 3)"

umask 077
sed -e "s/^DEVWATCH_ENROLL_TOKEN=\$/DEVWATCH_ENROLL_TOKEN=$token/" \
    -e "s/^DEVWATCH_DASHBOARD_PASSWORD=\$/DEVWATCH_DASHBOARD_PASSWORD=$password/" \
    .env.example > .env
echo "Created .env. Dashboard password: $password"
echo "Collectors need the enroll token: grep ^DEVWATCH_ENROLL_TOKEN= .env"
