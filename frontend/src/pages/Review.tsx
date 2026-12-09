import { BookOpen, Brain, ScanEye, UserCheck, Video } from "lucide-react";
import IncidentInput from "../components/IncidentInput";
import { PageHeader } from "../components/ui";
import { useProfile } from "../lib/profile";

const HOW = [
  { Icon: Video, t: "Input", d: "Upload views of one incident and describe the play" },
  { Icon: ScanEye, t: "Perception", d: "Gemini notes players, contact and timing" },
  { Icon: BookOpen, t: "Rule context", d: "Relevant IFAB Laws are attached" },
  { Icon: Brain, t: "AI reasoning", d: "Rules applied to evidence; a graph explains why" },
  { Icon: UserCheck, t: "Human review", d: "You accept, reject or ask for more review" },
];

export default function Review() {
  const { profile } = useProfile();
  return (
    <div className="page">
      <PageHeader
        eyebrow="Review incident"
        title="Review a disputed play"
        sub="Upload one or more views of the same incident. RefAI combines the angles, applies the Laws of the Game and gives a recommendation. You make the final call."
      />
      <div className="two-col">
        <IncidentInput mode="review" profileId={profile?.id} cta="Analyze with RefAI" />
        <aside className="card how" aria-label="How RefAI works">
          <h2>How RefAI works</h2>
          <ol className="timeline">
            {HOW.map(({ Icon, t, d }) => (
              <li key={t}>
                <span className="tl-ico"><Icon size={16} aria-hidden /></span>
                <span><strong>{t}</strong><small>{d}</small></span>
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </div>
  );
}
