"""Composition shift of RPF on one transformer: what storage removes and what it leaves.

Three panels over the first week of one scenario, as the paper's Fig. 6:
  (a) the aggregate signal with storage (solid) against the no-storage reference (dotted),
      with the aggregate-inversion windows of the storage case shaded;
  (b) the three phases of the storage case with the same windows repeated, so the spikes that
      fall outside them are the phase-only inversion events;
  (c) the state of charge of each household battery under that transformer, coloured by the
      phase of its inverter, so that a full battery is not averaged away by the others.

Reads only the published dataset. By default it draws the paper's transformer (network 62186,
transformer 4); --campaign/--seed/--transformer select another, and --pick the transformer with
the largest phase-only inversion time in the cohort among those feeding at least MIN_HOUSEHOLDS
households.

    python fig_trafo_composition.py --data ../../paper_dataset
"""
import os

import matplotlib.transforms as mtransforms
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from figstyle import GENERATED, accepted_networks, cli, load, network_level, save

STEP_H = 0.25
DAYS = 7
STORAGE_KWH = 100
SOLAR_KW = 20
MIN_HOUSEHOLDS = 4
# The paper's Fig. 6: a transformer feeding three households, one with a two-phase inverter, whose
# phase-only inversion time (65.8 %) is close to the median of that class of transformer.
PAPER_SEED, PAPER_TRANSFORMER = 62186, "4"
IMPORT_CLIP_KW = 2.5
BAND = dict(color="#D62728", alpha=0.12, linewidth=0)
PHASE_COLOURS = {"a": "#4477AA", "b": "#EE7733", "c": "#117733"}


def partitioned(data, name, campaign):
    return pd.read_parquet(os.path.join(data, name, f"campaign={campaign}.parquet"))


def network_graph(line, network):
    g = nx.Graph()
    g.add_edges_from(line[line.network == network][["from_bus", "to_bus"]]
                     .itertuples(index=False, name=None))
    return g


def fed_buses(g, lv_bus):
    return nx.node_connected_component(g, lv_bus) if lv_bus in g else {lv_bus}


def under(hh, campaign, seed, fed):
    """The households of one scenario sitting on a given set of buses.

    The campaign is part of the filter: the same seed is the same network in every campaign, but
    the households drawn onto it are not, so dropping it would mix two networks and give bus_id a
    duplicate entry in the capacity lookup below.
    """
    return hh[(hh.campaign == campaign) & (hh.seed == seed)
              & (hh.solar_kw == SOLAR_KW) & (hh.bus_id.isin(fed))]


def pick(data, min_households=MIN_HOUSEHOLDS):
    """The (campaign, seed, transformer) whose composition shift is strongest.

    Transformers feeding fewer than ``min_households`` households are skipped. The unconstrained
    maximum lands on a single-household LV feeder, where the phases sit within a few hundred watts
    of zero and panel (c) averages one battery: the metric is largest exactly where the figure
    illustrates least.
    """
    d = load(data, "results_decomposition")
    d = d[d.campaign.isin(GENERATED) & (d.solar == SOLAR_KW) & (d.storage == STORAGE_KWH)]
    # Same population as the paper's tables: a network outside the cohort must not be the example.
    cohort = set(accepted_networks(network_level(load(data, "results_transformer"))).network_id)
    d = d[(d.campaign.str[3] + d.seed.astype(str)).isin(cohort)]
    if d.empty:
        raise SystemExit(f"no {SOLAR_KW} kW / {STORAGE_KWH} kWh scenario in {data}")
    line, trafo, hh = load(data, "lines"), load(data, "transformers"), load(data, "households")
    graphs = {}
    for r in d.sort_values("phase_only", ascending=False).itertuples():
        network = f"medium_test_network_seed_{r.seed}"
        row = trafo[(trafo.network == network) & (trafo.trafo_id.astype(str) == str(r.trafo))]
        if row.empty:
            continue
        g = graphs.setdefault(network, network_graph(line, network))
        fed = fed_buses(g, int(row.lv_bus.iloc[0]))
        n = len(under(hh, r.campaign, r.seed, fed))
        if n >= min_households:
            return r.campaign, int(r.seed), str(r.trafo), float(r.phase_only), n
    raise SystemExit(f"no transformer feeds {min_households} or more households at "
                     f"{SOLAR_KW} kW / {STORAGE_KWH} kWh in {data}")


def lv_feeder_households(data, campaign, seed, transformer):
    """The household buses fed by one transformer, from the deposited topology alone."""
    network = f"medium_test_network_seed_{seed}"
    trafo = load(data, "transformers")
    row = trafo[(trafo.network == network) & (trafo.trafo_id.astype(str) == transformer)]
    if row.empty:
        raise SystemExit(f"transformer {transformer} not found in {network}")
    fed = fed_buses(network_graph(load(data, "lines"), network), int(row.lv_bus.iloc[0]))
    return under(load(data, "households"), campaign, seed, fed)


def series(data, campaign, seed, transformer, storage):
    ts = partitioned(data, "timeseries_transformer", campaign)
    d = ts[(ts.solar == SOLAR_KW) & (ts.storage == storage) & (ts.seed == seed)
           & (ts.transformer.astype(str) == transformer)].sort_values("bucket")
    if d.empty:
        raise SystemExit(f"{campaign} seed {seed} transformer {transformer}: "
                         f"no {storage} kWh run in the dataset")
    return d.head(DAYS * int(24 / STEP_H))


def soc_percent(data, campaign, seed, transformer):
    """State of charge of each LV feeder household, in percent of its own capacity.

    Returns a wide frame (one column per household bus) and the household table. A mean over the
    households would hide the one that matters: the battery behind the largest PV fills first while
    the others still have room.
    """
    buses = lv_feeder_households(data, campaign, seed, transformer)
    try:
        hh = partitioned(data, "timeseries_household", campaign)
    except FileNotFoundError:
        return None, buses
    d = hh[(hh.solar == SOLAR_KW) & (hh.storage == STORAGE_KWH) & (hh.seed == seed)
           & (hh.bus_id.isin(buses.bus_id))]
    if d.empty:
        return None, buses
    run = os.path.join(data, "households_run_e100.parquet")
    if (buses.storage_kwh <= 0).all() and os.path.exists(run):
        # the base allocation carries no battery; the capacity simulated is in the run-specific profile
        r = pd.read_parquet(run)
        r = r[r.seed == seed].set_index("bus_id")
        buses = buses.drop(columns=[c for c in r.columns if c in buses.columns and c != "bus_id"])
        buses = buses.join(r, on="bus_id")
    cap = buses.set_index("bus_id").storage_kwh
    d = d.assign(pct=100.0 * d.soc_mwh * 1e3 / d.bus_id.map(cap))
    wide = d.pivot(index="bucket", columns="bus_id", values="pct").sort_index()
    return wide.head(DAYS * int(24 / STEP_H)), buses


def household_label(row):
    load = "+".join(str(row.installation_phases).replace(" ", "").split(","))
    inv = "+".join(str(row.inverter_phases).replace(" ", "").split(","))
    return f"bus {row.bus_id}: load {load}, inverter {inv}, {row.pv_kw:.1f} kW PV"


def shade(ax, hours, mask):
    trans = mtransforms.blended_transform_factory(ax.transData, ax.transAxes)
    ax.fill_between(hours, 0, 1, where=mask, transform=trans, **BAND)


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="../paper_dataset", help="published dataset directory")
    ap.add_argument("--out", default=".", help="where to write the figure")
    ap.add_argument("--png", action="store_true", help="also write a PNG next to the PDF")
    ap.add_argument("--campaign", default="RevJ-Smooth")
    ap.add_argument("--seed", type=int, default=PAPER_SEED, help="network to plot")
    ap.add_argument("--transformer", default=PAPER_TRANSFORMER, help="transformer of --seed")
    ap.add_argument("--pick", action="store_true",
                    help="ignore --seed and plot the transformer with the largest phase-only "
                         f"inversion among those feeding at least {MIN_HOUSEHOLDS} households")
    args = ap.parse_args()
    if args.pick:
        campaign, seed, transformer, phase_only, n_hh = pick(args.data)
    else:
        campaign, seed, transformer = args.campaign, args.seed, str(args.transformer)
        d = load(args.data, "results_decomposition")
        d = d[(d.campaign == campaign) & (d.seed == seed) & (d.solar == SOLAR_KW)
              & (d.storage == STORAGE_KWH) & (d.trafo.astype(str) == transformer)]
        phase_only = float(d.phase_only.iloc[0])
        n_hh = len(lv_feeder_households(args.data, campaign, seed, transformer))
    print(f"transformer {transformer} of {campaign} seed {seed}, {n_hh} households: "
          f"phase-only inversion {100 * phase_only:.1f}% of the horizon")

    withb = series(args.data, campaign, seed, transformer, STORAGE_KWH)
    nob = series(args.data, campaign, seed, transformer, 0)
    hours = np.arange(len(withb)) * STEP_H
    phases = {p: withb[f"p_{p}_mw"].to_numpy() * 1e3 for p in "abc"}
    agg = sum(phases.values())
    agg_ref = (nob[["p_a_mw", "p_b_mw", "p_c_mw"]].sum(axis=1).to_numpy() * 1e3)[:len(hours)]
    inverting = agg > 0

    soc, buses = soc_percent(args.data, campaign, seed, transformer)
    n_panels = 3 if soc is not None else 2
    fig, axes = plt.subplots(n_panels, 1, figsize=(11, 2.2 * n_panels + 0.6), sharex=True)

    ax = axes[0]
    ax.plot(hours[:len(agg_ref)], agg_ref, ":", color="0.45", lw=1.0,
            label=r"$E_{\mathrm{bat}}=0$")
    ax.plot(hours, agg, "-", color="#333333", lw=1.1,
            label=rf"$E_{{\mathrm{{bat}}}}={STORAGE_KWH}$ kWh")
    ax.axhline(0, color="0.6", lw=0.8, zorder=0)
    shade(ax, hours, inverting)
    ax.set_ylabel(r"$P_\Sigma$ [kW]")
    ax.legend(frameon=False, ncol=2, loc="upper right")
    ax.set_title(f"(a) aggregate at the LV bus, transformer {transformer} of network {seed}, "
                 f"{SOLAR_KW} kW PV per LV feeder", loc="left")

    ax = axes[1]
    for p, x in phases.items():
        ax.plot(hours, x, "-", lw=0.9, color=PHASE_COLOURS[p], label=rf"$P_{p}$")
    ax.axhline(0, color="0.6", lw=0.8, zorder=0)
    shade(ax, hours, inverting)
    ax.set_ylabel(r"$P_\varphi$ [kW]")
    ax.legend(frameon=False, ncol=3, loc="upper right")
    # Phase-only exports are a few hundred watts; deep imports would set the scale and hide them.
    low = min(x.min() for x in phases.values())
    clipped = low < -IMPORT_CLIP_KW
    if clipped:
        ax.set_ylim(bottom=-IMPORT_CLIP_KW)
    ax.set_title(r"(b) per phase at $E_{\mathrm{bat}}=$"
                 f"{STORAGE_KWH} kWh; export outside the shaded windows is phase-only"
                 + (f" (imports below $-${IMPORT_CLIP_KW:g} kW cut off)" if clipped else ""),
                 loc="left")

    if soc is not None:
        ax = axes[2]
        styles = ["-", "--", "-.", ":"]
        used = {}
        for _, row in buses.sort_values("pv_kw", ascending=False).iterrows():
            if row.bus_id not in soc.columns:
                continue
            ph = str(row.inverter_phases).split(",")[0].strip()
            k = used.get(ph, 0); used[ph] = k + 1
            ax.plot(np.arange(len(soc)) * STEP_H, soc[row.bus_id].to_numpy(), styles[k % 4],
                    lw=1.1, color=PHASE_COLOURS.get(ph, "0.3"), label=household_label(row))
        shade(ax, hours, inverting)
        ax.set_ylim(0, 140)  # headroom above 100 % holds the legend clear of the curves
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_ylabel("SOC [%]")
        ax.legend(frameon=False, ncol=2, loc="upper left", fontsize=7.5)
        ax.set_title(f"(c) state of charge of each of the {soc.shape[1]} household batteries "
                     "under this transformer (colour = inverter phase)", loc="left")

    axes[-1].set_xlabel("time [h from the start of the horizon]")
    axes[-1].set_xlim(0, hours[-1])
    for ax in axes:
        ax.grid(alpha=0.25)
    fig.tight_layout()
    save(fig, args.out, "fig_trafo_composition", args.png)


if __name__ == "__main__":
    main()
