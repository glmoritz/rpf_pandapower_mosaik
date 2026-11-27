"""Shared plotting setup, so every figure script produces the same look as the paper.

Each fig_*.py here is named after the file it writes and reads ONLY from the published dataset,
so a reviewer can regenerate any figure of the paper without a database:

    python fig_hm_time.py --data ../paper_dataset --out .
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PV_LEVELS = [5, 10, 20]
STORAGES = [0, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
GENERATED = ["RevJ-Smooth"]

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 11, "axes.labelsize": 10,
    "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": 9,
    "figure.dpi": 150, "savefig.bbox": "tight", "axes.grid": False,
})


def cli(description):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--data", default="../paper_dataset", help="published dataset directory")
    ap.add_argument("--out", default=".", help="where to write the figure")
    ap.add_argument("--png", action="store_true", help="also write a PNG next to the PDF")
    return ap.parse_args()


def load(data, name):
    return pd.read_parquet(os.path.join(data, f"{name}.parquet"))


def network_level(trafo, campaigns=GENERATED, metrics=("inv_time", "peak", "inv_kwh", "energy_ratio")):
    """One value per (PV, storage, network): the mean over the transformer-phase pairs.

    A seed of RevA and the same seed of RevB are different networks, so the campaign is part of the
    network identity.
    """
    d = trafo[trafo.campaign.isin(campaigns)].copy()
    d["network_id"] = d.campaign.str[3] + d.seed.astype(str)
    return d.groupby(["solar", "storage", "network_id"])[list(metrics)].mean().reset_index()


def accepted_networks(s):
    """Keep only networks that converged in every scenario of the sweep: the accepted cohort.

    The same rule as stats.accepted_seeds, which is what the paper's tables use. Without it a
    figure averages each cell over whichever networks happened to solve that cell, so the figure
    and the tables describe different populations and the n changes from cell to cell.
    """
    cells = len(s[["solar", "storage"]].drop_duplicates())
    have = s.groupby("network_id").apply(
        lambda g: len(g[["solar", "storage"]].drop_duplicates()), include_groups=False)
    keep = have[have == cells].index
    return s[s.network_id.isin(keep)]


def save(fig, out_dir, stem, png=False):
    pdf = os.path.join(out_dir, f"{stem}.pdf")
    fig.savefig(pdf)
    print(f"wrote {pdf}")
    if png:
        fig.savefig(os.path.join(out_dir, f"{stem}.png"))
    plt.close(fig)
