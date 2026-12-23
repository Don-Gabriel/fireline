"""The order in the crew leader's hand: one page per unit, made for a phone, in English or Tamil.

The page is a single file. Its style, its map and its text arrive together and it asks for nothing more to be
readable, so it stays on the screen when the signal drops. The Tamil is written from the same facts as the
English by fixed sentences; a number check compares the two and falls back to English if they ever differ.
The Tamil sentences were written by a language model and have NOT been read by a Tamil speaker.
"""
from __future__ import annotations

import base64
import html
import io
import re
from datetime import datetime, timedelta

import numpy as np

from . import exports

# Colours of the page. Chosen for sunlight: dark ink on white, checked in tests/test_fieldpage.py.
# HOLD is the ground behind an instruction not to start; its text is INK, its edge WARN.
PAPER, INK, SOFT, LINE, WARN, HOLD = "#ffffff", "#0f1b2d", "#36414f", "#1b56b0", "#a23408", "#fff0dc"

BEARING_TA = {"north": "வடக்கு", "north-east": "வடகிழக்கு", "east": "கிழக்கு", "south-east": "தென்கிழக்கு",
              "south": "தெற்கு", "south-west": "தென்மேற்கு", "west": "மேற்கு", "north-west": "வடமேற்கு"}

STRINGS = {
    "en": {
        "lang": "en", "title": "Fire order", "order": "Order {n}", "issued": "issued {t} after the first report, about {w}",
        "replaces": "It replaces order {n}.", "task": "Your task",
        "line": "Build {m} m of fire line", "attack": "Put out {n} burning edges", "attack1": "Put out {n} burning edge",
        "and": " and ", "none": "No task yet. Stand by.", "withdrawn": "Withdrawn from this fire. Return to base.",
        "closed": "This incident is closed.",
        "where": "{km} km {b} of where you were when the order was given", "start": "Start of the line",
        "mapapp": "Open in a map app", "ontask": "On task by", "fire": "Simulated fire nearby",
        "about": "about {w}", "never": "Not expected within 16 h", "there": "Modelled nearby by issue time",
        "fire_note": "The simulation estimates when fire could reach any task cell or its neighbour without intervention.",
        "review": "Review required. Hold this proposed task for the duty desk.",
        "proposal": "Proposed task", "proposed_line": "{m} m of fire line", "proposed_attack": "Burning edges to treat ({n})",
        "fire_first": "Without intervention, the simulation puts fire at a task cell or its neighbour by the planned start.",
        "route_conflict": "The simulated route conflicts with the proposed timing.",
        "map": "Map", "legend": "North is up. The map is {km} km across; one square is 100 m. Dark: burned. Orange: burning "
                                "when the order was given. Blue: your line, starting at the numbered mark. Grey: other units.",
        "wind": "Wind when the order was given", "wind_v": "{v} m/s from the {b}", "others": "Also on this fire",
        "sim": "Times and places come from a fire simulation run on the reports received. What you see on the ground comes first.",
        "newer": "A newer order has been issued.", "reload": "Show the latest order",
        "nosignal": "No signal since {t}. This is the order as last received.", "print": "Print", "other_lang": "தமிழ்",
        "h": "h", "min": "min", "crew": "Ground crew", "heli": "Helicopter", "desk": "From the duty desk",
        "leave": "Leave your line by", "wayout": "Your way out", "wayin": "Fire across your way in from",
        "leave_crossed": "The fire is expected across your way in before you get there. Do not go through flame: go round "
                         "over burned ground, or wait. Tell the desk if you cannot get through.",
        "leave_way": "Even with this order carried out, the fire is expected across the way you came in. This is 10 minutes "
                     "before the last moment you could still get through. If the fire comes sooner, leave sooner.",
        "leave_clear": "Expected to stay open if this order is carried out",
        "back": "Getting back to where you set out takes about {t}.",
        "leave_late": "The time to leave comes before you can be on task. Do not go in by this way. Tell the desk.",
    },
    "ta": {
        "lang": "ta", "title": "தீயணைப்பு உத்தரவு", "order": "உத்தரவு {n}",
        "issued": "முதல் தகவலுக்கு {t} பிறகு, சுமார் {w} மணிக்கு வழங்கப்பட்டது",
        "replaces": "இது உத்தரவு {n} க்குப் பதிலானது.", "task": "உங்கள் பணி",
        "line": "{m} மீ நீளத்திற்கு தீத்தடுப்புக் கோடு அமைக்கவும்", "attack": "எரியும் {n} விளிம்புகளை அணைக்கவும்",
        "attack1": "எரியும் {n} விளிம்பை அணைக்கவும்", "and": "; ", "none": "இன்னும் பணி இல்லை. காத்திருக்கவும்.",
        "withdrawn": "இந்தத் தீயிலிருந்து திரும்ப அழைக்கப்பட்டீர்கள். தளத்திற்குத் திரும்பவும்.",
        "closed": "இந்த நிகழ்வு முடிக்கப்பட்டது.",
        "where": "உத்தரவு வழங்கப்பட்டபோது நீங்கள் இருந்த இடத்திலிருந்து {b} திசையில் {km} கி.மீ", "start": "கோட்டின் தொடக்கம்",
        "mapapp": "வரைபடச் செயலியில் திறக்கவும்", "ontask": "பணியைத் தொடங்க வேண்டிய நேரம்",
        "fire": "அருகில் தீ பரவும் எனக் கணிக்கப்பட்ட நேரம்",
        "about": "சுமார் {w}", "never": "16 மணி நேரத்திற்குள் எதிர்பார்க்கப்படவில்லை",
        "there": "உத்தரவு வழங்கிய நேரத்திற்குள் அருகில் தீ பரவியிருக்கலாம் எனக் கணிப்பு",
        "fire_note": "யாரும் தடுக்காவிட்டால் பணியிடக் கட்டத்தையோ அடுத்த கட்டத்தையோ தீ அடையக்கூடிய நேரத்தை மாதிரி கணிக்கிறது.",
        "review": "மறுபரிசீலனை தேவை. கட்டுப்பாட்டு அறை உறுதி செய்யும் வரை இப்பணியைத் தொடங்க வேண்டாம்.",
        "proposal": "முன்மொழியப்பட்ட பணி", "proposed_line": "{m} மீ நீளத் தீத்தடுப்புக் கோடு",
        "proposed_attack": "அணைக்க வேண்டிய விளிம்புகள் ({n})",
        "fire_first": "யாரும் தடுக்காவிட்டால் பணி தொடங்கும் நேரத்திற்குள் பணியிடக் கட்டத்திலோ அடுத்த கட்டத்திலோ தீ பரவலாம் என மாதிரி கணிக்கிறது.",
        "route_conflict": "மாதிரியின் கணிப்புப்படி பயணப் பாதையும் பணி நேரமும் பொருந்தவில்லை.",
        "map": "வரைபடம்", "legend": "மேல் பக்கம் வடக்கு. வரைபடத்தின் அகலம் {km} கி.மீ; ஒரு கட்டம் 100 மீ. கருப்பு: எரிந்த பகுதி. "
                                   "ஆரஞ்சு: உத்தரவு வழங்கப்பட்டபோது எரிந்துகொண்டிருந்த பகுதி. நீலம்: உங்கள் கோடு, எண் குறியிலிருந்து "
                                   "தொடங்குகிறது. சாம்பல்: மற்ற குழுக்கள்.",
        "wind": "உத்தரவு வழங்கப்பட்டபோது காற்று", "wind_v": "{b} திசையிலிருந்து வினாடிக்கு {v} மீ",
        "others": "இந்தத் தீயில் பணியிலுள்ள மற்றவர்கள்",
        "sim": "நேரங்களும் இடங்களும், பெறப்பட்ட தகவல்களைக் கொண்டு இயக்கப்பட்ட தீப் பரவல் கணிப்பிலிருந்து வந்தவை. "
               "களத்தில் நீங்கள் காண்பதே முதன்மையானது.",
        "newer": "புதிய உத்தரவு வழங்கப்பட்டுள்ளது.", "reload": "புதிய உத்தரவைக் காட்டு",
        "nosignal": "{t} முதல் இணைப்பு இல்லை. இது கடைசியாகப் பெறப்பட்ட உத்தரவு.", "print": "அச்சிடு", "other_lang": "English",
        "h": "மணி", "min": "நிமி", "crew": "தரைக் குழு", "heli": "ஹெலிகாப்டர்", "desk": "கட்டுப்பாட்டு மேசையிலிருந்து",
        "leave": "கோட்டை விட்டு வெளியேற வேண்டிய இறுதி நேரம்",
        "wayout": "நீங்கள் வெளியேறும் வழி", "wayin": "நீங்கள் செல்லும் வழியைத் தீ கடக்கும் நேரம்",
        "leave_crossed": "நீங்கள் சென்றடைவதற்கு முன்பே தீ உங்கள் வழியைக் கடக்கும் என எதிர்பார்க்கப்படுகிறது. தீச்சுவாலை வழியாகச் "
                         "செல்ல வேண்டாம்: எரிந்து முடிந்த நிலத்தின் வழியாகச் சுற்றிச் செல்லவும், அல்லது காத்திருக்கவும். செல்ல "
                         "முடியாவிட்டால் கட்டுப்பாட்டு மேசைக்குத் தெரிவிக்கவும்.",
        "leave_way": "இந்த உத்தரவு நிறைவேற்றப்பட்டாலும், நீங்கள் வந்த வழியைத் தீ கடக்கும் என எதிர்பார்க்கப்படுகிறது. அந்த வழியில் "
                     "நீங்கள் வெளியேறக்கூடிய கடைசி நேரத்திற்கு 10 நிமிடம் முன் இது. தீ முன்னதாக வந்தால் முன்னதாகவே வெளியேறவும்.",
        "leave_clear": "இந்த உத்தரவு நிறைவேற்றப்பட்டால் வழி திறந்திருக்கும் என எதிர்பார்க்கப்படுகிறது",
        "back": "நீங்கள் புறப்பட்ட இடத்திற்குத் திரும்ப சுமார் {t} ஆகும்.",
        "leave_late": "பணியைத் தொடங்கும் முன்பே வெளியேற வேண்டிய நேரம் வந்துவிடும். இந்த வழியாக உள்ளே செல்ல வேண்டாம். "
                      "கட்டுப்பாட்டு மேசைக்குத் தெரிவிக்கவும்.",
    },
}


def numbers_in(page: str) -> list[str]:
    """Every number a reader sees on a page, in order of size: the two languages must give the same list."""
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return sorted(re.findall(r"\d+(?:\.\d+)?", text), key=lambda v: (float(v), v))


def contrast(a: str, b: str) -> float:
    """Contrast ratio of two colours as WCAG 2 defines it (1 to 21)."""
    def luminance(colour: str) -> float:
        channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, bl = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def qr_svg(text: str, quiet: int = 4) -> str:
    """A QR code for `text` as an SVG picture (made with the encoder that ships with ReportLab)."""
    from reportlab.graphics.barcode import qrencoder
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(text)
    qr.make()
    n = qr.getModuleCount()
    cells = "".join(f"M{c + quiet},{r + quiet}h1v1h-1z" for r in range(n) for c in range(n) if qr.isDark(r, c))
    size = n + 2 * quiet
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<rect width="{size}" height="{size}" fill="#fff"/><path d="{cells}" fill="#000"/></svg>')


def clock(minutes: float, s: dict) -> str:
    m = int(round(minutes))
    return f"{m} {s['min']}" if m < 60 else f"{m // 60} {s['h']} {m % 60:02d} {s['min']}"


def wall(opened_at: str, minutes: float) -> str:
    """The time on the clock, `minutes` after the incident was opened; with the date when that is another day."""
    start = datetime.fromisoformat(opened_at)
    then = start + timedelta(minutes=float(minutes))
    return then.strftime("%H:%M") if then.date() == start.date() else then.strftime("%d/%m %H:%M")


def facts(inc: dict, plan: dict, slot: int, to_latlon=None) -> dict:
    """What one unit has to know from the latest order, as plain values, before any language is chosen."""
    n = len(inc["orders"])
    o = inc["orders"][-1]
    body = o["body"]
    unit = next(u for u in inc["units"] if u["slot"] == slot)
    mine = next((u for u in body["units"] if u["uid"] == slot), None)
    state = next((r["status"] for r in plan["roster"] if r["slot"] == slot), "")
    jobs = mine["jobs"] if mine else []
    line = [(r, c) for r, c, kind in jobs if kind == "line"]
    out = {"incident": inc["id"], "incident_name": inc["name"], "closed": bool(inc["closed"]), "opened_at": inc["opened_at"],
           "slot": slot, "name": unit["name"], "kind": unit["kind"], "withdrawn": state == "withdrawn",
           "order": n, "issued_min": o["at_min"], "line_m": len(line) * 100, "attack": len(jobs) - len(line),
           "has_task": bool(mine and mine.get("first_cell")), "others": []}
    if out["has_task"]:
        out.update(travel_km=mine["travel_km"], bearing=mine["bearing"], start_min=mine["start_min"],
                   leave_min=mine.get("leave_min"), leave_why=mine.get("leave_why"),      # absent on orders made before 20 Dec
                   back_min=mine.get("back_min"), cross_min=mine.get("cross_min"))
        if to_latlon is not None:
            lat, lon = to_latlon(mine["first_cell"][0] + 0.5, mine["first_cell"][1] + 0.5)
            out["latlon"] = (round(lat, 5), round(lon, 5))
        # When the fire would be at this unit's line if nobody stopped it: the first of its cells, or a neighbour, to burn.
        burn = np.array(plan["runs"][0]["burn_step"]).reshape(64, 64)
        near = [burn[r2, c2] for r, c, _ in jobs for r2 in range(max(r - 1, 0), min(r + 2, 64)) for c2 in range(max(c - 1, 0), min(c + 2, 64))]
        reached = [int(v) for v in near if v >= 0]
        out["fire_min"] = min(reached) * plan["scenario"]["dt_min"] if reached else None
        out["fire_there"] = out["fire_min"] is not None and out["fire_min"] <= o["at_min"]
    step = min(body["step"], len(plan["scenario"]["wind_speed"]) - 1)
    out["wind"] = (round(plan["scenario"]["wind_speed"][step], 1), exports.compass(plan["scenario"]["wind_from"][step]))
    for u in body["units"]:
        if u["uid"] != slot and u["jobs"]:
            cells = sum(1 for j in u["jobs"] if j[2] == "line")
            out["others"].append((u["name"], cells * 100, len(u["jobs"]) - cells))
    return out


def _task(f_line: int, f_attack: int, s: dict) -> str:
    parts = ([s["line"].format(m=f_line)] if f_line else []) + \
            ([(s["attack1"] if f_attack == 1 else s["attack"]).format(n=f_attack)] if f_attack else [])
    if s["lang"] == "en":
        parts[1:] = [p[0].lower() + p[1:] for p in parts[1:]]
    return s["and"].join(parts)


def _time(label: str, big: str, small: str = "", cls: str = "") -> str:
    """One row of the page: what the time is for, the time after the first report, and the time on the clock."""
    e = html.escape
    big = f'<span class="t">{e(big)}</span>' if big else ""
    return (f'<div class="time{" " + cls if cls else ""}"><span class="k">{e(label)}</span><span class="v">{big}'
            f'<span class="w">{e(small)}</span></span></div>')


def page(f: dict, lang: str, map_png: bytes | None, map_km: float, base: str) -> str:
    """The page for one unit in one language. `base` is the address of this page without its language."""
    s = STRINGS[lang]
    esc = html.escape
    bearing = (lambda b: BEARING_TA[b]) if lang == "ta" else (lambda b: b)
    issued = s["issued"].format(t=clock(f["issued_min"], s), w=wall(f["opened_at"], f["issued_min"]))
    head = s["order"].format(n=f["order"]) + ", " + issued + "." + (" " + s["replaces"].format(n=f["order"] - 1) if f["order"] > 1 else "")
    blocks = []
    title = s["task"]
    warning = ""
    if f["closed"]:
        blocks.append(f'<p class="big">{esc(s["closed"])}</p>')
    elif f["withdrawn"]:
        blocks.append(f'<p class="big">{esc(s["withdrawn"])}</p>')
    elif not f["has_task"]:
        blocks.append(f'<p class="big">{esc(s["none"])}</p>')
    else:
        why = f.get("leave_why")
        late = f["fire_min"] is not None and f["fire_min"] <= f["start_min"]
        crossed = f.get("cross_min") is not None
        route_conflict = crossed or (why == "way" and f["leave_min"] <= f["start_min"])
        if late or route_conflict:
            title = s["proposal"]
            reasons = []
            if late:
                reasons.append(s["fire_first"])
            if route_conflict:
                reasons.append(s["route_conflict"])
            warning = f'<div class="hold"><p>{esc(s["review"])}</p>' + "".join(f"<p>{esc(r)}</p>" for r in reasons) + "</div>"
            task = s["and"].join(text for text in (
                s["proposed_line"].format(m=f["line_m"]) if f["line_m"] else "",
                s["proposed_attack"].format(n=f["attack"]) if f["attack"] else "",
            ) if text)
        else:
            task = _task(f["line_m"], f["attack"], s)
        blocks.append(f'<p class="big">{esc(task)}</p>'
                      f'<p>{esc(s["where"].format(km=f["travel_km"], b=bearing(f["bearing"])))}</p>')
        if "latlon" in f:
            lat, lon = f["latlon"]
            blocks.append(f'<p class="where"><span class="k">{esc(s["start"])}</span> <span class="n">{lat:.5f}, {lon:.5f}</span></p>')
            if not warning:
                blocks.append(f'<p class="noprint"><a class="btn main" href="geo:{lat:.5f},{lon:.5f}?q={lat:.5f},{lon:.5f}">{esc(s["mapapp"])}</a></p>')
        def at(label: str, minutes: float, cls: str = "") -> str:
            return _time(label, clock(minutes, s), s["about"].format(w=wall(f["opened_at"], minutes)), cls)

        fire = (_time(s["fire"], "", s["never"]) if f["fire_min"] is None else _time(s["fire"], "", s["there"]) if f["fire_there"]
                else at(s["fire"], f["fire_min"]))
        rows = at(s["ontask"], f["start_min"]) + fire
        back = f'<p class="note">{esc(s["back"].format(t=clock(f["back_min"], s)))}</p>' if f.get("back_min") is not None else ""
        after = ""
        if why == "way":                                     # the fire is expected across the way out: the pull-back time
            too_late = f["leave_min"] <= f["start_min"]
            rows += at(s["leave"], f["leave_min"], "leave")
            after += (f'<p class="warn">{esc(s["leave_late"])}</p>' if too_late else "") + f'<p class="note">{esc(s["leave_way"])}</p>' + back
        if crossed:  # the way in can be crossed even when there is a separate deadline for leaving
            rows += at(s["wayin"], f["cross_min"], "leave")
            after += f'<p class="warn">{esc(s["leave_crossed"])}</p>' + ("" if why == "way" else back)
        elif why == "clear":
            rows += _time(s["wayout"], "", s["leave_clear"])
            after += back
        blocks.append(f'<div class="times">{rows}</div>{after}')
        if f["fire_min"] is not None and not late:
            blocks.append(f'<p class="note">{esc(s["fire_note"])}</p>')
    picture = ""
    if map_png and not f["closed"]:
        picture = (f'<section class="map"><h2>{esc(s["map"])}</h2><img alt="" src="data:image/png;base64,{base64.b64encode(map_png).decode()}">'
                   f'<p class="note">{esc(s["legend"].format(km=f"{map_km:.1f}"))}</p></section>')
    others = ""
    if f["others"] and not f["closed"]:
        rows = "".join(f"<li><b>{esc(name)}</b>: {esc(_task(m, a, s))}</li>" for name, m, a in f["others"])
        others = f'<section><h2>{esc(s["others"])}</h2><ul>{rows}</ul></section>'
    v, b = f["wind"]
    other = "en" if lang == "ta" else "ta"
    return f"""<!doctype html>
<html lang="{s['lang']}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(f['name'])}: {esc(s['title'])}</title>
<style>
  :root {{ --paper: {PAPER}; --ink: {INK}; --soft: {SOFT}; --line: {LINE}; --warn: {WARN}; --hold: {HOLD}; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--paper); color: var(--ink); font: 18px/1.45 system-ui, "Noto Sans Tamil", "Nirmala UI", Latha, sans-serif;
          overflow-wrap: break-word; -webkit-text-size-adjust: 100%; }}
  header, main {{ padding-left: max(16px, calc(50vw - 17rem)); padding-right: max(16px, calc(50vw - 17rem)); }}
  header {{ background: var(--ink); color: var(--paper); padding-top: 12px; padding-bottom: 14px; }}
  .id {{ display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 8px 12px; }}
  .id > div {{ flex: 1 1 12rem; min-width: 0; }}
  .id span {{ display: block; font-size: .9rem; }}
  h1 {{ font-size: 1.85rem; line-height: 1.15; margin: 2px 0 0; }}
  .head {{ margin: 8px 0 0; font-weight: 600; font-size: 1rem; }}
  main {{ padding-top: 16px; padding-bottom: 28px; }}
  h2 {{ font-size: 1rem; line-height: 1.4; margin: 0 0 4px; }}
  section {{ margin-top: 26px; }}
  p {{ margin: 6px 0; }} ul {{ margin: 0; padding: 0; list-style: none; }} li {{ padding: 8px 0; border-top: 1px solid #b8c2cc; }}
  .k {{ color: var(--soft); font-size: .95rem; }} .n, .t {{ font-variant-numeric: tabular-nums; }}
  .big {{ font-size: 1.75rem; line-height: 1.25; font-weight: 700; margin: 0 0 6px; text-wrap: balance; }}
  .where .n {{ font-weight: 600; }}
  .times {{ margin: 18px 0 10px; border-bottom: 1px solid var(--ink); }}
  .time {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0 16px; padding: 9px 0; border-top: 1px solid var(--ink); }}
  .time .k {{ flex: 1 1 8rem; }} .time .v {{ flex: 0 1 11.5rem; }}
  .t {{ display: block; font-size: 1.45rem; font-weight: 700; line-height: 1.25; }} .w {{ display: block; font-weight: 600; }}
  .leave {{ border-top-width: 4px; }} .leave .k {{ color: var(--ink); font-weight: 700; }}
  .note {{ color: var(--soft); font-size: .95rem; }}
  .hold {{ margin: 0 0 20px; padding: 12px 14px; background: var(--hold); border: 2px solid var(--warn); border-left-width: 10px; }}
  .hold p:first-child {{ margin-top: 0; font-size: 1.25rem; line-height: 1.35; font-weight: 700; }} .hold p:last-child {{ margin-bottom: 0; }}
  .warn {{ background: var(--hold); border-left: 10px solid var(--warn); padding: 10px 12px; font-weight: 600; }}
  img {{ display: block; width: 100%; height: auto; border: 2px solid var(--ink); }}
  .btn {{ display: inline-flex; align-items: center; justify-content: center; min-height: 48px; padding: 6px 18px; border: 2px solid var(--ink);
          color: var(--ink); background: var(--paper); font: inherit; font-weight: 600; line-height: 1.3; text-align: center; text-decoration: none; border-radius: 6px; }}
  .main {{ background: var(--ink); color: var(--paper); }} header .btn {{ background: none; border-color: var(--paper); color: var(--paper); }}
  .btn:focus-visible {{ outline: 3px solid var(--line); outline-offset: 2px; }} header .btn:focus-visible {{ outline-color: var(--paper); }}
  .bar {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }}
  #state {{ display: none; position: sticky; top: 0; z-index: 1; margin: -16px -16px 16px; padding: 12px 16px; background: var(--hold);
            border-bottom: 3px solid var(--warn); font-weight: 700; }}
  #state.on {{ display: block; }} #state .btn {{ margin-top: 8px; background: var(--ink); color: var(--paper); }}
  @media print {{
    @page {{ margin: 14mm; }}
    .noprint, .bar {{ display: none !important; }}
    body {{ font-size: 11.5pt; }} header, main {{ padding-left: 0; padding-right: 0; }}
    header {{ background: none; color: var(--ink); border-bottom: 2pt solid var(--ink); padding-top: 0; }}
    #state {{ position: static; margin: 0 0 12pt; border: 2pt solid var(--warn); }}
    .hold, .warn, .time, .map, li {{ break-inside: avoid; }} h2 {{ break-after: avoid; }} section {{ margin-top: 14pt; }}
    img {{ width: 95mm; }}
  }}
</style></head>
<body>
<header><div class="id"><div><span>{esc(s['title'])}. {esc(f['incident_name'])}</span><h1>{esc(f['name'])}</h1></div>
<a class="btn noprint" href="{esc(base)}?lang={other}" lang="{other}">{esc(s['other_lang'])}</a></div>
<p class="head">{esc(head)}</p></header>
<main>
<div id="state" role="status"></div>
{warning}
<h2>{esc(title)}</h2>
{''.join(blocks)}
{picture}
<section><h2>{esc(s['wind'])}</h2>
<p>{esc(s['wind_v'].format(v=f"{v:.1f}", b=bearing(b)))}</p></section>
{others}
<section><p class="note">{esc(s['sim'])}</p></section>
<div class="bar"><a class="btn" href="{esc(base)}?lang={lang}">{esc(s['reload'])}</a>
<button class="btn" type="button" onclick="window.print()">{esc(s['print'])}</button></div>
</main>
<script>
(function () {{
  var have = {f['order']}, closed = {str(f['closed']).lower()}, box = document.getElementById("state"), lost = null;
  function show(text, link) {{
    box.textContent = text;
    if (link) {{ var a = document.createElement("a"); a.className = "btn"; a.href = {_js(base + "?lang=" + lang)}; a.textContent = {_js(s['reload'])};
      box.appendChild(document.createElement("br")); box.appendChild(a); }}
    box.className = "on";
  }}
  function check() {{
    fetch({_js(base + "/version")}, {{ cache: "no-store" }}).then(function (r) {{ return r.json(); }}).then(function (v) {{
      lost = null;
      if (v.order > have || v.closed !== closed) show({_js(s['newer'])}, true); else box.className = "";
    }}).catch(function () {{
      if (!lost) {{ var d = new Date(); lost = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }}
      show({_js(s['nosignal'])}.replace("{{t}}", lost), false);
    }});
  }}
  check();                                                   // a page kept on the phone may already have been replaced
  setInterval(check, 60000);
  addEventListener("online", check); addEventListener("offline", check);
  document.addEventListener("visibilitychange", function () {{ if (!document.hidden) check(); }});
}})();
</script>
</body></html>
"""


def _js(text: str) -> str:
    """A string as a JavaScript literal that is safe inside a script element."""
    import json
    return json.dumps(text).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def unit_page(inc: dict, plan: dict, slot: int, lang: str, layers: dict, to_latlon, base: str) -> tuple[str, str]:
    """The page for one unit, and the language it is really in.

    Tamil is served only if it shows the same numbers as the English page; otherwise the English page is.
    """
    f = facts(inc, plan, slot, to_latlon)
    png, km = None, 0.0
    if f["has_task"] and not f["withdrawn"]:
        picture, cells = exports.map_image(layers, plan["runs"][2], inc["orders"][-1]["body"], plan["scenario"]["ignition"], focus=slot)
        buf = io.BytesIO()
        picture.save(buf, "PNG", optimize=True)
        png, km = buf.getvalue(), cells / 10
    english = page(f, "en", png, km, base)
    if lang != "ta":
        return english, "en"
    tamil = page(f, "ta", png, km, base)
    return (tamil, "ta") if numbers_in(tamil) == numbers_in(english) else (english, "en")
