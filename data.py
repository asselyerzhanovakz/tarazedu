"""Seed data supplied for the EduAccess Taraz prototype.

IMPORTANT: these are user-provided illustrative inputs, not independently verified
official statistics. Verify every coordinate, capacity, population estimate and
classification before using results for policy or competition claims.
"""
import pandas as pd

DISTRICTS_DATA = [
    ("Sholdala", 42.8455, 71.2980, 15.0, 0.36, True),
    ("Kumshagal", 42.8620, 71.3350, 12.0, 0.35, True),
    ("Sakhposelok", 42.9210, 71.4350, 12.0, 0.33, True),
    ("Baiterek (13)", 42.8850, 71.3320, 22.0, 0.38, True),
    ("Uly Dala (15)", 42.8805, 71.3210, 28.0, 0.40, True),
    ("Karasu (5)", 42.8935, 71.3520, 18.0, 0.31, False),
    ("Solnechny", 42.8840, 71.3440, 18.0, 0.32, False),
    ("Center-North", 42.9080, 71.3850, 15.0, 0.28, False),
    ("Akbulak (1)", 42.8975, 71.3680, 18.0, 0.30, False),
    ("Center", 42.9000, 71.3770, 25.0, 0.27, False),
    ("Saltanat (4)", 42.8955, 71.3590, 20.0, 0.31, False),
    ("Astana (12)", 42.8910, 71.3450, 25.0, 0.34, False),
    ("Talas (3)", 42.8920, 71.3630, 18.0, 0.30, False),
    ("Zhailau (6)", 42.8890, 71.3560, 20.0, 0.31, False),
    ("Samal (7)", 42.8870, 71.3610, 22.0, 0.32, False),
]
SCHOOLS_DATA = [
    ("NIS PhM Taraz", 42.8825, 71.3265, "top", 720),
    ("BIL Taraz", 42.9045, 71.3810, "top", 600),
    ("Daryn Boarding School", 42.8990, 71.3740, "top", 500),
    ("Gymnasium 40", 42.8985, 71.3795, "strong", 1200),
    ("Gymnasium 8", 42.9015, 71.3720, "strong", 1100),
    ("School-Gymnasium 24", 42.8930, 71.3540, "strong", 1300),
    ("School 55", 42.8430, 71.2950, "regular", 900),
    ("School 56", 42.8605, 71.3310, "regular", 850),
    ("School 70", 42.8510, 71.3100, "regular", 1000),
    ("School 23", 42.9195, 71.4320, "regular", 950),
    ("School 18", 42.9060, 71.3910, "regular", 1000),
]
AMENITIES_DATA = [
    ("Regional Library", 42.9005, 71.3760, "library"),
    ("Palace of Schoolchildren", 42.8960, 71.3650, "arts centre"),
    ("City Library 4", 42.8925, 71.3480, "library"),
    ("Children's Creativity Center", 42.9050, 71.3840, "community centre"),
]

from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

def _csv_or(name, default_df, required):
    """Use data/<name>.csv if present (full verified inventory), else the seed sample."""
    f = DATA_DIR / name
    if f.exists():
        df = pd.read_csv(f)
        missing = set(required) - set(df.columns)
        if missing:
            raise ValueError(f"{name} is missing columns: {sorted(missing)}")
        return df
    return default_df

def load_data():
    districts = pd.DataFrame(DISTRICTS_DATA, columns=[
        "district", "lat", "lon", "pop_k", "child_share", "is_periphery"
    ])
    districts = _csv_or("districts.csv", districts,
                        ["district","lat","lon","pop_k","child_share","is_periphery"])
    districts["children"] = districts["pop_k"] * 1000 * districts["child_share"]
    schools = pd.DataFrame(SCHOOLS_DATA, columns=["name","lat","lon","tier","capacity"])
    amenities = pd.DataFrame(AMENITIES_DATA, columns=["name","lat","lon","type"])
    schools = _csv_or("schools.csv", schools, ["name","lat","lon","tier","capacity"])
    amenities = _csv_or("amenities.csv", amenities, ["name","lat","lon","type"])
    return districts, schools, amenities
