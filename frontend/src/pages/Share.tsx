import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Check, Copy, Smartphone, TriangleAlert } from "lucide-react";

/** Classroom entry point: shows a QR code for the URL this site is served from. */
export default function Share() {
  const url = window.location.origin;
  const [svg, setSvg] = useState<string>("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    QRCode.toString(url, { type: "svg", margin: 1, width: 320, color: { dark: "#0b1220", light: "#ffffff" } })
      .then(setSvg)
      .catch(() => setSvg(""));
  }, [url]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked */
    }
  };

  const local = /^(localhost|127\.)/.test(window.location.hostname);
  return (
    <div className="page narrow center">
      <div className="hero-ico"><Smartphone size={28} aria-hidden /></div>
      <h1>Open RefAI on your phone</h1>
      <p className="lede">Point your camera at the code.</p>
      <div className="card share-card">
        <div className="qr" aria-label={`QR code for ${url}`} dangerouslySetInnerHTML={{ __html: svg }} />
        <div className="share-url">
          <a href={url}>{url.replace(/^https?:\/\//, "")}</a>
          <button className="btn small" onClick={copy}>
            {copied ? <><Check size={14} aria-hidden /> Copied</> : <><Copy size={14} aria-hidden /> Copy link</>}
          </button>
        </div>
      </div>
      {local && (
        <p className="note">
          <TriangleAlert size={15} aria-hidden /> This is a localhost address, so phones can't reach it. Open this page via your
          computer's LAN IP (same Wi-Fi) or the deployed Railway URL instead.
        </p>
      )}
    </div>
  );
}
