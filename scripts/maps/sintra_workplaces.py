"""OSM workplace index per Sintra parish, and Linha de Sintra stations -> parish.

Index = workplace POIs (shop, office, craft, selected amenity/tourism) + 1 per
hectare of industrial/commercial/retail landuse. It is a relative weight only.
Writes assets/sintra_workplace_index.json and assets/sintra_rail_stations.json.
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, geo
from shapely.geometry import shape, Point, Polygon
from shapely.prepared import prep

ROOT = _env.ROOT
RAW = os.path.join(ROOT, "raw", "sintra")
feats = geo.load(os.path.join(ROOT, "sintra_parishes.geojson"))["features"]
polys = {f["properties"]["id"]: geo.to_m(shape(f["geometry"])) for f in feats}
prepped = {k: prep(v.buffer(20)) for k, v in polys.items()}


def which(pt_m):
    return next((k for k, g in prepped.items() if g.contains(pt_m)), None)


poi = {k: 0 for k in polys}
for e in geo.load(os.path.join(RAW, "workplaces_overpass.json"))["elements"]:
    if "landuse" in e.get("tags", {}):
        continue
    ll = (e["lon"], e["lat"]) if e["type"] == "node" else (e["center"]["lon"], e["center"]["lat"])
    k = which(geo.to_m(Point(*ll)))
    if k:
        poi[k] += 1

lu_ha = {k: 0.0 for k in polys}
for e in geo.load(os.path.join(RAW, "landuse_overpass.json"))["elements"]:
    pts = [(p["lon"], p["lat"]) for p in e.get("geometry", [])]
    if len(pts) < 4:
        continue
    g = geo.to_m(Polygon(pts)).buffer(0)
    for k, pg in polys.items():
        a = g.intersection(pg).area
        if a > 0:
            lu_ha[k] += a / 1e4

index = {k: {"poi": poi[k], "landuse_ha": round(lu_ha[k], 1), "index": round(poi[k] + lu_ha[k], 1)} for k in polys}
with open(os.path.join(ROOT, "sintra_workplace_index.json"), "w") as f:
    json.dump(index, f, indent=1)
for k, v in sorted(index.items()):
    print(k, v)

# Rail stations on the Linha de Sintra / Oeste in Sintra and Amadora.
lvl8 = [e for e in geo.load(os.path.join(RAW, "region_overpass.json"))["elements"]
        if e["type"] == "relation" and e["tags"].get("admin_level") == "8"]
amadora = {}
for r in lvl8:
    g = geo.to_m(geo.relation_polygon(r))
    amadora[geo.slug(r["tags"]["name"])] = g
d = geo.load(os.path.join(RAW, "rail_route_overpass.json"))
nodes = {e["id"]: e for e in d["elements"] if e["type"] == "node"}
out = []
seen = set()
for r in (e for e in d["elements"] if e["type"] == "relation"):
    for m in r["members"]:
        if m["type"] == "node" and m["role"].startswith("stop") and m["ref"] in nodes:
            n = nodes[m["ref"]]
            name = n["tags"].get("name")
            if name in seen:
                continue
            seen.add(name)
            pt = geo.to_m(Point(n["lon"], n["lat"]))
            pid = which(pt)
            other = None if pid else next((k for k, g in amadora.items() if g.buffer(20).contains(pt)), None)
            out.append({"name": name, "lat": round(n["lat"], 6), "lon": round(n["lon"], 6),
                        "sintra_parish": pid, "other_parish": other, "osm_node": n["id"]})
with open(os.path.join(ROOT, "sintra_rail_stations.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
for s in out:
    print(s["name"], s["sintra_parish"], s["other_parish"])
