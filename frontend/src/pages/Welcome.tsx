import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, BookOpen, Check, ChevronRight, GraduationCap, History, ScanEye } from "lucide-react";
import Brand from "../components/Brand";
import { useProfile } from "../lib/profile";

export default function Welcome() {
  const { profile, continueAsGuest } = useProfile();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const guest = async () => {
    setBusy(true);
    setError("");
    try { await continueAsGuest(); navigate("/"); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  return (
    <div className="welcome">
      <header className="entry-header"><Brand /><Link to={profile ? "/" : "/login"} className="btn small">{profile ? "Your workspace" : "Sign in"}<ArrowRight size={15} aria-hidden /></Link></header>
      <main className="welcome-main">
        <section className="welcome-hero">
          <div className="welcome-copy">
            <div className="eyebrow"><span className="live-dot" /> A fresh perspective on the game</div>
            <h1>Every angle.<br />A <em>clearer call.</em></h1>
            <p className="welcome-lede">Turn disputed plays into moments of understanding. Review the footage, explore the Laws of the Game, and build confidence in every decision.</p>
            <div className="welcome-actions"><Link to={profile ? "/" : "/signup"} className="btn primary lg">{profile ? "Open your workspace" : "Get started"}<ArrowRight size={18} aria-hidden /></Link>
              {!profile && <button className="welcome-guest" onClick={guest} disabled={busy}>{busy ? "Opening workspace…" : "Explore as a guest"}<ChevronRight size={16} aria-hidden /></button>}
            </div>
            {!profile && <p className="guest-note">Guest access is limited. Create an account for your own profile and case history.</p>}
            {error && <p className="error" role="alert">{error}</p>}
            <div className="welcome-footnote"><Check size={15} aria-hidden /> AI insight. Human judgment. You make the final call.</div>
          </div>
          <div className="matchboard" aria-label="Example of a RefAI incident review">
            <div className="matchboard-head"><span><span className="live-dot" /> THE REVIEW ROOM</span><span>REF / AI</span></div>
            <div className="pitch-scene">
              <svg viewBox="0 0 520 350" fill="none" aria-hidden="true">
                <g stroke="currentColor" strokeWidth="1.5" opacity=".3"><rect x="25" y="25" width="470" height="300" rx="2" /><path d="M260 25v300M25 106h75v138H25m470-138h-75v138h75M25 139h30v72H25m470-72h-30v72h30" /><circle cx="260" cy="175" r="46" /><circle cx="260" cy="175" r="2" fill="currentColor" /><path d="M100 147a36 36 0 0 1 0 56m320-56a36 36 0 0 0 0 56" /></g>
                <path d="M192 233q60-90 162-96" stroke="var(--primary)" strokeWidth="2" strokeDasharray="6 7" />
                <circle cx="311" cy="152" r="34" stroke="var(--primary)" opacity=".35" /><circle cx="311" cy="152" r="47" stroke="var(--primary)" opacity=".15" />
                <g fill="var(--primary)" stroke="var(--on-primary)" strokeWidth="2"><circle cx="192" cy="233" r="9" /><circle cx="300" cy="141" r="9" /><circle cx="367" cy="253" r="9" /></g>
                <g fill="#f0f4f8" stroke="#153b2a" strokeWidth="2"><circle cx="321" cy="165" r="9" /><circle cx="168" cy="119" r="9" /><circle cx="400" cy="99" r="9" /></g>
                <circle cx="313" cy="149" r="4" fill="white" />
              </svg>
              <span className="pitch-tag"><ScanEye size={13} aria-hidden /> Incident in focus</span>
              <span className="pitch-time">00:12 / 00:24</span>
            </div>
            <div className="sample-call"><div><span className="eyebrow">A sample review</span><h2>The play. The rule. The reason.</h2></div><BookOpen size={24} aria-hidden /></div>
            <div className="review-chain"><span>01 / Evidence</span><ArrowRight size={14} aria-hidden /><span>02 / Laws</span><ArrowRight size={14} aria-hidden /><strong>03 / Your call</strong></div>
          </div>
        </section>
        <section className="welcome-features" aria-label="What you can do with RefAI">
          {[
            { Icon: ScanEye, number: "01", title: "Review the moment", text: "Bring together camera angles and see how the evidence connects to the rules." },
            { Icon: GraduationCap, number: "02", title: "Train your judgment", text: "Make your own call first. Then compare your reasoning and learn from each play." },
            { Icon: History, number: "03", title: "Keep your perspective", text: "Save your reviews and training in a case history that grows with you." },
          ].map(({ Icon, number, title, text }) => <article key={number}><div className="feature-top"><Icon size={22} aria-hidden /><span>{number}</span></div><h2>{title}</h2><p>{text}</p></article>)}
        </section>
        <footer className="welcome-footer"><span>Built for referees, players & the love of the game.</span><span>RefAI · TAC 459</span></footer>
      </main>
    </div>
  );
}
