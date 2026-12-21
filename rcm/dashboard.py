"""Offline interactive dashboard: one self-contained HTML file. Filters, click-to-filter charts, a sortable work queue
and a what-if panel all run in the browser from data embedded in the file. No libraries, no network calls."""
from __future__ import annotations

import html
from pathlib import Path

from . import dashboard_data
from .dashboard_js import JS

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e4e3de;--a:#2563eb;--b:#94a3b8;--bad:#c2410c;--good:#15803d}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1f1f1d;--ink:#ecebe6;--muted:#a3a29b;--line:#34332f;--a:#60a5fa;--b:#64748b;--bad:#fb923c;--good:#4ade80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:24px 16px 48px}h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:0 0 12px}
.sub{color:var(--muted);margin:0 0 20px}.grid{display:grid;gap:12px}.k{grid-template-columns:repeat(4,1fr)}.k3{grid-template-columns:repeat(3,1fr)}@media (max-width:760px){.k,.k3{grid-template-columns:repeat(2,1fr)}}.grid>*{min-width:0}.sx{overflow-x:auto}.sx svg{min-width:440px}.sx.wide svg{min-width:720px}
.two{grid-template-columns:1fr 1fr}@media (max-width:860px){.two{grid-template-columns:1fr}}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.kv{font-size:24px;font-weight:600;font-variant-numeric:tabular-nums}.kl{color:var(--muted);font-size:12px}.kn{color:var(--muted);font-size:11px;margin-top:2px}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500}td.n,th.n{text-align:right}.tw{overflow-x:auto}svg text{fill:var(--ink);font-size:11px}svg .m{fill:var(--muted)}
.pill{display:inline-block;padding:1px 7px;border-radius:9px;font-size:11px;border:1px solid var(--line)}.note{color:var(--muted);font-size:12px;margin-top:8px}
section{margin-top:18px}
:root{--on:#fff}@media (prefers-color-scheme:dark){:root{--on:#0b1220}}
.bar{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:0 0 10px}.bar>summary{cursor:pointer;font-weight:600}.bar .in{display:grid;gap:10px;margin-top:10px}
.stick{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);padding:8px 0;margin:0 0 14px}
.row{display:flex;flex-wrap:wrap;gap:8px 10px;align-items:center}.lb{font-size:12px;color:var(--muted);min-width:78px}
.row label{display:flex;flex-direction:column;gap:2px;font-size:11px;color:var(--muted);min-width:0}
select,input[type=search]{font:inherit;font-size:13px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:7px;padding:6px 8px;max-width:100%}
input[type=range]{width:100%;accent-color:var(--a)}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip,.btn,.tag{font:inherit;font-size:12.5px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:5px 12px;cursor:pointer}
.chip[aria-pressed=true]{background:var(--a);color:var(--on);border-color:var(--a)}.chip.alt{border-style:dashed}
.btn{border-radius:7px}.btn.go{background:var(--a);color:var(--on);border-color:var(--a)}
.tag{padding:2px 9px;font-size:12px;background:var(--card);margin:0 4px 0 0}.tag:hover,.chip:hover,.btn:hover{border-color:var(--a)}
button:focus-visible,select:focus-visible,input:focus-visible,[tabindex]:focus-visible{outline:2px solid var(--a);outline-offset:2px}
.hit{cursor:pointer}.hit:hover rect:nth-of-type(2){filter:brightness(1.12)}
#f-sum{font-size:13px;flex:1;min-width:240px}
th.sort{cursor:pointer;white-space:nowrap}th.sort:hover{color:var(--ink)}
.help summary{cursor:pointer;font-weight:600}.help ul{margin:8px 0 0;padding-left:18px;color:var(--muted)}
.tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-bottom:8px}
.two2{grid-template-columns:1fr 1fr}.grid.two2{display:grid;gap:16px}
.wi{display:grid;grid-template-columns:minmax(180px,1fr) minmax(180px,1fr);gap:12px;margin-bottom:12px}@media (max-width:620px){.wi,.two2{grid-template-columns:1fr}}
.sub2{color:var(--muted);font-weight:400;font-size:12px}
"""


def _usd(x: float, short=True) -> str:
    if short and abs(x) >= 1_000_000:
        return f"${x / 1_000_000:.2f}M"
    if short and abs(x) >= 10_000:
        return f"${x / 1000:.0f}K"
    return f"${x:,.0f}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _table(headers: list[str], data: list[list], numeric: set[int] = frozenset()) -> str:
    th = "".join(f'<th class="{"n" if i in numeric else ""}">{html.escape(h)}</th>' for i, h in enumerate(headers))
    trs = "".join("<tr>" + "".join(f'<td class="{"n" if i in numeric else ""}">{html.escape(str(c))}</td>'
                                   for i, c in enumerate(r)) + "</tr>" for r in data)
    return f'<div class="tw"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


def render(con, kpis: dict, results: dict) -> str:
    from .db import has_source
    k = kpis
    if has_source(con, "synthetic"):
        data_label, footer = "synthetic data", "All patients, providers and amounts are synthetic."
    else:
        deid = has_source(con, "deidentified")
        data_label = "loaded data" + (" (de-identified)" if deid else "")
        footer = ("Patient identifiers are de-identified." if deid else
                  "Contains identifiable patient data: keep this file inside the organization.")
    cards = [
        ("Net collection rate", _pct(k["net_collection_rate"]), "collected ÷ contracted allowed"),
        ("Initial denial rate", _pct(k["initial_denial_rate"]), f"{k['claims_adjudicated']:,} adjudicated claims"),
        ("Clean claim rate", _pct(k["clean_claim_rate"]), "paid in full, first pass"),
        ("Days in A/R", f"{k['days_in_ar']:.1f}", "open A/R ÷ avg daily charges (90d)"),
        ("Open A/R", _usd(k["open_ar"]), "pending claims + workable denials"),
        ("Payer paid", _usd(k["payer_paid"]), f"of {_usd(k['charges'])} billed"),
        ("Avg days to pay", f"{k['avg_days_dos_to_payment']:.0f}", "date of service → 835"),
        ("Denied dollars", _usd(k["denied"]), "all denied lines"),
    ]
    card_html = "".join(f'<div class="card"><div class="kl">{a}</div><div class="kv">{b}</div><div class="kn">{c}</div></div>'
                        for a, b, c in cards)

    s, po, pm, rc, st = (results.get(x, {}) for x in ("scrubber", "posting", "prediction", "recovery", "status"))
    drv = s.get("by_driver") or {}
    scrub_table = _table(["Denial driver", "Denied lines", "Caught pre-submission", "Recall"],
                         [[d, v["denied_lines"], v["caught"], _pct(v["recall"])] for d, v in drv.items()], {1, 2, 3})
    feats = pm.get("top_features") or []

    def mcard(title, value, note):
        return f'<div class="card"><div class="kl">{title}</div><div class="kv">{value}</div><div class="kn">{note}</div></div>'

    module_cards = "".join([
        mcard("Scrubber: denials caught", _pct(s.get("recall", 0)), f"{s.get('precision', 0) * 100:.0f}% precision · {_usd(s.get('preventable_dollars', 0))} preventable"),
        (mcard("Denial model AUC", f"{pm['auc']:.3f}", f"top-10% precision {_pct(pm['precision_top_10pct'])}") if pm.get("auc") is not None
         else mcard("Denial model", "—", pm.get("skipped") or "not run (scikit-learn not installed or --no-model)")),
        mcard("Expected recovery", _usd(rc.get("expected_recovery_dollars", 0)), f"{rc.get('open', 0)} open items · {rc.get('due_in_14_days', 0)} due ≤14 days"),
        mcard("Underpayments found", _usd(po.get("underpaid_dollars", 0)), f"{po.get('underpayments', 0)} lines below contract"),
        mcard("835 posting exceptions", str(po.get("exceptions", 0)), f"{po.get('claims_posted', 0):,} claims posted from 835 files"),
        mcard("AI calls to restricted payers", str(st.get("ai_voice_calls_to_prohibited_payers", 0)), "must stay 0"),
    ])

    payload = dashboard_data.to_json(dashboard_data.build(con, k["as_of"]))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RCM Command Center</title><style>{CSS}</style></head><body><div class="wrap">
<h1>RCM Command Center</h1>
<p class="sub">Snapshot {k['as_of']} · {data_label} · interactive: filter, click and explore</p>

<details class="card help"><summary>How to use this dashboard</summary><ul>
<li>Pick filters in the bar below, or press a <b>Try</b> button for a ready-made view. Every number on the page recalculates.</li>
<li>Click any bar (payer family, denial reason, payer) or any month in the chart to filter by it. Click it again to clear.</li>
<li>The work queue sorts when you click a column heading, and <b>Export CSV</b> saves exactly what you see.</li>
<li>The what-if panel shows what preventing a share of denials would be worth for the claims you have selected.</li>
<li>The address in your browser remembers your view, so you can bookmark it or press <b>Copy link</b>.</li></ul></details>

<details class="bar" id="bar" open><summary>Filters</summary><div class="in">
<div class="row"><span class="lb">Payer family</span><div id="f-fam" class="chips"></div></div>
<div class="row">
<label>Payer<select id="f-payer"></select></label>
<label>Specialty<select id="f-spec"></select></label>
<label>From month<select id="f-m0"></select></label>
<label>To month<select id="f-m1"></select></label>
<label>Denial reason<select id="f-reason"></select></label>
<label>Claims<select id="f-out"><option value="all">All claims</option><option value="denied">Denied or partly paid</option><option value="clean">Clean (paid first pass)</option><option value="open">Not yet adjudicated</option></select></label>
</div>
<div class="row"><span class="lb">Work queue</span>
<label>Deadline<select id="f-due"><option value="0">Any</option><option value="14">Within 14 days</option><option value="30">Within 30 days</option><option value="60">Within 60 days</option></select></label>
<label>Denied at least<select id="f-min"><option value="0">Any amount</option><option value="50000">$500</option><option value="100000">$1,000</option><option value="500000">$5,000</option></select></label>
<label>Search claim, payer, CPT, team<input type="search" id="f-q" placeholder="e.g. 29881 or Aetna" autocomplete="off"></label></div>
<div class="row"><span class="lb">Try</span><div id="f-presets" class="chips"></div></div>
</div></details>
<div class="stick"><div class="row"><div id="f-sum" aria-live="polite"></div><button type="button" class="btn go" data-act="reset">Reset all</button><button type="button" class="btn" data-act="copy">Copy link to this view</button></div></div>
<noscript><p class="note">The filters need JavaScript. The headline numbers below are the unfiltered totals.</p></noscript>

<div class="grid k" id="kpis">{card_html}</div>

<section class="card"><h2>Charges vs payer payments by month of service <span class="sub2">· click a month to filter</span></h2><div id="monthly"></div>
<p class="note"><span class="pill" style="background:var(--b)">&nbsp;</span> charges &nbsp; <span class="pill" style="background:var(--a)">&nbsp;</span> payer paid. Recent months are still being adjudicated.</p></section>

<section><h2>What each module did <span class="sub2">· whole run, not affected by filters</span></h2><div class="grid k3">{module_cards}</div></section>

<section class="grid two">
<div class="card"><h2>Initial denial rate by payer family <span class="sub2">· click to filter</span></h2><div id="c-fam"></div></div>
<div class="card"><h2>Denied dollars by reason <span class="sub2">· click to filter</span></h2><div id="c-carc"></div></div>
<div class="card"><h2>Denied dollars by payer <span class="sub2">· top 8, click to filter</span></h2><div id="c-payer"></div></div>
<div class="card"><h2>A/R aging (by date of service)</h2><div id="c-aging"></div></div>
</section>

<section class="card"><h2>What if you prevented denials?</h2>
<div class="wi"><label class="kl">Which denials<select id="wi-reason"></select></label>
<label class="kl">Share prevented: <b id="wi-pct-v"></b><input type="range" id="wi-pct" min="0" max="100" step="5" value="25"></label></div>
<div id="wi-out"></div>
<p class="note">A back-of-envelope estimate for the claims you have selected: it assumes each prevented claim is paid, and counts a claim once even if it carries several denial reasons. Real prevention depends on the fix.</p></section>

<section class="grid two">
<div class="card"><h2>Scrubber: denials it would have stopped</h2>{scrub_table}
<p class="note">Non-covered services can't be caught before submission; they need a benefits check at scheduling.</p></div>
<div class="card"><h2>Denial model: strongest signals</h2>{_table(["Feature", "Importance"], [[f, f"{v:.4f}"] for f, v in feats[:8]], {1}) if feats else "<p class='note'>Model not run.</p>"}</div>
</section>

<section class="card"><div class="tools"><h2>Denial recovery work queue <span class="sub2" id="q-sum"></span></h2><button type="button" class="btn" data-act="export">Export CSV</button></div>
<div id="q-table"></div><p><button type="button" class="btn" id="q-more" data-act="more">Show more</button></p>
<p class="note">Priority = denied $ × chance of recovery × urgency (deadline from payer appeal or filing limit). Click a heading to sort.</p></section>

<section class="grid two">
<div class="card"><h2>Open recovery items by team</h2><div id="c-team"></div></div>
<div class="card"><h2>Underpayments vs contract, by payer</h2><div id="c-under"></div></div>
</section>

<section class="grid two">
<div class="card"><h2>Claim-status follow-up by channel</h2><div id="c-chan"></div>
<p class="note">EDI 276/277 first. Escalations go only to channels the payer's AI-call policy allows.</p></div>
<div class="card"><h2>Claim-status escalations</h2><div id="w-table"></div></div>
</section>
<p class="note">{footer} The page embeds claim-level rows so it can filter offline. Generated by rcm-platform.</p>
</div>
<script type="application/json" id="rcm-data">{payload}</script>
<script>{JS}</script></body></html>"""


def write(con, kpis: dict, results: dict, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(render(con, kpis, results), encoding="utf-8")
    return path
