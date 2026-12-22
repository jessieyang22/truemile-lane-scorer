"""Pull USDA AgTransport refrigerated truck rates and weekly diesel prices.

Both datasets are public USDA data (public domain), served by the Socrata API
at agtransport.usda.gov with no key needed.
"""
import csv
import sys
from pathlib import Path

import requests

BASE = "https://agtransport.usda.gov/resource"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
HEADERS = {"User-Agent": "truemile-lane-scorer (research script)"}

RATES_ID = "acar-e3r8"   # Refrigerated Truck Rates and Availability (weekly, by lane)
DIESEL_ID = "x88w-atzp"  # Weekly On-Highway Diesel Fuel Prices
START_YEAR = 2019


def pull(dataset, where, out_name, page=50000):
    rows, offset = [], 0
    while True:
        params = {"$where": where, "$limit": page, "$offset": offset, "$order": ":id"}
        r = requests.get(f"{BASE}/{dataset}.json", params=params, headers=HEADERS, timeout=120)
        r.raise_for_status()
        chunk = r.json()
        rows.extend(chunk)
        if len(chunk) < page:
            break
        offset += page
    cols = sorted({k for row in rows for k in row})
    out = RAW / out_name
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{out_name}: {len(rows)} rows")
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    pull(RATES_ID, f"year >= '{START_YEAR}'", "reefer_rates.csv")
    pull(DIESEL_ID, f"year >= '{START_YEAR - 1}'", "diesel_weekly.csv")


if __name__ == "__main__":
    sys.exit(main())
