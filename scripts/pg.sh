#!/bin/bash
# Project-local PostgreSQL. Unix socket only, no TCP, no global service.
# pg.sh test <command>: a second cluster for tests only. It does not wait for the disk (fsync=off), so it must never hold real data.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN=/opt/homebrew/opt/postgresql@18/bin
RT="$ROOT/.runtime"; DATA="$RT/pg"; SOCK="$RT/sock"; LOG="$RT/pg.log"; EXTRA=""
if [ "${1:-}" = test ]; then shift; DATA="$RT/pg-test"; SOCK="$RT/sock-test"; LOG="$RT/pg-test.log"; EXTRA="fsync=off\nsynchronous_commit=off\nfull_page_writes=off\nautovacuum_naptime=5min\n"; fi
export LC_ALL=en_US.UTF-8
case "${1:-}" in
  init) mkdir -p "$SOCK"; chmod 700 "$RT" "$SOCK"
    [ -f "$DATA/PG_VERSION" ] || "$BIN/initdb" ${EXTRA:+--no-sync} -D "$DATA" -U cme_owner --auth-local=trust --auth-host=reject -E UTF8 >/dev/null
    grep -q '^# cme' "$DATA/postgresql.conf" || printf "# cme\nlisten_addresses=''\nunix_socket_directories='%s'\nunix_socket_permissions=0700\nmax_connections=100\nmax_wal_size=256MB\n$EXTRA" "$SOCK" >> "$DATA/postgresql.conf" ;;
  start) "$BIN/pg_ctl" -D "$DATA" status >/dev/null 2>&1 || "$BIN/pg_ctl" -D "$DATA" -l "$LOG" -w start >/dev/null ;;
  stop) "$BIN/pg_ctl" -D "$DATA" -m fast -w stop ;;
  status) "$BIN/pg_ctl" -D "$DATA" status ;;
  psql) shift; "$BIN/psql" -h "$SOCK" -U cme_owner "$@" ;;
  *) echo "usage: pg.sh init|start|stop|status|psql"; exit 2 ;;
esac
