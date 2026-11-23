import { useState } from "react";
import { LoaderCircle, Send } from "lucide-react";
import { ACTION_TYPES, RESTARTS, SEVERITIES, type ActionType, type Restart, type Severity } from "../lib/types";
import { SeverityIcon, severityTone } from "./ui";

interface Props {
  busy: boolean;
  onSubmit: (v: { severity: Severity; action_type: ActionType; restart: Restart; rationale: string }) => void;
}

export default function TrainingForm({ busy, onSubmit }: Props) {
  const [severity, setSeverity] = useState<Severity | null>(null);
  const [action, setAction] = useState<ActionType | "">("");
  const [restart, setRestart] = useState<Restart>("Unknown");
  const [rationale, setRationale] = useState("");
  const ready = severity && action && rationale.trim().length >= 10;

  return (
    <form
      className="card training-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onSubmit({ severity: severity!, action_type: action as ActionType, restart, rationale: rationale.trim() });
      }}
    >
      <div className="card-head">
        <h2>Your decision</h2>
        <small className="muted">Step {!severity ? 1 : !action ? 2 : 3} of 3</small>
      </div>
      <fieldset>
        <legend>1 · Ruling</legend>
        <div className="pills">
          {SEVERITIES.map((s) => (
            <label key={s} className={`pill tone-${severityTone(s)} ${severity === s ? "on" : ""}`}>
              <input type="radio" name="severity" value={s} checked={severity === s} onChange={() => setSeverity(s)} />
              <span className="pill-ico"><SeverityIcon severity={s} size={16} /></span>
              {s}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="two">
        <div className="field">
          <label htmlFor="action">2 · Type of action</label>
          <select id="action" value={action} onChange={(e) => setAction(e.target.value as ActionType)} required>
            <option value="" disabled>Choose…</option>
            {ACTION_TYPES.map((a) => <option key={a}>{a}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="restart">Restart <span className="muted">(optional)</span></label>
          <select id="restart" value={restart} onChange={(e) => setRestart(e.target.value as Restart)}>
            {RESTARTS.map((r) => <option key={r} value={r}>{r === "Unknown" ? "Not sure" : r}</option>)}
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="rationale">3 · Rationale — what did you see, and which Law applies?</label>
        <textarea
          id="rationale"
          rows={5}
          maxLength={2000}
          value={rationale}
          onChange={(e) => setRationale(e.target.value)}
          placeholder="e.g. The defender went to ground after the ball was gone and caught the attacker's standing leg. Careless trip under Law 12, inside the area so a penalty kick, no card."
        />
        <small className="hint"><span>At least 10 characters.</span><span>{rationale.length}/2000</span></small>
      </div>
      <button className="btn primary full lg" disabled={!ready || busy}>
        {busy ? <><LoaderCircle size={18} className="spin" aria-hidden /> Comparing with RefAI…</> : <><Send size={17} aria-hidden /> Submit and reveal RefAI's analysis</>}
      </button>
    </form>
  );
}
