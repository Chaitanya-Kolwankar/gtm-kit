# GTM engineering: what it is, what a demo build needs, and gaps in this build

## 1. Definition
A GTM engineer builds the automated revenue systems a B2B sales team runs on. These systems turn buying signals into rep actions: clean and enriched account data, scoring, routing, AI research and personalisation, and outreach or CRM updates. Clay coined the title in 2023 and describes GTMEs as "an internal product team that serves our GTM organization" who "identify problems, write specs, ship prototypes, and scale what works" [1]. ZoomInfo's version is "the discipline of building, automating, and scaling the systems that turn buying signals into revenue motion", split into data, orchestration and execution layers [2].

**How it differs from neighbouring roles**
- **RevOps** runs and improves existing processes: CRM data quality, governance, reporting. GTM engineering builds what is missing (Clay, APIs, Python/SQL) [3][2].
- **Marketing ops** stops at demand gen. GTME covers the whole revenue motion [2].
- **SDR/BDR** work the leads. The GTME builds the machine that finds, checks and routes them [4].
- **Software or data engineer**: not the product, not the warehouse [2].

Market facts [5][4]:
- About 38% of posts ask for SQL and 38% for Python.
- HubSpot appears in 52% of posts, Outreach 49%, Salesforce 45%, Zapier 39%, Apollo 29%, n8n 28%.
- The median advertised salary is about $127.5k.

## 2. Component checklist (M = must show in a job-application demo, N = nice to have)
| Component | Level | Note |
|---|---|---|
| Account data, normalise, dedupe, one source of truth | **M** | "CRM hygiene" is the first listed GTME duty [4][6] |
| Enrichment (waterfall across providers, coverage and cost metrics) | **M** (even a stub) | Cornerstone portfolio project: "65% to 91%" coverage style metrics [6] |
| ICP / fit scoring with explainable weights | **M** | Includes the weight rationale [6] |
| Signals (hiring, funding, tech stack, site changes, intent) | **M** (one real signal) | Hiring signals are "high-fidelity intent data" [7] |
| AI research or personalisation (brief, email draft) | **M** | Listed as a core GTME build [4] |
| CRM sync (HubSpot/Salesforce upsert) | **M** | Half of all posts name HubSpot or Salesforce [5] |
| Routing and owner assignment | **M** | Territory or round-robin [8][9] |
| Alerts (Slack) saying who to call and why | **M** | Standard in n8n templates and speed-to-lead guides [8][9][10] |
| Orchestration (n8n/Make/Zapier or cron/webhook) | **M** | One scheduled or triggered run, not only a manual CLI [6][11] |
| Error handling, retries, logging, idempotent re-runs | **M** | "Error handling separates production-quality work from demo builds" [6] |
| Before/after metrics (time saved, coverage, duplicate rate) | **M** | "No metrics" is a listed portfolio mistake [6] |
| Inbound triage / speed-to-lead (form, enrich, score, route, Slack) | N (M for inbound-heavy roles) | Often the first build; measured in minutes to first reply [9][12] |
| Contacts/people, email finding and verification | N | Outbound-focused roles expect it [6] |
| Sequencing and sending (Instantly, Smartlead, Outreach) | N | Showing a push or CSV handoff is enough [11] |
| Deliverability (domains, warm-up) | N | Describe it, don't build it [6] |
| Reporting and attribution dashboard | N | Streamlit or Looker Studio [6] |
| Clay table or API usage | N, but expected | Clay is "the core orchestration layer" [1]; 84% of GTMEs use it [11] |

## 3. What hiring managers and agencies say they want
- **Portfolio**: "A resume says 'experienced with Clay.' A portfolio shows..." a working system with a Loom walkthrough. Each project needs "4-6 quantified metrics" and a note on what you'd do differently [6].
- **Integration**: an automation that "connects 3+ tools", for example a HubSpot form to enrichment, then scoring, then a Slack alert, then a CRM deal [6].
- **Error handling**: "What happens when an enrichment API is down?" [6]
- **Loom, from Noëmie J., who reviews Looms for agencies** [13]:
  - "Under 5 minutes is ideal."
  - "Start with the problem." Then show what you built, why, and what changed.
  - "Hiring managers are not only hiring hands. They are hiring judgment."
  - Follow any instruction in the job post exactly: it is "already part of the assessment".
- **Interview**: GrowthPair has candidates "open a Clay table or n8n workflow they built and explain every step" [11].
- **First builds agencies scope**: inbound routing and speed to lead first, because it is closest to revenue and "easy to measure in minutes to first reply" [12]. Clay's own GTMEs are measured on "meetings booked and hours saved" [1].

## 4. Gap analysis of this build
**Already strong**
- Dedupe and normalisation.
- Explainable rule scoring plus an LLM "why now" line.
- AI brief and first-email draft with strict JSON.
- A swappable LLM.
- Idempotent SQLite keyed on domain.
- A polished offline console, which is a good Loom prop.

**Missing, ranked by impact on a GTM Engineer application**

| # | Gap | Cheapest credible fix |
|---|---|---|
| 1 | **CRM sync** (HubSpot/Salesforce) | `crm_hubspot.py`: private-app token, batch upsert of 3 properties (`gtm_score`, `why_now`, `brief_url`). Note: HubSpot batch upsert can't use `domain` as the idProperty; use a custom unique property or search-then-update [14][15]. Add a `--dry-run` that prints the payload for the Loom. |
| 2 | **Orchestration and trigger**: only `python run.py`, no webhook or schedule | FastAPI or Flask `POST /run` plus `POST /score`, and an exported n8n workflow JSON (Schedule or Webhook, HTTP Request to the pipeline, Slack, HubSpot). Add a cron or GitHub Actions line. Matches the "n8n for workflows" norm [11]. |
| 3 | **Slack alert** ("call X today because Y") | `notify.py` posting top-N to a Slack incoming webhook. In dry-run, print the payload and render it in the console. |
| 4 | **Second real signal** (hiring, planned) plus **before/after metrics** | Finish the careers-page signal. Add a metrics block to the run summary: coverage, duplicates removed, seconds per account versus a stated manual baseline of 15-20 minutes. Put it in the README and Loom [6]. |
| 5 | **Inbound triage / speed-to-lead path** | `inbound.py`: one sample form payload (domain plus email) goes through normalise, enrich, score, route, Slack, and logs time to alert. Reuses existing code; mirrors the standard n8n and Default flow [8][9]. |
| 6 | **Contacts and email finding**, **enrichment waterfall** | Add `enrich/` with a provider interface (`homepage`, `hunter` or `apollo` stub, `mock`) and waterfall order. Report coverage per provider. Mock mode if there are no keys. |
| 7 | **Clay import/export** | Export `clay_import.csv` (domain, name, score, reason) and document the Clay table columns. Cheap, and shows tool literacy [1][11]. |
| 8 | **Sequencer handoff** | Export an Instantly- or Smartlead-style CSV (email, first_name, custom `opener`). Don't send anything. |

**Note for the Loom.** Say the data is public pretend accounts, and name what is stubbed. Hiring managers value honest limits [6][13].

## 5. Reusable GTM boilerplate repo (Python + free tiers)
```
gtm-kit/
  core/            config.py (env, constants)  db.py (SQLite, upsert-by-key, migrations)
                   llm.py (ask(), providers, retry, JSON-validate)  http.py (timeouts, backoff, UA)
                   log.py  normalise.py (domain/company/country)
  sources/         csv_in.py  careers.py  homepage.py  (each returns signals dicts)
  enrich/          base.py (Provider interface)  waterfall.py  hunter.py apollo.py mock.py
  score/           rules.py (weights in YAML)  why_now.py (LLM)  routing.py (territory/round-robin)
  research/        brief.py  email_draft.py  prompts/*.md
  sinks/           crm_hubspot.py  crm_salesforce.py  slack.py  clay_csv.py  sequencer_csv.py  sheets.py
  inbound/         api.py (FastAPI /lead, /run)  triage.py  (form -> enrich -> score -> route -> alert)
  workflows/       n8n/*.json (webhook, schedule, inbound)  make/ README
  reporting/       metrics.py (coverage, dupes, time/account, cost)  console/ (static HTML)
  configs/         <client>.yaml (ICP, weights, owners, keywords, provider order, sinks on/off)
  data/ out/ tests/ (fixtures + mock-provider end-to-end test)
  run.py           CLI: ingest | score | brief | push | inbound | all  with --dry-run, --limit, --client
  README.md        problem -> architecture diagram -> run -> metrics -> next 30 days
```
Design rules:
- Everything client-specific lives in `configs/<client>.yaml`.
- Each sink and provider is optional, with a dry-run and mock mode, so the repo runs with zero keys.
- Every step logs and never crashes.
- Idempotent upserts.
- A run summary table.
- One e2e test on fixtures.
- Each new build starts by copying a config and picking sinks.

## Sources
1. https://www.clay.com/blog/gtm-engineering
2. https://pipeline.zoominfo.com/sales/what-is-gtm-engineering
3. https://blog.revpartners.io/en/revops-articles/gtm-engineering-vs-revops
4. https://oxygen-agent.com/guides/gtm-engineer
5. https://bloomberry.com/blog/i-analyzed-1000-gtm-engineering-jobs-here-is-what-i-learned/
6. https://gtmepulse.com/insights/gtm-engineer-portfolio-examples/
7. https://www.octavehq.com/post/using-open-roles-and-hiring-signals-to-prioritize-accounts
8. https://n8n.io/workflows/8685-typeform-lead-capture-to-hubspot-with-scoring-and-slack-alerts/
9. https://docs.os.default.com/guides/speed-to-lead
10. https://www.revenuehoop.com/inbound-lead-response-automation
11. https://www.growthpair.com/guides/gtm-engineer-tech-stack
12. https://www.exordiom.com/blog/what-does-a-gtm-engineer-build
13. https://www.linkedin.com/posts/noemiejacquemin_how-to-use-a-loom-video-to-land-a-gtm-engineer-activity-7415020199336112128-O0Uj
14. https://dedupe.ly/blog/hubspot/hubspot-deduplication-properties
15. https://community.hubspot.com/t/create-or-update-a-batch-of-contacts-by-unique-property-values-api-error/117349
16. https://developers.clay.com/use-cases/run-gtm-workflows (Clay API as scoring/routing/enrichment backend)
17. https://www.twinsai.com/resources/gtm-engineering-stack
