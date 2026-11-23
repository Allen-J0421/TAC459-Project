import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, CloudUpload, Film, LoaderCircle, X } from "lucide-react";
import { api } from "../lib/api";

interface Props {
  mode: "review" | "training";
  profileId?: string | null;
  cta: string;
  showDescription?: boolean;
}

const MAX_MB = 50;
const fmtSize = (b: number) => (b > 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1)} MB` : `${Math.round(b / 1024)} KB`);

export default function UploadBox({ mode, profileId, cta, showDescription = true }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  const pick = (f: File | undefined) => {
    setError(null);
    if (!f) return;
    if (f.size > MAX_MB * 1024 * 1024) {
      setError(`That clip is over ${MAX_MB} MB. Trim it to the incident (≤ 30 s).`);
      return;
    }
    setFile(f);
    setPreview(URL.createObjectURL(f));
  };

  const clear = () => {
    setFile(null);
    setPreview(null);
  };

  const submit = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const { id } = await api.createCase(file, description, mode, profileId);
      navigate(`/case/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className={`card upload ${showDescription ? "" : "solo"}`}>
      <div className="upload-grid">
        <div className="upload-media">
          {preview ? (
            <div className="preview">
              <video src={preview} muted playsInline controls />
              <div className="file-meta">
                <Film size={15} aria-hidden />
                <span className="file-name" title={file?.name}>{file?.name}</span>
                <span className="muted">{file && fmtSize(file.size)}</span>
                <button className="icon-btn" onClick={clear} disabled={busy} aria-label="Remove clip"><X size={15} /></button>
              </div>
            </div>
          ) : (
            <label
              className={`drop ${dragging ? "over" : ""}`}
              onDragEnter={() => setDragging(true)}
              onDragLeave={() => setDragging(false)}
              onDrop={() => setDragging(false)}
            >
              <span className="drop-ico"><CloudUpload size={26} aria-hidden /></span>
              <strong>Drop a clip here or <u>browse</u></strong>
              <small>MP4 · MOV · WebM — up to {MAX_MB} MB, ideally under 30 s</small>
              <input type="file" accept="video/*" onChange={(e) => pick(e.target.files?.[0])} />
            </label>
          )}
        </div>
        {showDescription && (
          <div className="field">
            <label htmlFor={`desc-${mode}`}>Incident description <span className="muted">(optional)</span></label>
            <textarea
              id={`desc-${mode}`}
              maxLength={500}
              rows={7}
              placeholder="e.g. A defender (red #4) slides and makes contact with the attacker's (blue #10) leg inside the penalty area. Foul and penalty?"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <small className="hint">
              <span>Who, where, and what you're unsure about.</span>
              <span>{description.length}/500</span>
            </small>
          </div>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="upload-foot">
        <button className="btn primary lg" onClick={submit} disabled={!file || busy}>
          {busy ? <><LoaderCircle size={18} className="spin" aria-hidden /> Uploading…</> : <>{cta} <ArrowRight size={18} aria-hidden /></>}
        </button>
      </div>
    </div>
  );
}
