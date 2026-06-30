"""Acceptance tests — one per module, mirroring the implementation spec."""
from app import engine, synthetic
from app.corpus import NEW_CIRCULAR, OLD_CIRCULAR, full_text
from app.extract import extract_graph

old = extract_graph(full_text(OLD_CIRCULAR), OLD_CIRCULAR)
new = extract_graph(full_text(NEW_CIRCULAR), NEW_CIRCULAR)

# M1 — extraction pulls hard numbers straight from the text
assert len(old["obligations"]) == 5, [o["id"] for o in old["obligations"]]
assert len(new["obligations"]) == 5
payout_old = next(o for o in old["obligations"] if o["id"] == "OBL-SB-0007")
payout_new = next(o for o in new["obligations"] if o["id"] == "OBL-SB-0007")
assert payout_old["when"]["value"] == 2 and payout_new["when"]["value"] == 1
assert next(o for o in new["obligations"] if o["id"] == "OBL-SB-0024")["threshold"]["value"] == 0.5

# M2 — only testable obligations compile (QSB / 1992 are untestable -> skipped)
rules_new = engine.compile_rules(new)
assert {r["obligation_id"] for r in rules_new} == {"OBL-SB-0007", "OBL-SB-0011", "OBL-SB-0019", "OBL-SB-0024"}

# M3 — baseline all green; new circular surfaces failures on the same evidence
evidence = synthetic.generate()
old_ledger = engine.run_ledger(engine.compile_rules(old), evidence)
new_ledger = engine.run_ledger(rules_new, evidence)
assert {r["status"] for r in old_ledger} == {"PASS"}, old_ledger
status = {r["obligation_id"]: (r["status"], r["breaches"]) for r in new_ledger}
assert status["OBL-SB-0007"] == ("FAIL", 3), status
assert status["OBL-SB-0019"] == ("FAIL", 2), status
assert status["OBL-SB-0024"][0] == "WARN", status
assert status["OBL-SB-0011"] == ("PASS", 0), status

# M4 — diff classification on the two real versions
diff = engine.diff_graphs(old, new)
counts = {t: sum(1 for d in diff if d["change_type"] == t) for t in ["NEW", "CHANGED", "STALE", "UNCHANGED"]}
assert counts == {"NEW": 1, "CHANGED": 3, "STALE": 1, "UNCHANGED": 1}, counts

# M5 — conflict detector flags the untestable QSB duty
conflicts = engine.detect_conflicts(new)
assert any(c["type"] == "untestable_duty" and "OBL-SB-QSB-0042" in c["obligations"] for c in conflicts), conflicts

# M5 — contradiction detection (seeded pair)
clash = {"obligations": [
    {"id": "X1", "who": ["stock_broker"], "evidence": {"artefact": "settlement_ledger"},
     "when": {"value": 1, "anchor": "pay_out_date"}, "what": "a"},
    {"id": "X2", "who": ["stock_broker"], "evidence": {"artefact": "settlement_ledger"},
     "when": {"value": 2, "anchor": "pay_out_date"}, "what": "b"}]}
assert any(c["type"] == "contradiction" for c in engine.detect_conflicts(clash))

# M7 — Agent A planted misread on payout; B catches it blind -> exactly one ESCALATE
graph_a = extract_graph(full_text(NEW_CIRCULAR), NEW_CIRCULAR, plant_error=True)
verification = engine.verify_graph(graph_a, new)
escalations = [v for v in verification if v["status"] == "ESCALATE"]
assert len(escalations) == 1 and escalations[0]["obligation_id"] == "OBL-SB-0007", verification

# M6 — audit chain links; tampering one artifact changes the tip
audit = engine.build_audit_chain([
    {"id": "a", "actor": "t", "event": "e", "value": {"x": 1}},
    {"id": "b", "actor": "t", "event": "e", "value": {"y": 2}}])
assert audit[1]["prev_hash"] == audit[0]["entry_hash"]
tampered = engine.build_audit_chain([
    {"id": "a", "actor": "t", "event": "e", "value": {"x": 999}},
    {"id": "b", "actor": "t", "event": "e", "value": {"y": 2}}])
assert tampered[-1]["entry_hash"] != audit[-1]["entry_hash"]

# M10 — registry v2 chains to v1 by prev hash
v1 = engine.build_registry_version("v1", "c", "2024", old["obligations"], None, "genesis")
v2 = engine.build_registry_version("v2", "c", "2025", new["obligations"], diff, v1["this_version_hash"])
assert v2["prev_version_hash"] == v1["this_version_hash"]

# ============================================================ RegEng leaps
from app import regeng
from app.corpus import DRAFT_CIRCULAR

draft = extract_graph(full_text(DRAFT_CIRCULAR), DRAFT_CIRCULAR)

# L2 — draft parses a cash floor (>=0.5) AND a cap (<=0.4) on the same variable
floor = next(o for o in draft["obligations"] if o["id"] == "OBL-SB-0024")
cap = next(o for o in draft["obligations"] if o["id"] == "OBL-SB-0025")
assert floor["threshold"] == {"metric": "cash_ratio", "op": ">=", "value": 0.5}, floor["threshold"]
assert cap["threshold"] == {"metric": "cash_ratio", "op": "<=", "value": 0.4}, cap["threshold"]

# L2 — formal verification PROVES the draft is unsatisfiable, with a counterexample
fv_draft = regeng.formal_verify(draft)
assert fv_draft["satisfiable"] is False
unsat = [p for p in fv_draft["proofs"] if p["status"] == "UNSAT"]
assert len(unsat) == 1 and unsat[0]["var"] == "cash_ratio", fv_draft["proofs"]
assert "≥ 0.5 and ≤ 0.4" in unsat[0]["counterexample"], unsat[0]["counterexample"]
# the real (issued) circular IS satisfiable
assert regeng.formal_verify(new)["satisfiable"] is True

# L2 — compilability score flags 1 contradiction + 1 untestable duty, "fix before issuing"
score = regeng.compilability_score(draft, fv_draft, engine.detect_conflicts(draft))
assert score["contradictions"] == 1 and score["untestable_duties"] == 1, score
assert score["verdict"] == "fix before issuing", score

# L1 — wind tunnel projects market impact across a seeded population (reproducible)
market = regeng.simulate_market(engine.compile_rules(draft), engine.diff_graphs(old, draft), n_firms=120)
assert market["firms"] == 120 and len(market["per_obligation"]) == 4, market
assert regeng.simulate_market(engine.compile_rules(draft), engine.diff_graphs(old, draft), n_firms=120) == market  # deterministic

# L3 — attestation: a PASS exposes ZERO rows; a breach is proven by disclosing ONE
contract_rule = next(r for r in rules_new if r["obligation_id"] == "OBL-SB-0011")
att_pass = regeng.build_attestation(contract_rule, evidence["contract_note_log"])
ver_pass = regeng.verify_attestation(att_pass, contract_rule)
assert att_pass["statement"]["status"] == "PASS" and att_pass["rows_revealed"] == 0
assert ver_pass["signature_valid"] and ver_pass["rows_seen_by_regulator"] == 0, ver_pass

payout_rule = next(r for r in rules_new if r["obligation_id"] == "OBL-SB-0007")
att_fail = regeng.build_attestation(payout_rule, evidence["settlement_ledger"])
ver_fail = regeng.verify_attestation(att_fail, payout_rule)
assert att_fail["statement"]["status"] == "FAIL"
assert ver_fail["signature_valid"] and ver_fail["disclosure_valid"] and ver_fail["breach_reproduced"]
assert ver_fail["rows_seen_by_regulator"] == 1 and ver_fail["rows_kept_private"] == 499, ver_fail
# tampering the signed verdict is detected
att_fail["statement"]["status"] = "PASS"
assert regeng.verify_attestation(att_fail, payout_rule)["signature_valid"] is False

# L4 — herd immunity: one firm's resolution immunises the next firm's same clause
payout_a = next(c for c in graph_a["obligations"] if c["id"] == "OBL-SB-0007")
payout_b = next(c for c in new["obligations"] if c["id"] == "OBL-SB-0007")
antibody = regeng.resolve_escalation(payout_a, payout_b, "B", "human@firmA", "SB-2025-06-17")
assert antibody["fingerprint"] == regeng.clause_fingerprint(payout_b)  # stable across firms
mem = {antibody["fingerprint"]: antibody}
firm_b_graph = extract_graph(full_text(NEW_CIRCULAR), NEW_CIRCULAR)
applied = regeng.apply_memory(firm_b_graph, mem)
assert applied["immunised"] == ["OBL-SB-0007"], applied

# ============================================================ TIMELINE (real SEBI releases)
from app import releases as rel

assert len(rel.RELEASES) == 4
# 2023 → 2024-05: grievance tightens 30→21, running-account changes, QSB appears
d_2023_2024 = engine.diff_graphs(rel.as_graph(rel.RELEASES[0]), rel.as_graph(rel.RELEASES[1]))
by = {d["obligation_id"]: d for d in d_2023_2024}
assert by["OBL-SB-0019"]["change_type"] == "CHANGED", by["OBL-SB-0019"]
assert by["OBL-SB-0019"]["old"]["when"]["value"] == 30 and by["OBL-SB-0019"]["new"]["when"]["value"] == 21
assert by["OBL-SB-0031"]["change_type"] == "CHANGED"  # running account monthly→quarterly
assert by["OBL-SB-QSB-0042"]["change_type"] == "NEW"
assert by["OBL-SB-0011"]["change_type"] == "UNCHANGED"  # contract note stable
# 2024-05 → 2024-08 is a consolidation: the cluster does not change
d_consol = engine.diff_graphs(rel.as_graph(rel.RELEASES[1]), rel.as_graph(rel.RELEASES[2]))
assert all(d["change_type"] == "UNCHANGED" for d in d_consol), d_consol
# every release obligation is sourced + verified against a real PDF
for r in rel.RELEASES:
    assert r["pdf"].endswith(".pdf")
    assert all(o["source"]["verified"] for o in r["obligations"])

# ============================================================ LLM ingest (Agent A/B)
from app import extract_llm

# prefilter pulls obligation-bearing sentences, drops noise
cands = extract_llm.candidate_clauses(
    "This circular is issued under section 11. A stock broker shall make payout of client funds within "
    "one working day. The annexure lists formats. Grievances shall be resolved within 21 days.")
assert any("payout" in c.lower() for c in cands) and any("grievance" in c.lower() for c in cands), cands
assert not any("annexure lists formats" in c.lower() for c in cands), cands

# normalize maps loose LLM JSON onto canonical Obligation Cards (reusing topic table)
raw = {"obligations": [
    {"party": "stock broker", "duty": "resolve investor grievances within 21 days", "value": 21,
     "unit": "calendar day", "quote": "grievances ... not later than 21 days"},
    {"party": "clearing member", "duty": "maintain at least 50% of collateral in cash", "value": 50,
     "unit": "percent", "quote": "at least fifty percent of the collateral in cash"}]}
cards = extract_llm.normalize(raw, NEW_CIRCULAR, "qwen2.5:7b")
gby = {c["id"]: c for c in cards}
assert gby["OBL-SB-0019"]["when"] == {"type": "deadline", "value": 21, "unit": "calendar_day", "anchor": "opened_at"}, gby["OBL-SB-0019"]["when"]
assert gby["OBL-SB-0024"]["threshold"] == {"metric": "cash_ratio", "op": ">=", "value": 0.5}, gby["OBL-SB-0024"]["threshold"]
assert all(c["extracted_by"] == "qwen2.5:7b" for c in cards)

# safe wrapper never crashes: with LLM disabled it falls back to the deterministic extractor
g = extract_llm.extract_graph_safe(full_text(NEW_CIRCULAR), NEW_CIRCULAR, "qwen2.5:7b", plant_error=False)
assert len(g["obligations"]) == 5 and g["extractor"] == "deterministic-fallback", g["extractor"]

# reconcile anchors LLM output to canonical IDs -> DIFF never shows spurious STALE
det_new = extract_graph(full_text(NEW_CIRCULAR), NEW_CIRCULAR)
llm_like = {"extractor": "qwen2.5:7b", "obligations": [
    {"id": "OBL-SB-0019", "when": {"type": "deadline", "value": 21, "unit": "calendar_day", "anchor": "opened_at"},
     "threshold": None, "human_readable": "grievance 21d", "extracted_by": "qwen2.5:7b"},
    {"id": "OBL-LLM-some-garbled-duty", "when": None, "threshold": None}]}  # unmapped junk -> dropped
rec = extract_llm._reconcile(llm_like, det_new)
assert {o["id"] for o in rec["obligations"]} == {o["id"] for o in det_new["obligations"]}, "canonical ids must be preserved"
assert rec["llm_matched"] == 1
g19 = next(o for o in rec["obligations"] if o["id"] == "OBL-SB-0019")
assert g19["extracted_by"] == "qwen2.5:7b" and g19["when"]["value"] == 21
stale = sum(1 for x in engine.diff_graphs(old, rec) if x["change_type"] == "STALE")
assert stale <= 1, "only the legacy 1992 obligation may go stale, not the whole baseline"

print("backend acceptance tests passed (M1–M10 + RegEng L1–L4 + timeline + LLM ingest + reconcile)")
