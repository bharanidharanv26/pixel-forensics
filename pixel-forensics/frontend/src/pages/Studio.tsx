import { useState, useRef, useEffect, type PointerEvent } from "react";
import {
  Brush,
  Shield,
  Eraser,
  Hand,
  Undo,
  Redo,
  ArrowLeft,
  Download,
  SlidersHorizontal,
  LoaderCircle,
} from "lucide-react";
import { Defects, Stats } from "../components/Common";
import { Viewer } from "../components/Viewer";
import {
  draw,
  useEditor,
  defaults,
  presets,
  type Settings,
  type Stroke,
  type Tool,
} from "../stores/editor";
import {
  processImage,
  useURL,
  png,
  downloadRecord,
  type Manifest,
  type Scan,
  type Source,
} from "../services/api";

const sliders = {
  noise: "Noise reduction",
  detail: "Preserve detail",
  color: "Preserve color",
  deblock: "Compression smoothing",
  texture: "Texture detail",
  edge: "Edge clarity",
  local: "Local contrast",
  brightness: "Brightness",
  contrast: "Contrast",
  highlights: "Highlights",
  shadows: "Shadows",
  warmth: "Warmth",
};
const tools = { Brush, Protect: Shield, Eraser, Pan: Hand };

function Mask({
  source,
  tool,
  size,
}: {
  source: Source;
  tool: Tool;
  size: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const stroke = useRef<Stroke | null>(null);
  const {
    present: { strokes },
    commit,
  } = useEditor();
  useEffect(() => {
    if (canvas.current) draw(canvas.current, strokes);
  }, [strokes]);
  function move(e: PointerEvent<HTMLCanvasElement>) {
    if (!stroke.current || !e.currentTarget.hasPointerCapture(e.pointerId))
      return;
    const b = e.currentTarget.getBoundingClientRect();
    stroke.current.points.push([
      ((e.clientX - b.left) * source.width) / b.width,
      ((e.clientY - b.top) * source.height) / b.height,
    ]);
    draw(e.currentTarget, [...strokes, stroke.current]);
  }
  function finish() {
    if (stroke.current?.points.length)
      commit({ strokes: [...strokes, stroke.current] });
    stroke.current = null;
  }
  return (
    <canvas
      className="mask"
      ref={canvas}
      width={source.width}
      height={source.height}
      style={{ pointerEvents: tool === "Pan" ? "none" : "auto" }}
      onPointerDown={(e) => {
        if (tool === "Pan" || stroke.current) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        stroke.current = { tool, size, points: [] };
        move(e);
      }}
      onPointerMove={move}
      onPointerUp={finish}
      onLostPointerCapture={finish}
      onPointerCancel={finish}
    />
  );
}

async function selection(source: Source, strokes: Stroke[]) {
  const canvas = document.createElement("canvas");
  canvas.width = source.width;
  canvas.height = source.height;
  draw(canvas, strokes);
  const ctx = canvas.getContext("2d")!;
  ctx.globalCompositeOperation = "destination-over";
  ctx.fillStyle = "black";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (strokes.some((s) => s.tool === "Brush")) {
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    let blue = false;
    for (let j = 0; j < pixels.length; j += 4)
      if (!pixels[j] && pixels[j + 2]) {
        blue = true;
        break;
      }
    if (!blue)
      throw Error(
        "No blue selection remains. Brush an area or clear the mask before restoring.",
      );
  }
  const blob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, "image/png"),
  );
  if (!blob) throw Error("Could not encode the mask.");
  return blob;
}
type Output = {
  image: Blob;
  difference: Blob;
  manifest: Manifest;
  state: { settings: Settings; strokes: Stroke[] };
};

export default function Studio({
  scan,
  file,
  url,
  back,
}: {
  scan: Scan;
  file: File;
  url: string;
  back: () => void;
}) {
  const { source, summary } = scan;
  const [tool, setTool] = useState<Tool>("Brush"),
    [size, setSize] = useState(Math.max(2, Math.round(source.width * 0.05)));
  const [view, setView] = useState("Mask"),
    [out, setOutput] = useState<Output>();
  const [busy, setBusy] = useState(""),
    [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const editor = useEditor(),
    { settings: s, strokes } = editor.present;
  const restored = useURL(out?.image),
    difference = useURL(out?.difference);
  const current = out?.state === editor.present;
  useEffect(() => () => request.current?.abort(), []);
  function change(patch: Partial<Settings>) {
    editor.commit({ settings: { ...s, mode: "Custom", ...patch } });
  }
  async function run() {
    const controller = new AbortController();
    request.current = controller;
    setError("");
    setBusy("Preparing image");
    try {
      const body = new FormData();
      body.set("file", file);
      body.set("settings", JSON.stringify(s));
      if (strokes.length)
        body.set("mask", await selection(source, strokes), "mask.png");
      await processImage("restore", body, controller.signal, (ev) => {
        if (controller.signal.aborted) return;
        if (ev.type === "progress") setBusy(ev.task);
        if (ev.type === "restored") {
          setOutput({
            image: png(ev.image),
            difference: png(ev.difference),
            manifest: ev.manifest,
            state: editor.present,
          });
          setView("Compare");
          document.querySelector(".studio")?.scrollIntoView({ block: "start" });
        }
      });
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  const selected = strokes.some((s) => s.tool === "Brush");
  return (
    <section className="stack">
      <div className="bar">
        <h1>Restore image</h1>
        <button onClick={back}>
          <ArrowLeft />
          View all five analyses
        </button>
      </div>
      <div className="studio">
        <div className="stack">
          <div className="row tabs">
            {[
              "Mask",
              "Original",
              "Compare",
              "Side by side",
              "Restored",
              "Difference",
            ].map((v, i) => (
              <button
                key={v}
                aria-pressed={view === v}
                disabled={i > 1 && !out}
                onClick={() => setView(v)}
              >
                {v}
              </button>
            ))}
          </div>
          <Viewer
            src={
              view === "Difference"
                ? difference
                : view === "Restored"
                  ? restored
                  : url
            }
            second={
              ["Compare", "Side by side"].includes(view) ? restored : undefined
            }
            side={view === "Side by side"}
            paint={view === "Mask" && tool !== "Pan"}
          >
            {view === "Mask" && (
              <Mask source={source} tool={tool} size={size} />
            )}
          </Viewer>
          {view === "Difference" && (
            <small>
              Absolute channel change, brightened 12×. Black areas are unchanged
              or below display resolution.
            </small>
          )}
          {out && (
            <div className="panel stack output">
              <div className="bar">
                <h3>
                  {current
                    ? "Restored image"
                    : "Last result · adjustments changed"}
                </h3>
                <small>
                  {out.manifest.changed_pixels.toLocaleString()} pixels changed
                </small>
              </div>
              <div className="row">
                <a className="primary" href={restored} download="restored.png">
                  <Download />
                  Download restored PNG
                </a>
                <button
                  className="outlineBtn"
                  onClick={() => downloadRecord(scan, out.manifest)}
                >
                  Download source record
                </button>
                <a href={url} download={file.name}>
                  Original file
                </a>
              </div>
              <small>
                Keep the original for its signatures and watermarks. Editing can
                affect hidden signals. This PNG records its source hash and
                corrections.
              </small>
              <details>
                <summary>Change from original · up to 1024 px</summary>
                <Stats values={out.manifest.metrics} />
              </details>
              <details>
                <summary>Five forensic findings · original image</summary>
                <div className="stack">
                  {scan.modules.map((m) => (
                    <div key={m.module_name}>
                      <strong>{m.module_name}</strong>
                      <p>{m.finding}</p>
                    </div>
                  ))}
                  <button onClick={back}>
                    <ArrowLeft />
                    Review visualizations and metadata
                  </button>
                </div>
              </details>
            </div>
          )}
          <div className="panel stack">
            <div className="bar">
              <h3>Choose an area</h3>
              <div className="row">
                <button
                  aria-label="Undo"
                  disabled={!editor.past.length}
                  onClick={editor.undo}
                >
                  <Undo />
                </button>
                <button
                  aria-label="Redo"
                  disabled={!editor.future.length}
                  onClick={editor.redo}
                >
                  <Redo />
                </button>
                <button
                  onClick={() => {
                    editor.commit({ strokes: [] });
                    setView("Mask");
                  }}
                >
                  Clear mask
                </button>
              </div>
            </div>
            <div className="row tabs">
              {(Object.keys(tools) as Tool[]).map((k) => {
                const Icon = tools[k];
                return (
                  <button
                    key={k}
                    aria-pressed={tool === k && view === "Mask"}
                    onClick={() => {
                      setTool(k);
                      setView("Mask");
                    }}
                  >
                    <Icon />
                    {k}
                  </button>
                );
              })}
            </div>
            <label>
              Brush size · {size}px
              <input
                type="range"
                min={1}
                max={Math.max(20, source.width / 3)}
                value={size}
                onChange={(e) => setSize(+e.target.value)}
              />
            </label>
            <small>
              Brush in blue to edit only those pixels. Protect in red to keep
              details unchanged. With no blue selection, all unprotected pixels
              are adjusted.
            </small>
          </div>
          <Defects summary={summary} />
        </div>
        <aside className="panel controls stack">
          <div className="bar">
            <h3>
              <SlidersHorizontal />
              Adjustments
            </h3>
            <button onClick={() => change(defaults)}>Reset</button>
          </div>
          <label>
            Intensity
            <select
              value={s.mode}
              onChange={(e) => {
                const mode = e.target.value;
                change(
                  mode === "Custom"
                    ? { mode }
                    : { ...defaults, ...presets[mode], mode },
                );
              }}
            >
              {[...Object.keys(presets), "Custom"].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            Denoiser
            <select
              value={s.filter}
              onChange={(e) => change({ filter: e.target.value })}
            >
              {[
                "Bilateral",
                "Non-local means",
                "Median",
                "Gaussian",
                "Wavelet",
              ].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          {(Object.keys(sliders) as (keyof typeof sliders)[]).map((k) => {
            const signed = [
              "brightness",
              "contrast",
              "warmth",
              "highlights",
              "shadows",
            ].includes(k);
            return (
              <label key={k}>
                <span className="bar">
                  {sliders[k]}
                  <b>{s[k]}</b>
                </span>
                <input
                  aria-label={sliders[k]}
                  type="range"
                  min={signed ? -50 : 0}
                  max={signed ? 50 : 100}
                  value={s[k]}
                  onChange={(e) => change({ [k]: +e.target.value })}
                />
              </label>
            );
          })}
          <small>
            Applies to:{" "}
            {selected
              ? "blue selection only"
              : strokes.length
                ? "all unprotected pixels"
                : "whole image"}
            . Each pass starts from the original.
          </small>
          <button className="primary" disabled={!!busy} onClick={run}>
            {busy ? (
              <>
                <LoaderCircle className="animate-spin" />
                {busy}…
              </>
            ) : (
              "Restore image"
            )}
          </button>
          {error && <p role="alert">{error}</p>}
        </aside>
      </div>
    </section>
  );
}
