"""Raw Overpass JSON -> lisbon_parishes.geojson, adjacency, centroids, metro + context layers."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, geo
from shapely.geometry import LineString, Point, mapping
from shapely.ops import unary_union, linemerge

ROOT, RAW = _env.ROOT, _env.RAW
OUT = os.path.join(ROOT, "data")
os.makedirs(OUT, exist_ok=True)

# Lisbon's five Unidades de Intervenção Territorial (UIT), used as map zones.
ZONES = {
    "Centro Histórico": ["campo_de_ourique", "estrela", "misericordia", "santa_maria_maior", "santo_antonio", "sao_vicente"],
    "Centro": ["alvalade", "areeiro", "arroios", "avenidas_novas", "campolide", "penha_de_franca"],
    "Ocidental": ["ajuda", "alcantara", "belem"],
    "Oriental": ["beato", "marvila", "olivais", "parque_das_nacoes"],
    "Norte": ["benfica", "carnide", "lumiar", "santa_clara", "sao_domingos_de_benfica"],
}
ZONE_OF = {pid: z for z, ids in ZONES.items() for pid in ids}


def rnd(geom_ll, nd=6):
    m = mapping(geom_ll)
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], nd), round(c[1], nd)]
    m["coordinates"] = r(m["coordinates"])
    return m


def fc(features, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False, separators=(",", ":"))


# ---- parishes -------------------------------------------------------------
els = geo.load(os.path.join(RAW, "parishes_overpass.json"))["elements"]
city = None
parishes = {}
for r in els:
    poly_m = geo.to_m(geo.relation_polygon(r))
    if r["tags"].get("admin_level") == "7":
        city = poly_m
        continue
    name = r["tags"]["name"]
    parishes[geo.slug(name)] = dict(name=name, osm_id=r["id"], geom=poly_m)
assert len(parishes) == 24, len(parishes)
assert set(parishes) == set(ZONE_OF), set(parishes) ^ set(ZONE_OF)

simple, full = [], []
for pid in sorted(parishes):
    p = parishes[pid]
    props = {"id": pid, "name": p["name"], "zone": ZONE_OF[pid],
             "area_km2": round(p["geom"].area / 1e6, 3), "osm_relation": p["osm_id"]}
    full.append({"type": "Feature", "properties": props, "geometry": rnd(geo.to_ll(p["geom"]), 7)})
    s = p["geom"].simplify(4, preserve_topology=True)
    simple.append({"type": "Feature", "properties": props, "geometry": rnd(geo.to_ll(s), 6)})
fc(simple, os.path.join(ROOT, "lisbon_parishes.geojson"))
fc(full, os.path.join(OUT, "lisbon_parishes_full.geojson"))
fc([{"type": "Feature", "properties": {"name": "Lisboa", "area_km2": round(city.area / 1e6, 3)},
     "geometry": rnd(geo.to_ll(city.simplify(4)), 6)}], os.path.join(OUT, "lisbon_municipality.geojson"))

# ---- adjacency (shared border > 25 m; corner touches don't count) ----------
adj = {pid: [] for pid in parishes}
ids = sorted(parishes)
for i, a in enumerate(ids):
    for b in ids[i + 1:]:
        ga, gb = parishes[a]["geom"], parishes[b]["geom"]
        if ga.distance(gb) > 1:
            continue
        shared = ga.boundary.intersection(gb.buffer(1)).length
        if shared > 25:
            adj[a].append(b); adj[b].append(a)
adj = {k: sorted(v) for k, v in sorted(adj.items())}
with open(os.path.join(ROOT, "parish_adjacency.json"), "w", encoding="utf-8") as f:
    json.dump(adj, f, indent=2)

cents = {}
for pid in ids:
    g = parishes[pid]["geom"]
    c = g.centroid if g.contains(g.centroid) else g.representative_point()
    ll = geo.to_ll(c)
    cents[pid] = {"centroid": [round(ll.y, 6), round(ll.x, 6)], "area_km2": round(g.area / 1e6, 3),
                  "name": parishes[pid]["name"]}
with open(os.path.join(ROOT, "parish_centroids.json"), "w", encoding="utf-8") as f:
    f.write("{\n" + ",\n".join(f'  "{k}": ' + json.dumps(v, ensure_ascii=False) for k, v in cents.items()) + "\n}\n")

# ---- metro ------------------------------------------------------------------
LINES = {"Azul": "#4E84C4", "Amarela": "#F9B800", "Verde": "#00A88F", "Vermelha": "#E4003A"}
metro = geo.load(os.path.join(RAW, "metro_overpass.json"))["elements"]
stopnodes = {e["id"]: e for e in geo.load(os.path.join(RAW, "metro_stops_overpass.json"))["elements"]
             if e["type"] == "node"}
line_feats, stations = [], {}
seen = set()
for r in metro:
    if r["type"] != "relation":
        continue
    ref = r["tags"]["ref"]
    segs = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
            for m in r["members"] if m["type"] == "way" and m.get("role", "") == "" and "geometry" in m]
    if ref not in seen:  # one direction per line is enough for drawing
        seen.add(ref)
        merged = geo.to_m(linemerge(unary_union(segs)))
        clipped = merged.intersection(city.buffer(30))
        line_feats.append({"type": "Feature", "properties": {"line": ref, "colour": LINES[ref],
                           "osm_route": r["id"]}, "geometry": rnd(geo.to_ll(clipped), 6)})
    for m in r["members"]:
        if m["type"] == "node" and m.get("role", "").startswith("stop") and m["ref"] in stopnodes:
            n = stopnodes[m["ref"]]
            name = n["tags"].get("name")
            pt = geo.to_m(Point(n["lon"], n["lat"]))
            if not city.contains(pt):
                continue
            s = stations.setdefault(name, {"pts": [], "lines": set()})
            s["pts"].append(pt); s["lines"].add(ref)
fc(line_feats, os.path.join(OUT, "lisbon_metro_lines.geojson"))
st_feats = []
for name, s in sorted(stations.items()):
    c = geo.to_ll(unary_union(s["pts"]).centroid)
    pid = next((k for k, p in parishes.items() if p["geom"].buffer(1).contains(geo.to_m(c))), None)
    st_feats.append({"type": "Feature", "properties": {"name": name, "lines": sorted(s["lines"]),
                     "parish": pid}, "geometry": rnd(c, 6)})
fc(st_feats, os.path.join(OUT, "lisbon_metro_stations.geojson"))

# ---- context municipalities (for map backgrounds) ---------------------------
ctx = []
for r in geo.load(os.path.join(RAW, "context_municipalities_overpass.json"))["elements"]:
    if r["tags"].get("name") == "Lisboa":
        continue
    g = geo.to_m(geo.relation_polygon(r)).simplify(15)
    ctx.append({"type": "Feature", "properties": {"name": r["tags"]["name"]}, "geometry": rnd(geo.to_ll(g), 5)})
fc(ctx, os.path.join(OUT, "context_municipalities.geojson"))

print("parishes", len(parishes), "city km2", round(city.area / 1e6, 2),
      "sum km2", round(sum(p["geom"].area for p in parishes.values()) / 1e6, 2))
print("edges", sum(len(v) for v in adj.values()) // 2)
print("stations", len(st_feats), {k: sum(k in s["lines"] for s in stations.values()) for k in LINES})
for k, v in adj.items(): print(k, v)
