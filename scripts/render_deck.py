"""Render the 17 local slide fragments to docs/deck/Fireline.pdf, or verify with --check.

Optional authoring tools only. Install with python -m pip install playwright pymupdf
and python -m playwright install chromium, or pass --browser /path/to/chromium.
Use --html path/to/Fireline.html for a self-contained, keyboard-navigable copy.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import re

import fitz
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "docs" / "deck"
PDF = DECK / "Fireline.pdf"
OURS, NEAR, GREEDY = "min-cut containment", "nearest flame", "greedy line"


def facts() -> dict[str, str]:
    """Use the same two scorecards and rounding as the README."""
    evidence, coord, gap, district = [
        json.loads((ROOT / "data" / "results" / f"{key}.json").read_text(encoding="utf-8"))
        for key in ("evidence", "coordination", "gap", "district")
    ]
    card = next(c for c in evidence["scorecards"] if c["source"].endswith("scorecard_real_v4.csv"))
    worst = next(r for r in card["rows"] if r["condition"] == "worst_days")
    near = worst["mincut_vs_nearest"]
    base = evidence["baselines"]
    pool = base["pooled"]
    diff = pool["ours_vs"][GREEDY]
    small = gap["exact"]
    risk = evidence["risk"]["pooled"]
    persistence = risk["yesterday's fires only"]
    growth = evidence["growth"]
    other_sites = {r["strategy"]: r for r in district["table"]
                   if r["condition"] == "all" and r["speed"] == 1}
    if not (pool["n"] == coord["fires"] == gap["floor"]["fires"]
            and coord["runs_compared_with_scorecard"] == base["runs"]
            and coord["largest_difference_from_scorecard_ha"] == 0):
        raise ValueError("Scorecards disagree. Check coordination and gap results.")
    result = {
        "risk5": f"{risk['gradient boosting']['fires_in_top_5pct']:.0%}",
        "persist5": f"{persistence['fires_in_top_5pct']:.0%}",
        "cases": str(pool["n"]), "runs": f"{base['runs']:,}", "worstN": str(worst["n"]),
        "reduction": f"{near['mean'] / worst['ha'][NEAR]:.0%}",
        "nearHa": f"{worst['ha'][NEAR]:.1f}", "planHa": f"{worst['ha'][OURS]:.1f}",
        "nearMin": f"{worst['containment_min'][NEAR]:.0f}", "planMin": f"{worst['containment_min'][OURS]:.0f}",
        "saving": f"{near['mean']:.1f}", "nearLo": f"{near['lo']:.1f}", "nearHi": f"{near['hi']:.1f}",
        "minutesLess": f"{diff['containment_min']['mean']:.0f}",
        "areaDelta": f"{diff['final_ha']['mean']:.2f}",
        "areaLo": f"{diff['final_ha']['lo']:.2f}".replace("-", "−"),
        "areaHi": f"{diff['final_ha']['hi']:.2f}",
        "solved": str(small["solved"]), "tiny": str(small["cases"]),
        "fires": str(growth["with_weather"]),
        "districtSites": str(len(district["sites"])),
        "districtCases": str(other_sites[OURS]["n"]),
        "districtPlan": f"{other_sites[OURS]['ha']:.2f}",
        "districtGreedy": f"{other_sites[GREEDY]['ha']:.2f}",
        "districtPlanActions": f"{other_sites[OURS]['actions']:.2f}",
        "districtGreedyActions": f"{other_sites[GREEDY]['actions']:.2f}",
        "bad": str(sum(d["problems"] for d in evidence["quality"]["datasets"]
                       if d["name"].startswith("fire detections:"))),
    }
    for prefix, strategy in (("f", OURS), ("g", GREEDY), ("near", NEAR)):
        c = coord["responses"][strategy]
        result[prefix + "Dup"] = str(c["fires_with_a_doubled_order"])
        result[prefix + "Unit"] = f"{c['unit_min']:.1f}"
        result[prefix + "Idle"] = f"{c['idle_share_pct']:.1f}%"
        if strategy != NEAR:
            values = pool["strategies"][strategy]
            exact = small["responses"][strategy]
            result[prefix + "Ha"] = f"{values['ha']:.2f}"
            result[prefix + "Actions"] = f"{values['actions']:.1f}"
            result[prefix + "Km"] = f"{values['travel_km']:.1f}"
            result[prefix + "Time"] = f"{values['containment_min']:.0f}"
            result[prefix + "Gap"] = f"{exact['above_best']:.2f}"
            result[prefix + "Tiny"] = f"{exact['actions']:.2f}"
    for suffix, period in (("", "all"), ("Test", "test")):
        built = growth[period]["as_built"]
        result["obs" + suffix] = f"{built['observed_m']['q50']:.0f}"
        result["sim" + suffix] = f"{built['simulated_m']['q50']:.0f}"
    bonus = json.loads((ROOT / "data/results/blackout.json").read_text(encoding="utf-8"))
    hits = bonus["top100"]["54"]["new_affected_3"]
    result.update(calHits=str(hits["model"]), oldHits=str(hits["previous"]), windHits=str(hits["radial"]))
    result["calBefore"] = f"{bonus['previous']['new_affected_3']['ap']:.3f}"
    result["calAfter"] = f"{bonus['model']['new_affected_3']['ap']:.3f}"
    transitions = json.loads((ROOT / "data/results/transitions.json").read_text(encoding="utf-8"))
    result["transitionRows"] = f"{transitions['rows']:,}"
    result["physicsAP"] = f"{transitions['metrics']['frozen']['ap']['estimate']:.3f}"
    result["densityAP"] = f"{transitions['metrics']['fuel_only']['ap']['estimate']:.3f}"
    result["blindRows"] = f"{bonus['blind_rows']:,}"
    return result


VIEWER = """
@page { size: 1920px 1080px; margin: 0; }
@media print {
  body { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  article + article { break-before: page; }
}
@media screen {
  html { scroll-snap-type: y mandatory; }
  article {
    height: 100vh; height: 100dvh; overflow: hidden; position: relative;
    scroll-snap-align: start;
  }
  section {
    position: absolute; top: 50%; left: 50%;
    transform: translate(-50%, -50%) scale(var(--scale));
  }
}
"""
KEYS = """
function fit() {
  document.documentElement.style.setProperty('--scale', Math.min(innerWidth/1920,innerHeight/1080));
}
fit();
addEventListener('resize', fit);
addEventListener('keydown', event => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const pages = document.querySelectorAll('article');
  const i = Math.round(scrollY / innerHeight);
  const n = { ArrowRight:i+1, ArrowLeft:i-1, PageDown:i+1, PageUp:i-1,
              ' ':i+1, Home:0, End:pages.length-1 }[event.key];
  if (n !== undefined) {
    event.preventDefault();
    pages[Math.max(0, Math.min(pages.length-1,n))].scrollIntoView();
  }
});
"""


def document() -> str:
    meta = json.loads((DECK / "deck.json").read_text(encoding="utf-8"))
    order = meta["order"]
    if len(order) != 17 or set(order) != {p.stem for p in (DECK / "slides").glob("*.html")}:
        raise ValueError("The manifest must list all 17 slides once")
    css = (DECK / "deck.css").read_text(encoding="utf-8")
    slides = []
    for i, name in enumerate(order, 1):
        src = (DECK / "slides" / f"{name}.html").read_text(encoding="utf-8")
        if f'<section id="{name}"' not in src or f"{i:02d} / 17" not in src:
            raise ValueError(f"Check id and page number of {name}")
        # Speaker notes stay in the editable source.
        slides.append("<article>" + re.sub(r"<aside>.*?</aside>", "", src, flags=re.S) + "</article>")
    html = (f'<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(meta["title"])}</title><style>{css}{VIEWER}</style>'
            f'<body>{"".join(slides)}<script>{KEYS}</script></body></html>')
    for filename in set(re.findall(r'assets/[\w-]+\.(?:png|woff2)', html)):
        mime = "font/woff2" if filename.endswith("woff2") else "image/png"
        data = b64encode((DECK / filename).read_bytes()).decode("ascii")
        html = html.replace(filename, f"data:{mime};base64,{data}")
    return html


def render(html: str, browser_path: Path | None) -> bytes:
    expected = facts()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=browser_path)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720}, offline=True)
            page.set_content(html)
            page.evaluate("Promise.all([...document.fonts].map(f => f.load()))")
            page.keyboard.press("ArrowRight")
            page.wait_for_function("window.scrollY === innerHeight")
            page.keyboard.press("Home")
            page.emulate_media(media="print")
            page.evaluate("Promise.all([...document.fonts].map(f => f.load()))")
            page.evaluate("document.fonts.ready")
            errors = page.evaluate("""(expected) => {
              const errors = [];
              const seen = new Set();
              for (const e of document.querySelectorAll('[data-fact]')) {
                const key = e.dataset.fact;
                seen.add(key);
                if (e.textContent !== expected[key]) errors.push(key+' should be '+expected[key]);
              }
              for (const key in expected) if (!seen.has(key)) errors.push('Missing '+key);
              for (const img of document.images)
                if (!img.naturalWidth || !img.alt) errors.push('Missing image or alt in '+img.closest('section').id);
              for (const face of document.fonts) if (face.status !== 'loaded') errors.push(face.family+' '+face.status);
              for (const s of document.querySelectorAll('section')) {
                const f = s.querySelector('footer').getBoundingClientRect();
                const h = s.querySelector('header').getBoundingClientRect();
                for (const item of s.querySelectorAll('main *:not(svg *)')) {
                  const b = item.getBoundingClientRect();
                  if (b.left < 0 || b.right > 1921 || b.top < h.bottom || b.bottom > f.top)
                    errors.push(s.id+' overflow: '+item.tagName+' '+item.textContent.slice(0,50));
                }
              }
              return errors;
            }""", expected)
            if errors:
                raise ValueError("\n".join(errors))
            print(f"Checked {len(expected)} figures, fonts, images, slide bounds and keyboard navigation.")
            return page.pdf(print_background=True, prefer_css_page_size=True, tagged=True)
        finally:
            browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare the saved PDF with a fresh render")
    parser.add_argument("--browser", type=Path, help="Use an installed Chromium executable")
    parser.add_argument("--html", type=Path, help="Also write a standalone local HTML copy")
    args = parser.parse_args()
    html = document()
    data = render(html, args.browser)
    with fitz.open(stream=data, filetype="pdf") as new, fitz.open(
        stream=PDF.read_bytes() if args.check else data, filetype="pdf"
    ) as saved:
        if len(new) != 17 or len(saved) != 17:
            raise ValueError("Expected 17 rendered pages")
        for i, page in enumerate(saved):
            if page.rect.width != 1440 or page.rect.height != 810 or not page.get_text().strip():
                raise ValueError(f"Incorrect page size or empty page {i+1}")
            # PDF timestamps differ on every build. Compare visible content instead.
            if args.check:
                scale = fitz.Matrix(0.5, 0.5)
                if page.get_pixmap(matrix=scale).samples != new[i].get_pixmap(matrix=scale).samples:
                    raise ValueError(f"Page {i+1} differs. Check sources and Chromium version.")
    if not args.check:
        PDF.write_bytes(data)
    if args.html:
        args.html.write_text(html, encoding="utf-8")
    print(f"{'Verified' if args.check else 'Wrote'} {PDF} (17 landscape pages, 16:9).")


if __name__ == "__main__":
    main()
