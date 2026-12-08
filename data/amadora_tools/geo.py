"""Polygons for OSM admin_level 7/8 relations in an Overpass `out geom` dump.

usage: python3 geo.py assets/raw/amadora/osm_admin_7_8_bbox.json OUTDIR   (writes OUTDIR/polys.json)
"""
import json, sys, unicodedata, re
from shapely.geometry import LineString, mapping
from shapely.ops import polygonize, unary_union
from pyproj import Geod

raw, outdir = sys.argv[1], sys.argv[2]
d = json.load(open(raw))
geod = Geod(ellps="WGS84")


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


polys = {}
for e in d["elements"]:
    t = e["tags"]
    lines = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in e["members"]
             if m["type"] == "way" and m.get("role") in ("outer", "") and "geometry" in m]
    poly = unary_union(list(polygonize(unary_union(lines))))
    polys[e["id"]] = dict(osm=e["id"], tags=t, geom=poly)
muni = {v["tags"]["name"]: v for v in polys.values() if v["tags"]["admin_level"] == "7"}
par = [v for v in polys.values() if v["tags"]["admin_level"] == "8"]
for p in par:
    c = p["geom"].representative_point()
    p["muni"] = next((n for n, m in muni.items() if m["geom"].contains(c)), None)
    p["id"] = slug(p["tags"]["name"])
    p["area"] = abs(geod.geometry_area_perimeter(p["geom"])[0]) / 1e6
    print(p["muni"], p["id"], p["tags"].get("ref:ine"), round(p["area"], 3))
out = {"municipalities": {n: {"osm": m["osm"], "geom": mapping(m["geom"])} for n, m in muni.items()},
       "parishes": [{"id": p["id"], "name": p["tags"]["name"], "muni": p["muni"], "osm": p["osm"],
                     "ine": p["tags"].get("ref:ine"), "area_km2": p["area"], "geom": mapping(p["geom"])} for p in par]}
json.dump(out, open(outdir + "/polys.json", "w"))
