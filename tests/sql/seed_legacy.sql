-- A little user data in an older schema, to prove an upgrade with binderhub_setup.sql keeps it.
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-00000000000a', 'seller@example.test', '{"username":"seller_a"}'),
  ('00000000-0000-0000-0000-00000000000b', 'buyer@example.test', '{"username":"buyer_b"}');
insert into public.profiles (id, username) select id, raw_user_meta_data->>'username' from auth.users on conflict do nothing;
insert into public.listings (seller_id, game, card_key, card_name, set_code, number, condition, price, quantity)
  values ('00000000-0000-0000-0000-00000000000a', 'yugioh', 'RA05|RA05-EN002|PLatinum Secret Rare||0', 'PSY-Frame Driver', 'RA05', 'RA05-EN002', 'NM', 3.50, 2),
         ('00000000-0000-0000-0000-00000000000a', 'yugioh', 'CH01|CH01-EN014|New artwork||0', 'Dogmatika Ecclesia, the Virtuous', 'CH01', 'CH01-EN014', 'NM', 1.00, 1),
         -- a key Scryfall retired on 19 December (it added "Borderless"): tools/key_continuity.py
         ('00000000-0000-0000-0000-00000000000a', 'magic', 'SPG|159|Mythic||0', 'Eye of Ugin', 'SPG', '159', 'NM', 20.00, 1);
insert into public.wishlist (user_id, game, card_key, card_name, max_price) values
  ('00000000-0000-0000-0000-00000000000b', 'yugioh', 'WCPP|WCPP-EN009|Reprint||0', 'Red-Eyes Darkness Dragon', 5.00),
  ('00000000-0000-0000-0000-00000000000b', 'yugioh', 'WCPP|WCPP-EN009|Rare||0', 'Red-Eyes Darkness Dragon', null),
  -- two spellings of one printing (catalogue alias Extra Secret -> Extra Secret Rare): these merge on upgrade
  ('00000000-0000-0000-0000-00000000000b', 'yugioh', '2017|2017-EN001|Extra Secret||0', 'Spelling test', 3.00),
  ('00000000-0000-0000-0000-00000000000b', 'yugioh', '2017|2017-EN001|Extra Secret Rare||0', 'Spelling test', 7.00);
