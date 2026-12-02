"""Paired statistics for the paper's simulation campaigns (reads extract.py output).

Unit of replication = seed (one network + one load/PV/phase draw). Every metric
is first averaged over the transformer-phase pairs of a simulation, so each
(campaign, solar, storage, seed) contributes one value. Because all storage
levels of a (campaign, solar, seed) share identical inputs, reductions are
computed per seed against that seed's own E_bat = 0 run (paired design).

    python stats.py --data data --campaign RevA-Paper [--compare RevC-PB ...]
"""
import argparse
import os

import numpy as np
import pandas as pd
from scipy import stats as st

BOOT_SEED = 20260922
METRICS = ['inv_time', 'peak', 'inv_kwh', 'energy_ratio']


def boot_ci(x, n=10000, alpha=0.05):
    """Percentile bootstrap CI of the mean, reproducible independently of call order.

    The generator is created here rather than drawn from a module-level stream: with a shared
    stream the interval returned for a given set of numbers depended on how many bootstraps had
    been run before it, so adding a row to a table silently moved the confidence intervals of
    every row after it. Published intervals have to be the same on every re-run.
    """
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return (np.nan, np.nan)
    rng = np.random.default_rng(BOOT_SEED)
    means = rng.choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return tuple(np.quantile(means, [alpha / 2, 1 - alpha / 2]))


def fmt(x, lo, hi, scale=1.0, nd=1):
    return f"{x * scale:.{nd}f} [{lo * scale:.{nd}f}, {hi * scale:.{nd}f}]"


def accepted_seeds(df):
    """Seeds that converged in every scenario of the sweep: the accepted cohort.

    A network is drawn from its seed and kept only if it solves at every PV level and every storage
    capacity; one that does not is replaced by another draw. The cohort is therefore one
    population whose size does not change with PV, which is what separates it from
    complete_seeds(): that one rebuilds the panel inside each PV level and so reports a different
    n at each, which is what the paper used to do.
    """
    cells = len(df[['solar', 'storage']].drop_duplicates())
    have = df.groupby('seed').apply(
        lambda g: len(g[['solar', 'storage']].drop_duplicates()), include_groups=False)
    return df[df.seed.isin(have[have == cells].index)]


def complete_seeds(df, keys=('solar',)):
    """Keep only seeds that converged at every storage level (balanced panel)."""
    n_st = df.groupby(list(keys))['storage'].nunique()
    cnt = df.groupby(list(keys) + ['seed'])['storage'].nunique().reset_index()
    cnt = cnt.merge(n_st.rename('n_st').reset_index(), on=list(keys))
    ok = cnt[cnt.storage == cnt.n_st][list(keys) + ['seed']]
    return df.merge(ok, on=list(keys) + ["seed"])


def seed_level(trafo, campaign):
    d = trafo[trafo.campaign == campaign]
    return d.groupby(['solar', 'storage', 'seed'])[METRICS].mean().reset_index()


def baseline_table(s):
    print("\n== Baseline (E_bat = 0): mean [95% bootstrap CI] across seeds ==")
    for solar, g in s[s.storage == 0].groupby('solar'):
        cells = [f"n={len(g)}"]
        for m, sc, nd in [('inv_time', 100, 1), ('peak', 1, 2), ('inv_kwh', 1, 1), ('energy_ratio', 100, 1)]:
            cells.append(f"{m}={fmt(g[m].mean(), *boot_ci(g[m]), sc, nd)}")
        print(f"  PV {solar:>2} kW  " + '  '.join(cells))


def paired_reductions(s):
    s = complete_seeds(s)
    base = s[s.storage == 0].set_index(['solar', 'seed'])[METRICS]
    rows = []
    for (solar, storage), g in s[s.storage > 0].groupby(['solar', 'storage']):
        g = g.set_index(['solar', 'seed'])
        red = 1 - g[METRICS] / base.loc[g.index]
        row = dict(solar=solar, storage=storage, n=len(g))
        for m in METRICS:
            r = red[m].to_numpy()
            lo, hi = boot_ci(r)
            p = st.wilcoxon(r).pvalue if np.any(r != 0) and len(r) > 5 else np.nan
            row.update({f'{m}_red': r.mean(), f'{m}_lo': lo, f'{m}_hi': hi, f'{m}_p': p})
        rows.append(row)
    t = pd.DataFrame(rows)
    print("\n== Paired reductions vs each seed's own E_bat = 0 (mean [95% CI], %) ==")
    for _, r in t.iterrows():
        print(f"  PV {r.solar:>2} E {r.storage:>3} n={r.n:>2}  "
              f"d_tau={fmt(r.inv_time_red, r.inv_time_lo, r.inv_time_hi, 100)} (p={r.inv_time_p:.1e})  "
              f"d_E+={fmt(r.inv_kwh_red, r.inv_kwh_lo, r.inv_kwh_hi, 100)}  "
              f"d_Pmax={fmt(r.peak_red, r.peak_lo, r.peak_hi, 100)}")
    return t


def monotonicity(s):
    """For consecutive storage levels, share of seeds whose metric got WORSE."""
    s = complete_seeds(s)
    print("\n== Monotonicity: seeds with an increase between consecutive storage levels ==")
    for solar, g in s.groupby('solar'):
        w = g.pivot_table(index='seed', columns='storage', values='inv_time')
        levels = list(w.columns)
        worse = []
        for a, b in zip(levels[:-1], levels[1:]):
            d = w[b] - w[a]
            n_up = int((d > 1e-9).sum())
            if n_up:
                worse.append(f"{a}->{b}: {n_up}/{len(d)} (max +{100 * d.max():.2f} pp)")
        print(f"  PV {solar:>2} kW  " + ('; '.join(worse) if worse else 'strictly non-increasing for every seed'))


def decomposition(decomp, campaign):
    d = decomp[decomp.campaign == campaign]
    s = d.groupby(['solar', 'storage', 'seed'])[['avg_phase', 'worst_phase', 'agg', 'phase_only']].mean().reset_index()
    # Any-phase export time splits exactly into aggregate export (P_sum > 0 implies
    # some phase exports) and phase-only export, so this share is bounded by 1.
    # The submitted paper divided by the mean per-phase fraction instead, which
    # is not a share (it exceeded 100% in some cells; R1 comment on Table 6).
    s['any_phase'] = s['agg'] + s['phase_only']
    s['po_share'] = s.phase_only / s.any_phase.replace(0, np.nan)
    print("\n== Aggregate vs phase-only inversion (mean [95% CI] across seeds, %) ==")
    for (solar, storage), g in s[s.storage.isin([0, 100])].groupby(['solar', 'storage']):
        print(f"  PV {solar:>2} E {storage:>3} n={len(g):>2}  "
              + '  '.join(f"{c}={fmt(g[c].mean(), *boot_ci(g[c]), 100)}"
                          for c in ['avg_phase', 'any_phase', 'agg', 'phase_only', 'po_share']))


def structural_exporters(hh, campaign):
    """R_i from the E_bat = 0 run: there consumption = import + PV - export exactly,
    and it is the same household load for every storage level of the seed."""
    h = hh[(hh.campaign == campaign) & (hh.storage == 0)].copy()
    h['cons'] = h.import_kwh + h.pv_kwh - h.export_kwh
    h['R'] = h.pv_kwh / h.cons.clip(lower=0.1)
    per_seed = h.groupby(['solar', 'seed']).apply(
        lambda g: pd.Series({'xi': (g.R > 1).mean()}), include_groups=False).reset_index()
    print("\n== Structural exporters xi = share of households with R_i > 1 (storage-invariant) ==")
    for solar, g in per_seed.groupby('solar'):
        print(f"  PV {solar:>2} kW  xi={fmt(g.xi.mean(), *boot_ci(g.xi), 100)}  "
              f"(range {100 * g.xi.min():.0f}-{100 * g.xi.max():.0f}%, n={len(g)})")
    return h[['solar', 'seed', 'hh', 'R']]


def compare_campaigns(trafo, decomp, ref, others):
    """Paired across campaigns: same seed, same inputs, different inverter control."""
    keys = ['solar', 'storage', 'seed']
    a = decomp[decomp.campaign == ref].groupby(keys)[['avg_phase', 'phase_only']].mean()
    for o in others:
        b = decomp[decomp.campaign == o].groupby(keys)[['avg_phase', 'phase_only']].mean()
        j = a.join(b, lsuffix='_ref', rsuffix='_alt', how='inner').reset_index()
        print(f"\n== {o} vs {ref} (paired by seed): change in per-phase and phase-only inversion, pp ==")
        for (solar, storage), g in j[j.storage.isin([0, 50, 100])].groupby(['solar', 'storage']):
            dp = g.avg_phase_alt - g.avg_phase_ref
            dpo = g.phase_only_alt - g.phase_only_ref
            print(f"  PV {solar:>2} E {storage:>3} n={len(g):>2}  "
                  f"d_tau={fmt(dp.mean(), *boot_ci(dp), 100, 2)}  d_tau_po={fmt(dpo.mean(), *boot_ci(dpo), 100, 2)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--campaign', required=True)
    ap.add_argument('--compare', nargs='*', default=[])
    args = ap.parse_args()
    trafo = pd.read_parquet(os.path.join(args.data, 'trafo.parquet'))
    decomp = pd.read_parquet(os.path.join(args.data, 'decomp.parquet'))
    hh = pd.read_parquet(os.path.join(args.data, 'household.parquet'))

    s = seed_level(trafo, args.campaign)
    print(f"# {args.campaign}: {len(s)} converged simulations, {s.seed.nunique()} seeds")
    baseline_table(s)
    paired_reductions(s)
    monotonicity(s)
    decomposition(decomp, args.campaign)
    structural_exporters(hh, args.campaign)
    if args.compare:
        compare_campaigns(trafo, decomp, args.campaign, args.compare)


if __name__ == '__main__':
    main()
