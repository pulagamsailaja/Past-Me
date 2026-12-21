# Security: keeping each person's journals private

Past Me stores private writing, so the one property that must never break is: **a signed-in user can only ever read their own journals.** It is enforced in three independent layers, and each layer has its own test.

| Layer | What enforces it | How it is tested | Result |
| --- | --- | --- | --- |
| Database | Supabase row-level security on `public.memories`: every policy checks `auth.uid() = user_id`, scoped to `authenticated`; `match_memories` is `SECURITY INVOKER` and also checks `auth.uid()` | `supabase/tests/rls_memories_test.sql` impersonates user A and attacks user B's data 7 ways | **7/7 passed** on the live database (17 Dec 2026). Run against a deliberately vulnerable version, it fails, so it really catches the bug |
| API | The API calls Supabase with the **caller's own token** and the public anon key, never the service role key; it also filters `user_id` and drops any row that isn't the caller's | `backend/tests/test_summary.py` uses a fake database that leaks another user's diary on purpose | Nothing from the other user reaches the response; runs in CI on every push |
| End to end | All of the above, on the live stack | `tools/isolation-check.ps1` with two real accounts over 26 weeks of `/summary/week`; steps in [`isolation-test.md`](isolation-test.md) | **ISOLATION CHECK PASSED** (20 Dec 2026): A 9 journals, B 1, **0 shared entry ids**, 401 for missing and forged tokens |

## Other protections

- **Authentication:** every protected API route verifies the Supabase access token with Supabase Auth. The user id comes only from that verified token, never from the request. Missing, malformed or rejected tokens get `401`, without saying why.
- **CORS:** only the origins in `CORS_ORIGINS` (the production site and the local dev server) may call the API from a browser. A test checks that other origins are refused.
- **Secrets:** `.env` files are gitignored and excluded from the Docker image by `.dockerignore`. Deployed secrets live in Render's and Vercel's environment settings; `render.yaml` only names them (`sync: false`).
- **Least privilege in the container:** the API runs as an unprivileged `app` user, not root.
- **No advice, no generated text:** summaries are built from the user's own words (clustering and quotes), so the API cannot invent claims about a person.
