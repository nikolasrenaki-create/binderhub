#!/usr/bin/env bash
# Runs binderhub_setup.sql on a database inside one transaction, shows what it would change, then rolls it all back:
# nothing is written. Use it to check the live database before the real update (QA audit, December 2026).
#   tools/setup_dry_run.sh "postgresql://..."      (or with PGHOST/PGPORT/PGUSER/PGDATABASE set and no argument)
set -euo pipefail
cd "$(dirname "$0")/.."
{
  echo "begin;"
  echo "create temp table dry_before on commit drop as select
          (select count(*) from public.listings) as listings, (select count(*) from public.wishlist) as wishlist,
          (select count(*) from public.orders) as orders;"
  cat binderhub_setup.sql
  echo "\\echo"
  echo "\\echo '== Printings moved to their corrected key (listings, offers, wishlist rows) =='"
  echo "select tbl, count(*) as rows from public.card_key_moves where at = now() group by tbl order by tbl;"
  # counts only: the output can end up in a public workflow log, and wishlists are private
  echo "\\echo '== Old keys that could be several printings (left on their key; details: select * from card_key_review) =='"
  echo "select kind, game, count(*) as rows from public.card_key_review group by 1, 2 order by 1, 2;"
  echo "\\echo '== Row counts before -> after (wishlist rows can only go down, by merges) =='"
  echo "select b.listings || ' -> ' || (select count(*) from public.listings) as listings,
               b.wishlist || ' -> ' || (select count(*) from public.wishlist) as wishlist,
               b.orders || ' -> ' || (select count(*) from public.orders) as orders from dry_before b;"
  echo "rollback;"
  echo "\\echo 'Dry run: everything above was rolled back. Nothing was changed.'"
} | psql ${1:+"$1"} -X -q -v ON_ERROR_STOP=1 -P pager=off
