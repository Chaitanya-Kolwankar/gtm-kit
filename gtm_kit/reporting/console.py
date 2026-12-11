"""Offline single-file HTML console: Context, Setup, Run, Call list, Briefs.

Everything is escaped (website text is untrusted), nothing is fetched at view time, and labels come
from the client config, so it works as a Loom prop for any build. Open out/<client>/console.html.
"""
from __future__ import annotations

import html
from pathlib import Path

CSS = """
:root{--bg:#0f1115;--card:#171a21;--line:#2a2f3a;--tx:#e8eaf0;--mut:#9aa3b2;--acc:#6aa8ff;--ok:#4ade80;--warn:#fbbf24;--bad:#f87171}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.5 system-ui,sans-serif}
header{padding:18px 28px;border-bottom:1px solid var(--line)}h1{margin:0;font-size:20px}.sub{color:var(--mut)}
nav{display:flex;gap:4px;padding:0 24px;border-bottom:1px solid var(--line)}
nav button{background:none;border:0;color:var(--mut);padding:12px 14px;cursor:pointer;font:inherit;border-bottom:2px solid transparent}
nav button.on{color:var(--tx);border-color:var(--acc)}
main{padding:24px 28px;max-width:1280px}section{display:none}section.on{display:block}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:0 0 12px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-bottom:16px}
.tile b{display:block;font-size:22px}.tile span{color:var(--mut);font-size:12px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:500;font-size:12px}.pill{padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
.ok{color:var(--ok)}.warn{color:var(--warn)}.bad{color:var(--bad)}.mut{color:var(--mut)}q{color:var(--tx)}
details{margin:0 0 10px}summary{cursor:pointer;padding:8px 0}pre{white-space:pre-wrap;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px}
.bar{height:8px;background:var(--line);border-radius:4px;overflow:hidden;min-width:120px}.bar i{display:block;height:100%;background:var(--acc)}
"""
JS = """
const tabs=[...document.querySelectorAll('nav button')],secs=[...document.querySelectorAll('section')];
function show(i){tabs.forEach((t,j)=>t.classList.toggle('on',i===j));secs.forEach((s,j)=>s.classList.toggle('on',i===j));}
tabs.forEach((t,i)=>t.onclick=()=>show(i));
addEventListener('keydown',e=>{const n=+e.key;if(n>=1&&n<=tabs.length)show(n-1);});show(0);
"""


def e(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def _tile(label, value) -> str:
    return f'<div class="card tile"><b>{e(value)}</b><span>{e(label)}</span></div>'


def _context(cfg) -> str:
    rows = "".join(f'<div class="card"><b>{e(r["problem"])}</b><br><q>{e(r["quote"])}</q> '
                   f'<span class="mut">({e(r["source_label"])})</span></div>' for r in cfg["console"]["context"])
    intro = cfg.get("console.notes_intro")
    return (f'<p class="mut">{e(intro)}</p>' if intro else "") + rows


def _setup(cfg, m) -> str:
    sinks_ran = {s["sink"]: s for s in m["sinks"]}
    srows = ""
    for name in ("call_list_csv", "clay_csv", "sequencer_csv", "slack", "crm_hubspot"):
        if name in sinks_ran:
            s = sinks_ran[name]
            cls = {"live": "ok", "dry-run": "warn", "file": "ok"}.get(s["mode"], "bad")
            srows += (f'<tr><td>{name}</td><td class="{cls}">{e(s["mode"])}</td><td>{e(s["detail"])}</td></tr>')
        else:
            srows += f'<tr><td>{name}</td><td class="mut">off</td><td class="mut">not enabled in config</td></tr>'
    rules = "".join(f"<tr><td>{e(r)}</td></tr>" for r in _rule_lines(cfg))
    prov = ", ".join(f"{p}{' (skipped: ' + m['providers_skipped'][p] + ')' if p in m['providers_skipped'] else ''}"
                     for p in m["providers"])
    llm = m["llm"]
    return (f'<div class="card"><b>Seller</b><br>{e(cfg["seller"]["name"])}: {e(cfg["seller"]["offer"])}<br>'
            f'<span class="mut">LLM: {e(llm["provider"])} / {e(llm["model"])} &middot; enrichment order: {e(prov)} '
            f'&middot; routing: {e(cfg["routing"]["mode"])}</span></div>'
            f'<h3>Sinks</h3><div class="card"><table><tr><th>sink</th><th>mode</th><th>detail</th></tr>{srows}</table>'
            f'<p class="mut">Run mode: {"dry-run (nothing sent)" if m["dry_run"] else "LIVE"}</p></div>'
            f'<h3>Scoring rules</h3><div class="card"><table>{rules}</table></div>')


def _rule_lines(cfg) -> list[str]:
    s = cfg.signed
    out = [f'{n}: {c["reason"]} ({s(c["points"])})' for n, c in cfg["industries"].items()]
    d = cfg["default_industry"]
    out.append(f'{d["name"]}: {d["reason"]} ({s(d["points"])})')
    p = cfg["page_probe"]
    out.append(f'No {p["short_label"]}: {p["reason_if_missing"]} ({s(p["points_if_missing"])})')
    g = cfg["geo"]
    out.append(f'{g["core_label"]}: {g["core_reason"]} ({s(g["core_points"])}); other: {g["other_reason"]} ({s(g["other_points"])})')
    sc = cfg["scoring"]
    out.append(f'Hiring signal: {sc["hiring_signal_reason"]} ({s(sc["hiring_signal_points"])})')
    out.append(f'Homepage error: {sc["fetch_error_reason"]} ({s(sc["fetch_error_points"])})')
    return out


def _run(m) -> str:
    tiles = "".join(_tile(*t) for t in [
        ("rows in", m["rows_in"]), ("duplicates removed", m["duplicates_removed"]), ("unique accounts", m["unique"]),
        ("fetch ok", m["fetch_ok"]), ("fetch failed", m["fetch_failed"]), ("hiring signals", m["hiring_signals"]),
        ("briefs written", m["briefs_written"]), ("seconds / account", m["seconds_per_account"]),
        ("hours saved (est.)", m["hours_saved"])])
    cov = "".join(f'<tr><td>{e(f)}</td><td>{c["filled"]}/{m["processed"]}</td>'
                  f'<td><div class="bar"><i style="width:{c["pct"]}%"></i></div></td><td>{c["pct"]}%</td></tr>'
                  for f, c in m["coverage"].items())
    fills = "".join(f'<tr><td>{e(p)}</td><td>{e(", ".join(f"{f}: {n}" for f, n in fs.items()))}</td></tr>'
                    for p, fs in m["provider_fills"].items()) or '<tr><td class="mut">none</td></tr>'
    stages = "".join(f"<tr><td>{e(k)}</td><td>{v}s</td></tr>" for k, v in m["stages"].items())
    failed = ", ".join(m["fetch_failed_domains"]) or "none"
    return (f'<div class="tiles">{tiles}</div><div class="card"><b>Enrichment coverage</b>'
            f'<table><tr><th>field</th><th>filled</th><th></th><th>%</th></tr>{cov}</table></div>'
            f'<div class="card"><b>Filled by provider</b><table>{fills}</table></div>'
            f'<div class="card"><b>Stages</b><table>{stages}</table>'
            f'<p class="mut">Manual baseline: {m["manual_minutes_per_account"]} min per account = '
            f'{m["manual_hours_baseline"]} h; pipeline took {m["elapsed_s"]}s. Fetch failures: {e(failed)}</p></div>')


def _call_list(cfg, accounts) -> str:
    label = cfg["page_probe"]["short_label"]
    rows = ""
    for i, a in enumerate(accounts, 1):
        link = f'<a href="{e(a["brief_path"])}">brief</a>' if a.get("brief_path") else ""
        sig = (f'<span class="ok">yes</span> <span class="mut">{e(a.get("signal_text"))}</span>'
               if a.get("hiring_signal") else '<span class="mut">no</span>')
        rows += (f'<tr><td>{i}</td><td><b>{e(a.get("name") or a["domain"])}</b><br><span class="mut">{e(a["domain"])}</span></td>'
                 f'<td><b>{e(a.get("score"))}</b></td><td>{e(a.get("owner"))}</td><td>{sig}</td>'
                 f'<td>{e(a.get("country_guess"))}</td><td>{"yes" if a.get("has_page") else "no"}</td>'
                 f'<td>{e(a.get("why_now"))}<details><summary class="mut">score reasons</summary>'
                 f'<span class="mut">{e(a.get("score_reasons"))}</span></details></td><td>{link}</td></tr>')
    return (f'<div class="card"><table><tr><th>#</th><th>account</th><th>score</th><th>owner</th><th>hiring signal</th>'
            f'<th>country</th><th>{e(label)}</th><th>why now</th><th></th></tr>{rows}</table></div>')


def _briefs(cfg, accounts) -> str:
    out = ""
    for a in accounts:
        p = a.get("brief_path")
        if not p:
            continue
        try:
            text = (cfg.out_dir / p).read_text(encoding="utf-8")
        except OSError:
            continue
        out += f'<details><summary><b>{e(a.get("name") or a["domain"])}</b> <span class="mut">score {e(a.get("score"))}</span></summary><pre>{e(text)}</pre></details>'
    return out or '<p class="mut">No briefs in this run (use an LLM provider and do not pass --no-llm).</p>'


def build(cfg, accounts: list[dict], m: dict) -> Path:
    c = cfg["console"]
    tabs = ["Context", "Setup", "Run", "Call list", "Briefs"]
    bodies = [_context(cfg), _setup(cfg, m), _run(m), _call_list(cfg, accounts), _briefs(cfg, accounts)]
    nav = "".join(f"<button>{i} {t}</button>" for i, t in enumerate(tabs, 1))
    secs = "".join(f"<section>{b}</section>" for b in bodies)
    doc = (f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{e(c["title"])}</title><style>{CSS}</style>'
           f'<header><h1>{e(c["title"])}</h1><div class="sub">{e(c["subtitle"])} &middot; {e(m["generated_at"])}</div></header>'
           f'<nav>{nav}</nav><main>{secs}</main><script>{JS}</script></html>')
    path = cfg.out_dir / "console.html"
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding="utf-8")
    return path
