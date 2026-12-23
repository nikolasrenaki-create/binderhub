-- Binderhub is for buyers and sellers in Europe only: profiles, postage and checkout, on a database seeded by
-- seed_legacy.sql after binderhub_setup.sql. Everything is rolled back. Raises on the first failure.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000e' || i)::uuid, 'e' || i || '@example.test', jsonb_build_object('username', 'member_e' || i) from generate_series(1, 2) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where id::text like '%e_' on conflict do nothing;
update public.profiles set country_code = 'GR', shipping = '{"custom": [{"name": "Flat", "zones": ["domestic", "eu", "europe", "world"], "max_cards": 1000, "price": 3, "tracked": true}]}' where username like 'member_e%';
insert into public.addresses (user_id, name, line1, postcode, city) values ('00000000-0000-0000-0000-0000000000e2', 'Buyer', 'Main St 1', '10431', 'Athens');
insert into public.addresses (user_id, name, company, vat_id, line1, postcode, city) values ('00000000-0000-0000-0000-0000000000e1', 'Shop', 'Shop Ltd', 'EL123456789', 'Main St 2', '10431', 'Athens');
update public.profiles set pickup = true, pickup_info = 'Main St 2, Mon-Fri 10-18' where username = 'member_e1';

do $$ declare s uuid := '00000000-0000-0000-0000-0000000000e1'; b uuid := '00000000-0000-0000-0000-0000000000e2'; l bigint; c text; pick boolean; who uuid; n int; begin
  -- a member can move within Europe, not out of it, and other changes still work
  update public.profiles set country_code = 'TR' where id = b;
  foreach c in array array['US', 'JP', 'XX'] loop
    begin update public.profiles set country_code = c where id = b; raise exception 'europe: % allowed in a profile', c;
    exception when sqlstate 'BH422' then null; end;
  end loop;
  insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity) values (s, 'magic', 'X|1|R||0', 'Card', 'NM', 1, 5) returning id into l;
  if public.ship_quote(s, 'US', 1, 1) ->> 'error' is distinct from 'Binderhub is for buyers and sellers in Europe only' then raise exception 'europe: quote to the US'; end if;
  if (public.ship_quote(s, 'TR', 1, 1) ->> 'cost')::numeric is distinct from 2.5 then raise exception 'europe: quote to TR'; end if;
  -- an account from before the rule: keeps its country and can edit its profile, but cannot buy or sell, pickup included
  foreach who in array array[b, s] loop
    alter table public.profiles disable trigger country_in_europe;
    update public.profiles set country_code = 'US' where id = who;
    alter table public.profiles enable trigger country_in_europe;
    update public.profiles set bio = 'still me', country_code = 'US' where id = who;
    foreach pick in array array[false, true] loop
      begin perform public._reserve(b, jsonb_build_array(jsonb_build_object('listing_id', l, 'qty', 1, 'pickup', pick)), 'placed', 0, null);
        raise exception 'europe: order allowed (% pickup %)', who, pick;
      exception when sqlstate 'BH422' or sqlstate 'BH409' then
        if sqlerrm not like '%in Europe only' then raise; end if; end;
    end loop;
    update public.profiles set country_code = 'GR' where id = who;
  end loop;
  foreach pick in array array[false, true] loop
    perform public._reserve(b, jsonb_build_array(jsonb_build_object('listing_id', l, 'qty', 1, 'pickup', pick)), 'placed', 0, null);
  end loop;
  select count(*) into n from public.orders where buyer_id = b;
  if n <> 2 then raise exception 'europe: % orders inside Europe', n; end if;
end $$;
rollback;
select 'europe only check passed' as result;
