"""Compact, claim-level data embedded in the interactive dashboard.

The dashboard recomputes its KPIs in the browser whenever a filter changes, so it needs one row per claim
(never patient names, DOB or member IDs) plus the open recovery items, claim-status worklist and underpayments.
The definitions mirror `analytics.compute`; a test checks that the unfiltered browser maths equals `analytics`.

Layout is columnar (one array per field) to keep the file small: about 1 MB per 10,000 claims.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from .db import rows
from .reference import CARC

CARC_SHORT = {"197": "No authorization", "16": "Missing information", "50": "Medical necessity", "27": "Coverage ended",
              "18": "Duplicate", "96": "Non-covered", "97": "Bundled", "29": "Timely filing"}
MAX_REASONS = 30          # one bit per reason in a 31-bit mask; the rest are pooled as "Other"
_SKIP_CARC = ("1", "2", "3", "45")


def _days(iso: str) -> int:
    return date.fromisoformat(iso[:10]).toordinal()


def _index(values) -> tuple[list, dict]:
    uniq = sorted({v for v in values})
    return uniq, {v: i for i, v in enumerate(uniq)}


def build(con, as_of: str) -> dict:
    """Return the JSON-serialisable payload for the dashboard."""
    claims = rows(con, """SELECT c.claim_id, c.payer_id, e.date_of_service AS dos, COALESCE(pr.specialty, 'Unknown') AS spec,
                                 c.current_status, c.total_charge_cents AS chg, c.paid_cents AS paid,
                                 c.patient_resp_cents AS resp, c.adjudication_date AS adj, c.frequency_code AS freq
                          FROM claims c JOIN encounters e USING (encounter_id)
                          LEFT JOIN providers pr ON pr.provider_npi = e.rendering_npi
                          ORDER BY c.claim_id""")
    payers = rows(con, "SELECT payer_id, payer_name, payer_family, ai_call_status FROM payers ORDER BY payer_name")
    pidx = {p["payer_id"]: i for i, p in enumerate(payers)}
    families, fidx = _index(p["payer_family"] for p in payers)
    specs, sidx = _index(c["spec"] for c in claims)
    months, midx = _index(c["dos"][:7] for c in claims)
    cid = {c["claim_id"]: i for i, c in enumerate(claims)}

    def per_claim(sql: str) -> dict[str, int]:
        return {r["claim_id"]: r["v"] or 0 for r in rows(con, sql)}

    denied = per_claim("SELECT claim_id, SUM(charge_cents) AS v FROM claim_lines WHERE line_status = 'Denied' GROUP BY claim_id")
    contractual = per_claim("SELECT claim_id, SUM(amount_cents) AS v FROM latest_remit_adjustments WHERE carc_code = '45' GROUP BY claim_id")
    expected = per_claim("""SELECT l.claim_id, SUM(COALESCE(f.allowed_cents * MAX(l.units, 1), l.charge_cents * f.allowed_pct)) AS v
                            FROM claim_lines l JOIN claims c USING (claim_id)
                            JOIN fee_schedule f ON f.payer_id = c.payer_id AND f.cpt_code = l.cpt_code
                            WHERE c.adjudication_date IS NOT NULL AND c.frequency_code = '1'
                              AND l.claim_id NOT IN (SELECT claim_id FROM latest_remit_adjustments WHERE carc_code = '18')
                            GROUP BY l.claim_id""")
    rejected = {r["claim_id"] for r in rows(con, "SELECT DISTINCT claim_id FROM claim_events WHERE status = 'Rejected'")}
    try:
        open_denied = per_claim("SELECT claim_id, SUM(denied_cents) AS v FROM recovery_queue WHERE status = 'Open' GROUP BY claim_id")
    except sqlite3.OperationalError:
        open_denied = {}

    adj = rows(con, f"""SELECT claim_id, carc_code, amount_cents FROM latest_remit_adjustments
                        WHERE carc_code NOT IN ({','.join("'" + c + "'" for c in _SKIP_CARC)})""")
    by_dollars: dict[str, int] = {}
    for a in adj:
        by_dollars[a["carc_code"]] = by_dollars.get(a["carc_code"], 0) + a["amount_cents"]
    ranked = sorted(by_dollars, key=lambda k: -by_dollars[k])
    keep = ranked[:MAX_REASONS] if len(ranked) <= MAX_REASONS else ranked[:MAX_REASONS - 1]
    reasons = [{"code": k, "label": CARC_SHORT.get(k) or CARC.get(k, "Other")[:24]} for k in keep]
    if len(ranked) > len(keep):
        reasons.append({"code": "other", "label": "Other reasons"})
    ridx = {r["code"]: i for i, r in enumerate(reasons)}
    other = ridx.get("other")

    mask = [0] * len(claims)
    a_c, a_r, a_amt = [], [], []
    for a in adj:
        i = cid.get(a["claim_id"])
        if i is None:
            continue
        r = ridx.get(a["carc_code"], other)
        mask[i] |= 1 << r
        a_c.append(i)
        a_r.append(r)
        a_amt.append(a["amount_cents"])

    col: dict[str, list] = {k: [] for k in ("payer", "mon", "spec", "chg", "paid", "resp", "den", "dos", "dtp", "exp",
                                            "con", "opd", "rm", "f1", "adj", "dn", "cl")}
    for i, c in enumerate(claims):
        isadj = c["adj"] is not None
        dos = _days(c["dos"])
        col["payer"].append(pidx.get(c["payer_id"], 0))
        col["mon"].append(midx[c["dos"][:7]])
        col["spec"].append(sidx[c["spec"]])
        col["chg"].append(c["chg"] or 0)
        col["paid"].append(c["paid"] or 0)
        col["resp"].append(c["resp"] or 0)
        col["den"].append(denied.get(c["claim_id"], 0))
        col["dos"].append(dos)
        col["dtp"].append(_days(c["adj"]) - dos if isadj else 0)
        col["exp"].append(round(expected.get(c["claim_id"], 0)))
        col["con"].append(contractual.get(c["claim_id"], 0))
        col["opd"].append(open_denied.get(c["claim_id"], 0))
        col["rm"].append(mask[i])
        col["f1"].append(1 if c["freq"] == "1" else 0)
        col["adj"].append(1 if isadj else 0)
        col["dn"].append(1 if isadj and c["current_status"] in ("Denied", "Partially Paid") else 0)
        col["cl"].append(1 if isadj and c["current_status"] == "Paid" and c["claim_id"] not in rejected else 0)

    q = {k: [] for k in ("id", "c", "cpt", "cause", "act", "team", "den", "left", "pri")}
    try:
        rq = rows(con, """SELECT claim_id, cpt_code, root_cause, action, owner_team, denied_cents, days_left, priority
                          FROM recovery_queue WHERE status = 'Open' ORDER BY priority DESC""")
    except sqlite3.OperationalError:
        rq = []
    for r in rq:
        if r["claim_id"] not in cid:
            continue
        q["id"].append(r["claim_id"])
        q["c"].append(cid[r["claim_id"]])
        q["cpt"].append(r["cpt_code"])
        q["cause"].append(r["root_cause"])
        q["act"].append(r["action"])
        q["team"].append(r["owner_team"])
        q["den"].append(r["denied_cents"])
        q["left"].append(r["days_left"])
        q["pri"].append(round(r["priority"], 1))

    w = {k: [] for k in ("id", "c", "reason", "days", "ch", "why", "chg")}
    try:
        sw = rows(con, "SELECT claim_id, reason, days_open, channel, channel_reason, charge_cents FROM status_worklist ORDER BY priority DESC")
    except sqlite3.OperationalError:
        sw = []
    for r in sw:
        if r["claim_id"] not in cid:
            continue
        w["id"].append(r["claim_id"])
        w["c"].append(cid[r["claim_id"]])
        w["reason"].append(r["reason"])
        w["days"].append(r["days_open"])
        w["ch"].append(r["channel"])
        w["why"].append(r["channel_reason"])
        w["chg"].append(r["charge_cents"])

    u = {"c": [], "v": [], "cpt": []}
    try:
        up = rows(con, "SELECT claim_id, cpt_code, variance_cents FROM underpayments")
    except sqlite3.OperationalError:
        up = []
    for r in up:
        if r["claim_id"] in cid:
            u["c"].append(cid[r["claim_id"]])
            u["v"].append(r["variance_cents"])
            u["cpt"].append(r["cpt_code"])

    return {
        "asof": as_of, "asofDay": _days(as_of), "n": len(claims),
        "payers": [{"id": p["payer_id"], "name": p["payer_name"], "fam": fidx[p["payer_family"]], "ai": p["ai_call_status"]}
                   for p in payers],
        "families": families, "specs": specs, "months": months, "reasons": reasons,
        "c": col, "a": {"c": a_c, "r": a_r, "amt": a_amt}, "q": q, "w": w, "u": u,
    }


def to_json(payload: dict) -> str:
    """JSON safe to place inside a <script> element."""
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True).replace("</", "<\\/")
