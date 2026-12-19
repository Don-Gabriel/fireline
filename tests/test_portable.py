"""The portable risk models: chosen by what a dataset contains, and sensible in direction."""
import numpy as np

from fireline import portable


def test_the_variant_is_chosen_by_what_is_available():
    everything = set(portable.INPUTS)
    assert portable.choose(everything) == "all_seven"
    assert portable.choose(everything - {"rain_mm"}) == "no_rain"
    assert portable.choose({"temperature_c", "humidity_pct", "wind_ms"}) == "weather_three"
    assert portable.choose({"slope_deg", "vegetation_density", "elevation"}) == "land_two"
    assert portable.choose({"temperature_c"}) is None


def test_every_applicable_variant_is_listed_in_order():
    got = portable.applicable(set(portable.INPUTS) - {"rain_mm"})
    assert got == ["no_rain", "weather_three", "land_three", "land_two"]


def test_every_variant_has_a_model_and_a_record():
    card = portable.card()
    assert card["order"] == list(portable.VARIANTS)
    for name, inputs in portable.VARIANTS.items():
        assert (portable.MODEL_DIR / f"risk_portable_{name}.txt").exists()
        assert card["variants"][name]["inputs"] == inputs
        assert 0.5 < card["variants"][name]["held_out_years"]["roc_auc"] < 1.0


def typical(n: int) -> dict:
    """n rows at the median of every input seen in training."""
    seen = portable.card()["inputs"]
    return {c: np.full(n, seen[c]["p50"]) for c in portable.INPUTS}


def test_predictions_are_probabilities_and_repeatable():
    rows = typical(50)
    rows["humidity_pct"] = np.linspace(10, 95, 50)
    p = portable.predict("all_seven", rows)
    assert p.shape == (50,) and np.all((p >= 0) & (p <= 1))
    assert np.array_equal(p, portable.predict("all_seven", rows))


def test_dry_fuel_is_riskier_than_wet_fuel():
    seen = portable.card()["inputs"]
    dry, wet = typical(1), typical(1)
    dry["fuel_moisture"][:] = seen["fuel_moisture"]["p01"]
    wet["fuel_moisture"][:] = seen["fuel_moisture"]["p99"]
    for variant in ("all_seven", "land_three"):
        assert portable.predict(variant, dry)[0] > portable.predict(variant, wet)[0]


def test_values_outside_the_training_range_are_counted():
    rows = typical(10)
    rows["temperature_c"] = np.array([25.0] * 8 + [60.0, -20.0])
    share = portable.outside_training_range(rows)
    assert abs(share["temperature_c"] - 0.2) < 1e-9
    assert share["slope_deg"] == 0.0
