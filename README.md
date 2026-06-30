# RegFoundry — the regulation compiler

**SEBI Securities Market TechSprint · Problem Statement 2 — Agentic Compliance: regulatory text → operational action.**

RegFoundry takes a SEBI circular in and produces executable broker compliance out: it decomposes the
text into atomic obligations, compiles each into a runnable check, runs the checks against a firm's
evidence to produce a live pass/fail ledger with clause traceability, and diffs a new circular against
the old to show what changed. It is demonstrated end to end on **one obligation cluster** of a real,
currently-changing SEBI corpus. The market-wide "compile once at the source" rail is the scale path the
architecture points to — not a claim of deployment.

```
  firm system  ──▶  Chamber 0: INTEGRATE  ──▶  canonical evidence
  SEBI text    ──▶  INGEST ▸ COMPILE ▸ PROVE ▸ DIFF  ──▶  live, clause-traceable compliance
                         │  adversarial A/B verify · human-in-command · immutable audit spine
  draft circular ──▶  REGULATOR wind tunnel: compilability ▸ satisfiability ▸ market impact (pre-issuance)
```

## What's in the box

**Integrate mode — Chamber 0 (the AI connector).** Point RegFoundry at a firm's existing system (foreign
table/column names, date formats, units). A semantic matcher infers each firm field → canonical port
automatically, flags only genuinely ambiguous ports for one human confirmation, then reconstructs canonical
evidence — so the same engine runs on the firm's own data with no hand-coded connector.

**Firm mode — the working single-firm engine, on a real, currently-changing corpus.**
1. **DIFF** — `payout 2→1 day`, `grievance 30→21 days`, `collateral 40%→50%` (CHANGED), QSB (NEW), 1992 (STALE).
2. **PROVE** — the offending evidence rows in red with the computed reason (`2 ≤ 1 ✗`).
3. **ATTESTATION** — the firm proves a control to SEBI via a salted Merkle commitment + signed verdict;
   a PASS exposes zero rows, a breach is proven by disclosing one row with its Merkle proof. (Proves
   selective disclosure against a committed set — not source-system truth; not a substitute for audit.)
4. **TRUST** — two blind extractions; where they disagree, that one item escalates to a human, the rest auto-accept.
5. **INTERPRETATION MEMORY** — a human resolution is captured as a signed record; the next firm hitting the
   same clause inherits it as a *suggestion* rather than re-escalating. Only a SEBI/auditor-reviewed
   resolution would become authoritative market-wide.
6. **CONFLICT / REGISTRY / AUDIT SPINE** — graph red-teaming, a hash-chained registry, SHA-256 provenance.

**Regulator mode — the Wind Tunnel.**
- **COMPILABILITY** — a 0..1 score: can this draft even be issued?
- **FORMAL VERIFICATION** — an SMT-style decision procedure decides whether the *typed-constraint* subset of
  obligations is jointly satisfiable, or returns a counterexample (`no value of cash_ratio satisfies ≥ 0.5
  and ≤ 0.4`). Qualitative duties are out of scope and remain executable checks + human-reviewed controls.
- **MARKET IMPACT** — across an illustrative seeded firm population, who breaks on day one (`37.5% breach T+1`).

**Evolution mode — the real-corpus Timeline.** The DIFF chamber run across four real, downloaded SEBI Master
Circulars for Stock Brokers (2023 → 2025). Genuine changes surface — grievance redressal 30 → 21 days,
running-account settlement monthly → quarterly, the QSB framework growing — while consolidation-only
re-issuances correctly show no change. Every parameter is extracted from the actual PDFs.

## Run it

**Get the real SEBI corpus** (4 stock-broker master circulars, 2023–2025, into `corpus/sebi/`):
```bash
bash tools/fetch_sebi.sh        # downloads the PDFs + extracts text to corpus/sebi/txt/
```
(The corpus is not committed; this script reproduces it. The small demo PDFs the UI parses live ship in
`frontend/public/corpus/`.)

**Backend** (port 8000):
```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time
.venv/bin/python -m uvicorn app.main:app --port 8000
```
Optional local LLM ingest (two independent Ollama models for the A/B verifier):
```bash
REGFOUNDRY_LLM=1 OLLAMA_MODEL_A=qwen3:4b OLLAMA_MODEL_B=llama3.2:3b \
  .venv/bin/python -m uvicorn app.main:app --port 8000
```
Without `REGFOUNDRY_LLM`, ingest uses the deterministic extractor (instant, no Ollama needed).

**Frontend** (port 5180):
```bash
cd frontend
npm install        # first time
npm run dev
```
Open `http://localhost:5180`. **Integrate** → auto-map a mock firm system. **Firm** → *Use bundled 2025
Master Circular*. **Regulator** → *Run wind tunnel*. **Evolution** → the real-corpus release timeline.

**Tests** (engine M1–M10 + RegEng L1–L4):
```bash
cd backend && .venv/bin/python test_engine.py
```

## Layout

| Layer | Where |
|---|---|
| Engine — ingest, compile, prove, diff, conflict, audit, blind-compare, registry | `backend/app/engine.py`, `extract.py` |
| Integration layer (AI schema matcher) | `backend/app/adapter.py` |
| Wind tunnel · formal verify · attestation · interpretation memory | `backend/app/regeng.py` |
| Evolution timeline (real-release diffs) | `backend/app/releases.py` |
| Synthetic seeded evidence | `backend/app/synthetic.py` |
| UI (Integrate / Firm / Regulator / Evolution) | `frontend/src/` |

## Honesty & reproducibility

- The **regulatory corpus is real and public**; the **operational evidence is synthetic and seeded**
  (`backend/app/synthetic.py`, seed `20260617`) — every result is re-runnable. The market simulation is an
  illustrative seeded population, labelled as such in the UI.
- **Formal verification** covers the linear-arithmetic (typed-constraint) fragment only, via a pure-Python
  interval decision procedure; Z3/SMT is the general path. **Attestation** uses a Merkle commitment + HMAC;
  a zk-SNARK is the disclosure-free path. Both are *architected, not claimed deployed*, as is the registry
  (demonstrated on one cluster).
- A compiled rule is **decision-support, not law**: the firm's compliance officer reviews and remains
  accountable. Canonical machine-readable obligations become authoritative only if published by SEBI.
- Demo-cluster clause text is plain-language and marked **UNVERIFIED**; the Evolution timeline parameters are
  extracted from the real downloaded PDFs. Swapping official SEBI PDFs into `frontend/public/corpus/` makes
  every quote citation-exact (parser + engine unchanged).
