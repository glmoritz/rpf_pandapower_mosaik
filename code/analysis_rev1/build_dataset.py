"""Export the paper's dataset: every network, every allocation, every scenario.

Reviewers asked for the network data and the simulation results. This writes a self-contained
dataset in Parquet (typed, compressed, readable from Python/R/Julia without a database), plus a CSV
copy of the small tables for anyone who just wants to open them in a spreadsheet.

    buses.parquet       one row per bus of every network (topology + lat/lon)
    lines.parquet       one row per line (from/to, length, conductor type)
    transformers.parquet
    households.parquet  one row per household per (campaign, PV level, network): load, PV, storage,
                        installation and inverter phases, and the building profiles behind it
    scenarios.parquet   one row per simulation: campaign, PV, storage, network, status, steps stored
    scenario_configs.parquet  the exact JSON configuration of every scenario, so the campaign can be
                        re-run instead of re-used
    timeseries_transformer/   the raw per-phase transformer power of every scenario, partitioned by
                        campaign (this is what every metric in the paper is computed from)
    results_*.parquet   the per-simulation metrics derived from it (from extract.py)

Run on the cluster, where the database is:
    python build_dataset.py --out ~/duilio/paper_dataset --results ~/duilio/analysis_data
"""
import argparse
import json
import os
import re

import pandas as pd
from sqlalchemy import create_engine, text

import extract  # db_url(), NAME_RE

CAMPAIGNS = {
    'RevA-Paper': ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevB-Paper': ('medium_test_network_seed_{seed}', 'RevB-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevC-PPI':   ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevC-PB':    ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevD-EULV':  ('eulv_network_seed_{seed}',        'RevD-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    # Revision 2. RevE is the probe that validated the extended capacities and the forced
    # inverter mix; RevG resolves the storage curve; RevH extends it far past residential
    # sizing; RevI crosses three inverter populations with the three control laws. The three
    # laws of one population share its baseline profile, which is what pairs them network by
    # network, so the profile template drops the law suffix of the campaign name.
    'RevE-Cap':    ('medium_test_network_seed_{seed}', 'RevESolar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevE-Mix':    ('medium_test_network_seed_{seed}', 'RevESolar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevG-Smooth': ('medium_test_network_seed_{seed}', 'RevGSolar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevH-Cap':    ('medium_test_network_seed_{seed}', 'RevH-Solar-{pv}-Seed-{seed}_seed_{seed}'),
}
CAMPAIGNS.update({
    f'RevI-{mix}-{law}': ('medium_test_network_seed_{seed}',
                          'RevI-' + mix + '-Solar-{pv}-Seed-{seed}_seed_{seed}')
    for mix in ('def', 'm255', 'm333') for law in ('ES', 'PPI', 'PB')
})
# Revision 3. The RevJ campaigns re-simulate the paper's networks with the corrected charging
# logic, on the assets (networks and baseline profiles) of the campaigns they replace. They are
# what the paper reports. The deposit carries the five the paper's figures and tables read
# (paper_tables.py, mixed_models.py, figures/): the cohort, the three control laws and the EULV
# feeder. RevJ-Cap, the extended-capacity probe, is not reported in the paper.
CAMPAIGNS.update({
    'RevJ-Smooth': ('medium_test_network_seed_{seed}', 'RevGSolar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevJ-Paper':  ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevJ-PPI':    ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevJ-PB':     ('medium_test_network_seed_{seed}', 'RevA-Solar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevJ-Cap':    ('medium_test_network_seed_{seed}', 'RevESolar-{pv}-Seed-{seed}_seed_{seed}'),
    'RevJ-EULV':   ('eulv_network_seed_{seed}',        'RevD-Solar-{pv}-Seed-{seed}_seed_{seed}'),
})
DEPOSIT = ['RevJ-Smooth', 'RevJ-Paper', 'RevJ-PPI', 'RevJ-PB', 'RevJ-EULV']


def scenarios(engine, campaigns=None):
    # n_steps is the number of samples actually stored for the first transformer, which is how
    # extract.py tells a complete run from one that was killed part-way while still flagged
    # converged. It belongs in the published table anyway -- the dataset description promises the
    # steps stored -- and it is what picks the surviving row below.
    q = text("""SELECT s.simulation_output_id AS sid, s.parameters->>'name' AS name,
                       s.converged, s.started_at, s.finished_at,
                       (s.parameters->>'inverter_phase_control') AS inverter_control,
                       g.grid_name
                FROM building_power.simulation_outputs s
                LEFT JOIN building_power.pandapower_grids g ON g.grid_id = s.pandapower_grid_id
                WHERE s.parameters->>'name' LIKE ANY(:pat)""")
    # Counted in batches, as extract.py does: one statement counting every run reads the time
    # series of all of them and hits the database statement timeout.
    count = text("""SELECT v.simulation_id AS sid, count(t.value) AS n_steps
                    FROM building_power.simulation_variable v
                    JOIN building_power.simulation_timeseries t ON t.variable_id = v.variable_id
                    WHERE v.simulation_id = ANY(:s) AND v.element_type = 'transformer'
                      AND v.variable_name = 'P_a_lv[MW]' AND v.element_index = '0'
                    GROUP BY 1""")
    pat = [f'{c}-Solar-%' for c in campaigns] if campaigns else ['Rev%']
    with engine.connect() as c:
        df = pd.read_sql_query(q, c, params={'pat': pat})
        ids = [int(i) for i in df.sid]
        parts = []
        for i in range(0, len(ids), 50):
            parts.append(pd.read_sql_query(count, c, params={'s': ids[i:i + 50]}))
            if (i // 50) % 20 == 0:
                print(f"  counting steps: {min(i + 50, len(ids))}/{len(ids)} runs", flush=True)
    n = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['sid', 'n_steps'])
    df = df.merge(n, on='sid', how='left')
    df['n_steps'] = df.n_steps.fillna(0)
    df = pd.concat([df, df['name'].str.extract(extract.NAME_RE)], axis=1).dropna(subset=['solar'])
    df['inverter_control'] = df.inverter_control.fillna('equal_split')
    df = df.astype({'solar': int, 'storage': int, 'seed': int, 'n_steps': int})
    # A scenario can hold more than one row: a stranded run that was re-queued keeps its abandoned
    # row and gains a second one, and 47 RevA-Paper scenarios were claimed by two workers and
    # converged twice over. Every row is kept, because the run history is part of the provenance,
    # but only one of them is the result, and `superseded` marks the rest -- so counting failures
    # by name and exporting the time series both see each scenario exactly once. Without this the
    # deposit carried those 47 scenarios twice, the second copy a truncated run.
    #
    # The survivor is chosen the way extract.py chooses it, by the longest stored time series, so
    # that the published time series and the published metrics are the same run by construction
    # rather than by luck: a truncated run does not show up in the time fractions but silently
    # corrupts every quantity summed over the horizon.
    order = df.sort_values(['converged', 'n_steps', 'finished_at', 'sid'],
                           ascending=False, na_position='last')
    df['superseded'] = ~df.index.isin(order.drop_duplicates('name', keep='first').index)
    return df


def bus_coordinates(engine, grid_ids):
    """Bus coordinates live in the graph metadata, not in the bus table (whose lat/lon are NULL).

    Every profile stores one row per bus with the position in metres from the MV busbar and the
    corresponding lat/lon, so any profile of a grid answers for its whole topology.
    """
    q = text("""SELECT DISTINCT ON (p.pandapower_grid_id, b.pandapower_bus_index)
                       p.pandapower_grid_id AS grid_id, b.pandapower_bus_index AS bus_id,
                       b.node_data->'latlon'->'_geopy_point'->>'latitude' AS lat,
                       b.node_data->'latlon'->'_geopy_point'->>'longitude' AS lon,
                       b.node_data->'coordinates'->>'_shapely_wkt' AS wkt
                FROM building_power.bus_power_profile_assignments b
                JOIN building_power.power_profiles p USING (power_profile_id)
                WHERE p.pandapower_grid_id = ANY(:i)""")
    with engine.connect() as c:
        df = pd.read_sql_query(q, c, params={'i': list(grid_ids)})
    if df.empty:
        return df
    xy = df.wkt.str.extract(r'POINT \(([-0-9.eE]+) ([-0-9.eE]+)\)')
    df['x_m'] = pd.to_numeric(xy[0], errors='coerce')
    df['y_m'] = pd.to_numeric(xy[1], errors='coerce')
    df['lat'] = pd.to_numeric(df.lat, errors='coerce')
    df['lon'] = pd.to_numeric(df.lon, errors='coerce')
    return df.drop(columns='wkt')


def topology(engine, grid_names):
    """Buses, lines and transformers of every grid the campaigns used."""
    with engine.connect() as c:
        grids = pd.read_sql_query(text(
            "SELECT grid_id, grid_name FROM building_power.pandapower_grids WHERE grid_name = ANY(:n)"),
            c, params={'n': list(grid_names)})
        ids = grids.grid_id.tolist()
        bus = pd.read_sql_query(text(
            "SELECT grid_id, bus_id, name, vn_kv, type, zone, in_service "
            "FROM building_power.bus WHERE grid_id = ANY(:i)"), c, params={'i': ids})
        line = pd.read_sql_query(text(
            "SELECT grid_id, line_id, name, std_type, from_bus, to_bus, length_km, r_ohm_per_km, "
            "x_ohm_per_km, c_nf_per_km, max_i_ka FROM building_power.line WHERE grid_id = ANY(:i)"),
            c, params={'i': ids})
        trafo = pd.read_sql_query(text(
            "SELECT grid_id, trafo_id, name, hv_bus, lv_bus, sn_mva, vn_hv_kv, vn_lv_kv, vk_percent, "
            "vkr_percent, vector_group FROM building_power.trafo WHERE grid_id = ANY(:i)"),
            c, params={'i': ids})
    coords = bus_coordinates(engine, ids)
    if not coords.empty:
        bus = bus.merge(coords, on=['grid_id', 'bus_id'], how='left')
    for df in (bus, line, trafo):
        df.insert(0, 'network', df.grid_id.map(grids.set_index('grid_id').grid_name))
    return bus, line, trafo


def households(engine, wanted):
    """Per-household allocation, from the stored profile of each (campaign, PV, network).

    `wanted` maps profile name -> list of (campaign, pv, seed). The list matters: campaigns that
    differ only in the control law share one baseline profile, and keying by name alone would keep
    just the last of them, silently dropping the others from the table. Storage is taken from the
    run-specific profile when it exists, so the table carries the allocation actually simulated.
    """
    with engine.connect() as c:
        prof = pd.read_sql_query(text(
            "SELECT power_profile_id, power_profile_name FROM building_power.power_profiles "
            "WHERE power_profile_name = ANY(:n)"), c, params={'n': list(wanted)})
        if prof.empty:
            return pd.DataFrame()
        rows = pd.read_sql_query(text(
            "SELECT power_profile_id, pandapower_bus_index AS bus_id, node_data "
            "FROM building_power.bus_power_profile_assignments WHERE power_profile_id = ANY(:i)"),
            c, params={'i': prof.power_profile_id.tolist()})
    name = prof.set_index('power_profile_id').power_profile_name
    out = []
    for r in rows.itertuples():
        nd = r.node_data if isinstance(r.node_data, dict) else json.loads(r.node_data)
        hp = nd.get('household_params')
        if not hp:
            continue
        for campaign, pv, seed in wanted[name[r.power_profile_id]]:
            out.append(dict(
                campaign=campaign, solar_kw=pv, seed=seed, bus_id=r.bus_id,
                load_kw=hp.get('LoadPower_kW'),
                pv_kw=(hp.get('SolarPeakPower_MW') or 0) * 1e3,
                storage_kwh=(hp.get('StorageCapacity_MWh') or 0) * 1e3,
                max_charge_kw=(hp.get('MaxChargePower_MW') or 0) * 1e3,
                max_discharge_kw=(hp.get('MaxDischargePower_MW') or 0) * 1e3,
                breaker_kw=(hp.get('BreakerLimit_MW') or 0) * 1e3,
                initial_soc_percent=hp.get('InitialSOC_percent'),
                installation_type=hp.get('InstallationType'), inverter_type=hp.get('InverterType'),
                installation_phases=','.join(nd.get('installation_connection_phases') or []),
                inverter_phases=','.join(nd.get('inverter_connection_phases') or []),
                building_ids=','.join(str(b) for b in (nd.get('connected_buildings_ids') or [])),
                assigned_load_kw=','.join(f"{v:.3f}" for v in (hp.get('AssignedLoadPower_kW') or [])),
            ))
    return pd.DataFrame(out)


def scenario_configs(engine, campaigns=None):
    """The JSON configuration of every scenario: enough to re-run the campaign from scratch."""
    q = text("""SELECT s.parameters->>'name' AS name, s.parameters::text AS config
                FROM building_power.simulation_outputs s
                WHERE s.parameters->>'name' LIKE ANY(:pat) AND s.converged = true""")
    pat = [f'{c}-Solar-%' for c in campaigns] if campaigns else ['Rev%']
    with engine.connect() as c:
        df = pd.read_sql_query(q, c, params={'pat': pat})
    return df.drop_duplicates('name')


def timeseries(engine, sc, out_dir, only=None, chunk=25):
    """Per-phase transformer power of every converged scenario, one Parquet file per campaign.

    This is the raw result every metric in the paper is computed from, so publishing it lets a
    reviewer recompute any number without re-running a simulation. Stored wide (one row per
    scenario, transformer and timestep, with the three phases as columns) and in float32, which is
    well inside the precision the solver delivers and roughly halves the file.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    base = os.path.join(out_dir, 'timeseries_transformer')
    os.makedirs(base, exist_ok=True)
    q = text("""SELECT v.simulation_id AS sid, v.element_index AS transformer,
                       v.variable_name, t.bucket, t.value
                FROM building_power.simulation_variable v
                JOIN building_power.simulation_timeseries t ON t.variable_id = v.variable_id
                WHERE v.simulation_id = ANY(:sids) AND v.element_type = 'transformer'
                  AND v.variable_name IN ('P_a_lv[MW]','P_b_lv[MW]','P_c_lv[MW]')""")

    for campaign, grp in sc[sc.converged & ~sc.superseded].groupby('campaign'):
        if only and campaign not in only:
            continue
        path = os.path.join(base, f'campaign={campaign}.parquet')
        key = grp.set_index('sid')[['solar', 'storage', 'seed']]
        sids, writer, n = grp.sid.astype(int).tolist(), None, 0
        for i in range(0, len(sids), chunk):
            batch = sids[i:i + chunk]
            with engine.connect() as c:
                df = pd.read_sql_query(q, c, params={'sids': batch})
            if df.empty:
                continue
            wide = (df.pivot_table(index=['sid', 'transformer', 'bucket'],
                                   columns='variable_name', values='value')
                      .reset_index()
                      .rename(columns={'P_a_lv[MW]': 'p_a_mw', 'P_b_lv[MW]': 'p_b_mw',
                                       'P_c_lv[MW]': 'p_c_mw'}))
            wide = wide.join(key, on='sid')
            wide = wide[['solar', 'storage', 'seed', 'transformer', 'bucket',
                         'p_a_mw', 'p_b_mw', 'p_c_mw']]
            for col in ('p_a_mw', 'p_b_mw', 'p_c_mw'):
                wide[col] = wide[col].astype('float32')
            for col in ('solar', 'storage', 'seed'):
                wide[col] = wide[col].astype('int32')
            table = pa.Table.from_pandas(wide, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(path, table.schema, compression='zstd')
            writer.write_table(table)
            n += len(wide)
            print(f"  {campaign}: {i + len(batch)}/{len(sids)} scenarios, {n} rows", flush=True)
        if writer is not None:
            writer.close()
            print(f"wrote {path} ({os.path.getsize(path)/1e6:.1f} MB, {n} rows)", flush=True)


def household_timeseries(engine, sc, out_dir, only=None, chunk=25):
    """Battery state of charge and battery power of every household, one Parquet file per campaign.

    The composition figure needs the state of charge of the households under one transformer, and
    no aggregate carries it. Same shape as timeseries(): wide, float32, one file per campaign.
    `household` is the simulator's entity id (`bus<N>`); `bus_id` is the integer in it, which joins
    to households.parquet and, through lines.parquet, to the transformer the household sits under.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    base = os.path.join(out_dir, 'timeseries_household')
    os.makedirs(base, exist_ok=True)
    q = text("""SELECT v.simulation_id AS sid, v.element_index AS household,
                       v.variable_name, t.bucket, t.value
                FROM building_power.simulation_variable v
                JOIN building_power.simulation_timeseries t ON t.variable_id = v.variable_id
                WHERE v.simulation_id = ANY(:sids) AND v.element_type = 'householdproducer'
                  AND v.variable_name IN ('SOC[MWh]', 'BatteryPower[MW]')""")

    for campaign, grp in sc[sc.converged & ~sc.superseded].groupby('campaign'):
        if only and campaign not in only:
            continue
        path = os.path.join(base, f'campaign={campaign}.parquet')
        key = grp.set_index('sid')[['solar', 'storage', 'seed']]
        sids, writer, n = grp.sid.astype(int).tolist(), None, 0
        for i in range(0, len(sids), chunk):
            batch = sids[i:i + chunk]
            with engine.connect() as c:
                df = pd.read_sql_query(q, c, params={'sids': batch})
            if df.empty:
                continue
            wide = (df.pivot_table(index=['sid', 'household', 'bucket'],
                                   columns='variable_name', values='value')
                      .reset_index()
                      .rename(columns={'SOC[MWh]': 'soc_mwh', 'BatteryPower[MW]': 'battery_mw'}))
            wide = wide.join(key, on='sid')
            wide['bus_id'] = wide.household.str.extract(r'(\d+)').astype('int32')
            wide = wide[['solar', 'storage', 'seed', 'household', 'bus_id', 'bucket',
                         'soc_mwh', 'battery_mw']]
            for col in ('soc_mwh', 'battery_mw'):
                wide[col] = wide[col].astype('float32')
            for col in ('solar', 'storage', 'seed'):
                wide[col] = wide[col].astype('int32')
            table = pa.Table.from_pandas(wide, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(path, table.schema, compression='zstd')
            writer.write_table(table)
            n += len(wide)
            print(f"  {campaign}: {i + len(batch)}/{len(sids)} scenarios, {n} rows", flush=True)
        if writer is not None:
            writer.close()
            print(f"wrote {path} ({os.path.getsize(path)/1e6:.1f} MB, {n} rows)", flush=True)


def pv_timeseries(engine, sc, out_dir, only=None, chunk=25):
    """Total PV generation of every network at every step, one Parquet file per campaign.

    PV does not depend on the storage level (the irradiance and the PV allocation belong to the
    network and the PV level), so it is read from the storage-0 run of each (PV level, network).
    The paper uses it to separate steps with and without generation in the network (the day/night
    split of phase-only inversion).
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    base = os.path.join(out_dir, 'timeseries_pv')
    os.makedirs(base, exist_ok=True)
    q = text("""SELECT v.simulation_id AS sid, t.bucket, sum(t.value) AS pv_mw
                FROM building_power.simulation_variable v
                JOIN building_power.simulation_timeseries t ON t.variable_id = v.variable_id
                WHERE v.simulation_id = ANY(:sids) AND v.element_type = 'householdproducer'
                  AND v.variable_name = 'PVPowerGeneration[MW]'
                GROUP BY 1, 2""")

    sel = sc[sc.converged & ~sc.superseded & (sc.storage == 0)]
    for campaign, grp in sel.groupby('campaign'):
        if only and campaign not in only:
            continue
        path = os.path.join(base, f'campaign={campaign}.parquet')
        key = grp.set_index('sid')[['solar', 'seed']]
        sids, writer, n = grp.sid.astype(int).tolist(), None, 0
        for i in range(0, len(sids), chunk):
            batch = sids[i:i + chunk]
            with engine.connect() as c:
                df = pd.read_sql_query(q, c, params={'sids': batch})
            if df.empty:
                continue
            df = df.join(key, on='sid')[['solar', 'seed', 'bucket', 'pv_mw']]
            df = df.sort_values(['solar', 'seed', 'bucket'])
            df['pv_mw'] = df['pv_mw'].astype('float32')
            for col in ('solar', 'seed'):
                df[col] = df[col].astype('int32')
            table = pa.Table.from_pandas(df, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(path, table.schema, compression='zstd')
            writer.write_table(table)
            n += len(df)
            print(f"  {campaign}: {i + len(batch)}/{len(sids)} scenarios, {n} rows", flush=True)
        if writer is not None:
            writer.close()
            print(f"wrote {path} ({os.path.getsize(path)/1e6:.1f} MB, {n} rows)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='dataset directory to write')
    ap.add_argument('--results', required=True, help='extract.py output (trafo/decomp/household)')
    ap.add_argument('--timeseries', nargs='*', default=None,
                    help='also export the raw transformer time series (optionally only these campaigns)')
    ap.add_argument('--campaigns', nargs='*', default=None,
                    help='restrict the dataset to these campaigns (default: the RevJ deposit set)')
    ap.add_argument('--household-timeseries', nargs='*', default=None,
                    help='also export the household state of charge and battery power '
                         '(optionally only these campaigns)')
    ap.add_argument('--household-solar', type=int, nargs='*', default=None,
                    help='household time series only at these PV levels (kW)')
    ap.add_argument('--household-storage', type=int, nargs='*', default=None,
                    help='household time series only at these storage capacities (kWh)')
    ap.add_argument('--pv-timeseries', nargs='*', default=None,
                    help='also export the total PV generation of every network '
                         '(optionally only these campaigns)')
    ap.add_argument('--pv-only', action='store_true',
                    help='write only timeseries_pv into an existing dataset directory')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    engine = create_engine(extract.db_url())

    keep = set(args.campaigns or DEPOSIT)
    unknown = keep - set(CAMPAIGNS)
    if unknown:
        raise SystemExit(f"no asset templates for {sorted(unknown)}; add them to CAMPAIGNS")
    if args.pv_only:
        # Append to a dataset already written: its scenarios.parquet holds the same selection
        # (converged, superseded) that a full export would compute, without counting every run again.
        sc = pd.read_parquet(os.path.join(args.out, 'scenarios.parquet'))
        pv_timeseries(engine, sc[sc.campaign.isin(keep)], args.out,
                      only=set(args.pv_timeseries or []) or None)
        return
    sc = scenarios(engine, sorted(keep))
    sc = sc[sc.campaign.isin(keep)]
    # The deposit presents only networks that produced a result. A seed whose every run failed to
    # converge contributes no time series and no metric, so publishing its topology and allocation
    # would leave a re-user with a network to account for and nothing to account for it with. The
    # rule is per seed and not per campaign, because a network belongs to the seed: a seed that
    # converged anywhere keeps its network, and with it the failed runs of its other campaigns,
    # which is what the non-convergence of the paired analysis is measured from.
    live = set(sc.loc[sc.converged, 'seed'])
    dead = sorted(set(sc.seed) - live)
    if dead:
        print(f"excluding {len(dead)} seed(s) with no converged run anywhere: {dead}")
        sc = sc[sc.seed.isin(live)]
    sc.to_parquet(os.path.join(args.out, 'scenarios.parquet'), index=False)
    print(f"scenarios: {len(sc)} rows, {sc.campaign.nunique()} campaigns")

    # Several campaigns deliberately share one baseline profile -- that sharing is what
    # pairs them network by network -- so a profile maps to a LIST of campaigns, not one.
    grid_names, wanted = set(), {}
    for campaign, (grid_tpl, prof_tpl) in CAMPAIGNS.items():
        if campaign not in keep:
            continue
        sub = sc[sc.campaign == campaign]
        for seed in sorted(sub.seed.unique()):
            grid_names.add(grid_tpl.format(seed=seed))
            for pv in sorted(sub[sub.seed == seed].solar.unique()):
                wanted.setdefault(prof_tpl.format(pv=pv, seed=seed), []) \
                      .append((campaign, int(pv), int(seed)))

    bus, line, trafo = topology(engine, grid_names)
    bus.to_parquet(os.path.join(args.out, 'buses.parquet'), index=False)
    line.to_parquet(os.path.join(args.out, 'lines.parquet'), index=False)
    trafo.to_parquet(os.path.join(args.out, 'transformers.parquet'), index=False)
    print(f"topology: {bus.network.nunique()} networks, {len(bus)} buses, {len(line)} lines, "
          f"{len(trafo)} transformers")

    hh = households(engine, wanted)
    hh.to_parquet(os.path.join(args.out, 'households.parquet'), index=False)
    print(f"households: {len(hh)} rows over {hh.groupby(['campaign','seed']).ngroups} (campaign, network) pairs")

    # The baseline profile carries no battery. The capacity actually simulated is in the
    # run-specific profile; the composition figure needs it at its storage level, so the
    # allocation of every RevJ-Smooth run at 20 kW PV and 100 kWh travels with the dataset.
    if 'RevJ-Smooth' in keep:
        with engine.connect() as c:
            runp = pd.read_sql_query(text(
                "SELECT power_profile_name FROM building_power.power_profiles "
                "WHERE power_profile_name LIKE 'RevJ-Smooth-Solar-20-Storage-100-Seed-%'"), c)
        w = {}
        for n in runp.power_profile_name:
            m = re.search(r'-Seed-(\d+)', n)
            if m:
                w.setdefault(n, []).append(('RevJ-Smooth-E100', 20, int(m.group(1))))
        run = households(engine, w)
        run.to_parquet(os.path.join(args.out, 'households_run_e100.parquet'), index=False)
        print(f"households_run_e100: {len(run)} rows over {run.seed.nunique() if len(run) else 0} networks")

    cfg = scenario_configs(engine, sorted(keep))
    cfg = cfg[cfg['name'].str.extract(extract.NAME_RE)['campaign'].isin(keep)]
    cfg.to_parquet(os.path.join(args.out, 'scenario_configs.parquet'), index=False)
    print(f"scenario_configs: {len(cfg)} scenarios")

    if args.timeseries is not None:
        timeseries(engine, sc, args.out, only=set(args.timeseries) or None)

    if args.household_timeseries is not None:
        hsc = sc
        if args.household_solar:
            hsc = hsc[hsc.solar.isin(args.household_solar)]
        if args.household_storage:
            hsc = hsc[hsc.storage.isin(args.household_storage)]
        household_timeseries(engine, hsc, args.out,
                             only=set(args.household_timeseries) or None)

    if args.pv_timeseries is not None:
        pv_timeseries(engine, sc, args.out, only=set(args.pv_timeseries) or None)

    # the per-simulation metrics produced by extract.py travel with the dataset
    for src, dst in [('trafo', 'results_transformer'), ('decomp', 'results_decomposition'),
                     ('household', 'results_household')]:
        f = os.path.join(args.results, f'{src}.parquet')
        if os.path.exists(f):
            df = pd.read_parquet(f)
            if 'campaign' in df:
                df = df[df.campaign.isin(keep)]
            df.to_parquet(os.path.join(args.out, f'{dst}.parquet'), index=False)
            if src != 'household':
                df.to_csv(os.path.join(args.out, f'{dst}.csv.gz'), index=False)
            print(f"{dst}: {len(df)} rows")


if __name__ == '__main__':
    main()
