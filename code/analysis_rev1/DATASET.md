# Dataset: per-phase reverse power flow with behind-the-meter storage

Every result the paper reports, in a form that can be re-used or re-run. Written by
`build_dataset.py`. Every figure, every table and every number in the text of the paper is
regenerated from these files alone by the scripts listed under
[Regenerating the paper](#regenerating-the-paper); no database is needed.

Parquet is the primary format (typed, columnar, compressed; readable from Python, R and Julia). The
two small result tables are also written as `.csv.gz` for spreadsheet users.

The dataset holds the five simulation campaigns the paper reports: **224 networks** and **8 922
simulated scenarios**, each a 30-day run at 15-minute steps.

## Campaigns

| campaign | networks (seeds) | PV per LV feeder | storage per LV feeder | inverter control | scenarios | used in the paper for |
|---|---|---|---|---|---|---|
| `RevJ-Smooth` | 200 generated (62001–62235) | 5, 10, 20 kW | 0, 5, 10, 20, …, 100 kWh (12 levels) | equal split | 7 200 | the cohort: Figs. 1, 4, 5, 6 and every table except the last two |
| `RevJ-Paper` | 16 generated (1111, 2222, …, 16666) | 5, 10, 20 kW | 12 levels as above | equal split | 525 | inverter control laws (`tab:control_modes`), reference law |
| `RevJ-PPI` | the same 16 | 5, 10, 20 kW | 12 levels | independent per phase | 520 | `tab:control_modes` |
| `RevJ-PB` | the same 16 | 5, 10, 20 kW | 12 levels | phase balancing | 525 | `tab:control_modes` |
| `RevJ-EULV` | IEEE European LV Test Feeder, 8 allocations (50001–50008) | 5, 10, 20 kW | 0, 10, 20, 30, 50, 80, 100 kWh | equal split | 152 | `tab:eulv` |

**The cohort.** The 200 networks of `RevJ-Smooth` each converged in all 36 scenarios (3 PV levels ×
12 storage capacities), so every cell of every cohort table is averaged over the same 200 networks.

**The control-law networks.** `RevJ-Paper`, `RevJ-PPI` and `RevJ-PB` simulate the same 16
networks with the same allocation, weather and loads; only the inverter control law differs, which
is what pairs them network by network. Not every network solves every scenario under every law: of
the 576 scenarios (16 × 36) per law, 525, 520 and 525 have a converged run, and the others have no
row. `tab:control_modes` therefore pairs on the networks that converged in the cell it compares
(20 kW PV, 100 kWh), and `paper_tables.py` prints that n.

**The EULV feeder.** One network (the IEEE European LV Test Feeder, 906 buses, 55 customers) with
eight allocations of PV, load, storage and phases, drawn from seeds 50001–50008. In
`buses`/`lines`/`transformers` it appears once per seed, as `eulv_network_seed_<seed>`.

A network is identified by `network` (or `grid_id`) in the topology tables and by the pair
(`campaign`, `seed`) in the result tables.

## Files

| file | rows | one row is |
|---|---|---|
| `buses.parquet` | 12 815 | a bus of a network: name, nominal voltage, zone, position (`x_m`, `y_m` from the MV busbar; also `lat`/`lon`) |
| `lines.parquet` | 11 503 | a line: from/to bus, length, conductor type and its electrical parameters |
| `transformers.parquet` | 1 088 | a transformer: HV/LV bus, rating, voltages, short-circuit voltage, vector group |
| `households.parquet` | 10 416 | a household in a (campaign, PV level, network): load, PV, charge/discharge limits, breaker, installation and inverter phases, and the buildings behind its load |
| `households_run_e100.parquet` | 2 433 | the same for the `RevJ-Smooth` runs at 20 kW PV and 100 kWh, with the battery capacity actually simulated (see below) |
| `scenarios.parquet` | 8 954 | a simulation **run**: campaign, PV, storage, seed, network, inverter control, convergence, timestamps, samples stored |
| `scenario_configs.parquet` | 8 922 | the exact JSON configuration of a scenario: the input file of the simulator |
| `timeseries_transformer/campaign=*.parquet` | 126 725 760 over 5 files, 2.0 GB | one 15-minute step of one transformer: `p_a_mw`, `p_b_mw`, `p_c_mw` at the LV terminals. **The raw result every metric is computed from** |
| `timeseries_household/campaign=RevJ-Smooth.parquet` | 7 007 040, 40 MB | one step of one household, `RevJ-Smooth` at 20 kW PV and 100 kWh only: battery state of charge (`soc_mwh`) and battery power (`battery_mw`). Used by Fig. 6 |
| `timeseries_pv/campaign=RevJ-Smooth.parquet` | 1 728 000, 6 MB | one step of one network, `RevJ-Smooth` at every PV level: total PV generation of the network (`pv_mw`), read from the run without storage (PV does not depend on storage). Separates steps with and without generation |
| `results_transformer.parquet` | 132 006 | a (scenario, transformer, phase): inversion time fraction, peak, inverted energy, energy ratio |
| `results_decomposition.parquet` | 44 002 | a (scenario, transformer): per-phase, aggregate and phase-only inversion times |
| `results_household.parquet` | 116 846 | a (scenario, household): PV generated, energy imported and exported (for ξ) |
| `MANIFEST.sha256` | | SHA-256 of every file above |

### Conventions

- **Sign:** `P > 0` means LV → MV, i.e. reverse power flow.
- **Horizon:** 30 days at 15-minute steps, so a complete run stores 2 880 samples per element. All
  8 922 published runs are complete.
- **Allocation per LV feeder:** PV and storage are allocated per LV feeder (what one distribution
  transformer supplies, five per generated network), not per household. `Storage-100` in a scenario
  name is a 100 kWh budget for one LV feeder, spread over the households on it.
- **Configuration keys:** the keys stored in `scenario_configs.parquet` predate the paper's wording
  and read `load_power_range_per_branch_kW`, `solar_power_range_per_branch_kW` and
  `storage_capacity_range_per_branch_kWh`. They are left as the simulator read them; "branch" in a
  key means the LV feeder.
- **Joins:** `timeseries_*` and `results_*` are keyed by campaign (file name or column), `solar`,
  `storage` and `seed`; `households` by `campaign`, `solar_kw`, `seed` and `bus_id`.
  `timeseries_household.bus_id` joins to `households.bus_id`, and through `lines` to the
  transformer that feeds the household.

### Household allocation and battery capacity

`households.parquet` is read from the baseline profile of each (campaign, PV level, network), which
every storage level of that network shares: that sharing is what makes the storage comparison
paired. In `RevJ-Smooth` the baseline carries no battery, so its `storage_kwh` is zero there. The
capacity each household received at a given storage level is in the run-specific profile, which
the simulator builds from the scenario configuration; `households_run_e100.parquet` publishes it for
the runs Fig. 6 draws (20 kW PV, 100 kWh).

### One scenario, sometimes several rows

`scenarios.parquet` holds one row per simulation **run**: 8 922 scenarios produced 8 954 runs,
because a run that was interrupted and re-queued keeps its abandoned row next to the completed one
(28 in `RevJ-Smooth`, 4 in `RevJ-EULV`). Two columns resolve this:

- `n_steps`: samples stored for the first transformer. A complete run has 2 880.
- `superseded`: `True` for every row that is not its scenario's surviving run (the converged run
  with the longest stored series).

**Filter on `converged & ~superseded` to get one row per scenario.** The time series and the
`results_*` tables contain only those runs.

## Regenerating the paper

The scripts are in the software record (`analysis_rev1/` and `analysis_rev1/figures/`). Each takes
the dataset directory as `--data`. They need Python 3.13 with pandas, pyarrow, numpy, scipy,
statsmodels, matplotlib and networkx; the container definition in the software record pins the
versions used.

| in the paper | label | script | reads |
|---|---|---|---|
| Fig. 1(a), network map | `fig:network_map` | `figures/fig_network_topology.py` | buses, lines, transformers, households |
| Fig. 1(b), single-line diagram | `fig:network_sld` | `figures/fig_network_sld.py` | buses, lines, transformers, households |
| Fig. 2, prosumer schematic | `fig:schematic` | TikZ in the manuscript source (no data) | |
| Fig. 3, calculation flowchart | `fig:flowchart` | TikZ in the manuscript source (no data) | |
| Fig. 4(a–c), heat maps of inversion time, peak and inverted energy | `fig:heatmap` | `figures/fig_hm_time.py`, `fig_hm_peak.py`, `fig_hm_energy.py` | results_transformer |
| Fig. 5, paired reductions with confidence intervals | `fig:reductions_ci` | `figures/fig_reductions_ci.py` | results_transformer |
| Fig. 6, composition shift on one transformer | `fig:trafo_composition` | `figures/fig_trafo_composition.py` | results_transformer, results_decomposition, timeseries_transformer, timeseries_household, households, households_run_e100, lines, transformers |
| Table: experiment parameters | `tab:network_params` | household and network statistics from `paper_numbers.py`; the remaining entries are the configuration in `scenario_configs.parquet` | households, buses, lines |
| Table: baseline without storage | `tab:baseline` | `paper_tables.py` | results_transformer |
| Table: storage impact | `tab:storage_impact` | `paper_tables.py` | results_transformer |
| Table: phase-level vs aggregate inversion, ξ | `tab:phase_inversion` | `paper_tables.py` | results_decomposition, results_household |
| Table: inverter control laws | `tab:control_modes` | `paper_tables.py` | results_decomposition |
| Table: IEEE European LV feeder | `tab:eulv` | `paper_tables.py` | results_transformer, results_decomposition, results_household |
| Mixed-effects models (text; table in the response letter) | | `mixed_models.py` | results_transformer, results_decomposition |
| Phase-only inversion in detail: day/night split, transformer classes, export thresholds, the numbers on the Fig. 6 transformer | | `phase_only_numbers.py` | timeseries_transformer, timeseries_pv, timeseries_household, households, households_run_e100, lines, transformers |
| Numbers quoted in the text (reductions at every level, p-values, monotonicity, ξ, export volumes, control-law comparisons) | | `paper_numbers.py` | results_*, households, buses, lines |
| Per-network report, one page per network (annexed to the response letter) | | `figures/network_report.py` | all of the above |

`tab:nomenclature`, `tab:comparison` and `tab:markov` contain no simulation results.

```sh
cd analysis_rev1/figures
for f in fig_network_topology fig_network_sld fig_hm_time fig_hm_peak fig_hm_energy \
         fig_reductions_ci fig_trafo_composition; do
    python $f.py --data <dataset> --out <out>
done
python network_report.py --data <dataset> --out <out>/networks_report.pdf
cd ..
python paper_tables.py  --data <dataset> > paper_tables.tex
python paper_numbers.py --data <dataset> > paper_numbers.txt
python phase_only_numbers.py --data <dataset> > phase_only_numbers.txt
python mixed_models.py  --data <dataset> --out <out>
```

`fig_network_topology.py` and `fig_network_sld.py` draw network `medium_test_network_seed_62079` by
default; `--network` draws any other. `fig_trafo_composition.py` draws transformer 4 of network
62186 by default; `--campaign`, `--seed` and `--transformer` select another, and `--pick` the cohort
transformer with the largest phase-only inversion time at 20 kW PV and 100 kWh among those feeding
at least four households.

## Re-using and re-running

**Re-use the results** (no simulation needed):

```python
import pandas as pd
ts = pd.read_parquet('timeseries_transformer/campaign=RevJ-Smooth.parquet')
one = ts[(ts.solar == 20) & (ts.storage == 100) & (ts.seed == 62079) & (ts.transformer == '0')]
tau = (one[['p_a_mw', 'p_b_mw', 'p_c_mw']] > 0).mean()   # inversion time fraction per phase
```

**Re-run the simulations:** the configurations in `scenario_configs.parquet` are the input files of
the simulator. With the code and the container image of the software record:

```sh
python -c "
import pandas as pd, pathlib
pathlib.Path('01_params').mkdir(exist_ok=True)
for r in pd.read_parquet('scenario_configs.parquet').itertuples():
    pathlib.Path('01_params', r.name).write_text(r.config)"
apptainer exec --env-file duilio.env duilio.sif python -m simulation_worker.SimulationWorker --workers 16
```

Every random quantity derives from the scenario seed, so a re-run reproduces the stored results
bit for bit.
