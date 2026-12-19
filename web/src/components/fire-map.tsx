"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Run, Scenario, SiteLayers } from "@/lib/api";
import { describeCell, drawBase, drawFrame, type Marks } from "@/lib/mapdraw";

type Props = {
  layers: SiteLayers;
  scenario: Scenario;
  run: Run;
  step: number;
  marks?: Marks;
  /** Show only this square window of the sheet (top-left cell and side, in cells). */
  view?: { row: number; col: number; size: number } | null;
  /** Called with the cell under a click, for placing a second fire. */
  onPick?: (cell: [number, number]) => void;
  label: string;
};

/** One printing of the map sheet: the same ground and the same fire, under one response. */
export function FireMap({ layers, scenario, run, step, marks, view, onPick, label }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const whole = useRef<HTMLCanvasElement | null>(null);       // the full sheet, drawn off screen when a window is shown
  const side = view ? view.size : layers.cols;
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<string[] | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Whole device pixels per cell, so cell edges stay crisp.
  const px = useMemo(() => {
    if (!width) return 0;
    const dpr = typeof window === "undefined" ? 1 : Math.min(window.devicePixelRatio || 1, 2);
    return Math.min(30, Math.max(3, Math.round((width * dpr) / side)));
  }, [width, side]);

  const base = useMemo(() => (px ? drawBase(layers, px) : null), [layers, px]);

  useEffect(() => {
    const cv = canvas.current;
    if (!cv || !base || !px) return;
    const w = (view ? view.size : layers.cols) * px, h = (view ? view.size : layers.rows) * px;
    if (cv.width !== w || cv.height !== h) {
      cv.width = w;
      cv.height = h;
    }
    if (!view) {
      drawFrame(cv.getContext("2d")!, base, layers, scenario, run, step, px, marks);
      return;
    }
    const off = whole.current ?? (whole.current = document.createElement("canvas"));
    if (off.width !== layers.cols * px) {
      off.width = layers.cols * px;
      off.height = layers.rows * px;
    }
    drawFrame(off.getContext("2d")!, base, layers, scenario, run, step, px, marks);
    const g = cv.getContext("2d")!;
    g.clearRect(0, 0, w, h);
    g.drawImage(off, view.col * px, view.row * px, w, h, 0, 0, w, h);
  }, [base, px, layers, scenario, run, step, marks, view]);

  function cellAt(e: React.PointerEvent | React.MouseEvent): [number, number] | null {
    const cv = canvas.current;
    if (!cv) return null;
    const box = cv.getBoundingClientRect();
    const c = (view ? view.col : 0) + Math.floor(((e.clientX - box.left) / box.width) * (view ? view.size : layers.cols));
    const r = (view ? view.row : 0) + Math.floor(((e.clientY - box.top) / box.height) * (view ? view.size : layers.rows));
    return r >= 0 && r < layers.rows && c >= 0 && c < layers.cols ? [r, c] : null;
  }

  return (
    <div ref={wrap} className="min-w-0">
      <div className="neatline bg-paper">
        <canvas
          ref={canvas}
          role="img"
          aria-label={label}
          className={`block aspect-square w-full ${onPick ? "cursor-crosshair" : ""}`}
          onPointerMove={(e) => {
            const cell = cellAt(e);
            setHover(cell ? describeCell(layers, scenario, run, step, cell[0], cell[1]) : null);
          }}
          onPointerLeave={() => setHover(null)}
          onClick={(e) => {
            const cell = cellAt(e);
            if (cell && onPick) onPick(cell);
          }}
        />
      </div>
      <p className="t-narrow mt-2 h-5 truncate text-[13px] text-ink-soft" aria-live="off">
        {hover ? hover.join(". ") + "." : "\u00a0"}
      </p>
    </div>
  );
}
