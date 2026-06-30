"""RegEng layer — the four leaps that move RegFoundry from a per-firm compliance
tool to *regulation infrastructure*. Pure functions over dicts, stdlib only.

  L1 WIND TUNNEL   simulate_market()  — run a *draft* circular's rules across a
                   synthetic firm population, so SEBI sees market impact BEFORE
                   issuing (the bidirectional flip: the regulator is the user).
  L2 FORMAL VERIFY formal_verify()    — SMT-style satisfiability over the linear-
                   arithmetic fragment. Proves obligations are jointly satisfiable
                   or returns a contradiction + counterexample. (Z3/SMT is the
                   general path; this interval decision procedure covers the
                   floor / cap / deadline fragment the demo needs, dependency-free.)
  L3 ATTESTATION   build_attestation()/verify_attestation() — a firm proves a
                   compliance result to SEBI WITHOUT exposing its books, via a
                   salted Merkle commitment + selective disclosure of one row.
  L4 HERD IMMUNITY resolve_escalation()/apply_memory() — a human-resolved
                   interpretation becomes a signed "antibody" in shared memory, so
                   every other firm is immunised against the same misread.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import random

from . import engine, synthetic

INF = float("inf")
# Demo signing key. Real deployment: per-firm asymmetric key (and a zk-SNARK for
# the disclosure-free path). Architected, not claimed deployed.
_DEMO_KEY = b"regfoundry_demo_hmac_key"


def _stable(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# ============================================================ L2 FORMAL VERIFY
def _constraints(graph: dict) -> list[dict]:
    """Lower each testable obligation to a linear-arithmetic constraint on a named
    variable. A deadline bounds a delay variable from above; a threshold bounds a
    ratio variable from above or below."""
    cons = []
    for ob in graph["obligations"]:
        when = ob.get("when") or {}
        th = ob.get("threshold")
        clause = ob.get("source", {}).get("clause_ref")
        if when.get("value") is not None:
            var = f"{ob['evidence']['artefact']}.{when.get('anchor')}.delay_{when.get('unit')}"
            cons.append({"obligation_id": ob["id"], "clause": clause, "var": var,
                         "op": "<=", "value": when["value"],
                         "label": ob.get("human_readable", ob["what"])})
        if th and th.get("value") is not None:
            cons.append({"obligation_id": ob["id"], "clause": clause, "var": th["metric"],
                         "op": th["op"], "value": th["value"],
                         "label": ob.get("human_readable", ob["what"])})
    return cons


def formal_verify(graph: dict) -> dict:
    """SMT-style satisfiability: is there an assignment satisfying every obligation
    at once? Returns per-variable proofs (feasible interval + witness) or
    contradictions (empty interval + counterexample), plus a coverage proof."""
    cons = _constraints(graph)
    by_var: dict[str, list] = {}
    for c in cons:
        by_var.setdefault(c["var"], []).append(c)

    proofs, satisfiable = [], True
    for var, cs in sorted(by_var.items()):
        lo, hi, lo_src, hi_src = -INF, INF, None, None
        for c in cs:
            if c["op"] in (">=", "==") and c["value"] > lo:
                lo, lo_src = c["value"], c
            if c["op"] in ("<=", "==") and c["value"] < hi:
                hi, hi_src = c["value"], c
        if lo > hi:
            satisfiable = False
            proofs.append({
                "var": var, "status": "UNSAT",
                "conflicting": [s for s in (lo_src, hi_src) if s],
                "counterexample": f"no value of '{var}' satisfies ≥ {lo} and ≤ {hi} simultaneously",
            })
        else:
            witness = lo if lo != -INF else (hi if hi != INF else 0)
            proofs.append({
                "var": var, "status": "SAT",
                "feasible_interval": [None if lo == -INF else lo, None if hi == INF else hi],
                "witness": witness,
                "constraints": [{"obligation_id": c["obligation_id"], "clause": c["clause"],
                                 "op": c["op"], "value": c["value"]} for c in cs],
            })

    # coverage proof: every obligation is either machine-testable or flagged
    testable = {r["obligation_id"] for r in engine.compile_rules(graph)}
    all_ids = [o["id"] for o in graph["obligations"]]
    uncovered = [oid for oid in all_ids if oid not in testable]
    coverage = {"total_obligations": len(all_ids), "machine_testable": len(testable),
                "uncovered": uncovered, "complete": not uncovered}
    return {"satisfiable": satisfiable, "proofs": proofs, "coverage": coverage,
            "method": "interval decision procedure (linear-arith fragment); Z3/SMT is the general path"}


def compilability_score(graph: dict, fv: dict, conflicts: list[dict]) -> dict:
    """Headline 0..1 score for a draft circular: how cleanly it compiles."""
    total = max(1, len(graph["obligations"]))
    testable = fv["coverage"]["machine_testable"]
    contradictions = sum(1 for p in fv["proofs"] if p["status"] == "UNSAT")
    untestable = sum(1 for c in conflicts if c["type"] == "untestable_duty")
    score = round(max(0.0, (testable - contradictions) / total), 2)
    clean = contradictions == 0 and untestable == 0
    return {"score": score, "machine_testable": testable, "total": total,
            "contradictions": contradictions, "untestable_duties": untestable,
            "verdict": "ready to issue" if clean else "fix before issuing"}


# ============================================================ L1 WIND TUNNEL
def simulate_market(rules: list[dict], diff: list[dict] | None = None,
                    n_firms: int = 120, seed: int = synthetic.SEED) -> dict:
    """Project a draft circular's impact across a synthetic firm population, BEFORE
    issuance. Per-firm outcomes are seeded and reproducible. Illustrative
    extrapolation of the single-firm engine (which runs on real row-level evidence)."""
    rng = random.Random(seed)
    change = {d["obligation_id"]: d["change_type"] for d in (diff or [])}
    rows = []
    for rule in rules:
        oid = rule["obligation_id"]
        ct = change.get(oid, "UNCHANGED")
        # tighter change => more firms out of compliance on day one
        base = {"NEW": 1.0, "CHANGED": 0.34, "UNCHANGED": 0.06}.get(ct, 0.06)
        if rule["on_fail"]["status"] == "WARN":
            base = max(base, 0.40)  # threshold floors/caps bite harder
        nc = sum(1 for _ in range(n_firms) if rng.random() < base)
        rows.append({"obligation_id": oid, "human_readable": rule["human_readable"],
                     "change_type": ct, "fail_status": rule["on_fail"]["status"],
                     "noncompliant_firms": nc, "total_firms": n_firms,
                     "pct": round(100 * nc / n_firms, 1)})
    worst = max(rows, key=lambda r: r["pct"]) if rows else None
    return {"firms": n_firms, "seed": seed, "per_obligation": rows,
            "headline": (f"{worst['pct']}% of {n_firms} firms would breach "
                         f"“{worst['human_readable']}” on day one." if worst else ""),
            "note": "Illustrative seeded population; the single-firm engine runs on real row-level evidence."}


# ============================================================ L3 ATTESTATION
def _merkle(leaves: list[str]) -> str:
    if not leaves:
        return _sha("")
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [_sha(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def _merkle_proof(leaves: list[str], idx: int) -> list[dict]:
    proof, level, i = [], list(leaves), idx
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sib = i ^ 1
        proof.append({"hash": level[sib], "right": i % 2 == 0})  # sibling on the right if i even
        level = [_sha(level[j] + level[j + 1]) for j in range(0, len(level), 2)]
        i //= 2
    return proof


def _verify_proof(leaf: str, proof: list[dict], root: str) -> bool:
    h = leaf
    for step in proof:
        h = _sha(h + step["hash"]) if step["right"] else _sha(step["hash"] + h)
    return h == root


def build_attestation(rule: dict, rows: list[dict], salt: str = "firm-salt-001",
                      key: bytes = _DEMO_KEY) -> dict:
    """A firm computes a check locally and emits a proof SEBI can verify WITHOUT
    seeing any row: a salted Merkle commitment to the evidence + a signed verdict.
    For a breach, one offending row is selectively disclosed with its Merkle proof,
    so the regulator confirms a *genuine* breach while every other row stays private."""
    leaves = [_sha(_stable(r) + salt) for r in rows]
    root = _merkle(leaves)
    failed = [(i, r) for i, r in enumerate(rows) if not engine.eval_assertion(rule["assertion"], r)]
    status = (rule["on_fail"]["status"] if rule["on_fail"]["status"] == "WARN" else "FAIL") if failed else "PASS"
    statement = {"obligation_id": rule["obligation_id"], "clause": rule["provenance"]["clause_ref"],
                 "status": status, "records": len(rows), "breaches": len(failed),
                 "evidence_commitment": root, "salt_commitment": _sha(salt)}
    sig = hmac.new(key, _stable(statement).encode(), hashlib.sha256).hexdigest()
    disclosure = None
    if failed:
        i, row = failed[0]
        disclosure = {"row": {**row, "_salt": salt}, "index": i,
                      "leaf": leaves[i], "proof": _merkle_proof(leaves, i)}
    return {"statement": statement, "signature": sig, "disclosure": disclosure,
            "rows_total": len(rows), "rows_revealed": 1 if disclosure else 0}


def verify_attestation(att: dict, rule: dict, key: bytes = _DEMO_KEY) -> dict:
    """Regulator side: verify the verdict's integrity without the firm's books."""
    st = att["statement"]
    sig_ok = hmac.compare_digest(
        att["signature"], hmac.new(key, _stable(st).encode(), hashlib.sha256).hexdigest())
    disclosure_ok = breach_reproduced = None
    if att.get("disclosure"):
        d = att["disclosure"]
        bare = {k: v for k, v in d["row"].items() if k != "_salt"}
        leaf = _sha(_stable(bare) + d["row"].get("_salt", ""))
        disclosure_ok = leaf == d["leaf"] and _verify_proof(leaf, d["proof"], st["evidence_commitment"])
        breach_reproduced = not engine.eval_assertion(rule["assertion"], bare)
    return {"signature_valid": sig_ok, "disclosure_valid": disclosure_ok,
            "breach_reproduced": breach_reproduced,
            "rows_seen_by_regulator": att.get("rows_revealed", 0),
            "rows_kept_private": att["rows_total"] - att.get("rows_revealed", 0),
            "conclusion": ("verified compliant — zero rows exposed"
                           if st["status"] == "PASS" and sig_ok
                           else "verified breach — 1 row proven, the rest stay private"
                           if sig_ok and disclosure_ok
                           else "INVALID attestation")}


# ============================================================ L4 HERD IMMUNITY
def clause_fingerprint(card: dict) -> str:
    """Stable id for 'the same clause' across firms — so one firm's resolution can
    immunise the rest of the market."""
    src = card.get("source", {})
    return _sha(_stable([src.get("circular"), src.get("clause_ref"), card["id"]]))


def resolve_escalation(card_a: dict, card_b: dict, chosen: str, who: str,
                       registry_version: str) -> dict:
    """Human-in-command resolves a dispute -> a signed 'antibody' for shared memory."""
    winner = card_b if chosen == "B" else card_a
    antibody = {"fingerprint": clause_fingerprint(winner), "obligation_id": winner["id"],
                "resolved_card": {k: winner.get(k) for k in ("when", "threshold", "what", "human_readable")},
                "resolved_by": who, "chose": chosen, "registry_version": registry_version}
    antibody["hash"] = _sha(_stable(antibody))
    return antibody


def apply_memory(graph: dict, memory: dict) -> dict:
    """Tag cards already resolved in shared memory as immunised (won't re-escalate)."""
    immunised = []
    for card in graph["obligations"]:
        ab = memory.get(clause_fingerprint(card))
        if ab:
            card["immunised_by"] = {"antibody_hash": ab["hash"], "resolved_by": ab["resolved_by"],
                                    "registry_version": ab["registry_version"]}
            immunised.append(card["id"])
    return {"immunised": immunised, "antibodies_available": len(memory)}
