-- =====================================================================
-- Past Me: harden memories access
--
-- The 2026-12-17 audit found NO cross-user leak (match_memories is
-- SECURITY INVOKER, RLS is on, every policy checks auth.uid() = user_id).
-- This migration tightens things that were safe but not best practice:
--
--   1. Policies target `authenticated` instead of `public`, so logged-out
--      visitors are refused outright instead of matching nothing.
--   2. auth.uid() is wrapped in (select ...) so Postgres evaluates it once
--      per query instead of once per row (Supabase's documented RLS
--      performance pattern).
--   3. match_memories states SECURITY INVOKER explicitly, pins its
--      search_path, and caps match_count at 50.
--
-- Safe to run on the live project: it replaces objects, never drops data,
-- and it runs in one transaction, so a failure changes nothing.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1 + 2. Replace the four policies.
-- Drop every existing policy on the table first, whatever its exact name,
-- so we never end up with an old `public` policy left alongside the new ones.
-- (Policies are OR-ed together: a leftover loose policy would widen access.)
-- ---------------------------------------------------------------------
do $$
declare
  p record;
begin
  for p in
    select policyname from pg_policies
    where schemaname = 'public' and tablename = 'memories'
  loop
    execute format('drop policy %I on public.memories', p.policyname);
  end loop;
end
$$;

create policy "Users can view their own memories"
  on public.memories for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can create their own memories"
  on public.memories for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

create policy "Users can update their own memories"
  on public.memories for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy "Users can delete their own memories"
  on public.memories for delete
  to authenticated
  using ((select auth.uid()) = user_id);

-- Belt and braces: RLS must be on for the policies to mean anything.
alter table public.memories enable row level security;

-- ---------------------------------------------------------------------
-- 3. Harden match_memories.
-- Same name, arguments and return columns, so the frontend call in
-- memoryAI.ts keeps working unchanged.
-- ---------------------------------------------------------------------
create or replace function public.match_memories(
  query_embedding public.vector,
  match_user_id   uuid,
  before_date     timestamptz,
  match_count     integer default 10
)
returns table (
  id          uuid,
  title       text,
  content     text,
  memory_date timestamptz,
  similarity  double precision
)
language sql
stable
security invoker            -- runs as the caller, so RLS applies inside it
set search_path = ''        -- nothing resolves by search path: every name below is schema-qualified
as $function$
    select
        m.id,
        m.title,
        m.content,
        m.memory_date,
        1 - (m.embedding operator(public.<=>) query_embedding) as similarity
    from public.memories m
    where m.user_id = match_user_id
      -- Identity comes from the signed JWT. A forged match_user_id returns nothing.
      and (select auth.uid()) = match_user_id
      and m.embedding is not null
      and m.memory_date < before_date
    order by m.embedding operator(public.<=>) query_embedding
    limit least(greatest(match_count, 0), 50);
$function$;

-- Only signed-in users may call it. (anon would get zero rows anyway,
-- but there is no reason to let it run the query at all.)
revoke execute on function public.match_memories(public.vector, uuid, timestamptz, integer) from public, anon;
grant  execute on function public.match_memories(public.vector, uuid, timestamptz, integer) to authenticated;
