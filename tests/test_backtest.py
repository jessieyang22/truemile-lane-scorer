import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import analyze as A  # noqa: E402


def toy():
    weeks = pd.date_range("2025-01-07", periods=8, freq="7D")
    rows = []
    for i, w in enumerate(weeks):
        for dest, dist, base in [("A", 2000, 3.0), ("B", 2100, 3.4), ("C", 2200, 3.1)]:
            rows.append({"date": w, "origin": "O", "destination": dest, "distance": dist,
                         "midpoint": base * dist * (1 + 0.01 * i), "availability": 3})
    d = pd.DataFrame(rows)
    d["rpm"] = d.midpoint / d.distance
    d["band"] = d.distance.map(A.band_of)
    d["lane"] = d.origin + " -> " + d.destination
    return d, weeks


def test_picks_ignore_same_week_and_future_rates():
    d, weeks = toy()
    week = weeks[5]
    before = A.picks_for_week(d, week)
    assert list(before.lane) == ["O -> B"]
    # Make lane C the best by far in the pick week and after. The pick must not change.
    d2 = d.copy()
    d2.loc[(d2.date >= week) & (d2.destination == "C"), "rpm"] = 99.0
    after = A.picks_for_week(d2, week)
    assert list(after.lane) == list(before.lane)
    assert np.allclose(after.score.values, before.score.values)


def test_backtest_premium_math():
    d, _ = toy()
    bt = A.backtest(d, "rpm")
    assert (bt.lane == "O -> B").all()
    r = bt.iloc[0]
    assert abs(r.premium - (r.realized / r.band_mean - 1)) < 1e-12
    assert r.oracle_premium >= r.premium - 1e-12


def test_raw_rpm_is_midpoint_over_distance():
    raw = pd.read_csv(A.RAW / "reefer_rates.csv").dropna(subset=["rpm", "midpoint", "distance"])
    assert (raw.midpoint / raw.distance - raw.rpm).abs().max() < 0.01


def test_dedup_has_unique_lane_weeks():
    d = A.load_rates()
    assert not d.duplicated(["date", "origin", "destination"]).any()


def test_distance_adjusted_is_centered():
    d = A.add_distance_adjusted(A.add_fuel(A.load_rates(), A.load_diesel()))
    # The log residuals of each origin-week fit average to zero.
    g = np.log(d.rpm_adj.dropna()).groupby([d.date, d.origin]).mean()
    assert g.abs().max() < 1e-9
