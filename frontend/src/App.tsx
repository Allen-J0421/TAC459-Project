import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { BookOpen, CircleAlert, GraduationCap, History as HistoryIcon, Info, Moon, QrCode, ScanEye, Sun, SunMoon, TriangleAlert } from "lucide-react";
import { api } from "./lib/api";
import { fmtLATime, useTheme, type ThemePref } from "./lib/theme";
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
      <rect width="32" height="32" rx="9" style={{ fill: "var(--primary)" }} />
      <path d="M9 21c3-1 6-4 8-9l6 2c-2 5-6 9-12 10z" style={{ fill: "var(--on-primary)" }} />
      <circle cx="22" cy="9" r="3" style={{ fill: "var(--on-primary)" }} />
    </svg>
  );
}

const THEME_OPTIONS: { key: ThemePref; label: string; Icon: typeof Sun }[] = [
  { key: "auto", label: "Auto", Icon: SunMoon },
  { key: "light", label: "Light", Icon: Sun },
  { key: "dark", label: "Dark", Icon: Moon },
];

/** Auto follows LA sunrise/sunset; Light/Dark pin the theme on this device. */
function ThemeSwitch() {
  const { pref, setPref, theme, next } = useTheme();
  const note =
    pref === "auto"
      ? `${theme === "dark" ? "Dark" : "Light"} until ${theme === "dark" ? "sunrise" : "sunset"} · ${fmtLATime(next)} LA`
      : `${theme === "dark" ? "Dark" : "Light"} pinned · Auto follows LA sun`;
  return (
    <>
      <div className="theme-switch" role="radiogroup" aria-label="Theme">
        {THEME_OPTIONS.map(({ key, label, Icon }) => (
          <button key={key} role="radio" aria-checked={pref === key} className={pref === key ? "on" : ""} onClick={() => setPref(key)} title={label}>
            <Icon size={13} aria-hidden />
            {label}
          </button>
        ))}
      </div>
      <small className="theme-note">{note}</small>
    </>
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
          <ThemeSwitch />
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
