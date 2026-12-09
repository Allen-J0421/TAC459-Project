import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Check, LogOut, Save, UserRound } from "lucide-react";
import ProfileFields, { EMPTY_DETAILS } from "../components/ProfileFields";
import PasswordField from "../components/PasswordField";
import { PageHeader } from "../components/ui";
import { useProfile } from "../lib/profile";

export default function ProfilePage() {
  const { profile, saveProfile, signOut } = useProfile();
  const navigate = useNavigate();
  const [details, setDetails] = useState({ ...EMPTY_DETAILS, ...profile });
  const [password, setPassword] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!profile) return null;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setSaved(false); setError("");
    try { await saveProfile({ ...details, password }); setPassword(""); setSaved(true); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div className="page profile-page">
      <PageHeader eyebrow="Your profile" title={profile.is_guest ? "Exploring as a guest" : "Make yourself at home"} sub={profile.is_guest ? "Take a look around, review an incident, or try referee training." : "A little about you and your place in the game. Update these details anytime."} />
      <div className="profile-summary card"><span className="avatar large" aria-hidden>{profile.is_guest ? <UserRound size={26} /> : profile.name.slice(0, 1).toUpperCase()}</span><div><h2>{profile.name}</h2><p className="muted small">{profile.email || "Guest workspace"}</p></div></div>
      {profile.is_guest ? <div className="card"><h2>Make it your own</h2><p className="muted">Guest access is limited. Create an account for a personal profile and a case history you can return to.</p><Link to="/signup" className="btn primary">Create an account<ArrowRight size={16} aria-hidden /></Link></div> : (
        <form className="card" onSubmit={submit} onChange={() => setSaved(false)}>
          <ProfileFields value={details} onChange={(next) => setDetails({ ...details, ...next })} extended>
            <PasswordField label={profile.has_password ? "New password" : "Set a password"} value={password} onChange={setPassword} newPassword required={!profile.has_password} />
            <p className="muted small email-note">{profile.has_password ? "Leave blank to keep your current password." : "Add a password to sign in with your email next time."}</p>
          </ProfileFields>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="profile-save"><button className="btn primary" disabled={busy}><Save size={16} aria-hidden />{busy ? "Saving…" : "Save changes"}</button>{saved && <span className="save-confirmation" role="status"><Check size={16} aria-hidden /> Profile saved</span>}</div>
        </form>
      )}
      <button className="btn" onClick={() => { signOut(); navigate("/"); }}><LogOut size={16} aria-hidden />{profile.is_guest ? "Leave guest mode" : "Sign out"}</button>
    </div>
  );
}
