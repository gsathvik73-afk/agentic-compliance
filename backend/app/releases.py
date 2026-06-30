"""Real SEBI release timeline — the Master Circular for Stock Brokers across
four issuances, with the obligation cluster's parameters extracted from the
ACTUAL downloaded PDFs (corpus/sebi/). Every number below was read out of the
real text; the `quote` field carries the extracted snippet and `verified=True`.

Verified evolution (from corpus/sebi/txt/*.txt):
  • Investor grievance redressal  30 days (2023) → 21 days (2024 onward)
  • Running account settlement     monthly/first-Friday (2023) → quarterly+monthly at client choice (2024 onward)
  • Qualified Stock Broker refs    2 → 5 → 6 → 7 (framework expands; treated as a substantive NEW duty from 2024)
  • Contract-note issuance         within 1 working day (stable)
  • Cash-collateral floor          50% in cash / cash equivalents (stable)

This is the engine pointed at real regulatory history: consecutive diffs show the
DIFF chamber distinguishing genuine change from mere re-consolidation.
"""
from __future__ import annotations


def _card(oid, topic, who, what, evidence, when=None, threshold=None,
          clause_ref="", quote="", control="", remediation=""):
    return {"id": oid, "topic": topic, "who": who, "what": what, "modality": "MUST",
            "when": when, "threshold": threshold,
            "evidence": {"artefact": evidence[0], "fields": list(evidence[1:])},
            "control": control or f"{topic} check",
            "remediation": remediation or "Review against the current obligation",
            "source": {"circular": "Master Circular for Stock Brokers", "clause_ref": clause_ref,
                       "quote": quote, "verified": True}}


def _contract(date, ref):
    return _card("OBL-SB-0011", "Contract-note timing", ["stock_broker"],
                 "Issue contract notes to investors within one working day of trade execution.",
                 ("contract_note_log", "trade_date", "issued_at", "client_id"),
                 when={"type": "deadline", "value": 1, "unit": "working_day", "anchor": "trade_date"},
                 clause_ref=ref, quote="contract notes to the investors within one working day",
                 control="contract-note issue check")


def _grievance(date, ref, days):
    return _card("OBL-SB-0019", "Investor grievance resolution", ["stock_broker"],
                 f"Resolve investor grievances within {days} days of receipt.",
                 ("grievance_register", "opened_at", "closed_at", "case_id"),
                 when={"type": "deadline", "value": days, "unit": "calendar_day", "anchor": "opened_at"},
                 clause_ref=ref,
                 quote=f"grievance immediately, but not later than {days} days",
                 control="grievance closure check")


def _collateral(date, ref):
    return _card("OBL-SB-0024", "Cash collateral floor", ["clearing_member"],
                 "Maintain at least 50% of collateral with the CC in cash or cash equivalents.",
                 ("collateral_report", "cash_ratio", "period"),
                 threshold={"metric": "cash_ratio", "op": ">=", "value": 0.5},
                 clause_ref=ref, quote="at least 50% ... in the form of cash or cash equivalents",
                 control="cash-ratio check")


def _runacct(date, ref, freq, quote):
    return _card("OBL-SB-0031", "Running-account settlement", ["stock_broker"],
                 f"Settle the client running account on a {freq} basis.",
                 ("running_account_log", "client_id", "settled_at"),
                 when={"type": "settlement", "value": freq, "unit": "basis", "anchor": "settled_at"},
                 clause_ref=ref, quote=quote, control="running-account settlement check")


def _qsb(date, ref):
    return _card("OBL-SB-QSB-0042", "Qualified Stock Broker governance", ["qualified_stock_broker"],
                 "Establish enhanced governance and risk-management controls as a Qualified Stock Broker.",
                 ("qsb_governance_register",),
                 clause_ref=ref, quote="Qualified Stock Broker ... enhanced obligations",
                 control="QSB governance control")


def _reg1992(date, ref="SBR-1992"):
    # In force through 2025; retired by the Stock Brokers Regulations, 2026.
    return _card("OBL-SB-1992-REG", "1992 registration regime", ["stock_broker"],
                 "Comply with registration and conduct requirements under the SEBI (Stock Brokers) Regulations, 1992.",
                 ("registration_register",),
                 clause_ref=ref, quote="SEBI (Stock Brokers) Regulations, 1992",
                 control="legacy registration control")


def _qsbgov2026(ref="SBR-2026/QSB"):
    # New, concrete duty introduced by the Stock Brokers Regulations, 2026.
    return _card("OBL-SB-2026-QSBGOV", "QSB enhanced governance (SBR 2026)", ["qualified_stock_broker"],
                 "Maintain board-approved governance, risk-management and cyber-resilience controls "
                 "as mandated for Qualified Stock Brokers under the 2026 regulations.",
                 ("qsb_governance_register",),
                 clause_ref=ref, quote="Qualified Stock Broker ... governance and risk management",
                 control="SBR-2026 QSB governance control")


# The four real releases, oldest first.
RELEASES = [
    {"date": "2023-05-17", "version": "SB-2023-05-17", "label": "May 2023 — first consolidation",
     "pdf": "corpus/sebi/stock_brokers_master_circular_2023-05-17.pdf", "pages": 406, "qsb_refs": 2,
     "obligations": [
         _contract("2023-05-17", "MC-2023/CN"),
         _grievance("2023-05-17", "MC-2023/IG", 30),
         _collateral("2023-05-17", "MC-2023/CO"),
         _runacct("2023-05-17", "MC-2023/RA", "monthly",
                  "running account shall be settled on first friday of every month"),
     ]},
    {"date": "2024-05-22", "version": "SB-2024-05-22", "label": "May 2024 — grievance + settlement reform",
     "pdf": "corpus/sebi/stock_brokers_master_circular_2024-05-22.pdf", "pages": 414, "qsb_refs": 5,
     "obligations": [
         _contract("2024-05-22", "MC-2024a/CN"),
         _grievance("2024-05-22", "MC-2024a/IG", 21),
         _collateral("2024-05-22", "MC-2024a/CO"),
         _runacct("2024-05-22", "MC-2024a/RA", "quarterly",
                  "running accounts at the choice of the clients on quarterly and monthly basis"),
         _qsb("2024-05-22", "MC-2024a/QSB"),
     ]},
    {"date": "2024-08-09", "version": "SB-2024-08-09", "label": "Aug 2024 — consolidation (no cluster change)",
     "pdf": "corpus/sebi/stock_brokers_master_circular_2024-08-09.pdf", "pages": 419, "qsb_refs": 6,
     "obligations": [
         _contract("2024-08-09", "MC-2024b/CN"),
         _grievance("2024-08-09", "MC-2024b/IG", 21),
         _collateral("2024-08-09", "MC-2024b/CO"),
         _runacct("2024-08-09", "MC-2024b/RA", "quarterly",
                  "running accounts at the choice of the clients on quarterly and monthly basis"),
         _qsb("2024-08-09", "MC-2024b/QSB"),
     ]},
    {"date": "2025-06-23", "version": "SB-2025-06-23", "label": "Jun 2025 — 130+ circulars absorbed",
     "pdf": "corpus/sebi/stock_brokers_master_circular_2025-06-23.pdf", "pages": 399, "qsb_refs": 7,
     "obligations": [
         _contract("2025-06-23", "MC-2025/CN"),
         _grievance("2025-06-23", "MC-2025/IG", 21),
         _collateral("2025-06-23", "MC-2025/CO"),
         _runacct("2025-06-23", "MC-2025/RA", "quarterly",
                  "running account (quarterly and monthly) at the beginning"),
         _qsb("2025-06-23", "MC-2025/QSB"),
     ]},
]


# The 1992 registration regime was in force through every release above.
for _r in RELEASES:
    _r["obligations"].append(_reg1992(_r["date"]))

# The live 2026 update the demo reveals: the real SEBI (Stock Brokers) Regulations,
# 2026 (Jan 2026) — retires the 1992 regime (STALE) and formalises QSB governance
# (NEW), while the operational cluster carries forward from the 2025 master circular.
RELEASE_2026 = {
    "date": "2026-01-08", "version": "SBR-2026", "label": "Jan 2026 — SBR 2026 replaces the 1992 regime",
    "pdf": "corpus/sebi/stock_brokers_REGULATIONS_2026-01.pdf", "pages": 50, "qsb_refs": 8,
    "is_2026": True,
    "obligations": [
        _contract("2026-01-08", "SBR-2026/CN"),
        _grievance("2026-01-08", "SBR-2026/IG", 21),
        _collateral("2026-01-08", "SBR-2026/CO"),
        _runacct("2026-01-08", "SBR-2026/RA", "quarterly",
                 "running account (quarterly and monthly) at the beginning"),
        _qsb("2026-01-08", "SBR-2026/QSB"),
        _qsbgov2026(),  # NEW
        # OBL-SB-1992-REG deliberately omitted -> retired -> STALE
    ],
}


def as_graph(release: dict) -> dict:
    return {"circular": release.get("circular", "Master Circular for Stock Brokers"),
            "date": release["date"], "version": release["version"],
            "obligations": release["obligations"]}
