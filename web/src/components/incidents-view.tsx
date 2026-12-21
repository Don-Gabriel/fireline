"use client";

import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Copy, FileText, Map as MapIcon, Printer } from "lucide-react";
import { FireMap } from "@/components/fire-map";
import { LEAVE_NOTE, LeaveLine, leaveBy, metres, minutes, SHORT, task } from "@/components/incident-view";
import { Dial, Pick } from "@/components/scenario-form";
import { Timeline } from "@/components/timeline";
import { Button } from "@/components/ui/button";
import {
  addUnit, closeIncident, compass, fileUrl, getIncident, getIncidents, getLan, getRoster, getSheet, getSite, ha, postReport, retireUnit, todayText, whenText,
  type Incident, type IncidentEvent, type IncidentSummary, type Lan, type Report, type ReportKind, type Roster, type SiteLayers,
} from "@/lib/api";

const KINDS: { id: ReportKind; name: string }[] = [
  { id: "wind", name: "The wind has changed" },
  { id: "unit_delayed", name: "A unit is delayed" },
  { id: "unit_lost", name: "A unit is withdrawn" },
  { id: "unit_joined", name: "A unit joins the incident" },
  { id: "line_finished", name: "A stretch of line is finished" },
  { id: "fire_seen", name: "Fire seen in a new place" },
  { id: "note", name: "A note for the record" },
];
const WIND_FROM = [0, 45, 90, 135, 180, 225, 270, 315].map((d) => ({ id: String(d), name: compass(d).replace(/^./, (c) => c.toUpperCase()) }));
const field = "h-9 w-full min-w-0 rounded-sm border border-input bg-paper px-2.5 text-sm";
const link = "inline-flex h-9 items-center gap-1.5 rounded-sm border border-input bg-paper px-3 text-sm font-medium hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

type Cell = [number, number];

/** Each step changes the row or column by one, including both marked end cells. */
function stretch([r, c]: Cell, [rr, cc]: Cell): Cell[] {
  const n = Math.max(Math.abs(rr - r), Math.abs(cc - c));
  if (!n) return [[r, c]];
  return Array.from({ length: n + 1 }, (_, i) =>
    [Math.round(r + (rr - r) * i / n), Math.round(c + (cc - c) * i / n)]);
}

/** One entry of the record, in words. */
function said(e: IncidentEvent, names: Record<number, string>, units: number): string {
  const p = e.payload;
  const who = p.slot != null ? names[p.slot] ?? "A unit" : "A unit";
  const core =
    e.kind === "opened" ? `Incident opened with ${units} ${units === 1 ? "unit" : "units"}.`
      : e.kind === "unit_joined" ? `${who} joined.`
      : e.kind === "line_finished" ? `${(p.cells?.length ?? 0) * 100} m of line finished.`
      : e.kind === "wind" ? `Wind reported ${p.speed?.toFixed(1)} m/s from the ${compass(p.from ?? 0)}.`
        : e.kind === "unit_delayed" ? `${who} delayed by ${p.minutes} min.`
          : e.kind === "unit_lost" ? `${who} withdrawn.`
            : e.kind === "fire_seen" ? "Fire seen in a new place."
              : e.kind === "closed" ? "Incident closed."
                : p.text ?? "";
  return e.kind !== "note" && p.text ? `${core} “${p.text}”` : core;
}

const away = (status: string) => status.startsWith("on its way") || status.startsWith("delayed");
const WIDE = "(min-width: 1280px)";
const useWide = () => useSyncExternalStore(
  (notify) => { const mq = window.matchMedia(WIDE); mq.addEventListener("change", notify); return () => mq.removeEventListener("change", notify); },
  () => window.matchMedia(WIDE).matches,
  () => true,
);

/** One page per unit for the crew leader's phone, opened by a code scanned from this screen. */
function ReportDraft({ id }: { id: number }) {
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState("");
  async function request(lang: "en" | "ta") {
    setBusy(true);
    setDraft("");
    try {
      const response = await fetch(fileUrl(`/api/incidents/${id}/summary?language=${lang}`), { method: "POST" });
      const data = await response.json();
      setDraft(data.ok ? data.text : "No checked draft available. Use the original report.");
    } catch {
      setDraft("No connection. Use the original report.");
    } finally { setBusy(false); }
  }
  return (
    <details className="mt-3 border-t border-rule pt-3 text-sm print:hidden">
      <summary className="cursor-pointer font-semibold">Optional AI summary</summary>
      <p className="my-2">Sends simulated totals and event types to Adaption. Uses account credits. Check the draft against the report.</p>
      {(["en", "ta"] as const).map(lang => (
        <Button key={lang} variant="outline" type="button" className="mr-2 min-h-11" disabled={busy} onClick={() => request(lang)}>
          {lang === "en" ? "Draft in English" : "Draft in Tamil"}
        </Button>
      ))}
      <p role="status" className="mt-2">{busy ? "Checking the draft…" : draft}</p>
    </details>
  );
}

function PhoneOrders({ incident, units }: { incident: number; units: { slot: number; name: string }[] }) {
  const [lan, setLan] = useState<Lan | null>(null);
  const [tamil, setTamil] = useState(false);
  useEffect(() => {
    let on = true;
    getLan().then((l) => { if (on) setLan(l); }).catch(() => { if (on) setLan({ address: null, phones: false }); });
    return () => { on = false; };
  }, []);
  const page = (slot: number) => `/order/${incident}/${slot + 1}${tamil ? "?lang=ta" : ""}`;
  return (
    <details className="border-t border-rule pt-2 print:hidden">
      <summary className="t-label flex min-h-9 cursor-pointer items-center text-base">On the crews’ phones</summary>
      <p className="mt-1 text-[13px] leading-snug text-ink-soft">
        One page per unit: its task, a map, when to be on task and when the fire is expected at its line. An open page says when a newer order is issued.
      </p>
      <label className="mt-2 flex min-h-9 cursor-pointer items-center gap-2.5 text-sm">
        <input type="checkbox" className="size-4 accent-ink" checked={tamil} onChange={(e) => setTamil(e.target.checked)} />
        Open the pages in Tamil
      </label>
      {lan && !lan.phones && (
        <p className="mt-1 border-l-4 border-flame bg-paper px-3 py-2 text-[13px] leading-snug">
          Phones cannot reach this desk as it is running now. Start Fireline with <span className="t-num">--host 0.0.0.0</span> and put the phones on the same Wi-Fi or hotspot; the codes to scan then appear here. Until then the pages open on this computer.
        </p>
      )}
      {lan?.phones && (
        <p className="mt-1 text-[13px] leading-snug text-ink-soft">
          Phones on the same Wi-Fi or hotspot can scan these. The desk is at <span className="t-num">{lan.address}</span>.
        </p>
      )}
      <ul className={`mt-2 grid gap-3 ${lan?.phones ? "grid-cols-2" : "grid-cols-1"}`}>
        {units.map((u) => (
          <li key={u.slot} className="min-w-0">
            {lan?.phones && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                alt={`Code that opens the order page of ${u.name}`} width={148} height={148} className="border border-rule bg-white"
                src={fileUrl(`/api/incidents/${incident}/qr/${u.slot + 1}.svg${tamil ? "?lang=ta" : ""}`)}
              />
            )}
            <a className="inline-flex min-h-8 items-center text-sm font-semibold underline underline-offset-2" href={fileUrl(page(u.slot))} target="_blank" rel="noreferrer">
              {u.name}
            </a>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** The record: every open and closed incident, the plan re-made from what the field reports, and the roster. */
export function IncidentsView({ selected, onSelect, active }: { selected: number | null; onSelect: (id: number | null) => void; active: boolean }) {
  const wide = useWide();
  const [list, setList] = useState<IncidentSummary[] | null>(null);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [view, setView] = useState<Incident | null>(null);
  const [layers, setLayers] = useState<SiteLayers | null>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  // the report being written
  const [kind, setKind] = useState<ReportKind>("wind");
  const [atMin, setAtMin] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now);
  const [speed, setSpeed] = useState(6);
  const [from, setFrom] = useState(90);
  const [slot, setSlot] = useState<number | null>(null);
  const [joinId, setJoinId] = useState<number | null>(null);
  const [line, setLine] = useState<Cell[]>([]);
  const [delay, setDelay] = useState(30);
  const [cell, setCell] = useState<[number, number] | null>(null);
  const [text, setText] = useState("");
  const [closing, setClosing] = useState(false);
  // a unit being added to the roster
  const [unit, setUnit] = useState({ name: "", kind: "crew" as "crew" | "heli", lat: "", lon: "" });

  const refresh = useCallback(([l, r]: [IncidentSummary[], Roster]) => {
    setList(l);
    setRoster(r);
  }, []);

  const show = useCallback((v: Incident) => {
    setView(v);
    setError(null);
    setNow(Date.now());
    setStep(Math.min(v.plan.now_step, v.plan.runs[2].burned_ha.length - 1));
    setPlaying(false);
    setAtMin(null);
    setCell(null);
    setLine([]);
    setJoinId(null);
    setText("");
    setClosing(false);
  }, []);

  // Read the record whenever this screen is opened, and open the newest open incident if none is chosen.
  useEffect(() => {
    if (!active) return;
    let on = true;
    Promise.all([getIncidents(), getRoster()]).then((data) => {
      if (!on) return;
      refresh(data);
      const [l] = data;
      if (selected === null) onSelect((l.find((i) => !i.closed) ?? l[0])?.id ?? null);
    }).catch((e: Error) => { if (on) setError(e.message); });
    return () => { on = false; };
  }, [active, refresh, selected, onSelect]);

  useEffect(() => {
    if (selected === null || !active) return;
    let on = true;
    getIncident(selected).then(async (v) => {
      const lay = v.request.lat != null && v.request.lon != null ? await getSheet(v.request.lat, v.request.lon) : await getSite(v.request.site);
      if (!on) return;
      setLayers(lay);
      show(v);
    }).catch((e: Error) => { if (on) setError(e.message); });
    return () => { on = false; };
  }, [selected, active, show]);

  useEffect(() => {
    if (!active || !view || view.incident.closed) return;
    const timer = window.setInterval(() => setNow(Date.now()), 60000);
    return () => window.clearInterval(timer);
  }, [active, view]);

  useEffect(() => {
    if (!playing || !view) return;
    const last = Math.max(...view.plan.runs.map((r) => r.burned_ha.length - 1));
    const id = window.setInterval(() => setStep((s) => { if (s >= last) { setPlaying(false); return s; } return s + 1; }), 220);
    return () => window.clearInterval(id);
  }, [playing, view]);

  const inc = view?.incident ?? null;
  const names = useMemo(() => Object.fromEntries((view?.plan.roster ?? []).map((u) => [u.slot, u.name])), [view]);
  const present = useMemo(() => (view?.plan.roster ?? []).filter((u) => u.status !== "withdrawn"), [view]);
  const order = inc?.orders[inc.orders.length - 1] ?? null;
  const maxStep = view ? Math.max(...view.plan.runs.map((r) => r.burned_ha.length - 1)) : 0;
  // The time a report is entered for: the clock since the incident was opened, never before the last entry.
  const elapsed = inc ? Math.max(0, Math.floor((now - new Date(inc.opened_at).getTime()) / 60000)) : 0;
  const suggested = inc ? Math.min(950, Math.max(inc.at_min, Math.round(elapsed / 10) * 10)) : 0;
  const at = atMin ?? suggested;
  const who = slot !== null && present.some((u) => u.slot === slot) ? slot : present[0]?.slot ?? null;
  const free = (roster?.units ?? []).filter((u) => u.incident_id === null);
  const joining = free.find((u) => u.id === joinId) ?? free[0];
  const openingCount = (view?.plan.roster.length ?? 0) - (inc?.events.filter((e) => e.kind === "unit_joined").length ?? 0);
  const preview = useMemo(() => {
    if (!view || !layers || kind !== "line_finished" || !line.length) return null;
    const run = view.plan.runs[2];
    const marked = run.line_step.slice();
    for (const [r, c] of line) marked[r * layers.cols + c] = step;
    return { ...run, line_step: marked };
  }, [view, layers, kind, line, step]);

  const markLine = (point: Cell) => {
    setPlaying(false);
    setLine((old) => old.length === 1 ? stretch(old[0], point) : [point]);
  };

  const act = useCallback(async (work: () => Promise<Incident>) => {
    setBusy(true);
    setError(null);
    try {
      show(await work());
      refresh(await Promise.all([getIncidents(), getRoster()]));
    } catch (e) {
      setError(e instanceof Error ? e.message : "That could not be entered.");
    } finally {
      setBusy(false);
    }
  }, [show, refresh]);

  const send = () => {
    if (!inc) return;
    const r: Report = { kind, at_min: at, text: text.trim() || undefined };
    if (kind === "wind") { r.speed = speed; r.wind_from = from; }
    if (kind === "unit_delayed" && who !== null) { r.slot = who; r.minutes = delay; }
    if (kind === "unit_lost" && who !== null) r.slot = who;
    if (kind === "unit_joined" && joining) r.unit_id = joining.id;
    if (kind === "line_finished") r.cells = line;
    if (kind === "fire_seen") {
      if (!cell) { setError("Click the map where the fire was seen."); return; }
      r.cell = cell;
    }
    void act(() => postReport(inc.id, r));
  };

  const headline = order
    ? [order.body.line_cells ? `Build ${metres(order.body.line_cells, view!.plan.scenario.cell_m)} of fire line` : "",
       order.body.attack_cells ? `put out ${order.body.attack_cells} burning ${order.body.attack_cells === 1 ? "edge" : "edges"}` : ""]
      .filter(Boolean).join(" and ").replace(/^./, (c) => c.toUpperCase()) || "Hold and watch"
    : "";
  const sheet = order
    ? [`${inc!.name}. Order ${inc!.orders.length}, ${minutes(order.at_min)} after the first report.`, headline + ".",
       ...order.body.units.map((u) => `${u.name}: ${task(u)}${u.first_cell ? `, ${u.travel_km} km ${u.bearing}, on task at ${minutes(u.start_min ?? 0)}` : ""}${leaveBy(u).text ? `, ${leaveBy(u).text}` : ""}.`),
       "", order.body.text].join("\n")
    : "";

  return (
    <div className="grid gap-x-8 gap-y-8 xl:grid-cols-[236px_minmax(0,1fr)_minmax(320px,400px)] xl:grid-rows-[auto_1fr]">
      <aside aria-label="Incidents and roster" className="xl:row-span-2 xl:border-r xl:border-rule xl:pr-7 print:hidden">
        <h2 className="t-label text-base">Incidents</h2>
        {list && list.length === 0 && (
          <p className="mt-2 text-[13px] leading-snug text-ink-soft">None yet. Plan a fire under “Plan an incident”, then open it there.</p>
        )}
        <ul className="mt-2 border-t border-rule">
          {(list ?? []).map((i) => (
            <li key={i.id} className="border-b border-rule">
              <button
                type="button" onClick={() => onSelect(i.id)} aria-current={selected === i.id ? "true" : undefined}
                className={`block w-full py-2 pl-2.5 text-left ${selected === i.id ? "border-l-[3px] border-ink bg-paper" : "border-l-[3px] border-transparent hover:bg-paper"}`}
              >
                <span className="block text-sm font-semibold leading-snug">{i.name}</span>
                <span className="t-narrow block text-[13px] text-ink-soft">
                  {i.closed ? "Closed" : "Open"}, {whenText(i.opened_at, todayText())}. {i.orders} {i.orders === 1 ? "order" : "orders"}, {i.units} {i.units === 1 ? "unit" : "units"}.
                </span>
              </button>
            </li>
          ))}
        </ul>

        {wide ? <h2 className="t-label mt-7 text-base">Roster</h2> : null}
        <details open={wide} className={wide ? "[&>summary]:hidden" : "mt-4"}>
        <summary className="t-label flex min-h-11 cursor-pointer items-center text-base">Roster, {(roster?.units ?? []).filter((u) => u.incident_id === null).length} of {roster?.units.length ?? 0} free</summary>
        {roster?.example && <p className="mt-1 text-[12px] leading-snug text-ink-soft">An example roster. Remove these and add your own units.</p>}
        <ul className="mt-2 border-t border-rule">
          {(roster?.units ?? []).map((u) => (
            <li key={u.id} className="flex min-h-9 items-center gap-2 border-b border-rule py-1 text-sm">
              <span className="min-w-0 flex-1">
                <span className="block truncate">{u.name}</span>
                <span className="t-narrow block text-[12px] text-ink-soft">
                  {u.kind === "heli" ? "Helicopter" : "Crew"}, {u.home_name}. {u.incident_id === null ? "Free" : `On incident ${u.incident_id}`}
                </span>
              </span>
              {u.incident_id === null && (
                <button
                  type="button" aria-label={`Take ${u.name} off the roster`} disabled={busy}
                  className="t-label min-h-8 shrink-0 px-1 text-[12px] text-ink-soft underline-offset-2 hover:text-ink hover:underline"
                  onClick={() => { retireUnit(u.id).then(setRoster).catch((e: Error) => setError(e.message)); }}
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
        <details className="mt-2">
          <summary className="t-label flex min-h-9 cursor-pointer items-center text-[13px]">Add a unit</summary>
          <form
            className="mt-1 flex flex-col gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const lat = Number(unit.lat), lon = Number(unit.lon);
              if (!unit.name.trim() || !unit.lat.trim() || !unit.lon.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) {
                setError("A unit needs a name and the latitude and longitude of its base.");
                return;
              }
              addUnit({ name: unit.name.trim(), kind: unit.kind, lat, lon })
                .then((r) => { setRoster(r); setUnit({ name: "", kind: "crew", lat: "", lon: "" }); setError(null); })
                .catch((err: Error) => setError(err.message));
            }}
          >
            <input aria-label="Name of the unit" placeholder="Name" value={unit.name} onChange={(e) => setUnit({ ...unit, name: e.target.value })} className={field} />
            <Pick id="unit-kind" label="Kind" options={[{ id: "crew", name: "Ground crew" }, { id: "heli", name: "Helicopter" }]} value={unit.kind} onChange={(v) => setUnit({ ...unit, kind: v as "crew" | "heli" })} />
            <div className="flex gap-2">
              <input aria-label="Latitude of its base" inputMode="decimal" placeholder="Lat" value={unit.lat} onChange={(e) => setUnit({ ...unit, lat: e.target.value })} className={`${field} t-num`} />
              <input aria-label="Longitude of its base" inputMode="decimal" placeholder="Lon" value={unit.lon} onChange={(e) => setUnit({ ...unit, lon: e.target.value })} className={`${field} t-num`} />
            </div>
            <Button type="submit" variant="outline" className="h-9 rounded-sm">Add to the roster</Button>
          </form>
        </details>
        {roster && <p className="mt-3 text-[12px] leading-snug text-ink-soft">{roster.assumptions}</p>}
        </details>
      </aside>

      <div className="min-w-0">
        {error && <p role="alert" className="mb-4 border-l-4 border-destructive bg-paper px-4 py-3 text-sm">{error}</p>}
        {!view || !layers || !inc ? (
          <p className="t-label py-24 text-center text-ink-soft">
            {list && list.length === 0 ? "No incident on record." : selected === null ? "Choose an incident." : "Reading the record"}
          </p>
        ) : (
          <>
            <h2 className="t-title text-[clamp(1.1rem,1.5vw,1.4rem)]">{inc.name}</h2>
            <p className="mt-1.5 max-w-[78ch] text-sm text-ink-soft">
              Incident {inc.id}, opened {whenText(inc.opened_at, todayText())}. {inc.closed
                ? `Closed ${minutes(inc.closed_at_min ?? 0)} after the first report.`
                : `Last entry ${minutes(inc.at_min)} after the first report.`}
              {" "}{inc.orders.length} {inc.orders.length === 1 ? "order" : "orders"} issued.
              {" "}The map shows the fire as reported, with the units carrying out the latest order.
            </p>
            <div className={`mt-4 max-w-[min(100%,66vh)] ${busy ? "opacity-60" : ""}`}>
              <FireMap
                layers={layers} scenario={view.plan.scenario} run={preview ?? view.plan.runs[2]} step={step}
                marks={{ unitLabels: true, pending: kind === "fire_seen" ? cell : line.at(-1) }}
                onPick={inc.closed || busy ? undefined : kind === "fire_seen" ? setCell : kind === "line_finished" ? markLine : undefined}
                label={`Map of ${inc.name} ${minutes(step * view.plan.scenario.dt_min)} after the first report`}
              />
              {preview && <p role="status" className="mt-1 text-sm">Draft line · {line.length * 100} m · {line.length === 1 ? "Mark the other end or submit one cell." : "Mark again to start over."}</p>}
            </div>
            <div className="mt-2 border-t border-ink pt-3 print:hidden">
              <Timeline result={view.plan} step={step} maxStep={maxStep} playing={playing} showNone onStep={setStep} onPlay={setPlaying} />
            </div>

          </>
        )}
      </div>

      {view && inc && (
            <section aria-label="The record" className="order-last min-w-0 border-t border-ink pt-4 xl:order-none xl:col-start-2 xl:row-start-2">
              <h3 className="t-label text-base">The record</h3>
              <ol className="mt-2">
                {inc.events.map((e) => {
                  const issued = inc.orders.findIndex((o) => o.event_id === e.id);
                  const o = issued >= 0 ? inc.orders[issued] : null;
                  return (
                    <li key={e.id} className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-3 border-b border-rule py-2 text-sm">
                      <span className="t-num text-ink-soft">{minutes(e.at_min)}</span>
                      <div>
                        <p>{said(e, names, openingCount)}</p>
                        {o && (
                          <div className="mt-1 text-[13px] text-ink-soft">
                            <button type="button" className="inline-flex min-h-8 items-center font-semibold text-ink underline underline-offset-2 print:no-underline" onClick={() => setStep(Math.min(o.body.step, maxStep))}>
                              Order {issued + 1} issued
                            </button>
                            {o.changes.first ? "." : ":"}
                            {!o.changes.first && (
                              <ul className="mt-0.5 list-disc pl-4">
                                {o.changes.lines.map((line) => <li key={line}>{line}</li>)}
                              </ul>
                            )}
                          </div>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
              <p className="mt-2 text-[12px] leading-snug text-ink-soft">Entries are only ever added. Nothing on record can be changed or removed.</p>
              <a className={`${link} mt-3 print:hidden`} href={fileUrl(`/api/incidents/${inc.id}/report`)} target="_blank" rel="noreferrer">
                <FileText className="size-4" /> {inc.closed ? "After-action report" : "Report so far"}
              </a>
              {inc.closed && <ReportDraft key={inc.id} id={inc.id} />}
            </section>
      )}

      <aside className="min-w-0 xl:col-start-3 xl:row-span-2 xl:row-start-1 xl:border-l xl:border-rule xl:pl-7">
        {view && inc && order && (
          <section aria-label="The order in force" className="flex flex-col gap-5">
            <div>
              <p className="t-label text-[13px] text-ink-soft">
                Order {inc.orders.length}{inc.closed ? ", the last before closing" : ", in force"}. Issued {minutes(order.at_min)} after the first report.
              </p>
              <h2 className="t-title mt-1 text-[1.45rem]">{headline}</h2>
              {!order.body.feasible && (
                <p role="alert" className="mt-2 border-l-4 border-flame bg-paper px-3 py-2 text-sm">
                  These units cannot finish the whole line before the fire reaches it. The plan holds what it can. Ask for more units.
                </p>
              )}
            </div>

            {!order.changes.first && (
              <div>
                <h3 className="t-label text-base">What changed from order {inc.orders.length - 1}</h3>
                <ul className="mt-1 list-disc pl-4 text-sm">
                  {order.changes.lines.map((line) => <li key={line} className="py-0.5">{line}</li>)}
                </ul>
              </div>
            )}

            <dl className="grid grid-cols-2 gap-x-4 border-y border-ink py-3">
              <div>
                <dt className="t-label text-[13px] text-ink-soft">With this order</dt>
                <dd>
                  <span className="t-figure block text-[2.3rem]">{ha(view.plan.expect.final_ha)}</span>
                  <span className="t-narrow block text-[13px] leading-tight text-ink-soft">
                    ha burned, {view.plan.expect.contained && view.plan.expect.containment_min != null ? `contained after ${minutes(view.plan.expect.containment_min)}` : "not contained in 16 h"}
                  </span>
                </dd>
              </div>
              <div>
                <dt className="t-label text-[13px] text-ink-soft">Nobody acts</dt>
                <dd>
                  <span className="t-figure block text-[1.6rem] text-ink-soft">{ha(view.plan.expect.nobody_acts_ha)}</span>
                  <span className="t-narrow block text-[13px] leading-tight text-ink-soft">ha burned in 16 h</span>
                </dd>
              </div>
            </dl>

            <table className="w-full border-collapse text-sm">
              <caption className="t-label mb-1 text-left text-base">Who does what</caption>
              <thead>
                <tr className="border-b border-ink text-left">
                  <th scope="col" className="t-label py-1.5 pr-2 text-[13px] font-semibold">Unit</th>
                  <th scope="col" className="t-label py-1.5 pr-2 text-[13px] font-semibold">Task</th>
                  <th scope="col" className="t-label whitespace-nowrap py-1.5 text-right text-[13px] font-semibold">On task at</th>
                </tr>
              </thead>
              <tbody>
                {view.plan.roster.map((r) => {
                  const u = order.body.units.find((x) => x.uid === r.slot);
                  return (
                    <tr key={r.slot} className={`border-b border-rule align-top ${r.status === "withdrawn" ? "text-ink-soft" : ""}`}>
                      <th scope="row" className="py-1.5 pr-3 text-left font-semibold">
                        <span className="flex items-start gap-2">
                          <span className={`t-num mt-px inline-flex h-5 w-5 shrink-0 items-center justify-center bg-ink text-[11px] text-paper ${r.kind === "heli" ? "rotate-45" : "rounded-full"}`} aria-hidden>
                            <span className={r.kind === "heli" ? "-rotate-45" : ""}>{r.slot + 1}</span>
                          </span>
                          {r.name}
                        </span>
                      </th>
                      <td className="py-1.5 pr-2">
                        {r.status === "withdrawn" ? "Withdrawn" : u?.first_cell ? task(u) : away(r.status) ? "No task yet" : u ? task(u) : "Stand by"}
                        {u?.first_cell && <span className="t-num text-ink-soft">, {u.travel_km} km {SHORT[u.bearing ?? ""] ?? u.bearing}</span>}
                        {u?.first_cell && r.status !== "withdrawn" && <LeaveLine u={u} />}
                        {away(r.status) && <span className="block text-[13px] text-ink-soft">{r.status.replace(/^./, (c) => c.toUpperCase())}</span>}
                      </td>
                      <td className="t-num whitespace-nowrap py-1.5 text-right">{u?.first_cell ? minutes(u.start_min ?? 0) : ""}</td>
                    </tr>
                  );
                })}
              </tbody>
              {order.body.units.some((u) => leaveBy(u).text) && (
                <tfoot><tr><td colSpan={3} className="pt-1.5 text-[12px] leading-snug text-ink-soft">{LEAVE_NOTE}</td></tr></tfoot>
              )}
            </table>

            <div>
              <h3 className="t-label text-base">Briefing for the commander</h3>
              <p className="t-dispatch mt-1 text-ink">{order.body.text}</p>
              <div className="mt-3 flex flex-wrap gap-2 print:hidden">
                <Button type="button" variant="outline" className="h-9 gap-1.5 rounded-sm" onClick={() => { void navigator.clipboard.writeText(sheet).then(() => setCopied(true)); }}>
                  <Copy /> {copied ? "Copied" : "Copy the order"}
                </Button>
                <a className={link} href={fileUrl(`/api/incidents/${inc.id}/order.pdf`)} target="_blank" rel="noreferrer">
                  <Printer className="size-4" /> One page, PDF
                </a>
                <a className={link} href={fileUrl(`/api/incidents/${inc.id}/order.txt`)} target="_blank" rel="noreferrer">
                  <FileText className="size-4" /> Plain text
                </a>
              </div>
              <p className="mt-3 text-[13px] leading-snug text-ink-soft">The fire edge and the line to build, for a map tool or a phone:</p>
              <div className="mt-1.5 flex flex-wrap gap-2 print:hidden">
                <a className={link} href={fileUrl(`/api/incidents/${inc.id}/lines.kml`)} download>
                  <MapIcon className="size-4" /> KML
                </a>
                <a className={link} href={fileUrl(`/api/incidents/${inc.id}/lines.geojson`)} download>
                  <MapIcon className="size-4" /> GeoJSON
                </a>
              </div>
            </div>

            {!inc.closed && <PhoneOrders incident={inc.id} units={view.plan.roster} />}
          </section>
        )}

        {view && inc && !inc.closed && (
          <form className="mt-8 flex flex-col gap-3 border-t border-ink pt-5 print:hidden" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <h3 className="t-label text-base">Report from the field</h3>
            <Pick id="rep-kind" label="What is reported" options={KINDS} value={kind} onChange={(v) => { setKind(v as ReportKind); setLine([]); setCell(null); setError(null); }} />
            <div>
              <label htmlFor="rep-at" className="t-label mb-1 block text-[13px] text-ink-soft">Minutes after the first report</label>
              <input
                id="rep-at" type="number" min={inc.at_min} max={950} step={10} value={at}
                onChange={(e) => setAtMin(Math.max(0, Math.min(950, Number(e.target.value) || 0)))} className={`${field} t-num`}
              />
              <p className="mt-1 text-[12px] leading-snug text-ink-soft">By the clock it is now {minutes(elapsed)} after. The last entry was at {minutes(inc.at_min)}.</p>
            </div>
            {kind === "wind" && (
              <>
                <Dial label="Wind speed" value={speed} min={0} max={15} step={0.5} text={`${speed.toFixed(1)} m/s`} onChange={setSpeed} />
                <Pick id="rep-from" label="Wind from the" options={WIND_FROM} value={String(from)} onChange={(v) => setFrom(Number(v))} />
              </>
            )}
            {(kind === "unit_delayed" || kind === "unit_lost") && (
              present.length
                ? <Pick id="rep-unit" label="Which unit" options={present.map((u) => ({ id: String(u.slot), name: u.name }))} value={String(who)} onChange={(v) => setSlot(Number(v))} />
                : <p className="text-sm">No unit is left on this incident.</p>
            )}
            {kind === "unit_delayed" && <Dial label="Delayed by" value={delay} min={10} max={180} step={10} text={minutes(delay)} onChange={setDelay} />}
            {kind === "unit_joined" && (joining ? (
              <>
                <Pick id="rep-joining" label="Available unit" options={free.map((u) => ({ id: String(u.id), name: u.name }))} value={String(joining.id)} onChange={(v) => setJoinId(Number(v))} />
                <p className="text-[13px] leading-snug text-ink-soft">Travel starts from {joining.home_name} once called. The unit stays committed until this incident closes.</p>
              </>
            ) : <p className="text-sm">No unit on the roster is free.</p>)}
            {kind === "line_finished" && (
              <div className="text-[13px] leading-snug text-ink-soft">
                <p>Mark both ends on the map for a straight stretch, or mark one cell for 100 m.</p>
                {line.length > 0 && (
                  <Button type="button" variant="outline" className="mt-2" onClick={() => setLine([])}>
                    Clear {line.length * 100} m selection
                  </Button>
                )}
              </div>
            )}
            {kind === "fire_seen" && (
              <p className="text-[13px] leading-snug text-ink-soft">
                {cell ? `Marked ${metres(cell[0], 100)} from the north edge and ${metres(cell[1], 100)} from the west edge of the map. Click again to move it.` : "Click the map where the fire was seen."}
              </p>
            )}
            <div>
              <label htmlFor="rep-text" className="t-label mb-1 block text-[13px] text-ink-soft">{kind === "note" ? "The note" : "Who reported it, in a few words"}</label>
              <input id="rep-text" value={text} maxLength={500} onChange={(e) => setText(e.target.value)} className={field} />
            </div>
            <Button type="submit" disabled={busy || ((kind === "unit_delayed" || kind === "unit_lost") && !present.length)
              || (kind === "unit_joined" && !joining) || (kind === "line_finished" && !line.length)} className="h-10 rounded-sm text-[15px]">
              {busy ? "Re-making the plan" : kind === "note" ? "Add the note" : "Enter the report and re-plan"}
            </Button>

            <div className="mt-4 border-t border-rule pt-4">
              <Button
                type="button" variant="outline" disabled={busy} className="h-9 w-full rounded-sm"
                onClick={() => {
                  if (!closing) { setClosing(true); return; }
                  void act(() => closeIncident(inc.id, at, text.trim()));
                }}
              >
                {closing ? "Close it for good" : "Close the incident"}
              </Button>
              {closing && <p className="mt-1.5 text-[12px] leading-snug text-ink-soft">A closed incident takes no more entries and frees its units. The note above is kept as the closing remark.</p>}
            </div>
          </form>
        )}
      </aside>
    </div>
  );
}
