const BASE = import.meta.env.VITE_API || "http://localhost:8000";

async function jpost(path, body) {
  const r = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!r.ok) throw new Error(`${path} failed`);
  return r.json();
}

export async function getBaseline() {
  const r = await fetch(`${BASE}/api/baseline`);
  if (!r.ok) throw new Error("baseline fetch failed");
  return r.json();
}

export const ingest = (text, circular, firm_id = "firm_A") =>
  jpost("/api/ingest", { text, circular, firm_id });

// Integration layer — the AI schema matcher that wires a firm's system to the
// canonical evidence contract with no hand-coded connectors.
export async function getFirmSchema() {
  const r = await fetch(`${BASE}/api/firm_schema`);
  if (!r.ok) throw new Error("firm schema fetch failed");
  return r.json();
}
export const autoMap = () => jpost("/api/automap", {});
export const integrate = () => jpost("/api/integrate", {});

// L1 wind tunnel — run a draft circular through pre-issuance checks
export const windTunnel = (n_firms = 120) => jpost("/api/windtunnel", { n_firms });

// L3 attestation — prove compliance to SEBI without exposing the books
export async function getAttestations() {
  const r = await fetch(`${BASE}/api/attestation`);
  if (!r.ok) throw new Error("attestation fetch failed");
  return r.json();
}

// L4 herd immunity — publish a human resolution as a market-wide antibody
export const resolve = (obligation_id) => jpost("/api/resolve", { obligation_id });
export const resetMemory = () => jpost("/api/reset_memory", {});

// Timeline — regulatory evolution across real SEBI releases
export async function getTimeline() {
  const r = await fetch(`${BASE}/api/timeline`);
  if (!r.ok) throw new Error("timeline fetch failed");
  return r.json();
}

// LLM ingest status — which models back Agent A/B, or deterministic fallback
export async function getLlmStatus() {
  const r = await fetch(`${BASE}/api/llm_status`);
  if (!r.ok) throw new Error("llm status failed");
  return r.json();
}
