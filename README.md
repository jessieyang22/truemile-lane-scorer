# truemile-lane-scorer

How much extra per mile can a reefer truck earn only by choosing which lane to take, using nothing but public USDA rate data? This repo backtests a few simple lane pickers on eight years of weekly USDA refrigerated truck quotes.

## Why TrueMile

[TrueMile](https://www.ycombinator.com/companies/truemile) (YC Fall 2026, San Francisco) is building an AI-run trucking company for owner-operators and small fleets. Per its YC profile, its agents search for higher-paying loads, contact brokers in parallel, and track trips through delivery, with mathematical optimization for fleet-wide planning. Its launch post asks for partners with regular full-truckload routes in Texas and the southern US, so Texas origins get their own row below.

Load selection is the core decision. This build asks a narrow, public-data version of that question. Out of one origin, in one distance band, in one week, how much better than the average lane does a pick based on past weeks do?

## Data

- USDA AMS / AgTransport, [Refrigerated Truck Rates and Availability](https://agtransport.usda.gov/d/acar-e3r8) (dataset `acar-e3r8`). Weekly low/high rate quotes per produce lane (origin shipping district to destination city), with distance and a truck availability score.
- USDA AgTransport, [Weekly On-Highway Diesel Fuel Prices](https://agtransport.usda.gov/d/x88w-atzp) (dataset `x88w-atzp`), US average.
- Both are US government data, public domain, free to redistribute. No key or login. Raw pulls are saved in `data/raw/`.

Coverage after cleaning is 49,874 lane-weeks from 2019-01-08 to 2026-12-15, across 54 origins and 382 lanes. The Imperial/Coachella origin is published under two regions, so duplicate lane-weeks are averaged into one.

## What I built

- `src/fetch.py` pulls both datasets through the Socrata API with pagination.
- `src/analyze.py` runs the backtest and writes `results/summary.json` plus per-pick CSVs.
- Each week, for each origin and distance band (short under 800 mi, mid 800 to 1,599 mi, long 1,600+ mi) with at least 3 quoted lanes, a picker chooses one destination by its average over the previous 4 weeks. It only sees which lanes are quoted this week, never this week's rates. A test checks this by rewriting same-week and future rates and confirming the pick does not change.
- Premium is the picked lane's rate this week divided by the average of all quoted lanes in that origin and band, minus 1. "Oracle" is the same number for the lane that turned out best, which is the ceiling.
- Pickers compared
  - Rate per mile picker (ranks on raw rate per mile)
  - Distance-adjusted picker (ranks on rate per mile after removing the distance effect, using a log-log fit across that origin's lanes each week)
  - Net per truck-day picker (rate per mile minus diesel at 6.5 mpg, times distance, divided by trip days at 500 miles per day plus 1 day to load and unload)
  - Rate-blind baseline that always takes the shortest lane in the band

## Results

<!-- HEADLINE START -->
| Headline | Value |
|---|---|
| Distance-adjusted picker, mean premium per mile vs band average | 8.3% |
| Distance-adjusted picker, weeks it beat the band average | 97.0% |
| Distance-adjusted picker, share of the best-lane (oracle) premium captured | 91.0% |
| Distance-adjusted picker, Texas origins, mean premium | 8.9% |
| Rate per mile picker, mean premium | 10.8% |
| Rate-blind shortest-lane baseline, mean premium | 3.1% |
| Distance-adjusted picker, 2026 share of oracle captured | 78.9% |
| Distance-adjusted picker, 2026 hit rate | 92.0% |
| Last 52 weeks, short lanes mean rate per mile | $6.73 |
| Last 52 weeks, long lanes mean rate per mile | $3.57 |
| Last 52 weeks, short lanes net revenue per truck-day | $1025 |
| Last 52 weeks, long lanes net revenue per truck-day | $1145 |
<!-- HEADLINE END -->

What this says

1. On public weekly quotes, lane spreads are sticky. A picker that only looks at the last 4 weeks earned 8.3% more per mile than the average lane out of the same origin and distance band, after taking out the distance effect. It beat the average 97.0% of the time and captured 91.0% of what perfect hindsight would have earned.
2. Texas origins (Mexico crossings through South Texas and the Lower Rio Grande Valley) look about the same, with an 8.9% mean premium.
3. Distance alone does not explain it. Always taking the shortest lane in the band earned only 3.1%.
4. The edge is getting less automatic. In 2026 the distance-adjusted picker captured 78.9% of the oracle premium and beat the average 92.0% of the time, both the lowest of any year since 2019 (see `by_year` in `results/summary.json`).
5. Rate per mile can point the wrong way. Over the last 52 weeks, short lanes paid $6.73 a mile vs $3.57 for long lanes, but long lanes earned more per truck-day ($1145 vs $1025) under the trip-time assumptions above.

Full numbers by band and by year are in `results/summary.json`. Every pick is in `results/backtest_picks*.csv`.

## How to run

```
python3 -m venv .venv && .venv/bin/pip install pandas numpy requests pytest
.venv/bin/python src/fetch.py      # pulls fresh USDA data into data/raw/
.venv/bin/python src/analyze.py    # writes results/
.venv/bin/python -m pytest -q      # look-ahead test, data checks, README numbers check
```

## Limits

- USDA quotes are weekly market ranges per lane (I use the midpoint), not individual loads. Real load boards have much more spread inside a lane and week, which is where load-level picking earns most of its money. This data cannot see that.
- Only produce origins USDA covers. No dry van, no broker or shipper-specific rates.
- No backhaul or deadhead. A pick that strands a truck in a weak market is not penalized here.
- The truck-day numbers rest on stated assumptions (6.5 mpg, 500 miles per day, 1 dwell day). Change them in `src/analyze.py`.
- The `availability` score is carried through but not used by the pickers.

Data from USDA Agricultural Marketing Service. Not affiliated with TrueMile or USDA.
