-- Rollback for the database changes of the QA audit branch (December 2026): offer_index(), card_key_aliases,
-- apply_card_key_aliases(), card_key_moves, card_key_name_moves and card_key_review.
--
-- Run it in the Supabase SQL editor only together with a revert of the site code: the current site reads these
-- objects (it falls back without them, see js/backend.js compat()). database.yml runs binderhub_setup.sql on every
-- push to main and would create them again, so revert supabase/schema.sql first.
--
-- 1. Listings, offers and wishlists go back to the keys they had before apply_card_key_aliases() moved them, newest
--    change first; wishlist rows merged into the corrected printing come back as they were. Rows a member changed
--    since (the key is no longer the one it was moved to) are left alone and reported.
-- 2. The new objects are dropped. Card data, users, orders and stock are not touched.
begin;
do $$
declare m record; n int := 0; skipped int := 0; k int;
begin
  if to_regclass('public.card_key_moves') is not null then
    for m in select * from public.card_key_moves order by id desc loop
      if m.tbl = 'listings' then
        update public.listings set card_key = m.before->>'card_key', number = m.before->>'number'
         where id = (m.before->>'id')::bigint and card_key = m.new_key;
      elsif m.tbl = 'offers' then
        update public.offers set card_key = m.before->>'card_key' where id = (m.before->>'id')::bigint and card_key = m.new_key;
      elsif m.tbl = 'wishlist_move' then
        update public.wishlist set card_key = m.before->>'card_key', number = m.before->>'number'
         where user_id = (m.before->>'user_id')::uuid and game = m.before->>'game' and card_key = m.new_key;
      elsif m.tbl = 'wishlist_delete' then
        insert into public.wishlist select * from jsonb_populate_record(null::public.wishlist, '{"any_print": false, "qty": 1}'::jsonb || m.before) on conflict do nothing;
      elsif m.tbl = 'wishlist_update' then
        update public.wishlist set max_price = (m.before->>'max_price')::numeric, any_print = coalesce((m.before->>'any_print')::boolean, false),
               qty = coalesce((m.before->>'qty')::int, 1), min_cond = m.before->>'min_cond', lang = m.before->>'lang'
         where user_id = (m.before->>'user_id')::uuid and game = m.before->>'game' and card_key = m.before->>'card_key';
      end if;
      get diagnostics k = row_count;
      if k = 0 then skipped := skipped + 1; else n := n + 1; end if;
    end loop;
  end if;
  raise notice 'rollback: % changes put back, % left (changed since or already back)', n, skipped;
end $$;
drop view if exists public.card_key_review;
drop function if exists public.apply_card_key_aliases();
drop function if exists public.offer_index(text);
drop table if exists public.card_key_moves;
drop table if exists public.card_key_aliases;
drop table if exists public.card_key_name_moves;
commit;
