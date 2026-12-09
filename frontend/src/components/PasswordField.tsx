import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

export default function PasswordField({ value, onChange, label = "Password", newPassword = false, required = true }: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  newPassword?: boolean;
  required?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="field">
      <label htmlFor="account-password">{label}</label>
      <div className="password-input">
        <input id="account-password" type={visible ? "text" : "password"} autoComplete={newPassword ? "new-password" : "current-password"} required={required} maxLength={256} placeholder={newPassword ? "Choose a password" : "Enter your password"} value={value} onChange={(e) => onChange(e.target.value)} />
        <button type="button" className="icon-btn password-toggle" aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={17} aria-hidden /> : <Eye size={17} aria-hidden />}</button>
      </div>
    </div>
  );
}
