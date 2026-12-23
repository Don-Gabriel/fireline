"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Flame, Flag, LoaderCircle, Pause, Play, RadioTower, RotateCcw, Waypoints } from "lucide-react";
import { Choice, Fold, Notice, useMedia } from "@/components/desk";
import { Pick } from "@/components/scenario-form";
import { Button } from "@/components/ui/button";
import { clock, compass, fileUrl, getSite, type SiteLayers } from "@/lib/api";
import { drawBase } from "@/lib/mapdraw";

const sites = {
  masinagudi: "Masinagudi", ooty: "Ooty", coonoor: "Coonoor", mukurthi: "Mukurthi", hills: "Synthetic hills",
};
const turns = { 0: "No turn", 90: "90° turn", 180: "180° reversal" };
const factors = { 1: "1× reference", 2: "2× stress", 4: "4× stress" };
const methods = { edge: "Blackout edge", terrain: "Terrain + edge" };
const outages = { none: "None", partial: "Partial", thermal: "All thermal", total: "Thermal + weather" };
const effects = {
  none: "All sensors stay online.",
  partial: "One drone goes offline. Satellite reports take 30 minutes longer.",
  thermal: "All thermal feeds go offline. Weather reports continue.",
  total: "All thermal and weather feeds go offline.",
};
const choices = (items: Record<string, string>) => Object.entries(items).map(([id, name]) => ({ id, name }));

type Settings = {
  site: keyof typeof sites;
  seed: number;
  turn: keyof typeof turns;
  factor: keyof typeof factors;
  method: keyof typeof methods;
  outage: keyof typeof outages;
};
type Frame = {
  area: number;
  flames: number[];
  burned: number[];
  lines: number[];
  units: number[];
  targets: (number | null)[];
  prob30: number[];
  contained_min: number | null;
  attempts: number;
};
type Step = { step: number; wind_from: number; wind_ms: number; previous: Frame; updated: Frame };
type Trial = Settings & {
  mode: "CAL01" | "practice";
  ignition: number;
  terrain: number[];
  source_count: number;
  baseline_ha: number;
  positives: number;
  previous_ap: number | null;
  updated_ap: number | null;
  shift_step: number;
  start_step: number;
  end_step: number;
  steps: Step[];
};

const defaults: Settings = { site: "masinagudi", seed: 3107, factor: 1, turn: 90, outage: "partial", method: "edge" };
const side = 64;
const pixels = 16;
const width = side * pixels;
const x = (cell: number) => cell % side + .5;
const y = (cell: number) => Math.floor(cell / side) + .5;
const sameRun = (a: Settings, b: Settings) => a.site === b.site && a.seed === b.seed &&
  a.factor === b.factor && a.outage === b.outage && a.turn === b.turn && a.method === b.method;

type Evidence = {
  n: number; wins: number; ties: number; losses: number; delta_ha: number; ci95_ha: number[];
  previous_stops: number; terrain_stops?: number; updated_stops?: number;
};

function EvidencePanel({ method }: { method: Settings["method"] }) {
  const [results, setResults] = useState<Record<Settings["method"], Evidence>>();
  useEffect(() => {
    const controller = new AbortController();
    fetch(fileUrl("/api/trial/evidence"), { signal: controller.signal })
      .then((r) => r.ok ? r.json() : undefined).then(setResults).catch(() => {});
    return () => controller.abort();
  }, []);
  const r = results?.[method];
  if (!r) return null;
  return (
    <section aria-labelledby="trial-evidence" className="mt-10 border-t border-edge pt-5">
      <h3 id="trial-evidence" className="t-title">{methods[method]} across {r.n} paired simulations</h3>
      <p className="mt-1 text-sm text-ink-soft">
        CAL01-trained models, seeds {method === "terrain" ? "3200–3211" : "3100–3111"}, five landscapes, 90° and 180° turns, partial outage, all three spread rates.
        {" "}These figures stay fixed when you change the live fire.
      </p>
      <dl className="mt-4 grid gap-4 sm:grid-cols-3">
        {[
          [`${r.delta_ha.toFixed(2)} ha less`, `Mean area burned vs previous at 8 h, 95% interval ${r.ci95_ha.map(v => v.toFixed(2)).join(" to ")} ha less`],
          [`${r.wins} / ${r.ties} / ${r.losses}`, "Wins / ties / losses on area"],
          [`${r.previous_stops} / ${r.terrain_stops ?? r.updated_stops}`, "Fires fully stopped by 8 h, previous / updated"],
        ].map(([value, label]) => (
          <div key={label} className="flex flex-col-reverse justify-end gap-1">
            <dt className="text-sm text-ink-soft">{label}</dt><dd className="t-figure text-2xl">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-sm">
        The simulations show a smaller average fire. Faster containment remains unproven.
        {method === "terrain" && " The terrain forecast shares spread assumptions with the simulator."}
      </p>
    </section>
  );
}

function TerrainNote() {
  return <p className="mt-2 text-sm text-ink-soft">
    Terrain + edge is a trial-only forecast. It combines fire-edge evidence with travel times based on terrain and incoming wind.
    {" "}Only received reports inform the speed estimate. Losing the weather feed at 2 h disables this extra estimate to avoid using stale wind.
  </p>;
}

function useTerrain(site: Settings["site"]) {
  const [layers, setLayers] = useState<SiteLayers>();
  useEffect(() => {
    if (site === "hills") return;
    let current = true;
    getSite(site).then((result) => {
      if (current && result.rows === side && result.cols === side) setLayers(result);
    }).catch(() => {}); // The trial also carries a self-contained vegetation layer.
    return () => { current = false; };
  }, [site]);
  return useMemo(() => layers?.site === site ? drawBase(layers, pixels) : null, [layers, site]);
}

function Briefing({ settings, base }: { settings: Settings; base: HTMLCanvasElement | null }) {
  const preview = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (base) preview.current?.getContext("2d")?.drawImage(base, 0, 0);
  }, [base]);
  const events = [
    { time: "0 h", Icon: Flame, title: "One ignition", detail: "Both runs start with the same terrain, wind and six units. Keep the seed fixed to repeat the fire." },
    { time: "2 h", Icon: RadioTower, title: settings.turn ? `Wind turns ${settings.turn}°` : "No wind turn", detail: effects[settings.outage] },
    { time: "3, 5, 7 h", Icon: Waypoints, title: "Two forecasts", detail: "Each forecast guides its own six units. Watch where they treat cells to slow the spread." },
    { time: "8 h", Icon: Flag, title: "Compare outcomes", detail: "Check the area affected and the time spread stopped. A third run shows what happens without a response." },
  ];
  return (
    <div className="mt-5 grid gap-x-10 gap-y-6 md:grid-cols-[auto_minmax(0,1fr)]">
      <figure className="w-full max-w-[520px] md:w-[min(46vw,calc(100dvh-330px),640px)] md:max-w-none md:min-w-[320px]">
        <div className="grid aspect-square place-items-center bg-paper outline outline-1 outline-ink">
          {base ? <canvas ref={preview} width={width} height={width} className="block w-full"
            role="img" aria-label={`Terrain and contours around ${sites[settings.site]} before ignition`} />
            : <div className="max-w-64 px-4 text-center">
              <h3 className="t-title">{sites[settings.site]}</h3>
              <p className="mt-2 text-sm text-ink-soft">The vegetation map appears when the trial runs.</p>
            </div>}
        </div>
        <figcaption className="mt-2 flex justify-between gap-2 text-[0.8125rem]">
          <span>{sites[settings.site]}, 6.4 km across</span><span className="font-semibold">N ↑</span>
        </figcaption>
      </figure>
      <div className="max-w-[62ch]">
        <h3 className="t-title">Eight hours on one clock</h3>
        <ol className="mt-3 border-l-2 border-edge pl-5">
          {events.map(({ time, Icon, title, detail }) => (
            <li key={time} className="relative pb-5 last:pb-0">
              <span aria-hidden className="absolute top-0 -left-[33px] grid size-6 place-items-center rounded-full bg-ink text-white"><Icon className="size-3.5" /></span>
              <h4 className="font-semibold"><span className="t-num mr-2">{time}</span>{title}</h4>
              <p className="text-sm text-ink-soft">{detail}</p>
            </li>
          ))}
        </ol>
        <p className="t-caption mt-5">
          Runs locally with the CAL01 model if loaded in Blackout. Otherwise, the practice model compares wind alone with wind and heat at the fire edge.
        </p>
        {settings.method === "terrain" && <TerrainNote />}
      </div>
    </div>
  );
}

export function TrialView({ active }: { active: boolean }) {
  const [settings, setSettings] = useState(defaults);
  const [seed, setSeed] = useState(String(defaults.seed));
  const [trial, setTrial] = useState<Trial>();
  const [mode, setMode] = useState<Trial["mode"] | "unknown">();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const base = useTerrain(settings.site);
  const draft = { ...settings, seed: Number(seed) };
  const changed = trial && (!seed || !sameRun(trial, draft));
  const end = trial?.end_step ?? 0;

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    fetch(fileUrl("/api/blackout"), { signal: controller.signal, cache: "no-store" })
      .then((response) => response.ok ? response.json() : null)
      .then((data) => {
        if (!controller.signal.aborted) {
          const value = data?.trial_mode;
          setMode(value === "CAL01" || value === "practice" ? value : "unknown");
        }
      })
      .catch(() => { if (!controller.signal.aborted) setMode("unknown"); });
    return () => controller.abort();
  }, [active]);

  useEffect(() => {
    if (!playing || !active || step >= end) return;
    const timer = window.setTimeout(() => {
      setStep(step + 1);
      if (step + 1 === end) setPlaying(false);
    }, 450);
    return () => window.clearTimeout(timer);
  }, [playing, active, step, end]);

  function seek(target: number) {
    setPlaying(false);
    setStep(target);
  }

  async function run(request: Settings) {
    if (busy || !mode) return;
    setBusy(true);
    setPlaying(false);
    setError("");
    try {
      const response = await fetch(fileUrl("/api/trial"), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request),
      });
      const result = await response.json();
      if (!response.ok || !sameRun(result, request) || result.terrain?.length !== side * side ||
          result.steps?.length !== result.end_step + 1 || !result.steps[result.start_step]?.updated) {
        setError(typeof result.detail === "string" ? result.detail : "The simulator returned an incomplete trial. Run it again.");
        setTrial(undefined);
        return;
      }
      setTrial(result);
      setMode(result.mode);
      // A change in conditions holds the clock fixed, so the two runs are easy to compare.
      setStep(trial && request.site === trial.site && request.seed === trial.seed ? step : result.start_step);
    } catch {
      setTrial(undefined);
      setError("The local simulator did not return a trial. Check the Fireline server and try again.");
    } finally {
      setBusy(false);
    }
  }

  function change(patch: Partial<Settings>) {
    const next = { ...draft, ...patch };
    setSettings(next);
    setPlaying(false);
    setError("");
    // Give the user a chance to read the method disclosure before launching an experiment.
    if (trial && !changed && next.method === trial.method && !sameRun(trial, next)) void run(next);
  }

  const wide = useMedia("(min-width: 960px)");

  return (
    <section aria-labelledby="trial-title">
      <h2 id="trial-title" className="t-title">Does the updated forecast help six units contain the fire?</h2>
      <p className="mt-0.5 text-sm text-ink-soft" role="status">
        Live trial of The Blackout: both forecasts on the same simulated fire.{" "}
        <strong className="text-ink">{settings.method === "edge" ? "Blackout edge, the submission method." : "Terrain + edge, experimental."}</strong>{" "}
        {mode === "CAL01" ? "CAL01 model loaded for this session." :
          mode === "practice" ? "Practice model. Load the original ZIP in Blackout for a CAL01 trial." :
          mode === "unknown" ? "Model status unavailable. Check the result after running." : "Checking the local model…"}
      </p>
      <Fold key={wide || !trial ? "open" : "closed"} open={wide || !trial} title="Trial settings" className="rail mt-3 py-2 min-[960px]:py-3 min-[960px]:[&>summary]:hidden min-[960px]:[&>div]:pb-0">
        <form onSubmit={(event) => { event.preventDefault(); void run(draft); }}>
          <fieldset disabled={busy} className="mt-0! grid min-w-0 grid-cols-2 items-end gap-3 sm:grid-cols-3 lg:grid-cols-[1fr_.6fr_1fr_1fr_1.34fr_1.2fr_auto]">
            <legend className="sr-only">Trial settings</legend>
            <Pick id="trial-site" label="Terrain" options={choices(sites)} value={settings.site} onChange={(site) => change({ site: site as Settings["site"] })} />
            <label className="t-label min-w-0 text-ink-soft">
              Fire seed
              <input type="number" min={0} max={9999} required inputMode="numeric" value={seed}
                onChange={(event) => { setSeed(event.target.value); setPlaying(false); }}
                className="field mt-1 block" />
            </label>
            <Pick id="trial-factor" label="Spread rate" options={choices(factors)} value={String(settings.factor)} onChange={(v) => change({ factor: Number(v) as Settings["factor"] })} />
            <Pick id="trial-turn" label="Wind at 2 h" options={choices(turns)} value={String(settings.turn)} onChange={(v) => change({ turn: Number(v) as Settings["turn"] })} />
            <div className="max-[371px]:col-span-2">
              <Pick id="trial-outage" label="Sensor outage at 2 h" options={choices(outages)} value={settings.outage} onChange={(v) => change({ outage: v as Settings["outage"] })} />
            </div>
            <div className="max-[371px]:col-span-2">
              <Pick id="trial-method" label="Updated forecast" options={choices(methods)} value={settings.method} onChange={(v) => change({ method: v as Settings["method"] })} />
            </div>
            <Button type="submit" disabled={busy || !mode} className="col-span-full min-w-32 lg:col-span-1">
              {busy ? <><LoaderCircle aria-hidden data-icon="inline-start" className="animate-spin motion-reduce:animate-none" /> Running…</>
                : trial && !changed ? <><RotateCcw aria-hidden data-icon="inline-start" /> Run again</> : "Run trial"}
            </Button>
          </fieldset>
        </form>
      </Fold>
      {error && <Notice tone="danger" role="alert" className="mt-3">{error}</Notice>}
      <div role="status">
        {busy ? <Notice tone="info" className="mt-3">Computing both responses and the fire without intervention…</Notice>
          : changed ? <Notice tone="info" className="mt-3">Inputs changed. Run the trial to apply the new settings.</Notice> : null}
      </div>
      {trial && !busy && !changed ?
        <Replay trial={trial} base={base} step={step} seek={seek} playing={playing}
          toggle={() => { if (step === end) setStep(0); setPlaying(!playing); }} />
        : <Briefing settings={settings} base={base} />}
      <EvidencePanel method={settings.method} />
    </section>
  );
}

/** The two maps use a shared north-up survey base. Vegetation density substitutes for
 * cover and contours when the exercise only supplies its 4,096 terrain values. */
function paint(canvas: HTMLCanvasElement, base: HTMLCanvasElement | null, terrain: number[], frame: Frame) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const theme = getComputedStyle(canvas);
  const colour = (name: string) => theme.getPropertyValue(`--${name}`);
  const square = (cell: number, inset = 0) => ctx.fillRect(
    x(cell) - .5 + inset, y(cell) - .5 + inset, 1 - 2 * inset, 1 - 2 * inset,
  );
  ctx.setTransform(pixels, 0, 0, pixels, 0, 0);
  ctx.fillStyle = colour("paper");
  ctx.fillRect(0, 0, side, side);
  if (base) {
    ctx.globalAlpha = .82;
    ctx.drawImage(base, 0, 0, side, side);
  } else {
    ctx.fillStyle = colour("ink-soft");
    terrain.forEach((density, cell) => {
      ctx.globalAlpha = density ? .08 + density * .003 : 0;
      square(cell);
    });
  }
  ctx.fillStyle = colour("ink");
  ctx.globalAlpha = .15;
  for (let tick = 8; tick < side; tick += 8) {
    ctx.fillRect(tick, 0, .12, side);
    ctx.fillRect(0, tick, side, .12);
  }
  ctx.fillStyle = colour("ember");
  frame.prob30.forEach((percent, cell) => {
    if (!percent) return;
    ctx.globalAlpha = Math.sqrt(percent / 100);
    square(cell);
  });
  ctx.globalAlpha = 1;
  ctx.fillStyle = colour("char");
  frame.burned.forEach((cell) => square(cell));
  ctx.fillStyle = colour("flame");
  frame.flames.forEach((cell) => square(cell));
  ctx.fillStyle = colour("ember");
  frame.flames.forEach((cell) => square(cell, .24));
  ctx.fillStyle = colour("s-mincut");
  frame.lines.forEach((cell) => square(cell));
  ctx.fillStyle = colour("paper");
  frame.lines.forEach((cell) => square(cell, .32));
}

function TrialMap({ label, frame, trial, base, cell, inspect }: {
  label: string; frame: Frame; trial: Trial; base: HTMLCanvasElement | null;
  cell: number | null; inspect: (index: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (canvas.current) paint(canvas.current, base, trial.terrain, frame);
  }, [base, trial, frame]);

  return (
    <figure className="min-w-0">
      <figcaption className="mb-1.5 flex items-baseline justify-between gap-x-2">
        <h3 className="t-section">{label} forecast</h3>
        <span className="t-figure text-xl">{frame.area} ha</span>
      </figcaption>
      <div className="relative bg-paper outline outline-1 outline-ink">
        <canvas ref={canvas} width={width} height={width} role="img" tabIndex={0}
          className="block w-full cursor-crosshair"
          aria-label={`${label} fire map. Use arrow keys to inspect the same cell on both maps.`}
          onClick={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const index = (v: number) => Math.max(0, Math.min(side - 1, Math.floor(v * side)));
            inspect(index((event.clientY - box.top) / box.height) * side + index((event.clientX - box.left) / box.width));
          }}
          onKeyDown={(event) => {
            const start = cell ?? trial.ignition;
            const moves: Record<string, number> = {
              ArrowUp: -side, ArrowDown: side,
              ArrowLeft: start % side ? -1 : 0, ArrowRight: start % side === side - 1 ? 0 : 1,
              Home: -start, End: side * side - start - 1,
            };
            if (!(event.key in moves)) return;
            event.preventDefault();
            const next = start + moves[event.key];
            if (next >= 0 && next < side * side) inspect(next);
          }} />
        <svg className="pointer-events-none absolute inset-0 size-full overflow-visible" viewBox="0 0 64 64" aria-hidden>
          {frame.targets.map((target, index) => target !== null && (
            <g key={index} stroke="var(--ink)" strokeWidth=".25">
              <line x1={x(frame.units[index])} y1={y(frame.units[index])} x2={x(target)} y2={y(target)} strokeDasharray=".72 .52" />
              <circle cx={x(target)} cy={y(target)} r=".6" fill="var(--paper)" />
            </g>
          ))}
          {frame.units.map((unit, index) => (
            <g key={index} transform={`translate(${x(unit)} ${y(unit)})`}>
              <circle r="1.28" fill="var(--ink)" stroke="var(--paper)" strokeWidth=".24" />
              <text textAnchor="middle" y=".63" fill="var(--paper)" fontSize="1.78" fontWeight="700">{index + 1}</text>
            </g>
          ))}
          {cell !== null && <g transform={`translate(${x(cell)} ${y(cell)})`} fill="none">
            <circle r="1.65" stroke="var(--paper)" strokeWidth=".75" />
            <circle r="1.65" stroke="var(--ink)" strokeWidth=".36" />
            <rect x="-.5" y="-.5" width="1" height="1" stroke="var(--ink)" strokeWidth=".15" />
          </g>}
        </svg>
      </div>
      <p className="t-num mt-1.5 flex flex-wrap gap-x-4 text-[0.8125rem] text-ink-soft">
        <span>{frame.flames.length} burning</span><span>{frame.lines.length} treated</span><span>{frame.attempts} attempts</span>
      </p>
    </figure>
  );
}

function Outcome({ trial }: { trial: Trial }) {
  const { previous, updated } = trial.steps[trial.end_step];
  const difference = previous.area - updated.area;
  const scale = Math.max(previous.area, updated.area, trial.baseline_ha, 1);
  const stop = ({ contained_min }: Frame) => contained_min === null
    ? "Still spreading at 8 h" : `Spread stopped at ${clock(contained_min, 1)}`;
  const rows = [
    ["No response", trial.baseline_ha, "bg-s-none"],
    ["Previous", previous.area, "bg-ink"],
    ["Updated", updated.area, "bg-s-mincut"],
  ] as const;
  return (
    <section aria-labelledby="trial-outcome" className="rounded-xl bg-paper p-4">
      <h3 id="trial-outcome" className="t-label text-ink-soft">Area affected after 8 h</h3>
      <p className="t-title mb-3">
        {difference === 0 ? "Tied on area" : `${Math.abs(difference)} ha ${difference > 0 ? "less" : "more"} with the update`}
      </p>
      <dl className="t-num grid gap-3">
        {rows.map(([name, area, colour]) => (
          <div key={name} className="flex flex-wrap justify-between gap-1 text-sm">
            <dt>{name}</dt>
            <dd className="contents">
              <strong>{area} ha</strong>
              <span aria-hidden className="meter block h-2 w-full bg-rule">
                <span className={`block h-full ${colour}`} style={{ width: `${100 * area / scale}%` }} />
              </span>
              {name !== "No response" && <span className="text-ink-soft">{stop(name === "Previous" ? previous : updated)}</span>}
            </dd>
          </div>
        ))}
      </dl>
      <h4 className="mt-4 text-sm font-semibold">30-minute forecast at 3 h</h4>
      {trial.previous_ap !== null && trial.updated_ap !== null ?
        <p className="mt-1 text-sm">
          Average precision: previous <b>{trial.previous_ap.toFixed(3)}</b>, updated <b>{trial.updated_ap.toFixed(3)}</b>
          <span className="mt-1 block text-ink-soft">Higher is better. Scored against {trial.positives} new cells in the run without intervention.</span>
        </p> : <p className="mt-1 text-sm">No new spread to rank in the next 30 minutes.</p>}
      <p className="t-caption mt-3">
        Area counts every cell reached. In this simulator, slow spread can continue after visible flames fade.
      </p>
    </section>
  );
}

function describeCell(frame: Frame, cell: number) {
  const state = frame.flames.includes(cell) ? "burning" : frame.burned.includes(cell) ? "burned" :
    frame.lines.includes(cell) ? "treated" : "unaffected";
  return frame.prob30.length ? `${state}, ${frame.prob30[cell]}% forecast` : state;
}

function Replay({ trial, base, step, playing, seek, toggle }: {
  trial: Trial; base: HTMLCanvasElement | null; step: number; playing: boolean;
  seek: (target: number) => void; toggle: () => void;
}) {
  const [cell, setCell] = useState<number | null>(null);
  const { previous, updated, wind_from, wind_ms } = trial.steps[step];
  const shifted = step >= trial.shift_step;
  const issue = step - (step - trial.start_step) % 12;
  const showForecast = previous.prob30.length > 0;
  const jumps = [0, trial.shift_step, trial.start_step, 30, 42, trial.end_step];
  const inspect = (index: number) => { seek(step); setCell(index); };
  const both = useMedia("(min-width: 640px)");
  const [shown, setShown] = useState<"previous" | "updated">("updated");

  return (
    <div className="mt-4 grid items-start gap-x-8 gap-y-6 lg:grid-cols-[auto_minmax(17rem,30rem)]">
      <div className="w-full min-w-0 lg:w-[clamp(600px,calc((100dvh-392px)*2+24px),calc(min(100vw,var(--page-max))-24.5rem))]">
        {!both && (
          <Choice label="Forecast shown" hideLabel className="mb-3" value={shown} onChange={setShown}
            options={[{ id: "previous", name: `Previous, ${previous.area} ha` }, { id: "updated", name: `Updated, ${updated.area} ha` }]} />
        )}
        <div className="grid gap-6 sm:grid-cols-2">
          {(both || shown === "previous") && <TrialMap label="Previous" trial={trial} frame={previous} base={base} cell={cell} inspect={inspect} />}
          {(both || shown === "updated") && <TrialMap label="Updated" trial={trial} frame={updated} base={base} cell={cell} inspect={inspect} />}
        </div>

        <section aria-label="Replay both forecasts" className="mt-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-0">
            <Button className="w-24" onClick={toggle}>
              {playing ? <Pause aria-hidden data-icon="inline-start" /> : <Play aria-hidden data-icon="inline-start" />}
              {playing ? "Pause" : step === trial.end_step ? "Replay" : "Play"}
            </Button>
            <input type="range" min={0} max={trial.end_step} value={step}
              aria-label="Time since ignition" aria-valuetext={clock(step, 10)}
              onChange={(event) => seek(Number(event.target.value))} className="block h-9 min-w-20 cursor-pointer accent-ink max-sm:order-last max-sm:w-full sm:flex-1" />
            <p className="t-figure ml-auto min-w-24 text-right text-lg">+{clock(step, 10)}</p>
          </div>
          <div className="mt-1 grid grid-cols-6 gap-[3px] rounded-md bg-[#cbd7e0] p-[3px]">
            {jumps.map((time, index) => (
              <button type="button" key={time} aria-current={time === step ? "step" : undefined}
                className="min-h-8 rounded-[4px] px-0.5 text-sm font-semibold text-ink-soft transition-colors duration-150 hover:text-ink aria-[current=step]:bg-ink aria-[current=step]:text-white max-[639px]:min-h-11"
                onClick={() => seek(time)}>
                {time / 6} h{" "}
                <span className="font-medium max-sm:sr-only">{["Start", "Sensors", "Forecast", "Forecast", "Forecast", "Final"][index]}</span>
              </button>
            ))}
          </div>
          <p className="t-num mt-2 flex items-center gap-1.5 text-sm">
            <ArrowUp aria-hidden className="size-4 shrink-0" style={{ transform: `rotate(${wind_from + 180}deg)` }} />
            Simulated wind from the {compass(wind_from)}, {wind_ms.toFixed(1)} m/s
          </p>
        </section>

        <p className="t-num mt-2 min-h-10 text-sm" aria-live="polite">
          {cell === null ? <span className="text-ink-soft">Select a cell on either map or use arrow keys to inspect both responses.</span> :
            <>Row {Math.floor(cell / side) + 1}, column {cell % side + 1}. Previous: {describeCell(previous, cell)}. Updated: {describeCell(updated, cell)}.</>}
        </p>
        <ul aria-label="Map legend" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.8125rem]">
          <li className="flex items-center gap-1.5"><span className="swatch size-3.5 border-[3px] border-flame bg-(--ember)" />Burning</li>
          <li className="flex items-center gap-1.5"><span className="swatch size-3.5 bg-char" />Earlier burn</li>
          <li className="flex items-center gap-1.5"><span className="swatch size-3.5 border-4 border-s-mincut bg-paper" />Treated line</li>
          <li className="flex items-center gap-1.5"><span aria-hidden className="grid size-4 place-items-center rounded-full bg-ink text-[0.6875rem] text-white">1</span>Unit</li>
          <li><span aria-hidden>┄○ </span>Next target</li>
          <li className="flex items-center gap-1.5"><span className="swatch size-3.5 bg-(--ember)" />{showForecast ? `Chance of a new burn from ${clock(issue, 10)} to ${clock(issue + 3, 10)}, darker is likelier` : "30-minute forecast, shown from 3, 5 and 7 h"}</li>
          <li className="text-ink-soft">100 m cells, north up</li>
        </ul>
      </div>

      <aside className="grid min-w-0 gap-5 sm:grid-cols-2 lg:grid-cols-1">
        <Outcome trial={trial} />
        <div>
          <h3 className="t-section">Sensor coverage</h3>
          <p className="t-num mt-1 text-sm">
            {shifted ? trial.source_count : 4} of 4 thermal feeds. Weather {shifted && trial.outage === "total" ? "offline" : "online"}.{" "}
            <span className="text-ink-soft">{shifted ? effects[trial.outage] : "The selected conditions take effect at 2 h."}</span>
          </p>
          <h3 className="t-section mt-4">What changed?</h3>
          <p className="mt-1 text-sm text-ink-soft">
            {trial.mode === "practice" ?
              "The previous forecast uses wind. The update adds heat observations near the fire edge when available." :
              "Both forecasts use the CAL01 model. The update adds evidence from recent heat reports near the fire edge."}
            {" "}The same dispatch rules assign units in both runs.
          </p>
          {trial.method === "terrain" && <TerrainNote />}
          <p className="t-caption mt-2">After changing the forecast method or seed, press Run trial. Other settings rerun the current fire automatically.</p>
        </div>
      </aside>
    </div>
  );
}
