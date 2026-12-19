"""The fine-tuning set: only checked briefings go up, and the request pacing holds."""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from finetune_briefing_model import checked_rows          # noqa: E402
from make_teacher_dataset import Pace                     # noqa: E402

STATE = "INCIDENT STATE at 120 minutes after ignition\nWind: 6.0 m/s from the east\nFire: 14 ha burned"


def test_only_briefings_with_supported_numbers_are_uploaded():
    df = pd.DataFrame({
        "prompt": [STATE, STATE + "\nStatus: contained", STATE],
        "completion": ["At 120 minutes the fire has burned 14 ha under a 6.0 m/s wind.",
                       "The fire has burned 41 ha.",                       # 41 is not in the state
                       "A duplicate state, which must not be sent twice: 14 ha."],
    })
    kept = checked_rows(df)
    assert list(kept["completion"]) == ["At 120 minutes the fire has burned 14 ha under a 6.0 m/s wind."]


def test_requests_are_spaced_out():
    pace = Pace(per_minute=600)                              # one start every 0.1 s
    t0 = time.monotonic()
    for _ in range(4):
        pace.wait()
    assert time.monotonic() - t0 >= 0.29