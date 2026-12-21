"""Browser code for the interactive dashboard (plain JavaScript, no libraries, no network calls)."""

JS = r"""
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("rcm-data").textContent);
  var C = D.c, N = D.n, M = D.months.length, FAM = D.payers.map(function (p) { return p.fam; });
  var CHAN = {EDI_276: "EDI 276/277", BILLING_TEAM: "Billing team (unbilled)", IVR_BOT: "Payer IVR (bot)",
              PORTAL: "Portal / staff", AI_VOICE: "AI voice agent", HUMAN_CALL: "Staff call"};
  var BUCKETS = ["0-30", "31-60", "61-90", "91-120", "120+"];
  var DEF = {fam: [], payer: -1, spec: -1, m0: 0, m1: Math.max(M - 1, 0), reason: -1, out: "all", q: "", due: 0, minDen: 0};
  var S = JSON.parse(JSON.stringify(DEF)), T = {key: "pri", dir: -1, show: 15}, W = {reason: -1, pct: 25};
  var $ = function (id) { return document.getElementById(id); };

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function usd(c, full) { var x = c / 100, a = Math.abs(x); if (!full && a >= 1e6) return "$" + (x / 1e6).toFixed(2) + "M"; if (!full && a >= 1e4) return "$" + Math.round(x / 1e3) + "K"; return "$" + Math.round(x).toLocaleString("en-US"); }
  function pct(x) { return (x * 100).toFixed(1) + "%"; }
  function num(n) { return Math.round(n).toLocaleString("en-US"); }
  function monLabel(m) { return m.slice(5) + "/" + m.slice(2, 4); }

  /* ---------- filtering ---------- */
  function mask(skip) {
    var m = new Uint8Array(N), fs = null, i;
    if (S.fam.length && skip !== "fam") { fs = {}; S.fam.forEach(function (f) { fs[f] = 1; }); }
    var rb = (S.reason >= 0 && skip !== "reason") ? (1 << S.reason) : 0, useM = skip !== "mon";
    for (i = 0; i < N; i++) {
      if (fs && !fs[FAM[C.payer[i]]]) continue;
      if (S.payer >= 0 && skip !== "payer" && C.payer[i] !== S.payer) continue;
      if (S.spec >= 0 && C.spec[i] !== S.spec) continue;
      if (useM && (C.mon[i] < S.m0 || C.mon[i] > S.m1)) continue;
      if (rb && !(C.rm[i] & rb)) continue;
      if (S.out === "denied" && !C.dn[i]) continue;
      if (S.out === "clean" && !C.cl[i]) continue;
      if (S.out === "open" && C.adj[i]) continue;
      m[i] = 1;
    }
    return m;
  }

  function kpi(m) {
    var k = {ch: 0, pd: 0, rs: 0, con: 0, exp: 0, nadj: 0, nden: 0, ncl: 0, den: 0, l90: 0, dtp: 0, n: 0, ar: {}, open: 0}, i, age, key;
    BUCKETS.forEach(function (b) { k.ar[b] = 0; });
    for (i = 0; i < N; i++) {
      if (!m[i]) continue;
      k.n++;
      k.con += C.con[i]; k.den += C.den[i];
      if (C.adj[i]) { k.ch += C.chg[i]; k.pd += C.paid[i]; k.rs += C.resp[i]; k.nadj++; k.nden += C.dn[i]; k.ncl += C.cl[i]; k.exp += C.exp[i]; k.dtp += C.dtp[i]; }
      var amt = C.opd[i] + (C.adj[i] ? 0 : C.chg[i]);
      if (amt) {
        age = D.asofDay - C.dos[i];
        key = age <= 30 ? "0-30" : age <= 60 ? "31-60" : age <= 90 ? "61-90" : age <= 120 ? "91-120" : "120+";
        k.ar[key] += amt; k.open += amt;
      }
      if (C.f1[i] && C.dos[i] > D.asofDay - 90) k.l90 += C.chg[i];
    }
    k.ncr = k.exp ? (k.pd + k.rs) / k.exp : (k.ch > k.con ? (k.pd + k.rs) / (k.ch - k.con) : 0);
    k.denial = k.nadj ? k.nden / k.nadj : 0;
    k.clean = k.nadj ? k.ncl / k.nadj : 0;
    k.dar = k.l90 ? k.open / (k.l90 / 90) : 0;
    k.dtpAvg = k.nadj ? k.dtp / k.nadj : 0;
    return k;
  }

  /* ---------- small chart helpers ---------- */
  function hbar(items, o) {
    o = o || {};
    if (!items.length) return "<p class='note'>No data for this selection.</p>";
    var W0 = 520, row = 24, lab = o.lab || 150, room = o.room || 70, vmax = Math.max.apply(null, items.map(function (x) { return x.v; })) || 1;
    var out = ['<div class="sx"><svg viewBox="0 0 ' + W0 + " " + (row * items.length + 4) + '" width="100%" role="img">'];
    items.forEach(function (it, i) {
      var y = i * row + 4, w = Math.max((W0 - lab - room) * it.v / vmax, 1), on = it.on, dim = it.dim ? ' opacity=".4"' : "";
      var attr = it.act ? ' data-act="' + it.act + '" data-k="' + it.k + '" class="hit" tabindex="0" role="button" aria-label="Filter by ' + esc(it.label) + '"' : "";
      out.push("<g" + attr + "><rect x='0' y='" + y + "' width='" + W0 + "' height='" + (row - 2) + "' fill='transparent'/>" +
        "<text x='0' y='" + (y + 13) + "'" + (on ? " font-weight='700'" : "") + ">" + esc(it.label) + "</text>" +
        "<rect x='" + lab + "' y='" + (y + 2) + "' width='" + w.toFixed(1) + "' height='14' rx='3' fill='" + (o.color || "var(--a)") + "'" + dim + (on ? " stroke='var(--ink)' stroke-width='2'" : "") + "/>" +
        "<text x='" + (lab + w + 6).toFixed(1) + "' y='" + (y + 13) + "' class='m'>" + esc(it.text) + "</text></g>");
    });
    return out.join("") + "</svg></div>";
  }

  function monthly(m) {
    var W0 = 1080, H = 220, pl = 52, pb = 26, ph = H - pb - 10, ch = [], pd = [], i, vmax = 1;
    for (i = 0; i < M; i++) { ch.push(0); pd.push(0); }
    for (i = 0; i < N; i++) if (m[i]) { ch[C.mon[i]] += C.chg[i]; pd[C.mon[i]] += C.paid[i]; }
    ch.forEach(function (v, j) { vmax = Math.max(vmax, v, pd[j]); });
    var slot = (W0 - pl) / M, bw = slot * 0.34, full = S.m0 === 0 && S.m1 === M - 1;
    var out = ['<div class="sx wide"><svg viewBox="0 0 ' + W0 + " " + H + '" width="100%" role="img">'];
    for (var t = 0; t <= 4; t++) {
      var y = 10 + ph - ph * t / 4;
      out.push("<line x1='" + pl + "' x2='" + W0 + "' y1='" + y.toFixed(1) + "' y2='" + y.toFixed(1) + "' stroke='var(--line)'/><text x='" + (pl - 6) + "' y='" + (y + 4).toFixed(1) + "' text-anchor='end' class='m'>" + usd(vmax * t / 4) + "</text>");
    }
    for (i = 0; i < M; i++) {
      var x = pl + i * slot + slot * 0.14, inside = i >= S.m0 && i <= S.m1, op = (full || inside) ? "" : " opacity='.3'";
      out.push("<g data-act='month' data-k='" + i + "' class='hit' tabindex='0' role='button' aria-label='Filter to " + D.months[i] + "'><rect x='" + (pl + i * slot).toFixed(1) + "' y='0' width='" + slot.toFixed(1) + "' height='" + H + "' fill='transparent'/>");
      [[ch[i], "var(--b)", "charges"], [pd[i], "var(--a)", "paid"]].forEach(function (s, j) {
        var h = ph * s[0] / vmax;
        out.push("<rect x='" + (x + j * bw).toFixed(1) + "' y='" + (10 + ph - h).toFixed(1) + "' width='" + (bw - 2).toFixed(1) + "' height='" + h.toFixed(1) + "' rx='2' fill='" + s[1] + "'" + op + "><title>" + D.months[i] + " " + s[2] + ": " + usd(s[0], true) + "</title></rect>");
      });
      out.push("<text x='" + (x + bw).toFixed(1) + "' y='" + (H - 8) + "' text-anchor='middle' class='m'>" + monLabel(D.months[i]) + "</text></g>");
    }
    return out.join("") + "</svg></div>";
  }

  /* ---------- sections ---------- */
  function renderKpis(m) {
    var k = kpi(m), b = BASE, filtered = JSON.stringify(S) !== JSON.stringify(DEF);
    function d(v, base, isPct) { if (!filtered) return ""; var diff = v - base; if (Math.abs(diff) < 1e-9) return " · same as all"; return " · " + (diff > 0 ? "▲ " : "▼ ") + (isPct ? Math.abs(diff * 100).toFixed(1) + " pts" : Math.abs(diff).toFixed(1)) + " vs all"; }
    var cards = [
      ["Net collection rate", pct(k.ncr), "collected ÷ contracted allowed" + d(k.ncr, b.ncr, true)],
      ["Initial denial rate", pct(k.denial), num(k.nadj) + " adjudicated claims" + d(k.denial, b.denial, true)],
      ["Clean claim rate", pct(k.clean), "paid in full, first pass" + d(k.clean, b.clean, true)],
      ["Days in A/R", k.dar.toFixed(1), "open A/R ÷ avg daily charges (90d)" + d(k.dar, b.dar, false)],
      ["Open A/R", usd(k.open * 1), "pending claims + workable denials"],
      ["Payer paid", usd(k.pd), "of " + usd(k.ch) + " billed"],
      ["Avg days to pay", k.dtpAvg.toFixed(0), "date of service → 835"],
      ["Denied dollars", usd(k.den), "all denied lines"]
    ];
    $("kpis").innerHTML = cards.map(function (c) { return '<div class="card"><div class="kl">' + c[0] + '</div><div class="kv">' + c[1] + '</div><div class="kn">' + c[2] + "</div></div>"; }).join("");
    return k;
  }

  function renderCharts(m) {
    $("monthly").innerHTML = monthly(mask("mon"));
    var mf = mask("fam"), byF = D.families.map(function () { return [0, 0]; }), i;
    for (i = 0; i < N; i++) if (mf[i] && C.adj[i]) { var f = FAM[C.payer[i]]; byF[f][0]++; byF[f][1] += C.dn[i]; }
    var items = D.families.map(function (n, j) { return {label: n, v: byF[j][0] ? byF[j][1] / byF[j][0] : 0, text: pct(byF[j][0] ? byF[j][1] / byF[j][0] : 0) + " · " + num(byF[j][0]), act: "fam", k: j, on: S.fam.indexOf(j) >= 0, dim: S.fam.length && S.fam.indexOf(j) < 0}; })
      .filter(function (x, j) { return byF[j][0] > 0; }).sort(function (a, b) { return b.v - a.v; });
    $("c-fam").innerHTML = hbar(items, {color: "var(--bad)", lab: 90, room: 110});

    var mr = mask("reason"), rs = D.reasons.map(function () { return [0, 0]; });
    for (i = 0; i < D.a.c.length; i++) if (mr[D.a.c[i]]) { rs[D.a.r[i]][0] += D.a.amt[i]; rs[D.a.r[i]][1]++; }
    items = D.reasons.map(function (r, j) { return {label: r.code + " · " + r.label, v: rs[j][0], text: usd(rs[j][0]), act: "reason", k: j, on: S.reason === j, dim: S.reason >= 0 && S.reason !== j}; })
      .filter(function (x) { return x.v > 0; }).sort(function (a, b) { return b.v - a.v; });
    $("c-carc").innerHTML = hbar(items, {color: "var(--bad)", lab: 170, room: 60});

    var mp = mask("payer"), pp = D.payers.map(function () { return 0; });
    for (i = 0; i < N; i++) if (mp[i]) pp[C.payer[i]] += C.den[i];
    items = D.payers.map(function (p, j) { return {label: p.name.slice(0, 24), v: pp[j], text: usd(pp[j]), act: "payer", k: j, on: S.payer === j, dim: S.payer >= 0 && S.payer !== j}; })
      .filter(function (x) { return x.v > 0; }).sort(function (a, b) { return b.v - a.v; }).slice(0, 8);
    $("c-payer").innerHTML = hbar(items, {color: "var(--bad)", lab: 170, room: 60});
  }

  function renderAging(k) {
    $("c-aging").innerHTML = hbar(BUCKETS.map(function (b) { return {label: b + " days", v: k.ar[b], text: usd(k.ar[b])}; }), {lab: 90, room: 60});
  }

  var rowsCache = [];
  function recoveryRows(m) {
    var Q = D.q, out = [], needle = S.q.trim().toLowerCase();
    for (var j = 0; j < Q.id.length; j++) {
      var c = Q.c[j];
      if (!m[c]) continue;
      if (S.due && Q.left[j] > S.due) continue;
      if (S.minDen && Q.den[j] < S.minDen) continue;
      var pn = D.payers[C.payer[c]].name;
      if (needle && (Q.id[j] + " " + pn + " " + Q.cpt[j] + " " + Q.cause[j] + " " + Q.team[j] + " " + Q.act[j]).toLowerCase().indexOf(needle) < 0) continue;
      out.push({id: Q.id[j], payer: pn, cpt: Q.cpt[j], cause: Q.cause[j], act: Q.act[j], team: Q.team[j], den: Q.den[j], left: Q.left[j], pri: Q.pri[j]});
    }
    var key = T.key, dir = T.dir;
    out.sort(function (a, b) { var x = a[key], y = b[key]; return (x < y ? -1 : x > y ? 1 : 0) * dir; });
    return out;
  }

  function renderQueue(m) {
    var r = rowsCache = recoveryRows(m), shown = r.slice(0, T.show), cols = [["id", "Claim"], ["payer", "Payer"], ["cpt", "CPT"], ["cause", "Root cause"], ["act", "Action"], ["team", "Team"], ["den", "Denied", 1], ["left", "Days left", 1], ["pri", "Priority", 1]];
    var tot = r.reduce(function (s, x) { return s + x.den; }, 0);
    $("q-sum").textContent = num(r.length) + " open items · " + usd(tot, true) + " denied" + (r.length > shown.length ? " · showing " + shown.length : "");
    var th = cols.map(function (c) { var on = T.key === c[0]; return '<th class="' + (c[2] ? "n " : "") + 'sort" data-act="sort" data-k="' + c[0] + '" tabindex="0" role="button" aria-label="Sort by ' + c[1] + '">' + c[1] + (on ? (T.dir > 0 ? " ▲" : " ▼") : "") + "</th>"; }).join("");
    var tr = shown.map(function (x) { return "<tr><td>" + esc(x.id) + "</td><td>" + esc(x.payer) + "</td><td>" + esc(x.cpt) + "</td><td>" + esc(x.cause) + "</td><td>" + esc(x.act) + "</td><td>" + esc(x.team) + '</td><td class="n">' + usd(x.den, true) + '</td><td class="n">' + x.left + '</td><td class="n">' + Math.round(x.pri).toLocaleString("en-US") + "</td></tr>"; }).join("");
    $("q-table").innerHTML = r.length ? '<div class="tw"><table><thead><tr>' + th + "</tr></thead><tbody>" + tr + "</tbody></table></div>" : "<p class='note'>No open recovery items match. Loosen a filter or press Reset.</p>";
    $("q-more").hidden = r.length <= shown.length;
    $("q-more").textContent = "Show " + Math.min(15, r.length - shown.length) + " more";
    var team = {};
    r.forEach(function (x) { team[x.team] = (team[x.team] || 0) + 1; });
    $("c-team").innerHTML = hbar(Object.keys(team).map(function (t) { return {label: t, v: team[t], text: String(team[t])}; }).sort(function (a, b) { return b.v - a.v; }), {lab: 180, room: 50});
  }

  function renderStatusUnder(m) {
    var W_ = D.w, ch = {}, rows = [], j, needle = S.q.trim().toLowerCase();
    for (j = 0; j < W_.id.length; j++) {
      if (!m[W_.c[j]]) continue;
      ch[W_.ch[j]] = (ch[W_.ch[j]] || 0) + 1;
      if (W_.ch[j] === "EDI_276") continue;
      var p = D.payers[C.payer[W_.c[j]]];
      if (needle && (W_.id[j] + " " + p.name + " " + W_.reason[j]).toLowerCase().indexOf(needle) < 0) continue;
      rows.push([W_.id[j], p.name, p.ai, W_.reason[j], W_.days[j], CHAN[W_.ch[j]] || W_.ch[j], W_.why[j]]);
    }
    $("c-chan").innerHTML = hbar(Object.keys(ch).map(function (c) { return {label: CHAN[c] || c, v: ch[c], text: String(ch[c])}; }).sort(function (a, b) { return b.v - a.v; }), {lab: 170, room: 50});
    var head = ["Claim", "Payer", "AI-call policy", "Reason", "Days", "Channel", "Why"];
    $("w-table").innerHTML = rows.length ? '<div class="tw"><table><thead><tr>' + head.map(function (h, i) { return '<th class="' + (i === 4 ? "n" : "") + '">' + h + "</th>"; }).join("") + "</tr></thead><tbody>" +
      rows.slice(0, 10).map(function (r) { return "<tr>" + r.map(function (c, i) { return '<td class="' + (i === 4 ? "n" : "") + '">' + esc(c) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>" +
      (rows.length > 10 ? "<p class='note'>Showing 10 of " + rows.length + " escalations, highest priority first.</p>" : "") : "<p class='note'>No escalations for this selection.</p>";

    var U = D.u, byP = {};
    for (j = 0; j < U.c.length; j++) if (m[U.c[j]]) { var n = D.payers[C.payer[U.c[j]]].name; byP[n] = byP[n] || [0, 0]; byP[n][0] += U.v[j]; byP[n][1]++; }
    $("c-under").innerHTML = hbar(Object.keys(byP).map(function (n) { return {label: n.slice(0, 26), v: byP[n][0], text: usd(byP[n][0], true) + " · " + byP[n][1] + " lines"}; }).sort(function (a, b) { return b.v - a.v; }).slice(0, 8), {lab: 190, room: 130});
  }

  function renderWhatIf(m, k) {
    var bit = W.reason >= 0 ? (1 << W.reason) : 0, claims = 0, dollars = 0, i;
    for (i = 0; i < N; i++) if (m[i] && C.dn[i] && (!bit || (C.rm[i] & bit))) { claims++; dollars += C.den[i]; }
    var f = W.pct / 100, newDenial = k.nadj ? (k.nden - f * claims) / k.nadj : 0, label = W.reason >= 0 ? D.reasons[W.reason].label.toLowerCase() : "all reasons";
    $("wi-out").innerHTML = '<div class="grid two2"><div><div class="kl">Denied dollars avoided</div><div class="kv">' + usd(f * dollars, true) + '</div><div class="kn">of ' + usd(dollars, true) + " on " + num(claims) + " claims (" + esc(label) + ')</div></div>' +
      '<div><div class="kl">Initial denial rate</div><div class="kv">' + pct(k.denial) + " → " + pct(newDenial) + '</div><div class="kn">' + (k.denial - newDenial >= 0 ? "down " : "up ") + Math.abs((k.denial - newDenial) * 100).toFixed(1) + " pts, for the claims shown above</div></div></div>";
    $("wi-pct-v").textContent = W.pct + "%";
  }

  /* ---------- filter bar ---------- */
  function opt(v, t, sel) { return '<option value="' + v + '"' + (sel ? " selected" : "") + ">" + esc(t) + "</option>"; }
  function buildBar() {
    $("f-fam").innerHTML = D.families.map(function (n, i) { return '<button type="button" class="chip" data-act="fam" data-k="' + i + '" aria-pressed="false">' + esc(n) + "</button>"; }).join("");
    $("f-payer").innerHTML = opt(-1, "All payers", 1) + D.payers.map(function (p, i) { return opt(i, p.name); }).join("");
    $("f-spec").innerHTML = opt(-1, "All specialties", 1) + D.specs.map(function (s, i) { return opt(i, s); }).join("");
    var mo = D.months.map(function (m, i) { return opt(i, m); }).join("");
    $("f-m0").innerHTML = mo; $("f-m1").innerHTML = mo;
    $("f-reason").innerHTML = opt(-1, "All denial reasons", 1) + D.reasons.map(function (r, i) { return opt(i, r.code + " · " + r.label); }).join("");
    $("wi-reason").innerHTML = opt(-1, "all reasons", 1) + D.reasons.map(function (r, i) { return opt(i, r.label); }).join("");
  }
  function syncBar() {
    var chips = $("f-fam").children, i;
    for (i = 0; i < chips.length; i++) { var on = S.fam.indexOf(i) >= 0; chips[i].setAttribute("aria-pressed", on ? "true" : "false"); }
    $("f-payer").value = S.payer; $("f-spec").value = S.spec; $("f-m0").value = S.m0; $("f-m1").value = S.m1;
    $("f-reason").value = S.reason; $("f-out").value = S.out; $("f-due").value = S.due; $("f-min").value = S.minDen;
    if ($("f-q").value !== S.q) $("f-q").value = S.q;
    $("wi-reason").value = W.reason; $("wi-pct").value = W.pct;
  }
  function describe() {
    var t = [];
    function add(label, key) { t.push('<button type="button" class="tag" data-act="rm" data-k="' + key + '" aria-label="Remove filter ' + esc(label) + '">' + esc(label) + " ✕</button>"); }
    S.fam.forEach(function (f) { add(D.families[f], "fam:" + f); });
    if (S.payer >= 0) add(D.payers[S.payer].name, "payer");
    if (S.spec >= 0) add(D.specs[S.spec], "spec");
    if (S.m0 > 0 || S.m1 < M - 1) add(D.months[S.m0] + (S.m0 === S.m1 ? "" : " to " + D.months[S.m1]), "mon");
    if (S.reason >= 0) add(D.reasons[S.reason].code + " · " + D.reasons[S.reason].label, "reason");
    if (S.out !== "all") add({denied: "Denied claims", clean: "Clean claims", open: "Not yet adjudicated"}[S.out], "out");
    if (S.due) add("Due within " + S.due + " days", "due");
    if (S.minDen) add("Denied ≥ " + usd(S.minDen, true), "min");
    if (S.q.trim()) add("Search: " + S.q.trim(), "q");
    return t.join("");
  }

  /* ---------- state in the page address so a view can be bookmarked ---------- */
  function save() { try { history.replaceState(null, "", "#v=" + encodeURIComponent(JSON.stringify(S))); } catch (e) { /* file:// in some browsers */ } }
  function load() {
    try {
      var h = decodeURIComponent((location.hash || "").replace(/^#v=/, ""));
      if (!h) return;
      var s = JSON.parse(h);
      Object.keys(DEF).forEach(function (k) { if (typeof s[k] === typeof DEF[k]) S[k] = s[k]; });
      S.fam = (S.fam || []).filter(function (f) { return f >= 0 && f < D.families.length; });
      if (S.payer >= D.payers.length || S.spec >= D.specs.length || S.reason >= D.reasons.length || S.m0 >= M || S.m1 >= M) S = JSON.parse(JSON.stringify(DEF));
    } catch (e) { S = JSON.parse(JSON.stringify(DEF)); }
  }

  /* ---------- main update ---------- */
  var BASE = null;
  function update() {
    var m = mask(), k = renderKpis(m);
    syncBar();
    var share = k.n / (N || 1);
    $("f-sum").innerHTML = "<b>" + num(k.n) + "</b> of " + num(N) + " claims (" + (share * 100).toFixed(0) + "%) " + (describe() ? "· " + describe() : "· no filters. Click a bar, a month or a button to explore.");
    renderCharts(m); renderAging(k); renderQueue(m); renderStatusUnder(m); renderWhatIf(m, k);
    save();
  }

  function setKey(k, v) {
    if (k === "fam") { var i = S.fam.indexOf(+v); if (i >= 0) S.fam.splice(i, 1); else S.fam.push(+v); }
    else if (k === "payer") S.payer = S.payer === +v ? -1 : +v;
    else if (k === "reason") S.reason = S.reason === +v ? -1 : +v;
    else if (k === "month") { var one = S.m0 === +v && S.m1 === +v; S.m0 = one ? 0 : +v; S.m1 = one ? M - 1 : +v; }
  }
  function reset() { S = JSON.parse(JSON.stringify(DEF)); T.show = 15; }

  function presets() {
    var by = D.families.map(function () { return [0, 0]; }), i, best = -1, bestV = -1;
    var all = new Uint8Array(N).fill(1);
    for (i = 0; i < N; i++) if (all[i] && C.adj[i]) { var f = FAM[C.payer[i]]; by[f][0]++; by[f][1] += C.dn[i]; }
    by.forEach(function (x, j) { if (x[0] >= Math.max(30, N * 0.02) && x[1] / x[0] > bestV) { bestV = x[1] / x[0]; best = j; } });
    var rs = D.reasons.map(function () { return 0; });
    for (i = 0; i < D.a.c.length; i++) rs[D.a.r[i]] += D.a.amt[i];
    var topR = rs.indexOf(Math.max.apply(null, rs.concat([0])));
    var list = [];
    if (best >= 0) list.push(["Highest-denial family: " + D.families[best], function () { reset(); S.fam = [best]; }]);
    if (topR >= 0 && rs[topR] > 0) list.push(["Biggest denial reason: " + D.reasons[topR].label, function () { reset(); S.reason = topR; }]);
    if (M > 3) list.push(["Last 3 months", function () { reset(); S.m0 = M - 3; }]);
    list.push(["Denied claims only", function () { reset(); S.out = "denied"; }]);
    list.push(["Work queue due in 14 days", function () { reset(); S.due = 14; }]);
    window.__presets = list.map(function (p) { return p[1]; });
    $("f-presets").innerHTML = list.map(function (p, i) { return '<button type="button" class="chip alt" data-act="preset" data-k="' + i + '">' + esc(p[0]) + "</button>"; }).join("");
  }

  function csv() {
    var head = ["claim_id", "payer", "cpt", "root_cause", "action", "owner_team", "denied_usd", "days_left", "priority"];
    function cell(v) { v = String(v); if (/^[=+\-@]/.test(v)) v = "'" + v; return '"' + v.replace(/"/g, '""') + '"'; }
    var lines = [head.join(",")].concat(rowsCache.map(function (x) { return [x.id, x.payer, x.cpt, x.cause, x.act, x.team, (x.den / 100).toFixed(2), x.left, x.pri].map(cell).join(","); }));
    var blob = new Blob(["\ufeff" + lines.join("\r\n")], {type: "text/csv;charset=utf-8"}), a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "recovery_queue_filtered.csv"; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }

  function onAct(el) {
    var act = el.getAttribute("data-act"), k = el.getAttribute("data-k");
    if (act === "fam" || act === "payer" || act === "reason" || act === "month") { setKey(act, k); }
    else if (act === "reset") { reset(); }
    else if (act === "preset") { window.__presets[+k](); }
    else if (act === "sort") { if (T.key === k) T.dir = -T.dir; else { T.key = k; T.dir = (k === "den" || k === "pri") ? -1 : 1; } }
    else if (act === "more") { T.show += 15; }
    else if (act === "export") { csv(); return; }
    else if (act === "copy") { try { navigator.clipboard.writeText(location.href).then(function () { el.textContent = "Link copied"; setTimeout(function () { el.textContent = "Copy link to this view"; }, 1500); }, function () { el.textContent = "Copy the address bar instead"; }); } catch (e) { el.textContent = "Copy the address bar instead"; } return; }
    else if (act === "rm") {
      var p = k.split(":");
      if (p[0] === "fam") S.fam = S.fam.filter(function (f) { return f !== +p[1]; });
      else if (p[0] === "payer") S.payer = -1; else if (p[0] === "spec") S.spec = -1; else if (p[0] === "mon") { S.m0 = 0; S.m1 = M - 1; }
      else if (p[0] === "reason") S.reason = -1; else if (p[0] === "out") S.out = "all"; else if (p[0] === "due") S.due = 0; else if (p[0] === "min") S.minDen = 0; else if (p[0] === "q") S.q = "";
    }
    if (act !== "sort" && act !== "more") T.show = 15;
    update();
  }

  document.addEventListener("click", function (e) { var el = e.target.closest("[data-act]"); if (el) onAct(el); });
  document.addEventListener("keydown", function (e) { if ((e.key === "Enter" || e.key === " ") && e.target.getAttribute && e.target.getAttribute("data-act") && e.target.tagName !== "BUTTON") { e.preventDefault(); onAct(e.target); } });
  function bind(id, fn) { $(id).addEventListener("input", function () { fn(this.value); update(); }); }
  bind("f-payer", function (v) { S.payer = +v; }); bind("f-spec", function (v) { S.spec = +v; });
  bind("f-m0", function (v) { S.m0 = +v; if (S.m1 < S.m0) S.m1 = S.m0; }); bind("f-m1", function (v) { S.m1 = +v; if (S.m0 > S.m1) S.m0 = S.m1; });
  bind("f-reason", function (v) { S.reason = +v; }); bind("f-out", function (v) { S.out = v; });
  bind("f-due", function (v) { S.due = +v; }); bind("f-min", function (v) { S.minDen = +v; });
  bind("f-q", function (v) { S.q = v; T.show = 15; });
  bind("wi-reason", function (v) { W.reason = +v; }); bind("wi-pct", function (v) { W.pct = +v; });

  if (window.innerWidth < 700) $("bar").removeAttribute("open");
  load(); buildBar(); BASE = kpi(new Uint8Array(N).fill(1)); presets(); update();
  document.body.classList.add("ready");
})();
"""
