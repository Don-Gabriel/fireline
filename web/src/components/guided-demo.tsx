"use client";

import { useImperativeHandle, useRef, useState, type Ref } from "react";
import { ArrowLeft, ArrowRight, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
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

export type DemoHandle = { open: () => void };

export function GuidedDemo({ ref, onEvidence }: { ref: Ref<DemoHandle>; onEvidence: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const terrain = useRef<HTMLCanvasElement>(null);
  const [index, setIndex] = useState(0);
  const [mapStatus, setMapStatus] = useState<"idle" | "loading" | "ready" | "failed">("idle");
  const stage = stages[index];
  const frame = replay.frames[index];
  const before = index ? replay.frames[index - 1] : null;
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

  useImperativeHandle(ref, () => ({ open: () => void open() }));

  return (
    <>
      <dialog ref={dialog} aria-labelledby="demo-title" onKeyDown={(e) => e.stopPropagation()}
        className="demo-dialog m-auto max-h-[96dvh] w-[min(1080px,96vw)] max-w-none overflow-y-auto rounded-2xl bg-paper text-ink shadow-2xl backdrop:bg-ink/75">
        <div className="on-navy bg-ink text-white">
          <div className="flex items-center justify-between gap-2 px-4 pt-1.5 sm:px-6">
            <h2 id="demo-title" className="text-[0.9375rem] font-semibold">Coonoor, simulated incident replay</h2>
            <button type="button" className="grid size-11 shrink-0 place-items-center rounded-md hover:bg-navy" aria-label="Close demo" onClick={() => dialog.current?.close()}><X /></button>
          </div>
          <div role="group" aria-label="Reports" className="grid grid-cols-3 sm:px-2">
            {stages.map((s, i) => (
              <button key={s.name} type="button" aria-pressed={i === index} onClick={() => setIndex(i)}
                className="min-h-14 px-2 py-1.5 text-left text-sm font-medium text-white/80 transition-colors duration-150 hover:bg-navy aria-pressed:bg-navy aria-pressed:font-semibold aria-pressed:text-white aria-pressed:shadow-[inset_0_-3px_0_var(--ember)] sm:px-4 sm:text-base">
                <span className="t-num block text-[0.8125rem] font-normal text-white/75">+{replay.frames[i].minute} min</span>{s.name}
              </button>
            ))}
          </div>
        </div>
        <div className="grid items-start gap-5 p-4 sm:p-6 md:grid-cols-[1.55fr_1fr] md:gap-7">
          <figure>
            <div className="relative overflow-hidden bg-sheet outline outline-1 outline-ink">
              <canvas ref={terrain} width={640} height={440} aria-hidden className="block w-full" />
              <svg viewBox="0 0 640 440" className="absolute inset-0 size-full" role="img"
                aria-label={`North up. Projected burned area ${frame.area} ha. Coonoor assigned ${frame.crew.length} cells.`}>
                <defs><pattern id="demo-grid" width="40" height="40" patternUnits="userSpaceOnUse">
                  <path d="M40 0H0V40" fill="none" stroke="var(--ink)" opacity=".18" />
                </pattern></defs>
                <rect width="640" height="440" fill="url(#demo-grid)" />
                {frame.burn.map(([r, c]) => <rect key={r+"-"+c} x={x(c)} y={y(r)} width={40} height={40} fill="var(--flame)" opacity=".86" />)}
                {frame.others.map(([r, c]) => <circle key={r+"-"+c} cx={x(c)+20} cy={y(r)+20} r={7} fill="var(--ink)" stroke="white" strokeWidth={2} />)}
                {frame.crew.map(([r, c]) => <rect key={r+"-"+c} x={x(c)+6} y={y(r)+6} width={28} height={28} rx={3} fill="var(--s-mincut)" stroke="white" strokeWidth={4} />)}
                <g transform={`translate(52 52) rotate(${stage.turn})`}>
                  <circle r={32} fill="var(--ink)" />
                  <path d="M-17 0H16M3 -13L16 0L3 13" fill="none" stroke="white" strokeWidth={4.5} strokeLinecap="round" strokeLinejoin="round" />
                </g>
                <text x="616" y="44" textAnchor="end" fill="var(--ink)" stroke="white" strokeWidth={5} paintOrder="stroke" fontSize={24} fontWeight="bold">N ↑</text>
              </svg>
            </div>
            <figcaption className="mt-2 text-[0.8125rem] leading-5">
              <ul className="flex flex-wrap gap-x-4">
                <li className="flex items-center gap-1.5"><span aria-hidden className="swatch size-3.5 rounded-[2px] bg-s-mincut outline outline-1 outline-edge outline-offset-1" />Coonoor tasks</li>
                <li className="flex items-center gap-1.5"><span aria-hidden className="swatch size-3 rounded-full bg-ink" />Other tasks</li>
                <li className="flex items-center gap-1.5"><span aria-hidden className="swatch size-3.5 bg-flame" />Projected burn</li>
              </ul>
              <p className="text-ink-soft">100 m per cell. {mapStatus === "failed" ? "Terrain unavailable. Showing the simulation grid." : "Example roster, very dry fuel."}</p>
            </figcaption>
          </figure>
          <div aria-live="polite" aria-atomic="true">
            <h3 className="t-title">{stage.heading}</h3>
            <p className="mt-1 text-sm font-semibold">Wind {stage.wind}</p>
            <p className="mt-2 text-[0.9375rem] leading-relaxed">{stage.text}</p>
            <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-edge pt-3">
              <div><dt className="text-sm">Projected burn</dt><dd className="t-figure mt-1 text-3xl">{frame.area} ha</dd>
                <dd className="t-caption min-h-[18px]">{before ? `Was ${before.area} ha` : ""}</dd></div>
              <div><dt className="text-sm">Coonoor tasks</dt><dd className="t-figure mt-1 text-3xl">{frame.crew.length} cells</dd>
                <dd className="t-caption min-h-[18px]">{before ? `Was ${before.crew.length} cells` : ""}</dd></div>
            </dl>
            {last && <p className="t-caption mt-3">The crew gets fewer cells because it arrives later. The projected burn rises.</p>}
          </div>
        </div>
        <div className="sticky bottom-0 flex items-center justify-between gap-2 border-t border-rule bg-paper p-3 sm:px-6">
          <Button type="button" variant="ghost" size="lg" disabled={!index} onClick={() => setIndex(index - 1)}><ArrowLeft aria-hidden /> Back</Button>
          {last && <Button type="button" variant="ghost" size="lg" onClick={() => setIndex(0)} aria-label="Replay from start"><RotateCcw aria-hidden /><span className="max-sm:hidden">Replay</span></Button>}
          <Button type="button" size="lg"
            onClick={() => { if (last) { dialog.current?.close(); onEvidence(); } else setIndex(index + 1); }}>
            {last ? "See the evidence" : index === 0 ? "Apply wind report" : "Apply crew delay"} <ArrowRight aria-hidden />
          </Button>
        </div>
      </dialog>
    </>
  );
}
