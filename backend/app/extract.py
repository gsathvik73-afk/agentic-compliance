"""M1 Ingestor — heuristic extraction of Obligation Cards from clause text.

The frontend reads the PDF with pdf.js and sends the extracted text here. This
module segments clauses and pulls hard parameters (deadline value/unit, anchor,
threshold) with deterministic regex + keyword routing. The numbers genuinely
come from the text: change "two" -> "one" in the PDF and the card changes.
"""
from __future__ import annotations

import re

_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fourteen": 14,
    "fifteen": 15, "twenty": 20, "twenty-one": 21, "twenty one": 21, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy-five": 75, "hundred": 100,
}

# topic keyword -> fixed routing (id, evidence artefact + fields, control, remediation, anchor)
_TOPICS = [
    {"match": ["payout", "pay-out", "pay out"], "needs": ["client funds", "client"],
     "id": "OBL-SB-0007", "topic": "T+1 fund payout", "who": ["stock_broker"],
     "artefact": "settlement_ledger", "fields": ["pay_out_date", "payout_date", "client_id"],
     "anchor": "pay_out_date", "control": "payout-delay check",
     "remediation": "Investigate and complete payout for flagged clients"},
    {"match": ["contract note"], "needs": [],
     "id": "OBL-SB-0011", "topic": "Contract-note timing", "who": ["stock_broker"],
     "artefact": "contract_note_log", "fields": ["trade_date", "issued_at", "client_id"],
     "anchor": "trade_date", "control": "contract-note issue check",
     "remediation": "Issue delayed notes and review the issuance queue"},
    {"match": ["grievance"], "needs": [],
     "id": "OBL-SB-0019", "topic": "Investor grievance resolution", "who": ["stock_broker"],
     "artefact": "grievance_register", "fields": ["opened_at", "closed_at", "case_id"],
     "anchor": "opened_at", "control": "grievance closure check",
     "remediation": "Escalate open or delayed grievances to the compliance head"},
    {"match": ["cash"], "needs": ["more than"],
     "id": "OBL-SB-0025", "topic": "Cash collateral cap", "who": ["clearing_member"],
     "artefact": "collateral_report", "fields": ["cash_ratio", "period"],
     "anchor": None, "control": "cash-cap check",
     "remediation": "Reduce cash collateral below the cap"},
    {"match": ["collateral"], "needs": ["cash"],
     "id": "OBL-SB-0024", "topic": "Cash collateral floor", "who": ["clearing_member"],
     "artefact": "collateral_report", "fields": ["cash_ratio", "period"],
     "anchor": None, "control": "cash-ratio check",
     "remediation": "Top up eligible cash collateral to at least the floor"},
    {"match": ["qualified stock broker"], "needs": [],
     "id": "OBL-SB-QSB-0042", "topic": "Qualified Stock Broker governance", "who": ["qualified_stock_broker"],
     "artefact": "qsb_governance_register", "fields": [],
     "anchor": None, "control": "QSB governance control",
     "remediation": "Define and implement QSB governance controls"},
    {"match": ["1992"], "needs": ["registration"],
     "id": "OBL-SB-1992-0013", "topic": "1992 registration regime", "who": ["stock_broker"],
     "artefact": "registration_register", "fields": [],
     "anchor": None, "control": "legacy registration control",
     "remediation": "Review against the current registration framework"},
]


def _word_to_num(text: str):
    for word, num in sorted(_NUM_WORDS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(word)}\b", text):
            return num
    m = re.search(r"\b(\d+)\b", text)
    return int(m.group(1)) if m else None


_MODAL = r"\b(shall|must|maintain|within|at least|resolve|issue|establish)\b"


def _segment(text: str) -> list[dict]:
    """Split into candidate clauses, keeping page/heading/clause_ref tags.

    Wrapped lines (a clause that spans several visual lines in the PDF) are
    rejoined before sentence-splitting, so multi-line clauses stay intact.
    """
    blocks: list[dict] = []
    page = heading = ref = None
    buf: list[str] = []

    def flush():
        nonlocal buf
        joined, buf = " ".join(buf).strip(), []
        for sentence in re.split(r"(?<=\.)\s+", joined):
            sentence = sentence.strip()
            if re.search(_MODAL, sentence, re.I):
                blocks.append({"page": page, "heading": heading, "clause_ref": ref, "text": sentence})

    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        tag = re.match(r"\[Page\s+(\d+)\s*[·.]\s*(.+?)\s*[·.]\s*(.+?)\]", line)
        if tag:
            flush()
            page, heading, ref = int(tag.group(1)), tag.group(2), tag.group(3)
            continue
        buf.append(line)
    flush()
    return blocks


def _card(block: dict, idx: int, circular: dict, plant_error: bool) -> dict | None:
    low = block["text"].lower()
    topic = next((t for t in _TOPICS
                  if any(k in low for k in t["match"]) and all(n in low for n in t["needs"])), None)
    if not topic:
        return None

    when, threshold = None, None
    dl = re.search(r"within\s+([\w\- ]+?)\s+(working day|calendar day)", low)
    if dl:
        value = _word_to_num(dl.group(1))
        if plant_error and topic["id"] == "OBL-SB-0007" and value is not None:
            value += 1  # demo: Agent A misreads the deadline; Agent B catches it blind
        when = {"type": "deadline", "value": value,
                "unit": dl.group(2).replace(" ", "_"), "anchor": topic["anchor"]}
    th = re.search(r"at least\s+([\w\- ]+?)\s+percent", low)
    if th:
        threshold = {"metric": "cash_ratio", "op": ">=", "value": (_word_to_num(th.group(1)) or 0) / 100}
    cap = re.search(r"\bnot\b.*?\b(?:more|greater) than\s+([\w\- ]+?)\s+percent", low)
    if cap:
        threshold = {"metric": "cash_ratio", "op": "<=", "value": (_word_to_num(cap.group(1)) or 0) / 100}

    confidence = 0.94 if when or threshold else 0.46  # unresolved/untestable -> low confidence
    return {
        "id": topic["id"], "topic": topic["topic"], "who": topic["who"],
        "what": block["text"].rstrip("."), "modality": "MUST",
        "when": when, "threshold": threshold,
        "evidence": {"artefact": topic["artefact"], "fields": topic["fields"]},
        "control": topic["control"], "remediation": topic["remediation"],
        "human_readable": _human(topic, when, threshold),
        "source": {"circular": circular["circular"], "date": circular["date"],
                   "clause_ref": block["clause_ref"], "page": block["page"]},
        "confidence": confidence,
    }


def _human(topic: dict, when, threshold) -> str:
    if when:
        return f"{topic['topic']}: within {when['value']} {when['unit'].replace('_', ' ')} of {when['anchor']}."
    if threshold:
        return f"{topic['topic']}: {threshold['metric']} {threshold['op']} {int(threshold['value'] * 100)}%."
    return f"{topic['topic']}: duty with no machine-testable parameter (needs human policy definition)."


def extract_graph(text: str, circular: dict, plant_error: bool = False) -> dict:
    """Return an Obligation Graph extracted from clause text."""
    cards = []
    for idx, block in enumerate(_segment(text)):
        card = _card(block, idx, circular, plant_error)
        if card and card["id"] not in {c["id"] for c in cards}:
            cards.append(card)
    return {"circular": circular["circular"], "date": circular["date"],
            "version": circular["version"], "obligations": cards}
