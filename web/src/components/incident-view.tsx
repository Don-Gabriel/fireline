"use client";

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Copy, Languages, Printer, RotateCcw, Sparkles } from "lucide-react";
import { DistrictMap } from "@/components/district-map";
import { FireMap } from "@/components/fire-map";
import { Ledger } from "@/components/ledger";
import { OpenIncident } from "@/components/open-incident";
import { Dial, Pick } from "@/components/scenario-form";
import { Timeline } from "@/components/timeline";
import { Button } from "@/components/ui/button";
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
    <span className={`t-num mt-0.5 block text-[13px] font-semibold leading-snug ${leave.late ? "text-destructive" : "text-ink"}`}>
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
    <div className="mt-3 text-sm">
      <p role="status" className={limit === 2 ? "font-semibold" : "font-semibold text-destructive"}>
        {limit === null
          ? "Without re-planning, the first order failed at the expected rate."
          : `The first order held through ${limit}× the expected spread rate.`}
        {limit !== 2 ? (doubled ? " It also passed at 2×." : " It failed at 2×.") : null}
      </p>
      <p className="mt-1 text-ink-soft">
        This simulation tests fixed weather and assignments in 0.2× steps. The map allows re-planning.
      </p>
      {alternative ? (
        <details>
          <summary className="min-h-11 cursor-pointer py-3 font-semibold underline underline-offset-4 hover:text-s-mincut focus-visible:outline-2">
            Review the {metres(alternative.line_cells, cellM)} line that held at 2×
          </summary>
          <p>Simulation only. The map and order still show the original assignments.</p>
          <ul className="mt-2 flex flex-col gap-1">
            {alternative.units.map(({ uid, jobs }) => {
              const unit = order.units.find((u) => u.uid === uid);
              return unit ? (
                <li key={uid}>
                  <strong>{unit.name}</strong> · {task({ ...unit, jobs })}
                  <span className="t-num block text-ink-soft">
                    {jobs.map(([r, c, kind]) => `${kind} at row ${r}, col ${c}`).join(" · ")}
                  </span>
                </li>
              ) : null;
            })}
          </ul>
        </details>
      ) : !doubled ? (
        <p className="mt-1">No tested alternative held at 2× with these units.</p>
      ) : null}
    </div>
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
  const [copied, setCopied] = useState(false);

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
    : [
        order.line_cells ? `Build ${metres(order.line_cells, sc.cell_m)} of fire line` : "",
        order.attack_cells ? `put out ${order.attack_cells} burning ${order.attack_cells === 1 ? "edge" : "edges"}` : "",
      ].filter(Boolean).join(" and ").replace(/^./, (c) => c.toUpperCase()) || "Hold and watch";

  const sheet = order
    ? [headline + ".", ...order.units.map((u) => `${u.name}: ${task(u)}${u.first_cell ? `, ${u.travel_km} km ${u.bearing}, on task ${minutes(u.start_min ?? 0)} after the fire started` : ""}${leaveBy(u).text ? `, ${leaveBy(u).text}` : ""}.`), "", text].join("\n")
    : headline;

  return (
    <section aria-label="The order" className="order-summary flex flex-col gap-4">
      <div>
        <p className="t-label text-[13px] text-ink-soft">
          The order{order ? `, ${minutes(order.minute)} after the fire started` : ""}
        </p>
        <h2 className="t-title mt-1 text-[1.45rem]">{headline}</h2>
        {order && !order.feasible && (
          <p role="alert" className="mt-2 border-l-4 border-flame bg-paper px-3 py-2 text-sm">
            These units cannot finish the whole line before the fire reaches it. The plan holds what it can. Ask for more units.
          </p>
        )}
        {order ? <SpreadResult order={order} cellM={sc.cell_m} /> : null}
      </div>

      <dl className="grid grid-cols-3 gap-x-4 border-y border-ink py-3">
        {[
          { label: "With this plan", run: mincut, strong: true },
          { label: "Nearest flame", run: nearest, strong: false },
          { label: "Nobody acts", run: none, strong: false },
        ].map(({ label, run, strong }) => (
          <div key={label}>
            <dt className="t-label text-[13px] text-ink-soft">{label}</dt>
            <dd>
              <span className={`t-figure my-1 block ${strong ? "text-[2rem] text-s-mincut" : "text-[1.6rem] text-ink-soft"}`}>{ha(run.metrics.final_ha)}</span>
              <span className="t-narrow block text-[13px] leading-tight text-ink-soft">
                ha burned, {run.metrics.contained && run.metrics.containment_min != null ? `contained after ${minutes(run.metrics.containment_min)}` : `not contained in ${Math.round((sc.steps * sc.dt_min) / 60)} h`}
              </span>
            </dd>
          </div>
        ))}
      </dl>

      <p className="text-sm">
        {!settle ? "There is no built-up ground on this sheet."
          : settle.earliest_min == null || settle.chance_within_pct[settle.chance_within_pct.length - 1] === 0
            ? `Left alone, the fire does not reach built-up ground within ${result.forecast.hours[result.forecast.hours.length - 1]} hours in any of the ${result.forecast.members} wind forecasts.`
            : `Left alone, the fire reaches built-up ground after ${minutes(settle.earliest_min)} at the earliest: in ${result.forecast.hours.map((h, k) => ({ h, p: settle.chance_within_pct[k] })).filter((v) => v.p > 0).map((v) => `${v.p} % of forecasts within ${v.h} h`).join(", ")}.`}
      </p>

      {order && (
        <table className="w-full border-collapse text-sm">
          <caption className="t-label mb-1 text-left text-base">Who does what</caption>
          <thead>
            <tr className="border-b border-ink text-left">
              <th scope="col" className="t-label py-1.5 pr-2 text-[13px] font-semibold">Unit</th>
              <th scope="col" className="t-label py-1.5 pr-2 text-[13px] font-semibold">Task</th>
              <th scope="col" className="t-label py-1.5 pr-2 text-[13px] font-semibold">Heading</th>
              <th scope="col" className="t-label whitespace-nowrap py-1.5 text-right text-[13px] font-semibold">Starts</th>
            </tr>
          </thead>
          <tbody>
            {order.units.map((u) => (
              <tr key={u.uid} className="border-b border-rule align-top">
                <th scope="row" className="whitespace-nowrap py-1.5 pr-3 text-left font-semibold">
                  <span className={`t-num mr-1.5 inline-flex h-5 w-5 items-center justify-center bg-ink text-[11px] text-paper ${u.kind === "heli" ? "rotate-45" : "rounded-full"}`} aria-hidden>
                    <span className={u.kind === "heli" ? "-rotate-45" : ""}>{u.uid + 1}</span>
                  </span>
                  {u.name}
                </th>
                <td className="py-1.5 pr-2">{task(u)}<LeaveLine u={u} /></td>
                <td className="t-num py-1.5 pr-2">{u.first_cell ? `${u.travel_km} km ${SHORT[u.bearing ?? ""] ?? u.bearing}` : ""}</td>
                <td className="t-num whitespace-nowrap py-1.5 text-right">{u.first_cell ? minutes(u.start_min ?? 0) : ""}</td>
              </tr>
            ))}
          </tbody>
          {order.units.some((u) => leaveBy(u).text) && (
            <tfoot><tr><td colSpan={4} className="pt-1.5 text-[12px] leading-snug text-ink-soft">{LEAVE_NOTE}</td></tr></tfoot>
          )}
        </table>
      )}

      {order && (
        <div>
          <h3 className="t-label text-base">Briefing for the commander</h3>
          <p lang={answer?.ok ? answer.language : "en"} className={`mt-1 text-ink ${answer?.ok && answer.language === "ta" ? "text-[15px] leading-relaxed" : "t-dispatch"}`}>{text}</p>
          <p className="t-num mt-2 text-[12px] leading-snug text-ink-soft" aria-live="polite">
            {asking ? "Asking the hosted model."
              : answer?.ok ? `Written by the hosted model ${answer.model} in ${answer.seconds} s. Every number in it was found in the incident state.`
                : answer ? `Kept the checked text: ${answer.reason}${answer.unsupported_numbers?.length ? ` (${answer.unsupported_numbers.join(", ")})` : ""}.`
                  : `Written from the plan by a fixed template. ${order.unsupported_numbers.length === 0 ? "Number check passed." : `Number check failed on: ${order.unsupported_numbers.join(", ")}.`}`}
          </p>
          <div className="mt-3 flex flex-wrap gap-2 print:hidden">
            <Button type="button" variant="outline" className="h-9 gap-1.5 rounded-sm" onClick={() => { void navigator.clipboard.writeText(sheet).then(() => setCopied(true)); }}>
              <Copy /> {copied ? "Copied" : "Copy the order"}
            </Button>
            <Button type="button" variant="outline" className="h-9 gap-1.5 rounded-sm" onClick={() => window.print()}>
              <Printer /> Print
            </Button>
            {meta.copilot && (
              <>
                <Button type="button" variant="outline" className="h-9 gap-1.5 rounded-sm" disabled={asking !== null} onClick={() => ask("en")}>
                  <Sparkles /> Rewrite
                </Button>
                <Button type="button" variant="outline" className="h-9 gap-1.5 rounded-sm" disabled={asking !== null} onClick={() => ask("ta")}>
                  <Languages /> In Tamil
                </Button>
                {answer && (
                  <Button type="button" variant="ghost" className="h-9 gap-1.5 rounded-sm" onClick={() => setAnswer(null)}>
                    <RotateCcw /> Template text
                  </Button>
                )}
              </>
            )}
          </div>
          {meta.copilot && (
            <p className="mt-2 text-[12px] leading-snug text-ink-soft print:hidden">
              Rewrite and In Tamil send this incident state to a hosted model ({meta.copilot_model}, Adaption) and need a connection. Everything else on this page runs on this machine.
            </p>
          )}
        </div>
      )}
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
  const [latText, setLatText] = useState("");
  const [lonText, setLonText] = useState("");
  const started = useRef(false);
  const wide = useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia("(min-width: 1280px)");
      mq.addEventListener("change", notify);
      return () => mq.removeEventListener("change", notify);
    },
    () => window.matchMedia("(min-width: 1280px)").matches,
    () => true,
  );

  const body = useCallback((v: RunRequest, src: Source): RunRequest => (
    src === "forecast" && hour ? { ...v, wind_speed: null, wind_from: null, forecast_start: hour }
      : src === "recorded" ? { ...v, wind_speed: null, wind_from: null, forecast_start: null }
        : { ...v, forecast_start: null }                       // as observed; also the fallback when no forecast covers this hour
  ), [hour]);
  const maxStep = useMemo(() => (result ? Math.max(...result.runs.map((r) => r.burned_ha.length - 1)) : 0), [result]);
  const dirty = ran !== JSON.stringify(body(q, source));

  const run = useCallback(async (v: RunRequest, src: Source) => {
    const send = body(v, src);
    setBusy(true);
    setError(null);
    try {
      const anywhere = send.lat != null && send.lon != null;
      const [res, lay] = await Promise.all([postRun(send), anywhere ? getSheet(send.lat!, send.lon!) : getSite(send.site)]);
      setLayers(lay);
      setResult(res);
      setRan(JSON.stringify(send));
      setStep(res.runs[2].order?.step ?? 0);      // open on the moment the order is given
      setPlaying(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong planning this fire.");
    } finally {
      setBusy(false);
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
    getDistrict().then((d) => { if (live) setDistrict(d); }).catch(() => { /* the four sheets still work without the region map */ });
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
      if (!result || (el && el.closest("input, select, textarea, button, [role=slider], [role=combobox], [role=listbox], [role=tab]"))) return;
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
  const view = useMemo(() => {
    if (!closeUp || !result || !layers) return null;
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
  }, [closeUp, result, layers]);

  const where = useMemo(() => {
    if (!result) return "";
    const sc = result.scenario;
    if (!sc.station) return "";
    const dr = sc.ignition[0] - sc.station[0], dc = sc.ignition[1] - sc.station[1];
    const km = (Math.hypot(dr, dc) * sc.cell_m) / 1000;
    return `${km.toFixed(1)} km ${compass((Math.atan2(dc, -dr) * 180) / Math.PI)} of the station`;
  }, [result]);

  const form = (
    <form className="flex flex-col gap-5 print:hidden" onSubmit={(e) => { e.preventDefault(); void run(q, source); }}>
      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="t-label mb-2 text-base">Where</legend>
        {district && <DistrictMap district={district} box={onRegion.box} fire={onRegion.fire} onPick={goTo} />}
        {district && (
          <div>
            <span id="inc-pos-label" className="t-label mb-1 block text-[13px] text-ink-soft">Or type a position</span>
            <div className="flex gap-2" role="group" aria-labelledby="inc-pos-label">
              <input
                inputMode="decimal" placeholder="Lat" aria-label="Latitude, degrees north" value={latText}
                onChange={(e) => setLatText(e.target.value)}
                className="t-num h-9 w-0 min-w-0 flex-1 rounded-sm border border-input bg-paper px-2 text-sm"
              />
              <input
                inputMode="decimal" placeholder="Lon" aria-label="Longitude, degrees east" value={lonText}
                onChange={(e) => setLonText(e.target.value)}
                className="t-num h-9 w-0 min-w-0 flex-1 rounded-sm border border-input bg-paper px-2 text-sm"
              />
              <Button
                type="button" variant="outline" className="h-9 shrink-0 rounded-sm px-3"
                onClick={() => {
                  const lat = Number(latText), lon = Number(lonText);
                  if (!latText.trim() || !lonText.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) {
                    setError("Type the latitude and the longitude as numbers, for example 11.41 and 76.70.");
                    return;
                  }
                  goTo(lat, lon);
                }}
              >
                Go
              </Button>
            </div>
          </div>
        )}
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
        <p className="text-[13px] leading-snug text-ink-soft">
          {district
            ? (anywhere || q.ignition_cell
              ? "Fire marked. Click the large map to place it more exactly, or the region map to go somewhere else."
              : "Click the region map, or type a position, to plan a fire anywhere. Until you do, an example fire is shown.")
            : (q.ignition_cell ? "Fire marked on the map. Click again to move it." : "Click the map where the fire is. Until you do, an example fire is shown.")}
        </p>
      </fieldset>

      <fieldset className="flex min-w-0 flex-col gap-3.5">
        <legend className="t-label mb-2 text-base">Weather</legend>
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
            <p className="text-[13px] leading-snug text-ink-soft">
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

      <fieldset className="flex min-w-0 flex-col gap-3.5">
        <legend className="t-label mb-2 text-base">Units</legend>
        <Dial label="Ground crews" value={q.crews} min={0} max={8} text={String(q.crews)} onChange={(crews) => change({ crews })} />
        <Dial label="Helicopters" value={q.helis} min={0} max={3} text={String(q.helis)} onChange={(helis) => change({ helis })} />
        <Dial label="Set out after" value={q.dispatch_min} min={0} max={120} step={10} text={`${q.dispatch_min} min`} onChange={(dispatch_min) => change({ dispatch_min })} />
        {anywhere
          ? <p className="text-[13px] leading-snug text-ink-soft">Units wait at the most built-up block on the sheet, or at its south edge where nothing is built.</p>
          : <Pick id="inc-station" label="Waiting at" options={meta.stations} value={q.station} onChange={(station) => change({ station })} />}
      </fieldset>

      <Button type="submit" disabled={busy} className="h-10 rounded-sm text-[15px]">
        {busy ? "Planning" : dirty ? "Plan the response" : "Plan again"}
      </Button>
    </form>
  );

  return (
    <div className="grid grid-cols-1 gap-x-6 gap-y-4 xl:grid-cols-[236px_minmax(0,1fr)_minmax(360px,420px)]">
      <aside className="xl:border-r xl:border-rule xl:pr-7 print:hidden">
        {wide ? form : (
          <details>
            <summary className="t-label flex min-h-11 cursor-pointer items-center text-base">Place, weather and units</summary>
            <div className="mt-3 max-w-md">{form}</div>
          </details>
        )}
      </aside>

      <div className="min-w-0">
        {error && <p role="alert" className="mb-4 border-l-4 border-destructive bg-paper px-4 py-3 text-sm">{error}</p>}
        {!result || !layers ? (
          <p className="t-label py-24 text-center text-ink-soft">{busy ? "Planning the response" : "Mark a fire to plan a response."}</p>
        ) : (
          <>
            <h2 className="t-title text-[clamp(1.1rem,1.5vw,1.4rem)]">
              {result.scenario.place_text
                ? `Fire reported ${result.scenario.place_text}${where ? `, ${where}` : ""}`
                : `${result.scenario.site_name} · ${result.scenario.reported_cell ? "Reported fire" : "Example fire"}`}
            </h2>
            <p className="mt-1.5 max-w-[78ch] text-sm text-ink-soft">
              {!result.scenario.place_text && where && <>{where}. </>}
              {result.scenario.forecast
                ? `Forecast from ${hm(result.scenario.forecast.start)} on ${result.scenario.forecast.start.slice(8, 10)}.${result.scenario.forecast.start.slice(5, 7)}.: wind ${result.scenario.forecast.now.wind_speed.toFixed(1)} m/s from the ${compass(result.scenario.forecast.now.wind_from)}, ${result.scenario.forecast.now.temperature.toFixed(0)} °C, humidity ${result.scenario.forecast.now.humidity} %, changing hour by hour. Fuel ${result.scenario.forecast.dryness_text}.${result.scenario.forecast.rain_in_run_mm > 0 ? ` ${result.scenario.forecast.rain_in_run_mm} mm of rain in the following 16 h.` : ""} Fetched ${whenText(result.scenario.forecast.fetched_at, todayText())}, for a point ${result.scenario.forecast.point_km.toFixed(0)} km away.`
                : result.scenario.observed_weather
                ? `Wind ${result.scenario.wind_speed[0].toFixed(1)} m/s from the ${compass(result.scenario.wind_from[0])}. Fuel ${result.scenario.dryness_text ?? ""}. Both assumed to hold.`
                : `${result.scenario.condition_text}, on the recorded weather of ${result.scenario.weather_start.slice(6, 8)}.${result.scenario.weather_start.slice(4, 6)}.${result.scenario.weather_start.slice(0, 4)}.`}
              {" "}{result.scenario.crews} ground {result.scenario.crews === 1 ? "crew" : "crews"} and {result.scenario.helis} {result.scenario.helis === 1 ? "helicopter" : "helicopters"} set out after {result.scenario.dispatch_delay * result.scenario.dt_min} minutes.
              {result.scenario.place_text && ` ${result.scenario.forecast ? "Dryness scale" : "Weather record and dryness scale"}: ${result.scenario.weather_site_name}, ${result.scenario.weather_km.toFixed(0)} km away.`}
            </p>

            <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[13px] font-medium">
              <span>★ Ignition</span><span><b className="text-flame">■</b> Burning</span>
              <span><b className="text-s-mincut">╌</b> Planned line</span><span>● Units</span>
            </div>
            <div className={`mt-2 max-w-[min(100%,66vh)] ${busy ? "opacity-60" : ""}`}>
              <FireMap
                layers={layers}
                scenario={result.scenario}
                run={result.runs[2]}
                step={step}
                marks={marks}
                view={view}
                onPick={(cell) => { const v = { ...q, ignition_cell: cell }; setQ(v); void run(v, source); }}
                label={`Map of ${result.scenario.site_name} at ${Math.round(step * result.scenario.dt_min)} minutes under the planned response. Click to mark where the fire is.`}
              />
            </div>

            <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm print:hidden">
              <label className="flex min-h-8 items-center gap-2">
                <Switch checked={closeUp} onCheckedChange={setCloseUp} />
                Close-up{view ? `, ${((view.size * result.scenario.cell_m) / 1000).toFixed(1)} km across` : ""}
              </label>
              <label className="flex min-h-8 items-center gap-2">
                <Switch checked={showChance} onCheckedChange={setShowChance} />
                Shade where the fire goes if nobody acts, within
              </label>
              <div role="radiogroup" aria-label="Forecast time" className="flex gap-1">
                {result.forecast.hours.map((h, i) => (
                  <button
                    key={h}
                    type="button"
                    role="radio"
                    aria-checked={horizon === i}
                    disabled={!showChance}
                    onClick={() => setHorizon(i)}
                    className={`t-num min-h-8 min-w-11 rounded-sm border px-2 text-sm disabled:opacity-40 ${horizon === i ? "border-ink bg-ink text-paper" : "border-input bg-paper"}`}
                  >
                    {h} h
                  </button>
                ))}
              </div>
            </div>
            <p className="mt-1 max-w-[78ch] text-[12px] leading-snug text-ink-soft print:hidden">
              Orange shading is the share of {result.forecast.members} forecasts, with the wind varied by 15° and 20 %, in which a cell burns in that time. The outline marks one half. Dashed blue is line still to be built, numbered marks are the units.
            </p>

            <div className="mt-4 border-t border-ink pt-3 print:hidden">
              <Timeline result={result} step={step} maxStep={maxStep} playing={playing} showNone onStep={setStep} onPlay={setPlaying} />
            </div>
          </>
        )}
      </div>

      <aside className="min-w-0">
        {/* keyed on the request, so a new plan starts from the template text again */}
        {result && <OrderSheet key={ran} result={result} meta={meta} />}
        {result && ranRequest && (
          <div className="mt-8 border-t border-ink pt-5 print:hidden">
            <OpenIncident
              key={ran} request={ranRequest} crews={ranRequest.crews} helis={ranRequest.helis} stale={dirty || busy} onOpened={onOpened}
              fire={ranRequest.lat != null && ranRequest.lon != null
                ? { lat: ranRequest.lat, lon: ranRequest.lon }
                : meta.sites.find((s) => s.id === ranRequest.site) ?? meta.sites[0]}
            />
          </div>
        )}
        {result && (
          <div className="mt-8 border-t border-ink pt-5 print:hidden">
            <Ledger result={result} />
          </div>
        )}
      </aside>
    </div>
  );
}
