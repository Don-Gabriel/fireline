"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Copy, Languages, Layers, Printer, RotateCcw, SlidersHorizontal, Sparkles, TriangleAlert } from "lucide-react";
import { Blank, Choice, copyText, Fold, MapLegend, Notice, OutcomeRows, UnitMark, useMedia } from "@/components/desk";
import { DistrictMap } from "@/components/district-map";
import { FireMap } from "@/components/fire-map";
import { Ledger } from "@/components/ledger";
import { OpenIncident } from "@/components/open-incident";
import { Dial, Pick } from "@/components/scenario-form";
import { Transport, TrendChart } from "@/components/timeline";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import {
  compass, getDistrict, getSheet, getSite, ha, postCopilot, postRun, todayText, whenText,
  type CopilotAnswer, type District, type Live, type Meta, type Order, type RunRequest, type RunResult, type SiteLayers,
} from "@/lib/api";

const WIND_FROM = [0, 45, 90, 135, 180, 225, 270, 315].map((d) => ({ id: String(d), name: compass(d).replace(/^./, (c) => c.toUpperCase()) }));
type Source = "observed" | "forecast" | "recorded";
const SOURCES: { id: Source; name: string }[] = [
  { id: "observed", name: "As observed now" },
  { id: "forecast", name: "Today's forecast" },
  { id: "recorded", name: "A recorded day" },
];
/** An hour later than `iso` ("2026-12-20T14:00") by `h` hours, in the same form. No time zones: the region keeps one clock. */
const plusHours = (iso: string, h: number) => {
  const t = new Date(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10), +iso.slice(11, 13) + h));
  return t.toISOString().slice(0, 16);
};
const hm = (iso: string) => iso.slice(11, 16);
const dayWord = (iso: string, today: string) => (iso.slice(0, 10) === today.slice(0, 10) ? "today" : iso.slice(0, 10) === plusHours(today.slice(0, 11) + "00:00", 24).slice(0, 10) ? "tomorrow" : `on ${iso.slice(8, 10)}.${iso.slice(5, 7)}.`);

export const SHORT: Record<string, string> = { north: "N", "north-east": "NE", east: "E", "south-east": "SE", south: "S", "south-west": "SW", west: "W", "north-west": "NW" };
export const minutes = (m: number) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`);
export const metres = (cells: number, cellM: number) => (cells * cellM >= 1000 ? `${((cells * cellM) / 1000).toFixed(1)} km` : `${cells * cellM} m`);

/** A unit's pull-back time as the desk shows it: a time to leave by when the fire is expected to cut its way out behind
 *  it, or a warning that the fire is across its way in before it gets there. Empty when the way stays open. */
export function leaveBy(u: Order["units"][number]): { text: string; late: boolean } {
  if (u.leave_why === "way" && u.leave_min != null) {
    const late = u.leave_min <= (u.start_min ?? 0);
    return { text: `leave the line by ${minutes(u.leave_min)}${late ? ": before it can start" : ""}`, late };
  }
  if (u.leave_why === "crossed" && u.cross_min != null) return { text: `fire across its way in at ${minutes(u.cross_min)}`, late: false };
  return { text: "", late: false };
}

export const LEAVE_NOTE = "A time to leave by is given when the fire, with this order carried out, is still expected to cut the way a unit came in: 10 minutes before the last moment it could get through.";

/** Under "on task": what the order says about the unit's way out, when it is not expected to stay open. */
export function LeaveLine({ u }: { u: Order["units"][number] }) {
  const leave = leaveBy(u);
  if (!leave.text) return null;
  return (
    <span className={`t-num mt-0.5 flex items-start gap-1 text-[0.8125rem] font-semibold leading-[1.125rem] ${leave.late ? "text-danger" : "text-caution"}`}>
      <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
      {leave.text.replace(/^./, (c) => c.toUpperCase()).replace(/(\d) (h|min)/g, "$1\u00a0$2").replace(/h (\d)/g, "h\u00a0$1")}
    </span>
  );
}
export function task(u: Order["units"][number]): string {
  const line = u.jobs.filter((j) => j[2] === "line").length;
  const attack = u.jobs.length - line;
  const parts = [];
  if (line) parts.push(`build ${line} ${line === 1 ? "cell" : "cells"} of line`);
  if (attack) parts.push(`put out ${attack} burning ${attack === 1 ? "edge" : "edges"}`);
  return parts.length ? parts.join(", ").replace(/^./, (c) => c.toUpperCase()) : "Hold at the station";
}

/** The square of the sheet that holds the fire, the plan and where the fire probably goes. */
export function focusOn(result: RunResult, layers: SiteLayers) {
  const run = result.runs[2];
  const { rows, cols } = layers;
  const likely = result.forecast.burn_chance_pct[2];
  let r0 = result.scenario.ignition[0], r1 = r0, c0 = result.scenario.ignition[1], c1 = c0;
  for (let k = 0; k < run.burn_step.length; k++) {
    if (run.burn_step[k] < 0 && run.line_step[k] < 0 && run.plan_step[k] < 0 && likely[k] < 50) continue;
    const r = Math.floor(k / cols), c = k % cols;
    r0 = Math.min(r0, r); r1 = Math.max(r1, r); c0 = Math.min(c0, c); c1 = Math.max(c1, c);
  }
  const size = Math.min(rows, cols, Math.max(24, Math.max(r1 - r0, c1 - c0) + 1 + 10));
  const row = Math.max(0, Math.min(rows - size, Math.round((r0 + r1 + 1) / 2 - size / 2)));
  const col = Math.max(0, Math.min(cols - size, Math.round((c0 + c1 + 1) / 2 - size / 2)));
  return size >= Math.min(rows, cols) ? null : { row, col, size };
}

/** What the order says to do, in one line. */
export function headlineOf(order: Order, cellM: number): string {
  return [
    order.line_cells ? `Build ${metres(order.line_cells, cellM)} of fire line` : "",
    order.attack_cells ? `put out ${order.attack_cells} burning ${order.attack_cells === 1 ? "edge" : "edges"}` : "",
  ].filter(Boolean).join(" and ").replace(/^./, (c) => c.toUpperCase()) || "Hold and watch";
}

/** The browser refused the clipboard: offer the same text to select. */
export function CopyByHand({ text }: { text: string }) {
  return (
    <div role="alert" className="mt-2 text-sm print:hidden">
      <label htmlFor="copy-by-hand" className="font-semibold">The browser did not allow copying. Select the text here:</label>
      <textarea id="copy-by-hand" readOnly rows={6} value={text} onFocus={(e) => e.currentTarget.select()} className="field mt-1 h-auto py-2" />
    </div>
  );
}

export function Partial() {
  return (
    <Notice tone="danger" role="alert" className="mt-3">
      These units cannot finish the whole line before the fire reaches it. The plan holds what it can. Ask for more units.
    </Notice>
  );
}

type SpreadCheck = {
  held_through: number | null;
  held_double: boolean;
  alternative: {
    line_cells: number;
    attack_cells: number;
    units: Pick<Order["units"][number], "uid" | "jobs">[];
  } | null;
};

function SpreadResult({ order, cellM }: { order: Order & { spread_check?: SpreadCheck | null }; cellM: number }) {
  const check = order.spread_check;
  if (!check) return null;
  const { held_through: limit, held_double: doubled, alternative } = check;
  return (
    <section aria-labelledby="spread-check" className="text-sm">
      <h3 id="spread-check" className="t-section">If the fire spreads faster</h3>
      <p className={`mt-1 ${limit === 2 ? "" : "font-semibold text-danger"}`}>
        {limit === null
          ? "Without re-planning, the first order failed at the expected rate."
          : `The first order held through ${limit}× the expected spread rate.`}
        {limit !== 2 ? (doubled ? " It also passed at 2×." : " It failed at 2×.") : null}
      </p>
      <p className="t-caption mt-0.5">
        This simulation tests fixed weather and assignments in 0.2× steps. The map allows re-planning.
      </p>
      {alternative ? (
        <Fold title={`Review the ${metres(alternative.line_cells, cellM)} line that held at 2×`}>
          <p>Simulation only. The map and order still show the original assignments.</p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {alternative.units.map(({ uid, jobs }) => {
              const unit = order.units.find((u) => u.uid === uid);
              return unit ? (
                <li key={uid}>
                  <strong>{unit.name}</strong>: {task({ ...unit, jobs })}
                  <span className="t-caption t-num block">
                    {jobs.map(([r, c, kind]) => `${kind} at row ${r}, col ${c}`).join("; ")}
                  </span>
                </li>
              ) : null;
            })}
          </ul>
        </Fold>
      ) : !doubled ? (
        <p className="mt-1">No tested alternative held at 2× with these units.</p>
      ) : null}
    </section>
  );
}

/** The first plan, written as an order a duty officer could read out. */
function OrderSheet({ result, meta }: { result: RunResult; meta: Meta }) {
  const sc = result.scenario;
  const [none, nearest, mincut] = result.runs;
  const order = mincut.order;
  const settle = result.forecast.settlement;
  const [answer, setAnswer] = useState<CopilotAnswer | null>(null);
  const [asking, setAsking] = useState<"en" | "ta" | null>(null);
  const [copied, setCopied] = useState<boolean | null>(null);

  const ask = useCallback(async (language: "en" | "ta") => {
    if (!order) return;
    setAsking(language);
    try {
      setAnswer(await postCopilot(order.prompt, language));
    } catch (e) {
      setAnswer({ ok: false, reason: e instanceof Error ? e.message : "no answer" });
    } finally {
      setAsking(null);
    }
  }, [order]);

  const text = answer?.ok && answer.text ? answer.text : order?.text ?? "";
  const headline = !order
    ? (sc.crews + sc.helis === 0 ? "No units to send" : "No order needed: the fire does not spread")
    : headlineOf(order, sc.cell_m);
  const horizon = Math.round((sc.steps * sc.dt_min) / 60);
  const ended = (run: RunResult["runs"][number]) => (run.metrics.contained && run.metrics.containment_min != null
    ? `Contained after ${minutes(run.metrics.containment_min)}` : `Not contained in ${horizon} h`);

  const sheet = order
    ? [headline + ".", ...order.units.map((u) => `${u.name}: ${task(u)}${u.first_cell ? `, ${u.travel_km} km ${u.bearing}, on task ${minutes(u.start_min ?? 0)} after the fire started` : ""}${leaveBy(u).text ? `, ${leaveBy(u).text}` : ""}.`), "", text].join("\n")
    : headline;

  return (
    <section id="order" aria-label="The order" data-state="proposed" className="order scroll-mt-4">
      <div className="order-edge" />
      <div className="order-body flex flex-col gap-5">
        <div>
          <p className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
            <strong className="text-s-mincut">Proposed response, not in force</strong>
            {order && <span className="t-num text-ink-soft">Order at +{minutes(order.minute)}</span>}
          </p>
          <h2 className="t-order mt-1">{headline}</h2>
          {order && !order.feasible && <Partial />}
        </div>

        <div>
          <div className="mb-2 flex flex-wrap items-end gap-x-3 gap-y-1">
            <p className="t-figure text-[2.25rem]">{ha(mincut.metrics.final_ha)} <span className="text-xl">ha</span></p>
            <p className="pb-0.5 text-sm leading-[1.125rem]">
              projected to burn with this plan<br />
              <strong className={mincut.metrics.contained ? "text-ok" : "text-danger"}>{mincut.metrics.contained ? `Contained in simulation after ${minutes(mincut.metrics.containment_min ?? 0)}` : ended(mincut)}</strong>
            </p>
          </div>
          <OutcomeRows
            caption="Projected area burned under each response"
            rows={[
              { key: "mincut", label: "This plan", area: mincut.metrics.final_ha, state: ended(mincut) },
              { key: "nearest", label: "Nearest flame", area: nearest.metrics.final_ha, state: ended(nearest) },
              { key: "none", label: "Nobody acts", area: none.metrics.final_ha, state: ended(none) },
            ]}
          />
        </div>

        {order && (
          <table className="rows">
            <caption className="t-section">Who does what</caption>
            <thead>
              <tr><th scope="col">Unit and task</th><th scope="col" className="num">Distance</th><th scope="col" className="num">Starts at</th></tr>
            </thead>
            <tbody>
              {order.units.map((u) => (
                <tr key={u.uid}>
                  <th scope="row" className="font-normal">
                    <span className="flex gap-2">
                      <UnitMark n={u.uid + 1} air={u.kind === "heli"} off={!u.first_cell} />
                      <span className="min-w-0 pt-0.5">
                        <strong className="block font-semibold">{u.name}</strong>
                        {task(u)}
                        <LeaveLine u={u} />
                      </span>
                    </span>
                  </th>
                  <td className="num whitespace-nowrap">{u.first_cell ? `${u.travel_km} km ${SHORT[u.bearing ?? ""] ?? u.bearing}` : ""}</td>
                  <td className="num whitespace-nowrap">{u.first_cell ? minutes(u.start_min ?? 0) : "No start"}</td>
                </tr>
              ))}
            </tbody>
            {order.units.some((u) => leaveBy(u).text) && (
              <tfoot><tr><td colSpan={3} className="t-caption">{LEAVE_NOTE}</td></tr></tfoot>
            )}
          </table>
        )}

        {order ? <SpreadResult order={order} cellM={sc.cell_m} /> : null}

        <section aria-labelledby="built-up" className="text-sm">
          <h3 id="built-up" className="t-section">If nobody acts</h3>
          <p className="mt-1">
            {!settle ? "There is no built-up ground on this sheet."
              : settle.earliest_min == null || settle.chance_within_pct[settle.chance_within_pct.length - 1] === 0
                ? `The fire does not reach built-up ground within ${result.forecast.hours[result.forecast.hours.length - 1]} hours in any of the ${result.forecast.members} wind forecasts.`
                : `The fire reaches built-up ground after ${minutes(settle.earliest_min)} at the earliest: in ${result.forecast.hours.map((h, k) => ({ h, p: settle.chance_within_pct[k] })).filter((v) => v.p > 0).map((v) => `${v.p} % of forecasts within ${v.h} h`).join(", ")}.`}
          </p>
        </section>

        {order && (
          <section aria-labelledby="briefing">
            <h3 id="briefing" className="t-section">Briefing for the commander</h3>
            <p lang={answer?.ok ? answer.language : "en"} className={`mt-1 ${answer?.ok && answer.language === "ta" ? "leading-relaxed" : "t-dispatch"}`}>{text}</p>
            <p className="t-caption t-num mt-1.5" aria-live="polite">
              {asking ? "Asking the hosted model."
                : answer?.ok ? `Written by the hosted model ${answer.model} in ${answer.seconds} s. Every number in it was found in the incident state. Read it through before using it.`
                  : answer ? `Kept the checked text: ${answer.reason}${answer.unsupported_numbers?.length ? ` (${answer.unsupported_numbers.join(", ")})` : ""}.`
                    : `Written from the plan by a fixed template. ${order.unsupported_numbers.length === 0 ? "Number check passed." : `Number check failed on: ${order.unsupported_numbers.join(", ")}.`}`}
            </p>
            <div className="mt-3 flex flex-wrap gap-2 print:hidden">
              <Button type="button" variant="outline" onClick={() => { void copyText(sheet).then(setCopied); }}>
                <Copy aria-hidden /> {copied ? "Copied" : "Copy the order"}
              </Button>
              <Button type="button" variant="outline" onClick={() => window.print()}>
                <Printer aria-hidden /> Print
              </Button>
              {meta.copilot && (
                <>
                  <Button type="button" variant="outline" disabled={asking !== null} onClick={() => ask("en")}>
                    <Sparkles aria-hidden /> Rewrite
                  </Button>
                  <Button type="button" variant="outline" disabled={asking !== null} onClick={() => ask("ta")}>
                    <Languages aria-hidden /> In Tamil
                  </Button>
                  {answer && (
                    <Button type="button" variant="ghost" onClick={() => setAnswer(null)}>
                      <RotateCcw aria-hidden /> Template text
                    </Button>
                  )}
                </>
              )}
            </div>
            {copied === false && <CopyByHand text={sheet} />}
            {meta.copilot && (
              <p className="t-caption mt-2 print:hidden">
                Rewrite and In Tamil send this incident state to a hosted model ({meta.copilot_model}, Adaption) and need a connection. Everything else on this page runs on this machine.
              </p>
            )}
          </section>
        )}
      </div>
    </section>
  );
}

/** The duty desk: mark a fire, say what the weather is, get an order. */
export function IncidentView({ meta, active, live, onOpened }: { meta: Meta; active: boolean; live: Live | null; onOpened: (id: number) => void }) {
  const [q, setQ] = useState<RunRequest>(() => ({
    ...meta.defaults, condition: "dry_day", seed: 5, wind_speed: 8, wind_from: 90, dryness: "very_dry", dispatch_min: 60, ignition_cell: null,
  }));
  const [source, setSource] = useState<Source>("observed");
  const [ahead, setAhead] = useState(0);                       // forecast: hours from now until the fire starts
  const nowHour = live?.usable && live.at ? live.at.hour : null;
  const hour = nowHour ? plusHours(nowHour, ahead) : null;
  const [layers, setLayers] = useState<SiteLayers | null>(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [ran, setRan] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showChance, setShowChance] = useState(true);
  const [horizon, setHorizon] = useState(2);
  const [closeUp, setCloseUp] = useState(true);
  const [district, setDistrict] = useState<District | null>(null);
  const [noRegion, setNoRegion] = useState(false);
  const [latText, setLatText] = useState("");
  const [lonText, setLonText] = useState("");
  const started = useRef(false);
  const latest = useRef(0);                                    // a slow answer must never replace a newer one
  const [reading, setReading] = useState(false);               // clicks only read the map
  const [editing, setEditing] = useState(false);               // below three columns, the settings fold away
  const editor = useRef<HTMLButtonElement>(null);
  const [large, setLarge] = useState(false);
  const wide = useMedia("(min-width: 1280px)") && !large;

  const body = useCallback((v: RunRequest, src: Source): RunRequest => (
    src === "forecast" && hour ? { ...v, wind_speed: null, wind_from: null, forecast_start: hour }
      : src === "recorded" ? { ...v, wind_speed: null, wind_from: null, forecast_start: null }
        : { ...v, forecast_start: null }                       // as observed; also the fallback when no forecast covers this hour
  ), [hour]);
  const maxStep = useMemo(() => (result ? Math.max(...result.runs.map((r) => r.burned_ha.length - 1)) : 0), [result]);
  const dirty = ran !== JSON.stringify(body(q, source));

  const run = useCallback(async (v: RunRequest, src: Source) => {
    if (v.crews + v.helis === 0) { setError("Set at least one ground crew or helicopter. With no units there is no response to plan."); return; }
    const send = body(v, src);
    const mine = ++latest.current;
    setBusy(true);
    setError(null);
    try {
      const anywhere = send.lat != null && send.lon != null;
      const [res, lay] = await Promise.all([postRun(send), anywhere ? getSheet(send.lat!, send.lon!) : getSite(send.site)]);
      if (mine !== latest.current) return;
      setLayers(lay);
      setResult(res);
      setRan(JSON.stringify(send));
      setStep(res.runs[2].order?.step ?? 0);      // open on the moment the order is given
      setPlaying(false);
    } catch (e) {
      if (mine === latest.current) setError(e instanceof Error ? e.message : "Something went wrong planning this fire.");
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  }, [body]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void run(q, source);
  }, [run, q, source]);

  useEffect(() => {
    if (!meta.district) return;
    let live = true;
    getDistrict().then((d) => { if (live) setDistrict(d); }).catch(() => { if (live) setNoRegion(true); /* the four sheets still work without the region map */ });
    return () => { live = false; };
  }, [meta.district]);

  useEffect(() => {
    if (!playing || !result) return;
    const id = window.setInterval(() => {
      setStep((s) => {
        if (s >= maxStep) { setPlaying(false); return s; }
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

  const change = (patch: Partial<RunRequest>) => setQ((v) => ({ ...v, ...patch }));

  // A fire marked anywhere in the region: the sheet is cut around the point and the fire starts there.
  const goTo = (lat: number, lon: number) => {
    const v = { ...q, lat: Number(lat.toFixed(5)), lon: Number(lon.toFixed(5)), ignition_cell: null };
    setLatText(v.lat.toFixed(4));
    setLonText(v.lon.toFixed(4));
    setQ(v);
    void run(v, source);
  };
  const anywhere = q.lat != null && q.lon != null;
  const ranRequest = useMemo(() => (ran ? (JSON.parse(ran) as RunRequest) : null), [ran]);

  // Where the sheet and the fire sit on the region map.
  const onRegion = useMemo(() => {
    if (!district || !layers) return { box: null, fire: null };
    const k = 64 / district.sheet_cells;                    // 100 m cells per overview cell
    const known = district.sites[layers.site];
    const row = layers.r0 != null ? layers.r0 / k : known?.row, col = layers.c0 != null ? layers.c0 / k : known?.col;
    if (row == null || col == null) return { box: null, fire: null };
    const ign = result?.scenario.ignition;
    return {
      box: { row, col, size: district.sheet_cells },
      fire: ign ? { row: row + (ign[0] + 0.5) / k, col: col + (ign[1] + 0.5) / k } : null,
    };
  }, [district, layers, result]);
  const marks = useMemo(() => ({
    chance: showChance && result ? result.forecast.burn_chance_pct[horizon] : null,
    pending: busy || dirty ? q.ignition_cell : null,
    unitLabels: true,
  }), [showChance, result, horizon, busy, dirty, q.ignition_cell]);

  // Close-up: a square window around the fire, the planned line and the ground likely to burn in four hours.
  const view = useMemo(() => (closeUp && result && layers ? focusOn(result, layers) : null), [closeUp, result, layers]);

  const where = useMemo(() => {
    if (!result) return "";
    const sc = result.scenario;
    if (!sc.station) return "";
    const dr = sc.ignition[0] - sc.station[0], dc = sc.ignition[1] - sc.station[1];
    const km = (Math.hypot(dr, dc) * sc.cell_m) / 1000;
    return `${km.toFixed(1)} km ${compass((Math.atan2(dc, -dr) * 180) / Math.PI)} of the station`;
  }, [result]);

  const sc = result?.scenario;
  const windText = sc && (sc.forecast
    ? { speed: sc.forecast.now.wind_speed, from: sc.forecast.now.wind_from } : { speed: sc.wind_speed[0], from: sc.wind_from[0] });
  const sourceName = sc && (sc.forecast ? "from the forecast" : sc.observed_weather ? "as typed" : "as recorded");
  const plan = result?.runs[2];

  function goTyped() {
    const lat = Number(latText), lon = Number(lonText);
    if (!latText.trim() || !lonText.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) {
      setError("Type the latitude and the longitude as numbers, for example 11.41 and 76.70.");
      return;
    }
    goTo(lat, lon);
  }

  const form = (
    <form className="flex flex-col gap-4 min-[960px]:max-[1279px]:grid min-[960px]:max-[1279px]:grid-cols-3 min-[960px]:max-[1279px]:gap-x-8" onSubmit={(e) => { e.preventDefault(); void run(q, source); if (!wide) { setEditing(false); editor.current?.focus(); } }}>
      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="t-section mb-2">Location</legend>
        {district && <DistrictMap district={district} box={onRegion.box} fire={onRegion.fire} onPick={goTo} />}
        {/* The place the region map will take, so the settings under it do not move when it arrives. */}
        {!district && meta.district && !noRegion && <div aria-hidden><div className="aspect-[144/158] bg-[#cbd7e0]" /><div className="mt-1 h-[18px]" /></div>}
        <Pick
          id="inc-site" label="Map sheet"
          options={anywhere ? [{ id: "district", name: "Marked on the region map" }, ...meta.sites] : meta.sites}
          value={anywhere ? "district" : q.site}
          onChange={(site) => {
            if (site === "district") return;
            const v = { ...q, site, lat: null, lon: null, ignition_cell: null };
            setLatText("");
            setLonText("");
            setQ(v);
            void run(v, source);
          }}
        />
        <p className="t-caption">
          {district
            ? (anywhere || q.ignition_cell
              ? "Fire marked. Click the large map to place it more exactly, or the region map to go somewhere else."
              : "Click the region map, or type a position, to plan a fire anywhere. Until you do, an example fire is shown.")
            : (q.ignition_cell ? "Fire marked on the map. Click again to move it." : "Click the map where the fire is. Until you do, an example fire is shown.")}
        </p>
        {district && (
          <Fold title={anywhere ? `At ${latText}° N, ${lonText}° E` : "Type a position"} className="-my-2">
            <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2" role="group" aria-label="Position of the fire"
              // Enter goes to the typed position. Left to the form, it would plan the old fire again.
              onKeyDown={(e) => { if (e.key === "Enter" && e.target instanceof HTMLInputElement) { e.preventDefault(); goTyped(); } }}
            >
              <label className="t-label min-w-0 text-ink-soft">Latitude, ° N
                <input inputMode="decimal" placeholder="11.41" value={latText} onChange={(e) => setLatText(e.target.value)} className="field mt-1" />
              </label>
              <label className="t-label min-w-0 text-ink-soft">Longitude, ° E
                <input inputMode="decimal" placeholder="76.70" value={lonText} onChange={(e) => setLonText(e.target.value)} className="field mt-1" />
              </label>
              <Button
                type="button" variant="outline"
                onClick={goTyped}
              >
                Go
              </Button>
            </div>
          </Fold>
        )}
      </fieldset>

      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="t-section mb-2">Weather</legend>
        <Pick
          id="inc-source" label="Use"
          options={SOURCES.filter((s) => s.id !== "forecast" || hour)}
          value={source === "forecast" && !hour ? "observed" : source}
          onChange={(v) => setSource(v as Source)}
        />
        {source === "forecast" && hour && nowHour && live ? (
          <>
            <Dial
              label="Fire starts" value={ahead} min={0} max={24}
              text={ahead === 0 ? "now" : `${hm(hour)} ${dayWord(hour, nowHour)}`}
              onChange={setAhead}
            />
            <p className="t-caption">
              Wind and fuel moisture follow the forecast hour by hour from {hm(hour)}. Fetched {whenText(live.fetched_at ?? nowHour, todayText())}
              {live.stale ? `, ${Math.round((live.age_min ?? 0) / 60)} h ago: check it against what you see` : ""}.
            </p>
          </>
        ) : source !== "recorded" ? (
          <>
            <Dial label="Wind speed" value={q.wind_speed ?? 5} min={0} max={15} step={0.5} text={`${(q.wind_speed ?? 5).toFixed(1)} m/s`} onChange={(wind_speed) => change({ wind_speed })} />
            <Pick id="inc-from" label="Wind from the" options={WIND_FROM} value={String(q.wind_from ?? 90)} onChange={(v) => change({ wind_from: Number(v) })} />
            <Pick id="inc-dry" label="Fuel dryness" options={meta.dryness} value={q.dryness} onChange={(dryness) => change({ dryness })} />
          </>
        ) : (
          <>
            <Pick id="inc-cond" label="Kind of day" options={meta.conditions} value={q.condition} onChange={(condition) => change({ condition })} />
            <Dial label="Day number" value={q.seed} min={0} max={60} text={String(q.seed)} onChange={(seed) => change({ seed })} />
          </>
        )}
      </fieldset>

      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="t-section mb-2">Units</legend>
        <Dial label="Ground crews" value={q.crews} min={0} max={8} text={String(q.crews)} onChange={(crews) => change({ crews })} />
        <Dial label="Helicopters" value={q.helis} min={0} max={3} text={String(q.helis)} onChange={(helis) => change({ helis })} />
        <Dial label="Set out after" value={q.dispatch_min} min={0} max={120} step={10} text={`${q.dispatch_min} min`} onChange={(dispatch_min) => change({ dispatch_min })} />
        {anywhere
          ? <p className="t-caption">Units wait at the most built-up block on the sheet, or at its south edge where nothing is built.</p>
          : <Pick id="inc-station" label="Waiting at" options={meta.stations} value={q.station} onChange={(station) => change({ station })} />}
      </fieldset>

      <div className="sticky bottom-0 z-10 -mx-4 -mb-4 rounded-b-xl bg-rail px-4 pt-2 pb-4 min-[960px]:max-[1279px]:static min-[960px]:max-[1279px]:col-start-3 min-[960px]:max-[1279px]:p-0">
        <Button type="submit" disabled={busy} size="lg" className="w-full">
          {busy ? "Planning…" : dirty ? "Plan the response" : "Plan again"}
        </Button>
      </div>
    </form>
  );

  return (
    <div className="work" data-large={large}>
      <div className="work-head">
        {!result || !layers || !sc || !windText || !plan ? (
          <>
            <h2 className="t-title">{busy ? "Planning the response" : "Plan a response"}</h2>
            {busy && <div aria-hidden className="h-[6.625rem] min-[640px]:h-[3.375rem] min-[960px]:h-[1.875rem]" />}
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-x-3">
              <h2 className="t-title">
                {sc.place_text ? `Fire reported ${sc.place_text}` : `${sc.site_name}, ${sc.reported_cell ? "reported fire" : "example fire"}`}
              </h2>
              <Popover>
                <PopoverTrigger className="quiet shrink-0 print:hidden">Conditions {sourceName}<ChevronDown aria-hidden className="size-3.5" /></PopoverTrigger>
                <PopoverContent side="bottom">
                  <PopoverTitle className="t-section mb-1">Where these conditions come from</PopoverTitle>
                  <Conditions sc={sc} where={where} />
                </PopoverContent>
              </Popover>
            </div>
            <p className="text-[0.9375rem] min-[960px]:hidden print:hidden">
              <strong className="t-num">{ha(plan.metrics.final_ha)} ha projected</strong>, {plan.metrics.contained ? `contained after ${minutes(plan.metrics.containment_min ?? 0)}` : "not contained"}
            </p>
            <dl className="facts">
              <div><dt>Wind</dt><dd>{windText.speed.toFixed(1)} m/s from {compass(windText.from)}</dd></div>
              <div><dt>Fuel</dt><dd>{(sc.forecast?.dryness_text ?? sc.dryness_text ?? "as recorded").split(",")[0]}</dd></div>
              <div><dt className="sr-only">Units</dt><dd>{sc.crews} {sc.crews === 1 ? "crew" : "crews"}, {sc.helis} {sc.helis === 1 ? "helicopter" : "helicopters"} at +{sc.dispatch_delay * sc.dt_min} min</dd></div>
            </dl>
            <div className="hidden text-sm print:block"><Conditions sc={sc} where={where} /></div>
            {(dirty || busy) && (
              <Notice tone="info" role="status" className="mt-2 print:flex">
                {busy ? "Planning… The map and order still show the last plan." : "Inputs changed. Plan the response to update this map and order."}
              </Notice>
            )}
          </>
        )}
        {error && <Notice tone="danger" role="alert" className="mt-2">{error}</Notice>}
        {!wide && (
          <div className="mt-1.5 flex items-center gap-5 print:hidden">
            <Button ref={editor} variant="outline" aria-expanded={editing} aria-controls="plan-settings" onClick={() => setEditing(!editing)}>
              <SlidersHorizontal aria-hidden /> {editing ? "Close the settings" : "Edit scenario"}
            </Button>
            {result && <a href="#order" className="quiet min-h-11! min-[960px]:hidden">Review the response</a>}
          </div>
        )}
      </div>

      <aside id="plan-settings" aria-label="Scenario" data-open={!wide && editing} hidden={!wide && !editing} className="work-rail rail print:hidden">{form}</aside>

      <div className="work-center">
        {!result || !layers || !sc ? (
          <Blank busy={busy} className={busy ? "min-h-[min(100vw,85dvh)]" : ""} title={busy ? "Planning the response" : "No plan yet"}>
            {busy ? "Simulating the fire and three responses on this machine." : "Mark a fire on the region map or type its position, then plan the response."}
          </Blank>
        ) : (
          <>
            <div className={`work-map ${busy ? "opacity-60" : ""}`}>
              <FireMap
                collar
                layers={layers}
                scenario={sc}
                run={result.runs[2]}
                step={step}
                marks={marks}
                view={view}
                hint={reading ? "Read only: click a cell to inspect it." : "Click the map to move the fire."}
                onPick={reading || busy ? undefined : (cell) => { const v = { ...q, ignition_cell: cell }; setQ(v); void run(v, source); }}
                label={`Map of ${sc.site_name} at ${Math.round(step * sc.dt_min)} minutes under the planned response.`}
              />
              <div className="mt-1.5">
                <Transport scenario={sc} step={step} maxStep={maxStep} playing={playing} onStep={setStep} onPlay={setPlaying} />
              </div>
              <div className="mt-2 flex items-start gap-4">
                <div className="min-w-0 flex-1"><MapLegend core /></div>
                <Popover>
                  <PopoverTrigger render={<Button variant="outline" className="shrink-0 print:hidden" />}><Layers aria-hidden /> Map options</PopoverTrigger>
                  <PopoverContent className="flex flex-col gap-3">
                    <PopoverTitle className="t-section">Map options</PopoverTitle>
                    <label className="flex min-h-8 cursor-pointer items-start justify-between gap-3">
                      <span>Close-up<span className="t-caption block">{view ? `Showing ${((view.size * sc.cell_m) / 1000).toFixed(1)} of ${((layers.cols * sc.cell_m) / 1000).toFixed(1)} km` : `Showing the full ${((layers.cols * sc.cell_m) / 1000).toFixed(1)} km sheet`}</span></span>
                      <Switch checked={closeUp} onCheckedChange={setCloseUp} />
                    </label>
                    <label className="hidden min-h-8 cursor-pointer items-start justify-between gap-3 min-[1280px]:flex">
                      <span>Larger map<span className="t-caption block">Folds the settings away</span></span>
                      <Switch checked={large} onCheckedChange={setLarge} />
                    </label>
                    <label className="flex min-h-8 cursor-pointer items-start justify-between gap-3">
                      <span>Shade where the fire goes if nobody acts<span className="t-caption block">Share of {result.forecast.members} forecasts, wind varied by 15° and 20 %</span></span>
                      <Switch checked={showChance} onCheckedChange={setShowChance} />
                    </label>
                    <Choice label="Shade the chance of burning within" disabled={!showChance} value={horizon} onChange={setHorizon} options={result.forecast.hours.map((h, i) => ({ id: i, name: `${h} h` }))} />
                    <label className="flex min-h-8 cursor-pointer items-start justify-between gap-3">
                      <span>Read only<span className="t-caption block">Clicks inspect a cell and never move the fire</span></span>
                      <Switch checked={reading} onCheckedChange={setReading} />
                    </label>
                  </PopoverContent>
                </Popover>
              </div>
              {showChance && (
                <p className="mt-2 flex items-center gap-2 text-[0.8125rem] leading-[1.125rem]">
                  <span aria-hidden className="swatch h-3 w-14 shrink-0 border border-flame" style={{ background: "linear-gradient(to right, rgba(240,80,30,.08), rgba(240,80,30,.35))" }} />
                  <span>Forecast, not the fire at +{minutes(step * sc.dt_min)}: chance of burning within {result.forecast.hours[horizon]} h if nobody acts. The outline marks one half.</span>
                </p>
              )}
            </div>
          </>
        )}
      </div>

      <div className="work-order flex min-w-0 flex-col gap-4">
        {/* keyed on the request, so a new plan starts from the template text again */}
        {result && <div className={dirty || busy ? "opacity-60" : ""}><OrderSheet key={ran} result={result} meta={meta} /></div>}
        {result && ranRequest && (
          <div className="rail print:hidden">
            <OpenIncident
              key={ran} request={ranRequest} crews={ranRequest.crews} helis={ranRequest.helis} stale={dirty || busy} onOpened={onOpened}
              fire={ranRequest.lat != null && ranRequest.lon != null
                ? { lat: ranRequest.lat, lon: ranRequest.lon }
                : meta.sites.find((s) => s.id === ranRequest.site) ?? meta.sites[0]}
            />
          </div>
        )}
      </div>

      {result && (
        <div className="work-more flex min-w-0 flex-col gap-7 pt-3 print:hidden">
          <TrendChart result={result} step={step} maxStep={maxStep} showNone onStep={setStep} onPlay={setPlaying} />
          <Ledger result={result} />
        </div>
      )}
    </div>
  );
}

/** The full account of the weather and place behind a plan: source, time, distance and what is assumed. */
function Conditions({ sc, where }: { sc: RunResult["scenario"]; where: string }) {
  const f = sc.forecast;
  return (
    <p className="leading-relaxed">
      {where && <>The fire is {where}. </>}
      {f
        ? `Forecast from ${hm(f.start)} on ${f.start.slice(8, 10)}.${f.start.slice(5, 7)}.: wind ${f.now.wind_speed.toFixed(1)} m/s from the ${compass(f.now.wind_from)}, ${f.now.temperature.toFixed(0)} °C, humidity ${f.now.humidity} %, changing hour by hour. Fuel ${f.dryness_text}.${f.rain_in_run_mm > 0 ? ` ${f.rain_in_run_mm} mm of rain in the following 16 h.` : ""} Fetched ${whenText(f.fetched_at, todayText())}, for a point ${f.point_km.toFixed(0)} km away.`
        : sc.observed_weather
          ? `Wind ${sc.wind_speed[0].toFixed(1)} m/s from the ${compass(sc.wind_from[0])} and fuel ${sc.dryness_text ?? ""}, as typed on this desk. Both are assumed to hold.`
          : `${sc.condition_text}, on the recorded weather of ${sc.weather_start.slice(6, 8)}.${sc.weather_start.slice(4, 6)}.${sc.weather_start.slice(0, 4)}.`}
      {" "}{sc.crews} ground {sc.crews === 1 ? "crew" : "crews"} and {sc.helis} {sc.helis === 1 ? "helicopter" : "helicopters"} set out after {sc.dispatch_delay * sc.dt_min} minutes.
      {sc.place_text && ` ${f ? "Dryness scale" : "Weather record and dryness scale"}: ${sc.weather_site_name}, ${sc.weather_km.toFixed(0)} km away.`}
    </p>
  );
}
