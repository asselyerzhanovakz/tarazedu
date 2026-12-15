"""Turn a list of school addresses into coordinates for data/schools_extra.csv.

Input : data/school_addresses.csv  (name, address, tier, capacity, shifts)   - you fill this in
Output: data/schools_extra.csv     (rows that geocoded inside Taraz)
        data/schools_to_review.csv (not found / outside the city / low confidence)

Run locally:  pip install geopy && python scripts/geocode_schools.py
Uses OpenStreetMap Nominatim (1 request per second). EVERY point must still be checked on a map:
open data/schools_extra.geojson-style preview in any viewer or compare with 2GIS before trusting it.
Then run scripts/fetch_data.py, which merges schools_extra.csv with the OSM schools.
"""
import time
from pathlib import Path

import pandas as pd
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim

DATA = Path(__file__).resolve().parent.parent / "data"
SOUTH, WEST, NORTH, EAST = 42.80, 71.20, 42.97, 71.50   # Taraz bounding box


def main():
    src = DATA / "school_addresses.csv"
    df = pd.read_csv(src)
    geo = Nominatim(user_agent="eduaccess-taraz-geocoder")
    geocode = RateLimiter(geo.geocode, min_delay_seconds=1.1)
    ok, review = [], []
    for r in df.itertuples():
        q = f"{r.address}, Тараз, Казахстан"
        try:
            loc = geocode(q, viewbox=[(SOUTH, WEST), (NORTH, EAST)], bounded=True, language="en")
        except Exception as e:  # network / rate limit
            review.append({**r._asdict(), "problem": f"error: {e}"})
            continue
        if loc is None:
            review.append({**r._asdict(), "problem": "not found"})
            continue
        row = {"name": r.name, "lat": loc.latitude, "lon": loc.longitude, "tier": r.tier,
               "capacity": r.capacity, "shifts": r.shifts, "capacity_source": "manual",
               "tier_source": "manual", "address": r.address, "geocoded_as": loc.address}
        # A street-level match is much better than a bare city centre match.
        (ok if loc.raw.get("addresstype") != "city" else review).append(
            row if loc.raw.get("addresstype") != "city" else {**row, "problem": "matched only the city"})
    pd.DataFrame(ok).to_csv(DATA / "schools_extra.csv", index=False)
    pd.DataFrame(review).to_csv(DATA / "schools_to_review.csv", index=False)
    print(f"{len(ok)} geocoded, {len(review)} need manual coordinates (data/schools_to_review.csv)")


if __name__ == "__main__":
    main()
