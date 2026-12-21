"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { RefreshCw } from "lucide-react";
import { BulletinView } from "@/components/bulletin-view";
import { BlackoutView } from "@/components/blackout-view";
import { EvidenceView } from "@/components/evidence-view";
import { IncidentView } from "@/components/incident-view";
import { IncidentsView } from "@/components/incidents-view";
import { RegionView } from "@/components/region-view";
import { ResponseView } from "@/components/response-view";
import { Button } from "@/components/ui/button";
import { getLive, getMeta, refreshLive, todayText, whenText, type Live, type Meta, type RunRequest } from "@/lib/api";

const TrialView = dynamic(() => import("@/components/trial-view").then((m) => m.TrialView), {
  loading: () => <p role="status">Opening the live trial…</p>,
});

const age = (min: number) => (min < 1 ? "just now" : min < 60 ? `${min} min ago` : min < 48 * 60 ? `${Math.round(min / 60)} h ago` : `${Math.round(min / 1440)} days ago`);

/** One line, on every screen: how old the weather is, whether fire detections are connected, and a way to fetch again. */
function LiveStatus({ live, busy, onRefresh }: { live: Live | null; busy: boolean; onRefresh: () => void }) {
  if (!live) return null;
  const fresh = live.have && live.usable && !live.stale;
  const failed = live.refreshed === false && live.reason ? live.reason.replace(/\.$/, "") : null;
  const fetched = live.fetched_at ? `${whenText(live.fetched_at, todayText())}, ${age(live.age_min ?? 0)}` : "";
  // One sentence for each state, so the line stays one line.
  const weather = !live.have
    ? `${failed ? `${failed} and no forecast is stored` : "No weather forecast is stored"}. Type the wind and the dryness.`
    : !live.usable
      ? `${failed ? `${failed}. ` : ""}The stored forecast ended on ${live.covers_until?.slice(8, 10)}.${live.covers_until?.slice(5, 7)}. Type the wind and the dryness.`
      : failed
        ? `${failed}. Working from the forecast fetched ${fetched}${live.stale ? ": check it against what you see" : ""}.`
        : `Weather forecast fetched ${fetched}${live.stale ? ". It is old: check it against what you see" : ""}.`;
  return (
    <div role="status" className="t-narrow flex flex-wrap items-center gap-x-5 gap-y-1 border-b border-rule py-1.5 text-[13px] text-ink-soft print:hidden">
      <span className="flex items-center gap-2">
        <span aria-hidden className={`inline-block size-2 ${fresh ? "bg-ink" : "border border-ink-soft"}`} />
        {weather}
      </span>
      <span>{live.detections.text}</span>
      <Button type="button" variant="ghost" disabled={busy} onClick={onRefresh} className="ml-auto h-7 gap-1.5 rounded-sm px-2 text-[13px] text-ink">
        <RefreshCw className={busy ? "animate-spin motion-reduce:animate-none" : ""} /> {busy ? "Fetching" : "Fetch the forecast"}
      </Button>
    </div>
  );
}

const VIEWS = [
  { id: "bulletin", name: "Daily bulletin" },
  { id: "blackout", name: "Blackout" },
  { id: "trial", name: "Live trial" },
  { id: "incident", name: "Plan an incident" },
  { id: "record", name: "Incidents" },
  { id: "response", name: "Compare three responses" },
  { id: "risk", name: "Where fire is likely" },
  { id: "evidence", name: "The evidence" },
] as const;
type ViewId = (typeof VIEWS)[number]["id"];

export default function Home() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ViewId>("incident");
  const [seenResponse, setSeenResponse] = useState(false);     // the comparison runs its first fire only once opened
  const [modelVersion, setModelVersion] = useState(0);
  const [seenTrial, setSeenTrial] = useState(false);
  const [request, setRequest] = useState<RunRequest | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [incidentId, setIncidentId] = useState<number | null>(null);
  const [fetching, setFetching] = useState(false);
  const tried = useRef(false);
  const synthetic = view === "blackout" || view === "trial";

  const refresh = useCallback(async () => {
    setFetching(true);
    try {
      setLive(await refreshLive());
    } catch {
      /* the local server did not answer; the page-level error already says so */
    } finally {
      setFetching(false);
    }
  }, []);

  // Read what is stored (never online), fetch once if there is nothing recent, then re-read every five minutes so the age stays true.
  useEffect(() => {
    let on = true;
    const read = () => getLive().then((l) => {
      if (!on) return;
      setLive((old) => (old?.refreshed === false ? { ...l, refreshed: false, reason: old.reason } : l));
      if (!tried.current && (!l.have || !l.usable || (l.age_min ?? 0) > 60)) {
        tried.current = true;
        void refresh();
      }
    }).catch(() => {});
    void read();
    const id = window.setInterval(read, 5 * 60 * 1000);
    window.addEventListener("firms-updated", read);
    return () => {
      on = false;
      window.clearInterval(id);
      window.removeEventListener("firms-updated", read);
    };
  }, [refresh]);

  useEffect(() => {
    getMeta()
      .then((m) => {
        setMeta(m);
        setRequest(m.defaults);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <div className="mx-auto max-w-[1680px] px-4 pb-16 pt-5 sm:px-6 lg:px-9">
      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3 border-b border-ink pb-3">
        <div>
          <h1 className="t-title text-[1.7rem]">Fireline</h1>
          <p className="t-label text-sm text-ink-soft">
            {view === "trial" ? "Mission 01 · Synthetic exercise · 100 m cells"
              : view === "blackout" ? "Mission 01 · Synthetic benchmark · 100 m cells"
                : "Nilgiris fire desk. Real terrain, real weather, simulated fire."}
          </p>
        </div>
        <nav aria-label="Views" className="flex flex-wrap gap-x-6 gap-y-1 print:hidden">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              onClick={() => {
                setView(v.id);
                if (v.id === "response") setSeenResponse(true);
                if (v.id === "trial") setSeenTrial(true);
              }}
              aria-current={view === v.id ? "page" : undefined}
              className={`t-label min-h-10 border-b-[3px] px-0.5 pb-1 pt-2 text-[15px] ${view === v.id ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}
            >
              {v.name}
            </button>
          ))}
        </nav>
      </header>
      {!synthetic && <LiveStatus live={live} busy={fetching} onRefresh={refresh} />}

      <main className="pt-7">
        {error && (
          <p role="alert" className="border-l-4 border-destructive bg-paper px-4 py-3 text-sm">{error}</p>
        )}
        {meta && request && (
          <>
            {view === "blackout" && <BlackoutView onLoaded={() => setModelVersion((v) => v + 1)} />}
            {seenTrial && (
              <div hidden={view !== "trial"}>
                <TrialView key={modelVersion} active={view === "trial"} />
              </div>
            )}
            {view === "bulletin" && (
              <BulletinView key={[live?.fetched_at, live?.at?.hour.slice(0, 10), live?.usable, live?.stale].join("/")} />
            )}
            <div className={view === "incident" ? "" : "hidden"}>
              <IncidentView meta={meta} active={view === "incident"} live={live} onOpened={(id) => { setIncidentId(id); setView("record"); }} />
            </div>
            {view === "record" && <IncidentsView selected={incidentId} onSelect={setIncidentId} active />}
            {seenResponse && (
              <div className={view === "response" ? "" : "hidden"}>
                <ResponseView meta={meta} request={request} onRequest={setRequest} active={view === "response"} />
              </div>
            )}
            {view === "risk" && (
              <RegionView
                meta={meta}
                onOpenSite={(site) => {
                  setRequest({ ...request, site });
                  setSeenResponse(true);
                  setView("response");
                }}
              />
            )}
            {view === "evidence" && <EvidenceView />}
          </>
        )}
      </main>
      <footer className="t-narrow mt-10 border-t border-rule pt-3 text-[13px] text-ink-soft">
        Simulation exercise only. Maps use Copernicus DEM, ESA WorldCover 2021 and{" "}
        <a className="underline" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>.
        {view === "trial" ? " Trial weather and sensor reports are simulated."
          : <> Weather by <a className="underline" href="https://open-meteo.com/">Open-Meteo</a>. Detections from NASA FIRMS.</>}
      </footer>
    </div>
  );
}
