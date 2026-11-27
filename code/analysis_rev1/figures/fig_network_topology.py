"""Fig. 1: one-line diagram of a generated network, drawn from the published topology.

Default is the network shown in the paper (seed 62079 of the RevJ cohort). Any network in
buses.parquet can be drawn with --network, which is how the notebook draws all of them.
"""
import matplotlib.pyplot as plt
import numpy as np

from figstyle import cli, load, save

BRANCH_COLOURS = ["#4477AA", "#EE7733", "#228833", "#AA3377", "#CCBB44", "#66CCEE"]


def draw(ax, buses, lines, trafos, households, title=None, legend=True):
    # positions in metres from the MV busbar (x_m, y_m); lat/lon are also in the dataset
    pos = {int(b.bus_id): (b.x_m, b.y_m) for b in buses.itertuples()
           if b.x_m == b.x_m and b.y_m == b.y_m}
    # colour each LV feeder (one per transformer) by walking the lines from its LV bus
    adj = {}
    for l in lines.itertuples():
        adj.setdefault(int(l.from_bus), []).append(int(l.to_bus))
        adj.setdefault(int(l.to_bus), []).append(int(l.from_bus))
    colour_of = {}
    for i, t in enumerate(trafos.itertuples()):
        stack, seen = [int(t.lv_bus)], {int(t.hv_bus)}
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n); colour_of[n] = BRANCH_COLOURS[i % len(BRANCH_COLOURS)]
            stack.extend(adj.get(n, []))
    for l in lines.itertuples():
        a, b = int(l.from_bus), int(l.to_bus)
        if a in pos and b in pos:
            ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]],
                    color=colour_of.get(b, "0.5"), lw=1.1, zorder=1)
    for t in trafos.itertuples():
        a, b = int(t.hv_bus), int(t.lv_bus)
        if a in pos and b in pos:
            ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]], color="0.35", lw=1.0,
                    ls=":", zorder=1)
    hh = set(int(b) for b in households.bus_id) if households is not None and len(households) else set()
    mv = buses[buses.vn_kv > 1]
    lv_t = buses[buses.bus_id.isin(trafos.lv_bus)]
    cons = buses[buses.bus_id.isin(hh)]
    other = buses[~buses.bus_id.isin(set(mv.bus_id) | set(lv_t.bus_id) | hh)]
    ax.scatter(other.x_m, other.y_m, s=6, c="0.75", zorder=2, label="junction bus")
    ax.scatter(cons.x_m, cons.y_m, s=26, c="#333333", zorder=3, label="household")
    ax.scatter(lv_t.x_m, lv_t.y_m, s=60, marker="D", c="#CC3311", zorder=4, label="LV transformer")
    ax.scatter(mv.x_m, mv.y_m, s=90, marker="s", c="#000000", zorder=5, label="MV busbar")
    ax.set_aspect("equal"); ax.axis("off")
    if title:
        ax.set_title(title)
    if legend:
        ax.legend(loc="lower right", frameon=False, scatterpoints=1)


def main():
    args = cli(__doc__)
    import argparse
    extra = argparse.ArgumentParser(add_help=False)
    extra.add_argument("--network", default="medium_test_network_seed_62079")
    net = extra.parse_known_args()[0].network

    buses, lines, trafos = (load(args.data, n) for n in ("buses", "lines", "transformers"))
    hh = load(args.data, "households")
    b = buses[buses.network == net]
    if b.empty:
        raise SystemExit(f"network {net!r} not in the dataset; available: "
                         f"{sorted(buses.network.unique())[:3]} ...")
    seed = int(net.rsplit("_", 1)[-1])
    hh = hh[(hh.seed == seed) & (hh.solar_kw == 20)]
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    draw(ax, b, lines[lines.network == net], trafos[trafos.network == net], hh)
    fig.tight_layout()
    save(fig, args.out, "fig_network_topology", args.png)


if __name__ == '__main__':
    main()
