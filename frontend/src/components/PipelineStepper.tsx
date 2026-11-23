import { Check, LoaderCircle, X } from "lucide-react";
import type { Stage, Status } from "../lib/types";

const STEPS = [
  { key: "input", title: "Input", text: "Clip and description received" },
  { key: "perception", title: "Perception", text: "Gemini watches the clip and notes timestamped facts" },
  { key: "rules", title: "Rule context", text: "Relevant Laws of the Game are loaded" },
  { key: "reasoning", title: "AI reasoning", text: "Rules applied to the evidence; graph checked" },
  { key: "review", title: "Human review", text: "The referee makes the final call" },
];

const ACTIVE: Record<Stage, number> = { queued: 0, perception: 1, rules: 2, reasoning: 3, graph: 3, done: 4 };

export default function PipelineStepper({ stage, status }: { stage: Stage; status: Status }) {
  const active = ACTIVE[stage] ?? 0;
  return (
    <ol className="stepper" aria-label="Analysis progress">
      {STEPS.map((s, i) => {
        const state =
          status === "error" && i === active ? "error" : i < active || (status === "done" && i < 4) ? "done" : i === active ? "active" : "todo";
        return (
          <li key={s.key} className={`step ${state}`} aria-current={state === "active" ? "step" : undefined}>
            <span className="dot">
              {state === "done" ? <Check size={14} strokeWidth={3} /> : state === "error" ? <X size={14} strokeWidth={3} /> : state === "active" && status !== "done" ? <LoaderCircle size={14} className="spin" /> : i + 1}
            </span>
            <span>
              <strong>{s.title}</strong>
              <small>{s.text}</small>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
