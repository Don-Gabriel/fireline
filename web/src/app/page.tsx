"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { Blank, Notice } from "@/components/desk";
import { GuidedDemo, type DemoHandle } from "@/components/guided-demo";
import { ContextStrip, Masthead, type ViewId } from "@/components/masthead";
import { BulletinView } from "@/components/bulletin-view";
import { BlackoutView } from "@/components/blackout-view";
import { EvidenceView } from "@/components/evidence-view";
import { IncidentView } from "@/components/incident-view";
import { IncidentsView } from "@/components/incidents-view";
import { RegionView } from "@/components/region-view";
import { ResponseView } from "@/components/response-view";
import { getLive, getMeta, refreshLive, type Live, type Meta, type RunRequest } from "@/lib/api";

const TrialView = dynamic(() => import("@/components/trial-view").then((m) => m.TrialView), {
  loading: () => <Blank busy title="Opening the live trial" />,
});

export default function Home() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ViewId>("incident");
  const demo = useRef<DemoHandle>(null);
  const [seenResponse, setSeenResponse] = useState(false);     // the comparison runs its first fire only once opened
  const [modelVersion, setModelVersion] = useState(0);
  const [seenTrial, setSeenTrial] = useState(false);
  const [request, setRequest] = useState<RunRequest | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [incidentId, setIncidentId] = useState<number | null>(null);
  const [fetching, setFetching] = useState(false);
  const tried = useRef(false);

  const open = useCallback((v: ViewId) => {
    setView(v);
    if (v === "response") setSeenResponse(true);
    if (v === "trial") setSeenTrial(true);
    window.scrollTo(0, 0);
  }, []);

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
    <>
      <a href="#main" className="sr-only z-50 rounded-md bg-ember px-4 py-2 font-semibold text-ink focus:not-sr-only focus:absolute focus:top-2 focus:left-2">Skip to the content</a>
      <Masthead view={view} onView={open} onDemo={() => demo.current?.open()} />
      <GuidedDemo ref={demo} onEvidence={() => open("evidence")} />
      <ContextStrip view={view} live={live} busy={fetching} onRefresh={refresh} />
      <p className="hidden text-sm font-semibold print:block">Fireline, Nilgiris fire desk. Simulation exercise.</p>

      <main id="main" tabIndex={-1} className="page min-h-dvh pt-3 pb-12 outline-none print:min-h-0">
        {error && (
          <Notice tone="danger" role="alert">{error}</Notice>
        )}
        {!meta && !error && <Blank busy title="Starting the desk">Reading the map sheets and settings stored on this machine.</Blank>}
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
              <IncidentView meta={meta} active={view === "incident"} live={live} onOpened={(id) => { setIncidentId(id); open("record"); }} />
            </div>
            {view === "record" && <IncidentsView onPlan={() => open("incident")} selected={incidentId} onSelect={setIncidentId} active />}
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
                  open("response");
                }}
              />
            )}
            {view === "evidence" && <EvidenceView />}
          </>
        )}
      </main>
      <footer className="page border-t border-rule py-4 text-[0.8125rem] leading-5 text-ink-soft">
        Simulation exercise only. Maps use Copernicus DEM, ESA WorldCover 2021 and{" "}
        <a className="underline" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>.
        {view === "trial" ? " Trial weather and sensor reports are simulated."
          : <> Weather by <a className="underline" href="https://open-meteo.com/">Open-Meteo</a>. Detections from NASA FIRMS.</>}
      </footer>
    </>
  );
}
