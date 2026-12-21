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
            Image analysis & restoration
          </div>
          <h1>
            See beyond
            <br />
            the <em>pixels.</em>
          </h1>
          <p>
            Check an image for signs of AI generation or editing. Explore five
            forensic analyses, then restore visible defects while preserving the
            original.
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
      <section className="examples">
        <h2>Explore the five analyses</h2>
        <div className="five">
          {methods.map(([Symbol, name, text], idx) => (
            <button
              key={name}
              aria-pressed={idx === i}
              onClick={() => {
                setIndex(idx);
                if (window.innerWidth < 850)
                  document
                    .querySelector(".sample")
                    ?.scrollIntoView({ block: "center" });
              }}
            >
              <div className="bar">
                <Symbol />
                <span className="mono">0{idx + 1}</span>
              </div>
              <strong>{name}</strong>
              <p>{text}</p>
            </button>
          ))}
        </div>
      </section>
    </main>
  );
}
