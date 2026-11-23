import { forwardRef, useImperativeHandle, useRef, useState } from "react";
import { api } from "../lib/api";

export interface ClipHandle {
  seek: (seconds: number, view?: number | null) => void;
}

interface Props {
  caseId: string;
  views: number;
}

/** Video with camera-view switcher; parents call ref.seek(t, view) from graph/evidence clicks. */
const ClipPlayer = forwardRef<ClipHandle, Props>(function ClipPlayer({ caseId, views }, ref) {
  const [view, setView] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const pending = useRef<number | null>(null);

  const apply = (t: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = Math.max(0, t);
    v.pause();
    v.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  useImperativeHandle(ref, () => ({
    seek(seconds, targetView) {
      if (targetView != null && targetView !== view && targetView < views) {
        pending.current = seconds;
        setView(targetView);
      } else {
        apply(seconds);
      }
    },
  }));

  return (
    <div className="clip">
      <video
        ref={video}
        key={view}
        src={api.videoUrl(caseId, view)}
        controls
        playsInline
        preload="metadata"
        onLoadedMetadata={() => {
          if (pending.current != null) {
            apply(pending.current);
            pending.current = null;
          }
        }}
      />
      {views > 1 && (
        <div className="seg" role="tablist" aria-label="Camera view">
          {Array.from({ length: views }, (_, i) => (
            <button key={i} role="tab" aria-selected={view === i} className={view === i ? "on" : ""} onClick={() => setView(i)}>
              {i === 0 ? "Live" : `View ${i}`}
            </button>
          ))}
        </div>
      )}
    </div>
  );
});

export default ClipPlayer;
