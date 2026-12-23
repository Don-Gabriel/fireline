"use client";

import { useEffect, useRef, useState } from "react";
import { Blank, Choice, Fold, Notice } from "@/components/desk";
import { Pick } from "@/components/scenario-form";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "cn";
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
    <div className="rail mt-4 max-w-[760px] p-6">
      <h3 className="t-title" role={failed ? "alert" : "status"}>
        {failed ? "Couldn’t read the local replay." : "Prepare the replay on this computer"}
      </h3>
      <p className="mt-2">
        {failed && "Check that the local Fireline server is running. "}
        Choose the participant ZIP above. For the command line, run the following from the project folder, then refresh.
      </p>
      <code className="t-num my-4 block w-fit rounded-md bg-paper px-3 py-2 text-sm wrap-anywhere">python scripts/blackout.py PATH_TO_ZIP</code>
      <Button variant="outline" onClick={retry}>Refresh replay</Button>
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
      <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-2">
        <div>
          <h2 id="blackout-heading" className="t-title">Where the fire is when sensors go quiet</h2>
          <p className="mt-0.5 max-w-[120ch] text-sm text-ink-soft">
            Synthetic replay of The Blackout. Each checkpoint uses only packets that arrived by then. All six assignments are simulated.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input type="file" accept=".zip,application/zip" ref={input} hidden aria-label="Participant ZIP"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void evaluate(file);
            }} />
          {!running && data?.exportable && (
            <a className={cn(buttonVariants({ variant: "outline" }))} href={fileUrl("/api/blackout/export")} download>Download results</a>
          )}
          <Button variant={data?.ready ? "outline" : "default"} disabled={running} onClick={() => input.current?.click()}
            title="Runs on the desk computer. The input archive is discarded after processing.">
            {running ? "Computing forecasts…" : "Run from ZIP"}
          </Button>
        </div>
      </div>
      {failure && <Notice tone="danger" role="alert" className="mt-3">{failure}</Notice>}
      {message && <Notice tone="ok" role="status" className="mt-3">{message}</Notice>}
      {running ? <Blank busy className="mt-4" title="Computing forecasts">Checking packet times, estimating fire spread and assigning six units across 15 checkpoints…</Blank>
        : pending ? <Blank busy className="mt-4" title="Checking for a local replay" />
        : data?.ready && data.scenarios?.length && data.cutoffs?.length ? <Replay catalogue={data} />
        : <Unavailable retry={retry} failed={data?.ready !== false} />}
      <p className="t-caption mt-6">The participant ZIP is read on the desk computer. The input archive is discarded after processing.</p>
    </section>
  );
}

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
      <div className="rail my-3 grid items-end gap-x-6 gap-y-3 py-2.5 md:grid-cols-[15rem_minmax(0,34rem)]">
        <Pick id="blackout-scenario" label="Scenario" value={scenario}
          options={scenarios.map((name) => ({ id: name, name: `${name}, ${name === "CAL01" ? "calibration" : "blind replay"}` }))}
          onChange={(name) => { if (name !== scenario) { setScenario(name); setStep(first); } }} />
        <Choice label={`Elapsed time, step ${step} of the simulation`} value={step} onChange={setStep}
          options={cutoffs.map((s) => ({ id: s, name: clock(s, 10).replace(" 00 min", ""), hint: `Step ${s}, ${clock(s, 10)} elapsed` }))} />
      </div>
      {pending ? <Blank busy title={`Reading ${scenario} at step ${step}`} />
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
    <figure>
      <div className="relative bg-paper outline outline-1 outline-ink">
        <canvas ref={canvas} width={1024} height={1024} tabIndex={0} role="img"
          className="block w-full cursor-crosshair"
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
      <figcaption className="t-num mt-2 flex items-center gap-3 text-[0.8125rem]">
        0% <span className="swatch h-3 flex-1 border border-edge" style={{ background: ramp }} aria-hidden /> 100%
        <span className="pl-3 text-ink-soft">100 m cells</span>
      </figcaption>
    </figure>
  );
}

function ForecastCheck({ hits, minutes }: { hits: Hits; minutes: number }) {
  return (
    <section id="blackout-proof" aria-labelledby="proof-title">
      <h3 id="proof-title" className="t-section">{minutes}-minute check</h3>
      <p className="mt-1 text-sm">How many of each model’s top 100 cells became newly affected?</p>
      <dl className="t-num my-3 grid gap-2 text-sm">
        {([["Fireline", hits.model], ["Previous", hits.previous], ["Wind only", hits.radial]] as const).map(([name, value]) => (
          <div key={name} className={`grid grid-cols-[5rem_1fr_2rem] items-center gap-2 ${name === "Fireline" ? "font-semibold text-s-mincut" : ""}`}>
            <dt>{name}</dt>
            <dd className="contents">
              <span className="meter h-2 bg-rule" aria-hidden>
                <span className={`block h-full ${name === "Fireline" ? "bg-s-mincut" : "bg-ink-soft"}`} style={{ width: `${value}%` }} />
              </span>
              <span className="text-right">{value}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="t-caption">CAL01 development data, {count(hits.total)} new cells across the grid. Scored after forecasting.</p>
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

  const inspected = order ? `${order.unit_id} ${order.target_cell ? "target" : "start"}` : selection ? "Selected cell" : "Highest probability";

  return (
    <div className="grid items-start gap-x-8 gap-y-6 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] xl:grid-cols-[auto_minmax(300px,1fr)_minmax(260px,.8fr)]">
      <div className="min-w-0 xl:w-[min(44vw,calc(100dvh-352px),var(--map-max))] xl:min-w-[416px]">
        <Choice label="Fire probability shown" hideLabel columns="grid-cols-2 sm:max-md:grid-cols-4 lg:grid-cols-[repeat(4,auto)]" value={layer} onChange={setLayer} options={layers.map(([name], id) => ({ id, name }))} />
        <p className="t-caption mt-1.5 mb-2 min-h-9 lg:min-h-[18px]">{layers[layer][1]}</p>
        <ProbabilityMap values={values} label={layers[layer][0]} cell={cell}
          start={order?.target_cell ? indexOf(order.start_cell) : undefined} inspect={(cell) => select({ cell })} />
        <p className="mt-2 flex flex-wrap items-baseline gap-x-2 text-sm">
          <span className="t-figure text-xl">{area.toFixed(1)} ha</span>
          <span>expected area, {layers[layer][0].toLowerCase()}</span>
        </p>
        <p className="t-caption">Each cell covers one hectare. Expected area is the sum of the cell probabilities.</p>
      </div>

      <div className="flex min-w-0 flex-col gap-6">
        <section aria-labelledby="blackout-cell" className="rounded-xl bg-paper p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <h3 id="blackout-cell" className="t-order">Cell {cellId(cell)}</h3>
            <span className="t-label text-s-mincut">{inspected}</span>
          </div>
          <dl className="mt-2 grid gap-1.5 text-sm" aria-live="polite" aria-atomic="true">
            <div className="sr-only"><dt>Cell</dt><dd>{cellId(cell)}</dd></div>
            {layers.map(([label], i) => (
              <div key={label} className={`grid grid-cols-[7rem_1fr_4rem] items-center ${i === layer ? "font-semibold" : ""}`}>
                <dt>{label}</dt>
                <dd className="contents">
                  <span className="meter h-2 bg-rule" aria-hidden>
                    <span className={`block h-full ${i === layer ? "bg-s-mincut" : "bg-edge"}`}
                      style={{ width: `${100 * probabilities[i][cell]}%` }} />
                  </span>
                  <span className="t-num text-right">{percent(probabilities[i][cell])}</span>
                </dd>
              </div>
            ))}
          </dl>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4">
            <p className="t-caption">Tap a cell or use the arrow keys on the map.</p>
            <button type="button" className="quiet max-[639px]:min-h-11!" onClick={() => select(undefined)}>Find highest probability</button>
          </div>
        </section>

        <section aria-labelledby="blackout-units">
          <h3 id="blackout-units" className="t-section">Six unit assignments</h3>
          <p className="t-caption">Select a unit to inspect its assignment. The dashed line links the endpoints only.</p>
          <div className="mt-2 divide-y divide-rule border-y border-edge">
            {orders.map((unit) => (
              <button key={unit.unit_id} type="button" aria-pressed={order === unit}
                onClick={() => select({ cell: indexOf(unit.target_cell ?? unit.start_cell), order: unit })}
                className="t-num grid min-h-10 w-full cursor-pointer grid-cols-[3rem_1fr_auto] items-center gap-3 px-2 py-1 text-left text-sm hover:bg-paper aria-pressed:bg-plan-tint aria-pressed:shadow-[inset_3px_0_0_var(--s-mincut)] max-[639px]:min-h-12">
                <strong>{unit.unit_id}</strong>
                <span className="flex flex-wrap gap-x-3">
                  <span className="font-medium">{unit.action.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}</span>
                  <span className="text-ink-soft">{unit.start_cell}{unit.target_cell && <> to {unit.target_cell}</>}</span>
                </span>
                <span>{unit.eta_min === null ? "No ETA" : `${+unit.eta_min.toFixed(1)} min`}</span>
              </button>
            ))}
          </div>
        </section>
      </div>

      <aside className="grid min-w-0 gap-6 md:col-span-2 md:grid-cols-2 xl:col-span-1 xl:grid-cols-1" aria-label="Evidence at this checkpoint">
        {hits && <ForecastCheck hits={hits} minutes={layer === 2 ? 30 : 60} />}
        <section>
          <h3 className="t-section">Model uncertainty</h3>
          <p className="mt-1 flex items-baseline gap-2">
            <strong className="t-figure text-3xl">{count(uncertain)}</strong>
            <span className="t-num text-sm text-ink-soft">of 4,096 cells</span>
          </p>
          <p className="mt-1 text-sm">These cells have a probability between 25% and 75% for “{layers[layer][0]}”.</p>
          <p className="t-caption mt-1">Near 50%, either outcome is plausible. Even extreme estimates can be wrong when reports are missing.</p>
        </section>
        <section>
          <h3 className="t-section">Sensor reliability</h3>
          <p className="mt-1 text-sm">
            {diagnostics.forecast === "fallback" ? "No recent heat evidence near the fire edge. Using the previous forecast method."
              : diagnostics.forecast === "thermal_only" ? "Heat reports locate the fire edge. Wind observations are unavailable."
              : diagnostics.forecast === "edge" ? "Heat and wind locate the fire edge. Late or conflicting reports carry less weight."
              : "Late or conflicting reports carry less weight."}
          </p>
          <p className="t-num mt-1 text-sm">
            {diagnostics.weather ? <>Wind from the {compass(diagnostics.wind_from_deg)}, {Math.round(diagnostics.wind_from_deg)}° at {diagnostics.wind_ms.toFixed(1)} m/s.</> : "No usable wind reports."}
          </p>
          <Fold className="mt-1" title={`Packets through step ${frame.step}`}>
            <dl>
              {Object.entries({
                "Thermal used": diagnostics.thermal,
                "Weather used": diagnostics.weather,
                "Rejected or duplicate": diagnostics.rejected,
                "Cell and time conflicts": diagnostics.conflicts,
              }).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-2 border-b border-rule py-1.5">
                  <dt>{label}</dt><dd className="t-num font-semibold">{count(value)}</dd>
                </div>
              ))}
            </dl>
            <h4 className="mt-3 font-semibold">Thermal packets by source</h4>
            <dl className="mt-1 grid gap-1.5">
              {Object.entries(diagnostics.sources).map(([source, value]) => (
                <div key={source} className="grid grid-cols-[auto_1fr_auto] items-center gap-3">
                  <dt>{source}</dt>
                  <dd className="contents">
                    <span className="meter h-2 bg-rule" aria-hidden>
                      <span className="block h-full bg-edge" style={{ width: `${100 * value / Math.max(1, diagnostics.thermal)}%` }} />
                    </span>
                    <span className="t-num">{count(value)}</span>
                  </dd>
                </div>
              ))}
            </dl>
            {!diagnostics.thermal && <p>No usable thermal reports.</p>}
          </Fold>
        </section>
      </aside>
    </div>
  );
}
