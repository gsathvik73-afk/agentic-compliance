"""The demo corpus as clause text. Source of truth for both the generated
circular PDFs (parsed live in-browser by pdf.js) and the backend baseline.

Clause text is plain-language and marked UNVERIFIED — swap in the official
SEBI PDF text (sebi.gov.in) to make every quote citation-exact.
"""

# Previous SEBI update — the state the firm was already compliant under.
OLD_CIRCULAR = {
    "circular": "Master Circular for Stock Brokers",
    "date": "2024-08-09",
    "version": "SB-2024-08-09",
    "clauses": [
        {"page": 12, "heading": "Client Funds", "clause_ref": "MC-2024/CF-7",
         "text": "A stock broker shall make payout of client funds to the client within two working days of the pay-out."},
        {"page": 18, "heading": "Contract Notes", "clause_ref": "MC-2024/CN-11",
         "text": "A stock broker shall issue contract notes to clients within one working day of the trade execution."},
        {"page": 26, "heading": "Investor Grievances", "clause_ref": "MC-2024/IG-19",
         "text": "A stock broker shall resolve investor grievances within thirty calendar days of receipt."},
        {"page": 33, "heading": "Collateral", "clause_ref": "MC-2024/CO-24",
         "text": "A clearing member shall maintain at least forty percent of the collateral with the Clearing Corporation in the form of cash or cash equivalents."},
        {"page": 41, "heading": "Registration (1992 Regime)", "clause_ref": "MC-2024/RG-13",
         "text": "A stock broker registered under the SEBI Stock Brokers Regulations 1992 shall comply with the registration requirements specified in the 1992 framework."},
    ],
}

# New SEBI update — the document dropped in during the demo.
NEW_CIRCULAR = {
    "circular": "Master Circular for Stock Brokers",
    "date": "2025-06-17",
    "version": "SB-2025-06-17",
    "clauses": [
        {"page": 12, "heading": "Client Funds", "clause_ref": "MC-2025/CF-7",
         "text": "A stock broker shall make payout of client funds to the client within one working day of the pay-out."},
        {"page": 18, "heading": "Contract Notes", "clause_ref": "MC-2025/CN-11",
         "text": "A stock broker shall issue contract notes to clients within one working day of the trade execution."},
        {"page": 26, "heading": "Investor Grievances", "clause_ref": "MC-2025/IG-19",
         "text": "A stock broker shall resolve investor grievances within twenty-one calendar days of receipt."},
        {"page": 33, "heading": "Collateral", "clause_ref": "MC-2025/CO-24",
         "text": "A clearing member shall maintain at least fifty percent of the collateral with the Clearing Corporation in the form of cash or cash equivalents."},
        {"page": 49, "heading": "Qualified Stock Brokers (SBR 2026)", "clause_ref": "SBR-2026/QSB-42",
         "text": "A Qualified Stock Broker shall establish enhanced governance and risk management controls as specified for Qualified Stock Brokers."},
    ],
}


# A *draft* the SEBI officer runs through the wind tunnel BEFORE issuing. It
# tightens the live rules AND contains a real drafting bug: a cash-collateral
# floor (>=50%) and a cap (<=40%) that no firm can satisfy at once. The heuristic
# conflict detector (deadline-based) cannot see it; formal verification proves it.
DRAFT_CIRCULAR = {
    "circular": "DRAFT Master Circular for Stock Brokers (pre-issuance)",
    "date": "2026-09-01",
    "version": "SB-DRAFT-2026-09-01",
    "clauses": [
        {"page": 12, "heading": "Client Funds", "clause_ref": "DRAFT/CF-7",
         "text": "A stock broker shall make payout of client funds to the client within one working day of the pay-out."},
        {"page": 26, "heading": "Investor Grievances", "clause_ref": "DRAFT/IG-19",
         "text": "A stock broker shall resolve investor grievances within twenty-one calendar days of receipt."},
        {"page": 33, "heading": "Collateral (floor)", "clause_ref": "DRAFT/CO-24",
         "text": "A clearing member shall maintain at least fifty percent of the collateral with the Clearing Corporation in the form of cash or cash equivalents."},
        {"page": 34, "heading": "Collateral (cap)", "clause_ref": "DRAFT/CO-25",
         "text": "A clearing member shall not maintain more than forty percent of the collateral with the Clearing Corporation in the form of cash or cash equivalents."},
        {"page": 49, "heading": "Qualified Stock Brokers (SBR 2026)", "clause_ref": "DRAFT/QSB-42",
         "text": "A Qualified Stock Broker shall establish enhanced governance and risk management controls as specified for Qualified Stock Brokers."},
    ],
}


def full_text(circular: dict) -> str:
    parts = []
    for c in circular["clauses"]:
        parts.append(f"[Page {c['page']} · {c['heading']} · {c['clause_ref']}]\n{c['text']}")
    return "\n\n".join(parts)
