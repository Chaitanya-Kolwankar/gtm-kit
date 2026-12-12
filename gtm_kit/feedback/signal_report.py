"""Weekly signal report: which score reasons actually produced meetings, and what to change.

For each rule (reason), owner and score band it counts accounts contacted, replied+, meeting+, the
meeting rate and the lift against the overall meeting rate. Reasons with fewer than
`feedback.min_sample` contacted accounts are "too few to judge". Suggested weights scale the current
weight by lift (clamped, rounded, never below 0) and are only a suggestion: `--apply` writes
configs/<client>.suggested.json and never touches the main config.

If any real (non-simulated) outcome exists, simulated rows are ignored, so demo data never mixes with
real data. Verdicts and benchmarks are rules of thumb, not statistics: n is small.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone

from gtm_kit.feedback import outcomes, settings
from gtm_kit.score import rules

log = logging.getLogger(__name__)
FUNNEL = ["contacted", "replied", "meeting", "opportunity", "won"]


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def _stats(items: list[dict]) -> dict:
    n = len(items)
    rep = sum(1 for i in items if i["rank"] >= 2)
    meet = sum(1 for i in items if i["rank"] >= 3)
    return {"n": n, "replied": rep, "meetings": meet, "meeting_rate": _rate(meet, n),
            "reply_rate": _rate(rep, n)}


def verdict(st: dict, lift: float | None, fb: dict) -> str:
    """scale / keep / fix / kill, or 'too few to judge' / 'no meetings yet' (overall rate is 0)."""
    if st["n"] < fb["min_sample"]:
        return "too few to judge"
    if lift is None:
        return "no meetings yet"
    if lift >= fb["lift"]["scale"]:
        return "scale"
    if lift >= fb["lift"]["keep"]:
        return "keep"
    return "kill" if st["meetings"] == 0 else "fix"


def suggest_weight(current: int | float, lift: float, fb: dict) -> int:
    """Current weight x lift, lift clamped to the config range, rounded, never below 0."""
    lo, hi = fb["clamp"]["min"], fb["clamp"]["max"]
    return max(0, int(round(current * min(max(lift, lo), hi))))


def _group(items: list[dict], key, overall: float | None, fb: dict) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for it in items:
        for k in key(it):
            groups.setdefault(k, []).append(it)
    out = []
    for k, grp in groups.items():
        st = _stats(grp)
        lift = round(st["meeting_rate"] / overall, 2) if overall and st["meeting_rate"] is not None else None
        out.append({"key": k, **st, "lift": lift, "verdict": verdict(st, lift, fb)})
    return out


def analyse(cfg, conn) -> dict:
    """Build the report dict from the outcomes table. Pure read; never raises on odd rows."""
    fb = settings.get(cfg)
    all_rows = outcomes.summary(conn)
    use_sim = all_rows["real"] == 0
    od = outcomes.by_domain(conn, include_simulated=use_sim)
    accts = {r["domain"]: dict(r) for r in conn.execute("SELECT * FROM accounts")}
    items, unknown = [], 0
    for dom, o in od.items():
        a = accts.get(dom)
        if a is None:
            unknown += 1
            continue
        reasons = o["reasons"] if o["reasons"] is not None else a.get("score_reasons")
        score = o["score"] if o["score"] is not None else a.get("score")
        items.append({"domain": dom, "rank": outcomes.funnel_rank(o["furthest"]), "furthest": o["furthest"],
                      "score": score, "ids": rules.reason_ids(cfg, reasons), "owner": a.get("owner") or "Unassigned"})
    overall = _stats(items)
    om = overall["meeting_rate"]
    funnel = {s: sum(1 for i in items if i["rank"] >= k) for k, s in enumerate(FUNNEL, 1)}
    funnel["lost"] = sum(1 for i in items if i["furthest"] == "lost")
    funnel["no_response"] = sum(1 for i in items if i["furthest"] == "no_response")

    catalog = {r["id"]: r for r in rules.catalog(cfg)}
    by_reason = []
    for g in _group(items, lambda i: i["ids"], om, fb):
        r = catalog.get(g["key"], {})
        g.update(id=g["key"], label=r.get("label", g["key"]), weight=r.get("weight"), path=r.get("path"))
        by_reason.append(g)
    by_reason.sort(key=lambda g: (-(g["lift"] or 0), g["id"]))
    by_owner = sorted(_group(items, lambda i: [i["owner"]], om, fb), key=lambda g: g["key"])

    band = []
    scored = sorted((i["score"] for i in items if i["score"] is not None), reverse=True)
    if scored:
        thr = scored[max(math.ceil(len(scored) / 4), 1) - 1]
        band = _group(items, lambda i: ["top quartile" if (i["score"] or -99) >= thr else "rest"], om, fb)
        band.sort(key=lambda g: g["key"] != "top quartile")

    suggestions = []
    for g in by_reason:
        if g["verdict"] in ("too few to judge", "no meetings yet") or g["lift"] is None:
            continue
        cur = g["weight"]
        if cur is None or cur <= 0:  # negative rules (penalties) are not auto-tuned
            continue
        new = suggest_weight(cur, g["lift"], fb)
        why = (f"lift {g['lift']}x ({g['meetings']}/{g['n']} meetings vs {round(100 * om)}% overall), "
               f"clamped to {fb['clamp']['min']}-{fb['clamp']['max']}x")
        suggestions.append({"rule": g["id"], "label": g["label"], "path": g["path"], "current": cur,
                            "suggested": new, "changed": new != cur, "why": why})

    b = fb["benchmarks"]
    rr = overall["reply_rate"]
    benchmarks = []
    if rr is not None:
        status = ("pause the play" if rr < b["reply_rate_pause"] else
                  "revise the message" if rr < b["reply_rate_revise"] else "ok")
        benchmarks.append({"name": "reply rate", "value": rr, "status": status,
                           "note": f"rule of thumb: under {round(100 * b['reply_rate_revise'])}% revise the message, "
                                   f"under {round(100 * b['reply_rate_pause'])}% pause"})
    if funnel["meeting"]:
        mo = _rate(funnel["opportunity"], funnel["meeting"])
        lo, hi = b["meeting_to_opportunity_low"], b["meeting_to_opportunity_high"]
        benchmarks.append({"name": "meeting to opportunity", "value": mo,
                           "status": "below healthy range" if mo < lo else "healthy" if mo <= hi else "above range",
                           "note": f"rule of thumb: {round(100 * lo)}-{round(100 * hi)}% is healthy"})

    return {
        "client": cfg.name, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "simulated": use_sim and all_rows["simulated"] > 0,
        "rows": {**all_rows, "ignored_simulated": all_rows["simulated"] if not use_sim else 0,
                 "unknown_domain_accounts": unknown},
        "settings": {"min_sample": fb["min_sample"], "lift": fb["lift"], "clamp": fb["clamp"]},
        "funnel": funnel, "overall": overall, "by_reason": by_reason, "by_owner": by_owner, "by_band": band,
        "suggestions": suggestions, "benchmarks": benchmarks, "brief_prompt_versions": prompt_versions(conn),
    }


def prompt_versions(conn) -> list[dict]:
    """Brief check pass rate per brief prompt version, so prompt changes can be compared."""
    out: dict[str, dict] = {}
    for r in conn.execute("SELECT brief_prompt_version v, brief_check_status s FROM accounts "
                          "WHERE brief_check_status IS NOT NULL"):
        o = out.setdefault(r["v"] or "unknown", {"version": r["v"] or "unknown", "checked": 0, "passed": 0})
        o["checked"] += 1
        o["passed"] += r["s"] == "pass"
    return [{**o, "pass_rate": _rate(o["passed"], o["checked"])} for o in sorted(out.values(), key=lambda o: o["version"])]


def to_markdown(rep: dict) -> str:
    pct = lambda v: "-" if v is None else f"{round(100 * v)}%"  # noqa: E731
    md = [f"# Signal report: {rep['client']}", "", f"Generated {rep['generated_at']}", ""]
    if rep["simulated"]:
        md += ["> **SIMULATED OUTCOMES**: this report is built from fake demo data (source=simulated). "
               "Do not act on it.", ""]
    r = rep["rows"]
    md += [f"Outcome rows: {r['total']} ({r['real']} real, {r['simulated']} simulated"
           + (f"; {r['ignored_simulated']} simulated rows ignored because real rows exist" if r["ignored_simulated"] else "")
           + f"). Accounts analysed: {rep['overall']['n']}.", "",
           "## Funnel", "", " > ".join(f"{k} {rep['funnel'][k]}" for k in FUNNEL),
           f"(lost {rep['funnel']['lost']}, no response {rep['funnel']['no_response']})", ""]
    for title, rows in (("By score reason", rep["by_reason"]), ("By owner", rep["by_owner"]),
                        ("By score band", rep["by_band"])):
        md += [f"## {title}", "", "| key | contacted | replied+ | meeting+ | meeting rate | lift | verdict |",
               "|---|---|---|---|---|---|---|"]
        md += [f"| {g.get('label', g['key'])} | {g['n']} | {g['replied']} | {g['meetings']} | "
               f"{pct(g['meeting_rate'])} | {g['lift'] if g['lift'] is not None else '-'} | {g['verdict']} |" for g in rows]
        md.append("")
    md += ["## Suggested weights (not applied)", "", "| rule | current | suggested | why |", "|---|---|---|---|"]
    md += [f"| {s['label']} | {s['current']} | {s['suggested']} | {s['why']} |" for s in rep["suggestions"]]
    if not rep["suggestions"]:
        md.append("| none: no reason has enough sample yet | | | |")
    md += ["", "## Benchmarks (rules of thumb, not statistics)", ""]
    md += [f"- {b['name']}: {pct(b['value'])}, {b['status']} ({b['note']})" for b in rep["benchmarks"]] or ["- not enough data"]
    md += ["", "## Brief check by prompt version", ""]
    md += [f"- {p['version']}: {p['passed']}/{p['checked']} passed ({pct(p['pass_rate'])})"
           for p in rep["brief_prompt_versions"]] or ["- no briefs checked yet"]
    md += ["", f"Verdicts: scale (lift >= {rep['settings']['lift']['scale']}), keep (>= {rep['settings']['lift']['keep']}), "
           "fix or kill below that (kill when there were no meetings). Reasons with fewer than "
           f"{rep['settings']['min_sample']} contacted accounts are not judged.", ""]
    return "\n".join(md)


def write(cfg, rep: dict) -> None:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    (cfg.out_dir / "signal_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (cfg.out_dir / "signal_report.md").write_text(to_markdown(rep), encoding="utf-8")


def apply_suggestions(cfg, rep: dict):
    """Write configs/<client>.suggested.json: the client config with suggested weights. Main config untouched."""
    src = cfg.root / "configs" / f"{cfg.name}.json"
    data = json.loads(src.read_text(encoding="utf-8"))
    changed = []
    for s in rep["suggestions"]:
        if not s["changed"] or not s["path"]:
            continue
        node = data
        parts = s["path"].split(".")
        try:
            for p in parts[:-1]:
                node = node[p]
            node[parts[-1]] = s["suggested"]
            changed.append(f"{s['path']}: {s['current']} -> {s['suggested']}")
        except (KeyError, TypeError):
            log.warning("suggested weight for %s not applied: %s missing in the file", s["rule"], s["path"])
    data["_suggested"] = (f"Generated {rep['generated_at']} by the signal report from {rep['overall']['n']} accounts"
                          + (" (SIMULATED outcomes)" if rep["simulated"] else "")
                          + f". Review by hand, then copy what you accept into {cfg.name}.json. Changes: "
                          + ("; ".join(changed) or "none"))
    dst = cfg.root / "configs" / f"{cfg.name}.suggested.json"
    dst.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dst


def run(cfg, conn, write_files: bool = True) -> dict | None:
    """Analyse and write signal_report.md/json if any outcomes exist. Never raises; None if nothing to report."""
    try:
        if not outcomes.summary(conn)["total"]:
            return None
        rep = analyse(cfg, conn)
        if write_files:
            write(cfg, rep)
        return rep
    except Exception:
        log.exception("signal report failed")
        return None
