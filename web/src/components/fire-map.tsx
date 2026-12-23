"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { compass, type Run, type Scenario, type SiteLayers } from "@/lib/api";
import { describeCell, drawBase, drawFrame, type Marks } from "@/lib/mapdraw";

export type Cell = [number, number];
type Props = {
  layers: SiteLayers;
  scenario: Scenario;
  run: Run;
  step: number;
  marks?: Marks;
  /** Show only this square window of the sheet (top-left cell and side, in cells). */
  view?: { row: number; col: number; size: number } | null;
  /** Called with the cell under a click, or with the inspected cell on Enter. Without it, the map only answers questions. */
  onPick?: (cell: Cell) => void;
  /** The inspected cell, when several maps share one. */
  cell?: Cell | null;
  onCell?: (cell: Cell | null) => void;
  /** The margin of a survey sheet: kilometres from the north and west edges, scale, north and wind. */
  collar?: boolean;
  /** The figure that belongs to this map at this moment, in place of the wind when several maps share one wind. */
  figure?: React.ReactNode;
  /** What a click does here, shown until a cell is inspected. */
  hint?: string;
  label: string;
};

const short = (deg: number) => compass(deg).split("-").map((w) => w[0].toUpperCase()).join("");

/** Kilometre marks along one edge, counted from the edge of the whole sheet so they stay true in a close-up. */
function Edge({ from, side, cellM, down }: { from: number; side: number; cellM: number; down?: boolean }) {
  const perKm = 1000 / cellM;
  const first = Math.ceil(from / perKm);
  const marks = Array.from({ length: Math.floor((from + side) / perKm) - first + 1 }, (_, i) => first + i);
  return (
    <div aria-hidden className={`t-num relative text-[0.6875rem] leading-none text-ink-soft ${down ? "w-[18px]" : "h-4"}`}>
      {marks.map((k) => {
        const at = `${((k * perKm - from) / side) * 100}%`;
        return down
          ? <span key={k} className="absolute right-0 flex h-0 items-center gap-0.5" style={{ top: at }}>{k}<i className="block h-px w-1 bg-ink-soft" /></span>
          : <span key={k} className="absolute bottom-0 flex w-0 flex-col items-center gap-0.5" style={{ left: at }}><span className="whitespace-nowrap">{k}{k === marks[marks.length > 1 ? 1 : 0] ? " km" : ""}</span><i className="block h-1 w-px bg-ink-soft" /></span>;
      })}
    </div>
  );
}

/** One printing of the map sheet: the same ground and the same fire, under one response. */
export function FireMap({ layers, scenario, run, step, marks, view, onPick, cell, onCell, collar, figure, hint, label }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const side = view ? view.size : layers.cols;
  const top = view?.row ?? 0, left = view?.col ?? 0;
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<Cell | null>(null);
  const [own, setOwn] = useState<Cell | null>(null);
  const chosen = cell !== undefined ? cell : own;
  const inspect = onCell ?? setOwn;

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
    return Math.min(40, Math.max(3, Math.round((width * dpr) / side)));
  }, [width, side]);

  const base = useMemo(() => (px ? drawBase(layers, px) : null), [layers, px]);

  useEffect(() => {
    const cv = canvas.current;
    if (!cv || !base || !px) return;
    const w = side * px, h = (view ? side : layers.rows) * px;
    if (cv.width !== w || cv.height !== h) {
      cv.width = w;
      cv.height = h;
    }
    // A close-up is the same drawing seen through a smaller frame: shift the sheet, never rescale or crop the data.
    const g = cv.getContext("2d")!;
    g.setTransform(1, 0, 0, 1, -left * px, -top * px);
    drawFrame(g, base, layers, scenario, run, step, px, marks);
  }, [base, px, layers, scenario, run, step, marks, view, side, left, top]);

  function cellAt(e: React.PointerEvent | React.MouseEvent): Cell | null {
    const cv = canvas.current;
    if (!cv) return null;
    const box = cv.getBoundingClientRect();
    const c = left + Math.floor(((e.clientX - box.left) / box.width) * side);
    const r = top + Math.floor(((e.clientY - box.top) / box.height) * (view ? side : layers.rows));
    return r >= 0 && r < layers.rows && c >= 0 && c < layers.cols ? [r, c] : null;
  }

  function onKeyDown(e: React.KeyboardEvent) {
    const move: Record<string, Cell> = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    if (e.key === "Escape" && chosen) { inspect(null); e.preventDefault(); return; }
    if (e.key === "Enter" && chosen && onPick) { onPick(chosen); e.preventDefault(); return; }
    const d = move[e.key];
    if (!d) return;
    e.preventDefault();
    const [r, c] = chosen ? [chosen[0] + d[0], chosen[1] + d[1]] : scenario.ignition;
    const rows = view ? side : layers.rows;
    inspect([Math.max(top, Math.min(top + rows - 1, r)), Math.max(left, Math.min(left + side - 1, c))]);
  }

  const read = hover ?? chosen;
  const seen = chosen && chosen[0] >= top && chosen[0] < top + side && chosen[1] >= left && chosen[1] < left + side ? chosen : null;
  const t = Math.min(step, scenario.wind_from.length - 1);
  // The scale bar: the longest round distance that fits in about 110 px, drawn to scale.
  const metre = width / side / scenario.cell_m;
  const bar = [2000, 1000, 500, 200].find((m) => m * metre <= (figure ? 72 : 112)) ?? 100;
  const stacked = collar && (!!figure || (width < 440 && !!read));   // no room for the answer beside the scale
  const told = read ? describeCell(layers, scenario, run, step, read[0], read[1], marks?.ordered).join(". ") + "." : hint ?? "";

  return (
    <div className="min-w-0 break-inside-avoid">
      <div className={collar ? "grid grid-cols-[18px_minmax(0,1fr)]" : ""}>
        {collar && <><span /><Edge from={left} side={side} cellM={scenario.cell_m} /><Edge from={top} side={side} cellM={scenario.cell_m} down /></>}
        <div ref={wrap} className="relative min-w-0 bg-paper outline outline-1 outline-ink">
          <canvas
            ref={canvas} role="img" tabIndex={0}
            aria-label={`${label} Arrow keys read the map cell by cell${onPick ? "; Enter marks the cell" : ""}.`}
            className={`block aspect-square w-full focus-visible:outline-3 focus-visible:outline-offset-3 ${onPick ? "cursor-crosshair" : ""}`}
            onPointerMove={(e) => { if (e.pointerType === "mouse") setHover(cellAt(e)); }}
            onPointerLeave={() => setHover(null)}
            onKeyDown={onKeyDown}
            onClick={(e) => {
              const at = cellAt(e);
              if (!at) return;
              if (onPick) { inspect(null); onPick(at); } else inspect(at);
            }}
          />
          {seen && (
            <span aria-hidden className="pointer-events-none absolute border-2 border-ink outline outline-2 outline-white"
              style={{ left: `${((seen[1] - left) / side) * 100}%`, top: `${((seen[0] - top) / side) * 100}%`, width: `${100 / side}%`, height: `${100 / side}%` }} />
          )}
        </div>
      </div>
      <div className={`flex gap-x-4 pt-1.5 text-[0.8125rem] leading-[1.125rem] ${collar ? "pl-[18px]" : ""} ${stacked ? "flex-col-reverse gap-y-0.5" : "items-start justify-between"}`}>
        <p className={`min-w-0 flex-1 ${onPick && !read ? "print:hidden" : ""} ${read ? "text-ink" : "text-ink-soft"} ${figure ? "min-h-[18px] w-full" : stacked || !collar ? "min-h-9" : "line-clamp-2 min-h-[18px]"}`} aria-live={chosen && !hover ? "polite" : "off"}>{told}</p>
        {collar && (
          <p className={`t-num flex shrink-0 items-center gap-x-3 text-ink ${figure ? "w-full" : ""}`}>
            {figure ?? <span className="flex items-center gap-1" title="Wind at this moment">
              <svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden><path d="M0 6 L0 -6 M-3.5 -2 L0 -6 L3.5 -2" transform={`rotate(${scenario.wind_from[t] + 180})`} fill="none" stroke="var(--ink)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
              <span className="sr-only">Wind now </span>{scenario.wind_speed[t].toFixed(1)} m/s from {short(scenario.wind_from[t])}
            </span>}
            <span className="hidden items-center gap-1 whitespace-nowrap min-[400px]:flex">
              <svg width={bar * metre} height="7" aria-hidden className="block"><path d={`M.7 0 V6.3 H${Math.max(1, bar * metre - 0.7)} V0`} fill="none" stroke="var(--ink)" strokeWidth="1.4" /></svg>
              {bar >= 1000 ? `${bar / 1000} km` : `${bar} m`}
            </span>
            <span className="font-semibold whitespace-nowrap">N ↑</span>
          </p>
        )}
      </div>
    </div>
  );
}
