"""Fig. 2 (top): per-phase inversion time fraction over the PV x storage sweep."""
from _heatmap import heatmap
from figstyle import cli

heatmap(cli(__doc__), "inv_time", 100,
        r"Per-phase inversion time fraction $\bar\tau_\varphi$ (%)", "{:.1f}%", "fig_hm_time")
