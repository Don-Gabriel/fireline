"""The record: who is on the roster, which fires are open, what was reported and what was ordered.

One SQLite file. Rows are added and never changed (the database itself refuses an UPDATE or a DELETE), so
the record can be read back as it stood at any moment. Nothing here simulates a fire: this is the memory,
and `server.py` plans from it.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))
MAX_MIN = 16 * 60                       # an incident is planned over sixteen hours
KINDS = ("crew", "heli")
FIELD_REPORTS = ("line_finished", "unit_joined")

SCHEMA = """
CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    kind TEXT NOT NULL CHECK (kind IN ('crew', 'heli')), home_name TEXT NOT NULL,
    lat REAL NOT NULL CHECK (lat BETWEEN -90 AND 90), lon REAL NOT NULL CHECK (lon BETWEEN -180 AND 180),
    example INTEGER NOT NULL DEFAULT 0 CHECK (example IN (0, 1)), added_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS unit_retired (
    unit_id INTEGER PRIMARY KEY REFERENCES units(id), at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    opened_at TEXT NOT NULL, request TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS incident_units (
    incident_id INTEGER NOT NULL REFERENCES incidents(id), slot INTEGER NOT NULL CHECK (slot >= 0),
    unit_id INTEGER NOT NULL REFERENCES units(id), PRIMARY KEY (incident_id, slot), UNIQUE (incident_id, unit_id));
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, incident_id INTEGER NOT NULL REFERENCES incidents(id),
    at_min INTEGER NOT NULL CHECK (at_min BETWEEN 0 AND 960),
    kind TEXT NOT NULL CHECK (kind IN ('opened', 'wind', 'unit_delayed', 'unit_lost', 'fire_seen', 'note', 'closed')),
    payload TEXT NOT NULL, entered_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, incident_id INTEGER NOT NULL REFERENCES incidents(id),
    event_id INTEGER NOT NULL REFERENCES events(id), at_min INTEGER NOT NULL CHECK (at_min BETWEEN 0 AND 960),
    body TEXT NOT NULL, changes TEXT NOT NULL, issued_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_by_incident ON events (incident_id, id);
CREATE INDEX IF NOT EXISTS orders_by_incident ON orders (incident_id, id);
CREATE INDEX IF NOT EXISTS incident_units_by_unit ON incident_units (unit_id);
"""
TABLES = ("units", "unit_retired", "incidents", "incident_units", "events", "orders")
# The record is append-only, and the database enforces it.
GUARDS = "".join(
    f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} "
    f"BEGIN SELECT RAISE(ABORT, 'the record is append-only: rows are never changed or removed'); END;\n"
    for t in TABLES for verb in ("UPDATE", "DELETE"))

# ASSUMPTION: an example roster so the system can be tried. These are not the real stations of the
# Nilgiris forest divisions; the officer retires them and enters their own.
EXAMPLE_ROSTER = (
    ("Ooty crew 1", "crew", "Udhagamandalam", 11.41268, 76.70305),
    ("Ooty crew 2", "crew", "Udhagamandalam", 11.41268, 76.70305),
    ("Coonoor crew", "crew", "Coonoor", 11.34594, 76.79653),
    ("Kotagiri crew", "crew", "Kotagiri", 11.42304, 76.86582),
    ("Gudalur crew", "crew", "Gudalur", 11.49924, 76.49239),
    ("Masinagudi crew", "crew", "Masinagudi", 11.56829, 76.63897),
    ("Kundah crew", "crew", "Kundah", 11.28099, 76.64989),
    ("Helicopter 1", "heli", "Udhagamandalam", 11.41268, 76.70305),
)


class Refused(ValueError):
    """The record does not allow this, and the message says why in plain words."""


def now_text() -> str:
    return datetime.now(IST).replace(tzinfo=None).isoformat(timespec="seconds")


def default_path() -> Path:
    return Path(os.environ.get("FIRELINE_DB") or ROOT / "data" / "incidents.sqlite")


def _number(payload: dict, key: str, lo: float, hi: float, what: str) -> float:
    try:
        v = float(payload[key])
    except (KeyError, TypeError, ValueError):
        raise Refused(f"{what} is missing or is not a number.") from None
    if not lo <= v <= hi:
        raise Refused(f"{what} must be between {lo:g} and {hi:g}.")
    return v


def line_cells(cells) -> list[list[int]]:
    """A continuous, non-repeating stretch on the incident sheet."""
    if not isinstance(cells, list) or not 1 <= len(cells) <= 64 * 64:
        raise Refused("Mark the finished line on the map.")
    seen = set()
    previous = None
    for cell in cells:
        if not (isinstance(cell, (list, tuple)) and len(cell) == 2
                and all(type(v) is int and 0 <= v < 64 for v in cell)):
            raise Refused("Every point on the line must be on the map.")
        point = tuple(cell)
        if point in seen:
            raise Refused("A line cannot visit the same cell twice.")
        if previous and max(abs(a - b) for a, b in zip(point, previous)) > 1:
            raise Refused("Each cell in the line must touch the previous one.")
        seen.add(point)
        previous = point
    return [list(cell) for cell in cells]


class Store:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA + GUARDS)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:                                            # one transaction: all of it or none of it
                yield db
        finally:
            db.close()

    # ---- roster ------------------------------------------------------------------------------------------
    def seed_example_roster(self, at: str | None = None) -> int:
        """Put the example roster in if there is no unit at all. Returns how many were added."""
        with self._db() as db:
            if db.execute("SELECT count(*) FROM units").fetchone()[0]:
                return 0
            db.executemany("INSERT INTO units (name, kind, home_name, lat, lon, example, added_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                           [(*u, at or now_text()) for u in EXAMPLE_ROSTER])
            return len(EXAMPLE_ROSTER)

    def add_unit(self, name: str, kind: str, home_name: str, lat: float, lon: float, at: str | None = None) -> int:
        name, home_name = str(name).strip(), str(home_name).strip()
        if not 1 <= len(name) <= 60:
            raise Refused("A unit needs a name of 1 to 60 characters.")
        if kind not in KINDS:
            raise Refused("A unit is a ground crew or a helicopter.")
        with self._db() as db:
            taken = db.execute("SELECT 1 FROM units u WHERE u.name = ? AND NOT EXISTS "
                               "(SELECT 1 FROM unit_retired r WHERE r.unit_id = u.id)", (name,)).fetchone()
            if taken:
                raise Refused(f"There is already a unit called {name}.")
            return db.execute("INSERT INTO units (name, kind, home_name, lat, lon, example, added_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                              (name, kind, home_name or "unnamed place", float(lat), float(lon), at or now_text())).lastrowid

    def retire_unit(self, unit_id: int, at: str | None = None) -> None:
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            unit = {u["id"]: u for u in self._roster(db)}.get(unit_id)
            if unit is None:
                raise Refused("There is no such unit.")
            if unit["retired"]:
                raise Refused(f"{unit['name']} has already been taken off the roster.")
            if unit["incident_id"] is not None:
                raise Refused(f"{unit['name']} is committed to incident {unit['incident_id']}. Close that incident first.")
            db.execute("INSERT INTO unit_retired (unit_id, at) VALUES (?, ?)", (unit_id, at or now_text()))

    def _roster(self, db) -> list[dict]:
        rows = db.execute("""
            SELECT u.id, u.name, u.kind, u.home_name, u.lat, u.lon, u.example, u.added_at, r.at AS retired_at,
                   (SELECT iu.incident_id FROM incident_units iu
                     WHERE iu.unit_id = u.id AND NOT EXISTS
                           (SELECT 1 FROM events e WHERE e.incident_id = iu.incident_id AND e.kind = 'closed')
                     ORDER BY iu.incident_id DESC LIMIT 1) AS incident_id
              FROM units u LEFT JOIN unit_retired r ON r.unit_id = u.id ORDER BY u.id""").fetchall()
        return [{**dict(r), "example": bool(r["example"]), "retired": r["retired_at"] is not None} for r in rows]

    def roster(self, include_retired: bool = False) -> list[dict]:
        """Every unit, with the open incident it is committed to (None = free)."""
        with self._db() as db:
            return [u for u in self._roster(db) if include_retired or not u["retired"]]

    # ---- incidents ---------------------------------------------------------------------------------------
    def open_incident(self, name: str, request: dict, unit_ids: list[int], opened: dict, at: str | None = None) -> int:
        """Open an incident and commit the named units to it. `opened` is what was resolved at that moment
        (where the fire is, the weather series), kept so that every later re-plan starts from the same facts."""
        name = str(name).strip()
        if not 1 <= len(name) <= 120:
            raise Refused("An incident needs a name of 1 to 120 characters.")
        if len(set(unit_ids)) != len(unit_ids):
            raise Refused("A unit was named twice.")
        at = at or now_text()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")   # reserve the writer before checking who is available
            roster = {u["id"]: u for u in self._roster(db)}
            for uid in unit_ids:
                u = roster.get(uid)
                if u is None or u["retired"]:
                    raise Refused(f"Unit {uid} is not on the roster.")
                if u["incident_id"] is not None:
                    raise Refused(f"{u['name']} is already committed to incident {u['incident_id']}.")
            iid = db.execute("INSERT INTO incidents (name, opened_at, request) VALUES (?, ?, ?)",
                             (name, at, json.dumps(request))).lastrowid
            db.executemany("INSERT INTO incident_units (incident_id, slot, unit_id) VALUES (?, ?, ?)",
                           [(iid, slot, uid) for slot, uid in enumerate(unit_ids)])
            db.execute("INSERT INTO events (incident_id, at_min, kind, payload, entered_at) VALUES (?, 0, 'opened', ?, ?)",
                       (iid, json.dumps(opened), at))
            return iid

    def _incident(self, db, incident_id: int) -> dict:
        row = db.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            raise Refused("There is no such incident.")
        units = [dict(r) for r in db.execute(
            "SELECT iu.slot, u.id AS unit_id, u.name, u.kind, u.home_name, u.lat, u.lon FROM incident_units iu "
            "JOIN units u ON u.id = iu.unit_id WHERE iu.incident_id = ? ORDER BY iu.slot", (incident_id,))]
        events = [{**dict(r), "payload": json.loads(r["payload"])} for r in db.execute(
            "SELECT id, at_min, kind, payload, entered_at FROM events WHERE incident_id = ? ORDER BY id", (incident_id,))]
        # Older stores have a fixed CHECK on kind. Structured notes extend it without replacing the log.
        for event in events:
            if event["kind"] == "note" and event["payload"].get("_report") in FIELD_REPORTS:
                event["kind"] = event["payload"].pop("_report")
        orders = [{**dict(r), "body": json.loads(r["body"]), "changes": json.loads(r["changes"])} for r in db.execute(
            "SELECT id, event_id, at_min, body, changes, issued_at FROM orders WHERE incident_id = ? ORDER BY id", (incident_id,))]
        closed = next((e for e in events if e["kind"] == "closed"), None)
        return {"id": row["id"], "name": row["name"], "opened_at": row["opened_at"], "request": json.loads(row["request"]),
                "units": units, "events": events, "orders": orders, "closed": closed is not None,
                "closed_at_min": closed["at_min"] if closed else None,
                "at_min": max(e["at_min"] for e in events)}

    def incident(self, incident_id: int) -> dict:
        with self._db() as db:
            return self._incident(db, incident_id)

    def incidents(self) -> list[dict]:
        """Every incident, newest first, without the long parts."""
        with self._db() as db:
            out = []
            for (iid,) in db.execute("SELECT id FROM incidents ORDER BY id DESC").fetchall():
                inc = self._incident(db, iid)
                last = inc["orders"][-1]["body"] if inc["orders"] else {}
                out.append({"id": inc["id"], "name": inc["name"], "opened_at": inc["opened_at"], "closed": inc["closed"],
                            "at_min": inc["at_min"], "units": len(inc["units"]), "updates": len(inc["events"]) - 1 - int(inc["closed"]),
                            "orders": len(inc["orders"]), "expect": last.get("expect")})
            return out

    def add_event(self, incident_id: int, kind: str, at_min: int, payload: dict, at: str | None = None) -> int:
        """Record something reported from the field. Refused with the reason if it does not fit the record."""
        payload = dict(payload or {})
        text = str(payload.get("text", "")).strip()[:500]
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            inc = self._incident(db, incident_id)
            if inc["closed"]:
                raise Refused("This incident is closed. Nothing more can be added to it.")
            try:
                at_min = int(at_min)
            except (TypeError, ValueError):
                raise Refused("The time of the report is missing.") from None
            if at_min < inc["at_min"]:
                raise Refused(f"The last entry was at {inc['at_min']} minutes. A report cannot be entered before it.")
            if at_min > MAX_MIN:
                raise Refused(f"An incident is planned over {MAX_MIN // 60} hours. Close this one and open another.")
            slots = {u["slot"]: u for u in inc["units"]}
            lost = {e["payload"]["slot"] for e in inc["events"] if e["kind"] == "unit_lost"}
            if kind == "wind":
                clean = {"speed": _number(payload, "speed", 0, 25, "The wind speed"), "from": _number(payload, "from", 0, 360, "The wind direction")}
            elif kind == "unit_joined":
                uid = payload.get("unit_id")
                unit = next((u for u in self._roster(db) if u["id"] == uid), None)
                if type(uid) is not int or unit is None or unit["retired"]:
                    raise Refused("That unit is not on the roster.")
                if unit["incident_id"] is not None:
                    raise Refused(f"{unit['name']} is already committed to incident {unit['incident_id']}.")
                slot = len(slots)    # withdrawn units keep their original numbers
                if slot >= 12:
                    raise Refused("An incident can have at most 12 units.")
                db.execute("INSERT INTO incident_units (incident_id, slot, unit_id) VALUES (?, ?, ?)",
                           (incident_id, slot, uid))
                clean = {"slot": slot, "unit_id": uid}
            elif kind == "line_finished":
                cells = line_cells(payload.get("cells"))
                finished = {tuple(c) for e in inc["events"] if e["kind"] == kind for c in e["payload"]["cells"]}
                if all(tuple(c) in finished for c in cells):
                    raise Refused("That line has already been reported as finished.")
                clean = {"cells": cells}
            elif kind in ("unit_delayed", "unit_lost"):
                try:
                    slot = int(payload["slot"])
                except (KeyError, TypeError, ValueError):
                    raise Refused("Say which unit.") from None
                if slot not in slots:
                    raise Refused("That unit is not on this incident.")
                if slot in lost:
                    raise Refused(f"{slots[slot]['name']} has already been withdrawn from this incident.")
                clean = {"slot": slot}
                if kind == "unit_delayed":
                    clean["minutes"] = int(_number(payload, "minutes", 10, 600, "The delay in minutes"))
            elif kind == "fire_seen":
                cell = payload.get("cell")
                if not (isinstance(cell, (list, tuple)) and len(cell) == 2 and all(isinstance(v, int) and 0 <= v < 64 for v in cell)):
                    raise Refused("Mark on the map where the fire was seen.")
                clean = {"cell": [int(cell[0]), int(cell[1])]}
            elif kind == "note":
                if not text:
                    raise Refused("The note is empty.")
                clean = {}
            elif kind == "closed":
                clean = {}
            else:
                raise Refused("That kind of report is not known.")
            if text:
                clean["text"] = text
            if kind in FIELD_REPORTS:
                clean["_report"] = kind
                kind = "note"
            return db.execute("INSERT INTO events (incident_id, at_min, kind, payload, entered_at) VALUES (?, ?, ?, ?, ?)",
                              (incident_id, at_min, kind, json.dumps(clean), at or now_text())).lastrowid

    def add_order(self, incident_id: int, event_id: int, at_min: int, body: dict, changes: list, at: str | None = None) -> int:
        with self._db() as db:
            return db.execute("INSERT INTO orders (incident_id, event_id, at_min, body, changes, issued_at) VALUES (?, ?, ?, ?, ?, ?)",
                              (incident_id, event_id, int(at_min), json.dumps(body), json.dumps(changes), at or now_text())).lastrowid
