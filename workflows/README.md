# GTM Pipeline n8n Workflows

Importable n8n workflow templates that orchestrate the local `gtm-kit` HTTP API.

## Workflows

| File | Trigger | What it does |
|---|---|---|
| `n8n/daily_call_list.json` | Schedule (weekdays at 07:30) | Sets `client` (`demo`), calls `POST /run` (`dry_run: false`), and posts the top 5 `"Call X today because Y"` recommendations to Slack (or a failure alert if the request errors or the run returns no accounts). |
| `n8n/inbound_speed_to_lead.json` | Webhook (`POST /gtm-lead`) | Maps form fields (`email`, `name`, `company`, `message`), calls `POST /lead`, and responds with HTTP 200 containing the scored/routed JSON (or the `skipped_reason` payload if skipped). Slack alerting is handled directly by the pipeline server. |
| `n8n/weekly_crm_push.json` | Schedule (Mondays at 06:00) | Calls `POST /run` (`dry_run: false`) so the pipeline's HubSpot sink upserts accounts, then posts a `"pushed N accounts to HubSpot"` summary to Slack. (`HUBSPOT_TOKEN` must be set on the pipeline server side.) |

## Running the Pipeline Server

Start the local stdlib HTTP server (defaults to `http://127.0.0.1:8787`):

```bash
python run.py serve --client demo
```

Verify the server is healthy with `GET /health` (`{"ok": true}`):

```bash
curl http://127.0.0.1:8787/health
```

Exposed endpoints used by these workflows:
- `POST /run` — runs the batch pipeline (`{"client": "demo", "dry_run": true, "limit": null}`)
- `POST /lead` — triages an inbound lead (`{"email": "...", "name": "...", "company_domain": "...", "message": "..."}`)
- `GET /health` — health check (`{"ok": true}`)

## Environment Variables in n8n

Set these environment variables on your n8n instance before activating the workflows:

- `GTM_KIT_URL`: Base URL of the `gtm-kit` HTTP server. Defaults to `http://127.0.0.1:8787` when unset.
- `SLACK_WEBHOOK_URL`: Slack incoming webhook URL used by `daily_call_list.json` and `weekly_crm_push.json` (no separate Slack credential required).

### Docker Note

If n8n is running inside a Docker container and the pipeline server is running on your host machine, `127.0.0.1` inside the container refers to the container itself. Set `GTM_KIT_URL` to reach the host instead:

```text
GTM_KIT_URL=http://host.docker.internal:8787
```

On Linux Docker, you may also need `--add-host=host.docker.internal:host-gateway` on the n8n container, and ensure the pipeline server binds to an address reachable from the container.

## Importing into n8n

1. Open the n8n UI.
2. Go to **Workflows** -> **Import from file** (or open a new workflow and choose **Import from File...** from the menu).
3. Select each JSON file under `workflows/n8n/`.
4. Review the sticky notes in each workflow, confirm the `GTM_KIT_URL` and `SLACK_WEBHOOK_URL` environment variables are set, and activate the workflow.
