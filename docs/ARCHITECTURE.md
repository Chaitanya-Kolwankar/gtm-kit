# Architecture

```mermaid
flowchart LR
    CSV[Input CSV] --> N[normalise + dedupe]
    N --> S[sources: homepage, page probe, careers signal]
    S --> E[enrichment waterfall: homepage, hunter, apollo, mock]
    E --> DB[(SQLite accounts, upsert by domain)]
    DB --> R[score rules + why-now + routing]
    R --> B[research briefs, top N]
    B --> K{sinks}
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
    SCH[n8n schedule / cron] -->|POST /run| P[run_batch]
    P --> N
```

## Flow of one batch run (`gtm_kit/pipeline.py`)

1. **ingest + enrich**: read the CSV, normalise, dedupe; per account fetch the homepage, probe the public page,
   check the careers page, run the enrichment waterfall, upsert by domain.
2. **score + route**: explainable rules, why-now line (LLM with a template fallback), owner.
3. **research**: strict-JSON brief for the top N, validated, one retry.
4. **sinks**: enabled sinks run in dry-run or live mode.
5. **metrics + console**: `metrics.json` and `console.html`.

Each stage is wrapped by `_stage` (log with traceback, continue with a default). Each account, provider and
sink is wrapped again, so one bad site or API never stops the run.

## Inbound

`inbound/triage.py` takes one lead, derives the company domain from the email (free-mail addresses are skipped
with a reason), then calls the same `process_account` and `score_and_route` functions as the batch, upserts the
account with `source=inbound`, posts the Slack alert and returns `time_to_alert_ms`.

## HTTP API and n8n

`inbound/server.py` is a stdlib `http.server`: `GET /health`, `POST /lead`, `POST /run`. It binds to 127.0.0.1.
n8n (or cron, or a form tool) calls it; the workflow exports live in `workflows/n8n/`. Contract: see
[INTEGRATIONS.md](INTEGRATIONS.md).

## Extension points

- New rule: add an `add(...)` call in `score/rules.py` and weights under `scoring` in the config.
- New provider: subclass `enrich.base.Provider`, register it in `enrich/waterfall.py` and `core/config.py` (`ENRICH_PROVIDERS`).
- New sink: add a module with `run(cfg, accounts, dry_run)` in `sinks/`, register it in `sinks/__init__.py` and `SINK_NAMES`.
- New column: append to `COLUMNS` in `core/db.py`; older database files are migrated on open.
