"""The briefing text must never state a figure that is not in the situation."""
import numpy as np

from fireline.briefing import prompt_text, reference_briefing, situation, unsupported_numbers
from fireline.env import FirelineEnv
from fireline.mincut import MinCutContainment
from fireline.scenarios import make_scenario


def test_number_check_catches_an_invented_figure():
    prompt = "Fire: 12 ha burned; wind 6.5 m/s"
    assert unsupported_numbers(prompt, "The fire has burned 12 ha in a 6.5 m/s wind.") == []
    assert unsupported_numbers(prompt, "The fire has burned 15 ha.") == ["15"]


def test_reference_briefings_only_use_figures_from_the_situation():
    rng = np.random.default_rng(0)
    checked = 0
    for seed, condition in ((2000, "severe"), (2001, "windshift"), (2002, "second_ignition")):
        env = FirelineEnv(make_scenario(seed, condition, dispatch_delay=12))
        pol = MinCutContainment(seed=seed)
        pol.reset(env)
        for _ in range(40):
            if not env.spreading:
                break
            env.step(pol.act(env))
            s = situation(env, pol)
            assert unsupported_numbers(prompt_text(s), reference_briefing(s, rng)) == []
            checked += 1
    assert checked > 20
