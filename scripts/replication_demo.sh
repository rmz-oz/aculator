#!/usr/bin/env bash
# Master and slave (primary and standby) with aculator's own tables, on one computer (CSE 321, docs/failures.md).
#
#   scripts/replication_demo.sh setup   # two PostgreSQL servers and the demo data, before the demo
#   scripts/replication_demo.sh run     # the five steps; Enter goes to the next one (NO_PAUSE=1 does not wait)
#   scripts/replication_demo.sh stop    # stops both servers
#
# Everything lives in a new temporary folder and on ports of its own (5441 and 5442), so the database of the app is not
# touched. Needs the PostgreSQL programs (initdb, pg_basebackup, pg_ctl, psql) and the Python environment of the app.
set -euo pipefail
cd "$(dirname "$0")/.."

MASTER=${MASTER_PORT:-5441} SLAVE=${SLAVE_PORT:-5442}
STATE=${TMPDIR:-/tmp}/aculator_replication_demo
PYTHON=${PYTHON:-python}
export PGUSER=postgres PGHOST=127.0.0.1 PGDATABASE=postgres PGCONNECT_TIMEOUT=5

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
show() { printf '  %-8s %s\n' "$1" "$2"; }
fail() { echo "FAILED: $*" >&2; exit 1; }
next() { if [ -z "${NO_PAUSE:-}" ]; then read -r -p "  [Enter] " _ </dev/tty; fi; }
sql() { psql -p "$1" -d aculator -XAtq -v ON_ERROR_STOP=1 -c "$2"; }
runs() { pg_ctl -D "$1" status >/dev/null 2>&1; }
folder() { [ -f "$STATE" ] && cat "$STATE" || fail "run '$0 setup' first"; }
# Waits until the slave has applied everything the master has written so far.
caught_up() {
  local lsn; lsn=$(sql "$MASTER" "SELECT pg_current_wal_lsn()")
  for _ in $(seq 100); do
    [ "$(sql "$SLAVE" "SELECT pg_last_wal_replay_lsn() >= '$lsn'")" = t ] && return
    sleep 0.1
  done
  fail "the slave did not catch up in 10 seconds"
}

stop() {
  [ -f "$STATE" ] || return 0
  local dir; dir=$(cat "$STATE")
  for one in slave master; do if runs "$dir/$one"; then pg_ctl -D "$dir/$one" -m fast -w stop >/dev/null; fi; done
}

setup() {
  stop
  for port in "$MASTER" "$SLAVE"; do ! pg_isready -q -p "$port" || fail "port $port is taken by another server"; done
  local dir; dir=$(mktemp -d "${TMPDIR:-/tmp}/aculator_replication.XXXXXX")
  echo "$dir" > "$STATE"
  say "Master on port $MASTER"
  initdb -D "$dir/master" -U postgres -A trust -E UTF8 >/dev/null
  # Only this computer can connect.
  printf "listen_addresses = '127.0.0.1'\nunix_socket_directories = ''\nwal_level = replica\nmax_wal_size = 256MB\n" >> "$dir/master/postgresql.conf"
  pg_ctl -D "$dir/master" -o "-p $MASTER" -l "$dir/master.log" -w start >/dev/null
  psql -p "$MASTER" -Xq -c "CREATE DATABASE aculator"
  DATABASE_URL="postgres://postgres@127.0.0.1:$MASTER/aculator" "$PYTHON" manage.py migrate --noinput >/dev/null
  DATABASE_URL="postgres://postgres@127.0.0.1:$MASTER/aculator" "$PYTHON" manage.py demo_data >/dev/null
  say "Slave on port $SLAVE, a copy that follows the master"
  pg_basebackup -p "$MASTER" -D "$dir/slave" -R -X stream -c fast -C -S slave
  pg_ctl -D "$dir/slave" -o "-p $SLAVE" -l "$dir/slave.log" -w start >/dev/null
  caught_up
  show ready "$(sql "$SLAVE" "SELECT count(*) FROM grading_grade") grades on the slave, $(sql "$MASTER" "SELECT state FROM pg_stat_replication")"
}

run() {
  local dir; dir=$(folder)
  runs "$dir/master" && runs "$dir/slave" || fail "both servers must run: '$0 setup' again"
  [ "$(sql "$SLAVE" "SELECT pg_is_in_recovery()")" = t ] || fail "the slave has already taken over: '$0 setup' again"
  local id old new after
  id=$(sql "$MASTER" "SELECT min(id) FROM grading_grade WHERE score BETWEEN 10 AND 80")
  local read="SELECT score FROM grading_grade WHERE id = $id"
  old=$(sql "$MASTER" "$read")

  say "1. A grade is written to the master and arrives at the slave"
  show before "master $old, slave $(sql "$SLAVE" "$read")"
  sql "$MASTER" "UPDATE grading_grade SET score = score + 5 WHERE id = $id"
  caught_up
  new=$(sql "$MASTER" "$read"); after=$(sql "$SLAVE" "$read")
  show after "master $new, slave $after"
  [ "$new" != "$old" ] && [ "$new" = "$after" ] || fail "the slave does not have the grade"
  next

  say "2. The slave refuses a write"
  if after=$(sql "$SLAVE" "UPDATE grading_grade SET score = 0 WHERE id = $id" 2>&1); then fail "the slave accepted a write"; fi
  show slave "$after"
  [[ $after == *"read-only transaction"* ]] || fail "refused for another reason"
  next

  say "3. The master crashes, the slave still answers"
  pg_ctl -D "$dir/master" -m immediate -w stop >/dev/null
  ! pg_isready -q -p "$MASTER" || fail "the master still runs"
  show master "$(pg_isready -p "$MASTER" || true)"
  after=$(sql "$SLAVE" "$read")
  show slave "the grade is $after"
  [ "$after" = "$new" ] || fail "the grade is lost"
  next

  say "4. The slave becomes the master and takes writes"
  pg_ctl -D "$dir/slave" -w promote >/dev/null
  sql "$SLAVE" "UPDATE grading_grade SET score = score + 5 WHERE id = $id"
  after=$(sql "$SLAVE" "$read")
  show "new" "the grade is $after"
  [ "$after" != "$new" ] || fail "the new master does not write"
  next

  say "5. aculator works with the new master"
  DATABASE_URL="postgres://postgres@127.0.0.1:$SLAVE/aculator" "$PYTHON" manage.py refresh_materialized_views | sed 's/^/  /'
  show done "every step worked"
}

case "${1:-}" in
  setup) setup ;;
  run) run ;;
  stop) stop ;;
  *) sed -n '2,9p' "$0"; exit 2 ;;
esac
