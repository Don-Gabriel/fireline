"use client";

// The pieces every screen is made of. They hold no data of their own.
import { useId, useSyncExternalStore } from "react";
import { CircleAlert, CircleCheck, Info, TriangleAlert } from "lucide-react";
import { cn } from "cn";
import { ha, STRATEGY_COLOUR, type Run } from "@/lib/api";

/** Whether a media query holds, kept up to date. Pages are exported ahead of time, so the first answer is a guess. */
export function useMedia(query: string, first = true): boolean {
  return useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia(query);
      mq.addEventListener("change", notify);
      return () => mq.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => first,
  );
}

const TONE = {
  danger: { box: "bg-danger-tint text-danger", Icon: CircleAlert },
  caution: { box: "bg-caution-tint text-caution", Icon: TriangleAlert },
  info: { box: "bg-plan-tint text-ink", Icon: Info },
  ok: { box: "bg-ok-tint text-ok", Icon: CircleCheck },
};

/** Something that changes what the reader can rely on. */
export function Notice({ tone = "caution", role, className, children }: { tone?: keyof typeof TONE; role?: "alert" | "status"; className?: string; children: React.ReactNode }) {
  const { box, Icon } = TONE[tone];
  return (
    <div role={role} className={cn("notice flex gap-2.5 rounded-md px-3 py-2.5 text-sm font-medium", box, className)}>
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** Nothing to show yet: what is happening, or what to do next. */
export function Blank({ title, busy = false, children, className }: { title: string; busy?: boolean; children?: React.ReactNode; className?: string }) {
  return (
    <div role="status" className={cn("grid min-h-72 place-content-center justify-items-center gap-2 rounded-xl bg-rail/60 px-6 py-12 text-center", className)}>
      {busy && <span aria-hidden className="mb-1 h-1 w-28 overflow-hidden rounded-full bg-rule"><span className="block h-full w-1/3 animate-[slide_1.2s_ease-in-out_infinite_alternate] rounded-full bg-s-mincut motion-reduce:w-full motion-reduce:animate-none" /></span>}
      <p className="t-section">{title}</p>
      {children && <div className="grid max-w-[46ch] justify-items-center text-sm text-ink-soft">{children}</div>}
    </div>
  );
}

export function Fold({ title, open, className, children }: { title: React.ReactNode; open?: boolean; className?: string; children: React.ReactNode }) {
  return (
    <details open={open} className={cn("fold", className)}>
      <summary>{title}</summary>
      <div className="pb-3 text-sm">{children}</div>
    </details>
  );
}

/** One of a few, as native radios: arrow keys, focus and screen readers behave as the reader expects. */
export function Choice<T extends string | number>({ label, options, value, onChange, disabled, hideLabel, className, columns }: {
  label: string; options: { id: T; name: string; hint?: string }[]; value: T; onChange: (v: T) => void;
  disabled?: boolean; hideLabel?: boolean; className?: string; columns?: string;
}) {
  const name = useId();
  return (
    <fieldset disabled={disabled} className={cn("min-w-0", className)}>
      <legend className={hideLabel ? "sr-only" : "t-label mb-1 text-ink-soft"}>{label}</legend>
      <div className={cn("grid gap-[3px] rounded-md bg-[#cbd7e0] p-[3px]", columns ?? "auto-cols-fr grid-flow-col")}>
        {options.map((o) => (
          <label key={o.id} className="relative flex min-h-[30px] cursor-pointer items-center justify-center rounded-[4px] px-2 text-center text-sm font-semibold text-ink-soft transition-colors duration-150 hover:text-ink has-checked:bg-ink has-checked:text-white has-disabled:cursor-default has-disabled:opacity-50 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring pointer-coarse:min-h-10 max-[639px]:min-h-10">
            <input type="radio" name={name} value={o.id} checked={o.id === value} onChange={() => onChange(o.id)} aria-label={o.hint}
              className="absolute inset-0 size-full cursor-pointer opacity-0 disabled:cursor-default" />
            <span aria-hidden={o.hint ? true : undefined} className="t-num">{o.name}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** A unit's number in the shape it has on the map: a disc for a ground crew, a diamond for a helicopter. */
export function UnitMark({ n, air, off }: { n: number; air: boolean; off?: boolean }) {
  return (
    <span aria-hidden className="grid size-6 shrink-0 place-items-center">
      <span className={cn("t-num grid place-items-center text-[0.6875rem] font-bold", air ? "size-[17px] rotate-45" : "size-[22px] rounded-full", off ? "border border-edge text-ink-soft" : "bg-ink text-white")}>
        <span className={air ? "-rotate-45" : ""}>{n}</span>
      </span>
    </span>
  );
}

/** The line a response is drawn with, everywhere: solid for a response, dashed grey for none. */
export function SeriesMark({ k, wide = 20 }: { k: Run["key"]; wide?: number }) {
  return (
    <svg width={wide} height="8" aria-hidden className="shrink-0">
      <line x1="0" x2={wide} y1="4" y2="4" stroke={STRATEGY_COLOUR[k]} strokeWidth="3" strokeDasharray={k === "none" ? "5 3" : undefined} />
    </svg>
  );
}

export type OutcomeRow = { key: Run["key"]; label: string; area: number; state: string };
/** Projected area under each response on one linear scale, so a small fire looks small beside a large one. */
export function OutcomeRows({ rows, caption }: { rows: OutcomeRow[]; caption: string }) {
  const max = Math.max(...rows.map((r) => r.area), 0.1);
  return (
    <table className="@container block w-full text-sm">
      <caption className="sr-only">{caption}</caption>
      <thead className="sr-only"><tr><th scope="col">Response</th><th scope="col">Hectares burned</th><th scope="col">Containment</th></tr></thead>
      <tbody className="block">
        {rows.map((r) => (
          <tr key={r.key} className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-x-3 py-[3px] @min-[26.25rem]:grid-cols-[6.5rem_minmax(0,1fr)_9.5rem]">
            <th scope="row" className={`text-left ${r.key === "mincut" ? "font-semibold" : "font-medium text-ink-soft"}`}>{r.label}</th>
            <td className="flex items-center gap-2">
              <span aria-hidden className="meter flex h-2.5 min-w-0 flex-1 items-center">
                <span className="block h-full min-w-[3px] rounded-r-[3px]" style={{
                  width: `${(r.area / max) * 100}%`,
                  background: r.key === "none" ? "repeating-linear-gradient(135deg, var(--s-none) 0 3px, #c4ccd4 3px 6px)" : STRATEGY_COLOUR[r.key],
                }} />
              </span>
              <span className="t-num w-[3.75rem] shrink-0 text-right font-semibold whitespace-nowrap">{ha(r.area)} ha</span>
            </td>
            <td className="t-caption col-start-2 @min-[26.25rem]:col-start-3">{r.state}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Swatch({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <li className="flex items-center gap-1.5 whitespace-nowrap">
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="swatch shrink-0">{children}</svg>
      {label}
    </li>
  );
}

/** What the marks on a fire map mean, drawn with the colours the map is drawn with. `core` keeps the six that carry the decision. */
export function MapLegend({ core = false }: { core?: boolean }) {
  return (
    <ul aria-label="Map legend" className="flex flex-wrap gap-x-4 gap-y-1 text-[0.8125rem] text-ink">
      <Swatch label="Where it started"><path d="M8 1 L9.8 6 L15 6 L10.8 9.2 L12.4 14.5 L8 11.3 L3.6 14.5 L5.2 9.2 L1 6 L6.2 6 Z" fill="var(--paper)" stroke="var(--char)" strokeWidth="1.2" /></Swatch>
      <Swatch label="Burning now"><rect width="16" height="16" fill="var(--flame)" /><rect x="4" y="4" width="8" height="8" fill="var(--ember)" /></Swatch>
      <Swatch label="Burned"><rect width="16" height="16" fill="var(--char)" opacity="0.8" /></Swatch>
      <Swatch label="Line planned"><rect x="2" y="2" width="12" height="12" fill="none" stroke="var(--s-mincut)" strokeWidth="2.4" strokeDasharray="4 2.4" /></Swatch>
      <Swatch label="Line built"><rect x="1" y="1" width="14" height="14" fill="var(--ink)" /><rect x="6" y="6" width="4" height="4" fill="var(--paper)" /></Swatch>
      <Swatch label="Crew"><circle cx="8" cy="8" r="6.5" fill="var(--ink)" /></Swatch>
      <Swatch label="Helicopter"><path d="M8 .5 L15.5 8 L8 15.5 L.5 8 Z" fill="var(--ink)" /></Swatch>
      {!core && (
        <>
          <Swatch label="Put out"><rect width="16" height="16" fill="var(--char)" opacity="0.8" /><rect x="6" y="6" width="4" height="4" fill="var(--sheet)" /></Swatch>
          <Swatch label="Station"><rect x="2" y="2" width="12" height="12" fill="var(--paper)" stroke="var(--ink)" strokeWidth="1.6" /><path d="M2 2 L14 14" stroke="var(--ink)" strokeWidth="1.6" /></Swatch>
          <Swatch label="Built-up ground"><rect width="16" height="16" fill="#d99a96" /></Swatch>
          <Swatch label="Contour"><path d="M0 11 C5 4, 10 13, 16 5" fill="none" stroke="var(--contour)" strokeWidth="1.4" /></Swatch>
        </>
      )}
    </ul>
  );
}

/** Copy text and say so only once it is on the clipboard. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
