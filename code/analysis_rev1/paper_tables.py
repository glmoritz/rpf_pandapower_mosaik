"""Emit the revised paper's tables as LaTeX, straight from the extracted data.

Numbers in the manuscript are never typed by hand: this prints the table bodies and the few
in-text values, so a re-run of the campaign updates the paper by re-running this script.

    python paper_tables.py --data ~/duilio/analysis_data > tables.tex
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats as st

GEN = ["RevJ-Smooth"]          # the generated cohort (paper physics, stall fix)
MODES = {'RevJ-Paper': 'Equal sharing (deployed inverters)',
         'RevJ-PPI': 'Independent per-phase control',
         'RevJ-PB': 'Phase-balancing control'}
# The two per-phase laws are reported as one row: they coincide in the cell the table shows (see
# table_control_modes), so printing them twice would present the same result as if it were two.
PAIR = ('RevJ-PPI', 'RevJ-PB')
# The paper reports only independent per-phase control (the PB campaign stays in the dataset and
# its agreement with PPI is still printed as a comment line).
PAIR_LABEL = MODES['RevJ-PPI']


def seed_level(trafo, campaigns, network_id=True):
    d = trafo[trafo.campaign.isin(campaigns)].copy()
    if network_id:                       # a seed of RevA and of RevB are different networks
        d['seed'] = d.campaign.str[3] + d.seed.astype(str)
    return d.groupby(['solar', 'storage', 'seed'])[st.METRICS].mean().reset_index()


def ci(x, scale=1.0, nd=1):
    lo, hi = st.boot_ci(x)
    return f"{x.mean()*scale:.{nd}f} [{lo*scale:.{nd}f}, {hi*scale:.{nd}f}]"


def table_baseline(s):
    print("% --- Table: baseline (E_bat = 0), generated cohort")
    rows = {'Inversion time fraction $\\bar\\tau_\\varphi$ (\\%)': ('inv_time', 100, 1),
            'Peak inversion $\\bar P^{\\max}_\\varphi$ (\\unit{\\kilo\\watt})': ('peak', 1, 2),
            'Inverted energy $\\bar E^{+}_\\varphi$ (\\unit{\\kilo\\watt\\hour})': ('inv_kwh', 1, 0),
            'Inverted energy ratio $\\bar\\rho_\\varphi$ (\\%)': ('energy_ratio', 100, 1)}
    b = s[s.storage == 0]
    for label, (m, sc, nd) in rows.items():
        cells = [ci(b[b.solar == pv][m], sc, nd) for pv in (5, 10, 20)]
        print(f"{label} & {' & '.join(cells)} \\\\")
    print(f"% n = {[int((b.solar==pv).sum()) for pv in (5,10,20)]} networks")


def table_reductions(s):
    print("\n% --- Table: paired reductions vs each network's own E_bat = 0")
    sc = st.complete_seeds(s)        # a no-op on the accepted cohort; kept as a guard
    base = sc[sc.storage == 0].set_index(['solar', 'seed'])[st.METRICS]
    for storage in sorted(sc[sc.storage > 0].storage.unique()):
        cells = []
        for pv in (5, 10, 20):
            g = sc[(sc.solar == pv) & (sc.storage == storage)].set_index(['solar', 'seed'])
            red = 1 - g[st.METRICS] / base.loc[g.index]
            cells += [ci(red['inv_time'], 100), ci(red['inv_kwh'], 100)]
        print(f"{storage:g} & {' & '.join(cells)} \\\\")


def table_decomposition(decomp, campaigns, network_id=True, accepted=None):
    print("\n% --- Table: aggregate vs phase-only, generated cohort")
    d = decomp[decomp.campaign.isin(campaigns)].copy()
    if network_id:
        d['seed'] = d.campaign.str[3] + d.seed.astype(str)
    if accepted is not None:
        d = d[d.seed.isin(accepted)]
    g = d.groupby(['solar', 'storage', 'seed'])[['avg_phase', 'worst_phase', 'agg', 'phase_only']].mean().reset_index()
    g['any_phase'] = g['agg'] + g['phase_only']
    g['po_share'] = g.phase_only / g.any_phase.replace(0, np.nan)
    rows = [('Per-phase inversion time $\\bar\\tau_\\varphi$ (\\%)', 'avg_phase'),
            ('Worst-phase inversion time $\\tau_w$ (\\%)', 'worst_phase'),
            ('Aggregate inversion time $\\tau_\\Sigma$ (\\%)', 'agg'),
            ('Phase-only inversion time $\\tau_{\\mathrm{po}}$ (\\%)', 'phase_only'),
            ('Any-phase export time $\\tau_{\\mathrm{any}}$ (\\%)', 'any_phase'),
            ('Phase-only share $s_{\\mathrm{po}}$ (\\%)', 'po_share')]
    for label, col in rows:
        cells = [ci(g[(g.solar == 20) & (g.storage == e)][col], 100) for e in (0, 100)]
        print(f"{label} & {' & '.join(cells)} \\\\")


def table_xi(hh, campaigns, network_id=True, accepted=None):
    print("\n% --- xi (storage-invariant), per PV level")
    h = hh[(hh.campaign.isin(campaigns)) & (hh.storage == 0)].copy()
    if network_id:
        h['seed'] = h.campaign.str[3] + h.seed.astype(str)
    if accepted is not None:
        h = h[h.seed.isin(accepted)]
    h['cons'] = h.import_kwh + h.pv_kwh - h.export_kwh
    h['R'] = h.pv_kwh / h.cons.clip(lower=0.1)
    per = h.groupby(['solar', 'seed']).apply(lambda g: (g.R > 1).mean(), include_groups=False).rename('xi').reset_index()
    for pv in (5, 10, 20):
        g = per[per.solar == pv]
        print(f"% PV {pv:>2} kW: xi = {ci(g.xi, 100)} (n={len(g)}, range {100*g.xi.min():.0f}-{100*g.xi.max():.0f}%)")


def table_control_modes(decomp):
    print("\n% --- Table: inverter control modes, PV 20 kW, E_bat = 100 kWh (paired by network)")
    # The one table that does NOT use the accepted cohort, and the paper says so. These three
    # campaigns re-simulate one network set under three control laws and convergence differs by
    # law: only two seeds solve every scenario of all three, too few to compare on. So this table
    # pairs on the networks that converged in the cell being compared, and prints that n.
    def cell(camp):
        d = decomp[(decomp.campaign == camp) & (decomp.solar == 20) & (decomp.storage == 100)]
        g = d.groupby('seed')[['avg_phase', 'agg', 'phase_only']].mean()
        g['po_share'] = g.phase_only / (g['agg'] + g.phase_only).replace(0, np.nan)
        return g

    # How far apart the two per-phase laws actually are, measured before they are merged.
    a, b = (cell(c) for c in PAIR)
    common = a.index.intersection(b.index)
    gap = {c: float((a.loc[common, c] - b.loc[common, c]).abs().max())
           for c in ('avg_phase', 'agg', 'phase_only', 'po_share')}
    print(f"% {PAIR[0]} vs {PAIR[1]} over {len(common)} networks: largest difference per column "
          + ", ".join(f"{k} {100*v:.3f} pp" for k, v in gap.items()))

    for camp, label in MODES.items():
        if camp == PAIR[1]:
            continue                       # merged into the row above
        g = cell(camp)
        if camp == PAIR[0]:
            label = PAIR_LABEL
        print(f"{label} & {ci(g.avg_phase,100)} & {ci(g['agg'],100)} & "
              f"{ci(g.phase_only,100)} & {ci(g.po_share,100)} \\\\")
        print(f"% {camp}: n = {len(g)} networks in this cell")
    ref = decomp[(decomp.campaign == 'RevJ-Paper') & (decomp.solar == 20) & (decomp.storage == 100)].groupby('seed').phase_only.mean()
    for camp in ('RevJ-PPI', 'RevJ-PB'):
        alt = decomp[(decomp.campaign == camp) & (decomp.solar == 20) & (decomp.storage == 100)].groupby('seed').phase_only.mean()
        j = pd.concat([ref.rename('a'), alt.rename('b')], axis=1).dropna()
        d = 100 * (j.a - j.b)
        lo, hi = st.boot_ci(d)
        print(f"% {camp}: paired reduction of tau_po = {d.mean():.2f} pp [{lo:.2f}, {hi:.2f}], "
              f"n={len(j)}, networks with zero change = {(d.abs()<1e-9).sum()}")


def table_eulv(trafo, decomp, hh):
    print("\n% --- Table: IEEE European LV feeder")
    s = seed_level(trafo, ['RevJ-EULV'], network_id=False)
    sc = st.accepted_seeds(s)
    base = sc[sc.storage == 0].set_index(['solar', 'seed'])[st.METRICS]
    for pv in (5, 10, 20):
        b = sc[(sc.solar == pv) & (sc.storage == 0)]
        g = sc[(sc.solar == pv) & (sc.storage == 100)].set_index(['solar', 'seed'])
        red = 1 - g[st.METRICS] / base.loc[g.index]
        d = decomp[(decomp.campaign == 'RevJ-EULV') & (decomp.solar == pv)]
        dd = d.groupby(['storage', 'seed'])[['agg', 'phase_only']].mean().reset_index()
        dd['po_share'] = dd.phase_only / (dd['agg'] + dd.phase_only).replace(0, np.nan)
        s0 = dd[dd.storage == 0].po_share
        s100 = dd[dd.storage == 100].po_share
        print(f"{pv} & {ci(b.inv_time,100)} & {ci(red['inv_time'],100)} & {ci(red['inv_kwh'],100)} & "
              f"{ci(s0,100)} & {ci(s100,100)} \\\\")
    table_xi(hh, ['RevJ-EULV'], network_id=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    a = ap.parse_args()
    # the published dataset names them results_*; extract.py's own output uses the short names
    def read(pub, raw):
        f = os.path.join(a.data, f'{pub}.parquet')
        return pd.read_parquet(f if os.path.exists(f) else os.path.join(a.data, f'{raw}.parquet'))
    trafo = read('results_transformer', 'trafo')
    decomp = read('results_decomposition', 'decomp')
    hh = read('results_household', 'household')

    s = seed_level(trafo, GEN)
    acc = st.accepted_seeds(s)
    keep = set(acc.seed)
    print(f"% accepted cohort: {len(keep)} networks, each converged in every scenario of the "
          f"sweep (of {s.seed.nunique()} drawn)")
    print(f"% accepted seeds: {sorted(keep)}")
    table_baseline(acc)
    table_reductions(acc)
    table_decomposition(decomp, GEN, accepted=keep)
    table_xi(hh, GEN, accepted=keep)
    table_control_modes(decomp)
    table_eulv(trafo, decomp, hh)


if __name__ == '__main__':
    main()
