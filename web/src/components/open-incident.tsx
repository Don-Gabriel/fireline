"use client";

import { useEffect, useMemo, useState } from "react";
import { Notice } from "@/components/desk";
import { Button } from "@/components/ui/button";
import { getRoster, openIncident, type Roster, type RunRequest } from "@/lib/api";

type Props = {
  /** The fire as it was last planned on the desk. */
  request: RunRequest;
  /** Where the fire is, for sorting the roster by distance. */
  fire: { lat: number; lon: number };
  crews: number;
  helis: number;
  /** The form has changed since this plan was made, or a new plan is on its way. */
  stale: boolean;
  onOpened: (id: number) => void;
};

const km = (a: { lat: number; lon: number }, b: { lat: number; lon: number }) =>
  Math.hypot((a.lat - b.lat) * 110.6, (a.lon - b.lon) * 111.3 * Math.cos((a.lat * Math.PI) / 180));

/** From a plan to a record: commit named units to this fire and keep everything that follows. */
export function OpenIncident({ request, fire, crews, helis, stale, onOpened }: Props) {
  const [roster, setRoster] = useState<Roster | null>(null);
  const [picked, setPicked] = useState<Set<number> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let on = true;
    getRoster().then((r) => { if (on) setRoster(r); }).catch((e: Error) => { if (on) setError(e.message); });
    return () => { on = false; };
  }, []);

  const units = useMemo(
    () => (roster ? roster.units.map((u) => ({ ...u, km: km(fire, u) })).sort((a, b) => a.km - b.km) : []),
    [roster, fire],
  );
  // Until the officer chooses, the nearest free units: as many crews and helicopters as the desk planned with.
  const nearest = useMemo(() => {
    const free = units.filter((u) => u.incident_id === null);
    return new Set([...free.filter((u) => u.kind === "crew").slice(0, crews), ...free.filter((u) => u.kind === "heli").slice(0, helis)].map((u) => u.id));
  }, [units, crews, helis]);
  const chosen = picked ?? nearest;

  if (!roster) return error ? <Notice tone="danger" role="alert">{error}</Notice> : <p role="status" className="text-sm text-ink-soft">Reading the roster</p>;
  const going = units.filter((u) => chosen.has(u.id) && u.incident_id === null);

  return (
    <section aria-label="Open an incident" className="print:hidden">
      <h3 className="t-section">Open an incident</h3>
      <p className="mt-1 text-sm">
        Commit units from the roster. The plan is then kept on record as order 1, and re-made each time the field reports.
      </p>
      <fieldset className="mt-3">
        <legend className="t-label text-ink-soft">Units to commit, nearest first</legend>
        <ul className="mt-1 max-h-72 overflow-y-auto rounded-md bg-paper px-2">
          {units.map((u) => {
            const taken = u.incident_id !== null;
            return (
              <li key={u.id} className="border-t border-rule first:border-0">
                <label className={`flex min-h-10 items-center gap-2.5 py-1 text-sm pointer-coarse:min-h-11 ${taken ? "text-ink-soft" : "cursor-pointer"}`}>
                  <input
                    type="checkbox" className="size-[18px] shrink-0 accent-ink" disabled={taken} checked={!taken && chosen.has(u.id)}
                    onChange={(e) => {
                      const next = new Set(chosen);
                      if (e.target.checked) next.add(u.id); else next.delete(u.id);
                      setPicked(next);
                    }}
                  />
                  <span className="min-w-0 flex-1">{u.name}</span>
                  <span className="t-num shrink-0 text-[0.8125rem] text-ink-soft">
                    {taken ? `on incident ${u.incident_id}` : `${u.kind === "heli" ? "helicopter, " : ""}${u.km < 10 ? u.km.toFixed(1) : u.km.toFixed(0)} km`}
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      </fieldset>
      {roster.example && <p className="t-caption mt-2">This is an example roster, not the real stations. Change it under Incidents.</p>}
      {error && <Notice tone="danger" role="alert" className="mt-2">{error}</Notice>}
      {stale ? (
        <Notice className="mt-3">The place or the conditions have changed since this plan was made. Plan the response again before opening.</Notice>
      ) : (
        <p className="mt-3 text-sm">
          {going.length ? `Commits ${going.map((u) => u.name).join(", ")} until the incident is closed.` : "Choose at least one free unit."}
        </p>
      )}
      <Button
        type="button" size="lg" disabled={busy || stale || going.length === 0} className="mt-2 w-full"
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            const v = await openIncident(request, going.map((u) => u.id));
            onOpened(v.incident.id);
          } catch (e) {
            setError(e instanceof Error ? e.message : "The incident could not be opened.");
            setBusy(false);
          }
        }}
      >
        {busy ? "Opening…" : `Open the incident with ${going.length} ${going.length === 1 ? "unit" : "units"}`}
      </Button>
    </section>
  );
}
