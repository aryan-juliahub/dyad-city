"""Assemble data/amadora.json from assets/raw/amadora and the derived geodata.

usage: python3 assemble.py REPO_ROOT
"""
import json, math, sys

ROOT = sys.argv[1]
RAW = ROOT + "/assets/raw/amadora"


def load(p):
    return json.load(open(p))


def hav(a, b):
    R = 6.371e6
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


ine = load(RAW + "/ine_censos2021_amadora.json")
cen = load(ROOT + "/assets/amadora_parish_centroids.json")
adj = load(ROOT + "/assets/amadora_parish_adjacency.json")
elev = load(RAW + "/open_meteo_elevation_samples.json")
lisbon_ids = {p["id"] for p in load(ROOT + "/data/lisbon.json")["parishes"]}

CODE = {"alfragide": "111512", "aguas_livres": "111513", "encosta_do_sol": "111514",
        "falagueira_venda_nova": "111515", "mina_de_agua": "111516", "venteira": "111517"}
NAME = {"alfragide": "Alfragide", "aguas_livres": "Águas Livres", "encosta_do_sol": "Encosta do Sol",
        "falagueira_venda_nova": "Falagueira-Venda Nova", "mina_de_agua": "Mina de Água", "venteira": "Venteira"}
DEST = {"lisboa": "41106", "sintra": "41111", "oeiras": "41110", "odivelas": "41116", "loures": "41107",
        "cascais": "41105"}
ORIG = {"lisboa": "1106", "sintra": "1111", "oeiras": "1110", "odivelas": "1116", "loures": "1107",
        "cascais": "1105"}


def val(rows):
    assert rows is not None and len(rows) == 1, rows
    return int(rows[0]["valor"])


def popf(code):
    return val(load(f"{RAW}/ine_pop_0011609_{code}.json")[0]["Dados"]["2021"])


def hhf(code):
    return val(ine["households_0011538"][code]["rows"])


def emp(code, d5):
    rows = ine["employed_by_workplace_0011702"][f"{code}|{d5}"]["rows"]
    if rows is None and (code, d5) == ("111515", "1"):
        rows = load(RAW + "/ine_0011702_111515_home_retry.json")[0]["Dados"]["2021"]
    return val(rows)


def into(code):
    if code == "111126":
        return val(load(RAW + "/ine_0011702_111126_to_amadora.json")[0]["Dados"]["2021"])
    return val(ine["workers_into_amadora_0011702"][code]["rows"])


ids = sorted(CODE)
pop = {i: popf(CODE[i]) for i in ids}
hh = {i: hhf(CODE[i]) for i in ids}
POP, HH = popf("1115"), hhf("1115")
assert sum(pop.values()) == POP, (sum(pop.values()), POP)
assert sum(hh.values()) == HH, (sum(hh.values()), HH)
area = {i: cen[i]["area_km2"] for i in ids}
A = sum(area.values())

# ---------------------------------------------------------------- electricity
# DGEG "Consumo de energia eletrica por tipo de consumidor", Amadora, GWh (decoded from the
# pivot cache of assets/raw/amadora/dgeg-ect-2023.xlsx). Same year as data/lisbon.json.
E = {"Doméstico": 170.23, "Não doméstico": 160.90, "Edifícios do estado": 16.07, "Indústria": 105.21,
     "Agricultura e pescas": 1.02, "Iluminação de vias públicas": 10.15, "Tração": 36.89}
E_dom = E["Doméstico"] * 1e3
E_pop = (E["Não doméstico"] + E["Edifícios do estado"] + E["Indústria"]) * 1e3
E_area = (E["Agricultura e pescas"] + E["Iluminação de vias públicas"]) * 1e3

# ---------------------------------------------------------------- employment (Censos 2021)
EMP = {i: emp(CODE[i], "T") for i in ids}
HOME = {i: emp(CODE[i], "1") for i in ids}
LOCAL = {i: emp(CODE[i], "2") for i in ids}
OTHER_PAR = {i: emp(CODE[i], "3") for i in ids}
OUT_MUN = {i: emp(CODE[i], "4") for i in ids}
TO = {i: {m: emp(CODE[i], c) for m, c in DEST.items()} for i in ids}
EMP_M = emp("1115", "T")
res_in_amadora = emp("1115", "1") + emp("1115", "2") + emp("1115", "3")
unclassified = EMP_M - res_in_amadora - emp("1115", "4")
in_commuters = into("PT")
jobs_total = res_in_amadora + in_commuters

w = {i: HOME[i] + LOCAL[i] for i in ids}
jobs = {i: round(jobs_total * w[i] / sum(w.values()), -1) for i in ids}
J = sum(jobs.values())
out_target = J - in_commuters
scale = out_target / sum(EMP.values())

# ---------------------------------------------------------------- solar, water, waste
PV_MW = {"2023": 7.58921, "2024": 9.875, "2025": 11.26551}
pv_total = PV_MW["2023"] * 1e6
WATER_M3_HAB_YR = {"2021": 60.4, "2022": 59.5, "2023": 51.8}
q_lpd = WATER_M3_HAB_YR["2021"] * 1000 / 365
WASTE_T = {"2021": 70269, "2022": 69989, "2023": 69030, "2024": 72221}
kg_pcd = WASTE_T["2021"] * 1e3 / POP / 365


def pressure_zone(z):
    if z < 30: return "baixa"
    if z < 60: return "media"
    if z < 95: return "alta"
    return "superior"


parishes = []
for i in ids:
    c = cen[i]["centroid"]
    Pk = pv_total * hh[i] / HH
    z = elev[i]["z_mean"]
    e = E_dom * hh[i] / HH + E_pop * pop[i] / POP + E_area * area[i] / A
    parishes.append({
        "id": i, "name": NAME[i], "zone": "Amadora", "municipality": "Amadora", "ine_code": CODE[i],
        "lat": c[0], "lon": c[1], "area_km2": area[i],
        "population": pop[i], "households": hh[i],
        "E_annual_MWh": round(e),
        "E_source": "ESTIMATED: DGEG 2023 Amadora by consumer type (traction excluded) split as data/lisbon.json does: domestic by households, non-domestic + state buildings + industry by population, agriculture + public lighting by area",
        "Q_daily_m3": round(q_lpd * pop[i] / 1000),
        "Q_source": "ESTIMATED: INE/ERSAR 2021 water distributed per inhabitant in Amadora (60.4 m3/yr = 165.5 L/day, a SIMAS-wide figure identical to Oeiras) x INE 2021 population",
        "z": z,
        "z_source": f"assets/raw/amadora/open_meteo_elevation_samples.json: mean of Copernicus GLO-90 DEM samples (Open-Meteo), {elev[i]['n_samples']} points on a ~200 m grid",
        "pressure_zone": pressure_zone(z),
        "jobs": jobs[i],
        "jobs_source": f"ESTIMATED (+-35%): INE Censos 2021 jobs in Amadora ({jobs_total:,} = residents working in Amadora + in-commuters) split by residents working at home or in their own parish (INE 0011702). Understates business parks (Alfragide)",
        "resident_employed": float(EMP[i]),
        "f_out": round(scale * EMP[i] / pop[i], 4),
        "f_out_external": round(OUT_MUN[i] / pop[i], 4),
        "commuting_2021": {"employed_residents": EMP[i], "works_at_home": HOME[i], "works_in_own_parish": LOCAL[i],
                           "works_in_other_amadora_parish": OTHER_PAR[i], "works_in_other_municipality": OUT_MUN[i],
                           "to_municipality": TO[i],
                           "source": "OFFICIAL: INE Censos 2021, indicator 0011702, employed residents by place of work (students excluded)"},
        "P_peak_Wp": round(Pk), "E_batt_Wh": round(2 * Pk), "P_batt_W": round(0.5 * Pk),
        "pv_source": "DGEG 2023 decentralised PV capacity in Amadora (official, 7.589 MW) split by households (estimated)",
    })
byid = {p["id"]: p for p in parishes}

# ---------------------------------------------------------------- water
# Two estimated SIMAS service reservoirs. Every parish is in the EPAL "superior" band (z > 95 m),
# so the split is by head: the high reservoir serves the parishes above 140 m mean elevation.
reservoirs_meta = [
    dict(id="res_amadora_serra_da_mira", name="Serra da Mira (SIMAS high zone, Mina de Agua)", pressure_zone="superior",
         lat=38.7790, lon=-9.2330, z_base=225.0, serves=["mina_de_agua", "venteira"]),
    dict(id="res_amadora_baixa", name="Amadora south/east (SIMAS lower zone)", pressure_zone="superior",
         lat=38.7600, lon=-9.2150, z_base=165.0,
         serves=["aguas_livres", "alfragide", "encosta_do_sol", "falagueira_venda_nova"]),
]
Qtot = sum(p["Q_daily_m3"] for p in parishes)
STORAGE_DAYS = 433875.0 / 153367.0  # Lisbon's storage-to-demand ratio (EPAL 1998 storage / billed demand)
storage_total = STORAGE_DAYS * Qtot
reservoirs = []
for r in reservoirs_meta:
    for s in r["serves"]:
        byid[s]["reservoir"] = r["id"]
    share = sum(byid[s]["Q_daily_m3"] for s in r["serves"]) / Qtot
    cap = storage_total * share
    reservoirs.append(dict(r, h0=4.0, area=round(cap / 6.0), capacity_m3=round(cap), source="src_epal_amadora",
                           provenance="ESTIMATED: site, floor level and volume not from SIMAS. z_base clears the highest served parish mean elevation by ~30 m (as in data/lisbon.json); capacity = Lisbon's 2.83 days of storage x zone demand, 6 m deep"))
water_sources = [dict(id="src_epal_amadora", name="EPAL bulk supply to SIMAS (Circunvalacao / Castelo do Bode system), north boundary",
                      lat=38.7850, lon=-9.2350, h_source=260.0,
                      provenance="ESTIMATED head and entry point; SIMAS buys bulk water from EPAL (verify delivery points)")]

# ---------------------------------------------------------------- boundary links
OSM_TO_ID = {"queluz": "queluz_e_belas", "belas": "queluz_e_belas"}
MUNI = {"Lisboa": "lisboa", "Sintra": "sintra", "Oeiras": "oeiras", "Odivelas": "odivelas", "Loures": "loures"}
links = {}
for a, lst in adj["external"].items():
    for x in lst:
        m = MUNI[x["municipality"]]
        if m in ("odivelas", "loures"):
            continue  # unmodelled: handled by gateways
        to = OSM_TO_ID.get(x["parish"], x["parish"])
        if m == "lisboa":
            assert to in lisbon_ids, to
        k = (a, to)
        L = links.setdefault(k, {"from": a, "to": to, "to_municipality": m, "kind": "adjacent",
                                 "shared_border_m": 0, "osm_parishes": [], "persons_out_daily": 0.0,
                                 "persons_in_daily": 0.0})
        L["shared_border_m"] += x["shared_border_m"]
        L["osm_parishes"].append(x["parish"])
CORR = {("aguas_livres", "benfica"): ["Linha de Sintra (CP, Santa Cruz-Damaia -> Benfica)", "IC19 / Estrada da Buraca"],
        ("venteira", "queluz_e_belas"): ["Linha de Sintra (CP, Amadora -> Queluz-Belas)", "IC19"],
        ("alfragide", "carnaxide_e_queijas"): ["IC17 CRIL / A5 access"],
        ("alfragide", "benfica"): ["IC19 / A5 - Monsanto"],
        ("encosta_do_sol", "carnide"): ["Estrada Militar / Pontinha"],
        ("venteira", "carnaxide_e_queijas"): ["IC16 / Estrada da Falagueira south"]}
for k, c in CORR.items():
    links[k]["corridors"] = c
metro = {"from": "encosta_do_sol", "to": "carnide", "to_municipality": "lisboa", "kind": "metro",
         "line": "Azul", "stations": ["Alfornelos (encosta_do_sol)", "Pontinha (carnide)"],
         "persons_out_daily": 0.0, "persons_in_daily": 0.0}
links[("metro",)] = metro

# Route each parish's flow to municipality m over its own links (by border length) or, for parishes
# without a border, over the main corridor. Lisbon-bound flows put half on the Metro Azul link where
# a parish lies on the line or has no Lisbon border.
MAIN = {"sintra": [(("venteira", "queluz_e_belas"), 1.0)],
        "oeiras": [(("venteira", "carnaxide_e_queijas"), 1.0)],
        "lisboa": [(("aguas_livres", "benfica"), 0.5), (("metro",), 0.5)]}
ON_METRO = {"encosta_do_sol", "falagueira_venda_nova"}


def routes(i, m):
    own = [(k, L["shared_border_m"]) for k, L in links.items() if len(k) == 2 and k[0] == i and L["to_municipality"] == m]
    if not own:
        return MAIN[m]
    tot = sum(b for _, b in own)
    r = [(k, b / tot) for k, b in own]
    if m == "lisboa" and i in ON_METRO:
        r = [(k, f * 0.5) for k, f in r] + [(("metro",), 0.5)]
    return r


in_by_m = {m: into(c) for m, c in ORIG.items()}
for m in ("lisboa", "sintra", "oeiras"):
    for i in ids:
        out_i = TO[i][m]
        in_i = in_by_m[m] * jobs[i] / J
        for k, f in routes(i, m):
            links[k]["persons_out_daily"] += out_i * f
            links[k]["persons_in_daily"] += in_i * f
boundary_links = []
for k, L in sorted(links.items(), key=lambda kv: (kv[1]["kind"], kv[1]["from"], kv[1]["to"])):
    L["persons_out_daily"] = round(L["persons_out_daily"])
    L["persons_in_daily"] = round(L["persons_in_daily"])
    L["flow_source"] = ("ESTIMATED routing of OFFICIAL totals: INE Censos 2021 (0011702) employed persons Amadora parish -> municipality "
                        "and municipality -> Amadora (destination parish by jobs share); split over a parish's own links by shared border, "
                        "else via the main corridor; Lisbon-bound flows from parishes on Metro Azul half on the metro link. Weekday workers, one way")
    if L["kind"] == "adjacent":
        L["geometry_source"] = "assets/amadora_parish_adjacency.json (shared OSM admin_level 8 boundary, CAOP 2022 import)"
    boundary_links.append(L)
sintra_origins = {"queluz_e_belas": into("111126"), "massama_e_monte_abraao": into("111125"),
                  "agualva_e_mira_sintra": into("111122"), "cacem_e_sao_marcos": into("111124"),
                  "casal_de_cambra": into("111115")}

# ---------------------------------------------------------------- gateways (unmodelled municipalities)
modelled = sum(in_by_m[m] for m in ("lisboa", "sintra", "oeiras", "cascais"))
other_in = in_commuters - modelled - in_by_m["odivelas"] - in_by_m["loures"]
other_out = emp("1115", "4") - sum(sum(TO[i][m] for i in ids) for m in DEST)
gateways = [
    {"id": "gw_odivelas", "name": "Odivelas (Pontinha e Famoes border; IC16 / Estrada Militar)", "parish": "encosta_do_sol",
     "inflow_daily": float(in_by_m["odivelas"]), "outflow_daily": float(sum(TO[i]["odivelas"] for i in ids)),
     "vehicles_per_day": None,
     "source": "OFFICIAL INE Censos 2021 (0011702) workers Odivelas <-> Amadora; entry parish ESTIMATED from the longest shared border (3.9 km with Pontinha e Famoes); no traffic count"},
    {"id": "gw_loures", "name": "Loures (via CRIL IC17 / Odivelas)", "parish": "encosta_do_sol",
     "inflow_daily": float(in_by_m["loures"]), "outflow_daily": float(sum(TO[i]["loures"] for i in ids)),
     "vehicles_per_day": None,
     "source": "OFFICIAL INE Censos 2021 (0011702) workers Loures <-> Amadora; entry parish ESTIMATED; no traffic count"},
    {"id": "gw_other_municipalities", "name": "Rest of Portugal (Mafra, Vila Franca, Setubal peninsula, ...) via IC16 / CRIL", "parish": "falagueira_venda_nova",
     "inflow_daily": float(other_in), "outflow_daily": float(other_out),
     "vehicles_per_day": None,
     "source": "OFFICIAL INE Censos 2021 totals minus Lisboa, Sintra, Oeiras, Cascais, Odivelas, Loures; entry parish ESTIMATED"},
]
remote_flows = [{"municipality": "cascais", "persons_in_daily": in_by_m["cascais"],
                 "persons_out_daily": sum(TO[i]["cascais"] for i in ids),
                 "note": "Cascais is modelled but not adjacent: route through the Oeiras or Sintra links when the region is assembled",
                 "source": "OFFICIAL: INE Censos 2021 (0011702)"}]

# ---------------------------------------------------------------- power
substations = [
    {"id": "se_venda_nova", "name": "Venda Nova (Amadora)", "host": "falagueira_venda_nova", "lat": 38.7528, "lon": -9.2148,
     "osm": "way/849893156", "provenance": "Site and name from OSM (power substation landuse); voltage and rating not known; not checked against E-REDES"},
    {"id": "se_casal_de_sao_bras", "name": "Casal de Sao Bras", "host": "mina_de_agua", "lat": 38.7688, "lon": -9.2252,
     "osm": "way/860753750", "provenance": "Site and name from OSM; voltage and rating not known; not checked against E-REDES"},
    {"id": "se_venteira", "name": "Venteira", "host": "venteira", "lat": 38.7452, "lon": -9.2356,
     "osm": "way/208757197", "provenance": "Site and name from OSM; voltage and rating not known; not checked against E-REDES"},
    {"id": "se_reboleira", "name": "Reboleira", "host": "venteira", "lat": 38.7524, "lon": -9.2323,
     "osm": "way/1395946225", "provenance": "Site and name from OSM (building=service); may be a secondary substation; not checked against E-REDES"},
]

# ---------------------------------------------------------------- climate (PVGIS)
mr = load(RAW + "/pvgis_mrcalc_amadora.json")["outputs"]["monthly"]
pv = load(RAW + "/pvgis_pvcalc_amadora.json")["outputs"]["totals"]["fixed"]
H = [round(sum(r["H(h)_m"] for r in mr if r["month"] == m) / sum(1 for r in mr if r["month"] == m), 1) for m in range(1, 13)]
T = [round(sum(r["T2m"] for r in mr if r["month"] == m) / sum(1 for r in mr if r["month"] == m), 1) for m in range(1, 13)]
climate = {"site": [38.758, -9.226],
           "H_horizontal_kWh_m2_month": H, "T2m_mean_C_month": T,
           "pv_yield_kWh_per_kWp_yr": pv["E_y"], "pv_optimal_slope_deg": 34,
           "source": "OFFICIAL model data: PVGIS 5.3 (JRC), SARAH-3, 2010-2020 monthly means at the Amadora centroid; PV yield for 1 kWp, 14% losses, optimal angles",
           "note": "The model still drives every parish with one LisbonClimate; Amadora's irradiance is within 2% of Lisbon's"}

edges = sorted(tuple(sorted(k.split("|"))) for k in adj["internal_shared_border_m"])

out = {
    "meta": {
        "description": "Per-parish parameters and network topology for the DyadCity model of Amadora (6 freguesias), in the schema of data/lisbon.json plus boundary_links to Lisbon, Sintra and Oeiras parishes",
        "assembled_by": "Python assembly from assets/raw/amadora (see data/README_amadora.md); scripts/generate_lisbon.jl is not used",
        "sources": {
            "parishes": "INE Censos 2021: population (0011609) and private households (0011538), fetched from the INE JSON API",
            "adjacency": "assets/amadora_parish_adjacency.json: shared OSM admin_level 8 boundaries (DGT CAOP 2022 import), 9 internal edges",
            "centroids": "assets/amadora_parish_centroids.json: geodesic area and polygon centroid of the OSM relations",
            "elevation": "Copernicus GLO-90 via Open-Meteo elevation API, ~200 m grid inside each parish",
            "electricity": "DGEG, Consumo de energia eletrica por tipo de consumidor 2023 (provisional), Amadora 500.47 GWh incl. 36.89 GWh traction",
            "water": "INE/ERSAR indicator 0009600, Agua distribuida por habitante, Amadora 2021 60.4 m3/hab",
            "waste": "INE indicator 0009612, Residuos urbanos recolhidos, Amadora 2021 70,269 t (11,511 selective + 58,758 mixed)",
            "rooftop_pv": "DGEG, Installed capacity by municipality (dgeg-epc-2000-2025), Amadora solar PV of which decentralised: 7.589 MW (2023)",
            "jobs_and_commuting": "INE Censos 2021 indicator 0011702 (employed residents by place of work), by parish of residence and municipality of work",
            "metro": "OSM station nodes via Nominatim: Reboleira and Amadora Este (falagueira_venda_nova), Alfornelos (encosta_do_sol), Pontinha (Lisbon carnide)",
            "substations": "OSM power substation features in Amadora via Nominatim",
            "climate": "PVGIS 5.3 MRcalc and PVcalc",
        },
        "assumptions": {
            "hvac_share": "0.15 of parish E_annual, as data/lisbon.json",
            "battery": "community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp",
            "f_out": "as data/lisbon.json: employed residents / population, scaled so sum(f_out x residents) = jobs - in-commuters (residents working inside Amadora). f_out_external is the official share of residents working in another municipality",
            "substations": "4 substations at OSM-mapped sites; ratings unknown; the traction substation (way/100820748) is left out because traction stays at municipal level",
            "water": "Q_daily is distributed water (network input per inhabitant), not billed water as in data/lisbon.json; reservoirs are estimated",
            "boundary_links": "persons_* are weekday worker flows (one way) from INE totals; their split across links is estimated",
        },
        "alternatives": {
            "electricity_GWh": {"2024": 503.55, "2025_provisional": 527.33},
            "pv_decentralised_MW": PV_MW,
            "water_m3_per_inhab_yr": WATER_M3_HAB_YR,
            "waste_t": WASTE_T,
            "note": "2023 electricity and PV and 2021 water and waste match the years used in data/lisbon.json",
        },
        "unclassified_employed_residents_2021": unclassified,
        "sintra_parish_workers_into_amadora_2021": sintra_origins,
    },
    "city": {
        "name": "Amadora", "ine_code": "1115",
        "population": POP, "households": HH, "area_km2": round(A, 3),
        "hvac_share": 0.15,
        "kg_per_capita_day": kg_pcd,
        "pv_total_Wp": pv_total,
        "E_traction_MWh": round(E["Tração"] * 1e3),
        "jobs_total": jobs_total,
    },
    "parishes": parishes,
    "edges": [list(e) for e in edges],
    "boundary_links": boundary_links,
    "power": {
        "V_nom": 10e3,
        "substations": substations,
        "substation_feeder": {"length": 500.0, "n_parallel": 40.0},
        "edge_feeder": {"detour": 1.3, "n_parallel": 6.0},
    },
    "water": {
        "sources": water_sources,
        "reservoirs": reservoirs,
        "trunk_R_per_km": 10.0, "edge_R_per_km": 1000.0, "detour": 1.3,
    },
    "mobility": {
        "in_commuters": float(in_commuters),
        "out_commuting_total": float(out_target),
        "out_of_municipality_commuters": float(emp("1115", "4")),
        "in_commuters_by_municipality": in_by_m,
        "road_k": 150.0, "metro_k": 300.0,
        "metro_lines": [{"name": "Azul", "parish_sequence": ["falagueira_venda_nova", "encosta_do_sol"],
                         "stations": {"falagueira_venda_nova": ["Reboleira", "Amadora Este"], "encosta_do_sol": ["Alfornelos"]},
                         "continues_to": {"parish": "carnide", "municipality": "lisboa", "station": "Pontinha"},
                         "daily_ridership_est": 155571,
                         "ridership_source": "whole-line figure copied from data/lisbon.json; no Amadora station counts"}],
        "rail_lines": [{"name": "Linha de Sintra (CP Lisboa)", "parish_sequence": ["venteira", "falagueira_venda_nova", "aguas_livres"],
                        "stations": {"venteira": ["Amadora"], "falagueira_venda_nova": ["Reboleira"], "aguas_livres": ["Santa Cruz-Damaia"]},
                        "continues_to": [{"parish": "benfica", "municipality": "lisboa", "station": "Benfica"},
                                         {"parish": "queluz_e_belas", "municipality": "sintra", "station": "Queluz-Belas"}],
                        "source": "OSM station nodes via Nominatim; not consumed by the generator (no rail component)"}],
        "gateways": gateways,
        "remote_flows": remote_flows,
    },
    "waste": {
        "plant": {"id": "valorsul", "name": "Valorsul, Sao Joao da Talha (Loures)", "capacity_kg_s": 23.0},
        "route_k_per_resident": 4.4e-4,
        "source": "Amadora is one of the Valorsul municipalities (same plant as data/lisbon.json); kg_per_capita_day = INE 2021 70,269 t / 171,454 / 365",
    },
    "climate": climate,
}
json.dump(out, open(ROOT + "/data/amadora.json", "w"), indent=2, sort_keys=True)
open(ROOT + "/data/amadora.json", "a").write("\n")
print("pop", POP, "hh", HH, "E", sum(p["E_annual_MWh"] for p in parishes), "Q", Qtot, "jobs", J,
      "in", in_commuters, "out_target", out_target, "unclassified", unclassified, "kg", round(kg_pcd, 3))
for p in parishes:
    print(p["id"], p["population"], p["households"], p["E_annual_MWh"], p["Q_daily_m3"], p["z"],
          p["jobs"], p["f_out"], p["f_out_external"], p["reservoir"])
for L in boundary_links:
    print(L["kind"], L["from"], L["to"], L.get("shared_border_m"), L["persons_out_daily"], L["persons_in_daily"])
for g in gateways:
    print(g["id"], g["inflow_daily"], g["outflow_daily"])
