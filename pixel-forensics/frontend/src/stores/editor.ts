import { create } from "zustand";
export const defaults = {
  mode: "Conservative",
  filter: "Bilateral",
  noise: 18,
  detail: 75,
  color: 95,
  deblock: 12,
  texture: 5,
  edge: 8,
  brightness: 0,
  contrast: 0,
  warmth: 0,
  local: 0,
  highlights: 0,
  shadows: 0,
  inpaint: false,
};
export type Settings = typeof defaults;
export type Tool = "Brush" | "Protect" | "Eraser" | "Pan";
export type Stroke = { tool: Tool; size: number; points: number[][] };
type State = { settings: Settings; strokes: Stroke[] };
const initial: State = { settings: defaults, strokes: [] };
export const presets: Record<string, Partial<Settings>> = {
  Conservative: defaults,
  Balanced: {
    noise: 36,
    detail: 65,
    color: 90,
    deblock: 30,
    texture: 18,
    edge: 17,
  },
  Strong: {
    noise: 62,
    detail: 50,
    color: 85,
    deblock: 54,
    texture: 24,
    edge: 27,
  },
};
type Store = {
  past: State[];
  present: State;
  future: State[];
  commit: (patch: Partial<State>) => void;
  undo: () => void;
  redo: () => void;
  reset: () => void;
};
export const useEditor = create<Store>((set) => ({
  past: [],
  present: initial,
  future: [],
  commit: (patch) =>
    set((s) => ({
      past: [...s.past.slice(-49), s.present],
      present: { ...s.present, ...patch },
      future: [],
    })),
  undo: () =>
    set((s) =>
      s.past.length
        ? {
            past: s.past.slice(0, -1),
            present: s.past.at(-1)!,
            future: [s.present, ...s.future],
          }
        : {},
    ),
  redo: () =>
    set((s) =>
      s.future.length
        ? {
            past: [...s.past, s.present],
            present: s.future[0],
            future: s.future.slice(1),
          }
        : {},
    ),
  reset: () => set({ past: [], present: initial, future: [] }),
}));

export function draw(canvas: HTMLCanvasElement, strokes: Stroke[]) {
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (const s of strokes) {
    ctx.globalCompositeOperation =
      s.tool === "Eraser"
        ? "destination-out"
        : s.tool === "Brush"
          ? "destination-over"
          : "source-over";
    ctx.strokeStyle = s.tool === "Protect" ? "#ff0000" : "#0000ff";
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.lineWidth = s.size;
    ctx.beginPath();
    ctx.moveTo(s.points[0][0], s.points[0][1]);
    s.points.forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.lineTo(s.points.at(-1)![0] + 0.01, s.points.at(-1)![1]);
    ctx.stroke();
  }
}
