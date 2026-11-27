"""Paired reduction of each RPF metric vs storage capacity, with a 95% confidence band.

This is the figure Reviewer 1 asked for: the heatmaps show cell means and hide how much networks
differ from one another, which is the dominant source of variance here.
"""
import numpy as np
import matplotlib.pyplot as plt

from figstyle import PV_LEVELS, accepted_networks, cli, network_level, load, save

BOOT_SEED = 20260922
METRICS = [("inv_time", r"Inversion time $\Delta\bar\tau_\varphi$"),
           ("inv_kwh", r"Inverted energy $\Delta\bar E^{+}_\varphi$"),
           ("peak", r"Peak inversion $\Delta\bar P^{\max}_\varphi$")]
COLOURS = {5: "#4477AA", 10: "#EE7733", 20: "#AA3377"}
# Open markers at an equal storage-to-PV ratio (20, 40 and 80 kWh at 5, 10 and 20 kW): the text
# compares the three penetrations at this ratio, which equal-kWh reading of the axis does not show.
RATIO_KWH_PER_KW = 4


def boot_ci(x, n=10000):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan, np.nan
    # seeded per call: with a shared stream each band depended on how many had been drawn
    # before it, so adding a metric to the figure moved the bands of the ones after it.
    m = np.random.default_rng(BOOT_SEED).choice(x, size=(n, len(x)), replace=True).mean(axis=1)
    return np.quantile(m, 0.025), np.quantile(m, 0.975)


def main():
    args = cli(__doc__)
    # The accepted cohort, the same networks the paper's tables report. This replaces a per-PV
    # balanced panel, which rebuilt the set inside each PV level and so drew each curve over a
    # different population from the one Table II reports.
    s = accepted_networks(network_level(load(args.data, "results_transformer")))
    print(f"  fig_reductions_ci: accepted cohort, {s.network_id.nunique()} networks")
    base = s[s.storage == 0].set_index(["solar", "network_id"])

    fig, axes = plt.subplots(1, 3, figsize=(9.5, 3.4), sharex=True)
    for ax, (metric, label) in zip(axes, METRICS):
        for pv in PV_LEVELS:
            xs, mean, lo, hi = [], [], [], []
            for st in sorted(s[(s.solar == pv) & (s.storage > 0)].storage.unique()):
                g = s[(s.solar == pv) & (s.storage == st)].set_index(["solar", "network_id"])
                red = 100 * (1 - g[metric] / base.loc[g.index, metric])
                l, h = boot_ci(red.to_numpy())
                xs.append(st); mean.append(red.mean()); lo.append(l); hi.append(h)
            ax.plot(xs, mean, "-o", ms=3, color=COLOURS[pv], label=f"{pv} kW")
            ax.fill_between(xs, lo, hi, color=COLOURS[pv], alpha=0.18, linewidth=0)
            k = xs.index(RATIO_KWH_PER_KW * pv)
            ax.plot(xs[k], mean[k], "o", ms=8, mfc="none", mec=COLOURS[pv], mew=1.4, zorder=5)
            ax.annotate(f"{mean[k]:.1f}", (xs[k], mean[k]), xytext=(5, -12), textcoords="offset points",
                        ha="left", fontsize=8, color=COLOURS[pv])
        ax.axhline(0, color="0.6", lw=0.8, zorder=0)
        ax.set_title(label)
        ax.set_xlabel(r"$E_{\mathrm{bat}}$ per LV feeder [kWh]")
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("Paired reduction [%]")
    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(plt.Line2D([], [], ls="none", marker="o", ms=8, mfc="none", mec="0.3", mew=1.4))
    labels.append(f"{RATIO_KWH_PER_KW} kWh/kW")
    # one row above the panels: inside the first panel it covered the 20 kW curve
    fig.legend(handles, labels, title="PV per LV feeder", title_fontsize="medium", frameon=False,
               loc="upper center", ncol=len(labels), bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    save(fig, args.out, "fig_reductions_ci", args.png)


if __name__ == '__main__':
    main()
