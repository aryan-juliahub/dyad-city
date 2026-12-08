"""Assign OSM infra features to parishes and sample their DEM elevation.

usage: python3 locate.py infra_overpass.json parishes_overpass_dir out.json
"""
import json, sys, time, urllib.request
from shapely.geometry import shape, Point

src, gj, out = sys.argv[1:]
par = [(f['properties']['id'], shape(f['geometry'])) for f in json.load(open(gj))['features']]
keep = []
for e in json.load(open(src))['elements']:
    t = e['tags']
    c = e.get('center') or {'lat': e.get('lat'), 'lon': e.get('lon')}
    p = Point(c['lon'], c['lat'])
    pid = next((k for k, g in par if g.contains(p)), None)
    if pid is None:
        continue
    if t.get('substation') == 'minor_distribution' or t.get('content') == 'gas' or t.get('man_made') == 'street_cabinet':
        continue
    keep.append(dict(osm=f"{e['type']}/{e['id']}", lat=round(c['lat'], 5), lon=round(c['lon'], 5), parish=pid,
                     tags={k: t[k] for k in t if k in ('name', 'power', 'voltage', 'operator', 'railway', 'man_made', 'substation', 'ref', 'content')}))
url = ('https://api.open-meteo.com/v1/elevation?latitude=' + ','.join(str(k['lat']) for k in keep) +
       '&longitude=' + ','.join(str(k['lon']) for k in keep))
for a in range(10):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'dyadcity-data/0.1'}), timeout=60) as r:
            el = json.load(r)['elevation']
        break
    except Exception as ex:
        print('retry', ex); time.sleep(10 * (a + 1))
for k, z in zip(keep, el):
    k['z_dem'] = z
json.dump(keep, open(out, 'w'), ensure_ascii=False, indent=1)
for k in keep:
    print(k)
