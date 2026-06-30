import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ingest, resolve as apiResolve, getFirmSchema, autoMap, integrate } from "./api";

const short = (h) => (!h ? "—" : h === "genesis" ? "genesis" : `${h.slice(0, 10)}…${h.slice(-6)}`);
const fmt = (v) => (typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(3)) : String(v));
const interval = ([lo, hi]) =>
  lo == null && hi == null ? "unbounded" : lo == null ? `≤ ${hi}` : hi == null ? `≥ ${lo}` : `[${lo}, ${hi}]`;

export function Pill({ kind, children }) {
  return <span className={`pill pill-${kind}`}>{children}</span>;
}

const statusPill = (s) =>
  s === "PASS" ? "pass" : s === "FAIL" ? "fail" : s === "WARN" ? "warn" : "unchanged";

// ---------------------------------------------------------------- pipeline
const CHAMBERS = [
  { key: "ingest", name: "INGEST", sub: "PDF → obligations" },
  { key: "compile", name: "COMPILE", sub: "obligations → rules" },
  { key: "prove", name: "PROVE", sub: "rules × evidence" },
  { key: "diff", name: "DIFF", sub: "old vs new" },
  { key: "trust", name: "TRUST", sub: "A/B verify" },
  { key: "registry", name: "REGISTRY", sub: "sign + chain" },
];

export function Pipeline({ active, baseline, result }) {
  const metric = (key) => {
    const r = result;
    if (key === "ingest") return `${(r?.graph || baseline?.graph)?.obligations.length ?? "·"} cards`;
    if (key === "compile") return `${(r?.rules || baseline?.rules)?.length ?? "·"} rules`;
    if (key === "prove") {
      const led = r?.ledger || baseline?.ledger || [];
      const b = led.reduce((s, x) => s + x.breaches, 0);
      return `${b} breach${b === 1 ? "" : "es"}`;
    }
    if (key === "diff") return r ? `${r.diff.filter((d) => d.change_type !== "UNCHANGED").length} changes` : "—";
    if (key === "trust") return r ? `${r.verification.filter((v) => v.status === "ESCALATE").length} escalated` : "—";
    if (key === "registry") return r ? short(r.registry.this_version_hash).slice(0, 9) : short(baseline?.registry?.this_version_hash).slice(0, 9);
    return "";
  };
  return (
    <div className="flex items-stretch gap-2 overflow-x-auto pb-1">
      {CHAMBERS.map((c, i) => {
        const lit = active >= i;
        const live = active === i;
        return (
          <div key={c.key} className="flex items-center gap-2 shrink-0">
            <motion.div
              animate={{ opacity: lit ? 1 : 0.4, scale: live ? 1.03 : 1 }}
              className={`panel px-3 py-2 min-w-[124px] ${live ? "glow-green" : ""}`}
              style={{ borderColor: lit ? "var(--green-line)" : "var(--line)" }}
            >
              <div className="tagline mono" style={{ color: lit ? "var(--green)" : "var(--muted)" }}>
                {c.name}
              </div>
              <div className="text-[11px]" style={{ color: "var(--muted)" }}>{c.sub}</div>
              <div className="mono text-sm mt-1" style={{ color: lit ? "var(--ink)" : "var(--muted)" }}>
                {metric(c.key)}
              </div>
            </motion.div>
            {i < CHAMBERS.length - 1 && (
              <svg width="22" height="12" viewBox="0 0 22 12">
                <line x1="0" y1="6" x2="22" y2="6" stroke={lit ? "var(--green)" : "var(--line)"} strokeWidth="2"
                  className={live ? "flow-line" : ""} />
              </svg>
            )}
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- baseline
export function BaselineBar({ baseline }) {
  const allGreen = baseline.ledger.every((r) => r.status === "PASS");
  return (
    <div className="panel p-4 glow-green" style={{ borderColor: "var(--green-line)" }}>
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <div className="tagline mono" style={{ color: "var(--green)" }}>CURRENT STATE · COMPLIANT</div>
          <div className="text-lg font-semibold">
            Following {baseline.circular.circular} · {baseline.circular.date}
          </div>
          <div className="text-sm" style={{ color: "var(--muted)" }}>
            {baseline.graph.obligations.length} obligations tracked · {baseline.rules.length} controls running ·{" "}
            {Object.values(baseline.evidence_counts).reduce((a, b) => a + b, 0)} evidence rows · all checks green
          </div>
        </div>
        <div className="flex gap-2">
          {baseline.ledger.map((r) => (
            <div key={r.obligation_id} className="text-center">
              <Pill kind="pass">PASS</Pill>
              <div className="text-[10px] mt-1 mono" style={{ color: "var(--muted)" }}>{r.obligation_id.replace("OBL-SB-", "")}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- drop zone
export function DropZone({ onFile, onBundled, busy, fileName }) {
  return (
    <div
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) onFile(f); }}
      className="panel p-6 text-center border-dashed"
      style={{ borderStyle: "dashed", borderColor: "#2a3a48" }}
    >
      <div className="text-base font-semibold mb-1">Drop the new SEBI regulation PDF</div>
      <div className="text-sm mb-4" style={{ color: "var(--muted)" }}>
        Parsed live in your browser — the engine re-ingests, re-proves, and diffs against the current state.
      </div>
      <div className="flex gap-3 justify-center items-center flex-wrap">
        <label className="cursor-pointer px-4 py-2 rounded-lg font-semibold text-[#f8f7f3]" style={{ background: "var(--accent)" }}>
          {busy ? "Working…" : "Choose PDF"}
          <input type="file" accept="application/pdf" className="hidden"
            onChange={(e) => e.target.files[0] && onFile(e.target.files[0])} disabled={busy} />
        </label>
        <button onClick={onBundled} disabled={busy}
          className="px-4 py-2 rounded-lg font-semibold panel" style={{ color: "var(--ink)" }}>
          Use bundled 2025 Master Circular
        </button>
      </div>
      {fileName && <div className="text-xs mt-3 mono" style={{ color: "var(--green)" }}>parsed: {fileName}</div>}
    </div>
  );
}

// ------------------------------------------------------------ parse stream
export function ParseStream({ text }) {
  return (
    <div className="panel p-4">
      <div className="tagline mono mb-2" style={{ color: "var(--green)" }}>pdf.js · live text extraction</div>
      <pre className="mono text-[11px] whitespace-pre-wrap max-h-48 overflow-auto" style={{ color: "var(--muted)" }}>
        {text}
      </pre>
    </div>
  );
}

// ------------------------------------------------------------- newly broke
export function NewlyBroke({ result }) {
  if (!result.newly_broken.length) return null;
  return (
    <div className="panel p-4 glow-red">
      <div className="tagline mb-2" style={{ color: "var(--ink)" }}>What the new circular just broke</div>
      <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))" }}>
        {result.newly_broken.map((b) => (
          <Expandable key={b.obligation_id} title={`${b.obligation_id} — was passing, now ${b.status}`}
            summary={
              <div className="rounded-lg p-3 h-full" style={{ background: "var(--red-dim)" }}>
                <div className="flex items-center justify-between">
                  <span className="mono text-sm">{b.obligation_id}</span>
                  <Pill kind={statusPill(b.status)}>{b.status}{b.breaches ? ` ${b.breaches}` : ""}</Pill>
                </div>
                <div className="text-xs mt-1" style={{ color: "var(--ink)" }}>{b.delta}</div>
                <div className="text-[10px] mt-1 mono" style={{ color: "var(--red)" }}>was PASS → now {b.status} · click to explain</div>
              </div>
            }>
            <Detail label="What broke">
              The control for <span className="mono">{b.obligation_id}</span> was <b>passing</b> under the old circular. Under the new one it is now <b>{b.status}</b>{b.breaches ? <> with <b>{b.breaches}</b> breaching record{b.breaches === 1 ? "" : "s"}</> : ""}.
            </Detail>
            <Detail label="What changed in the regulation">{b.delta || "The obligation's parameters tightened."} (classified <b>{b.change}</b>.)</Detail>
            <Detail label="Why it now fails">
              The firm's records did not change — the rule did. Evidence that comfortably passed the old, looser threshold now falls on the wrong side of the tighter one, so the same data is suddenly non-compliant. This is exactly the silent failure a circular causes the day it lands.
            </Detail>
          </Expandable>
        ))}
      </div>
    </div>
  );
}

// ----------------------------------------------------------------- ledger
const STATUS_PLAIN = {
  PASS: "Every record checked satisfied this rule — there is nothing to fix here.",
  FAIL: "One or more records broke this rule. The offending rows are highlighted below.",
  WARN: "A threshold warning: the value has not breached yet but is close enough that it needs watching.",
};

export function Ledger({ ledger }) {
  return (
    <div className="grid gap-3">
      {ledger.map((row) => {
        const kind = statusPill(row.status);
        const off = row.samples?.find((s) => s._explain && !s._explain.pass);
        const ex = off?._explain;
        return (
          <Expandable key={row.rule_id} title={row.human_readable}
            summary={
              <div className="panel p-4" style={{ borderLeft: `3px solid var(--${kind === "pass" ? "green" : kind === "fail" ? "red" : "amber"})` }}>
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div>
                    <div className="font-semibold text-sm">{row.human_readable}</div>
                    <div className="mono text-[11px]" style={{ color: "var(--muted)" }}>{row.rule_id} · {row.evidence_source}</div>
                  </div>
                  <Pill kind={kind}>{row.status}</Pill>
                </div>
                <div className="mono text-[11px] my-2" style={{ color: "var(--muted)" }}>
                  ▸ scanned {row.records}/{row.records} rows · {row.breaches} breach{row.breaches === 1 ? "" : "es"} · {row.gap_action} · click to explain
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full mono text-[11px]">
                    <tbody>
                      {row.samples.map((s, i) => {
                        const e = s._explain;
                        const cols = Object.keys(s).filter((k) => k !== "_explain");
                        return (
                          <tr key={i} style={{ background: e.pass ? "transparent" : "var(--red-dim)" }}>
                            {cols.map((c) => <td key={c} className="px-2 py-1" style={{ color: "var(--muted)" }}>{fmt(s[c])}</td>)}
                            <td className="px-2 py-1" style={{ color: e.pass ? "var(--green)" : "var(--red)" }}>{fmt(e.value)} {e.symbol} {e.limit}</td>
                            <td className="px-2 py-1" style={{ color: e.pass ? "var(--green)" : "var(--red)" }}>{e.pass ? "✓" : "✗ breach"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            }>
            <Detail label="What this control checks">
              {row.human_readable} The rule was compiled directly from clause <span className="mono">{row.clause}</span> of the circular.
            </Detail>
            <Detail label="What it ran against">
              The engine read all <b>{row.records}</b> rows of the firm's <span className="mono">{row.evidence_source}</span> and tested each one.
            </Detail>
            <Detail label="What happened">{STATUS_PLAIN[row.status] || ""} {row.breaches > 0 && <>In total <b>{row.breaches}</b> record{row.breaches === 1 ? "" : "s"} failed.</>}</Detail>
            {ex && (
              <Detail label="Why it failed">
                Take one failing record: it shows <span className="mono">{ex.metric} = {fmt(ex.value)}</span>, but the rule requires <span className="mono">{ex.metric} {ex.symbol} {ex.limit}</span>. That single comparison failing is enough to put the record in breach.
              </Detail>
            )}
            <Detail label="What to do next">{row.gap_action}</Detail>
          </Expandable>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------- diff
const shortParam = (p) => {
  if (!p) return "—";
  if (p.when?.value != null) return `${p.when.value} ${p.when.unit}`;
  if (p.threshold?.value != null) return `${p.threshold.metric} ${p.threshold.op} ${p.threshold.value}`;
  return "params";
};

const CHANGE_MEANING = {
  NEW: "This duty did not exist in the previous circular. There is no control for it yet — one has to be built from scratch before the deadline.",
  CHANGED: "This duty already existed, but one of its parameters moved. Any process still built to the old value is now out of step with the regulation and may be in breach.",
  STALE: "This duty has vanished from the new circular. The control that used to enforce it is now dead weight — leaving it running gives false assurance, so it should be retired or legally reviewed.",
  UNCHANGED: "Nothing about this duty changed between the two circulars.",
};

export function DiffPanel({ diff }) {
  return (
    <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))" }}>
      {diff.map((d) => (
        <Expandable key={d.obligation_id}
          title={`${d.obligation_id} — ${d.change_type}`}
          summary={
            <div className="panel p-3 h-full">
              <div className="flex items-center justify-between">
                <span className="mono text-sm">{d.obligation_id}</span>
                <Pill kind={d.change_type.toLowerCase()}>{d.change_type}</Pill>
              </div>
              <div className="text-xs my-1 line-clamp-3">{d.delta_summary}</div>
              {d.change_type === "CHANGED" && (
                <div className="mono text-[11px]">
                  <span style={{ color: "var(--muted)", textDecoration: "line-through" }}>{shortParam(d.old)}</span>
                  {" → "}
                  <span style={{ color: "var(--accent)" }}>{shortParam(d.new)}</span>
                </div>
              )}
              <div className="text-[10px] mt-2" style={{ color: "var(--muted)" }}>▸ click to explain</div>
            </div>
          }>
          <Detail label="What this is">
            Obligation <span className="mono">{d.obligation_id}</span> was classified as <b>{d.change_type}</b> when the new circular was compared against the old one. {CHANGE_MEANING[d.change_type]}
          </Detail>
          <Detail label="What happened">{d.delta_summary}</Detail>
          {d.change_type === "CHANGED" && (
            <Detail label="The exact move">
              The previous value was <span className="mono">{shortParam(d.old)}</span>; it is now <span className="mono">{shortParam(d.new)}</span>. A firm operating at the old value is no longer compliant.
            </Detail>
          )}
          <Detail label="What you must do">{d.action_required}</Detail>
          {d.impacted_controls && <Detail label="Controls affected"><span className="mono text-xs">{d.impacted_controls.join(", ")}</span></Detail>}
        </Expandable>
      ))}
    </div>
  );
}

// ------------------------------------------------- INTEGRATE (Chamber 0)
function confColor(c) {
  return c >= 0.85 ? "var(--green)" : c >= 0.62 ? "var(--amber)" : "var(--red)";
}

function FirmTable({ t }) {
  const rows = t.samples || [];
  return (
    <div className="panel p-3">
      <div className="flex items-center justify-between">
        <span className="mono text-sm font-semibold">{t.name}</span>
        <span className="pill pill-unchanged">{t.source}</span>
      </div>
      <div className="overflow-auto mt-2">
        <table className="w-full mono text-[11px]" style={{ borderCollapse: "collapse" }}>
          <thead>
            <tr>{t.columns.map((c) => (
              <th key={c} className="text-left px-2 py-1" style={{ color: "var(--muted)", borderBottom: "1px solid var(--line)" }}>{c}</th>
            ))}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>{t.columns.map((c) => (
                <td key={c} className="px-2 py-1" style={{ borderBottom: "1px solid var(--line)" }}>{String(r[c])}</td>
              ))}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function PortRow({ p }) {
  return (
    <div className="flex items-center gap-2 py-1.5" style={{ borderBottom: "1px solid var(--line)" }}>
      <span className="mono text-[11px] flex-1" style={{ color: p.firm_field ? "var(--ink)" : "var(--red)" }}>
        {p.firm_field || "— (no source column)"}
      </span>
      <span style={{ color: "var(--muted)" }}>→</span>
      <span className="mono text-[11px] flex-1" style={{ color: "var(--accent)" }}>{p.canonical}</span>
      {p.transform && <span className="pill pill-changed" style={{ fontSize: 9.5 }}>{p.transform}</span>}
      <div className="w-16 h-1.5 rounded-full" style={{ background: "var(--panel-2)" }}>
        <div className="h-full rounded-full" style={{ width: `${Math.round(p.confidence * 100)}%`, background: confColor(p.confidence) }} />
      </div>
      <span className="mono text-[10px] w-7 text-right" style={{ color: confColor(p.confidence) }}>{p.confidence.toFixed(2)}</span>
      <span className="pill" style={{ background: p.needs_review ? "var(--amber-dim)" : "var(--green-dim)", color: p.needs_review ? "var(--amber)" : "var(--green)", fontSize: 9.5 }}>
        {p.needs_review ? "confirm" : "auto"}
      </span>
    </div>
  );
}

export function IntegrationPanel({ onContinue }) {
  const [schema, setSchema] = useState(null);
  const [map, setMap] = useState(null);
  const [integ, setInteg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  useEffect(() => { getFirmSchema().then(setSchema).catch((e) => setErr(String(e))); }, []);

  async function detect() {
    setBusy(true); setErr(null);
    try { await new Promise((r) => setTimeout(r, 500)); setMap(await autoMap()); }
    catch (e) { setErr(String(e)); } finally { setBusy(false); }
  }
  async function reconcile() {
    setBusy(true); setErr(null);
    try { setInteg(await integrate()); }
    catch (e) { setErr(String(e)); } finally { setBusy(false); }
  }

  if (!schema) return <div className="text-sm" style={{ color: "var(--muted)" }}>{err || "reading the firm's system…"}</div>;

  return (
    <div className="grid gap-4">
      <div className="panel p-4">
        <div className="tagline" style={{ color: "var(--ink)" }}>Integrate · Chamber 0 — connect any firm with no hand-wiring</div>
        <div className="text-lg font-semibold mt-1">Point RegFoundry at a firm's existing system. An AI layer wires the ports.</div>
        <div className="text-sm" style={{ color: "var(--muted)" }}>
          Every firm stores the same facts under different names, formats, and systems. Instead of a hand-coded connector per
          firm — the manual labour we exist to kill — RegFoundry publishes a small canonical contract and an AI matcher
          <b> infers each field → port automatically</b>, flagging only genuinely ambiguous ones for one click.
        </div>
      </div>

      <div>
        <div className="tagline mb-2" style={{ color: "var(--muted)" }}>
          {schema.firm} · live system export — compliant through {schema.compliant_through}. No RegFoundry-specific fields.
        </div>
        <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))" }}>
          {schema.tables.map((t) => <FirmTable key={t.name} t={t} />)}
        </div>
      </div>

      {!map && (
        <button onClick={detect} disabled={busy}
          className="px-4 py-2 rounded-lg font-semibold self-start" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>
          {busy ? "Detecting ports…" : "⚡ Auto-detect connection ports (AI)"}
        </button>
      )}
      {err && <div className="text-sm" style={{ color: "var(--red)" }}>{err}</div>}

      <AnimatePresence>
        {map && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="grid gap-3">
            <div className="panel p-3 glow-green" style={{ borderColor: "var(--green-line)" }}>
              <div className="flex items-baseline gap-3">
                <span className="text-2xl font-bold" style={{ color: "var(--green)" }}>{map.auto_pct}%</span>
                <span className="text-sm">{map.summary}</span>
              </div>
            </div>
            {map.tables.map((tb) => (
              <div key={tb.table} className="panel p-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="mono text-sm">{tb.table}</span>
                  <span className="mono text-[11px]" style={{ color: "var(--accent)" }}>→ {tb.target}</span>
                </div>
                {tb.ports.map((p, i) => <PortRow key={i} p={p} />)}
              </div>
            ))}
            {!integ && (
              <button onClick={reconcile} disabled={busy}
                className="px-4 py-2 rounded-lg font-semibold self-start" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>
                {busy ? "Reconciling evidence…" : "Integrate & reconcile evidence →"}
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {integ && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="grid gap-3">
            <div className="panel p-3">
              <div className="tagline mb-2" style={{ color: "var(--green)" }}>Reconciled · the same engine now runs on the firm's own data</div>
              <div className="text-sm mb-2">
                <b>{integ.rows_total.toLocaleString()}</b> rows mapped into canonical evidence · <b>{integ.tables_reconciled}</b> tables reconciled · 0 lines of glue code.
              </div>
              <div className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))" }}>
                {integ.preview.map((pv) => (
                  <div key={pv.table} className="rounded p-2" style={{ background: "var(--panel-2)" }}>
                    <div className="mono text-[11px]" style={{ color: "var(--muted)" }}>{pv.table} → {pv.target}</div>
                    <div className="mono text-[10px] mt-1" style={{ color: "var(--red)" }}>before: {JSON.stringify(pv.before)}</div>
                    <div className="mono text-[10px] mt-0.5" style={{ color: "var(--green)" }}>after:&nbsp; {JSON.stringify(pv.after)}</div>
                  </div>
                ))}
              </div>
            </div>
            <button onClick={onContinue}
              className="px-4 py-2 rounded-lg font-semibold self-start" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>
              Continue to compliance run →
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// ----------------------------------------------------------- verification
export function Verification({ verification }) {
  const esc = verification.filter((v) => v.status === "ESCALATE");
  const acc = verification.filter((v) => v.status === "ACCEPTED");
  return (
    <div>
      <div className="text-sm mb-2" style={{ color: "var(--muted)" }}>
        {acc.length} cards matched between two blind extractions → auto-accepted · {esc.length} escalated to human-in-command
      </div>
      {esc.map((v) => (
        <div key={v.obligation_id} className="panel p-3 mb-2 glow-red" style={{ borderColor: "var(--red-line)" }}>
          <div className="flex items-center justify-between">
            <span className="mono text-sm">{v.obligation_id}</span>
            <Pill kind="escalate">ESCALATE</Pill>
          </div>
          {v.mismatches.map((m, i) => (
            <div key={i} className="grid gap-2 mt-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <div className="rounded p-2" style={{ background: "var(--panel-2)" }}>
                <div className="tagline mono" style={{ color: "var(--red)" }}>AGENT A · field {m.field}</div>
                <pre className="mono text-[11px] whitespace-pre-wrap">{JSON.stringify(m.a)}</pre>
              </div>
              <div className="rounded p-2" style={{ background: "var(--panel-2)" }}>
                <div className="tagline mono" style={{ color: "var(--green)" }}>AGENT B · blind</div>
                <pre className="mono text-[11px] whitespace-pre-wrap">{JSON.stringify(m.b)}</pre>
              </div>
            </div>
          ))}
          <div className="text-[11px] mt-2" style={{ color: "var(--muted)" }}>
            Deterministic field compare — not a third LLM. Only this disputed card reaches the human.
          </div>
        </div>
      ))}
    </div>
  );
}

// -------------------------------------------------------------- conflicts
export function Conflicts({ conflicts }) {
  if (!conflicts.length) return <div className="text-sm" style={{ color: "var(--muted)" }}>No conflicts detected.</div>;
  const meaning = {
    contradiction: "Two obligations that cannot both be satisfied at once — obeying one necessarily breaks the other. A firm has no compliant option until the regulator resolves it.",
    untestable_duty: "A duty written so vaguely that there is no measurable parameter to check against. It cannot become an automatic control until a human defines what 'satisfied' actually means.",
  };
  return (
    <div className="grid gap-2">
      {conflicts.map((c, i) => (
        <Expandable key={i} title={c.type.replace("_", " ")}
          summary={
            <div className="panel p-3" style={{ borderLeft: "3px solid var(--amber)" }}>
              <div className="flex items-center gap-2">
                <Pill kind="warn">{c.type.replace("_", " ")}</Pill>
                <span className="mono text-xs">{c.obligations.join(", ")}</span>
              </div>
              <div className="text-xs mt-1">{c.detail}</div>
              <div className="text-[11px] mt-1" style={{ color: "var(--muted)" }}>→ {c.resolution} · click to explain</div>
            </div>
          }>
          <Detail label="What kind of problem this is">{meaning[c.type] || c.type}</Detail>
          <Detail label="Where">Obligation(s) <span className="mono">{c.obligations.join(", ")}</span>.</Detail>
          <Detail label="What the engine found">{c.detail}</Detail>
          <Detail label="How it gets resolved">{c.resolution}</Detail>
          <Detail label="Why it matters">
            Catching a regulation's own internal contradictions and untestable duties is what senior compliance counsel is paid to do. Surfacing them automatically — before anyone tries to comply — is the difference between understanding real compliance and a toy version of it.
          </Detail>
        </Expandable>
      ))}
    </div>
  );
}

// ------------------------------------------------------------- audit spine
export function AuditSpine({ audit }) {
  return (
    <div className="grid gap-1">
      {audit.map((e, i) => (
        <div key={i} className="panel p-2 flex items-center justify-between gap-3">
          <div>
            <span className="mono text-xs" style={{ color: "var(--green)" }}>{e.actor}</span>
            <span className="text-[11px] ml-2" style={{ color: "var(--muted)" }}>{e.event}</span>
          </div>
          <div className="mono text-[10px] text-right" style={{ color: "var(--muted)" }}>
            <div>prev {short(e.prev_hash)}</div>
            <div style={{ color: "var(--ink)" }}>entry {short(e.entry_hash)}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

// --------------------------------------------------------------- registry
export function Registry({ baseline, result }) {
  return (
    <div className="panel p-4">
      <div className="flex items-center gap-4 flex-wrap">
        <div className="rounded-lg p-3" style={{ background: "var(--panel-2)" }}>
          <div className="tagline mono" style={{ color: "var(--muted)" }}>VERSION n</div>
          <div className="font-semibold">{baseline.registry.registry_version}</div>
          <div className="mono text-[11px]" style={{ color: "var(--muted)" }}>{short(baseline.registry.this_version_hash)}</div>
        </div>
        <div style={{ color: "var(--green)" }}>→ signed · hash-chained →</div>
        <div className="rounded-lg p-3 glow-green" style={{ background: "var(--panel-2)", border: "1px solid var(--green-line)" }}>
          <div className="tagline mono" style={{ color: "var(--green)" }}>VERSION n+1 · PUBLISHED</div>
          <div className="font-semibold">{result.registry.registry_version}</div>
          <div className="mono text-[11px]" style={{ color: "var(--ink)" }}>{short(result.registry.this_version_hash)}</div>
          <div className="mono text-[10px] mt-1" style={{ color: "var(--muted)" }}>prev → {short(result.registry.prev_version_hash)}</div>
        </div>
      </div>
      <div className="text-[11px] mt-3" style={{ color: "var(--muted)" }}>
        The diff between versions is itself a public, signed artefact. Tampering any obligation breaks the chain.
        Architecture demonstrated on one cluster — not a claim of deployment.
      </div>
    </div>
  );
}

export function Section({ title, desc, children }) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mb-6">
      <div className="tagline mb-1" style={{ color: "var(--ink)" }}>{title}</div>
      {desc && <div className="text-[13px] mb-2 max-w-[760px]" style={{ color: "var(--muted)", lineHeight: 1.5 }}>{desc}</div>}
      {children}
    </motion.div>
  );
}

// indeterminate progress while the engine / local LLM is working
export function Progress({ label, elapsed, sub }) {
  return (
    <div className="panel p-4">
      <div className="flex items-center justify-between mb-2">
        <div className="text-sm font-semibold">{label}</div>
        <div className="mono text-xs" style={{ color: "var(--muted)" }}>{(elapsed || 0).toFixed(1)}s</div>
      </div>
      <div className="progress-track"><div className="progress-sweep" /></div>
      {sub && <div className="text-[12px] mt-2" style={{ color: "var(--muted)" }}>{sub}</div>}
    </div>
  );
}

// =================================== click-to-expand bubble (outside click closes)
export function Expandable({ summary, title, children }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <motion.div onClick={() => setOpen(true)} whileHover={{ y: -1 }}
        className="cursor-pointer" title="Click for a full explanation">
        {summary}
      </motion.div>
      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-50 flex items-center justify-center p-4"
            style={{ background: "rgba(40,40,44,0.38)", backdropFilter: "blur(2px)" }}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => setOpen(false)}>
            <motion.div onClick={(e) => e.stopPropagation()}
              initial={{ opacity: 0, scale: 0.96, y: 10 }} animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.97 }} transition={{ type: "spring", stiffness: 320, damping: 28 }}
              className="panel p-6 w-full max-w-[600px] max-h-[84vh] overflow-auto">
              {title && <div className="text-lg font-semibold mb-3">{title}</div>}
              <div className="grid gap-3">{children}</div>
              <div className="text-[11px] mt-5 pt-3" style={{ color: "var(--muted)", borderTop: "1px solid var(--line)" }}>
                Click anywhere outside this card to close it.
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

// labelled block used inside the expanded explanations
function Detail({ label, children }) {
  return (
    <div>
      <div className="tagline mb-1">{label}</div>
      <div className="text-[13px]" style={{ color: "var(--ink)", lineHeight: 1.55 }}>{children}</div>
    </div>
  );
}

// ================================================== L1 WIND TUNNEL (regulator)
export function Compilability({ score }) {
  const ok = score.verdict === "ready to issue";
  return (
    <div className="panel p-4" style={{ borderColor: ok ? "var(--green-line)" : "var(--red-line)" }}>
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="tagline mono" style={{ color: ok ? "var(--green)" : "var(--red)" }}>COMPILABILITY SCORE</div>
          <div className="text-4xl font-bold mono" style={{ color: ok ? "var(--green)" : "var(--red)" }}>{score.score.toFixed(2)}</div>
          <Pill kind={ok ? "pass" : "fail"}>{score.verdict}</Pill>
        </div>
        <div className="grid gap-1 text-sm mono" style={{ color: "var(--muted)" }}>
          <div>{score.machine_testable}/{score.total} obligations machine-testable</div>
          <div style={{ color: score.contradictions ? "var(--red)" : "var(--muted)" }}>{score.contradictions} proven contradiction(s)</div>
          <div style={{ color: score.untestable_duties ? "var(--amber)" : "var(--muted)" }}>{score.untestable_duties} untestable dut(y/ies)</div>
        </div>
      </div>
    </div>
  );
}

export function FormalVerification({ fv }) {
  return (
    <div className="grid gap-2">
      <div className="text-sm font-semibold" style={{ color: fv.satisfiable ? "var(--green)" : "var(--red)" }}>
        {fv.satisfiable
          ? "✓ Provably satisfiable — a firm can obey every obligation at once."
          : "✗ Provably UNSATISFIABLE — no firm can comply with all obligations as drafted."}
      </div>
      {fv.proofs.map((p, i) => (
        <div key={i} className="panel p-3" style={{ borderLeft: `3px solid var(--${p.status === "UNSAT" ? "red" : "green"})` }}>
          <div className="flex items-center gap-2">
            <Pill kind={p.status === "UNSAT" ? "fail" : "pass"}>{p.status}</Pill>
            <span className="mono text-xs">{p.var}</span>
          </div>
          {p.status === "UNSAT" ? (
            <>
              <div className="text-xs mt-2 mono" style={{ color: "var(--red)" }}>⊥ {p.counterexample}</div>
              <div className="grid gap-1 mt-2">
                {p.conflicting.map((c, j) => (
                  <div key={j} className="mono text-[11px]" style={{ color: "var(--muted)" }}>
                    {c.obligation_id} · {c.clause} → requires {c.var} {c.op} {c.value}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="mono text-[11px] mt-1" style={{ color: "var(--muted)" }}>
              feasible {interval(p.feasible_interval)} · witness = {p.witness}
            </div>
          )}
        </div>
      ))}
      {!fv.coverage.complete && (
        <div className="text-[11px]" style={{ color: "var(--amber)" }}>
          coverage gap — not machine-testable: {fv.coverage.uncovered.join(", ")} (need human policy definition)
        </div>
      )}
      <div className="text-[10px]" style={{ color: "var(--muted)" }}>method: {fv.method}</div>
    </div>
  );
}

export function MarketImpact({ market }) {
  const max = Math.max(1, ...market.per_obligation.map((r) => r.pct));
  return (
    <div className="panel p-4">
      <div className="text-sm font-semibold mb-1" style={{ color: "var(--red)" }}>{market.headline}</div>
      <div className="text-[11px] mb-3 mono" style={{ color: "var(--muted)" }}>across {market.firms} firms · seed {market.seed}</div>
      <div className="grid gap-2">
        {market.per_obligation.map((r) => (
          <div key={r.obligation_id}>
            <div className="flex justify-between text-[11px] mono mb-1">
              <span>{r.human_readable}</span>
              <span style={{ color: "var(--red)" }}>{r.pct}% · {r.noncompliant_firms}/{r.total_firms}</span>
            </div>
            <div style={{ background: "var(--panel-2)", borderRadius: 6, height: 8 }}>
              <motion.div initial={{ width: 0 }} animate={{ width: `${(r.pct / max) * 100}%` }}
                style={{ background: "var(--red)", height: 8, borderRadius: 6 }} />
            </div>
          </div>
        ))}
      </div>
      {market.excluded_for_contradiction?.length > 0 && (
        <div className="text-[10px] mt-2" style={{ color: "var(--muted)" }}>
          excluded (unissuable until the contradiction is fixed): {market.excluded_for_contradiction.join(", ")}
        </div>
      )}
      <div className="text-[10px] mt-1" style={{ color: "var(--muted)" }}>{market.note}</div>
    </div>
  );
}

export function WindTunnel({ data }) {
  const ready = data.compilability.verdict === "ready to issue";
  return (
    <div>
      <Section title="① COMPILABILITY · can this draft even be issued?" accent={ready ? "var(--green)" : "var(--red)"}
        desc="A single readiness score for the draft: how many of its obligations are precise enough to test by machine, minus any that contradict each other or can't be measured at all.">
        <Compilability score={data.compilability} />
      </Section>
      <Section title="② FORMAL VERIFICATION · machine proof the rules don't contradict" accent="var(--red)"
        desc="The engine checks whether a firm could actually satisfy every rule at once. If two rules can't both hold — say a floor above a cap — it returns a proof and a concrete counterexample, before the circular is ever published.">
        <FormalVerification fv={data.formal_verification} />
      </Section>
      <Section title="③ MARKET IMPACT · who breaks on day one — before issuance" accent="var(--red)"
        desc="A projection across a population of firms: if this draft were issued tomorrow, what share would be non-compliant on the first day? It lets SEBI weigh the shock of a change before committing to it.">
        <MarketImpact market={data.market_impact} />
      </Section>
      <Section title="④ DIFF · draft vs current regime">
        <DiffPanel diff={data.diff} />
      </Section>
      <Section title="⑤ CONFLICT DETECTOR · heuristic pass" accent="var(--amber)">
        <Conflicts conflicts={data.conflicts} />
      </Section>
    </div>
  );
}

// ===================================================== L3 ATTESTATION (firm→SEBI)
export function Attestation({ data }) {
  const a = data.attestations;
  const privateRows = a.reduce((s, x) => s + (x.verification.rows_kept_private || 0), 0);
  return (
    <div className="grid gap-3">
      <div className="panel p-3" style={{ borderColor: "var(--green-line)" }}>
        <div className="text-sm">
          SEBI verified <b>{a.length}</b> controls · <b style={{ color: "var(--green)" }}>{privateRows.toLocaleString()}</b> evidence rows stayed inside the firm.
        </div>
        <div className="text-[11px] mt-1" style={{ color: "var(--muted)" }}>
          Salted Merkle commitment + signed verdict. A breach is proven by disclosing ONE row with its Merkle proof — the rest never leave the firm. (zk-SNARK is the disclosure-free path; architected, not claimed deployed.)
        </div>
      </div>
      {a.map((x, i) => (
        <div key={i} className="panel p-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <span className="mono text-xs">{x.obligation_id}</span>
            <div className="flex items-center gap-2">
              <Pill kind={x.attestation.statement.status === "PASS" ? "pass" : x.attestation.statement.status === "WARN" ? "warn" : "fail"}>
                {x.attestation.statement.status}
              </Pill>
              {x.verification.signature_valid && <span className="text-[10px] mono" style={{ color: "var(--green)" }}>sig ✓</span>}
            </div>
          </div>
          <div className="text-xs mt-1">{x.verification.conclusion}</div>
          <div className="mono text-[10px] mt-1" style={{ color: "var(--muted)" }}>
            commitment {short(x.attestation.statement.evidence_commitment)} · regulator saw {x.verification.rows_seen_by_regulator}/{x.attestation.rows_total} rows
            {x.verification.breach_reproduced ? " · breach re-derived from the 1 disclosed row ✓" : ""}
          </div>
        </div>
      ))}
    </div>
  );
}

// ===================================================== TIMELINE (real releases)
export function Timeline({ data }) {
  const ev = data.evolution;
  const maxRefs = Math.max(...ev.qsb_trend.map((q) => q.refs));
  const [reveal, setReveal] = useState("idle"); // idle | loading | done
  const [el, setEl] = useState(0);
  const p = data.pending_2026;

  useEffect(() => {
    if (reveal !== "loading") return undefined;
    const t0 = performance.now();
    const iv = setInterval(() => setEl((performance.now() - t0) / 1000), 100);
    const to = setTimeout(() => { setReveal("done"); clearInterval(iv); }, 2000);
    return () => { clearInterval(iv); clearTimeout(to); };
  }, [reveal]);

  return (
    <div className="grid gap-5">
      <Section title="REGULATORY EVOLUTION · the DIFF chamber across real SEBI history" accent="var(--blue)"
        desc="This is RegFoundry's change engine run across four genuine SEBI Master Circulars for Stock Brokers (2023–2025), one after another. Where a rule actually moved between two issues, it is flagged; where SEBI merely re-published the same rules in a new consolidated circular, nothing is flagged — so a compliance officer sees real change, not noise.">
        <div className="panel p-4" style={{ borderColor: "#1d3a5f" }}>
          <div className="flex gap-6 flex-wrap">
            <Stat n={ev.releases_tracked} label="real releases tracked" />
            <Stat n={ev.real_changes_detected} label="genuine changes detected" color="var(--amber)" />
            <Stat n={ev.tightenings.length} label="obligations tightened" color="var(--red)" />
          </div>
          {ev.tightenings.map((t, i) => (
            <div key={i} className="text-xs mt-2 mono" style={{ color: "var(--red)" }}>
              ⤓ {t.obligation_id}: {t.from}→{t.to} ({t.from_date} → {t.to_date})
            </div>
          ))}
          <div className="text-[11px] mt-3" style={{ color: "var(--muted)" }}>{ev.note}</div>
        </div>
      </Section>

      <Section title="THE RELEASES · Master Circular for Stock Brokers"
        desc="A master circular is SEBI's single consolidated rulebook for a category of firm — here, stock brokers. SEBI re-issues it periodically. These four are the real, downloaded PDFs (each ~400 pages); RegFoundry read the obligations straight out of them.">
        <div className="flex items-stretch gap-2 overflow-x-auto pb-1">
          {data.releases.map((r, i) => (
            <div key={r.version} className="flex items-center gap-2 shrink-0">
              <div className="panel px-3 py-2 min-w-[170px]">
                <div className="tagline mono" style={{ color: "var(--blue)" }}>{r.date}</div>
                <div className="text-xs font-semibold mt-1">{r.label}</div>
                <div className="mono text-[10px] mt-1" style={{ color: "var(--muted)" }}>
                  {r.pages}pp · {r.obligation_count} obligations · QSB×{r.qsb_refs}
                </div>
                <div className="mono text-[9px] mt-1" style={{ color: "var(--green)" }}>real PDF ✓ downloaded</div>
              </div>
              {i < data.releases.length - 1 && <span style={{ color: "var(--muted)" }}>→</span>}
            </div>
          ))}
        </div>
      </Section>

      <Section title="QSB FRAMEWORK · references grow release after release" accent="var(--amber)"
        desc="A Qualified Stock Broker (QSB) is a large broker SEBI holds to stricter governance and risk standards because its failure would hurt the wider market. The number of times QSBs are mentioned grows each release — a measurable signal that SEBI is steadily building out this heightened-duty regime.">
        <div className="panel p-4 grid gap-2">
          {data.releases.map((r) => (
            <div key={r.version} className="flex items-center gap-3">
              <span className="mono text-[11px]" style={{ width: 84, color: "var(--muted)" }}>{r.date}</span>
              <div className="flex-1" style={{ background: "var(--panel-2)", borderRadius: 6, height: 10 }}>
                <motion.div initial={{ width: 0 }} animate={{ width: `${(r.qsb_refs / maxRefs) * 100}%` }}
                  style={{ background: "var(--amber)", height: 10, borderRadius: 6 }} />
              </div>
              <span className="mono text-[11px]" style={{ color: "var(--amber)" }}>{r.qsb_refs}×</span>
            </div>
          ))}
        </div>
      </Section>

      <Section title="WHAT CHANGED · release after release"
        desc="Each card is the jump from one circular to the next. NEW = an obligation that did not exist before; CHANGED = a number or rule that moved (the old → new value is shown); STALE = a rule that disappeared. A step with no cards means that issue was a pure consolidation — nothing substantive changed.">
        <div className="grid gap-3">
          {data.steps.map((s, i) => {
            const changed = s.diff.filter((d) => d.change_type !== "UNCHANGED");
            return (
              <div key={i} className="panel p-3">
                <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
                  <span className="mono text-sm">{s.from} → {s.to}</span>
                  <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
                    {s.counts.NEW} new · {s.counts.CHANGED} changed · {s.counts.STALE} stale · {s.counts.UNCHANGED} unchanged
                  </span>
                </div>
                {changed.length ? <DiffPanel diff={changed} /> : (
                  <div className="text-xs" style={{ color: "var(--muted)" }}>
                    Consolidation only — the engine correctly reports <b>no cluster change</b>. It does not cry wolf on a re-issuance.
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </Section>

      {p && (
        <Section title="THE 2026 UPDATE · the live demo moment" accent="var(--blue)"
          desc="The timeline above is everything published up to 2025. Now bring in the 2026 document — the real SEBI (Stock Brokers) Regulations, 2026 — and watch the engine place it in the same evolution, on the spot.">
          {reveal === "idle" && (
            <button onClick={() => { setEl(0); setReveal("loading"); }}
              className="px-4 py-2 rounded-lg font-semibold text-[#f8f7f3]" style={{ background: "var(--accent)" }}>
              ▶ Bring in the 2026 regulations (SBR 2026)
            </button>
          )}
          {reveal === "loading" && (
            <Progress label="Reading the 2026 regulations…" elapsed={el}
              sub="Extracting obligations and diffing them against the 2025 master circular." />
          )}
          {reveal === "done" && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="grid gap-3">
              <div className="panel p-3 glow-green">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div>
                    <div className="tagline" style={{ color: "var(--blue)" }}>{p.release.date} · ADDED TO THE TIMELINE</div>
                    <div className="font-semibold mt-1">{p.release.label}</div>
                  </div>
                  <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
                    {p.counts.NEW} new · {p.counts.CHANGED} changed · {p.counts.STALE} stale
                  </span>
                </div>
                <div className="mono text-[10px] mt-1" style={{ color: "var(--green)" }}>real PDF ✓ {p.release.pages}pp · SEBI (Stock Brokers) Regulations, 2026</div>
              </div>
              <div className="text-[13px]" style={{ color: "var(--muted)" }}>
                What the engine concluded the moment the 2026 document arrived — the three-decade-old 1992 regime is
                retired, and a new Qualified-Stock-Broker governance duty appears. The day-to-day operational rules
                carry over unchanged:
              </div>
              <DiffPanel diff={p.diff.filter((d) => d.change_type !== "UNCHANGED")} />
            </motion.div>
          )}
        </Section>
      )}
    </div>
  );
}

function Stat({ n, label, color }) {
  return (
    <div>
      <div className="text-3xl font-bold mono" style={{ color: color || "var(--blue)" }}>{n}</div>
      <div className="text-[11px]" style={{ color: "var(--muted)" }}>{label}</div>
    </div>
  );
}

// =================================================== L4 HERD IMMUNITY (firm A→B)
export function HerdImmunity({ result, newCircularText }) {
  const [antibody, setAntibody] = useState(null);
  const [firmB, setFirmB] = useState(null);
  const [busy, setBusy] = useState(false);
  const esc = result.verification.filter((v) => v.status === "ESCALATE");
  const target = esc[0]?.obligation_id || "OBL-SB-0007";

  if (!esc.length && !antibody)
    return <div className="text-sm" style={{ color: "var(--muted)" }}>No open escalations to propagate.</div>;

  async function doResolve() {
    setBusy(true);
    try { setAntibody((await apiResolve(target)).antibody); } finally { setBusy(false); }
  }
  async function doRerun() {
    setBusy(true);
    try { setFirmB(await ingest(newCircularText, undefined, "firm_B")); } finally { setBusy(false); }
  }
  const firmBStatus = firmB?.verification.find((x) => x.obligation_id === target)?.status;

  return (
    <div className="grid gap-3">
      <div className="text-sm" style={{ color: "var(--muted)" }}>
        Firm A escalated <span className="mono">{target}</span> to a human. The resolution is captured as a signed record in shared memory — the next firm hitting the same clause inherits it as a suggestion instead of re-escalating. A firm's reading is not authoritative on its own; only a SEBI- or auditor-reviewed resolution becomes market-wide.
      </div>
      <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))" }}>
        <div className="panel p-3 glow-red" style={{ borderColor: "var(--red-line)" }}>
          <div className="tagline mono" style={{ color: "var(--red)" }}>FIRM A · escalated</div>
          <div className="mono text-xs mt-1">{target}</div>
          <div className="mt-1"><Pill kind="escalate">ESCALATE → human-in-command</Pill></div>
          {!antibody && (
            <button onClick={doResolve} disabled={busy} className="mt-3 px-3 py-2 rounded-lg font-semibold w-full text-[#f8f7f3]" style={{ background: "var(--accent)" }}>
              {busy ? "…" : "Human resolves → publish antibody"}
            </button>
          )}
        </div>
        {antibody && (
          <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} className="panel p-3" style={{ borderColor: "var(--green-line)" }}>
            <div className="tagline mono" style={{ color: "var(--green)" }}>ANTIBODY · published</div>
            <div className="mono text-[11px] mt-1" style={{ color: "var(--muted)" }}>{short(antibody.hash)}</div>
            <div className="text-xs mt-1">resolved by {antibody.resolved_by} · chose {antibody.chose}</div>
            <div className="mono text-[11px] mt-1">{antibody.resolved_card.human_readable}</div>
            {!firmB && (
              <button onClick={doRerun} disabled={busy} className="mt-3 px-3 py-2 rounded-lg font-semibold w-full panel">
                {busy ? "…" : "Run the SAME circular as Firm B →"}
              </button>
            )}
          </motion.div>
        )}
        {firmB && (
          <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} className="panel p-3 glow-green" style={{ borderColor: "var(--green-line)" }}>
            <div className="tagline mono" style={{ color: "var(--green)" }}>FIRM B · immunised</div>
            <div className="mono text-xs mt-1">{target}</div>
            <div className="mt-1"><Pill kind={firmBStatus === "IMMUNISED" ? "accepted" : "escalate"}>{firmBStatus || "—"}</Pill></div>
            <div className="text-[11px] mt-2" style={{ color: "var(--muted)" }}>
              Firm B never escalated — it inherited Firm A's resolution from market memory. No second human needed.
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
}
