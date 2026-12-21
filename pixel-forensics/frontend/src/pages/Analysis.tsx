import { useState } from "react";
import { ArrowRight, Download, ScanSearch } from "lucide-react";
import { Defects, Provenance, Stats, methods } from "../components/Common";
import Chart from "../components/Chart";
import { Viewer } from "../components/Viewer";
import { downloadRecord, type Scan, type Method } from "../services/api";

function Evidence({
  module: m,
  index,
  url,
}: {
  module: Method;
  index: number;
  url: string;
}) {
  const names = Object.keys(m.views);
  const [view, set] = useState(
    names.includes("Heatmap") && index === 0
      ? "Heatmap"
      : names.includes("Difference")
        ? "Difference"
        : names[0],
  );
  const image = view ? `data:image/png;base64,${m.views[view]}` : "";
  return (
    <div className="panel stack">
      <div className="bar">
        <h3>{m.module_name}</h3>
        <small>
          {m.status === "insufficient"
            ? "Insufficient reference data"
            : m.status}{" "}
          · {m.processing_time_ms} ms
        </small>
      </div>
      <div className="pair">
        <div className="stack">
          <strong>Original upload</strong>
          <Viewer src={url} />
        </div>
        {image && (
          <div className={"stack " + (index === 4 ? "thumbnail" : "")}>
            <div className="row tabs">
              {names.map((key) => (
                <button
                  aria-pressed={key === view}
                  key={key}
                  onClick={() => set(key)}
                >
                  {key}
                </button>
              ))}
              <a
                aria-label="Download visualization"
                href={image}
                download={`${m.module_name}-${view}.png`}
              >
                <Download />
              </a>
            </div>
            <Viewer key={view} src={image} />
          </div>
        )}
      </div>
      <p className="finding">{m.finding}</p>
      {!!Object.keys(m.measurements.values).length && (
        <Stats values={m.measurements.values} />
      )}
      <div className="pair">
        <div className="stack">
          <strong>How to read this</strong>
          <p>{m.methodology.description}</p>
          <small>{m.limitations.join(" ")}</small>
        </div>
        {!!m.measurements.series.length && (
          <div className="stack">
            <strong>{methods[index][5]}</strong>
            <Chart
              data={m.measurements.series.map(({ x, y }) => ({
                x: index === 0 ? x - 32 : index === 1 ? x / 200 : x,
                y,
              }))}
            />
          </div>
        )}
      </div>
    </div>
  );
}

export default function Analysis({
  scan,
  url,
  next,
}: {
  scan: Scan;
  url: string;
  next: () => void;
}) {
  const [i, setIndex] = useState(0);
  const { summary: s, source, modules } = scan;
  return (
    <section className="stack">
      <div className="bar">
        <h1>Investigation results</h1>
        <button className="primary" onClick={next}>
          Continue to restore <ArrowRight />
        </button>
      </div>
      <div className="panel stack assessment">
        <h3>
          <ScanSearch />
          AI origin assessment
        </h3>
        <h2>{s.assessment}</h2>
        <p>{s.reason}</p>
        <small>{s.warning}</small>
        <details>
          <summary>Experimental classifier · {s.detector}</summary>
          {s.scores ? (
            <>
              <Stats values={s.scores} />
              <small>
                Raw model scores. At a 0.90 artificial threshold, this
                classifier flagged 35 of 122 real images and missed 58 of 123
                generated images in a separate evaluation.
              </small>
            </>
          ) : (
            <p>No model score available. Only source evidence was evaluated.</p>
          )}
        </details>
      </div>
      <div className="bar">
        <h2>Forensic analyses</h2>
        <small>
          Tests 1–4: native center {source.sample.join(" × ")} px · Diffusion:
          32 × 32 px
        </small>
      </div>
      <div className="five tabs">
        {methods.map(([Icon, title], index) => (
          <button
            key={title}
            onClick={() => setIndex(index)}
            aria-pressed={index === i}
          >
            <Icon />
            {title}
          </button>
        ))}
      </div>
      <Evidence module={modules[i]} index={i} url={url} key={i} />
      <div className="pair">
        <Defects summary={s} />
        <Provenance summary={s} />
      </div>
      <div className="bar">
        <button className="outlineBtn" onClick={() => downloadRecord(scan)}>
          <Download />
          Download findings
        </button>
        <button className="primary" onClick={next}>
          Continue to restore <ArrowRight />
        </button>
      </div>
    </section>
  );
}
