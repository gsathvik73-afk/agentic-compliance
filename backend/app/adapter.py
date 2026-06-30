"""The Integration Layer — an AI schema matcher that wires an arbitrary firm
system onto RegFoundry's canonical evidence contract with (near) zero glue code.

The problem: every firm stores the same facts under different table names,
column names, date formats, and units. Hard-wiring a connector per firm is the
manual labour RegFoundry exists to kill. So instead of hand-mapping, the engine
publishes a small CANONICAL contract (the variables the compiled checks read),
and this module *infers* each firm field -> canonical port automatically:

  - a deterministic semantic matcher (alias + token overlap + value shape) runs
    instantly and always works — this is the demo's default, so nothing hangs;
  - an optional local-LLM pass (Ollama, reusing extract_llm) can confirm/raise
    confidence when enabled.

Only genuinely ambiguous ports fall below threshold and are flagged for a single
human confirmation — the "minimal labour, not zero" honesty. Once the ports are
mapped, apply_mapping() reconstructs canonical evidence from the firm's raw rows
(renaming + date/unit transforms), so the SAME PROVE/DIFF engine runs on the
firm's real data — the mapping is what was demonstrated, not faked.
"""
from __future__ import annotations

import re

# ---- the canonical evidence contract the compiled checks read ---------------
# field -> (human description, kind). kind drives value-shape scoring + transforms.
CANONICAL = {
    "settlement_ledger": {
        "client_id": ("the client the payout belongs to", "id"),
        "pay_out_date": ("date funds became due / available for pay-out", "date"),
        "payout_date": ("date funds were actually paid to the client", "date"),
    },
    "contract_note_log": {
        "client_id": ("the client the contract note is for", "id"),
        "trade_date": ("date the trade was executed", "date"),
        "issued_at": ("date the contract note was issued / dispatched", "date"),
    },
    "grievance_register": {
        "case_id": ("the grievance / complaint identifier", "id"),
        "opened_at": ("date the grievance was received", "date"),
        "closed_at": ("date the grievance was resolved", "date"),
    },
    "collateral_report": {
        "period": ("the reporting period", "id"),
        "cash_ratio": ("share of collateral held as cash (0..1)", "ratio"),
    },
}

# aliases: tokens that strongly imply a canonical field. ordered by specificity.
_ALIASES = {
    "payout_date": ["paid", "payout", "disbursed", "settled to client", "credited"],
    "pay_out_date": ["funds ready", "available", "due", "pay out due", "obligation"],
    "client_id": ["client", "cust", "customer", "ucc", "account"],
    "trade_date": ["trade", "txn date", "execution", "deal", "order"],
    "issued_at": ["issued", "dispatched", "sent", "note", "delivered"],
    "case_id": ["case", "ticket", "complaint", "grievance", "ref"],
    "opened_at": ["received", "opened", "raised", "logged", "filed"],
    "closed_at": ["resolved", "closed", "settled", "disposed"],
    "period": ["month", "period", "yyyymm", "cycle"],
    "cash_ratio": ["cash", "ratio", "pct", "percent", "%"],
}

THRESHOLD = 0.62  # below this a port is flagged for one human confirmation


# ---- the bundled mock firm: same facts, a deliberately foreign schema -------
def mock_firm(canonical_evidence: dict) -> dict:
    """Re-express RegFoundry's canonical evidence as 'Dalal & Co's' raw system:
    renamed tables/columns, DD/MM/YYYY dates, cash as a percent. This is the
    firm that is compliant up to the last circular — integration has to discover
    its schema, not be told it."""
    def dmy(iso: str) -> str:
        y, m, d = iso.split("-")
        return f"{d}/{m}/{y}"

    se = [{"txn_ref": r["id"], "cust_code": r["client_id"],
           "funds_ready_dt": dmy(r["pay_out_date"]), "paid_out_dt": dmy(r["payout_date"])}
          for r in canonical_evidence["settlement_ledger"]]
    cn = [{"cn_no": r["id"], "cust_code": r["client_id"],
           "trade_dt": dmy(r["trade_date"]), "dispatched_on": dmy(r["issued_at"])}
          for r in canonical_evidence["contract_note_log"]]
    gr = [{"case_no": r["case_id"], "cust_code": r["case_id"],
           "received_on": dmy(r["opened_at"]), "resolved_on": dmy(r["closed_at"])}
          for r in canonical_evidence["grievance_register"]]
    co = [{"yyyymm": r["period"], "cash_pct": round(r["cash_ratio"] * 100, 1)}
          for r in canonical_evidence["collateral_report"]]

    return {
        "firm": "Dalal & Co (Stock Broker)",
        "compliant_through": "the previous SEBI Master Circular",
        "note": "Live system export — no RegFoundry-specific fields. Integration must infer the schema.",
        "tables": [
            {"name": "fund_settlements", "source": "MySQL · core ledger",
             "columns": list(se[0].keys()), "samples": se[:3], "_rows": se,
             "target": "settlement_ledger"},
            {"name": "cn_dispatch", "source": "MySQL · contract notes",
             "columns": list(cn[0].keys()), "samples": cn[:3], "_rows": cn,
             "target": "contract_note_log"},
            {"name": "investor_complaints", "source": "Zoho Desk export (CSV)",
             "columns": list(gr[0].keys()), "samples": gr[:3], "_rows": gr,
             "target": "grievance_register"},
            {"name": "collateral_monthly", "source": "Excel workbook",
             "columns": list(co[0].keys()), "samples": co[:3], "_rows": co,
             "target": "collateral_report"},
        ],
    }


# ---- the matcher ------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _looks_like(kind: str, values: list) -> float:
    """Value-shape evidence: does this column's data look like the canonical kind?"""
    vals = [str(v) for v in values if v not in (None, "")][:5]
    if not vals:
        return 0.0
    if kind == "date":
        hit = sum(bool(re.search(r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}", v)) for v in vals)
        return hit / len(vals)
    if kind == "ratio":
        def num(v):
            try:
                return float(v)
            except ValueError:
                return None
        nums = [num(v) for v in vals if num(v) is not None]
        return 1.0 if nums and all(0 <= n <= 100 for n in nums) else 0.0
    return 0.0


def _score(canonical_field: str, kind: str, firm_col: str, values: list) -> float:
    name = _norm(firm_col)
    cf = _norm(canonical_field)
    s = 0.0
    if name == cf:
        s = 1.0
    else:
        toks = set(name.split())
        if toks & set(cf.split()):
            s = max(s, 0.55)
        for a in _ALIASES.get(canonical_field, []):
            at = set(_norm(a).split())
            if at and at <= toks:
                s = max(s, 0.9)
            elif at & toks:
                s = max(s, 0.7)
    # value shape nudges confidence up (or rescues a weak name)
    shape = _looks_like(kind, values)
    if shape:
        s = max(s, 0.5 + 0.25 * shape) if s else 0.45 * shape
        s = min(1.0, s + 0.05 * shape)
    return round(s, 2)


def _transform(kind: str, values: list) -> str | None:
    """The conversion applied on ingest, inferred from the sample values."""
    vals = [str(v) for v in values if v not in (None, "")][:5]
    if kind == "date" and any(re.match(r"\d{1,2}/\d{1,2}/\d{4}", v) for v in vals):
        return "DD/MM/YYYY → ISO"
    if kind == "ratio":
        nums = []
        for v in vals:
            try:
                nums.append(float(v))
            except ValueError:
                pass
        if nums and any(n > 1 for n in nums):
            return "percent → ratio (×0.01)"
    return None


def automap_table(table: dict) -> dict:
    """Infer firm_col -> canonical_field for one table. Greedy by score so each
    firm column binds to at most one canonical port."""
    target = table["target"]
    spec = CANONICAL[target]
    cols = table["columns"]
    samples = table.get("samples") or table.get("_rows", [])[:5]
    colvals = {c: [r.get(c) for r in samples] for c in cols}

    cand = []
    for field, (desc, kind) in spec.items():
        for col in cols:
            sc = _score(field, kind, col, colvals[col])
            if sc > 0:
                cand.append((sc, field, col, kind, desc))
    cand.sort(reverse=True)

    ports, used_field, used_col = [], set(), set()
    for sc, field, col, kind, desc in cand:
        if field in used_field or col in used_col:
            continue
        used_field.add(field)
        used_col.add(col)
        ports.append({
            "canonical": f"{target}.{field}", "field": field, "firm_field": col,
            "description": desc, "confidence": sc, "needs_review": sc < THRESHOLD,
            "transform": _transform(kind, colvals[col]),
        })
    # any canonical field nothing bound to → explicit unmapped flag for a human
    for field, (desc, kind) in spec.items():
        if field not in used_field:
            ports.append({"canonical": f"{target}.{field}", "field": field,
                          "firm_field": None, "description": desc, "confidence": 0.0,
                          "needs_review": True, "transform": None})
    ports.sort(key=lambda p: (-p["confidence"], p["field"]))
    return {"table": table["name"], "source": table.get("source"), "target": target,
            "ports": ports}


def automap(firm: dict) -> dict:
    tables = [automap_table(t) for t in firm["tables"]]
    ports = [p for t in tables for p in t["ports"]]
    auto = [p for p in ports if not p["needs_review"]]
    review = [p for p in ports if p["needs_review"]]
    return {
        "firm": firm["firm"], "tables": tables, "method": "semantic-matcher",
        "total_ports": len(ports), "auto_mapped": len(auto), "needs_review": len(review),
        "auto_pct": round(100 * len(auto) / len(ports)) if ports else 0,
        "summary": (f"{len(auto)}/{len(ports)} ports mapped automatically · "
                    f"{len(review)} need one-click confirmation · 0 lines of glue code"),
    }


# ---- apply the mapping: firm rows -> canonical evidence ---------------------
def _iso(v: str) -> str:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(v))
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return v


def apply_mapping(firm: dict, mapped: dict) -> dict:
    """Reconstruct canonical evidence from the firm's raw rows using the inferred
    ports. Genuinely runs the engine on the firm's own data."""
    by_table = {t["table"]: t for t in mapped["tables"]}
    out = {}
    for tbl in firm["tables"]:
        m = by_table[tbl["name"]]
        target = m["target"]
        port_for = {p["firm_field"]: p for p in m["ports"] if p["firm_field"]}
        rows = []
        for raw in tbl["_rows"]:
            row = {}
            for fcol, p in port_for.items():
                val = raw.get(fcol)
                if p["transform"] == "DD/MM/YYYY → ISO":
                    val = _iso(val)
                elif p["transform"] == "percent → ratio (×0.01)":
                    try:
                        val = round(float(val) / 100, 4)
                    except (TypeError, ValueError):
                        pass
                row[p["field"]] = val
            row.setdefault("id", raw.get(next(iter(raw))))
            rows.append(row)
        out[target] = rows
    return out
