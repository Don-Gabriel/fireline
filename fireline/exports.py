"""What leaves the desk: an order as plain text and as a one-page PDF, the fire edge and the planned line
as GeoJSON and KML for any map tool, and the after-action report.

Everything is made from the incident record and the plan re-made from it; nothing is computed here that
the screen does not also show.
"""
from __future__ import annotations

import html
import io
import json

import numpy as np

COVER_TINT = ("#c7d8bb", "#d7dcbb", "#e7e4c2", "#efe5c8", "#e6c8c2", "#e9e5da", "#bcd5e6", "#cddfd9")
INK, FLAME, CHAR, PLAN = (20, 35, 58), (240, 80, 30), (59, 54, 50), (31, 95, 191)
LEAVE_NOTE = ("Leave the line by: given when the fire, with this order carried out, is still expected to cut the way a unit "
              "came in, behind it. It is 10 minutes before the last moment the unit could get through. If the fire comes "
              "sooner, leave sooner.")
SIM_NOTE = ("Areas and times are the simulator's, run from the reports on record. They are not a survey: "
            "the burned area on the ground has to be measured.")


def clock(minutes: float | None) -> str:
    if minutes is None:
        return "not within 16 h"
    m = int(round(minutes))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def compass(deg: float) -> str:
    return ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")[int((deg % 360) / 45 + 0.5) % 8]


def task(unit: dict) -> str:
    line = sum(1 for j in unit["jobs"] if j[2] == "line")
    attack = len(unit["jobs"]) - line
    parts = ([f"build {line} {'cell' if line == 1 else 'cells'} of line ({line * 100} m)"] if line else []) + \
            ([f"put out {attack} burning {'edge' if attack == 1 else 'edges'}"] if attack else [])
    return " and ".join(parts) if parts else "stand by"


def headline(order: dict) -> str:
    parts = ([f"build {order['line_cells'] * 100 / 1000:.1f} km of fire line"] if order["line_cells"] else []) + \
            ([f"put out {order['attack_cells']} burning {'edge' if order['attack_cells'] == 1 else 'edges'}"] if order["attack_cells"] else [])
    text = " and ".join(parts) or "hold and watch"
    return text[0].upper() + text[1:]


def said(event: dict, names: dict, units: int) -> str:
    """One entry of the record, in words."""
    p = event["payload"]
    who = names.get(p.get("slot"), "A unit")
    core = {"opened": f"Incident opened with {units} {'unit' if units == 1 else 'units'}.",
            "wind": f"Wind reported {p.get('speed', 0):.1f} m/s from the {compass(p.get('from', 0))}.",
            "unit_delayed": f"{who} delayed by {p.get('minutes')} min.", "unit_lost": f"{who} withdrawn.",
            "unit_joined": f"{who} joined.", "line_finished": f"{len(p.get('cells', ())) * 100} m of line finished.",
            "fire_seen": "Fire seen in a new place.", "closed": "Incident closed."}.get(event["kind"], p.get("text", ""))
    return f"{core} \u201c{p['text']}\u201d" if event["kind"] != "note" and p.get("text") else core


# ---- the order ---------------------------------------------------------------------------------------------
def leave(u: dict) -> str:
    """What an order says about a unit's way out: the time to leave its line by, or that the fire is across its way
    in before it gets there. Empty when the way is expected to stay open, for a helicopter, and for an order made
    before pull-back times were worked out."""
    why = u.get("leave_why")
    if why == "way":
        late = u.get("start_min") is not None and u["leave_min"] <= u["start_min"]
        return f"leave the line by {clock(u['leave_min'])}" + (" (BEFORE IT CAN START: do not send by this way)" if late else "")
    if why == "crossed":
        return f"fire expected across its way in at {clock(u['cross_min'])}, before it gets there"
    return ""

def order_text(inc: dict, n: int) -> str:
    """Order `n` (1 = the first) as text that can be read out, pasted into a message, or printed."""
    o = inc["orders"][n - 1]
    b = o["body"]
    lines = [f"FIRE ORDER {n}", inc["name"], f"Incident {inc['id']}, opened {inc['opened_at'].replace('T', ' ')}",
             f"Issued {clock(o['at_min'])} after the first report ({o['issued_at'].replace('T', ' ')})", "",
             headline(b) + ".", ""]
    for u in b["units"]:
        where = f", {u['travel_km']} km {u['bearing']} of where it stands, on task at {clock(u.get('start_min'))}" if u.get("first_cell") else ""
        out = leave(u)
        lines.append(f"- {u['name']}: {task(u)}{where}{', ' + out if out else ''}.")
    if not o["changes"].get("first"):
        lines += ["", f"What changed from order {n - 1}:"] + [f"- {t}" for t in o["changes"]["lines"]]
    e = b["expect"]
    lines += ["", f"With this order: {e['final_ha']:.0f} ha burned, " +
              (f"contained after {clock(e['containment_min'])}." if e["contained"] else "not contained within 16 h."),
              f"If nobody acts: {e['nobody_acts_ha']:.0f} ha in 16 h.", "", "Briefing:", b["text"], "", LEAVE_NOTE, SIM_NOTE]
    if not b.get("feasible", True):
        lines.insert(7, "THESE UNITS CANNOT FINISH THE WHOLE LINE BEFORE THE FIRE REACHES IT. Ask for more units.")
    return "\n".join(lines) + "\n"


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def map_image(layers: dict, run: dict, order: dict, ignition, side: int = 720, focus: int | None = None):
    """The working area as a picture: ground, what has burned when the order is given, the line each unit is to build.

    Returns the picture and how many cells it is across. It is cut to the fire and the line with some ground
    around them, never less than 2.4 km, so that the tasks can be read. With `focus`, the picture is for one
    unit: its line is drawn strongly and marked, the other units' lines are grey.
    """
    from PIL import Image, ImageDraw, ImageFont
    rows, cols = layers["rows"], layers["cols"]
    burn = np.array(run["burn_step"]).reshape(rows, cols)
    step = order["step"]
    burned = (burn >= 0) & (burn <= step)
    mine = [u for u in order["units"] if focus is None or u["uid"] == focus]
    marks = [tuple(ignition)] + [(r, c) for u in mine for r, c, _ in u["jobs"]] + [tuple(v) for v in np.argwhere(burned)]
    rr, cc = [m[0] for m in marks], [m[1] for m in marks]
    n = int(min(max(max(max(rr) - min(rr), max(cc) - min(cc)) + 13, 24), rows))
    r0 = int(min(max((max(rr) + min(rr)) // 2 - n // 2, 0), rows - n))
    c0 = int(min(max((max(cc) + min(cc)) // 2 - n // 2, 0), cols - n))
    px = side // n

    def box(r, c, inset=0):
        return [(c - c0) * px + inset, (r - r0) * px + inset, (c - c0 + 1) * px - 1 - inset, (r - r0 + 1) * px - 1 - inset]

    def inside(r, c):
        return r0 <= r < r0 + n and c0 <= c < c0 + n

    cover = np.array(layers["cover"]).reshape(rows, cols)[r0:r0 + n, c0:c0 + n]
    tint = np.array([_rgb(c) for c in COVER_TINT], dtype=np.uint8)
    img = Image.fromarray(np.kron(tint[np.clip(cover, 0, 7)], np.ones((px, px, 1), np.uint8)).astype(np.uint8), "RGB")
    g = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=max(11, px // 2 + 4))
    except TypeError:                                           # an older Pillow: one fixed size
        font = ImageFont.load_default()
    built = np.array(layers["built"]).reshape(rows, cols)
    for r, c in np.argwhere(built >= 0.15):
        if inside(r, c):
            g.rectangle(box(r, c), fill=(222, 170, 168))
    if layers.get("road"):
        road = np.array(layers["road"]).reshape(rows, cols)
        for r, c in np.argwhere(road >= 2):
            if inside(r, c):
                g.rectangle(box(r, c, px * 3 // 8), fill=INK if road[r, c] == 3 else (110, 118, 132))
    for r, c in np.argwhere(burned):
        g.rectangle(box(r, c), fill=FLAME if step - burn[r, c] < 3 else CHAR)
    for u in sorted(order["units"], key=lambda u: u in mine):          # the unit the picture is for is drawn last, on top
        for r, c, kind in u["jobs"]:
            if not inside(r, c):
                continue
            if u in mine:
                g.rectangle(box(r, c, 1), outline=PLAN if kind == "line" else FLAME, width=max(2, px // 8) + (1 if focus is not None else 0))
            else:
                g.rectangle(box(r, c, 2), outline=(124, 132, 146), width=max(1, px // 12))
    r, c = ignition
    b = box(r, c)
    g.ellipse([b[0] - px // 3, b[1] - px // 3, b[2] + px // 3, b[3] + px // 3], outline=INK, width=max(2, px // 8))
    for p in layers.get("places", []):
        if inside(p["row"], p["col"]):
            b = box(p["row"], p["col"])
            g.text((b[2] + 3, b[1] - 2), p["name"], fill=INK, font=font, stroke_width=3, stroke_fill=(244, 246, 241))
    rad = max(9, px // 2 + 3)
    for u in mine:
        if u.get("first_cell") and inside(*u["first_cell"]):
            b = box(*u["first_cell"])
            x, y = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
            g.ellipse([x - rad, y - rad, x + rad, y + rad], fill=INK, outline=(244, 246, 241), width=2)
            g.text((x, y), str(u["uid"] + 1), fill=(244, 246, 241), font=font, anchor="mm")
    g.rectangle([0, 0, n * px - 1, n * px - 1], outline=INK, width=2)
    return img, n


def order_pdf(inc: dict, n: int, layers: dict, run: dict, ignition) -> bytes:
    """Order `n` on one A4 page: the task of each unit, the map, the briefing."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    o = inc["orders"][n - 1]
    b = o["body"]
    ink = colors.Color(20 / 255, 35 / 255, 58 / 255)
    soft = colors.Color(75 / 255, 88 / 255, 107 / 255)
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, textColor=ink)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=10.5, textColor=soft)
    label = ParagraphStyle("label", parent=base, fontSize=8.5, textColor=soft)
    title = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=19, leading=22, spaceAfter=3)
    head = ParagraphStyle("head", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8, spaceAfter=3)
    esc = html.escape
    story = [Paragraph(esc(f"Fire order {n}. {inc['name']}"), label),
             Paragraph(esc(headline(b)), title),
             Paragraph(esc(f"Incident {inc['id']}. Issued {clock(o['at_min'])} after the first report, at "
                           f"{o['issued_at'].replace('T', ' ')}. Opened {inc['opened_at'].replace('T', ' ')}."), small)]
    if not b.get("feasible", True):
        story.append(Paragraph("These units cannot finish the whole line before the fire reaches it. Ask for more units.", head))
    rows = [["", "Unit", "Task", "From where it stands", "On task at", "Leave the line by"]]
    for u in b["units"]:
        out = {"way": lambda: clock(u["leave_min"]), "crossed": lambda: f"fire across way in at {clock(u['cross_min'])}",
               "clear": lambda: "way out open"}.get(u.get("leave_why"), lambda: "")()
        rows.append([str(u["uid"] + 1), Paragraph(esc(u["name"]), base), Paragraph(esc(task(u)[0].upper() + task(u)[1:]), base),
                     f"{u['travel_km']} km {u['bearing']}" if u.get("first_cell") else "", clock(u.get("start_min")) if u.get("first_cell") else "",
                     Paragraph(esc(out), base)])
    table = Table(rows, colWidths=[8 * mm, 34 * mm, 52 * mm, 30 * mm, 22 * mm, 28 * mm])
    table.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 9.5),
                               ("TEXTCOLOR", (0, 0), (-1, -1), ink), ("LINEBELOW", (0, 0), (-1, 0), 0.8, ink),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.Color(0.76, 0.79, 0.75)),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [Spacer(1, 6), table]
    buf = io.BytesIO()
    picture, across = map_image(layers, run, b, ignition)
    picture.save(buf, "PNG")
    buf.seek(0)
    e = b["expect"]
    outcome = (f"With this order: {e['final_ha']:.0f} ha burned, " +
               (f"contained after {clock(e['containment_min'])}." if e["contained"] else "not contained within 16 h.") +
               f" If nobody acts: {e['nobody_acts_ha']:.0f} ha in 16 h.")
    side = [Paragraph("What changed", head)] + [Paragraph(esc("• " + t), base) for t in o["changes"]["lines"]] if not o["changes"].get("first") else []
    side += [Paragraph("Expected", head), Paragraph(esc(outcome), base), Paragraph("Briefing", head), Paragraph(esc(b["text"]), base)]
    body = Table([[RLImage(buf, width=86 * mm, height=86 * mm), side]], colWidths=[90 * mm, 84 * mm])
    body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    story += [Spacer(1, 10), body, Spacer(1, 6),
              Paragraph(f"Map: north is up, {across / 10:.1f} km across, one square is 100 m. Dark is burned, orange is burning when the order is "
                        "given, blue squares are line to build, numbered marks are where each unit starts work, the ring is where the fire was "
                        "first reported, small dark squares are roads.", small),
              Paragraph(esc(LEAVE_NOTE), small),
              Paragraph(esc(SIM_NOTE), small)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=14 * mm,
                      title=f"Fire order {n}: {inc['name']}", author="Fireline").build(story)
    return out.getvalue()


# ---- lines for a map tool ----------------------------------------------------------------------------------
def features(inc: dict, n: int, run: dict, ignition, to_latlon) -> list[dict]:
    """The fire edge when order `n` is given, the line each unit is to build, and where the fire was reported.

    `to_latlon(row, col)` turns a position on the sheet, in cells from its north-west corner, into latitude and longitude.
    """
    from rasterio import features as rf
    from shapely.geometry import shape
    from shapely.ops import unary_union
    o = inc["orders"][n - 1]
    b = o["body"]
    burn = np.array(run["burn_step"]).reshape(64, 64)
    mask = (burn >= 0) & (burn <= b["step"])
    out = []

    def ring(coords):
        return [[round(v, 6) for v in reversed(to_latlon(y, x))] for x, y in coords]

    if mask.any():
        merged = unary_union([shape(geom) for geom, v in rf.shapes(mask.astype(np.uint8), mask=mask) if v == 1])
        for poly in getattr(merged, "geoms", [merged]):
            out.append({"type": "Feature", "properties": {"kind": "fire edge", "at": clock(o["at_min"]), "burned_ha": int(mask.sum())},
                        "geometry": {"type": "Polygon", "coordinates": [ring(poly.exterior.coords)] + [ring(i.coords) for i in poly.interiors]}})
    for u in b["units"]:
        cells = [(r, c) for r, c, kind in u["jobs"] if kind == "line"]
        if cells:
            pts = [[round(v, 6) for v in reversed(to_latlon(r + 0.5, c + 0.5))] for r, c in cells]
            out.append({"type": "Feature", "properties": {"kind": "line to build", "unit": u["name"], "cells": len(cells),
                                                          "on_task_at": clock(u.get("start_min")), "leave_by": leave(u)},
                        "geometry": {"type": "LineString" if len(pts) > 1 else "Point", "coordinates": pts if len(pts) > 1 else pts[0]}})
        for r, c, kind in u["jobs"]:
            if kind == "attack":
                out.append({"type": "Feature", "properties": {"kind": "burning edge to put out", "unit": u["name"]},
                            "geometry": {"type": "Point", "coordinates": [round(v, 6) for v in reversed(to_latlon(r + 0.5, c + 0.5))]}})
    out.append({"type": "Feature", "properties": {"kind": "fire first reported"},
                "geometry": {"type": "Point", "coordinates": [round(v, 6) for v in reversed(to_latlon(ignition[0] + 0.5, ignition[1] + 0.5))]}})
    return out


def geojson(inc: dict, n: int, run: dict, ignition, to_latlon) -> str:
    return json.dumps({"type": "FeatureCollection", "name": f"{inc['name']}, order {n}",
                       "features": features(inc, n, run, ignition, to_latlon)})


def kml(inc: dict, n: int, run: dict, ignition, to_latlon) -> str:
    esc = html.escape

    def coords(points) -> str:
        return " ".join(f"{lon},{lat},0" for lon, lat in points)

    marks = []
    for f in features(inc, n, run, ignition, to_latlon):
        p, g = f["properties"], f["geometry"]
        name = p["kind"] + (f": {p['unit']}" if "unit" in p else "")
        detail = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in p.items() if k not in ("kind", "unit"))
        if g["type"] == "Polygon":
            inner = "".join(f"<innerBoundaryIs><LinearRing><coordinates>{coords(r)}</coordinates></LinearRing></innerBoundaryIs>" for r in g["coordinates"][1:])
            shape_ = (f"<Polygon><outerBoundaryIs><LinearRing><coordinates>{coords(g['coordinates'][0])}</coordinates></LinearRing>"
                      f"</outerBoundaryIs>{inner}</Polygon>")
            style = "#fire"
        elif g["type"] == "LineString":
            shape_, style = f"<LineString><coordinates>{coords(g['coordinates'])}</coordinates></LineString>", "#line"
        else:
            shape_, style = f"<Point><coordinates>{coords([g['coordinates']])}</coordinates></Point>", "#point"
        marks.append(f"<Placemark><name>{esc(name)}</name><description>{esc(detail)}</description><styleUrl>{style}</styleUrl>{shape_}</Placemark>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{esc(inc['name'])}, order {n}</name>"
            '<Style id="fire"><LineStyle><color>ff1e50f0</color><width>2</width></LineStyle><PolyStyle><color>661e50f0</color></PolyStyle></Style>'
            '<Style id="line"><LineStyle><color>ffbf5f1f</color><width>4</width></LineStyle></Style><Style id="point"/>'
            + "".join(marks) + "</Document></kml>\n")


# ---- the after-action report -------------------------------------------------------------------------------
def report_html(inc: dict, plan: dict) -> str:
    """One page to print when the incident is over: what was reported, what was ordered, what it came to."""
    esc = html.escape
    names = {u["slot"]: u["name"] for u in plan["roster"]}
    opening_count = len(names) - sum(e["kind"] == "unit_joined" for e in inc["events"])
    none, _, ours = plan["runs"]
    first = inc["orders"][0]["body"]["expect"] if inc["orders"] else None
    m = ours["metrics"]
    state = f"Closed {clock(inc['closed_at_min'])} after the first report." if inc["closed"] else "Still open: this report is provisional."
    rows = []
    for e in inc["events"]:
        k = next((i for i, o in enumerate(inc["orders"]) if o["event_id"] == e["id"]), None)
        extra = ""
        if k is not None:
            o = inc["orders"][k]
            changed = "" if o["changes"].get("first") else "<ul>" + "".join(f"<li>{esc(t)}</li>" for t in o["changes"]["lines"]) + "</ul>"
            extra = f"<p class='o'>Order {k + 1} issued: {esc(headline(o['body']).lower())}.</p>{changed}"
        rows.append(f"<tr><td class='t'>{clock(e['at_min'])}</td><td class='t'>{esc(e['entered_at'][11:16])}</td>"
                    f"<td>{esc(said(e, names, opening_count))}{extra}</td></tr>")
    orders = []
    for k, o in enumerate(inc["orders"]):
        tasks = "".join(f"<li><b>{esc(u['name'])}</b>: {esc(task(u))}"
                        + (f", on task at {clock(u.get('start_min'))}" if u.get("first_cell") else "")
                        + (f", {esc(leave(u))}" if leave(u) else "") + ".</li>" for u in o["body"]["units"])
        orders.append(f"<h3>Order {k + 1}, {clock(o['at_min'])} after the first report</h3><p>{esc(headline(o['body']))}.</p><ul>{tasks}</ul>")
    units = "".join(f"<tr><td>{esc(u['name'])}</td><td>{'Helicopter' if u['kind'] == 'heli' else 'Ground crew'}</td>"
                    f"<td>{esc(u['home_name'])}</td><td>{esc(u['status'])}</td></tr>" for u in plan["roster"])
    forecast = (f"<tr><td>Expected when the first order was given</td><td class='n'>{first['final_ha']:.0f} ha</td>"
                f"<td>{'contained after ' + clock(first['containment_min']) if first['contained'] else 'not contained within 16 h'}</td></tr>") if first else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>After-action report: {esc(inc['name'])}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body {{ font: 15px/1.5 system-ui, "Segoe UI", sans-serif; color: #14233a; background: #f4f6f1; max-width: 46rem; margin: 2rem auto; padding: 0 1.25rem; }}
  h1 {{ font-size: 1.7rem; line-height: 1.1; margin: .2rem 0 .4rem; }} h2 {{ font-size: 1.05rem; border-top: 1px solid #14233a; padding-top: .7rem; margin-top: 1.8rem; }}
  h3 {{ font-size: .95rem; margin: 1rem 0 .1rem; }} p {{ margin: .3rem 0; }} ul {{ margin: .2rem 0 .4rem 1.1rem; padding: 0; }}
  .k, .s {{ color: #4b586b; font-size: .85rem; }} table {{ border-collapse: collapse; width: 100%; }}
  td, th {{ text-align: left; vertical-align: top; padding: .35rem .6rem .35rem 0; border-bottom: 1px solid #c3cabf; }}
  th {{ font-size: .82rem; border-bottom-color: #14233a; }} .t, .n {{ white-space: nowrap; font-variant-numeric: tabular-nums; }} .o {{ font-weight: 600; }}
  @media print {{ body {{ background: #fff; margin: 0; max-width: none; font-size: 11pt; }} h2 {{ break-after: avoid; }} tr {{ break-inside: avoid; }} }}
</style></head><body>
<p class="k">After-action report. Incident {inc['id']}</p>
<h1>{esc(inc['name'])}</h1>
<p>Opened {esc(inc['opened_at'].replace('T', ' at '))}. {state} {len(inc['orders'])} {'order' if len(inc['orders']) == 1 else 'orders'} issued, {len(plan['roster'])} {'unit' if len(plan['roster']) == 1 else 'units'} committed.</p>
<h2>What it came to</h2>
<table><tr><th>Case</th><th>Area burned</th><th>Containment</th></tr>
{forecast}
<tr><td>With the orders as issued and every report on record</td><td class="n">{m['final_ha']:.0f} ha</td><td>{'contained after ' + clock(m['containment_min']) if m['contained'] else 'not contained within 16 h'}</td></tr>
<tr><td>If nobody had acted</td><td class="n">{none['metrics']['final_ha']:.0f} ha</td><td>not contained</td></tr></table>
<p>Line built: {m['line_cells'] * 100 / 1000:.1f} km. Burning edges put out: {m['extinguished_cells']}. Distance travelled by all units: {m['travel_km']:.0f} km.</p>
<p class="s">{esc(SIM_NOTE)}</p>
<h2>What was reported and when</h2>
<table><tr><th>After first report</th><th>Entered</th><th>Entry</th></tr>{''.join(rows)}</table>
<h2>Orders issued</h2>{''.join(orders)}
<h2>Units</h2>
<table><tr><th>Unit</th><th>Kind</th><th>Based at</th><th>At the last entry</th></tr>{units}</table>
<p class="s">Made by Fireline from the incident record. Entries on the record are only ever added; none can be changed or removed.</p>
</body></html>
"""
