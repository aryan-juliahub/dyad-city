"""Assemble data/oeiras.json from the raw downloads in assets/raw/oeiras and the derived geodata.

usage (from the repo root): python3 data/oeiras_tools/build_oeiras.py
"""
import json, math, os
from collections import defaultdict

ROOT = os.getcwd()
RAW = os.path.join(ROOT, 'assets', 'raw', 'oeiras')
A = os.path.join(ROOT, 'assets')


def jl(*p):
    return json.load(open(os.path.join(*p)))


def hav(lat1, lon1, lat2, lon2):
    R = 6.371e6
    f1, f2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((f2 - f1) / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- identities
GEO = {  # INE DICOFRE (Censos 2021, CAOP 2013 units) -> model id
    '111012': 'alges_linda_a_velha_e_cruz_quebrada_dafundo',
    '111002': 'barcarena',
    '111013': 'carnaxide_e_queijas',
    '111014': 'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias',
    '111009': 'porto_salvo',
}
IDS = sorted(GEO.values())
CODE = {v: k for k, v in GEO.items()}
ZONE = {
    'alges_linda_a_velha_e_cruz_quebrada_dafundo': 'Oeiras Oriental',
    'carnaxide_e_queijas': 'Oeiras Oriental',
    'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias': 'Oeiras Litoral',
    'barcarena': 'Oeiras Norte',
    'porto_salvo': 'Oeiras Norte',
}
cen = jl(A, 'oeiras_parish_centroids.json')
adj = jl(A, 'oeiras_parish_adjacency.json')
elev = jl(A, 'oeiras_parish_elevation.json')
osmidx = jl(RAW, 'osm_workplace_index.json')
geo_links = jl(RAW, 'boundary_links_geometry.json')
infra = jl(RAW, 'infra_located.json')

# ---------------------------------------------------------------- INE Censos 2021
pop, hh, emp, local, out_m = {}, {}, {}, {}, {}
for code, pid in GEO.items():
    pop[pid] = int(jl(RAW, f'ine_population_{code}.json')[0]['Dados']['2021'][0]['valor'])
    hh[pid] = int(jl(RAW, f'ine_households_{code}.json')[0]['Dados']['2021'][0]['valor'])
    rows = {r['dim_5']: r for r in jl(RAW, f'ine_employed_by_workplace_{code}.json')[0]['Dados']['2021']}
    v = lambda k: int(rows[k]['valor']) if k in rows and rows[k].get('valor') else 0
    emp[pid] = dict(total=v('T'), at_home=v('1'), same_parish=v('2'), other_parish_same_municipality=v('3'),
                    other_municipality=v('4'))
    local[pid] = v('1') + v('2')
    out_m[pid] = {rows[k]['dim_5_t']: int(rows[k]['valor']) for k in rows
                  if k.startswith('4') and len(k) == 5 and rows[k].get('valor') and int(rows[k]['valor']) > 0}
POP, HH = sum(pop.values()), sum(hh.values())
assert POP == 171658, POP
assert HH == int(jl(RAW, 'ine_households_1110.json')[0]['Dados']['2021'][0]['valor'])
mun_rows = {r['dim_5']: r for r in jl(RAW, 'ine_employed_by_workplace_1110.json')[0]['Dados']['2021']}
EMP_MUN = int(mun_rows['T']['valor'])
WORK_IN_OEIRAS_RES = sum(int(mun_rows[k]['valor']) for k in ('1', '2', '3'))
OUT_MUN = int(mun_rows['4']['valor'])

inb = jl(RAW, 'ine_employed_working_in_oeiras_all_origins.json')[0]['Dados']['2021']
in_rows = [r for r in inb if len(r['geocod']) == 4 and r.get('valor') and r['geocod'] != '1110' and int(r['valor']) > 0]
IN_TOTAL = sum(int(r['valor']) for r in in_rows)
in_by_mun = defaultdict(int)
for r in in_rows:
    in_by_mun[r['geodsg']] += int(r['valor'])
assert IN_TOTAL == int(next(r['valor'] for r in inb if r['geocod'] == 'PT'))
JOBS_TOTAL = WORK_IN_OEIRAS_RES + IN_TOTAL

MODELLED = {'Lisboa', 'Amadora', 'Sintra', 'Cascais'}
SOUTH = {'Almada', 'Seixal', 'Barreiro', 'Moita', 'Montijo', 'Alcochete', 'Palmela', 'Sesimbra', 'Setúbal'}

# ---------------------------------------------------------------- jobs (estimated)
PRIOR = {  # expert prior: share of the non-local job pool (business parks located with OSM)
    'porto_salvo': 0.32,                                           # Taguspark, Lagoas Park
    'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias': 0.24,   # Quinta da Fonte, Oeiras Parque, Paco de Arcos
    'carnaxide_e_queijas': 0.20,                                   # Carnaxide/Outurela offices, Alfragide retail
    'alges_linda_a_velha_e_cruz_quebrada_dafundo': 0.16,           # Arquiparque/Miraflores, Linda-a-Velha
    'barcarena': 0.08,                                             # Queluz de Baixo/Tercena industry, Taguspark north edge
}
assert abs(sum(PRIOR.values()) - 1) < 1e-9
POOL = JOBS_TOTAL - sum(local.values())
share = {p: 0.6 * PRIOR[p] + 0.4 * osmidx[p]['index'] for p in IDS}
s = sum(share.values())
share = {p: share[p] / s for p in IDS}
jobs = {p: float(round(local[p] + POOL * share[p])) for p in IDS}
drift = JOBS_TOTAL - sum(jobs.values())
jobs['porto_salvo'] += drift
nonlocal_share = {p: (jobs[p] - local[p]) / POOL for p in IDS}

# ---------------------------------------------------------------- electricity (DGEG 2023 provisional)
dg = [r for r in jl(RAW, 'dgeg_eca_2023_oeiras.json')['records'] if r['Município'].strip() == 'Oeiras']
kwh = lambda f: sum(float(r['Consumo'] or 0) for r in dg if f(r))
code = lambda r: r['CAE'].split(' - ')[0]
E_TOT = kwh(lambda r: True) / 1e3
E_TRACTION = kwh(lambda r: code(r) == '49') / 1e3
E_DOM = kwh(lambda r: code(r) == '98') / 1e3
E_LIGHT = kwh(lambda r: code(r) == '993') / 1e3
E_SELF = kwh(lambda r: r['Tensão'] == 'Autoconsumo') / 1e3
E_SELF_DOM = kwh(lambda r: r['Tensão'] == 'Autoconsumo' and code(r) == '98') / 1e3
E_NONDOM = E_TOT - E_TRACTION - E_DOM - E_LIGHT
area = {p: cen[p]['area_km2'] for p in IDS}
AREA = sum(area.values())
E = {p: round(E_DOM * hh[p] / HH + E_LIGHT * area[p] / AREA + E_NONDOM * jobs[p] / JOBS_TOTAL) for p in IDS}
E_lisbon_method = {p: round((E_TOT - E_TRACTION) * (0.5 * hh[p] / HH + 0.4 * pop[p] / POP + 0.1 * area[p] / AREA)) for p in IDS}

# ---------------------------------------------------------------- water (INE/ERSAR 2023)
w = jl(RAW, 'ine_0013560_series.json')[0]['Dados']
M3_PER_HAB = float(next(r['valor'] for r in w['2023'] if r['geodsg'] == 'Oeiras'))
LPCD = M3_PER_HAB * 1000 / 365
Q = {p: round(pop[p] * LPCD / 1000) for p in IDS}

# ---------------------------------------------------------------- waste (INE 2021)
wr = jl(RAW, 'ine_0012765_oeiras_lisboa_series.json')[0]['Dados']
KG_HAB_YR = float(next(r['valor'] for r in wr['2021'] if r['geodsg'] == 'Oeiras'))
KG_DAY = KG_HAB_YR / 365

# ---------------------------------------------------------------- rooftop PV (estimated)
MWP_PER_GWH_SELF = 17.0 / 16.9   # Lisbon: 17 MWp for 16.9 GWh DGEG self-consumption (2023)
PV_TOT = E_SELF / 1e3 * MWP_PER_GWH_SELF * 1e6
PV_DOM = E_SELF_DOM / 1e3 * MWP_PER_GWH_SELF * 1e6
PV_ND = PV_TOT - PV_DOM
Ppk = {p: round(PV_DOM * hh[p] / HH + PV_ND * jobs[p] / JOBS_TOTAL) for p in IDS}

# ---------------------------------------------------------------- pressure zones (same bands as Lisbon)
def pressure_zone(z):
    return 'baixa' if z < 30 else 'media' if z < 60 else 'alta' if z < 95 else 'superior'

# ---------------------------------------------------------------- stations (Linha de Cascais)
STATIONS = {
    'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias': ['Oeiras', 'Santo Amaro', 'Paco de Arcos', 'Caxias'],
    'alges_linda_a_velha_e_cruz_quebrada_dafundo': ['Cruz Quebrada', 'Alges'],
}

# ---------------------------------------------------------------- f_out
F_SCALE = (JOBS_TOTAL - IN_TOTAL) / sum(emp[p]['total'] for p in IDS)


def top_destinations(flows, min_flow=20):
    keep = {m: v for m, v in sorted(flows.items(), key=lambda x: -x[1]) if v >= min_flow or m in MODELLED}
    rest = sum(v for m, v in flows.items() if m not in keep)
    return {**keep, 'other_municipalities': rest}

parishes = []
for p in IDS:
    c = cen[p]
    known = sum(v for k, v in emp[p].items() if k != 'total')
    parishes.append(dict(
        id=p, name=c['name'], zone=ZONE[p], municipality='Oeiras', ine_code=CODE[p],
        lat=c['centroid'][0], lon=c['centroid'][1], area_km2=c['area_km2'],
        population=pop[p], households=hh[p],
        population_source='OFFICIAL: INE Censos 2021, indicator 0011609 (residents), geocode ' + CODE[p],
        E_annual_MWh=E[p],
        E_source=('ESTIMATED split of OFFICIAL DGEG 2023 (provisional) Oeiras total: domestic CAE 98 by households, '
                  'public lighting CAE 993 by area, all other non-traction CAE by estimated jobs; Lisbon-method '
                  f'(households/population/area) value would be {E_lisbon_method[p]} MWh'),
        Q_daily_m3=Q[p],
        Q_source=f'ESTIMATED: OFFICIAL INE/ERSAR 2023 water distributed per inhabitant in Oeiras ({M3_PER_HAB} m3/yr = {LPCD:.1f} L/day) x population',
        z=elev[p]['z_mean'],
        z_source=f"oeiras_parish_elevation.json: mean of Copernicus GLO-90 DEM samples (Open-Meteo), {elev[p]['n_samples']} points on a ~200 m grid",
        z_min=elev[p]['z_min'], z_max=elev[p]['z_max'],
        pressure_zone=pressure_zone(elev[p]['z_mean']),
        jobs=jobs[p],
        jobs_source=(f'ESTIMATED (+-30%): OFFICIAL INE 2021 local workers (home + same parish = {local[p]}) + '
                     f'{nonlocal_share[p]:.4f} x non-local pool {POOL} (0.6 x expert prior {PRIOR[p]} + 0.4 x OSM workplace index {osmidx[p]["index"]}); '
                     f'municipal total {JOBS_TOTAL} is OFFICIAL (INE 2021 residents working in Oeiras + in-commuters)'),
        resident_employed=float(emp[p]['total']),
        f_out=round(F_SCALE * emp[p]['total'] / pop[p], 4),
        f_out_regional=round(known / pop[p], 4),
        commuting=dict(emp[p], by_municipality=top_destinations(out_m[p]),
                       source='OFFICIAL: INE Censos 2021 indicator 0011703 (employed residents by place of work), geocode ' + CODE[p]),
        rail_stations=STATIONS.get(p, []),
        P_peak_Wp=float(Ppk[p]), E_batt_Wh=float(round(2.0 * Ppk[p])), P_batt_W=float(round(0.5 * Ppk[p])),
        pv_source='ESTIMATED: municipal PV from DGEG 2023 self-consumption (Lisbon ratio 1.006 MWp per GWh); domestic part by households, non-domestic by jobs',
    ))
byid = {p['id']: p for p in parishes}

edges = sorted({tuple(sorted((a, b))) for a, ns in adj.items() for b in ns})

# ---------------------------------------------------------------- power
def site(osm):
    return next(x for x in infra if x['osm'] == osm)

subs = []
for osm, sid, name in [('way/1227886852', 'se_miraflores', 'Miraflores'),
                       ('way/1227818430', 'se_figueirinha', 'Figueirinha'),
                       ('way/1202443038', 'se_barcarena', 'Barcarena'),
                       ('way/712514399', 'se_leiao', 'Leiao')]:
    x = site(osm)
    subs.append(dict(id=sid, name=f"{name} (E-REDES 60/10 kV, ref {x['tags']['ref']})", host=x['parish'],
                     lat=x['lat'], lon=x['lon'],
                     provenance=f"OFFICIAL site: OSM {osm} operator=E-REDES ref={x['tags']['ref']} voltage=60000;10000; host parish by point-in-polygon"))
x = site('way/504237165')
subs.append(dict(id='se_carnaxide', name='Carnaxide (unnamed OSM substation)', host=x['parish'], lat=x['lat'], lon=x['lon'],
                 provenance='ESTIMATED: OSM way/504237165 power=substation with no name, operator or voltage; treated as a primary substation so Carnaxide has a local in-feed'))

# ---------------------------------------------------------------- water
STORAGE_DAYS = 1.0
storage_total = STORAGE_DAYS * sum(Q.values())
sc = site('way/1105343915'); pa = site('node/9351505757'); ps = site('way/1571933398')
reservoirs_meta = [
    dict(id='res_alto_santa_catarina', name='Alto de Santa Catarina, Linda-a-Velha (SIMAS)', pressure_zone='media',
         lat=sc['lat'], lon=sc['lon'], z_base=float(sc['z_dem']), capacity_fixed=7500.0,
         provenance=('OFFICIAL capacity: SIMAS new reservoir 7,500 m^3 (replacing 3,500 m^3; echoboomer.pt 2023-02-17). '
                     'ESTIMATED site/elevation: OSM water_tower way/1105343915 on the Linda-a-Velha high ground, identity unconfirmed; z_base = DEM there')),
    dict(id='res_paco_de_arcos', name='Covered reservoir above Caxias / Paco de Arcos (OSM)', pressure_zone='media',
         lat=pa['lat'], lon=pa['lon'], z_base=float(pa['z_dem']),
         provenance='ESTIMATED: OSM node/9351505757 man_made=reservoir_covered (no name/operator); z_base = DEM; capacity = remainder of 1 day of mean demand x zone share, 6 m deep'),
    dict(id='res_taguspark', name='Water tank north of Taguspark (OSM)', pressure_zone='superior',
         lat=ps['lat'], lon=ps['lon'], z_base=float(ps['z_dem']),
         provenance='ESTIMATED: OSM way/1571933398 man_made=storage_tank content=water (no name/operator); z_base = DEM; capacity as above'),
    dict(id='res_alto_carnaxide', name='Upper zone reservoir, Carnaxide high ground (placeholder)', pressure_zone='superior',
         lat=38.7330, lon=-9.2420, z_base=160.0,
         provenance='ESTIMATED: no located facility; placed on the Carnaxide/Outurela high ground (DEM max 194 m) at the Lisbon Zona Superior floor level (156-160 m)'),
]
serves = defaultdict(list)
for p in parishes:
    cands = [r for r in reservoirs_meta if r['pressure_zone'] == p['pressure_zone']]
    r = min(cands, key=lambda r: hav(p['lat'], p['lon'], r['lat'], r['lon']))
    serves[r['id']].append(p['id'])
    p['reservoir'] = r['id']
fixed = sum(r.get('capacity_fixed', 0) for r in reservoirs_meta)
Qfree = sum(Q[s] for r in reservoirs_meta if 'capacity_fixed' not in r for s in serves[r['id']])
reservoirs = []
for r in reservoirs_meta:
    assert serves[r['id']], r['id']
    cap = r.get('capacity_fixed') or (storage_total - fixed) * sum(Q[s] for s in serves[r['id']]) / Qfree
    reservoirs.append(dict(id=r['id'], name=r['name'], pressure_zone=r['pressure_zone'], lat=r['lat'], lon=r['lon'],
                           z_base=r['z_base'], h0=4.0, area=float(round(cap / 6.0)), capacity_m3=float(round(cap)),
                           serves=serves[r['id']], source='src_epal_oeiras', provenance=r['provenance']))
water_sources = [dict(id='src_epal_oeiras', name='EPAL bulk supply to SIMAS Oeiras e Amadora (Castelo do Bode system, CREL main)',
                      lat=38.7445, lon=-9.2648, h_source=200.0,
                      provenance=('ESTIMATED: EPAL supplies Oeiras in bulk (DL 190/81 supply area; CREL water main completed 2001). '
                                  'Entry placed at the cluster of 4 OSM covered reservoirs on the A9/CREL corridor in Barcarena '
                                  '(ways 565701234/7/9, 565702655; operator unverified). Head 200 m as for Lisbon Castelo do Bode source'))]

# ---------------------------------------------------------------- mobility
in_unmod = {m: v for m, v in in_by_mun.items() if m not in MODELLED}
out_unmod_by_p = {p: {m: v for m, v in out_m[p].items() if m not in MODELLED and m != 'Oeiras'} for p in IDS}
south_in = sum(v for m, v in in_unmod.items() if m in SOUTH)
north_in = sum(in_unmod.values()) - south_in
south_out = sum(v for p in IDS for m, v in out_unmod_by_p[p].items() if m in SOUTH)
north_out = sum(v for p in IDS for m, v in out_unmod_by_p[p].items()) - south_out
top = lambda keys: ', '.join(f'{m} {in_by_mun[m]}' for m in sorted(keys, key=lambda m: -in_by_mun[m])[:5])
gateways = [
    dict(id='gw_a9_crel_norte', name='A9 CREL north (Loures, Odivelas, Vila Franca de Xira, Mafra and rest of country)',
         parish='barcarena', inflow_daily=float(north_in), outflow_daily=float(north_out),
         source=f'OFFICIAL INE Censos 2021 (0011703) employed in-commuters from unmodelled municipalities north of the Tagus and rest of country; top: {top([m for m in in_unmod if m not in SOUTH])}. Host parish = A9 entry (ESTIMATED)'),
    dict(id='gw_south_bank', name='South bank via Lisbon (Ponte 25 de Abril / ferries, then A5, CRIL, Marginal)',
         parish='alges_linda_a_velha_e_cruz_quebrada_dafundo', inflow_daily=float(south_in), outflow_daily=float(south_out),
         source=f'OFFICIAL INE Censos 2021 (0011703) employed in-commuters from Peninsula de Setubal; top: {top([m for m in in_unmod if m in SOUTH])}. In a regional model these trips cross Lisbon; host parish ESTIMATED'),
]

# boundary links: geometry decides adjacency; flows are INE 2021 municipal pairs assigned to links
OSM_TO_ID = {'queluz': 'queluz_e_belas', 'belas': 'queluz_e_belas'}   # 2025 OSM split -> 2013 census unit
links = []
for g in geo_links:
    links.append({'from': g['from'], 'to': OSM_TO_ID.get(g['to_osm'], g['to_osm']), 'to_name': g['to_name'],
                  'to_municipality': g['municipality'], 'kind': 'adjacent', 'shared_border_m': g['shared_border_m'],
                  **({'to_osm_2025': g['to_osm']} if g['to_osm'] in OSM_TO_ID else {}),
                  'geometry_source': f"OSM admin_level=8 polygons, shared border {g['shared_border_m']} m ({g['shared_osm_ways']} shared OSM ways)"})
INFRA = {
    ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'belem'): 'Linha de Cascais (rail), Marginal N6, Carris tram 15 / buses',
    ('carnaxide_e_queijas', 'benfica'): 'CRIL / IC17 and Estrada de Queluz through Monsanto',
    ('barcarena', 'queluz_e_belas'): 'A9 CREL, Queluz de Baixo',
    ('barcarena', 'massama_e_monte_abraao'): 'N117 / local roads',
    ('barcarena', 'cacem_e_sao_marcos'): 'N249-3 / Taguspark - Cacem roads',
    ('porto_salvo', 'rio_de_mouro'): 'local roads',
    ('porto_salvo', 'sao_domingos_de_rana'): 'A5 (Oeiras - Estoril), Taguspark - Trajouce',
    ('oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias', 'carcavelos_e_parede'): 'Linha de Cascais (rail), Marginal N6, A5',
    ('oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias', 'sao_domingos_de_rana'): 'local roads',
    ('carnaxide_e_queijas', 'alfragide'): 'IC17 CRIL / IC19 Buraca, A5 Alfragide junction',
    ('carnaxide_e_queijas', 'venteira'): 'Estrada da Outurela / Amadora roads',
    ('barcarena', 'venteira'): 'local roads',
}
for l in links:
    l['infrastructure'] = INFRA.get((l['from'], l['to']), 'roads')
links.append({'from': 'alges_linda_a_velha_e_cruz_quebrada_dafundo', 'to': 'campolide', 'to_name': 'Campolide',
              'to_municipality': 'Lisboa', 'kind': 'corridor',
              'infrastructure': 'A5 Autoestrada da Costa do Estoril (Miraflores - Monsanto - Duarte Pacheco); same corridor as Lisbon gw_a5_cascais',
              'geometry_source': 'not adjacent: A5 crosses Monsanto (Lisbon) between Miraflores and Campolide'})

# Lisbon corridor split by Oeiras parish (ESTIMATED; no INE mode-by-corridor table)
LIS_SPLIT = {
    'alges_linda_a_velha_e_cruz_quebrada_dafundo': {('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'belem'): 0.6, ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'campolide'): 0.4},
    'oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias': {('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'belem'): 0.5, ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'campolide'): 0.5},
    'carnaxide_e_queijas': {('carnaxide_e_queijas', 'benfica'): 0.5, ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'campolide'): 0.5},
    'porto_salvo': {('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'belem'): 0.2, ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'campolide'): 0.8},
    'barcarena': {('carnaxide_e_queijas', 'benfica'): 0.5, ('alges_linda_a_velha_e_cruz_quebrada_dafundo', 'campolide'): 0.5},
}
key = lambda l: (l['from'], l['to'])
for l in links:
    l['commuters_out_daily'] = 0.0
    l['commuters_in_daily'] = 0.0
for M in sorted(MODELLED):
    mlinks = [l for l in links if l['to_municipality'] == M]
    for p in IDS:
        out_pm = out_m[p].get(M, 0)
        in_pm = in_by_mun[M] * nonlocal_share[p]
        if M == 'Lisboa':
            wts = {k: v for k, v in LIS_SPLIT[p].items()}
        else:
            own = [l for l in mlinks if l['from'] == p]
            use = own or mlinks
            tot = sum(l['shared_border_m'] for l in use)
            wts = {key(l): l['shared_border_m'] / tot for l in use}
        for l in mlinks:
            wv = wts.get(key(l), 0.0)
            l['commuters_out_daily'] += out_pm * wv
            l['commuters_in_daily'] += in_pm * wv
for l in links:
    l['commuters_out_daily'] = float(round(l['commuters_out_daily']))
    l['commuters_in_daily'] = float(round(l['commuters_in_daily']))
    l['flow_source'] = ('commuters_out_daily: OFFICIAL INE Censos 2021 Oeiras-parish -> municipality employed flows (0011703); '
                        'commuters_in_daily: OFFICIAL municipality -> Oeiras total split by destination by ESTIMATED non-local job share; '
                        + ('assignment to Lisbon corridors by ESTIMATED per-parish split (rail/Marginal, A5, CRIL)' if l['to_municipality'] == 'Lisboa'
                           else 'assignment to links by shared border length (ESTIMATED)'))
for M in MODELLED:
    o = sum(l['commuters_out_daily'] for l in links if l['to_municipality'] == M)
    i = sum(l['commuters_in_daily'] for l in links if l['to_municipality'] == M)
    assert abs(o - sum(out_m[p].get(M, 0) for p in IDS)) <= 3, (M, o)
    assert abs(i - in_by_mun[M]) <= 3, (M, i)

line_pax_2024 = 37.59e6
metro_lines = [dict(name='Cascais', mode='rail',
                    parish_sequence=['oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias', 'alges_linda_a_velha_e_cruz_quebrada_dafundo'],
                    stations=['Oeiras', 'Santo Amaro', 'Paco de Arcos', 'Caxias', 'Cruz Quebrada', 'Alges'],
                    daily_ridership_est=int(round(line_pax_2024 / 365)),
                    source='CP Linha de Cascais 37.59 M passengers in 2024 (RTP, 2026) / 365, whole line Cais do Sodre - Cascais; stations by OSM point-in-polygon')]

# ---------------------------------------------------------------- climate (PVGIS)
pv = jl(RAW, 'pvgis_pvcalc_oeiras.json')
mr = jl(RAW, 'pvgis_mrcalc_oeiras.json')['outputs']['monthly']
Hm = defaultdict(list); Tm = defaultdict(list)
for r in mr:
    Hm[r['month']].append(r['H(h)_m']); Tm[r['month']].append(r['T2m'])

E_net_par = sum(E.values())
data = dict(
    meta=dict(
        description='Per-parish parameters and network topology for the municipality of Oeiras (DyadCity regional model)',
        assembled_by='data/oeiras_tools/build_oeiras.py (raw downloads in assets/raw/oeiras, gitignored)',
        schema='same as data/lisbon.json; additions listed in data/README_oeiras.md',
        sources=dict(
            parishes='INE Censos 2021: population 0011609, households 0012457, employed by place of work 0011703 (5 freguesias, CAOP 2013 units)',
            adjacency='oeiras_parish_adjacency.json (OSM admin_level=8 polygons, shared border > 25 m), 7 internal edges',
            centroids='oeiras_parish_centroids.json (area-weighted centroids of OSM polygons, sinusoidal equal-area areas)',
            elevation='oeiras_parish_elevation.json (Copernicus GLO-90 via Open-Meteo, ~200 m grid)',
            jobs='INE 2021 municipal workplace total (official) split by local workers (official) + 0.6 expert prior / 0.4 OSM workplace index (estimated)',
            electricity=f'DGEG 2023 provisional, consumption by municipality and CAE: Oeiras {E_TOT/1e3:.1f} GWh, traction CAE 49 {E_TRACTION/1e3:.1f} GWh kept at city level',
            water=f'INE/ERSAR 2023 water distributed per inhabitant, Oeiras {M3_PER_HAB} m3/yr',
            waste=f'INE 2021 urban waste collected per inhabitant, Oeiras {KG_HAB_YR:.0f} kg/yr',
            rooftop_pv=f'DGEG 2023 self-consumption {E_SELF/1e3:.2f} GWh (domestic {E_SELF_DOM/1e3:.2f}) x Lisbon ratio 1.006 MWp/GWh',
            commuters='INE Censos 2021 0011703: employed residents by municipality of work; in-commuters = all origins with workplace Oeiras',
            power='OSM power=substation operator=E-REDES 60/10 kV sites in Oeiras',
            climate='PVGIS 5.3 (SARAH3/ERA5) at 38.71 N, -9.27 E',
        ),
        assumptions=dict(
            hvac_share='0.15 of parish E_annual is space heating/cooling (as Lisbon)',
            f_out='f_out: Lisbon convention, sum(f_out x residents) = jobs - in_commuters (standalone Oeiras). f_out_regional: employed residents with a known workplace / population (unscaled, for the regional model)',
            battery='community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp',
            substations='4 E-REDES 60/10 kV sites from OSM (real) + 1 unnamed OSM substation in Carnaxide (unverified)',
            water_storage='total storage = 1 day of mean demand (Decreto Regulamentar 23/95 sizing rule), Santa Catarina fixed at its published 7,500 m^3',
            electricity_split='domestic by households, public lighting by area, other non-traction sectors by estimated jobs (deviates from Lisbon, which split by households/population/area and understates business districts)',
        ),
    ),
    city=dict(
        name='Oeiras', ine_code='1110', population=POP, households=HH, area_km2=round(AREA, 3),
        hvac_share=0.15, kg_per_capita_day=KG_DAY, pv_total_Wp=float(round(PV_TOT)),
        pv_range_Wp=[8.0e6, 18.0e6],
        E_total_MWh=round(E_TOT), E_traction_MWh=round(E_TRACTION), E_parishes_MWh=E_net_par,
        E_by_sector_MWh=dict(domestic=round(E_DOM), public_lighting=round(E_LIGHT), non_domestic=round(E_NONDOM), traction=round(E_TRACTION),
                             self_consumption=round(E_SELF)),
        water_L_per_capita_day=round(LPCD, 1), jobs_total=JOBS_TOTAL, resident_employed=EMP_MUN,
    ),
    parishes=parishes,
    edges=[list(e) for e in edges],
    boundary_links=links,
    power=dict(
        V_nom=10e3, substations=subs,
        substation_feeder=dict(length=500.0, n_parallel=40.0),
        edge_feeder=dict(detour=1.3, n_parallel=6.0),
        transmission_supply='REN Trajouce 220/60 kV (OSM way/144651478, Cascais) feeds the western 60 kV ring; eastern supply via Lisbon/Amadora. Not modelled (60 kV layer omitted as in Lisbon)',
    ),
    water=dict(sources=water_sources, reservoirs=reservoirs, trunk_R_per_km=10.0, edge_R_per_km=1000.0, detour=1.3,
               operator='SIMAS Oeiras e Amadora (retail), EPAL (bulk)'),
    mobility=dict(
        in_commuters=float(IN_TOTAL), out_commuting_total=float(JOBS_TOTAL - IN_TOTAL),
        out_commuters_other_municipalities=float(OUT_MUN),
        in_commuters_by_municipality=dict(sorted(in_by_mun.items(), key=lambda x: -x[1])[:15]),
        road_k=150.0, metro_k=300.0, metro_lines=metro_lines, gateways=gateways,
        roads_note='A5 (Lisbon - Cascais) crosses Alges/Carnaxide/OSJB/Porto Salvo; A9 CREL Estadio Nacional - Barcarena - Sintra; IC17 CRIL Alges - Buraca; Marginal N6 along the coast. No metro in Oeiras',
    ),
    waste=dict(
        plant=dict(id='tratolixo', name='Tratolixo, Ecoparque de Trajouce (Cascais)',
                   capacity_kg_s=round(2.55 * POP * KG_DAY / 86400, 2),
                   provenance='ESTIMATED: Oeiras share only, 2.55 x mean generation (Lisbon Valorsul ratio 23 kg/s : 9.0 kg/s). Tratolixo serves Cascais, Oeiras, Sintra and Mafra (~864k residents); in a regional model use one shared plant'),
        route_k_per_resident=0.00044,
    ),
    climate=dict(
        lat=38.71, lon=-9.27, source='PVGIS 5.3 MRcalc 2010-2020 (SARAH3) and PVcalc (optimal 34 deg, 14 % loss)',
        H_horizontal_kWh_m2_month=[round(sum(Hm[k]) / len(Hm[k]), 1) for k in range(1, 13)],
        T2m_C_month=[round(sum(Tm[k]) / len(Tm[k]), 1) for k in range(1, 13)],
        pv_yield_kWh_per_kWp=pv['outputs']['totals']['fixed']['E_y'],
    ),
)
with open(os.path.join(ROOT, 'data', 'oeiras.json'), 'w') as f:
    json.dump(data, f, indent=2, ensure_ascii=True, sort_keys=False)
    f.write('\n')

print('population', POP, 'households', HH, 'jobs', JOBS_TOTAL, 'in', IN_TOTAL, 'out', OUT_MUN, 'pool', POOL)
print('E total', E_TOT, 'parishes', E_net_par, 'PV MWp', PV_TOT / 1e6, 'L/day', LPCD, 'kg/day', KG_DAY)
for p in parishes:
    print(f"{p['id'][:30]:30s} pop {p['population']:6d} hh {p['households']:6d} jobs {p['jobs']:7.0f} E {p['E_annual_MWh']:7d} (lis {E_lisbon_method[p['id']]:7d}) Q {p['Q_daily_m3']:5d} z {p['z']:5.1f} {p['pressure_zone']:8s} {p['reservoir']} f_out {p['f_out']} f_reg {p['f_out_regional']} Pk {p['P_peak_Wp']}")
for r in reservoirs:
    print(r['id'], r['z_base'], r['capacity_m3'], r['serves'])
for g in gateways:
    print(g['id'], g['inflow_daily'], g['outflow_daily'])
for l in links:
    print(l['from'][:12], '->', l['to'], l['kind'], l.get('shared_border_m'), l['commuters_out_daily'], l['commuters_in_daily'])
