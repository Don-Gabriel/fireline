"""Synthetic dispatch tests. No participant files or labels are needed."""
import json

import numpy as np
import pandas as pd
import pytest

from fireline.blackout_dispatch import Dispatcher


def fleet(*rows):
    return pd.DataFrame(rows, columns=["unit_id", "start_cell", "speed_m_per_min", "capacity_cells", "cooldown_min"])


def grid():
    return np.zeros((4, 64, 64)), np.ones((64, 64), bool)


def test_joint_assignment_covers_more_forecast_mass_than_greedy():
    # Only A can reach both targets. Sending A to the most likely one strands B.
    units = fleet(("B", "C0060", 100, 1, 35), ("A", "C0000", 100, 1, 20))
    p, land = grid()
    p[3, 0, [1, 20]] = [.7, .95]
    rows = Dispatcher(units).plan(18, p, land)
    assert [(r["unit_id"], r["start_cell"], r["target_cell"]) for r in rows] == [
        ("A", "C0000", "C0001"), ("B", "C0060", "C0020")]
    assert [r["eta_min"] for r in rows] == [10, 40]
    # Baseline: units in ID order pick the highest remaining reachable probability.
    remaining = set(np.flatnonzero(p[3]))
    greedy = 0.
    for row in units.sort_values("unit_id").itertuples():
        reach = [i for i in remaining if abs(i - int(row.start_cell[1:])) * 100 <= row.speed_m_per_min * 50]
        if reach:
            picked = max(reach, key=lambda i: p[3].flat[i])
            greedy += p[3].flat[picked]
            remaining.remove(picked)
    total = sum(r["spread_60"] for r in rows)
    assert total == pytest.approx(1.65) and total > greedy == .95
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows
    assert Dispatcher(units.iloc[::-1]).plan(18, p, land) == rows


def test_replan_en_route_does_not_jump_or_consume_a_load_early():
    d = Dispatcher(fleet(("A", "C0000", 60, 1, 25)))
    p, land = grid()
    p[3, 0, 18] = .75
    first, = d.plan(18, p, land)
    assert first["eta_min"] == 30 and first["finish_min"] == 40
    # A new report revises the target before arrival, only 600 m has been travelled.
    p[3] = 0
    p[3, 0, 6] = .55
    revised, = d.plan(19, p, land)
    assert revised["start_cell"] == "C0006" and revised["load_cells"] == 1
    assert revised["eta_min"] == 0 and revised["finish_min"] == 10
    p[3, 0, 7] = .4
    resting, = d.plan(20, p, land)
    assert resting["action"] == "hold" and resting["load_cells"] == 0
    assert resting["cooldown_left_min"] == 30 and resting["target_cell"] is None
    ready, = d.plan(23, p, land)
    assert ready["target_cell"] == "C0007" and ready["load_cells"] == 1


def test_uncertain_spread_but_no_current_fire_affected_or_unreachable_targets():
    d = Dispatcher(fleet(("A", "C0000", 70, 1, 0)))
    p, land = grid()
    p[3, 0, 1:7] = [.4, .85, .98, .9, .99, .99]
    p[0, 0, 3] = .7
    p[1, 0, 4] = .75
    land[:, 5] = False
    row, = d.plan(18, p, land)
    assert row["target_cell"] == "C0002"
    assert row["uncertainty"] == pytest.approx(4 * .85 * .15)
    # A full barrier of active fire cannot be crossed or attacked.
    p[0, :, 1] = .8
    row, = Dispatcher(fleet(("A", "C0000", 70, 1, 0))).plan(18, p, land)
    assert row["action"] == "hold" and row["route"] == ""


def test_lines_are_connected_unique_and_capacity_limited_between_cuts():
    d = Dispatcher(fleet(("A", "C0000", 50, 2, 35), ("B", "C0010", 80, 3, 20)))
    p, land = grid()
    p[3, 0, :11] = .6
    first = d.plan(18, p, land)
    seen = set()
    for row in first:
        cells = [int(x[1:]) for x in row["route"].split()]
        assert len(cells) == row["line_cells"] == row["load_cells"]
        assert row["finish_min"] <= 60 and row["action"] == "build_line"
        assert all(abs(a - b) == 1 for a, b in zip(cells, cells[1:]))
        assert not seen.intersection(cells)
        seen.update(cells)
    second = d.plan(30, p, land)
    for old, new in zip(first, second):
        assert old["start_cell"] == new["start_cell"]  # returned to staging after service and rest
        assert new["load_cells"] == old["load_cells"]
        assert all(int(x[1:]) not in seen for x in new["route"].split())


def test_a_new_front_can_be_planned_after_treated_cells_become_unsafe():
    d = Dispatcher(fleet(("A", "C0000", 100, 8, 30)))
    p, land = grid()
    p[3, 0, 20] = .8
    first, = d.plan(18, p, land)
    assert first["target_cell"] == "C0020"
    p[3] = 0
    p[0, 0, 20] = p[1, 0, 20] = 1
    p[3, 0, 12] = .7
    second, = d.plan(30, p, land)
    assert second["start_cell"] == "C0000" and second["target_cell"] == "C0012"
    assert second["load_cells"] == 7


def test_return_trip_is_speed_limited_and_waits_for_cooldown():
    p, land = grid()
    p[3, 0, 30] = .9
    for capacity, expected in [(1, "C0030"), (2, "C0020")]:
        d = Dispatcher(fleet(("A", "C0000", 100, capacity, 25)))
        d.plan(18, p, land)  # travel 30, work 10, 10 minutes into return or cooldown
        row, = d.plan(23, p, land)
        assert row["start_cell"] == expected


def test_no_signal_no_action_and_invalid_checkpoint_cannot_mutate_the_plan():
    d = Dispatcher(fleet(("A", "C0088", 45, 3, 20)))
    p, land = grid()
    idle, = d.plan(18, p, land)
    assert idle["target_cell"] is idle["eta_min"] is idle["finish_min"] is None
    assert idle["start_cell"] == "C0088"
    with pytest.raises(ValueError):
        d.plan(18, p, land)
    with pytest.raises(ValueError):
        d.plan(30, p * np.nan, land)
    assert d.plan(30, p, land) == [idle]


@pytest.mark.parametrize("row", [("A", "C4096", 45, 1, 5), ("A", "C0001", 0, 5, 1),
                                 ("A", "C0011", 45, -1, 0), ("A", "C0010", 45, 5, -1)])
def test_no_invalid_or_duplicate_resources(row):
    with pytest.raises(ValueError):
        Dispatcher(fleet(row))
    ok = ("A", "C0001", 45, 1, 5)
    with pytest.raises(ValueError):
        Dispatcher(fleet(ok, ok))


def test_after_finish_credit_respects_fire_first_at_both_deadlines():
    from fireline.blackout_dispatch import after_finish
    finish = np.array([1, 2, 3, 4, 5, 6, 7, np.inf])
    expected = [.7, .6, .5, 1/3, 1/6, 0., 0., 0.]
    np.testing.assert_allclose(after_finish(.3, .8, finish), expected, atol=1e-12)
    assert after_finish(.8, .8, 3) == 0


def test_arrival_policy_rejects_late_work_and_prioritises_intercept():
    p, land = grid()
    p[2, 0, 20] = p[3, 0, 20] = .96  # finish 30, first half only
    p[3, 0, 50] = 1                  # finish 60
    p[3, 0, 21] = .5                 # finish 40, second half
    units = fleet(("A", "C0000", 100, 2, 0))
    assert Dispatcher(units).plan(18, p, land)[0]["target_cell"] == "C0020"
    row, = Dispatcher(units, policy="arrival").plan(18, p, land)
    assert row["route"] == "C0021"
    assert row["finish_min"] == 40
    p[3, 0, 21] = 0
    assert Dispatcher(units, policy="arrival").plan(18, p, land)[0]["action"] == "hold"
    with pytest.raises(ValueError):
        Dispatcher(units, policy="unknown")


def test_arrival_policy_preserves_fleet_limits_and_adjacency():
    p, land = grid()
    p[3, 0, :15] = .6
    p[0, 0, 0] = .9
    land[0, 2] = False
    d = Dispatcher(fleet(("A", "C0001", 100, 1, 25), ("B", "C0004", 100, 5, 10)), policy="arrival")
    a, b = d.plan(18, p, land)
    assert a["route"] == "C0001"
    assert 1 < b["line_cells"] <= 3
    cells = [int(c[1:]) for c in b["route"].split()]
    assert all(x > 2 for x in cells) and len(set(cells)) == len(cells)
    assert all(abs(i-j) == 1 for i, j in zip(cells, cells[1:]))
    assert b["finish_min"] < 60
    assert d.plan(19, p, land)[0]["cooldown_left_min"] == 30
    with pytest.raises(ValueError):
        d.plan(19, p, land)


def test_front_preserves_boundaries_and_returns_to_buffered_staging():
    p, land = grid()
    p[3, 0, 30] = .7
    p[3, 0, 50] = 1.
    p[2, 0, 20] = p[3, 0, 20] = .95
    d = Dispatcher(fleet(("A", "C0000", 100, 2, 25)), policy="front")
    row, = d.plan(18, p, land)
    assert row["route"] == "C0030" and row["finish_min"] == 40
    # Still on the original route at minute 20, then work and withdraw.
    assert (20, 20, False) in d.units[0].schedule
    assert d.units[0].schedule[-1] == (23, 27, False)
    p.fill(0)
    row, = d.plan(30, p, land)
    assert row["start_cell"] == "C0027" and row["load_cells"] == 1
    assert row["action"] == "hold"


def test_front_requires_a_buffer_and_returns_after_emptying_load():
    for cap in (1, 2):
        p, land = grid()
        p[3, 0, 30] = .7
        if cap == 2:
            # Exposure next to the return path forbids waiting there.
            p[1, 1, :31] = .4
        d = Dispatcher(fleet(("A", "C0000", 100, cap, 25)), policy="front")
        d.plan(18, p, land)
        assert d.units[0].schedule[-1][1] == 0
        if cap == 1:
            assert d.units[0].schedule[-1][0] == 28
            row, = d.plan(23, p, land)
            assert row["action"] == "hold" and row["cooldown_left_min"] == 20


def test_timing_review_uses_actual_work_ticks_and_never_counts_transit_or_holds():
    from fireline.blackout_dispatch import timing_review
    d = Dispatcher(fleet(("A", "C0000", 100, 2, 25), ("B", "C0020", 40, 2, 0)))
    p, land = grid()
    p[0, 0, 20] = .9
    p[1, 0, 20] = .95
    p[1, 0, 25:27] = [.1, .1]
    p[2, 0, 25:27] = [.3, .1]
    p[3, 0, 25:27] = [.8, .25]
    orders = d.plan(18, p, land)
    before = [u.schedule.copy() for u in d.units]
    assert orders[0]["route"] == "C0025 C0026" and orders[1]["action"] == "hold"
    rows = timing_review("X", 18, p, d)
    assert [r["cell_id"] for r in rows] == ["C0025", "C0026"]
    assert [r["finish_min"] for r in rows] == [40, 60]
    assert rows[0]["spread_after_finish"] == pytest.approx(1/3)
    assert rows[0]["affected_by_finish"] == pytest.approx(.9-1/3)
    assert rows[1]["spread_after_finish"] == 0
    assert rows[1]["affected_by_finish"] == pytest.approx(.35)
    assert rows[1]["at_horizon"]
    assert [u.schedule for u in d.units] == before
