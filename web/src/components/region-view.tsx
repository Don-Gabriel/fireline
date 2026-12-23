"use client";

import { useEffect, useRef, useState } from "react";
import { Blank, Notice } from "@/components/desk";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { getEvidence, getRegion, type Evidence, type Meta, type Region } from "@/lib/api";

// Sequential ramp, one hue, light to dark: paper to deep carmine. Kept away from the flame orange,
// which on these sheets always means fire that is actually burning.
function ramp(t: number): string {
  const a = [244, 246, 241], b = [122, 24, 62];
  const k = Math.max(0, Math.min(1, t));
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * k)).join(",")})`;
}

const PX = 9;

function draw(cv: HTMLCanvasElement, region: Region, showFires: boolean) {
  const { rows, cols, risk_per_1000_days: risk, elevation: z, fire_days: fires } = region;
  cv.width = cols * PX;
  cv.height = rows * PX;
  const g = cv.getContext("2d")!;
  const max = Math.max(...risk);
  const at = (r: number, c: number) => z[Math.min(Math.max(r, 0), rows - 1) * cols + Math.min(Math.max(c, 0), cols - 1)];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      g.fillStyle = ramp(Math.sqrt(risk[r * cols + c] / max));
      g.fillRect(c * PX, r * PX, PX, PX);
      const shade = Math.max(-1, Math.min(1, ((at(r, c + 1) - at(r, c - 1)) + (at(r + 1, c) - at(r - 1, c))) / 900));
      g.fillStyle = shade > 0 ? `rgba(20,35,58,${0.22 * shade})` : `rgba(255,255,255,${-0.25 * shade})`;
      g.fillRect(c * PX, r * PX, PX, PX);
    }
  }
  if (showFires) {
    // A small ink dot per square with a recorded fire; a little larger where fire was recorded on more days.
    g.fillStyle = "rgba(20, 35, 58, 0.85)";
    for (let i = 0; i < fires.length; i++) {
      if (fires[i] > 0) {
        g.beginPath();
        g.arc(((i % cols) + 0.5) * PX, (Math.floor(i / cols) + 0.5) * PX, Math.min(PX * 0.36, 1.1 + 0.45 * Math.sqrt(fires[i])), 0, Math.PI * 2);
        g.fill();
      }
    }
  }
  g.strokeStyle = "#14233a";
  g.lineWidth = 2;
  g.font = `600 ${PX * 1.55}px "Archivo Variable", sans-serif`;
  g.fillStyle = "#14233a";
  for (const s of Object.values(region.sites)) {
    g.strokeRect(s.col * PX, s.row * PX, s.size * PX, s.size * PX);
    g.lineWidth = 4;
    g.strokeStyle = "#f4f6f1";
    g.strokeText(s.name, s.col * PX, s.row * PX - 5);
    g.fillText(s.name, s.col * PX, s.row * PX - 5);
    g.strokeStyle = "#14233a";
    g.lineWidth = 2;
  }
}

const MODELS: { key: string; name: string; ours?: boolean }[] = [
  { key: "gradient boosting", name: "Our model, knowing the last three days' detections", ours: true },
  { key: "yesterday's fires only", name: "Baseline: fire stays where it was last seen" },
  { key: "logistic regression", name: "Logistic regression, same inputs" },
  { key: "boosting: without the last days' detections (new-fire risk)", name: "Our model, knowing nothing about current fires", ours: true },
  { key: "past fires only", name: "Baseline: where it burned in earlier years" },
  { key: "dryness only", name: "Baseline: driest fuel first" },
];

export function RegionView({ meta, onOpenSite }: { meta: Meta; onOpenSite: (site: string) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [region, setRegion] = useState<Region | null>(null);
  const [ev, setEv] = useState<Evidence | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showFires, setShowFires] = useState(true);
  const [hover, setHover] = useState<number | null>(null);
  const [cell, setCell] = useState<number | null>(null);

  useEffect(() => {
    getRegion().then(setRegion).catch((e: Error) => setError(e.message));
    getEvidence().then(setEv).catch(() => setEv(null));
  }, []);
  useEffect(() => {
    if (canvas.current && region) draw(canvas.current, region, showFires);
  }, [region, showFires]);

  if (error) return <Notice tone="danger" role="alert">{error}</Notice>;
  if (!region) return <Blank busy title="Reading the regional map" />;

  const max = Math.max(...region.risk_per_1000_days);
  const pooled = ev?.risk?.pooled;
  const main = pooled?.["gradient boosting"];
  const cal = ev?.risk?.calibration;
  const link = ev?.link?.pooled;

  const { rows, cols } = region;
  const read = hover ?? cell;
  const under = (e: React.PointerEvent | React.MouseEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    const c = Math.min(cols - 1, Math.floor(((e.clientX - box.left) / box.width) * cols)), r = Math.min(rows - 1, Math.floor(((e.clientY - box.top) / box.height) * rows));
    return Math.max(0, r) * cols + Math.max(0, c);
  };

  return (
    <section aria-labelledby="risk-heading">
      <h2 id="risk-heading" className="t-title">Where a fire is likely on a dry-season day</h2>
      <p className="mt-0.5 max-w-[110ch] text-sm text-ink-soft">
        {rows * region.cell_km} by {cols * region.cell_km} km of the Nilgiris in one-kilometre squares. The shade is the model&apos;s estimate, learned from eight dry seasons of weather, terrain, land cover and
        satellite fire records ({region.sensors.map((s) => s.toUpperCase()).join(" and ")}).
      </p>
      <div className="mt-3 grid gap-x-8 gap-y-6 lg:grid-cols-[auto_minmax(0,1fr)]">
        <figure className="wide-map" style={{ "--ratio": cols / rows } as React.CSSProperties}>
          <div className="relative bg-paper outline outline-1 outline-ink">
            <canvas ref={canvas} role="img" tabIndex={0} aria-label="Map of predicted fire risk over the Nilgiris region with the four simulation sites outlined. Arrow keys read it square by square." className="block w-full"
              onPointerMove={(e) => { if (e.pointerType === "mouse") setHover(under(e)); }} onPointerLeave={() => setHover(null)} onClick={(e) => setCell(under(e))}
              onKeyDown={(e) => {
                const move: Record<string, [number, number]> = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
                const d = move[e.key];
                if (!d) return;
                e.preventDefault();
                const at = cell ?? Math.floor(rows / 2) * cols + Math.floor(cols / 2);
                const r = Math.max(0, Math.min(rows - 1, Math.floor(at / cols) + d[0])), c = Math.max(0, Math.min(cols - 1, (at % cols) + d[1]));
                setCell(r * cols + c);
              }} />
            {cell !== null && (
              <span aria-hidden className="pointer-events-none absolute border-2 border-ink outline outline-2 outline-white"
                style={{ left: `${((cell % cols) / cols) * 100}%`, top: `${(Math.floor(cell / cols) / rows) * 100}%`, width: `${100 / cols}%`, height: `${100 / rows}%` }} />
            )}
          </div>
          <figcaption className="mt-2 text-[0.8125rem]">
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="t-num">0</span>
              <span className="swatch block h-3 w-20 sm:w-36" style={{ background: `linear-gradient(to right, ${[0, 0.25, 0.5, 0.75, 1].map((t) => ramp(Math.sqrt(t))).join(",")})` }} aria-hidden />
              <span className="t-num">{max.toFixed(1)} fires per 1,000 days in a square</span>
              <span className="ml-auto font-semibold">N ↑</span>
            </span>
            <span className="t-num mt-1 block min-h-[18px]" aria-live={hover === null ? "polite" : "off"}>
              {read === null ? <span className="text-ink-soft">Point at or tap a square to read it.</span>
                : `${region.risk_per_1000_days[read].toFixed(2)} fires per 1,000 days here. ${Math.round(region.elevation[read])} m above sea level. Fire recorded on ${region.fire_days[read]} ${region.fire_days[read] === 1 ? "day" : "days"}.`}
            </span>
          </figcaption>
        </figure>

        <div className="flex min-w-0 flex-col gap-7">
          <section aria-labelledby="open-site" className="rail">
            <h3 id="open-site" className="t-section">Open a site in the simulator</h3>
            <div className="mt-2 grid grid-cols-2 gap-2 xl:grid-cols-4">
              {meta.sites.map((s) => (
                <Button key={s.id} variant="outline" onClick={() => onOpenSite(s.id)}>{s.name}</Button>
              ))}
            </div>
            <label className="mt-3 flex min-h-8 cursor-pointer items-center gap-2.5 text-sm"><Switch checked={showFires} onCheckedChange={setShowFires} />Dot the squares where satellites recorded fire, 2017 to 2024</label>
          </section>

          {!pooled ? (
            <Notice tone="info">The validation numbers are not built yet. Run scripts/build_evidence.py.</Notice>
          ) : (
            <>
              <section aria-labelledby="risk-tested">
                <h3 id="risk-tested" className="t-section">Tested on years it had not seen</h3>
                <p className="mt-1 max-w-[78ch] text-sm text-ink-soft">
                  Each year from 2020 to 2024 was predicted from earlier years only: {main.cell_days.toLocaleString("en")} square-days, of which{" "}
                  {main.fire_cell_days} had a fire, one in {Math.round(1 / main.base_rate).toLocaleString("en")}. The bars show how many of those fires
                  fall in the riskiest 5 % of square-days.
                </p>
            <ul className="mt-3 flex max-w-[640px] flex-col gap-2.5">
              {MODELS.filter((m) => pooled[m.key]).map((m) => {
                const v = pooled[m.key].fires_in_top_5pct * 100;
                return (
                  <li key={m.key}>
                    <div className="flex items-baseline justify-between gap-4 text-sm">
                      <span className={m.ours ? "font-semibold" : ""}>{m.name}</span>
                      <span className="t-num shrink-0">{v.toFixed(0)} %</span>
                    </div>
                    <div className="meter relative mt-0.5 h-2.5">
                      <span className="block h-full rounded-r-[4px]" style={{ width: `${v}%`, background: m.ours ? "var(--s-mincut)" : "#9aa5b0" }} />
                      <i aria-hidden className="absolute -inset-y-0.5 left-[5%] w-px bg-ink" />
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className="t-caption mt-2">Blue bars are our model. The upright mark is chance, which would catch 5 %.</p>
              </section>

            <section aria-labelledby="risk-limits">
              <h3 id="risk-limits" className="t-section">What it does not do</h3>
            <ul className="mt-1 flex max-w-[78ch] list-disc flex-col gap-2 pl-5 text-sm">
              <li>
                At the very top of the list the simple rule wins. Average precision is {(main.average_precision * 100).toFixed(1)} % for our model and{" "}
                {(pooled["yesterday's fires only"].average_precision * 100).toFixed(1)} % for &ldquo;fire stays where it was&rdquo;. The model earns
                its place on fires that are not next to a known one.
              </li>
              {cal && (
                <li>
                  It predicted {Math.round(cal.predicted_total)} fire square-days over the test years and {cal.observed_total} happened. Fire totals
                  swing several-fold between years, so trust the ranking further than the probabilities.
                </li>
              )}
              {link && (
                <li>
                  Inside a single site it does not place the station better than a plain central rule. On {link.vs_even.n} like-for-like runs
                  from recorded fires, a station sited from this map burned {Math.abs(link.vs_even.mean).toFixed(1)} ha{" "}
                  {link.vs_even.mean < 0 ? "more" : "less"} than one at the centre of the fuel, and {link.vs_built.mean.toFixed(1)} ha less than
                  the old station in the built-up block.
                </li>
              )}
              <li>A satellite detection is not an ignition. Small, short or cloud-covered fires are missed.</li>
            </ul>
              </section>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
