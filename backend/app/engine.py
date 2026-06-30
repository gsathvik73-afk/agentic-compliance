"""RegFoundry engine — M2 compile, M3 prove, M4 diff, M5 conflict,
M6 audit spine, M7 blind compare, M10 registry. Pure functions over dicts.

Ported from the original engine.js and extended to the full module set in the
implementation spec. No framework dependencies so it stays unit-testable.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta


# ---------------------------------------------------------------- date math
def _parse(value: str) -> date:
    return date.fromisoformat(value)


def working_days(start: str, end: str) -> int:
    d, e, days = _parse(start), _parse(end), 0
    while d < e:
        d += timedelta(days=1)
        if d.weekday() < 5:  # Mon-Fri
            days += 1
    return days


def calendar_days(start: str, end: str) -> int:
    return (_parse(end) - _parse(start)).days


# ----------------------------------------------------- assertion evaluation
def eval_assertion(assertion, row):
    if not isinstance(assertion, dict):
        return assertion
    (op, value), = assertion.items()
    if op == "var":
        return row[value]
    if op == "working_days":
        return working_days(row[value[0]], row[value[1]])
    if op == "calendar_days":
        return calendar_days(row[value[0]], row[value[1]])
    if op == "<=":
        left, right = (eval_assertion(v, row) for v in value)
        return left <= right
    if op == ">=":
        left, right = (eval_assertion(v, row) for v in value)
        return left >= right
    raise ValueError(f"Unknown assertion op: {op}")


def explain_assertion(assertion, row):
    """Human 'why' for one row: the computed metric vs the limit."""
    (op, operands), = assertion.items()
    left_expr, limit = operands
    metric, val = left_expr, row.get(left_expr) if isinstance(left_expr, str) else None
    if isinstance(left_expr, dict):
        (fn, args), = left_expr.items()
        if fn == "working_days":
            metric, val = f"working days ({args[0]} → {args[1]})", working_days(row[args[0]], row[args[1]])
        elif fn == "calendar_days":
            metric, val = f"calendar days ({args[0]} → {args[1]})", calendar_days(row[args[0]], row[args[1]])
        elif fn == "var":
            metric, val = args, row[args]
    symbol = {"<=": "≤", ">=": "≥"}.get(op, op)
    ok = (val <= limit) if op == "<=" else (val >= limit) if op == ">=" else False
    return {"metric": metric, "value": val, "symbol": symbol, "limit": limit, "pass": ok}


# ------------------------------------------------------------- M2 compile
_TEMPLATES = {
    ("deadline", "working_day"): lambda c: {"<=": [{"working_days": c["evidence"]["fields"][:2]}, c["when"]["value"]]},
    ("deadline", "calendar_day"): lambda c: {"<=": [{"calendar_days": c["evidence"]["fields"][:2]}, c["when"]["value"]]},
}


def compile_rules(graph: dict) -> list[dict]:
    """M2: each Obligation Card -> declarative JSON-Logic rule (template-driven)."""
    rules = []
    for card in graph["obligations"]:
        assertion = None
        when = card.get("when") or {}
        threshold = card.get("threshold")
        key = (when.get("type"), when.get("unit"))
        if key in _TEMPLATES:
            assertion = _TEMPLATES[key](card)
            status = "FAIL"
        elif threshold and threshold.get("op") in (">=", "<="):
            assertion = {threshold["op"]: [{"var": threshold["metric"]}, threshold["value"]]}
            status = "WARN"
        if assertion is None:
            continue  # untestable duty -> handled by conflict detector (M5), no rule
        rules.append({
            "rule_id": card["id"].replace("OBL", "RULE"),
            "obligation_id": card["id"],
            "evidence_query": {"source": card["evidence"]["artefact"], "per_row": True},
            "assertion": assertion,
            "on_fail": {"status": status, "remediation": card.get("remediation", "Investigate flagged records")},
            "human_readable": card.get("human_readable", card["what"]),
            "provenance": {"obligation_id": card["id"], "clause_ref": card["source"]["clause_ref"]},
            "confidence": card.get("confidence", 0.9),
        })
    return rules


# ------------------------------------------------------------- M3 prove
def run_ledger(rules: list[dict], evidence_by_name: dict) -> list[dict]:
    ledger = []
    for rule in rules:
        rows = evidence_by_name.get(rule["evidence_query"]["source"], [])
        failed = [r for r in rows if not eval_assertion(rule["assertion"], r)]
        status = (rule["on_fail"]["status"] if rule["on_fail"]["status"] == "WARN" else "FAIL") if failed else "PASS"
        ledger.append({
            "rule_id": rule["rule_id"],
            "obligation_id": rule["obligation_id"],
            "status": status,
            "records": len(rows),
            "breaches": len(failed),
            "breach_value": failed[0].get("cash_ratio") if failed else None,
            "offending_ids": [r.get("id") or r.get("client_id") or r.get("case_id") or r.get("period") for r in failed],
            "gap_action": rule["on_fail"]["remediation"] if failed else "No gap detected",
            "clause": rule["provenance"]["clause_ref"],
            "evidence_source": rule["evidence_query"]["source"],
        })
    return ledger


# ------------------------------------------------------------- hashing / M6
def _stable(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def sha256(obj) -> str:
    return hashlib.sha256(_stable(obj).encode()).hexdigest()


def build_audit_chain(artifacts: list[dict]) -> list[dict]:
    prev, entries = "genesis", []
    for art in artifacts:
        output_hash = sha256(art["value"])
        entry_hash = sha256({"prev": prev, "output_hash": output_hash, "id": art["id"]})
        entries.append({
            "actor": art["actor"], "event": art["event"], "artefact_id": art["id"],
            "prev_hash": prev, "output_hash": output_hash, "entry_hash": entry_hash,
        })
        prev = entry_hash
    return entries


# ------------------------------------------------------------- M4 diff
def _params(ob: dict) -> dict:
    return {"when": ob.get("when"), "threshold": ob.get("threshold"), "evidence": ob.get("evidence")}


def _short_params(ob: dict) -> str:
    when = ob.get("when") or {}
    if when.get("value") is not None:
        return f"{when['value']} {when.get('unit', 'unit')}"
    th = ob.get("threshold") or {}
    if th.get("value") is not None:
        return f"{th['metric']} {th['op']} {th['value']}"
    return "same parameters"


def diff_graphs(before: dict, after: dict) -> list[dict]:
    bmap = {o["id"]: o for o in before["obligations"]}
    amap = {o["id"]: o for o in after["obligations"]}
    out = []
    for oid in sorted(set(bmap) | set(amap)):
        old, new = bmap.get(oid), amap.get(oid)
        if not old:
            ct = "NEW"
        elif not new:
            ct = "STALE"
        elif _stable(_params(old)) != _stable(_params(new)):
            ct = "CHANGED"
        else:
            ct = "UNCHANGED"
        if ct == "NEW":
            summary = f"{oid} is new in this circular: {new['what']}."
        elif ct == "STALE":
            summary = f"{oid} no longer appears; its control is now dead weight or false assurance."
        elif ct == "CHANGED":
            summary = f"{oid} parameter moved from {_short_params(old)} to {_short_params(new)}."
        else:
            summary = f"{oid} is unchanged."
        out.append({
            "obligation_id": oid, "change_type": ct,
            "old": _params(old) if old else None, "new": _params(new) if new else None,
            "delta_summary": summary,
            "impacted_rules": [oid.replace("OBL", "RULE")],
            "impacted_controls": [(new or old).get("control", "control review")],
            "action_required": {
                "NEW": "Create a new control.", "CHANGED": "Update the impacted rule/control.",
                "STALE": "Retire or legally review the stale control.",
                "UNCHANGED": "No control change required.",
            }[ct],
        })
    return out


# ------------------------------------------------------------- M5 conflict
def detect_conflicts(graph: dict) -> list[dict]:
    """Red-team the regulation: contradictions, ambiguities, untestable duties."""
    obs = graph["obligations"]
    findings = []
    # contradiction: same who + same evidence artefact, incompatible deadline/threshold
    for i, a in enumerate(obs):
        for b in obs[i + 1:]:
            same_who = set(a.get("who", [])) & set(b.get("who", []))
            same_ev = a.get("evidence", {}).get("artefact") == b.get("evidence", {}).get("artefact")
            if same_who and same_ev and a.get("when") and b.get("when"):
                if a["when"].get("value") != b["when"].get("value") or a["when"].get("anchor") != b["when"].get("anchor"):
                    findings.append({
                        "type": "contradiction",
                        "obligations": [a["id"], b["id"]],
                        "detail": f"{a['id']} and {b['id']} bind the same party + evidence with incompatible deadlines "
                                  f"({_short_params(a)} vs {_short_params(b)}).",
                        "resolution": "Escalate to human-in-command: regulation contains conflicting deadlines.",
                    })
    # untestable / ambiguous: an obligation with no testable parameter and no threshold
    for a in obs:
        when, th = a.get("when") or {}, a.get("threshold")
        if when.get("value") is None and not th:
            findings.append({
                "type": "untestable_duty",
                "obligations": [a["id"]],
                "detail": f"{a['id']} ('{a['what']}') has no measurable parameter — cannot be machine-tested.",
                "resolution": "Flag for human policy definition before a control can be built.",
            })
    return findings


# ------------------------------------------------------------- M7 blind compare
_COMPARE_FIELDS = ["who", "what", "modality", "when", "threshold", "evidence"]


def blind_compare(card_a: dict, card_b: dict) -> list[dict]:
    """Deterministic field-by-field compare of two independent extractions."""
    mismatches = [
        {"field": f, "a": card_a.get(f), "b": card_b.get(f)}
        for f in _COMPARE_FIELDS
        if _stable(card_a.get(f)) != _stable(card_b.get(f))
    ]
    return mismatches


def verify_graph(graph_a: dict, graph_b: dict) -> list[dict]:
    """Run blind compare across two extraction passes -> ACCEPT / ESCALATE."""
    bmap = {o["id"]: o for o in graph_b["obligations"]}
    out = []
    for a in graph_a["obligations"]:
        b = bmap.get(a["id"])
        if not b:
            out.append({"obligation_id": a["id"], "status": "ESCALATE",
                        "reason": "missing_in_B", "mismatches": []})
            continue
        mm = blind_compare(a, b)
        out.append({
            "obligation_id": a["id"],
            "status": "ESCALATE" if mm else "ACCEPTED",
            "mismatches": mm,
            "fields_checked": _COMPARE_FIELDS,
        })
    return out


# ------------------------------------------------------------- M10 registry
def build_registry_version(version: str, circular: str, issued: str,
                           obligations: list[dict], diff, prev_hash: str) -> dict:
    body = {
        "registry_version": version, "circular": circular, "issued": issued,
        "obligations": obligations, "diff_from_prev": diff, "prev_version_hash": prev_hash,
    }
    return {**body, "this_version_hash": sha256(body), "signed_by": "regfoundry_demo_key"}
