"""Raw Overpass JSON for Cascais -> parish geojson, centroids, adjacency, cross-border
neighbours, rail stations and an OSM workplace index per parish.

Inputs (assets/raw/cascais/, not committed):
  parishes_overpass.json  admin_level 7/8 relations of Cascais, Sintra and Oeiras
  pois_overpass.json      workplace POIs and railway stations inside Cascais (`out center`)
Optional:
  elevation_samples.json  written by `--elevation`: Copernicus GLO-90 via Open-Meteo
"""
import os, sys, json, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, geo
from shapely.geometry import Point, mapping

ROOT = _env.ROOT
RAW = os.path.join(ROOT, "raw", "cascais")

MUNICIPALITY = {5400889: "Cascais", 5400893: "Sintra", 5400892: "Oeiras"}

# Ids for parishes outside Cascais follow the 2013 (Censos 2021) parishes, so that
# they match the Sintra and Oeiras data sets. OSM already carries the 2025 split
# of Sao Joao das Lampas e Terrugem; both halves map to the 2013 union.
NEIGHBOUR_ID = {
    "Sintra (Santa Maria e São Miguel, São Martinho e São Pedro de Penaferrim)": "sintra",
    "São João das Lampas": "sao_joao_das_lampas_e_terrugem",
    "Terrugem": "sao_joao_das_lampas_e_terrugem",
    "Oeiras e São Julião da Barra, Paço de Arcos e Caxias": "oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias",
}


def rnd(geom_ll, nd=6):
    m = mapping(geom_ll)
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], nd), round(c[1], nd)]
    m["coordinates"] = r(m["coordinates"])
    return m


def fc(features, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False, separators=(",", ":"))


els = geo.load(os.path.join(RAW, "parishes_overpass.json"))["elements"]
munis = {MUNICIPALITY[r["id"]]: geo.to_m(geo.relation_polygon(r)) for r in els if r["id"] in MUNICIPALITY}
parishes = {}   # id -> dict(name, municipality, geom, osm)
for r in els:
    if r["tags"].get("admin_level") != "8":
        continue
    g = geo.to_m(geo.relation_polygon(r))
    c = g.representative_point()
    muni = next(m for m, mg in munis.items() if mg.contains(c))
    name = r["tags"]["name"]
    pid = NEIGHBOUR_ID.get(name, geo.slug(name))
    if pid in parishes:   # merge the 2025 split back into the 2013 union
        parishes[pid]["geom"] = parishes[pid]["geom"].union(g)
        parishes[pid]["osm"].append(r["id"])
        parishes[pid]["name"] = "São João das Lampas e Terrugem"
    else:
        parishes[pid] = dict(name=name, municipality=muni, geom=g, osm=[r["id"]])

cascais = sorted(k for k, p in parishes.items() if p["municipality"] == "Cascais")
assert cascais == ["alcabideche", "carcavelos_e_parede", "cascais_e_estoril", "sao_domingos_de_rana"], cascais

simple = []
for pid in cascais:
    p = parishes[pid]
    props = {"id": pid, "name": p["name"], "municipality": "Cascais",
             "area_km2": round(p["geom"].area / 1e6, 3), "osm_relation": p["osm"][0]}
    s = p["geom"].simplify(4, preserve_topology=True)
    simple.append({"type": "Feature", "properties": props, "geometry": rnd(geo.to_ll(s), 6)})
fc(simple, os.path.join(ROOT, "cascais_parishes.geojson"))


def shared_m(a, b):
    ga, gb = parishes[a]["geom"], parishes[b]["geom"]
    if ga.distance(gb) > 1:
        return 0.0
    return ga.boundary.intersection(gb.buffer(1)).length


# Internal adjacency (shared border > 25 m, as for Lisbon).
adj = {pid: [] for pid in cascais}
for i, a in enumerate(cascais):
    for b in cascais[i + 1:]:
        if shared_m(a, b) > 25:
            adj[a].append(b); adj[b].append(a)
with open(os.path.join(ROOT, "cascais_parish_adjacency.json"), "w", encoding="utf-8") as f:
    json.dump({k: sorted(v) for k, v in adj.items()}, f, indent=2)

# Cross-border neighbours with the shared border length.
cross = {pid: [] for pid in cascais}
for a in cascais:
    for b, p in sorted(parishes.items()):
        if p["municipality"] == "Cascais":
            continue
        L = shared_m(a, b)
        if L > 25:
            cross[a].append({"to": b, "municipality": p["municipality"], "name": p["name"],
                             "shared_border_m": round(L)})
with open(os.path.join(ROOT, "cascais_boundary_adjacency.json"), "w", encoding="utf-8") as f:
    json.dump(cross, f, indent=2, ensure_ascii=False)

cents = {}
for pid in cascais:
    g = parishes[pid]["geom"]
    c = g.centroid if g.contains(g.centroid) else g.representative_point()
    ll = geo.to_ll(c)
    cents[pid] = {"centroid": [round(ll.y, 6), round(ll.x, 6)], "area_km2": round(g.area / 1e6, 3),
                  "name": parishes[pid]["name"]}
with open(os.path.join(ROOT, "cascais_parish_centroids.json"), "w", encoding="utf-8") as f:
    f.write("{\n" + ",\n".join(f'  "{k}": ' + json.dumps(v, ensure_ascii=False) for k, v in cents.items()) + "\n}\n")


def parish_of(lon, lat):
    pt = geo.to_m(Point(lon, lat))
    return next((k for k in cascais if parishes[k]["geom"].buffer(1).contains(pt)), None)


# Rail stations and the OSM workplace index. Index weights: an office, school,
# hospital or hotel counts 3, a commercial/industrial/retail landuse polygon 5,
# any other shop, craft or service POI 1.
pois = geo.load(os.path.join(RAW, "pois_overpass.json"))["elements"]
stations, index, counts = {}, {k: 0.0 for k in cascais}, {k: 0 for k in cascais}
HEAVY_AMENITY = {"school", "university", "college", "hospital", "clinic", "townhall", "casino"}
for e in pois:
    lat, lon = (e["lat"], e["lon"]) if e["type"] == "node" else (e["center"]["lat"], e["center"]["lon"])
    pid = parish_of(lon, lat)
    if pid is None:
        continue
    t = e["tags"]
    if t.get("railway") in ("station", "halt"):
        if t.get("train") == "yes" or t.get("railway") == "station":
            stations[t.get("name", "?")] = {"parish": pid, "lat": round(lat, 6), "lon": round(lon, 6),
                                            "osm": f"{e['type']}/{e['id']}"}
        continue
    if "landuse" in t:
        w = 5.0
    elif "office" in t or t.get("amenity") in HEAVY_AMENITY or t.get("tourism") == "hotel":
        w = 3.0
    else:
        w = 1.0
    index[pid] += w
    counts[pid] += 1
with open(os.path.join(ROOT, "cascais_rail_stations.json"), "w", encoding="utf-8") as f:
    json.dump(dict(sorted(stations.items(), key=lambda kv: -kv[1]["lon"])), f, indent=2, ensure_ascii=False)
tot = sum(index.values())
with open(os.path.join(RAW, "osm_workplace_index.json"), "w", encoding="utf-8") as f:
    json.dump({k: {"index": index[k], "share": round(index[k] / tot, 4), "n_features": counts[k]} for k in cascais},
              f, indent=2)

# Elevation: grid samples inside each parish, Copernicus GLO-90 via Open-Meteo.
if "--elevation" in sys.argv:
    step = 400.0
    out = {}
    for pid in cascais:
        g = parishes[pid]["geom"]
        x0, y0, x1, y1 = g.bounds
        pts = []
        y = y0 + step / 2
        while y < y1:
            x = x0 + step / 2
            while x < x1:
                if g.contains(Point(x, y)):
                    ll = geo.to_ll(Point(x, y)); pts.append((round(ll.y, 5), round(ll.x, 5)))
                x += step
            y += step
        z = []
        for i in range(0, len(pts), 100):
            chunk = pts[i:i + 100]
            url = ("https://api.open-meteo.com/v1/elevation?latitude=" + ",".join(str(p[0]) for p in chunk)
                   + "&longitude=" + ",".join(str(p[1]) for p in chunk))
            for attempt in range(8):   # the free API rate-limits bursts with HTTP 429
                try:
                    with urllib.request.urlopen(url, timeout=60) as resp:
                        z += json.load(resp)["elevation"]
                    break
                except urllib.error.HTTPError as err:
                    if err.code != 429 or attempt == 7:
                        raise
                    time.sleep(5 * 2 ** attempt)
            time.sleep(2.0)
        out[pid] = {"z_mean": round(sum(z) / len(z), 1), "z_min": min(z), "z_max": max(z),
                    "n_samples": len(z), "grid_m": step}
    with open(os.path.join(RAW, "elevation_samples.json"), "w") as f:
        json.dump(out, f, indent=2)
    with open(os.path.join(ROOT, "cascais_parish_elevation.json"), "w") as f:
        json.dump(out, f, indent=2)

print("municipality km2", round(munis["Cascais"].area / 1e6, 2),
      "sum parishes km2", round(sum(parishes[k]["geom"].area for k in cascais) / 1e6, 2))
for k in cascais:
    print(k, cents[k], "adj", adj[k])
    print("   cross", [(c["to"], c["shared_border_m"]) for c in cross[k]])
print("stations", {k: v["parish"] for k, v in stations.items()})
print("index", {k: round(v / tot, 3) for k, v in index.items()}, counts)
