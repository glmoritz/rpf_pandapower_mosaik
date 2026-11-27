"""Fig. 1(b): schematic single-line diagram of the network drawn in Fig. 1(a).

Same network and data as fig_network_topology.py (seed 62079 of the RevJ cohort by default), drawn in
the style of the pandapower CIGRE benchmark diagrams: horizontal busbars, transformers as two
circles, line segments labelled with their length, households as load arrows. Positions are
schematic (tree layout), not geographic; feeder colours match Fig. 1(a).

    python fig_network_sld.py --data ../paper_dataset --out .
"""
import argparse

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

from figstyle import cli, load, save
from fig_network_topology import BRANCH_COLOURS

DY = 1.0      # vertical distance between bus levels
BAR = 0.28    # half-width of a busbar around its own column


def tree_layout(root, children):
    """Columns by leaf count: the deepest child stays under its parent, the others go right."""
    depth_of = {}

    def depth(n):
        if n not in depth_of:
            depth_of[n] = 1 + max((depth(c) for c in children.get(n, [])), default=0)
        return depth_of[n]

    x, level, nxt = {}, {}, [0]

    def place(n, lvl):
        level[n] = lvl
        kids = sorted(children.get(n, []), key=lambda c: -depth(c))
        if not kids:
            x[n] = nxt[0]; nxt[0] += 1
            return
        for c in kids:
            place(c, lvl + 1)
        x[n] = x[kids[0]]

    place(root, 0)
    return x, level, nxt[0]


def draw_sld(ax, buses, lines, trafos, households):
    hh = set(int(b) for b in households.bus_id)
    adj = {}
    for l in lines.itertuples():
        adj.setdefault(int(l.from_bus), []).append((int(l.to_bus), l.length_km))
        adj.setdefault(int(l.to_bus), []).append((int(l.from_bus), l.length_km))

    y_mv, y_lv = 0.0, -2.2
    col0, trafo_x, layouts = 0, [], []
    for t in trafos.sort_values("trafo_id").itertuples():
        root = int(t.lv_bus)
        children, length, seen, stack = {}, {}, {root, int(t.hv_bus)}, [root]
        while stack:
            n = stack.pop()
            for m, km in adj.get(n, []):
                if m not in seen:
                    seen.add(m); children.setdefault(n, []).append(m); length[m] = km
                    stack.append(m)
        x, level, width = tree_layout(root, children)
        x = {n: v + col0 for n, v in x.items()}
        layouts.append((root, children, length, x, level))
        trafo_x.append(x[root])
        col0 += width + 0.35

    # external grid and MV busbar
    xc = (trafo_x[0] + trafo_x[-1]) / 2
    ax.plot([trafo_x[0] - BAR, trafo_x[-1] + BAR], [y_mv, y_mv], color="k", lw=3,
            solid_capstyle="butt", zorder=3)
    ax.plot([xc, xc], [y_mv, y_mv + 0.45], color="k", lw=0.9)
    ax.add_patch(Rectangle((xc - 0.22, y_mv + 0.45), 0.44, 0.44, fill=False, hatch="////",
                           lw=0.9, ec="k"))
    ax.text(xc + 0.35, y_mv + 0.67, "external grid", va="center", ha="left", fontsize=7)
    ax.text(trafo_x[-1] + BAR + 0.1, y_mv, "MV busbar\n20 kV", va="center", ha="left",
            fontsize=7)

    r = 0.2
    for i, (root, children, length, x, level) in enumerate(layouts):
        colour = BRANCH_COLOURS[i % len(BRANCH_COLOURS)]
        xt = x[root]
        # transformer: two overlapping circles between the MV and LV busbars
        yc = (y_mv + y_lv) / 2
        ax.plot([xt, xt], [y_mv, yc + 1.6 * r], color="k", lw=0.9)
        ax.plot([xt, xt], [yc - 1.6 * r, y_lv], color="k", lw=0.9)
        for dy in (0.6 * r, -0.6 * r):
            ax.add_patch(Circle((xt, yc + dy), r, fill=False, lw=0.9, ec="k", zorder=4))
        ax.text(xt - r - 0.08, yc, f"T{i + 1}", ha="right", va="center", fontsize=7)

        for n, lvl in level.items():
            y = y_lv - lvl * DY
            kids = children.get(n, [])
            right = max([x[c] for c in kids] + [x[n]])
            ax.plot([x[n] - BAR, right + BAR], [y, y], color="k", lw=2.2,
                    solid_capstyle="butt", zorder=3)
            for c in kids:
                yb = y_lv - level[c] * DY
                ax.plot([x[c], x[c]], [y, yb], color=colour, lw=1.4, zorder=2)
                ax.text(x[c] - 0.07, (y + yb) / 2, f"{length[c] * 1000:.0f}",
                        ha="right", va="center", fontsize=6, color="0.25")
            if n in hh:
                xa = x[n] + 0.17
                ax.annotate("", xy=(xa, y - 0.42), xytext=(xa, y),
                            arrowprops=dict(arrowstyle="-|>", lw=0.8, color="0.2",
                                            mutation_scale=6, shrinkA=0, shrinkB=0))
        ax.text(xt + BAR + 0.05, y_lv + 0.12, "0.4 kV" if i == 0 else "", fontsize=6,
                ha="left", va="bottom")

    # key
    ymin = min(y_lv - max(l[4].values()) * DY for l in layouts)
    # in the gap below the shallowest feeder
    shallow = min(range(len(layouts)), key=lambda i: max(layouts[i][4].values()))
    xk = trafo_x[shallow]
    yk = y_lv - (max(layouts[shallow][4].values()) + 1) * DY
    ax.annotate("", xy=(xk, yk - 0.42), xytext=(xk, yk),
                arrowprops=dict(arrowstyle="-|>", lw=0.8, color="0.2", mutation_scale=6,
                                shrinkA=0, shrinkB=0))
    ax.text(xk + 0.15, yk - 0.2, "household\n(load + PV)", fontsize=6.5, va="center")
    ax.text(xk - 0.05, yk - 0.9, "line lengths in m", fontsize=6.5, va="center", color="0.25")
    ax.set_xlim(-0.6, col0 + 0.5)
    ax.set_ylim(ymin - 0.6, y_mv + 1.0)
    ax.set_aspect("equal")
    ax.axis("off")


def main():
    args = cli(__doc__)
    extra = argparse.ArgumentParser(add_help=False)
    extra.add_argument("--network", default="medium_test_network_seed_62079")
    net = extra.parse_known_args()[0].network

    buses, lines, trafos = (load(args.data, n) for n in ("buses", "lines", "transformers"))
    hh = load(args.data, "households")
    b = buses[buses.network == net]
    if b.empty:
        raise SystemExit(f"network {net!r} not in the dataset")
    seed = int(net.rsplit("_", 1)[-1])
    # same household set as Fig. 1(a): the allocation of the 20 kW PV level
    hh = hh[(hh.seed == seed) & (hh.solar_kw == 20)]
    fig, ax = plt.subplots(figsize=(3.5, 3.4))
    draw_sld(ax, b, lines[lines.network == net], trafos[trafos.network == net], hh)
    fig.tight_layout(pad=0.1)
    save(fig, args.out, "fig_network_sld", args.png)


if __name__ == "__main__":
    main()
