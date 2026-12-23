-- Wishlist options (wish_fits, notify_wishlist, _digest, wish_offers), on a database seeded by seed_legacy.sql after
-- binderhub_setup.sql. Everything is rolled back. Raises on the first failure.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000c1', 'c1@example.test', '{"username":"wisher"}'),
  ('00000000-0000-0000-0000-0000000000c2', 'c2@example.test', '{"username":"shop_two"}'),
  ('00000000-0000-0000-0000-0000000000c3', 'c3@example.test', '{"username":"shop_away"}'),
  ('00000000-0000-0000-0000-0000000000c4', 'c4@example.test', '{"username":"shop_blocked"}');
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where id::text like '%c_' on conflict do nothing;
update public.profiles set away = true where username = 'shop_away';
insert into public.blocks (blocker_id, blocked_id) values ('00000000-0000-0000-0000-0000000000c4', '00000000-0000-0000-0000-0000000000c1');

-- the wishes, written as the member (the table's own rules apply)
grant select, insert, update, delete on public.wishlist to authenticated;
set local role authenticated;
select set_config('request.jwt.claims', '{"role":"authenticated","sub":"00000000-0000-0000-0000-0000000000c1","aal":"aal1"}', true);
insert into public.wishlist (game, card_key, card_name, max_price, any_print, qty, min_cond, lang) values
  ('magic', 'W1|1|R||0', 'Wish One', 5, true, 3, 'EX', 'EN'),
  ('magic', 'W2|2|R||0', 'Wish One', null, false, 1, null, null),   -- the same card, one printing, anything goes
  ('magic', 'W1|9|R||0', 'Wish Two', 5, false, 1, null, null);
do $$ begin
  begin update public.wishlist set qty = 0; raise exception 'wish: qty 0 allowed'; exception when check_violation then null; end;
  begin update public.wishlist set qty = 100; raise exception 'wish: qty 100 allowed'; exception when check_violation then null; end;
  begin update public.wishlist set min_cond = 'XX'; raise exception 'wish: odd condition allowed'; exception when check_violation then null; end;
end $$;
reset role;

create function pg_temp.sell(who text, k text, name text, cond text, lng text, eur numeric, is_lot boolean default false) returns bigint language plpgsql as $$
declare i bigint; begin
  insert into public.listings (seller_id, game, card_key, card_name, condition, language, price, quantity, lot, lot_cards)
    values (('00000000-0000-0000-0000-0000000000' || who)::uuid, 'magic', k, name, cond, lng, eur, 1, is_lot, case when is_lot then 5 end) returning id into i;
  return i;
end $$;
create function pg_temp.alerts(i bigint) returns int language sql as $$
  select count(*)::int from public.notifications where kind = 'wish' and ref = i and user_id = '00000000-0000-0000-0000-0000000000c1' $$;
create function pg_temp.want(what text, got int, need int) returns void language plpgsql as $$
begin if got is distinct from need then raise exception 'wish: % (got %, expected %)', what, got, need; end if; end $$;

do $$ declare r record; d jsonb; a bigint; begin
  perform pg_temp.want('another printing that fits', pg_temp.alerts(pg_temp.sell('c2', 'W3|3|R||0', 'Wish One', 'NM', 'EN', 4)), 1);
  perform pg_temp.want('condition at the limit', pg_temp.alerts(pg_temp.sell('c2', 'W3|3|R||0', 'Wish One', 'EX', 'EN', 5)), 1);
  perform pg_temp.want('condition too low', pg_temp.alerts(pg_temp.sell('c2', 'W3|3|R||0', 'Wish One', 'GD', 'EN', 1)), 0);
  perform pg_temp.want('other language', pg_temp.alerts(pg_temp.sell('c2', 'W3|3|R||0', 'Wish One', 'NM', 'DE', 1)), 0);
  a := pg_temp.sell('c2', 'W3|3|R||0', 'Wish One', 'NM', 'EN', 8);
  perform pg_temp.want('too expensive', pg_temp.alerts(a), 0);
  update public.listings set price = 4.5 where id = a;
  perform pg_temp.want('price drops into the limit', pg_temp.alerts(a), 1);
  update public.listings set price = 8 where id = a;
  perform pg_temp.want('own listing', pg_temp.alerts(pg_temp.sell('c1', 'W3|3|R||0', 'Wish One', 'NM', 'EN', 1)), 0);
  perform pg_temp.want('seller on holiday', pg_temp.alerts(pg_temp.sell('c3', 'W3|3|R||0', 'Wish One', 'NM', 'EN', 1)), 0);
  perform pg_temp.want('blocked member', pg_temp.alerts(pg_temp.sell('c4', 'W3|3|R||0', 'Wish One', 'NM', 'EN', 1)), 0);
  perform pg_temp.want('two fitting wishes, one alert', pg_temp.alerts(pg_temp.sell('c2', 'W2|2|R||0', 'Wish One', 'NM', 'EN', 3)), 1);
  perform pg_temp.want('exact wish without limits', pg_temp.alerts(pg_temp.sell('c2', 'W2|2|R||0', 'Wish One', 'PO', 'JA', 9)), 1);
  perform pg_temp.want('another card', pg_temp.alerts(pg_temp.sell('c2', 'W1|7|R||0', 'Wish Three', 'NM', 'EN', 1)), 0);
  perform pg_temp.want('exact wish: other printing', pg_temp.alerts(pg_temp.sell('c2', 'W5|9|R||0', 'Wish Two', 'NM', 'EN', 1)), 0);
  perform pg_temp.sell('c2', 'W1|9|R||0', 'Wish Two', 'NM', 'EN', 7);
  perform pg_temp.want('a lot', pg_temp.alerts(pg_temp.sell('c2', 'lot:abc', 'Wish One', 'NM', 'EN', 0.5, true)), 0);

  -- wish_offers: fitting 4, 5, 3 (8 is over the limit; the lot never counts)
  select * into r from public.wish_offers() where card_key = 'W1|1|R||0';
  if (r.min, r.n, r.low) is distinct from (3.00, 3, 3.00) then raise exception 'wish: offers of the any-printing wish: %', r; end if;
  select * into r from public.wish_offers() where card_key = 'W2|2|R||0';
  if (r.min, r.n, r.low) is distinct from (3.00, 2, 3.00) then raise exception 'wish: offers of the exact wish: %', r; end if;
  select * into r from public.wish_offers() where card_key = 'W1|9|R||0';
  if r.min is not null or r.n <> 0 or r.low <> 7 then raise exception 'wish: offers over the price limit: %', r; end if;

  -- weekly email: each listing once, under the exact wish first; it names the cheapest printing
  d := public._digest('00000000-0000-0000-0000-0000000000c1');
  if (d->>'wish_total')::int <> 2 or (select sum((x->>'n')::int) from jsonb_array_elements(d->'wish') x) <> 4 then raise exception 'wish: digest %', d; end if;
  if not exists (select 1 from jsonb_array_elements(d->'wish') x where x->>'card_key' = 'W3|3|R||0' and (x->>'price')::numeric = 4 and (x->>'n')::int = 2) then raise exception 'wish: digest printing %', d; end if;

  -- a corrected key: the options move along; two wishes that become one keep them too
  insert into public.card_key_aliases (game, old_key, new_key) values ('magic', 'W1|1|R||0', 'W1|1|M||0'), ('magic', 'W1|9|R||0', 'W2|2|R||0');
  update public.wishlist set lang = 'DE', qty = 4 where card_key = 'W1|9|R||0';
  perform public.apply_card_key_aliases();
  if not exists (select 1 from public.wishlist where card_key = 'W1|1|M||0' and any_print and qty = 3 and min_cond = 'EX' and lang = 'EN' and max_price = 5) then raise exception 'wish: options lost on a corrected key'; end if;
  if not exists (select 1 from public.wishlist where card_key = 'W2|2|R||0' and not any_print and qty = 4 and lang = 'DE' and max_price = 5) then raise exception 'wish: options lost in a merge'; end if;
  if (select count(*) from public.wishlist where user_id = '00000000-0000-0000-0000-0000000000c1') <> 2 then raise exception 'wish: merge left a double'; end if;
end $$;

-- only the member's own wishes; visitors cannot ask, members cannot call the rule itself
set local role authenticated;
select set_config('request.jwt.claims', '{"role":"authenticated","sub":"00000000-0000-0000-0000-0000000000c2","aal":"aal1"}', true);
do $$ begin
  if exists (select 1 from public.wish_offers()) then raise exception 'wish: sees another member''s wishes'; end if;
  begin perform public.wish_fits(null::public.wishlist, null::public.listings); raise exception 'wish: wish_fits allowed'; exception when insufficient_privilege then null; end;
end $$;
reset role; set local role anon;
do $$ begin begin perform public.wish_offers(); raise exception 'wish: anon allowed'; exception when insufficient_privilege then null; end; end $$;
reset role;
rollback;
select 'wishlist check passed';
