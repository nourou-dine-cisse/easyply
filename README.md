# EasyPly

EasyPly is a standalone internship application tracker. It gives each student a private account, saves job-offer details before listings disappear, tracks application stages and follow-up reminders, and creates editable cover-letter drafts and stage-specific preparation prompts.

It uses FastAPI, SQLite, LangChain, and Cloudflare Workers AI. Without Cloudflare credentials, or if the provider fails, it reports that it used the built-in local parser or letter generator instead. The existing `Entrepreneurship` prototype remains unchanged.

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

Add your Cloudflare account ID and API token to `.env`. Keep `.env` on your machine; it is excluded from Git and Docker images. The default model is `@cf/openai/gpt-oss-20b`; override it with `CLOUDFLARE_MODEL` if needed.

Cloudflare Workers AI currently includes a free daily allocation of 10,000 Neurons, which resets at 00:00 UTC. At the listed GPT-OSS 20B rates, a rough example of 2,500 input/150 output tokens per extraction and 3,500 input/350 output tokens per letter works out to about 200 extractions, 135 letters, or 80 complete extract-and-letter workflows per day. These are estimates, not limits: offer/profile length, model reasoning, retries, and pricing changes affect usage. Check Cloudflare's [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) and dashboard for current rates and usage. Both features fall back locally if the AI is unavailable. Always review extracted details and generated letters before using them.

## Deploy on Vercel

1. Import the standalone EasyPly repository into Vercel and leave its root directory at `./`. If deploying from a parent monorepo instead, set the root directory to `easyply-app`. Vercel detects the FastAPI app in `app.py`; `vercel.json` bundles `index.html` with the function.
2. Create a project at [supabase.com](https://supabase.com). In **Project Settings -> Database -> Connection string**, copy the **Transaction pooler** URI (port 6543) and replace `[YOUR-PASSWORD]` with your database password. EasyPly creates its tables on first request (or run `supabase/schema.sql` in the SQL Editor) and enables row level security so the public Supabase API cannot read them.
3. Add these Environment Variables in **Project Settings -> Environment Variables**:
   - `DATABASE_URL` (the Supabase transaction pooler URI; required on Vercel)
   - `SECRET_KEY` (a fixed random string so user sessions persist across serverless cold starts)
   - `COOKIE_SECURE=true`
   - `CLOUDFLARE_ACCOUNT_ID` (optional; enables AI features)
   - `CLOUDFLARE_API_TOKEN` (optional; enables AI features)
   - `CLOUDFLARE_MODEL=@cf/openai/gpt-oss-20b` (optional)
4. Visit `/health` after deploying and verify it returns `{"status": "ok", "database": "postgres"}`.

The Vercel function allows up to 60 seconds for an AI request. If Cloudflare still times out or rejects a request, EasyPly reports the failure and keeps its local draft or extraction available.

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
- Optional AI-first offer-field extraction after opt-in, with the existing local parser as fallback.
- Editable AI-assisted letter drafts after per-draft consent, with a clearly reported local fallback.
- Interview and next-step prompts that adapt to the application's stage.
- Password-confirmed account deletion that also removes the account's saved applications.
- Responsive interface with English/French language selection and a persistent night-mode preference.
- SQLite persistence and a Docker deployment path.

AI offer extraction sends the pasted or fetched offer text to Cloudflare only when you click **Extract with AI**; the existing local parser is used when you click **Extract locally** or when AI fails. For AI-assisted drafts, your name, education, skills, achievements, and offer details are shared only after you confirm. Your email, password, and private notes are not shared. Offer-page imports fetch public HTTP(S) pages on standard web ports only. If a site blocks automated access, paste the offer text instead.

## Validate

```sh
pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```
