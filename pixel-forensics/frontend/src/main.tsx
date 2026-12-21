import { createRoot } from "react-dom/client";
import { useEffect, useState, useRef, lazy, Suspense } from "react";
import {
  CircleHelp,
  X,
  ArrowLeft,
  LoaderCircle,
  Download,
  SlidersHorizontal,
  ScanSearch,
  TextSearch,
  Focus,
  Scan,
} from "lucide-react";
import {
  base,
  png,
  downloadRecord,
  processImage,
  useURL,
  type Manifest,
  type Method,
  type Summary,
  type Scan as Investigation,
  type Source,
} from "./services/api";
import Landing from "./pages/Landing";
import { Viewer } from "./components/Viewer";
import { useEditor } from "./stores/editor";
import "@fontsource-variable/manrope";
import "@fontsource-variable/inter";
import "./style.css";
const Analysis = lazy(() => import("./pages/Analysis"));
const Studio = lazy(() => import("./pages/Studio"));

function Help() {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button
        className="help"
        onClick={() => dialog.current?.showModal()}
        aria-label="How it works"
      >
        <CircleHelp />
        <span>How it works</span>
      </button>
      <dialog ref={dialog}>
        <div className="stack">
          <div className="bar">
            <h2>How it works</h2>
            <button aria-label="Close" onClick={() => dialog.current?.close()}>
              <X />
            </button>
          </div>
          <h3>Check the original</h3>
          <p>
            Upload a still JPEG, PNG or WebP up to 20 MiB and 12.5 megapixels.
            Add camera references in Scan options before uploading if you want a
            sensor comparison.
          </p>
          <p>
            Review each map alongside your original. Noise, repetition and
            reconstruction error can also occur in camera photos. No single test
            proves an image is real or AI-generated.
          </p>
          <h3>Download the cleaned copy</h3>
          <p>
            The app automatically adjusts noise, edges and lighting based on
            visible quality. Compare with the original and download a new PNG.
            Use manual adjustments to brush over specific areas and protect
            important details.
          </p>
          <small>
            The server processes each upload temporarily. No image history is
            saved. Starting over or refreshing clears your results. Keep the
            original for any embedded credentials and watermarks.
          </small>
        </div>
      </dialog>
    </>
  );
}

function App() {
  const [file, setFile] = useState<File>(),
    [scan, setScan] = useState<Investigation>(),
    [restore, setRestore] = useState(false);
  const [task, setTask] = useState(""),
    [error, setError] = useState(""),
    [google, setGoogle] = useState(false);
  const [summary, setSummary] = useState<Summary>();
  const [copy, setCopy] = useState<{ image: Blob; manifest: Manifest }>();
  const [cleanupError, setCleanupError] = useState("");
  const [details, setDetails] = useState(false);
  const cleaned = useURL(copy?.image);
  const current = useRef<AbortController | null>(null);
  const url = useURL(file);
  useEffect(() => {
    fetch(`${base}/api/capabilities`)
      .then((r) => r.json())
      .then((c) => setGoogle(c.GOOGLE === true))
      .catch(() => {});
  }, []);
  function reset() {
    current.current?.abort();
    useEditor.getState().reset();
    setFile(undefined);
    setScan(undefined);
    setSummary(undefined);
    setCopy(undefined);
    setCleanupError("");
    setDetails(false);
    setRestore(false);
    setTask("");
    setError("");
    window.scrollTo(0, 0);
  }
  function phase(second: boolean) {
    setRestore(second);
    window.scrollTo(0, 0);
  }
  async function start(image: File, refs: File[], consent: boolean) {
    reset();
    const controller = new AbortController();
    current.current = controller;
    setFile(image);
    setTask("Reading your image");
    const body = new FormData();
    body.set("file", image);
    body.set(
      "settings",
      JSON.stringify({ verify_google: consent, auto_restore: true }),
    );
    refs.forEach((ref) => body.append("references", ref));
    let source: Source;
    const results: Method[] = [];
    try {
      await processImage("investigate", body, controller.signal, (ev) => {
        if (controller.signal.aborted) return;
        if (ev.type === "source") source = ev;
        if (ev.type === "progress") setTask(ev.task);
        if (ev.type === "assessment") setSummary(ev.summary);
        if (ev.type === "restored")
          setCopy({ image: png(ev.image), manifest: ev.manifest });
        if (ev.type === "cleanup_error") setCleanupError(ev.message);
        if (ev.type === "module") results.push(ev.module);
        if (ev.type === "complete")
          setScan({ source, modules: results, summary: ev.summary });
      });
    } catch (err) {
      if (!controller.signal.aborted) {
        setError((err as Error).message);
      }
    }
  }
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="logo" onClick={reset}>
            <span>
              <Scan />
              <i />
            </span>
            Pixel Forensics
          </button>
          <Help />
        </div>
      </header>
      {!file ? (
        <Landing start={start} google={google} error={error} />
      ) : (
        <main className="wrap work stack">
          <div className="bar filename">
            <button onClick={reset}>
              <ArrowLeft />
              {summary || error ? "New image" : "Cancel"}
            </button>
            <small>
              {file.name}
              {scan && ` · ${scan.source.width} × ${scan.source.height}`}
            </small>
          </div>
          {error && <p role="alert">{error}</p>}
          {!summary && !error && (
            <section className="panel pending">
              {url && <img src={url} alt="Uploaded original" />}
              <div className="stack">
                <h2>Checking your image</h2>
                <p role="status" className="row">
                  <LoaderCircle className="animate-spin" />
                  {task}…
                </p>
                <small>
                  Model loading can take a moment on the first scan.
                </small>
              </div>
            </section>
          )}
          {summary && (
            <div hidden={restore}>
              <section className="quick">
                <div className="panel stack assessment">
                  <h3>
                    <ScanSearch />
                    AI check · Original upload
                  </h3>
                  <h1 aria-live="polite">{summary.assessment}</h1>
                  <dl className="explanation">
                    <div>
                      <dt>
                        <TextSearch />
                        Why this result?
                      </dt>
                      <dd>{summary.reason}</dd>
                    </div>
                    <div>
                      <dt>
                        <Focus />
                        {summary.scope_title}
                      </dt>
                      <dd>{summary.scope}</dd>
                    </div>
                  </dl>
                  <small>{summary.warning}</small>
                  {cleaned && copy ? (
                    <div className="stack actions">
                      <a
                        className="primary"
                        download="cleaned.png"
                        href={cleaned}
                      >
                        <Download />
                        Download cleaned PNG
                      </a>
                      <small>
                        {copy.manifest.changed_pixels === 0 &&
                          "No pixels changed. "}
                        Keep the original for its credentials and watermarks.
                      </small>
                    </div>
                  ) : cleanupError ? (
                    <p role="alert">{cleanupError}</p>
                  ) : (
                    !error && (
                      <p role="status" className="row">
                        <LoaderCircle className="animate-spin" />
                        Cleaning up your image…
                      </p>
                    )
                  )}
                </div>
                <Viewer src={url} second={cleaned || undefined} />
              </section>
            </div>
          )}
          {scan ? (
            <Suspense fallback={<p>Opening tools…</p>}>
              <div hidden={restore}>
                <div className="bar quickTools">
                  <button className="outlineBtn" onClick={() => phase(true)}>
                    <SlidersHorizontal />
                    Manual adjustments
                  </button>
                  <button onClick={() => downloadRecord(scan, copy?.manifest)}>
                    <Download />
                    Source record
                  </button>
                  <button
                    onClick={() => setDetails(!details)}
                    aria-expanded={details}
                  >
                    {details ? "Hide analysis" : "Show detailed analysis"}
                  </button>
                </div>
                {details && <Analysis scan={scan} url={url} />}
              </div>
              <div hidden={!restore}>
                <Studio
                  scan={scan}
                  file={file}
                  url={url}
                  back={() => phase(false)}
                />
              </div>
            </Suspense>
          ) : (
            summary &&
            !error && (
              <small role="status">
                <LoaderCircle className="animate-spin" />
                Finishing detailed analysis · {task}
              </small>
            )
          )}
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
