"use client";

import { Shuffle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import type { Meta, Option, RunRequest } from "@/lib/api";

type Props = {
  meta: Meta;
  value: RunRequest;
  busy: boolean;
  dirty: boolean;
  onChange: (patch: Partial<RunRequest>) => void;
  onRun: () => void;
};

export function Pick({ id, label, options, value, onChange }: { id: string; label: string; options: Option[]; value: string; onChange: (v: string) => void }) {
  const items = options.map((o) => ({ value: o.id, label: o.name }));
  return (
    <div className="min-w-0">
      <label id={`${id}-label`} className="t-label mb-1 block text-[13px] text-ink-soft">{label}</label>
      <Select items={items} value={value} onValueChange={(v) => v && onChange(v as string)}>
        <SelectTrigger aria-labelledby={`${id}-label`} className="h-9 w-full min-w-0 rounded-sm bg-paper [&>span]:truncate">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {items.map((o) => (
            <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function Dial({ label, value, min, max, step = 1, text, onChange }: { label: string; value: number; min: number; max: number; step?: number; text: string; onChange: (v: number) => void }) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between gap-3">
        <span className="t-label text-[13px] text-ink-soft">{label}</span>
        <span className="t-num text-sm">{text}</span>
      </div>
      <Slider
        aria-label={label}
        min={min}
        max={max}
        step={step}
        value={[value]}
        onValueChange={(v) => onChange(Array.isArray(v) ? (v[0] as number) : (v as number))}
      />
    </div>
  );
}

const hour = (h: number) => (h === 0 ? "Off" : `${h} h in`);

/** The sheet's title block: which fire, and what gets thrown at the response. */
export function ScenarioForm({ meta, value, busy, dirty, onChange, onRun }: Props) {
  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => { e.preventDefault(); onRun(); }}
    >
      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="t-label mb-2 text-base">The fire</legend>
        <Pick id="site" label="Place" options={meta.sites} value={value.site} onChange={(site) => onChange({ site })} />
        <Pick id="condition" label="Weather" options={meta.conditions} value={value.condition} onChange={(condition) => onChange({ condition })} />
        <Pick id="ignition" label="Fire starts" options={meta.ignitions} value={value.ignition} onChange={(ignition) => onChange({ ignition })} />
        <div>
          <span className="t-label mb-1 block text-[13px] text-ink-soft">Fire number</span>
          <div className="flex gap-2">
            <input
              type="number"
              min={0}
              max={9999}
              value={value.seed}
              aria-label="Fire number"
              onChange={(e) => onChange({ seed: Math.max(0, Math.min(9999, Number(e.target.value) || 0)) })}
              className="t-num h-9 w-0 min-w-0 flex-1 rounded-sm border border-input bg-paper px-2.5 text-sm"
            />
            <Button type="button" variant="outline" className="h-9 shrink-0 gap-1.5 rounded-sm px-2.5" aria-label="Another fire" onClick={() => onChange({ seed: Math.floor(Math.random() * 500) })}>
              <Shuffle /> Another
            </Button>
          </div>
          <p className="mt-1 text-[12px] leading-snug text-ink-soft">The same number always gives the same fire and weather.</p>
        </div>
      </fieldset>

      <fieldset className="flex min-w-0 flex-col gap-3.5">
        <legend className="t-label mb-2 text-base">The response</legend>
        <Dial label="Ground crews" value={value.crews} min={0} max={8} text={String(value.crews)} onChange={(crews) => onChange({ crews })} />
        <Dial label="Helicopters" value={value.helis} min={0} max={3} text={String(value.helis)} onChange={(helis) => onChange({ helis })} />
        <Pick id="station" label="Units wait at" options={meta.stations} value={value.station} onChange={(station) => onChange({ station })} />
      </fieldset>

      <fieldset className="flex min-w-0 flex-col gap-3.5">
        <legend className="t-label mb-2 text-base">Make it harder</legend>
        <Dial label="Wind turns 90°" value={value.wind_shift_hour} min={0} max={8} step={0.5} text={hour(value.wind_shift_hour)} onChange={(wind_shift_hour) => onChange({ wind_shift_hour })} />
        <Dial label="A crew is withdrawn" value={value.lose_crew_hour} min={0} max={8} step={0.5} text={hour(value.lose_crew_hour)} onChange={(lose_crew_hour) => onChange({ lose_crew_hour })} />
        <Dial label="A second fire starts" value={value.second_fire_hour} min={0} max={8} step={0.5} text={hour(value.second_fire_hour)} onChange={(second_fire_hour) => onChange({ second_fire_hour, second_fire_cell: null })} />
        {value.second_fire_hour > 0 && (
          <p className="text-[12px] leading-snug text-ink-soft">
            {value.second_fire_cell ? `Starting at the cell you clicked (${value.second_fire_cell[0]}, ${value.second_fire_cell[1]}).` : "Click a map to choose where it starts, or leave it to chance."}
          </p>
        )}
      </fieldset>

      <Button type="submit" disabled={busy} className="h-10 rounded-sm text-[15px]">
        {busy ? "Running the three responses" : dirty ? "Run this fire" : "Run again"}
      </Button>
    </form>
  );
}
