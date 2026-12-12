"""CLI handlers for the feedback loop: outcome, outcomes-import, simulate-outcomes, report, check-briefs."""
from __future__ import annotations

import json

from gtm_kit.core import db
from gtm_kit.feedback import outcomes, signal_report


def _table(rows, cols) -> str:
    """Plain-text table: rows are dicts, cols are (header, key or function)."""
    cells = [[h for h, _ in cols]] + [[str(f(r) if callable(f) else r.get(f, "")) for _, f in cols] for r in rows]
    w = [max(len(c[i]) for c in cells) for i in range(len(cols))]
    return "\n".join("  ".join(c.ljust(w[i]) for i, c in enumerate(row)) for row in cells)


def run(args, cfg) -> int:
    from gtm_kit.pipeline import refresh_console
    conn = db.connect(cfg.db_path)
    try:
        if args.cmd == "outcome":
            try:
                row = outcomes.log_outcome(conn, args.domain, args.stage, args.note or "")
            except ValueError as e:
                print(f"error: {e}")
                return 2
            print(f"logged {row['stage']} for {row['domain']}" + ("" if row["known"] else " (WARNING: not in accounts)"))
            return 0
        if args.cmd == "outcomes-import":
            res = outcomes.import_csv(conn, args.csv)
            print(f"imported {res['imported']}, skipped {res['skipped']}")
            for er in res["errors"]:
                print(f"  line {er['line']}: {er['error']}")
            return 0 if res["imported"] or not res["errors"] else 2
        if args.cmd == "simulate-outcomes":
            res = outcomes.simulate(conn, args.seed)
            print(f"SIMULATED OUTCOMES: wrote {res['rows']} fake rows for {res['accounts']} accounts (seed {res['seed']}). "
                  "Demo data only; never use it for decisions.")
            return 0
        if args.cmd == "report":
            rep = signal_report.run(cfg, conn)
            if rep is None:
                print("no outcomes logged yet: use `outcome`, `outcomes-import` or `simulate-outcomes`")
                return 1
            print_report(rep)
            if args.apply:
                path = signal_report.apply_suggestions(cfg, rep)
                print(f"\nwrote {path} (the main config was not touched)")
            print(f"\nreport: {cfg.out_dir / 'signal_report.md'}\nconsole: {refresh_console(cfg)}")
            return 0
        if args.cmd == "check-briefs":
            from gtm_kit.research import brief_check
            accts = [a for a in db.ranked(conn) if a.get("brief_path")]
            res = brief_check.run(cfg, conn, accts, use_llm=not args.no_llm)
            rate = "n/a" if res["pass_rate"] is None else f"{round(100 * res['pass_rate'])}%"
            print(f"brief check: {res['checked']} checked, {res['passed']} passed, {res['failed']} need review "
                  f"(pass rate {rate}; LLM layer {res['llm_layer']})")
            for dom, issues in res["failures"].items():
                print(f"  {dom}: {'; '.join(issues)}")
            print(f"console: {refresh_console(cfg)}")
            return 0
    finally:
        conn.close()
    return 2


def print_report(rep: dict) -> None:
    if rep["simulated"]:
        print("*** SIMULATED OUTCOMES: fake demo data, do not act on this ***")
    r, f = rep["rows"], rep["funnel"]
    print(f"outcome rows {r['total']} ({r['simulated']} simulated); accounts analysed {rep['overall']['n']}")
    print("funnel: " + " > ".join(f"{k} {f[k]}" for k in ("contacted", "replied", "meeting", "opportunity", "won")))
    pct = lambda v: "-" if v is None else f"{round(100 * v)}%"  # noqa: E731
    print("\nPer reason:")
    print(_table(rep["by_reason"], [("reason", "label"), ("n", "n"), ("replied+", "replied"), ("meeting+", "meetings"),
                                    ("rate", lambda g: pct(g["meeting_rate"])), ("lift", lambda g: g["lift"] if g["lift"] is not None else "-"),
                                    ("verdict", "verdict")]))
    print("\nSuggested weights (not applied):")
    print(_table(rep["suggestions"], [("rule", "label"), ("current", "current"), ("suggested", "suggested"), ("why", "why")])
          if rep["suggestions"] else "  none: no reason has enough sample yet")
    for b in rep["benchmarks"]:
        print(f"benchmark {b['name']}: {pct(b['value'])} {b['status']} ({b['note']})")
