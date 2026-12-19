#!/usr/bin/env bash
# Runs binderhub_setup.sql against a throwaway local PostgreSQL:
#   1. a fresh database (twice, to prove it is safe to run again),
#   2. databases built from older versions of the setup file, with user data in them (upgrade path).
# Usage: PGHOST=/path/to/socket PGPORT=5433 PGUSER=postgres tests/test_migration.sh [old git revisions...]
# Needs a disposable server: it creates and drops databases named bh_test_*. Never point it at Supabase.
set -euo pipefail
cd "$(dirname "$0")/.."
export PGOPTIONS='-c client_min_messages=warning'
REVS=("$@"); [ ${#REVS[@]} -gt 0 ] || REVS=(9784503 b0f7030 b646065)
run() { psql -q -v ON_ERROR_STOP=1 "$@" >/dev/null; }
check() { PGOPTIONS= psql -q -v ON_ERROR_STOP=1 -d "$1" -f tests/sql/check_upgrade.sql 2>&1 | grep -q 'upgrade check passed'; }
fresh=bh_test_fresh
psql -qc "drop database if exists $fresh" && psql -qc "create database $fresh"
run -d $fresh -f tests/sql/supabase_stub.sql
run -d $fresh --single-transaction -f binderhub_setup.sql
run -d $fresh --single-transaction -f binderhub_setup.sql
bad=0
check $fresh && echo "PASS fresh database (run twice)" || { echo "FAIL fresh database"; bad=1; }
tmp=$(mktemp)
for rev in "${REVS[@]}"; do
  db=bh_test_$rev
  if ! git show "$rev:binderhub_setup.sql" > "$tmp" 2>/dev/null; then echo "SKIP $rev (not in this clone's history)"; continue; fi
  psql -qc "drop database if exists $db" && psql -qc "create database $db"
  run -d $db -f tests/sql/supabase_stub.sql
  run -d $db --single-transaction -f "$tmp"
  run -d $db --single-transaction -f tests/sql/seed_legacy.sql
  run -d $db --single-transaction -f binderhub_setup.sql
  check $db && echo "PASS upgrade from $rev keeps user data" || { echo "FAIL upgrade from $rev"; PGOPTIONS= psql -q -d $db -f tests/sql/check_upgrade.sql 2>&1 | grep ERROR; bad=1; }
  psql -q -v ON_ERROR_STOP=1 -d $db -f tests/sql/check_rls.sql | grep -q 'rls check passed' && echo "PASS row level security and permissions after upgrade from $rev" || { echo "FAIL row level security after upgrade from $rev"; bad=1; }
done
rm -f "$tmp"
exit $bad
