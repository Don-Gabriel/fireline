"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Layers, SlidersHorizontal } from "lucide-react";
import { Blank, Choice, MapLegend, Notice, OutcomeRows, SeriesMark, useMedia } from "@/components/desk";
import { FireMap, type Cell } from "@/components/fire-map";
import { minutes } from "@/components/incident-view";
import { Dispatch, Ledger } from "@/components/ledger";
import { ScenarioForm } from "@/components/scenario-form";
import { Transport, TrendChart } from "@/components/timeline";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { getSite, ha, postRun, type Meta, type Run, type RunRequest, type RunResult, type SiteLayers } from "@/lib/api";

const ABOUT: Record<Run["key"], string> = {
  none: "The fire is left alone.",
  nearest: "Every unit goes to the closest burning edge.",
  mincut: "Units build the shortest line the fire cannot reach in time.",
};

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
  const [editing, setEditing] = useState(false);
  const [cell, setCell] = useState<Cell | null>(null);          // one inspected cell, shown on all three maps
  const wide = useMedia("(min-width: 1600px)");
  const side = useMedia("(min-width: 960px)");                  // three maps beside each other
  const latest = useRef(0);

  const maxStep = useMemo(() => (result ? Math.max(...result.runs.map((r) => r.burned_ha.length - 1)) : 0), [result]);
  const dirty = ran !== JSON.stringify(request);

  const run = useCallback(async (q: RunRequest) => {
    if (q.crews + q.helis === 0) { setError("Set at least one ground crew or helicopter. With no units there is no response to plan."); return; }
    const mine = ++latest.current;
    setBusy(true);
    setError(null);
    try {
      const [res, lay] = await Promise.all([postRun(q), getSite(q.site)]);
      if (mine !== latest.current) return;
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const end = Math.max(...res.runs.map((r) => r.burned_ha.length - 1));
      setLayers(lay);
      setResult(res);
      setRan(JSON.stringify(q));
      setStep(reduce ? end : 0);
      setPlaying(!reduce);
    } catch (e) {
      if (mine === latest.current) setError(e instanceof Error ? e.message : "Something went wrong running the fire.");
    } finally {
      if (mine === latest.current) setBusy(false);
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
      if (!result || (el && el.closest("input, select, textarea, button, canvas, summary, a, dialog, [role=slider], [role=combobox], [role=listbox], [role=tab], [role=dialog]"))) return;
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
    const [, nearest, mincut] = result.runs.map((r) => r.metrics.final_ha);
    const place = result.scenario.site_name;
    if (mincut < nearest - 0.5) return `Minimum cut holds the ${place} fire to ${ha(mincut)} ha, nearest flame to ${ha(nearest)} ha`;
    if (mincut > nearest + 0.5) return `On this fire nearest flame does better: ${ha(nearest)} ha against ${ha(mincut)} ha for minimum cut`;
    return `Both responses hold the ${place} fire to about ${ha(mincut)} ha`;
  }, [result]);

  const sc = result?.scenario;
  const horizon = sc ? Math.round((sc.steps * sc.dt_min) / 60) : 16;
  const ended = (r: Run) => (r.metrics.contained && r.metrics.containment_min != null ? `Contained after ${minutes(r.metrics.containment_min)}` : `Not contained in ${horizon} h`);
  const start = sc?.weather_start ?? "";
  const form = (
    <ScenarioForm meta={meta} value={request} busy={busy} dirty={dirty} onChange={(p) => onRequest({ ...request, ...p })} onRun={() => { void run(request); if (!wide) setEditing(false); }} />
  );

  return (
    <div className="grid items-start gap-x-(--gutter) gap-y-4 min-[1600px]:grid-cols-[276px_minmax(0,1fr)]">
      {wide && <aside aria-label="Scenario" className="rail">{form}</aside>}
      <div className="flex min-w-0 flex-col gap-3">
        <div>
          <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
            <h2 className="t-title">{headline ?? (busy ? "Running the three responses on this fire" : "Compare three responses")}</h2>
            {!wide && (
              <Button variant="outline" aria-expanded={editing} aria-controls="compare-settings" onClick={() => setEditing(!editing)}>
                <SlidersHorizontal aria-hidden /> {editing ? "Close the settings" : "Edit scenario"}
              </Button>
            )}
          </div>
          {sc && (
            <p className="mt-1 text-sm text-ink-soft">
              {sc.condition_text}, on the recorded weather of <span className="t-num">{`${start.slice(6, 8)}.${start.slice(4, 6)}.${start.slice(0, 4)}`}</span>.
              {" "}{sc.crews} ground {sc.crews === 1 ? "crew" : "crews"} and {sc.helis} {sc.helis === 1 ? "helicopter" : "helicopters"} leave after {sc.dispatch_delay * sc.dt_min} minutes.
              {" "}<strong className="font-semibold text-ink">Same fire, weather and units in all three.</strong>
            </p>
          )}
        </div>
        {!wide && <aside id="compare-settings" aria-label="Scenario" hidden={!editing} className="rail">{form}</aside>}
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {result && dirty && !busy && <Notice tone="info" role="status">Inputs changed. Run the fire to update these maps.</Notice>}

        {!result || !layers || !sc ? (
          <Blank busy={busy} title={busy ? "Running the three responses" : "No fire run yet"}>{busy ? "The same fire is simulated three times on this machine." : "Set the fire and the units, then run it."}</Blank>
        ) : (
          <>
            {!side && (
              <>
                <OutcomeRows caption="Area burned at the end of the simulation" rows={[...result.runs].reverse().map((r) => ({ key: r.key, label: r.name, area: r.metrics.final_ha, state: ended(r) }))} />
                <Choice label="Response shown" hideLabel value={only} onChange={setOnly} options={result.runs.map((r) => ({ id: r.key, name: r.name }))} />
              </>
            )}
            <div className={`grid gap-x-(--gutter) min-[960px]:grid-cols-3 ${dirty || busy ? "opacity-60" : ""}`}>
              {result.runs.filter((r) => side || r.key === only).map((r) => {
                const now = r.burned_ha[Math.min(step, r.burned_ha.length - 1)];
                return (
                  <article key={r.key} className="mx-auto flex w-full flex-col max-w-[640px] min-w-0 min-[960px]:max-w-none">
                    {side && (
                      <header className="mb-1 flex flex-1 flex-wrap justify-between gap-x-3">
                        <div className="min-w-[9rem] flex-1">
                          <h3 className="t-section flex items-center gap-2"><SeriesMark k={r.key} />{r.name}</h3>
                          <p className="t-caption min-h-[2.25rem]">{ABOUT[r.key]}</p>
                        </div>
                        <p className="ml-auto shrink-0 self-end text-right">
                          <span className="t-figure block text-[1.75rem]">{ha(r.metrics.final_ha)} <span className="text-base">ha</span></span>
                          <span className={`t-label block ${r.metrics.contained ? "text-ok" : "text-ink-soft"}`}>{ended(r)}</span>
                        </p>
                      </header>
                    )}
                    <FireMap
                      collar
                      layers={layers}
                      scenario={sc}
                      run={r}
                      step={step}
                      marks={marks}
                      cell={cell}
                      onCell={setCell}
                      onPick={pickSecondFire}
                      figure={<span className="mr-auto text-sm"><strong>{ha(now)} ha</strong> at +{minutes(step * sc.dt_min)}</span>}
                      hint={pickSecondFire ? "Click to place the second fire." : side ? "Click a cell to read it on all three maps." : ABOUT[r.key]}
                      label={`${r.name}: map of ${sc.site_name} at ${Math.round(step * sc.dt_min)} minutes, ${ha(now)} hectares burned.`}
                    />
                  </article>
                );
              })}
            </div>

            <Transport wind scenario={sc} step={step} maxStep={maxStep} playing={playing} onStep={setStep} onPlay={setPlaying} />

            <div className="flex items-start gap-4">
              <div className="min-w-0 flex-1"><MapLegend /></div>
              <Popover>
                <PopoverTrigger render={<Button variant="outline" className="shrink-0" />}><Layers aria-hidden /> Map options</PopoverTrigger>
                <PopoverContent className="flex flex-col gap-3">
                  <PopoverTitle className="t-section">Map options</PopoverTitle>
                  {layers.risk_per_1000_days && (
                    <label className="flex min-h-8 cursor-pointer items-center justify-between gap-3">Shade the fire risk<Switch checked={showRisk} onCheckedChange={setShowRisk} /></label>
                  )}
                  {layers.recorded_fires && (
                    <label className="flex min-h-8 cursor-pointer items-center justify-between gap-3">Ring fires satellites recorded here, 2017 to 2024<Switch checked={showRecorded} onCheckedChange={setShowRecorded} /></label>
                  )}
                  <label className="flex min-h-8 cursor-pointer items-center justify-between gap-3">Chart the no-response fire<Switch checked={showNone} onCheckedChange={setShowNone} /></label>
                </PopoverContent>
              </Popover>
            </div>

            <div className="mt-4 grid items-start gap-x-10 gap-y-7 min-[960px]:grid-cols-[minmax(0,1.35fr)_minmax(360px,1fr)]">
              <div className="flex min-w-0 flex-col gap-7">
                <TrendChart result={result} step={step} maxStep={maxStep} showNone={showNone} onStep={setStep} onPlay={setPlaying} />
                <Dispatch result={result} step={step} />
              </div>
              <Ledger result={result} />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
