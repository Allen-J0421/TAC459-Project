import { Check, CircleAlert, CircleCheck, Lightbulb, Minus, TriangleAlert, X } from "lucide-react";
import type { CaseView } from "../lib/types";
import { ScoreRing } from "./ui";

const Mark = ({ ok }: { ok: boolean | null }) =>
  ok === null ? <Minus size={14} className="muted" aria-label="n/a" /> : ok ? <span className="mark ok" aria-label="match"><Check size={12} strokeWidth={3} /></span> : <span className="mark bad" aria-label="different"><X size={12} strokeWidth={3} /></span>;

export default function FeedbackCard({ c }: { c: CaseView }) {
  const a = c.attempt!;
  const d = c.decision!;
  const fb = a.feedback;
  const ref = a.verdict.vs_expert ?? a.verdict.vs_ai;
  const expert = c.expert_label;

  return (
    <section className="card feedback" aria-labelledby="fb-h">
      <header className="card-head">
        <div>
          <small className="eyebrow">Coaching</small>
          <h2 id="fb-h">Your feedback</h2>
          <p className="assessment">{fb.assessment}</p>
        </div>
        <div className="scores">
          <ScoreRing value={ref.points} label={a.verdict.vs_expert ? "Verdict vs expert" : "Verdict vs RefAI"} />
          <ScoreRing value={fb.score} label="Rationale" />
        </div>
      </header>

      <div className="table-wrap">
        <table className="compare">
          <thead>
            <tr><th></th><th>You</th><th>RefAI</th>{expert && <th>Expert</th>}</tr>
          </thead>
          <tbody>
            <tr>
              <th>Ruling</th>
              <td>{a.answer.severity}</td>
              <td><span className="cell">{d.severity} <Mark ok={a.verdict.vs_ai.severity_match} /></span></td>
              {expert && <td><span className="cell">{expert.severity} <Mark ok={a.verdict.vs_expert!.severity_match} /></span></td>}
            </tr>
            <tr>
              <th>Action</th>
              <td>{a.answer.action_type}</td>
              <td><span className="cell">{d.action_type} <Mark ok={a.verdict.vs_ai.action_match} /></span></td>
              {expert && <td><span className="cell">{expert.action_type} <Mark ok={a.verdict.vs_expert!.action_match} /></span></td>}
            </tr>
            <tr>
              <th>Restart</th>
              <td>{a.answer.restart === "Unknown" ? <span className="muted">Not sure</span> : a.answer.restart}</td>
              <td>{d.restart}</td>
              {expert && <td className="muted">—</td>}
            </tr>
          </tbody>
        </table>
      </div>

      <div className="fb-grid">
        {fb.strengths.length > 0 && (
          <div className="fb-col ok">
            <h3><CircleCheck size={16} aria-hidden /> What you got right</h3>
            <ul>{fb.strengths.map((s) => <li key={s}>{s}</li>)}</ul>
          </div>
        )}
        {fb.gaps.length > 0 && (
          <div className="fb-col warn">
            <h3><CircleAlert size={16} aria-hidden /> What you missed</h3>
            <ul>{fb.gaps.map((s) => <li key={s}>{s}</li>)}</ul>
          </div>
        )}
        {fb.misconceptions.length > 0 && (
          <div className="fb-col bad">
            <h3><TriangleAlert size={16} aria-hidden /> Rule misreadings</h3>
            <ul>{fb.misconceptions.map((s) => <li key={s}>{s}</li>)}</ul>
          </div>
        )}
      </div>
      <div className="tip">
        <Lightbulb size={18} aria-hidden />
        <div>
          <strong>Coach's tip</strong>
          <p>{fb.personalized_tip}</p>
          {fb.rule_refs.length > 0 && <p className="muted small">Re-read: {fb.rule_refs.join(", ")}</p>}
        </div>
      </div>
      <details className="rationale">
        <summary>Your rationale</summary>
        <p>{a.rationale}</p>
      </details>
    </section>
  );
}
