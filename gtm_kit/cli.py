"""Command line for the GTM kit (installed as `gtm-kit`; `python run.py` is a shim for the same thing).

    gtm-kit batch   --client demo [--dry-run|--live] [--limit N] [--no-llm]
    gtm-kit inbound --client demo --lead '{"email":"jane@candis.io","name":"Jane"}'
    gtm-kit serve   --client demo [--live] [--port 8787]
    gtm-kit outcome --client demo --domain x.com --stage meeting [--note ".."]
    gtm-kit outcomes-import --client demo --csv path.csv
    gtm-kit simulate-outcomes --client demo [--seed 42]        (fake demo data, labelled)
    gtm-kit report  --client demo [--apply]                    (weekly signal report)
    gtm-kit check-briefs --client demo [--no-llm]

--client is a config name (<root>/configs/<name>.json) or a path to a JSON file. The project root
(configs/, data/, out/) is the current directory, or --root PATH, or $GTM_KIT_ROOT.
Dry-run is the default: Slack and CRM payloads are written to out/<client>/payloads/ and nothing is
sent. Pass --live to actually POST (needs SLACK_WEBHOOK_URL / HUBSPOT_TOKEN in .env).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from gtm_kit.core import log as logsetup
from gtm_kit.core.config import ROOT_ENV, ConfigError, load_client


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--client", default="demo", help="config name in <root>/configs/ or a path to a .json file (default: demo)")
    common.add_argument("--root", default=argparse.SUPPRESS, help="project folder (default: $GTM_KIT_ROOT or the cwd)")
    mode = common.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="live", action="store_false", help="write payloads, send nothing (default)")
    mode.add_argument("--live", dest="live", action="store_true", help="really POST to Slack / the CRM")
    common.set_defaults(live=False)
    common.add_argument("--no-llm", action="store_true", help="skip LLM calls (template why-now, no briefs)")
    ap = argparse.ArgumentParser(description="GTM engineering kit")
    ap.add_argument("--root", help="project folder with configs/, data/, out/ (default: $GTM_KIT_ROOT or the cwd)")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("batch", parents=[common], help="run the batch pipeline on the client's CSV")
    b.add_argument("--limit", type=int, help="only process the first N unique domains")
    i = sub.add_parser("inbound", parents=[common], help="triage one inbound lead")
    i.add_argument("--lead", required=True, help='JSON: {"email","name","company_domain"?,"message"?}')
    s = sub.add_parser("serve", parents=[common], help="start the HTTP API (POST /lead, POST /run, GET /health)")
    s.add_argument("--port", type=int, help="default: PORT env or 8787")
    fb = argparse.ArgumentParser(add_help=False)
    fb.add_argument("--client", default="demo", help="config name in <root>/configs/ or a path to a .json file (default: demo)")
    fb.add_argument("--root", default=argparse.SUPPRESS, help="project folder (default: $GTM_KIT_ROOT or the cwd)")
    o = sub.add_parser("outcome", parents=[fb], help="log what happened to one account")
    o.add_argument("--domain", required=True)
    o.add_argument("--stage", required=True, help="contacted|replied|meeting|opportunity|won|lost|no_response")
    o.add_argument("--note", default="")
    oi = sub.add_parser("outcomes-import", parents=[fb], help="import outcomes from a CSV (domain,stage,at?,note?)")
    oi.add_argument("--csv", required=True)
    so = sub.add_parser("simulate-outcomes", parents=[fb], help="write labelled FAKE outcomes (demo only)")
    so.add_argument("--seed", type=int, default=42)
    r = sub.add_parser("report", parents=[fb], help="weekly signal report: lift per reason, suggested weights")
    r.add_argument("--apply", action="store_true", help="write configs/<client>.suggested.json (main config untouched)")
    cb = sub.add_parser("check-briefs", parents=[fb], help="check written briefs against their source text")
    cb.add_argument("--no-llm", action="store_true", help="deterministic checks only")
    return ap


FEEDBACK_CMDS = {"outcome", "outcomes-import", "simulate-outcomes", "report", "check-briefs"}


def main(argv=None) -> int:
    ap = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(argv)
    if not args.cmd:
        args = ap.parse_args(["batch"] + argv)
    if getattr(args, "root", None):
        os.environ[ROOT_ENV] = args.root
    try:
        cfg = load_client(args.client)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    logsetup.setup(cfg.out_dir)
    if args.cmd in FEEDBACK_CMDS:
        from gtm_kit.feedback.commands import run as run_feedback
        return run_feedback(args, cfg)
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
