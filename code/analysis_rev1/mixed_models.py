"""Two-factor mixed-effects analysis of every RPF metric on the accepted cohort.

For each metric m the response is log m, so that an additive model means "the same relative
reduction at every PV level" and the PV x storage interaction asks exactly what the paper asks:
does the relative effect of storage depend on penetration? The phase-only time contains zeros and
grows with storage, so it is modelled on its own scale.

    y_jkn = mu + alpha_j + beta_k + (alpha beta)_jk + u_jn + v_jn E_k + eps_jkn

The network terms are indexed by PV level because the allocation is redrawn at each level, so one
seed is not one set of installations across PV. The interaction is tested three ways, in order of
decreasing assumptions: likelihood ratio between the full and additive ML fits; a permutation of
the PV labels within each network, on the curves centred per (network, PV); and the Friedman test
on the 100 kWh change of each network. The last two do not rely on the normal model.

    python mixed_models.py --data ../paper_dataset --out .
"""
import argparse
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd
import scipy.stats as st
import statsmodels.formula.api as smf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures"))
from figstyle import GENERATED, accepted_networks, load, network_level  # noqa: E402
from stats import boot_ci  # noqa: E402

PV = (5, 10, 20)
TOP = 100
N_PERM = 10000
PERM_SEED = 20261105
FLOOR_K = 0.5
# column -> (LaTeX symbol, modelled on the log scale)
METRICS = {
    "inv_time": (r"$\bar\tau_\varphi$", True),
    "agg": (r"$\tau_\Sigma$", True),
    "worst_phase": (r"$\tau_w$", True),
    "peak": (r"$\bar P^{\max}_\varphi$", True),
    "inv_kwh": (r"$\bar E^{+}_\varphi$", True),
    "energy_ratio": (r"$\bar\rho_\varphi$", True),
    "phase_only": (r"$\tau_{\mathrm{po}}$", False),
}


def cohort_table(data):
    trafo = load(data, "results_transformer")
    s = accepted_networks(network_level(trafo))
    dec = load(data, "results_decomposition")
    dec = dec[dec.campaign.isin(GENERATED)].copy()
    dec["network_id"] = dec.campaign.str[3] + dec.seed.astype(str)
    dec = dec[dec.network_id.isin(set(s.network_id))]
    g = dec.groupby(["solar", "storage", "network_id"])[["agg", "phase_only", "worst_phase"]].mean()
    d = s.merge(g.reset_index(), on=["solar", "storage", "network_id"])
    if len(d) != s.network_id.nunique() * len(PV) * d.storage.nunique():
        raise SystemExit("cohort table is not balanced")
    d["cell"] = d.network_id + "_" + d.solar.astype(str)
    d["Ek"] = d.storage / 100.0
    return d


def fit(formula, d, groups, re_formula=None, reml=False, vc=None):
    for method in ("lbfgs", "powell", "bfgs"):
        try:
            m = smf.mixedlm(formula, d, groups=d[groups], re_formula=re_formula,
                            vc_formula=vc).fit(reml=reml, method=method, maxiter=5000)
        except Exception:
            continue
        if np.isfinite(m.llf):
            return m
    raise SystemExit(f"no optimiser converged: {formula}")


def lrt(reduced, full, df):
    x = 2 * (full.llf - reduced.llf)
    return x, st.chi2.sf(max(x, 0.0), df)


def permutation_p(d, n=N_PERM):
    """Interaction statistic on centred curves, permuting PV labels inside each network."""
    w = d.pivot_table(index=["network_id", "solar"], columns="storage", values="y")
    y = w.to_numpy().reshape(d.network_id.nunique(), len(PV), -1)
    y = y - y.mean(axis=2, keepdims=True)

    def stat(a):
        m = a.mean(axis=0)
        return ((m - m.mean(axis=0, keepdims=True)) ** 2).sum()

    obs = stat(y)
    rng = np.random.default_rng(PERM_SEED)
    hits = 0
    nets = np.arange(y.shape[0])
    for _ in range(n):
        order = rng.permuted(np.tile(np.arange(len(PV)), (y.shape[0], 1)), axis=1)
        hits += stat(y[nets[:, None], order]) >= obs
    return (hits + 1) / (n + 1)


def one_metric(d, col, use_log):
    d = d.copy()
    # A metric can be exactly zero in some cells (no inversion left with a large battery at low PV).
    # The log then needs an offset: half the smallest positive value, a choice tested against 5x.
    off = FLOOR_K * d.loc[d[col] > 0, col].min() if use_log and (d[col] <= 0).any() else 0.0
    d["y"] = np.log(d[col] + off) if use_log else 100 * d[col]
    wide = d.pivot_table(index="network_id", columns=["solar", "storage"], values=col)
    if use_log:
        change = {p: 100 * (1 - wide[(p, TOP)] / wide[(p, 0)]) for p in PV}
    else:
        change = {p: 100 * (wide[(p, TOP)] - wide[(p, 0)]) for p in PV}
    r = dict(metric=col, log=use_log, n=int(d.network_id.nunique()))
    for p in PV:
        change[p] = change[p].replace([np.inf, -np.inf], np.nan)
        lo, hi = boot_ci(change[p].to_numpy())
        r[f"change_{p}"] = float(change[p].mean())
        r[f"change_{p}_lo"], r[f"change_{p}_hi"] = float(lo), float(hi)
        r[f"improved_{p}"] = int(((change[p] > 0) if use_log else (change[p] < 0)).sum())
        g = d[d.solar == p]
        m = fit("y ~ C(storage)", g, "network_id", reml=True)
        v = float(m.cov_re.iloc[0, 0])
        r[f"icc_{p}"] = v / (v + m.scale)
    ok = pd.concat(change, axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    r["n_friedman"], r["offset"] = int(len(ok)), float(off)
    r["friedman_p"] = float(st.friedmanchisquare(*[ok[p] for p in PV]).pvalue)
    r["wilcoxon_5v20_p"] = float(st.wilcoxon(ok[5] - ok[20]).pvalue)
    full = fit("y ~ C(solar) * C(storage)", d, "cell", "~Ek")
    add = fit("y ~ C(solar) + C(storage)", d, "cell", "~Ek")
    r["lrt_chi2"], r["lrt_p"] = lrt(add, full, 22)
    r["converged"] = bool(full.converged and add.converged)
    r["resid_var"] = float(full.scale)
    r["perm_p"] = float(permutation_p(d))
    # Is a network anything beyond its PV-level curves? A shared intercept on top of them.
    vc = {"pv": "0 + C(solar)"}
    nested = fit("y ~ C(solar) * C(storage)", d, "network_id", "1", vc=vc)
    only = fit("y ~ C(solar) * C(storage)", d, "cell")
    r["shared_var"] = float(nested.cov_re.iloc[0, 0])
    r["network_pv_var"] = float(nested.vcomp[0])
    r["shared_chi2"], _ = lrt(only, nested, 1)
    return r


def holm(p):
    p = np.asarray(p)
    order = np.argsort(p)
    out = np.empty(len(p))
    run = 0.0
    for i, k in enumerate(order):
        run = max(run, (len(p) - i) * p[k])
        out[k] = min(run, 1.0)
    return out


def pfmt(p):
    if p < 1e-4:
        return r"$<10^{-4}$"
    return f"${p:.4f}$" if p < 0.01 else f"${p:.3f}$"


def latex(rows):
    lines = []
    for r in rows:
        sym = METRICS[r["metric"]][0]
        cells = [f"{r[f'change_{p}']:+.1f} $[{r[f'change_{p}_lo']:.1f}, {r[f'change_{p}_hi']:.1f}]$"
                 if not r["log"] else
                 f"{r[f'change_{p}']:.1f} $[{r[f'change_{p}_lo']:.1f}, {r[f'change_{p}_hi']:.1f}]$"
                 for p in PV]
        icc = "/".join(f"{r[f'icc_{p}']:.2f}" for p in PV)
        lines.append(" & ".join([sym, *cells, pfmt(r["friedman_p"]),
                                 f"{r['lrt_chi2']:.1f}", icc]) + r" \\")
    return "\n".join(lines) + "\n\\bottomrule\n"   # inside the file: \input cannot precede it


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="../paper_dataset")
    ap.add_argument("--out", default=".")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    d = cohort_table(args.data)
    rows = []
    for col, (_, use_log) in METRICS.items():
        rows.append(one_metric(d, col, use_log))
        print(json.dumps(rows[-1]), flush=True)
    for r, h in zip(rows, holm([r["friedman_p"] for r in rows])):
        r["friedman_holm"] = float(h)
    with open(os.path.join(args.out, "mixed_models.json"), "w") as f:
        json.dump(rows, f, indent=1)
    with open(os.path.join(args.out, "tab_mixed_models.tex"), "w") as f:
        f.write(latex(rows))
    print("HOLM", [(r["metric"], round(r["friedman_holm"], 4)) for r in rows])


if __name__ == "__main__":
    main()
