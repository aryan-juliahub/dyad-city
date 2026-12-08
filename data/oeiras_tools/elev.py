"""Sample Copernicus GLO-90 (Open-Meteo elevation API) on a ~200 m grid inside each parish.

usage: python3 elev.py assets/oeiras_parishes.geojson out_raw.json out_summary.json
"""
import json, sys, time, urllib.request
from shapely.geometry import shape, Point

gj, out_raw, out_sum = sys.argv[1:]
feats = json.load(open(gj))['features']
pts = []
dlat, dlon = 0.0018, 0.0023   # ~200 m x ~200 m
for f in feats:
    g = shape(f['geometry'])
    x0, y0, x1, y1 = g.bounds
    y = y0 + dlat / 2
    while y < y1:
        x = x0 + dlon / 2
        while x < x1:
            if g.contains(Point(x, y)):
                pts.append((f['properties']['id'], round(y, 5), round(x, 5)))
            x += dlon
        y += dlat
res = []
for i in range(0, len(pts), 100):
    chunk = pts[i:i + 100]
    url = ('https://api.open-meteo.com/v1/elevation?latitude=' + ','.join(str(p[1]) for p in chunk) +
           '&longitude=' + ','.join(str(p[2]) for p in chunk))
    el = None
    for attempt in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'dyadcity-data/0.1'}), timeout=60) as r:
                el = json.load(r)['elevation']
            break
        except Exception as e:
            print('retry', e); time.sleep(10 * (attempt + 1))
    if el is None or len(el) != len(chunk):
        raise SystemExit('elevation request failed')
    res += [dict(id=p[0], lat=p[1], lon=p[2], z=z) for p, z in zip(chunk, el)]
    time.sleep(6)
json.dump(res, open(out_raw, 'w'))
summ = {}
for f in feats:
    k = f['properties']['id']
    zs = [r['z'] for r in res if r['id'] == k]
    zs_land = [z for z in zs if z is not None]
    summ[k] = dict(z_mean=round(sum(zs_land) / len(zs_land), 1), z_min=min(zs_land), z_max=max(zs_land), n_samples=len(zs_land))
json.dump(summ, open(out_sum, 'w'), indent=1)
print(json.dumps(summ, indent=1))
