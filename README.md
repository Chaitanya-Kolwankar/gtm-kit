# gtm-kit

A starter repo for GTM-engineering builds. Give it a list of company domains and a client config, and it
cleans and dedupes them into one account table, enriches them (homepage, contact waterfall), adds a real
hiring signal, scores them with a reason for every point, routes an owner, writes a research brief for the
best accounts, and hands the result to CSV, Clay, a sequencer, Slack and HubSpot. It also triages a single
inbound lead in seconds. It runs end to end with **zero API keys** (mock LLM, dry-run sinks), so a new build
starts from something that already works.

Python 3.11+. Installable with pip (`gtm-kit` command and a small Python API). Dependencies: `requests`, `beautifulsoup4`, `python-dotenv`, `google-genai`. Everything else is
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
| Reporting | N | offline HTML dashboard (GTM Console, pitch and ops modes, Feedback view once outcomes exist) |
| Deliverability, dashboards | N | not built; describe them |

## Install

```bash
pip install git+https://github.com/Chaitanya-Kolwankar/gtm-kit      # gives you the `gtm-kit` command
# or, from a clone:  pip install .   (editable: pip install -e .)
gtm-kit --help
```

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

Everything below also works as `gtm-kit <command>` once installed (`python run.py` is a shim for it).
Options: `--limit N`, `--no-llm` (template why-now, no briefs), `--dry-run` (default) or `--live`.
Serve the API: `venv/bin/python run.py serve --client demo` (binds 127.0.0.1, port from `PORT`, default 8787).

## Use it as an engine in your own project

gtm-kit holds no client data. A host project `pip install`s it and keeps its own config, CSV and outputs:

```
my-gtm-project/
  configs/acme.json        copy of gtm-kit's configs/template.json, filled in
  data/acme_accounts.csv   a CSV with a `domain` column (input_csv in the config points here)
  .env                     optional keys (LLM_PROVIDER, GEMINI_API_KEY, SLACK_WEBHOOK_URL, ...)
  out/acme/                generated: console.html, call list CSV, briefs, metrics.json, payloads/
  data/acme.db             generated: the SQLite account table
```

```bash
cd my-gtm-project
gtm-kit batch --client acme                  # dry-run, writes out/acme/console.html
gtm-kit batch --client acme --live           # really POST to Slack / the CRM (needs keys)
gtm-kit --root /path/to/my-gtm-project batch --client acme     # from any folder
```

The project root is the current directory, `--root PATH`, or the `GTM_KIT_ROOT` environment variable (in that
order of precedence: `--root`, `GTM_KIT_ROOT`, cwd). Configs, CSV paths, `.env`, `data/` and `out/` are all resolved
against it, never against the installed package. `--client` takes a name (`<root>/configs/<name>.json`) or a path
to a JSON file.

Python API:

```python
from gtm_kit import load_config, run_batch

cfg = load_config("acme")                 # a client name, or a path to a JSON file; root= overrides the project root
metrics = run_batch(cfg, dry_run=True)    # limit=N, use_llm=False are optional; returns the metrics dict
print(metrics["console"])                 # path of out/acme/console.html
```

`run_batch(client, dry_run=True, limit=None, use_llm=True, root=None, data_root=None)` accepts a name, a path or a
loaded config. Other entry points (`gtm_kit.inbound.triage.process_lead`, `gtm_kit.feedback`) take the same config.

## Dashboard (GTM Console)

`out/<client>/console.html` is one self-contained file: no network requests, opens from `file://` or over http,
all data embedded as escaped JSON. Views (keys 1 to 6):

| Key | View | What it shows |
|---|---|---|
| 1 | Context | the client's problems (their words), the spec, next steps |
| 2 | Setup | input list with duplicates highlighted, scoring rules and points, enrichment order, outputs and their mode (file, dry-run, live, skipped), routing |
| 3 | Run | animated replay of the real run: rows in, duplicates out, per-account fetch (failures included), careers hiring-signal check, scoring, briefs and their check result |
| 4 | Call list | ranked accounts with owner, hiring signal, brief check status; filters for owner, hiring signal, industry and market; sortable columns; click a row for reasons and the brief |
| 5 | Briefs | one card per brief with its check status and issues, and a Copy email button |
| 6 | Feedback | only when outcomes exist: funnel, per-reason verdicts, suggested weights, a SIMULATED banner for fake data |

Space plays the run, N toggles speaker notes (generated from the run's data), H hides the key hint, Esc closes the
side drawer. All copy comes from the config: `story.problems`, `story.spec`, `story.next_steps`, `story.intro`,
`story.signoff`, `seller.name`, `console.title/subtitle`; the rules table is derived from the scoring config.

`dashboard.mode` in the config picks the audience:

- `pitch` (default): clean and customer-facing. No file paths, timings, run duration or seconds per account, no
  provider or model names except a small `AI: <provider>` pill. Ops data is left out of the embedded JSON, not just hidden.
- `ops`: adds file paths, stage timings, per-source enrichment fills, raw reason strings, sink details and the model name.

Run duration and seconds per account always stay in `metrics.json`.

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
run.py                     shim for gtm_kit/cli.py (same as the `gtm-kit` command)
pyproject.toml             packaging: `pip install .`, console script `gtm-kit`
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
  cli.py                   gtm-kit command: batch | inbound | serve | outcome | outcomes-import | simulate-outcomes | report | check-briefs
  reporting/               metrics, console (dashboard), console_assets (its HTML/CSS/JS)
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
