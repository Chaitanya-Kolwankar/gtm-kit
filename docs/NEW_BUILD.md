# Start a new build in about 15 minutes

1. **Copy the template.** `cp configs/template.json configs/<client>.json`. Read the `_help` fields and fill
   every key: seller, console context (the client's own words, with a source), industries and keywords,
   the public page to probe, geography, careers keywords, scoring weights, routing, brief items.
2. **Add the accounts.** Put a CSV with a `domain` column in `data/` and point `input_csv` at it. Start with 20 rows
   and a few deliberate duplicates (`www.`, `https://`, a trailing path) so dedupe shows up in the metrics.
3. **Choose sinks.** In `sinks`, enable only what the client uses: `call_list_csv`, `clay_csv`, `sequencer_csv`,
   `slack`, `crm_hubspot`. Remove `mock` from `enrichment.providers` once real providers are configured.
4. **Dry-run.** `venv/bin/python run.py batch --client <client> --limit 3`, then the full list. Open
   `out/<client>/console.html`, check the call list reasons and `payloads/*.json`.
5. **Inbound (if the client has a form).** `python run.py inbound --client <client> --lead '{"email":"..."}'`.
6. **Orchestrate.** `python run.py serve --client <client>` and import the n8n workflows from `workflows/n8n/`
   (see [INTEGRATIONS.md](INTEGRATIONS.md)).
7. **Go live when keys exist.** Fill `.env`, run with `--live`, check Slack and the CRM.
8. **Tune.** Fix wrong industries and countries in the config keywords; set `metrics.manual_minutes_per_account`
   to a number the client agrees with.
9. **Record the Loom.**

## Loom outline (under 5 minutes)

1. **Problem** (30s): the client's own words, from the console Context tab. Say the data is public pretend accounts.
2. **Setup** (30s): the config file, the sinks chosen, which parts are stubbed.
3. **Run** (60s): one command, live; point at the Run tab (rows, duplicates, coverage, hiring signals).
4. **Output** (60s): the call list with the reason on each row, one brief, the Slack payload, the CRM payload.
5. **Result** (30s): seconds per account against the manual baseline, hours saved, what failed and how it was handled.
6. **First 30 days** (30s): live CRM sync, real enrichment keys, more signals, alerts in the team's channel.
