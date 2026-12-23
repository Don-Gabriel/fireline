// Drawing the map sheet on a canvas: terrain once, then the fire and the response for a moment in time.
import type { District, Run, Scenario, SiteLayers } from "./api";

// Land-cover tints in the order of the API's cover classes
// (tree, shrub, grass, crop, built-up, bare, water, wetland). Soft, as on a printed sheet.
const COVER_TINT = ["#c7d8bb", "#d7dcbb", "#e7e4c2", "#efe5c8", "#e6c8c2", "#e9e5da", "#bcd5e6", "#cddfd9"];
export const COVER_LABEL = ["Tree cover", "Shrubland", "Grassland", "Cropland", "Built-up", "Bare ground", "Water", "Wetland"];

const INK = "#14233a";
const CONTOUR = "#9a7b5b";
const FLAME = "#f0501e";
const EMBER = "#ffc247";
const CHAR = "#3b3632";
const MINCUT = "#1f5fbf";

function hex(c: string): [number, number, number] {
  return [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)];
}

function niceInterval(range: number): number {
  for (const step of [5, 10, 20, 25, 50, 100, 200, 250]) if (range / step <= 14) return step;
  return 500;
}

/** Terrain: cover tints, hillshade, contours, settlements. Drawn once per site at `px` pixels a cell. */
export function drawBase(layers: SiteLayers, px: number): HTMLCanvasElement {
  const { rows, cols, elevation: z, cover, built } = layers;
  const cv = document.createElement("canvas");
  cv.width = cols * px;
  cv.height = rows * px;
  const g = cv.getContext("2d")!;
  const tints = COVER_TINT.map(hex);
  const at = (r: number, c: number) => z[Math.min(Math.max(r, 0), rows - 1) * cols + Math.min(Math.max(c, 0), cols - 1)];
  // Hillshade with the light from the north-west, as on a printed relief map.
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const dzx = (at(r, c + 1) - at(r, c - 1)) / 200;
      const dzy = (at(r + 1, c) - at(r - 1, c)) / 200;
      const shade = Math.max(-1, Math.min(1, (dzx + dzy) * 1.6)); // + = faces south-east (shadow)
      const t = tints[cover[r * cols + c]] ?? tints[5];
      const k = shade > 0 ? 1 - 0.22 * shade : 1 - 0.1 * shade;
      g.fillStyle = `rgb(${Math.min(255, t[0] * k)},${Math.min(255, t[1] * k)},${Math.min(255, t[2] * k)})`;
      g.fillRect(c * px, r * px, px, px);
    }
  }
  // Settlements: the pink of built-up ground, stronger where denser, with a fine ink outline.
  for (let i = 0; i < built.length; i++) {
    if (built[i] >= 0.15) {
      const r = Math.floor(i / cols), c = i % cols;
      g.fillStyle = `rgba(196, 96, 96, ${Math.min(0.6, 0.15 + built[i] * 0.6)})`;
      g.fillRect(c * px, r * px, px, px);
    }
  }
  // Contours by marching squares on cell centres.
  let lo = Infinity, hi = -Infinity;
  for (const v of z) { if (v < lo) lo = v; if (v > hi) hi = v; }
  const step = niceInterval(hi - lo);
  for (let level = Math.ceil(lo / step) * step; level <= hi; level += step) {
    const index = Math.round(level / step) % 5 === 0;
    g.strokeStyle = CONTOUR;
    g.globalAlpha = index ? 0.75 : 0.42;
    g.lineWidth = index ? Math.max(1, px * 0.14) : Math.max(0.6, px * 0.08);
    g.beginPath();
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const a = z[r * cols + c], b = z[r * cols + c + 1], d = z[(r + 1) * cols + c], e = z[(r + 1) * cols + c + 1];
        const pts: [number, number][] = [];
        const x0 = (c + 0.5) * px, y0 = (r + 0.5) * px;
        if ((a < level) !== (b < level)) pts.push([x0 + ((level - a) / (b - a)) * px, y0]);
        if ((b < level) !== (e < level)) pts.push([x0 + px, y0 + ((level - b) / (e - b)) * px]);
        if ((d < level) !== (e < level)) pts.push([x0 + ((level - d) / (e - d)) * px, y0 + px]);
        if ((a < level) !== (d < level)) pts.push([x0, y0 + ((level - a) / (d - a)) * px]);
        for (let k = 0; k + 1 < pts.length; k += 2) {
          g.moveTo(pts[k][0], pts[k][1]);
          g.lineTo(pts[k + 1][0], pts[k + 1][1]);
        }
      }
    }
    g.stroke();
  }
  g.globalAlpha = 1;
  if (layers.road) drawRoads(g, layers.road, rows, cols, px);
  if (layers.places) drawPlaces(g, layers.places, cols * px, rows * px, px);
  return cv;
}

/** Roads as lines through the centres of the cells they cross: main roads firm, minor roads light, tracks dashed. */
function drawRoads(g: CanvasRenderingContext2D, road: number[], rows: number, cols: number, px: number) {
  const at = (r: number, c: number) => (r >= 0 && r < rows && c >= 0 && c < cols ? road[r * cols + c] : 0);
  const style: Record<number, { alpha: number; width: number; dash: number[] }> = {
    3: { alpha: 0.72, width: Math.max(1.4, px * 0.2), dash: [] },
    2: { alpha: 0.4, width: Math.max(0.9, px * 0.11), dash: [] },
    1: { alpha: 0.42, width: Math.max(0.8, px * 0.09), dash: [px * 0.3, px * 0.3] },
  };
  for (const cls of [1, 2, 3]) {
    g.strokeStyle = INK;
    g.globalAlpha = style[cls].alpha;
    g.lineWidth = style[cls].width;
    g.setLineDash(style[cls].dash);
    g.lineCap = "round";
    g.beginPath();
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const here = at(r, c);
        if (!here) continue;
        const x = (c + 0.5) * px, y = (r + 0.5) * px;
        let linked = at(r, c - 1) > 0 || at(r - 1, c) > 0 || at(r - 1, c - 1) > 0 || at(r - 1, c + 1) > 0;
        // Right and down always; a diagonal only where no straight pair already joins the two cells.
        const links: [number, number, boolean][] = [
          [0, 1, true], [1, 0, true],
          [1, 1, !at(r, c + 1) && !at(r + 1, c)], [1, -1, !at(r, c - 1) && !at(r + 1, c)],
        ];
        for (const [dr, dc, ok] of links) {
          const there = at(r + dr, c + dc);
          if (!there) continue;
          linked = true;
          if (ok && Math.min(here, there) === cls) { g.moveTo(x, y); g.lineTo(x + dc * px, y + dr * px); }
        }
        if (!linked && here === cls) { g.moveTo(x - px * 0.2, y); g.lineTo(x + px * 0.2, y); }
      }
    }
    g.stroke();
  }
  g.setLineDash([]);
  g.globalAlpha = 1;
  g.lineCap = "butt";
}

/** Place names with a paper halo. A name that would sit on one already drawn is left out. */
function drawPlaces(g: CanvasRenderingContext2D, places: NonNullable<SiteLayers["places"]>, w: number, h: number, px: number) {
  const size = Math.round(Math.min(24, Math.max(11, px * 0.95)));
  g.font = `600 ${size}px "Archivo Variable", sans-serif`;
  g.textBaseline = "middle";
  g.lineJoin = "round";
  const taken: [number, number, number, number][] = [];
  for (const p of places) {
    if (!p.name) continue;
    const x = (p.col + 0.5) * px, y = (p.row + 0.5) * px;
    const tw = g.measureText(p.name).width, gap = size * 0.55;
    const left = x + gap + tw > w - 2;                       // near the right edge the name goes to the left of its mark
    const x0 = left ? x - gap - tw : x + gap;
    const box: [number, number, number, number] = [Math.min(x0, x - 3), y - size * 0.7, Math.max(x0 + tw, x + 3), y + size * 0.7];
    if (box[0] < 2 || box[1] < 2 || box[3] > h - 2 || taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
    taken.push(box);
    g.fillStyle = INK;
    g.strokeStyle = "#f4f6f1";
    g.lineWidth = Math.max(1, size * 0.14);
    g.beginPath();
    g.rect(x - size * 0.22, y - size * 0.22, size * 0.44, size * 0.44);
    g.fill();
    g.stroke();
    g.textAlign = "left";
    g.lineWidth = size * 0.32;
    g.strokeStyle = "rgba(244, 246, 241, 0.9)";
    g.strokeText(p.name, x0, y);
    g.fillStyle = INK;
    g.fillText(p.name, x0, y);
  }
}

/** The whole region at 500 m a cell: cover tints, relief, built-up ground and the main roads. */
export function drawOverview(d: District, px: number): HTMLCanvasElement {
  const { rows, cols, elevation: z, cover, built, main_road: road } = d;
  const cv = document.createElement("canvas");
  cv.width = cols * px;
  cv.height = rows * px;
  const g = cv.getContext("2d")!;
  const tints = COVER_TINT.map(hex);
  const at = (r: number, c: number) => z[Math.min(Math.max(r, 0), rows - 1) * cols + Math.min(Math.max(c, 0), cols - 1)];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i = r * cols + c;
      const shade = Math.max(-1, Math.min(1, ((at(r, c + 1) - at(r, c - 1)) / 1000 + (at(r + 1, c) - at(r - 1, c)) / 1000) * 2.4));
      const t = tints[cover[i]] ?? tints[5];
      const k = shade > 0 ? 1 - 0.26 * shade : 1 - 0.12 * shade;
      g.fillStyle = `rgb(${Math.min(255, t[0] * k)},${Math.min(255, t[1] * k)},${Math.min(255, t[2] * k)})`;
      g.fillRect(c * px, r * px, px, px);
      if (built[i] >= 0.1) {
        g.fillStyle = `rgba(196, 96, 96, ${Math.min(0.75, 0.3 + built[i])})`;
        g.fillRect(c * px, r * px, px, px);
      }
      if (road[i]) {
        g.fillStyle = "rgba(20, 35, 58, 0.5)";
        g.fillRect(c * px + px * 0.25, r * px + px * 0.25, px * 0.5, px * 0.5);
      }
    }
  }
  return cv;
}

export type Marks = {
  showRisk?: boolean;
  showRecorded?: boolean;
  /** Per cell, the chance in percent that it burns within some time if nobody acts. Shaded and outlined at 50 %. */
  chance?: number[] | null;
  /** A cell the user has marked but that has not been run yet. */
  pending?: [number, number] | null;
  /** Draw units larger, with their number, for the single large map. */
  unitLabels?: boolean;
  /** The line an order in force names. The run only marks a planned cell it goes on to build; an order stands either way. */
  ordered?: { step: number; cells: [number, number][] } | null;
};

/** The fire and the response at `step`, over the terrain. */
export function drawFrame(
  g: CanvasRenderingContext2D, base: HTMLCanvasElement, layers: SiteLayers, sc: Scenario, run: Run, step: number,
  px: number, marks: Marks = {},
) {
  const { rows, cols } = layers;
  const t = Math.min(step, run.burned_ha.length - 1);
  g.clearRect(0, 0, cols * px, rows * px);
  g.drawImage(base, 0, 0);

  if (marks.showRisk && layers.risk_per_1000_days) {
    const risk = layers.risk_per_1000_days;
    let max = 0;
    for (const v of risk) if (v > max) max = v;
    for (let i = 0; i < risk.length; i++) {
      g.fillStyle = `rgba(150, 40, 110, ${0.5 * (risk[i] / max)})`;
      g.fillRect((i % cols) * px, Math.floor(i / cols) * px, px, px);
    }
  }
  if (marks.showRecorded && layers.recorded_fires) {
    g.strokeStyle = INK;
    g.lineWidth = Math.max(1, px * 0.12);
    for (const [r, c] of layers.recorded_fires) {
      g.beginPath();
      g.arc((c + 0.5) * px, (r + 0.5) * px, px * 0.45, 0, Math.PI * 2);
      g.stroke();
    }
  }

  if (marks.chance) {
    const p = marks.chance;
    for (let i = 0; i < p.length; i++) {
      if (p[i] <= 0) continue;
      g.fillStyle = `rgba(240, 80, 30, ${0.05 + 0.3 * (p[i] / 100)})`;
      g.fillRect((i % cols) * px, Math.floor(i / cols) * px, px, px);
    }
    // Outline the ground that burns in at least half of the forecasts.
    g.strokeStyle = FLAME;
    g.lineWidth = Math.max(1.5, px * 0.14);
    g.beginPath();
    for (let i = 0; i < p.length; i++) {
      if (p[i] < 50) continue;
      const c = i % cols, r = Math.floor(i / cols);
      const x = c * px, y = r * px;
      if (r === 0 || p[i - cols] < 50) { g.moveTo(x, y); g.lineTo(x + px, y); }
      if (r === rows - 1 || p[i + cols] < 50) { g.moveTo(x, y + px); g.lineTo(x + px, y + px); }
      if (c === 0 || p[i - 1] < 50) { g.moveTo(x, y); g.lineTo(x, y + px); }
      if (c === cols - 1 || p[i + 1] < 50) { g.moveTo(x + px, y); g.lineTo(x + px, y + px); }
    }
    g.stroke();
  }

  // Planned line: cells the plan has named and that are still to be built.
  g.strokeStyle = MINCUT;
  g.lineWidth = Math.max(1, px * 0.16);
  g.setLineDash([px * 0.35, px * 0.25]);
  for (let i = 0; i < run.plan_step.length; i++) {
    const p = run.plan_step[i];
    if (p < 0 || p > t) continue;
    const built = run.line_step[i] >= 0 && run.line_step[i] <= t;
    const burned = run.burn_step[i] >= 0 && run.burn_step[i] <= t;
    if (built || burned || run.line_step[i] < 0) continue;
    g.strokeRect((i % cols) * px + px * 0.15, Math.floor(i / cols) * px + px * 0.15, px * 0.7, px * 0.7);
  }
  if (marks.ordered && step >= marks.ordered.step) {
    for (const [r, c] of marks.ordered.cells) {
      const i = r * cols + c;
      if ((run.line_step[i] >= 0 && run.line_step[i] <= t) || (run.burn_step[i] >= 0 && run.burn_step[i] <= t)) continue;
      g.strokeRect(c * px + px * 0.15, r * px + px * 0.15, px * 0.7, px * 0.7);
    }
  }
  g.setLineDash([]);

  // Burned ground, then what is burning now.
  for (let i = 0; i < run.burn_step.length; i++) {
    const b = run.burn_step[i];
    if (b < 0 || b > t) continue;
    const x = (i % cols) * px, y = Math.floor(i / cols) * px;
    const out = run.out_step[i] >= 0 && run.out_step[i] <= t;
    const age = step - b; // on the shared clock, so flames die down after a run has ended
    if (!out && age < sc.residence_steps) {
      g.fillStyle = FLAME;
      g.fillRect(x, y, px, px);
      g.fillStyle = EMBER;
      const inset = px * (0.2 + 0.1 * age);
      g.fillRect(x + inset, y + inset, px - 2 * inset, px - 2 * inset);
    } else {
      g.fillStyle = "rgba(59, 54, 50, 0.8)";
      g.fillRect(x, y, px, px);
      if (out) {
        g.fillStyle = "#e9ede6";
        g.fillRect(x + px * 0.38, y + px * 0.38, px * 0.24, px * 0.24);
      }
    }
  }

  // Line that has been built: solid ink.
  for (let i = 0; i < run.line_step.length; i++) {
    const l = run.line_step[i];
    if (l < 0 || l > t) continue;
    const x = (i % cols) * px, y = Math.floor(i / cols) * px;
    g.fillStyle = INK;
    g.fillRect(x + px * 0.08, y + px * 0.08, px * 0.84, px * 0.84);
    g.fillStyle = "#f4f6f1";
    g.fillRect(x + px * 0.36, y + px * 0.36, px * 0.28, px * 0.28);
  }

  // Where each fire started.
  const starts: [number, number][] = [sc.ignition];
  for (const n of sc.notes) if (n.kind === "fire" && n.cell && n.step <= t) starts.push(n.cell);
  for (const [r, c] of starts) star(g, (c + 0.5) * px, (r + 0.5) * px, px * 0.95);

  // The station, then the units.
  if (sc.station) {
    const [r, c] = sc.station;
    g.fillStyle = "#f4f6f1";
    g.strokeStyle = INK;
    g.lineWidth = Math.max(1.2, px * 0.18);
    g.beginPath();
    g.rect((c + 0.5) * px - px * 0.75, (r + 0.5) * px - px * 0.75, px * 1.5, px * 1.5);
    g.fill();
    g.stroke();
    g.beginPath();
    g.moveTo((c + 0.5) * px - px * 0.75, (r + 0.5) * px - px * 0.75);
    g.lineTo((c + 0.5) * px + px * 0.75, (r + 0.5) * px + px * 0.75);
    g.stroke();
  }
  const units = run.track[Math.min(t, run.track.length - 1)] ?? [];
  for (const [uid, r, c, , cooldown] of units) {
    const x = (c + 0.5) * px, y = (r + 0.5) * px;
    const air = run.unit_kinds[String(uid)] === "heli";
    g.lineWidth = Math.max(1.2, px * 0.2);
    g.strokeStyle = "#f4f6f1";
    g.fillStyle = cooldown > 0 ? "#8a93a3" : INK;
    // On the large map the mark is sized to hold a number, and stops growing in the close-up.
    const rad = marks.unitLabels ? Math.min(px * 0.9, Math.max(px * 0.5, 14)) : px * 0.62;
    g.beginPath();
    if (air) {
      const s = rad * 1.35;
      g.moveTo(x, y - s); g.lineTo(x + s, y); g.lineTo(x, y + s); g.lineTo(x - s, y); g.closePath();
    } else {
      g.arc(x, y, rad, 0, Math.PI * 2);
    }
    g.fill();
    g.stroke();
    if (marks.unitLabels) {
      g.fillStyle = "#f4f6f1";
      g.font = `700 ${Math.round(rad * 1.2)}px "Archivo Variable", sans-serif`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(String(uid + 1), x, y + rad * 0.08);
    }
  }
  if (marks.pending) {
    const [r, c] = marks.pending;
    const x = (c + 0.5) * px, y = (r + 0.5) * px, s = px * 1.7;
    g.strokeStyle = FLAME;
    g.lineWidth = Math.max(2, px * 0.22);
    g.beginPath();
    g.arc(x, y, s, 0, Math.PI * 2);
    g.moveTo(x - s * 1.5, y); g.lineTo(x - s * 0.5, y);
    g.moveTo(x + s * 0.5, y); g.lineTo(x + s * 1.5, y);
    g.moveTo(x, y - s * 1.5); g.lineTo(x, y - s * 0.5);
    g.moveTo(x, y + s * 0.5); g.lineTo(x, y + s * 1.5);
    g.stroke();
  }
}

function star(g: CanvasRenderingContext2D, x: number, y: number, r: number) {
  g.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const rad = i % 2 === 0 ? r : r * 0.42;
    g.lineTo(x + Math.cos(a) * rad, y + Math.sin(a) * rad);
  }
  g.closePath();
  g.fillStyle = "#f4f6f1";
  g.strokeStyle = CHAR;
  g.lineWidth = Math.max(1, r * 0.16);
  g.fill();
  g.stroke();
}

/** What is at a cell at `step`, in words, for the hover readout. */
export function describeCell(layers: SiteLayers, sc: Scenario, run: Run, step: number, r: number, c: number, ordered?: Marks["ordered"]): string[] {
  const i = r * layers.cols + c;
  const t = Math.min(step, run.burned_ha.length - 1);
  const out = [`${COVER_LABEL[layers.cover[i]]}, ${layers.elevation[i]} m`];
  const b = run.burn_step[i];
  if (b >= 0 && b <= t) {
    const mins = Math.round(b * sc.dt_min);
    out.push(run.out_step[i] >= 0 && run.out_step[i] <= t ? `Burned at ${mins} min, then put out` : `Burned at ${mins} min`);
  } else if (b >= 0) {
    out.push(`Burns later, at ${Math.round(b * sc.dt_min)} min`);
  } else if (run.line_step[i] >= 0 && run.line_step[i] <= t) {
    out.push(`Fire line built at ${Math.round(run.line_step[i] * sc.dt_min)} min`);
  } else if (run.plan_step[i] >= 0 && run.plan_step[i] <= t && run.line_step[i] >= 0) {
    out.push("Fire line planned here");
  } else if (ordered && step >= ordered.step && ordered.cells.some(([y, x]) => y === r && x === c)) {
    out.push("Fire line ordered here");
  } else if (!layers.burnable[i]) {
    out.push("Cannot burn");
  } else {
    out.push("Not burned");
  }
  if (layers.risk_per_1000_days) out.push(`Fire risk ${layers.risk_per_1000_days[i].toFixed(2)} per 1,000 days`);
  return out;
}
