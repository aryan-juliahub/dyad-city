"""OSM workplace index per Oeiras parish.

usage: python3 workidx.py workplaces_overpass.json oeiras_parishes.geojson out.json
"""
import json, math, sys
from shapely.geometry import shape, Point, Polygon, LineString
from shapely.ops import polygonize, unary_union, transform

src, gj, out = sys.argv[1:]
R = 6371008.8


def proj(geom):
    return transform(lambda x, y, z=None: (
        tuple(math.radians(a) * R * math.cos(math.radians(b)) for a, b in zip(x, y)),
        tuple(math.radians(b) * R for b in y)), geom)


par = [(f['properties']['id'], shape(f['geometry'])) for f in json.load(open(gj))['features']]
acc = {k: dict(landuse_m2=0.0, building_m2=0.0, office_pois=0, schools_hosp=0) for k, _ in par}
for e in json.load(open(src))['elements']:
    t = e['tags']
    if e['type'] == 'node':
        g = Point(e['lon'], e['lat'])
    elif e['type'] == 'way':
        c = [(p['lon'], p['lat']) for p in e.get('geometry', [])]
        if len(c) < 4 or c[0] != c[-1]:
            continue
        g = Polygon(c)
    else:
        lines = [LineString([(p['lon'], p['lat']) for p in m['geometry']]) for m in e['members']
                 if m['type'] == 'way' and m.get('role') == 'outer' and 'geometry' in m]
        g = unary_union(list(polygonize(unary_union(lines)))) if lines else None
        if g is None or g.is_empty:
            continue
    if not g.is_valid:
        g = g.buffer(0)
    for k, p in par:
        if not p.intersects(g):
            continue
        part = p.intersection(g) if g.geom_type != 'Point' else g
        a = proj(part).area
        if 'landuse' in t:
            acc[k]['landuse_m2'] += a
        elif 'building' in t:
            acc[k]['building_m2'] += a
            if t.get('building') in ('school', 'university', 'hospital'):
                acc[k]['schools_hosp'] += 1
        if 'office' in t:
            acc[k]['office_pois'] += 1
        break
tot = {f: sum(v[f] for v in acc.values()) for f in ('landuse_m2', 'building_m2', 'office_pois')}
for k, v in acc.items():
    v['index'] = round((v['landuse_m2'] / tot['landuse_m2'] + v['building_m2'] / tot['building_m2'] +
                        v['office_pois'] / tot['office_pois']) / 3, 4)
    v['landuse_m2'] = round(v['landuse_m2']); v['building_m2'] = round(v['building_m2'])
json.dump(acc, open(out, 'w'), indent=1)
print(json.dumps(acc, indent=1))
