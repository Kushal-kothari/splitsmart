# SplitSmart

Item-level group expense splitting. Upload a receipt photo, Claude's vision API
extracts the line items, group members mark which items they consumed, and the
app computes a minimal set of who-pays-whom settlements across every expense
in the group.

See [PLANNING.md](PLANNING.md) for the full design doc, data model, and the
trade-offs behind each decision.

## Stack

Flask + htmx (server-rendered, no SPA build step) + PostgreSQL/SQLAlchemy +
Alembic migrations + passwordless email OTP + Claude vision for receipt
extraction.

## Local development

```bash
python -m venv .venv
.venv/Scripts/activate        # .venv/bin/activate on macOS/Linux
pip install -r requirements.txt -r requirements-dev.txt

cp .env.example .env          # then fill in ANTHROPIC_API_KEY at minimum
```

By default `DATABASE_URL` is unset and the app falls back to a local SQLite
file, and `EMAIL_BACKEND=console` prints OTP codes to the terminal instead of
sending real email — so you can run the whole flow with just an Anthropic API
key.

```bash
export FLASK_APP=wsgi.py      # $env:FLASK_APP="wsgi.py" in PowerShell
flask db upgrade              # create tables
flask run                     # http://localhost:5000
```

Run the tests:

```bash
pytest -q
ruff check app tests
```

## Production setup

Three external services, chosen and priced in the design discussion:

| Concern | Provider | Why |
|---|---|---|
| Object storage (receipt photos) | Cloudflare R2 | S3-compatible API, no egress fees, free tier doesn't expire |
| Transactional email (OTP codes) | Resend | Simple API, generous free tier, real deliverability |
| Hosting (app + Postgres) | Railway | One-click Postgres, simple env var management |

### 1. Cloudflare R2 (receipt storage)

1. Cloudflare dashboard → R2 → Create bucket. Name it e.g. `splitsmart-receipts`.
2. R2 → Manage API Tokens → create a token with **Object Read & Write**
   permission scoped to that bucket. Note the **Access Key ID** and
   **Secret Access Key** — the secret is shown once.
3. Note your account ID; the S3-compatible endpoint is
   `https://<account_id>.r2.cloudflarestorage.com`.
4. Enable public access on the bucket (R2 → bucket → Settings → Public
   Access) to get a `https://pub-xxxx.r2.dev` URL, or attach a custom domain.
5. Set in your deploy environment:
   ```
   STORAGE_BACKEND=s3
   S3_BUCKET=splitsmart-receipts
   S3_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com
   S3_ACCESS_KEY_ID=<access key id>
   S3_SECRET_ACCESS_KEY=<secret access key>
   S3_PUBLIC_BASE_URL=https://pub-xxxx.r2.dev
   ```

### 2. Resend (OTP email)

1. Sign up at Resend, verify a sending domain (or use their shared test
   domain while testing with your own verified address).
2. Create an API key.
3. Set:
   ```
   EMAIL_BACKEND=resend
   RESEND_API_KEY=<api key>
   EMAIL_FROM=SplitSmart <noreply@yourdomain.com>
   ```

### 3. Railway (app + Postgres)

1. New Project → Deploy from GitHub repo (this repo).
2. Add a Postgres plugin to the project; Railway injects `DATABASE_URL`
   automatically — no need to set it manually.
3. In the app service's Variables tab, set:
   ```
   SECRET_KEY=<random value, e.g. `python -c "import secrets; print(secrets.token_hex(32))"`>
   ANTHROPIC_API_KEY=<your key>
   ANTHROPIC_MODEL=claude-sonnet-4-5
   TRUST_PROXY=true
   SESSION_COOKIE_SECURE=true
   ```
   plus the R2 and Resend variables from above.
4. Railway detects the `Procfile` (`web: gunicorn wsgi:app`). If the
   `release: flask db upgrade` phase doesn't run automatically on your plan,
   run it once manually: `railway run flask db upgrade`.
5. Every subsequent push to the connected branch redeploys automatically.

## Demo script (interview walkthrough)

1. Sign in with email OTP (two browser profiles/incognito windows to play
   two different people).
2. Create a group as "Alice"; share the invite link; join as "Bob" in the
   second window.
3. Alice uploads a receipt photo — show the Claude-extracted items land in
   an editable review form, tweak one, finalize.
4. Both Alice and Bob mark which items they consumed via the live htmx
   item-selection UI; point out the running per-member total updating
   without a page reload.
5. Add a second expense paid by Bob to show cross-expense netting.
6. Open the settlement summary — walk through the greedy debt-simplification
   result, and mention the NP-hardness caveat documented in
   `app/services/settlement.py`.
7. Mark a settlement as paid; show the ledger updates.
