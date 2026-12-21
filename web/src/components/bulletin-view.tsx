"use client";

import { useEffect, useRef, useState } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getBulletin, getRegion, type Bulletin, type BulletinDay, type Region } from "@/lib/api";

const dateText = (iso: string) => new Date(iso.slice(0, 10) + "T00:00:00Z")
  .toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

// The same paper-to-carmine scale as the historical risk map. Flame orange is reserved for fire.
const shades = Array.from({ length: 101 }, (_, percentile) => {
  const t = (percentile / 100) ** 2;
  return `rgb(${244 - 122 * t},${246 - 222 * t},${241 - 179 * t})`;
});
const px = 12;

function DailyMap({ bulletin, day, region }: { bulletin: Bulletin; day: BulletinDay; region: Region | null }) {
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

  return (
    <figure className="mx-1 max-w-[590px] lg:sticky lg:top-5 lg:self-start">
      <canvas ref={canvas} width={cols * px} height={rows * px} className="neatline block w-full bg-paper"
        role="img" aria-label={`Nilgiris risk ranks for ${dateText(day.date)}. The highest-ranked square is ${day.blocks[0].place}. The numbered blocks are listed with coordinates.`} />
      <figcaption className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-soft">
        <span className="flex items-center gap-2">
          Lower
          <span aria-hidden className="inline-block h-3 w-24" style={{ background: `linear-gradient(to right, ${[0, 25, 50, 75, 100].map((i) => shades[i]).join(",")})` }} />
          Higher
        </span>
        <span>1 km squares</span>
        <span className="ml-auto">North ↑</span>
      </figcaption>
    </figure>
  );
}

export function BulletinView() {
  const [bulletin, setBulletin] = useState<Bulletin | null>(null);
  const [region, setRegion] = useState<Region | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getBulletin(controller.signal).then(setBulletin).catch((e: Error) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    // The historical map supplies landmarks only. It must never delay the daily ranking.
    getRegion().then(setRegion).catch(() => {});
    return () => controller.abort();
  }, []);

  if (error) return <p role="alert" className="border-l-4 border-destructive bg-paper px-4 py-3">{error}</p>;
  if (!bulletin) return <p role="status" className="t-label py-24 text-center text-ink-soft">Reading the saved weather and ranking the region…</p>;
  const replay = bulletin.mode === "replay";

  return (
    <section aria-labelledby="bulletin-heading">
      <h2 id="bulletin-heading" className="t-title text-[clamp(1.35rem,2.2vw,1.9rem)]">
        {replay ? "Nilgiris bulletin · Historical replay" : "Nilgiris daily fire risk"}
      </h2>
      <p className="mt-2 max-w-[80ch] text-sm" role="status">
        {replay ? (
          <>No complete forecast for today is stored. This example uses archived Open-Meteo weather from April 2024. Fetch the forecast above for current dates.</>
        ) : (
          <>Using the saved Open-Meteo forecast for {bulletin.points} locations
            {bulletin.fetched_at && `, fetched ${dateText(bulletin.fetched_at)} at ${bulletin.fetched_at.slice(11, 16)} IST`}.
            {bulletin.stale && <strong> This forecast is over six hours old.</strong>}
            {bulletin.days.length === 1 && <strong> Tomorrow’s forecast is incomplete. Refresh for another day.</strong>}
          </>
        )}
      </p>
      <Tabs defaultValue={bulletin.days[0].date} className="mt-4">
        <TabsList aria-label="Bulletin date" className="min-h-12 w-full sm:w-fit">
          {bulletin.days.map((day, i) => (
            <TabsTrigger key={day.date} value={day.date} className="min-h-11 px-3">
              <span className="flex flex-col items-center sm:flex-row sm:gap-2">
                {!replay && <span>{i === 0 ? "Today" : "Tomorrow"}</span>}
                <time dateTime={day.date}>{dateText(day.date)}</time>
              </span>
            </TabsTrigger>
          ))}
        </TabsList>
        {bulletin.days.map((day) => (
          <TabsContent key={day.date} value={day.date}>
            <div className="mb-5 max-w-[82ch] text-sm leading-relaxed text-ink-soft">
              {!day.in_season && <strong className="text-ink">Outside the model’s 31 January to 30 April training season. </strong>}
              {day.history_days < 30 && <>Only {day.history_days} prior days of weather are available. Longer rainfall totals are unknown. </>}
              This experimental map compares relative risk across the displayed dates. It uses fire history through {day.history_until} and assumes no recent detections.
            </div>
            <div className="grid gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
              <DailyMap day={day} bulletin={bulletin} region={region} />
              <div className="min-w-0">
                <h3 className="t-label text-lg">Ten highest-ranked blocks</h3>
                <p className="mt-1 max-w-[70ch] text-ink-soft">
                  Each 5 km block is ranked by its highest-scoring square. The coordinates locate that square, followed by the factors that raised its score.
                </p>
                <ol className="mt-3 border-y border-ink">
                  {day.blocks.map((block, i) => (
                    <li key={i} className="grid grid-cols-[2rem_1fr] gap-2 border-b border-rule py-2.5 last:border-0">
                      <span className="t-figure text-xl" aria-hidden>{i + 1}</span>
                      <div>
                        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                          <strong>{block.place}</strong>
                          <span className="t-num text-[13px] text-ink-soft">{block.lat.toFixed(4)}° N, {block.lon.toFixed(4)}° E</span>
                        </div>
                        <p className="text-ink-soft">{block.reasons.join(" · ")}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </TabsContent>
        ))}
      </Tabs>
    </section>
  );
}
