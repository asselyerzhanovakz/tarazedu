"""Выгрузка остановок маршрутов 54, 60, 61 Тараза из OpenStreetMap (Overpass API).
Запуск: pip install requests && python fetch_osm_stops.py"""
import csv
import requests

URL = "https://overpass-api.de/api/interpreter"
QUERY = """[out:json][timeout:90];
relation["route"="bus"]["ref"~"^(54|60|61)$"](42.75,71.20,42.96,71.48);
out body; >; out body qt;"""

resp = requests.post(URL, data={"data": QUERY}, timeout=120)
resp.raise_for_status()
els = resp.json()["elements"]
nodes = {e["id"]: e for e in els if e["type"] == "node"}
rows = []
for rel in (e for e in els if e["type"] == "relation"):
    tags, k = rel.get("tags", {}), 0
    for m in rel["members"]:
        if m["type"] == "node" and m.get("role", "").startswith(("stop", "platform")):
            n = nodes.get(m["ref"])
            if n:
                k += 1
                rows.append([tags.get("ref"), tags.get("name", ""), rel["id"], k,
                             m["ref"], n.get("tags", {}).get("name", ""), n["lat"], n["lon"]])

with open("taraz_stops_54_60_61.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["route", "relation_name", "relation_id", "order", "node_id", "stop_name", "lat", "lon"])
    w.writerows(rows)
print(len(rows), "остановок записано")
