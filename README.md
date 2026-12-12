# gtm-kit

A starter repo for GTM-engineering builds. Give it a list of company domains and a client config, and it
cleans and dedupes them into one account table, enriches them (homepage, contact waterfall), adds a real
hiring signal, scores them with a reason for every point, routes an owner, writes a research brief for the
best accounts, and hands the result to CSV, Clay, a sequencer, Slack and HubSpot. It also triages a single
inbound lead in seconds. It runs end to end with **zero API keys** (mock LLM, dry-run sinks), so a new build
starts from something that already works.

Python 3.11+. Dependencies: `requests`, `beautifulsoup4`, `python-dotenv`, `google-genai`. Everything else is
stdlib (SQLite, `http.server`, `unittest`, JSON configs).

## What it covers

Checklist from [docs/GTM_RESEARCH.md](docs/GTM_RESEARCH.md) section 2 (M = must show in a demo, N = nice to have).

| Component | Level | In this kit |
|---|---|---|
| Account data, normalise, dedupe | M | `core/normalise.py`, `core/db.py` (SQLite upsert keyed on domain) |
| Enrichment waterfall with coverage metrics | M | `enrich/` providers in config order, coverage per field and per provider |
| Explainable scoring | M | `score/rules.py`, weights and reasons in the config |
| One real signal | M | `sources/careers.py` (hiring) and `sources/page_probe.py` (missing public page) |
| AI research / personalisation | M | `research/brief.py`: strict JSON, validated, one retry |
| CRM sync | M | `sinks/crm_hubspot.py`: search by domain, update or create, dry-run payload |
| Routing | M | `score/routing.py`: country map or stable round-robin |
| Slack alerts | M | `sinks/slack.py`: "call X today because Y" |
| Orchestration | M | `inbound/server.py` (`POST /run`, `POST /lead`) plus n8n workflows in `workflows/n8n/` |
| Errors, retries, logging, idempotent re-runs | M | `core/http.py`, `core/llm.py`, every stage wrapped, upserts |
| Before/after metrics | M | `reporting/metrics.py`: coverage, duplicates, seconds per account, hours saved |
| Inbound triage / speed to lead | N | `inbound/triage.py`, reports `time_to_alert_ms` |
| Contacts and emails | N | `enrich/hunter.py`, `apollo.py` (stubs, key-gated), `mock.py` |
| Sequencer handoff | N | `sinks/sequencer_csv.py` (CSV only, nothing is sent) |
| Clay | N | `sinks/clay_csv.py` import file, see [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) |
| Feedback loop / outcomes | M | `feedback/outcomes.py`: log contacted > replied > meeting > opportunity > won (CLI, CSV, `POST /outcome`), score snapshot at contact |
| Signal report + suggested weights | M | `feedback/signal_report.py`: lift per reason / owner / band, verdicts, suggested weights (never auto-applied), see [docs/FEEDBACK.md](docs/FEEDBACK.md) |
| AI output checks | M | `research/brief_check.py`: briefs checked against their source text, "needs review" flag, prompt version stored |
| Reporting | N | offline HTML console (incl. Feedback tab) |
| Deliverability, dashboards | N | not built; describe them |

## Quickstart (no keys)

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py batch --client demo        # dry-run, mock LLM, fetches the demo domains
open out/demo/console.html                         # or xdg-open
venv/bin/python run.py inbound --client demo --lead '{"email":"jane@candis.io","name":"Jane"}'
venv/bin/python -m unittest                        # offline, uses local fixture HTML
```

Output lands in `out/<client>/`: `console.html`, `call_list_<date>.csv`, `clay_import.csv`,
`sequencer_import.csv`, `metrics.json`, `signal_report.md/json` (once outcomes exist), `briefs/*.md`, `payloads/*.json` (what Slack and HubSpot would receive),
`run.log`. The `demo` config is a fictional EU security-compliance vendor; the 20 demo domains are public
companies used as pretend accounts.

Feedback loop (details in [docs/FEEDBACK.md](docs/FEEDBACK.md)):

```bash
venv/bin/python run.py outcome --client demo --domain candis.io --stage meeting --note "booked via reply"
venv/bin/python run.py outcomes-import --client demo --csv outcomes.csv   # domain,stage,at?,note?
venv/bin/python run.py simulate-outcomes --client demo                    # FAKE data, labelled, demo only
venv/bin/python run.py report --client demo [--apply]                     # lift per reason, suggested weights
venv/bin/python run.py check-briefs --client demo [--no-llm]              # brief vs source text
```

Options: `--limit N`, `--no-llm` (template why-now, no briefs), `--dry-run` (default) or `--live`.
Serve the API: `venv/bin/python run.py serve --client demo` (binds 127.0.0.1, port from `PORT`, default 8787).

## Going live

1. `cp .env.example .env` and fill what you need (all optional): a free LLM key (`GEMINI_API_KEY`, `GROQ_API_KEY`
   or `OPENROUTER_API_KEY`) and set `LLM_PROVIDER`; `SLACK_WEBHOOK_URL`; `HUBSPOT_TOKEN`; `HUNTER_API_KEY`;
   `APOLLO_API_KEY`. How to get each: [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).
2. Run with `--live` to POST to Slack and HubSpot. Without it, payloads are only written to `out/<client>/payloads/`.
3. Free tiers only: OpenRouter paid models are refused.
4. Remove the `mock` provider from `enrichment.providers` for real runs (it adds clearly fake contacts).

## Starting a new build

Follow [docs/NEW_BUILD.md](docs/NEW_BUILD.md): copy `configs/template.json`, add a CSV, pick sinks, dry-run,
record the Loom. Design notes: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Layout

```
run.py                     CLI: batch | inbound | serve | outcome | outcomes-import | simulate-outcomes | report | check-briefs
configs/                   <client>.json (demo.json working example, template.json documented)
data/                      input CSVs (demo_accounts.csv); SQLite files are git-ignored
gtm_kit/
  core/                    config, db, llm (incl. mock), http, normalise, log
  sources/                 csv_in, homepage, page_probe, careers
  enrich/                  base, waterfall, homepage, mock, hunter, apollo
  score/                   rules, why_now, routing
  research/                brief, brief_check
  feedback/                outcomes, signal_report, commands, settings
  sinks/                   call_list_csv, clay_csv, sequencer_csv, slack, crm_hubspot
  inbound/                 triage, server
  reporting/               metrics, console
  pipeline.py              run_batch: the stages in order
tests/                     unittest + fixture HTML (offline)
docs/                      GTM_RESEARCH, ARCHITECTURE, NEW_BUILD, INTEGRATIONS, FEEDBACK
workflows/n8n/             n8n workflow exports that call the HTTP API
out/                       generated, git-ignored
```

## Design rules

- **Config-driven.** Everything client-specific lives in `configs/<client>.json`; code has no client names.
- **Dry-run by default.** Nothing is sent to Slack or a CRM unless you pass `--live` (and the server only goes live if started with `--live`).
- **Never crash.** Every stage, account, provider and sink is wrapped; failures are logged loudly and the run continues.
- **Idempotent.** Accounts are upserted by domain; owners are chosen by a stable hash; re-runs do not duplicate.
- **Metrics in every run.** Rows, duplicates, fetch failures, coverage, hiring signals, seconds per account, hours saved.
- **Zero-key path always works.** Mock LLM and mock contact provider, local fixtures in tests.

## Limitations

Hunter, Apollo and the live HubSpot path are written to the documented API shapes but untested without keys.
The kit scores from public homepage data only; there is no headcount or funding source.

MIT licensed, see [LICENSE](LICENSE).
