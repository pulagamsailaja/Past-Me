# End-to-end isolation test: two real accounts

**Question:** can one signed-in user ever see another user's journals through `GET /summary/week`?

**Answer, tested:** no. On 20 Dec 2026, two real accounts over 26 weeks of `/summary/week` results shared zero entry ids, and missing or forged tokens were refused with 401. See Results.

This test runs against the real stack (Docker backend + live Supabase), with two real accounts. It complements:

- `supabase/tests/rls_memories_test.sql` (Day 1): attacks the database directly with a forged identity, 7 checks.
- `backend/tests/test_summary.py` (Day 3): proves the API drops other users' rows even if the database leaked them.

## What the script checks

`tools/isolation-check.ps1` asks for two access tokens (input hidden, never printed or saved), then for each account calls `/summary/week` for each of the last 26 weeks and collects every entry id it gets back: theme entries, quotes and "you wrote about this before" links.

| Check | Pass means |
| --- | --- |
| API is up | `/health` returned 200 |
| The two tokens are different | Two different sessions were pasted |
| Account A sees at least one of its journals | The test can see data at all (not a false pass on empty results) |
| Account B sees at least one of its journals | Same, for B |
| No entry id appears for both accounts | **Neither account received any of the other's journals** |
| No token is refused | 401 without `Authorization` |
| A forged token is refused | 401 with a made-up bearer token |

## Steps

1. **Start the backend:** Docker Desktop running, then from the repo root: `docker compose up --build`.
2. **Account A** is your normal account. Make sure it has at least one journal in the last 26 weeks.
3. **Create account B.** In a **private/incognito window**, open the app (`npm run dev`, then `http://localhost:5173`) and sign up with a second email. A Gmail alias works: `yourname+pastmeb@gmail.com` delivers to the same inbox. Confirm the email if Supabase asks.
4. **As B, write one journal** with a recognizable sentence, e.g. "Account B test entry: the lighthouse is green." Use today's date.
5. **Copy each token.** In each window (normal = A, private = B), press F12 → Console and run:
   ```js
   JSON.parse(localStorage[Object.keys(localStorage).find(k => k.endsWith('-auth-token'))]).access_token
   ```
   Keep both windows open. Tokens expire after about an hour.
6. **Run the script** from the repo root in PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\isolation-check.ps1 -TimeZone America/Chicago
   ```
   Paste token A, then token B, when asked. The input stays hidden.
7. **Look in the app as well:** in each window, open **This week**. A must not show B's lighthouse sentence, and B must show only its own entry.
8. **Clean up (optional):** sign out of B, and delete B's journal or account if you like.

## Expected output

```
Past Me isolation check: http://localhost:8000  (time zone America/Chicago, last 26 weeks)

  PASS  API is up (/health returns 200)
  PASS  the two tokens are different

Reading each account's weeks...
  A: <n> journals across 26 weeks, <n> distinct entry ids returned
  B: 1 journals across 26 weeks, 1 distinct entry ids returned

  PASS  account A sees at least one of its journals
  PASS  account B sees at least one of its journals
  PASS  no entry id appears for both accounts
  PASS  no token is refused (401)
  PASS  a forged token is refused (401)

ISOLATION CHECK PASSED
```

## Results

| Date | Stack | A journals | B journals | Shared ids | No token | Forged token | In-app check | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-20 | Docker backend on Windows + live Supabase, `-TimeZone America/Chicago`, 26 weeks | 9 | 1 | 0 | 401 | 401 | Not recorded | **ISOLATION CHECK PASSED** (all 7 checks) |
