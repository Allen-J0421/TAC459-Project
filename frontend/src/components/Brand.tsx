import { Link } from "react-router-dom";

export default function Brand({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="brand" aria-label="RefAI home">
      <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill="var(--primary)" />
        <path d="M9 21c3-1 6-4 8-9l6 2c-2 5-6 9-12 10z" fill="var(--on-primary)" />
        <circle cx="22" cy="9" r="3" fill="var(--on-primary)" />
      </svg>
      <span><strong>RefAI</strong><small>AI Referee Assistant</small></span>
    </Link>
  );
}
