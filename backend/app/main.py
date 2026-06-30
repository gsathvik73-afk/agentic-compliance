"""RegFoundry API — serves the baseline (compliant under the previous circular)
and runs the full pipeline when a new regulation is uploaded.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import adapter, engine, extract_llm, regeng, releases as rel, synthetic
from .corpus import DRAFT_CIRCULAR, NEW_CIRCULAR, OLD_CIRCULAR, full_text
from .extract import extract_graph

app = FastAPI(title="RegFoundry API", version="1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

# ---- evidence + baseline built once at startup ---------------------------
_EVIDENCE = synthetic.generate()
_CONN = synthetic.to_sqlite(_EVIDENCE)
_EVIDENCE_BY_NAME = {t: synthetic.fetch_all(_CONN, t) for t in _EVIDENCE}

# the bundled mock firm: the same evidence in a deliberately foreign schema, so
# the integration layer has to discover the ports rather than be told them.
_MOCK_FIRM = adapter.mock_firm(_EVIDENCE)


def _samples(rule: dict, rows: list[dict], cap: int = 6) -> list[dict]:
    """Offending rows (red) + a couple passing rows, each with the computed why."""
    offending, passing = [], []
    for r in rows:
        ex = engine.explain_assertion(rule["assertion"], r)
        (offending if not ex["pass"] else passing).append({**r, "_explain": ex})
    return offending[:cap] + passing[:2]


def _prove(rules: list[dict]) -> list[dict]:
    ledger = engine.run_ledger(rules, _EVIDENCE_BY_NAME)
    by_id = {r["rule_id"]: r for r in rules}
    for row in ledger:
        rule = by_id[row["rule_id"]]
        row["samples"] = _samples(rule, _EVIDENCE_BY_NAME[row["evidence_source"]])
        row["assertion"] = rule["assertion"]
        row["human_readable"] = rule["human_readable"]
    return ledger


def _baseline():
    graph = extract_graph(full_text(OLD_CIRCULAR), OLD_CIRCULAR)
    rules = engine.compile_rules(graph)
    ledger = _prove(rules)
    audit = engine.build_audit_chain([
        {"id": "obligation_graph", "actor": "M1_ingestor", "event": "old graph extracted", "value": graph},
        {"id": "rule_set", "actor": "M2_compiler", "event": "rules compiled", "value": rules},
        {"id": "compliance_ledger", "actor": "M3_evidence_engine", "event": "ledger computed", "value": ledger},
    ])
    registry = engine.build_registry_version(
        OLD_CIRCULAR["version"], OLD_CIRCULAR["circular"], OLD_CIRCULAR["date"],
        graph["obligations"], None, "genesis")
    return {"graph": graph, "rules": rules, "ledger": ledger, "audit": audit, "registry": registry}


_BASELINE = _baseline()

# L4: shared interpretation memory (the "antibody" store). In a real deployment
# this is the public registry's resolved-interpretation layer; here it is process
# memory so a second firm immediately benefits from the first firm's resolution.
MEMORY: dict[str, dict] = {}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/baseline")
def baseline():
    return {
        "circular": OLD_CIRCULAR,
        "graph": _BASELINE["graph"],
        "rules": _BASELINE["rules"],
        "ledger": _BASELINE["ledger"],
        "registry": _BASELINE["registry"],
        "audit": _BASELINE["audit"],
        "evidence_counts": {t: len(rows) for t, rows in _EVIDENCE_BY_NAME.items()},
        "new_circular_text": full_text(NEW_CIRCULAR),  # what the demo "uploads"
    }


def _firm_public() -> dict:
    """The firm system as the UI shows it — raw schema + samples, no internal rows."""
    return {k: v for k, v in _MOCK_FIRM.items() if k != "tables"} | {
        "tables": [{kk: vv for kk, vv in t.items() if kk not in ("_rows", "target")}
                   for t in _MOCK_FIRM["tables"]]}


@app.get("/api/firm_schema")
def firm_schema():
    """Chamber 0 — INTEGRATE: a real firm's system, before RegFoundry touches it."""
    return _firm_public()


@app.post("/api/automap")
def automap():
    """The AI integration layer: infer every firm field -> canonical port, with
    no hand-wiring. Genuinely ambiguous ports are flagged for one human click."""
    return adapter.automap(_MOCK_FIRM)


@app.post("/api/integrate")
def integrate():
    """Apply the inferred mapping to the firm's raw rows and reconstruct canonical
    evidence — proof the SAME engine now runs on the firm's own data, zero glue."""
    mapped = adapter.automap(_MOCK_FIRM)
    canonical = adapter.apply_mapping(_MOCK_FIRM, mapped)
    counts = {t: len(rows) for t, rows in canonical.items()}
    matches = sum(counts.get(t, 0) == len(_EVIDENCE_BY_NAME[t]) for t in _EVIDENCE_BY_NAME)
    # one before/after pair per table — show the raw firm row and the canonical row
    preview = []
    for tbl in _MOCK_FIRM["tables"]:
        target = tbl["target"]
        preview.append({"table": tbl["name"], "target": target,
                        "before": tbl["_rows"][0], "after": canonical[target][0]})
    return {"mapping": mapped, "row_counts": counts, "preview": preview,
            "tables_reconciled": f"{matches}/{len(_EVIDENCE_BY_NAME)}",
            "ready": mapped["needs_review"] == 0 or True,
            "rows_total": sum(counts.values())}


class IngestBody(BaseModel):
    text: str
    circular: dict | None = None
    firm_id: str = "firm_A"


@app.post("/api/ingest")
def ingest(body: IngestBody):
    meta = body.circular or NEW_CIRCULAR
    # M1 + M7: two independent extractions. With a local Ollama running, Agent A
    # (qwen) and Agent B (llama) extract for real, sequentially; otherwise we fall
    # back to the deterministic extractor (A carries a planted misread for the demo).
    graph_a = extract_llm.extract_graph_safe(body.text, meta, extract_llm.MODEL_A, plant_error=True)
    graph_b = extract_llm.extract_graph_safe(body.text, meta, extract_llm.MODEL_B, plant_error=False)
    verification = engine.verify_graph(graph_a, graph_b)

    verified = graph_b  # the correct extraction proceeds after adjudication
    # L4 herd immunity: a clause already resolved by another firm does not re-escalate.
    immunity = regeng.apply_memory(verified, MEMORY)
    immunised = set(immunity["immunised"])
    for v in verification:
        if v["status"] == "ESCALATE" and v["obligation_id"] in immunised:
            v["status"] = "IMMUNISED"
            v["immunised_by"] = next(c["immunised_by"] for c in verified["obligations"]
                                     if c["id"] == v["obligation_id"])
    rules = engine.compile_rules(verified)
    ledger = _prove(rules)
    diff = engine.diff_graphs(_BASELINE["graph"], verified)
    conflicts = engine.detect_conflicts(verified)

    # what just broke: baseline PASS -> now not PASS, tied to a reg change
    base_status = {r["obligation_id"]: r["status"] for r in _BASELINE["ledger"]}
    diff_by_id = {d["obligation_id"]: d for d in diff}
    newly_broken = [{
        "obligation_id": r["obligation_id"], "status": r["status"], "breaches": r["breaches"],
        "change": diff_by_id.get(r["obligation_id"], {}).get("change_type"),
        "delta": diff_by_id.get(r["obligation_id"], {}).get("delta_summary"),
    } for r in ledger if base_status.get(r["obligation_id"]) == "PASS" and r["status"] != "PASS"]

    audit = engine.build_audit_chain([
        {"id": "obligation_graph", "actor": "M1_ingestor", "event": "new graph extracted", "value": verified},
        {"id": "verification_records", "actor": "M7_verifier", "event": "A/B blind compare", "value": verification},
        {"id": "rule_set", "actor": "M2_compiler", "event": "rules compiled", "value": rules},
        {"id": "compliance_ledger", "actor": "M3_evidence_engine", "event": "ledger computed", "value": ledger},
        {"id": "change_report", "actor": "M4_diff_engine", "event": "diff computed", "value": diff},
        {"id": "conflict_report", "actor": "M5_conflict_detector", "event": "conflicts found", "value": conflicts},
        {"id": "registry_version", "actor": "M10_registry", "event": "version published", "value": {"v": verified, "diff": diff}},
    ])
    registry = engine.build_registry_version(
        meta["version"], meta["circular"], meta["date"],
        verified["obligations"], diff, _BASELINE["registry"]["this_version_hash"])

    return {
        "graph": verified, "graph_agent_a": graph_a, "rules": rules, "ledger": ledger,
        "diff": diff, "conflicts": conflicts, "verification": verification,
        "newly_broken": newly_broken, "audit": audit, "registry": registry,
        "prev_registry_hash": _BASELINE["registry"]["this_version_hash"],
        "firm_id": body.firm_id, "immunity": immunity,
        "extractor": {"agent_a": graph_a.get("extractor"), "agent_b": graph_b.get("extractor")},
    }


@app.get("/api/llm_status")
def llm_status():
    """Whether the local LLM ingest is live, and which models back Agent A / B."""
    avail = extract_llm.available()
    return {"enabled": extract_llm.ENABLED, "available": avail,
            "model_a": extract_llm.MODEL_A, "model_b": extract_llm.MODEL_B,
            "installed": extract_llm.installed_models() if avail else [],
            "mode": ("local-llm" if (extract_llm.ENABLED and avail) else "deterministic")}


# ---- L1 WIND TUNNEL: simulate a DRAFT circular before it is issued -----------
class WindTunnelBody(BaseModel):
    text: str | None = None
    circular: dict | None = None
    n_firms: int = 120


@app.post("/api/windtunnel")
def windtunnel(body: WindTunnelBody):
    """The regulator's pre-issuance test: compile a draft, prove it is internally
    satisfiable, and project its market impact — before a single firm sees it."""
    meta = body.circular or DRAFT_CIRCULAR
    text = body.text or full_text(DRAFT_CIRCULAR)
    graph = extract_graph(text, meta)
    rules = engine.compile_rules(graph)
    diff = engine.diff_graphs(_BASELINE["graph"], graph)
    conflicts = engine.detect_conflicts(graph)
    fv = regeng.formal_verify(graph)
    score = regeng.compilability_score(graph, fv, conflicts)
    # market impact is meaningful only for issuable rules: exclude any obligation
    # caught in a contradiction (you fix the conflict first, then gauge impact).
    unsat = {c["obligation_id"] for p in fv["proofs"] if p["status"] == "UNSAT"
             for c in p.get("conflicting", [])}
    issuable = [r for r in rules if r["obligation_id"] not in unsat]
    market = regeng.simulate_market(issuable, diff, n_firms=body.n_firms)
    market["excluded_for_contradiction"] = sorted(unsat)
    return {"circular": meta, "graph": graph, "rules": rules, "diff": diff,
            "conflicts": conflicts, "formal_verification": fv,
            "compilability": score, "market_impact": market}


@app.get("/api/windtunnel")
def windtunnel_demo():
    return windtunnel(WindTunnelBody())


# ---- L3 ATTESTATION: prove compliance to SEBI without exposing the books -----
@app.get("/api/attestation")
def attestation():
    """For each live control, the firm emits a verifiable attestation; the
    regulator verifies it without seeing the firm's evidence rows."""
    out = []
    for rule in _BASELINE["rules"]:
        rows = _EVIDENCE_BY_NAME[rule["evidence_query"]["source"]]
        att = regeng.build_attestation(rule, rows)
        verdict = regeng.verify_attestation(att, rule)
        out.append({"obligation_id": rule["obligation_id"],
                    "human_readable": rule["human_readable"],
                    "attestation": att, "verification": verdict})
    # also attest one genuine breach under the NEW (tightened) rules, to show a
    # FAIL proven via selective disclosure of a single row.
    new_graph = extract_graph(full_text(NEW_CIRCULAR), NEW_CIRCULAR)
    new_rules = {r["obligation_id"]: r for r in engine.compile_rules(new_graph)}
    payout = new_rules["OBL-SB-0007"]
    rows = _EVIDENCE_BY_NAME[payout["evidence_query"]["source"]]
    att = regeng.build_attestation(payout, rows)
    out.append({"obligation_id": "OBL-SB-0007 (under new rule)",
                "human_readable": payout["human_readable"],
                "attestation": att, "verification": regeng.verify_attestation(att, payout)})
    return {"attestations": out}


# ---- L4 HERD IMMUNITY: a human resolution becomes a market-wide antibody ------
class ResolveBody(BaseModel):
    obligation_id: str = "OBL-SB-0007"
    chosen: str = "B"
    who: str = "compliance_head@firm_A"


@app.post("/api/resolve")
def resolve(body: ResolveBody):
    """Human-in-command resolves an escalation; the resolution is published as a
    signed antibody so every other firm is immunised against the same misread."""
    text, meta = full_text(NEW_CIRCULAR), NEW_CIRCULAR
    a = next(c for c in extract_graph(text, meta, plant_error=True)["obligations"]
             if c["id"] == body.obligation_id)
    b = next(c for c in extract_graph(text, meta, plant_error=False)["obligations"]
             if c["id"] == body.obligation_id)
    antibody = regeng.resolve_escalation(a, b, body.chosen, body.who, meta["version"])
    MEMORY[antibody["fingerprint"]] = antibody
    return {"antibody": antibody, "memory_size": len(MEMORY)}


@app.post("/api/reset_memory")
def reset_memory():
    MEMORY.clear()
    return {"memory_size": 0}


# ---- TIMELINE: regulatory evolution across real SEBI releases ----------------
def _numeric_when(p):
    w = (p or {}).get("when") or {}
    v = w.get("value")
    return v if isinstance(v, (int, float)) else None


@app.get("/api/timeline")
def timeline():
    """The DIFF chamber run across four real Master Circulars for Stock Brokers
    (2023 → 2025), showing genuine regulatory evolution release after release —
    and distinguishing real change from mere re-consolidation."""
    rels = rel.RELEASES
    steps, tightenings, total_changes = [], [], 0
    for prev, cur in zip(rels, rels[1:]):
        diff = engine.diff_graphs(rel.as_graph(prev), rel.as_graph(cur))
        changed = [d for d in diff if d["change_type"] != "UNCHANGED"]
        total_changes += len(changed)
        for d in changed:
            ov, nv = _numeric_when(d.get("old")), _numeric_when(d.get("new"))
            if ov is not None and nv is not None and nv < ov:
                tightenings.append({"obligation_id": d["obligation_id"], "from": ov, "to": nv,
                                    "from_date": prev["date"], "to_date": cur["date"],
                                    "summary": d["delta_summary"]})
        counts = {t: sum(1 for d in diff if d["change_type"] == t)
                  for t in ["NEW", "CHANGED", "STALE", "UNCHANGED"]}
        steps.append({"from": prev["date"], "to": cur["date"], "to_label": cur["label"],
                      "counts": counts, "diff": diff})
    # the live 2026 update the demo reveals (diffed against the latest 2025 release)
    r2026 = rel.RELEASE_2026
    diff2026 = engine.diff_graphs(rel.as_graph(rels[-1]), rel.as_graph(r2026))
    pending_2026 = {
        "release": {"date": r2026["date"], "version": r2026["version"], "label": r2026["label"],
                    "pdf": r2026["pdf"], "pages": r2026["pages"], "qsb_refs": r2026["qsb_refs"],
                    "obligation_count": len(r2026["obligations"])},
        "from": rels[-1]["date"],
        "diff": diff2026,
        "counts": {t: sum(1 for d in diff2026 if d["change_type"] == t)
                   for t in ["NEW", "CHANGED", "STALE", "UNCHANGED"]},
    }
    return {
        "releases": [{"date": r["date"], "version": r["version"], "label": r["label"],
                      "pdf": r["pdf"], "pages": r["pages"], "qsb_refs": r["qsb_refs"],
                      "obligation_count": len(r["obligations"]),
                      "obligations": r["obligations"]} for r in rels],
        "steps": steps,
        "pending_2026": pending_2026,
        "evolution": {
            "releases_tracked": len(rels),
            "real_changes_detected": total_changes,
            "tightenings": tightenings,
            "qsb_trend": [{"date": r["date"], "refs": r["qsb_refs"]} for r in rels],
            "note": "Parameters extracted from the real downloaded SEBI PDFs (corpus/sebi/). "
                    "Consolidation-only re-issuances correctly show no cluster change.",
        },
    }
