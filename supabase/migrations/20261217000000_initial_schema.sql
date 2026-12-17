-- =====================================================================
-- Past Me: initial schema
-- Recreates the production database as it existed on 2026-12-17,
-- before any hardening. Captured from pg_catalog, not guessed.
--
-- Do NOT run this against the live project: those objects already
-- exist there. It is for rebuilding the database from scratch
-- (a new project, a teammate's machine, `supabase db reset`).
-- =====================================================================

-- pgvector gives us the `vector` type and the `<=>` cosine-distance operator.
create extension if not exists vector with schema public;

-- ---------------------------------------------------------------------
-- memories: one row per journal entry
-- ---------------------------------------------------------------------
create table public.memories (
  id          uuid        not null default gen_random_uuid(),
  user_id     uuid        not null,
  content     text        not null,
  memory_date timestamptz not null default now(),   -- the day the entry is "about"
  created_at  timestamptz not null default now(),   -- when it was actually written
  embedding   vector(384),                          -- all-MiniLM-L6-v2 output; null until computed
  title       text,
  constraint memories_pkey primary key (id),
  -- Deleting a user's account deletes their journals too.
  constraint memories_user_id_fkey foreign key (user_id)
    references auth.users (id) on delete cascade
);

create index memories_user_id_idx     on public.memories using btree (user_id);
create index memories_memory_date_idx on public.memories using btree (memory_date desc);

-- ---------------------------------------------------------------------
-- Row-level security: every query gets an invisible
-- "where auth.uid() = user_id" added by Postgres.
-- ---------------------------------------------------------------------
alter table public.memories enable row level security;

create policy "Users can view their own memories"
  on public.memories for select
  using (auth.uid() = user_id);

create policy "Users can create their own memories"
  on public.memories for insert
  with check (auth.uid() = user_id);

create policy "Users can update their own memories"
  on public.memories for update
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "Users can delete their own memories"
  on public.memories for delete
  using (auth.uid() = user_id);

-- ---------------------------------------------------------------------
-- match_memories: semantic search over the caller's own past entries.
-- SECURITY INVOKER (the default), so the RLS policies above still apply.
-- ---------------------------------------------------------------------
create or replace function public.match_memories(
  query_embedding vector,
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
as $function$
    select
        memories.id,
        memories.title,
        memories.content,
        memories.memory_date,
        1 - (memories.embedding <=> query_embedding) as similarity
    from public.memories
    where memories.user_id = match_user_id
      and auth.uid() = match_user_id
      and memories.embedding is not null
      and memories.memory_date < before_date
    order by memories.embedding <=> query_embedding
    limit match_count;
$function$;
