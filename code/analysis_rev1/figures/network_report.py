"""One page per simulated network: topology, allocation and the results it produced.

Used by networks.ipynb (interactive) and by `python network_report.py` (writes the PDF annexed to
the response to the reviewers). Reads only the published dataset.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fig_network_topology import draw
from figstyle import load

COHORT = {'medium_test_network': 'generated network', 'eulv_network': 'IEEE European LV test feeder'}


def networks(data):
    """Every network in the dataset, with the campaign and PV levels simulated on it."""
    buses = load(data, 'buses')
    hh = load(data, 'households')
    rows = []
    for net in sorted(buses.network.unique()):
        seed = int(net.rsplit('_', 1)[-1])
        kind = 'eulv_network' if net.startswith('eulv') else 'medium_test_network'
        camps = sorted(hh[hh.seed == seed].campaign.unique())
        rows.append(dict(network=net, seed=seed, kind=COHORT[kind], campaigns=', '.join(camps),
                         group=group_of(net, camps)))
    # the paper's cohort first, then the control-law networks, then the EULV allocations, each in
    # seed order
    df = pd.DataFrame(rows)
    df['order'] = df.group.map({g: i for i, g in enumerate(GROUPS)})
    return df.sort_values(['order', 'seed']).drop(columns='order').reset_index(drop=True)


GROUPS = ('cohort', 'control-law comparison', 'IEEE European LV feeder', 'other')


def group_of(net, camps):
    if net.startswith('eulv'):
        return 'IEEE European LV feeder'
    if 'RevJ-Smooth' in camps:
        return 'cohort'
    if any(c in camps for c in ('RevJ-Paper', 'RevJ-PPI', 'RevJ-PB')):
        return 'control-law comparison'
    return 'other'


def allocation(hh, seed, pv):
    """The household allocation to show, and the PV level it is actually from.

    Not every network was simulated at every PV level: 140 of the 512 networks have no rows at the
    default 20 kW. Taking that empty frame drew a map with no prosumers beside a table that counted
    them, and falling back to every row of the seed summed two PV levels into one network. One
    level, named on the page, is the only honest answer.
    """
    h = hh[(hh.seed == seed) & (hh.solar_kw == pv)]
    if not h.empty:
        return h, pv
    h = hh[hh.seed == seed]
    if h.empty:
        return h, pv
    best = int(h.solar_kw.max())
    return h[h.solar_kw == best], best


def cohort(data, net, tr=None):
    """The campaign whose results this page reports.

    A network of the control-law comparison carries RevJ-Paper and the two other laws on one allocation
    and the page has room for one of them; every revision campaign owns its own networks. Prefer
    the paper's own campaigns, then whichever campaign ran most of this network's scenarios.
    Returns None when the network has no converged run at all.
    """
    seed = int(net.rsplit('_', 1)[-1])
    tr = load(data, 'results_transformer') if tr is None else tr
    counts = tr[tr.seed == seed].campaign.value_counts()
    if counts.empty:
        return None
    # RevJ-Smooth is the cohort; RevJ-Paper carries the control-law networks, whose PPI and PB
    # runs share its allocation; RevJ-EULV is the test feeder.
    for pref in (('RevJ-EULV',) if net.startswith('eulv') else ('RevJ-Smooth', 'RevJ-Paper')):
        hit = [c for c in counts.index if c.startswith(pref)]
        if hit:
            return max(hit, key=lambda c: counts[c])
    return counts.idxmax()


def stats(data, net, pv=20):
    """The numbers that describe one network: size, allocation and phase mix."""
    seed = int(net.rsplit('_', 1)[-1])
    buses, lines, trafos, hh = (load(data, n) for n in ('buses', 'lines', 'transformers', 'households'))
    b, l, t = (df[df.network == net] for df in (buses, lines, trafos))
    h, _ = allocation(hh, seed, pv)
    inv = h.inverter_type.value_counts().to_dict()
    inst = h.installation_type.value_counts().to_dict()
    phase_load = {p: h[h.installation_phases.str.contains(p, na=False)].load_kw.sum() for p in 'abc'}
    return {
        'Buses': len(b), 'Lines': len(l), 'Transformers': len(t),
        'Total line length [km]': round(float(l.length_km.sum()), 3),
        'Longest line [m]': round(float(l.length_km.max() * 1000), 1),
        'Households': len(h),
        'Load per household [kW]': f"{h.load_kw.mean():.2f} ± {h.load_kw.std():.2f}",
        'PV per household [kW]': f"{h.pv_kw.mean():.2f} ± {h.pv_kw.std():.2f}",
        'Installed PV [kW]': round(float(h.pv_kw.sum()), 1),
        'Installed load [kW]': round(float(h.load_kw.sum()), 1),
        'Inverter phases': ', '.join(f"{k}: {v}" for k, v in sorted(inv.items())),
        'Installation phases': ', '.join(f"{k}: {v}" for k, v in sorted(inst.items())),
        'Load per phase [kW]': ', '.join(f"{p}: {v:.1f}" for p, v in phase_load.items()),
    }


def results(data, net, campaign=None):
    """What this network produced: baseline and the effect of the largest battery, per PV level."""
    seed = int(net.rsplit('_', 1)[-1])
    tr = load(data, 'results_transformer')
    dc = load(data, 'results_decomposition')
    # One cohort per page, chosen by cohort(). The previous version kept only campaigns whose name
    # started with RevA or RevB, which was right while the dataset held four campaigns and then
    # silently emptied the table for all 473 networks that belong to a revision campaign.
    if campaign is None:
        campaign = cohort(data, net, tr)
    if campaign is None:
        return pd.DataFrame()
    t = tr[(tr.seed == seed) & (tr.campaign == campaign)]
    d = dc[(dc.seed == seed) & (dc.campaign == campaign)]
    rows = []
    for pv in sorted(t.solar.unique()):
        base = t[(t.solar == pv) & (t.storage == 0)]
        full = t[(t.solar == pv) & (t.storage == t.storage.max())]
        db = d[(d.solar == pv) & (d.storage == 0)]
        df_ = d[(d.solar == pv) & (d.storage == d.storage.max())]
        def share(x):
            if x.empty:
                return np.nan
            po, ag = x['phase_only'].mean(), x['agg'].mean()  # x.agg would be the DataFrame method
            return 100 * po / (po + ag) if (po + ag) > 0 else np.nan
        rows.append({
            'pv_kw': pv,
            'tau_0': round(100 * base.inv_time.mean(), 1) if len(base) else np.nan,
            'tau_max': round(100 * full.inv_time.mean(), 1) if len(full) else np.nan,
            'e_plus_0': round(base.inv_kwh.mean(), 0) if len(base) else np.nan,
            's_po_0': round(share(db), 1),
            's_po_max': round(share(df_), 1),
        })
    return pd.DataFrame(rows)


RESULT_COLS = {                       # column -> (header shown in the report, format)
    'pv_kw':    ('PV\n[kW]', '{:.0f}'),
    'tau_0':    (r'$\tau$ (0)' + '\n[%]', '{:.1f}'),
    'tau_max':  (r'$\tau$ (max)' + '\n[%]', '{:.1f}'),
    'e_plus_0': (r'$E^+$ (0)' + '\n[kWh]', '{:.0f}'),
    's_po_0':   (r'$s_{\rm po}$ (0)' + '\n[%]', '{:.1f}'),
    's_po_max': (r'$s_{\rm po}$ (max)' + '\n[%]', '{:.1f}'),
}
RESULT_WIDTHS = [0.12, 0.155, 0.185, 0.165, 0.175, 0.20]


def page(data, net, pv=20, group=None):
    """A single report page for one network."""
    seed = int(net.rsplit('_', 1)[-1])
    buses, lines, trafos, hh = (load(data, n) for n in ('buses', 'lines', 'transformers', 'households'))
    b, l, t = (df[df.network == net] for df in (buses, lines, trafos))
    h, pv_shown = allocation(hh, seed, pv)
    camp = cohort(data, net)

    fig = plt.figure(figsize=(8.27, 5.8))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.1, 1], height_ratios=[1, 0.55],
                          hspace=0.35, wspace=0.10, left=0.03, right=0.97, top=0.90, bottom=0.12)
    ax_net = fig.add_subplot(gs[:, 0])
    draw(ax_net, b, l, t, h, legend=False)
    handles = [plt.Line2D([], [], marker=m, ls='', color=c, ms=ms, label=lab) for m, c, ms, lab in
               [('s', '#000000', 7, 'MV busbar'), ('D', '#CC3311', 6, 'LV transformer'),
                ('o', '#333333', 5, 'prosumer'), ('o', '0.75', 4, 'junction bus')]]
    ax_net.legend(handles=handles, loc='upper center', bbox_to_anchor=(0.5, -0.02),
                  ncol=4, frameon=False, fontsize=7.5, handletextpad=0.3, columnspacing=1.2)

    ax_s = fig.add_subplot(gs[0, 1]); ax_s.axis('off')
    st = stats(data, net, pv)
    tbl = ax_s.table(cellText=[[k, str(v)] for k, v in st.items()], colWidths=[0.55, 0.45],
                     cellLoc='left', loc='upper left', edges='horizontal')
    tbl.auto_set_font_size(False)
    for (row, col), cell in tbl.get_celld().items():
        cell.set_fontsize(7.4); cell.set_height(0.076); cell.set_linewidth(0.25)
        cell.set_text_props(color='#222222' if col else '#555555')
    ax_s.set_title('Network and allocation', fontsize=9, loc='left')

    ax_r = fig.add_subplot(gs[1, 1]); ax_r.axis('off')
    res = results(data, net)
    if not res.empty:
        text = [[('' if pd.isna(v) else RESULT_COLS[c][1].format(v)) for c, v in row.items()]
                for _, row in res.iterrows()]
        tb = ax_r.table(cellText=text, colLabels=[RESULT_COLS[c][0] for c in res.columns],
                        cellLoc='center', loc='upper center', colWidths=RESULT_WIDTHS)
        tb.auto_set_font_size(False)
        for (row, col), cell in tb.get_celld().items():
            cell.set_fontsize(6.6); cell.set_height(0.32 if row == 0 else 0.20)
            cell.set_linewidth(0.25); cell.set_edgecolor('0.7')
            if row == 0:
                cell.set_text_props(weight='bold'); cell.set_facecolor('#F2F2F2')
    ax_r.set_title('Results on this network — %s(0) no storage, (max) largest battery'
                   % (f'{camp}, ' if camp else 'no converged run — '),
                   fontsize=8.5, loc='left')
    fig.text(0.03, 0.015, 'Regenerate: python network_report.py --data <dataset>   |   '
             'allocation shown is the PV %d kW case' % pv_shown, fontsize=6.5, color='0.45')

    kind = 'IEEE European LV test feeder' if net.startswith('eulv') else 'Generated network'
    fig.suptitle(f'{kind} — {net}' + (f'  ({group})' if group else ''), fontsize=11, y=0.98)
    return fig


def main():
    import argparse
    from matplotlib.backends.backend_pdf import PdfPages
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data', default='../paper_dataset')
    ap.add_argument('--out', default='networks_report.pdf')
    a = ap.parse_args()
    nets = networks(a.data)
    with PdfPages(a.out) as pdf:
        for net, group in zip(nets.network, nets.group):
            fig = page(a.data, net, group=group)
            pdf.savefig(fig)
            plt.close(fig)
            print(f"  page: {net}", flush=True)
    print(f"wrote {a.out} ({len(nets)} networks, {os.path.getsize(a.out)/1e6:.1f} MB)")


if __name__ == '__main__':
    main()
