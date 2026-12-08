import json, sys
from shapely.geometry import shape, mapping
from pyproj import Geod

polys, assets = sys.argv[1], sys.argv[2]
d = json.load(open(polys))
geod = Geod(ellps="WGS84")
P = d["parishes"]
for p in P:
    p["g"] = shape(p["geom"])
am = sorted([p for p in P if p["muni"] == "Amadora"], key=lambda p: p["id"])
others = [p for p in P if p["muni"] != "Amadora"]


def shared_m(a, b):
    inter = a["g"].boundary.intersection(b["g"].boundary)
    if inter.is_empty:
        return 0.0
    return geod.geometry_length(inter)


internal, external = [], []
for i, a in enumerate(am):
    for b in am[i + 1:]:
        L = shared_m(a, b)
        if L > 0:
            internal.append((a["id"], b["id"], L))
    for b in others:
        L = shared_m(a, b)
        if L > 0:
            external.append((a["id"], b["muni"], b["id"], b["ine"], L))
print("internal")
for e in internal:
    print("  ", e[0], e[1], round(e[2]))
print("external")
for e in external:
    print("  ", e[0], e[1], e[2], e[3], round(e[4]))

cent, adj = {}, {}
feats = []
for p in am:
    c = p["g"].centroid
    cent[p["id"]] = {"centroid": [round(c.y, 6), round(c.x, 6)], "area_km2": round(p["area_km2"], 3), "name": p["name"]}
    adj[p["id"]] = sorted([e[1] for e in internal if e[0] == p["id"]] + [e[0] for e in internal if e[1] == p["id"]])
    feats.append({"type": "Feature", "properties": {"id": p["id"], "name": p["name"], "municipality": "Amadora",
                  "area_km2": round(p["area_km2"], 3), "osm_relation": p["osm"], "ine_code": p["ine"]},
                  "geometry": mapping(p["g"].simplify(0.00002, preserve_topology=True))})
json.dump({"type": "FeatureCollection", "features": feats}, open(assets + "/amadora_parishes.geojson", "w"))
with open(assets + "/amadora_parish_centroids.json", "w") as f:
    f.write("{\n" + ",\n".join(f'  "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in cent.items()) + "\n}\n")
ext = {}
for a, m, b, ine, L in external:
    ext.setdefault(a, []).append({"municipality": m, "parish": b, "ine_code": ine, "shared_border_m": round(L)})
json.dump({"internal": adj, "internal_shared_border_m": {f"{a}|{b}": round(L) for a, b, L in internal},
           "external": ext,
           "source": "Shared boundary length between OSM admin_level 8 relations (DGT CAOP 2022 import), Overpass 2026-12-08"},
          open(assets + "/amadora_parish_adjacency.json", "w"), indent=2, ensure_ascii=False)
