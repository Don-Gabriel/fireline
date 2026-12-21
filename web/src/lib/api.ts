// Types and calls for the local Python API (fireline/server.py).

export type Option = { id: string; name: string };

export type Meta = {
  sites: { id: string; name: string; lat: number; lon: number; cover: Record<string, number> }[];
  conditions: Option[];
  stations: Option[];
  ignitions: Option[];
  strategies: Option[];
  cover_names: string[];
  risk_map: boolean;
  dryness: Option[];
  copilot: boolean;
  copilot_model: string;
  /** The whole region is stored, so a fire can be marked anywhere in it. */
  district: boolean;
  defaults: RunRequest;
};

export type RunRequest = {
  site: string;
  condition: string;
  seed: number;
  crews: number;
  helis: number;
  ignition: string;
  station: string;
  wind_shift_hour: number;
  wind_shift_deg: number;
  lose_crew_hour: number;
  second_fire_hour: number;
  second_fire_cell: [number, number] | null;
  /** A reported incident: where the fire is, and the weather as observed (null = use the recorded day). */
  ignition_cell: [number, number] | null;
  wind_speed: number | null;
  wind_from: number | null;
  dryness: string;
  dispatch_min: number;
  /** Anywhere in the region: with both set, the sheet is cut around this point and `site` is not used. */
  lat: number | null;
  lon: number | null;
  /** Today's forecast from this hour ("2026-12-20T14:00", local time), in place of a typed wind or a recorded day. */
  forecast_start: string | null;
};

export type LiveHour = {
  time: string;
  wind_speed: number;
  wind_from: number;
  gust: number;
  temperature: number;
  humidity: number;
  rain_mm: number;
  fuel_moisture: number;
};

/** What is known about today's weather: is a forecast stored, how old is it, and what it says for this hour. */
export type Live = {
  have: boolean;
  source: string;
  fetched_at: string | null;
  age_min: number | null;
  stale: boolean;
  /** The stored forecast covers the present hour. */
  usable: boolean;
  covers_from: string | null;
  covers_until: string | null;
  points: number;
  detections: { have: boolean; text: string };
  at: { hour: string; point: { lat: number; lon: number; km: number }; now: LiveHour & { rain_24h_mm: number }; next: LiveHour[] } | null;
  /** Present after a refresh was tried. */
  refreshed?: boolean;
  reason?: string | null;
};

export type SiteLayers = {
  site: string;
  name: string;
  rows: number;
  cols: number;
  elevation: number[];
  cover: number[];
  density: number[];
  built: number[];
  burnable: number[];
  water: number[];
  stations: Record<string, [number, number]>;
  risk_per_1000_days?: number[];
  recorded_fires?: [number, number, string][];
  /** Sheets cut from the region store also carry roads (0 none, 1 track, 2 minor, 3 main) and named places. */
  road?: number[];
  places?: { name: string; kind: string; row: number; col: number }[];
  r0?: number;
  c0?: number;
  weather_site?: string;
};

/** The whole region at 500 m, for the map a fire is first marked on. */
export type District = {
  rows: number;
  cols: number;
  cell_km: number;
  /** Side of a working sheet, in overview cells. */
  sheet_cells: number;
  bounds: { lat_min: number; lat_max: number; lon_min: number; lon_max: number };
  corners: Record<"nw" | "ne" | "sw" | "se", [number, number]>;
  elevation: number[];
  cover: number[];
  built: number[];
  main_road: number[];
  towns: { name: string; row: number; col: number }[];
  sites: Record<string, { name: string; row: number; col: number; size: number }>;
  places: number;
};

export type Metrics = {
  burned_ha: number;
  final_ha: number;
  value_lost: number;
  contained: boolean;
  containment_min: number | null;
  failed_attacks: number;
  travel_km: number;
  actions: number;
  line_cells: number;
  extinguished_cells: number;
  burnovers: number;
  retreats: number;
  spot_fires: number;
  steps_run: number;
};

export type Run = {
  key: "none" | "nearest" | "mincut";
  name: string;
  burn_step: number[];
  out_step: number[];
  line_step: number[];
  plan_step: number[];
  burned_ha: number[];
  at_risk_ha: number[];
  track: number[][][]; // [step][unit] = [uid, row, col, load, cooldown]
  unit_kinds: Record<string, "crew" | "heli">;
  metrics: Metrics;
  contained_step: number | null;
  briefings: Record<string, { text: string; prompt: string; unsupported_numbers: string[] }>;
  order: Order | null;
  run_seconds: number;
  plan_ms_mean: number | null;
  plan_ms_max: number | null;
  replans: number;
};

export type OrderUnit = {
  uid: number;
  name: string;
  kind: "crew" | "heli";
  jobs: [number, number, "line" | "attack"][];
  first_cell?: [number, number];
  travel_km?: number;
  start_min?: number;
  bearing?: string;
  /** Pull-back time of a ground unit, minutes after the fire started: given when the fire, with the order carried out,
   *  is still expected across the way the unit came in ("way"); it is 10 minutes before the last moment the unit could
   *  get through. Null when that way is expected to stay open ("clear"). Absent on orders made before this existed. */
  leave_min?: number | null;
  leave_why?: "way" | "crossed" | "clear";
  /** When the fire is first across the way in, ahead of the unit. Absent when it is not. */
  cross_min?: number;
  /** Minutes to get from the line back to where the unit set out. */
  back_min?: number;
  /** The way in, which is also the way out: row, column, minutes needed to get back to that cell from the line. */
  way?: [number, number, number][];
};

/** The first plan as an order sheet (minimum-cut response only). */
export type Order = {
  step: number;
  minute: number;
  line_cells: number;
  attack_cells: number;
  standoff_min: number | null;
  feasible: boolean;
  units: OrderUnit[];
  prompt: string;
  text: string;
  unsupported_numbers: string[];
};

export type Forecast = {
  members: number;
  hours: number[];
  burn_chance_pct: number[][];
  settlement: { reached_in_members: number; earliest_min: number | null; median_min: number | null; chance_within_pct: number[] } | null;
};

export type CopilotAnswer = {
  ok: boolean;
  text?: string;
  reason?: string;
  model?: string;
  language?: string;
  seconds?: number;
  credits?: number;
  unsupported_numbers?: string[];
};

export type Note = { step: number; kind: "wind" | "unit" | "fire" | "note"; text: string; cell?: [number, number] };

export type Scenario = {
  name: string;
  site: string;
  site_name: string;
  condition: string;
  condition_text: string;
  weather_start: string;
  steps: number;
  dt_min: number;
  cell_m: number;
  cell_ha: number;
  dispatch_delay: number;
  ignition: [number, number];
  station: [number, number] | null;
  notes: Note[];
  residence_steps: number;
  crews: number;
  helis: number;
  wind_speed: number[];
  wind_from: number[];
  moisture_shift: number[];
  observed_weather: boolean;
  weather_source: "forecast" | "observed" | "recorded";
  /** For a run on today's forecast: the hour it starts, when it was fetched, and what it says for that hour. */
  forecast: {
    start: string; fetched_at: string; source: string; point_km: number; now: LiveHour & { rain_24h_mm: number };
    dryness_text: string; rain_in_run_mm: number;
  } | null;
  dryness_text: string | null;
  reported_cell: [number, number] | null;
  /** For a fire marked on the region map: where it is in words, and whose weather record is used. */
  place_text: string | null;
  weather_site_name: string;
  weather_km: number;
  lat: number | null;
  lon: number | null;
};

export type RunResult = { scenario: Scenario; forecast: Forecast; runs: Run[] };

// ---- the record: roster, incidents, field reports, orders ----
export type RosterUnit = {
  id: number; name: string; kind: "crew" | "heli"; home_name: string; lat: number; lon: number;
  /** Shipped as an example, not a real unit. */
  example: boolean;
  /** The open incident this unit is committed to; null when it is free. */
  incident_id: number | null;
};
export type Roster = { units: RosterUnit[]; example: boolean; assumptions: string };
export type Expect = { final_ha: number; contained: boolean; containment_min: number | null; nobody_acts_ha: number };
export type IncidentSummary = {
  id: number; name: string; opened_at: string; closed: boolean; at_min: number; units: number; updates: number; orders: number;
  expect: Expect | null;
};
export type ReportKind = "wind" | "unit_delayed" | "unit_lost" | "unit_joined" | "line_finished" | "fire_seen" | "note";
type ReportFields = {
  text?: string; slot?: number; minutes?: number; speed?: number; cell?: [number, number];
  unit_id?: number; cells?: [number, number][];
};
export type IncidentEvent = {
  id: number; at_min: number; kind: ReportKind | "opened" | "closed"; entered_at: string;
  payload: ReportFields & { from?: number };
};
export type IssuedOrder = {
  id: number; event_id: number; at_min: number; issued_at: string;
  body: Order & { expect: Expect };
  /** What an officer needs to hear when the order is re-made. Empty for the first order. */
  changes: { lines: string[]; first: boolean };
};
export type IncidentUnit = {
  slot: number; unit_id: number; name: string; kind: "crew" | "heli"; home_name: string;
  cell: [number, number] | null; status: string; free_at_min: number | null;
};
export type Incident = {
  incident: {
    id: number; name: string; opened_at: string; closed: boolean; closed_at_min: number | null; at_min: number;
    events: IncidentEvent[]; orders: IssuedOrder[];
  };
  request: RunRequest;
  plan: RunResult & { roster: IncidentUnit[]; now_step: number; expect: Expect };
};
export type Report = ReportFields & { kind: ReportKind; at_min: number; wind_from?: number };

export type BulletinDay = {
  date: string;
  in_season: boolean;
  history_days: number;
  history_until: number;
  percentiles: number[];
  blocks: { row: number; col: number; lat: number; lon: number; place: string; reasons: string[] }[];
};
export type Bulletin = {
  mode: "forecast" | "replay";
  fetched_at: string | null;
  stale: boolean;
  points: number;
  rows: number;
  cols: number;
  days: BulletinDay[];
};

export type Region = {
  rows: number;
  cols: number;
  cell_km: number;
  sensors: string[];
  risk_per_1000_days: number[];
  elevation: number[];
  fire_days: number[];
  sites: Record<string, { name: string; row: number; col: number; size: number }>;
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Evidence = any;

// Served by the Python server, the page and the API share an origin. Under `next dev` (port 3000)
// the API is the Python server on port 8000.
function base(): string {
  if (typeof window === "undefined") return "";
  return window.location.port === "3000" ? "http://127.0.0.1:8000" : "";
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(base() + path, init);
  } catch {
    throw new Error("The simulator is not answering. Start it with: python -m uvicorn fireline.server:app --port 8000");
  }
  if (!res.ok) {
    const detail = await res.json().then((j) => j.detail as string).catch(() => "");
    throw new Error(typeof detail === "string" && detail ? detail : `The simulator returned an error (${res.status}).`);
  }
  return res.json() as Promise<T>;
}

export const getMeta = () => call<Meta>("/api/meta");
export const getSite = (site: string) => call<SiteLayers>(`/api/site/${site}`);
export const getRegion = () => call<Region>("/api/region");
export const getBulletin = (signal: AbortSignal) => call<Bulletin>("/api/bulletin", { signal, cache: "no-store" });
export const getDistrict = () => call<District>("/api/district");
export const getSheet = (lat: number, lon: number) => call<SiteLayers>(`/api/sheet?lat=${lat}&lon=${lon}`);
export const getEvidence = () => call<Evidence>("/api/evidence");
/** "at 03:47", "yesterday at 18:47" or "on 17.12. at 09:10": a stored time ("2026-12-20T03:47:26") seen from the day `today` falls on. */
export function whenText(iso: string, today: string): string {
  const day = (s: string) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / 86_400_000;
  const back = day(today) - day(iso);
  const hm = iso.slice(11, 16);
  return back === 0 ? `at ${hm}` : back === 1 ? `yesterday at ${hm}` : `on ${iso.slice(8, 10)}.${iso.slice(5, 7)}. at ${hm}`;
}
/** Today on this machine's clock, as "2026-12-20". */
export function todayText(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const at = (lat?: number | null, lon?: number | null) => (lat != null && lon != null ? `?lat=${lat}&lon=${lon}` : "");
/** Reads what is stored. Never goes online. */
export const getLive = (lat?: number | null, lon?: number | null) => call<Live>(`/api/live${at(lat, lon)}`);
/** Asks the server to fetch a new forecast. On failure the stored copy stays and `reason` says why. */
export const refreshLive = (lat?: number | null, lon?: number | null) => call<Live>(`/api/live/refresh${at(lat, lon)}`, { method: "POST" });
export const postRun = (q: RunRequest) =>
  call<RunResult>("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(q) });

export type Lan = { address: string | null; phones: boolean };
/** Whether phones on the same network can open order pages from this desk as it is running now. */
export const getLan = () => call<Lan>("/api/lan");
/** The address of a file the server makes (an order as PDF, the lines for a map tool, the report). */
export const fileUrl = (path: string) => base() + path;
const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const getRoster = () => call<Roster>("/api/roster");
export const addUnit = (u: { name: string; kind: "crew" | "heli"; lat: number; lon: number }) => call<Roster>("/api/roster", json(u));
export const retireUnit = (id: number) => call<Roster>(`/api/roster/${id}/retire`, { method: "POST" });
export const getIncidents = () => call<{ incidents: IncidentSummary[] }>("/api/incidents").then((r) => r.incidents);
export const getIncident = (id: number) => call<Incident>(`/api/incidents/${id}`);
export const openIncident = (request: RunRequest, unit_ids: number[], name = "") => call<Incident>("/api/incidents", json({ request, unit_ids, name }));
export const postReport = (id: number, r: Report) => call<Incident>(`/api/incidents/${id}/reports`, json(r));
export const closeIncident = (id: number, at_min: number, text: string) => call<Incident>(`/api/incidents/${id}/close`, json({ at_min, text }));

export const postCopilot = (prompt: string, language: "en" | "ta") =>
  call<CopilotAnswer>("/api/copilot", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt, language }) });

export const STRATEGY_COLOUR: Record<Run["key"], string> = {
  none: "var(--s-none)",
  nearest: "var(--s-nearest)",
  mincut: "var(--s-mincut)",
};

export function clock(step: number, dtMin: number): string {
  const m = Math.round(step * dtMin);
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

export function compass(deg: number): string {
  const names = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
  return names[Math.round((((deg % 360) + 360) % 360) / 45) % 8];
}

export function ha(v: number): string {
  return v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(0) : v.toFixed(1);
}
