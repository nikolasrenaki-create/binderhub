-- Binderhub's own price history (own_prices, record_own_prices), on a database seeded by seed_legacy.sql after
-- binderhub_setup.sql. Everything is rolled back. Raises on the first failure.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000e' || i)::uuid, 'e' || i || '@example.test', jsonb_build_object('username', 'member_e' || i) from generate_series(1, 4) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where email like 'e_@example.test' on conflict do nothing;
update public.profiles set country_code = 'GR', shipping = '{"custom": [{"name": "Parcel", "zones": ["domestic"], "max_cards": 1000, "price": 3, "tracked": true}]}' where username like 'member_e%';
create function pg_temp.sell(who int, eur numeric, cond text default 'NM', f boolean default false) returns bigint language sql as $$
  insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity, foil)
  values (('00000000-0000-0000-0000-0000000000e' || who)::uuid, 'magic', 'OWN|1|R||0', 'Own card', cond, eur, 2, f) returning id $$;
create function pg_temp.got(f boolean default false) returns text language sql as $$
  select string_agg(concat_ws(' ', (now() at time zone 'UTC')::date - day, coalesce(low::text, '-'), coalesce(mid::text, '-'), coalesce(low_any::text, '-'), sellers), ', ' order by day desc)
    from public.own_prices where card_key = 'OWN|1|R||0' and foil = f $$;
create function pg_temp.want(t text, what text, f boolean default false) returns void language plpgsql as $$ begin
  if pg_temp.got(f) is distinct from t then raise exception 'own prices, %: "%" instead of "%"', what, pg_temp.got(f), t; end if; end $$;

do $$ declare x bigint; n int; begin
  -- two sellers, one of them twice; a played copy; foil apart; signed, altered, sold out and removed ones left out
  perform pg_temp.sell(1, 4), pg_temp.sell(1, 9), pg_temp.sell(2, 10), pg_temp.sell(3, 900), pg_temp.sell(3, 1, 'PL'), pg_temp.sell(2, 30, 'NM', true);
  x := pg_temp.sell(4, 0.5); update public.listings set signed = true where id = x;
  x := pg_temp.sell(4, 0.5); update public.listings set altered = true where id = x;
  x := pg_temp.sell(4, 0.5); update public.listings set quantity = 0 where id = x;
  x := pg_temp.sell(4, 0.5); update public.listings set status = 'removed' where id = x;
  n := public.record_own_prices();
  perform pg_temp.want('0 4.00 10.00 1.00 3', 'first day'), pg_temp.want('0 30.00 30.00 30.00 1', 'foil', true);
  if (select cards from public.own_price_days where day = (now() at time zone 'UTC')::date) is distinct from n or n < 2 then raise exception 'own prices: day not noted'; end if;
  perform public.record_own_prices(), public.record_own_prices();
  perform pg_temp.want('0 4.00 10.00 1.00 3', 'same day again');
  -- an unchanged day writes nothing, a changed one a row, and a card gone from sale ends with 0 sellers, once
  update public.own_prices set day = day - 3; update public.own_price_days set day = day - 3;
  perform public.record_own_prices();
  perform pg_temp.want('3 4.00 10.00 1.00 3', 'nothing changed');
  update public.listings set price = 5 where card_key = 'OWN|1|R||0' and price = 4;
  perform public.record_own_prices();
  perform pg_temp.want('0 5.00 10.00 1.00 3, 3 4.00 10.00 1.00 3', 'price changed');
  update public.own_prices set day = day - 1;
  update public.listings set quantity = 0 where card_key = 'OWN|1|R||0' and not foil and condition <> 'PL';
  perform public.record_own_prices();
  perform pg_temp.want('0 - - 1.00 1, 1 5.00 10.00 1.00 3, 4 4.00 10.00 1.00 3', 'only a played copy left');
  update public.own_prices set day = day - 1;
  update public.listings set quantity = 0 where card_key = 'OWN|1|R||0';
  perform public.record_own_prices();
  perform pg_temp.want('0 - - - 0, 1 - - 1.00 1, 2 5.00 10.00 1.00 3, 5 4.00 10.00 1.00 3', 'gone');
  update public.own_prices set day = day - 1;
  perform public.record_own_prices();
  perform pg_temp.want('1 - - - 0, 2 - - 1.00 1, 3 5.00 10.00 1.00 3, 6 4.00 10.00 1.00 3', 'gone stays one row');
end $$;
-- nobody but the database itself reads or writes it
do $$ declare r text; t text; begin
  foreach r in array array['anon', 'authenticated'] loop
    foreach t in array array['own_prices', 'own_price_days'] loop
      if has_table_privilege(r, 'public.' || t, 'select, insert, update, delete') then raise exception 'own prices: % may use %', r, t; end if;
    end loop;
    if has_function_privilege(r, 'public.record_own_prices()', 'execute') then raise exception 'own prices: % may record', r; end if;
  end loop;
end $$;
rollback;
\echo own prices check passed
