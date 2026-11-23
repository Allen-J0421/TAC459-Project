import type { ReactNode } from "react";
import { Check, CircleHelp, Flag } from "lucide-react";
import type { Severity } from "../lib/types";

/** Page title block: optional eyebrow, title, subtitle and right-aligned actions. */
export function PageHeader({ eyebrow, title, sub, actions }: { eyebrow?: ReactNode; title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {sub && <p className="lede">{sub}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

const SEVERITY_TONE: Record<string, string> = {
  "No Offence": "green",
  "Offence + No Card": "blue",
  "Offence + Yellow Card": "yellow",
  "Offence + Red Card": "red",
  Inconclusive: "gray",
};

/** Referee-style marker for a ruling: tick, whistle-flag, or a yellow/red card. */
export function SeverityIcon({ severity, size = 16 }: { severity: Severity; size?: number }) {
  const tone = SEVERITY_TONE[severity] ?? "gray";
  if (tone === "yellow" || tone === "red") return <span className={`ref-card ${tone}`} style={{ height: size, width: size * 0.72 }} aria-hidden />;
  const Icon = tone === "green" ? Check : tone === "blue" ? Flag : CircleHelp;
  return <Icon size={size} aria-hidden strokeWidth={2.4} />;
}

export function SeverityTag({ severity, size = "md" }: { severity: Severity; size?: "sm" | "md" }) {
  return (
    <span className={`sev sev-${SEVERITY_TONE[severity] ?? "gray"} sev-${size}`}>
      <SeverityIcon severity={severity} size={size === "sm" ? 12 : 14} />
      {severity}
    </span>
  );
}

export const severityTone = (s: Severity) => SEVERITY_TONE[s] ?? "gray";

export function ConfidenceMeter({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = pct >= 75 ? "high" : pct >= 50 ? "mid" : "low";
  return (
    <div className={`meter ${tone}`} title="Model's self-reported confidence">
      <div className="meter-top">
        <span>Confidence</span>
        <strong>{pct}%</strong>
      </div>
      <div className="meter-bar" role="meter" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Confidence">
        <span style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/** Circular 0-100 score. */
export function ScoreRing({ value, label, max = 100 }: { value: number; label: string; max?: number }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, value / max));
  const tone = frac >= 0.75 ? "high" : frac >= 0.5 ? "mid" : "low";
  return (
    <div className={`ring ${tone}`}>
      <svg viewBox="0 0 64 64" width="64" height="64" aria-hidden>
        <circle cx="32" cy="32" r={r} className="ring-track" />
        <circle cx="32" cy="32" r={r} className="ring-val" strokeDasharray={`${c * frac} ${c}`} transform="rotate(-90 32 32)" />
      </svg>
      <div className="ring-num"><strong>{Math.round(value)}</strong></div>
      <small>{label}</small>
    </div>
  );
}

export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty-ico">{icon}</div>
      <strong>{title}</strong>
      {children && <p className="muted">{children}</p>}
    </div>
  );
}
