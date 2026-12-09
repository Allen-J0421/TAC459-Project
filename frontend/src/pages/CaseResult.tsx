import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ChevronLeft, CircleCheck, CircleX, Cpu, EyeOff, Play, RotateCcw, SearchCheck } from "lucide-react";
import ClipPlayer, { type ClipHandle } from "../components/ClipPlayer";
import DecisionReport, { CallBanner, VerdictCard } from "../components/DecisionReport";
import FeedbackCard from "../components/FeedbackCard";
import PipelineStepper from "../components/PipelineStepper";
import ReasoningGraph from "../components/ReasoningGraph";
import TrainingForm from "../components/TrainingForm";
import { api } from "../lib/api";
import { fmtTime, fmtWhen, useProfile } from "../lib/profile";
import { useSuit } from "../lib/theme";
import type { ActionType, CaseView, Restart, Severity } from "../lib/types";

const ACTIONS = [
  { key: "accept", label: "Accept", Icon: CircleCheck, cls: "ok" },
  { key: "more_review", label: "More review", Icon: SearchCheck, cls: "neutral" },
  { key: "reject", label: "Reject", Icon: CircleX, cls: "bad" },
] as const;

export default function CaseResult() {
  const { id = "" } = useParams();
  const { profile } = useProfile();
  const [c, setC] = useState<CaseView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const clipRef = useRef<ClipHandle>(null);

  const load = useCallback(() => {
    api.getCase(id, profile?.id).then(setC).catch((e: Error) => setError(e.message));
  }, [id, profile?.id]);

  useEffect(load, [load]);
  useEffect(() => {
    if (!c || c.status === "done" || c.status === "error") return;
    const t = setTimeout(load, 1500);
    return () => clearTimeout(t);
  }, [c, load]);

  const overlay = useMemo(
    () =>
      c?.attempt
        ? { addressed: new Set(c.attempt.feedback.addressed_node_ids), missed: new Set(c.attempt.feedback.missed_node_ids) }
        : null,
    [c?.attempt],
  );
  useSuit(c?.mode === "training" ? "tactics" : null);

  if (error && !c) return <div className="page"><p className="error">{error}</p></div>;
  if (!c) return <div className="page"><div className="skeleton" style={{ height: 420 }} /></div>;

  const seek = (t: number, view: number | null) => clipRef.current?.seek(t, view);
  const hidden = c.mode === "training" && !c.revealed;
  const revealed = !!(c.status === "done" && !hidden && c.decision && c.graph);
  const training = c.mode === "training";

  const submit = async (v: { severity: Severity; action_type: ActionType; restart: Restart; rationale: string }) => {
    if (!profile) return;
    setBusy(true);
    setError(null);
    try {
      setC(await api.submitAttempt(c.id, { ...v, profile_id: profile.id }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const act = async (action: "accept" | "more_review" | "reject") => {
    try {
      const r = await api.setAction(c.id, action, profile?.id);
      setC({ ...c, referee_action: r.referee_action as CaseView["referee_action"] });
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const retry = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.retry(c.id, profile?.id);
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  // ---- cells ----
  const clip = <ClipPlayer ref={clipRef} caseId={c.id} views={c.views} overlay={revealed ? <CallBanner c={c} /> : null} />;
  const description = c.description ? <blockquote className="desc">{c.description}</blockquote> : null;

  const side = revealed ? (
    <>
      <VerdictCard c={c} />
      {c.mode === "review" && (
        <section className="card call" aria-labelledby="call-h">
          <div className="card-head">
            <h2 id="call-h">Your call</h2>
            <small className="muted">RefAI recommends — the referee decides.</small>
          </div>
          <div className="actions">
            {ACTIONS.map(({ key, label, Icon, cls }) => {
              const on = c.referee_action === key;
              return (
                <button key={key} className={`act ${cls} ${on ? "on" : ""}`} aria-pressed={on} onClick={() => act(key)}>
                  <Icon size={18} aria-hidden />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        </section>
      )}
    </>
  ) : c.status === "done" && hidden ? (
    <section className="card cue">
      <span className="cue-ico"><EyeOff size={20} aria-hidden /></span>
      <h2>Your turn</h2>
      <p className="muted">RefAI has analysed this clip and its decision is hidden. Watch the play, then make your call.</p>
      {c.incident_timestamp_s != null && (
        <button className="btn" onClick={() => seek(Math.max(0, c.incident_timestamp_s! - 2), 0)}>
          <Play size={16} aria-hidden /> Jump to {fmtTime(Math.max(0, c.incident_timestamp_s - 2))}, just before the incident
        </button>
      )}
    </section>
  ) : (
    <section className="card">
      <div className="card-head">
        <h2>{c.status === "error" ? "Analysis failed" : "Analysing…"}</h2>
      </div>
      <PipelineStepper stage={c.stage} status={c.status} />
      {c.status === "error" && (
        <div className="error-box">
          <p>{c.error}</p>
          <button className="btn small" disabled={busy} onClick={() => void retry()}>
            <RotateCcw size={14} aria-hidden /> {busy ? "Retrying…" : "Retry"}
          </button>
        </div>
      )}
    </section>
  );

  const usage = c.usage && c.usage.length > 0 && (
    <details className="usage">
      <summary><Cpu size={14} aria-hidden /> Model usage · {c.usage[0].model}</summary>
      <table>
        <thead><tr><th>Call</th><th>Prompt</th><th>Output</th><th>Thinking</th><th>Latency</th></tr></thead>
        <tbody>
          {c.usage.map((u, i) => (
            <tr key={i}>
              <td className="cap">{u.call}</td>
              <td>{u.prompt_tokens ?? "–"}</td>
              <td>{u.output_tokens ?? "–"}</td>
              <td>{u.thinking_tokens ?? "–"}</td>
              <td>{u.latency_s}s</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );

  const trainingForm = c.status === "done" && hidden && (
    profile ? (
      <TrainingForm busy={busy} onSubmit={submit} />
    ) : (
      <p className="note">Set your trainee name on the <Link to="/training">Training</Link> page first.</p>
    )
  );

  const graph = revealed ? (
    <ReasoningGraph graph={c.graph!} overlay={overlay} ruleSnippets={c.rule_snippets} onSeek={seek} views={c.views} />
  ) : null;

  const header = (
    <>
      <Link to={training ? "/training" : "/history"} className="back"><ChevronLeft size={16} aria-hidden />{training ? "Training" : "Case history"}</Link>
      <header className="page-head compact">
        <div>
          <h1>{c.sample_title || (training ? "Training clip" : "Incident review")}</h1>
          <p className="meta">
            <span className={`badge ${training ? "violet" : "blue"}`}>{training ? "Training" : "Review"}</span>
            <span>{fmtWhen(c.created_at)}</span>
            {c.views > 1 && <span>{c.views} camera views</span>}
          </p>
        </div>
      </header>
      {error && <p className="error">{error}</p>}
    </>
  );

  return (
    <div className="page">
      {header}
      <div className="case-top">
        <div className="clip-col">
          {clip}
          {description}
        </div>
        <div className="side-col">{side}</div>
      </div>
      {trainingForm}
      {revealed && (
        <>
          {c.attempt && <FeedbackCard c={c} />}
          <DecisionReport c={c} />
          {graph}
          {usage}
        </>
      )}
    </div>
  );
}
