"""Import the IEEE European Low Voltage Test Feeder into the platform's network store.

The feeder is a real three-phase four-wire residential LV network (906 LV buses,
55 single-phase load points, one 11/0.416 kV Dyn transformer), so it answers the
"fair-size, practical network" request without leaving the LV residential regime
the paper is about. Unlike the procedurally generated feeders, nothing here is
random: topology, conductors and load positions come from the standard, and only
the prosumer allocation (which household gets how much load, PV and storage, and
on which phases) is drawn from the scenario seed, exactly as in the other cases.

The feeder's own static loads are dropped: consumption is produced by the
prosumer model, like in every other scenario. The 55 load buses are flagged with
`can_host_household`, so the allocator places households only where the standard
places customers, instead of on the ~850 junction buses.

    python build_eulv_network.py --name eulv_network [--dry-run]
"""
import argparse
import os

import networkx as nx
import pandapower as pp
import pandapower.networks as pn
from dotenv import load_dotenv
from geopy.distance import distance as GeopyDistance
from geopy.point import Point as GeopyPoint
from shapely.geometry import Point as ShapelyPoint

from create_random_network import save_network_to_database

load_dotenv()

# Same reference point as the generated networks (Curitiba, BR).
MV_LATLON = (-25.4505, -49.231)


def build_graph(net, load_buses, mv_latlon=MV_LATLON):
    """DiGraph rooted at the external grid, with the attributes the platform expects.

    Node: name, vn_kv, type, zone, coordinates (shapely Point, metres from the
    source bus), latlon (GeopyPoint). Edge: type ('transformer' | 'lv_line'),
    length_km, std_type, name — directed away from the source, which is what
    nx.descendants() relies on when the allocator walks a transformer's branch.
    """
    root = int(net.ext_grid.bus.iat[0])
    undirected = nx.Graph()
    for idx, row in net.trafo.iterrows():
        undirected.add_edge(int(row.hv_bus), int(row.lv_bus), type='transformer',
                            length_km=0.0, std_type=None, name=row.get('name') or f'Trafo {idx}')
    for idx, row in net.line.iterrows():
        undirected.add_edge(int(row.from_bus), int(row.to_bus), type='lv_line',
                            length_km=float(row.length_km), std_type=row.std_type,
                            name=row.get('name') or f'Line {idx}')

    graph = nx.DiGraph()
    x0 = float(net.bus_geodata.x.at[root])
    y0 = float(net.bus_geodata.y.at[root])
    for bus in net.bus.index:
        b = int(bus)
        x = float(net.bus_geodata.x.at[b]) - x0
        y = float(net.bus_geodata.y.at[b]) - y0
        lat = GeopyDistance(meters=y).destination(mv_latlon, 0).latitude
        lon = GeopyDistance(meters=x).destination(mv_latlon, 90).longitude
        graph.add_node(b,
                       name=str(net.bus.at[bus, 'name']),
                       vn_kv=float(net.bus.at[bus, 'vn_kv']),
                       type='b' if b == root else 'm',
                       zone='IEEE_EU_LV',
                       coordinates=ShapelyPoint(x, y),
                       latlon=GeopyPoint(lat, lon),
                       can_host_household=b in load_buses)
    # orient the edges away from the source
    for u, v in nx.bfs_edges(undirected, root):
        graph.add_edge(u, v, **undirected[u][v])
    return graph, root


def prepare_net(net):
    """Drop the feeder's static loads and set the sequence data the 3-ph load flow needs.

    Returns the buses that carried a load, which is where the standard puts the
    customers and therefore where our households may be placed.
    """
    load_buses = (set(int(b) for b in net.asymmetric_load.bus.values)
                  | set(int(b) for b in net.load.bus.values))
    net.asymmetric_load.drop(net.asymmetric_load.index, inplace=True)
    net.load.drop(net.load.index, inplace=True)

    net.ext_grid['r0x0_max'] = 5.0
    net.ext_grid['x0x_max'] = 5.0
    # Same zero-sequence assumption as the generated networks (3x the positive sequence).
    net.line['r0_ohm_per_km'] = net.line['r_ohm_per_km'] * 3
    net.line['x0_ohm_per_km'] = net.line['x_ohm_per_km'] * 3
    net.line['c0_nf_per_km'] = net.line['c_nf_per_km'] * 3
    net.trafo['vector_group'] = 'Dyn'
    net.trafo['vk0_percent'] = net.trafo['vk_percent']
    net.trafo['mag0_percent'] = 100
    net.trafo['mag0_rx'] = 0
    net.trafo['si0_hv_partial'] = 0.9
    net.trafo['vkr0_percent'] = net.trafo['vkr_percent']
    return net, load_buses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default='eulv_network', help='grid name stored in the database')
    ap.add_argument('--case', default='on_peak_566', help='pandapower load case (loads are dropped anyway)')
    ap.add_argument('--dry-run', action='store_true', help='build and report, do not write to the database')
    ap.add_argument('--seeds', type=int, nargs='*', default=None,
                    help='save one copy per seed as <name>_seed_<seed>, which is how the platform '
                         'looks a network up; the topology is identical, only the prosumer '
                         'allocation differs between seeds')
    args = ap.parse_args()

    net, load_buses = prepare_net(pn.ieee_european_lv_asymmetric(args.case))
    graph, root = build_graph(net, load_buses)
    hosts = [n for n, d in graph.nodes(data=True) if d.get('can_host_household')]
    print(f"{len(net.bus)} buses, {len(net.line)} lines, {len(net.trafo)} transformer(s), "
          f"{len(hosts)} load points, root bus {root}")
    xs = [d['coordinates'].x for _, d in graph.nodes(data=True)]
    ys = [d['coordinates'].y for _, d in graph.nodes(data=True)]
    print(f"feeder extent: {max(xs) - min(xs):.0f} m x {max(ys) - min(ys):.0f} m, "
          f"total line length {net.line.length_km.sum():.3f} km")
    lv = int(net.trafo.lv_bus.iat[0])
    print(f"buses downstream of the transformer: {len(nx.descendants(graph, lv))}")

    if args.dry_run:
        return
    db = {"dbname": os.getenv("POSTGRES_DB_NAME"), "user": os.getenv("POSTGRES_DB_USER"),
          "password": os.getenv("POSTGRES_DB_PASSWORD"), "host": os.getenv("POSTGRES_DB_HOST"),
          "port": int(os.getenv("POSTGRES_DB_PORT"))}
    names = [f"{args.name}_seed_{s}" for s in args.seeds] if args.seeds else [args.name]
    for nm in names:
        grid_id = save_network_to_database(graph=graph, net=net, db_connection=db, grid_name=nm)
        print(f"saved '{nm}' as grid_id={grid_id}", flush=True)


if __name__ == '__main__':
    main()
