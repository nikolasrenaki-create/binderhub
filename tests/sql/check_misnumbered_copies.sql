-- Misnumbered copies of 1 January 2027 (data/yugioh/aliases.json, {"name", "to"} entries): YGOPRODeck filed 8 Yu-Gi-Oh!
-- printings a second time under another card's number. Four of those keys now belong to the real card of that number,
-- so only what was saved under the old card's name moves; what was saved under the real card stays. After
-- binderhub_setup.sql; everything is rolled back.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000e' || i)::uuid, 'e' || i || '@example.test', jsonb_build_object('username', 'member_e' || i) from generate_series(1, 2) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where id::text like '%e_' on conflict do nothing;
do $$ declare s uuid := '00000000-0000-0000-0000-0000000000e1'; b uuid := '00000000-0000-0000-0000-0000000000e2';
  e text := 'Advanced Crystal Beast Emerald Tortoise'; t text := 'Advanced Crystal Beast Topaz Tiger';
  k12 text := 'BLCR|BLCR-EN012|Secret Rare||0'; k13 text := 'BLCR|BLCR-EN013|Secret Rare||0'; le bigint; lt bigint; lt2 bigint; n int; begin
  if (select count(*) from public.card_key_name_moves where game = 'yugioh') <> 4 then raise exception 'copies: name moves missing'; end if;
  if exists (select 1 from public.card_key_aliases where old_key = k13) then raise exception 'copies: % must not move for everyone', k13; end if;
  -- saved before the fix: Emerald Tortoise as the wrong EN013 row (...|0), Topaz Tiger as the real one (...|1)
  insert into public.listings (seller_id, game, card_key, card_name, number, condition, price, quantity) values (s, 'yugioh', k13, e, 'BLCR-EN013', 'NM', 30, 1) returning id into le;
  insert into public.listings (seller_id, game, card_key, card_name, number, condition, price, quantity) values (s, 'yugioh', 'BLCR|BLCR-EN013|Secret Rare||1', t, 'BLCR-EN013', 'NM', 25, 1) returning id into lt;
  -- listed after the fix under Topaz Tiger's key of today: it stays
  insert into public.listings (seller_id, game, card_key, card_name, number, condition, price, quantity) values (s, 'yugioh', k13, t, 'BLCR-EN013', 'NM', 24, 1) returning id into lt2;
  insert into public.wishlist (user_id, game, card_key, card_name, max_price) values (b, 'yugioh', k13, e, 40), (b, 'yugioh', 'BLCR|BLCR-EN013|Secret Rare||1', t, 30);
  insert into public.wishlist (user_id, game, card_key, card_name, max_price) values (b, 'yugioh', 'SGX3|SGX3-ENA11|Common||0', 'Dark Fusion', 1), (b, 'yugioh', 'SGX3|SGX3-ENA11|Common||1', 'Dark Ruler Ha Des', 2);
  perform public.apply_card_key_aliases();
  if (select (card_key, number) from public.listings where id = le) is distinct from (k12, 'BLCR-EN012'::text) then raise exception 'copies: Emerald Tortoise listing not on EN012'; end if;
  if (select card_key from public.listings where id = lt) <> k13 then raise exception 'copies: Topaz Tiger listing not on EN013|0'; end if;
  if (select card_key from public.listings where id = lt2) <> k13 then raise exception 'copies: a listing of today''s card moved'; end if;
  if (select card_key from public.wishlist where user_id = b and card_name = e) <> k12 then raise exception 'copies: Emerald Tortoise wish'; end if;
  if (select (card_key, max_price) from public.wishlist where user_id = b and card_name = t) is distinct from (k13, 30.00::numeric) then raise exception 'copies: Topaz Tiger wish merged or lost'; end if;
  if (select card_key from public.wishlist where user_id = b and card_name = 'Dark Fusion') <> 'SGX3|SGX3-ENA13|Common||0' then raise exception 'copies: Dark Fusion wish'; end if;
  if (select card_key from public.wishlist where user_id = b and card_name = 'Dark Ruler Ha Des') <> 'SGX3|SGX3-ENA11|Common||0' then raise exception 'copies: Dark Ruler Ha Des wish'; end if;
  select count(*) into n from public.wishlist where user_id = b; if n <> 4 then raise exception 'copies: % wishes, expected 4', n; end if;
  -- run again: nothing moves
  perform public.apply_card_key_aliases();
  if (select card_key from public.listings where id = lt2) <> k13 or (select card_key from public.listings where id = le) <> k12 then raise exception 'copies: second run moved something'; end if;
end $$;
rollback;
select 'misnumbered copies check passed' as result;
