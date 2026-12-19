"use client";

import { ha, STRATEGY_COLOUR, type Run, type RunResult } from "@/lib/api";

function mins(m: number | null): string {
  if (m == null) return "Not contained";
  const v = Math.round(m);
  return v >= 60 ? `${Math.floor(v / 60)} h ${String(v % 60).padStart(2, "0")} min` : `${v} min`;
}

type Row = { label: string; hint?: string; cell: (r: Run) => string; best?: (r: Run) => number | null };

/** The end-of-fire account for the three responses, as a table: the numbers the chart cannot carry. */
export function Ledger({ result }: { result: RunResult }) {
  const { runs } = result;
  const rows: Row[] = [
    { label: "Area burned", hint: "ha, including ground sealed inside the line", cell: (r) => ha(r.metrics.final_ha), best: (r) => r.metrics.final_ha },
    { label: "Contained after", cell: (r) => mins(r.metrics.contained ? r.metrics.containment_min : null), best: (r) => (r.metrics.contained ? r.metrics.containment_min : null) },
    { label: "Value lost", hint: "a built-up cell counts as 25", cell: (r) => r.metrics.value_lost.toFixed(0), best: (r) => r.metrics.value_lost },
    { label: "Actions taken", hint: "line cells built and edge cells put out", cell: (r) => String(r.metrics.actions), best: (r) => (r.key === "none" ? null : r.metrics.actions) },
    { label: "Distance travelled", hint: "km, all units", cell: (r) => r.metrics.travel_km.toFixed(1), best: (r) => (r.key === "none" ? null : r.metrics.travel_km) },
    { label: "Hectares saved per action", cell: (r) => (r.key === "none" || r.metrics.actions === 0 ? "" : ((runs[0].metrics.final_ha - r.metrics.final_ha) / r.metrics.actions).toFixed(1)), best: (r) => (r.key === "none" || r.metrics.actions === 0 ? null : -(runs[0].metrics.final_ha - r.metrics.final_ha) / r.metrics.actions) },
    { label: "Time to plan", hint: "ms per re-plan, mean", cell: (r) => (r.plan_ms_mean == null ? "" : `${r.plan_ms_mean.toFixed(1)} (${r.replans} plans)`) },
  ];
  return (
    <table className="w-full border-collapse text-sm">
      <caption className="t-label mb-2 text-left text-base">When it is over</caption>
      <thead>
        <tr className="border-b border-ink">
          <th scope="col" className="py-1.5 text-left font-normal text-ink-soft"><span className="sr-only">Measure</span></th>
          {runs.map((r) => (
            <th key={r.key} scope="col" className="t-label w-[22%] py-1.5 pl-2 text-right align-bottom text-[13px] leading-tight">
              <span className="mb-1 ml-auto block h-[3px] w-6" style={{ background: STRATEGY_COLOUR[r.key] }} aria-hidden />
              {r.name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const scores = row.best ? runs.map((r) => row.best!(r)) : [];
          const finite = scores.filter((v): v is number => v != null);
          const bestValue = finite.length ? Math.min(...finite) : null;
          return (
            <tr key={row.label} className="border-b border-rule">
              <th scope="row" className="py-2 pr-2 text-left font-normal">
                {row.label}
                {row.hint && <span className="block text-[12px] leading-tight text-ink-soft">{row.hint}</span>}
              </th>
              {runs.map((r, i) => {
                const isBest = bestValue != null && scores[i] === bestValue && finite.filter((v) => v === bestValue).length === 1;
                return (
                  <td key={r.key} className={`t-num py-2 pl-2 text-right align-top ${isBest ? "font-bold" : ""}`}>
                    {row.cell(r)}
                  </td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** The written dispatch for the moment on the clock: the most recent hourly briefing of the minimum-cut response. */
export function Dispatch({ result, step }: { result: RunResult; step: number }) {
  const run = result.runs.find((r) => r.key === "mincut")!;
  const keys = Object.keys(run.briefings).map(Number).sort((a, b) => a - b);
  const key = keys.filter((k) => k <= step).pop();
  const b = key == null ? null : run.briefings[String(key)];
  return (
    <section aria-label="Dispatch">
      <h2 className="t-label text-base">Dispatch</h2>
      <p className="mb-2 text-[12px] leading-snug text-ink-soft">
        Written each hour from the state of the minimum-cut response. Every number in it is checked against that state.
      </p>
      {b ? (
        <>
          <p className="t-dispatch text-ink">{b.text}</p>
          <p className="t-num mt-2 text-[12px] text-ink-soft">
            Issued {Math.round(key! * result.scenario.dt_min)} min after the fire started.{" "}
            {b.unsupported_numbers.length === 0 ? "Number check passed." : `Number check failed on: ${b.unsupported_numbers.join(", ")}.`}
          </p>
        </>
      ) : (
        <p className="t-dispatch text-ink-soft">The first dispatch is written one hour after the fire starts.</p>
      )}
    </section>
  );
}
