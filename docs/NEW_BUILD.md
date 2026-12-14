# Start a new build in about 15 minutes

0. **Where to build.** Either inside a clone of this repo, or (cleaner for a client) in your own small project that
   installs the kit: `pip install git+https://github.com/Chaitanya-Kolwankar/gtm-kit`, then keep `configs/`, `data/`
   and `out/` in that project and run `gtm-kit batch --client <client>` from its folder (or `--root PATH`). Below,
   `venv/bin/python run.py ...` and `gtm-kit ...` mean the same thing. See the README section "Use it as an engine".
1. **Copy the template.** `cp configs/template.json configs/<client>.json`. Read the `_help` fields and fill
   every key: seller, the dashboard copy under `story` (problems in the client's own words with a source, spec,
   next steps, signoff), industries and keywords (with a pill `color`), the public page to probe, geography,
   careers keywords, scoring weights, routing, brief items. Leave `dashboard.mode` as `pitch` for anything the
   client or an agency will see; use `ops` for your own debugging.
2. **Add the accounts.** Put a CSV with a `domain` column in `data/` and point `input_csv` at it. Start with 20 rows
   and a few deliberate duplicates (`www.`, `https://`, a trailing path) so dedupe shows up in the metrics.
3. **Choose sinks.** In `sinks`, enable only what the client uses: `call_list_csv`, `clay_csv`, `sequencer_csv`,
   `slack`, `crm_hubspot`. Remove `mock` from `enrichment.providers` once real providers are configured.
4. **Dry-run.** `venv/bin/python run.py batch --client <client> --limit 3`, then the full list. Open
   `out/<client>/console.html` (keys 1 to 6, Space plays the run), check the call list reasons, the brief check
   status and `payloads/*.json`.
5. **Inbound (if the client has a form).** `python run.py inbound --client <client> --lead '{"email":"..."}'`.
6. **Orchestrate.** `python run.py serve --client <client>` and import the n8n workflows from `workflows/n8n/`
   (see [INTEGRATIONS.md](INTEGRATIONS.md)).
7. **Go live when keys exist.** Fill `.env`, run with `--live`, check Slack and the CRM.
8. **Tune.** Fix wrong industries and countries in the config keywords; set `metrics.manual_minutes_per_account`
   to a number the client agrees with.
9. **Record the Loom.**

## Loom outline (under 5 minutes)

1. **Problem** (30s): the client's own words, from the dashboard Context view (press 1). Say the data is public pretend accounts.
2. **Setup** (30s): the config file, the sinks chosen, which parts are stubbed.
3. **Run** (60s): one command, live; press Space to play the Run view (rows, duplicates, fetch failures, hiring signals, briefs and their checks).
4. **Output** (60s): the call list with the reason on each row, one brief, the Slack payload, the CRM payload.
5. **Result** (30s): the manual research avoided (the pitch-mode dashboard shows no run duration; `metrics.json` has seconds per account), and what failed and how it was handled.
6. **First 30 days** (30s): live CRM sync, real enrichment keys, more signals, alerts in the team's channel.
