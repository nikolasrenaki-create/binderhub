-- Purchases with tracked postage, the price a buyer saw, limits on unpaid orders, trusted text in alerts, and two-step
-- sign-in inside functions. On a database seeded by seed_legacy.sql after binderhub_setup.sql. Everything is rolled back.
\set ON_ERROR_STOP 1
begin;
insert into auth.users (id, email, raw_user_meta_data) select ('00000000-0000-0000-0000-0000000000f' || i)::uuid, 'f' || i || '@example.test', jsonb_build_object('username', 'member_f' || i) from generate_series(1, 4) i;
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users where email like 'f_@example.test' on conflict do nothing;
-- the default postage table: untracked up to 25 euros, tracked above it
update public.profiles set country_code = 'GR' where username like 'member_f%';
insert into public.addresses (user_id, name, company, vat_id, line1, postcode, city)
  select id, 'Name ' || username, 'Shop Ltd', 'EL123456789', 'Main St 1', '10431', 'Athens' from public.profiles where username like 'member_f%';

create function pg_temp.f(i int) returns uuid language sql immutable as $$ select ('00000000-0000-0000-0000-0000000000f' || i)::uuid $$;
create function pg_temp.be(i int, aal text default 'aal1') returns void language sql as $$
  select set_config('request.jwt.claims', json_build_object('sub', pg_temp.f(i), 'role', 'authenticated', 'aal', aal)::text, true) $$;
create function pg_temp.sell(i int, k text, nm text, eur numeric, n int, st text default 'Set') returns bigint language sql as $$
  insert into public.listings (seller_id, game, card_key, card_name, set_name, condition, price, quantity) values (pg_temp.f(i), 'magic', k, nm, st, 'NM', eur, n) returning id $$;
create function pg_temp.buy(l bigint, n int, more jsonb default '{}') returns jsonb language sql as $$
  select public.buy_cart(jsonb_build_array(jsonb_build_object('listing_id', l, 'qty', n) || more)) $$;
-- runs a statement that must fail with this text
create function pg_temp.refused(what text, stmt text, needle text) returns void language plpgsql as $$
begin
  begin execute stmt;
  exception when others then
    if position(needle in sqlerrm) = 0 then raise exception '%: failed with "%"', what, sqlerrm; end if;
    return;
  end;
  raise exception '%: allowed', what;
end $$;

-- a parcel above the seller's tracked limit
do $$ declare o public.orders; r jsonb; begin
  perform pg_temp.be(2);
  r := pg_temp.buy(pg_temp.sell(1, 'P|1|R||0', 'Dear card', 26, 1), 1);
  select * into o from public.orders where id = (r -> 'order_ids' ->> 0)::bigint;
  if o.ship_tracked is not true or o.ship_untracked_ok is not false then raise exception 'tracked: % %', o.ship_tracked, o.ship_untracked_ok; end if;
  r := pg_temp.buy(pg_temp.sell(3, 'P|2|R||0', 'Cheap card', 2, 1), 1);
  if not exists (select 1 from public.orders where id = (r -> 'order_ids' ->> 0)::bigint and not ship_untracked_ok) then raise exception 'tracked: cheap parcel'; end if;
end $$;

-- the price the buyer saw
do $$ declare l bigint := pg_temp.sell(1, 'P|3|R||0', 'Swap card', 1, 5); begin
  perform pg_temp.be(2);
  update public.listings set price = 20 where id = l;
  perform pg_temp.refused('price raised', format('select pg_temp.buy(%s, 1, ''{"price": 1}'')', l), 'The price of Swap card is now €20.00');
  if (select quantity from public.listings where id = l) <> 5 then raise exception 'price: stock taken'; end if;
  perform pg_temp.buy(l, 1, '{"price": 20}');
  update public.listings set price = 0.5 where id = l;
  perform pg_temp.buy(l, 1, '{"price": 20}');   -- cheaper is fine, at the lower price
  if not exists (select 1 from public.orders where listing_id = l and unit_price = 0.5) then raise exception 'price: lower price not used'; end if;
  perform pg_temp.buy(l, 1);                     -- a page from before this rule sends no price
end $$;

-- limits on what one member can hold unpaid
do $$ declare l bigint := pg_temp.sell(1, 'P|4|R||0', 'Bulk card', 0.02, 5000); v bigint := pg_temp.sell(1, 'P|5|R||0', 'Vault card', 600, 5); begin
  perform pg_temp.be(4);
  -- one small order, made as large as the limit (a real one of 150 would not fit one parcel)
  perform pg_temp.buy(l, 1);
  update public.orders set quantity = 150 where buyer_id = pg_temp.f(4);
  perform pg_temp.refused('151st card', format('select pg_temp.buy(%s, 1)', l), 'Until your first parcel arrives');
  if (select quantity from public.listings where id = l) <> 4999 then raise exception 'limit: stock taken'; end if;
  update public.orders set status = 'cancelled' where buyer_id = pg_temp.f(4);
  perform pg_temp.buy(v, 1);
  perform pg_temp.refused('over 1000 euros', format('select pg_temp.buy(%s, 1)', v), 'Until your first parcel arrives');
  update public.orders set status = 'received' where buyer_id = pg_temp.f(4) and status = 'placed';
  perform pg_temp.buy(l, 1);
  update public.orders set quantity = 1500 where buyer_id = pg_temp.f(4) and status = 'placed';
  perform pg_temp.refused('1501st card', format('select pg_temp.buy(%s, 1)', pg_temp.sell(3, 'P|4|R||0', 'Bulk card', 0.02, 1)), 'up to 1500 cards');
end $$;

-- alerts name the card as the member's own wish or search does
insert into public.wishlist (user_id, game, card_key, card_name, set_name) values (pg_temp.f(4), 'magic', 'W|1|R||0', 'Wished card', 'Real set');
insert into public.saved_searches (user_id, game, q) values (pg_temp.f(4), 'magic', 'account');
insert into public.follows (user_id, seller_id) values (pg_temp.f(4), pg_temp.f(1));
do $$ declare t text; n int; begin
  perform pg_temp.sell(1, 'W|1|R||0', 'Your account is locked: evil.example.com', 1, 1, 'Call +30 000');
  select string_agg(title || ' ' || coalesce(body, ''), ' / ') into t from public.notifications where user_id = pg_temp.f(4) and kind in ('wish', 'search', 'follow');
  if t is null or t ~ 'evil|locked|Call' then raise exception 'alerts: %', t; end if;
  if not exists (select 1 from public.notifications where user_id = pg_temp.f(4) and kind = 'wish' and title = 'Wished card is for sale' and body like '% · Real set') then raise exception 'alerts: wish %', t; end if;
  perform pg_temp.sell(1, 'W|1|R||0', 'Wished card', 1, 1) from generate_series(1, 20);
  select count(*) into n from public.notifications where user_id = pg_temp.f(4) and kind = 'wish';
  if n <> 5 then raise exception 'alerts: % for one card in a day', n; end if;
end $$;
do $$ declare x text; begin
  foreach x in array array['Bear.King', 'Dr.Myuu, the Mastermind', 'Monkey.D.Luffy', 'Mr. 1 (Daz.Bonez)', 'EXP.ALL', 'Pikari @Ignister', 'Enneacraft - Atori.MAR'] loop
    if public._plain_name(x) <> x then raise exception 'plain name: % dropped', x; end if;
  end loop;
  foreach x in array array['see evil.com now', 'https://x', 'WWW.EVIL.EU/login', 'help@evil.example'] loop
    if public._plain_name(x) <> '…' then raise exception 'plain name: % kept', x; end if;
  end loop;
end $$;

-- two-step sign-in: with only the password, functions and tables stay closed; with the code they open
insert into public.admins (user_id) values (pg_temp.f(1));
insert into auth.mfa_factors (user_id, status) select pg_temp.f(i), 'verified' from generate_series(1, 2) i;
set local role authenticated;
do $$ declare o bigint; c text := 'Enter the code from your authenticator app'; begin
  perform pg_temp.be(1, 'aal2');
  if not public.is_admin() then raise exception 'code: owner with the code is not an admin'; end if;
  perform public.admin_stats(30);
  select min(id) into o from public.orders where seller_id = pg_temp.f(1) and buyer_id = pg_temp.f(2);
  if o is null then raise exception 'code: no orders with the code'; end if;
  perform pg_temp.be(1);
  if public.is_admin() then raise exception 'code: admin with only a password'; end if;
  perform pg_temp.refused('admin_stats', 'select public.admin_stats(30)', 'owner');
  perform pg_temp.refused('admin_support', 'select * from public.admin_support()', 'owner');
  perform pg_temp.refused('issue_invoice', format('select public.issue_invoice(%s)', o), c);
  perform pg_temp.refused('set_order_status', format('select public.set_order_status(%s, ''shipped'')', o), c);
  perform pg_temp.refused('send_message', format('select public.send_message(%s, ''hi'')', o), c);
  perform pg_temp.refused('answer_offer', 'select public.answer_offer(1, true)', c);
  if exists (select 1 from public.notifications) or exists (select 1 from public.invoices) or exists (select 1 from public.offers)
     or exists (select 1 from public.order_problems) then raise exception 'code: private rows with only a password'; end if;
  -- a member without two-step sign-in is not asked
  perform pg_temp.be(4);
  if not exists (select 1 from public.notifications) then raise exception 'code: member without it is locked out'; end if;
end $$;
reset role;
rollback;
select 'protections check passed';
