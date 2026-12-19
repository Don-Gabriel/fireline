"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clock, compass, ha, STRATEGY_COLOUR, type RunResult } from "@/lib/api";

type Props = {
  result: RunResult;
  step: number;
  maxStep: number;
  playing: boolean;
  showNone: boolean;
  onStep: (s: number) => void;
  onPlay: (p: boolean) => void;
};

const M = { top: 18, right: 128, bottom: 30, left: 44 };
const H = 232;

function niceTicks(max: number): number[] {
  const raw = max / 4;
  const pow = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-9))));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = 0; v <= max + 1e-9; v += step) out.push(v);
  return out;
}

/** Area burned against time for the three responses, on one axis, with the shared clock. */
export function Timeline({ result, step, maxStep, playing, showNone, onStep, onPlay }: Props) {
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
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 36) ends[i].y = ends[i - 1].y + 36;
  const overflow = ends.length ? ends[ends.length - 1].y - (M.top + ih - 12) : 0;
  if (overflow > 0) ends.forEach((e) => (e.y -= overflow));

  const cursor = hover ?? step;
  const ws = sc.wind_speed[Math.min(cursor, sc.wind_speed.length - 1)];
  const wf = sc.wind_from[Math.min(cursor, sc.wind_from.length - 1)];

  return (
    <section aria-label="Timeline">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            onClick={() => {
              if (!playing && step >= maxStep) onStep(0);
              onPlay(!playing);
            }}
            aria-label={playing ? "Pause" : "Play"}
            className="h-9 w-24 gap-1.5"
          >
            {playing ? <Pause /> : <Play />}
            {playing ? "Pause" : "Play"}
          </Button>
          <Button size="sm" variant="outline" className="h-9" onClick={() => { onPlay(false); onStep(0); }} aria-label="Back to the start">
            <RotateCcw />
          </Button>
        </div>
        <p className="t-figure text-[1.6rem]">{clock(step, sc.dt_min)}</p>
        <p className="t-label text-sm text-ink-soft">after the fire starts</p>
        <p className="t-label ml-auto flex items-center gap-2 text-sm">
          <svg width="22" height="22" viewBox="-11 -11 22 22" aria-hidden className="shrink-0">
            <circle r="10" fill="none" stroke="var(--rule)" />
            <g transform={`rotate(${wf + 180})`}>
              <path d="M0 7 L0 -7 M-3.5 -3 L0 -7 L3.5 -3" fill="none" stroke="var(--ink)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            </g>
          </svg>
          <span>
            Wind <span className="t-num">{ws.toFixed(1)}</span> m/s from the {compass(wf)}
          </span>
        </p>
      </div>

      <div ref={wrap} className="mt-2 touch-none select-none">
        <svg
          width={width}
          height={H}
          role="img"
          aria-label="Area burned over time under each response"
          onPointerMove={(e) => {
            setHover(stepAt(e.clientX));
            if (e.buttons === 1) { onPlay(false); onStep(stepAt(e.clientX)); }
          }}
          onPointerDown={(e) => { onPlay(false); onStep(stepAt(e.clientX)); }}
          onPointerLeave={() => setHover(null)}
          className="cursor-ew-resize"
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + iw} y1={y(t)} y2={y(t)} stroke="var(--rule)" strokeWidth={t === 0 ? 1.2 : 0.7} />
              <text x={M.left - 8} y={y(t) + 4} textAnchor="end" fontSize="12" fill="var(--ink-soft)" className="t-num">{t}</text>
            </g>
          ))}
          <text x={M.left - 36} y={M.top - 6} fontSize="12" fill="var(--ink-soft)">Hectares burned</text>
          {hours.map((h) => (
            <text key={h} x={x((h * 60) / sc.dt_min)} y={H - 10} textAnchor="middle" fontSize="12" fill="var(--ink-soft)" className="t-num">
              {h} h
            </text>
          ))}

          {/* Things that happen during the fire, as ticks on the time axis. */}
          {sc.dispatch_delay > 0 && (
            <g>
              <line x1={x(sc.dispatch_delay)} x2={x(sc.dispatch_delay)} y1={M.top} y2={M.top + ih} stroke="var(--ink)" strokeDasharray="2 4" strokeWidth="1" />
              <text x={x(sc.dispatch_delay) + 5} y={M.top + 10} fontSize="12" fill="var(--ink)">Units leave the station</text>
            </g>
          )}
          {sc.notes.map((n, i) => (
            <g key={i}>
              <line x1={x(n.step)} x2={x(n.step)} y1={M.top} y2={M.top + ih} stroke="var(--flame)" strokeDasharray="2 4" strokeWidth="1.2" />
              <text x={x(n.step) + 5} y={M.top + 26 + i * 15} fontSize="12" fill="var(--ink)">{n.text}</text>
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

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-ink-soft">
        {shown.map((r) => (
          <span key={r.key} className="flex items-center gap-1.5">
            <svg width="18" height="6" aria-hidden><line x1="0" x2="18" y1="3" y2="3" stroke={STRATEGY_COLOUR[r.key]} strokeWidth="2" strokeDasharray={r.key === "none" ? "5 4" : undefined} /></svg>
            <span className="text-ink">{r.name}</span>
            <span className="t-num">{ha(at(r, cursor))} ha at {clock(Math.min(cursor, maxStep), sc.dt_min)}</span>
          </span>
        ))}
        <span className="flex items-center gap-1.5">
          <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden><circle r="5" fill="var(--paper)" stroke="var(--ink)" strokeWidth="1.6" /><path d="M-2.2 0 L-0.6 1.8 L2.4 -1.8" fill="none" stroke="var(--ink)" strokeWidth="1.3" /></svg>
          Contained
        </span>
      </div>
      <input
        type="range"
        min={0}
        max={maxStep}
        value={step}
        onChange={(e) => { onPlay(false); onStep(Number(e.target.value)); }}
        aria-label="Time after the fire starts"
        aria-valuetext={clock(step, sc.dt_min)}
        className="sr-only"
      />
    </section>
  );
}
