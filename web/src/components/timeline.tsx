"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, RotateCcw, StepBack, StepForward } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SeriesMark } from "@/components/desk";
import { clock, compass, ha, STRATEGY_COLOUR, type RunResult, type Scenario } from "@/lib/api";

type Clock = {
  step: number;
  maxStep: number;
  playing: boolean;
  onStep: (s: number) => void;
  onPlay: (p: boolean) => void;
};

/** Play, step and scrub the one shared clock. It sits directly under the map it moves. */
export function Transport({ scenario: sc, step, maxStep, playing, onStep, onPlay, wind = false }: Clock & { scenario: Scenario; wind?: boolean }) {
  const go = (s: number) => { onPlay(false); onStep(Math.max(0, Math.min(maxStep, s))); };
  const w = Math.min(step, sc.wind_speed.length - 1);
  return (
    <div role="group" aria-label="Playback" className="flex flex-wrap items-center gap-x-2 gap-y-0 print:hidden">
      <Button
        onClick={() => {
          if (!playing && step >= maxStep) onStep(0);
          onPlay(!playing);
        }}
        className="w-[5.5rem]"
      >
        {playing ? <Pause aria-hidden /> : <Play aria-hidden />}
        {playing ? "Pause" : "Play"}
      </Button>
      <span className="flex">
        <Button variant="ghost" size="icon" disabled={step === 0} onClick={() => go(0)} aria-label="Back to the start" title="Back to the start"><RotateCcw /></Button>
        <Button variant="ghost" size="icon" disabled={step === 0} onClick={() => go(step - 1)} aria-label={`Back ${sc.dt_min} minutes`} title={`Back ${sc.dt_min} minutes`}><StepBack /></Button>
        <Button variant="ghost" size="icon" disabled={step >= maxStep} onClick={() => go(step + 1)} aria-label={`Forward ${sc.dt_min} minutes`} title={`Forward ${sc.dt_min} minutes`}><StepForward /></Button>
      </span>
      <p className="t-figure ml-auto min-w-[6.5rem] text-right text-lg whitespace-nowrap sm:order-last">
        <span className="sr-only">Time after the fire starts: </span>+{clock(step, sc.dt_min)}
      </p>
      <input
        type="range" min={0} max={maxStep} value={step} onChange={(e) => go(Number(e.target.value))}
        aria-label="Time after the fire starts" aria-valuetext={clock(step, sc.dt_min)}
        className="h-9 min-w-24 cursor-pointer accent-ink max-sm:w-full sm:flex-1"
      />
      {wind && (
        <p className="flex items-center gap-1.5 text-sm text-ink-soft max-sm:w-full sm:order-last sm:pl-3">
          <svg width="18" height="18" viewBox="-9 -9 18 18" aria-hidden><path d="M0 7 L0 -7 M-3.5 -3 L0 -7 L3.5 -3" transform={`rotate(${sc.wind_from[w] + 180})`} fill="none" stroke="var(--ink)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
          <span>Wind <span className="t-num text-ink">{sc.wind_speed[w].toFixed(1)} m/s</span> from the {compass(sc.wind_from[w])}</span>
        </p>
      )}
    </div>
  );
}

const M = { top: 22, right: 132, bottom: 28, left: 40 };
const H = 216;

function niceTicks(max: number): number[] {
  const raw = max / 4;
  const pow = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-9))));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = 0; v <= max + 1e-9; v += step) out.push(v);
  return out;
}

/** Area burned against time for the responses, on one axis, with the shared clock. Drag across it to move the clock. */
export function TrendChart({ result, step, maxStep, showNone, onStep, onPlay }: Omit<Clock, "playing"> & { result: RunResult; showNone: boolean }) {
  const { scenario: sc, runs } = result;
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, Math.floor(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const shown = useMemo(() => runs.filter((r) => showNone || r.key !== "none"), [runs, showNone]);
  const narrow = width < 520;
  const right = narrow ? 12 : M.right;
  const iw = width - M.left - right;
  const ih = H - M.top - M.bottom;
  const yMax = Math.max(1, ...shown.map((r) => r.burned_ha[r.burned_ha.length - 1])) * 1.06;
  const x = (s: number) => M.left + (s / maxStep) * iw;
  const y = (v: number) => M.top + ih - (v / yMax) * ih;
  const at = (r: (typeof runs)[number], s: number) => r.burned_ha[Math.min(s, r.burned_ha.length - 1)];
  const ticks = niceTicks(yMax / 1.06);
  const hours = Array.from({ length: Math.floor((maxStep * sc.dt_min) / 60 / 2) + 1 }, (_, i) => i * 2);

  function stepAt(clientX: number): number {
    const box = wrap.current!.getBoundingClientRect();
    return Math.round(Math.min(1, Math.max(0, (clientX - box.left - M.left) / iw)) * maxStep);
  }

  // Direct labels at the line ends, nudged apart so they never sit on each other.
  const ends = shown
    .map((r) => ({ r, y: y(r.burned_ha[r.burned_ha.length - 1]) }))
    .sort((a, b) => a.y - b.y);
  // From the lowest up: each keeps its place unless the one below needs the room.
  let floor = M.top + ih - 12;
  for (let i = ends.length - 1; i >= 0; i--) { ends[i].y = Math.max(M.top + 4 + i * 34, Math.min(ends[i].y, floor)); floor = ends[i].y - 34; }

  const cursor = hover ?? step;

  return (
    <section aria-label="Area burned over time" className="min-w-0">
      <h3 className="t-section">Area burned over time</h3>
      <div ref={wrap} className="mt-1 touch-pan-y select-none">
        <svg
          width={width}
          height={H}
          role="img"
          aria-label={`Hectares burned over time. ${shown.map((r) => `${r.name}: ${ha(at(r, step))} at ${clock(step, sc.dt_min)}, ${ha(r.burned_ha[r.burned_ha.length - 1])} at the end`).join(". ")}.`}
          onPointerMove={(e) => {
            setHover(stepAt(e.clientX));
            if (e.buttons === 1) { onPlay(false); onStep(stepAt(e.clientX)); }
          }}
          onPointerDown={(e) => { onPlay(false); onStep(stepAt(e.clientX)); }}
          onPointerLeave={() => setHover(null)}
          className="block cursor-ew-resize"
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + iw} y1={y(t)} y2={y(t)} stroke="var(--rule)" strokeWidth={t === 0 ? 1.2 : 0.7} />
              <text x={M.left - 8} y={y(t) + 4} textAnchor="end" fontSize="12" fill="var(--ink-soft)" className="t-num">{t}</text>
            </g>
          ))}
          <text x={2} y={M.top - 9} fontSize="12" fill="var(--ink-soft)">Hectares</text>
          {hours.map((h) => (
            <text key={h} x={x((h * 60) / sc.dt_min)} y={H - 10} textAnchor="middle" fontSize="12" fill="var(--ink-soft)" className="t-num">
              {h} h
            </text>
          ))}

          {/* Things that happen during the fire, as ticks on the time axis. */}
          {sc.dispatch_delay > 0 && (
            <g>
              <line x1={x(sc.dispatch_delay)} x2={x(sc.dispatch_delay)} y1={M.top} y2={M.top + ih} stroke="var(--ink)" strokeDasharray="2 4" strokeWidth="1" />
              <text x={x(sc.dispatch_delay) + 8} y={M.top + 10} fontSize="12" fill="var(--ink)">Units leave the station</text>
            </g>
          )}
          {sc.notes.map((n, i) => (
            <g key={i}>
              <line x1={x(n.step)} x2={x(n.step)} y1={M.top} y2={M.top + ih} stroke="var(--flame)" strokeDasharray="2 4" strokeWidth="1.2" />
              <text x={x(n.step) + 8} y={M.top + 26 + i * 15} fontSize="12" fill="var(--ink)">{n.text}</text>
            </g>
          ))}

          {shown.map((r) => {
            const d = r.burned_ha.map((v, s) => `${s === 0 ? "M" : "L"}${x(s).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
            const last = r.burned_ha.length - 1;
            return (
              <g key={r.key}>
                <path d={d} fill="none" stroke={STRATEGY_COLOUR[r.key]} strokeWidth={2} strokeDasharray={r.key === "none" ? "5 4" : undefined} strokeLinejoin="round" />
                {last < maxStep && (
                  <line x1={x(last)} x2={x(maxStep)} y1={y(r.burned_ha[last])} y2={y(r.burned_ha[last])} stroke={STRATEGY_COLOUR[r.key]} strokeWidth={1} strokeOpacity={0.45} />
                )}
                {r.contained_step != null && (
                  <g transform={`translate(${x(r.contained_step)},${y(at(r, r.contained_step))})`}>
                    <circle r="5" fill="var(--paper)" stroke={STRATEGY_COLOUR[r.key]} strokeWidth="2" />
                    <path d="M-2.2 0 L-0.6 1.8 L2.4 -1.8" fill="none" stroke={STRATEGY_COLOUR[r.key]} strokeWidth="1.4" />
                  </g>
                )}
                <circle cx={x(Math.min(cursor, maxStep))} cy={y(at(r, cursor))} r="4" fill={STRATEGY_COLOUR[r.key]} stroke="var(--paper)" strokeWidth="2" />
              </g>
            );
          })}

          {!narrow && ends.map(({ r, y: ly }) => (
            <g key={r.key} transform={`translate(${M.left + iw + 10},${ly})`}>
              <line x1="0" x2="14" y1="-4" y2="-4" stroke={STRATEGY_COLOUR[r.key]} strokeWidth="2" strokeDasharray={r.key === "none" ? "5 4" : undefined} />
              <text x="20" y="0" fontSize="13" fill="var(--ink)" className="t-label">{r.name}</text>
              <text x="20" y="15" fontSize="12" fill="var(--ink-soft)" className="t-num">{ha(r.burned_ha[r.burned_ha.length - 1])} ha</text>
            </g>
          ))}

          {/* The shared clock. */}
          <line x1={x(step)} x2={x(step)} y1={M.top - 4} y2={M.top + ih} stroke="var(--ink)" strokeWidth="1.5" />
          <path d={`M${x(step) - 5},${M.top - 10} h10 l-5,7 z`} fill="var(--ink)" />
          {hover != null && hover !== step && (
            <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={M.top + ih} stroke="var(--ink)" strokeWidth="1" strokeOpacity="0.35" />
          )}
        </svg>
      </div>

      <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[0.8125rem] text-ink-soft">
        {shown.map((r) => (
          <li key={r.key} className="flex items-center gap-1.5">
            <SeriesMark k={r.key} />
            <span className="text-ink">{r.name}</span>
            <span className="t-num">{ha(at(r, cursor))} ha at +{clock(Math.min(cursor, maxStep), sc.dt_min)}</span>
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden><circle r="5" fill="var(--paper)" stroke="var(--ink)" strokeWidth="1.6" /><path d="M-2.2 0 L-0.6 1.8 L2.4 -1.8" fill="none" stroke="var(--ink)" strokeWidth="1.3" /></svg>
          Contained
        </li>
      </ul>
    </section>
  );
}
