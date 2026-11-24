import { Link } from "react-router-dom";
import { BookOpen, CircleCheck, ShieldCheck, TriangleAlert } from "lucide-react";
import { cleanSnippet } from "../lib/profile";
import type { CaseView } from "../lib/types";
import { ConfidenceMeter, SeverityIcon, severityTone } from "./ui";

const LOCATION: Record<string, string> = {
  inside_penalty_area: "Inside penalty area",
  outside_penalty_area: "Outside penalty area",
  unclear: "Location unclear",
};

/** Broadcast-style "lower third" laid over the clip. Decorative: the VerdictCard carries the same facts. */
export function CallBanner({ c }: { c: CaseView }) {
  const d = c.decision!;
  return (
    <div className="call-banner" aria-hidden>
      <span className="cb-k">RefAI call</span>
      <span className="cb-v"><SeverityIcon severity={d.severity} size={20} />{d.severity}</span>
      <span className="cb-m">{d.action_type} · {d.restart} · {Math.round(d.confidence * 100)}%</span>
    </div>
  );
}

/** Headline recommendation shown beside the clip. */
export function VerdictCard({ c }: { c: CaseView }) {
  const d = c.decision!;
  const p = c.perception;
  const review = d.review_recommended || d.severity === "Inconclusive";
  return (
    <section className={`card verdict tone-${severityTone(d.severity)}`} aria-labelledby="verdict-h">
      <div className="verdict-top">
        <small id="verdict-h" className="eyebrow">RefAI recommendation</small>
        {review ? (
          <span className="badge warn"><TriangleAlert size={12} aria-hidden /> Review recommended</span>
        ) : (
          <span className="badge ok"><ShieldCheck size={12} aria-hidden /> High agreement</span>
        )}
      </div>
      <div className="verdict-main">
        <span className="verdict-ico"><SeverityIcon severity={d.severity} size={22} /></span>
        <div className="verdict-title">{d.severity}</div>
      </div>
      <dl className="facts">
        <div><dt>Action</dt><dd>{d.action_type}</dd></div>
        <div><dt>Restart</dt><dd>{d.restart}</dd></div>
        {p && <div><dt>Location</dt><dd>{LOCATION[p.location]}</dd></div>}
        {p && <div><dt>Footage</dt><dd className="cap">{p.footage_quality}</dd></div>}
      </dl>
      <ConfidenceMeter value={d.confidence} />
    </section>
  );
}

/** Explanation, key factors and cited Law text. */
export default function DecisionReport({ c }: { c: CaseView }) {
  const d = c.decision!;
  const p = c.perception;
  const snippets = c.rule_snippets ?? {};
  return (
    <section className="card report" aria-labelledby="report-h">
      <header className="card-head">
        <h2 id="report-h">Decision report</h2>
      </header>
      <div className="report-grid">
        <div>
          <h3>Explanation</h3>
          <p className="prose">{d.explanation}</p>
          <h3>Key factors</h3>
          <ul className="checks">
            {d.key_factors.map((k) => (
              <li key={k}><CircleCheck size={16} aria-hidden /><span>{k}</span></li>
            ))}
          </ul>
          {p?.limitations && <p className="limits"><strong>Footage limits:</strong> {p.limitations}</p>}
        </div>
        <div>
          <h3>Relevant Laws</h3>
          {d.cited_rules.length === 0 && <p className="muted">No verifiable rule citation.</p>}
          <ul className="rules">
            {d.cited_rules.map((rid) => {
              const s = snippets[rid];
              const law = rid.split(".")[0];
              const text = s?.text ? cleanSnippet(s.text) : null;
              return (
                <li key={rid}>
                  <Link to={`/rules?law=${law}#${rid}`} className="rule-link">
                    <span className="chip">{rid}</span>
                    <span>{s?.title?.replace(/^(L[\d.]+|Law \d+\s*[–-])\s*/, "") ?? rid}</span>
                    <BookOpen size={14} aria-hidden />
                  </Link>
                  {text ? <p>{text.length > 220 ? `${text.slice(0, 220)}…` : text}</p> : (
                    <p className="muted small">Rule text not loaded — citation unverified.</p>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
      {!c.rules_grounded && (
        <p className="note">Rules were not loaded for this analysis, so citations come from the model's general knowledge and are unverified.</p>
      )}
    </section>
  );
}
