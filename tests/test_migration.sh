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
  for c in wishlist sealed_sold europe_only duplicate_printings misnumbered_copies protections own_prices; do
    out=$(PGOPTIONS= psql -q -v ON_ERROR_STOP=1 -d $db -f tests/sql/check_$c.sql 2>&1) && grep -q 'check passed' <<<"$out" && echo "PASS $c after upgrade from $rev" || { echo "FAIL $c after upgrade from $rev"; grep ERROR <<<"$out" || true; bad=1; }
  done
done
# rollback (supabase/rollback/2026-12-qa-audit.sql): user data back exactly as before the upgrade, new objects gone,
# and the setup can be run again afterwards
rev=${REVS[-1]}
if git show "$rev:binderhub_setup.sql" > "$tmp" 2>/dev/null; then
  db=bh_test_rollback
  snap() { psql -qAt -d $db -c "select coalesce(json_agg(x order by x::text), '[]') from (
    select 'l' t, id::text, card_key, number, null::numeric p from public.listings union all
    select 'w', user_id::text || game, card_key, number, max_price from public.wishlist) x"; }
  psql -qc "drop database if exists $db" && psql -qc "create database $db"
  run -d $db -f tests/sql/supabase_stub.sql
  run -d $db --single-transaction -f "$tmp"
  run -d $db --single-transaction -f tests/sql/seed_legacy.sql
  before=$(snap)
  # dry run (tools/setup_dry_run.sh, also in database.yml): reports the moves, changes nothing
  dry=$(PGDATABASE=$db PGOPTIONS= tools/setup_dry_run.sh 2>&1) || { echo "FAIL dry run: $dry"; bad=1; }
  if [ "$(snap)" = "$before" ] && grep -q "Nothing was changed" <<<"$dry" && grep -q "wishlist_delete" <<<"$dry" \
     && [ -z "$(psql -qAt -d $db -c "select to_regclass('public.card_key_moves')")" ]; then echo "PASS dry run reports the moves and changes nothing"
  else echo "FAIL dry run changed the database or reported nothing"; bad=1; fi
  run -d $db --single-transaction -f binderhub_setup.sql
  moved=$(snap)
  run -d $db -f supabase/rollback/2026-12-qa-audit.sql
  after=$(snap)
  left=$(psql -qAt -d $db -c "select count(*) from pg_class where relnamespace = 'public'::regnamespace and relname in ('card_key_aliases','card_key_moves','card_key_review')")
  if [ "$before" != "$moved" ] && [ "$before" = "$after" ] && [ "$left" = 0 ]; then echo "PASS rollback restores the user data and removes the new objects"
  else echo "FAIL rollback (changed by upgrade: $([ "$before" != "$moved" ] && echo yes || echo no), restored: $([ "$before" = "$after" ] && echo yes || echo no), objects left: $left)"; bad=1; fi
  run -d $db --single-transaction -f binderhub_setup.sql && check $db && echo "PASS setup runs again after the rollback" || { echo "FAIL setup after rollback"; bad=1; }
fi
rm -f "$tmp"
exit $bad
