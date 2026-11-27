"""Heatmap helper shared by fig_hm_time.py, fig_hm_peak.py and fig_hm_energy.py."""
import numpy as np
import matplotlib.pyplot as plt

from figstyle import PV_LEVELS, STORAGES, accepted_networks, network_level, load, save


def heatmap(args, metric, scale, title, cell_fmt, stem):
    s = accepted_networks(network_level(load(args.data, "results_transformer")))
    print(f"  {stem}: accepted cohort, {s.network_id.nunique()} networks")
    g = s.groupby(["solar", "storage"])[metric].mean().unstack("storage")
    values = g.reindex(index=PV_LEVELS, columns=STORAGES).values * scale

    fig, ax = plt.subplots(figsize=(9, 3.6))
    im = ax.imshow(values, cmap="YlOrRd", aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            v = values[i, j]
            c = im.cmap(im.norm(v))
            luma = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
            ax.text(j, i, cell_fmt.format(v), ha="center", va="center", fontsize=9,
                    color="black" if luma > 0.55 else "white")
    ax.set_xticks(range(len(STORAGES)), [str(s) for s in STORAGES])
    ax.set_yticks(range(len(PV_LEVELS)), [str(p) for p in PV_LEVELS])
    ax.set_xlabel(r"Storage capacity per LV feeder $E_{\mathrm{bat}}$ [kWh]")
    ax.set_ylabel(r"PV per LV feeder $P_{\mathrm{PV}}^{\mathrm{nom}}$ [kW]")
    ax.set_title(title)
    fig.colorbar(im, ax=ax, shrink=0.85)
    fig.tight_layout()
    save(fig, args.out, stem, args.png)
