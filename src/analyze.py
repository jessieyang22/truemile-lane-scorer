"""Lane-choice backtest on USDA refrigerated truck rates.

Question: if a truck is loading at a produce origin, how much more per mile
does it earn by picking its destination from past rates, compared with the
average lane out of that origin in the same distance band?

Everything a pick uses comes from weeks strictly before the pick week.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "results"

MPG = 6.5               # typical loaded reefer tractor fuel economy (assumption)
MILES_PER_DAY = 500     # one driver under federal hours-of-service, realistic (assumption)
DWELL_DAYS = 1.0        # load plus unload time per trip (assumption)
LOOKBACK_WEEKS = 4      # trailing window for the picker
MIN_LANES = 3           # an origin/band/week needs this many quoted lanes to count
BANDS = [(0, 800, "short (<800 mi)"), (800, 1600, "mid (800-1599 mi)"), (1600, 10000, "long (1600+ mi)")]
TEXAS_ORIGINS = {"MEXICO CROSSINGS THROUGH SOUTH TEXAS", "LOWER RIO GRANDE VALLEY, TEXAS"}


def band_of(distance):
    for lo, hi, name in BANDS:
        if lo <= distance < hi:
            return name
    return None


def load_rates(path=RAW / "reefer_rates.csv"):
    d = pd.read_csv(path)
    d = d.dropna(subset=["midpoint", "distance"])
    d = d[d.distance > 0]
    d["date"] = pd.to_datetime(d["date"])
    # The Imperial/Coachella origin is published under two regions; collapse duplicates.
    d = (d.groupby(["date", "origin", "destination", "distance"], as_index=False)
           .agg(midpoint=("midpoint", "mean"), availability=("availability", "mean")))
    d["rpm"] = d.midpoint / d.distance
    d["band"] = d.distance.map(band_of)
    d["lane"] = d.origin + " -> " + d.destination
    return d


def load_diesel(path=RAW / "diesel_weekly.csv"):
    f = pd.read_csv(path)
    f = f[f.region == "US"].copy()
    f["date"] = pd.to_datetime(f["date"])
    return f[["date", "diesel_price"]].sort_values("date")


def add_fuel(d, diesel):
    d = pd.merge_asof(d.sort_values("date"), diesel, on="date", direction="backward")
    d["net_rpm"] = d.rpm - d.diesel_price / MPG
    d["trip_days"] = d.distance / MILES_PER_DAY + DWELL_DAYS
    d["net_per_day"] = d.net_rpm * d.distance / d.trip_days
    return d


def add_distance_adjusted(d):
    """rpm_adj = rpm divided by what that origin's lanes paid at that distance the same week.

    Fit log(rpm) = a + b*log(distance) across one origin's quoted lanes in one week.
    rpm_adj above 1 means the lane pays more than its distance alone explains.
    Uses only that week's cross-section, so a pick scored on past rpm_adj never sees the future.
    """
    d = d.copy()
    d["rpm_adj"] = np.nan
    for _, g in d.groupby(["date", "origin"]):
        if len(g) < MIN_LANES or g.distance.nunique() < 2:
            continue
        x, y = np.log(g.distance.values), np.log(g.rpm.values)
        b, a = np.polyfit(x, y, 1)
        d.loc[g.index, "rpm_adj"] = np.exp(y - (a + b * x))
    return d


def shortest_lane_picker(d):
    """Rate-blind baseline: each week take the shortest quoted lane in each origin/band."""
    rows = []
    for (week, origin, band), g in d.groupby(["date", "origin", "band"]):
        if len(g) < MIN_LANES:
            continue
        pick = g.loc[g.distance.idxmin()]
        rows.append({"date": week, "origin": origin, "band": band, "lane": pick.lane,
                     "premium": pick.rpm / g.rpm.mean() - 1, "oracle_premium": g.rpm.max() / g.rpm.mean() - 1})
    return pd.DataFrame(rows)


def picks_for_week(d, week, metric="rpm"):
    """Pick one destination per (origin, band) for `week` using only rows dated before `week`.

    The candidate set is the lanes USDA quoted in `week` (the loads on offer).
    Their week-`week` rates are never read here, only which lanes exist.
    """
    past = d[(d.date < week) & (d.date >= week - pd.Timedelta(weeks=LOOKBACK_WEEKS))]
    hist = past.groupby("lane")[metric].mean().dropna()
    offered = d.loc[d.date == week, ["origin", "band", "lane"]].drop_duplicates()
    offered = offered[offered.lane.isin(hist.index)].copy()
    offered["score"] = offered.lane.map(hist)
    counts = offered.groupby(["origin", "band"]).lane.transform("count")
    offered = offered[counts >= MIN_LANES]
    if offered.empty:
        return offered
    idx = offered.groupby(["origin", "band"]).score.idxmax()
    return offered.loc[idx, ["origin", "band", "lane", "score"]]


def backtest(d, metric="rpm"):
    rows = []
    weeks = sorted(d.date.unique())
    for week in weeks:
        week = pd.Timestamp(week)
        p = picks_for_week(d, week, metric)
        if p.empty:
            continue
        cur = d[(d.date == week) & d[metric].notna()]
        for _, pk in p.iterrows():
            grp = cur[(cur.origin == pk.origin) & (cur.band == pk.band)]
            if pk.lane not in set(grp.lane) or len(grp) < MIN_LANES:
                continue
            realized = grp.loc[grp.lane == pk.lane, metric].iloc[0]
            mean = grp[metric].mean()
            best = grp[metric].max()
            rows.append({"date": week, "origin": pk.origin, "band": pk.band, "lane": pk.lane,
                         "n_lanes": len(grp), "realized": realized, "band_mean": mean, "best": best,
                         "premium": realized / mean - 1, "oracle_premium": best / mean - 1})
    return pd.DataFrame(rows)


def summarize(bt):
    def s(x):
        return {
            "n_picks": int(len(x)),
            "mean_premium_pct": round(100 * x.premium.mean(), 1),
            "median_premium_pct": round(100 * x.premium.median(), 1),
            "hit_rate_pct": round(100 * (x.premium > 0).mean(), 1),
            "oracle_mean_premium_pct": round(100 * x.oracle_premium.mean(), 1),
            "share_of_oracle_pct": round(100 * x.premium.mean() / x.oracle_premium.mean(), 1),
        }
    out = {"all": s(bt)}
    tx = bt[bt.origin.isin(TEXAS_ORIGINS)]
    if len(tx):
        out["texas"] = s(tx)
    out["by_band"] = {b: s(g) for b, g in bt.groupby("band")}
    out["by_year"] = {str(y): s(g) for y, g in bt.groupby(bt.date.dt.year)}
    return out


def distance_trap(d, start):
    """Last 52 weeks: rate per mile vs net revenue per truck-day by distance band."""
    r = d[d.date >= start]
    g = r.groupby("band").agg(lanes_quoted=("rpm", "size"), mean_rpm=("rpm", "mean"),
                              mean_net_rpm=("net_rpm", "mean"), mean_net_per_day=("net_per_day", "mean"))
    g = g.reindex([b[2] for b in BANDS])
    return {b: {"lanes_quoted": int(row.lanes_quoted), "mean_rpm": round(row.mean_rpm, 2),
                "mean_net_rpm": round(row.mean_net_rpm, 2), "mean_net_per_day": round(row.mean_net_per_day, 0)}
            for b, row in g.iterrows()}


def main():
    RESULTS.mkdir(exist_ok=True)
    d = add_distance_adjusted(add_fuel(load_rates(), load_diesel()))
    last = d.date.max()
    start52 = last - pd.Timedelta(weeks=52)

    bt = backtest(d, "rpm")
    bt.to_csv(RESULTS / "backtest_picks.csv", index=False)
    bt_adj = backtest(d, "rpm_adj")
    bt_adj.to_csv(RESULTS / "backtest_picks_distance_adjusted.csv", index=False)
    bt_day = backtest(d, "net_per_day")
    bt_day.to_csv(RESULTS / "backtest_picks_net_per_day.csv", index=False)

    out = {
        "data": {"rows_after_dedup": int(len(d)), "first_week": str(d.date.min().date()),
                 "last_week": str(last.date()), "origins": int(d.origin.nunique()),
                 "lanes": int(d.lane.nunique())},
        "assumptions": {"mpg": MPG, "miles_per_day": MILES_PER_DAY, "dwell_days": DWELL_DAYS,
                        "lookback_weeks": LOOKBACK_WEEKS, "min_lanes": MIN_LANES},
        "rpm_picker": summarize(bt),
        "shortest_lane_baseline": summarize(shortest_lane_picker(d)),
        "distance_adjusted_picker": summarize(bt_adj),
        "net_per_day_picker": summarize(bt_day),
        "distance_trap_last_52w": distance_trap(d, start52),
    }
    (RESULTS / "summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
