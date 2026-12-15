# EduAccess — Taraz research MVP

A minimal Streamlit prototype for spatial educational-accessibility analysis.

## Run locally

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

## What's included

- Interactive dashboard and point map
- District-level composite travel-time screening
- Gaussian 2SFCA accessibility calculation
- Population-weighted Gini coefficient and Lorenz curve
- Seven sensitivity scenarios
- CSV exports
- Data-quality register and limitations

## Critical research disclaimer

The supplied Taraz data are user-provided seed values. They have not been independently verified. The current model uses approximate travel times derived from straight-line distance and a fixed multiplier; it does not route over a street or public-transport network. School capacity, school tiers, population shares, coordinates and amenity completeness need authoritative verification.

This MVP is a research and product prototype, not an official planning instrument. Do not claim measured impact, validated accuracy, or policy readiness.

## Next engineering milestones

1. Replace point centroids with official study-area polygons.
2. Verify all school and amenity locations and attributes.
3. Add age-specific population data at the smallest available geography.
4. Build pedestrian and transit networks with OSMnx / OpenStreetMap and validated local schedules.
5. Replace assumed bus speeds/wait times with observed or published data.
6. Define school capacity as actual available places and document quality indicators.
7. Add a network-based enhanced 2SFCA model and uncertainty analysis.
8. Add intervention simulation: candidate site, capacity, operating cost, capital cost, and network changes.
9. Validate against observed journeys and stakeholder review.
10. Migrate to FastAPI + Next.js + PostGIS only after MVP workflows are tested.

## Suggested repository structure for later production

```text
eduaccess/
  app.py
  analytics.py
  data.py
  requirements.txt
  data/
    raw/
    processed/
    metadata/
  tests/
  docs/
    PRD.md
    methodology.md
    data_dictionary.csv
    pitch_deck_outline.md
```

## Scaling the data (60+ schools, finer zones)

Drop verified CSVs into `data/` and the app uses them instead of the seed sample:
`districts.csv`, `schools.csv`, `amenities.csv` (see the `*.csv.template` files for the exact columns).

## Real data (run locally, not on Streamlit Cloud)

```bash
pip install -r requirements-build.txt
python scripts/fetch_data.py
```

This writes `data/*.csv` and `data/travel_matrix.csv`. Commit the `data/` folder; the deployed app only needs `requirements.txt`.
Streamlit Cloud main file path must be `app.py`.

## Missing schools

If OSM lists fewer schools than the ~115 reported for Taraz, add the rest to `data/schools_extra.csv`
(columns: `name,lat,lon,tier,capacity,shifts`). Get coordinates by geocoding addresses and checking each point on a map.
`scripts/fetch_data.py` merges the file automatically.

## Getting all ~115 schools

1. `python scripts/fetch_data.py` pulls every school mapped in OSM and prints how many it found.
2. Add the missing ones to `data/school_addresses.csv` (name, address, tier, capacity, shifts). Addresses in that file are unverified starting points.
3. `python scripts/geocode_schools.py` writes `data/schools_extra.csv` and a `data/schools_to_review.csv` for anything it could not place.
4. Check every point on a map, fix coordinates by hand, then rerun `fetch_data.py`.
