import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronRight, Film, GraduationCap, Lightbulb, LogOut, Target, TrendingUp } from "lucide-react";
import UploadBox from "../components/UploadBox";
import { EmptyState, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { fmtWhen, useProfile } from "../lib/profile";
import { useSuit } from "../lib/theme";
import type { CaseView, Stats } from "../lib/types";

const pct = (v: number | null) => (v == null ? "–" : `${Math.round(v * 100)}%`);

export default function Training() {
  const { profile, create, signOut } = useProfile();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [cases, setCases] = useState<CaseView[]>([]);
  useSuit("tactics");

  useEffect(() => {
    if (!profile) return;
    api.stats(profile.id).then(setStats).catch(() => setStats(null));
    api.listCases({ mode: "training", profileId: profile.id }).then(setCases).catch(() => setCases([]));
  }, [profile]);

  if (!profile) {
    return (
      <div className="page narrow">
        <div className="hero-ico"><GraduationCap size={28} aria-hidden /></div>
        <PageHeader
          title="Referee training"
          sub="Watch a clip, make your call and explain it. RefAI hides its own analysis until you submit, then compares your decision with its reasoning and coaches you on what you missed."
        />
        <form
          className="card"
          onSubmit={async (e) => {
            e.preventDefault();
            setError(null);
            try {
              await create(name.trim());
            } catch (err) {
              setError((err as Error).message);
            }
          }}
        >
          <div className="field">
            <label htmlFor="name">Your name</label>
            <input id="name" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} placeholder="e.g. Jordan" autoComplete="given-name" />
            <small className="muted">No account needed — saved on this device.</small>
          </div>
          {error && <p className="error">{error}</p>}
          <button className="btn primary full lg" disabled={!name.trim()}>Start training <ArrowRight size={18} aria-hidden /></button>
        </form>
      </div>
    );
  }

  const KPIS = stats && stats.attempts > 0 ? [
    { label: "Clips judged", value: String(stats.attempts) },
    { label: "Avg verdict points", value: stats.avg_points != null ? String(stats.avg_points) : "–" },
    { label: "Ruling accuracy", value: pct(stats.severity_accuracy) },
    { label: "Avg rationale score", value: stats.avg_rationale_score != null ? String(stats.avg_rationale_score) : "–" },
  ] : null;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Training"
        title={`Welcome back, ${profile.name}`}
        sub="Judge clips blind, then see how your call and reasoning compare with RefAI."
        actions={
          <div className="profile-chip">
            <span className="avatar" aria-hidden>{profile.name.slice(0, 1).toUpperCase()}</span>
            <span>{profile.name}</span>
            <button className="icon-btn" onClick={signOut} aria-label="Switch trainee" title="Switch trainee"><LogOut size={15} /></button>
          </div>
        }
      />

      {KPIS && (
        <section className="kpis" aria-label="Your progress">
          {KPIS.map((k) => (
            <div key={k.label} className="kpi"><small>{k.label}</small><strong>{k.value}</strong></div>
          ))}
        </section>
      )}
      {stats && stats.common_confusions.length > 0 && (
        <div className="insight">
          <Lightbulb size={18} aria-hidden />
          <p>
            <strong>Pattern to watch:</strong>{" "}
            {stats.common_confusions.map((c) => `you said “${c.you_said}” when it was “${c.reference}” (${c.count}×)`).join("; ")}.
          </p>
        </div>
      )}

      <div className="train-grid">
        <section>
          <h2 className="section-title"><Target size={18} aria-hidden /> New training incident</h2>
          <p className="muted small">Upload views of the same play. RefAI analyses them together and keeps its decision hidden until you answer.</p>
          <UploadBox mode="training" profileId={profile.id} cta="Start training on this incident" showDescription={false} />
        </section>
        <section>
          <h2 className="section-title"><TrendingUp size={18} aria-hidden /> Your clips</h2>
          {cases.length === 0 ? (
            <div className="card"><EmptyState icon={<Film size={22} />} title="No training clips yet">Upload one to get started.</EmptyState></div>
          ) : (
            <ul className="list card flush">
              {cases.map((c) => {
                const state = c.status === "error" ? ["bad", "Failed"] : c.revealed ? ["ok", "Reviewed"] : c.status === "done" ? ["blue", "Your turn"] : ["gray", "Analysing…"];
                return (
                  <li key={c.id}>
                    <Link to={`/case/${c.id}`} className="list-item">
                      <span className="li-ico"><Film size={16} aria-hidden /></span>
                      <span className="li-main">
                        <strong>{c.source === "mvfoul" ? "MV-Foul library clip" : "Uploaded clip"}</strong>
                        <small>{fmtWhen(c.created_at)}</small>
                      </span>
                      <span className={`badge ${state[0]}`}>{state[1]}</span>
                      <ChevronRight size={16} className="li-chev" aria-hidden />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
