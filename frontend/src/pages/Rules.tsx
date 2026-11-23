import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import { useLocation, useSearchParams } from "react-router-dom";
import { BookOpen } from "lucide-react";
import { EmptyState, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import type { LawFull, LawSummary } from "../lib/types";

export default function Rules() {
  const [laws, setLaws] = useState<LawSummary[] | null>(null);
  const [law, setLaw] = useState<LawFull | null>(null);
  const [params, setParams] = useSearchParams();
  const { hash } = useLocation();
  const lawId = params.get("law");

  useEffect(() => {
    api.rules().then((r) => {
      setLaws(r.laws);
      if (!lawId && r.laws.length) setParams({ law: r.laws[0].id }, { replace: true });
    }).catch(() => setLaws([]));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!lawId) return setLaw(null);
    api.rule(lawId).then(setLaw).catch(() => setLaw(null));
  }, [lawId]);

  useEffect(() => {
    if (!law || !hash) return;
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [law, hash]);

  const summary = laws?.find((l) => l.id === lawId);

  return (
    <div className="page">
      <PageHeader eyebrow="Rules library" title="Laws of the Game" sub="IFAB Laws of the Game 2026/27 — the only text RefAI is allowed to cite." />
      {laws === null ? (
        <div className="skeleton" style={{ height: 320 }} />
      ) : laws.length === 0 ? (
        <div className="card">
          <EmptyState icon={<BookOpen size={22} />} title="No Laws loaded">
            RefAI's recommendations are currently ungrounded. Add Markdown files to <code>rules/laws/</code> (format in{" "}
            <code>rules/laws/README.md</code>).
          </EmptyState>
        </div>
      ) : (
        <div className="rules-layout">
          <nav className="law-nav" aria-label="Laws">
            {laws.map((l) => (
              <div key={l.id} className="law-group">
                <button className={l.id === lawId ? "on" : ""} onClick={() => setParams({ law: l.id })}>
                  <span className="law-num">{l.id.slice(1)}</span>
                  <span>{l.title}</span>
                </button>
                {l.id === lawId && summary && summary.sections.length > 0 && (
                  <ul>
                    {summary.sections.map((s) => (
                      <li key={s.id}>
                        <a href={`#${s.id}`} className={hash === `#${s.id}` ? "on" : ""}>{s.title}</a>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </nav>
          <article className="card law">
            {!law ? (
              <div className="skeleton" style={{ height: 240 }} />
            ) : (
              <>
                <header className="law-head">
                  <span className="eyebrow">Law {law.id.slice(1)}</span>
                  <h2>{law.title}</h2>
                </header>
                {law.intro && <div className="prose"><ReactMarkdown>{law.intro}</ReactMarkdown></div>}
                {law.sections.map((s) => (
                  <section key={s.id} id={s.id} className={`law-sec ${hash === `#${s.id}` ? "hl" : ""}`}>
                    <h3><span className="chip">{s.id}</span> {s.title}</h3>
                    <div className="prose"><ReactMarkdown>{s.text}</ReactMarkdown></div>
                  </section>
                ))}
              </>
            )}
          </article>
        </div>
      )}
    </div>
  );
}
