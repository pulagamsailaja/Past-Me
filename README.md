# ✦ Past Me

[![Backend tests](https://github.com/pulagamsailaja/Past-Me/actions/workflows/backend-tests.yml/badge.svg)](https://github.com/pulagamsailaja/Past-Me/actions/workflows/backend-tests.yml)
[![Frontend tests](https://github.com/pulagamsailaja/Past-Me/actions/workflows/frontend-tests.yml/badge.svg)](https://github.com/pulagamsailaja/Past-Me/actions/workflows/frontend-tests.yml)

> **Past Me reminds. It never decides.**

**Live demo: [past-me-virid.vercel.app](https://past-me-virid.vercel.app)** · API health: [past-me-backend.onrender.com/health](https://past-me-backend.onrender.com/health)

The API runs on a free plan that sleeps when nobody has visited for 15 minutes, so the first **This week** load after a quiet spell can take about a minute.

**Past Me** is a reflective journaling application that creates meaningful connections between your present thoughts and your past memories.

Instead of letting old journal entries disappear into a timeline, Past Me uses semantic matching to recognize when something you write today connects with something you wrote before.

When a meaningful connection is discovered, Past Me gently asks:

> **“Something you wrote before connects with what you just shared. Would you like to hear from your past self?”**

Past Me does not tell users what to think or what decision to make.

It simply brings back their own words.

---

# 💡 The Problem

People journal during important moments in their lives.

They write when they are:

- Excited
- Confused
- Struggling
- Making important decisions
- Starting something new
- Missing someone
- Growing as a person

But after weeks, months, or years, those thoughts become buried inside old journal entries.

Traditional journaling applications are good at **storing memories**, but they rarely help users discover meaningful relationships between what they felt before and what they are experiencing now.

**Past Me was built to create that connection.**

---

# ✨ The Idea

Most applications think about connections as:

**Person ↔ Person**

Past Me explores a different kind of connection:

## Present Self ↔ Past Self

When a user writes a new journal entry, Past Me analyzes the meaning of the journal and compares it with memories that the same user wrote in the past.

If meaningful connections are discovered, Past Me gives the user the choice to revisit them.

The application does not expose similarity percentages to the user.

It does not interpret the memory for them.

It does not tell them which version of themselves was correct.

Their own words remain at the center of the experience.

---

# 🚀 Features

## 📝 Personal Journaling

Users can create and manage personal journal entries with:

- Journal titles
- Custom journal dates
- Full journal content
- Word count
- Local draft saving
- Writing prompts
- Edit functionality
- Delete functionality

---

## ✦ Past Me Connections

When a journal is saved, Past Me searches older memories for meaningful semantic relationships.

Past Me supports:

- Semantic similarity
- Whole-journal matching
- Multi-topic detection
- Sentence-level matching
- Adjacent-sentence matching
- Multiple past connections
- Duplicate connection removal
- Strongest-match ranking
- Past-only retrieval

When something meaningful is discovered, the application displays:

> **PAST ME FOUND SOMETHING**

The user can choose whether they want to revisit the memory.

---

# ↔ Then → Now

Instead of having AI explain what a memory means, Past Me shows the user's own words.

### THEN

What the user wrote in the past.

### NOW

What the user is writing today.

This allows users to recognize changes, patterns, growth, and contradictions for themselves.

---

# 🧠 Semantic Matching

Past Me uses semantic embeddings rather than basic keyword matching.

For example:

### Past

> I worked incredibly hard to get the opportunity to study in the United States. I was excited about starting a new chapter.

### Present

> I keep wondering whether moving to the US was actually a good decision.

The two entries do not contain exactly the same words.

However, they discuss closely related ideas.

Past Me represents journal text using **384-dimensional semantic embeddings** and stores those embeddings in PostgreSQL using **pgvector**.

Vector similarity search is then used to discover related past memories.

---

# 🔍 Multi-Topic Journal Matching

One journal may contain several independent thoughts.

For example, someone could write about:

- Moving to another country
- Missing conversations with their parents
- Concerns about their health

Comparing only the complete journal could cause smaller topics to be overlooked.

Past Me therefore analyzes:

1. The complete journal
2. Individual meaningful sentences
3. Adjacent sentence groups

Results from these searches are combined.

Duplicate memories are removed, the strongest connections are ranked first, and up to several meaningful memories can be shown to the user.

---

# ⏳ Past-Only Matching

Past Me should never present a future journal as something written by the user's “past self.”

Therefore semantic retrieval only considers memories where:

```text
past_memory.memory_date < current_memory.memory_date
```

This rule is enforced during database vector retrieval.

---

# 🕰 Take Me Back

**Take Me Back** randomly opens one of the user's previous journal entries.

Sometimes reflection does not need a search query.

It just needs an old memory.

---

# ♡ Pocket Note

Pocket Note provides small, thoughtful messages such as:

> You don't need to have everything figured out today.

> Small progress is still progress.

> Some chapters make sense only after you leave them.

> Rest is part of moving forward.

Pocket Notes are intentionally separate from semantic Past Me connections.

They are never presented as something the user's past self wrote.

---

# 🔎 Journal Search

Users can search their journal history using ordinary title and content search.

This makes it easy to locate a specific journal without affecting the semantic Past Me system.

---

# 📅 Journal Organization

Journal history is grouped by month in the sidebar.

Users can select previous entries and read, edit, rename, or delete them.

---

# 🗓 This Week

A **This week** page shows the last 7 days in your own words: how many journals you wrote and on how many days, up to three themes with a quote from the entry that best represents each, and an older entry you wrote about the same thing, with its date and a link to open it. Arrows move between weeks. Weeks follow your device's time zone.

It is powered by the `GET /summary/week` API below, with no LLM.

---

# 🔐 Authentication & Privacy

Past Me uses **Supabase Authentication** with email and password. New accounts confirm their email, and **Forgot password?** resets a password, with a 6-digit code from the email: no links or redirects, so it works the same on a phone and a laptop. Emails are sent through custom SMTP (setup in [`docs/deployment.md`](docs/deployment.md)). A signed-in user can only ever read their own journals. Three independent layers enforce this, and each one is tested:

| Layer | Test | Result |
| --- | --- | --- |
| Database: row-level security on every query | `supabase/tests/rls_memories_test.sql` attacks another user's data 7 ways | 7/7 passed on the live database |
| API: queries run with the caller's own token, other users' rows dropped | API tests with a database that leaks on purpose | Runs in CI on every push |
| End to end: two real accounts on the live stack | `tools/isolation-check.ps1` over 26 weeks | **Passed** (Dec 20, 2026): 0 shared entries; missing and forged tokens refused |

Details: [`docs/security.md`](docs/security.md).

---

# 🛠 Tech Stack

## Frontend

- React
- TypeScript
- Vite
- CSS

## Backend

- Python
- FastAPI
- Uvicorn
- Docker (multi-stage image, non-root user)
- pytest

## Database & Authentication

- Supabase
- PostgreSQL
- Supabase Auth
- Row Level Security (RLS)

## Semantic Search

- Sentence Transformers
- `all-MiniLM-L6-v2`
- 384-dimensional embeddings
- pgvector
- PostgreSQL vector similarity search

---

# 🏗 Architecture

```text
                         USER
                           │
                           ▼
              ┌────────────────────────┐
              │     React Frontend     │
              │    TypeScript / Vite   │
              │  MiniLM embeddings run │
              │    in the browser      │
              └───────────┬────────────┘
                          │  signed-in user's JWT
                          ▼
              ┌────────────────────────┐
              │        Supabase        │
              │  Auth + PostgreSQL +   │
              │  pgvector, protected   │
              │  by Row Level Security │
              └───────────▲────────────┘
                          │  same JWT, so RLS still applies
              ┌───────────┴────────────┐
              │   FastAPI (Docker)     │
              │  future "summarize my  │
              │      week" API         │
              └────────────────────────┘
```

The frontend talks to Supabase directly. Row Level Security makes sure each user can only reach their own journals (see `supabase/tests/rls_memories_test.sql`). The FastAPI backend is optional today: it verifies Supabase tokens and will become the "summarize my week" API.

---

# 📁 Project Structure

```text
Past-Me/
│
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI app: /health, /me, /summary/week
│   │   ├── auth.py          # Supabase JWT verification
│   │   ├── config.py        # Settings from environment variables
│   │   ├── embeddings.py    # MiniLM model, loaded once
│   │   ├── memories.py      # Supabase queries, run as the signed-in user
│   │   ├── summary.py       # Themes, quotes, "you wrote about this before"
│   │   └── schemas.py       # Typed response models
│   ├── tests/               # pytest
│   ├── Dockerfile
│   ├── requirements.in      # direct dependencies
│   ├── requirements.txt     # full lock (generated)
│   ├── requirements-dev.*   # test dependencies (.in and lock)
│   ├── .env.example         # variable names only
│   └── .env                 # Local only - not committed
│
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── App.css
│   │   ├── components/
│   │   │   └── ThisWeekPage.tsx  # "This week" page (+ tests)
│   │   └── lib/
│   │       ├── api.ts       # typed client for the backend
│   │       ├── dates.ts     # local-date helpers
│   │       ├── memoryAI.ts  # in-browser embeddings + matching
│   │       └── supabase.ts
│   ├── package.json
│   └── .env                 # Local only - not committed
│
├── supabase/
│   ├── migrations/          # versioned database schema
│   └── tests/               # RLS isolation test
│
├── .github/workflows/      # CI: backend and frontend tests on every push and PR
├── docs/
│   ├── deployment.md       # Render + Vercel + Supabase setup, smoke test
│   ├── security.md         # how journals stay private, and the tests
│   └── isolation-test.md   # two-account end-to-end isolation test
├── render.yaml             # Render Blueprint for the backend
├── tools/isolation-check.ps1
├── docker-compose.yml
└── README.md
```

---

# 💻 Running Past Me Locally

The app itself only needs the **React frontend** and a Supabase project. The **FastAPI backend** is optional for now (it will power "summarize my week").

---

# 1. Clone the Repository

```bash
git clone https://github.com/pulagamsailaja/Past-Me.git
cd Past-Me
```

---

# 2. Frontend

Create `frontend/.env` (or copy `frontend/.env.example`):

```env
VITE_SUPABASE_URL=your_supabase_project_url
VITE_SUPABASE_ANON_KEY=your_supabase_publishable_key
VITE_API_URL=http://localhost:8000
```

`VITE_API_URL` points the **This week** page at the backend. Everything else in the app works without the backend.

Then:

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints, normally `http://localhost:5173`.

The first time you save or search a journal, the browser downloads the MiniLM model, so expect a short pause once.

---

# 3. Backend: Run with Docker

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/).

Create your environment file from the template and fill in your Supabase URL and anon key:

```bash
cp backend/.env.example backend/.env
```

(On Windows PowerShell: `Copy-Item backend\.env.example backend\.env`)

From the project root:

```bash
docker compose up --build
```

The first build downloads the MiniLM ONNX model into the image (no PyTorch), so it takes a minute or two. so it takes a few minutes. Later starts are fast and need no network for the model.

Check it:

```bash
curl http://localhost:8000/health
# {"status":"ok","model_loaded":true}
```

- API docs: `http://localhost:8000/docs`
- `GET /me` needs a Supabase access token (`Authorization: Bearer <token>`) and returns the user id read from that token. Without a valid token it returns `401`.
- `GET /summary/week` returns the week's summary (see **Summarize My Week API** below).

Stop it with `Ctrl+C`, or `docker compose down`.

**Never commit `.env` files or private credentials to GitHub.** `.env` is gitignored and excluded from the Docker image by `.dockerignore`.

---

# 4. Backend Without Docker (optional)

```bash
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1        # Windows PowerShell
# source venv/bin/activate         # macOS / Linux
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload
```

`requirements.txt` and `requirements-dev.txt` are full locks (every package pinned, for Windows, macOS and Linux) generated from `requirements.in` and `requirements-dev.in` with `uv pip compile`; the command is at the top of each file.The server runs the model with ONNX Runtime, so PyTorch is not a server dependency; it is only needed for one test (CI installs the CPU-only build).

---

# 5. Tests

Backend (no Supabase connection or model needed):

```bash
cd backend
pytest
```

Frontend (Vitest + React Testing Library, API mocked):

```bash
cd frontend
npm test
```

Both test suites run on every push and pull request in GitHub Actions (badges at the top).

End-to-end isolation with two real accounts: follow [`docs/isolation-test.md`](docs/isolation-test.md), which runs `tools/isolation-check.ps1`.

Database isolation: paste `supabase/tests/rls_memories_test.sql` into the Supabase SQL Editor and run it. The expected result is an error message reading `RLS TEST RESULT: ALL 7 CHECKS PASSED`; raising it rolls back all test data.

---

# 🗓 Summarize My Week API

`GET /summary/week` gives a calm look back at one week, built only from your own words.

```text
GET /summary/week?start=2026-12-07&tz=America/Chicago
Authorization: Bearer <Supabase access token>
```

- `start` is optional (`YYYY-MM-DD`). Without it, the week is the last 7 days, including today.
- `tz` is optional: an IANA time zone such as `America/Chicago` (default `UTC`). Weeks start and end at the user's local midnight, so an entry written at 9 pm on Sunday stays in Sunday's week. Daylight-saving weeks are handled. Unknown zones return `422`.
- The browser origins allowed to call the API come from `CORS_ORIGINS` in `backend/.env` (default: the Vite dev server).
- Without a valid token: `401`. A malformed date: `422`.

**How it works, with no LLM and no paid API:**

1. The API reads the week's entries from Supabase **as you**, using your own access token and the public anon key, never the service role key. Row Level Security still decides what comes back, and the API drops any row that isn't yours as a second layer.
2. It counts entries and the days you journaled.
3. It groups the entries into up to 3 **themes** by clustering their MiniLM embeddings (cosine k-means with a deterministic start, so the same week always gives the same result). Groups that are nearly identical are merged.
4. Each theme is named after, and quotes, the entry closest to its center.
5. For each theme it searches **older** entries with the same `match_memories` function the app uses, and shows the closest one as "you wrote about this before" when it's similar enough.

Every sentence in the response is a quote from your own journal. The API never interprets, scores or advises.

**Example response**

```json
{
  "start": "2026-12-07",
  "end": "2026-12-13",
  "timezone": "America/Chicago",
  "entry_count": 5,
  "days_journaled": 4,
  "themes": [
    {
      "label": "Docker day",
      "entry_count": 3,
      "entry_ids": ["w1", "w2", "w3"],
      "quote": {
        "entry_id": "w1",
        "title": "Docker day",
        "date": "2026-12-07",
        "text": "Long day on the Past Me backend. Docker finally built and the healthcheck went green."
      },
      "wrote_before": {
        "entry_id": "old1",
        "title": "First commit",
        "date": "2026-09-16",
        "text": "Started building Past Me today. Nervous but excited.",
        "similarity": 0.62
      }
    },
    {
      "label": "Call home",
      "entry_count": 2,
      "entry_ids": ["f1", "f2"],
      "quote": {
        "entry_id": "f1",
        "title": "Call home",
        "date": "2026-12-10",
        "text": "Called Amma tonight and we laughed about old photos."
      },
      "wrote_before": null
    }
  ]
}
```

An empty week returns `"entry_count": 0`, `"days_journaled": 0` and `"themes": []`.

---

# ☁️ Deployment

| Part | Host | Notes |
| --- | --- | --- |
| Frontend | **Vercel** (free): [past-me-virid.vercel.app](https://past-me-virid.vercel.app) | Root directory `frontend`; `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_URL` set in Vercel |
| Backend | **Render** (free web service): [past-me-backend.onrender.com](https://past-me-backend.onrender.com/health) | Built from `backend/Dockerfile` via [`render.yaml`](render.yaml); secrets set in Render, never in the repo; deploys after CI passes |
| Database and Auth | **Supabase** | Production URL listed under Authentication > URL Configuration |

Render's free tier has 512 MB of RAM. The embedding model runs on ONNX Runtime instead of PyTorch: about 205 MiB with the model loaded (PyTorch needed about 410), a 2.3 s cold start instead of 12.8 s, and a 700 MB image instead of 2.37 GB. Numbers in [`docs/deployment.md`](docs/deployment.md). The free service sleeps after 15 minutes idle; the app pings the API as soon as someone signs in.

Step-by-step setup and the live smoke test: [`docs/deployment.md`](docs/deployment.md).

---

# 🎬 Recommended Demo Flow

For a live demonstration:

1. Start the frontend.
2. (Optional) Start the backend with `docker compose up`.
3. Open Past Me.
4. Log in.
5. Show existing journal history.
6. Open an older journal.
7. Click **+ New Journal**.
8. Write a journal that relates to an older memory.
9. Save the journal.
10. Show the **Past Me Found Something** notification.
11. Click **Read it / Read them**.
12. Demonstrate **Then → Now**.
13. Navigate multiple connections with **Previous / Next**.
14. Show **Take Me Back**.
15. Show **Pocket Note**.

---

# 🧪 Example Semantic Demo

An older journal could contain:

> I worked incredibly hard to get the opportunity to study in the United States. I was excited about starting a new chapter.

Later, create a journal containing:

> Lately I've been wondering whether moving to the United States was actually the right decision for me.

Past Me should recognize the semantic relationship even though the wording is different.

For a multi-topic demonstration, a new journal could contain:

> Lately I've been wondering whether moving to the United States was actually the right decision for me.

>
> I've also been thinking about my parents and how much I miss having good conversations with them.

>
> At the same time, I've been worried about my health and how I have been feeling physically.

Past Me can identify different older memories related to these topics.

---

# 🔒 Security Notes

The repository does **not** include environment-variable files.

Developers must provide their own Supabase configuration.

Do not commit:

```text
.env
backend/.env
frontend/.env
venv/
node_modules/
```

Never publish database passwords, service-role keys, or other private credentials.

---

# 🎯 Why Past Me Fits “Connections”

The hackathon theme is **Connections**.

Most applications interpret connection as:

```text
Person ↔ Person
```

Past Me explores:

```text
Present Self ↔ Past Self
```

Instead of introducing users to someone new, Past Me reconnects them with someone they already know but may have forgotten:

**the person they used to be.**

---

# 🔮 Future Improvements

Future versions of Past Me could include:

- Production cloud deployment
- Mobile application support
- Connection timelines
- Long-term reflection patterns
- User-controlled semantic sensitivity
- Journal export
- Additional privacy controls
- Improved semantic models
- Personal reflection statistics

---

# 🧭 Design Philosophy

Past Me follows one central principle:

> ## Past Me reminds. It never decides.

The application does not tell users:

- What decision they should make
- Whether their previous opinion was correct
- Whether they should stay or leave a situation
- What their memories mean
- How they should feel

It simply gives users access to their own previous thoughts at moments when those thoughts may be relevant again.

The interpretation belongs to the user.

---

# ✦ Past Me

### Your past isn't gone. Sometimes, it just needs a way to find you again.

**Past Me reminds. It never decides.**
