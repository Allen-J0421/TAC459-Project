import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, CloudUpload, Film, LoaderCircle, X } from "lucide-react";
import { api } from "../lib/api";
import type { Health } from "../lib/types";

interface Props {
  mode: "review" | "training";
  profileId?: string | null;
  cta: string;
  showDescription?: boolean;
}

type Limits = Pick<Health, "max_views" | "max_upload_mb" | "max_total_upload_mb">;
type SelectedView = { id: number; file: File };
const MB = 1024 * 1024;
const VIDEO_EXT = /\.(mp4|mov|m4v|webm|mkv|avi)$/i;
const fmtSize = (b: number) => (b >= MB ? `${(b / MB).toFixed(1)} MB` : `${Math.round(b / 1024)} KB`);

/** Each preview owns its URL, so appending/removing another view cannot interrupt playback. */
function ViewPreview({ file, index, busy, remove }: { file: File; index: number; busy: boolean; remove: () => void }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);
  return (
    <div className="preview">
      <video src={url} aria-label={`Preview view ${index + 1}`} muted playsInline controls preload="metadata" />
      <div className="file-meta">
        <Film size={15} aria-hidden />
        <strong>View {index + 1}</strong>
        <span className="file-name" title={file.name}>{file.name}</span>
        <span className="muted">{fmtSize(file.size)}</span>
        <button type="button" className="icon-btn" onClick={remove} disabled={busy} aria-label={`Remove view ${index + 1}`}><X size={15} /></button>
      </div>
    </div>
  );
}

export default function UploadBox({ mode, profileId, cta, showDescription = true }: Props) {
  const [views, setViews] = useState<SelectedView[]>([]);
  const [limits, setLimits] = useState<Limits | null>(null);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  const nextId = useRef(0);
  const navigate = useNavigate();

  const loadLimits = async () => {
    setError(null);
    try {
      const health = await api.health();
      if (![health.max_views, health.max_upload_mb, health.max_total_upload_mb].every((n) => Number.isInteger(n) && n > 0)) {
        throw new Error("Upload limits are unavailable");
      }
      setLimits(health);
    } catch {
      setError("Could not load upload limits. Retry to enable uploads.");
    }
  };
  useEffect(() => { void loadLimits(); }, []);

  const totalBytes = views.reduce((sum, v) => sum + v.file.size, 0);
  const pick = (files: File[]) => {
    if (!limits || busy || !files.length) return;
    setError(null);
    if (views.length + files.length > limits.max_views) {
      setError(`Choose up to ${limits.max_views} views of the same incident. No new files were added.`);
      return;
    }
    for (const file of files) {
      if (!file.type.startsWith("video/") && !VIDEO_EXT.test(file.name)) {
        setError(`${file.name}: please choose a video file. No new files were added.`);
        return;
      }
      if (!file.size || file.size > limits.max_upload_mb * MB) {
        setError(`${file.name}: each video must be non-empty and no larger than ${limits.max_upload_mb} MB. No new files were added.`);
        return;
      }
    }
    if (totalBytes + files.reduce((sum, file) => sum + file.size, 0) > limits.max_total_upload_mb * MB) {
      setError(`Videos together must be no larger than ${limits.max_total_upload_mb} MB. No new files were added.`);
      return;
    }
    setViews([...views, ...files.map((file) => ({ id: nextId.current++, file }))]);
  };

  const submit = async () => {
    if (!views.length || !limits || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.createCase(views.map((v) => v.file), description, mode, profileId);
      navigate(`/case/${id}`);
    } catch (e) {
      setError((e as Error).message);
      submitting.current = false;
      setBusy(false);
    }
  };

  return (
    <div className={`card upload ${showDescription ? "" : "solo"}`}>
      <div className="upload-grid">
        <div className="upload-media">
          <p className="small muted">Add camera angles or replays of the <strong>same incident</strong>. RefAI combines all selected views into one analysis.</p>
          <label
            className={`drop ${views.length ? "compact" : ""} ${dragging ? "over" : ""}`}
            aria-disabled={busy || !limits}
            onDragOver={(e) => { e.preventDefault(); if (!busy && limits) setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); pick(Array.from(e.dataTransfer.files)); }}
          >
            <span className="drop-ico"><CloudUpload size={26} aria-hidden /></span>
            <strong>{views.length ? "Add more views" : "Drop videos here"} or <u>browse</u></strong>
            <small>{limits ? `Up to ${limits.max_views} views · ${limits.max_upload_mb} MB each · ${limits.max_total_upload_mb} MB total` : "Loading upload limits…"}</small>
            <small>MP4 · MOV · WebM — ideally under 30 s per view</small>
            <input
              type="file" accept="video/*" multiple disabled={busy || !limits}
              aria-label="Add camera views"
              onChange={(e) => { pick(Array.from(e.target.files || [])); e.target.value = ""; }}
            />
          </label>
          {limits && <p className="upload-count small muted" role="status">{views.length} / {limits.max_views} views selected · {fmtSize(totalBytes)} total</p>}
          {views.map((v, i) => (
            <ViewPreview key={v.id} file={v.file} index={i} busy={busy} remove={() => { setViews(views.filter((item) => item.id !== v.id)); setError(null); }} />
          ))}
        </div>
        {showDescription && (
          <div className="field">
            <label htmlFor={`desc-${mode}`}>Incident description <span className="muted">(optional)</span></label>
            <textarea
              id={`desc-${mode}`} maxLength={500} rows={7} disabled={busy}
              placeholder="e.g. A defender (red #4) slides and makes contact with the attacker's (blue #10) leg inside the penalty area. Foul and penalty?"
              value={description} onChange={(e) => setDescription(e.target.value)}
            />
            <small className="hint"><span>Who, where, and what you're unsure about.</span><span>{description.length}/500</span></small>
          </div>
        )}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!limits && error && <button type="button" className="btn small" onClick={() => void loadLimits()}>Retry upload settings</button>}
      <div className="upload-foot">
        <button className="btn primary lg" onClick={submit} disabled={!views.length || !limits || busy}>
          {busy ? <><LoaderCircle size={18} className="spin" aria-hidden /> Uploading…</> : <>{cta} <ArrowRight size={18} aria-hidden /></>}
        </button>
      </div>
    </div>
  );
}
