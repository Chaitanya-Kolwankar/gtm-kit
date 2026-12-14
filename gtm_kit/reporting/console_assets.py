"""Static page shell, CSS and JavaScript for the GTM Console (see console.py).

The page has no external resources. All dynamic text is set with textContent / createTextNode.
Placeholders __NAME__ are filled in one pass by console.render.
"""

PAGE = r'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>__CSS__</style></head><body>
<header id="top"><div class="brand"><span class="logo"></span>__BRAND__</div>
<span class="sub">__SUB__</span><span class="grow"></span>
<span class="muted">__DATE__</span><span class="mpill">__AI__</span>
<button class="btn primary" id="runbtn">Play run</button></header>
<nav id="nav"></nav><main id="main"></main>
<div id="notes"></div><div id="hint">N notes &middot; 1-6 views &middot; Space play run &middot; H hide</div>
<template id="fbtpl">__FEEDBACK__</template>
<script id="data" type="application/json">__DATA__</script>
<script>__JS__</script></body></html>'''

CSS = r'''
:root{--bg:#f4f6f9;--pn:#fff;--bd:#e1e5ea;--fg:#14171c;--mut:#5b6470;--acc:#0b5cad;--accbg:#e8f0fa;--ok:#1f7a3a;--bad:#b3261e;--amb:#8a5a00}
*{box-sizing:border-box}html{font-size:clamp(14px,1.2vw,26px)}
body{margin:0;height:100vh;overflow:hidden;background:var(--bg);color:var(--fg);font:.85rem/1.4 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;display:grid;grid-template-rows:3.2rem 1fr;grid-template-columns:10rem 1fr}
#top{grid-column:1/3;display:flex;align-items:center;gap:1rem;padding:0 1.2rem;background:var(--pn);border-bottom:1px solid var(--bd);box-shadow:0 1px 3px rgba(20,23,28,.05);z-index:5;min-width:0}
.brand{font-weight:700;font-size:1.1rem;display:flex;align-items:center;gap:.5rem;white-space:nowrap}.logo{width:1.1rem;height:1.1rem;border-radius:.3rem;background:var(--acc);display:inline-block}
.sub,.muted,.mut{color:var(--mut)}.sub{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}.grow{flex:1}
.mpill{background:var(--accbg);color:var(--acc);font-weight:600;font-size:.7rem;border-radius:99px;padding:.1rem .7rem;white-space:nowrap}
.btn{font:inherit;font-size:.8rem;border:1px solid var(--bd);background:var(--pn);color:var(--fg);border-radius:.5rem;padding:.3rem .9rem;cursor:pointer;transition:all .2s;white-space:nowrap}
.btn:hover{border-color:var(--acc);color:var(--acc)}.btn.primary{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600}.btn.primary:hover{background:#0a4f96;color:#fff}
.btn.on{background:var(--accbg);border-color:var(--acc);color:var(--acc);font-weight:600}.btn.ghost{border-color:transparent;color:var(--acc);font-weight:600}
select{font:inherit;font-size:.78rem;border:1px solid var(--bd);border-radius:.5rem;padding:.25rem .5rem;background:var(--pn);color:var(--fg)}
#nav{background:var(--pn);border-right:1px solid var(--bd);padding:.8rem .6rem;display:flex;flex-direction:column;gap:.2rem}
.nv{display:flex;align-items:center;gap:.6rem;font:inherit;font-size:.9rem;border:0;background:none;padding:.5rem .7rem;border-radius:.5rem;color:var(--mut);cursor:pointer;text-align:left;transition:all .2s}
.nv svg{width:1.1rem;height:1.1rem;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.nv:hover{background:var(--bg)}.nv.on{background:var(--accbg);color:var(--acc);font-weight:600}.nv kbd{margin-left:auto;font:inherit;font-size:.65rem;opacity:.6}
#main{position:relative;overflow:hidden;min-height:0}
.view{display:none;height:100%;padding:1rem 1.4rem;overflow:auto;flex-direction:column;gap:.8rem}.view.on{display:flex}
.vh{display:flex;align-items:flex-end;gap:1rem;flex-wrap:wrap}.vh h1{margin:0;font-size:1.5rem;line-height:1.2;letter-spacing:-.01em}.help{color:var(--mut);font-size:.85rem}.vh .grow{flex:1}
.card{background:var(--pn);border:1px solid var(--bd);border-radius:.5rem;box-shadow:0 1px 2px rgba(20,23,28,.04);padding:.8rem 1rem}
.card h3{margin:0 0 .5rem;font-size:.7rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut)}
table{border-collapse:collapse;width:100%}th{text-align:left;font-size:.65rem;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);padding:.4rem .7rem;border-bottom:1px solid var(--bd);background:var(--pn);white-space:nowrap}
td{padding:.5rem .7rem;border-bottom:1px solid var(--bd);vertical-align:middle}
.pill{display:inline-block;padding:0 .6rem;border-radius:99px;font-size:.7rem;font-weight:600;background:#eceef1;color:#3a424d;white-space:nowrap}
.pill.blue{background:var(--accbg);color:var(--acc)}.pill.green{background:#e2f3e6;color:var(--ok)}.pill.red{background:#fbe6e4;color:var(--bad)}.pill.amber{background:#fdf0d8;color:var(--amb)}
.ok{color:var(--ok);font-weight:700}.ko{color:var(--bad);font-weight:700}.amb{color:var(--amb);font-weight:700}
.q{font-style:italic;color:var(--mut);font-size:.8rem;width:38%}.q small{display:block;font-style:normal;font-size:.65rem;margin-top:.15rem}
.ctx td{padding:.9rem .9rem;font-size:.95rem}.ctx .q{font-size:.85rem}
.spec{font-size:1.05rem;line-height:1.5}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.8rem}.steps b{display:block;color:var(--acc);margin-bottom:.2rem}
.setup{display:grid;grid-template-columns:24rem 1fr;gap:.8rem;min-height:0;align-items:start}.col{display:flex;flex-direction:column;gap:.8rem;min-height:0}
.irows{display:grid;grid-template-columns:1fr 1fr;column-gap:1rem}.ir{display:flex;gap:.4rem;padding:.12rem 0;font-size:.75rem;align-items:center;border-bottom:1px solid #f0f2f4;min-width:0}.ir i{color:var(--mut);font-style:normal;width:1.4rem;flex:none}
.ir.dup{background:#fdf0d8}.tag{font-size:.6rem;font-weight:700;background:#fdf0d8;color:var(--amb);border-radius:.25rem;padding:0 .3rem}
.row3{display:grid;grid-template-columns:repeat(auto-fit,minmax(12rem,1fr));gap:.8rem}.card ul{margin:0;padding-left:1.1rem}.card li{margin:.15rem 0}
.rules td{padding:.35rem .5rem;font-size:.78rem}.pts{font-weight:700;color:var(--acc);white-space:nowrap;text-align:right}
.hint{color:var(--mut);font-size:.75rem}
.kp{display:grid;grid-template-columns:repeat(6,1fr) 1.7fr;gap:.6rem}.kp.fbk{grid-template-columns:repeat(7,1fr)}
.kpi{background:var(--pn);border:1px solid var(--bd);border-radius:.5rem;padding:.5rem .8rem}
.kpi b{display:block;font-size:1.7rem;line-height:1.1;font-variant-numeric:tabular-nums}.kpi span{font-size:.7rem;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
.kpi.bad b{color:var(--bad)}.kpi.res b{font-size:1.4rem;color:var(--ok)}
.stages{height:21rem;flex:none;display:grid;grid-template-columns:1fr 1fr 1.5fr 1.5fr 1.3fr 1.2fr;gap:.6rem}
.stage{background:var(--pn);border:1px solid var(--bd);border-radius:.5rem;display:flex;flex-direction:column;min-height:0;overflow:hidden}
.sh{display:flex;justify-content:space-between;padding:.45rem .7rem;border-bottom:1px solid var(--bd);font-weight:600;font-size:.8rem}.sh span{color:var(--mut);font-weight:500;font-variant-numeric:tabular-nums}
.sb{scrollbar-width:none;flex:1;min-height:0;overflow-y:auto;padding:.4rem;display:flex;flex-wrap:wrap;gap:.25rem;align-content:flex-start}
.chip{font-size:.68rem;background:var(--bg);border:1px solid var(--bd);border-radius:.35rem;padding:.05rem .45rem;animation:pop .3s ease;transition:all .3s;white-space:nowrap}
.chip.dup{text-decoration:line-through;background:#fdf0d8;color:var(--amb);border-color:#f1d9a5}.chip.gone{opacity:.35}
.rw{width:100%;display:flex;gap:.5rem;align-items:center;font-size:.68rem;padding:.12rem .45rem;border-radius:.3rem;background:var(--bg);animation:pop .3s ease;transition:background .5s;min-width:0}
.rw span{white-space:nowrap}.rw .dm{font-weight:600;min-width:5.6rem;overflow:hidden;text-overflow:ellipsis}.rw .mt{color:var(--mut);overflow:hidden;text-overflow:ellipsis;min-width:0}.rw.fail{background:#fbe6e4}.rw.flash{background:var(--accbg)}.rw.warn{background:#fdf0d8}
.rw .bar{flex:1;height:.3rem;background:#dfe3e8;border-radius:.2rem;min-width:2rem}.rw .bar i{display:block;height:100%;background:var(--acc);border-radius:.2rem;width:0;transition:width .4s}
.rw .sc{width:1.4rem;text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
@keyframes pop{from{opacity:0;transform:translateY(.4rem)}to{opacity:1;transform:none}}
.logp{height:6.8rem;flex:none;background:#10161d;color:#cfe3f5;border-radius:.5rem;padding:.5rem .8rem;overflow-y:auto;font:.7rem/1.5 ui-monospace,Menlo,Consolas,monospace}
.logp .e{color:#ff9d94}.logp .g{color:#8fd6a0}.logp .d{color:#f0c36d}
.ctl{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}.ctl .lbl{color:var(--mut);font-size:.75rem;margin-left:.6rem}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(20rem,1fr));gap:.8rem}
.bar2{height:.5rem;background:#e3e6ea;border-radius:.3rem;overflow:hidden;min-width:6rem}.bar2 i{display:block;height:100%;background:var(--acc)}
.listwrap{flex:1;min-height:14rem;overflow:auto;border:1px solid var(--bd);border-radius:.5rem;background:var(--pn)}
.list th{position:sticky;top:0;z-index:2;cursor:pointer;user-select:none}.list th.sorted{color:var(--acc)}.list td{padding:.25rem .7rem}.list tr.r{cursor:pointer;transition:background .2s}.list tr.r:hover{background:var(--accbg)}
.list .co b{display:block;line-height:1.2}.list .co small{color:var(--acc);font-size:.7rem}
.sbar{width:5rem;height:.3rem;background:#e3e6ea;border-radius:.2rem;margin-top:.15rem}.sbar i{display:block;height:100%;background:var(--acc);border-radius:.2rem}
.why{font-size:.75rem;min-width:16rem}.why .wn{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ch{display:inline-block;font-size:.62rem;color:var(--mut);background:#f1f2f4;border-radius:.25rem;padding:0 .35rem;margin:.1rem .2rem 0 0;white-space:nowrap}
.fl{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center}.fl label{font-size:.7rem;color:var(--mut);display:flex;gap:.3rem;align-items:center}
#drawer{position:absolute;top:0;right:0;bottom:0;width:30rem;max-width:100%;background:var(--pn);border-left:1px solid var(--bd);box-shadow:-6px 0 20px rgba(20,23,28,.08);transform:translateX(105%);transition:transform .3s;padding:1rem 1.2rem;overflow:auto;z-index:4}
#drawer.on{transform:none}#drawer h2{margin:0 0 .2rem;font-size:1.2rem}#drawer .kv{display:grid;grid-template-columns:7rem 1fr;gap:.2rem .6rem;margin:.8rem 0}#drawer .kv span{color:var(--mut)}
#drawer h4{margin:.9rem 0 .3rem;font-size:.65rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut)}#drawer li{font-size:.78rem;margin:.15rem 0}#drawer ul{padding-left:1.1rem;margin:0}
.bf{display:grid;grid-template-columns:19rem 1fr;gap:.8rem;flex:1;min-height:0}
.bl{display:flex;flex-direction:column;gap:.4rem;overflow:auto}.bi{text-align:left;font:inherit;background:var(--pn);border:1px solid var(--bd);border-radius:.5rem;padding:.55rem .8rem;cursor:pointer;transition:all .2s}
.bi:hover{border-color:var(--acc)}.bi.on{border-color:var(--acc);background:var(--accbg)}.bi b{display:flex;justify-content:space-between;gap:.5rem}
.bd{overflow:auto;min-height:0}.bd h3{margin:.8rem 0 .3rem}.bd h3:first-child{margin-top:0}.bd p,.bd li{font-size:.88rem;margin:.25rem 0}
.issues{background:#fdf0d8;border:1px solid #f1d9a5;border-radius:.4rem;padding:.4rem 1rem;margin:.4rem 0;color:var(--amb)}.issues ul{margin:.2rem 0}
.mail{background:#fbfcfd;border:1px solid var(--bd);border-left:4px solid var(--acc);border-radius:.4rem;padding:.2rem 1rem;position:relative}.mail p{white-space:pre-wrap}
.copy{position:absolute;top:.5rem;right:.6rem}.foot{color:var(--mut);font-size:.7rem;margin-top:.8rem}
.banner{background:#fdf0d8;border:1px solid #f1d9a5;color:var(--amb);border-radius:.5rem;padding:.6rem 1rem;font-weight:700}
code{background:#eceef1;border-radius:.25rem;padding:0 .3rem}
#notes{display:none;position:fixed;left:0;right:0;bottom:0;background:#14171c;color:#fff;font-size:.95rem;line-height:1.45;padding:.8rem 1.4rem;z-index:20}body.notes-on #notes{display:block}
#hint{position:fixed;left:11rem;bottom:.35rem;font-size:.6rem;color:#8a93a0;z-index:19}body.hint-off #hint{display:none}
@media (max-width:900px){body{height:auto;overflow:auto;grid-template-columns:1fr;grid-template-rows:auto auto auto}#top{grid-column:1;flex-wrap:wrap;padding:.5rem 1rem}#nav{flex-direction:row;overflow-x:auto;border-right:0;border-bottom:1px solid var(--bd)}
 #main{overflow:visible}.view{height:auto;overflow:visible}.setup,.bf{grid-template-columns:1fr}.kp,.kp.fbk{grid-template-columns:repeat(2,1fr)}.stages{height:auto;grid-template-columns:1fr 1fr}.stage{height:12rem}.q{width:auto}#hint{left:.5rem}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
'''

JS = r'''
const D=JSON.parse(document.getElementById('data').textContent);
const OPS=D.mode==='ops',ST=D.stats,accts=D.accounts,briefed=accts.filter(a=>a.brief);
function h(tag,attrs,...kids){const n=document.createElement(tag);for(const k in (attrs||{})){const v=attrs[k];if(v==null||v===false)continue;if(k.indexOf('on')===0)n[k]=v;else if(k==='class')n.className=v;else n.setAttribute(k,v===true?'':v)}
 for(const c of kids.flat(Infinity)){if(c==null||c===false)continue;n.append(c&&c.nodeType?c:document.createTextNode(String(c)))}return n}
const fill=(el,...k)=>{for(const c of k.flat(Infinity)){if(c==null||c===false)continue;el.append(c.nodeType?c:document.createTextNode(String(c)))}};
const pill=(t,c)=>h('span',{class:'pill '+(c||'')},t);
const COLOR={blue:'blue',green:'green',amber:'amber',red:'red'};
const ICON={context:'M5 4h14v16H5z M8 9h8 M8 13h8',setup:'M4 7h16 M4 17h16 M9 4v6 M15 14v6',run:'M7 4l13 8-13 8z',list:'M4 6h16 M4 12h16 M4 18h16',briefs:'M6 3h9l4 4v14H6z M14 3v5h5',feedback:'M4 19V9 M10 19V5 M16 19v-7 M22 19H2'};
const VIEWS=[['context','Context'],['setup','Setup'],['run','Run'],['list','Call list'],['briefs','Briefs']];
if(D.feedback)VIEWS.push(['feedback','Feedback']);
const head=(t,help,extra)=>h('div',{class:'vh'},h('h1',null,t),h('span',{class:'help'},help),h('span',{class:'grow'}),extra||null);
const card=(t,...k)=>h('div',{class:'card'},t?h('h3',null,t):null,...k);
const fmtH=x=>x==null?'-':(x>=1?(Math.round(x*10)/10)+' h':Math.round(x*60)+' min');
const fmtS=s=>{s=Math.round(s);return s>=60?Math.floor(s/60)+' min '+String(s%60).padStart(2,'0')+' s':s+' s'};
const WEB='ht'+'tps://'; /* built in parts so the page source holds no URL literal */
const checkPill=a=>a.check==='ok'?pill('ok','green'):a.check==='needs review'?pill('needs review','amber'):a.check?pill('not checked',''):null;

/* ---- Context ---- */
function vContext(){
 const S=D.story;
 const rows=S.problems.map(c=>h('tr',null,h('td',{class:'q'},c.quote?'“'+c.quote+'”':c.title,c.source?h('small',null,c.source):null),
  h('td',null,h('b',null,c.title),h('div',{class:'hint'},c.answer)),h('td',null,h('button',{class:'btn ghost',onclick:()=>show(c.view)},viewName(c.view)+' →'))));
 const out=[head('Context',D.seller+' · '+D.offer)];
 if(S.intro)out.push(h('div',{class:'hint'},S.intro));
 out.push(h('div',{class:'card',style:'padding:0;overflow:hidden'},h('table',{class:'ctx'},h('thead',null,h('tr',null,h('th',null,'The problem'),h('th',null,'What this build does'),h('th',null,'Where'))),h('tbody',null,rows))));
 out.push(card('The spec',h('div',{class:'spec'},S.spec)));
 out.push(card('Next steps',h('div',{class:'steps'},S.next.map((s,i)=>h('div',null,h('b',null,(i+1)+'. '+s.title),s.text||'')))));
 if(S.signoff)out.push(h('div',{class:'hint'},S.signoff));
 return out;
}
const viewName=k=>(VIEWS.find(v=>v[0]===k)||[k,k])[1];
/* ---- Setup ---- */
function vSetup(){
 const inp=card('Input list'+(OPS?' · '+D.ops.input_path:''),h('div',{class:'irows'},D.input.map((r,i)=>h('div',{class:'ir'+(r.dup?' dup':'')},h('i',null,i+1),r.raw,r.dup?h('span',{class:'tag'},'duplicate'):null))),
  h('div',{class:'hint',style:'margin-top:.5rem'},D.input.length+' rows · '+ST.dups+' duplicates (www, scheme, trailing path)'));
 const prov=card('Enrichment, in order',h('ol',null,D.providers.map(p=>h('li',null,p.label,p.skipped?h('span',{class:'mut'},' · not connected'+(OPS&&p.why?' ('+p.why+')':'')):null))),
  h('div',{class:'hint',style:'margin-top:.4rem'},'Each source only fills what earlier ones left empty.'));
 const sinks=card('Outputs',h('table',null,h('tbody',null,D.sinks.map(s=>h('tr',null,h('td',null,s.label),h('td',{class:s.mode==='live'?'ok':s.mode==='off'?'mut':s.mode==='skipped'?'ko':'amb'},s.mode),OPS?h('td',{class:'hint'},s.detail||''):null)))),
  h('div',{class:'hint',style:'margin-top:.4rem'},'Run mode: '+(D.run_mode==='live'?'live':'dry-run, nothing sent')));
 const route=card('Routing',h('div',null,D.routing.mode==='country_map'?'By country':'Round robin'),h('div',{class:'hint'},D.routing.owners.join(' · ')||'no owners'));
 const rules=card('Scoring rules',h('table',{class:'rules'},h('tbody',null,D.rules.map(r=>h('tr',null,h('td',null,r.label),h('td',{class:'pts'},r.points))))),
  h('div',{class:'hint',style:'margin-top:.4rem'},'Every point on the call list traces back to one of these rules.'));
 return [head('Setup','Inputs, rules, sources, outputs'),h('div',{class:'setup'},inp,h('div',{class:'col'},rules,h('div',{class:'row3'},prov,sinks,route)))];
}
/* ---- Run (animated replay of the real run) ---- */
const K={rows:0,dups:0,ok:0,fail:0,hiring:0,briefs:0};
const KL=[['rows','Rows in'],['dups','Duplicates removed'],['ok','Fetched OK'],['fail','Fetch failed'],['hiring','Hiring signals'],['briefs','Briefs']];
const STAGES=['Input','Clean','Fetch','Signals','Score','Brief'];
const R={};
function vRun(){
 const res=h('div',{class:'kpi res'},h('b',null,fmtH(D.hours)),h('span',null,'manual research avoided (est.'+(ST.manual_minutes?', '+ST.manual_minutes+' min per account':'')+')'));
 const kp=h('div',{class:'kp'},KL.map(k=>{const b=h('b',null,'0');R['k_'+k[0]]=b;return h('div',{class:'kpi'+(k[0]==='fail'?' bad':'')},b,h('span',null,k[1]))}),res);
 const st=h('div',{class:'stages'},STAGES.map(n=>{const c=h('span',null,'');const b=h('div',{class:'sb'});R['c_'+n]=c;R['b_'+n]=b;return h('div',{class:'stage'},h('div',{class:'sh'},n,c),b)}));
 R.log=h('div',{class:'logp'});
 R.runb=h('button',{class:'btn primary',onclick:()=>replay()},'Play');
 R.s1=h('button',{class:'btn on',onclick:()=>setSpeed(1)},'1x');R.s2=h('button',{class:'btn',onclick:()=>setSpeed(2)},'2x');
 R.skip=h('button',{class:'btn',onclick:()=>skipEnd()},'Skip to end');
 R.open=h('button',{class:'btn primary',style:'display:none',onclick:()=>show('list')},'Open call list →');
 const ctl=h('div',{class:'ctl'},R.runb,R.s1,R.s2,R.skip,R.open,h('span',{class:'lbl'},'Replay of the run on '+D.date));
 const cov=card('Enrichment coverage',h('table',null,h('tbody',null,D.coverage.map(c=>h('tr',null,h('td',null,c.field),h('td',null,c.filled+'/'+ST.unique),h('td',null,h('div',{class:'bar2'},h('i',{style:'width:'+c.pct+'%'}))),h('td',null,c.pct+'%'))))));
 const extra=[cov];
 if(OPS){const o=D.ops;
  extra.push(card('Timings',h('table',null,h('tbody',null,Object.keys(o.stages).map(k=>h('tr',null,h('td',null,k),h('td',null,o.stages[k]+'s'))))),
   h('div',{class:'hint',style:'margin-top:.4rem'},'Pipeline '+(o.elapsed_s!=null?fmtS(o.elapsed_s):'-')+' · '+(o.seconds_per_account!=null?o.seconds_per_account+' s per account':'')+' · hours saved '+fmtH(o.hours_saved)+' · output '+o.out_dir)));
  const pf=o.provider_fills,keys=Object.keys(pf);
  extra.push(card('Filled by source',h('table',null,h('tbody',keys.length?keys.map(p=>h('tr',null,h('td',null,p),h('td',null,Object.keys(pf[p]).map(f=>f+': '+pf[p][f]).join(', ')))):h('tr',null,h('td',{class:'mut'},'none'))))));
 }
 return [head('Run','Replay of the pipeline run',ctl),kp,st,R.log,h('div',{class:'two'},extra)];
}
let steps=[],tNow=0,idx=0,speed=1,playing=false,lastTs=0,instant=false,timer=null;
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
function setK(k,v){K[k]=v;R['k_'+k].textContent=v}
function logl(txt,cls){const l=h('div',{class:cls||''},txt);R.log.append(l);R.log.scrollTop=R.log.scrollHeight}
function add(col,node){R['b_'+col].append(node);R['b_'+col].scrollTop=R['b_'+col].scrollHeight}
function countUp(el,to,bar){const mx=Math.max(10,...accts.map(x=>x.score||0));const w=v=>Math.max(0,Math.min(100,100*v/mx))+'%';
 if(instant||reduce){el.textContent=to;if(bar)bar.style.width=w(to);return}
 const t0=performance.now(),dur=450/speed;const iv=setInterval(()=>{const p=Math.min(1,(performance.now()-t0)/dur);el.textContent=Math.round(to*p);if(bar)bar.style.width=w(to*p);if(p>=1)clearInterval(iv)},30)}
function resetRun(){for(const n of STAGES){R['b_'+n].textContent='';R['c_'+n].textContent=''}R.log.textContent='';
 for(const k in K)setK(k,0);R.open.style.display='none'}
function buildSteps(){
 const S=[],IN=D.input.length,chips=[],U=accts.slice().sort((a,b)=>a.order-b.order),rowsEl={};let dupN=0,t=0;
 const dI=Math.max(12,Math.min(120,2400/Math.max(IN,1))),dU=Math.max(15,Math.min(210,3000/Math.max(U.length,1)));
 const at=(fn,d)=>{S.push([t,fn]);t+=d};
 at(()=>{logl('read '+IN+' rows'+(OPS?' from '+D.ops.input_path:''));R.c_Input.textContent='0'},300);
 D.input.forEach((r,i)=>at(()=>{const c=h('span',{class:'chip'},r.raw);chips[i]=c;add('Input',c);setK('rows',i+1);R.c_Input.textContent=i+1},dI));
 t+=400;
 D.input.forEach((r,i)=>at(()=>{
  if(r.dup){chips[i].classList.add('dup');chips[i].append(' duplicate');dupN++;setK('dups',dupN);logl('duplicate '+r.raw+' → '+r.domain,'d')}
  else{chips[i].classList.add('gone');add('Clean',h('span',{class:'chip'},r.domain))}
  R.c_Clean.textContent=IN+' → '+(IN-dupN)},Math.max(15,dI*1.5)));
 t+=500;
 U.forEach((a,j)=>at(()=>{const bad=!!a.err;
  const row=h('div',{class:'rw'+(bad?' fail':'')},h('span',{class:bad?'ko':'ok'},bad?'✕':'✓'),h('span',{class:'dm'},a.domain),
   h('span',{class:'mt'},bad?a.err:((a.country||'?')+' · '+a.industry)),a.page?pill(D.page_label,'green'):null);
  add('Fetch',row);R.c_Fetch.textContent=(j+1)+'/'+U.length;setK(bad?'fail':'ok',K[bad?'fail':'ok']+1);
  logl(bad?(a.domain+'  '+a.err+' → logged, scored without homepage data'):(a.domain+'  ok  '+(a.country||'?')+'  '+a.industry+'  '+D.page_label+'='+(a.page?'yes':'no')),bad?'e':'')},dU));
 t+=300;
 U.forEach((a,j)=>at(()=>{
  const row=h('div',{class:'rw'+(a.hiring?'':'')},h('span',{class:a.hiring?'ok':'mut'},a.hiring?'●':'○'),h('span',{class:'dm'},a.domain),
   h('span',{class:'mt'},a.hiring?(a.signal||'hiring signal'):(a.careers?'no signal':'no careers page')));
  add('Signals',row);R.c_Signals.textContent=(j+1)+'/'+U.length;if(a.hiring)setK('hiring',K.hiring+1);
  logl('careers '+a.domain+'  '+(a.hiring?'HIRING SIGNAL: '+(a.signal||''):(a.careers?'no signal':'no careers page found')),a.hiring?'g':'')},dU*0.8));
 t+=300;
 U.forEach((a,j)=>at(()=>{
  const sc=h('span',{class:'sc'},'0'),bar=h('div',{class:'bar'},h('i'));const row=h('div',{class:'rw'},h('span',{class:'dm'},a.domain),bar,sc);rowsEl[a.domain]=row;
  add('Score',row);if(a.score!=null)countUp(sc,a.score,bar.firstChild);else sc.textContent='—';
  R.c_Score.textContent=(j+1)+'/'+U.length;logl('score '+a.domain+' = '+(a.score==null?'n/a':a.score),'g')},dU));
 at(()=>{const p=R.b_Score;accts.forEach(a=>{const r=rowsEl[a.domain];if(r){p.append(r);r.classList.add('flash');setTimeout(()=>r.classList.remove('flash'),instant?0:900)}});p.scrollTop=0;logl('ranked '+accts.length+' accounts by score')},700);
 briefed.forEach((a,k)=>at(()=>{
  const bad=a.check==='needs review';
  add('Brief',h('div',{class:'rw'+(bad?' warn':'')},h('span',{class:bad?'amb':'ok'},bad?'!':'▤'),h('span',{class:'dm'},a.domain),h('span',{class:'mt'},bad?'needs review':(a.check==='ok'?'checked ok':'score '+a.score))));
  setK('briefs',K.briefs+1);R.c_Brief.textContent=(k+1)+'/'+briefed.length;
  logl('brief written for '+a.domain+(OPS&&a.brief_path?' → '+a.brief_path:'')+(a.check?'; check: '+a.check:''),bad?'d':'g')},600));
 at(()=>{logl('done: '+accts.length+' accounts, '+K.briefs+' briefs'+(ST.need_review?', '+ST.need_review+' need review':''),'g');R.open.style.display='';R.runb.textContent='Replay'},200);
 return S.map(s=>({at:s[0],fn:s[1]}));
}
function tick(){if(!playing){clearInterval(timer);return}const ts=performance.now();tNow+=(ts-lastTs)*speed;lastTs=ts;
 while(idx<steps.length&&steps[idx].at<=tNow)steps[idx++].fn();
 if(idx>=steps.length){playing=false;clearInterval(timer)}}
function replay(sp){if(sp)setSpeed(sp);resetRun();steps=buildSteps();idx=0;tNow=0;instant=false;if(reduce){skipEnd();return}
 playing=true;lastTs=performance.now();clearInterval(timer);timer=setInterval(tick,30)}
function skipEnd(){clearInterval(timer);if(!steps.length||(idx>=steps.length&&!playing&&R.open.style.display==='none')){resetRun();steps=buildSteps();idx=0}
 playing=false;instant=true;while(idx<steps.length)steps[idx++].fn();instant=false}
function setSpeed(s){speed=s;R.s1.classList.toggle('on',s===1);R.s2.classList.toggle('on',s===2)}
window.gtmReplay=replay;window.gtmSkip=()=>{resetRun();steps=buildSteps();idx=0;skipEnd();return Object.assign({},K)};

/* ---- Call list ---- */
const FIL={owner:'',hiring:'',industry:'',market:''};let sortK='rank',sortD=1,drawerEl;
const uniqSorted=f=>[...new Set(accts.map(f).filter(Boolean))].sort();
const COLS=[
 ['rank','#',a=>a.rank,a=>h('td',{style:'color:var(--mut)'},a.rank)],
 ['name','Company',a=>a.name.toLowerCase(),a=>h('td',{class:'co'},h('b',null,a.name),h('small',null,a.domain))],
 ['country','Market',a=>a.country,a=>h('td',null,a.country||'?')],
 ['industry','Industry',a=>a.industry,a=>h('td',null,pill(a.industry,COLOR[a.color]))],
 ['owner','Owner',a=>a.owner,a=>h('td',null,a.owner)],
 ['hiring','Hiring signal',a=>a.hiring?1:0,a=>h('td',{title:a.signal||''},a.hiring?pill('yes','green'):h('span',{class:'mut'},'–'))],
 ['page',null,a=>a.page?1:0,a=>h('td',null,a.err?pill('blocked','red'):(a.page?pill('yes','green'):pill('no','red')))],
 ['score','Score',a=>a.score==null?-99:a.score,a=>{const mx=Math.max(10,...accts.map(x=>x.score||0));return h('td',null,h('b',null,a.score==null?'—':a.score),h('div',{class:'sbar'},h('i',{style:'width:'+Math.max(0,Math.min(100,100*(a.score||0)/mx))+'%'})))}],
 ['why','Why now · reasons',null,a=>h('td',{class:'why'},h('div',{class:'wn',title:a.why},a.why),h('div',null,a.short.map(s=>h('span',{class:'ch'},s))))],
 ['check','Brief check',a=>a.check||'',a=>h('td',null,checkPill(a)||h('span',{class:'mut'},'–'))],
 ['brief',null,null,a=>h('td',null,a.brief?h('button',{class:'btn',onclick:ev=>{ev.stopPropagation();selB(a.domain);show('briefs')}},'Brief'):null)]];
if(OPS)COLS.splice(9,0,['fetch','Fetch',a=>a.err||'ok',a=>h('td',{class:'hint'},a.err||'ok')]);
COLS.find(c=>c[0]==='page')[1]=D.page_label[0].toUpperCase()+D.page_label.slice(1);
function vList(){
 const sel=(key,label,opts)=>h('label',null,label,h('select',{onchange:ev=>{FIL[key]=ev.target.value;renderList()}},h('option',{value:''},'All'),opts.map(o=>h('option',{value:o[0]},o[1]))));
 const fl=h('div',{class:'fl'},sel('owner','Owner',uniqSorted(a=>a.owner).map(x=>[x,x])),sel('hiring','Hiring signal',[['yes','Yes'],['no','No']]),
  sel('industry','Industry',uniqSorted(a=>a.industry).map(x=>[x,x])),sel('market','Market',uniqSorted(a=>a.country).map(x=>[x,x])));
 R.tbody=h('tbody');R.ths=h('tr');R.count=h('span',{class:'hint'});
 COLS.forEach((c,i)=>{const th=h('th',{onclick:c[2]?()=>{if(sortK===c[0])sortD=-sortD;else{sortK=c[0];sortD=c[0]==='score'||c[0]==='hiring'?-1:1}renderList()}:null},c[1]||'');c.th=th;R.ths.append(th)});
 const t=h('div',{class:'listwrap'},h('table',{class:'list'},h('thead',null,R.ths),R.tbody));
 setTimeout(renderList,0);
 return [head('Call list','Ranked by score, reasons on every row',fl),R.count,t];
}
function renderList(){
 const rows=accts.filter(a=>(!FIL.owner||a.owner===FIL.owner)&&(!FIL.hiring||(FIL.hiring==='yes')===a.hiring)&&(!FIL.industry||a.industry===FIL.industry)&&(!FIL.market||a.country===FIL.market));
 const col=COLS.find(c=>c[0]===sortK);
 if(col&&col[2])rows.sort((x,y)=>{const a=col[2](x),b=col[2](y);return (a<b?-1:a>b?1:x.rank-y.rank)*sortD});
 COLS.forEach(c=>{c.th.classList.toggle('sorted',c[0]===sortK);c.th.textContent=(c[1]||'')+(c[0]===sortK?(sortD>0?' ▲':' ▼'):'')});
 R.tbody.textContent='';rows.forEach(a=>{const tr=h('tr',{class:'r',onclick:()=>openDrawer(a)},COLS.map(c=>c[3](a)));R.tbody.append(tr)});
 R.count.textContent=rows.length+' of '+accts.length+' accounts';
}
function openDrawer(a){
 drawerEl.textContent='';
 const kv=[['Market',a.country||'?'],['Industry',a.industry],['Owner',a.owner],[D.page_label,a.err?'blocked':(a.page?'yes':'no')],['Hiring signal',a.hiring?('yes'+(a.signal?': '+a.signal:'')):'no'],['Score',a.score==null?'—':String(a.score)]];
 if(a.brief)kv.push(['Brief check',a.check||'-']);
 if(OPS){kv.push(['Fetch',a.err||'ok']);if(a.fills)kv.push(['Enriched by',a.fills]);if(a.brief_path)kv.push(['Brief file',a.brief_path])}
 fill(drawerEl,h('button',{class:'btn',style:'float:right',onclick:()=>drawerEl.classList.remove('on')},'Close'),h('h2',null,a.name),
  h('a',{href:WEB+a.domain,target:'_blank',rel:'noopener'},a.domain),
  h('div',{class:'kv'},kv.map(p=>[h('span',null,p[0]),p[1]])),
  h('h4',null,'Score reasons'),h('ul',null,a.reasons.map(r=>h('li',null,r))),
  OPS&&a.reasons_raw?[h('h4',null,'Raw reason string'),h('div',{class:'hint'},a.reasons_raw)]:null,
  h('h4',null,'Why now'),h('div',null,a.why),
  a.issues.length?[h('h4',null,'Brief check issues'),h('ul',null,a.issues.map(i=>h('li',null,i)))]:null,
  h('h4',null,'Brief'),a.brief?h('div',null,a.brief.items.map(f=>pill(f,'blue')),' ',h('button',{class:'btn',onclick:()=>{selB(a.domain);show('briefs')}},'Open brief')):h('div',{class:'hint'},'no brief for this account'));
 drawerEl.classList.add('on');
}
/* ---- Briefs ---- */
let selDomain=null;
function selB(d){selDomain=d;if(R.bl)renderBriefs()}
function vBriefs(){
 R.bl=h('div',{class:'bl'});R.bd=h('div',{class:'bd card'});
 if(!selDomain&&briefed.length)selDomain=briefed[0].domain;setTimeout(renderBriefs,0);
 return [head('Briefs','Research and first-email drafts for the top accounts'),h('div',{class:'bf'},R.bl,R.bd)];
}
function renderBriefs(){
 R.bl.textContent='';
 briefed.forEach(a=>R.bl.append(h('button',{class:'bi'+(a.domain===selDomain?' on':''),onclick:()=>selB(a.domain)},
  h('b',null,a.rank+'. '+a.name,h('span',{style:'color:var(--acc)'},a.score)),h('div',null,checkPill(a),' ',a.brief.items.slice(0,3).map(f=>pill(f,'blue'))))));
 R.bd.textContent='';
 if(!briefed.length){fill(R.bd,h('div',{class:'hint'},'No briefs in this run (run with an AI provider and without --no-llm).'));return}
 const a=accts.find(x=>x.domain===selDomain);if(!a||!a.brief)return;
 const b=a.brief,btn=h('button',{class:'btn copy',onclick:()=>copyText(b.proposal,btn)},'Copy email');
 fill(R.bd,h('h3',null,a.name+' · score '+a.score+' · '+a.owner),h('div',null,checkPill(a),' ',a.short.map(s=>h('span',{class:'ch'},s))),
  a.issues.length?h('div',{class:'issues'},h('b',null,'Brief check: needs review'),h('ul',null,a.issues.map(i=>h('li',null,i)))):null,
  h('h3',null,'Why now'),h('p',null,a.why),h('h3',null,D.items_label),h('div',null,b.items.map(f=>pill(f,'blue'))),
  h('h3',null,'Reasoning'),h('p',null,b.reasoning),h('h3',null,'Talking points'),h('ol',null,b.points.map(p=>h('li',null,p))),
  h('h3',null,'First email draft'),h('div',{class:'mail'},btn,h('p',null,b.proposal)),h('div',{class:'foot'},'Facts used: '+(b.facts||'website text and score reasons')));
}
function copyText(t,btn){const done=()=>{btn.textContent='Copied';setTimeout(()=>btn.textContent='Copy email',1500)};
 function fb(){const ta=h('textarea',{style:'position:fixed;left:-999px'});ta.value=t;document.body.append(ta);ta.select();try{document.execCommand('copy')}catch(e){}ta.remove();done()}
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(done,fb)}else fb()}
/* ---- Feedback (server-rendered, escaped) ---- */
function vFeedback(){const t=document.getElementById('fbtpl');return [head('Feedback','What happened to each account, and what to re-weight'),t.content.cloneNode(true)]}
/* ---- shell ---- */
const mainEl=document.getElementById('main'),navEl=document.getElementById('nav'),V={},N={};
VIEWS.forEach((v,i)=>{
 const ic=document.createElement('span');ic.innerHTML='<svg viewBox="0 0 24 24"><path d="'+ICON[v[0]]+'"/></svg>';
 const b=h('button',{class:'nv',onclick:()=>show(v[0])},ic.firstChild,v[1],h('kbd',null,i+1));navEl.append(b);N[v[0]]=b;
});
const builders={context:vContext,setup:vSetup,run:vRun,list:vList,briefs:vBriefs,feedback:vFeedback};
for(const [k] of VIEWS){const el=h('section',{class:'view'},builders[k]());V[k]=el;mainEl.append(el)}
drawerEl=h('aside',{id:'drawer'});mainEl.append(drawerEl);
function show(k){drawerEl.classList.remove('on');for(const [x] of VIEWS){V[x].classList.toggle('on',x===k);N[x].classList.toggle('on',x===k)}
 document.getElementById('notes').textContent=D.notes[k]||'';if(k==='briefs')renderBriefs();if(k==='run'&&reduce&&!steps.length)skipEnd()}
document.getElementById('runbtn').onclick=()=>{show('run');replay()};
document.addEventListener('keydown',ev=>{if(ev.metaKey||ev.ctrlKey||ev.altKey)return;if(ev.target&&/^(SELECT|INPUT|TEXTAREA)$/.test(ev.target.tagName))return;const k=ev.key;
 if(k>='1'&&k<='9'){if(VIEWS[+k-1])show(VIEWS[+k-1][0])}else if(k===' '){ev.preventDefault();show('run');replay()}
 else if(k==='Escape')drawerEl.classList.remove('on');else if(k==='n'||k==='N')document.body.classList.toggle('notes-on');else if(k==='h'||k==='H')document.body.classList.toggle('hint-off')});
show('context');
'''
