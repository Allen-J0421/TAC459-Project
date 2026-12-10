import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { BookOpen, ChevronRight, CircleAlert, GraduationCap, History as HistoryIcon, Info, Moon, QrCode, ScanEye, Sun, SunMoon, TriangleAlert, UserRound } from "lucide-react";
import Brand from "./components/Brand";
import { api } from "./lib/api";
import { useProfile } from "./lib/profile";
import { fmtLATime, useTheme, type ThemePref } from "./lib/theme";
import type { Health } from "./lib/types";
import CaseResult from "./pages/CaseResult";
import History from "./pages/History";
import Review from "./pages/Review";
import Rules from "./pages/Rules";
import Share from "./pages/Share";
import Training from "./pages/Training";
import Welcome from "./pages/Welcome";
import AccountAccess from "./pages/AccountAccess";
import ProfilePage from "./pages/Profile";

const NAV = [
  { to: "/", label: "Review", long: "Review Incident", Icon: ScanEye },
  { to: "/training", label: "Training", long: "Training", Icon: GraduationCap },
  { to: "/history", label: "History", long: "Case History", Icon: HistoryIcon },
  { to: "/rules", label: "Rules", long: "Rules Library", Icon: BookOpen },
  { to: "/share", label: "Share", long: "Share (QR)", Icon: QrCode },
];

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
  const { profile, refreshProfile } = useProfile();
  const { pathname } = useLocation();
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
    void refreshProfile().catch(() => undefined);
  }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);

  const status = !health
    ? { tone: "gray", text: "Connecting…" }
    : health.mock
      ? { tone: "warn", text: "Mock mode" }
      : !health.api_key_set
        ? { tone: "bad", text: "No API key" }
        : { tone: "ok", text: health.model };

  // Anonymous presenters can open the QR directly; active users keep the app navigation.
  if (!profile && pathname.replace(/\/+$/, "") === "/share") return <Share />;

  if (!profile || ["/welcome", "/signup", "/login"].includes(pathname)) {
    return <Routes>
      <Route path="/signup" element={<AccountAccess key="signup" mode="signup" />} />
      <Route path="/login" element={<AccountAccess key="login" mode="login" />} />
      <Route path="*" element={<Welcome />} />
    </Routes>;
  }

  const profileCard = <><span className="avatar" aria-hidden>{profile.is_guest ? <UserRound size={17} /> : profile.name.slice(0, 1).toUpperCase()}</span><span className="account-card-copy"><strong>{profile.name}</strong><small>{profile.is_guest ? "Guest · View options" : "View & edit profile"}</small></span><ChevronRight size={15} aria-hidden /></>;

  return (
    <div className="shell">
      <nav className="side" aria-label="Main">
        <Brand to="/welcome" />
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
          <NavLink to="/profile" className="side-profile" aria-label={`Edit profile for ${profile.name}`}>{profileCard}</NavLink>
        </div>
      </nav>
      <main key={profile.id}>
        <div className="mobile-account-bar"><Brand to="/welcome" /><Link to="/profile" className="mobile-profile" aria-label={`Edit profile for ${profile.name}`}>{profileCard}</Link></div>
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
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="*" element={<div className="page"><h1>Not found</h1></div>} />
        </Routes>
      </main>
    </div>
  );
}
