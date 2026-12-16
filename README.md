# gtm-kit

> **A config-driven engine for GTM-engineering builds. Give it a list of company domains and a client config, and it hands back a ranked call list with a reason for every point, research briefs for the best accounts, files for your tools and an offline dashboard. It runs end to end with zero API keys.**

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-unittest%2C%20offline-2ea44f)
![Zero keys](https://img.shields.io/badge/runs%20with-zero%20API%20keys-orange)
![Dry run](https://img.shields.io/badge/default-dry--run-lightgrey)
![License](https://img.shields.io/badge/license-MIT-blue)

---

## Why it exists

Every outbound team hits the same three problems:

| Problem | What gtm-kit does about it |
|---|---|
| 🗂️ Account data is scattered across spreadsheets, CRM exports and inboxes | Cleans and dedupes everything into **one SQLite account table**, upserted by domain |
| 🎯 Reps don't know who to call today, or why | **Explainable scoring**: every point has a written reason, plus a "why now" line and an owner |
| ✍️ Research and first emails are done by hand | **Strict-JSON research briefs** for the top accounts, checked against the source text |

A new client build starts from something that already works: copy a config, point it at a CSV, run.

---

## At a glance

```mermaid
flowchart LR
    IN["📄 Domains CSV<br/>+ client config"] --> K["⚙️ gtm-kit"]
    K --> O1["📋 Ranked call list"]
    K --> O2["📝 Briefs + first email"]
    K --> O3["🧩 Clay + sequencer CSVs"]
    K --> O4["💬 Slack alert<br/>🏢 HubSpot update"]
    K --> O5["🖥️ GTM Console<br/>(offline HTML)"]
    K --> O6["📈 metrics.json"]
```

- **Zero-key path always works:** a mock LLM and dry-run sinks, so a fresh clone runs in a minute.
- **Dry-run by default:** nothing reaches Slack or a CRM unless you pass `--live`.
- **Never crashes:** every stage, account, provider and sink is wrapped; failures are logged and the run continues.
- **Config-driven:** everything client-specific lives in `configs/<client>.json`; the code has no client names.

---

## How it works

### The full system

```mermaid
flowchart LR
    CSV[Input CSV] --> N[normalise + dedupe]
    N --> S[sources: homepage,<br/>page probe, careers signal]
    S --> E[enrichment waterfall:<br/>homepage, hunter, apollo, mock]
    E --> DB[(SQLite accounts<br/>upsert by domain)]
    DB --> R[score rules + why-now<br/>+ routing]
    R --> B[research briefs, top N]
    B --> BC[brief check<br/>vs source text]
    BC --> K{sinks}
    R --> K
    K --> C1[call list CSV]
    K --> C2[Clay CSV]
    K --> C3[sequencer CSV]
    K --> SL[Slack webhook]
    K --> HS[HubSpot companies]
    K --> M[metrics + HTML console]

    F[Form / n8n webhook] -->|POST /lead| T[inbound triage]
    T --> S
    R -.same score + route.-> T
    T --> SL

    K -.reps work the list.-> O[(outcomes: contacted,<br/>replied, meeting...)]
    CRM[CRM deal-stage webhook / n8n] -->|POST /outcome| O
    O --> SR[signal report:<br/>lift per reason]
    SR -.suggested weights,<br/>reviewed by hand.-> R

    SCH[n8n schedule / cron] -->|POST /run| P[run_batch]
    P --> N
```

### One batch run, step by step (`gtm_kit/pipeline.py`)

```mermaid
sequenceDiagram
    autonumber
    participant CLI as gtm-kit batch
    participant SRC as Sources + enrich
    participant DB as SQLite
    participant SC as Score + route
    participant AI as LLM (or mock)
    participant SK as Sinks
    participant UI as Console

    CLI->>SRC: read CSV, normalise, dedupe
    loop each account
        SRC->>SRC: fetch homepage, probe public page,<br/>check careers page, enrichment waterfall
        SRC->>DB: upsert by domain
    end
    DB->>SC: accounts
    SC->>AI: "why now" line (template fallback)
    SC->>DB: score, reasons, owner
    DB->>AI: top N: strict-JSON brief
    AI-->>DB: brief, validated, one retry
    DB->>AI: check each brief against its source text
    AI-->>DB: pass, or "needs review"
    DB->>SK: call list, Clay, sequencer, Slack, HubSpot<br/>(payload files unless --live)
    SK->>UI: metrics.json + console.html
```

1. **Ingest + enrich:** read the CSV, normalise and dedupe; per account fetch the homepage, probe for the public page
   the client cares about (for example a trust page), check the careers page for hiring keywords, run the enrichment
   waterfall in config order, upsert by domain.
2. **Score + route:** rules and weights from the config, a written reason for each point, a why-now line (LLM with a
   template fallback), and an owner (country map, or a stable round-robin by domain hash).
3. **Research:** a strict-JSON brief for the top N, validated, with one retry.
4. **Brief check:** each brief is checked against its source text; a failure is marked "needs review", never blocking.
5. **Sinks:** every enabled sink runs; a failing sink is logged and reported, never fatal.
6. **Metrics + console:** coverage, duplicates, fetch failures, hiring signals, seconds per account, hours saved.

### Inbound speed to lead

```mermaid
flowchart LR
    L["📨 Lead<br/>email, name,<br/>company_domain?"] --> V{valid email?}
    V -- no --> X1[skipped, with a reason]
    V -- yes --> D{free-mail domain?<br/>gmail, outlook...}
    D -- yes --> X2[skipped: no company to score]
    D -- no --> P["same enrich + score + route<br/>as the batch run"]
    P --> U[(upsert, source = inbound)]
    U --> A["💬 Slack alert<br/>+ time_to_alert_ms"]
```

A form lead and a CSV row go through the identical code, so they're scored the same way.

### The weekly feedback loop

```mermaid
flowchart LR
    W[Reps work the call list] --> LOG["Log outcomes<br/>CLI, CSV import or POST /outcome<br/>contacted → replied → meeting → opportunity → won"]
    LOG --> REP["Signal report<br/>meeting rate + lift per reason,<br/>owner and score band"]
    REP --> V["Verdicts<br/>scale · keep · fix · kill<br/>· too few to judge"]
    V --> SW["Suggested weights<br/>written to a file,<br/>never auto-applied"]
    SW -->|you review and copy| CFG[configs/client.json]
    CFG --> W
```

Details: [docs/FEEDBACK.md](docs/FEEDBACK.md).

---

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
| Orchestration | M | `inbound/server.py` (`POST /run`, `POST /lead`, `POST /outcome`) plus n8n workflows in `workflows/n8n/` |
| Errors, retries, logging, idempotent re-runs | M | `core/http.py`, `core/llm.py`, every stage wrapped, upserts |
| Before/after metrics | M | `reporting/metrics.py`: coverage, duplicates, seconds per account, hours saved |
| Feedback loop / outcomes | M | `feedback/outcomes.py`: log contacted > replied > meeting > opportunity > won, score snapshot at contact |
| Signal report + suggested weights | M | `feedback/signal_report.py`: lift per reason / owner / band, verdicts, suggested weights (never auto-applied) |
| AI output checks | M | `research/brief_check.py`: briefs checked against their source text, "needs review" flag, prompt version stored |
| Inbound triage / speed to lead | N | `inbound/triage.py`, reports `time_to_alert_ms` |
| Contacts and emails | N | `enrich/hunter.py`, `apollo.py` (key-gated), `mock.py` |
| Sequencer handoff | N | `sinks/sequencer_csv.py` (CSV only, nothing is sent) |
| Clay | N | `sinks/clay_csv.py` import file, see [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) |
| Reporting | N | offline HTML dashboard (GTM Console, pitch and ops modes, Feedback view once outcomes exist) |
| Deliverability, dashboards | N | not built; described only |

---

## Quickstart (no keys)

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python run.py batch --client demo        # dry-run, mock LLM, fetches the demo domains
open out/demo/console.html                         # or xdg-open on Linux
venv/bin/python run.py inbound --client demo --lead '{"email":"jane@candis.io","name":"Jane"}'
venv/bin/python -m unittest                        # offline, uses local fixture HTML
```

The `demo` config is a fictional EU security-compliance vendor; the 20 demo domains are public companies used as
pretend accounts.

### What lands in `out/<client>/`

| File | What it is |
|---|---|
| `console.html` | the GTM Console dashboard, one offline file |
| `call_list_<date>.csv` | ranked accounts with score, reasons, owner, hiring signal, brief status |
| `briefs/*.md` | research brief + first email for the top N |
| `clay_import.csv`, `sequencer_import.csv` | import files for Clay and your sequencer (nothing is sent) |
| `payloads/*.json` | exactly what Slack and HubSpot would receive |
| `metrics.json` | coverage, duplicates, timings, hours saved |
| `signal_report.md` / `.json` | lift per reason and suggested weights, once outcomes exist |
| `run.log` | one line per account and stage |

### Commands

| Command | What it does |
|---|---|
| `batch` | run the full pipeline on the client's CSV |
| `inbound --lead '{...}'` | triage one inbound lead |
| `serve` | HTTP API on 127.0.0.1 (`POST /run`, `POST /lead`, `POST /outcome`, `GET /health`), port from `PORT`, default 8787 |
| `outcome --domain x.com --stage meeting` | log what happened to one account |
| `outcomes-import --csv file.csv` | import outcomes (`domain,stage,at?,note?`) |
| `simulate-outcomes` | write clearly labelled FAKE outcomes, demo only |
| `report [--apply]` | weekly signal report: lift per reason, suggested weights |
| `check-briefs [--no-llm]` | check written briefs against their source text |

Shared options: `--client <name or path>`, `--limit N`, `--no-llm` (template why-now, no briefs), `--dry-run`
(default) or `--live`. `python run.py` is a shim for the `gtm-kit` command.

---

## Install it as an engine

```bash
pip install git+https://github.com/Chaitanya-Kolwankar/gtm-kit      # gives you the `gtm-kit` command
# or, from a clone:  pip install .   (editable: pip install -e .)
gtm-kit --help
```

gtm-kit holds no client data. A host project installs it and keeps its own config, CSV and outputs:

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
gtm-kit batch --client acme                                 # dry-run, writes out/acme/console.html
gtm-kit batch --client acme --live                          # really POST to Slack / the CRM (needs keys)
gtm-kit --root /path/to/my-gtm-project batch --client acme  # from any folder
```

The project root is `--root PATH`, then the `GTM_KIT_ROOT` environment variable, then the current directory.
Configs, CSV paths, `.env`, `data/` and `out/` are resolved against it, never against the installed package.

```python
from gtm_kit import load_config, run_batch

cfg = load_config("acme")                 # a client name, or a path to a JSON file; root= overrides the project root
metrics = run_batch(cfg, dry_run=True)    # limit=N, use_llm=False are optional; returns the metrics dict
print(metrics["console"])                 # path of out/acme/console.html
```

[gtm-call-list-pipeline](https://github.com/Chaitanya-Kolwankar/gtm-call-list-pipeline) is a real product built this way.

---

## The GTM Console

`out/<client>/console.html` is one self-contained file: no network requests, opens from `file://` or over http,
all data embedded as escaped JSON.

| Key | View | What it shows |
|---|---|---|
| `1` | Context | the client's problems (their words), the spec, next steps |
| `2` | Setup | input list with duplicates highlighted, scoring rules and points, enrichment order, outputs and their mode, routing |
| `3` | Run | animated replay of the real run: rows in, duplicates out, per-account fetch (failures included), hiring-signal check, scoring, briefs and their check result |
| `4` | Call list | ranked accounts with owner, hiring signal, brief check status; filters, sortable columns, click a row for reasons and the brief |
| `5` | Briefs | one card per brief with its check status and issues, and a Copy email button |
| `6` | Feedback | only when outcomes exist: funnel, per-reason verdicts, suggested weights, a SIMULATED banner for fake data |

`Space` plays the run, `N` toggles speaker notes (generated from the run's data), `H` hides the key hint, `Esc` closes
the side drawer. All copy comes from the config (`story.*`, `seller.name`, `console.title/subtitle`); the rules table
is derived from the scoring config.

`dashboard.mode` picks the audience:

- **`pitch`** (default): clean and customer-facing. No file paths, timings or model names beyond a small `AI: <provider>`
  pill. Ops data is left out of the embedded JSON, not just hidden.
- **`ops`**: adds file paths, stage timings, per-source enrichment fills, raw reason strings, sink details and the model name.

---

## Going live

1. `cp .env.example .env` and fill only what you need: a free LLM key (`GEMINI_API_KEY`, `GROQ_API_KEY` or
   `OPENROUTER_API_KEY`) and `LLM_PROVIDER`; `SLACK_WEBHOOK_URL`; `HUBSPOT_TOKEN`; `HUNTER_API_KEY`; `APOLLO_API_KEY`.
   How to get each: [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).
2. Run with `--live` to POST to Slack and HubSpot. Without it, payloads are only written to `out/<client>/payloads/`.
3. Free tiers only: OpenRouter paid models are refused.
4. Remove the `mock` provider from `enrichment.providers` for real runs (it adds clearly fake contacts).

To schedule runs or catch inbound leads, import the n8n workflows in [workflows/](workflows/README.md)
(daily call list, weekly CRM push, inbound speed to lead); they call the HTTP API.

---

## Starting a new build

```mermaid
flowchart LR
    A["Copy<br/>configs/template.json"] --> B["Add the client's<br/>domains CSV"]
    B --> C["Pick sinks,<br/>set weights"]
    C --> D["Dry-run<br/>gtm-kit batch"]
    D --> E["Check the console,<br/>adjust, re-run"]
    E --> F["Record the Loom"]
```

Full steps: [docs/NEW_BUILD.md](docs/NEW_BUILD.md). Design notes: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Design rules

- **Config-driven.** Everything client-specific lives in `configs/<client>.json`; code has no client names.
- **Dry-run by default.** Nothing is sent unless you pass `--live` (and the server only goes live if started with `--live`).
- **Never crash.** Every stage, account, provider and sink is wrapped; failures are logged loudly and the run continues.
- **Idempotent.** Accounts are upserted by domain; owners come from a stable hash; re-runs don't duplicate.
- **Metrics in every run.** Rows, duplicates, fetch failures, coverage, hiring signals, seconds per account, hours saved.
- **Zero-key path always works.** Mock LLM and mock contact provider, local fixtures in tests.

## Tech stack

Python 3.11+, with four dependencies: `requests`, `beautifulsoup4`, `python-dotenv`, `google-genai`. Everything else is
the standard library: SQLite, `http.server`, `unittest`, JSON configs. LLMs: Gemini, Groq or OpenRouter (free tiers),
or the built-in mock.

## Repo layout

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
  reporting/               metrics, console (dashboard), console_assets (its HTML/CSS/JS)
  cli.py                   the gtm-kit command
  pipeline.py              run_batch: the stages in order
tests/                     unittest + fixture HTML (offline)
docs/                      GTM_RESEARCH, ARCHITECTURE, NEW_BUILD, INTEGRATIONS, FEEDBACK
workflows/n8n/             n8n workflow exports that call the HTTP API
out/                       generated, git-ignored
```

## Limitations

- Hunter, Apollo and the live HubSpot path are written to the documented API shapes but untested without keys.
- The kit scores from public homepage data only; there is no headcount or funding source.

MIT licensed, see [LICENSE](LICENSE).
