-- Riftbound Database: whose cards are whose in a shared collection (run after supabase_shared_collections.sql).
-- Each member gets their own card counts beside the shared total, so the site can show "My cards" / "Sam's cards".
-- Adding a copy counts it as the person's who added it (or whose cards are on screen). Taking one away takes it from
-- that person first, then from copies nobody is sorted to, then from the others (most copies first).
-- Collections made before this: each member is given the cards they had in their own collection before joining
-- (in the order they joined, never more than the shared total); anything left over is "not sorted yet".
-- Paste into Supabase > SQL Editor > New query, then click Run. (Safe to run more than once.)

alter table public.shared_collection_members add column if not exists counts jsonb not null default '{}'::jsonb;
alter table public.shared_collection_members add column if not exists mid text not null default substr(replace(gen_random_uuid()::text, '-', ''), 1, 12);
create unique index if not exists shared_collection_members_mid on public.shared_collection_members (mid);
alter table public.shared_collections add column if not exists tracked boolean;

-- sort the cards of collections made before this
do $$
declare c record; m record; rem jsonb; give jsonb;
begin
  for c in select id, counts from public.shared_collections where tracked is null for update loop
    rem := c.counts;
    for m in select mm.user_id, coalesce(col.counts, '{}'::jsonb) as pc
             from public.shared_collection_members mm left join public.collections col on col.id = mm.user_id
             where mm.collection_id = c.id order by mm.joined_at loop
      select coalesce(jsonb_object_agg(key, n), '{}'::jsonb) into give from (
        select key, least(floor((value #>> '{}')::numeric), coalesce((rem ->> key)::numeric, 0))::int as n
        from jsonb_each(case when jsonb_typeof(m.pc) = 'object' then m.pc else '{}'::jsonb end)
        where jsonb_typeof(value) = 'number') s where n > 0;
      update public.shared_collection_members set counts = give where user_id = m.user_id;
      rem := public.rb_counts_add(rem, (select coalesce(jsonb_object_agg(key, -(value #>> '{}')::int), '{}'::jsonb) from jsonb_each(give)));
    end loop;
  end loop;
  update public.shared_collections set tracked = true where tracked is null;
end $$;
alter table public.shared_collections alter column tracked set default true;

create or replace function public.rb_shared_state(p_cid uuid) returns jsonb
language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'id', c.id, 'name', c.name, 'code', c.code, 'counts', c.counts, 'updated_at', c.updated_at,
    'members', (select coalesce(jsonb_agg(jsonb_build_object('name', m.member_name, 'me', m.user_id = auth.uid(), 'mid', m.mid, 'counts', m.counts) order by m.joined_at), '[]'::jsonb)
                from public.shared_collection_members m where m.collection_id = c.id))
  from public.shared_collections c where c.id = p_cid;
$$;

create or replace function public.rb_shared_create(p_name text, p_member_name text, p_counts jsonb) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_code text; v_name text := btrim(coalesce(p_name, '')); v_me text := btrim(coalesce(p_member_name, ''));
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  if exists (select 1 from public.shared_collection_members where user_id = auth.uid()) then raise exception 'already in a shared collection'; end if;
  if char_length(v_name) not between 1 and 60 then raise exception 'name must be 1 to 60 characters'; end if;
  if char_length(v_me) not between 1 and 40 then raise exception 'your name must be 1 to 40 characters'; end if;
  perform public.rb_counts_check(p_counts);
  loop
    v_code := public.rb_shared_code();
    exit when not exists (select 1 from public.shared_collections where code = v_code);
  end loop;
  insert into public.shared_collections (name, code, counts, tracked) values (v_name, v_code, public.rb_counts_add('{}'::jsonb, p_counts), true) returning id into v_cid;
  insert into public.shared_collection_members (user_id, collection_id, member_name, counts) values (auth.uid(), v_cid, v_me, public.rb_counts_add('{}'::jsonb, p_counts));
  return public.rb_shared_state(v_cid);
end $$;

create or replace function public.rb_shared_join(p_code text, p_member_name text, p_counts jsonb) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_me text := btrim(coalesce(p_member_name, '')); v_tot jsonb; v_add jsonb;
        v_code text := upper(regexp_replace(coalesce(p_code, ''), '[^A-Za-z0-9]', '', 'g'));
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  if exists (select 1 from public.shared_collection_members where user_id = auth.uid()) then raise exception 'already in a shared collection'; end if;
  if char_length(v_me) not between 1 and 40 then raise exception 'your name must be 1 to 40 characters'; end if;
  perform public.rb_counts_check(p_counts);
  select id, counts into v_cid, v_tot from public.shared_collections where code = v_code for update;
  if v_cid is null then raise exception 'no shared collection has that code'; end if;
  if (select count(*) from public.shared_collection_members where collection_id = v_cid) >= 6 then raise exception 'that shared collection is full (6 people)'; end if;
  -- what really gets added (the total stops at 999 a card)
  v_add := (select coalesce(jsonb_object_agg(key, n), '{}'::jsonb) from (
    select key, ((value #>> '{}')::int - coalesce((v_tot ->> key)::int, 0)) as n from jsonb_each(public.rb_counts_add(v_tot, p_counts))) s where n > 0);
  insert into public.shared_collection_members (user_id, collection_id, member_name, counts) values (auth.uid(), v_cid, v_me, v_add);
  update public.shared_collections set counts = public.rb_counts_add(counts, p_counts), updated_at = now() where id = v_cid;
  return public.rb_shared_state(v_cid);
end $$;

-- p_delta {card id: +n or -n}; p_who {card id: member id, or "~" for not sorted} says whose cards a change is to
-- (cards not in p_who: yours)
drop function if exists public.rb_shared_apply(jsonb);
create or replace function public.rb_shared_apply(p_delta jsonb, p_who jsonb default null) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_mymid text; v_tot jsonb; k text; d int; tgt text; tot int; take int; un int; n int; r record;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  perform public.rb_counts_check(p_delta);
  select collection_id, mid into v_cid, v_mymid from public.shared_collection_members where user_id = auth.uid();
  if v_cid is null then raise exception 'not in a shared collection'; end if;
  select counts into v_tot from public.shared_collections where id = v_cid for update;
  for k, d in select key, greatest(-999, least(999, floor((value #>> '{}')::numeric)))::int
              from jsonb_each(case when jsonb_typeof(p_delta) = 'object' then p_delta else '{}'::jsonb end)
              where jsonb_typeof(value) = 'number' and char_length(key) between 1 and 40 loop
    continue when d = 0;
    tgt := case when jsonb_typeof(p_who) = 'object' then p_who ->> k end;
    if tgt is null or (tgt <> '~' and not exists (select 1 from public.shared_collection_members where collection_id = v_cid and mid = tgt)) then tgt := v_mymid; end if;
    tot := coalesce((v_tot ->> k)::int, 0);
    if d > 0 then
      d := least(d, 999 - tot);
      if d > 0 and tgt <> '~' then
        update public.shared_collection_members set counts = public.rb_counts_add(counts, jsonb_build_object(k, d)) where collection_id = v_cid and mid = tgt;
      end if;
    else
      take := least(-d, tot);
      select tot - coalesce(sum((counts ->> k)::int), 0) into un from public.shared_collection_members where collection_id = v_cid;
      un := greatest(un, 0);
      if tgt <> '~' then
        select least(coalesce((counts ->> k)::int, 0), take) into n from public.shared_collection_members where collection_id = v_cid and mid = tgt;
        if n > 0 then
          update public.shared_collection_members set counts = public.rb_counts_add(counts, jsonb_build_object(k, -n)) where collection_id = v_cid and mid = tgt;
          take := take - n;
        end if;
      end if;
      take := take - least(un, take);
      for r in select mid, coalesce((counts ->> k)::int, 0) as c from public.shared_collection_members
               where collection_id = v_cid and mid <> tgt order by 2 desc loop
        exit when take <= 0;
        n := least(r.c, take);
        if n > 0 then
          update public.shared_collection_members set counts = public.rb_counts_add(counts, jsonb_build_object(k, -n)) where collection_id = v_cid and mid = r.mid;
          take := take - n;
        end if;
      end loop;
    end if;
  end loop;
  update public.shared_collections set counts = public.rb_counts_add(counts, p_delta), updated_at = now() where id = v_cid;
  return public.rb_shared_state(v_cid);
end $$;

revoke execute on function public.rb_shared_state(uuid) from public, anon, authenticated;
revoke execute on function public.rb_shared_apply(jsonb, jsonb) from public, anon;
grant execute on function public.rb_shared_apply(jsonb, jsonb) to authenticated;
revoke execute on function public.rb_shared_create(text, text, jsonb), public.rb_shared_join(text, text, jsonb) from public, anon;
grant execute on function public.rb_shared_create(text, text, jsonb), public.rb_shared_join(text, text, jsonb) to authenticated;
