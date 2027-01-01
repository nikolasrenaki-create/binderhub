-- Ownership and permission checks, run as the site's own roles (anon, authenticated) after binderhub_setup.sql
-- on a database seeded by seed_legacy.sql. Raises on the first failure.
\set ON_ERROR_STOP 1
insert into public.addresses (user_id, name, line1, city) values ('00000000-0000-0000-0000-00000000000a', 'Seller A', 'Main St 1', 'Athens') on conflict do nothing;
insert into public.saved_searches (user_id, game, q) select '00000000-0000-0000-0000-00000000000a', 'yugioh', 'dragon' where not exists (select 1 from public.saved_searches);

-- anonymous visitor: sees listings and the offer index, nothing private, cannot call member functions
set role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', false);
do $$ declare n int; begin
  select count(*) into n from public.offer_index('yugioh'); if n < 1 then raise exception 'anon: offer_index sees no listing'; end if;
  select count(*) into n from public.listings; if n < 1 then raise exception 'anon: cannot see active listings'; end if;
  begin select count(*) into n from public.addresses; if n > 0 then raise exception 'anon: sees addresses'; end if; exception when insufficient_privilege then null; end;
  begin select count(*) into n from public.saved_searches; if n > 0 then raise exception 'anon: sees saved searches'; end if; exception when insufficient_privilege then null; end;
  begin perform public.make_offer(1, 1, 1.00); raise exception 'anon: make_offer allowed'; exception when insufficient_privilege then null; end;
  begin perform public.admin_stats(30); raise exception 'anon: admin_stats allowed'; exception when insufficient_privilege then null; end;
  select count(*) into n from public.card_key_aliases; if n < 1 then raise exception '%: cannot read card_key_aliases', current_user; end if;
  begin select count(*) into n from public.card_key_moves; raise exception '%: reads card_key_moves', current_user; exception when insufficient_privilege then null; end;
  begin select count(*) into n from public.card_key_name_moves; raise exception '%: reads card_key_name_moves', current_user; exception when insufficient_privilege then null; end;
  begin insert into public.card_key_name_moves (game, old_key, card_name, new_key) values ('yugioh', 'X|X|X||0', 'X', 'Y|Y|Y||0'); raise exception '%: wrote card_key_name_moves', current_user; exception when insufficient_privilege then null; end;
  begin select count(*) into n from public.card_key_review; raise exception '%: reads card_key_review', current_user; exception when insufficient_privilege then null; end;
  begin perform public.apply_card_key_aliases(); raise exception '%: apply_card_key_aliases allowed', current_user; exception when insufficient_privilege then null; end;
  begin insert into public.card_key_aliases (game, old_key, new_key) values ('yugioh', 'X|X|X||0', 'Y|Y|Y||0'); raise exception '%: wrote card_key_aliases', current_user; exception when insufficient_privilege then null; end;
end $$;
reset role;

-- member B: sees only their own private rows, is not an admin, cannot act for someone else
set role authenticated;
select set_config('request.jwt.claims', '{"role":"authenticated","sub":"00000000-0000-0000-0000-00000000000b","aal":"aal1"}', false);
do $$ declare n int; begin
  select count(*) into n from public.addresses; if n > 0 then raise exception 'member: sees another member''s address'; end if;
  select count(*) into n from public.saved_searches; if n > 0 then raise exception 'member: sees another member''s saved search'; end if;
  if public.is_admin() then raise exception 'member: is_admin true'; end if;
  begin perform public.admin_stats(30); raise exception 'member: admin_stats allowed'; exception when others then if sqlerrm like 'member:%' then raise; end if; end;
  begin insert into public.follows (user_id, seller_id) values ('00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b');
    raise exception 'member: followed on behalf of someone else'; exception when insufficient_privilege or check_violation then null; when others then if sqlerrm like 'member:%' then raise; end if; end;
  begin update public.listings set price = 0.5 where seller_id = '00000000-0000-0000-0000-00000000000a';
    get diagnostics n = row_count; if n > 0 then raise exception 'member: changed another seller''s listing'; end if; exception when insufficient_privilege then null; end;
  select count(*) into n from public.card_key_aliases; if n < 1 then raise exception '%: cannot read card_key_aliases', current_user; end if;
  begin select count(*) into n from public.card_key_moves; raise exception '%: reads card_key_moves', current_user; exception when insufficient_privilege then null; end;
  begin select count(*) into n from public.card_key_name_moves; raise exception '%: reads card_key_name_moves', current_user; exception when insufficient_privilege then null; end;
  begin insert into public.card_key_name_moves (game, old_key, card_name, new_key) values ('yugioh', 'X|X|X||0', 'X', 'Y|Y|Y||0'); raise exception '%: wrote card_key_name_moves', current_user; exception when insufficient_privilege then null; end;
  begin select count(*) into n from public.card_key_review; raise exception '%: reads card_key_review', current_user; exception when insufficient_privilege then null; end;
  begin perform public.apply_card_key_aliases(); raise exception '%: apply_card_key_aliases allowed', current_user; exception when insufficient_privilege then null; end;
  begin insert into public.card_key_aliases (game, old_key, new_key) values ('yugioh', 'X|X|X||0', 'Y|Y|Y||0'); raise exception '%: wrote card_key_aliases', current_user; exception when insufficient_privilege then null; end;
end $$;
reset role;
select 'rls check passed';
