"use client";

import { useEffect, useState } from "react";
import { EvidenceView } from "@/components/evidence-view";
import { IncidentView } from "@/components/incident-view";
import { RegionView } from "@/components/region-view";
import { ResponseView } from "@/components/response-view";
import { getMeta, type Meta, type RunRequest } from "@/lib/api";

const VIEWS = [
  { id: "incident", name: "Plan an incident" },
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
  const [request, setRequest] = useState<RunRequest | null>(null);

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
          <p className="t-label text-sm text-ink-soft">Nilgiris fire desk. Real terrain, recorded weather, simulated fire.</p>
        </div>
        <nav aria-label="Views" className="flex flex-wrap gap-x-6 gap-y-1 print:hidden">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              onClick={() => { setView(v.id); if (v.id === "response") setSeenResponse(true); }}
              aria-current={view === v.id ? "page" : undefined}
              className={`t-label min-h-10 border-b-[3px] px-0.5 pb-1 pt-2 text-[15px] ${view === v.id ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}
            >
              {v.name}
            </button>
          ))}
        </nav>
      </header>

      <main className="pt-7">
        {error && (
          <p role="alert" className="border-l-4 border-destructive bg-paper px-4 py-3 text-sm">{error}</p>
        )}
        {meta && request && (
          <>
            <div className={view === "incident" ? "" : "hidden"}>
              <IncidentView meta={meta} active={view === "incident"} />
            </div>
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
    </div>
  );
}
