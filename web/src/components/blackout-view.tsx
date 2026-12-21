"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { clock, compass, fileUrl } from "@/lib/api";

type Catalogue = { ready: boolean; scenarios: string[]; cutoffs: number[]; exportable?: boolean };
type Order = {
  unit_id: string;
  start_cell: string;
  target_cell: string | null;
  eta_min: number | null;
  action: string;
};
type Diagnostics = {
  thermal: number;
  weather: number;
  rejected: number;
  conflicts: number;
  sources: Record<string, number>;
  wind_from_deg: number;
  wind_ms: number;
  forecast?: "edge" | "fallback" | "thermal_only";
};
type Hits = { model: number; previous: number; radial: number; total: number };
type Frame = {
  scenario: string;
  step: number;
  probabilities: number[][];
  orders: Order[];
  diagnostics: Diagnostics;
  development?: { new_affected_3: Hits; new_affected_6: Hits };
};

const size = 64;
const layers = [
  ["Burning now", "Chance the cell is actively burning at this checkpoint."],
  ["Affected so far", "Chance the cell has burned at any time up to this checkpoint, including now."],
  ["New in 30 min", "Chance the cell is unaffected now and first burns in the next 30 minutes."],
  ["New in 60 min", "Chance the cell is unaffected now and first burns in the next hour, including the first 30 minutes."],
];
const cellId = (i: number) => "C" + String(i).padStart(4, "0");
const indexOf = (id: string) => Number(id.slice(1));
const count = (n: number) => n.toLocaleString("en-GB");
const percent = (p: number) => p > 0 && p < .001 ? "<0.1%" : p < 1 && p > .999 ? ">99.9%" : `${+(p * 100).toFixed(1)}%`;

// Never prefetch later checkpoints. Hide prior results as soon as the path changes,
// including while a slow response is still in flight.
function useReplay<T>(path: string) {
  const [request, setRequest] = useState(0);
  const [result, setResult] = useState<{ path: string; request: number; data?: T; failed?: boolean }>();
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    fetch(fileUrl(path), { signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const data: T = await response.json();
        if (!signal.aborted) setResult({ path, request, data });
      })
      .catch(() => {
        if (!signal.aborted) setResult({ path, request, failed: true });
      });
    return () => controller.abort();
  }, [path, request]);
  const current = result?.path === path && result.request === request ? result : undefined;
  return { ...current, pending: !current, retry: () => setRequest((r) => r + 1) };
}

function Unavailable({ retry, failed }: { retry: () => void; failed?: boolean }) {
  return (
    <div className="mt-5 border-l-4 border-ink bg-paper p-5">
      <h3 className="t-title text-lg" role={failed ? "alert" : "status"}>
        {failed ? "Couldn’t read the local replay." : "Prepare the replay on this computer"}
      </h3>
      <p className="mt-2 max-w-2xl text-ink-soft">
        {failed && "Check that the local Fireline server is running. "}
        Choose the participant ZIP above. For the command line, run the following from the project folder, then refresh.
      </p>
      <code className="my-4 block w-fit rounded bg-sheet px-3 py-2 text-sm wrap-anywhere">python scripts/blackout.py PATH_TO_ZIP</code>
      <Button size="lg" className="min-h-11" onClick={retry}>Refresh replay</Button>
    </div>
  );
}

export function BlackoutView({ onLoaded }: { onLoaded?: () => void }) {
  const { data, pending, retry } = useReplay<Catalogue>("/api/blackout");
  const input = useRef<HTMLInputElement>(null);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");

  async function evaluate(file: File) {
    setFailure("");
    setMessage("");
    if (file.size > 8_000_000 || !file.name.toLowerCase().endsWith(".zip")) {
      setFailure("Choose the original participant ZIP, under 8 MB.");
      return;
    }
    setRunning(true);
    try {
      const response = await fetch(fileUrl("/api/blackout/run"), {
        method: "POST", headers: { "Content-Type": "application/zip" }, body: file,
      });
      const result = await response.json();
      if (!response.ok || !result.ready) {
        setFailure(result.detail || "Could not read the participant release.");
        return;
      }
      onLoaded?.();
      setMessage("Run complete. 40,960 blind cell forecasts and 60 unit decisions are ready. Download before closing the desk.");
      retry();
    } catch {
      setFailure("The local desk did not return a result. Check the server and try again.");
    } finally {
      setRunning(false);
    }
  }
  return (
    <section aria-labelledby="blackout-heading">
      <h2 id="blackout-heading" className="t-title text-[clamp(1.35rem,2.2vw,1.9rem)]">The Blackout · Synthetic replay</h2>
      <p className="mt-2 max-w-3xl text-ink-soft">
        Estimate where fire is spreading when sensors go quiet. Each checkpoint uses only packets that arrived by then.
        All six assignments are simulated.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <input type="file" accept=".zip,application/zip" ref={input} hidden aria-label="Participant ZIP"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void evaluate(file);
          }} />
        <Button className="min-h-11" disabled={running} onClick={() => input.current?.click()}>
          {running ? "Computing forecasts…" : "Run from ZIP"}
        </Button>
        {!running && data?.exportable && (
          <a className="inline-flex min-h-11 items-center px-2 font-semibold underline underline-offset-4"
            href={fileUrl("/api/blackout/export")} download>Download results</a>
        )}
        <span className="text-sm text-ink-soft">Runs on the desk computer. The input archive is discarded after processing.</span>
      </div>
      {failure && <p role="alert" className="mt-3 text-destructive">{failure}</p>}
      {message && <p role="status" className="mt-3">{message}</p>}
      {running ? <p role="status" className="py-10">Checking packet times, estimating fire spread and assigning six units across 15 checkpoints…</p>
        : pending ? <p role="status" className="py-10">Checking for a local replay…</p>
        : data?.ready && data.scenarios?.length && data.cutoffs?.length ? <Replay catalogue={data} />
        : <Unavailable retry={retry} failed={data?.ready !== false} />}
    </section>
  );
}

const choice = "t-label min-h-11 cursor-pointer border border-rule bg-paper px-1 text-sm hover:bg-accent aria-pressed:border-ink aria-pressed:bg-ink aria-pressed:text-paper";

function Replay({ catalogue }: { catalogue: Catalogue }) {
  const { scenarios, cutoffs } = catalogue;
  const first = Math.min(...cutoffs);
  const [scenario, setScenario] = useState(scenarios[0]);
  const [step, setStep] = useState(first);
  const [layer, setLayer] = useState(0);
  const { data, pending, retry } = useReplay<Frame>(`/api/blackout/${encodeURIComponent(scenario)}/${step}`);
  const valid = data?.scenario === scenario && data.step === step &&
    Array.isArray(data.probabilities) && data.probabilities.length === layers.length && data.probabilities.every((values) =>
      Array.isArray(values) && values.length === size * size && values.every((p) => Number.isFinite(p) && p >= 0 && p <= 1)) &&
    Array.isArray(data.orders) && data.orders.length === 6 && data.diagnostics?.sources;

  return (
    <>
      <div className="my-5 grid gap-3 border-y border-rule py-3 md:grid-cols-[3fr_5fr] lg:gap-8">
        <fieldset className="min-w-0">
          <legend className="t-label mb-1.5 text-sm text-ink-soft">
            Scenario · {scenario === "CAL01" ? "Calibration" : "Blind replay"}
          </legend>
          <div className="grid grid-cols-3 gap-1">
            {scenarios.map((name) => (
              <button type="button" key={name} className={choice} aria-pressed={name === scenario}
                onClick={() => { if (name !== scenario) { setScenario(name); setStep(first); } }}>
                {name}
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset className="min-w-0">
          <legend className="t-label mb-1.5 text-sm text-ink-soft">Elapsed time · Step {step} of the simulation</legend>
          <div className="grid grid-cols-5 gap-1">
            {cutoffs.map((s) => (
              <button type="button" key={s} className={choice} aria-pressed={step === s}
                aria-label={`Step ${s}, ${clock(s, 10)} elapsed`} onClick={() => setStep(s)}>
                {clock(s, 10).replace(" 00 min", "")}
              </button>
            ))}
          </div>
        </fieldset>
      </div>
      {pending ? <p role="status" className="py-10 text-center">Reading {scenario} at step {step}…</p>
        : valid ? <Checkpoint key={`${scenario}-${step}`} frame={data} layer={layer} setLayer={setLayer} />
        : <Unavailable retry={retry} failed />}
    </>
  );
}

// One shared, fixed probability scale for every scenario, time and layer.
const colours = ["--paper", "--ember", "--flame", "--char"];
const ramp = `linear-gradient(to right, ${colours.map((c) => `var(${c})`).join(",")})`;
const centreX = (i: number) => i % size + .5;
const centreY = (i: number) => Math.floor(i / size) + .5;

function ProbabilityMap({ values, label, cell, start, inspect }: {
  values: number[]; label: string; cell: number; start?: number; inspect: (cell: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    // Sample the CSS colour stops once. Each 100 m square stays a single flat colour.
    const theme = getComputedStyle(ctx.canvas);
    const gradient = ctx.createLinearGradient(.5, 0, 100.5, 0);
    colours.forEach((name, i) => gradient.addColorStop(i / (colours.length - 1), theme.getPropertyValue(name)));
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 101, 1);
    const pixels = ctx.getImageData(0, 0, 101, 1).data;
    const palette = Array.from({ length: 101 }, (_, i) => `rgb(${pixels.slice(4 * i, 4 * i + 3).join(",")})`);
    const px = ctx.canvas.width / size;
    values.forEach((p, i) => {
      ctx.fillStyle = palette[Math.round(100 * p)];
      ctx.fillRect((i % size) * px, Math.floor(i / size) * px, px, px);
    });
    ctx.fillStyle = theme.getPropertyValue("--ink");
    ctx.globalAlpha = .15;
    for (let k = 8 * px; k < ctx.canvas.width; k += 8 * px) {
      ctx.fillRect(k, 0, 2, ctx.canvas.height);
      ctx.fillRect(0, k, ctx.canvas.width, 2);
    }
    ctx.globalAlpha = 1;
  }, [values]);

  return (
    <figure className="mx-1">
      <div className="neatline relative bg-paper">
        <canvas ref={canvas} width={1024} height={1024} tabIndex={0} role="img"
          className="block w-full cursor-crosshair focus-visible:outline-offset-6"
          aria-label={`${label} probability map, 64 rows by 64 columns. Use arrow keys to inspect cells.`}
          onClick={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            const index = (v: number) => Math.max(0, Math.min(size - 1, Math.floor(size * v)));
            inspect(index((e.clientY - box.top) / box.height) * size + index((e.clientX - box.left) / box.width));
          }}
          onKeyDown={(e) => {
            const moves: Record<string, number> = {
              ArrowRight: cell % size < size - 1 ? 1 : 0, ArrowLeft: cell % size ? -1 : 0,
              ArrowUp: -size, ArrowDown: size,
            };
            if (!(e.key in moves)) return;
            e.preventDefault();
            const i = cell + moves[e.key];
            if (i >= 0 && i < size * size) inspect(i);
          }} />
        <svg aria-hidden className="pointer-events-none absolute inset-0 size-full" viewBox="0 0 64 64">
          {start !== undefined && (
            <g stroke="var(--s-mincut)" strokeWidth=".35">
              <line x1={centreX(start)} y1={centreY(start)} x2={centreX(cell)} y2={centreY(cell)} strokeDasharray=".7 .5" />
              <circle cx={centreX(start)} cy={centreY(start)} r=".8" fill="var(--paper)" />
            </g>
          )}
          <g transform={`translate(${centreX(cell)} ${centreY(cell)})`} fill="none">
            <circle r="1.25" stroke="var(--paper)" strokeWidth=".68" />
            <circle r="1.25" stroke="var(--s-mincut)" strokeWidth=".36" />
            <rect x="-.5" y="-.5" width="1" height="1" stroke="var(--ink)" strokeWidth=".14" />
          </g>
        </svg>
      </div>
      <figcaption className="t-num mt-4 flex items-center gap-3 text-sm text-ink-soft">
        0% <span className="h-3 flex-1 border border-rule" style={{ background: ramp }} aria-hidden /> 100%
        <span className="border-l border-rule pl-3">100 m cells</span>
      </figcaption>
    </figure>
  );
}

function ForecastCheck({ hits, minutes }: { hits: Hits; minutes: number }) {
  return (
    <section id="blackout-proof" aria-labelledby="proof-title" className="border-t-2 border-s-mincut pt-4">
      <h3 id="proof-title" className="t-title text-lg">{minutes}-minute check</h3>
      <p className="mt-1 text-sm">How many of each model’s top 100 cells became newly affected?</p>
      <dl className="t-num my-3 grid gap-2 text-sm">
        {([["Fireline", hits.model], ["Previous", hits.previous], ["Wind only", hits.radial]] as const).map(([name, value]) => (
          <div key={name} className={`grid grid-cols-[5rem_1fr_2rem] items-center gap-2 ${name === "Fireline" ? "font-semibold text-s-mincut" : ""}`}>
            <dt>{name}</dt>
            <dd className="contents">
              <span className="h-2 bg-muted" aria-hidden>
                <span className={`block h-full ${name === "Fireline" ? "bg-s-mincut" : "bg-ink-soft"}`} style={{ width: `${value}%` }} />
              </span>
              <span className="text-right">{value}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-sm text-ink-soft">CAL01 development data · {count(hits.total)} new cells across the grid. Scored after forecasting.</p>
    </section>
  );
}

function Checkpoint({ frame, layer, setLayer }: {
  frame: Frame; layer: number; setLayer: (index: number) => void;
}) {
  const { probabilities, orders, diagnostics } = frame;
  const proof = frame.scenario === "CAL01" ? frame.development : undefined;
  const hits = layer === 2 ? proof?.new_affected_3 : layer === 3 ? proof?.new_affected_6 : undefined;
  const [selection, select] = useState<{ cell: number; order?: Order }>();
  const values = probabilities[layer];
  const peak = values.reduce((best, p, i) => p > values[best] ? i : best, 0);
  const cell = selection?.cell ?? peak;
  const order = selection?.order;
  const uncertain = values.filter((p) => p >= .25 && p <= .75).length;
  const area = values.reduce((total, p) => total + p, 0);

  return (
    <div className="grid items-start gap-6 md:grid-cols-[1.1fr_1fr] xl:grid-cols-[1.45fr_1fr_.82fr] xl:gap-8">
      <Tabs value={layer} onValueChange={(v) => setLayer(Number(v))} className="mx-auto w-full min-w-0 max-w-[620px]">
        <TabsList aria-label="Fire probability" className="grid min-h-25 w-full grid-cols-2 gap-1 sm:min-h-13 sm:grid-cols-4 md:min-h-25 md:grid-cols-2 lg:min-h-13 lg:grid-cols-4">
          {layers.map(([label], i) => (
            <TabsTrigger className="t-label min-h-11 cursor-pointer px-1 text-sm whitespace-normal transition-none data-active:bg-ink! data-active:text-paper!"
              key={label} value={i}>{label}</TabsTrigger>
          ))}
        </TabsList>
        {layers.map(([label, caption], i) => (
          <TabsContent key={label} value={i}>
            <p className="mb-4 min-h-10 text-ink-soft">{caption}</p>
            <p className="t-label t-num mb-3 text-s-mincut md:hidden">{cellId(cell)} · {label} · {percent(values[cell])}</p>
            {i === layer && (
              <ProbabilityMap values={values} label={label} cell={cell}
                start={order?.target_cell ? indexOf(order.start_cell) : undefined} inspect={(cell) => select({ cell })} />
            )}
          </TabsContent>
        ))}
        <div className="mt-1 flex flex-wrap items-baseline justify-between gap-x-4 border-t border-rule pt-3">
          <span className="t-label">Expected area · {layers[layer][0].toLowerCase()}</span>
          <span className="t-figure text-xl">{area.toFixed(1)} ha</span>
        </div>
        <p className="text-sm text-ink-soft">Each cell covers one hectare. Expected area is the sum of the cell probabilities.</p>
      </Tabs>
      <div className="min-w-0">
        <section aria-labelledby="blackout-cell" className="border-t-2 border-ink bg-paper p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 id="blackout-cell" className="t-title text-lg">Cell {cellId(cell)}</h3>
            <span className="t-label text-sm text-s-mincut">
              {order ? `${order.unit_id} · ${order.target_cell ? "target" : "start"}` : selection ? "Selected" : "Highest probability"}
            </span>
          </div>
          <p className="mt-1 text-sm text-ink-soft">Tap a cell or use the arrow keys on the map.</p>
          <dl className="mt-4 grid gap-3 text-sm" aria-live="polite" aria-atomic="true">
            <div className="sr-only"><dt>Cell</dt><dd>{cellId(cell)}</dd></div>
            {layers.map(([label], i) => (
              <div key={label} className={`grid grid-cols-[7rem_1fr_4.5rem] items-center ${i === layer ? "font-semibold text-s-mincut" : ""}`}>
                <dt>{label}</dt>
                <dd className="contents">
                  <span className="h-1.5 bg-muted" aria-hidden>
                    <span className={`block h-full ${i === layer ? "bg-s-mincut" : "bg-ink-soft"}`}
                      style={{ width: `${100 * probabilities[i][cell]}%` }} />
                  </span>
                  <span className="t-num text-right">{percent(probabilities[i][cell])}</span>
                </dd>
              </div>
            ))}
          </dl>
          <Button variant="outline" className="mt-4 min-h-11 w-full" onClick={() => select(undefined)}>Find highest probability</Button>
        </section>
        <section className="mt-6" aria-labelledby="blackout-units">
          <h3 id="blackout-units" className="t-title text-lg">Unit assignments</h3>
          <p className="mt-1 text-sm text-ink-soft">Select a unit to inspect its assignment. The dashed line links the endpoints only.</p>
          <div className="mt-3 divide-y divide-rule border-y border-ink">
            {orders.map((unit) => (
              <button key={unit.unit_id} type="button" aria-pressed={order === unit}
                onClick={() => select({ cell: indexOf(unit.target_cell ?? unit.start_cell), order: unit })}
                className="t-num grid min-h-12 w-full cursor-pointer grid-cols-[auto_1fr_auto] items-center gap-3 px-2 py-2 text-left text-sm hover:bg-paper aria-pressed:bg-accent aria-pressed:text-s-mincut">
                <strong>{unit.unit_id}</strong>
                <span>
                  <span className="t-label block capitalize">{unit.action.replaceAll("_", " ").toLowerCase()}</span>
                  {unit.start_cell}{unit.target_cell && <> → {unit.target_cell}</>}
                </span>
                <span>{unit.eta_min === null ? "No ETA" : `${+unit.eta_min.toFixed(1)} min`}</span>
              </button>
            ))}
          </div>
        </section>
      </div>
      <aside className="grid min-w-0 gap-6 md:col-span-2 md:grid-cols-2 xl:col-span-1 xl:grid-cols-1" aria-label="Evidence at this checkpoint">
        {hits && <ForecastCheck hits={hits} minutes={layer === 2 ? 30 : 60} />}
        <section className="border-t-2 border-ink pt-4">
          <h3 className="t-title text-lg">Model uncertainty</h3>
          <p className="mt-4 flex items-baseline gap-2">
            <strong className="t-figure text-4xl">{count(uncertain)}</strong>
            <span className="t-num text-sm text-ink-soft">of 4,096 cells</span>
          </p>
          <p className="mt-2 text-sm">These cells have a probability between 25% and 75% for “{layers[layer][0]}”.</p>
          <p className="mt-2 text-sm text-ink-soft">Near 50%, either outcome is plausible. Even extreme estimates can be wrong when reports are missing.</p>
        </section>
        <section className="border-t border-ink pt-4">
          <h3 className="t-title text-lg">Sensor reliability</h3>
          <p className="mt-1 text-sm text-ink-soft">Packets through step {frame.step}</p>
          <dl className="mt-3 divide-y divide-rule border-y border-rule text-sm">
            {Object.entries({
              "Thermal used": diagnostics.thermal,
              "Weather used": diagnostics.weather,
              "Rejected or duplicate": diagnostics.rejected,
              "Cell and time conflicts": diagnostics.conflicts,
            }).map(([label, value]) => (
              <div key={label} className="flex justify-between gap-2 py-2">
                <dt>{label}</dt><dd className="t-num font-semibold">{count(value)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-sm text-ink-soft">
            {diagnostics.forecast === "fallback" ? "No recent heat evidence near the fire edge. Using the previous forecast method."
              : diagnostics.forecast === "thermal_only" ? "Heat reports locate the fire edge. Wind observations are unavailable."
              : diagnostics.forecast === "edge" ? "Heat and wind locate the fire edge. Late or conflicting reports carry less weight."
              : "Late or conflicting reports carry less weight."}
          </p>
          <h4 className="t-label mt-5">Thermal packets by source</h4>
          <dl className="mt-2 grid gap-2 text-sm">
            {Object.entries(diagnostics.sources).map(([source, value]) => (
              <div key={source} className="grid grid-cols-[auto_1fr_auto] items-center gap-3">
                <dt className="t-narrow">{source}</dt>
                <dd className="contents">
                  <span className="h-1.5 bg-muted" aria-hidden>
                    <span className="block h-full bg-ink-soft" style={{ width: `${100 * value / Math.max(1, diagnostics.thermal)}%` }} />
                  </span>
                  <span className="t-num">{count(value)}</span>
                </dd>
              </div>
            ))}
          </dl>
          {!diagnostics.thermal && <p className="text-sm">No usable thermal reports.</p>}
          <p className="t-num mt-5 border-t border-rule pt-3 text-sm">
            {diagnostics.weather ? <>Wind from the {compass(diagnostics.wind_from_deg)} · {Math.round(diagnostics.wind_from_deg)}° at {diagnostics.wind_ms.toFixed(1)} m/s</> : "No usable wind reports."}
          </p>
        </section>
      </aside>
    </div>
  );
}
