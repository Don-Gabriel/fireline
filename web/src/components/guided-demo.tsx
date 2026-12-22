"use client";

import { useRef, useState } from "react";
import { ArrowLeft, ArrowRight, CirclePlay, RotateCcw, X } from "lucide-react";
import { getSheet } from "@/lib/api";
import { drawBase } from "@/lib/mapdraw";
import replay from "@/lib/coonoor.json";

const stages = [
  { name: "First report", heading: "Smoke near Coonoor", wind: "8 m/s from east", turn: 180,
    text: "Four ground crews and a helicopter will set out in an hour. The desk assigns five cells to the Coonoor crew on the western side." },
  { name: "Wind shift", heading: "The wind turns northward", wind: "6 m/s from south", turn: -90,
    text: "A new wind report changes the projected spread. The crew still has five cells to treat, but the work shifts north." },
  { name: "Crew delay", heading: "Coonoor needs 30 more minutes", wind: "6 m/s from south", turn: -90,
    text: "The desk cuts Coonoor’s assignment to two cells on the eastern edge. The revised plan now projects one more hectare burned." },
];

export function GuidedDemo({ onEvidence }: { onEvidence: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const terrain = useRef<HTMLCanvasElement>(null);
  const [index, setIndex] = useState(0);
  const [mapStatus, setMapStatus] = useState<"idle" | "loading" | "ready" | "failed">("idle");
  const stage = stages[index];
  const frame = replay.frames[index];
  const last = index === stages.length - 1;
  const x = (col: number) => (col - replay.origin[1] + 10) * 40;
  const y = (row: number) => (row - replay.origin[0] + 6) * 40;

  async function open() {
    setIndex(0);
    dialog.current?.showModal();
    if (dialog.current) dialog.current.scrollTop = 0;
    if (mapStatus === "ready" || mapStatus === "loading") return;
    setMapStatus("loading");
    try {
      const sheet = await getSheet(replay.lat, replay.lon);
      // Keep place labels clear of the compass and the cropped eastern edge.
      const places = sheet.places?.filter((p) => x(p.col) < 380 && y(p.row) > 80);
      const base = drawBase({ ...sheet, places }, 40);
      terrain.current?.getContext("2d")?.drawImage(base, x(0), y(0));
      setMapStatus("ready");
    } catch {
      setMapStatus("failed");
    }
  }

  return (
    <>
      <button type="button" onClick={open} aria-haspopup="dialog"
        className="ml-auto flex min-h-11 items-center gap-2 rounded-md bg-[var(--ember)] px-3 text-sm font-bold text-ink hover:bg-white sm:px-5 print:hidden">
        <CirclePlay size={18} aria-hidden /> Guided demo
      </button>
      <dialog ref={dialog} aria-labelledby="demo-title" onKeyDown={(e) => e.stopPropagation()}
        className="demo-dialog m-auto max-h-[94dvh] w-[min(1000px,96vw)] max-w-none overflow-y-auto rounded-xl bg-paper text-ink shadow-2xl backdrop:bg-ink/70">
        <div className="flex items-center justify-between gap-2 bg-ink px-4 py-2 text-white sm:px-6">
          <h2 id="demo-title" className="font-semibold">Coonoor · Simulated incident replay</h2>
          <button type="button" className="grid size-11 shrink-0 place-items-center rounded-md hover:bg-white/15" aria-label="Close demo" onClick={() => dialog.current?.close()}><X /></button>
        </div>
        <div role="group" aria-label="Reports" className="grid grid-cols-3 border-b border-rule">
          {stages.map((s, i) => (
            <button key={s.name} type="button" aria-pressed={i === index} onClick={() => setIndex(i)}
              className="min-h-16 border-b-[3px] border-transparent px-1 py-2 text-sm font-semibold text-ink-soft hover:bg-secondary aria-pressed:border-flame aria-pressed:bg-white aria-pressed:text-ink sm:text-base">
              <span className="block text-xs font-medium tabular-nums">+{replay.frames[i].minute} min</span>{s.name}
            </button>
          ))}
        </div>
        <div className="grid items-center gap-4 p-4 sm:p-6 md:grid-cols-[1.35fr_1fr] md:gap-7">
          <figure>
            <div className="relative overflow-hidden rounded-md border border-rule bg-sheet">
              <canvas ref={terrain} width={640} height={440} aria-hidden className="block w-full" />
              <svg viewBox="0 0 640 440" className="absolute inset-0 size-full" role="img"
                aria-label={`North up. Projected burned area ${frame.area} ha. Coonoor assigned ${frame.crew.length} cells.`}>
                <defs><pattern id="demo-grid" width="40" height="40" patternUnits="userSpaceOnUse">
                  <path d="M40 0H0V40" fill="none" stroke="var(--ink)" opacity=".18" />
                </pattern></defs>
                <rect width="640" height="440" fill="url(#demo-grid)" />
                {frame.burn.map(([r, c]) => <rect key={r+"-"+c} x={x(c)} y={y(r)} width={40} height={40} fill="var(--flame)" opacity=".86" />)}
                {frame.others.map(([r, c]) => <circle key={r+"-"+c} cx={x(c)+20} cy={y(r)+20} r={7} fill="var(--ink)" stroke="white" strokeWidth={2} />)}
                {frame.crew.map(([r, c]) => <rect key={r+"-"+c} x={x(c)+6} y={y(r)+6} width={28} height={28} rx={5} fill="var(--s-mincut)" stroke="white" strokeWidth={4} />)}
                <g transform={`translate(55 54) rotate(${stage.turn})`}>
                  <circle r={34} fill="var(--ink)" />
                  <path d="M-18 0H17M3 -14L17 0L3 14" fill="none" stroke="white" strokeWidth={5} />
                </g>
                <text x="616" y="48" textAnchor="end" fill="var(--ink)" fontSize={26} fontWeight="bold">N ↑</text>
              </svg>
              <div className="absolute bottom-2 left-2 rounded bg-paper/95 px-2 py-1 text-xs font-semibold">{stage.wind}</div>
            </div>
            <figcaption className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
              <span><b className="text-s-mincut">■</b> Coonoor tasks</span><span>● Other tasks</span><span><b className="text-flame">■</b> Projected burn</span>
              <span className="w-full text-ink-soft">100 m per cell · {mapStatus === "failed" ? "Terrain unavailable. Showing the simulation grid." : "Example roster · Very dry fuel"}</span>
            </figcaption>
          </figure>
          <div aria-live="polite" aria-atomic="true">
            <h3 className="t-title text-xl sm:text-2xl">{stage.heading}</h3>
            <p className="mt-3 text-[15px] leading-relaxed text-ink-soft">{stage.text}</p>
            <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-rule pt-4">
              <div><dt className="text-sm">Projected burn</dt><dd className="t-figure mt-1 text-3xl">{frame.area} ha</dd></div>
              <div><dt className="text-sm">Coonoor tasks</dt><dd className="t-figure mt-1 text-3xl text-s-mincut">{frame.crew.length} cells</dd></div>
            </dl>
          </div>
        </div>
        <div className="sticky bottom-0 flex items-center justify-between gap-2 border-t border-rule bg-paper p-3 sm:px-6">
          <button type="button" disabled={!index} onClick={() => setIndex(index - 1)} className="flex min-h-11 items-center gap-1 px-2 text-sm font-semibold disabled:opacity-40"><ArrowLeft size={16}/> Back</button>
          {last && <button type="button" onClick={() => setIndex(0)} className="grid size-11 place-items-center" aria-label="Replay from start"><RotateCcw size={18}/></button>}
          <button type="button" className="flex min-h-11 items-center gap-2 rounded-md bg-ink px-3 text-sm font-semibold text-white hover:bg-s-mincut sm:px-5"
            onClick={() => { if (last) { dialog.current?.close(); onEvidence(); window.scrollTo(0, 0); } else setIndex(index + 1); }}>
            {last ? "See the evidence" : index === 0 ? "Apply wind report" : "Apply crew delay"} <ArrowRight size={16} />
          </button>
        </div>
      </dialog>
    </>
  );
}
