"""Fig. 2 (bottom): per-phase inverted energy ratio over the PV x storage sweep."""
from _heatmap import heatmap
from figstyle import cli

heatmap(cli(__doc__), "energy_ratio", 100,
        r"Per-phase inverted energy ratio $\bar\rho_\varphi$ (%)", "{:.1f}%", "fig_hm_energy")
