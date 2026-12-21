import { createRoot } from "react-dom/client";
import { useEffect, useState, useRef, lazy, Suspense } from "react";
import {
  CircleHelp,
  X,
  ArrowLeft,
  LoaderCircle,
  Check,
  Scan,
} from "lucide-react";
import {
  base,
  processImage,
  useURL,
  type Method,
  type Scan as Investigation,
  type Source,
} from "./services/api";
import Landing from "./pages/Landing";
import { methods } from "./components/Common";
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
          <h3>1 · Investigate</h3>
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
          <h3>2 · Restore</h3>
          <p>
            Brush over areas to correct and protect details you want to keep.
            Compare the result, then download a new PNG and the source record.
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
    [modules, setModules] = useState<Method[]>([]),
    [error, setError] = useState(""),
    [google, setGoogle] = useState(false);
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
    setModules([]);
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
    body.set("settings", JSON.stringify({ verify_google: consent }));
    refs.forEach((ref) => body.append("references", ref));
    let source: Source;
    const results: Method[] = [];
    try {
      await processImage("investigate", body, controller.signal, (ev) => {
        if (controller.signal.aborted) return;
        if (ev.type === "source") source = ev;
        if (ev.type === "progress") setTask(ev.task);
        if (ev.type === "module") {
          results.push(ev.module);
          setModules([...results]);
        }
        if (ev.type === "complete")
          setScan({ source, modules: results, summary: ev.summary });
      });
    } catch (err) {
      if (!controller.signal.aborted) {
        reset();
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
          <nav aria-label="Phases">
            <button
              aria-current={!restore ? "step" : undefined}
              disabled={!scan}
              onClick={() => phase(false)}
            >
              <b>{restore ? <Check /> : 1}</b>Investigate
            </button>
            <span />
            <button
              aria-current={restore ? "step" : undefined}
              disabled={!scan}
              onClick={() => phase(true)}
            >
              <b>2</b>Restore
            </button>
          </nav>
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
              {scan ? "New image" : "Cancel"}
            </button>
            <small>
              {file.name}
              {scan && ` · ${scan.source.width} × ${scan.source.height}`}
            </small>
          </div>
          {!scan ? (
            <section className="panel pending">
              {url && <img src={url} alt="Uploaded original" />}
              <div className="stack">
                <h2>Investigating image</h2>
                {methods.map(([Icon, name], i) => (
                  <div
                    className={"bar " + (i === modules.length ? "current" : "")}
                    key={name}
                  >
                    <span className="row">
                      <Icon />
                      {name}
                    </span>
                    {modules[i] ? (
                      modules[i].status === "completed" ? (
                        <Check />
                      ) : (
                        <small>{modules[i].status}</small>
                      )
                    ) : i === modules.length ? (
                      <LoaderCircle className="animate-spin" />
                    ) : null}
                  </div>
                ))}
                <p role="status">{task}…</p>
                <small>
                  Model loading can take a moment on the first scan.
                </small>
              </div>
            </section>
          ) : (
            <Suspense fallback={<p>Opening results…</p>}>
              <div hidden={restore}>
                <Analysis scan={scan} url={url} next={() => phase(true)} />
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
          )}
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
