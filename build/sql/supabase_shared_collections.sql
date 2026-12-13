-- Riftbound Database: shared collections.
-- Two or more accounts share one set of card counts (like a bulk box you both use). Decks, Dream Decks,
-- the wish list and the shopping list stay in each person's own row of "collections".
-- Paste into Supabase > SQL Editor > New query, then click Run. (Safe to run more than once.)
--
-- Nobody can read or change these tables directly: everything goes through the rb_shared_* functions below,
-- which only ever touch the shared collection the signed-in person belongs to. Joining needs its secret code.

create table if not exists public.shared_collections (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(name) between 1 and 60),
  code text not null unique check (char_length(code) between 6 and 16),
  counts jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- one shared collection per person (user_id is the key)
create table if not exists public.shared_collection_members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  collection_id uuid not null references public.shared_collections (id) on delete cascade,
  member_name text not null check (char_length(member_name) between 1 and 40),
  joined_at timestamptz not null default now()
);
create index if not exists shared_collection_members_cid on public.shared_collection_members (collection_id);

alter table public.shared_collections enable row level security;
alter table public.shared_collection_members enable row level security;
-- no policies on purpose: only the functions below (security definer) can use these tables
revoke all on public.shared_collections from anon, authenticated;
revoke all on public.shared_collection_members from anon, authenticated;

-- a + d, card by card: whole numbers 0..999, zeros dropped, keys up to 40 characters, anything else ignored.
-- rb_counts_add('{}', x) cleans a set of counts.
create or replace function public.rb_counts_add(a jsonb, d jsonb) returns jsonb
language sql immutable set search_path = public as $$
  select coalesce(jsonb_object_agg(k, n), '{}'::jsonb) from (
    select k, least(999, greatest(0, sum(v)))::int as n from (
      select key as k, floor((value #>> '{}')::numeric) as v
        from jsonb_each(case when jsonb_typeof(a) = 'object' then a else '{}'::jsonb end)
        where jsonb_typeof(value) = 'number'
      union all
      select key, greatest(-999, least(999, floor((value #>> '{}')::numeric)))
        from jsonb_each(case when jsonb_typeof(d) = 'object' then d else '{}'::jsonb end)
        where jsonb_typeof(value) = 'number' and char_length(key) between 1 and 40
    ) u group by k
  ) s where n > 0;
$$;

create or replace function public.rb_counts_check(p jsonb) returns void
language plpgsql immutable set search_path = public as $$
begin
  if p is null or jsonb_typeof(p) = 'null' then return; end if;
  if jsonb_typeof(p) <> 'object' then raise exception 'cards must be a list of card counts'; end if;
  if (select count(*) from jsonb_object_keys(p)) > 6000 then raise exception 'too many cards'; end if;
end $$;

-- 8 characters people can read out loud (no 0/O, 1/I/L)
create or replace function public.rb_shared_code() returns text
language sql volatile set search_path = public as $$
  select string_agg(substr('ABCDEFGHJKMNPQRSTUVWXYZ23456789', 1 + get_byte(uuid_send(gen_random_uuid()), 0) % 31, 1), '')
  from generate_series(1, 8);
$$;

create or replace function public.rb_shared_state(p_cid uuid) returns jsonb
language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'id', c.id, 'name', c.name, 'code', c.code, 'counts', c.counts, 'updated_at', c.updated_at,
    'members', (select coalesce(jsonb_agg(jsonb_build_object('name', m.member_name, 'me', m.user_id = auth.uid()) order by m.joined_at), '[]'::jsonb)
                from public.shared_collection_members m where m.collection_id = c.id))
  from public.shared_collections c where c.id = p_cid;
$$;

-- the shared collection you're in, or null
create or replace function public.rb_shared_get() returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare v_cid uuid;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  select collection_id into v_cid from public.shared_collection_members where user_id = auth.uid();
  if v_cid is null then return null; end if;
  return public.rb_shared_state(v_cid);
end $$;

-- start one; it begins with p_counts (your collection)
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
  insert into public.shared_collections (name, code, counts) values (v_name, v_code, public.rb_counts_add('{}'::jsonb, p_counts)) returning id into v_cid;
  insert into public.shared_collection_members (user_id, collection_id, member_name) values (auth.uid(), v_cid, v_me);
  return public.rb_shared_state(v_cid);
end $$;

-- join with a code; p_counts (your cards) are added to it, or pass null / {} to add nothing
create or replace function public.rb_shared_join(p_code text, p_member_name text, p_counts jsonb) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_me text := btrim(coalesce(p_member_name, ''));
        v_code text := upper(regexp_replace(coalesce(p_code, ''), '[^A-Za-z0-9]', '', 'g'));
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  if exists (select 1 from public.shared_collection_members where user_id = auth.uid()) then raise exception 'already in a shared collection'; end if;
  if char_length(v_me) not between 1 and 40 then raise exception 'your name must be 1 to 40 characters'; end if;
  perform public.rb_counts_check(p_counts);
  select id into v_cid from public.shared_collections where code = v_code for update;
  if v_cid is null then raise exception 'no shared collection has that code'; end if;
  if (select count(*) from public.shared_collection_members where collection_id = v_cid) >= 6 then raise exception 'that shared collection is full (6 people)'; end if;
  insert into public.shared_collection_members (user_id, collection_id, member_name) values (auth.uid(), v_cid, v_me);
  update public.shared_collections set counts = public.rb_counts_add(counts, p_counts), updated_at = now() where id = v_cid;
  return public.rb_shared_state(v_cid);
end $$;

-- add or take away copies: {card id: +n or -n}. Done in one step on the server, so two people
-- changing cards at the same time never undo each other's changes.
create or replace function public.rb_shared_apply(p_delta jsonb) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  perform public.rb_counts_check(p_delta);
  select collection_id into v_cid from public.shared_collection_members where user_id = auth.uid();
  if v_cid is null then raise exception 'not in a shared collection'; end if;
  update public.shared_collections set counts = public.rb_counts_add(counts, p_delta), updated_at = now() where id = v_cid;
  return public.rb_shared_state(v_cid);
end $$;

create or replace function public.rb_shared_rename(p_name text) returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_name text := btrim(coalesce(p_name, ''));
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  if char_length(v_name) not between 1 and 60 then raise exception 'name must be 1 to 60 characters'; end if;
  select collection_id into v_cid from public.shared_collection_members where user_id = auth.uid();
  if v_cid is null then raise exception 'not in a shared collection'; end if;
  update public.shared_collections set name = v_name, updated_at = now() where id = v_cid;
  return public.rb_shared_state(v_cid);
end $$;

-- leave; returns the shared counts as they were, so the site can keep a copy. The last one out deletes it.
create or replace function public.rb_shared_leave() returns jsonb
language plpgsql volatile security definer set search_path = public as $$
declare v_cid uuid; v_counts jsonb;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  select collection_id into v_cid from public.shared_collection_members where user_id = auth.uid();
  if v_cid is null then return '{}'::jsonb; end if;
  select counts into v_counts from public.shared_collections where id = v_cid for update;
  delete from public.shared_collection_members where user_id = auth.uid();
  if not exists (select 1 from public.shared_collection_members where collection_id = v_cid) then
    delete from public.shared_collections where id = v_cid;
  end if;
  return coalesce(v_counts, '{}'::jsonb);
end $$;

revoke execute on function public.rb_shared_state(uuid) from public, anon, authenticated;
revoke execute on function public.rb_shared_code() from public, anon, authenticated;
revoke execute on function public.rb_shared_get(), public.rb_shared_create(text, text, jsonb), public.rb_shared_join(text, text, jsonb),
  public.rb_shared_apply(jsonb), public.rb_shared_rename(text), public.rb_shared_leave() from public, anon;
grant execute on function public.rb_shared_get(), public.rb_shared_create(text, text, jsonb), public.rb_shared_join(text, text, jsonb),
  public.rb_shared_apply(jsonb), public.rb_shared_rename(text), public.rb_shared_leave() to authenticated;
