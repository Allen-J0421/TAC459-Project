import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Film, LoaderCircle } from "lucide-react";
import { api } from "../lib/api";
import { createRequestId } from "../lib/requestId";
import type { SampleCatalog } from "../lib/types";

export default function SampleLibrary({ mode, profileId }: { mode: "review" | "training"; profileId?: string | null }) {
  const [catalog, setCatalog] = useState<SampleCatalog | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = useRef(false);
  const requestId = useRef<string | null>(null);
  const navigate = useNavigate();

  const load = async () => {
    setError(null);
    try { setCatalog(await api.samples()); }
    catch (e) { setError((e as Error).message); }
  };
  useEffect(() => { void load(); }, []);
  const sample = catalog?.samples.find((s) => s.id === selected);
  const choose = (id: string) => {
    if (pending.current) return;
    setSelected(id); setView(0); setError(null); requestId.current = null;
  };
  const start = async () => {
    if (!sample?.available || !profileId || pending.current) return;
    pending.current = true;
    setBusy(true); setError(null);
    try {
      // Reuse after a network failure: the server's per-user key prevents a second run.
      requestId.current ||= createRequestId();
      const result = await api.startSample(sample.id, mode, profileId, requestId.current);
      navigate(`/case/${result.id}`);
    } catch (e) {
      setError((e as Error).message); setBusy(false); pending.current = false;
    }
  };

  return (
    <div className="card sample-library">
      <div className="card-head"><h2>Try a sample incident</h2></div>
      <p className="muted small">No upload needed. Preview the angles, then start your own {mode === "training" ? "training attempt" : "review"}. Each run belongs to you.</p>
      {!catalog && !error && <p role="status">Loading sample cases…</p>}
      {catalog && !catalog.samples.length && <p>No sample cases are available yet.</p>}
      <div className="sample-options" role="group" aria-label="Sample cases">
        {catalog?.samples.map((s) => (
          <button key={s.id} type="button" className={`sample-option ${selected === s.id ? "on" : ""}`} aria-pressed={selected === s.id} disabled={busy} onClick={() => choose(s.id)}>
            <Film size={18} aria-hidden /><span><strong>{s.title}</strong><small>{s.views} camera views{s.available ? " · Ready to try" : " · Unavailable"}</small></span>
          </button>
        ))}
      </div>
      {sample && (
        <section className="sample-preview" aria-label={`Preview ${sample.title}`}>
          <h3>{sample.title}</h3>
          <p className="small muted">{sample.description}</p>
          {sample.available ? <>
            <video key={`${sample.id}:${view}`} src={api.sampleVideoUrl(sample.id, view)} controls playsInline preload="metadata" aria-label={`Sample preview view ${view + 1}`} />
            <div className="seg sample-views" role="group" aria-label="Preview camera view">
              {Array.from({ length: sample.views }, (_, i) => <button type="button" key={i} disabled={busy} aria-pressed={view === i} className={view === i ? "on" : ""} onClick={() => setView(i)}>View {i + 1}</button>)}
            </div>
            <p className="small muted">All {sample.views} views will be analysed together. Previewing does not start AI analysis.</p>
          </> : <p className="error" role="alert">{sample.unavailable_reason}</p>}
          {mode === "training" && <p className="note">Make your own call first. RefAI's decision stays hidden until you submit your answer.</p>}
          <button type="button" className="btn primary full lg" disabled={!sample.available || !profileId || busy} onClick={() => void start()}>
            {busy ? <><LoaderCircle size={18} className="spin" aria-hidden /> Starting…</> : <>{mode === "training" ? "Start training with this case" : "Analyze this sample"}<ArrowRight size={18} aria-hidden /></>}
          </button>
          {!profileId && <p className="note">Sign in or continue as a guest to start your own run.</p>}
        </section>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {!catalog && error && <button type="button" className="btn" onClick={() => void load()}>Retry sample library</button>}
      {catalog && <details className="sample-credit"><summary>Sample source</summary><p className="small muted">{catalog.citation}</p><a href={catalog.source} target="_blank" rel="noreferrer">Official VARS interface samples</a></details>}
    </div>
  );
}
