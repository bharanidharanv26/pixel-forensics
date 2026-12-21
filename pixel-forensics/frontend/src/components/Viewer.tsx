import { useState, useRef, type PointerEvent, type ReactNode } from "react";
import { Maximize2, Minimize2, ZoomIn, ZoomOut, RotateCcw } from "lucide-react";
import { Button } from "./ui/button";

export function Viewer({
  src,
  second,
  side = false,
  children,
  paint = false,
}: {
  src: string;
  second?: string;
  side?: boolean;
  children?: ReactNode;
  paint?: boolean;
}) {
  const [zoom, setZoom] = useState(1),
    [pos, setPos] = useState([0, 0]),
    [full, setFull] = useState(false),
    [split, setSplit] = useState(50);
  const start = useRef<number[] | null>(null);
  function down(e: PointerEvent<HTMLDivElement>) {
    if (paint) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    start.current = [e.clientX - pos[0], e.clientY - pos[1]];
  }
  function move(e: PointerEvent<HTMLDivElement>) {
    if (!start.current) return;
    setPos([e.clientX - start.current[0], e.clientY - start.current[1]]);
  }
  const transform = `translate(${pos[0]}px,${pos[1]}px) scale(${zoom})`;
  const image = (url: string, after = false) => (
    <div
      className="viewport"
      onPointerDown={down}
      onPointerMove={move}
      onLostPointerCapture={() => (start.current = null)}
      onPointerUp={() => (start.current = null)}
      onPointerCancel={() => (start.current = null)}
    >
      <div className="plane" style={{ transform }}>
        <img
          src={url}
          draggable={false}
          alt={after ? "Restored" : "Image view"}
        />
        {!after && children}
        {second && !side && (
          <img
            draggable={false}
            className="over"
            src={second}
            style={{ clipPath: `inset(0 0 0 ${split}%)` }}
            alt="Restored"
          />
        )}
        {second && !side && (
          <div
            className="divider"
            style={{ left: split + "%" }}
            onPointerDown={(e) => {
              e.stopPropagation();
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerMove={(e) => {
              if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                const b =
                  e.currentTarget.parentElement!.getBoundingClientRect();
                setSplit(
                  Math.max(
                    0,
                    Math.min(100, ((e.clientX - b.left) * 100) / b.width),
                  ),
                );
              }
            }}
          />
        )}
      </div>
    </div>
  );
  return (
    <div className={"viewer " + (full ? "expanded" : "")}>
      <div className="row tools">
        <Button
          size="icon"
          variant="ghost"
          aria-label="Zoom out"
          onClick={() => setZoom(Math.max(0.25, zoom / 1.25))}
        >
          <ZoomOut />
        </Button>
        <small>{Math.round(zoom * 100)}%</small>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Zoom in"
          onClick={() => setZoom(Math.min(16, zoom * 1.25))}
        >
          <ZoomIn />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Fit image"
          onClick={() => {
            setZoom(1);
            setPos([0, 0]);
          }}
        >
          <RotateCcw />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Expand or collapse view"
          onClick={() => setFull(!full)}
        >
          {full ? <Minimize2 /> : <Maximize2 />}
        </Button>
      </div>
      <div className="panes">
        {image(src)}
        {second && side && image(second, true)}
      </div>
      {second && (
        <div className="bar tools">
          <small>Original</small>
          {!side && (
            <input
              type="range"
              aria-label="Comparison position"
              value={split}
              onChange={(e) => setSplit(+e.target.value)}
            />
          )}
          <small>Restored</small>
        </div>
      )}
    </div>
  );
}
