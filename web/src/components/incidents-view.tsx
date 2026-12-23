"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Copy, FileText, Map as MapIcon, Printer } from "lucide-react";
import { cn } from "cn";
import { Blank, copyText, Fold, MapLegend, Notice, OutcomeRows, UnitMark, useMedia } from "@/components/desk";
import { FireMap } from "@/components/fire-map";
import { CopyByHand, headlineOf, focusOn, LEAVE_NOTE, LeaveLine, leaveBy, metres, minutes, Partial, SHORT, task } from "@/components/incident-view";
import { Dial, Pick } from "@/components/scenario-form";
import { Transport, TrendChart } from "@/components/timeline";
import { Button, buttonVariants } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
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
const link = cn(buttonVariants({ variant: "outline" }));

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
    <Fold className="mt-2 print:hidden" title="Optional AI summary">
      <p className="mb-2">Sends simulated totals and event types to Adaption. Uses account credits. Check the draft against the report.</p>
      {(["en", "ta"] as const).map(lang => (
        <Button key={lang} variant="outline" type="button" className="mr-2" disabled={busy} onClick={() => request(lang)}>
          {lang === "en" ? "Draft in English" : "Draft in Tamil"}
        </Button>
      ))}
      <p role="status" className="mt-2">{busy ? "Checking the draft…" : draft}</p>
    </Fold>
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
    <Fold className="border-t border-rule pt-1 print:hidden" title="On the crews’ phones">
      <p>
        One page per unit: its task, a map, when to be on task and when the fire is expected at its line. An open page says when a newer order is issued.
      </p>
      <label className="mt-2 flex min-h-9 cursor-pointer items-center gap-2.5 text-sm">
        <input type="checkbox" className="size-[18px] accent-ink" checked={tamil} onChange={(e) => setTamil(e.target.checked)} />
        Open the pages in Tamil
      </label>
      {lan && !lan.phones && (
        <Notice className="mt-1">
          Phones cannot reach this desk as it is running now. Start Fireline with <span className="t-num">--host 0.0.0.0</span> and put the phones on the same Wi-Fi or hotspot; the codes to scan then appear here. Until then the pages open on this computer.
        </Notice>
      )}
      {lan?.phones && (
        <p className="t-caption mt-1">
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
            <a className="quiet" href={fileUrl(page(u.slot))} target="_blank" rel="noreferrer">
              {u.name}
            </a>
          </li>
        ))}
      </ul>
    </Fold>
  );
}

/** The record: every open and closed incident, the plan re-made from what the field reports, and the roster. */
export function IncidentsView({ selected, onSelect, onPlan, active }: { selected: number | null; onPlan: () => void; onSelect: (id: number | null) => void; active: boolean }) {
  const wide = useMedia("(min-width: 1280px)");
  const [list, setList] = useState<IncidentSummary[] | null>(null);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [view, setView] = useState<Incident | null>(null);
  const [layers, setLayers] = useState<SiteLayers | null>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean | null>(null);
  const [closeUp, setCloseUp] = useState(true);
  const [entered, setEntered] = useState<string | null>(null);  // what the last entry did
  const [retiring, setRetiring] = useState<number | null>(null);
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
    setCopied(null);
    setEntered(null);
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
  const ordered = order && { step: order.body.step, cells: order.body.units.flatMap((u) => u.jobs.filter((j) => j[2] === "line").map((j): Cell => [j[0], j[1]])) };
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

  const sheetView = useMemo(() => (closeUp && view && layers ? focusOn(view.plan, layers) : null), [closeUp, view, layers]);

  const markLine = (point: Cell) => {
    setPlaying(false);
    setLine((old) => old.length === 1 ? stretch(old[0], point) : [point]);
  };

  const act = useCallback(async (work: () => Promise<Incident>) => {
    setBusy(true);
    setError(null);
    try {
      const before = view?.incident.orders.length ?? 0;
      const v = await work();
      show(v);
      const n = v.incident.orders.length;
      setEntered(v.incident.closed ? "The incident is closed. Its units are free." : n > before ? `Entered. Order ${n} is now in force.` : "Added to the record. The order has not changed.");
      refresh(await Promise.all([getIncidents(), getRoster()]));
    } catch (e) {
      setError(e instanceof Error ? e.message : "That could not be entered.");
    } finally {
      setBusy(false);
    }
  }, [show, refresh, view]);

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

  const headline = order ? headlineOf(order.body, view!.plan.scenario.cell_m) : "";
  const sheet = order
    ? [`${inc!.name}. Order ${inc!.orders.length}, ${minutes(order.at_min)} after the first report.`, headline + ".",
       ...order.body.units.map((u) => `${u.name}: ${task(u)}${u.first_cell ? `, ${u.travel_km} km ${u.bearing}, on task at ${minutes(u.start_min ?? 0)}` : ""}${leaveBy(u).text ? `, ${leaveBy(u).text}` : ""}.`),
       "", order.body.text].join("\n")
    : "";

  const units = roster?.units ?? [];
  const freeCount = units.filter((u) => u.incident_id === null).length;
  const reading = selected !== null && inc?.id !== selected;
  const expect = view?.plan.expect;

  return (
    <div className="work">
      <div className="work-head">
        {inc ? (
          <>
            <h2 className="t-title">{inc.name}</h2>
            <dl className="facts">
              <div><dt>Incident</dt><dd>{inc.id}, {inc.closed ? "closed" : "open"}</dd></div>
              <div><dt>Opened</dt><dd>{whenText(inc.opened_at, todayText())}</dd></div>
              <div><dt>{inc.closed ? "Closed after" : "Last entry"}</dt><dd>{inc.closed ? "" : "+"}{minutes(inc.closed ? inc.closed_at_min ?? 0 : inc.at_min)}</dd></div>
            </dl>
          </>
        ) : <h2 className="t-title">Incidents</h2>}
        {error && <Notice tone="danger" role="alert" className="mt-2">{error}</Notice>}
      </div>

      <aside aria-label="Incidents and roster" className="work-rail rail print:hidden">
        <Fold key={wide ? "wide" : "narrow"} open={wide || !inc} title={`All incidents${list ? ` (${list.length})` : ""}`}>
          {list && list.length === 0 && (
            <p>None yet. Plan a fire under “Plan an incident”, then open it there.</p>
          )}
          <ul className="flex flex-col gap-1">
            {(list ?? []).map((i) => (
              <li key={i.id}>
                <button
                  type="button" onClick={() => onSelect(i.id)} aria-current={selected === i.id ? "true" : undefined}
                  className={`block w-full rounded-md px-2.5 py-2 text-left transition-colors duration-150 ${selected === i.id ? "bg-paper shadow-[inset_3px_0_0_var(--ink)]" : "hover:bg-paper/60"}`}
                >
                  <span className="block font-semibold">{i.name}</span>
                  <span className="t-caption block">
                    {i.closed ? "Closed" : "Open"}, {whenText(i.opened_at, todayText())}. {i.orders} {i.orders === 1 ? "order" : "orders"}, {i.units} {i.units === 1 ? "unit" : "units"}.
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Fold>

        <Fold key={wide ? "roster-wide" : "roster-narrow"} open={wide} className="border-t border-[#bccad5] pt-1" title={`Roster, ${freeCount} of ${units.length} free`}>
          {roster?.example && <p className="t-caption mb-1">An example roster. Remove these and add your own units.</p>}
          <ul>
            {units.map((u) => (
              <li key={u.id} className="border-b border-[#c6d2dc] py-1.5">
                <div className="flex items-center gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{u.name}</span>
                    <span className="t-caption block">
                      {u.kind === "heli" ? "Helicopter" : "Crew"}, {u.home_name}. {u.incident_id === null ? "Free" : `On incident ${u.incident_id}`}
                    </span>
                  </span>
                  {u.incident_id === null && retiring !== u.id && (
                    <button type="button" aria-label={`Remove ${u.name} from the roster`} disabled={busy} className="quiet shrink-0 max-[639px]:min-h-11!" onClick={() => setRetiring(u.id)}>
                      Remove
                    </button>
                  )}
                </div>
                {retiring === u.id && (
                  <div role="alert" className="mt-1 rounded-md bg-paper p-2.5">
                    <p>Take {u.name} off the roster? It can no longer be sent to a fire. Past incidents keep its name.</p>
                    <div className="mt-2 flex gap-2">
                      <Button type="button" variant="destructive" autoFocus onClick={() => {
                        retireUnit(u.id).then((r) => { setRoster(r); setRetiring(null); }).catch((e: Error) => setError(e.message));
                      }}>Remove the unit</Button>
                      <Button type="button" variant="ghost" onClick={() => setRetiring(null)}>Keep it</Button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <Fold title="Add a unit">
            <form
              className="flex flex-col gap-2.5"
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
              <label className="t-label text-ink-soft">Name
                <input aria-label="Name of the unit" value={unit.name} onChange={(e) => setUnit({ ...unit, name: e.target.value })} className="field mt-1" />
              </label>
              <Pick id="unit-kind" label="Kind" options={[{ id: "crew", name: "Ground crew" }, { id: "heli", name: "Helicopter" }]} value={unit.kind} onChange={(v) => setUnit({ ...unit, kind: v as "crew" | "heli" })} />
              <div className="flex gap-2">
                <label className="t-label min-w-0 text-ink-soft">Latitude, ° N
                  <input aria-label="Latitude of its base" inputMode="decimal" placeholder="11.41" value={unit.lat} onChange={(e) => setUnit({ ...unit, lat: e.target.value })} className="field mt-1" />
                </label>
                <label className="t-label min-w-0 text-ink-soft">Longitude, ° E
                  <input aria-label="Longitude of its base" inputMode="decimal" placeholder="76.70" value={unit.lon} onChange={(e) => setUnit({ ...unit, lon: e.target.value })} className="field mt-1" />
                </label>
              </div>
              <Button type="submit" variant="outline">Add to the roster</Button>
            </form>
          </Fold>
          {roster && <p className="t-caption mt-1">{roster.assumptions}</p>}
        </Fold>
      </aside>

      <div className="work-center" data-empty={!view}>
        {!view || !layers || !inc ? (
          <Blank busy={!error && (list === null || reading)} title={list && list.length === 0 ? "No incident on record" : list && selected === null ? "Choose an incident" : error ? "The record could not be read" : "Reading the record"}>
            {list && list.length === 0 && <p>Plan a fire, choose the units and open the incident. Its orders and field reports are then kept here.</p>}
            {list && list.length === 0 && <Button type="button" className="mt-4" onClick={onPlan}>Plan an incident</Button>}
          </Blank>
        ) : (
          <div className={`work-map ${busy || reading ? "opacity-60" : ""}`}>
            <FireMap
              collar
              layers={layers} scenario={view.plan.scenario} run={preview ?? view.plan.runs[2]} step={step} view={sheetView}
              marks={{ unitLabels: true, pending: kind === "fire_seen" ? cell : line.at(-1), ordered: inc.closed ? null : ordered }}
              onPick={inc.closed || busy ? undefined : kind === "fire_seen" ? setCell : kind === "line_finished" ? markLine : undefined}
              hint={kind === "fire_seen" ? "Click where the fire was seen." : kind === "line_finished" ? "Click both ends of the finished line." : `As reported, order ${inc.orders.length}.`}
              label={`Map of ${inc.name} ${minutes(step * view.plan.scenario.dt_min)} after the first report.`}
            />
            {preview && <p role="status" className="mt-1 text-sm font-semibold">Draft line, {line.length * 100} m. {line.length === 1 ? "Mark the other end or submit one cell." : "Mark again to start over."}</p>}
            <div className="mt-1.5">
              <Transport scenario={view.plan.scenario} step={step} maxStep={maxStep} playing={playing} onStep={setStep} onPlay={setPlaying} />
            </div>
            <div className="mt-2 flex items-start gap-4">
              <div className="min-w-0 flex-1"><MapLegend core /></div>
              <label className="flex min-h-8 shrink-0 cursor-pointer items-center gap-2 text-sm font-medium print:hidden">Close-up<Switch checked={closeUp} onCheckedChange={setCloseUp} /></label>
            </div>
          </div>
        )}
      </div>

      <div className="work-order min-w-0">
        {view && inc && order && expect && (
          <section aria-label="The order in force" data-state={inc.closed ? "past" : "force"} className={`order ${busy || reading ? "opacity-60" : ""}`}>
            <div className="order-edge" />
            <div className="order-body flex flex-col gap-5">
              <div>
                <p className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
                  <strong>{inc.closed ? `Order ${inc.orders.length}, the last before closing` : `Order ${inc.orders.length} in force`}</strong>
                  <span className="t-num text-ink-soft">Issued at +{minutes(order.at_min)}</span>
                </p>
                <h2 className="t-order mt-1">{headline}</h2>
                {!order.body.feasible && <Partial />}
              </div>

              {!order.changes.first && (
                <div key={inc.orders.length} className={`-mx-2 rounded-md bg-plan-tint px-3 py-2.5 text-sm ${entered ? "fresh" : ""}`}>
                  <h3 className="font-semibold">What changed from order {inc.orders.length - 1}</h3>
                  <ul className="mt-0.5 list-disc pl-4">
                    {order.changes.lines.map((l) => <li key={l} className="py-0.5">{l}</li>)}
                  </ul>
                </div>
              )}

              <div>
                <div className="mb-2 flex flex-wrap items-end gap-x-3 gap-y-1">
                  <p className="t-figure text-[2.25rem]">{ha(expect.final_ha)} <span className="text-xl">ha</span></p>
                  <p className="pb-0.5 text-sm leading-[1.125rem]">
                    projected to burn with this order<br />
                    <strong className={expect.contained ? "text-ok" : "text-danger"}>{expect.contained && expect.containment_min != null ? `Contained in simulation after ${minutes(expect.containment_min)}` : "Not contained in 16 h"}</strong>
                  </p>
                </div>
                <OutcomeRows caption="Projected area burned" rows={[
                  { key: "mincut", label: "This order", area: expect.final_ha, state: expect.contained && expect.containment_min != null ? `Contained after ${minutes(expect.containment_min)}` : "Not contained in 16 h" },
                  { key: "none", label: "Nobody acts", area: expect.nobody_acts_ha, state: "Burned in 16 h" },
                ]} />
              </div>

              <table className="rows">
                <caption className="t-section">Who does what</caption>
                <thead>
                  <tr><th scope="col">Unit and task</th><th scope="col" className="num">Distance</th><th scope="col" className="num">Starts at</th></tr>
                </thead>
                <tbody>
                  {view.plan.roster.map((r) => {
                    const u = order.body.units.find((x) => x.uid === r.slot);
                    const gone = r.status === "withdrawn";
                    return (
                      <tr key={r.slot} className={gone ? "text-ink-soft" : ""}>
                        <th scope="row" className="font-normal">
                          <span className="flex gap-2">
                            <UnitMark n={r.slot + 1} air={r.kind === "heli"} off={gone || !u?.first_cell} />
                            <span className="min-w-0 pt-0.5">
                              <strong className="block font-semibold">{r.name}</strong>
                              {gone ? "Withdrawn" : u?.first_cell ? task(u) : away(r.status) ? "No task yet" : u ? task(u) : "Stand by"}
                              {u?.first_cell && !gone && <LeaveLine u={u} />}
                              {away(r.status) && <span className="t-caption block">{r.status.replace(/^./, (c) => c.toUpperCase())}</span>}
                            </span>
                          </span>
                        </th>
                        <td className="num whitespace-nowrap">{u?.first_cell && !gone ? `${u.travel_km} km ${SHORT[u.bearing ?? ""] ?? u.bearing}` : ""}</td>
                        <td className="num whitespace-nowrap">{u?.first_cell && !gone ? minutes(u.start_min ?? 0) : ""}</td>
                      </tr>
                    );
                  })}
                </tbody>
                {order.body.units.some((u) => leaveBy(u).text) && (
                  <tfoot><tr><td colSpan={3} className="t-caption">{LEAVE_NOTE}</td></tr></tfoot>
                )}
              </table>

              <div>
                <h3 className="t-section">Briefing for the commander</h3>
                <p className="t-dispatch mt-1">{order.body.text}</p>
                <div className="mt-3 flex flex-wrap gap-2 print:hidden">
                  <Button type="button" variant="outline" onClick={() => { void copyText(sheet).then(setCopied); }}>
                    <Copy aria-hidden /> {copied ? "Copied" : "Copy the order"}
                  </Button>
                  <a className={link} href={fileUrl(`/api/incidents/${inc.id}/order.pdf`)} target="_blank" rel="noreferrer">
                    <Printer aria-hidden /> One page, PDF
                  </a>
                  <a className={link} href={fileUrl(`/api/incidents/${inc.id}/order.txt`)} target="_blank" rel="noreferrer">
                    <FileText aria-hidden /> Plain text
                  </a>
                </div>
                {copied === false && <CopyByHand text={sheet} />}
              </div>

              <div className="print:hidden">
                {!inc.closed && <PhoneOrders incident={inc.id} units={view.plan.roster} />}
                <Fold className="border-t border-rule pt-1" title="Fire edge and line for a map tool">
                  <p className="mb-2">The fire edge and the line to build, to open in a map tool or on a phone.</p>
                  <div className="flex flex-wrap gap-2">
                    <a className={link} href={fileUrl(`/api/incidents/${inc.id}/lines.kml`)} download><MapIcon aria-hidden /> KML</a>
                    <a className={link} href={fileUrl(`/api/incidents/${inc.id}/lines.geojson`)} download><MapIcon aria-hidden /> GeoJSON</a>
                  </div>
                </Fold>
              </div>
            </div>
          </section>
        )}
      </div>

      {view && inc && (
        <div className="work-more flex min-w-0 flex-col gap-7 pt-3">
          {entered && <Notice tone="ok" role="status" className="-mb-3 print:hidden">{entered}</Notice>}
          {!inc.closed && (
            <form aria-label="Report from the field" className="rail grid items-start gap-x-6 gap-y-3 sm:grid-cols-2 print:hidden" onSubmit={(e) => { e.preventDefault(); send(); }}>
              <h3 className="t-section sm:col-span-2">Report from the field</h3>
              <Pick id="rep-kind" label="What is reported" options={KINDS} value={kind} onChange={(v) => { setKind(v as ReportKind); setLine([]); setCell(null); setError(null); }} />
              <div>
                <label htmlFor="rep-at" className="t-label mb-1 block text-ink-soft">Minutes after the first report</label>
                <input
                  id="rep-at" type="number" min={inc.at_min} max={950} step={10} value={at} aria-describedby="rep-at-note"
                  onChange={(e) => setAtMin(Math.max(0, Math.min(950, Number(e.target.value) || 0)))} className="field"
                />
                <p id="rep-at-note" className="t-caption mt-1">By the clock it is now +{minutes(elapsed)}. The last entry was at +{minutes(inc.at_min)}.</p>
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
                <div className="sm:col-span-2">
                  <Pick id="rep-joining" label="Available unit" options={free.map((u) => ({ id: String(u.id), name: u.name }))} value={String(joining.id)} onChange={(v) => setJoinId(Number(v))} />
                  <p className="t-caption mt-1">Travel starts from {joining.home_name} once called. The unit stays committed until this incident closes.</p>
                </div>
              ) : <p className="text-sm sm:col-span-2">No unit on the roster is free.</p>)}
              {kind === "line_finished" && (
                <div className="text-sm sm:col-span-2">
                  <p>Mark both ends on the map for a straight stretch, or mark one cell for 100 m.</p>
                  {line.length > 0 && (
                    <Button type="button" variant="outline" className="mt-2" onClick={() => setLine([])}>
                      Clear {line.length * 100} m selection
                    </Button>
                  )}
                </div>
              )}
              {kind === "fire_seen" && (
                <p className="text-sm sm:col-span-2">
                  {cell ? `Marked ${metres(cell[0], 100)} from the north edge and ${metres(cell[1], 100)} from the west edge of the map. Click again to move it.` : "Click the map where the fire was seen."}
                </p>
              )}
              <div className="sm:col-span-2">
                <label htmlFor="rep-text" className="t-label mb-1 block text-ink-soft">{kind === "note" ? "The note" : "Who reported it, in a few words"}</label>
                <input id="rep-text" value={text} maxLength={500} onChange={(e) => setText(e.target.value)} className="field" />
              </div>
              <div className="flex flex-wrap items-start gap-2 sm:col-span-2">
                <Button type="submit" size="lg" disabled={busy || ((kind === "unit_delayed" || kind === "unit_lost") && !present.length)
                  || (kind === "unit_joined" && !joining) || (kind === "line_finished" && !line.length)} className="grow">
                  {busy ? "Re-making the plan…" : kind === "note" ? "Add the note" : "Enter the report and re-plan"}
                </Button>
                {!closing && <Button type="button" size="lg" variant="ghost" disabled={busy} onClick={() => setClosing(true)}>Close the incident</Button>}
              </div>
              {closing && (
                <div role="alert" className="rounded-md bg-paper p-3 text-sm sm:col-span-2">
                  <p><strong>Close {inc.name}?</strong> A closed incident takes no more entries and frees its {present.length} {present.length === 1 ? "unit" : "units"}. This cannot be undone. The text above is kept as the closing remark.</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button type="button" variant="destructive" autoFocus disabled={busy} onClick={() => { void act(() => closeIncident(inc.id, at, text.trim())); }}>Close it for good</Button>
                    <Button type="button" variant="ghost" onClick={() => setClosing(false)}>Keep it open</Button>
                  </div>
                </div>
              )}
            </form>
          )}

          <section aria-label="The record" className="min-w-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="t-section">The record</h3>
              <a className={`${link} print:hidden`} href={fileUrl(`/api/incidents/${inc.id}/report`)} target="_blank" rel="noreferrer">
                <FileText aria-hidden /> {inc.closed ? "After-action report" : "Report so far"}
              </a>
            </div>
            <ol className="mt-2 border-t border-edge">
              {inc.events.map((e) => {
                const issued = inc.orders.findIndex((o) => o.event_id === e.id);
                const o = issued >= 0 ? inc.orders[issued] : null;
                return (
                  <li key={e.id} className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-3 border-b border-rule py-2 text-sm">
                    <span className="t-num text-ink-soft">+{minutes(e.at_min)}</span>
                    <div>
                      <p>{said(e, names, openingCount)}</p>
                      {o && (
                        <div>
                          <button type="button" className="quiet min-h-8! print:no-underline" title="Show this moment on the map" onClick={() => setStep(Math.min(o.body.step, maxStep))}>
                            Order {issued + 1} issued
                          </button>
                          {!o.changes.first && (
                            <ul className="list-disc pl-4 text-ink-soft">
                              {o.changes.lines.map((l) => <li key={l}>{l}</li>)}
                            </ul>
                          )}
                        </div>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
            <p className="t-caption mt-2">Entries are only ever added. Nothing on record can be changed or removed.</p>
            {inc.closed && <ReportDraft key={inc.id} id={inc.id} />}
          </section>

          <div className="print:hidden"><TrendChart result={view.plan} step={step} maxStep={maxStep} showNone onStep={setStep} onPlay={setPlaying} /></div>
        </div>
      )}
    </div>
  );
}
