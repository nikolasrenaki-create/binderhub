-- After binderhub_setup.sql: every object the site calls exists, RLS is on, and the seeded data is intact.
do $$
declare missing text; n int;
begin
  select string_agg(t, ', ') into missing from unnest(array['shop_events','buy_prefs','notify_prefs','addresses','order_problems',
    'offers','messages','follows','buyer_reviews','blocks','saved_searches']) t where to_regclass('public.' || t) is null;
  if missing is not null then raise exception 'missing tables: %', missing; end if;
  select string_agg(f, ', ') into missing from unnest(array['is_admin','admin_stats','admin_support','admin_set_support','contact_support',
    'digest_preview','report_problem','answer_problem','escalate_problem','close_problem','admin_problems','admin_decide_problem',
    'issue_invoice','make_offer','answer_offer','withdraw_offer','send_message','read_messages','set_tracking','follower_count',
    'rate_buyer','buyer_stats','report_listing','admin_reports','admin_decide_report','save_search','offer_summary','offer_index','apply_card_key_aliases','wish_offers','sold_prices'
  ]) f where not exists (select 1 from pg_proc where pronamespace = 'public'::regnamespace and proname = f);
  if missing is not null then raise exception 'missing functions: %', missing; end if;
  select string_agg(c, ', ') into missing from unnest(array['profiles.pro','profiles.pickup','profiles.pickup_info','listings.lot',
    'listings.lot_cards','listings.lot_items','listings.photos','wishlist.any_print','wishlist.qty','wishlist.min_cond','wishlist.lang','listings.lot_kind','orders.lot_kind']) c
    where not exists (select 1 from information_schema.columns where table_schema = 'public' and table_name || '.' || column_name = c);
  if missing is not null then raise exception 'missing columns: %', missing; end if;
  select string_agg(relname::text, ', ') into missing from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r' and not relrowsecurity;
  if missing is not null then raise exception 'tables without row level security: %', missing; end if;
  if to_regclass('public.profiles') is not null and (select count(*) from public.profiles where id::text like '00000000-0000-0000-0000-00000000000%') > 0 then
    select count(*) into n from public.listings where card_name = 'PSY-Frame Driver' and quantity = 2 and price = 3.50;
    if n <> 1 then raise exception 'seeded listing lost (%)', n; end if;
    select count(*) into n from public.wishlist where card_name = 'Red-Eyes Darkness Dragon';
    if n <> 1 then raise exception 'seeded wishlist entries not merged into one (%)', n; end if;
    -- corrected catalogue keys (BH-01/02): listings and wishlists follow; an ambiguous old key stays, for review
    select count(*) into n from public.listings where card_key = 'RA05|RA05-EN002|Platinum Secret Rare||0';
    if n <> 1 then raise exception 'listing not moved to the corrected rarity key (%)', n; end if;
    -- "Reprint": Konami lists WCPP-EN009 only as Rare, so the member's two wishes become one, with the price limit
    select count(*) into n from public.wishlist where card_key = 'WCPP|WCPP-EN009|Rare||0' and max_price = 5.00;
    if n <> 1 then raise exception 'wishlist not merged into the confirmed Rare printing (%)', n; end if;
    select count(*) into n from public.wishlist where card_name = 'Spelling test';
    if n <> 1 or not exists (select 1 from public.wishlist where card_name = 'Spelling test' and card_key = '2017|2017-EN001|Extra Secret Rare||0' and max_price = 3.00)
      then raise exception 'seeded spelling duplicates not merged (%)', n; end if;
    if exists (select 1 from public.wishlist where card_name in ('Red-Eyes Darkness Dragon', 'Spelling test') and (any_print or qty <> 1 or min_cond is not null or lang is not null))
      then raise exception 'old wishes should get the plain options'; end if;
    -- two wishes that become one printing merge, keeping the lower price limit
    insert into public.card_key_aliases (game, old_key, new_key) values ('yugioh', 'TEST|TEST-EN002|Old||0', 'TEST|TEST-EN002|Rare||0') on conflict do nothing;
    insert into public.wishlist (user_id, game, card_key, card_name, max_price)
      select '00000000-0000-0000-0000-00000000000b', 'yugioh', k, 'Merge test', p from (values ('TEST|TEST-EN002|Old||0', 4.00), ('TEST|TEST-EN002|Rare||0', 6.00)) v(k, p)
      where not exists (select 1 from public.wishlist where card_name = 'Merge test');
    perform public.apply_card_key_aliases();
    select count(*) into n from public.wishlist where card_name = 'Merge test' and card_key = 'TEST|TEST-EN002|Rare||0' and max_price = 4.00;
    if n <> 1 or (select count(*) from public.wishlist where card_name = 'Merge test') <> 1 then raise exception 'wishlist merge failed (%)', n; end if;
    select count(*) into n from public.listings where card_key = 'CH01|CH01-EN014|Ultra Rare||0';
    if n <> 1 then raise exception 'listing not moved to the Konami-confirmed printing (%)', n; end if;
    select count(*) into n from public.listings where card_key = 'SPG|159|Mythic|Borderless|0' and game = 'magic';
    if n <> 1 then raise exception 'listing under a key the source retired not moved (%)', n; end if;
    -- an old key that could be several printings is not moved, and shows in card_key_review
    insert into public.card_key_aliases (game, old_key, candidates) values ('yugioh', 'TEST|TEST-EN001|Odd||0', array['TEST|TEST-EN001|Rare||0', 'TEST|TEST-EN001|Super Rare||0'])
      on conflict do nothing;
    insert into public.listings (seller_id, game, card_key, card_name, condition, price, quantity)
      select '00000000-0000-0000-0000-00000000000a', 'yugioh', 'TEST|TEST-EN001|Odd||0', 'Test card', 'NM', 1, 1
      where not exists (select 1 from public.listings where card_key like 'TEST|%');
    perform public.apply_card_key_aliases();
    select count(*) into n from public.listings where card_key = 'TEST|TEST-EN001|Odd||0';
    if n <> 1 then raise exception 'ambiguous listing should stay on its key (%)', n; end if;
    select count(*) into n from public.card_key_review where card_key = 'TEST|TEST-EN001|Odd||0';
    if n <> 1 then raise exception 'ambiguous listing missing from card_key_review (%)', n; end if;
  end if;
  raise notice 'upgrade check passed';
end $$;
