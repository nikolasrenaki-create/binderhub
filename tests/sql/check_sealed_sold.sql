-- Sealed products (listings.lot_kind) and prices from real sales (sold_prices), on a database seeded by
-- seed_legacy.sql after binderhub_setup.sql. Everything is rolled back. Raises on the first failure.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000d' || i)::uuid, 'd' || i || '@example.test', jsonb_build_object('username', 'member_d' || i) from generate_series(1, 4) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where id::text like '%d_' on conflict do nothing;
update public.profiles set country_code = 'GR', shipping = '{"custom": [{"name": "Parcel", "zones": ["domestic"], "max_cards": 1000, "price": 3, "tracked": true}]}' where username like 'member_d%';
insert into public.addresses (user_id, name, line1, postcode, city) values ('00000000-0000-0000-0000-0000000000d2', 'Buyer', 'Main St 1', '10431', 'Athens');
insert into public.follows (user_id, seller_id) values ('00000000-0000-0000-0000-0000000000d2', '00000000-0000-0000-0000-0000000000d1');

do $$ declare box bigint; pk bigint; lot bigint; r jsonb; t text; d jsonb; o bigint; s uuid := '00000000-0000-0000-0000-0000000000d1'; b uuid := '00000000-0000-0000-0000-0000000000d2'; begin
  begin insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity, lot_kind) values (s, 'magic', 'X|1|R||0', 'Card', 'NM', 1, 1, 'box');
    raise exception 'sealed: a card with a lot_kind allowed'; exception when check_violation then null; end;
  begin insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity, lot, lot_cards, lot_kind) values (s, 'magic', 'lot:x', 'Box', 'MT', 1, 1, true, 10, 'crate');
    raise exception 'sealed: unknown kind allowed'; exception when check_violation then null; end;
  insert into public.listings (seller_id, game, card_key, card_name, set_name, condition, price, quantity, lot, lot_cards, lot_kind) values (s, 'magic', 'lot:box', 'Booster box', 'Foundations', 'MT', 3, 5, true, 20, 'box') returning id into box;
  select title into t from public.notifications where user_id = b and kind = 'follow';
  if t is distinct from 'member_d1 listed a new item' then raise exception 'sealed: follow note "%"', t; end if;
  insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity, lot, lot_cards, lot_kind) values (s, 'magic', 'lot:pk', 'Mystery', 'MT', 2, 5, true, 5, 'other') returning id into pk;
  insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity, lot, lot_cards) values (s, 'magic', 'lot:lot', 'Bulk', 'EX', 2, 5, true, 30) returning id into lot;
  r := public._reserve(b, jsonb_build_array(jsonb_build_object('listing_id', box, 'qty', 2, 'untracked_ok', true), jsonb_build_object('listing_id', pk, 'qty', 1), jsonb_build_object('listing_id', lot, 'qty', 1)), 'placed', 0, null);
  select string_agg(x ->> 'description', ' / ' order by (x ->> 'order_id')::bigint) into t from jsonb_array_elements(r -> 'lines') x where x ->> 'name' not like 'Postage%';
  if t is distinct from 'Box · Foundations · EN / Sealed product · EN / Lot of 30 cards · EX · EN' then raise exception 'sealed: Stripe lines "%" from %', t, r; end if;
  if (select string_agg(coalesce(lot_kind, '-'), ',' order by id) from public.orders where buyer_id = b) <> 'box,other,-' then raise exception 'sealed: kind not copied to the orders'; end if;
  d := public._digest(s);
  if d -> 'sales' ->> 'cards' <> '4' or d -> 'sales' ->> 'sealed' <> 'true' then raise exception 'sealed: digest %', d; end if;
  update public.orders set status = 'shipped' where buyer_id = b;
  select min(id) into o from public.orders where buyer_id = b;
  perform public._problem_note((select p from (select null::bigint as id) z, lateral (select p from jsonb_populate_record(null::public.order_problems, jsonb_build_object('order_id', o, 'want', 1, 'buyer_id', b)) p) q), s, 'Problem reported');
  if not exists (select 1 from public.notifications where user_id = s and title = 'Problem reported: 4 items') then raise exception 'sealed: problem note'; end if;
end $$;

-- sold prices
create function pg_temp.sold(who int, k text, eur numeric, n int default 1, st text default 'shipped', ago interval default '1 day') returns bigint language sql as $$
  insert into public.orders (buyer_id, seller_id, game, card_key, card_name, condition, language, foil, unit_price, quantity, total, status, shipping, created_at)
  values (('00000000-0000-0000-0000-0000000000d' || who)::uuid, '00000000-0000-0000-0000-0000000000d1', 'magic', k, 'Sold card', 'NM', 'EN', false, eur, n, eur * n, st, 4, now() - ago) returning id $$;
insert into public.card_key_aliases (game, old_key, new_key) values ('magic', 'SP|1|old||0', 'SP|1|R||0');
select pg_temp.sold(2, 'SP|1|R||0', 10), pg_temp.sold(2, 'SP|1|R||0', 10, 1, 'received', '2 days'), pg_temp.sold(3, 'SP|1|old||0', 20, 2, 'received', '3 days'),
  pg_temp.sold(4, 'SP|1|R||0', 99, 1, 'placed'), pg_temp.sold(4, 'SP|1|R||0', 99, 1, 'cancelled'), pg_temp.sold(4, 'SP|1|R||0', 99, 1, 'shipped', '91 days');
do $$ declare i bigint; begin
  i := pg_temp.sold(4, 'SP|1|R||0', 99); update public.orders set refunded = 1 where id = i;
  i := pg_temp.sold(4, 'SP|1|R||0', 99); update public.orders set payout = 'refunding' where id = i;
  i := pg_temp.sold(4, 'SP|1|R||0', 99); update public.orders set signed = true where id = i;
end $$;
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);
do $$ declare j jsonb; begin
  j := public.sold_prices('magic', 'SP|1|R||0');
  if j ->> 'n' <> '3' or j ->> 'copies' <> '4' or j -> 'avg' <> 'null' then raise exception 'sold: two buyers should give no average: %', j; end if;
  if public.sold_prices('magic', 'SP|1|old||0') <> j then raise exception 'sold: old key differs'; end if;
  if j -> 'last' -> 2 <> jsonb_build_object('day', to_char(now() at time zone 'UTC' - interval '3 days', 'YYYY-MM-DD'), 'price', 20, 'qty', 2, 'condition', 'NM', 'language', 'EN', 'foil', false) then raise exception 'sold: last %', j; end if;
  if public.sold_prices('magic', 'none') <> '{"n": 0, "copies": 0, "avg": null, "last": []}' or public.sold_prices('yugioh', 'SP|1|R||0') ->> 'n' <> '0' then raise exception 'sold: empty answer'; end if;
end $$;
reset role;
select pg_temp.sold(4, 'SP|1|R||0', 15), count(pg_temp.sold(2, 'SP|2|R||0', 1)) from generate_series(1, 12);
do $$ declare j jsonb := public.sold_prices('magic', 'SP|1|R||0'); begin
  -- a third buyer, one copy at 15: (10 + 10 + 2 * 20 + 15) / 5 copies
  if (j ->> 'avg')::numeric <> 15 or j ->> 'n' <> '4' then raise exception 'sold: average %', j; end if;
  j := public.sold_prices('magic', 'SP|2|R||0');
  if j ->> 'n' <> '12' or jsonb_array_length(j -> 'last') <> 10 or j -> 'avg' <> 'null' then raise exception 'sold: one buyer sets a price: %', j; end if;
end $$;
rollback;
select 'sealed and sold check passed';
