"""
fetch_data.py - one-off data builder for EduAccess Taraz.

Run ONCE on a machine with internet access (takes a few minutes):

    python scripts/fetch_data.py                 # build everything
    python scripts/fetch_data.py --buffer-m 3000 # also include outskirts just outside the admin boundary

What it does
------------
1. Downloads the Taraz boundary from OpenStreetMap (osmnx geocoder).
2. Downloads schools (amenity=school) and extra-education / leisure facilities
   (library, community_centre, sports_centre).
3. Downloads residential buildings (apartments / residential / house), computes
   their floor area, assigns each building to the nearest study-area anchor
   (microdistrict) and distributes the city's child population
   (TOTAL_CHILDREN = 94,150) proportionally to floor area.
4. Builds a walking graph and a driving graph (used as a proxy for buses) and
   computes network distances (km) from every study area to every school/facility.
5. Writes everything to data/ so that app.py only READS files:

    data/city_boundary.geojson
    data/schools.csv / schools.geojson
    data/amenities.csv / amenities.geojson
    data/districts.csv              (columns compatible with data.py)
    data/residential_buildings.geojson   (for map / audit)
    data/travel_matrix.csv          (district, target, kind, walk_km, drive_km, snap_m)
    data/meta.json                  (run date, library versions, counts, assumptions)

Why walk_km and drive_km are stored separately
----------------------------------------------
The dashboard sliders (walk threshold, bus speed) change the *time*, not the route.
So the expensive part (shortest paths) is done once here, and app.py only turns
kilometres into minutes: walk if walk_km <= threshold, otherwise
access walk + wait + drive_km / bus speed.

Everything that is an assumption (child distribution, building levels, school tier,
school capacity) is marked as such in the output files and in meta.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import MultiPolygon, Polygon

# --------------------------------------------------------------------------- #
# Configuration - edit here, not in the code below
# --------------------------------------------------------------------------- #
PLACE_QUERIES = [
    "Taraz, Jambyl Region, Kazakhstan",
    "Taraz, Kazakhstan",
]
TOTAL_CHILDREN = 94_150          # city-wide school-age children, as provided
CHILD_SHARE = 0.33               # ASSUMED; only used to fill pop_k/child_share columns for data.py
EXPECTED_SCHOOLS = 115           # reported city-wide total (80 state + 35 private); used only for a coverage warning
# Reported aggregates: ~75 of 80 state schools run two shifts, 23 of 35 private schools run one.
# Applied as a per-sector DEFAULT (flagged "assumed"); replace with real per-school data when available.
DEFAULT_SHIFTS = {"state": 2, "private": 1}
DEFAULT_CAPACITY = 900           # used ONLY when OSM has no capacity tag (flagged "assumed")

# Residential building types and an assumed number of storeys when OSM has no
# building:levels tag. These are ASSUMPTIONS - replace with local knowledge.
BUILDING_TAGS = {"building": ["apartments", "residential", "house"]}
DEFAULT_LEVELS = {"apartments": 5, "residential": 2, "house": 1}

# Extra-education / leisure facilities requested for the accessibility score.
AMENITY_TAGS = {
    "library": {"amenity": "library"},
    "community centre": {"amenity": "community_centre"},
    "sports centre": {"leisure": "sports_centre"},
}

# Study-area anchors (microdistricts). Every residential building is assigned to the
# NEAREST anchor (a Voronoi partition). Coordinates are approximate seed values:
# replace them by creating data/district_anchors.csv with the same four columns
# (district, lat, lon, is_periphery) after you have checked them on a map.
DISTRICT_ANCHORS = [
    ("Sholdala", 42.8455, 71.2980, True),
    ("Kumshagal", 42.8620, 71.3350, True),
    ("Sakhposelok", 42.9210, 71.4350, True),
    ("Baiterek (13)", 42.8850, 71.3320, True),
    ("Uly Dala (15)", 42.8805, 71.3210, True),
    ("Karasu (5)", 42.8935, 71.3520, False),
    ("Solnechny", 42.8840, 71.3440, False),
    ("Center-North", 42.9080, 71.3850, False),
    ("Akbulak (1)", 42.8975, 71.3680, False),
    ("Center", 42.9000, 71.3770, False),
    ("Saltanat (4)", 42.8955, 71.3590, False),
    ("Astana (12)", 42.8910, 71.3450, False),
    ("Talas (3)", 42.8920, 71.3630, False),
    ("Zhailau (6)", 42.8890, 71.3560, False),
    ("Samal (7)", 42.8870, 71.3610, False),
]

OUT = Path(__file__).resolve().parent.parent / "data"
ox.settings.use_cache = True      # raw Overpass responses are cached in ./cache
ox.settings.log_console = False


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def log(msg: str) -> None:
    print(f"[fetch_data] {msg}", flush=True)


def col(gdf: gpd.GeoDataFrame, name: str) -> pd.Series:
    """Return a column or an all-NaN series if OSM has no such tag in this area."""
    return gdf[name] if name in gdf.columns else pd.Series(np.nan, index=gdf.index)


def best_name(gdf: gpd.GeoDataFrame, fallback: str) -> pd.Series:
    """English name > local name > official name > 'fallback <osm id>'."""
    n = col(gdf, "name:en").fillna(col(gdf, "name")).fillna(col(gdf, "official_name"))
    ids = [f"{fallback} {i[1]}" if isinstance(i, tuple) else f"{fallback} {i}" for i in gdf.index]
    return n.fillna(pd.Series(ids, index=gdf.index))


def tier_of(name: str) -> str:
    """HEURISTIC school tier from the name. top = NIS/BIL/boarding, strong = gymnasium/lyceum.
    OSM has no quality data, so review data/schools.csv by hand (column tier_source)."""
    n = name.lower()
    if re.search(r"\b(nis|nazarbayev|bil)\b|ниш|бил|интеллект|daryn|дарын", n):
        return "top"
    if re.search(r"arai elite|konaev|keleshek|келешек|gymnasium|lyceum|гимназ|лицей", n):
        return "strong"
    return "regular"


def representative_points(gdf: gpd.GeoDataFrame) -> gpd.GeoSeries:
    """Point for each feature (polygon centroid in a metric CRS, then back to WGS84)."""
    metric = gdf.estimate_utm_crs()
    return gdf.to_crs(metric).geometry.centroid.to_crs(4326)


def get_boundary(buffer_m: float) -> tuple[gpd.GeoDataFrame, Polygon | MultiPolygon]:
    """Geocode the city polygon; optionally buffer it so edge settlements are included."""
    last_err = None
    for q in PLACE_QUERIES:
        try:
            gdf = ox.geocode_to_gdf(q)
            geom = gdf.geometry.iloc[0]
            if isinstance(geom, (Polygon, MultiPolygon)):
                log(f"boundary found for '{q}'")
                break
            last_err = f"'{q}' returned {geom.geom_type}, not a polygon"
        except Exception as e:  # noqa: BLE001 - geocoder raises various errors
            last_err = f"'{q}': {e}"
    else:
        sys.exit(f"Could not get a city polygon. Last error: {last_err}")
    if buffer_m > 0:
        metric = gdf.estimate_utm_crs()
        gdf = gpd.GeoDataFrame(geometry=gdf.to_crs(metric).buffer(buffer_m).to_crs(4326), crs=4326)
        log(f"boundary buffered by {buffer_m:.0f} m")
    return gdf, gdf.geometry.iloc[0]


def features(poly, tags: dict) -> gpd.GeoDataFrame:
    try:
        return ox.features_from_polygon(poly, tags)
    except Exception as e:  # osmnx raises InsufficientResponseError if nothing matches
        log(f"no features for {tags}: {e}")
        return gpd.GeoDataFrame(geometry=[], crs=4326)


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """OSM often maps one school as both a node and a building polygon (~same place)."""
    key = df.name.str.lower() + "|" + df.lat.round(3).astype(str) + "|" + df.lon.round(3).astype(str)
    return df.loc[~key.duplicated()].reset_index(drop=True)


def save_points(df: pd.DataFrame, stem: str) -> None:
    df.to_csv(OUT / f"{stem}.csv", index=False)
    gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326).to_file(
        OUT / f"{stem}.geojson", driver="GeoJSON")
    log(f"{stem}: {len(df)} rows")


# --------------------------------------------------------------------------- #
# 1. Schools and amenities
# --------------------------------------------------------------------------- #
def fetch_schools(poly) -> pd.DataFrame:
    g = features(poly, {"amenity": "school"})
    if g.empty:
        sys.exit("No schools returned by OSM for this polygon.")
    pts = representative_points(g)
    cap = pd.to_numeric(col(g, "capacity"), errors="coerce")
    names = best_name(g, "School")
    df = pd.DataFrame({
        "name": names.values,
        "lat": pts.y.values,
        "lon": pts.x.values,
        "tier": [tier_of(n) for n in names],
        "capacity": cap.fillna(DEFAULT_CAPACITY).astype(int).values,
        "shifts": [DEFAULT_SHIFTS["private" if p == "private" else "state"] for p in col(g, "operator:type").fillna("").str.lower()],
        "shifts_source": "assumed (sector default)",
        "capacity_source": np.where(cap.notna(), "osm", "assumed"),
        "tier_source": "name heuristic",
        "osm_id": [f"{i[0]}/{i[1]}" for i in g.index],
    })
    df = dedupe(df)
    if len(df) < 0.7 * EXPECTED_SCHOOLS:
        log(f"WARNING: OSM has {len(df)} schools vs ~{EXPECTED_SCHOOLS} reported for the city. "
            "Coverage is incomplete: add the missing schools to data/schools_extra.csv (see README).")
    return df


def fetch_amenities(poly) -> pd.DataFrame:
    frames = []
    for kind, tags in AMENITY_TAGS.items():
        g = features(poly, tags)
        if g.empty:
            continue
        pts = representative_points(g)
        frames.append(pd.DataFrame({
            "name": best_name(g, kind.capitalize()).values,
            "lat": pts.y.values, "lon": pts.x.values, "type": kind,
            "osm_id": [f"{i[0]}/{i[1]}" for i in g.index],
        }))
    if not frames:
        sys.exit("No amenities returned by OSM.")
    return dedupe(pd.concat(frames, ignore_index=True))


# --------------------------------------------------------------------------- #
# 2. Residential buildings -> study-area population
# --------------------------------------------------------------------------- #
def load_anchors() -> pd.DataFrame:
    f = OUT / "district_anchors.csv"
    if f.exists():
        a = pd.read_csv(f)
        need = {"district", "lat", "lon", "is_periphery"}
        if need - set(a.columns):
            sys.exit(f"{f.name} needs columns {sorted(need)}")
        log(f"using {f.name} ({len(a)} anchors)")
        return a
    return pd.DataFrame(DISTRICT_ANCHORS, columns=["district", "lat", "lon", "is_periphery"])


def fetch_buildings(poly) -> gpd.GeoDataFrame:
    """Residential building polygons with an estimated floor area (m2)."""
    g = features(poly, BUILDING_TAGS)
    g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    if g.empty:
        sys.exit("No residential buildings returned by OSM.")
    metric = g.estimate_utm_crs()
    g = g.to_crs(metric)
    footprint = g.geometry.area
    levels = pd.to_numeric(col(g, "building:levels"), errors="coerce")
    assumed = g["building"].map(DEFAULT_LEVELS)
    levels = levels.where(levels.between(1, 40), assumed).fillna(1)   # ignore absurd tags
    g["footprint_m2"] = footprint
    g["levels"] = levels
    g["levels_source"] = np.where(pd.to_numeric(col(g, "building:levels"), errors="coerce").between(1, 40),
                                  "osm", "assumed")
    g["floor_area_m2"] = footprint * levels
    g = g[g.floor_area_m2 > 20].copy()                                      # drop sheds / mapping noise
    log(f"residential buildings: {len(g)}, total floor area {g.floor_area_m2.sum()/1e6:.2f} km2")
    return g


def build_districts(buildings: gpd.GeoDataFrame, anchors: pd.DataFrame) -> pd.DataFrame:
    """Assign buildings to the nearest anchor, split TOTAL_CHILDREN by floor area."""
    metric = buildings.crs
    anch = gpd.GeoDataFrame(anchors.copy(), geometry=gpd.points_from_xy(anchors.lon, anchors.lat), crs=4326).to_crs(metric)
    cent = buildings.geometry.centroid
    tree = cKDTree(np.c_[anch.geometry.x, anch.geometry.y])
    dist, idx = tree.query(np.c_[cent.x, cent.y])
    buildings["district"] = anchors.district.values[idx]
    buildings["dist_to_anchor_m"] = dist

    rows = []
    total_area = buildings.floor_area_m2.sum()
    for i, a in anchors.reset_index(drop=True).iterrows():
        b = buildings[buildings.district == a.district]
        if b.empty:
            log(f"WARNING: no buildings assigned to {a.district} - check its anchor coordinates")
            continue
        w = b.floor_area_m2.to_numpy()
        cx, cy = np.average(b.geometry.centroid.x, weights=w), np.average(b.geometry.centroid.y, weights=w)
        lon, lat = gpd.GeoSeries(gpd.points_from_xy([cx], [cy]), crs=metric).to_crs(4326).iloc[0].coords[0]
        children = TOTAL_CHILDREN * w.sum() / total_area
        rows.append({
            "district": a.district,
            "lat": lat, "lon": lon,                              # population-weighted centroid, not the anchor
            "pop_k": children / CHILD_SHARE / 1000,              # derived, so that data.py reproduces `children`
            "child_share": CHILD_SHARE,
            "is_periphery": bool(a.is_periphery),
            "children": round(children),
            "buildings": len(b),
            "floor_area_km2": round(w.sum() / 1e6, 3),
            "pop_method": "children split by residential floor area (levels partly assumed)",
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 3. Network distances
# --------------------------------------------------------------------------- #
def build_graph(poly, network_type: str):
    """Download, keep the largest connected component, project to a metric CRS."""
    log(f"downloading '{network_type}' graph ...")
    G = ox.graph_from_polygon(poly, network_type=network_type, simplify=True)
    G = ox.truncate.largest_component(G, strongly=True)   # avoid unreachable islands
    G = ox.project_graph(G)
    log(f"  {network_type}: {len(G.nodes)} nodes, {len(G.edges)} edges")
    return G


def snap(G, lons, lats):
    """Nearest graph node for WGS84 points. Returns (nodes, snap distance in m)."""
    pts = gpd.GeoSeries(gpd.points_from_xy(lons, lats), crs=4326).to_crs(G.graph["crs"])
    nodes, d = ox.distance.nearest_nodes(G, pts.x.to_numpy(), pts.y.to_numpy(), return_dist=True)
    return np.asarray(nodes), np.asarray(d)


def distance_matrix(districts: pd.DataFrame, targets: pd.DataFrame, G) -> tuple[np.ndarray, np.ndarray]:
    """Shortest path length (km) from each district to each target. NaN if unreachable.
    One Dijkstra per district (not per pair) - 15 runs instead of 15 x ~150."""
    o_nodes, _ = snap(G, districts.lon, districts.lat)
    t_nodes, t_snap = snap(G, targets.lon, targets.lat)
    out = np.full((len(districts), len(targets)), np.nan)
    for i, o in enumerate(o_nodes):
        lengths = nx.single_source_dijkstra_path_length(G, int(o), weight="length")
        out[i] = [lengths.get(int(t), np.nan) / 1000 for t in t_nodes]
    return out, t_snap


def build_travel_matrix(districts, schools, amenities, poly) -> pd.DataFrame:
    targets = pd.concat([
        schools[["name", "lat", "lon"]].assign(kind="school"),
        amenities[["name", "lat", "lon"]].assign(kind="amenity"),
    ], ignore_index=True)

    Gw = build_graph(poly, "walk")
    walk, snap_m = distance_matrix(districts, targets, Gw)
    del Gw
    # "drive" is a proxy for bus routes: no public-transport geometry in OSM Taraz is assumed.
    Gd = build_graph(poly, "drive")
    drive, _ = distance_matrix(districts, targets, Gd)
    del Gd

    rows = []
    for i, d in enumerate(districts.district):
        for j, t in targets.iterrows():
            rows.append((d, t["name"], t["kind"], walk[i, j], drive[i, j], snap_m[j]))
    m = pd.DataFrame(rows, columns=["district", "target", "kind", "walk_km", "drive_km", "snap_m"]).round(3)
    miss = m[["walk_km", "drive_km"]].isna().mean().round(3).to_dict()
    log(f"travel matrix: {len(m)} pairs, share unreachable {miss}")
    far = (m.snap_m > 300).sum()
    if far:
        log(f"WARNING: {far} district-target pairs have a target >300 m from the nearest road node")
    return m


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--buffer-m", type=float, default=0, help="buffer the city boundary (metres)")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    boundary_gdf, poly = get_boundary(args.buffer_m)
    boundary_gdf.to_file(OUT / "city_boundary.geojson", driver="GeoJSON")

    schools = fetch_schools(poly)
    extra = OUT / "schools_extra.csv"          # manual additions: name, lat, lon, tier, capacity, shifts
    if extra.exists():
        add = pd.read_csv(extra)
        add["capacity_source"] = add.get("capacity_source", "manual")
        add["tier_source"] = add.get("tier_source", "manual")
        schools = dedupe(pd.concat([schools, add], ignore_index=True))
        log(f"merged {len(add)} schools from {extra.name}")
    amenities = fetch_amenities(poly)
    save_points(schools, "schools")
    save_points(amenities, "amenities")

    buildings = fetch_buildings(poly)
    districts = build_districts(buildings, load_anchors())
    districts.to_csv(OUT / "districts.csv", index=False)
    log(f"districts: {len(districts)} rows, children total {districts.children.sum():,}")

    keep = ["district", "building", "levels", "levels_source", "floor_area_m2", "geometry"]
    buildings[keep].to_crs(4326).to_file(OUT / "residential_buildings.geojson", driver="GeoJSON")

    matrix = build_travel_matrix(districts, schools, amenities, poly)
    matrix.to_csv(OUT / "travel_matrix.csv", index=False)

    meta = {
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "osmnx": ox.__version__,
        "counts": {"schools": len(schools), "amenities": len(amenities),
                   "buildings": len(buildings), "districts": len(districts)},
        "assumptions": {
            "total_children": TOTAL_CHILDREN,
            "default_levels": DEFAULT_LEVELS,
            "default_school_capacity": DEFAULT_CAPACITY,
            "school_tier": "name heuristic - verify manually",
            "drive_graph_as_bus_proxy": True,
            "district_anchors": "approximate; override with data/district_anchors.csv",
        },
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    log("done. Next: review data/*.csv, then run the dashboard.")


if __name__ == "__main__":
    main()
