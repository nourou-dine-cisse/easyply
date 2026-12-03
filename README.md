# EasyPly

EasyPly is a standalone internship application tracker. It gives each student a private account, saves job-offer details before listings disappear, tracks application stages and follow-up reminders, and creates editable cover-letter drafts and stage-specific preparation prompts.

It uses FastAPI, SQLite, LangChain, and Google Gemini. Without a Gemini API key, or if Gemini fails, it clearly reports that it used the built-in local letter generator instead. The existing `Entrepreneurship` prototype remains unchanged.

## Run locally

Requires Python 3.10 or later.

```sh
cd easyply-app
cp -n .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open [http://localhost:8000](http://localhost:8000). The SQLite database is created as `easyply.db` next to `app.py`; override its location with `DATABASE_PATH`.

Add your private AI key to the `GOOGLE_API_KEY` entry in `.env`. Keep `.env` on your machine; it is excluded from Git and Docker images. The app reads it automatically.

For private testing, the default model is `gemini-3.6-flash`, which currently has a free tier. Daily request quotas reset at midnight Pacific time; per-minute limits reset sooner, and limits can change. When a quota is exhausted, EasyPly reports that it used its local draft instead. Google requires Paid Services when making Gemini API clients available to users in the EEA, Switzerland, or UK, so do not use the free tier for a public deployment there. See the [Gemini API terms](https://aistudio.google.com/docs/terms), [pricing](https://ai.google.dev/gemini-api/docs/pricing), and [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).

## Deploy on Vercel

1. Import the standalone EasyPly repository into Vercel and leave its root directory at `./`. If deploying from a parent monorepo instead, set the root directory to `easyply-app`. Vercel detects the FastAPI app in `app.py`; `vercel.json` bundles `index.html` with the function.
2. Create a project at [supabase.com](https://supabase.com). In **Project Settings -> Database -> Connection string**, copy the **Transaction pooler** URI (port 6543) and replace `[YOUR-PASSWORD]` with your database password. EasyPly creates its tables on first request (or run `supabase/schema.sql` in the SQL Editor) and enables row level security so the public Supabase API cannot read them.
3. Add these Environment Variables in **Project Settings -> Environment Variables**:
   - `DATABASE_URL` (the Supabase transaction pooler URI; required on Vercel)
   - `SECRET_KEY` (a fixed random string so user sessions persist across serverless cold starts)
   - `COOKIE_SECURE=true`
   - `GOOGLE_API_KEY` (optional, for Gemini cover-letter tailoring)
   - `GEMINI_MODEL=gemini-3.6-flash` (optional; this is the private-testing default)
4. Visit `/health` after deploying and verify it returns `{"status": "ok", "database": "postgres"}`.

## Run with Docker

```sh
cd easyply-app
docker compose up --build
```

Open [http://localhost:8000](http://localhost:8000). Docker Compose keeps the database in a persistent named volume.

For a public HTTPS deployment, set a private random `SECRET_KEY`, set `COOKIE_SECURE=true`, and attach persistent storage at `/data`. Configure the host to route requests to the container's `PORT` (default `8000`) and health-check `/health`.

## Included features

- Sign-up, sign-in, sign-out, and private per-account application data.
- Separate Overview, Applications, and Profile & account tabs.
- Offer import from pasted text or a public web link, with editable extracted details.
- Saved offer description and source link, company, role, location, and deadline.
- Search, stage filters, status tracking, and follow-up dates.
- Editable AI-assisted letter drafts after per-draft consent, with a clearly reported local fallback.
- Interview and next-step prompts that adapt to the application's stage.
- Password-confirmed account deletion that also removes the account's saved applications.
- Responsive interface, SQLite persistence, and a Docker deployment path.

AI-assisted drafts use your name, education, skills, achievements, and offer details only after you confirm. Your email, password, and private notes are not shared. If you decline, choose the local draft button instead. Offer-page imports fetch public HTTP(S) pages on standard web ports only. If a site blocks automated access, paste the offer text instead.

## Validate

```sh
pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```
