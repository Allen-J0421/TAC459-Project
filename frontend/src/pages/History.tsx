import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, CircleCheck, CircleX, EyeOff, Inbox, LoaderCircle, SearchCheck, TriangleAlert } from "lucide-react";
import { EmptyState, PageHeader, SeverityTag } from "../components/ui";
import { api } from "../lib/api";
import { fmtWhen, useProfile } from "../lib/profile";
import type { CaseView } from "../lib/types";

const ACTION = {
  accept: { label: "Accepted", Icon: CircleCheck, cls: "ok" },
  more_review: { label: "More review", Icon: SearchCheck, cls: "gray" },
  reject: { label: "Rejected", Icon: CircleX, cls: "bad" },
} as const;

const FILTERS = [
  { key: "all", label: "All" },
  { key: "review", label: "Review" },
  { key: "training", label: "Training" },
] as const;

function Status({ c }: { c: CaseView }) {
  if (c.decision) return <SeverityTag severity={c.decision.severity} size="sm" />;
  if (c.status === "error") return <span className="badge bad"><TriangleAlert size={12} aria-hidden /> Analysis failed</span>;
  if (c.mode === "training" && c.status === "done") return <span className="badge blue"><EyeOff size={12} aria-hidden /> Hidden until you answer</span>;
  return <span className="badge gray"><LoaderCircle size={12} className="spin" aria-hidden /> Analysing</span>;
}

export default function History() {
  const { profile } = useProfile();
  const [cases, setCases] = useState<CaseView[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["key"]>("all");

  useEffect(() => {
    api.listCases({ profileId: profile?.id }).then(setCases).catch((e: Error) => setError(e.message));
  }, [profile?.id]);

  const shown = cases?.filter((c) => filter === "all" || c.mode === filter) ?? null;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Case history"
        title="Your case history"
        sub="Your reviews and training incidents, all in one place."
        actions={
          <div className="seg" role="tablist" aria-label="Filter cases">
            {FILTERS.map((f) => (
              <button key={f.key} role="tab" aria-selected={filter === f.key} className={filter === f.key ? "on" : ""} onClick={() => setFilter(f.key)}>
                {f.label}
                {cases && <span className="count">{f.key === "all" ? cases.length : cases.filter((c) => c.mode === f.key).length}</span>}
              </button>
            ))}
          </div>
        }
      />
      {error && <p className="error">{error}</p>}
      {shown === null ? (
        <div className="card flush">{[0, 1, 2].map((i) => <div key={i} className="skeleton row-skel" />)}</div>
      ) : shown.length === 0 ? (
        <div className="card">
          <EmptyState icon={<Inbox size={22} />} title="No cases yet">
            <Link to="/">Review a play</Link> or start <Link to="/training">training</Link>.
          </EmptyState>
        </div>
      ) : (
        <ul className="list card flush">
          {shown.map((c) => {
            const act = c.referee_action ? ACTION[c.referee_action] : null;
            return (
              <li key={c.id}>
                <Link to={`/case/${c.id}`} className="list-item">
                  <span className="li-main">
                    <span className="li-title">
                      <Status c={c} />
                      {c.decision && <span className="muted small">{c.decision.action_type}</span>}
                    </span>
                    <small>{c.sample_title ? `${c.sample_title} · Sample library` : c.description ? c.description : c.source === "mvfoul" ? "MV-Foul library clip" : "No description"}</small>
                  </span>
                  <span className="li-side">
                    {act && <span className={`badge ${act.cls}`}><act.Icon size={12} aria-hidden /> {act.label}</span>}
                    <span className={`badge ${c.mode === "training" ? "violet" : "blue"}`}>{c.mode === "training" ? "Training" : "Review"}</span>
                    <span className="when">{fmtWhen(c.created_at)}</span>
                  </span>
                  <ChevronRight size={16} className="li-chev" aria-hidden />
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
