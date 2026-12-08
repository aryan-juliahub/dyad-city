"""Assemble data/cascais.json from the raw downloads in assets/raw/cascais/.

Run `python3 -I scripts/maps/build_cascais.py --elevation` first: it writes the
geodata this script reads (assets/cascais_*.json). The raw downloads and their
URLs are listed in data/README_cascais.md. Same schema as data/lisbon.json, plus
`boundary_links`, `climate`, `power.transmission`, `water.local_sources` and a
per-parish `provenance` map.
"""
import json, math, os, re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(REPO, "assets")
RAW = os.path.join(A, "raw", "cascais")
OUT = os.path.join(REPO, "data", "cascais.json")


def load(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return json.load(f)


def ine_rows(path):
    d = load(path)[0]
    return [r for rows in d["Dados"].values() for r in rows]


# INE geocodes (2013 parishes, NUTS 2013) -> model ids
PARISH = {
    "110501": ("alcabideche", "Alcabideche"),
    "110506": ("sao_domingos_de_rana", "São Domingos de Rana"),
    "110507": ("carcavelos_e_parede", "Carcavelos e Parede"),
    "110508": ("cascais_e_estoril", "Cascais e Estoril"),
}
IDS = sorted(v[0] for v in PARISH.values())
CODE = {v[0]: k for k, v in PARISH.items()}

# ---------------------------------------------------------------- census 2021
pop = {PARISH[r["geocod"]][0]: int(r["valor"]) for r in ine_rows(os.path.join(RAW, "ine_0011609_population.json"))
       if r["geocod"] in PARISH}
hh = {PARISH[r["geocod"]][0]: int(r["valor"]) for r in ine_rows(os.path.join(RAW, "ine_0011766_households.json"))
      if r["geocod"] in PARISH}
POP_TOTAL, HH_TOTAL = 214124, 86484
assert sum(pop.values()) == POP_TOTAL and sum(hh.values()) == HH_TOTAL

# Workplace of employed residents (Censos 2021, 0011702): dim_4 1 = employed,
# 2 = student; dim_5 = 1 at home, 2 same parish, 3 other parish of Cascais,
# 4 other municipality, 5 abroad, 6 no fixed place, or a municipality code.
work = {}
for g in ["1105"] + list(PARISH):
    rows = ine_rows(os.path.join(RAW, f"ine_0011702_{g}.json"))
    work[g] = {c: {r["dim_5"]: int(r["valor"] or 0) for r in rows if r["dim_4"] == c} for c in ("1", "2", "T")}

# Main mode by destination (Censos 2021, 0011704; residents living there most of the year).
mode = {}
for g in ["1105"] + list(PARISH):
    rows = ine_rows(os.path.join(RAW, f"ine_0011704_mode_{g}.json"))
    m = {}
    for r in rows:
        m.setdefault((r["dim_4"], r["dim_6"]), {})[r["dim_5"]] = int(r["valor"] or 0)
    mode[g] = m

MUNI = {"Lisboa": "41106", "Oeiras": "41110", "Sintra": "41111", "Amadora": "41115"}
SOUTH_BANK = {"41502": "Alcochete", "41503": "Almada", "41504": "Barreiro", "41506": "Moita", "41507": "Montijo",
              "41508": "Palmela", "41510": "Seixal", "41511": "Sesimbra", "41512": "Setúbal"}
NORTH_AML = {"41107": "Loures", "41109": "Mafra", "41114": "Vila Franca de Xira", "41116": "Odivelas",
             "41113": "Torres Vedras"}

# In-commuters to Cascais by municipality of residence (0011702, Dim5 = Cascais).
inflow = {}
for fn in sorted(os.listdir(os.path.join(RAW, "inflow"))):
    rows = ine_rows(os.path.join(RAW, "inflow", fn))
    inflow[rows[0]["geodsg"]] = {r["dim_4_t"]: int(r["valor"]) for r in rows}
in_emp_aml = sum(v["Empregada"] for v in inflow.values())
in_all_aml = sum(v["Total"] for v in inflow.values())
# Total entering = 13.55 % of residents (INE 0011654, employed + students).
in_all_total = round(0.1355 * POP_TOTAL)
in_emp_rest = round((in_all_total - in_all_aml) * in_emp_aml / in_all_aml)
in_commuters = in_emp_aml + in_emp_rest

# ---------------------------------------------------------------- jobs
# Jobs in Cascais = residents working in Cascais (incl. at home / no fixed place)
# + employed in-commuters. Per parish: jobs held by residents of the same parish
# (official) + inter-parish flows and in-commuters spread by the OSM workplace index.
wi = load(RAW, "osm_workplace_index.json")
share = {k: wi[k]["share"] for k in IDS}
jobs = {}
for pid in IDS:
    w = work[CODE[pid]]["1"]
    jobs[pid] = w["1"] + w["2"] + w["6"]
for src in IDS:
    flow = work[CODE[src]]["1"]["3"]
    others = {k: share[k] for k in IDS if k != src}
    s = sum(others.values())
    for k, v in others.items():
        jobs[k] += flow * v / s
for k in IDS:
    jobs[k] += in_commuters * share[k]
jobs = {k: float(round(v, -1)) for k, v in jobs.items()}
J = sum(jobs.values())
emp = {pid: work[CODE[pid]]["1"]["T"] for pid in IDS}
res_work_in_cascais = work["1105"]["1"]["T"] - work["1105"]["1"]["4"] - work["1105"]["1"]["5"]
out_total = J - in_commuters
scale = out_total / sum(emp.values())

# ---------------------------------------------------------------- electricity
# DGEG consumption by municipality and CAE (latest year, provisional). Domestic
# (CAE 98) split by households, everything else by population, as for Lisbon;
# land transport (CAE 49, includes rail traction) stays at municipal level.
EYEAR = 2025
dg = load(RAW, "dgeg", f"cascais_{EYEAR}.json")["rows"]
cae = lambda r: int(r["CAE"].split(" ")[0])
E_dom = sum(float(r["Consumo"] or 0) for r in dg if cae(r) == 98) / 1e3          # MWh
E_trac = sum(float(r["Consumo"] or 0) for r in dg if cae(r) == 49) / 1e3
E_all = sum(float(r["Consumo"] or 0) for r in dg) / 1e3
E_other = E_all - E_dom - E_trac
autoc = sum(float(r["Consumo"] or 0) for r in dg if r["Tensão"] == "Autoconsumo") / 1e3
autoc_37 = sum(float(r["Consumo"] or 0) for r in dg if r["Tensão"] == "Autoconsumo" and cae(r) == 37) / 1e3
E_by_year = {}
for y in (2023, 2024, 2025):
    rows = load(RAW, "dgeg", f"cascais_{y}.json")["rows"]
    E_by_year[str(y)] = round(sum(float(r["Consumo"] or 0) for r in rows) / 1e3)

# Rooftop PV: DGEG self-consumption minus CAE 37 (wastewater, biogas at the
# ETAR da Guia), at Lisbon's ratio of ~1 MWp per GWh/yr self-consumed.
pv_total_Wp = round((autoc - autoc_37) / 1e3, 1) * 1e6

# ---------------------------------------------------------------- water
# Agua consumida por habitante 2017 [m3/(hab.ano)], Matriz da Agua de Cascais
# (2019), Quadro 10 (AdC billed volumes / INE population), x Censos 2021 population.
Q_PER_CAP_2017 = {"alcabideche": 68, "cascais_e_estoril": 115, "sao_domingos_de_rana": 57, "carcavelos_e_parede": 71}

# ---------------------------------------------------------------- geodata
cen = load(A, "cascais_parish_centroids.json")
elev = load(A, "cascais_parish_elevation.json")
adj = load(A, "cascais_parish_adjacency.json")
cross = load(A, "cascais_boundary_adjacency.json")


def pressure_zone(z):   # Lisbon's EPAL bands, kept for comparability
    return "baixa" if z < 30 else "media" if z < 60 else "alta" if z < 95 else "superior"


RES_OF = {"alcabideche": "res_alcoitao", "cascais_e_estoril": "res_alcoitao",
          "sao_domingos_de_rana": "res_cardosas", "carcavelos_e_parede": "res_cardosas"}

parishes = []
for pid in IDS:
    c = cen[pid]
    P_peak = pv_total_Wp * hh[pid] / HH_TOTAL
    E = round(E_dom * hh[pid] / HH_TOTAL + E_other * pop[pid] / POP_TOTAL)
    Q = round(pop[pid] * Q_PER_CAP_2017[pid] / 365)
    w = work[CODE[pid]]["1"]
    parishes.append({
        "id": pid, "name": c["name"], "zone": "Cascais", "municipality": "Cascais", "ine_code": CODE[pid],
        "lat": c["centroid"][0], "lon": c["centroid"][1], "area_km2": c["area_km2"],
        "population": pop[pid], "households": hh[pid],
        "E_annual_MWh": E, "Q_daily_m3": Q,
        "z": elev[pid]["z_mean"],
        "z_source": f"cascais_parish_elevation.json: mean of Copernicus GLO-90 DEM samples (Open-Meteo), {elev[pid]['n_samples']} points on a 400 m grid",
        "pressure_zone": pressure_zone(elev[pid]["z_mean"]), "reservoir": RES_OF[pid],
        "jobs": jobs[pid],
        "jobs_source": "estimated +-25%: INE Censos 2021 residents working in own parish/at home/no fixed place (0011702) + inter-parish flows and in-commuters spread by an OSM workplace index",
        "resident_employed": float(emp[pid]),
        "f_out": round(scale * emp[pid] / pop[pid], 4),
        "employed_out_of_municipality": w["4"], "employed_abroad": w["5"],
        "P_peak_Wp": round(P_peak), "E_batt_Wh": round(2.0 * P_peak), "P_batt_W": round(0.5 * P_peak),
        "provenance": {
            "population": "official: INE Censos 2021, indicator 0011609",
            "households": "official: INE Censos 2021 private households, indicator 0011766",
            "area_km2": "derived: OSM boundary (DGT CAOP import), EPSG:3763 area",
            "lat": "derived: OSM polygon centroid", "lon": "derived: OSM polygon centroid",
            "z": "derived: Copernicus GLO-90 via Open-Meteo, unweighted mean (includes uninhabited uplands)",
            "E_annual_MWh": f"estimated: DGEG {EYEAR} (provisional) municipal consumption excl. CAE 49; CAE 98 by households, rest by population",
            "Q_daily_m3": "estimated: AdC/INE 2017 consumption per resident (Matriz da Agua 2019, Quadro 10) x Censos 2021 population",
            "jobs": "estimated +-25% (see jobs_source)",
            "resident_employed": "official: INE Censos 2021, indicator 0011702 (employed, total)",
            "employed_out_of_municipality": "official: INE Censos 2021, indicator 0011702",
            "f_out": "derived: Lisbon formula, sum(f_out x residents) = jobs - in-commuters",
            "P_peak_Wp": "estimated: municipal PV estimate split by households",
            "pressure_zone": "derived: Lisbon EPAL bands applied to z",
            "reservoir": "estimated: nearest of the two modelled AdC reservoir sites",
        },
    })
byid = {p["id"]: p for p in parishes}

edges = sorted({tuple(sorted((a, b))) for a, ns in adj.items() for b in ns})

# ---------------------------------------------------------------- commuting
# Outbound employed commuters by destination (official, 0011702) and their main
# mode (shares from 0011704). Rail riders use the Linha de Cascais; everyone
# else is routed over the road links.
def split(pid, dest):
    n = work[CODE[pid]]["1"][MUNI[dest]]
    m = mode[CODE[pid]].get(("1", MUNI[dest]), {})
    tot = m.get("T", 0)
    rail = round(n * m.get("07", 0) / tot) if tot else 0
    return rail, n - rail


out = {pid: {d: split(pid, d) for d in MUNI} for pid in IDS}
tot_out = {d: sum(sum(out[p][d]) for p in IDS) for d in MUNI}
rail_out = {d: sum(out[p][d][0] for p in IDS) for d in MUNI}
road_out = {pid: {d: out[pid][d][1] for d in MUNI} for pid in IDS}
inbound = {"Lisboa": inflow["Lisboa"]["Empregada"], "Oeiras": inflow["Oeiras"]["Empregada"],
           "Sintra": inflow["Sintra"]["Empregada"], "Amadora": inflow["Amadora"]["Empregada"]}
# Inbound mode/route split is not published: mirror the outbound split per municipality.
rail_in = {d: round(inbound[d] * rail_out[d] / tot_out[d]) for d in MUNI}

OE = "oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias"


def flows(outb, inb, basis):
    return {"outbound": {k: int(v) for k, v in outb.items() if v}, "inbound": {k: int(v) for k, v in inb.items() if v},
            "basis": basis}


# Road routing rules (estimated): Carcavelos e Parede -> Oeiras over its own border
# (EN6 Marginal / local roads); other parishes -> Oeiras, Lisboa, Amadora via the A5
# from Sao Domingos de Rana into Porto Salvo; Alcabideche and Cascais e Estoril ->
# Sintra over the Alcabideche-Sintra border (A16/IC30, EN9); Sao Domingos de Rana and
# Carcavelos e Parede -> Sintra over the Rio de Mouro border.
rd = lambda pids, d: sum(road_out[p][d] for p in pids)
road_oe_cp = rd(["carcavelos_e_parede"], "Oeiras")
road_oe_a5 = rd(["alcabideche", "cascais_e_estoril", "sao_domingos_de_rana"], "Oeiras")
road_lx = rd(IDS, "Lisboa")
road_am = rd(IDS, "Amadora")
road_si_alc = rd(["alcabideche", "cascais_e_estoril"], "Sintra")
road_si_rm = rd(["sao_domingos_de_rana", "carcavelos_e_parede"], "Sintra")
road_in = {d: inbound[d] - rail_in[d] for d in MUNI}
f_oe_cp = road_oe_cp / (road_oe_cp + road_oe_a5)
f_si_alc = road_si_alc / (road_si_alc + road_si_rm)
BASIS = "employed persons per working day, one way (INE Censos 2021); outbound = Cascais residents by destination municipality, inbound = residents of that municipality working in Cascais"

shared = {(a, c["to"]): c for a, cs in cross.items() for c in cs}


def adjacent(a, b, muni, extra=None):
    c = shared[(a, b)]
    d = {"from": a, "to": b, "to_municipality": muni, "kind": "adjacent", "shared_border_m": c["shared_border_m"],
         "source": "shared OSM boundary (DGT CAOP), border > 25 m"}
    d.update(extra or {})
    return d


boundary_links = [
    adjacent("alcabideche", "sintra", "Sintra", {
        "roads": ["A16/IC30", "EN9", "EN9-1"],
        "commuters_daily": flows({"Sintra": round(road_si_alc)}, {"Sintra": round(road_in["Sintra"] * f_si_alc)}, BASIS),
        "flow_source": "outbound official by origin parish, road share from 0011704; route assignment and inbound split estimated"}),
    adjacent("alcabideche", "colares", "Sintra", {"roads": ["EN247 (coast road, Malveira da Serra)"]}),
    adjacent("sao_domingos_de_rana", "rio_de_mouro", "Sintra", {
        "roads": ["EN249-4 / local roads (Abóboda - Rio de Mouro)"],
        "commuters_daily": flows({"Sintra": round(road_si_rm)}, {"Sintra": round(road_in["Sintra"] * (1 - f_si_alc))}, BASIS),
        "flow_source": "outbound official by origin parish, road share from 0011704; route assignment and inbound split estimated"}),
    adjacent("sao_domingos_de_rana", "sintra", "Sintra"),
    adjacent("sao_domingos_de_rana", "porto_salvo", "Oeiras"),
    adjacent("sao_domingos_de_rana", OE, "Oeiras"),
    adjacent("carcavelos_e_parede", OE, "Oeiras", {
        "roads": ["EN6 Marginal", "local roads"],
        "commuters_daily": flows({"Oeiras": round(road_oe_cp)}, {"Oeiras": round(road_in["Oeiras"] * f_oe_cp)}, BASIS),
        "flow_source": "outbound official (Carcavelos e Parede residents to Oeiras, non-rail); inbound split estimated"}),
    {
        "from": "carcavelos_e_parede", "to": OE, "to_municipality": "Oeiras", "kind": "corridor", "mode": "rail",
        "name": "Linha de Cascais (CP urban rail)",
        "stations_in_cascais": {k: v["parish"] for k, v in load(A, "cascais_rail_stations.json").items()},
        "via": [OE, "alges_linda_a_velha_e_cruz_quebrada_dafundo", "belem", "alcantara", "estrela", "misericordia"],
        "terminus": {"municipality": "Lisboa", "parish": "misericordia", "station": "Cais do Sodré"},
        "commuters_daily": flows({"Oeiras": rail_out["Oeiras"], "Lisboa": rail_out["Lisboa"], "Sintra": rail_out["Sintra"],
                                  "Amadora": rail_out["Amadora"]},
                                 {d: rail_in[d] for d in MUNI}, BASIS),
        "commuters_incl_students_daily": {"outbound": {"Oeiras": mode["1105"][("T", MUNI["Oeiras"])]["07"],
                                                        "Lisboa": mode["1105"][("T", MUNI["Lisboa"])]["07"]},
                                          "basis": "employed + students whose main mode is train (0011704)"},
        "flow_source": "outbound official (train as main mode, 0011704 shares x 0011702 counts); inbound estimated by mirroring the outbound rail share",
        "route_source": "OSM railway geometry (Linha de Cascais), parishes crossed",
    },
    {
        "from": "sao_domingos_de_rana", "to": "porto_salvo", "to_municipality": "Oeiras", "kind": "corridor", "mode": "road",
        "name": "A5 Autoestrada da Costa do Estoril",
        "via": ["porto_salvo", OE, "barcarena", "carnaxide_e_queijas", "alges_linda_a_velha_e_cruz_quebrada_dafundo",
                "benfica", "campolide"],
        "terminus": {"municipality": "Lisboa", "parish": "campolide", "note": "Viaduto Duarte Pacheco; Lisbon's gw_a5_cascais"},
        "commuters_daily": flows({"Oeiras": round(road_oe_a5), "Lisboa": round(road_lx), "Amadora": round(road_am)},
                                 {"Oeiras": round(road_in["Oeiras"] * (1 - f_oe_cp)), "Lisboa": road_in["Lisboa"],
                                  "Amadora": road_in["Amadora"]}, BASIS),
        "flow_source": "outbound official by destination, non-rail share from 0011704; all non-rail Lisbon trips assigned to the A5 (EN6 Marginal share not separated); inbound split estimated",
        "route_source": "OSM A5 geometry: enters Oeiras in Porto Salvo; Cascais section not tagged in the query",
    },
]

# Gateways: municipalities that stay unmodelled (Lisboa, Oeiras, Sintra, Amadora are modelled).
out_emp = work["1105"]["1"]
def gw_out(codes):
    return sum(out_emp.get(c, 0) for c in codes)
modelled = set(MUNI.values())
all_muni = {c for c in out_emp if len(c) == 5 and c.isdigit()}
rest_codes = all_muni - modelled - set(SOUTH_BANK) - set(NORTH_AML) - {"41105"}
in_named = lambda names: sum(inflow[n]["Empregada"] for n in names if n in inflow)
gateways = [
    {"id": "gw_south_bank", "name": "Península de Setúbal (via A5 / Lisboa / Ponte 25 de Abril)", "parish": "sao_domingos_de_rana",
     "municipalities": sorted(SOUTH_BANK.values()),
     "inflow_daily": float(in_named(SOUTH_BANK.values())), "outflow_daily": float(gw_out(SOUTH_BANK)),
     "source": "official: INE Censos 2021, 0011702 employed by municipality of residence / workplace"},
    {"id": "gw_north_aml", "name": "Loures, Odivelas, Mafra, VFX, Torres Vedras (via A16/IC30 and A9 CREL)", "parish": "alcabideche",
     "municipalities": sorted(NORTH_AML.values()),
     "inflow_daily": float(in_named(NORTH_AML.values())), "outflow_daily": float(gw_out(NORTH_AML)),
     "source": "official: INE Censos 2021, 0011702 employed by municipality of residence / workplace"},
    {"id": "gw_rest_of_country", "name": "Rest of Portugal (via A5 / A16)", "parish": "sao_domingos_de_rana",
     "inflow_daily": float(in_emp_rest), "outflow_daily": float(gw_out(rest_codes)),
     "source": "outflow official (0011702, all other municipalities); inflow ESTIMATED = (13.55 % x residents - AML in-commuters) x AML employed share"},
]

# ---------------------------------------------------------------- power
substations = [
    {"id": "se_estoril", "name": "Estoril (E-REDES 60/10 kV)", "host": "cascais_e_estoril", "lat": 38.70469, "lon": -9.3958, "osm": "way/143055973"},
    {"id": "se_birre", "name": "Birre (E-REDES 60/10 kV)", "host": "cascais_e_estoril", "lat": 38.72314, "lon": -9.44293, "osm": "way/1050152327"},
    {"id": "se_cascais", "name": "Cascais (E-REDES 60/10 kV)", "host": "alcabideche", "lat": 38.71332, "lon": -9.41155, "osm": "way/1202861574"},
    {"id": "se_alcoitao", "name": "Alcoitão (E-REDES 60/10 kV)", "host": "alcabideche", "lat": 38.73587, "lon": -9.39562, "osm": "way/1050152335"},
    {"id": "se_aboboda", "name": "Abóboda (E-REDES 60/10 kV)", "host": "sao_domingos_de_rana", "lat": 38.73209, "lon": -9.32486, "osm": "way/996676637"},
    {"id": "se_parede", "name": "Parede (E-REDES 60/10 kV)", "host": "carcavelos_e_parede", "lat": 38.68724, "lon": -9.3465, "osm": "way/1227896406"},
]

# ---------------------------------------------------------------- water
Qp = {p["id"]: p["Q_daily_m3"] for p in parishes}
Qtot = sum(Qp.values())
STORAGE_DAYS = 433875.0 / 153367.0     # Lisbon: EPAL storage / modelled demand
res_meta = [
    ("res_alcoitao", "Alcoitão covered reservoirs (AdC)", 38.7357, -9.4003, 165.0,
     "site: OSM man_made=reservoir_covered (ways 1125275456/7), DEM ground 150 m; z_base ESTIMATED 165 m (ground + 15 m standing in for AdC pumping, 24 pumping stations)"),
    ("res_cardosas", "Cardosas water works (AdC; EPAL emergency inlet from Vila Fria)", 38.7387, -9.3326, 128.0,
     "site: OSM water_works + storage tanks at Cardosas (Matriz da Agua 2019 names the Cardosas reservoir); z_base = DEM ground 128 m"),
]
reservoirs = []
for rid, name, lat, lon, zb, site in res_meta:
    serves = [p for p in IDS if RES_OF[p] == rid]
    cap = STORAGE_DAYS * sum(Qp[s] for s in serves)
    reservoirs.append({"id": rid, "name": name, "pressure_zone": pressure_zone(max(byid[s]["z"] for s in serves)),
                       "lat": lat, "lon": lon, "z_base": zb, "h0": 4.0, "area": round(cap / 6.0), "capacity_m3": round(cap),
                       "serves": serves, "source": "src_epal",
                       "provenance": f"{site}; capacity ESTIMATED = served demand x {STORAGE_DAYS:.2f} days (Lisbon storage ratio), 6 m deep; AdC operates 21 reservoirs, volumes not published"})
water_sources = [{
    "id": "src_epal", "name": "EPAL bulk supply (Vila Fria reservoir, Porto Salvo; inlet at Bairro da Mina, São Domingos de Rana)",
    "lat": 38.7250, "lon": -9.3120, "h_source": 200.0,
    "provenance": "ESTIMATED head (as Lisbon's pumped source); location approximate at the eastern boundary. EPAL supplied 82-91 % of system input 2013-2017 (Matriz da Agua 2019)"}]

# ---------------------------------------------------------------- water pre-solve check (mirrors generate_lisbon.jl)
def hav(a, b):
    R = 6.371e6
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    return 2 * R * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def presolve(factor):
    n = len(IDS); idx = {p: i for i, p in enumerate(IDS)}
    Am = [[0.0] * n for _ in range(n)]; b = [0.0] * n
    for p in parishes:
        b[idx[p["id"]]] -= factor * p["Q_daily_m3"] / 86400
    for a, c in edges:
        R = 1000.0 * 1.3 * hav((byid[a]["lat"], byid[a]["lon"]), (byid[c]["lat"], byid[c]["lon"])) / 1000
        i, j = idx[a], idx[c]; g = 1 / R
        Am[i][i] += g; Am[j][j] += g; Am[i][j] -= g; Am[j][i] -= g
    for r in reservoirs:
        for s in r["serves"]:
            R = max(10.0 * 1.3 * hav((r["lat"], r["lon"]), (byid[s]["lat"], byid[s]["lon"])) / 1000, 2.0)
            Am[idx[s]][idx[s]] += 1 / R; b[idx[s]] += (r["z_base"] + r["h0"]) / R
    M = [row[:] + [b[i]] for i, row in enumerate(Am)]
    for i in range(n):
        piv = max(range(i, n), key=lambda k: abs(M[k][i])); M[i], M[piv] = M[piv], M[i]
        for k in range(n):
            if k != i:
                f = M[k][i] / M[i][i]
                M[k] = [x - f * y for x, y in zip(M[k], M[i])]
    h = [M[i][n] / M[i][i] for i in range(n)]
    return {p: round(h[idx[p]] - byid[p]["z"], 1) for p in IDS}

# ---------------------------------------------------------------- climate
mr = load(RAW, "climate", "pvgis_mrcalc_cascais.json")["outputs"]["monthly"]
pv = load(RAW, "climate", "pvgis_pvcalc_cascais.json")["outputs"]["totals"]["fixed"]
T = [sum(r["T2m"] for r in mr if r["month"] == m) / sum(1 for r in mr if r["month"] == m) for m in range(1, 13)]
H = [sum(r["H(h)_m"] for r in mr if r["month"] == m) / sum(1 for r in mr if r["month"] == m) for m in range(1, 13)]
mid = [15 + 30.42 * k for k in range(12)]
Tm = sum(T) / 12
a1 = 2 / 12 * sum(t * math.cos(2 * math.pi * d / 365) for t, d in zip(T, mid))
b1 = 2 / 12 * sum(t * math.sin(2 * math.pi * d / 365) for t, d in zip(T, mid))
climate = {
    "latitude": 38.715, "longitude": -9.40,
    "T_mean": round(Tm + 273.15, 2), "T_amp": round(math.hypot(a1, b1), 3),
    "day_T_peak": round((math.degrees(math.atan2(b1, a1)) % 360) * 365 / 360, 1),
    "T2m_monthly_C": [round(t, 1) for t in T],
    "GHI_monthly_kWh_m2": [round(x, 1) for x in H], "GHI_annual_kWh_m2": round(sum(H)),
    "pv_yield_kWh_per_kWp": pv["E_y"], "pv_optimal_slope_deg": 34,
    "diurnal_parameters": "not derived: keep LisbonClimate's dT_day_* (monthly means carry no diurnal range)",
    "source": "PVGIS 5.3 (JRC) at 38.715 N, 9.40 W: MRcalc 2010-2020 monthly T2m and horizontal irradiation; PVcalc 1 kWp, 14 % loss, optimal angles. Annual sinusoid fitted to the monthly T2m",
}

# ---------------------------------------------------------------- assemble
WASTE_T_2021 = 142355.0   # INE 0012769, Cascais total collected 2021
data = {
    "meta": {
        "description": "Per-parish parameters and network topology for the DyadCity Cascais model (4 freguesias since 2013)",
        "assembled_by": "scripts/assemble_cascais.py (geodata: scripts/maps/build_cascais.py)",
        "sources": {
            "parishes": "INE Censos 2021 (population 0011609, households 0011766); 4 parishes sum to the municipal 214,124 / 86,484",
            "adjacency": f"cascais_parish_adjacency.json (shared OSM boundary, CAOP import), {len(edges)} edges",
            "centroids": "cascais_parish_centroids.json (OSM polygon centroids, EPSG:3763)",
            "elevation": "cascais_parish_elevation.json (Copernicus GLO-90 via Open-Meteo, 400 m grid)",
            "electricity": f"DGEG consumption by municipality and CAE, {EYEAR} provisional: {round(E_all)} MWh total; CAE 49 land transport {round(E_trac)} MWh kept at municipal level. Totals by year (MWh): {E_by_year}",
            "water": "Matriz da Agua de Cascais (CMC/Cascais Ambiente 2019): 2017 consumption per resident by parish (AdC billed / INE), x Censos 2021 population",
            "jobs": "INE Censos 2021 workplace of employed residents (0011702) + OSM workplace index (assets/raw/cascais/osm_workplace_index.json)",
            "commuters": "INE Censos 2021: 0011702 (employed/students by residence parish and workplace municipality), 0011704 (main mode by destination), 0011654/0011655 (entering/leaving shares), 0011675 (municipal interactions)",
            "rail": "OSM: Linha de Cascais stations per parish (cascais_rail_stations.json)",
            "substations": "OSM power=substation tagged operator E-REDES 60/10 kV (6) and REN Trajouce 220/60 kV",
            "waste": f"INE 0012769: Cascais 2021 urban waste collected {WASTE_T_2021:.0f} t / 214,124 residents (2024: 146,676 t)",
            "rooftop_pv": f"DGEG {EYEAR} self-consumption {round(autoc)} MWh minus CAE 37 {round(autoc_37)} MWh -> {pv_total_Wp/1e6:.1f} MWp at Lisbon's ~1 MWp per GWh, split by households",
            "climate": "PVGIS 5.3 (JRC)",
        },
        "assumptions": {
            "hvac_share": "0.15 of parish E_annual is space heating/cooling (Lisbon value)",
            "f_out": "per-parish resident employed / population, scaled so sum(f_out x residents) = jobs - in-commuters (residents working inside Cascais)",
            "battery": "community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp",
            "substations": "6 E-REDES 60/10 kV primary substations at their OSM sites; feeder sizing reuses Lisbon's parameters",
            "water": "two AdC reservoir sites, both filled from the EPAL inlet; own sources (~9-15 %) listed in water.local_sources but not modelled",
            "boundary_links": "flows are employed persons per working day, one way; rail = main mode train; road routing between links is an estimate (see flow_source)",
            "year_mix": f"census 2021, electricity {EYEAR}, water per-capita 2017, waste 2021. Lisbon uses DGEG 2023; Cascais 2023 total is {E_by_year['2023']} MWh",
        },
    },
    "city": {
        "population": POP_TOTAL, "households": HH_TOTAL, "hvac_share": 0.15,
        "kg_per_capita_day": WASTE_T_2021 * 1e3 / POP_TOTAL / 365, "pv_total_Wp": pv_total_Wp,
        "E_traction_MWh": round(E_trac),
    },
    "parishes": parishes,
    "edges": [list(e) for e in edges],
    "power": {
        "V_nom": 10e3,
        "substations": substations,
        "substation_feeder": {"length": 500.0, "n_parallel": 40.0},
        "edge_feeder": {"detour": 1.3, "n_parallel": 6.0},
        "transmission": [{"id": "ren_trajouce", "name": "Trajouce (REN 220/60 kV)", "host": "sao_domingos_de_rana",
                          "lat": 38.74695, "lon": -9.32994, "osm": "way/144651478",
                          "note": "feeds the E-REDES 60 kV ring (Trajouce-Alcoitão, Trajouce-Parede/Abóboda, ...); not consumed by the generator"}],
        "provenance": "official sites from OSM (operator-tagged); MV is 10 kV per the substations' voltage tags. Feeder parameters are Lisbon's",
    },
    "water": {
        "sources": water_sources, "reservoirs": reservoirs,
        "trunk_R_per_km": 10.0, "edge_R_per_km": 1000.0, "detour": 1.3,
        "operator": "Águas de Cascais (AdC); bulk supply EPAL",
        "local_sources": [
            {"name": "Rio da Mula dam + ETA (150 m3/h)", "parish": "alcabideche", "lat": 38.7641, "lon": -9.4223},
            {"name": "Malveira da Serra galleries + ETA", "parish": "alcabideche"},
            {"name": "boreholes: Cardosas, Pisão, Atrozela, Pau Gordo, Quinta da Marinha, Cobre, Murches", "parish": "various"},
            {"name": "SMAS Sintra purchase (<= 1 %)", "parish": "alcabideche"},
        ],
        "system_facts": "17.6-19.0 Mm3/yr system input, ~16 Mm3/yr consumed, 70 % domestic, real losses 5-7 %, 21 reservoirs, 24 pumping stations, 1411 km distribution mains (Matriz da Agua de Cascais 2019, data 2013-2017)",
    },
    "mobility": {
        "in_commuters": float(in_commuters), "out_commuting_total": float(out_total),
        "road_k": 150.0, "metro_k": 300.0,
        "metro_lines": [{"name": "Cascais", "kind": "rail", "parish_sequence": ["cascais_e_estoril", "carcavelos_e_parede"],
                         "daily_ridership_est": 2 * (mode["1105"][("T", "4")]["07"] + mode["1105"][("T", "3")]["07"] + mode["1105"][("T", "2")]["07"]),
                         "ridership_source": "2 x Cascais residents (employed + students) whose main commuting mode is train, Censos 2021 0011704; excludes visitors, inbound and non-commute trips"}],
        "gateways": gateways,
        "census_2021": {
            "resident_employed": work["1105"]["1"]["T"], "resident_employed_working_in_cascais": res_work_in_cascais,
            "employed_out_of_municipality": out_emp["4"], "employed_abroad": out_emp["5"],
            "employed_out_by_destination": {d: out_emp[c] for d, c in MUNI.items()},
            "employed_in_by_origin": inbound,
            "in_commuters_employed_aml_official": in_emp_aml, "in_commuters_employed_rest_estimated": in_emp_rest,
            "share_entering_pct": 13.55, "share_leaving_pct": 22.74,
        },
    },
    "waste": {
        "plant": {"id": "tratolixo_trajouce", "name": "Tratolixo, Ecoparque de Trajouce (São Domingos de Rana)",
                  "host": "sao_domingos_de_rana", "lat": 38.7428, "lon": -9.32845, "osm": "way/1168543458",
                  "capacity_kg_s": round(469898e3 / (365 * 86400), 1),
                  "provenance": "ESTIMATED capacity = 2021 INE collected tonnage of the four Tratolixo municipalities (Cascais 142,355 + Oeiras 80,479 + Sintra 195,214 + Mafra 51,850 t); no nameplate figure published"},
        "route_k_per_resident": 4.4e-4,
    },
    "boundary_links": boundary_links,
    "climate": climate,
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=True)
    f.write("\n")

print("wrote", OUT)
print("population", sum(p["population"] for p in parishes), "households", sum(p["households"] for p in parishes))
print("E_annual sum MWh", sum(p["E_annual_MWh"] for p in parishes), "of", round(E_all), "traction", round(E_trac))
print("Q sum m3/d", Qtot, "jobs", J, "in", in_commuters, "out_total", out_total, "resident workers in Cascais", res_work_in_cascais)
print("PV MWp", pv_total_Wp / 1e6, "climate", climate["T_mean"], climate["T_amp"], climate["day_T_peak"])
print("pressure head mean demand", presolve(1.0), "peak x1.65", presolve(1.65))
for p in parishes:
    print(p["id"], p["population"], p["households"], p["E_annual_MWh"], p["Q_daily_m3"], p["z"], p["jobs"], p["f_out"], p["P_peak_Wp"])
for l in boundary_links:
    print(l["kind"], l["from"], "->", l["to"], l.get("commuters_daily"))
for g in gateways:
    print(g["id"], g["inflow_daily"], g["outflow_daily"])
