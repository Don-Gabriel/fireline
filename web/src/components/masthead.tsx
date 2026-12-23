"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronDown, CirclePlay, Flame, RefreshCw } from "lucide-react";
import { todayText, whenText, type Live } from "@/lib/api";

const ageText = (min: number) => (min < 1 ? "just now" : min < 60 ? `${min} min ago` : min < 48 * 60 ? `${Math.round(min / 60)} h ago` : `${Math.round(min / 1440)} days ago`);

/** Eight views, grouped by the job they do. `short` is what the bar has room for; the full name is always the accessible one. */
export const VIEWS = {
  incident: { name: "Plan an incident", short: "Plan" },
  record: { name: "Incidents", short: "Incidents" },
  response: { name: "Compare three responses", short: "Compare" },
  bulletin: { name: "Daily bulletin", short: "Daily bulletin" },
  risk: { name: "Where fire is likely", short: "Where fire is likely" },
  blackout: { name: "Blackout", short: "Blackout" },
  trial: { name: "Live trial", short: "Live trial" },
  evidence: { name: "The evidence", short: "Evidence" },
} as const;
export type ViewId = keyof typeof VIEWS;
const GROUPS: { name: string; views: ViewId[]; folds?: boolean }[] = [
  { name: "Operations", views: ["incident", "record", "response"] },
  { name: "Outlook", views: ["bulletin", "risk"], folds: true },
  { name: "Experiments", views: ["blackout", "trial"], folds: true },
  { name: "Results", views: ["evidence"] },
];

const item = "relative flex min-h-11 w-full items-center rounded-md px-3 text-left text-[0.9375rem] font-medium whitespace-nowrap text-white/85 transition-colors duration-150 hover:bg-navy hover:text-white aria-[current=page]:bg-navy aria-[current=page]:font-semibold aria-[current=page]:text-white";
const onBar = "min-[960px]:h-14 min-[960px]:w-auto min-[960px]:rounded-none min-[960px]:aria-[current=page]:shadow-[inset_0_-3px_0_var(--ember)] min-[960px]:data-[holds=true]:bg-navy min-[960px]:data-[holds=true]:font-semibold min-[960px]:data-[holds=true]:text-white min-[960px]:data-[holds=true]:shadow-[inset_0_-3px_0_var(--ember)]";

/** The bar, and on narrow screens the same list folded under one button. One set of buttons serves both. */
export function Masthead({ view, onView, onDemo }: { view: ViewId; onView: (v: ViewId) => void; onDemo: () => void }) {
  const [menu, setMenu] = useState(false);
  const [group, setGroup] = useState<string | null>(null);
  const nav = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!group && !menu) return;
    const away = (e: PointerEvent) => { if (!nav.current?.contains(e.target as Node)) { setGroup(null); setMenu(false); } };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [group, menu]);

  function pick(v: ViewId, holder?: Element | null) {
    onView(v);
    if (menu) menuButton.current?.focus();
    else if (group) (holder as HTMLElement | null)?.focus();
    setMenu(false);
    setGroup(null);
  }

  return (
    <header className="on-navy relative z-30 bg-ink text-white print:hidden">
      <nav
        ref={nav} aria-label="Views" className="page flex min-h-14 flex-wrap items-center gap-1"
        onKeyDown={(e) => {
          if (e.key !== "Escape") return;
          if (group) nav.current?.querySelector<HTMLElement>(`[data-group="${group}"]`)?.focus();
          else if (menu) menuButton.current?.focus();
          setGroup(null);
          setMenu(false);
        }}
        onBlur={(e) => { if (group && !e.currentTarget.contains(e.relatedTarget)) setGroup(null); }}
      >
        <h1 className="mr-3 flex items-center gap-2 text-[1.375rem] font-bold tracking-[-0.02em] [font-stretch:112%] min-[960px]:mr-5">
          <Flame aria-hidden className="size-6 fill-flame text-flame" />Fireline
        </h1>
        <span className="min-w-0 flex-1 truncate text-[0.9375rem] font-medium text-white/85 min-[960px]:hidden" aria-hidden>{VIEWS[view].short}</span>
        <button
          ref={menuButton} type="button" aria-controls="desk-views" aria-expanded={menu} onClick={() => setMenu(!menu)}
          className="flex min-h-11 items-center gap-1.5 rounded-md px-3 text-[0.9375rem] font-semibold hover:bg-navy min-[960px]:hidden"
        >
          Views<ChevronDown aria-hidden className={`size-4 transition-transform duration-150 ${menu ? "rotate-180" : ""}`} />
        </button>
        <div
          id="desk-views"
          className={`${menu ? "grid" : "hidden"} absolute inset-x-0 top-full gap-x-6 gap-y-3 border-t border-white/15 bg-ink px-(--page) pt-3 pb-5 shadow-xl min-[560px]:grid-cols-2 min-[960px]:static min-[960px]:flex min-[960px]:min-w-0 min-[960px]:flex-1 min-[960px]:flex-wrap min-[960px]:items-center min-[960px]:gap-1 min-[960px]:border-0 min-[960px]:p-0 min-[960px]:shadow-none`}
        >
          {GROUPS.map((g) => (
            <div key={g.name} className="relative min-[960px]:flex min-[960px]:gap-1">
              <p className="px-3 pb-0.5 text-[0.8125rem] text-white/65 min-[960px]:hidden">{g.name}</p>
              {g.folds && (
                <button
                  type="button" data-group={g.name} data-holds={g.views.includes(view)} aria-expanded={group === g.name} aria-controls={`views-${g.name}`}
                  onClick={() => setGroup(group === g.name ? null : g.name)} className={`${item} ${onBar} gap-1 max-[959px]:hidden`}
                >
                  {g.name}<ChevronDown aria-hidden className={`size-4 transition-transform duration-150 ${group === g.name ? "rotate-180" : ""}`} />
                </button>
              )}
              <div id={`views-${g.name}`} className={g.folds
                ? `min-[960px]:absolute min-[960px]:top-full min-[960px]:left-0 min-[960px]:min-w-56 min-[960px]:rounded-b-xl min-[960px]:bg-ink min-[960px]:p-2 min-[960px]:shadow-xl ${group === g.name ? "" : "min-[960px]:hidden"}`
                : "min-[960px]:flex min-[960px]:gap-1"}>
                {g.views.map((v) => (
                  <button
                    key={v} type="button" aria-label={VIEWS[v].name} aria-current={view === v ? "page" : undefined}
                    onClick={(e) => pick(v, e.currentTarget.closest("div.relative")?.querySelector("[data-group]"))} className={`${item} ${g.folds ? "" : onBar}`}
                  >
                    <span className="min-[960px]:hidden">{VIEWS[v].name}</span><span className="max-[959px]:hidden">{VIEWS[v].short}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
          <button
            type="button" aria-haspopup="dialog" onClick={onDemo}
            className="flex min-h-11 items-center justify-center gap-2 self-end rounded-md border border-white/50 px-3.5 text-[0.9375rem] font-semibold hover:bg-white hover:text-ink min-[960px]:ml-auto min-[960px]:min-h-9 min-[960px]:self-center min-[960px]:pointer-coarse:min-h-11"
          >
            <CirclePlay aria-hidden className="size-[18px]" /> Guided demo
          </button>
        </div>
      </nav>
    </header>
  );
}

const SOURCE: Partial<Record<ViewId, string>> = {
  response: "Recorded weather from past days, not today’s forecast",
  risk: "Model trained on satellite fire records of past dry seasons",
  evidence: "Stored results of simulated fires",
  blackout: "Synthetic replay of benchmark sensor packets",
  trial: "Synthetic trial. Weather and sensor reports are simulated",
};

/** One quiet line under the bar: that this is an exercise, what the screen rests on, how old that is, and how to refresh it. */
export function ContextStrip({ view, live, busy, onRefresh }: { view: ViewId; live: Live | null; busy: boolean; onRefresh: () => void }) {
  const [requested, setRequested] = useState(false);
  const [open, setOpen] = useState(false);
  const fixed = SOURCE[view];
  const failed = live?.refreshed === false && live.reason ? live.reason.replace(/\.$/, "") : null;
  const ended = live?.covers_until ? `${live.covers_until.slice(8, 10)}.${live.covers_until.slice(5, 7)}.` : "";
  const fetched = live?.fetched_at ? `${whenText(live.fetched_at, todayText())}, ${ageText(live.age_min ?? 0)}` : "";
  const old = !!live?.have && (!live.usable || live.stale);
  // The short form carries the state; the long form says what to do about it.
  const short = fixed ?? (!live ? "Reading the stored weather"
    : !live.have ? "Manual weather, no forecast stored"
      : !live.usable ? `Stored forecast ended on ${ended}`
        : live.stale ? `Old forecast, fetched ${fetched}` : `Forecast fetched ${fetched}`);
  const long = fixed || !live ? null
    : !live.have ? `Set wind and dryness in the plan.${failed && (requested || failed !== "No connection to the weather service") ? ` ${failed}.` : ""}`
      : !live.usable ? `${failed ? `${failed}. ` : ""}Type the wind and the dryness.`
        : `${failed ? `${failed}. ` : ""}${live.stale ? "Check it against what you see." : ""}`.trim();
  return (
    <section aria-label="What this view is based on" className="bg-[#dde6ed] text-[0.8125rem] leading-[1.125rem] print:hidden">
      <div className="page flex min-h-[34px] flex-wrap items-center gap-x-4 gap-y-0 py-1 sm:py-0">
        <strong className="font-semibold">Simulation<span className="max-[639px]:hidden"> exercise</span></strong>
        <span role="status" className={`min-w-0 max-[639px]:flex-1 ${old && !fixed ? "font-semibold text-caution" : ""}`}>{short}</span>
        {!fixed && live && (
          <>
            <button type="button" aria-expanded={open} aria-controls="weather-details" onClick={() => setOpen(!open)} className="flex min-h-8 items-center gap-1 font-semibold min-[1280px]:hidden">
              Details<ChevronDown aria-hidden className={`size-3.5 ${open ? "rotate-180" : ""}`} />
            </button>
            <div id="weather-details" className={`${open ? "flex" : "hidden"} w-full flex-wrap items-center gap-x-4 gap-y-1 max-[1279px]:order-last max-[1279px]:pb-2 min-[1280px]:flex min-[1280px]:w-auto min-[1280px]:flex-1`}>
              {long && <span className="text-ink-soft">{long}</span>}
              <span className="text-ink-soft">{live.detections.text}</span>
              <button
                type="button" disabled={busy} onClick={() => { setRequested(true); onRefresh(); }}
                className="ml-auto flex min-h-8 items-center gap-1.5 font-semibold underline decoration-edge underline-offset-4 hover:text-s-mincut disabled:opacity-60 max-[1279px]:ml-0 max-[639px]:min-h-11"
              >
                <RefreshCw aria-hidden className={`size-3.5 ${busy ? "animate-spin motion-reduce:animate-none" : ""}`} />{busy ? "Fetching…" : "Fetch the forecast"}
              </button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
