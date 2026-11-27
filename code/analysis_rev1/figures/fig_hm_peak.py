"""Fig. 2 (middle): per-phase peak inversion over the PV x storage sweep."""
from _heatmap import heatmap
from figstyle import cli

heatmap(cli(__doc__), "peak", 1,
        r"Per-phase peak inversion $\bar P^{\max}_\varphi$ (kW)", "{:.2f}", "fig_hm_peak")
