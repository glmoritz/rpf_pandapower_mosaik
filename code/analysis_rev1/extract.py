"""Extract per-simulation RPF metrics for the paper's simulation campaigns.

For every converged simulation whose name starts with one of the given
campaign prefixes, pulls the transformer per-phase LV power and the household
PV / grid exchange from the DB and writes one cached parquet per simulation
under <out>/cache/. Re-running only fetches simulations not yet cached.
Then concatenates everything into <out>/trafo.parquet, <out>/decomp.parquet
and <out>/household.parquet.

Sign convention (as in the paper): transformer P > 0  <=>  LV -> MV export.
Household P_x_load > 0  <=>  import from the grid.

    python extract.py --out data --prefixes RevA-Paper RevB-Paper RevC-PPI RevC-PB
"""
import argparse
import os
import re
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

PHASES = ['a', 'b', 'c']
STEP_H = 0.25
# A step is inversion only above the power-flow tolerance (1e-8 MVA), in kW. At net zero the sign of
# P is numerical residue and differs between machines. P_sigma uses 3*EPS_KW: P_sigma > 3 eps implies
# some phase > eps, which keeps tau_any = tau_sigma + tau_po an identity.
EPS_KW = 1e-5
NAME_RE = re.compile(r'^(?P<campaign>.+)-Solar-(?P<solar>\d+)-Storage-(?P<storage>\d+)-seed(?P<seed>\d+)')


def db_url():
    e = os.environ
    return (f"postgresql://{e['POSTGRES_DB_USER']}:{e['POSTGRES_DB_PASSWORD']}"
            f"@{e['POSTGRES_DB_HOST']}:{e['POSTGRES_DB_PORT']}/{e['POSTGRES_DB_NAME']}")


def list_sims(engine, prefixes, expected_steps=None, min_seed=None, max_seed=None):
    """Converged simulations, one per scenario.

    A scenario can have several rows: it may have been run twice (e.g. the same
    file claimed by two workers). Some of those runs are truncated - killed
    part-way while still flagged converged - which leaves a short time series.
    That does not show up in the time fractions but silently corrupts every
    quantity summed over the horizon (inverted energy, peak). So we count the
    stored samples and keep, per scenario, the longest run.
    """
    # Two steps: one join counting every run hits the DB statement timeout while a campaign is writing.
    like = ' OR '.join(f"parameters->>'name' LIKE :p{i}" for i in range(len(prefixes)))
    q = text(f"""SELECT simulation_output_id AS sid, parameters->>'name' AS name
                 FROM building_power.simulation_outputs WHERE converged = true AND ({like})""")
    count = text("""SELECT v.simulation_id AS sid, count(t.value) AS n_steps
                    FROM building_power.simulation_variable v
                    JOIN building_power.simulation_timeseries t ON t.variable_id = v.variable_id
                    WHERE v.simulation_id = ANY(:s) AND v.element_type = 'transformer'
                      AND v.variable_name = 'P_a_lv[MW]' AND v.element_index = '0'
                    GROUP BY 1""")
    with engine.connect() as c:
        sims = pd.read_sql_query(q, c, params={f'p{i}': f'{p}-Solar-%' for i, p in enumerate(prefixes)})
        parsed = sims['name'].str.extract(NAME_RE)
        sims = pd.concat([sims, parsed], axis=1).dropna(subset=['solar'])
        if min_seed is not None:
            sims = sims[sims.seed.astype(int) >= min_seed]
        if max_seed is not None:
            sims = sims[sims.seed.astype(int) <= max_seed]
        ids = [int(i) for i in sims.sid]
        n = pd.concat([pd.read_sql_query(count, c, params={'s': ids[i:i + 50]})
                       for i in range(0, len(ids), 50)], ignore_index=True)
    sims = sims.merge(n, on='sid')
    sims = sims.astype({'solar': int, 'storage': int, 'seed': int, 'n_steps': int})
    sims = sims.sort_values('n_steps').drop_duplicates(['campaign', 'solar', 'storage', 'seed'], keep='last')
    full = expected_steps or sims['n_steps'].mode().iloc[0]
    short = sims[sims.n_steps < full]
    if len(short):
        print(f"dropping {len(short)} truncated run(s) (< {full} steps): "
              + ', '.join(f"{r['name']}={r['n_steps']}" for _, r in short.head(10).iterrows()), flush=True)
    return sims[sims.n_steps >= full]


def fetch(engine, sid, element_type, variables):
    q = text("""SELECT t.bucket, v.element_index, v.variable_name, t.value
                FROM building_power.simulation_timeseries t
                JOIN building_power.simulation_variable v ON t.variable_id = v.variable_id
                WHERE v.simulation_id = :sid AND v.element_type = :et
                  AND v.variable_name = ANY(:vars)""")
    with engine.connect() as c:
        return pd.read_sql_query(q, c, params={'sid': sid, 'et': element_type, 'vars': list(variables)})


def metrics_for_sim(row, cache_dir):
    path = os.path.join(cache_dir, f"{row['sid']}.parquet")
    if os.path.exists(path):
        return path
    engine = create_engine(db_url())
    key = {k: row[k] for k in ('campaign', 'solar', 'storage', 'seed')}
    trafo_rows, decomp_rows, hh_rows = [], [], []

    tr = fetch(engine, int(row['sid']), 'transformer', [f'P_{p}_lv[MW]' for p in PHASES])
    for eidx, g in tr.groupby('element_index'):
        wide = g.pivot_table(index='bucket', columns='variable_name', values='value').sort_index() * 1e3
        ph = {p: wide[f'P_{p}_lv[MW]'].to_numpy() for p in PHASES if f'P_{p}_lv[MW]' in wide}
        for p, x in ph.items():
            pos = x[x > EPS_KW]
            e_inv = float(pos.sum()) * STEP_H
            e_del = float(-x[x < 0].sum()) * STEP_H
            trafo_rows.append(dict(**key, trafo=eidx, phase=p,
                                   inv_time=float((x > EPS_KW).mean()),
                                   peak=float(x.max()) if len(pos) else 0.0,
                                   inv_kwh=e_inv,
                                   energy_ratio=e_inv / (e_inv + e_del) if e_inv + e_del > 0 else 0.0))
        if len(ph) == 3:
            X = np.vstack([ph[p] for p in PHASES])
            total = X.sum(axis=0)
            any_pos = (X > EPS_KW).any(axis=0)
            per_phase = (X > EPS_KW).mean(axis=1)
            decomp_rows.append(dict(**key, trafo=eidx,
                                    avg_phase=float(per_phase.mean()),
                                    worst_phase=float(per_phase.max()),
                                    agg=float((total > 3 * EPS_KW).mean()),
                                    phase_only=float((any_pos & (total <= 3 * EPS_KW)).mean())))

    hh = fetch(engine, int(row['sid']), 'householdproducer',
               ['PVPowerGeneration[MW]'] + [f'P_{p}_load[MW]' for p in PHASES])
    for eidx, g in hh.groupby('element_index'):
        wide = g.pivot_table(index='bucket', columns='variable_name', values='value').sort_index() * 1e3
        pv = float(wide.get('PVPowerGeneration[MW]', pd.Series(dtype=float)).sum()) * STEP_H
        imp = exp = 0.0
        for p in PHASES:
            col = f'P_{p}_load[MW]'
            if col in wide:
                x = wide[col].to_numpy()
                imp += float(x[x > 0].sum()) * STEP_H
                exp += float(-x[x < 0].sum()) * STEP_H
        hh_rows.append(dict(**key, hh=eidx, pv_kwh=pv, import_kwh=imp, export_kwh=exp))

    out = pd.concat([pd.DataFrame(trafo_rows).assign(kind='trafo'),
                     pd.DataFrame(decomp_rows).assign(kind='decomp'),
                     pd.DataFrame(hh_rows).assign(kind='household')], ignore_index=True)
    out.to_parquet(path + '.tmp')
    os.replace(path + '.tmp', path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--prefixes', nargs='+', required=True)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--min-seed', type=int, default=None, help='keep seeds >= this')
    ap.add_argument('--max-seed', type=int, default=None, help='keep seeds <= this')
    ap.add_argument('--expected-steps', type=int, default=None,
                    help='required number of stored steps (default: the most common value)')
    args = ap.parse_args()

    cache = os.path.join(args.out, 'cache')
    os.makedirs(cache, exist_ok=True)
    sims = list_sims(create_engine(db_url()), args.prefixes, args.expected_steps, args.min_seed, args.max_seed)
    if args.min_seed is not None:
        sims = sims[sims.seed >= args.min_seed]
    if args.max_seed is not None:
        sims = sims[sims.seed <= args.max_seed]
    todo = [r for r in sims.to_dict('records') if not os.path.exists(os.path.join(cache, f"{r['sid']}.parquet"))]
    print(f"{len(sims)} converged sims, {len(todo)} to fetch", flush=True)

    with ProcessPoolExecutor(args.workers) as ex:
        futs = [ex.submit(metrics_for_sim, r, cache) for r in todo]
        for i, f in enumerate(as_completed(futs), 1):
            f.result()
            if i % 50 == 0:
                print(f"  {i}/{len(todo)}", flush=True)

    sids = set(sims['sid'].astype(int))
    parts = [pd.read_parquet(os.path.join(cache, f)) for f in os.listdir(cache)
             if f.endswith('.parquet') and int(f.split('.')[0]) in sids]
    allr = pd.concat(parts, ignore_index=True)
    for kind in ('trafo', 'decomp', 'household'):
        allr[allr.kind == kind].dropna(axis=1, how='all').drop(columns='kind') \
            .to_parquet(os.path.join(args.out, f'{kind}.parquet'))
    print(allr.groupby(['kind', 'campaign']).size().to_string())


if __name__ == '__main__':
    main()
