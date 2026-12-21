import {
  AudioLines,
  Activity,
  Fingerprint,
  Grid3X3,
  Layers3,
  ChevronRight,
  ShieldCheck,
  FileCode2,
} from "lucide-react";
import type { Summary, Values } from "../services/api";
import { display } from "../lib/utils";

export const methods = [
  [
    AudioLines,
    "Noise residual",
    "Trace fine detail and high-frequency noise.",
    "residual",
    "Noise heatmap",
    "Residual histogram · −32 to +32",
  ],
  [
    Activity,
    "Frequency (FFT)",
    "Find repeating patterns in the frequency spectrum.",
    "fft",
    "FFT spectrum",
    "Radial spectrum · 0 to 0.5 cycles/px",
  ],
  [
    Fingerprint,
    "Camera (PRNU)",
    "Compare sensor traces with camera references.",
    "camera",
    "Query residual",
    "Mean correlation by tile row",
  ],
  [
    Grid3X3,
    "Interpolation",
    "Check neighboring pixels for resampling patterns.",
    "edges",
    "Prediction error",
    "Prediction error by column phase",
  ],
  [
    Layers3,
    "Diffusion",
    "Compare the image with a model reconstruction.",
    "diffusion",
    "32 × 32 difference",
    "Mean error by thumbnail column",
  ],
] as const;

export function Stats({ values }: { values: Values }) {
  return (
    <dl className="stats">
      {Object.entries(values).map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{display(value)}</dd>
        </div>
      ))}
    </dl>
  );
}
const guidance: Record<string, string> = {
  "Possible JPEG blocking":
    "Zoom in on flat surfaces. Increase compression smoothing slightly if you see a grid.",
  "Fine noise or grain":
    "Try gentle bilateral noise reduction on smooth areas. Protect textured materials.",
  "Uneven texture or detailed scene":
    "Compare similar surfaces. Brush only the patches that look unusually smooth or rough.",
  "Low edge definition":
    "Try a small increase in edge clarity. Sharpening cannot recover lost information.",
  "Dark exposure":
    "Lift shadows on obscured areas while keeping bright surfaces protected.",
  "Bright exposure":
    "Lower highlights gently. Clipped pixels may have no recoverable detail.",
  "Check edges for ringing":
    "Look for halos around sharp outlines. If visible, lower edge clarity and apply mild smoothing to the halo.",
  "Check color speckling":
    "Zoom in to confirm colored dots. Apply noise reduction only where needed.",
};
export function Defects({ summary }: { summary: Summary }) {
  const { findings, measurements } = summary.defects;
  return (
    <section className="panel stack">
      <h3>Visible quality</h3>
      {findings.length ? (
        <ul>
          {findings.map((item) => (
            <li key={item}>
              {item}
              <small>{guidance[item]}</small>
            </li>
          ))}
        </ul>
      ) : (
        <p>No strong signs of visible defects.</p>
      )}
      <small>
        Review these areas before correcting them. Natural detail and
        intentional lighting can trigger the same findings.
      </small>
      <details>
        <summary>
          <ChevronRight />
          Quality measurements
        </summary>
        <Stats values={measurements} />
      </details>
    </section>
  );
}
export function Provenance({ summary }: { summary: Summary }) {
  const {
    metadata,
    c2pa_status,
    watermark_verification_status,
    verification_details: info,
  } = summary.provenance;
  return (
    <section className="panel stack">
      <h3>
        <ShieldCheck />
        Source information
      </h3>
      <Stats
        values={{
          "Content credentials (C2PA)": c2pa_status,
          "Google AI watermark": watermark_verification_status,
          "AI terms in file": info.markers.join(", ") || "None found",
          ...(info.issuer ? { Issuer: info.issuer } : {}),
        }}
      />
      {info.actions?.map((a, i) => (
        <small key={i}>{a}</small>
      ))}
      <small>{info.note}</small>
      <details>
        <summary>
          <FileCode2 />
          Image metadata
        </summary>
        <Stats values={metadata} />
      </details>
    </section>
  );
}
