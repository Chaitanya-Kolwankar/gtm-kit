# Integrations

Setup and verification guide for wiring `gtm-kit` (Python stdlib `http.server` + `requests`) to external services.

## 1. LLM Providers

Env vars: `LLM_PROVIDER` (`mock` | `gemini` | `groq` | `openrouter`), `LLM_MODEL` (optional override). With no API key configured, the kit falls back to the offline `mock` provider.

### Gemini
- Key: Google AI Studio API key (`GEMINI_API_KEY`).
- Steps: Open Google AI Studio (`aistudio.google.com`), sign in, go to API keys, and create a key.
- Default model: `gemini-3.5-flash-lite`.
- Limits: Free tier available; check current limits in Google AI Studio.
- Verify: `curl -s "https://generativelanguage.googleapis.com/v1beta/models?key=$GEMINI_API_KEY" | head`

### Groq
- Key: Groq Cloud API key (`GROQ_API_KEY`).
- Steps: Sign in at `console.groq.com`, open API Keys, and create a new key.
- Default model: `openai/gpt-oss-120b`.
- Limits: Free tier, ~8k tokens/min; check current limits.
- Verify: `curl -s -H "Authorization: Bearer $GROQ_API_KEY" https://api.groq.com/openai/v1/models`

### OpenRouter
- Key: OpenRouter API key (`OPENROUTER_API_KEY`).
- Steps: Sign in at `openrouter.ai`, open Keys, and create a key.
- Model constraint: Only model IDs ending in `:free` are allowed; the kit refuses paid models.
- Limits: Free-model rate limits apply; check current limits on `openrouter.ai`.
- Verify: `curl -s -H "Authorization: Bearer $OPENROUTER_API_KEY" https://openrouter.ai/api/v1/auth/key`

## 2. Slack Incoming Webhook

- Key: Incoming webhook URL (`SLACK_WEBHOOK_URL`) for posting channel alerts.
- Steps:
  1. Open `api.slack.com/apps` and create a new app (From scratch).
  2. Enable **Incoming Webhooks** in the app settings.
  3. Click **Add New Webhook to Workspace**, pick the target channel, and copy the webhook URL.
- Behavior: The kit POSTs `{"text": "..."}`.
- Limits: Included on Slack free workspaces; check current limits for app/message quotas.
- Verify: `curl -X POST -H "Content-type: application/json" -d '{"text":"gtm-kit test"}' "$SLACK_WEBHOOK_URL"` (expect `ok`).

## 3. HubSpot Private App

- Key: Private App access token (`HUBSPOT_TOKEN`).
- Steps:
  1. In HubSpot, go to Settings -> Integrations -> Private Apps -> Create a private app.
  2. Under Scopes, enable `crm.objects.companies.read` and `crm.objects.companies.write`.
  3. Create the app and copy the token.
- Required custom company properties (create in Settings -> Properties -> Company properties before running live):
  - `gtm_score` (Number)
  - `gtm_why_now` (Single-line text)
  - `gtm_brief_url` (Single-line text)
  - Property names are configurable in `configs/<client>.json` under `sinks.crm_hubspot.properties`.
- Behavior: Searches companies by `domain`, then PATCHes existing records or creates new ones. Batch upsert cannot use `domain` as `idProperty`. Dry-run is the default; pass `--live` to write to HubSpot.
- Limits: Available on HubSpot free CRM; API rate limits apply (check current limits).
- Verify: Run a dry-run batch first, or check auth with `curl -s -H "Authorization: Bearer $HUBSPOT_TOKEN" "https://api.hubapi.com/crm/v3/objects/companies?limit=1"`.

## 4. Hunter and Apollo

- Keys: `HUNTER_API_KEY` and `APOLLO_API_KEY`.
- Steps:
  - Hunter: Sign in at `hunter.io`, open Dashboard -> API, and copy your API key.
  - Apollo: Sign in at `app.apollo.io`, go to Settings -> Integrations -> API, and create/copy an API key.
- Behavior: Both providers are stubs that only execute when their respective env var is set.
- Limits: Enrichment credits cost money; check your plan and current limits before enabling.
- Verify:
  - Hunter: `curl -s "https://api.hunter.io/v2/account?api_key=$HUNTER_API_KEY"`
  - Apollo: Test a single lookup or check your Apollo API dashboard for key status.

## 5. Clay

- Key: None required; the kit writes `out/<client>/clay_import.csv`.
- Columns: `domain`, `company_name`, `score`, `why_now`, `owner`, `hiring_signal`, `signal_text`, `country`, `industry`, `has_page`, `brief_path`.
- Import steps:
  1. In Clay, create a new table and choose Import from CSV.
  2. Upload `out/<client>/clay_import.csv` and set `domain` as the primary key.
- Columns to add next: Find decision-makers (people search by `domain` + target titles), work email waterfall, LinkedIn profile URL, and personalized opener generation.
- Limits: Depends on your Clay plan; check current limits.
- Verify: Confirm `out/<client>/clay_import.csv` exists with the expected header and populated rows.

## 6. Sequencers (Instantly, Smartlead)

- Key: None required; the kit writes `out/<client>/sequencer_import.csv` and does not send emails.
- Columns: `email`, `first_name`, `last_name`, `company_name`, `website`, `title`, `opener`, `domain`.
- Important: Mock contacts end in `.invalid` and must not be imported into a live sequencer. Filter out `.invalid` rows before uploading.
- Import steps: In Instantly or Smartlead, open your campaign -> Leads -> Import CSV, upload the filtered file, and map the columns (`opener` as a custom variable).
- Limits: Check current limits and sending quotas on your Instantly or Smartlead plan.
- Verify: Inspect `out/<client>/sequencer_import.csv` and confirm `.invalid` addresses are excluded before upload.

## 7. n8n

- Key: None required for local contract. Workflow JSON files live in `workflows/n8n/`.
- Start server: `python run.py serve --client demo` (binds `127.0.0.1`; `PORT` env defaults to `8787`).
- Live mode: The server only goes live if started with `--live`; otherwise `dry_run` is forced `true`.
- Endpoints:
  - `GET /health` — returns server health status.
  - `POST /run` — body `{"client":"demo","dry_run":true,"limit":3}`; returns batch summary JSON (`rows_in`, `duplicates_removed`, `unique`, `fetch_ok`, `fetch_failed`, `hiring_signals`, `briefs_written`, `elapsed_s`, `sinks[]`, `top[]`).
  - `POST /lead` — body `{"email","name","company_domain"?}`; returns `{"domain","score","owner","why_now","alerted","time_to_alert_ms"}` (or `skipped: true` with `skipped_reason` for free-mail addresses; `skipped_reason` is `""` for scored leads). `POST /run` returns the run summary; its `top` list has `domain`, `name`, `score`, `owner`, `why_now`.
  - `POST /outcome` — body `{"domain","stage","note"?,"client"?}`; stage is one of `contacted, replied, meeting, opportunity, won, lost, no_response`. Returns `{"ok":true,"domain","stage"}`, or HTTP 400 `{"ok":false,"error"}` for a bad stage. Feeds the signal report ([FEEDBACK.md](FEEDBACK.md)). A HubSpot deal-stage webhook (or an n8n node watching deal stage changes) can call this endpoint with the deal's company domain and a mapped stage; that glue is not built here.
- Docker note: n8n in Docker targets the host via `host.docker.internal`, but `gtm-kit` binds `127.0.0.1` only. Run n8n with host networking (`--network host`) or use an SSH/port-forward to reach `127.0.0.1:8787`.
- Limits: Self-hosted n8n is free; n8n Cloud has execution limits (check current limits).
- Verify: `curl -s http://127.0.0.1:8787/health`

## 8. Scheduled Runs (Cron & GitHub Actions)

Cron (daily at 08:00 UTC):
```cron
0 8 * * * cd /path/to/gtm-kit && python run.py batch --client demo --dry-run >> /var/log/gtm-kit.log 2>&1
```

GitHub Actions (`.github/workflows/gtm-batch.yml`):
```yaml
name: gtm-kit-batch
on:
  schedule:
    - cron: "0 8 * * *"
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - run: python run.py batch --client demo --dry-run
```
