import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { getAttestations, getBaseline, getLlmStatus, getTimeline, ingest, windTunnel } from "./api";
import { extractText } from "./pdfparse";
import {
  Attestation, AuditSpine, BaselineBar, Conflicts, DiffPanel, DropZone, HerdImmunity, IntegrationPanel,
  Ledger, NewlyBroke, ParseStream, Pipeline, Progress, Registry, Section, Timeline, Verification, WindTunnel,
} from "./components";

const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const BUNDLED = "/corpus/master_circular_2025-06-17.pdf";

export default function App() {
  const [mode, setMode] = useState("firm"); // firm | regulator
  const [phase, setPhase] = useState("loading"); // loading|ready|parsing|running|done|error
  const [baseline, setBaseline] = useState(null);
  const [result, setResult] = useState(null);
  const [stage, setStage] = useState(-1);
  const [parsed, setParsed] = useState("");
  const [fileName, setFileName] = useState("");
  const [error, setError] = useState(null);
  const [attest, setAttest] = useState(null);
  const [wt, setWt] = useState(null);
  const [wtBusy, setWtBusy] = useState(false);
  const [tl, setTl] = useState(null);
  const [llm, setLlm] = useState(null);
  const [t0, setT0] = useState(0);
  const [now, setNow] = useState(0);

  useEffect(() => {
    getBaseline().then((b) => { setBaseline(b); setPhase("ready"); })
      .catch((e) => { setError(String(e)); setPhase("error"); });
    getLlmStatus().then(setLlm).catch(() => {});
  }, []);

  useEffect(() => {
    if (phase !== "parsing" && phase !== "running") return undefined;
    const iv = setInterval(() => setNow(performance.now()), 200);
    return () => clearInterval(iv);
  }, [phase]);

  useEffect(() => {
    if (phase === "done" && !attest) getAttestations().then(setAttest).catch(() => {});
  }, [phase, attest]);

  useEffect(() => {
    if (mode === "timeline" && !tl) getTimeline().then(setTl).catch((e) => setError(String(e)));
  }, [mode, tl]);

  async function run(file) {
    setError(null); setResult(null); setStage(-1); setParsed(""); setAttest(null);
    setT0(performance.now()); setNow(performance.now());
    setPhase("parsing");
    try {
      const text = await extractText(file || BUNDLED);
      setParsed(text);
      setFileName(file?.name || "master_circular_2025-06-17.pdf");
      setPhase("running");
      const pending = ingest(text);
      for (let i = 0; i < 6; i++) { setStage(i); await delay(660); }
      const res = await pending;
      setResult(res); setStage(5); setPhase("done");
    } catch (e) {
      setError(String(e)); setPhase("ready");
    }
  }

  async function runWindTunnel() {
    setWtBusy(true); setError(null);
    try { setWt(await windTunnel()); } catch (e) { setError(String(e)); } finally { setWtBusy(false); }
  }

  function reset() { setPhase("ready"); setResult(null); setStage(-1); setParsed(""); setAttest(null); }

  if (phase === "loading") return <Center>Connecting to the RegFoundry engine…</Center>;
  if (phase === "error") return <Center>Backend not reachable. Start it: <code className="mono">uvicorn app.main:app --port 8000</code><br /><span className="text-xs">{error}</span></Center>;

  const busy = phase === "parsing" || phase === "running";
  const elapsed = busy ? Math.max(0, (now - t0) / 1000) : 0;
  const llmLive = llm?.mode === "local-llm";
  const stages = llmLive
    ? ["Reading the PDF in your browser…", "Agent A (qwen2.5) extracting the obligations…", "Agent B (llama3.1) re-deriving them independently…", "Cross-checking the two extractions…", "Compiling checks · proving against your evidence…"]
    : ["Reading the PDF…", "Extracting obligations…", "Compiling checks…", "Proving against the evidence…", "Diffing against the current rules…"];
  const stageMsg = phase === "parsing" ? stages[0] : stages[Math.min(stages.length - 1, 1 + Math.floor(elapsed / (llmLive ? 6 : 1)))];

  return (
    <div className="min-h-full max-w-[1180px] mx-auto px-5 py-6">
      <header className="flex items-center justify-between mb-5 flex-wrap gap-3">
        <div>
          <div className="tagline" style={{ color: "var(--muted)" }}>SEBI TechSprint · PS2 · Agentic Compliance</div>
          <h1 className="text-2xl font-bold tracking-tight">RegFoundry <span style={{ color: "var(--muted)" }} className="text-base font-normal">· the regulation compiler</span></h1>
        </div>
        <div className="flex items-center gap-2">
          {llm && <LlmBadge llm={llm} />}
          <ModeToggle mode={mode} setMode={setMode} />
          {mode === "firm" && phase === "done" && (
            <button onClick={reset} className="panel px-3 py-2 text-sm">↺ Run again</button>
          )}
        </div>
      </header>

      {/* ============================================== INTEGRATE MODE · chamber 0 */}
      {mode === "integrate" && <IntegrationPanel onContinue={() => setMode("firm")} />}

      {/* ============================================ REGULATOR MODE · wind tunnel */}
      {mode === "regulator" && (
        <div className="grid gap-4">
          <div className="panel p-4">
            <div className="tagline" style={{ color: "var(--ink)" }}>Regulator · pre-issuance wind tunnel</div>
            <div className="text-lg font-semibold mt-1">Test a draft circular before the market ever sees it.</div>
            <div className="text-sm" style={{ color: "var(--muted)" }}>
              Compile the draft into obligations, <b>prove</b> the rules don't contradict, and project market impact across the population —
              the regulator becomes a <i>user</i>, not just an issuer. This is the arrow that no compliance tool reverses.
            </div>
            <button onClick={runWindTunnel} disabled={wtBusy}
              className="mt-3 px-4 py-2 rounded-lg font-semibold text-[#f8f7f3]" style={{ background: "var(--accent)" }}>
              {wtBusy ? "Running…" : "▶ Run wind tunnel on the draft circular"}
            </button>
            {error && <div className="text-sm mt-2" style={{ color: "var(--red)" }}>{error}</div>}
          </div>
          <AnimatePresence>
            {wt && <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}><WindTunnel data={wt} /></motion.div>}
          </AnimatePresence>
        </div>
      )}

      {/* ============================================= TIMELINE MODE · evolution */}
      {mode === "timeline" && (
        <div className="grid gap-4">
          <div className="panel p-4">
            <div className="tagline" style={{ color: "var(--ink)" }}>Evolution · real SEBI releases, 2023 → 2025</div>
            <div className="text-lg font-semibold mt-1">What changed, release after release — on the actual downloaded circulars.</div>
            <div className="text-sm" style={{ color: "var(--muted)" }}>
              Four real Master Circulars for Stock Brokers, diffed in sequence. Genuine tightenings surface;
              consolidation-only re-issuances correctly show no change. This is dynamic regulatory translation on real history.
            </div>
            {error && <div className="text-sm mt-2" style={{ color: "var(--red)" }}>{error}</div>}
          </div>
          {tl ? <Timeline data={tl} /> : <div className="text-sm" style={{ color: "var(--muted)" }}>loading real release history…</div>}
        </div>
      )}

      {/* ================================================= FIRM MODE · live engine */}
      {mode === "firm" && (
        <>
          {(busy || phase === "done") && (
            <div className="panel p-3 mb-4">
              <div className="tagline mb-2" style={{ color: "var(--muted)" }}>The engine · under the hood</div>
              <Pipeline active={stage} baseline={baseline} result={result} />
            </div>
          )}

          {phase === "ready" && (
            <div className="grid gap-4">
              <BaselineBar baseline={baseline} />
              <DropZone onFile={run} onBundled={() => run(null)} busy={busy} fileName={fileName} />
              {error && <div className="text-sm" style={{ color: "var(--red)" }}>{error}</div>}
            </div>
          )}

          {(phase === "parsing" || phase === "running") && (
            <div className="grid gap-4">
              <BaselineBar baseline={baseline} />
              <Progress
                label={llmLive ? "Two local models are reading the circular…" : "Running the compliance engine…"}
                elapsed={elapsed} sub={stageMsg} />
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                <ParseStream text={parsed || "reading PDF…"} />
              </motion.div>
            </div>
          )}

          <AnimatePresence>
            {phase === "done" && result && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                <Section title="What the new circular just broke" accent="var(--red)"
                  desc="A tighter circular just arrived. Controls that were passing under the old rules fail under the new ones — these are exactly those, and the rule change that caused each.">
                  <NewlyBroke result={result} />
                </Section>
                <Section title="DIFF · old vs new regulation"
                  desc="A plain comparison of the two circulars: what is NEW, what CHANGED (with the old → new value shown), and what went STALE (dropped). Each carries the action a compliance officer must take.">
                  <DiffPanel diff={result.diff} />
                </Section>
                <Section title="PROVE · live compliance ledger (same evidence, new rules)"
                  desc="Each obligation is run against the firm's actual records. Green means the evidence satisfies the rule; red highlights the offending rows with the exact arithmetic that failed (e.g. 2 working days ≤ 1 ✗).">
                  <Ledger ledger={result.ledger} />
                </Section>
                <Section title="ATTESTATION · prove it to SEBI without exposing the books" accent="var(--green)"
                  desc="The firm proves each result to SEBI with a cryptographic receipt the regulator can verify — while the underlying ledger rows never leave the firm. A breach is proven by revealing just one row; everything else stays private.">
                  {attest ? <Attestation data={attest} /> : <div className="text-sm" style={{ color: "var(--muted)" }}>building attestations…</div>}
                </Section>
                <Section title="TRUST · adversarial A/B verification" accent="var(--red)"
                  desc="Two independent models read the same clause separately. The engine compares them field by field; where they disagree, that single item goes to a human to settle, and everything they agree on is auto-accepted — so people spend time only on genuine doubt.">
                  <Verification verification={result.verification} />
                </Section>
                <Section title="INTERPRETATION MEMORY · one firm's resolution carries to the next" accent="var(--green)"
                  desc="When a human settles a disputed interpretation, it is captured as a signed record. The next firm hitting the same clause inherits it as a suggestion rather than re-escalating from scratch. Only a SEBI- or auditor-reviewed resolution would become authoritative market-wide — a firm's reading is not law.">
                  <HerdImmunity result={result} newCircularText={baseline.new_circular_text} />
                </Section>
                <Section title="CONFLICT DETECTOR · red-teaming the regulation" accent="var(--amber)"
                  desc="The engine reads the regulation against itself — flagging rules that contradict each other and duties too vague to actually test, the kind of thing senior compliance counsel is paid to catch.">
                  <Conflicts conflicts={result.conflicts} />
                </Section>
                <Section title="PUBLIC OBLIGATION REGISTRY · compile once, at the source"
                  desc="If SEBI compiled each circular once, at the source, every firm would consume the same authoritative machine-readable rules instead of re-interpreting the PDF alone. This is that shared, versioned, tamper-evident record.">
                  <Registry baseline={baseline} result={result} />
                </Section>
                <Section title="IMMUTABLE AUDIT SPINE · regulator-grade provenance"
                  desc="Every step the engine takes is hashed and chained to the one before it. An auditor can later prove exactly what was decided, when, and from which clause — and tampering with any record breaks the chain.">
                  <AuditSpine audit={result.audit} />
                </Section>
              </motion.div>
            )}
          </AnimatePresence>
        </>
      )}
    </div>
  );
}

function ModeToggle({ mode, setMode }) {
  const tabs = [["integrate", "Integrate"], ["firm", "Firm"], ["regulator", "Regulator"], ["timeline", "Evolution"]];
  return (
    <div className="panel flex p-1 text-sm">
      {tabs.map(([key, label]) => (
        <button key={key} onClick={() => setMode(key)}
          className="px-3 py-1.5 rounded-lg font-semibold transition-colors"
          style={mode === key ? { background: "var(--accent)", color: "var(--on-accent)" } : { color: "var(--muted)" }}>
          {label}
        </button>
      ))}
    </div>
  );
}

function LlmBadge({ llm }) {
  const live = llm.mode === "local-llm";
  return (
    <div className="panel px-2.5 py-1.5 text-[11px] mono" title={live ? "Agent A/B = two independent local models" : "Ollama not running — deterministic extractor"}>
      <span style={{ color: live ? "var(--green)" : "var(--muted)" }}>●</span>{" "}
      <span style={{ color: "var(--muted)" }}>ingest:</span>{" "}
      {live ? (
        <span style={{ color: "var(--ink)" }}>{llm.model_a.split(":")[0]} ⇄ {llm.model_b.split(":")[0]} <span style={{ color: "var(--green)" }}>local</span></span>
      ) : (
        <span style={{ color: "var(--muted)" }}>deterministic</span>
      )}
    </div>
  );
}

function Center({ children }) {
  return (
    <div className="min-h-full flex items-center justify-center text-center px-6">
      <div className="text-[var(--muted)]">{children}</div>
    </div>
  );
}
