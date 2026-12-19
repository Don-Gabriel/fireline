"use client";

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { FireMap } from "@/components/fire-map";
import { Dispatch, Ledger } from "@/components/ledger";
import { ScenarioForm } from "@/components/scenario-form";
import { Timeline } from "@/components/timeline";
import { Switch } from "@/components/ui/switch";
import { getSite, ha, postRun, STRATEGY_COLOUR, type Meta, type Run, type RunRequest, type RunResult, type SiteLayers } from "@/lib/api";

const ABOUT: Record<Run["key"], string> = {
  none: "The fire is left alone.",
  nearest: "Every unit goes to the closest burning edge.",
  mincut: "Units build the shortest line the fire cannot reach in time.",
};

function Swatch({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <span className="flex items-center gap-1.5 whitespace-nowrap">
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="shrink-0">{children}</svg>
      {label}
    </span>
  );
}

function Legend() {
  return (
    <div className="t-narrow flex flex-wrap gap-x-4 gap-y-1.5 text-[13px] text-ink-soft">
      <Swatch label="Burning now"><rect width="16" height="16" fill="var(--flame)" /><rect x="4" y="4" width="8" height="8" fill="var(--ember)" /></Swatch>
      <Swatch label="Burned"><rect width="16" height="16" fill="var(--char)" opacity="0.8" /></Swatch>
      <Swatch label="Put out"><rect width="16" height="16" fill="var(--char)" opacity="0.8" /><rect x="6" y="6" width="4" height="4" fill="var(--sheet)" /></Swatch>
      <Swatch label="Fire line built"><rect x="1" y="1" width="14" height="14" fill="var(--ink)" /><rect x="6" y="6" width="4" height="4" fill="var(--paper)" /></Swatch>
      <Swatch label="Line planned"><rect x="2.5" y="2.5" width="11" height="11" fill="none" stroke="var(--s-mincut)" strokeWidth="2" strokeDasharray="4 2.5" /></Swatch>
      <Swatch label="Ground crew"><circle cx="8" cy="8" r="5.5" fill="var(--ink)" stroke="var(--paper)" strokeWidth="1.5" /></Swatch>
      <Swatch label="Helicopter"><path d="M8 1 L15 8 L8 15 L1 8 Z" fill="var(--ink)" stroke="var(--paper)" strokeWidth="1.5" /></Swatch>
      <Swatch label="Station"><rect x="2" y="2" width="12" height="12" fill="var(--paper)" stroke="var(--ink)" strokeWidth="1.6" /><path d="M2 2 L14 14" stroke="var(--ink)" strokeWidth="1.6" /></Swatch>
      <Swatch label="Where it started"><path d="M8 1 L9.8 6 L15 6 L10.8 9.2 L12.4 14.5 L8 11.3 L3.6 14.5 L5.2 9.2 L1 6 L6.2 6 Z" fill="var(--paper)" stroke="var(--char)" strokeWidth="1.2" /></Swatch>
      <Swatch label="Built-up ground"><rect width="16" height="16" fill="#d99a96" /></Swatch>
      <Swatch label="Contour"><path d="M0 11 C5 4, 10 13, 16 5" fill="none" stroke="var(--contour)" strokeWidth="1.4" /></Swatch>
    </div>
  );
}

export function ResponseView({ meta, request, onRequest, active = true }: { meta: Meta; request: RunRequest; onRequest: (q: RunRequest) => void; active?: boolean }) {
  const [layers, setLayers] = useState<SiteLayers | null>(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [ran, setRan] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showNone, setShowNone] = useState(true);
  const [showRisk, setShowRisk] = useState(false);
  const [showRecorded, setShowRecorded] = useState(false);
  const [only, setOnly] = useState<Run["key"]>("mincut");
  const started = useRef(false);
  // The controls sit in the left margin on a wide screen and fold away above the maps on a narrow one.
  const wide = useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia("(min-width: 1280px)");
      mq.addEventListener("change", notify);
      return () => mq.removeEventListener("change", notify);
    },
    () => window.matchMedia("(min-width: 1280px)").matches,
    () => true,
  );

  const maxStep = useMemo(() => (result ? Math.max(...result.runs.map((r) => r.burned_ha.length - 1)) : 0), [result]);
  const dirty = ran !== JSON.stringify(request);

  const run = useCallback(async (q: RunRequest) => {
    setBusy(true);
    setError(null);
    try {
      const [res, lay] = await Promise.all([postRun(q), getSite(q.site)]);
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const end = Math.max(...res.runs.map((r) => r.burned_ha.length - 1));
      setLayers(lay);
      setResult(res);
      setRan(JSON.stringify(q));
      setStep(reduce ? end : 0);
      setPlaying(!reduce);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong running the fire.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void run(request);
  }, [run, request]);

  // The shared clock: one step (ten minutes of fire) roughly every tenth of a second.
  useEffect(() => {
    if (!playing || !result) return;
    const id = window.setInterval(() => {
      setStep((s) => {
        if (s >= maxStep) {
          setPlaying(false);
          return s;
        }
        return s + 1;
      });
    }, 110);
    return () => window.clearInterval(id);
  }, [playing, result, maxStep]);

  useEffect(() => {
    if (!active) return;
    function onKey(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      if (!result || (el && el.closest("input, select, textarea, button, [role=slider], [role=combobox], [role=listbox], [role=tab]"))) return;
      if (e.key === "ArrowRight") { setPlaying(false); setStep((s) => Math.min(maxStep, s + 1)); e.preventDefault(); }
      if (e.key === "ArrowLeft") { setPlaying(false); setStep((s) => Math.max(0, s - 1)); e.preventDefault(); }
      if (e.key === " ") { setPlaying((p) => !p); e.preventDefault(); }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, result, maxStep]);

  const marks = useMemo(() => ({ showRisk, showRecorded }), [showRisk, showRecorded]);
  const pickSecondFire = request.second_fire_hour > 0
    ? (cell: [number, number]) => onRequest({ ...request, second_fire_cell: cell })
    : undefined;

  const headline = useMemo(() => {
    if (!result) return null;
    const [none, nearest, mincut] = result.runs.map((r) => r.metrics.final_ha);
    const place = result.scenario.site_name;
    if (mincut < nearest - 0.5) return `Minimum cut holds the ${place} fire to ${ha(mincut)} ha. Nearest flame lets it reach ${ha(nearest)} ha, and left alone it burns ${ha(none)} ha.`;
    if (mincut > nearest + 0.5) return `On this fire nearest flame does better: ${ha(nearest)} ha against ${ha(mincut)} ha for minimum cut. Left alone it burns ${ha(none)} ha.`;
    return `Both responses hold the ${place} fire to about ${ha(mincut)} ha. Left alone it burns ${ha(none)} ha.`;
  }, [result]);

  return (
    <div className="grid gap-x-8 gap-y-8 xl:grid-cols-[236px_minmax(0,1fr)] min-[1760px]:grid-cols-[236px_minmax(0,1fr)_340px]">
      <aside className="xl:border-r xl:border-rule xl:pr-7">
        {wide ? (
          <ScenarioForm meta={meta} value={request} busy={busy} dirty={dirty} onChange={(p) => onRequest({ ...request, ...p })} onRun={() => run(request)} />
        ) : (
          <details>
            <summary className="t-label flex min-h-11 cursor-pointer items-center text-base">Change the fire or the response</summary>
            <div className="mt-3 max-w-md">
              <ScenarioForm meta={meta} value={request} busy={busy} dirty={dirty} onChange={(p) => onRequest({ ...request, ...p })} onRun={() => run(request)} />
            </div>
          </details>
        )}
      </aside>

      <div className="min-w-0">
        {error && (
          <p role="alert" className="mb-4 border-l-4 border-destructive bg-paper px-4 py-3 text-sm">{error}</p>
        )}
        {!result || !layers ? (
          <p className="t-label py-24 text-center text-ink-soft">{busy ? "Running the three responses on this fire" : "Run a fire to see the three responses."}</p>
        ) : (
          <>
            <h2 className="t-title max-w-[52ch] text-[clamp(1.15rem,1.9vw,1.75rem)]">{headline}</h2>
            <p className="mt-2 text-sm text-ink-soft">
              {result.scenario.condition_text}, on the recorded weather of{" "}
              <span className="t-num">{`${result.scenario.weather_start.slice(6, 8)}.${result.scenario.weather_start.slice(4, 6)}.${result.scenario.weather_start.slice(0, 4)}`}</span>.
              {" "}{result.scenario.crews} ground crews and {result.scenario.helis} {result.scenario.helis === 1 ? "helicopter" : "helicopters"}, leaving the station after{" "}
              {result.scenario.dispatch_delay * result.scenario.dt_min} minutes. Same fire, same weather, same units in all three.
            </p>

            <div role="tablist" aria-label="Response shown" className="mt-5 flex gap-1 md:hidden">
              {result.runs.map((r) => (
                <button
                  key={r.key}
                  role="tab"
                  aria-selected={only === r.key}
                  onClick={() => setOnly(r.key)}
                  className={`t-label min-h-11 flex-1 rounded-sm border px-2 text-sm ${only === r.key ? "border-ink bg-ink text-paper" : "border-input bg-paper"}`}
                >
                  {r.name}
                </button>
              ))}
            </div>

            <div className="mt-5 grid gap-x-6 md:grid-cols-3">
              {result.runs.map((r) => {
                const now = r.burned_ha[Math.min(step, r.burned_ha.length - 1)];
                const done = step >= r.burned_ha.length - 1;
                return (
                  <article key={r.key} className={`min-w-0 md:row-span-2 md:grid md:grid-rows-subgrid md:gap-y-0 ${only === r.key ? "" : "hidden md:grid"}`}>
                    <header className="mb-3 grid grid-cols-[minmax(0,1fr)_auto] items-end gap-x-3 self-end">
                      <div className="min-w-0">
                        <h3 className="t-label flex items-center gap-2 text-base">
                          <span className="inline-block h-[3px] w-5 shrink-0" style={{ background: STRATEGY_COLOUR[r.key] }} aria-hidden />
                          {r.name}
                        </h3>
                        <p className="t-narrow text-[13px] leading-tight text-ink-soft">{ABOUT[r.key]}</p>
                      </div>
                      <p className="text-right">
                        <span className="t-figure block text-[clamp(1.9rem,2.9vw,2.7rem)]">{ha(now)}</span>
                        <span className="t-narrow block whitespace-nowrap text-[13px] text-ink-soft">
                          ha {done ? (r.metrics.contained ? "burned, contained" : "burned, not contained") : "burned so far"}
                        </span>
                      </p>
                    </header>
                    <FireMap
                      layers={layers}
                      scenario={result.scenario}
                      run={r}
                      step={step}
                      marks={marks}
                      onPick={pickSecondFire}
                      label={`${r.name}: map of ${result.scenario.site_name} at ${Math.round(step * result.scenario.dt_min)} minutes, ${ha(now)} hectares burned`}
                    />
                  </article>
                );
              })}
            </div>

            <div className="mt-2 border-t border-ink pt-3">
              <Timeline result={result} step={step} maxStep={maxStep} playing={playing} showNone={showNone} onStep={setStep} onPlay={setPlaying} />
            </div>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-rule pt-3">
              <Legend />
              <div className="flex items-center gap-3 text-[13px] text-ink-soft">
                <svg width="74" height="14" aria-hidden><path d="M1 3 V11 H73 V3" fill="none" stroke="var(--ink)" strokeWidth="1.4" /><path d="M37 7 V11" stroke="var(--ink)" strokeWidth="1.4" /></svg>
                <span className="t-num">1 km, north is up</span>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm">
              <label className="flex min-h-8 items-center gap-2"><Switch checked={showNone} onCheckedChange={setShowNone} />Chart the no-response fire</label>
              {layers.risk_per_1000_days && (
                <label className="flex min-h-8 items-center gap-2"><Switch checked={showRisk} onCheckedChange={setShowRisk} />Shade the fire risk</label>
              )}
              {layers.recorded_fires && (
                <label className="flex min-h-8 items-center gap-2"><Switch checked={showRecorded} onCheckedChange={setShowRecorded} />Ring fires satellites recorded here, 2017 to 2024</label>
              )}
            </div>

          </>
        )}
      </div>

      <aside className="grid min-w-0 gap-x-12 gap-y-8 border-t border-ink pt-6 md:grid-cols-2 xl:col-start-2 min-[1760px]:col-start-3 min-[1760px]:flex min-[1760px]:flex-col min-[1760px]:border-l min-[1760px]:border-t-0 min-[1760px]:border-rule min-[1760px]:pl-7 min-[1760px]:pt-0">
        {result && (
          <>
            <Ledger result={result} />
            <Dispatch result={result} step={step} />
          </>
        )}
      </aside>
    </div>
  );
}
