"""Raw Overpass JSON -> Sintra parish geodata (2013 parishes, adjacency, centroids, boundary links).

OSM still maps three of Sintra's 2013 unions as their pre-2013 parts; they are
dissolved here into the union the INE Censos 2021 tables use.
Input:  assets/raw/sintra/region_overpass.json (admin_level 7 + 8 for Sintra and its neighbours)
Output: assets/sintra_parishes.geojson, assets/sintra_parish_adjacency.json,
        assets/sintra_parish_centroids.json, assets/sintra_boundary_adjacency.json,
        assets/data/sintra_municipality.geojson
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, geo
from shapely.ops import unary_union

ROOT = _env.ROOT
RAW = os.path.join(ROOT, "raw", "sintra")
OUT = os.path.join(ROOT, "data")

# 2013 union -> OSM relation names of its parts. Names are the INE 2021 designations.
UNIONS = {
    "algueirao_mem_martins": ("Algueirão-Mem Martins", ["Algueirão-Mem Martins"]),
    "casal_de_cambra": ("Casal de Cambra", ["Casal de Cambra"]),
    "colares": ("Colares", ["Colares"]),
    "rio_de_mouro": ("Rio de Mouro", ["Rio de Mouro"]),
    "agualva_e_mira_sintra": ("Agualva e Mira-Sintra", ["Agualva e Mira-Sintra"]),
    "cacem_e_sao_marcos": ("Cacém e São Marcos", ["Cacém e São Marcos"]),
    "massama_e_monte_abraao": ("Massamá e Monte Abraão", ["Massamá e Monte Abraão"]),
    "queluz_e_belas": ("Queluz e Belas", ["Queluz", "Belas"]),
    "sao_joao_das_lampas_e_terrugem": ("São João das Lampas e Terrugem", ["São João das Lampas", "Terrugem"]),
    "almargem_do_bispo_pero_pinheiro_e_montelavar": ("Almargem do Bispo, Pêro Pinheiro e Montelavar",
                                                     ["Almargem do Bispo", "Pero Pinheiro", "Montelavar"]),
    "sintra_vila": ("Sintra (Santa Maria e São Miguel, São Martinho e São Pedro de Penaferrim)",
                    ["Sintra (Santa Maria e São Miguel, São Martinho e São Pedro de Penaferrim)"]),
}
INE_CODE = {
    "algueirao_mem_martins": "111102", "colares": "111105", "rio_de_mouro": "111108",
    "casal_de_cambra": "111115", "agualva_e_mira_sintra": "111122",
    "almargem_do_bispo_pero_pinheiro_e_montelavar": "111123", "cacem_e_sao_marcos": "111124",
    "massama_e_monte_abraao": "111125", "queluz_e_belas": "111126",
    "sao_joao_das_lampas_e_terrugem": "111127", "sintra_vila": "111128",
}
# Descriptive grouping used for the `zone` field (not an official CMS unit).
ZONE_OF = {
    "queluz_e_belas": "Linha de Sintra (nascente)", "massama_e_monte_abraao": "Linha de Sintra (nascente)",
    "casal_de_cambra": "Linha de Sintra (nascente)",
    "agualva_e_mira_sintra": "Linha de Sintra (centro)", "cacem_e_sao_marcos": "Linha de Sintra (centro)",
    "rio_de_mouro": "Linha de Sintra (centro)", "algueirao_mem_martins": "Linha de Sintra (centro)",
    "sintra_vila": "Serra e Vila", "colares": "Serra e Vila",
    "sao_joao_das_lampas_e_terrugem": "Rural norte",
    "almargem_do_bispo_pero_pinheiro_e_montelavar": "Rural norte",
}


def rnd(geom_ll, nd=6):
    from shapely.geometry import mapping
    m = mapping(geom_ll)
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], nd), round(c[1], nd)]
    m["coordinates"] = r(m["coordinates"])
    return m


els = geo.load(os.path.join(RAW, "region_overpass.json"))["elements"]
munis, lvl8 = {}, []
for r in els:
    if r["type"] != "relation":
        continue
    g = geo.to_m(geo.relation_polygon(r))
    if r["tags"].get("admin_level") == "7":
        munis[r["tags"]["name"]] = g
    else:
        lvl8.append((r["tags"]["name"], r["id"], g))

sintra = munis["Sintra"]
def muni_of(g):
    c = g.representative_point()
    return next(n for n, m in munis.items() if m.buffer(50).contains(c))

by_name = {}
others = {}
for name, oid, g in lvl8:
    m = muni_of(g)
    if m == "Sintra":
        by_name[name] = (oid, g)
    else:
        others[(m, geo.slug(name))] = dict(name=name, muni=m, geom=g, osm_id=oid)

parishes = {}
for pid, (name, parts) in UNIONS.items():
    geoms = [by_name[p][1] for p in parts]
    g = unary_union([x.buffer(0.5) for x in geoms]).buffer(-0.5)
    parishes[pid] = dict(name=name, geom=g, osm=[by_name[p][0] for p in parts])
assert len(parishes) == 11
assert set(by_name) == {p for _, ps in UNIONS.values() for p in ps}, set(by_name)

feats = []
for pid in sorted(parishes):
    p = parishes[pid]
    props = {"id": pid, "name": p["name"], "zone": ZONE_OF[pid], "ine_dicofre": INE_CODE[pid],
             "area_km2": round(p["geom"].area / 1e6, 3), "osm_relations": p["osm"]}
    feats.append({"type": "Feature", "properties": props,
                  "geometry": rnd(geo.to_ll(p["geom"].simplify(8, preserve_topology=True)), 6)})
with open(os.path.join(ROOT, "sintra_parishes.geojson"), "w", encoding="utf-8") as f:
    json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False, separators=(",", ":"))
with open(os.path.join(OUT, "sintra_municipality.geojson"), "w", encoding="utf-8") as f:
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature",
               "properties": {"name": "Sintra", "area_km2": round(sintra.area / 1e6, 3), "osm_relation": 5400893},
               "geometry": rnd(geo.to_ll(sintra.simplify(15)), 5)}]}, f, ensure_ascii=False, separators=(",", ":"))


def shared(ga, gb):
    if ga.distance(gb) > 1:
        return 0.0
    return ga.boundary.intersection(gb.buffer(1)).length

# Internal adjacency: shared border > 25 m, as for Lisbon.
ids = sorted(parishes)
adj = {pid: [] for pid in ids}
for i, a in enumerate(ids):
    for b in ids[i + 1:]:
        if shared(parishes[a]["geom"], parishes[b]["geom"]) > 25:
            adj[a].append(b); adj[b].append(a)
with open(os.path.join(ROOT, "sintra_parish_adjacency.json"), "w", encoding="utf-8") as f:
    json.dump({k: sorted(v) for k, v in adj.items()}, f, indent=2)

# Links to parishes of neighbouring municipalities, with shared border length.
blinks = []
for a in ids:
    for (m, oid), o in sorted(others.items()):
        L = shared(parishes[a]["geom"], o["geom"])
        if L > 25:
            blinks.append({"sintra": a, "municipality": m, "parish": oid, "parish_name": o["name"],
                           "osm_relation": o["osm_id"], "shared_border_m": round(L)})
with open(os.path.join(ROOT, "sintra_boundary_adjacency.json"), "w", encoding="utf-8") as f:
    json.dump(blinks, f, indent=1, ensure_ascii=False)

cents = {}
for pid in ids:
    g = parishes[pid]["geom"]
    c = g.centroid if g.contains(g.centroid) else g.representative_point()
    ll = geo.to_ll(c)
    cents[pid] = {"centroid": [round(ll.y, 6), round(ll.x, 6)], "area_km2": round(g.area / 1e6, 3),
                  "name": parishes[pid]["name"]}
with open(os.path.join(ROOT, "sintra_parish_centroids.json"), "w", encoding="utf-8") as f:
    f.write("{\n" + ",\n".join(f'  "{k}": ' + json.dumps(v, ensure_ascii=False) for k, v in cents.items()) + "\n}\n")

print("Sintra km2", round(sintra.area / 1e6, 2), "sum parishes km2",
      round(sum(p["geom"].area for p in parishes.values()) / 1e6, 2))
print("internal edges", sum(len(v) for v in adj.values()) // 2)
for k, v in adj.items(): print(" ", k, v)
for b in blinks: print(" ", b["sintra"], "->", b["municipality"], b["parish"], b["shared_border_m"])
