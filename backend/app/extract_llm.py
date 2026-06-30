"""LLM-backed ingest (Agent A / Agent B) via a local Ollama server — the real
version of what extract.py simulates with regex + a planted error.

Design for an Intel Mac (CPU inference, no usable GPU): never feed a 400-page PDF
to a 7B model. Instead a cheap deterministic prefilter pulls candidate clauses,
and the LLM only structures those few — fast even on CPU. Two DIFFERENT models
(qwen for A, llama for B) give the genuine independence the blind-compare needs.

Falls back to the deterministic extractor if Ollama is absent or returns junk, so
the app always works. Zero new pip deps — stdlib urllib only.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from . import extract as det

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MODEL_A = os.environ.get("OLLAMA_MODEL_A", "qwen2.5:7b")
MODEL_B = os.environ.get("OLLAMA_MODEL_B", "llama3.1:8b")
ENABLED = os.environ.get("REGFOUNDRY_LLM", "0") == "1"
TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "90"))  # per-call cap → slow/failing LLM falls back fast

_UNIT = {"working day": "working_day", "working days": "working_day", "business day": "working_day",
         "calendar day": "calendar_day", "calendar days": "calendar_day", "day": "calendar_day",
         "days": "calendar_day"}


def available() -> bool:
    """True if an Ollama server is reachable."""
    try:
        with urllib.request.urlopen(OLLAMA_HOST + "/api/tags", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def installed_models() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA_HOST + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return []


# ---- step 1: deterministic prefilter (cheap; keeps the LLM input tiny) -------
_KEYWORDS = ("pay-out", "payout", "pay out", "contract note", "grievance",
             "collateral", "cash", "qualified stock broker", "running account",
             "settle", "within", "at least", "not more than")


def candidate_clauses(text: str, cap: int = 16) -> list[str]:
    """Sentences likely to carry a hard obligation — modal verb + a topic keyword."""
    out, seen = [], set()
    for raw in re.split(r"(?<=[.;])\s+|\n", text):
        s = " ".join(raw.split())
        low = s.lower()
        if 25 < len(s) < 400 and re.search(r"\b(shall|must|maintain|within|at least|resolve|issue|settle)\b", low) \
                and any(k in low for k in _KEYWORDS) and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= cap:
            break
    return out


# ---- step 2: ask the model for structured obligations -----------------------
_SCHEMA = ('{"obligations":[{"party":"who is bound","duty":"the required act",'
           '"value":<number or null>,"unit":"working day|calendar day|percent|other",'
           '"quote":"the exact clause text"}]}')

_PROMPT_A = ("You are a securities-compliance analyst. From the SEBI clauses below, extract every concrete, "
             "testable obligation. Return STRICT JSON only, this shape:\n" + _SCHEMA +
             "\nRules: value is the bare number (e.g. 1, 21, 50); unit is one of the listed strings; "
             "copy quote verbatim. Omit vague duties with no measurable parameter.\n\nCLAUSES:\n")
_PROMPT_B = ("Act as an independent adversarial verifier. Re-derive the obligations from these SEBI clauses "
             "from scratch — do not assume any prior extraction is correct. Be exact about numbers and the "
             "bound party. Return STRICT JSON only, this shape:\n" + _SCHEMA + "\n\nCLAUSES:\n")


def _call(model: str, prompt: str, timeout: int | None = None) -> dict:
    body = json.dumps({"model": model, "prompt": prompt, "format": "json",
                       "stream": False, "options": {"temperature": 0.0}}).encode()
    req = urllib.request.Request(OLLAMA_HOST + "/api/generate", body,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout or TIMEOUT) as r:
        resp = json.loads(r.read())
    text = (resp.get("response") or "").strip()
    # reasoning models (e.g. qwen3) emit <think>…</think> before the JSON — strip it,
    # then fall back to grabbing the outermost {...} if the whole string isn't clean JSON.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


# ---- step 3: normalize raw LLM output into the canonical Obligation Card -----
def normalize(raw: dict, circular: dict, model: str) -> list[dict]:
    """Map loose LLM obligations onto the engine's Obligation Card shape, reusing
    extract._TOPICS so known cluster duties bind to real evidence artefacts."""
    cards, seen = [], set()
    obs = raw.get("obligations")
    if not isinstance(obs, list):  # small models sometimes use a different key
        obs = next((v for v in raw.values() if isinstance(v, list)), [])
    for o in obs:
        if not isinstance(o, dict):
            continue
        duty = str(o.get("duty") or "")
        quote = str(o.get("quote") or duty)
        low = (duty + " " + quote).lower()
        topic = next((t for t in det._TOPICS
                      if any(k in low for k in t["match"]) and all(n in low for n in t["needs"])), None)
        value = o.get("value")
        unit = _UNIT.get(str(o.get("unit", "")).lower().strip())
        when = threshold = None
        if unit in ("working_day", "calendar_day") and isinstance(value, (int, float)):
            when = {"type": "deadline", "value": int(value), "unit": unit,
                    "anchor": topic["anchor"] if topic else None}
        elif str(o.get("unit", "")).lower() in ("percent", "%") and isinstance(value, (int, float)):
            op = "<=" if re.search(r"\bnot\b.*\bmore than\b", low) else ">="
            threshold = {"metric": "cash_ratio", "op": op, "value": round(value / 100, 4)}

        oid = topic["id"] if topic else "OBL-LLM-" + re.sub(r"[^a-z0-9]+", "-", low[:24]).strip("-")
        if oid in seen:
            continue
        seen.add(oid)
        ev = {"artefact": topic["artefact"], "fields": topic["fields"]} if topic \
            else {"artefact": None, "fields": []}
        cards.append({
            "id": oid, "topic": topic["topic"] if topic else duty[:40], "who": topic["who"] if topic else [str(o.get("party") or "intermediary")],
            "what": duty.rstrip("."), "modality": "MUST", "when": when, "threshold": threshold,
            "evidence": ev, "control": topic["control"] if topic else "review",
            "remediation": topic["remediation"] if topic else "Human policy definition required",
            "human_readable": det._human(topic, when, threshold) if topic else duty,
            "source": {"circular": circular["circular"], "date": circular["date"],
                       "clause_ref": "LLM-extracted", "quote": quote[:200], "page": None},
            "confidence": 0.9 if (when or threshold) else 0.5, "extracted_by": model,
        })
    return cards


def extract_graph(text: str, circular: dict, model: str) -> dict:
    """Full LLM ingest for one model. Raises on any failure (caller falls back)."""
    clauses = candidate_clauses(text)
    if not clauses:
        raise ValueError("no candidate clauses")
    prompt = (_PROMPT_B if model == MODEL_B else _PROMPT_A) + "\n".join(f"- {c}" for c in clauses)
    cards = normalize(_call(model, prompt), circular, model)
    if not cards:
        raise ValueError("LLM returned no usable obligations")
    return {"circular": circular["circular"], "date": circular["date"],
            "version": circular["version"], "obligations": cards, "extractor": model}


def _reconcile(llm_graph: dict, det_graph: dict) -> dict:
    """Anchor LLM output to the canonical taxonomy. The deterministic extractor
    fixes WHICH obligations exist (their IDs + evidence binding); the LLM supplies
    the VALUES. Where the LLM mapped a clause to a canonical obligation, we take its
    extracted value; where it didn't, we keep the deterministic card. This guarantees
    IDs always line up with the baseline — so DIFF/PROVE never break — while the LLM
    still does the reading and A/B still cross-checks. LLM cards that map to nothing
    canonical are dropped (they can't bind to evidence anyway)."""
    llm_by_id = {c["id"]: c for c in llm_graph["obligations"]}
    obligations, matched = [], 0
    for d in det_graph["obligations"]:
        c = llm_by_id.get(d["id"])
        if c:
            matched += 1
            obligations.append({**d,
                "when": c.get("when") if c.get("when") is not None else d.get("when"),
                "threshold": c.get("threshold") if c.get("threshold") is not None else d.get("threshold"),
                "human_readable": c.get("human_readable") or d.get("human_readable"),
                "extracted_by": c.get("extracted_by", llm_graph.get("extractor"))})
        else:
            obligations.append({**d, "extracted_by": "deterministic"})
    return {**det_graph, "obligations": obligations,
            "extractor": llm_graph.get("extractor"), "llm_matched": matched}


def extract_graph_safe(text: str, circular: dict, model: str, plant_error: bool = False) -> dict:
    """LLM ingest with two hard guarantees: never crash, and never break ID
    alignment. Always builds the deterministic skeleton; overlays LLM values onto
    it when Ollama is up; falls back cleanly when it is not."""
    det_graph = det.extract_graph(text, circular, plant_error=plant_error)
    if ENABLED and available():
        try:
            return _reconcile(extract_graph(text, circular, model), det_graph)
        except Exception:
            pass
    det_graph["extractor"] = "deterministic-fallback"
    return det_graph
