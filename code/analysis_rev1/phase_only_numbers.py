"""Phase-only inversion in detail: the numbers of the paper that need the raw time series.

paper_numbers.py works from the per-scenario metrics; this reads the per-phase transformer time
series, the network PV series and the household time series of the cohort at 20 kW PV, with no
storage and with 100 kWh, and prints
  1. the day/night split of phase-only inversion (night = no PV generation in the network),
  2. phase-only inversion by transformer class (all single-phase households, a two-phase inverter,
     a two-phase installation behind a single-phase inverter),
  3. phase-only and aggregate inversion at several export thresholds,
  4. the Fig. 6 transformer: battery saturation during aggregate export, duration and size of
     its phase-only exports.
Thresholds follow extract.py: a phase exports if P > EPS_KW, the aggregate if the sum > 3 EPS_KW.
Reads only the published dataset.

    python phase_only_numbers.py --data <dataset dir> > phase_only_numbers.txt
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'figures')]
from fig_trafo_composition import fed_buses, network_graph, under  # noqa: E402

CAMPAIGN = 'RevJ-Smooth'
SOLAR, STORAGE = 20, (0, 100)
EPS_KW = 1e-5                              # extract.EPS_KW
THRESHOLDS_KW = (EPS_KW, 0.01, 0.1, 0.5)   # phase export threshold; the aggregate uses 3x
FIG6 = (62186, '4')
FULL = 0.99                                # a battery counts as full at 99 % of its capacity


def ci(x, scale=100, nd=1):
    x = pd.Series(x).dropna()
    m, h = x.mean(), 1.96 * x.std(ddof=1) / np.sqrt(len(x))
    return f"{scale*m:.{nd}f} [{scale*(m-h):.{nd}f}, {scale*(m+h):.{nd}f}]"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data', required=True)
    D = ap.parse_args().data

    ts = pd.read_parquet(os.path.join(D, 'timeseries_transformer', f'campaign={CAMPAIGN}.parquet'),
                         filters=[('solar', '==', SOLAR), ('storage', 'in', list(STORAGE))])
    ts['transformer'] = ts.transformer.astype(str)
    pv = pd.read_parquet(os.path.join(D, 'timeseries_pv', f'campaign={CAMPAIGN}.parquet'),
                         filters=[('solar', '==', SOLAR)])
    night = pv.loc[pv.pv_mw <= 1e-9, ['seed', 'bucket']]
    ts['night'] = pd.MultiIndex.from_frame(ts[['seed', 'bucket']]).isin(
        pd.MultiIndex.from_frame(night[['seed', 'bucket']]))
    print('cohort networks', ts.seed.nunique(), 'transformers', ts.groupby(['seed', 'transformer']).ngroups,
          'night steps per network', night.groupby('seed').size().unique())

    P = ts[['p_a_mw', 'p_b_mw', 'p_c_mw']].to_numpy(dtype='float64') * 1e3
    S, pmax = P.sum(1), P.max(1)
    cols = {}
    for th in THRESHOLDS_KW:
        agg = S > 3 * th
        cols[f'agg_{th:g}'] = agg
        cols[f'po_{th:g}'] = (P > th).any(1) & ~agg
    po0 = cols[f'po_{EPS_KW:g}']
    cols['po_night'] = po0 & ts.night.to_numpy()
    cols['agg_night'] = cols[f'agg_{EPS_KW:g}'] & ts.night.to_numpy()
    X = pd.concat([ts[['seed', 'transformer', 'storage']], pd.DataFrame(cols, index=ts.index)], axis=1)
    R = X.groupby(['storage', 'seed', 'transformer']).mean()
    N = R.groupby(['storage', 'seed']).mean()          # network level, as in the paper's tables

    print('\n== 1. day/night split, cohort mean [95% CI], % of horizon')
    for e in STORAGE:
        n = N.loc[e]
        print(f'E={e}: tau_po {ci(n[f"po_{EPS_KW:g}"])}  of which night {ci(n.po_night)}  '
              f'tau_sigma at night {ci(n.agg_night, nd=3)}')
    n0, n1 = N.loc[0], N.loc[100]
    print('night share of tau_po at E100', f'{100*n1.po_night.sum()/n1[f"po_{EPS_KW:g}"].sum():.1f}%')

    print('\n== 2. by transformer class, mean over transformers, % of horizon')
    line, trafo, hh = (pd.read_parquet(os.path.join(D, f'{t}.parquet'))
                       for t in ('lines', 'transformers', 'households'))
    rows = []
    for seed in sorted(ts.seed.unique()):
        network = f'medium_test_network_seed_{seed}'
        g = network_graph(line, network)
        for t in trafo[trafo.network == network].itertuples():
            h = under(hh, CAMPAIGN, seed, fed_buses(g, int(t.lv_bus)))
            mism = int(((h.installation_type == '2ph') & (h.inverter_type == '1ph')).sum())
            inv2 = int((h.inverter_type == '2ph').sum())
            rows.append(dict(seed=seed, transformer=str(t.trafo_id), households=len(h),
                             cls='2ph installation, 1ph inverter' if mism else
                                 ('2ph inverter' if inv2 else 'all 1ph')))
    C = pd.DataFrame(rows)
    W = R.reset_index().merge(C, on=['seed', 'transformer'])
    k = f'po_{EPS_KW:g}'
    tab = W.groupby(['cls', 'storage']).agg(transformers=(k, 'size'), tau_po=(k, 'mean'),
                                            night=('po_night', 'mean'))
    tab[['tau_po', 'night']] *= 100
    print(tab.round(1).to_string())
    share = C.cls.value_counts(normalize=True) * 100
    print('share of transformers', share.round(1).to_dict())
    w1 = W[W.storage == 100]
    print('share of night tau_po at E100 by class',
          (100 * w1.groupby('cls').po_night.sum() / w1.po_night.sum()).round(1).to_dict())

    print('\n== 3. thresholds, cohort mean [95% CI], % of horizon')
    for th in THRESHOLDS_KW:
        print(f'phase export > {1e3*th:g} W: tau_po E0 {ci(n0[f"po_{th:g}"])} -> E100 {ci(n1[f"po_{th:g}"])}'
              f'   tau_sigma E0 {ci(n0[f"agg_{th:g}"])} -> E100 {ci(n1[f"agg_{th:g}"])}')
    big = pmax[po0 & (ts.storage == 100).to_numpy()]
    print('E100 largest exporting phase during phase-only steps, kW: median', round(float(np.median(big)), 3),
          'p90', round(float(np.percentile(big, 90)), 3))
    m2 = W[(W.storage == 100) & (W.cls == '2ph inverter')]
    print('2ph-inverter transformers, E100 tau_po median', round(100 * m2[k].median(), 1), 'n', len(m2))

    print('\n== 4. Fig. 6 transformer: network %d, transformer %s, E100' % FIG6)
    seed, tr = FIG6
    t = ts[(ts.seed == seed) & (ts.transformer == tr) & (ts.storage == 100)].set_index('bucket').sort_index()
    p = t[['p_a_mw', 'p_b_mw', 'p_c_mw']].astype('float64') * 1e3
    s = p.sum(1)
    agg = s > 3 * EPS_KW
    po = (p > EPS_KW).any(axis=1) & ~agg
    hs = C[(C.seed == seed) & (C.transformer == tr)]
    print('households', int(hs.households.iloc[0]), 'class', hs.cls.iloc[0])
    run = pd.read_parquet(os.path.join(D, 'households_run_e100.parquet'))
    run = run[(run.campaign == f'{CAMPAIGN}-E100') & (run.seed == seed)].set_index('bus_id').storage_kwh
    soc = pd.read_parquet(os.path.join(D, 'timeseries_household', f'campaign={CAMPAIGN}.parquet'),
                          filters=[('seed', '==', seed), ('solar', '==', SOLAR), ('storage', '==', 100)])
    g = network_graph(line, f'medium_test_network_seed_{seed}')
    row = trafo[(trafo.network == f'medium_test_network_seed_{seed}') & (trafo.trafo_id.astype(str) == tr)]
    buses = sorted(under(hh, CAMPAIGN, seed, fed_buses(g, int(row.lv_bus.iloc[0]))).bus_id)
    soc = soc[soc.bus_id.isin(buses)].pivot(index='bucket', columns='bus_id', values='soc_mwh') * 1e3
    full = soc.div(run.reindex(soc.columns)) >= FULL
    print('buses', buses, 'capacity kWh', run.reindex(buses).round(2).to_dict())
    print('aggregate-export steps', int(agg.sum()), 'with at least one battery full',
          f'{100*full.loc[agg[agg].index].any(axis=1).mean():.1f}%')
    x = p[po]
    e = x.clip(lower=0).max(axis=1)
    print(f'phase-only {100*po.mean():.1f}% of the horizon; steps by exporting phase',
          (x > EPS_KW).idxmax(axis=1).str[2].value_counts().to_dict())
    print(f'export kW median {e.median():.3f} p90 {e.quantile(.9):.3f};',
          f'|P_sum| median during phase-only {s[po].abs().median():.3f} kW')


if __name__ == '__main__':
    main()
