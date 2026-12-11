#!/usr/bin/env python3
"""CLI for the GTM kit.

    python run.py batch   --client demo [--dry-run|--live] [--limit N] [--no-llm]
    python run.py inbound --client demo --lead '{"email":"jane@candis.io","name":"Jane"}'
    python run.py serve   --client demo [--live] [--port 8787]

Dry-run is the default: Slack and CRM payloads are written to out/<client>/payloads/ and nothing is
sent. Pass --live to actually POST (needs SLACK_WEBHOOK_URL / HUBSPOT_TOKEN in .env).
"""
from __future__ import annotations

import argparse
import json
import sys

from gtm_kit.core import log as logsetup
from gtm_kit.core.config import ConfigError, load_client


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--client", default="demo", help="config name in configs/ (default: demo)")
    mode = common.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="live", action="store_false", help="write payloads, send nothing (default)")
    mode.add_argument("--live", dest="live", action="store_true", help="really POST to Slack / the CRM")
    common.set_defaults(live=False)
    common.add_argument("--no-llm", action="store_true", help="skip LLM calls (template why-now, no briefs)")
    ap = argparse.ArgumentParser(description="GTM engineering kit")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("batch", parents=[common], help="run the batch pipeline on the client's CSV")
    b.add_argument("--limit", type=int, help="only process the first N unique domains")
    i = sub.add_parser("inbound", parents=[common], help="triage one inbound lead")
    i.add_argument("--lead", required=True, help='JSON: {"email","name","company_domain"?,"message"?}')
    s = sub.add_parser("serve", parents=[common], help="start the HTTP API (POST /lead, POST /run, GET /health)")
    s.add_argument("--port", type=int, help="default: PORT env or 8787")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        args = ap.parse_args(["batch"] + (argv if argv is not None else sys.argv[1:]))
    try:
        cfg = load_client(args.client)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    logsetup.setup(cfg.out_dir)
    dry_run = not args.live
    use_llm = not args.no_llm
    if args.cmd == "batch":
        from gtm_kit.pipeline import run_batch
        from gtm_kit.reporting.metrics import one_line
        m = run_batch(cfg, dry_run=dry_run, limit=args.limit, use_llm=use_llm)
        print("\n" + one_line(m))
        print(f"mode: {'dry-run' if dry_run else 'LIVE'}; console: {m.get('console')}")
        for s in m["sinks"]:
            print(f"  sink {s['sink']}: {s['mode']} ({s['detail']})")
        return 0
    if args.cmd == "inbound":
        from gtm_kit.inbound.triage import process_lead
        try:
            lead = json.loads(args.lead)
        except ValueError as e:
            print(f"--lead is not valid JSON: {e}", file=sys.stderr)
            return 2
        res = process_lead(cfg, lead, dry_run=dry_run, use_llm=use_llm)
        print(json.dumps(res, indent=2))
        return 0 if not res.get("error") else 1
    from gtm_kit.inbound.server import serve
    serve(args.client, allow_live=args.live, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
