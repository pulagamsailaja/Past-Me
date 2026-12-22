# Deploying Past Me

**Live:** frontend [past-me-virid.vercel.app](https://past-me-virid.vercel.app), API [past-me-backend.onrender.com/health](https://past-me-backend.onrender.com/health) (deployed 21 Dec 2026).

| Part | Host | Plan | Why |
| --- | --- | --- | --- |
| Frontend (React + Vite) | **Vercel** | Hobby (free) | Detects Vite, builds on every push, preview URL per pull request, always on |
| Backend (FastAPI in Docker) | **Render** | Free web service | Builds straight from `backend/Dockerfile`, no credit card, `/health` check, deploys only after CI passes |
| Database + Auth | **Supabase** | Existing project | Unchanged |

## Why Render, and how the backend fits in 512 MB

Free tiers checked in December 2026:

| Host | Free offer | RAM | Catch |
| --- | --- | --- | --- |
| **Render** | Free web service, no card | 512 MB, 0.1 CPU | Sleeps after 15 min idle; about 1 min to wake |
| Railway | Free plan with monthly usage credit | 0.5 GB per service | Sleeps when idle; credit-metered |
| Fly.io | New Free plan; meaningful credit needs a card | Per machine, billed from credit | Card for anything beyond a small credit |

All three give about 512 MB. PyTorch with MiniLM loaded needed about 410 MB, which left no room for the API, so on Day 5 production ran with the model switched off and summarized only from the embeddings the browser stores with each journal.

**Day 6: the model runs on ONNX Runtime instead of PyTorch.** The server uses the official ONNX export of all-MiniLM-L6-v2 (fp32) with `onnxruntime` and `tokenizers`: same tokenization (256 tokens), mean pooling over real tokens, normalization. PyTorch is no longer in the image. Measured on 22 Dec 2026 under a 512 MB Docker limit:

| | PyTorch (before) | ONNX Runtime (after) |
| --- | --- | --- |
| Docker image (disk / download) | 2.37 GB / 559 MB | 700 MB / 209 MB |
| API cold start until `/health` | 12.8 s | 2.3 s |
| API memory with the model loaded | 407.9 MiB | 204.8 MiB |
| Model load | 9.74 s | 0.75 s |
| Peak while embedding 16 long journals | 412 MB | 310.6 MB |
| 16 long journals | 1.46 s (all cores) | 2.76 s (1 thread, 173 ms each) |
| Matches SentenceTransformers | reference | cosine 1.00000 |

ONNX Runtime is pinned to one thread because Render's free plan has 0.1 CPU. The 8-bit quantized export was tested and rejected: on short text ("ok") its cosine similarity fell to 0.962.

With the model this small, production embeds on the server again (`LOAD_MODEL_ON_STARTUP=true`, `EMBED_MISSING_ENTRIES=true`): journals without a stored vector are embedded for themes, and `POST /embeddings/backfill` saves vectors for a signed-in user's own old journals.

- The browser already creates and stores an embedding with every journal (`memoryAI.ts`), so `/summary/week` works from stored vectors.
- `LOAD_MODEL_ON_STARTUP=false` and `EMBED_MISSING_ENTRIES=false` (set in `render.yaml`). An old entry without a stored vector is still counted, just left out of themes.
- The model is still baked into the image, so a bigger instance or local Docker can turn both back on.

Measured: the API in this mode peaks at **about 77 MB** of memory, and `torch` is never imported.

**Cold start:** a sleeping free service wakes in about a minute. The frontend pings `/health` as soon as someone signs in, so the API is usually awake by the time they open **This week**. If it isn't, the page says it's waking up after 4 seconds.

## 1. Backend on Render

1. Sign in at [render.com](https://render.com) with GitHub.
2. **New → Blueprint**, pick `pulagamsailaja/Past-Me`. Render reads `render.yaml` and proposes the `past-me-backend` web service on the **Free** plan.

   Creating it with **New → Web Service** instead works too: Language **Docker**, Root Directory `backend`, Dockerfile Path `./Dockerfile`, Health Check Path `/health`, and the five environment variables from `render.yaml`. Key names must match exactly (`CORS_ORIGINS`, with the S).
3. Fill in the three secrets Render asks for:
   - `SUPABASE_URL`: Supabase → Project Settings → API → Project URL
   - `SUPABASE_ANON_KEY`: the anon/publishable key (never the service role key)
   - `CORS_ORIGINS`: for now `http://localhost:5173`. The Vercel URL is added in step 3 below.
4. **Apply.** The first build takes several minutes (CPU PyTorch and the model are baked in).
5. When it says **Live**, open `https://<your-service>.onrender.com/health`. Expect:
   ```json
   {"status":"ok","model_loaded":false,"embeds_missing_entries":false}
   ```

## 2. Frontend on Vercel

1. Sign in at [vercel.com](https://vercel.com) with GitHub, **Add New → Project**, import `Past-Me`.
2. **Root Directory:** `frontend`. Vercel detects Vite (build `npm run build`, output `dist`).
3. **Environment Variables** (Production and Preview):
   - `VITE_SUPABASE_URL`: same Project URL
   - `VITE_SUPABASE_ANON_KEY`: same anon key
   - `VITE_API_URL`: the Render URL, e.g. `https://past-me-backend.onrender.com` (no trailing slash)
4. **Deploy**, then note the production URL, e.g. `https://past-me.vercel.app`.

`VITE_` variables are baked into the JavaScript at build time. After changing one, redeploy.

## 3. Connect them

1. **Render → past-me-api → Environment:** set `CORS_ORIGINS` to the exact Vercel origin plus localhost, comma-separated, no trailing slashes:
   ```
   https://past-me.vercel.app,http://localhost:5173
   ```
   Save; Render restarts the service.
2. **Supabase → Authentication → URL Configuration:**
   - **Site URL:** `https://past-me.vercel.app`
   - **Redirect URLs:** add `https://past-me.vercel.app/**` and `http://localhost:5173/**`

   These matter only if an email ever contains a link.

3. **Email codes instead of links (live).** Supabase only allows editing email templates with **custom SMTP**, so:
   - **Gmail app password:** with 2-Step Verification on, create one at myaccount.google.com/apppasswords.
   - **Authentication → Emails → SMTP Settings:** Enable custom SMTP; Host `smtp.gmail.com`; Port `465`; Username and Sender email = the same Gmail address; Password = the app password (no spaces); Sender name `Past Me`. Custom SMTP also raises Supabase's auth email limit to 30 per hour.
   - **Authentication → Sign In / Providers → Email → Confirm email: on.**
   - Replace the **Confirm signup** template with:
   - **Subject:** `{{ .Token }} is your Past Me code`
   - **Body:**
     ```html
     <h2>Welcome to Past Me</h2>
     <p>Your code is:</p>
     <p style="font-size:28px;font-weight:700;letter-spacing:6px">{{ .Token }}</p>
     <p>Type it into the Past Me sign-up page. It expires in an hour.</p>
     ```
   After **Create Account**, the app asks for this code and calls `supabase.auth.verifyOtp({ email, token, type: "email" })`. A login before confirming sends a fresh code. A new code can be requested once a minute.

   Replace the **Reset password** template the same way, so **Forgot password?** also uses a code:
   - **Subject:** `{{ .Token }} is your Past Me reset code`
   - **Body:**
     ```html
     <h2>Reset your Past Me password</h2>
     <p>Your code is:</p>
     <p style="font-size:28px;font-weight:700;letter-spacing:6px">{{ .Token }}</p>
     <p>If you didn't ask for this, you can ignore this email. Your password stays the same.</p>
     ```
   The app sends it with `resetPasswordForEmail`, checks it with `verifyOtp({ email, token, type: "recovery" })`, then saves the new password with `updateUser`. The sign-in screen stays open until the new password is saved, even though a verified code already signs the person in.

## 4. Smoke test the live site

Use a private window, so nothing cached from local development is used.

1. Open the Vercel URL and **sign up** with a new address (a Gmail `+alias` works). An email from **Past Me** brings a 6-digit code; type it and the journal opens.
2. **Write a journal** and save it.
3. Open **This week**: the journal appears in the counts and as a theme.
4. **F12 → Network → Fetch/XHR**, filter `summary`, click ‹ then ›:
   - `week?start=…&tz=…` returns **200**
   - Request headers include `Authorization: Bearer …`
   - The Console shows **no CORS errors**
5. Phone size (Ctrl+Shift+M, iPhone 12 Pro): the **New Journal** button and all 4 tabs are visible and tappable.

## Smoke test results

| Date | Check | Result |
| --- | --- | --- |
| 2026-12-21 | Render build | CPU-only torch reused, model baked in, server listened on Render's `PORT` 10000, `/health` 200 |
| 2026-12-21 | `/health` | `{"status":"ok","model_loaded":false,"embeds_missing_entries":false}` |
| 2026-12-21 | CORS preflight from the live origin | `200`, `access-control-allow-origin: https://past-me-virid.vercel.app`, `Authorization` allowed |
| 2026-12-21 | New account on the live site, journals, This week | 2 journals, 2 days, 1 theme quoted from the entry |
| 2026-12-21 | `GET /summary/week?...&tz=America%2FChicago` from the live site | `200 OK`; the endpoint requires a valid bearer token, so the token was sent and verified |
| 2026-12-21 | Phone size on the live site | New Journal, Browse past journals and all 4 tabs visible |
| 2026-12-21 | Sign-up with an emailed code (Gmail SMTP) | Code arrived from Past Me; typing it created the account and opened the journal |
| 2026-12-21 | Forgot password with an emailed code | Reset code arrived; new password saved; logging in with the new password worked |

**Lesson from the first run:** the backend env var was first entered as `CORS_ORIGIN` (no S). The app ignored it and allowed only localhost, so the browser blocked the live site with a CORS error, which `fetch` reports as a plain network failure. The browser console names the real cause; an `OPTIONS` request with `curl` confirms the fix:

```powershell
curl.exe -i -X OPTIONS "https://past-me-backend.onrender.com/summary/week" -H "Origin: https://past-me-virid.vercel.app" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: authorization"
```

**Lesson from the SMTP setup:** the first sign-up returned `500`. Supabase's Auth logs (Logs → Auth) showed the real cause, `lookup smtp.<name>.com: no such host`: the **Host** box held a made-up address instead of `smtp.gmail.com`. When sign-up fails with SMTP on, check the Auth logs first.

## Updating

- Push to `main`: Vercel rebuilds the frontend; Render rebuilds the backend after GitHub Actions pass (`autoDeployTrigger: checksPass`), and only when files under `backend/` changed.
- Pull requests get a Vercel preview URL. To let a preview call the API, add its origin to `CORS_ORIGINS`.
