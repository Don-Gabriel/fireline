"""Generate the public Coonoor walkthrough from an isolated example roster."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline import server  # noqa: E402

TARGET = ROOT / "web/src/lib/coonoor.json"


def snapshot(view):
    plan = view["plan"]
    order = view["incident"]["orders"][-1]["body"]
    crew = next(u for u in order["units"] if u["name"] == "Coonoor crew")
    burn = plan["runs"][2]["burn_step"]
    cols = int(len(burn) ** 0.5)
    return {"minute": view["incident"]["at_min"], "area": plan["expect"]["final_ha"],
            "burn": [list(divmod(i, cols)) for i, step in enumerate(burn) if step >= 0],
            "crew": [job[:2] for job in crew["jobs"]],
            "others": [job[:2] for u in order["units"] if u is not crew for job in u["jobs"]]}


def exercise():
    with TemporaryDirectory() as tmp, patch.object(server, "_VIEWS", {}), patch.object(
        server, "_STORE", server.incidents.Store(Path(tmp) / "demo.sqlite")
    ):
        server.store().seed_example_roster()
        ids = {u["name"]: u["id"] for u in server.store().roster()}
        names = ["Coonoor crew", "Ooty crew 1", "Ooty crew 2", "Helicopter 1", "Kotagiri crew"]
        q = server.RunRequest(lat=11.36, lon=76.77, condition="dry_day", seed=5,
                              wind_speed=8, wind_from=90, dryness="very_dry", dispatch_min=60)
        view = server.incident_open(server.OpenIncident(request=q, unit_ids=[ids[n] for n in names]))
        iid = view["incident"]["id"]
        slot = next(u["slot"] for u in view["plan"]["roster"] if u["name"] == names[0])
        frames = [snapshot(view)]
        for report in [server.Report(kind="wind", at_min=60, speed=6, wind_from=180),
                       server.Report(kind="unit_delayed", at_min=80, slot=slot, minutes=30)]:
            frames.append(snapshot(server.incident_report(iid, report)))
        return {"lat": q.lat, "lon": q.lon, "origin": view["plan"]["scenario"]["ignition"], "frames": frames}


if __name__ == "__main__":
    data = exercise()
    print([(f["minute"], f["area"], len(f["crew"])) for f in data["frames"]])
    TARGET.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
