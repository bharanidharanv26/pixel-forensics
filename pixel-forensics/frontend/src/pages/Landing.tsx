import {
  ArrowUpRight,
  Upload,
  ShieldCheck,
  ChevronsLeftRight,
  Settings2,
  ArrowRight,
  ScanLine,
} from "lucide-react";
import { useState, useRef } from "react";
import { methods } from "../components/Common";
import { accept, validate } from "../services/api";

export default function Landing({
  start,
  google,
  error,
}: {
  start: (file: File, refs: File[], consent: boolean) => void;
  google: boolean;
  error: string;
}) {
  const picker = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false),
    [split, setSplit] = useState(53),
    [i, setIndex] = useState(0);
  const [refs, setRefs] = useState<File[]>([]),
    [consent, setConsent] = useState(false),
    [message, setMessage] = useState("");
  const [Icon, title, , image, label] = methods[i];
  function choose(file?: File) {
    if (!file) return;
    try {
      validate([file, ...refs]);
      start(file, refs, consent);
    } catch (err) {
      setMessage((err as Error).message);
    }
  }
  async function sample() {
    try {
      const response = await fetch("/range.webp");
      if (!response.ok) throw Error();
      choose(
        new File([await response.blob()], "mountains.webp", {
          type: "image/webp",
        }),
      );
    } catch {
      setMessage("Sample unavailable. Choose an image from your device.");
    }
  }
  return (
    <main className="wrap home">
      <div className="hero">
        <section className="intro">
          <div className="eyebrow">
            <ScanLine />
            AI image check
          </div>
          <h1>
            Is this image
            <br />
            <em>AI-generated?</em>
          </h1>
          <p>
            Upload a photo to check for signs of AI editing or generation. Get
            an estimate and a cleaned-up copy automatically.
          </p>
          <input
            hidden
            type="file"
            ref={picker}
            aria-label="Select image"
            accept={accept}
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <button
            className={"drop " + (drag ? "drag" : "")}
            onClick={() => picker.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              choose(e.dataTransfer.files[0]);
            }}
          >
            <span className="primary">
              <Upload />
              Upload image
            </span>
            <span>
              {drag ? "Drop to investigate" : "or drag and drop here"}
            </span>
            <small>
              JPEG, PNG or WebP <b>·</b> up to 20 MB
            </small>
          </button>
          <div className="bar options">
            <small>
              <ShieldCheck />
              Original stays intact
            </small>
            <details>
              <summary>
                <Settings2 />
                Scan options{refs.length ? ` (${refs.length})` : ""}
              </summary>
              <div className="stack panel">
                <label>
                  Camera references (optional)
                  <input
                    type="file"
                    multiple
                    accept={accept}
                    onChange={(e) => {
                      const files = Array.from(e.target.files || []);
                      try {
                        if (files.length > 16)
                          throw Error("Choose up to 16 reference images.");
                        validate(files);
                        setRefs(files);
                        setMessage("");
                      } catch (err) {
                        setRefs([]);
                        e.target.value = "";
                        setMessage((err as Error).message);
                      }
                    }}
                  />
                </label>
                <small>
                  For PRNU comparison, select at least 3 distinct, evenly lit
                  photos of the same size from one camera before uploading your
                  main image. Maximum 79 MiB combined.
                </small>
                {google && (
                  <label className="row">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                    />
                    Send this original to Google for a watermark check
                  </label>
                )}
              </div>
            </details>
          </div>
          {(message || error) && <p role="alert">{message || error}</p>}
        </section>
        <figure className="sample">
          <figcaption className="bar">
            <span>
              <Icon />
              {title}
            </span>
            <button onClick={sample}>
              Try sample <ArrowUpRight />
            </button>
          </figcaption>
          <div className="split">
            <img src="/range.webp" alt="Mountain valley" />
            <img
              src={`/${image}.webp`}
              alt={label}
              style={{ clipPath: `inset(0 0 0 ${split}%)` }}
            />
            <b style={{ left: split + "%" }}>
              <ChevronsLeftRight />
            </b>
            <input
              type="range"
              aria-label="Reveal sample analysis"
              value={split}
              onChange={(e) => setSplit(+e.target.value)}
            />
            <span>Original</span>
            <span>{label}</span>
          </div>
          <figcaption className="bar">
            <small>Drag the slider to compare</small>
            <div className="row">
              <button
                aria-label="Previous analysis"
                onClick={() => setIndex((i + 4) % 5)}
              >
                <ArrowRight className="rotate-180" />
              </button>
              <small className="mono">0{i + 1} / 05</small>
              <button
                aria-label="Next analysis"
                onClick={() => setIndex((i + 1) % 5)}
              >
                <ArrowRight />
              </button>
            </div>
          </figcaption>
        </figure>
      </div>
    </main>
  );
}
