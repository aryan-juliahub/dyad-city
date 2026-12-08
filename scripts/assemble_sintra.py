"""Assemble data/sintra.json (same schema as data/lisbon.json) from the Sintra source files.

Run from the repo root with `python3 -I scripts/assemble_sintra.py`. Inputs:
  assets/sintra_parishes.geojson, sintra_parish_adjacency.json, sintra_parish_centroids.json,
  sintra_boundary_adjacency.json, sintra_parish_elevation.json, sintra_workplace_index.json,
  sintra_rail_stations.json            (scripts/maps/build_sintra_data.py, sintra_elevation.py, sintra_workplaces.py)
  assets/raw/sintra/*.json             (INE, E-REDES API responses; not committed, see data/README_sintra.md)
"""
import os, sys, json, math, collections

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(REPO, "assets")
RAW = os.path.join(A, "raw", "sintra")
sys.path.insert(0, os.path.join(REPO, "scripts", "maps"))
sys.path.append(__import__("site").getusersitepackages())
import geo
from shapely.geometry import shape, Point


def load(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return json.load(f)


def hav(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


feats = load(A, "sintra_parishes.geojson")["features"]
props = {f["properties"]["id"]: f["properties"] for f in feats}
polys = {k: geo.to_m(shape(f["geometry"])) for k, f in ((f["properties"]["id"], f) for f in feats)}
ids = sorted(props)
code = {k: props[k]["ine_dicofre"] for k in ids}
cen = load(A, "sintra_parish_centroids.json")
adj = load(A, "sintra_parish_adjacency.json")
elev = load(A, "sintra_parish_elevation.json")
widx = load(A, "sintra_workplace_index.json")
stations = load(A, "sintra_rail_stations.json")
blinks_geo = load(A, "sintra_boundary_adjacency.json")


def ine_value(prefix, g):
    return float(load(RAW, f"{prefix}_{g}.json")[0]["Dados"]["2021"][0]["valor"])


# ---- INE Censos 2021 -------------------------------------------------------
pop_rows = {r["geocod"]: int(r["valor"]) for r in load(RAW, "ine_0011609.json")[0]["Dados"]["2021"]}
POP_MUN = pop_rows["1111"]
pop = {k: pop_rows[code[k]] for k in ids}
hh = {k: int(ine_value("hh", code[k])) for k in ids}
HH_MUN = int(ine_value("hh", "1111"))
emp = {k: int(ine_value("emp", code[k])) for k in ids}
EMP_MUN = int(ine_value("emp", "1111"))
assert sum(pop.values()) == POP_MUN == 385606, (sum(pop.values()), POP_MUN)
assert sum(hh.values()) == HH_MUN == 153222, (sum(hh.values()), HH_MUN)
assert sum(emp.values()) == EMP_MUN, (sum(emp.values()), EMP_MUN)

# ---- Electricity: E-REDES billed per parish 2023, scaled to DGEG 2023 ------
DGEG_2023 = {  # kWh, DGEG "Consumo de energia elétrica por município e tipo de consumo" 2023 (provisional)
    "domestico": 450617332, "nao_domestico": 285924382, "industria": 236925099,
    "agricultura": 5097795, "iluminacao_vias_publicas": 25878701, "edificios_estado": 20853307,
    "tracao": 123452,
}
DGEG_TOTAL = sum(DGEG_2023.values())
DGEG_EX_TRACTION = DGEG_TOTAL - DGEG_2023["tracao"]
er = collections.defaultdict(lambda: {"BT": 0.0, "MT+": 0.0})
for r in load(RAW, "eredes_consumos_sintra.json"):
    if r["ano"] == "2023":
        lvl = "BT" if r["nivel_de_tensao"].startswith("Baixa") else "MT+"
        er[r["coddistritoconcelhofreguesia"]][lvl] += r["energia_ativa_kwh"] or 0.0
ER_TOTAL = sum(v["BT"] + v["MT+"] for v in er.values())
e_scale = DGEG_EX_TRACTION / ER_TOTAL

# ---- Rooftop PV: E-REDES UPAC (self-consumption units), cumulative to Dec 2023 ----
UNION_OF = {"Queluz": "111126", "Belas": "111126", "São João das Lampas": "111127", "Terrugem": "111127",
            "Almargem do Bispo": "111123", "Pêro Pinheiro": "111123", "Montelavar": "111123"}
upac = collections.defaultdict(lambda: [0, 0.0])
upac_latest = collections.defaultdict(lambda: [0, 0.0])
name_to_code = {props[k]["name"]: code[k] for k in ids}
for r in load(RAW, "eredes_upac_sintra.json"):
    c = UNION_OF.get(r["freguesia"]) or name_to_code[r["freguesia"]]
    for month, acc in (("2023-12", upac), ("2026-10", upac_latest)):
        if r["data"] == month:
            acc[c][0] += r["numero_de_instalacoes"] or 0
            acc[c][1] += r["potencia_instalada_upac_kw"] or 0.0
PV_TOTAL_W = sum(v[1] for v in upac.values()) * 1e3

# ---- Water: SMAS Sintra billed volume 2024, split by population ---------------
SMAS_BILLED_2024 = 22302816.0      # m3/yr, SMAS Sintra Relatório e Contas 2024
SMAS_EPAL_IN_2024 = 27147708.0     # m3/yr bought from EPAL, same report
Q_TOTAL = SMAS_BILLED_2024 / 365.0
L_PER_CAP = SMAS_BILLED_2024 * 1000 / 365 / POP_MUN

# ---- Jobs: INE polarisation index x employed residents, split by blended index ----
POLARISATION = 0.60                # INE 0011668 (jobs in municipality / employed residents), 2 d.p.
J_TOTAL = round(POLARISATION * EMP_MUN)
w_total = sum(w["index"] for w in widx.values())
jobs = {k: round(J_TOTAL * (0.5 * widx[k]["index"] / w_total + 0.5 * emp[k] / EMP_MUN), -1) for k in ids}
drift = J_TOTAL - sum(jobs.values())
jobs[max(ids, key=lambda k: jobs[k])] += drift

# ---- Commuting: INE 2021 interactions, split by direction ---------------------
rates_out = {r["geocod"]: float(r["valor"]) for r in load(RAW, "ine_0011655.json")[0]["Dados"]["2021"]}
rates_in = {r["geocod"]: float(r["valor"]) for r in load(RAW, "ine_0011654.json")[0]["Dados"]["2021"]}
inter = {r["dim_3"]: (r["dim_3_t"], float(r["valor"] or 0)) for r in load(RAW, "od_from_sintra.json")[0]["Dados"]["2021"]}
I_SUM = sum(v for _, v in inter.values())
OUT_RATE, IN_RATE = rates_out["1111"], rates_in["1111"]
out_all = OUT_RATE / 100 * POP_MUN
in_all = IN_RATE / 100 * POP_MUN
# Rescale the two directional totals to the sum of interactions (the rates also count other destinations).
out_tgt = I_SUM * out_all / (out_all + in_all)
ratio = {}
for g in inter:
    om, im = rates_out.get(g, 0.0), rates_in.get(g, 0.0)
    ratio[g] = (OUT_RATE * im) / (om * IN_RATE) if om > 0 and im > 0 else out_all / in_all
lo, hi = 1e-3, 1e3
for _ in range(200):  # solve k so that sum of Sintra->m equals the outbound target
    K_FIT = math.sqrt(lo * hi)
    s = sum(v * K_FIT * ratio[g] / (1 + K_FIT * ratio[g]) for g, (_, v) in inter.items())
    lo, hi = (K_FIT, hi) if s < out_tgt else (lo, K_FIT)
od = {}
for g, (name, v) in inter.items():
    f = K_FIT * ratio[g] / (1 + K_FIT * ratio[g])
    od[g] = {"name": name, "interactions": v, "out_all": v * f, "in_all": v * (1 - f)}
IN_EMPLOYED_SHARE = 0.90           # ESTIMATE: share of in-commuters who are workers, not students
in_employed = IN_EMPLOYED_SHARE * in_all
resident_working_here = J_TOTAL - in_employed
out_employed = EMP_MUN - resident_working_here
OUT_EMPLOYED_SHARE = out_employed / out_all

def emp_flow(g):
    return {"out_employed": round(od[g]["out_all"] * OUT_EMPLOYED_SHARE),
            "in_employed": round(od[g]["in_all"] * IN_EMPLOYED_SHARE),
            "out_all": round(od[g]["out_all"]), "in_all": round(od[g]["in_all"]),
            "interactions_official": int(od[g]["interactions"])}

MUNI_CODE = {"Lisboa": "1106", "Amadora": "1115", "Oeiras": "1110", "Cascais": "1105",
             "Mafra": "1109", "Loures": "1107", "Odivelas": "1116"}

# ---- Parishes ---------------------------------------------------------------
ZONE_TO_RES = {}
WATER_ZONES = [  # (id, name, serves, z_base, provenance-specific note)
    ("res_sintra_superior", "Zona alta nascente (Belas / Casal de Cambra / Almargem; EPAL Alto de Carenque inlet)",
     ["casal_de_cambra", "queluz_e_belas", "almargem_do_bispo_pero_pinheiro_e_montelavar"], 290.0),
    ("res_sintra_linha", "Zona Linha de Sintra (Agualva, Cacém, Massamá, Rio de Mouro, Mem Martins)",
     ["agualva_e_mira_sintra", "cacem_e_sao_marcos", "massama_e_monte_abraao", "rio_de_mouro", "algueirao_mem_martins"], 225.0),
    ("res_sintra_serra", "Zona Serra e Vila de Sintra / Colares",
     ["sintra_vila", "colares"], 240.0),
    ("res_sintra_norte", "Zona rural norte (São João das Lampas e Terrugem)",
     ["sao_joao_das_lampas_e_terrugem"], 180.0),
]
for rid, _, serves, zb in WATER_ZONES:
    for s in serves:
        ZONE_TO_RES[s] = rid

parishes = []
for k in ids:
    c = cen[k]["centroid"]
    e = er[code[k]]
    E = (e["BT"] + e["MT+"]) * e_scale / 1e3
    P_peak = upac[code[k]][1] * 1e3
    parishes.append({
        "id": k,
        "name": props[k]["name"],
        "zone": props[k]["zone"],
        "ine_dicofre": code[k],
        "lat": c[0], "lon": c[1],
        "area_km2": cen[k]["area_km2"],
        "population": pop[k],
        "households": hh[k],
        "E_annual_MWh": round(E),
        "E_source": f"OFFICIAL per parish: E-REDES billed 2023 ({e['BT']/1e6:.2f} GWh BT + {e['MT+']/1e6:.2f} GWh MAT/AT/MT), "
                    f"scaled x{e_scale:.4f} to DGEG 2023 Sintra total excl. traction",
        "E_low_voltage_share": round(e["BT"] / (e["BT"] + e["MT+"]), 3),
        "Q_daily_m3": round(Q_TOTAL * pop[k] / POP_MUN),
        "Q_source": f"ESTIMATED split: SMAS Sintra billed 2024 ({SMAS_BILLED_2024/1e6:.2f} Mm3) x population share "
                    f"({L_PER_CAP:.0f} L/inhabitant/day, all billed uses)",
        "z": elev[k]["z_mean"],
        "z_source": f"sintra_parish_elevation.json: mean of Copernicus GLO-90 DEM samples (Open-Meteo), "
                    f"{elev[k]['n_samples']} points on a {int(elev[k]['grid_m'])} m grid "
                    f"(range {elev[k]['z_min']:.0f}-{elev[k]['z_max']:.0f} m)",
        "pressure_zone": ZONE_TO_RES[k].replace("res_sintra_", ""),
        "reservoir": ZONE_TO_RES[k],
        "jobs": float(jobs[k]),
        "jobs_source": f"ESTIMATED +-30%: Sintra total {J_TOTAL:,} = INE 2021 polarisation index 0.60 x {EMP_MUN:,} employed residents; "
                       f"split 0.5 x OSM workplace index ({widx[k]['poi']} POIs + {widx[k]['landuse_ha']} ha industrial/commercial) "
                       f"+ 0.5 x resident-employed share",
        "resident_employed": float(emp[k]),
        "P_peak_Wp": round(P_peak),
        "P_peak_source": f"OFFICIAL: E-REDES UPAC (self-consumption units) installed in the parish, cumulative to Dec 2023: "
                         f"{upac[code[k]][0]} units; Oct 2026: {upac_latest[code[k]][0]} units, "
                         f"{upac_latest[code[k]][1]/1e3:.2f} MW",
        "E_batt_Wh": round(2.0 * P_peak),
        "P_batt_W": round(0.5 * P_peak),
    })

# f_out, as for Lisbon: sum(f_out x residents) = jobs held by Sintra residents inside Sintra.
scale = resident_working_here / EMP_MUN
for p in parishes:
    p["f_out"] = round(scale * p["resident_employed"] / p["population"], 4)
byid = {p["id"]: p for p in parishes}

edges = sorted({tuple(sorted((a, b))) for a, ns in adj.items() for b in ns})

# ---- Power ------------------------------------------------------------------
SUBS = [  # E-REDES 60/10 kV primary substations; coords from OSM (ref = E-REDES code)
    ("Cacém", "1111S5221600", 38.75757, -9.28866, 80, 49.4, "Alto Mira"),
    ("Mem Martins", "1111S5395000", 38.80353, -9.33631, 80, 44.1, "Alto Mira"),
    ("Rio de Mouro", "1111S5850000", 38.77865, -9.32372, 40, 32.9, "Alto Mira"),
    ("Capa Rota", "1111S5127800", 38.76065, -9.36321, 40, 29.0, "Trajouce"),
    ("Queluz", "1111S5377000", 38.75573, -9.25631, 40, 25.4, "Alto Mira"),
    ("Janas", "1111S5749400", 38.82579, -9.40594, 40, 22.6, "Alto Mira"),
    ("Pero Pinheiro", "1111S5066400", 38.85094, -9.32635, 40, 18.2, "Alto Mira"),
    ("Sabugo", "1111S5200000", 38.83412, -9.30000, 20, 15.4, "Alto Mira"),
    ("São Marcos", "1111S5903100", 38.75109, -9.30303, 40, 12.7, "Trajouce"),
    ("Godigana", "1111S5905700", 38.86252, -9.37315, 20, 11.5, "Alto Mira"),
    ("Ranholas", "1111S5900300", 38.78421, -9.36086, 20, 9.7, "Trajouce"),
]
substations = []
for name, sc, lat, lon, mva, load_w, up in SUBS:
    pt = geo.to_m(Point(lon, lat))
    host = next(k for k, g in polys.items() if g.buffer(30).contains(pt))
    substations.append({
        "id": "se_" + geo.slug(name), "name": name, "host": host, "lat": lat, "lon": lon,
        "eredes_code": sc, "voltage": "60/10 kV", "installed_MVA": mva, "winter_load_MVA_2025": load_w,
        "fed_from_60kV": up,
        "provenance": "OFFICIAL: E-REDES open data capacidade-rececao-rnd / carga-na-subestacao (2025); "
                      "coordinates from OSM power=substation ref tag",
    })

# ---- Water ------------------------------------------------------------------
STORAGE_TOTAL = 145370.0  # m3, SMAS Sintra: 51 reservoirs in operation
DEPTH = 6.0
reservoirs = []
for rid, name, serves, zb in WATER_ZONES:
    q = sum(byid[s]["Q_daily_m3"] for s in serves)
    cap = STORAGE_TOTAL * q / sum(p["Q_daily_m3"] for p in parishes)
    lat = sum(byid[s]["lat"] * byid[s]["Q_daily_m3"] for s in serves) / q
    lon = sum(byid[s]["lon"] * byid[s]["Q_daily_m3"] for s in serves) / q
    reservoirs.append({
        "id": rid, "name": name, "pressure_zone": rid.replace("res_sintra_", ""),
        "lat": round(lat, 4), "lon": round(lon, 4), "z_base": zb, "h0": 4.0,
        "area": round(cap / DEPTH), "capacity_m3": round(cap), "serves": serves, "source": "src_epal_carenque",
        "provenance": "ESTIMATED: aggregate of SMAS Sintra reservoirs in the zone; floor level = served parishes' mean DEM "
                      "elevation plus 40-60 m; capacity = 145,370 m^3 (SMAS total, 51 reservoirs) x zone demand share, "
                      "6 m deep; location = demand-weighted centroid",
    })
water_sources = [{
    "id": "src_epal_carenque", "name": "EPAL Castelo do Bode system via Alto de Carenque reservoir",
    "lat": 38.775, "lon": -9.245, "h_source": 340.0,
    "provenance": "ESTIMATED head and location: EPAL delivery at Alto de Carenque (Amadora/Sintra boundary); SMAS bought "
                  f"{SMAS_EPAL_IN_2024:,.0f} m^3 from EPAL in 2024 (99.8% of supply; own abstraction 50,939 m^3)",
}]

# ---- Mobility ---------------------------------------------------------------
line_main = ["sintra_vila", "algueirao_mem_martins", "rio_de_mouro", "agualva_e_mira_sintra",
             "massama_e_monte_abraao", "queluz_e_belas"]
line_melecas = ["queluz_e_belas", "agualva_e_mira_sintra"]
st_by_parish = collections.defaultdict(list)
for s in stations:
    if s["sintra_parish"]:
        st_by_parish[s["sintra_parish"]].append(s["name"])
rail_lines = [
    {"name": "Sintra", "operator": "CP Lisboa (Linha de Sintra)", "parish_sequence": line_main,
     "stations": {p: st_by_parish[p] for p in line_main if p != "queluz_e_belas"} | {"queluz_e_belas": ["Queluz-Belas"]},
     "daily_ridership_est": None,
     "ridership_note": "not found: CP publishes only the Lisbon suburban total (136.3 M passengers in 2023)"},
    {"name": "Melecas", "operator": "CP Lisboa (Linha de Sintra, Meleças branch)", "parish_sequence": line_melecas,
     "stations": {"agualva_e_mira_sintra": ["Agualva-Cacém"], "queluz_e_belas": ["Mira Sintra-Meleças"]},
     "daily_ridership_est": None, "ridership_note": "not found"},
]

modelled = {"Amadora", "Oeiras", "Cascais"}
flows = {m: emp_flow(MUNI_CODE[m]) for m in ("Lisboa", "Amadora", "Oeiras", "Cascais", "Mafra", "Loures", "Odivelas")}
other_codes = [g for g in inter if g not in MUNI_CODE.values()]
other = {"out_employed": round(sum(od[g]["out_all"] for g in other_codes) * OUT_EMPLOYED_SHARE),
         "in_employed": round(sum(od[g]["in_all"] for g in other_codes) * IN_EMPLOYED_SHARE),
         "interactions_official": int(sum(od[g]["interactions"] for g in other_codes))}

boundary_links = []
by_muni = collections.defaultdict(list)
for b in blinks_geo:
    if b["municipality"] in modelled:
        by_muni[b["municipality"]].append(b)
for m in sorted(by_muni):
    ls = by_muni[m]
    wsum = sum(byid[b["sintra"]]["resident_employed"] for b in ls)
    for b in ls:
        share = byid[b["sintra"]]["resident_employed"] / wsum
        boundary_links.append({
            "from": b["sintra"], "to": b["parish"], "to_municipality": m, "kind": "adjacent", "mode": "road",
            "shared_border_m": b["shared_border_m"],
            "out_daily": round(flows[m]["out_employed"] * share), "in_daily": round(flows[m]["in_employed"] * share),
            "flow_source": f"ESTIMATED allocation of the Sintra<->{m} worker flow across its {len(ls)} border links by "
                           "Sintra-side resident employed",
        })
# Rail corridor through Amadora to Lisbon (Linha de Sintra) and the IC19 road corridor.
boundary_links += [
    {"from": "queluz_e_belas", "to": "mina_de_agua", "to_municipality": "Amadora", "kind": "corridor",
     "mode": "rail", "name": "Linha de Sintra (Queluz-Belas -> Amadora station)",
     "out_daily": 0, "in_daily": 0,
     "flow_source": "carries no Sintra<->Amadora flow of its own: that flow is on the adjacent links; this link is the "
                    "rail path used by the Lisbon corridor below"},
    {"from": "queluz_e_belas", "to": "benfica", "to_municipality": "Lisboa", "kind": "corridor", "mode": "rail+road",
     "name": "Linha de Sintra + IC19 via Amadora (Mina de Água, Venteira, Falagueira-Venda Nova, Águas Livres) into Benfica",
     "via": ["mina_de_agua", "venteira", "falagueira_venda_nova", "aguas_livres"],
     "out_daily": flows["Lisboa"]["out_employed"], "in_daily": flows["Lisboa"]["in_employed"],
     "flow_source": "ESTIMATED direction split of INE Censos 2021 Sintra-Lisboa interactions "
                    f"({flows['Lisboa']['interactions_official']:,}, workers+students), workers only; "
                    "Lisbon data already has gw_ic19_sintra (67,000 vehicles/day) entering Benfica"},
]

gateways = []
for m, parish in (("Mafra", "sao_joao_das_lampas_e_terrugem"), ("Loures", "almargem_do_bispo_pero_pinheiro_e_montelavar"),
                  ("Odivelas", "casal_de_cambra")):
    f = flows[m]
    gateways.append({"id": "gw_" + geo.slug(m), "name": m, "parish": parish,
                     "inflow_daily": float(f["in_employed"]), "outflow_daily": float(f["out_employed"]),
                     "vehicles_per_day": None,
                     "source": f"INE Censos 2021 interactions Sintra-{m} {f['interactions_official']:,} (workers+students); "
                               "direction split and worker share ESTIMATED"})
gateways.append({"id": "gw_other_municipalities", "name": "Other municipalities (Almada, Vila Franca de Xira, Seixal, ...)",
                 "parish": "queluz_e_belas", "inflow_daily": float(other["in_employed"]),
                 "outflow_daily": float(other["out_employed"]), "vehicles_per_day": None,
                 "source": f"INE Censos 2021 interactions with all other municipalities {other['interactions_official']:,}; "
                           "direction split and worker share ESTIMATED; attached to the IC19/A16 entry parish"})

KG_PER_CAP_YEAR = 491.0  # INE 0012765, urban waste collected per inhabitant, Sintra 2021

data = {
    "meta": {
        "description": "Per-parish parameters and network topology for the DyadCity Sintra model",
        "assembled_by": "scripts/assemble_sintra.py",
        "municipality": {"name": "Sintra", "ine_code": "1111", "area_km2": 319.22, "parishes": 11},
        "sources": {
            "parishes": "INE Censos 2021: population (0011609), private households (0012457), employed residents (0011640)",
            "boundaries": "OSM admin_level 8 relations (Overpass 2026-12-08); 2013 unions dissolved from pre-2013 parts",
            "adjacency": f"sintra_parish_adjacency.json (shared border > 25 m), {len(edges)} edges",
            "centroids": "sintra_parish_centroids.json (area-weighted OSM polygon centroids, EPSG:3763)",
            "elevation": "sintra_parish_elevation.json (Copernicus GLO-90 via Open-Meteo, 300 m grid)",
            "electricity": "E-REDES open data 3-consumos-faturados-por-municipio-ultimos-10-anos (2023, per parish) scaled to "
                           f"DGEG 2023 (provisional) Sintra {DGEG_TOTAL/1e6:.1f} GWh, traction {DGEG_2023['tracao']/1e6:.2f} GWh excluded",
            "rooftop_pv": f"E-REDES 8-total-upac-mensal, Dec 2023: {PV_TOTAL_W/1e6:.2f} MW in {sum(v[0] for v in upac.values())} units",
            "water": "SMAS Sintra Relatório e Contas 2024 (billed 22.30 Mm3, EPAL purchase 27.15 Mm3, 51 reservoirs 145,370 m3)",
            "jobs": "INE 0011668 polarisation index 0.60 (Sintra 2021) x employed residents; OSM workplace index (sintra_workplace_index.json)",
            "commuters": "INE 0011675 commuting interactions by municipality pair, 0011654/0011655 entry/exit rates (Censos 2021)",
            "rail": "OSM route relations 1903811 / 8163120 (CP Linha de Sintra) -> sintra_rail_stations.json",
            "substations": "E-REDES capacidade-rececao-rnd and carga-na-subestacao (2025); OSM coordinates",
            "waste": "INE 0012765: 491 kg/inhabitant collected in Sintra, 2021; Tratolixo facilities",
        },
        "assumptions": {
            "hvac_share": "0.15 of parish E_annual is space heating/cooling, as for Lisbon (not Sintra-specific)",
            "f_out": "per-parish resident employed / population, scaled so sum(f_out x residents) = jobs held inside Sintra by "
                     "Sintra residents (jobs - worker in-commuters)",
            "battery": "community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp",
            "commuting_direction": "INE gives only two-way interactions per municipality pair. Direction is split with a "
                                   "gravity ratio (Sintra exit rate x partner entry rate) / (partner exit rate x Sintra entry "
                                   "rate), with one factor fitted so the totals match Sintra's official entry/exit rates",
            "commuting_workers": f"in-commuters assumed {IN_EMPLOYED_SHARE:.0%} workers; out-commuter worker share "
                                 f"{OUT_EMPLOYED_SHARE:.3f} follows from jobs and employed residents",
            "water_zones": "4 aggregated pressure zones; reservoir heights and EPAL head are estimates",
        },
        "provenance": {
            "population": "official", "households": "official", "area_km2": "derived (OSM, EPSG:3763; sums to 319.22 km2)",
            "lat_lon": "derived", "z": "derived", "resident_employed": "official",
            "E_annual_MWh": "official per parish (E-REDES) scaled to official municipal total (DGEG)",
            "P_peak_Wp": "official (E-REDES UPAC, Dec 2023)", "E_batt_Wh": "assumption", "P_batt_W": "assumption",
            "Q_daily_m3": "estimated split of official municipal billed volume",
            "jobs": "estimated (+-30%), total from official index", "f_out": "derived",
            "zone": "descriptive grouping, not an official CMS unit",
            "pressure_zone": "estimated", "reservoir": "estimated",
            "power.substations": "official (names, codes, MVA, load), coordinates from OSM",
            "water.reservoirs": "estimated", "water.sources": "estimated head",
            "mobility flows": "official totals (interactions), estimated direction and worker share",
            "waste": "official per-capita rate; plant capacity from Tratolixo press",
        },
    },
    "city": {
        "population": POP_MUN,
        "households": HH_MUN,
        "hvac_share": 0.15,
        "kg_per_capita_day": KG_PER_CAP_YEAR / 365,
        "pv_total_Wp": round(PV_TOTAL_W),
        "jobs_total": float(J_TOTAL),
        "employed_residents": float(EMP_MUN),
        "E_total_MWh_dgeg_2023": round(DGEG_TOTAL / 1e3),
        "E_traction_MWh_dgeg_2023": round(DGEG_2023["tracao"] / 1e3),
        "electricity_by_sector_kWh_dgeg_2023": DGEG_2023,
    },
    "parishes": parishes,
    "edges": [list(e) for e in edges],
    "power": {
        "V_nom": 10e3,
        "substations": substations,
        "substation_feeder": {"length": 500.0, "n_parallel": 40.0},
        "edge_feeder": {"detour": 1.3, "n_parallel": 6.0},
        "upstream_60kV_supply_points": [
            {"name": "Alto Mira", "municipality": "Amadora", "note": "REN/E-REDES 60 kV injection, outside Sintra"},
            {"name": "Trajouce", "municipality": "Cascais", "note": "REN/E-REDES 60 kV injection, outside Sintra"},
        ],
    },
    "water": {
        "operator": "SMAS de Sintra",
        "sources": water_sources,
        "reservoirs": reservoirs,
        "trunk_R_per_km": 10.0,
        "edge_R_per_km": 1000.0,
        "detour": 1.3,
        "billed_m3_per_year_2024": SMAS_BILLED_2024,
        "system_input_m3_per_year_2024": SMAS_EPAL_IN_2024 + 50939.0,
        "non_revenue_water_2024": 0.18,
    },
    "mobility": {
        "in_commuters": round(in_employed),
        "out_commuting_total": round(resident_working_here),
        "out_commuters_external": round(out_employed),
        "road_k": 150.0,
        "metro_k": 300.0,
        "metro_lines": rail_lines,
        "gateways": gateways,
        "commuting_od": {m: flows[m] for m in flows} | {"other": other},
        "commuting_rates_2021": {"exit_pct_of_residents": OUT_RATE, "entry_pct_of_residents": IN_RATE},
    },
    "boundary_links": boundary_links,
    "waste": {
        "plant": {"id": "tratolixo_trajouce", "name": "Tratolixo Ecoparque de Trajouce (Cascais), MBT",
                  "capacity_kg_s": round(300000e3 / (365 * 86400), 2),
                  "provenance": "Trajouce mechanical treatment unit 300 kt/yr (2024 expansion), shared by Cascais, Mafra, "
                                "Oeiras and Sintra; anaerobic digestion at Ecoparque da Abrunheira (Mafra), 120 kt/yr"},
        "route_k_per_resident": 4.4e-4,
        "tonnes_2021_est": round(KG_PER_CAP_YEAR * POP_MUN / 1e3),
    },
    "climate": {
        "note": "Sintra is cooler in summer and foggier than Lisbon; IPMA publishes no normals for Sintra/Granja do Marquês",
        "ipma_normals_1981_2010": {
            "cabo_da_roca": {"elev_m": 141, "T_annual": 15.6, "T_jan": 12.0, "T_jul": 18.5, "precip_mm": 538.1},
            "lisboa_geofisico": {"elev_m": 77, "T_annual": 17.4, "T_jan": 11.5, "T_jul": 23.1, "precip_mm": 765.8},
            "caveat": "Cabo da Roca is an exposed headland, not representative of inland Sintra or the Serra",
        },
        "pvgis_v5_3": {
            "database": "PVGIS-SARAH3 2005-2023, 1 kWp, 30 deg tilt, south, 14% loss",
            "E_y_kWh_per_kWp": {"cacem": 1590.8, "sintra_vila": 1613.5, "lisboa": 1576.5},
            "H_i_y_kWh_m2": {"cacem": 2015.6, "sintra_vila": 2027.0, "lisboa": 2004.5},
            "caveat": "satellite irradiance does not resolve the Serra de Sintra fog belt; treat as Lisbon-equivalent",
        },
    },
}

# ---- Water pre-solve check (mirrors scripts/generate_lisbon.jl water_presolve) ----
import numpy as np
pidx = {p["id"]: i for i, p in enumerate(parishes)}
def presolve(factor):
    n = len(parishes); Am = np.zeros((n, n)); b = np.zeros(n)
    res_head = {r["id"]: r["z_base"] + r["h0"] for r in reservoirs}
    for p in parishes:
        b[pidx[p["id"]]] -= factor * p["Q_daily_m3"] / 86400
    for a, c in edges:
        R = 1000.0 * 1.3 * hav(byid[a]["lat"], byid[a]["lon"], byid[c]["lat"], byid[c]["lon"]) / 1000
        i, j = pidx[a], pidx[c]
        Am[i, i] += 1 / R; Am[j, j] += 1 / R; Am[i, j] -= 1 / R; Am[j, i] -= 1 / R
    trunks = []
    for r in reservoirs:
        for s in r["serves"]:
            R = max(10.0 * 1.3 * hav(r["lat"], r["lon"], byid[s]["lat"], byid[s]["lon"]) / 1000, 2.0)
            trunks.append((r["id"], s, R)); Am[pidx[s], pidx[s]] += 1 / R; b[pidx[s]] += res_head[r["id"]] / R
    h = np.linalg.solve(Am, b)
    out = collections.defaultdict(float)
    for r, s, R in trunks:
        out[r] += (res_head[r] - h[pidx[s]]) / R
    return h, out, res_head
h, outflow, res_head = presolve(1.0)
hp, _, _ = presolve(1.65)
for r in reservoirs:
    assert outflow[r["id"]] > 0 and water_sources[0]["h_source"] > res_head[r["id"]], r["id"]
pmin = min((h[pidx[p["id"]]] - p["z"], p["id"]) for p in parishes)
ppk = min((hp[pidx[p["id"]]] - p["z"], p["id"]) for p in parishes)
assert pmin[0] > 0 and ppk[0] > 0, (pmin, ppk)

os.makedirs(os.path.join(REPO, "data"), exist_ok=True)
with open(os.path.join(REPO, "data", "sintra.json"), "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=False)
    f.write("\n")

print(f"population {POP_MUN} households {HH_MUN} employed {EMP_MUN} jobs {J_TOTAL}")
print(f"E sum {sum(p['E_annual_MWh'] for p in parishes):,} MWh (DGEG ex traction {DGEG_EX_TRACTION/1e3:,.0f}), scale {e_scale:.4f}")
print(f"PV {PV_TOTAL_W/1e6:.2f} MW, Q {sum(p['Q_daily_m3'] for p in parishes):,} m3/d")
print(f"water: min pressure head {pmin[0]:.1f} m at {pmin[1]}; peak {ppk[0]:.1f} m at {ppk[1]}")
for r in reservoirs:
    print("  ", r["id"], round(outflow[r["id"]], 4), "m3/s")
print(f"commuting: out_all {out_tgt:,.0f} (exit-rate {out_all:,.0f}), in_all {I_SUM-out_tgt:,.0f}; k={K_FIT:.3f}; "
      f"worker out share {OUT_EMPLOYED_SHARE:.3f}")
for m, f in flows.items():
    print("  ", m, f)
print("  other", other)
for p in parishes:
    print(f"  {p['id']:46s} pop {p['population']:6d} hh {p['households']:6d} E {p['E_annual_MWh']:7d} "
          f"PV {p['P_peak_Wp']/1e3:7.0f} kW jobs {p['jobs']:7.0f} f_out {p['f_out']} z {p['z']}")
