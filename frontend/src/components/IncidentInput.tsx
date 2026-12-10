import { useState } from "react";
import UploadBox from "./UploadBox";
import SampleLibrary from "./SampleLibrary";

interface Props {
  mode: "review" | "training";
  profileId?: string | null;
  cta: string;
  showDescription?: boolean;
}

export default function IncidentInput(props: Props) {
  const [source, setSource] = useState<"upload" | "samples">("upload");
  return (
    <section className="incident-input" aria-label="Choose incident footage">
      <div className="seg source-switch" role="group" aria-label="Video source">
        <button type="button" aria-pressed={source === "upload"} className={source === "upload" ? "on" : ""} onClick={() => setSource("upload")}>Upload your videos</button>
        <button type="button" aria-pressed={source === "samples"} className={source === "samples" ? "on" : ""} onClick={() => setSource("samples")}>Choose a sample case</button>
      </div>
      {source === "upload" ? <UploadBox {...props} /> : <SampleLibrary mode={props.mode} profileId={props.profileId} />}
    </section>
  );
}
