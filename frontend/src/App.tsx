import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { BookOpen, CircleAlert, GraduationCap, History as HistoryIcon, Info, QrCode, ScanEye, TriangleAlert } from "lucide-react";
import { api } from "./lib/api";
import type { Health } from "./lib/types";
import CaseResult from "./pages/CaseResult";
import History from "./pages/History";
import Review from "./pages/Review";
import Rules from "./pages/Rules";
import Share from "./pages/Share";
import Training from "./pages/Training";

const NAV = [
  { to: "/", label: "Review", long: "Review Incident", Icon: ScanEye },
  { to: "/training", label: "Training", long: "Training", Icon: GraduationCap },
  { to: "/history", label: "History", long: "Case History", Icon: HistoryIcon },
  { to: "/rules", label: "Rules", long: "Rules Library", Icon: BookOpen },
  { to: "/share", label: "Share", long: "Share (QR)", Icon: QrCode },
];

function Logo() {
  return (
    <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden>
      <defs>
        <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3b82f6" />
          <stop offset="1" stopColor="#1d4ed8" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="url(#lg)" />
      <path d="M9 21c3-1 6-4 8-9l6 2c-2 5-6 9-12 10z" fill="#fff" />
      <circle cx="22" cy="9" r="3" fill="#fff" />
    </svg>
  );
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  const status = !health
    ? { tone: "gray", text: "Connecting…" }
    : health.mock
      ? { tone: "warn", text: "Mock mode" }
      : !health.api_key_set
        ? { tone: "bad", text: "No API key" }
        : { tone: "ok", text: health.model };

  return (
    <div className="shell">
      <nav className="side" aria-label="Main">
        <div className="brand">
          <Logo />
          <span>
            <strong>RefAI</strong>
            <small>AI Referee Assistant</small>
          </span>
        </div>
        <div className="side-label">Workspace</div>
        {NAV.map(({ to, label, long, Icon }) => (
          <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "on" : "")}>
            <Icon size={18} strokeWidth={2} aria-hidden />
            <span className="lbl-long">{long}</span>
            <span className="lbl-short">{label}</span>
          </NavLink>
        ))}
        <div className="side-foot">
          <div className={`status-pill ${status.tone}`}>
            <i aria-hidden />
            <span>{status.text}</span>
          </div>
          {health && (
            <small>
              {health.rules_grounded ? `Laws ${health.laws.map((l) => l.slice(1)).join(", ")} loaded` : "No Laws loaded"}
            </small>
          )}
        </div>
      </nav>
      <main>
        {health?.mock && (
          <div className="banner warn" role="status">
            <Info size={15} aria-hidden />
            <span><strong>Mock mode</strong><span className="banner-detail"> — canned responses, no Gemini call. Set MOCK_GEMINI=0 and a GEMINI_API_KEY for real analysis.</span><span className="banner-short"> — sample answers, no AI call.</span></span>
          </div>
        )}
        {health && !health.mock && !health.api_key_set && (
          <div className="banner bad" role="alert">
            <CircleAlert size={15} aria-hidden />
            <span>GEMINI_API_KEY is not set on the server — analyses will fail.</span>
          </div>
        )}
        {health && !health.rules_grounded && (
          <div className="banner" role="status">
            <TriangleAlert size={15} aria-hidden />
            <span>Rules not loaded — recommendations are ungrounded until rules/laws/*.md exist.</span>
          </div>
        )}
        <Routes>
          <Route path="/" element={<Review />} />
          <Route path="/training" element={<Training />} />
          <Route path="/history" element={<History />} />
          <Route path="/rules" element={<Rules />} />
          <Route path="/case/:id" element={<CaseResult />} />
          <Route path="/share" element={<Share />} />
          <Route path="*" element={<div className="page"><h1>Not found</h1></div>} />
        </Routes>
      </main>
    </div>
  );
}
