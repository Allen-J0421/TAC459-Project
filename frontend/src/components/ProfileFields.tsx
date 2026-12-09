import type { ReactNode } from "react";
import type { ProfileDetails } from "../lib/types";

export const SOCCER_LEVELS = ["New to soccer", "Youth", "Recreational", "High school", "College / university", "Amateur / club", "Semi-professional", "Professional"];
export const USE_CASES = ["Decision support during games", "Post-game review as a referee", "Post-game review as a player or coach", "Training as a new referee", "Teaching or mentoring referees", "Exploring RefAI"];
export const EMPTY_DETAILS: ProfileDetails = { name: "", email: "", soccer_level: "", use_case: "", role: "", team: "", bio: "" };

export default function ProfileFields({ value, onChange, extended = false, children }: {
  value: ProfileDetails;
  onChange: (details: ProfileDetails) => void;
  extended?: boolean;
  children?: ReactNode;
}) {
  const set = (key: keyof ProfileDetails, text: string) => onChange({ ...value, [key]: text });
  return (
    <>
      <div className="field">
        <label htmlFor="account-name">Your name</label>
        <input id="account-name" autoComplete="name" placeholder="e.g. Jordan Lee" required maxLength={40} value={value.name} onChange={(e) => set("name", e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="account-email">Email</label>
        <input id="account-email" type="email" autoComplete="email" placeholder="you@example.com" required maxLength={254} value={value.email} onChange={(e) => set("email", e.target.value)} />
      </div>
      {children}
      <div className="field">
        <label htmlFor="account-level">What level of soccer are you involved in?</label>
        <select id="account-level" required value={value.soccer_level} onChange={(e) => set("soccer_level", e.target.value)}>
          <option value="" disabled>Select a level</option>
          {SOCCER_LEVELS.map((level) => <option key={level}>{level}</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="account-use">How will you use RefAI?</label>
        <select id="account-use" required value={value.use_case} onChange={(e) => set("use_case", e.target.value)}>
          <option value="" disabled>Select your main use</option>
          {USE_CASES.map((use) => <option key={use}>{use}</option>)}
        </select>
      </div>
      {extended && (
        <>
          <div className="profile-form-divider"><h2>A little more about you</h2><p className="muted small">Optional details you can add anytime.</p></div>
          <div className="account-two">
            <div className="field"><label htmlFor="account-role">Your role</label><select id="account-role" value={value.role} onChange={(e) => set("role", e.target.value)}>
              <option value="">Select a role</option>
              {["Referee", "Player", "Coach", "Referee educator", "Fan / observer", "Other"].map((role) => <option key={role}>{role}</option>)}
            </select></div>
            <div className="field"><label htmlFor="account-team">Team or organization</label><input id="account-team" placeholder="Club, league or association" maxLength={120} value={value.team} onChange={(e) => set("team", e.target.value)} /></div>
          </div>
          <div className="field"><label htmlFor="account-bio">About you</label><textarea id="account-bio" rows={3} maxLength={1000} placeholder="Your experience, goals or what you want to work on…" value={value.bio} onChange={(e) => set("bio", e.target.value)} /></div>
        </>
      )}
    </>
  );
}
