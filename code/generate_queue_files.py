#!/usr/bin/env python3
"""
Generate simulation queue JSON files.

Modes:
    - matrix: generate one config per Solar × Storage × Seed combination.
    - fixed-storage-sweep: generate a baseline profile batch plus a storage-sweep
      batch that reuses the same randomized load/PV assignment for all storage
      levels of a given solar+seed combination.

Usage:
    python generate_queue_files.py
    python generate_queue_files.py --output-dir some/dir
    python generate_queue_files.py --mode fixed-storage-sweep
    python generate_queue_files.py --mode fixed-storage-sweep \
        --output-dir results/duilio_debug/01_params \
        --baseline-dir results/duilio_debug/00_baseline_profiles
"""

import argparse
import json
import os

# --- Parameter matrix ---

SOLAR_CONFIGS = {
    5:  [5, 8],
    10: [10, 15],
    20: [20, 25],
}

STORAGE_CONFIGS = {
    0:  [0, 0],
    5:  [5, 5],
    10: [10, 10],
    20: [20, 20],
    30: [30, 30],
    40: [40, 40],
    50: [50, 50],
    60: [60, 60],
    70: [70, 70],
    80: [80, 80],
    90: [90, 90],
    100: [100, 100],
}

# Capacities far above any residential sizing, used by the extended-capacity
# campaign. They are deliberately unrealistic: the question they answer is what
# survives even when the battery is made absurdly large. Kept out of the default
# grid so an unqualified run still reproduces the paper's 12-level sweep.
EXTENDED_STORAGE_CONFIGS = {k: [k, k] for k in (125, 150, 200, 250, 300, 400, 500, 600)}
ALL_STORAGE_CONFIGS = {**STORAGE_CONFIGS, **EXTENDED_STORAGE_CONFIGS}

SEEDS = [1111, 2222, 3333, 4444, 5555, 6666, 7777, 8888,
         9999, 10101, 11111, 12222, 13333, 14444, 15555, 16666]

# --- Fixed parameters (common to all configs) ---

FIXED_PARAMS = {
    "description": "This is the first test configuration for the pandapower simulation.",
    "step_size_s": 900,
    "start_time": "2018-01-01 00:00:00",
    "simulation_time_s": 2592000,
    "panel_efficiency": 0.5,
    "use_saved_network_if_exists": True,
    "use_saved_power_profile_if_exists": True,
    "mv_bus_latitude": -25.4505,
    "mv_bus_longitude": -49.231,
    "network_id": "medium_test_network",
    "commercial_range": [0, 0],
    "industrial_range": [0, 0],
    "residential_range": [5, 5],
    "line_buses_range": [3, 5],
    "line_forks_range": [1, 2],
    "solar_power_steps": 10,
    "load_power_range_per_branch_kW": [15, 15],
    "initial_capacity_range": [50.0, 50.0],
}

# --- Standardized parameters (user chose option 3: breaker=4, balance=true, fork=[30,80]) ---

STANDARDIZED_PARAMS = {
    "fork_length_range": [50, 80],
    "breaker_limit_per_phase_kW": 8,
    "balance_phase_loading": True,
}


# Physics presets. "paper" reproduces the High-Load-* cohort of the submitted
# manuscript (SEGAN-D-26-04000); "high-consumption" is the Sep-2026 campaign.
PRESETS = {
    "high-consumption": {
        "load_power_range_per_branch_kW": [15, 15],
        "fork_length_range": [50, 80],
        "breaker_limit_per_phase_kW": 8,
    },
    "paper": {
        "load_power_range_per_branch_kW": [5, 5],
        "fork_length_range": [50, 150],
        "breaker_limit_per_phase_kW": 10,
    },
}

# Set from the command line in main().
SCALE = 1.0          # multiplies the per-branch load/PV/storage budgets
NETWORK_ID = None    # overrides the network the scenario looks up
PREFIX = "High-Consumption"
PROFILE_PREFIX = ""
PRESET = "high-consumption"
INVERTER_MODE = None
PHASE_MIX = None     # [p1, p2, p3]: target share of 1ph/2ph/3ph inverters


def build_common_config(seed, name, solar_kw, storage_range_kwh, power_profile_id):
    """Build config payload shared by all generation modes."""
    base_name = name.replace(".json", "")
    config = {
        "random_seed": seed,
        "name": name,
        "output_file": f"{base_name}.csv",
        "power_profile_id": power_profile_id,
        "solar_power_range_per_branch_kW": SOLAR_CONFIGS[solar_kw],
        "storage_capacity_range_per_branch_kWh": list(storage_range_kwh),
    }
    config.update(FIXED_PARAMS)
    config.update(STANDARDIZED_PARAMS)
    config.update(PRESETS[PRESET])
    if NETWORK_ID:
        config["network_id"] = NETWORK_ID
    if SCALE != 1.0:
        # An imported feeder has many more customers per transformer than a
        # generated branch, so the per-branch budgets are scaled to keep the
        # per-household load, PV and storage of the generated cohort.
        for key in ("solar_power_range_per_branch_kW", "storage_capacity_range_per_branch_kWh",
                    "load_power_range_per_branch_kW"):
            config[key] = [round(v * SCALE, 3) for v in config[key]]
    if INVERTER_MODE:
        config["inverter_phase_control"] = INVERTER_MODE
    if PHASE_MIX:
        config["inverter_phase_mix"] = list(PHASE_MIX)
    return config


def generate_config(solar_kw, storage_kwh, seed):
    """Generate a single simulation config dict for the full matrix mode."""
    name = f"{PREFIX}-Solar-{solar_kw}-Storage-{storage_kwh}-seed{seed}.json"
    config = build_common_config(
        seed=seed,
        name=name,
        solar_kw=solar_kw,
        storage_range_kwh=ALL_STORAGE_CONFIGS[storage_kwh],
        power_profile_id=f"Solar-{solar_kw}-Storage-{storage_kwh}-Seed-{seed}",
    )
    config["fixed_load_profile_id"] = f"Solar-{solar_kw}-Seed-{seed}"
    return name, config


def generate_baseline_config(solar_kw, seed, baseline_storage_kwh):
    """Generate the baseline profile used by a fixed storage sweep."""
    fixed_profile_id = f"{PROFILE_PREFIX}Solar-{solar_kw}-Seed-{seed}"
    name = f"Baseline-{PREFIX}-Solar-{solar_kw}-Seed-{seed}.json"
    config = build_common_config(
        seed=seed,
        name=name,
        solar_kw=solar_kw,
        storage_range_kwh=[baseline_storage_kwh, baseline_storage_kwh],
        power_profile_id=fixed_profile_id,
    )
    config["fixed_load_profile_id"] = fixed_profile_id
    config["require_existing_assets"] = False
    return name, config


def generate_fixed_sweep_config(solar_kw, storage_kwh, seed):
    """Generate a storage-sweep config that reuses a baseline load/PV profile."""
    fixed_profile_id = f"{PROFILE_PREFIX}Solar-{solar_kw}-Seed-{seed}"
    name = f"{PREFIX}-Solar-{solar_kw}-Storage-{storage_kwh}-seed{seed}.json"
    config = build_common_config(
        seed=seed,
        name=name,
        solar_kw=solar_kw,
        storage_range_kwh=ALL_STORAGE_CONFIGS[storage_kwh],
        power_profile_id=f"{PREFIX}-Solar-{solar_kw}-Storage-{storage_kwh}-Seed-{seed}",
    )
    config["fixed_load_profile_id"] = fixed_profile_id
    config["preserve_load_when_changing_storage"] = True
    config["require_existing_assets"] = True
    return name, config


def write_config(output_dir, name, config):
    filepath = os.path.join(output_dir, name)
    with open(filepath, "w") as f:
        json.dump(config, f, indent=4)


def print_common_summary(solar_levels=None, storage_levels=None):
    solar_levels = solar_levels or sorted(SOLAR_CONFIGS)
    storage_levels = storage_levels or sorted(STORAGE_CONFIGS)
    print(f"\nMatrix: {len(solar_levels)} solar × {len(storage_levels)} storage × {len(SEEDS)} seeds")
    print(f"Solar levels: {solar_levels} kW")
    print(f"Storage levels: {storage_levels} kWh")
    print(f"Seeds: {SEEDS}")
    if PHASE_MIX:
        print(f"Inverter phase mix (1ph/2ph/3ph): {PHASE_MIX}")
    print(
        f"\nStandardized params: breaker={STANDARDIZED_PARAMS['breaker_limit_per_phase_kW']}kW, "
        f"balance={STANDARDIZED_PARAMS['balance_phase_loading']}, "
        f"fork={STANDARDIZED_PARAMS['fork_length_range']}"
    )


def main():
    parser = argparse.ArgumentParser(description="Generate simulation queue JSON files")
    parser.add_argument(
        "--mode",
        choices=["matrix", "fixed-storage-sweep"],
        default="matrix",
        help=(
            "Generation mode. 'matrix' writes one config per solar/storage/seed. "
            "'fixed-storage-sweep' also writes baseline profile configs so all storage levels "
            "for a given solar+seed reuse the same randomized load/PV assignment."
        ),
    )
    parser.add_argument(
        "--output-dir",
        default=os.path.join(os.path.dirname(__file__), "results", "duilio_debug", "01_params"),
        help="Directory to write JSON files to (default: results/duilio_debug/01_params/)",
    )
    parser.add_argument(
        "--baseline-dir",
        default=None,
        help=(
            "Directory for baseline profile JSON files when using --mode fixed-storage-sweep. "
            "Default: <output-dir>/../00_baseline_profiles"
        ),
    )
    parser.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        default=None,
        help=(
            "Override the built-in seed list. Use a fresh set to generate a campaign whose "
            "networks/profiles do not exist yet, so RegenerateAssets builds them from scratch "
            "instead of reusing assets from an earlier run."
        ),
    )
    parser.add_argument(
        "--baseline-storage-kwh",
        type=float,
        default=0.0,
        help=(
            "Storage level used when generating baseline profiles in fixed-storage-sweep mode. "
            "Use 0 to freeze only load/PV placement; use a non-zero value to also freeze storage ratios."
        ),
    )
    parser.add_argument("--preset", choices=sorted(PRESETS), default="high-consumption",
                        help="Physics preset (load, fork length, breaker).")
    parser.add_argument("--prefix", default="High-Consumption",
                        help="Campaign name prefix for the JSON/simulation names.")
    parser.add_argument("--profile-prefix", default="",
                        help="Prefix for power-profile names, so a campaign never collides "
                             "with profiles an earlier campaign saved on the same grid.")
    parser.add_argument("--scale-branch", type=float, default=1.0,
                        help="multiply the per-branch load/PV/storage budgets (imported feeders).")
    parser.add_argument("--network-id", default=None,
                        help="network looked up by the scenario (default: the generated one).")
    parser.add_argument("--phase-mix", type=float, nargs=3, default=None,
                        metavar=("P1PH", "P2PH", "P3PH"),
                        help="Target share of 1ph/2ph/3ph INVERTERS per branch, e.g. "
                             "--phase-mix 0 0.5 0.5. Omitted = the model's PV-size rule.")
    parser.add_argument("--solar", type=int, nargs="+", default=None,
                        choices=sorted(SOLAR_CONFIGS),
                        help="Restrict to these PV levels (default: all).")
    parser.add_argument("--storage", type=int, nargs="+", default=None,
                        help="Restrict to these storage levels in kWh (default: the paper's "
                             f"12-level grid; extended levels available: "
                             f"{sorted(EXTENDED_STORAGE_CONFIGS)}).")
    parser.add_argument("--inverter-mode", default=None,
                        choices=["equal_split", "per_phase_independent", "phase_balancing"],
                        help="Written as inverter_phase_control; omitted = model default.")
    args = parser.parse_args()

    global PREFIX, PROFILE_PREFIX, PRESET, INVERTER_MODE, SCALE, NETWORK_ID, PHASE_MIX
    PREFIX, PROFILE_PREFIX, PRESET = args.prefix, args.profile_prefix, args.preset
    INVERTER_MODE = args.inverter_mode
    SCALE, NETWORK_ID = args.scale_branch, args.network_id
    PHASE_MIX = args.phase_mix

    solar_levels = sorted(args.solar) if args.solar else sorted(SOLAR_CONFIGS)
    if args.storage:
        unknown = [k for k in args.storage if k not in ALL_STORAGE_CONFIGS]
        if unknown:
            parser.error(f"unknown storage levels {unknown}; "
                         f"available: {sorted(ALL_STORAGE_CONFIGS)}")
        storage_levels = sorted(args.storage)
    else:
        storage_levels = sorted(STORAGE_CONFIGS)

    if args.seeds:
        global SEEDS
        SEEDS = args.seeds

    os.makedirs(args.output_dir, exist_ok=True)

    if args.mode == "matrix":
        count = 0
        for solar_kw in solar_levels:
            for storage_kwh in storage_levels:
                for seed in SEEDS:
                    name, config = generate_config(solar_kw, storage_kwh, seed)
                    write_config(args.output_dir, name, config)
                    count += 1

        print(f"Generated {count} JSON files in {args.output_dir}")
        print_common_summary(solar_levels, storage_levels)
        return

    baseline_dir = args.baseline_dir
    if baseline_dir is None:
        baseline_dir = os.path.join(os.path.dirname(args.output_dir), "00_baseline_profiles")

    os.makedirs(baseline_dir, exist_ok=True)

    baseline_count = 0
    sweep_count = 0

    for solar_kw in solar_levels:
        for seed in SEEDS:
            name, config = generate_baseline_config(solar_kw, seed, args.baseline_storage_kwh)
            write_config(baseline_dir, name, config)
            baseline_count += 1

    for solar_kw in solar_levels:
        for storage_kwh in storage_levels:
            for seed in SEEDS:
                name, config = generate_fixed_sweep_config(solar_kw, storage_kwh, seed)
                write_config(args.output_dir, name, config)
                sweep_count += 1

    print(f"Generated {baseline_count} baseline JSON files in {baseline_dir}")
    print(f"Generated {sweep_count} sweep JSON files in {args.output_dir}")
    print_common_summary(solar_levels, storage_levels)
    print(
        "\nFixed storage sweep workflow:\n"
        f"  1. Pre-generate baseline profiles: python -m simulation_worker.RegenerateAssets --network --profile --folder {baseline_dir}\n"
        f"  2. Run the storage sweep using JSONs from: {args.output_dir}\n"
        "  3. Each sweep run keeps the same randomized load/PV assignment and only updates storage."
    )


if __name__ == "__main__":
    main()
