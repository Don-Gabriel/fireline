"use client";

import { useEffect, useRef, useState } from "react";
import { Blank, Choice, Notice } from "@/components/desk";
import { getBulletin, getRegion, type Bulletin, type BulletinDay, type Region } from "@/lib/api";

const dateText = (iso: string) => new Date(iso.slice(0, 10) + "T00:00:00Z")
  .toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

// The same paper-to-carmine scale as the historical risk map. Flame orange is reserved for fire.
const shades = Array.from({ length: 101 }, (_, percentile) => {
  const t = (percentile / 100) ** 2;
  return `rgb(${244 - 122 * t},${246 - 222 * t},${241 - 179 * t})`;
});
const px = 12;

function DailyMap({ bulletin, day, region, chosen, onChoose }: { bulletin: Bulletin; day: BulletinDay; region: Region | null; chosen: number | null; onChoose: (i: number | null) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { rows, cols } = bulletin;
  useEffect(() => {
    const g = canvas.current?.getContext("2d");
    if (!g) return;
    for (const [i, rank] of day.percentiles.entries()) {
      g.fillStyle = shades[rank];
      g.fillRect((i % cols) * px, Math.floor(i / cols) * px, px, px);
    }
    // Place numbers at block centres so adjacent ranks cannot overlap.
    const labels = day.blocks.map(({ row, col }) => ({
      x: Math.min(cols - 1.8, Math.floor(col / 5) * 5 + 2.5) * px,
      y: Math.min(rows - 1.8, Math.floor(row / 5) * 5 + 2.5) * px,
    }));
    const theme = getComputedStyle(g.canvas);
    const ink = theme.getPropertyValue("--ink"), paper = theme.getPropertyValue("--paper");
    g.textBaseline = "middle";
    g.font = '600 24px "Archivo Variable", sans-serif';
    g.textAlign = "center";
    for (const site of Object.values(region?.sites ?? {})) {
      const x = (site.col + site.size / 2) * px, y = (site.row + site.size / 2) * px;
      const half = g.measureText(site.name).width / 2;
      if (labels.some((p) => Math.abs(p.x - x) < half + 26 && Math.abs(p.y - y) < 40)) continue;
      g.lineWidth = 6;
      g.strokeStyle = paper;
      g.strokeText(site.name, x, y);
      g.fillStyle = ink;
      g.fillText(site.name, x, y);
    }
    g.font = '700 28px "Archivo Variable", sans-serif';
    labels.forEach(({ x, y }, i) => {
      g.beginPath();
      g.arc(x, y, 21, 0, 2 * Math.PI);
      g.fillStyle = ink;
      g.fill();
      g.strokeStyle = paper;
      g.lineWidth = 3;
      g.stroke();
      g.fillStyle = paper;
      g.fillText(String(i + 1), x, y + 1);
    });
  }, [day, region, cols, rows]);

  const block = chosen === null ? null : day.blocks[chosen];
  const hit = (e: React.PointerEvent | React.MouseEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    const c = Math.floor((((e.clientX - box.left) / box.width) * cols) / 5), r = Math.floor((((e.clientY - box.top) / box.height) * rows) / 5);
    const i = day.blocks.findIndex((b) => Math.floor(b.row / 5) === r && Math.floor(b.col / 5) === c);
    return i < 0 ? null : i;
  };

  return (
    <figure className="wide-map" style={{ "--ratio": cols / rows } as React.CSSProperties}>
      <div className="relative outline outline-1 outline-ink" onPointerMove={(e) => { if (e.pointerType === "mouse") onChoose(hit(e)); }} onPointerLeave={() => onChoose(null)} onClick={(e) => onChoose(hit(e))}>
        <canvas ref={canvas} width={cols * px} height={rows * px} className="block w-full bg-paper"
          role="img" aria-label={`Nilgiris risk ranks for ${dateText(day.date)}. The highest-ranked square is ${day.blocks[0].place}. The numbered blocks are listed with coordinates.`} />
        {block && (
          <svg aria-hidden viewBox={`0 0 ${cols} ${rows}`} className="pointer-events-none absolute inset-0 size-full">
            <rect x={Math.floor(block.col / 5) * 5} y={Math.floor(block.row / 5) * 5} width="5" height="5" fill="none" stroke="var(--paper)" strokeWidth=".7" />
            <rect x={Math.floor(block.col / 5) * 5} y={Math.floor(block.row / 5) * 5} width="5" height="5" fill="none" stroke="var(--ink)" strokeWidth=".32" />
            <rect x={block.col} y={block.row} width="1" height="1" fill="var(--ember)" stroke="var(--ink)" strokeWidth=".2" />
          </svg>
        )}
      </div>
      <figcaption className="mt-2 flex flex-wrap items-center gap-x-3 sm:gap-x-4 gap-y-1 text-[0.8125rem]">
        <span className="flex items-center gap-2">
          Lower
          <span aria-hidden className="swatch inline-block h-3 w-14 sm:w-24" style={{ background: `linear-gradient(to right, ${[0, 25, 50, 75, 100].map((i) => shades[i]).join(",")})` }} />
          Higher relative risk
        </span>
        <span className="text-ink-soft">1 km squares</span>
        <span className="ml-auto font-semibold">N ↑</span>
      </figcaption>
    </figure>
  );
}

export function BulletinView() {
  const [bulletin, setBulletin] = useState<Bulletin | null>(null);
  const [region, setRegion] = useState<Region | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [date, setDate] = useState<string | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getBulletin(controller.signal).then(setBulletin).catch((e: Error) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    // The historical map supplies landmarks only. It must never delay the daily ranking.
    getRegion().then(setRegion).catch(() => {});
    return () => controller.abort();
  }, []);

  if (error) return <Notice tone="danger" role="alert">{error}</Notice>;
  if (!bulletin) return <Blank busy title="Ranking the region">Reading the saved weather for each part of the Nilgiris.</Blank>;
  const replay = bulletin.mode === "replay";
  const day = bulletin.days.find((d) => d.date === date) ?? bulletin.days[0];

  return (
    <section aria-labelledby="bulletin-heading">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
        <div>
          <h2 id="bulletin-heading" className="t-title">
            {replay ? "Nilgiris bulletin, historical replay" : "Nilgiris daily fire risk"}
          </h2>
          <p className="mt-0.5 max-w-[84ch] text-sm text-ink-soft" role="status">
            {replay ? (
              <><strong className="text-caution">No complete forecast for today is stored.</strong> This example uses archived Open-Meteo weather from April 2024. Fetch the forecast above for current dates.</>
            ) : (
              <>Using the saved Open-Meteo forecast for {bulletin.points} locations
                {bulletin.fetched_at && `, fetched ${dateText(bulletin.fetched_at)} at ${bulletin.fetched_at.slice(11, 16)} IST`}.
                {bulletin.stale && <strong className="text-caution"> This forecast is over six hours old.</strong>}
                {bulletin.days.length === 1 && <strong className="text-caution"> Tomorrow’s forecast is incomplete. Refresh for another day.</strong>}
              </>
            )}
          </p>
        </div>
        <Choice label="Bulletin date" hideLabel value={day.date} onChange={(v) => { setDate(v); setChosen(null); }} className="w-full sm:w-auto"
          options={bulletin.days.map((d, i) => ({ id: d.date, name: `${replay ? "" : i === 0 ? "Today, " : "Tomorrow, "}${dateText(d.date)}` }))} />
      </div>

      <div className="mt-3 grid gap-x-8 gap-y-6 lg:grid-cols-[auto_minmax(0,1fr)]">
        <DailyMap day={day} bulletin={bulletin} region={region} chosen={chosen} onChoose={setChosen} />
        <div className="min-w-0">
          <h3 className="t-section">Ten highest-ranked blocks</h3>
          <p className="t-caption mt-0.5 max-w-[78ch]">
            Each 5 km block is ranked by its highest-scoring square. The coordinates locate that square, followed by the factors that raised its score.
          </p>
          <ol className="mt-2 border-t border-edge">
            {day.blocks.map((block, i) => (
              <li key={i} className="border-b border-rule">
                <button type="button" aria-pressed={chosen === i} onClick={() => setChosen(i)} onFocus={() => setChosen(i)}
                  onPointerEnter={(e) => { if (e.pointerType === "mouse") setChosen(i); }} onPointerLeave={(e) => { if (e.pointerType === "mouse") setChosen(null); }}
                  className="grid w-full grid-cols-[1.75rem_minmax(0,1fr)] gap-2 rounded-sm px-1 py-1.5 text-left text-sm aria-pressed:bg-plan-tint">
                  <span className="t-num grid size-6 place-items-center rounded-full bg-ink text-xs font-bold text-white">{i + 1}</span>
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <strong className="font-semibold">{block.place}</strong>
                      <span className="t-caption t-num">{block.lat.toFixed(4)}° N, {block.lon.toFixed(4)}° E</span>
                    </span>
                    <span className="block text-ink-soft">{block.reasons.join(", ").replace(/^./, (c) => c.toUpperCase())}</span>
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <div className="mt-4 max-w-[78ch] text-sm">
            <h3 className="t-section">How to read it</h3>
            <p className="mt-1">
              {!day.in_season && <strong>Outside the model’s 31 January to 30 April training season. </strong>}
              {day.history_days < 30 && <>Only {day.history_days} prior days of weather are available. Longer rainfall totals are unknown. </>}
              This experimental map compares relative risk across the displayed dates. It uses fire history through {day.history_until} and assumes no recent detections.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
