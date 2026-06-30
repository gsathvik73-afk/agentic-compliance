"""M9 Synthetic Evidence Generator — deterministic, seeded operational data
with planted breaches, loaded into an in-memory SQLite store so the PROVE
chamber genuinely runs SQL fetches over it.

Design invariant: every dataset is COMPLIANT under the previous circular and
only breaches under the tightened new circular — so "we were green, the new
reg surfaced the failures" is literally true on the same evidence.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

SEED = 20260617  # recorded for the reproducibility appendix


def _add_business_days(start: date, n: int) -> date:
    d, added = start, 0
    while added < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d


def _weekday(base: date, offset: int) -> date:
    """A deterministic weekday `offset` business days after base."""
    return _add_business_days(base, offset)


def generate() -> dict:
    base = date(2026, 6, 1)  # Monday

    # settlement_ledger: 500 rows. 3 take 2 working days (pass <=2 old, fail <=1 new).
    settlement, breach_settlement = [], {118, 244, 392}
    for i in range(1, 501):
        po = _weekday(base, i % 15)
        pay = _add_business_days(po, 2) if i in breach_settlement else po
        settlement.append({"id": f"SET-{i:03d}", "client_id": f"C-{i:03d}",
                           "pay_out_date": po.isoformat(), "payout_date": pay.isoformat()})

    # contract_note_log: 500 rows, all issued same business day -> always PASS (unchanged control).
    contract = []
    for i in range(1, 501):
        td = _weekday(base, i % 15)
        contract.append({"id": f"CN-{i:03d}", "client_id": f"C-{i:03d}",
                        "trade_date": td.isoformat(), "issued_at": td.isoformat()})

    # grievance_register: 84 rows. 2 close in 25 calendar days (pass <=30 old, fail <=21 new).
    grievance, breach_grievance = [], {41, 77}
    for i in range(1, 85):
        opened = base + timedelta(days=i % 20)
        closed = opened + timedelta(days=25 if i in breach_grievance else 12)
        grievance.append({"id": f"G-{i:03d}", "case_id": f"G-{i:03d}",
                         "opened_at": opened.isoformat(), "closed_at": closed.isoformat()})

    # collateral_report: 12 periods. one at 49.2% (pass >=40% old, WARN <50% new).
    collateral = []
    for i in range(1, 13):
        ratio = 0.492 if i == 7 else round(0.55 + (i % 4) * 0.01, 3)
        collateral.append({"id": f"COL-{i:02d}", "period": f"2026-M{i:02d}", "cash_ratio": ratio})

    return {"settlement_ledger": settlement, "contract_note_log": contract,
            "grievance_register": grievance, "collateral_report": collateral}


def to_sqlite(evidence: dict) -> sqlite3.Connection:
    """Load evidence into in-memory SQLite so M3 can SELECT over it."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for table, rows in evidence.items():
        cols = list(rows[0].keys())
        conn.execute(f"CREATE TABLE {table} ({', '.join(c + ' TEXT' for c in cols)})")
        conn.executemany(
            f"INSERT INTO {table} VALUES ({', '.join('?' for _ in cols)})",
            [[r[c] for c in cols] for r in rows],
        )
    conn.commit()
    return conn


def fetch_all(conn: sqlite3.Connection, table: str) -> list[dict]:
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if "cash_ratio" in d:
            d["cash_ratio"] = float(d["cash_ratio"])
        out.append(d)
    return out
