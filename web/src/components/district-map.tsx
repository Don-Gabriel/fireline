"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { fileUrl, type District } from "@/lib/api";
import { COVER_LABEL, drawOverview } from "@/lib/mapdraw";
import { Fold } from "@/components/desk";
import { Button } from "@/components/ui/button";

type HeatPoint = { x: number; y: number; lat: number; lon: number; time: string; confidence: string };
type Reports = { have: boolean; stale: boolean; text: string; reason?: string; points: HeatPoint[] };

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
  const [reports, setReports] = useState<Reports | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [expanded, setExpanded] = useState(false);
  const pending = useRef<AbortController | null>(null);
  async function checkReports(refresh: boolean) {
    if (!refresh && pending.current) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    try {
      const res = await fetch(fileUrl(refresh ? "/api/detections/refresh" : "/api/detections"), {
        method: refresh ? "POST" : "GET", signal: controller.signal, cache: "no-store",
      });
      if (!res.ok) throw new Error();
      const next: Reports = await res.json();
      if (controller.signal.aborted) return;
      setReports(next);
      setFailure("");
      if (refresh) setExpanded(false);
      window.dispatchEvent(new CustomEvent("firms-updated", { detail: next.text }));
    } catch {
      if (controller.signal.aborted) return;
      setReports(null);
      setFailure("Satellite check unavailable. Mark the location manually.");
    } finally {
      if (!controller.signal.aborted) {
        setBusy(false);
        pending.current = null;
      }
    }
  }
  useEffect(() => {
    // Re-age the local cache without contacting NASA in the background.
    const first = window.setTimeout(() => void checkReports(false), 0);
    const timer = window.setInterval(() => void checkReports(false), 300_000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
      pending.current?.abort();
      pending.current = null;
    };
  }, []);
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
    const pen = document.createElement("canvas").getContext("2d")!;
    pen.font = '600 11px "Archivo Variable", sans-serif';
    const at = district.towns.map((t) => ({ name: t.name, x: (t.col + 0.5) * sx, y: (t.row + 0.5) * sy }));
    // Every town's own mark is kept clear before any name is placed.
    const taken: [number, number, number, number][] = at.map(({ x, y }) => [x - 3, y - 3, x + 3, y + 3]);
    return at.map((t) => {
      const { x, y } = t, w = pen.measureText(t.name).width + 5, h = 14;
      const tries: [number, number][] = [[x + 5, y - h / 2], [x - 5 - w, y - h / 2], [x - w / 2, y - h - 4], [x - w / 2, y + 5], [x + 4, y - h - 2], [x + 4, y + 3], [x - 4 - w, y - h - 2], [x - 4 - w, y + 3]];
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
      <div className="outline outline-1 outline-ink">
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
                  className="absolute px-[2.5px] text-[11px] leading-[14px] font-semibold whitespace-nowrap text-ink [text-shadow:0_0_2px_#fff,0_0_2px_#fff,0_0_3px_#fff,0_0_3px_#fff]"
                  style={{ left: t.spot[0], top: t.spot[1] }}
                >
                  {t.name}
                </span>
              )}
            </div>
          ))}
          {reports?.points.map((p, i) => (
            <span aria-hidden key={i} className="pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rotate-45 border-2 border-flame bg-paper ring-1 ring-paper"
              style={{ left: pct(p.x, 1), top: pct(p.y, 1) }} />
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
      <p className="t-caption mt-1 min-h-[18px]" aria-live="off">{hover ?? `${Math.round(district.cols * district.cell_km)} km across, sheet in use outlined`}</p>
      <Fold className="-mb-2" open={reports?.points.length ? true : undefined} title={`Satellite reports${reports?.have ? ` (${reports.points.length})` : ""}`}>
        <p className="t-caption">VIIRS heat detections in the past 24 hours. Confirm locally before opening an incident. Coverage may be incomplete.</p>
        <Button variant="outline" type="button" className="my-2" disabled={busy}
          onClick={() => { setBusy(true); void checkReports(true); }}>
          {busy ? "Checking…" : "Check satellite reports"}
        </Button>
        <p role="status">{failure || reports?.reason || reports?.text}</p>
        {reports?.have && !reports.points.length && <p>No reports in the time window. Fires may still be present.</p>}
        {reports?.points.slice(0, expanded ? undefined : 4).map((p, i) => (
          <button key={i} type="button" className="mt-1 block min-h-11 w-full border-t border-rule py-1 text-left underline underline-offset-2 hover:bg-paper"
            onClick={() => onPick(p.lat, p.lon)}>
            Mark {p.lat.toFixed(4)}° N, {p.lon.toFixed(4)}° E<br />
            {p.time.slice(5,16).replace("T", " ")} IST · {p.confidence} confidence
          </button>
        ))}
        {reports && reports.points.length > 4 && <Button type="button" variant="ghost" onClick={() => setExpanded(!expanded)}>{expanded ? "Show fewer" : "Show all reports"}</Button>}
      </Fold>
    </div>
  );
}
