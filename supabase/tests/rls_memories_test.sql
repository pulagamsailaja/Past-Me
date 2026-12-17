-- =====================================================================
-- Past Me: cross-user isolation test for public.memories
--
-- Paste the whole file into the Supabase SQL Editor and click Run.
--
-- It creates two throwaway users (A and B), gives each one journal,
-- then pretends to be A and tries every way to reach B's journal.
-- The block ALWAYS ends by raising an error that carries the report.
-- Raising the error is what rolls everything back, so no test users or
-- journals are ever left in your database.
--
--   "ALL 7 CHECKS PASSED"  -> isolation works
--   "FAILED: ..."          -> something leaks; the line says what
-- =====================================================================
do $$
declare
  user_a   constant uuid := '00000000-0000-4000-a000-00000000000a';
  user_b   constant uuid := '00000000-0000-4000-a000-00000000000b';
  probe    vector(384)   := array_fill(0.05::real, array[384])::vector;
  n        integer;
  failures text := '';
begin
  -- Setup, as the database owner (RLS does not apply yet).
  insert into auth.users (id, email) values
    (user_a, 'rls-test-a@example.invalid'),
    (user_b, 'rls-test-b@example.invalid');

  insert into public.memories (user_id, title, content, memory_date, embedding) values
    (user_a, 'A secret', 'only A may read this', '2026-01-01', probe),
    (user_b, 'B secret', 'only B may read this', '2026-01-01', probe);

  -- From here on we are a logged-in browser user: role `authenticated`,
  -- with a JWT whose `sub` (subject) is user A. auth.uid() reads `sub`.
  set local role authenticated;
  perform set_config('request.jwt.claims',
    json_build_object('sub', user_a, 'role', 'authenticated')::text, true);

  -- 1. A can find their own journal through the RPC (proves the test can see rows at all).
  select count(*) into n from public.match_memories(probe, user_a, '2100-01-01', 10);
  if n <> 1 then failures := failures || format('[1] A own RPC returned %s rows, expected 1. ', n); end if;

  -- 2. THE ATTACK: A passes B's id to the RPC, exactly what a DevTools user could do.
  select count(*) into n from public.match_memories(probe, user_b, '2100-01-01', 10);
  if n <> 0 then failures := failures || format('[2] A got %s of B''s rows via RPC. ', n); end if;

  -- 3. A reads the table directly (supabase.from("memories").select()).
  select count(*) into n from public.memories where user_id = user_b;
  if n <> 0 then failures := failures || format('[3] A can SELECT %s of B''s rows. ', n); end if;

  -- 4. A sees only their own rows overall.
  select count(*) into n from public.memories;
  if n <> 1 then failures := failures || format('[4] A sees %s rows in total, expected 1. ', n); end if;

  -- 5. A tries to edit B's journal.
  update public.memories set content = 'hacked' where user_id = user_b;
  get diagnostics n = row_count;
  if n <> 0 then failures := failures || format('[5] A updated %s of B''s rows. ', n); end if;

  -- 6. A tries to delete B's journal (App.tsx deletes by id only, so RLS is the only guard).
  delete from public.memories where user_id = user_b;
  get diagnostics n = row_count;
  if n <> 0 then failures := failures || format('[6] A deleted %s of B''s rows. ', n); end if;

  -- 7. A tries to write a journal into B's account. WITH CHECK should refuse it.
  begin
    insert into public.memories (user_id, content) values (user_b, 'planted by A');
    failures := failures || '[7] A inserted a row as B. ';
  exception when insufficient_privilege then
    null;  -- "new row violates row-level security policy": the expected outcome
  end;

  -- Report. Raising here also rolls back every insert above.
  if failures = '' then
    raise exception 'RLS TEST RESULT: ALL 7 CHECKS PASSED (test data rolled back)';
  else
    raise exception 'RLS TEST RESULT: FAILED: % (test data rolled back)', failures;
  end if;
end
$$;
