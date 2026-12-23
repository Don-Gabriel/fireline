"""The interface's design rules that can be checked without a browser: colours readable, one source for each colour,
nothing fetched from outside, and the parts of the desk that a redesign must not lose."""
import re
from pathlib import Path

import pytest

from fireline import exports, fieldpage

WEB = Path(__file__).resolve().parents[1] / "web"
CSS = (WEB / "src/app/globals.css").read_text(encoding="utf-8")
DRAW = (WEB / "src/lib/mapdraw.ts").read_text(encoding="utf-8")
SOURCES = {p.name: p.read_text(encoding="utf-8") for p in (WEB / "src").rglob("*.tsx")}
TOKEN = dict(re.findall(r"^  --([a-z-]+): (#[0-9a-f]{6});", CSS.split(":root {", 1)[1].split("\n}", 1)[0], flags=re.M))


@pytest.mark.parametrize("text,ground,least", [
    ("ink", "sheet", 7), ("ink", "rail", 7), ("ink", "paper", 7), ("ink", "plan-tint", 7),
    ("ink-soft", "sheet", 4.5), ("ink-soft", "rail", 4.5), ("ink-soft", "paper", 4.5), ("ink-soft", "plan-tint", 4.5),
    ("caution", "sheet", 4.5), ("caution", "caution-tint", 4.5), ("ok", "paper", 4.5), ("ok", "sheet", 4.5), ("ok", "ok-tint", 4.5),
    ("danger", "paper", 4.5), ("danger", "danger-tint", 4.5), ("s-mincut", "paper", 4.5), ("s-mincut", "sheet", 4.5),
    ("edge", "paper", 3), ("edge", "sheet", 3), ("edge", "rail", 3),                                # the edge of a control
    ("s-none", "paper", 3), ("s-nearest", "paper", 3), ("s-mincut", "paper", 3), ("ember", "ink", 3),   # marks
])
def test_text_and_marks_stand_out_from_their_ground(text, ground, least):
    assert fieldpage.contrast(TOKEN[text], TOKEN[ground]) >= least


def test_the_map_the_page_and_the_paper_use_the_same_colours():
    drawn = dict(re.findall(r'^const (\w+) = "(#[0-9a-f]{6})";', DRAW, flags=re.M))
    for name, token in {"INK": "ink", "CONTOUR": "contour", "FLAME": "flame", "EMBER": "ember", "CHAR": "char", "MINCUT": "s-mincut"}.items():
        assert drawn[name] == TOKEN[token], name
    rgb = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in TOKEN.items()}
    assert (exports.INK, exports.CHAR, exports.PLAN) == (rgb["ink"], rgb["char"], rgb["s-mincut"])
    assert exports.FLAME == rgb["flame"]
    tints = re.search(r"COVER_TINT = \[(.*?)\]", DRAW).group(1)
    assert tuple(re.findall(r"#[0-9a-f]{6}", tints)) == exports.COVER_TINT


def test_an_instruction_to_hold_is_readable_outdoors():
    assert fieldpage.contrast(fieldpage.INK, fieldpage.HOLD) >= 12
    assert fieldpage.contrast(fieldpage.WARN, fieldpage.PAPER) >= 4.5


def test_the_interface_fetches_nothing_from_outside():
    links = {"https://www.openstreetmap.org/copyright", "https://open-meteo.com/"}                 # credits, opened only on a click
    for name, text in SOURCES.items():
        for url in re.findall(r"https?://[^\s\"'`<)]+", text):
            assert url in links or "w3.org" in url, (name, url)
    assert "url(http" not in CSS and "@import url" not in CSS


def test_reduced_motion_strong_contrast_forced_colours_and_print_are_provided_for():
    for query in ("prefers-reduced-motion: reduce", "prefers-contrast: more", "forced-colors: active", "@media print"):
        assert query in CSS, query


def test_every_view_warning_and_export_is_still_offered():
    everything = re.sub(r"\s+", " ", " ".join(SOURCES.values()))
    for name in ("Plan an incident", "Incidents", "Compare three responses", "Daily bulletin", "Where fire is likely", "Blackout", "Live trial",
                 "The evidence", "Guided demo", "Simulation exercise", "Proposed response, not in force", "Open the pages in Tamil", "One page, PDF",
                 "Plain text", "KML", "GeoJSON", "After-action report", "Close it for good", "no clear advantage on area burned"):
        assert name in everything, name


def test_no_units_is_answered_before_the_planner_is_asked():
    """With no crews and no helicopters the planner has nothing to order and fails; the desk says so instead."""
    for name in ("incident-view", "response-view"):
        text = SOURCES[f"{name}.tsx"]
        assert "Set at least one ground crew or helicopter" in text, name


def test_enter_in_the_position_fields_goes_to_that_position():
    """Inside the plan form, a bare Enter would plan the old fire again and drop the position just typed."""
    text = SOURCES["incident-view.tsx"]
    group = text[text.index('aria-label="Position of the fire"'):][:400]
    assert 'e.key === "Enter"' in group and "goTyped()" in group
