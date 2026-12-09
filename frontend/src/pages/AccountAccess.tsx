import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, LoaderCircle } from "lucide-react";
import Brand from "../components/Brand";
import ProfileFields, { EMPTY_DETAILS } from "../components/ProfileFields";
import PasswordField from "../components/PasswordField";
import { useProfile } from "../lib/profile";

export default function AccountAccess({ mode }: { mode: "signup" | "login" }) {
  const signup = mode === "signup";
  const { signUp, signIn, continueAsGuest } = useProfile();
  const navigate = useNavigate();
  const [details, setDetails] = useState({ ...EMPTY_DETAILS });
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event?: FormEvent, guest = false) => {
    event?.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (guest) await continueAsGuest();
      else if (signup) await signUp({ ...details, name: details.name.trim(), email: details.email.trim(), password });
      else await signIn(details.email, password);
      navigate("/");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div className="account-entry">
      <header className="entry-header"><Brand to="/welcome" /><Link className="entry-back" to="/welcome"><ArrowLeft size={15} aria-hidden /> Back to RefAI</Link></header>
      <main className="account-access">
        <div className="eyebrow">Your place in the game</div>
        <h1>{signup ? "Let's get you started." : "Back for another look?"}</h1>
        <p className="account-intro">{signup ? "A few details to make RefAI your own. Save your cases, build your confidence, and keep learning." : "Sign in with your email and password to pick up your reviews and training."}</p>
        <form className="card account-form" onSubmit={(e) => void submit(e)}>
          {signup ? <ProfileFields value={details} onChange={setDetails}><PasswordField value={password} onChange={setPassword} newPassword /></ProfileFields> : <>
            <div className="field"><label htmlFor="login-email">Email</label><input id="login-email" type="email" autoComplete="email" required placeholder="you@example.com" value={details.email} onChange={(e) => setDetails({ ...details, email: e.target.value })} /></div>
            <PasswordField value={password} onChange={setPassword} />
          </>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn primary full lg" disabled={busy}>{busy ? <LoaderCircle size={18} className="spin" aria-hidden /> : <>{signup ? "Create account" : "Sign in"}<ArrowRight size={18} aria-hidden /></>}</button>
          <p className="account-switch">{signup ? "Already have an account?" : "New to RefAI?"} <Link to={signup ? "/login" : "/signup"}>{signup ? "Sign in" : "Create an account"}</Link></p>
        </form>
        <div className="guest-entry"><button className="link" disabled={busy} onClick={() => void submit(undefined, true)}>Continue as a guest <ArrowRight size={14} aria-hidden /></button><p className="muted small">Guest access is limited. Create an account for your own profile and case history.</p></div>
      </main>
    </div>
  );
}
