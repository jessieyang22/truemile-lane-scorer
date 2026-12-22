"""Fails if any README headline number differs from results/summary.json."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = json.loads((ROOT / "results" / "summary.json").read_text())
README = (ROOT / "README.md").read_text()

D = S["distance_adjusted_picker"]
T = S["distance_trap_last_52w"]
EXPECTED = {
    "Distance-adjusted picker, mean premium per mile vs band average": f"{D['all']['mean_premium_pct']}%",
    "Distance-adjusted picker, weeks it beat the band average": f"{D['all']['hit_rate_pct']}%",
    "Distance-adjusted picker, share of the best-lane (oracle) premium captured": f"{D['all']['share_of_oracle_pct']}%",
    "Distance-adjusted picker, Texas origins, mean premium": f"{D['texas']['mean_premium_pct']}%",
    "Rate per mile picker, mean premium": f"{S['rpm_picker']['all']['mean_premium_pct']}%",
    "Rate-blind shortest-lane baseline, mean premium": f"{S['shortest_lane_baseline']['all']['mean_premium_pct']}%",
    "Distance-adjusted picker, 2026 share of oracle captured": f"{D['by_year']['2026']['share_of_oracle_pct']}%",
    "Distance-adjusted picker, 2026 hit rate": f"{D['by_year']['2026']['hit_rate_pct']}%",
    "Last 52 weeks, short lanes mean rate per mile": f"${T['short (<800 mi)']['mean_rpm']:.2f}",
    "Last 52 weeks, long lanes mean rate per mile": f"${T['long (1600+ mi)']['mean_rpm']:.2f}",
    "Last 52 weeks, short lanes net revenue per truck-day": f"${T['short (<800 mi)']['mean_net_per_day']:.0f}",
    "Last 52 weeks, long lanes net revenue per truck-day": f"${T['long (1600+ mi)']['mean_net_per_day']:.0f}",
}


def headline_table():
    block = README.split("<!-- HEADLINE START -->")[1].split("<!-- HEADLINE END -->")[0]
    rows = {}
    for line in block.strip().splitlines()[2:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows[cells[0]] = cells[1]
    return rows


def test_headline_table_matches_results():
    rows = headline_table()
    assert set(rows) == set(EXPECTED), "README headline rows and checks are out of sync"
    for k, v in EXPECTED.items():
        assert rows[k] == v, f"{k}: README {rows[k]} vs results {v}"


def test_prose_numbers_appear_in_table_or_data():
    # Every % or $ figure in the 'What this says' prose must be one of the checked values.
    prose = README.split("What this says")[1].split("Full numbers")[0]
    allowed = set(EXPECTED.values())
    for m in re.findall(r"\$\d[\d,]*(?:\.\d+)?|\d+(?:\.\d+)?%", prose):
        assert m in allowed, f"unchecked number in prose: {m}"


def test_2026_is_lowest_year():
    years = D["by_year"]
    assert min(years, key=lambda y: years[y]["share_of_oracle_pct"]) == "2026"
    assert min(years, key=lambda y: years[y]["hit_rate_pct"]) == "2026"


def test_data_coverage_line():
    d = S["data"]
    assert f"{d['rows_after_dedup']:,} lane-weeks from {d['first_week']} to {d['last_week']}" in README
    assert f"across {d['origins']} origins and {d['lanes']} lanes" in README
