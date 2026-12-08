"""Replicate scripts/generate_lisbon.jl water_presolve on a data file.

usage: python3 presolve_check.py data/oeiras.json
"""
import json, math, sys
import numpy as np

d = json.load(open(sys.argv[1]))


def hav(a, b, c, e):
    R = 6.371e6; f1, f2 = math.radians(a), math.radians(c)
    x = math.sin((f2 - f1) / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(math.radians(e - b) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


P = d['parishes']; ids = [p['id'] for p in P]; by = {p['id']: p for p in P}; ix = {k: i for i, k in enumerate(ids)}
wt = d['water']
trunks = [(r['id'], s, max(wt['trunk_R_per_km'] * wt['detour'] * hav(r['lat'], r['lon'], by[s]['lat'], by[s]['lon']) / 1000, 2.0))
          for r in wt['reservoirs'] for s in r['serves']]
er = [(a, b, wt['edge_R_per_km'] * wt['detour'] * hav(by[a]['lat'], by[a]['lon'], by[b]['lat'], by[b]['lon']) / 1000) for a, b in d['edges']]
rh = {r['id']: r['z_base'] + r['h0'] for r in wt['reservoirs']}
hs = {s['id']: s['h_source'] for s in wt['sources']}
for fac in (1.0, 1.65):
    n = len(ids); A = np.zeros((n, n)); b = np.zeros(n)
    for p in P:
        b[ix[p['id']]] -= fac * p['Q_daily_m3'] / 86400
    for a, c, R in er:
        i, j = ix[a], ix[c]; g = 1 / R
        A[i, i] += g; A[j, j] += g; A[i, j] -= g; A[j, i] -= g
    for r, p, R in trunks:
        A[ix[p], ix[p]] += 1 / R; b[ix[p]] += rh[r] / R
    h = np.linalg.solve(A, b)
    out = {r: 0 for r in rh}
    for r, p, R in trunks:
        out[r] += (rh[r] - h[ix[p]]) / R
    print('demand x', fac, 'pressure head (m):', {k[:20]: round(h[ix[k]] - by[k]['z'], 1) for k in ids})
    print('  reservoir outflow (m3/s):', {k: round(v, 4) for k, v in out.items()})
print('source head margin (m):', {r['id']: hs[r['source']] - rh[r['id']] for r in wt['reservoirs']})
