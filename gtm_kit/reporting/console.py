"""The GTM Console: one self-contained, offline HTML dashboard built from a real run.

Views: Context, Setup, Run (animated replay of the run), Call list, Briefs and, only when outcomes
exist, Feedback. Everything the page shows comes from the client config and the run's data; nothing
is client-specific in code. All data is embedded as JSON (escaped for a <script> block) and rendered
with textContent in the browser, so untrusted website text can never become markup. No network
requests: it opens from file:// or over http.

Two modes (config `dashboard.mode`):
  pitch (default)  clean, customer-facing: no file paths, timings or provider/model names except a
                   small "AI: <provider>" pill.
  ops              adds paths, timings, enrichment fills, raw score-reason strings and sink details.
In pitch mode the ops data is not embedded at all (it is left out of the JSON, not just hidden).
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path

from gtm_kit.core.normalise import normalise_domain
from gtm_kit.reporting.console_assets import CSS, JS, PAGE
from gtm_kit.research.brief_check import issues_of
from gtm_kit.sources import csv_in

PROVIDER_LABELS = {"homepage": "Website", "hunter": "Hunter", "apollo": "Apollo", "mock": "Demo data"}
SINK_LABELS = {"call_list_csv": "Call list export", "clay_csv": "Clay import", "sequencer_csv": "Sequencer import",
               "slack": "Slack alert", "crm_hubspot": "CRM sync"}
SINK_ORDER = ["call_list_csv", "clay_csv", "sequencer_csv", "slack", "crm_hubspot"]
DEFAULT_ANSWERS = [("One account table, deduped on domain", "run"), ("Ranked call list, reason on every row", "list"),
                   ("Research brief and email draft per top account", "briefs")]
DEFAULT_SPEC = ("When a list of target companies comes in, the system cleans them into one account table, "
                "scores them with a reason, and preps research for the best ones, so reps know who to call today "
                "and why.")
DEFAULT_NEXT = [
    {"title": "CRM sync", "text": "Push score, why-now and the brief link into CRM company properties (dedupe on domain)."},
    {"title": "Live signals", "text": "More signal sources beyond careers pages: funding, expansion and news."},
    {"title": "Alerts and routing", "text": "Send each account to the right rep and post the daily list to the team channel."},
    {"title": "Feedback loop", "text": "Log what happens to every account and re-weight the score from what booked meetings."},
]


def e(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def safe_json(obj) -> str:
    """JSON for a <script type=application/json> block: no raw <, > or & and no JS line separators."""
    s = json.dumps(obj, ensure_ascii=False, default=str)
    for ch, rep in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), (chr(0x2028), "\\u2028"), (chr(0x2029), "\\u2029")):
        s = s.replace(ch, rep)
    return s


def short_reason(r: str) -> str:
    """'fintech: banks pass DORA down (+3)' -> 'fintech (+3)'."""
    m = re.search(r"\(([+-]?\d+(?:\.\d+)?)\)\s*$", r)
    pts = m.group(1) if m else ""
    head = re.split(r"[:,]", r, maxsplit=1)[0].strip()
    head = re.sub(r"\s*\([+-]?\d+(?:\.\d+)?\)\s*$", "", head)
    if len(head) > 34:
        head = head[:33].rstrip() + "…"
    return f"{head} ({pts})" if pts else head


def plain_reason(r: str) -> str:
    """Reason sentence without its trailing points: 'no trust page yet (+3)' -> 'no trust page yet'."""
    return re.sub(r"\s*\([+-]?\d+(?:\.\d+)?\)\s*$", "", r).strip()


# ---------- data ----------

def parse_brief(cfg, a: dict) -> dict | None:
    """Read a written brief (Markdown) back into fields. None if there is no readable brief."""
    p = a.get("brief_path")
    if not p:
        return None
    try:
        md = (cfg.out_dir / p).read_text(encoding="utf-8")
    except OSError:
        return None

    def section(title: str) -> str:
        m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |^---$|\Z)", md, re.M | re.S)
        return m.group(1).strip() if m else ""

    label = re.escape(cfg["brief"]["offer_items_label"])
    m = re.search(rf"^\*\*{label}:\*\*\s*(.+)$", md, re.M)
    items = [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []
    pts = [re.sub(r"^\d+\.\s*", "", ln).strip() for ln in section("Talking points").splitlines() if ln.strip()]
    f = re.search(r"^Facts used:\s*(.+)$", md, re.M)
    return {"items": items, "reasoning": section("Reasoning"), "points": pts, "proposal": section("Proposal draft"),
            "facts": f.group(1).strip() if f else ""}


def rule_rows(cfg) -> list[dict]:
    """The scoring rules as {label, points}, derived from the config (nothing hard-coded)."""
    s = cfg.signed
    rows = [{"label": c["reason"], "points": s(c["points"]), "group": "Industry"} for c in cfg["industries"].values()]
    d, p, g, sc = cfg["default_industry"], cfg["page_probe"], cfg["geo"], cfg["scoring"]
    rows.append({"label": d["reason"], "points": s(d["points"]), "group": "Industry (default)"})
    rows.append({"label": p["reason_if_missing"], "points": s(p["points_if_missing"]), "group": f"No {p['short_label']}"})
    rows.append({"label": g["core_reason"], "points": s(g["core_points"]), "group": f"Market: {g['core_label']}"})
    rows.append({"label": g["other_reason"].replace("{country}", "other"), "points": s(g["other_points"]),
                 "group": "Market: other"})
    rows.append({"label": sc["hiring_signal_reason"], "points": s(sc["hiring_signal_points"]), "group": "Hiring signal"})
    rows.append({"label": sc["fetch_error_reason"], "points": s(sc["fetch_error_points"]), "group": "Homepage error"})
    return rows


def input_rows(cfg, domains: set[str]) -> list[dict]:
    """Raw input rows (restricted to the accounts in this run) with duplicates flagged."""
    out, seen = [], set()
    for raw in csv_in.raw_rows(cfg.input_csv_path):
        d = normalise_domain(raw)
        if d not in domains:
            continue
        out.append({"raw": raw, "domain": d, "dup": d in seen})
        seen.add(d)
    return out


def _check_status(a: dict) -> str | None:
    st = a.get("brief_check_status")
    if not a.get("brief_path"):
        return None
    return {"pass": "ok", "fail": "needs review"}.get(st, "not checked")


def build_data(cfg, accounts: list[dict], m: dict, report: dict | None) -> dict:
    ops = cfg.dashboard_mode == "ops"
    story = cfg.get("story", {}) or {}
    seller = cfg["seller"]["name"]
    inputs = input_rows(cfg, {a["domain"] for a in accounts})
    order = {}
    for i, r in enumerate(inputs):
        if not r["dup"]:
            order.setdefault(r["domain"], i)
    indcfg = cfg["industries"]
    accts = []
    for i, a in enumerate(accounts, 1):
        reasons = [x.strip() for x in (a.get("score_reasons") or "").split("; ") if x.strip()]
        b = parse_brief(cfg, a)
        d = {"rank": i, "domain": a["domain"], "name": a.get("name") or a["domain"],
             "country": a.get("country_guess") or "", "industry": a.get("industry_guess") or "unknown",
             "color": (indcfg.get(a.get("industry_guess") or "") or {}).get("color", ""),
             "page": bool(a.get("has_page")), "err": a.get("fetch_error"), "score": a.get("score"),
             "reasons": [plain_reason(r) for r in reasons], "short": [short_reason(r) for r in reasons],
             "why": a.get("why_now") or "", "owner": a.get("owner") or "Unassigned",
             "hiring": bool(a.get("hiring_signal")), "signal": a.get("signal_text") or "",
             "careers": bool(a.get("careers_url")), "order": order.get(a["domain"], 1000 + i),
             "check": _check_status(a), "issues": issues_of(a) if a.get("brief_check_status") == "fail" else [],
             "brief": b if b else None}
        if ops:
            d.update({"reasons_raw": a.get("score_reasons") or "", "brief_path": a.get("brief_path"),
                      "fills": a.get("enrich_sources") or ""})
        accts.append(d)

    n = len(accounts)
    dups = sum(1 for r in inputs if r["dup"])
    briefed = [a for a in accts if a["brief"]]
    stats = {"rows_in": len(inputs), "dups": dups, "unique": n,
             "fetch_failed": sum(1 for a in accts if a["err"]), "hiring": sum(1 for a in accts if a["hiring"]),
             "careers_found": sum(1 for a in accts if a["careers"]),
             "pages": sum(1 for a in accts if a["page"]), "briefs": len(briefed),
             "checked": sum(1 for a in accts if a["check"] in ("ok", "needs review")),
             "need_review": sum(1 for a in accts if a["check"] == "needs review"),
             "manual_hours": m.get("manual_hours_baseline"), "manual_minutes": m.get("manual_minutes_per_account")}
    stats["fetch_ok"] = n - stats["fetch_failed"]
    coverage = [{"field": f, "filled": c["filled"], "pct": c["pct"]} for f, c in (m.get("coverage") or {}).items()]

    skipped = m.get("providers_skipped") or {}
    providers = [{"label": PROVIDER_LABELS.get(p, p), "skipped": p in skipped,
                  **({"name": p, "why": skipped.get(p)} if ops else {})} for p in m.get("providers", [])]
    ran = {s["sink"]: s for s in m.get("sinks", [])}
    sinks = []
    for name in SINK_ORDER:
        if name in ran:
            s = ran[name]
            sinks.append({"label": SINK_LABELS[name], "mode": s["mode"], **({"detail": s.get("detail")} if ops else {})})
        else:
            sinks.append({"label": SINK_LABELS[name], "mode": "off"})

    problems = story.get("problems")
    if not problems:  # older configs: console.context rows
        problems = [{"title": r["problem"], "quote": r.get("quote"), "source": r.get("source_label")}
                    for r in cfg.get("console.context", [])]
    ctx = []
    for i, p in enumerate(problems):
        ans, view = DEFAULT_ANSWERS[i % len(DEFAULT_ANSWERS)]
        ctx.append({"title": p["title"], "quote": p.get("quote") or "", "source": p.get("source") or "",
                    "answer": p.get("answer") or ans, "view": p.get("view") or view})
    llm = m.get("llm", {})
    ai = "off" if not llm.get("use_llm", True) else (llm.get("provider") or "off")
    feedback = bool(report)
    data = {
        "mode": "ops" if ops else "pitch", "title": cfg["console"]["title"], "subtitle": cfg["console"]["subtitle"],
        "seller": seller, "offer": cfg["seller"]["offer"], "date": str(m.get("generated_at", ""))[:10] or date.today().isoformat(),
        "ai": ai, "page_label": cfg["page_probe"]["short_label"], "items_label": cfg["brief"]["offer_items_label"],
        "story": {"problems": ctx, "spec": story.get("spec") or DEFAULT_SPEC, "intro": story.get("intro") or cfg.get("console.notes_intro") or "",
                  "next": story.get("next_steps") or DEFAULT_NEXT, "signoff": story.get("signoff") or ""},
        "input": inputs, "rules": rule_rows(cfg), "providers": providers, "sinks": sinks,
        "routing": {"mode": cfg["routing"]["mode"], "owners": sorted({a["owner"] for a in accts})},
        "accounts": accts, "stats": stats, "coverage": coverage, "feedback": feedback, "hours": m.get("manual_hours_baseline"),
        "run_mode": "dry-run" if m.get("dry_run", True) else "live",
    }
    if ops:
        data["ops"] = {"input_path": str(cfg.input_csv_path), "out_dir": str(cfg.out_dir), "model": llm.get("model"),
                       "elapsed_s": m.get("elapsed_s"), "seconds_per_account": m.get("seconds_per_account"),
                       "stages": m.get("stages") or {}, "provider_fills": m.get("provider_fills") or {},
                       "hours_saved": m.get("hours_saved")}
    data["notes"] = make_notes(data)
    return data


def make_notes(d: dict) -> dict:
    """Speaker notes per view (first person), generated from the data. Generic wording."""
    s, st = d["stats"], d["stats"]
    accts = d["accounts"]
    top = accts[0] if accts else {}
    topn = top.get("name") or top.get("domain") or "the top account"
    reasons = ", ".join(top.get("short", [])[:3])
    b0 = next((a for a in accts if a["brief"]), None)
    items = ", ".join(b0["brief"]["items"]) if b0 and b0["brief"]["items"] else "the likely fit"
    fails = [a["domain"] for a in accts if a["err"]]
    fail_txt = (f"{len(fails)} site{'s' if len(fails) != 1 else ''} failed to fetch ({', '.join(fails)}); it is logged and the run keeps going"
                if fails else "no site failed to fetch")
    n_probs = len(d["story"]["problems"])
    sinks_ran = [x["label"] for x in d["sinks"] if x["mode"] != "off"]
    owners = [o for o in d["routing"]["owners"]]
    return {
        "context": (d["story"]["intro"] or f"These are {n_probs} problems this build addresses, in the words of the people who live with them.")
        + " Each one maps to a view: one account table, a ranked call list with reasons, and briefs for the AE.",
        "setup": f"{s['rows_in']} rows go in; {s['dups']} are duplicates I added on purpose (www, https, a trailing path). "
                 f"Scoring is plain rules and every point has a reason; there are {len(d['rules'])} rules, all editable in the config. "
                 f"Enrichment runs in a fixed order and each source only fills gaps. Outputs: {', '.join(sinks_ran) or 'none'}; "
                 f"nothing is sent unless the run is live (this one was {d['run_mode']}).",
        "run": f"I press play. {s['rows_in']} rows in, {s['dups']} duplicates drop out, leaving {s['unique']} accounts. {fail_txt}. "
               f"Each account's careers page is checked for a hiring signal: {s['hiring']} found. Then scoring, then {s['briefs']} briefs for the top accounts, "
               f"each checked against its source: {s['need_review']} need review.",
        "list": f"{topn} is first with a score of {top.get('score', '?')}: {reasons or 'see the reasons'}. Every row shows why. "
                f"{s['hiring']} of {s['unique']} show a hiring signal, and rows are routed to an owner ({', '.join(owners) or 'unassigned'}). "
                f"I can filter by owner, hiring signal, industry or market, sort any column, and click a row for the detail.",
        "briefs": f"This is what the AE gets for {(b0 or {}).get('name', 'the top account')}: {d['items_label'].lower()} ({items}), reasoning, "
                  f"three talking points and a first email, using only facts from the website. Each brief is checked against its source and flagged "
                  f"'needs review' if it says something the source does not support. To be upfront, the accounts here are public companies standing in for a CRM.",
        "feedback": "This closes the loop: what happened to each account, which score reasons actually lead to meetings, and suggested weights. "
                    "Suggestions are never applied automatically.",
    }


# ---------- Feedback view (server-rendered, escaped; shown only when outcomes exist) ----------

def _pct(v) -> str:
    return "-" if v is None else f"{round(100 * v)}%"


def _kpi(label, value) -> str:
    return f'<div class="kpi"><b>{e(value)}</b><span>{e(label)}</span></div>'


def _group_table(title, rows, label_key="key") -> str:
    cls = {"scale": "ok", "keep": "ok", "fix": "amb", "kill": "ko"}
    body = "".join(
        f'<tr><td>{e(g.get("label") or g[label_key])}</td><td>{g["n"]}</td><td>{g["replied"]}</td><td>{g["meetings"]}</td>'
        f'<td>{_pct(g["meeting_rate"])}</td><td>{e(g["lift"] if g["lift"] is not None else "-")}</td>'
        f'<td class="{cls.get(g["verdict"], "mut")}">{e(g["verdict"])}</td></tr>' for g in rows) or '<tr><td class="mut" colspan="7">no data</td></tr>'
    return (f'<div class="card"><h3>{e(title)}</h3><table><thead><tr><th>{e(title.split()[-1])}</th><th>contacted</th><th>replied+</th>'
            f'<th>meeting+</th><th>meeting rate</th><th>lift</th><th>verdict</th></tr></thead><tbody>{body}</tbody></table></div>')


def feedback_html(rep: dict | None, ops: bool) -> str:
    if not rep:
        return ""
    r, f = rep["rows"], rep["funnel"]
    banner = (f'<div class="banner">SIMULATED OUTCOMES: these {r["simulated"]} rows are fake demo data '
              f'(source=simulated). Do not act on this report.</div>') if rep["simulated"] else ""
    note = (f'<p class="hint">{r["ignored_simulated"]} simulated rows ignored because real outcomes exist.</p>'
            if r["ignored_simulated"] else "")
    tiles = "".join(_kpi(k, f[k]) for k in ("contacted", "replied", "meeting", "opportunity", "won"))
    tiles += _kpi("lost", f["lost"]) + _kpi("no response", f["no_response"])
    sug = "".join(f'<tr><td>{e(s["label"])}</td><td>{e(s["current"])}</td>'
                  f'<td class="{"amb" if s["changed"] else "mut"}">{e(s["suggested"])}</td><td class="mut">{e(s["why"])}</td></tr>'
                  for s in rep["suggestions"]) or '<tr><td class="mut" colspan="4">none: no reason has enough sample yet</td></tr>'
    bench = "".join(f'<li>{e(b["name"])}: <b>{_pct(b["value"])}</b>, {e(b["status"])} <span class="mut">({e(b["note"])})</span></li>'
                    for b in rep["benchmarks"]) or '<li class="mut">not enough data</li>'
    pv = rep.get("brief_prompt_versions") or []
    prompts = "".join(f'<tr><td>{e(p["version"])}</td><td>{p["passed"]}/{p["checked"]}</td><td>{_pct(p["pass_rate"])}</td></tr>' for p in pv)
    checks = (f'<div class="card"><h3>AI output checks</h3><table><thead><tr><th>brief prompt version</th><th>passed</th><th>pass rate</th></tr></thead>'
              f'<tbody>{prompts}</tbody></table><p class="hint">Failed briefs are marked "needs review"; they never block a run.</p></div>') if prompts else ""
    tail = ('<p class="hint">Apply with <code>gtm-kit report --apply</code>: writes configs/&lt;client&gt;.suggested.json and never edits the main config.</p>'
            if ops else '<p class="hint">Review by hand: suggestions are never applied automatically.</p>')
    gen = f' &middot; generated {e(rep["generated_at"])}' if ops else ""
    return (banner + note + f'<div class="kp fbk">{tiles}</div>'
            f'<p class="hint">Accounts analysed: {rep["overall"]["n"]} &middot; overall meeting rate {_pct(rep["overall"]["meeting_rate"])} '
            f'&middot; reasons with fewer than {rep["settings"]["min_sample"]} contacted accounts are not judged{gen}</p>'
            + _group_table("By score reason", rep["by_reason"], "id") + _group_table("By owner", rep["by_owner"])
            + _group_table("By score band", rep["by_band"])
            + f'<div class="card"><h3>Suggested weights (not applied)</h3><table><thead><tr><th>rule</th><th>current</th><th>suggested</th>'
              f'<th>why</th></tr></thead><tbody>{sug}</tbody></table>{tail}</div>'
            + f'<div class="card"><h3>Benchmarks</h3><ul>{bench}</ul><p class="hint">Rules of thumb, not statistics.</p></div>' + checks)


def render(cfg, accounts: list[dict], m: dict, report: dict | None) -> str:
    data = build_data(cfg, accounts, m, report)
    ops = data["mode"] == "ops"
    if report and report.get("simulated"):
        data["notes"]["feedback"] += " This data is simulated demo data."
    ai = f'AI: {data["ai"]}' + (f' · {data["ops"]["model"]}' if ops and data["ops"].get("model") else "")
    vals = {"TITLE": e(data["title"]), "CSS": CSS, "JS": JS, "BRAND": e(data["title"]), "SUB": e(data["subtitle"]),
            "DATE": e(data["date"]), "AI": e(ai), "FEEDBACK": feedback_html(report, ops), "DATA": safe_json(data)}
    # one pass, so text inside an inserted value is never mistaken for a placeholder
    return re.sub(r"__([A-Z]+)__", lambda mo: vals.get(mo.group(1), mo.group(0)), PAGE)


def build(cfg, accounts: list[dict], m: dict, report: dict | None = None) -> Path:
    """Write out/<client>/console.html and return its path."""
    if report is None and (m.get("outcomes") or {}).get("total"):  # fall back to the last report on disk
        try:
            report = json.loads((cfg.out_dir / "signal_report.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            report = None
    page = render(cfg, accounts, m, report)
    path = cfg.out_dir / "console.html"
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
