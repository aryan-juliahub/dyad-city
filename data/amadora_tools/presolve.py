"""Replicates the water pre-solve of scripts/generate_lisbon.jl on data/amadora.json."""
import json, math, sys
import numpy as np

d = json.load(open(sys.argv[1]))


def hav(a, b):
    R = 6.371e6
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


P = d["parishes"]; wt = d["water"]
byid = {p["id"]: p for p in P}; idx = {p["id"]: i for i, p in enumerate(P)}
trunks = [(r["id"], s, max(wt["trunk_R_per_km"] * wt["detour"] * hav(r, byid[s]) / 1000, 2.0)) for r in wt["reservoirs"] for s in r["serves"]]
edges = [(a, b, wt["edge_R_per_km"] * wt["detour"] * hav(byid[a], byid[b]) / 1000) for a, b in d["edges"]]
rh = {r["id"]: r["z_base"] + r["h0"] for r in wt["reservoirs"]}
src = {s["id"]: s for s in wt["sources"]}
for factor in (1.0, 1.65):
    n = len(P); A = np.zeros((n, n)); b = np.zeros(n)
    for p in P:
        b[idx[p["id"]]] -= factor * p["Q_daily_m3"] / 86400
    for a, c, R in edges:
        i, j = idx[a], idx[c]; g = 1 / R
        A[i, i] += g; A[j, j] += g; A[i, j] -= g; A[j, i] -= g
    for r, p, R in trunks:
        A[idx[p], idx[p]] += 1 / R; b[idx[p]] += rh[r] / R
    h = np.linalg.solve(A, b)
    print("factor", factor, {p["id"]: round(h[idx[p["id"]]] - p["z"], 1) for p in P})
    if factor == 1.0:
        out = {r: 0.0 for r in rh}
        for r, p, R in trunks:
            out[r] += (rh[r] - h[idx[p]]) / R
        for r in wt["reservoirs"]:
            print(r["id"], "outflow", round(out[r["id"]], 4), "margin", src[r["source"]]["h_source"] - rh[r["id"]])
