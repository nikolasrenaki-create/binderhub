-- Look-alike printings of 27 December 2026 (data/<game>/aliases.json): listings, offers and wishlists saved on the second
-- key of a pair move to the first one and nothing is lost. After binderhub_setup.sql; everything is rolled back.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000f' || i)::uuid, 'f' || i || '@example.test', jsonb_build_object('username', 'member_f' || i) from generate_series(1, 2) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where id::text like '%f_' on conflict do nothing;
do $$ declare s uuid := '00000000-0000-0000-0000-0000000000f1'; b uuid := '00000000-0000-0000-0000-0000000000f2'; r record; n int := 0; l bigint; w public.wishlist; begin
  for r in select game, old_key, new_key from public.card_key_aliases
           where old_key ~ '^(MAMO|MAMS)\|.*\|Ultra Rare\|\|1$' or old_key in ('L5DD|L5DD-ENY20|Common||1', 'OP14-EB04|OP14-080|L||1') or old_key like 'ST-25|%||1' loop
    n := n + 1;
    if r.new_key is distinct from regexp_replace(r.old_key, '1$', '0') then raise exception 'pairs: % leads to %', r.old_key, r.new_key; end if;
    insert into public.listings (seller_id, game, card_key, card_name, number, condition, price, quantity) values (s, r.game, r.old_key, 'Card ' || n, split_part(r.old_key, '|', 2), 'NM', 7, 3) returning id into l;
    insert into public.wishlist (user_id, game, card_key, card_name, max_price, qty) values (b, r.game, r.old_key, 'Card ' || n, 5, 2);
    if n = 1 then insert into public.wishlist (user_id, game, card_key, card_name, max_price, qty) values (b, r.game, r.new_key, 'Card ' || n, 9, 1); end if;
    perform public.apply_card_key_aliases();
    if not exists (select 1 from public.listings where id = l and card_key = r.new_key and price = 7 and quantity = 3 and status = 'active') then raise exception 'pairs: listing on %', r.old_key; end if;
    select * into strict w from public.wishlist where user_id = b and card_name = 'Card ' || n;
    if w.card_key <> r.new_key or w.max_price <> 5 or w.qty <> 2 then raise exception 'pairs: wish on % is now %', r.old_key, w; end if;
  end loop;
  if n <> 41 then raise exception 'pairs: % of 41 aliases', n; end if;
  -- the second artwork is a printing of its own: nothing moves away from it
  insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity) values (s, 'yugioh', 'MAMO|MAMO-EN001|Ultra Rare|Extended art|0', 'Extended', 'NM', 120, 1) returning id into l;
  perform public.apply_card_key_aliases();
  if (select card_key from public.listings where id = l) <> 'MAMO|MAMO-EN001|Ultra Rare|Extended art|0' then raise exception 'pairs: extended art moved'; end if;
end $$;
rollback;
select 'duplicate printings check passed' as result;
