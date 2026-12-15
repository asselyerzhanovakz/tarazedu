"""Transparent baseline analytics for EduAccess.

This is a screening model, not a validated transport or school-placement model.
Replace straight-line distance + road multiplier with routed network travel times
before making real-world policy recommendations.
"""
import numpy as np
import pandas as pd

EARTH_KM = 6371.0
ROAD_FACTOR = 1.28
WALK_SPEED_KMH = 4.5
TIER_WEIGHTS = {"top": 1.5, "strong": 1.2, "regular": 0.7}

def haversine_km(lat1, lon1, lat2, lon2, road_factor=ROAD_FACTOR):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = np.radians(lat2-lat1)
    dl = np.radians(lon2-lon1)
    a = np.sin(dp/2)**2 + np.cos(p1)*np.cos(p2)*np.sin(dl/2)**2
    a = np.clip(a, 0, 1)
    straight = 2 * EARTH_KM * np.arctan2(np.sqrt(a), np.sqrt(1-a))
    return straight * road_factor

ROUTED = {}  # (district, target name) -> road km, filled from data/route_km.csv


def load_routed(path):
    """Load routed distances if the file exists; return True when used."""
    from pathlib import Path
    p = Path(path)
    ROUTED.clear()
    if not p.exists():
        return False
    df = pd.read_csv(p)
    ROUTED.update({(r.district, r.target): r.km for r in df.itertuples()})
    return bool(ROUTED)


def dist_km(d, t):
    """Road distance from OSRM when available, else straight-line x ROAD_FACTOR."""
    km = ROUTED.get((d.district, t["name"]))
    return km if km is not None else haversine_km(d.lat, d.lon, t.lat, t.lon)


def travel_time_minutes(distance_km, walk_threshold_km=0.8,
                        bus_speed_kmh=18.0, is_periphery=False):
    if distance_km < 0 or walk_threshold_km <= 0 or bus_speed_kmh <= 0:
        raise ValueError("Distance must be non-negative; speeds and thresholds positive.")
    if distance_km <= walk_threshold_km:
        return distance_km / WALK_SPEED_KMH * 60
    wait = 10.0 if bool(is_periphery) else 5.0
    access_walk = 4.0
    return access_walk + wait + distance_km / bus_speed_kmh * 60

def gaussian_weight(time_min, max_time=30.0):
    if time_min < 0 or max_time <= 0:
        raise ValueError("Time must be non-negative and max_time positive.")
    if time_min > max_time:
        return 0.0
    sigma = max_time / 2.5
    return float(np.exp(-0.5 * (time_min/sigma)**2))

def weighted_gini(values, weights):
    x = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    valid = np.isfinite(x) & np.isfinite(w) & (w > 0)
    x, w = x[valid], w[valid]
    if len(x) == 0 or np.any(x < 0):
        return np.nan
    total = np.sum(x*w)
    if total <= 0:
        return np.nan
    order = np.argsort(x)
    x, w = x[order], w[order]
    cum_pop = np.r_[0, np.cumsum(w)/np.sum(w)]
    cum_access = np.r_[0, np.cumsum(x*w)/total]
    area = np.trapezoid(cum_access, cum_pop)
    return float(np.clip(1 - 2*area, 0, 1))

def district_times(districts, schools, amenities, walk_threshold=0.8, bus_speed=18):
    strong = schools[schools.tier.isin(["top","strong"])]
    rows = []
    for _, d in districts.iterrows():
        def nearest_time(targets):
            ts = []
            for _, t in targets.iterrows():
                dist = dist_km(d, t)
                ts.append(travel_time_minutes(dist, walk_threshold, bus_speed, d.is_periphery))
            return min(ts) if ts else np.nan
        t_strong = nearest_time(strong)
        t_any = nearest_time(schools)
        t_amenity = nearest_time(amenities)
        rows.append({
            "district": d.district, "children": d.children,
            "is_periphery": d.is_periphery,
            "strong_school_min": t_strong, "any_school_min": t_any,
            "amenity_min": t_amenity
        })
    return pd.DataFrame(rows)

def two_sfca(districts, schools, walk_threshold=0.8, bus_speed=18, max_time=30):
    """Gaussian 2SFCA; output is a relative supply-to-demand accessibility score."""
    sch = schools.copy()
    if "shifts" not in sch:
        sch["shifts"] = 1  # seats per shift x number of shifts = places per day
    sch["effective_capacity"] = sch.capacity * sch.shifts.fillna(1) * sch.tier.map(TIER_WEIGHTS)
    r = []
    for _, s in sch.iterrows():
        demand = 0.0
        for _, d in districts.iterrows():
            dist = dist_km(d, s)
            t = travel_time_minutes(dist, walk_threshold, bus_speed, d.is_periphery)
            demand += d.children * gaussian_weight(t, max_time)
        r.append(s.effective_capacity/demand if demand > 0 else 0.0)
    sch["R_j"] = r
    access = []
    for _, d in districts.iterrows():
        score = 0.0
        for _, s in sch.iterrows():
            dist = dist_km(d, s)
            t = travel_time_minutes(dist, walk_threshold, bus_speed, d.is_periphery)
            score += s.R_j * gaussian_weight(t, max_time)
        access.append(score)
    return np.asarray(access), weighted_gini(access, districts.children.to_numpy())

def run_scenarios(districts, schools, amenities, walk=0.8, speed=18.0, w_school=0.8, sfca_schools=None):
    """First row 'Current' uses the sidebar settings; the others are fixed alternatives."""
    if sfca_schools is None:
        sfca_schools = schools
    scenarios = [
        ("Current","Sidebar settings",walk,float(speed),w_school,1-w_school),
        ("S1","Walk threshold 0.5 km",0.5,18.0,0.80,0.20),
        ("S2","Walk threshold 1.2 km",1.2,18.0,0.80,0.20),
        ("S3","Peak traffic 14 km/h",0.8,14.0,0.80,0.20),
        ("S4","Free-flow 24 km/h",0.8,24.0,0.80,0.20),
        ("S5","School emphasis",0.8,18.0,0.95,0.05),
        ("S6","Amenities emphasis",0.8,18.0,0.60,0.40),
    ]
    output, baseline = [], None
    for code, label, walk, speed, ws, wa in scenarios:
        times = district_times(districts, schools, amenities, walk, speed)
        times["composite_min"] = ws*times.strong_school_min + wa*times.amenity_min
        center = times[~times.is_periphery]
        edge = times[times.is_periphery]
        cmean = np.average(center.composite_min, weights=center.children)
        pmean = np.average(edge.composite_min, weights=edge.children)
        _, gini = two_sfca(districts, sfca_schools, walk, speed)
        output.append({
            "code":code, "scenario":label,
            "center_weighted_min":cmean, "periphery_weighted_min":pmean,
            "periphery_center_ratio":pmean/cmean if cmean else np.nan,
            "school_access_gini":gini
        })
        if code == "Current":
            baseline = times.copy()
            baseline["composite_min"] = ws*times.strong_school_min + wa*times.amenity_min
    return pd.DataFrame(output), baseline

def classify_action(row):
    # Screening flags only; thresholds must be calibrated with local standards.
    if row["any_school_min"] > 15:
        return "Investigate school capacity / new provision"
    if row["strong_school_min"] > 20:
        return "Investigate transport connection / school choice"
    return "Monitor; no automatic intervention"
