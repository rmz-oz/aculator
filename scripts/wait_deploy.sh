#!/bin/sh
# Wait until the live site runs a given commit (default: origin/main).
#   sh scripts/wait_deploy.sh [sha]
# Picks the deploy run of that commit, not the newest run, so a merge right
# after another one does not end the wait on the earlier deploy. Then polls
# /healthz/ until it reports the same version (Render restarts after the run).
set -eu
REPO=rmz-oz/aculator
SITE=https://aculator.onrender.com
git fetch -q origin main
SHA=$(git rev-parse "${1:-origin/main}")
echo "waiting for the deploy of ${SHA%"${SHA#????????}"}"

tries=0
until id=$(gh run list -R "$REPO" --workflow deploy.yml --limit 20 --json databaseId,headSha \
             -q ".[] | select(.headSha == \"$SHA\") | .databaseId" | head -1) && [ -n "$id" ]; do
  tries=$((tries + 1)); [ "$tries" -gt 60 ] && { echo "no deploy run for $SHA after 10 minutes"; exit 1; }
  sleep 10
done
gh run watch "$id" -R "$REPO" --exit-status --interval 15

tries=0
until curl -fsS "$SITE/healthz/" 2>/dev/null | grep -q "\"$SHA\""; do
  tries=$((tries + 1)); [ "$tries" -gt 60 ] && { echo "the site does not report $SHA after 10 minutes"; exit 1; }
  sleep 10
done
curl -fsS "$SITE/healthz/"; echo
