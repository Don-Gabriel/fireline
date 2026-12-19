"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { District } from "@/lib/api";
import { COVER_LABEL, drawOverview } from "@/lib/mapdraw";

type Props = {
  district: District;
  /** The working sheet now on the large map, in overview cells. */
  box: { row: number; col: number; size: number } | null;
  fire: { row: number; col: number } | null;
  onPick: (lat: number, lon: number) => void;
};

const PX = 3; // canvas pixels per 500 m cell

/** Latitude and longitude at a fraction of the way across (x) and down (y) the region, from its four corners. */
function latLonAt(d: District, x: number, y: number): [number, number] {
  const { nw, ne, sw, se } = d.corners;
  const mix = (k: 0 | 1) => (1 - y) * ((1 - x) * nw[k] + x * ne[k]) + y * ((1 - x) * sw[k] + x * se[k]);
  return [mix(0), mix(1)];
}

/** The locator: the whole region, the sheet in use outlined on it. Click to move the sheet. */
export function DistrictMap({ district, box, fire, onPick }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<string | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;
    const img = drawOverview(district, PX);
    cv.width = img.width;
    cv.height = img.height;
    cv.getContext("2d")!.drawImage(img, 0, 0);
  }, [district]);

  // Town names, each put on the first side of its mark where it fits and covers no other name.
  const towns = useMemo(() => {
    if (!width) return [];
    const height = (width * district.rows) / district.cols;
    const sx = width / district.cols, sy = height / district.rows;
    const taken: [number, number, number, number][] = [];
    return district.towns.map((t) => {
      const x = (t.col + 0.5) * sx, y = (t.row + 0.5) * sy, w = t.name.length * 5.6 + 8, h = 13;
      const tries: [number, number][] = [[x + 5, y - h / 2], [x - 5 - w, y - h / 2], [x + 3, y - h - 3], [x + 3, y + 4], [x - 3 - w, y - h - 3], [x - 3 - w, y + 4]];
      const spot = tries.find(([l, top]) => l >= 0 && l + w <= width && top >= 0 && top + h <= height
        && !taken.some(([a, b, c, e]) => l < c && l + w > a && top < e && top + h > b));
      if (spot) taken.push([spot[0], spot[1], spot[0] + w, spot[1] + h]);
      return { name: t.name, x, y, spot };
    });
  }, [district, width]);

  function at(e: React.PointerEvent | React.MouseEvent) {
    const cv = canvas.current;
    if (!cv) return null;
    const b = cv.getBoundingClientRect();
    const x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return null;
    const [lat, lon] = latLonAt(district, x, y);
    const i = Math.min(district.rows - 1, Math.floor(y * district.rows)) * district.cols + Math.min(district.cols - 1, Math.floor(x * district.cols));
    return { lat, lon, i };
  }

  const pct = (v: number, of: number) => `${(v / of) * 100}%`;

  return (
    <div ref={wrap} className="min-w-0">
      <div className="neatline bg-paper">
        <div className="relative">
          <canvas
            ref={canvas}
            role="img"
            aria-label={`Map of the region, ${Math.round(district.cols * district.cell_km)} km across, with the sheet in use outlined. Click to move the sheet, or type a latitude and longitude below.`}
            className="block w-full cursor-crosshair"
            style={{ aspectRatio: `${district.cols} / ${district.rows}` }}
            onPointerMove={(e) => {
              const p = at(e);
              setHover(p ? `${p.lat.toFixed(3)}° N, ${p.lon.toFixed(3)}° E. ${COVER_LABEL[district.cover[p.i]]}, ${district.elevation[p.i]} m` : null);
            }}
            onPointerLeave={() => setHover(null)}
            onClick={(e) => {
              const p = at(e);
              if (p) onPick(p.lat, p.lon);
            }}
          />
          {towns.map((t) => (
            <div key={t.name} aria-hidden className="pointer-events-none absolute inset-0">
              <span className="absolute size-1.5 -translate-x-1/2 -translate-y-1/2 bg-ink ring-1 ring-paper" style={{ left: t.x, top: t.y }} />
              {t.spot && (
                <span
                  className="t-narrow absolute bg-paper/80 px-[3px] text-[10.5px] leading-[13px] font-semibold whitespace-nowrap text-ink"
                  style={{ left: t.spot[0], top: t.spot[1] }}
                >
                  {t.name}
                </span>
              )}
            </div>
          ))}
          {box && (
            <div
              aria-hidden
              className="pointer-events-none absolute border-2 border-ink shadow-[0_0_0_1px_var(--paper)]"
              style={{ left: pct(box.col, district.cols), top: pct(box.row, district.rows), width: pct(box.size, district.cols), height: pct(box.size, district.rows) }}
            />
          )}
          {fire && (
            <span
              aria-hidden
              className="pointer-events-none absolute size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-flame ring-1 ring-paper"
              style={{ left: pct(fire.col, district.cols), top: pct(fire.row, district.rows) }}
            />
          )}
        </div>
      </div>
      <p className="t-narrow mt-1.5 h-4 truncate text-[12px] text-ink-soft" aria-live="off">{hover ?? "\u00a0"}</p>
    </div>
  );
}
