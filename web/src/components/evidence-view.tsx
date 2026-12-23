"use client";

import { useEffect, useRef, useState } from "react";
import { Blank, Fold, Notice } from "@/components/desk";
import { getEvidence, type Evidence } from "@/lib/api";

type Paired = { mean: number; lo: number; hi: number; better: number; worse: number; n: number };
type CardRow = {
  condition: string;
  condition_text: string;
  n: number;
  ha: Record<string, number>;
  actions: Record<string, number>;
  travel_km: Record<string, number>;
  containment_min: Record<string, number>;
  contained_pct: Record<string, number>;
  ha_saved_per_action: Record<string, number>;
  mincut_vs_nearest: Paired;
};
type Card = { title: string; note: string; source: string; runs: number; rows: CardRow[] };

const NF = "nearest flame", MC = "min-cut containment", NONE = "no intervention";

/** Hectares saved by minimum cut over nearest flame on the same fires: a dot for the mean, a bar for the 95 % interval. */
function IntervalChart({ cards }: { cards: Card[] }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(760);
  const [hover, setHover] = useState<string | null>(null);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(300, Math.floor(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const narrow = width < 640;
  const left = narrow ? 8 : 300;
  const right = narrow ? 8 : 190;
  const rowH = narrow ? 50 : 30;
  const lines: ({ kind: "head"; text: string } | { kind: "row"; row: CardRow; id: string })[] = [];
  for (const c of cards) {
    lines.push({ kind: "head", text: c.title });
    for (const r of c.rows) lines.push({ kind: "row", row: r, id: `${c.title}/${r.condition}` });
  }
  const all = cards.flatMap((c) => c.rows.map((r) => r.mincut_vs_nearest));
  const hi = Math.max(...all.map((d) => d.hi), 1) * 1.05;
  const lo = Math.min(0, ...all.map((d) => d.lo)) * 1.05;
  const iw = width - left - right;
  const x = (v: number) => left + ((v - lo) / (hi - lo)) * iw;
  const top = 8;
  const H = top + lines.length * rowH + 30;
  const ticks = [0, 10, 20, 30, 40].filter((t) => t <= hi);
  return (
    <div ref={wrap} className="max-w-[960px]">
      <svg width={width} className="block" height={H} role="img" aria-label="Hectares saved by minimum cut over nearest flame, by condition, with 95 percent intervals">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={top} y2={H - 26} stroke={t === 0 ? "var(--ink)" : "var(--rule)"} strokeWidth={t === 0 ? 1.5 : 0.7} />
            <text x={x(t)} y={H - 10} textAnchor="middle" fontSize="12" fill="var(--ink-soft)" className="t-num">{t === 0 ? "0, no difference" : `+${t} ha`}</text>
          </g>
        ))}
        {lines.map((l, i) => {
          const y0 = top + i * rowH;
          if (l.kind === "head") {
            return (
              <g key={i}>
                <rect x="0" y={y0 + 2} width={narrow ? width : left - 6} height={rowH - 4} fill="var(--sheet)" />
                <text x={narrow ? left : 0} y={y0 + rowH * 0.68} fontSize="14" fontWeight="600" fill="var(--ink)">{l.text}</text>
              </g>
            );
          }
          const d = l.row.mincut_vs_nearest;
          const cy = narrow ? y0 + 34 : y0 + rowH / 2;
          const on = hover === l.id;
          return (
            <g key={i} onPointerEnter={() => setHover(l.id)} onPointerLeave={() => setHover(null)}>
              <rect x="0" y={y0} width={width} height={rowH} fill={on ? "var(--secondary)" : "transparent"} />
              <text x={narrow ? left : 14} y={narrow ? y0 + 16 : cy + 4} fontSize="13" fill="var(--ink)">{l.row.condition_text}</text>
              <line x1={x(d.lo)} x2={x(d.hi)} y1={cy} y2={cy} stroke="var(--s-mincut)" strokeWidth="2" strokeLinecap="round" />
              <circle cx={x(d.mean)} cy={cy} r="5" fill="var(--s-mincut)" stroke="var(--paper)" strokeWidth="2" />
              {narrow ? (
                <text x={width - right} y={y0 + 16} textAnchor="end" fontSize="12.5" fill="var(--ink)" className="t-num">
                  +{d.mean.toFixed(1)} ha ({d.lo.toFixed(1)} to {d.hi.toFixed(1)})
                </text>
              ) : (
                <text x={width - right + 12} y={cy + 4} fontSize="12.5" fill="var(--ink)" className="t-num">
                  +{d.mean.toFixed(1)} ha ({d.lo.toFixed(1)} to {d.hi.toFixed(1)})
                  <tspan fill="var(--ink-soft)">{on ? `  better ${d.better}, worse ${d.worse} of ${d.n}` : ""}</tspan>
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function Th({ children, left }: { children: React.ReactNode; left?: boolean }) {
  return <th scope="col" className={left ? "" : "num"}>{children}</th>;
}
function Td({ children, left, strong }: { children: React.ReactNode; left?: boolean; strong?: boolean }) {
  return <td className={`${left ? "" : "num"} ${strong ? "font-bold" : ""}`}>{children}</td>;
}

const GL = "greedy line";
const RESPONSES: [string, string][] = [
  ["no intervention", "Left alone"], ["nearest flame", "Nearest flame"], ["head attack", "Head attack"],
  ["protect values", "Protect values"], [GL, "Greedy line"], ["min-cut containment", "Minimum cut"],
];
type Measure = { ha: number; contained_pct: number; containment_min: number; actions: number; travel_km: number; value_lost: number };
type Pooled = {
  n: number;
  strategies: Record<string, Measure>;
  /** The other response minus minimum cut on the same fires: positive means it burns, does or takes more. */
  ours_vs: Record<string, Record<"final_ha" | "actions" | "containment_min" | "travel_km" | "value_lost", Paired>>;
  by_place: Record<string, { n: number; ha: Record<string, number>; ours_vs: Record<string, Paired> }>;
};
/** A difference with its sign, a true minus, and no "−0.0". */
function signed(v: number): string {
  const t = Math.abs(v).toFixed(1);
  return t === "0.0" ? "0.0" : `${v > 0 ? "+" : "−"}${t}`;
}

export function EvidenceView() {
  const [ev, setEv] = useState<Evidence | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getEvidence().then(setEv).catch((e: Error) => setError(e.message));
  }, []);
  if (error) return <Notice tone="danger" role="alert">{error}</Notice>;
  if (!ev) return <Blank busy title="Reading the stored results" />;

  const cards: Card[] = ev.scorecards ?? [];
  const real = cards[0];
  const worst = real?.rows.find((r) => r.condition === "worst_days");
  const totalRuns = cards.reduce((s, c) => s + c.runs, 0);
  const q = ev.quality;
  const fi = ev.risk?.fault_injection;
  const link = ev.link;
  const growth = ev.growth;
  type GrowthYear = { fires: number; observed_m: Record<string, number | null>; simulated_m: Record<string, number | null>; simulated_over_observed: Record<string, number | null> };
  const growthYears: [string, GrowthYear][] = growth ? Object.entries(growth.by_year_as_built as Record<string, GrowthYear>) : [];
  const metres = (v: number | null) => (v == null ? "n/a" : v.toLocaleString("en", { maximumFractionDigits: 0 }));
  const pooled: Pooled | undefined = ev.baselines?.pooled;
  const greedy = pooled?.ours_vs[GL];
  const plan = pooled?.strategies[MC];
  const baseline = pooled?.strategies[GL];
  const level = greedy ? greedy.final_ha.lo <= 0 && greedy.final_ha.hi >= 0 : false;   // the interval on the area difference includes zero

  const parts: [string, string][] = [
    ["ev-summary", "In short"], ["ev-nearest", "Against nearest flame"], ...(pooled ? [["ev-strongest", "Against the strongest baseline"] as [string, string]] : []),
    ...(growth ? [["ev-real", "Against real fires"] as [string, string]] : []), ["ev-more", "Limits, crews and data"], ["ev-not", "What this does not show"],
  ];

  return (
    <div className="grid items-start gap-x-12 gap-y-6 min-[1280px]:grid-cols-[200px_minmax(0,1100px)]">
      <nav aria-label="Sections of the evidence" className="print:hidden min-[1280px]:sticky min-[1280px]:top-4">
        <ul className="flex flex-wrap gap-x-5 text-sm min-[1280px]:flex-col min-[1280px]:border-l min-[1280px]:border-edge">
          {parts.map(([id, name]) => (
            <li key={id}><a href={`#${id}`} className="flex min-h-9 items-center font-medium underline decoration-edge underline-offset-4 hover:text-s-mincut max-[639px]:min-h-11 min-[1280px]:pl-4 min-[1280px]:no-underline min-[1280px]:hover:underline">{name}</a></li>
          ))}
        </ul>
      </nav>
      <div className="flex min-w-0 flex-col gap-10 [&_section]:scroll-mt-4">
      <section id="ev-summary" aria-labelledby="matched-heading">
        <h2 id="matched-heading" className="t-title max-w-[60ch]">
          {greedy && level ? "Less work and faster containment than the strongest baseline, with no clear advantage on area burned" : "What the simulated fires show"}
        </h2>
        {pooled && plan && baseline && greedy && baseline.actions > 0 && baseline.travel_km > 0 && (
          <>
            <p className="mt-1 text-sm text-ink-soft">Fireline against greedy line in {pooled.n} paired simulations, with the same terrain, weather and units in each pair.</p>
            <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 border-y border-edge py-4 md:grid-cols-4">
              {([
                ["Actions", plan.actions, baseline.actions],
                ["Distance travelled", plan.travel_km, baseline.travel_km],
              ] as const).map(([label, ours, theirs]) => {
                const change = Math.round((1 - ours / theirs) * 100);
                return <div key={label} className="flex flex-col">
                  <dt className="text-sm">{label}</dt>
                  <dd className="t-figure mt-1 text-2xl">{Math.abs(change)}% {change >= 0 ? "lower" : "higher"}</dd>
                  <dd className="t-caption t-num">{ours.toFixed(1)} against {theirs.toFixed(1)}{label === "Actions" ? " a fire" : " km"}</dd>
                </div>;
              })}
              <div><dt className="text-sm">Containment</dt>
                <dd className="t-figure mt-1 text-2xl">{Math.abs(greedy.containment_min.mean).toFixed(0)} min {greedy.containment_min.mean >= 0 ? "earlier" : "later"}</dd>
                <dd className="t-caption t-num">95 % interval {Math.abs(greedy.containment_min.lo).toFixed(0)} to {Math.abs(greedy.containment_min.hi).toFixed(0)} min</dd></div>
              <div><dt className="text-sm">Mean area burned</dt>
                <dd className="t-figure mt-1 text-2xl">{plan.ha.toFixed(2)} vs {baseline.ha.toFixed(2)} ha</dd>
                <dd className="t-caption t-num">{level ? "No clear difference" : "Difference"}, {signed(greedy.final_ha.lo)} to {signed(greedy.final_ha.hi)} ha</dd></div>
            </dl>
            {level && <p className="mt-3 max-w-[90ch] text-sm">The 95% interval for the difference in area includes zero. These runs show no clear advantage on area burned.</p>}
          </>
        )}
      </section>
      <section id="ev-nearest" aria-labelledby="nearest-heading">
        <h2 id="nearest-heading" className="t-title max-w-[60ch]">
          {worst
            ? `On the worst days on record, minimum cut burns ${worst.ha[MC].toFixed(0)} ha where nearest flame burns ${worst.ha[NF].toFixed(0)} ha, with ${Math.round((1 - worst.actions[MC] / worst.actions[NF]) * 100)} % fewer actions`
            : "Minimum cut against nearest flame"}
        </h2>
        <p className="mt-1 max-w-[84ch] text-sm text-ink-soft">
          Every comparison below pairs the two responses on the same fire, weather and units ({totalRuns.toLocaleString("en")} simulated runs in all).
          The dot shows the mean area saved by minimum cut. The bar shows its 95% interval. These estimates depend on the simulated fuel and unit rules.
        </p>
        <div className="mt-3"><IntervalChart cards={cards} /></div>
        <div className="mt-3 border-t border-rule">
      {cards.map((c) => (
        <Fold key={c.title} title={`Table: ${c.title}`} className="border-b border-rule">
          <p className="mb-2 text-ink-soft">{c.note}</p>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={c.title}>
            <table className="rows min-w-[860px]">
              <thead>
                <tr>
                  <Th left>Condition</Th><Th>Fires</Th><Th>No response, ha</Th><Th>Nearest flame, ha</Th><Th>Minimum cut, ha</Th>
                  <Th>Actions, nearest / min cut</Th><Th>Travel km, nearest / min cut</Th><Th>Contained after min, nearest / min cut</Th><Th>Ha saved per action, nearest / min cut</Th>
                </tr>
              </thead>
              <tbody>
                {c.rows.map((r) => (
                  <tr key={r.condition}>
                    <Td left>{r.condition_text}</Td><Td>{r.n}</Td><Td>{r.ha[NONE].toFixed(1)}</Td><Td>{r.ha[NF].toFixed(1)}</Td><Td strong>{r.ha[MC].toFixed(1)}</Td>
                    <Td>{r.actions[NF].toFixed(1)} / {r.actions[MC].toFixed(1)}</Td>
                    <Td>{r.travel_km[NF].toFixed(1)} / {r.travel_km[MC].toFixed(1)}</Td>
                    <Td>{r.containment_min[NF].toFixed(0)} / {r.containment_min[MC].toFixed(0)}</Td>
                    <Td>{r.ha_saved_per_action[NF].toFixed(1)} / {r.ha_saved_per_action[MC].toFixed(1)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Fold>
      ))}
        </div>
      </section>

      {pooled && (
        <section id="ev-strongest">
          <h2 className="t-title">Against the strongest baseline we could build</h2>
          <p className="mb-2 max-w-[78ch] text-sm text-ink-soft">
            Nearest flame is a simple response, so three more were added and all {pooled.n} fires on real terrain were run under each.
            {greedy && (level
              ? ` The mean area difference (greedy line minus minimum cut) is ${signed(greedy.final_ha.mean)} ha. The 95% interval of ${signed(greedy.final_ha.lo)} to ${signed(greedy.final_ha.hi)} includes zero.`
              : ` Greedy line burns ${Math.abs(greedy.final_ha.mean).toFixed(1)} ha ${greedy.final_ha.mean > 0 ? "more" : "less"} than minimum cut (95 % interval ${signed(greedy.final_ha.lo)} to ${signed(greedy.final_ha.hi)}).`)}
            {greedy && ` It takes ${greedy.actions.mean.toFixed(1)} more actions a fire (${greedy.actions.lo.toFixed(1)} to ${greedy.actions.hi.toFixed(1)}) and contains the fire ${Math.abs(greedy.containment_min.mean).toFixed(0)} minutes ${greedy.containment_min.mean > 0 ? "later" : "sooner"}.`}
            {level && " The clearest gains are in work and time."}
          </p>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Four responses compared">
            <table className="rows min-w-[720px]">
              <thead>
                <tr>
                  <Th left>Response</Th><Th>Area burned, ha</Th><Th>Fires contained</Th><Th>Actions</Th><Th>Travel, km</Th>
                  <Th>Contained after, min</Th><Th>Area more than minimum cut, 95 % interval</Th>
                </tr>
              </thead>
              <tbody>
                {RESPONSES.filter(([key]) => pooled.strategies[key]).map(([key, label]) => {
                  const s = pooled.strategies[key];
                  const d = pooled.ours_vs[key]?.final_ha;
                  return (
                    <tr key={key}>
                      <Td left strong={key === MC}>{label}</Td><Td strong={key === MC}>{s.ha.toFixed(1)}</Td><Td>{Number(s.contained_pct.toFixed(2))} %</Td>
                      <Td>{s.actions.toFixed(1)}</Td><Td>{s.travel_km.toFixed(1)}</Td>
                      <Td>{Number.isFinite(s.containment_min) ? s.containment_min.toFixed(0) : "none"}</Td>
                      <Td>{d ? `${signed(d.mean)} (${signed(d.lo)} to ${signed(d.hi)})` : ""}</Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="t-caption mt-2 max-w-[78ch]">{ev.baselines.note}</p>
          <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Greedy line against minimum cut, by site">
            <table className="rows min-w-[560px] max-w-[760px]">
              <thead>
                <tr>
                  <Th left>Site</Th><Th>Fires</Th><Th>Greedy line, ha</Th><Th>Minimum cut, ha</Th><Th>Greedy line minus minimum cut, 95 % interval</Th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(pooled.by_place).map(([place, b]) => (
                  <tr key={place}>
                    <Td left>{place.charAt(0).toUpperCase() + place.slice(1)}</Td><Td>{b.n}</Td><Td>{b.ha[GL].toFixed(1)}</Td><Td strong>{b.ha[MC].toFixed(1)}</Td>
                    <Td>{signed(b.ours_vs[GL].mean)} ({signed(b.ours_vs[GL].lo)} to {signed(b.ours_vs[GL].hi)})</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="t-caption mt-2 max-w-[78ch]">
            Ground crews walk across country and drive along the mapped roads; every response gets the same roads.
            Ooty, Coonoor and Masinagudi have many roads. Mukurthi has a few tracks and no road.
          </p>
        </section>
      )}

      {growth && (
        <section id="ev-real">
          <h2 className="t-title">Does the fire move the way real fires here did</h2>
          <p className="mb-2 max-w-[78ch] text-sm text-ink-soft">
            {growth.fires_seen_twice} fires were seen by the VIIRS satellite on two passes in a row, about {growth.hours_between_passes.median.toFixed(0)} hours apart.
            How far the later detections lie from the earlier ones says how far the fire moved. Fires that only started nearby are estimated from passes five to nine days later and taken out.
            The {growth.with_weather} with a complete weather record were then run in the simulator from the first pass, under the recorded weather, and measured the same way.
          </p>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Simulator against satellite, by year">
            <table className="rows min-w-[640px]">
              <thead>
                <tr>
                  <Th left>Year</Th><Th>Fires seen twice</Th><Th>Half the later detections within, m: satellite / simulator</Th>
                  <Th>Nine in ten within, m: satellite / simulator</Th><Th>Simulator ÷ satellite, at the half-way mark</Th>
                </tr>
              </thead>
              <tbody>
                {growthYears.map(([year, r]) => (
                  <tr key={year}>
                    <Td left>{year}</Td><Td>{r.fires}</Td>
                    <Td>{metres(r.observed_m.q50)} / {metres(r.simulated_m.q50)}</Td>
                    <Td>{metres(r.observed_m.q90)} / {metres(r.simulated_m.q90)}</Td>
                    <Td strong>{r.simulated_over_observed.q50 == null ? "n/a" : r.simulated_over_observed.q50.toFixed(2)}</Td>
                  </tr>
                ))}
                <tr>
                  <Td left>All years</Td><Td>{growth.all.as_built.fires}</Td>
                  <Td>{metres(growth.all.as_built.observed_m.q50)} / {metres(growth.all.as_built.simulated_m.q50)}</Td>
                  <Td>{metres(growth.all.as_built.observed_m.q90)} / {metres(growth.all.as_built.simulated_m.q90)}</Td>
                  <Td strong>{growth.all.as_built.simulated_over_observed.q50.toFixed(2)}</Td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="t-caption mt-2 max-w-[78ch]">
            The scale is right and the detail is not. The simulated distance hardly changes from year to year; the real one does, and the simulator does not explain why.
            A rate fitted to {growth.fit_years[0]} to {growth.fit_years[1]} ({growth.best_multiplier} times the rate used here) made {growth.test_years[0]} to {growth.test_years[1]} worse
            (misfit {growth.test.as_built.misfit.toFixed(2)} as built, {growth.test.fitted.misfit.toFixed(2)} fitted), so the rate was left alone and the first table was run again at half and at double the rate.
            The real fires may have been fought, a satellite pixel is 375 m across, and terrain away from the four sites is interpolated from 1 km layers
            (on the four sites that changes the burned area by a factor of {growth.terrain_check.ratio_median.toFixed(2)} at the median).
          </p>
          {growth.doubled && real && (
            <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Half and double the spread rate">
              <table className="rows min-w-[720px]">
                <thead>
                  <tr>
                    <Th left>Condition</Th>
                    {growth.halved && <Th>Half the rate, ha: nearest / min cut</Th>}
                    <Th>As built, ha: nearest / min cut</Th><Th>Double the rate, ha: nearest / min cut</Th>
                    <Th>Saved at double the rate, 95 % interval</Th><Th>Contained at double the rate: nearest / min cut</Th>
                  </tr>
                </thead>
                <tbody>
                  {real.rows.map((r) => {
                    const fast = (growth.doubled.rows as CardRow[]).find((x) => x.condition === r.condition);
                    const slow = growth.halved ? (growth.halved.rows as CardRow[]).find((x) => x.condition === r.condition) : undefined;
                    if (!fast) return null;
                    return (
                      <tr key={r.condition}>
                        <Td left>{r.condition_text}</Td>
                        {growth.halved && <Td>{slow ? `${slow.ha[NF].toFixed(1)} / ${slow.ha[MC].toFixed(1)}` : ""}</Td>}
                        <Td>{r.ha[NF].toFixed(1)} / {r.ha[MC].toFixed(1)}</Td>
                        <Td strong>{fast.ha[NF].toFixed(0)} / {fast.ha[MC].toFixed(0)}</Td>
                        <Td>{fast.mincut_vs_nearest.mean.toFixed(0)} ({fast.mincut_vs_nearest.lo.toFixed(0)} to {fast.mincut_vs_nearest.hi.toFixed(0)})</Td>
                        <Td>{Number(fast.contained_pct[NF].toFixed(2))} % / {Number(fast.contained_pct[MC].toFixed(2))} %</Td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <div id="ev-more" className="scroll-mt-4 gap-12 border-t border-edge pt-8 lg:columns-2 [&>section]:mb-9 [&>section]:break-inside-avoid">
        {ev.surprises?.rows?.length > 0 && (
          <section>
            <h3 className="t-section">What a surprise costs</h3>
            <p className="mb-2 text-sm text-ink-soft">
              The same {ev.surprises.rows[0].n} worst-day fires on real terrain, run again with a change two hours in that neither response was told about.
            </p>
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table: surprises">
            <table className="rows">
              <thead><tr><Th left>Surprise</Th><Th>Response</Th><Th>Ha without / with</Th><Th>Extra ha, 95 % interval</Th><Th>Contained</Th></tr></thead>
              <tbody>
                {ev.surprises.rows.flatMap((r: Record<string, { ha_without: number; ha_with: number; contained_pct_with: number; extra_ha: Paired }> & { condition: string; condition_text: string }) =>
                  [[NF, "Nearest flame"], [MC, "Minimum cut"]].map(([k, name], j) => (
                    <tr key={r.condition + k}>
                      <Td left>{j === 0 ? r.condition_text.replace("A worst day, ", "").replace(/^./, (c) => c.toUpperCase()) : ""}</Td>
                      <Td>{name}</Td>
                      <Td strong={k === MC}>{r[k].ha_without.toFixed(1)} / {r[k].ha_with.toFixed(1)}</Td>
                      <Td>{r[k].extra_ha.mean >= 0 ? "+" : ""}{r[k].extra_ha.mean.toFixed(1)} ({r[k].extra_ha.lo.toFixed(1)} to {r[k].extra_ha.hi.toFixed(1)})</Td>
                      <Td>{Number(r[k].contained_pct_with.toFixed(2))} %</Td>
                    </tr>
                  )))}
              </tbody>
            </table>
            </div>
            <p className="t-caption mt-2 max-w-[78ch]">
              Minimum cut plans further ahead, so a surprise costs it something; it re-plans and still ends below nearest flame in both cases.
            </p>
          </section>
        )}

        {ev.risk?.spatial_block && (
          <section>
            <h3 className="t-section">Historical fire detection ranking</h3>
            <p className="mb-2 text-sm text-ink-soft">
              These retrospective tests used weather recorded on the target day, including afternoon wind and total rain.
              We held out a year, then a year and a {ev.risk.spatial_block.block_km} km block together. Live forecast accuracy is unknown.
            </p>
            <table className="rows">
              <thead><tr><Th left>Model</Th><Th>ROC AUC, new year</Th><Th>New year and new place</Th><Th>Fires in riskiest 5 %, new year</Th><Th>New year and new place</Th></tr></thead>
              <tbody>
                {[["gradient boosting", "With recent detections"], ["boosting: without the last days' detections (new-fire risk)", "New-fire risk"]].map(([k, name]) => (
                  <tr key={k}>
                    <Td left>{name}</Td>
                    <Td>{ev.risk.pooled[k].roc_auc.toFixed(3)}</Td><Td strong>{ev.risk.spatial_block.pooled[k].roc_auc.toFixed(3)}</Td>
                    <Td>{(ev.risk.pooled[k].fires_in_top_5pct * 100).toFixed(0)} %</Td><Td strong>{(ev.risk.spatial_block.pooled[k].fires_in_top_5pct * 100).toFixed(0)} %</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            {ev.risk.shap_mean_abs_share && (
              <p className="t-caption mt-2 max-w-[78ch]">
                What moves its predictions most (share of mean absolute SHAP value): {ev.risk.shap_mean_abs_share.slice(0, 5).map(([f, v]: [string, number]) => `${f.replaceAll("_", " ")} ${(v * 100).toFixed(0)} %`).join(", ")}.
              </p>
            )}
          </section>
        )}

        {ev.copilot && (
          <section>
            <h3 className="t-section">Can a language model be trusted with the briefing</h3>
            <p className="mb-2 text-sm text-ink-soft">
              {ev.copilot.situations} incident states from the simulator, each written up by a hosted model (Adaption inference), then every number checked against the state.
            </p>
            <table className="rows">
              <thead><tr><Th left>Writer</Th><Th>Answered</Th><Th>Passed the number check</Th><Th>Mean words</Th><Th>Seconds each</Th></tr></thead>
              <tbody>
                {ev.copilot.rows.map((r: { name: string; passed: number; answered: number; n: number; words: number; seconds: number | null }) => (
                  <tr key={r.name}>
                    <Td left>{r.name}</Td><Td>{r.answered} of {r.n}</Td><Td strong>{r.passed}</Td><Td>{r.words.toFixed(0)}</Td><Td>{r.seconds == null ? "" : r.seconds.toFixed(1)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="t-caption mt-2 max-w-[78ch]">
              An empty answer, or one that fails the check, is never shown: the desk keeps the template text. The check proves each number is in the state, not that it is attached to the right thing. Total cost of this test: {ev.copilot.credits.toFixed(3)} credits.
            </p>
          </section>
        )}

        {ev.fleet?.length > 0 && (
          <section>
            <h3 className="t-section">How many crews does it take</h3>
            <p className="mb-2 text-sm text-ink-soft">Strong wind and a late call-out, 30 fires on generated terrain, one helicopter.</p>
            <table className="rows">
              <thead><tr><Th left>Ground crews</Th><Th>Nearest flame, ha</Th><Th>Minimum cut, ha</Th><Th>Saved, with 95 % interval</Th></tr></thead>
              <tbody>
                {ev.fleet.map((f: { crews: number; nearest_ha: number; mincut_ha: number; mincut_vs_nearest: Paired }) => (
                  <tr key={f.crews}>
                    <Td left>{f.crews}</Td><Td>{f.nearest_ha.toFixed(1)}</Td><Td strong>{f.mincut_ha.toFixed(1)}</Td>
                    <Td>{f.mincut_vs_nearest.mean.toFixed(1)} ({f.mincut_vs_nearest.lo.toFixed(1)} to {f.mincut_vs_nearest.hi.toFixed(1)})</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="t-caption mt-2 max-w-[78ch]">With two crews the interval includes zero: there the two responses cannot be told apart.</p>
          </section>
        )}

        {link?.pooled && (
          <section>
            <h3 className="t-section">Does it matter where the units wait</h3>
            <p className="mb-2 text-sm text-ink-soft">
              {link.pooled.vs_built.n} like-for-like cases started from satellite-recorded fires the risk map never saw, same planner, three stations.
            </p>
            <table className="rows">
              <thead><tr><Th left>Station</Th><Th>Area burned, ha</Th><Th>Distance to the fire, km</Th></tr></thead>
              <tbody>
                {[["built", "Most built-up block"], ["risk", "Placed from the risk map"], ["even", "Centre of the fuel"]].map(([k, name]) => (
                  <tr key={k}>
                    <Td left>{name}</Td><Td strong={k === "even"}>{link.pooled.means[k].ha.toFixed(1)}</Td><Td>{link.pooled.means[k].km.toFixed(1)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="t-caption mt-2 max-w-[78ch]">
              A station placed from the risk map beats the old one by {link.pooled.vs_built.mean.toFixed(1)} ha ({link.pooled.vs_built.lo.toFixed(1)} to{" "}
              {link.pooled.vs_built.hi.toFixed(1)}). Against a plain central station the difference is {link.pooled.vs_even.mean.toFixed(1)} ha ({link.pooled.vs_even.lo.toFixed(1)} to{" "}
              {link.pooled.vs_even.hi.toFixed(1)}){link.pooled.vs_even.lo <= 0 && link.pooled.vs_even.hi >= 0 ? ", which includes zero" : ""}. The gain is from being central, not from the risk map.
            </p>
          </section>
        )}

        {ev.coordination && ev.gap && (
          <section className="min-w-0">
            <h3 className="t-section">How the crews spent their time</h3>
            <p className="my-2 text-sm text-ink-soft">
              Across {ev.coordination.fires} simulated incidents. Duplicate orders count additional units sent to treat the same cell in one step.
              Idle time includes available crews kept in reserve.
            </p>
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Duplicated work and idle time">
              <table className="rows min-w-[480px]">
                <thead><tr>
                  <Th left>Response</Th><Th>Duplicates per fire</Th><Th>Idle share</Th><Th>ha saved per action</Th>
                </tr></thead>
                <tbody>
                  {RESPONSES.filter(([k]) => ev.coordination.responses[k]).map(([k,label]) => {
                    const data = ev.coordination.responses[k];
                    return <tr key={k}><Td left strong={k === MC}>{label}</Td>
                      <Td>{data.doubled_orders.toFixed(2)}</Td><Td>{data.idle_share_pct.toFixed(1)}%</Td>
                      <Td>{data.saved_ha_per_action.toFixed(2)}</Td></tr>;
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-sm text-ink-soft">
              Area saved compares each response with leaving the fire alone. Both line strategies avoided duplicate orders.
              Minimum cut used fewer actions but left a larger share of crew time idle.
            </p>
          </section>
        )}
        {ev.gap && (
          <section>
            <h3 className="t-section">How close was the plan to the best possible?</h3>
            <p className="mt-2 max-w-[68ch] text-sm">
              Before the earliest possible intervention, fires had already burned an average of {ev.gap.floor.floor_ha} ha.
              Our plan reached that lower bound in {ev.gap.floor.responses[MC].at_floor} of {ev.gap.floor.fires} cases.
              The best possible plan on the other fires remains unknown.
            </p>
            <p className="mt-2 text-sm text-ink-soft">
              Exhaustive search solved {ev.gap.exact.solved} of {ev.gap.exact.cases} simplified cases.
              The planner also assigns a cost to work, so a plan with the smallest burned area can take more actions.
            </p>
          </section>
        )}
        {ev.district && (
          <section className="min-w-0">
            <h3 className="t-section">Beyond the four reference sites</h3>
            <p className="my-2 text-sm text-ink-soft">{ev.district.runs.toLocaleString("en")} simulated runs at {ev.district.sites.length} more locations. Mean hectares burned across five conditions at each spread rate.</p>
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table: Beyond the four reference sites">
              <table className="rows min-w-[365px]">
                <thead><tr><Th left>Response</Th><Th>Half</Th><Th>Standard</Th><Th>Double</Th></tr></thead>
                <tbody>{RESPONSES.map(([k, label]) => <tr key={k}>
                  <Td left strong={k === MC}>{label}</Td>
                  {[0.5, 1, 2].map(rate => <Td key={rate}>{ev.district.table.find((r: {strategy: string; condition: string; speed: number}) => r.condition === "all" && r.strategy === k && r.speed === rate)?.ha.toFixed(1) ?? "—"}</Td>)}
                </tr>)}</tbody>
              </table>
            </div>
          </section>
        )}
        {ev.timing && (
          <section>
            <h3 className="t-section">How fast it thinks</h3>
            <table className="rows">
              <tbody>
                <tr><Td left>One re-plan, mean</Td><Td>{ev.timing.plan_ms_mean.toFixed(1)} ms</Td></tr>
                <tr><Td left>One re-plan, slowest seen</Td><Td>{ev.timing.plan_ms_max.toFixed(1)} ms</Td></tr>
                <tr><Td left>A sixteen-hour fire with minimum cut</Td><Td>{ev.timing.run_s[MC].toFixed(2)} s</Td></tr>
              </tbody>
            </table>
            <p className="t-caption mt-2">Measured one run at a time on this laptop&apos;s processor. No graphics card is used.</p>
          </section>
        )}

        {q && (
          <section>
            <h3 className="t-section">Is the data clean</h3>
            <p className="mb-2 text-sm text-ink-soft">Every table and map layer is checked before use. Problems found, by dataset:</p>
            <table className="rows">
              <thead><tr><Th left>Dataset</Th><Th>Rows or cells</Th><Th>Problems</Th></tr></thead>
              <tbody>
                {q.datasets.map((d: { name: string; rows_in: number; problems: number }) => (
                  <tr key={d.name}><Td left>{d.name}</Td><Td>{d.rows_in.toLocaleString("en")}</Td><Td strong={d.problems > 0}>{d.problems.toLocaleString("en")}</Td></tr>
                ))}
              </tbody>
            </table>
            {fi && (
              <p className="t-caption mt-2 max-w-[78ch]">
                The public sources were clean, so the proof that the checks work is a planted-fault test: {Object.values(fi.planted as Record<string, number>).reduce((a, b) => a + b, 0).toLocaleString("en")} known
                faults were put into a table of {fi.rows_planted_into.toLocaleString("en")} rows. After cleaning, {fi.rows_after_cleaning.toLocaleString("en")} rows remained,{" "}
                {fi.values_left_missing} values were left missing, and temperature was within {fi.rmse_of_repaired_table_vs_truth.temperature_2m.toFixed(2)} °C of the original (root mean square).
              </p>
            )}
          </section>
        )}
      </div>

      <section id="ev-not" className="rail">
        <h2 className="t-title">What this does not show</h2>
        <ul className="mt-2 flex max-w-[84ch] list-disc flex-col gap-1.5 pl-5 text-sm">
          {growth
            ? <li>The spread rate is not fitted to real fires. Against satellite records it is the right scale, but it does not explain why fires travelled farther in some years than in others. Ember rules and what a crew can do in ten minutes are assumptions.</li>
            : <li>Nothing is calibrated against real fire behaviour. Spread rates, ember rules and what a crew can do in ten minutes are assumptions.</li>}
          <li>The baselines are ours. The practice of a fire service was not available to compare with.</li>
          <li>Road speeds are assumptions (10, 20 and 30 km/h by class of road, 1.8 km/h on foot), and a crew is assumed to have a vehicle wherever a road is mapped.</li>
          <li>The planner assumes the current wind persists. It re-plans when the wind changes; it does not foresee the change.</li>
          <li>The intervals treat fires as independent. On real terrain they share four sites, so the true uncertainty is wider.</li>
          <li>Results written {ev.written}. Sources: the scorecard files named in data/results/evidence.json.</li>
        </ul>
      </section>
      </div>
    </div>
  );
}
