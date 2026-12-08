"""Build Oeiras parish geodata and cross-municipality adjacency from Overpass dumps.

usage: python3 -I geo.py RAWDIR ASSETSDIR
"""
import json, math, sys, unicodedata, re
from shapely.geometry import LineString, Polygon, MultiPolygon, mapping, shape
from shapely.ops import polygonize, unary_union, transform

raw, assets = sys.argv[1], sys.argv[2]
R = 6371008.8
LAT0 = 38.72


def proj(lon, lat):
    # sinusoidal (equal-area) about lon 0, metres
    return (math.radians(lon) * R * math.cos(math.radians(lat)), math.radians(lat) * R)


def tproj(geom):
    return transform(lambda x, y, z=None: tuple(zip(*[proj(a, b) for a, b in zip(x, y)])) if hasattr(x, '__len__') else proj(x, y), geom)


def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = s.lower().replace("'", '')
    return re.sub(r'[^a-z0-9]+', '_', s).strip('_')


def build(elements, muni):
    out = {}
    for e in elements:
        if e['type'] != 'relation':
            continue
        lines, ways = [], set()
        for m in e['members']:
            if m['type'] == 'way' and m.get('role') in ('outer', '', 'inner') and 'geometry' in m:
                coords = [(p['lon'], p['lat']) for p in m['geometry']]
                if len(coords) >= 2:
                    lines.append((m.get('role'), LineString(coords)))
                    ways.add(m['ref'])
        outer = [l for r, l in lines if r != 'inner']
        inner = [l for r, l in lines if r == 'inner']
        polys = list(polygonize(unary_union(outer)))
        g = unary_union(polys)
        if inner:
            holes = unary_union(list(polygonize(unary_union(inner))))
            g = g.difference(holes)
        name = e['tags']['name']
        out[slug(name)] = dict(name=name, muni=muni, osm=e['id'], geom=g, ways=ways)
    return out


d = json.load(open(f'{raw}/parishes_overpass.json'))['elements']
munis = json.load(open(f'{raw}/municipalities_overpass.json'))['elements']
mgeom = build(munis, None)
allp = build(d, None)
# assign municipality by centroid containment
for k, v in allp.items():
    c = v['geom'].representative_point()
    for mk, mv in mgeom.items():
        if mv['geom'].contains(c):
            v['muni'] = mv['name']
lis = build(json.load(open(f'{raw}/lisbon_parishes_overpass.json'))['elements'], 'Lisboa')
allp.update(lis)

oe = {k: v for k, v in allp.items() if v['muni'] == 'Oeiras'}
ID = {
    'alges_linda_a_velha_e_cruz_quebrada_dafundo': 'alges_linda_a_velha_e_cruz_quebrada_dafundo',
    'barcarena': 'barcarena',
    'carnaxide_e_queijas': 'carnaxide_e_queijas',
    'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias': 'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias',
    'porto_salvo': 'porto_salvo',
}
assert set(oe) == set(ID), sorted(oe)

feats, cen = [], {}
for k, v in sorted(oe.items()):
    gp = tproj(v['geom'])
    area = gp.area / 1e6
    c = gp.centroid
    lat = math.degrees(c.y / R)
    lon = math.degrees(c.x / (R * math.cos(math.radians(lat))))
    cen[k] = dict(centroid=[round(lat, 6), round(lon, 6)], area_km2=round(area, 3), name=v['name'], osm_relation=v['osm'])
    feats.append(dict(type='Feature', properties=dict(id=k, name=v['name'], municipality='Oeiras', area_km2=round(area, 3), osm_relation=v['osm']),
                      geometry=mapping(v['geom'].simplify(0.00005, preserve_topology=True))))

json.dump(dict(type='FeatureCollection', features=feats), open(f'{assets}/oeiras_parishes.geojson', 'w'), ensure_ascii=False)


def shared_m(a, b):
    ga, gb = tproj(a['geom']), tproj(b['geom'])
    inter = ga.boundary.intersection(gb.boundary)
    L = inter.length
    if L < 1:
        # tolerate tiny gaps between separately mapped boundaries
        L = ga.buffer(5).intersection(gb.buffer(5)).area / 10
    return L


adj, links = {k: [] for k in oe}, []
for k, v in sorted(oe.items()):
    for k2, v2 in sorted(allp.items()):
        if k2 == k:
            continue
        if not v['geom'].buffer(0.0005).intersects(v2['geom']):
            continue
        sw = len(v['ways'] & v2['ways'])
        L = shared_m(v, v2)
        if L < 25:
            continue
        if v2['muni'] == 'Oeiras':
            adj[k].append(k2)
        else:
            links.append(dict(**{'from': k, 'to_osm': k2, 'to_name': v2['name'], 'municipality': v2['muni'],
                                 'shared_border_m': round(L), 'shared_osm_ways': sw}))
for k in adj:
    adj[k].sort()
json.dump(cen, open(f'{assets}/oeiras_parish_centroids.json', 'w'), ensure_ascii=False, indent=1)
json.dump(adj, open(f'{assets}/oeiras_parish_adjacency.json', 'w'), indent=1)
json.dump(links, open(f'{raw}/boundary_links_geometry.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(cen, ensure_ascii=False, indent=1))
print(json.dumps(adj, indent=1))
for l in links:
    print(l)
# also print every other-municipality parish centroid for corridor wiring
oth = {}
for k, v in allp.items():
    if v['muni'] != 'Oeiras':
        c = v['geom'].representative_point()
        oth[k] = dict(name=v['name'], municipality=v['muni'], point=[round(c.y, 5), round(c.x, 5)])
json.dump(oth, open(f'{raw}/neighbour_parish_points.json', 'w'), ensure_ascii=False, indent=1)
