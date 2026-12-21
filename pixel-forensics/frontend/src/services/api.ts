import { useEffect, useState } from "react";
import type { Settings } from "../stores/editor";

export const base = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export const accept = "image/jpeg,image/png,image/webp";
export function validate(files: File[]) {
  for (const file of files) {
    if (!accept.split(",").includes(file.type))
      throw Error("Choose a JPEG, PNG or WebP image.");
    if (!file.size || file.size > 20 * 1024 ** 2)
      throw Error("Each image must contain data and be at most 20 MiB.");
  }
  if (files.reduce((total, f) => total + f.size, 0) > 79 * 1024 ** 2)
    throw Error("Use up to 79 MiB of images in total.");
}
export type Values = Record<string, number | string>;
export type Method = {
  module_name: string;
  status: string;
  finding: string;
  views: Record<string, string>;
  methodology: { description: string };
  limitations: string[];
  processing_time_ms: number;
  measurements: { values: Values; series: { x: number; y: number }[] };
};
export type Summary = {
  assessment: string;
  reason: string;
  scope_title: string;
  scope: string;
  detector: string;
  warning: string;
  scores?: Record<string, number>;
  defects: { measurements: Values; findings: string[] };
  provenance: {
    metadata: Values;
    c2pa_status: string;
    watermark_verification_status: string;
    verification_details: {
      actions?: string[];
      issuer?: string;
      markers: string[];
      note: string;
    };
  };
};
export type Source = {
  width: number;
  height: number;
  format: string;
  name: string;
  sample: [number, number];
};
export type Scan = { source: Source; modules: Method[]; summary: Summary };
export type Manifest = {
  metrics: Values;
  settings: Settings;
  changed_pixels: number;
  source_sha256: string;
  output_sha256: string;
};
type Event =
  | { type: "progress"; task: string }
  | { type: "error"; message: string }
  | { type: "cleanup_error"; message: string }
  | { type: "assessment"; summary: Summary }
  | ({ type: "source" } & Source)
  | { type: "module"; module: Method }
  | { type: "complete"; summary: Summary }
  | { type: "restored"; image: string; difference: string; manifest: Manifest };

export async function processImage(
  path: "investigate" | "restore",
  body: FormData,
  signal: AbortSignal,
  onEvent: (ev: Event) => void,
) {
  const response = await fetch(`${base}/api/${path}`, {
    method: "POST",
    body,
    signal,
  }).catch(() => {
    throw Error(
      "Cannot reach the image processor. Check your connection and try again.",
    );
  });
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => null);
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : `Image processor returned ${response.status}. Please try again.`,
    );
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    complete = false;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    if (!value.includes("\n")) continue;
    const lines = buffer.split("\n");
    buffer = lines.pop()!;
    for (const line of lines) {
      const ev: Event = JSON.parse(line);
      if (ev.type === "error") throw Error(ev.message);
      if (ev.type === (path === "investigate" ? "complete" : "restored"))
        complete = true;
      onEvent(ev);
    }
  }
  if (!complete)
    throw Error(
      "The image processor disconnected before finishing. Please retry.",
    );
}
export function png(encoded: string) {
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < bytes.length; i++) bytes[i] = binary.charCodeAt(i);
  return new Blob([bytes], { type: "image/png" });
}
export function useURL(blob?: Blob) {
  const [url, set] = useState("");
  useEffect(() => {
    if (!blob) {
      set("");
      return;
    }
    const next = URL.createObjectURL(blob);
    set(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return url;
}
export function downloadRecord(scan: Scan, restoration?: Manifest) {
  const modules = scan.modules.map(({ views, ...m }) => ({
    ...m,
    views: Object.keys(views),
  }));
  const data = JSON.stringify({ ...scan, modules, restoration }, null, 2);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  a.download = "pixel-forensics.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
