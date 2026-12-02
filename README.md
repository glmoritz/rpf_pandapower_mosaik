# Reverse power flow in radial LV networks with rooftop PV and behind-the-meter storage

Code and data behind the paper

> D. C. Mocelin, G. de S. Peron, O. K. Rayel, U. Chemin Netto, G. L. Moritz,
> *Impact of Distributed Photovoltaic Generation on Reverse Power Flow in Radial Networks*,
> submitted for publication.

The deposit is split in two records with their own DOIs, cross-referenced:

| record | DOI | licence | contents |
|---|---|---|---|
| software | `10.5281/zenodo.24758579` | MIT | the co-simulation platform, the scenario generator, the container definition, the job scripts and the analysis scripts |
| dataset | `10.5281/zenodo.23733508` | CC BY 4.0 | every network, every scenario configuration, the raw per-phase transformer power and the derived metrics, in Parquet |

Both DOIs are *concept* DOIs: they always resolve to the latest version. Each
version also has its own DOI, printed on its Zenodo page, for citing one exactly.

## What the study does

Quasi-static time-series (QSTS) co-simulation of radial low-voltage networks over a
30-day horizon at 15-minute resolution. Mosaik 3 couples five models: a procedural
network generator, a three-state Markov-chain cloud process over a clear-sky
irradiance baseline, a ComStock/ResStock building-load reader, a per-phase household
prosumer with parallel grid-tied inverters and priority-charging batteries under
per-phase breaker limits, and pandapower's unbalanced three-phase load flow.

Each scenario is one (network seed, PV per LV feeder, storage per LV feeder, inverter
control law, inverter phase population). All storage levels of a network share the
same load, PV, phase and irradiance samples, which is what makes the comparisons
paired network by network.

**Sign convention everywhere: `P > 0` means LV → MV, that is, reverse power flow.**

## Layout

```
code/                        the software record
  simulation_worker/         queue worker, asset regeneration, Mosaik scenario
  household_producer/        per-phase prosumer: inverters, battery, breaker limits
  irradiation_model/         clear-sky baseline + Markov cloud process
  power_consumption_model/   ComStock/ResStock profile reader
  postgres_model/            result storage
  local-mosaik-pandapower-2/ pandapower runner for Mosaik (modified; MIT, see NOTICE.md)
  create_random_network.py   procedural radial LV network generator
  generate_power_profile.py  load/PV/storage/phase allocation per household
  generate_queue_files.py    writes the JSON configuration of every scenario
  build_eulv_network.py      rebuilds the IEEE European LV Test Feeder
  analysis_rev1/             extraction, statistics, every table and figure
  containers/                Apptainer definitions and the Slurm job script
  requirements.txt           the exact dependency set of the image
data/                        the dataset record, see data/DATASET.md
```

## Reproducing the paper

Every number, table and figure is regenerated from `data/` alone, with no
simulation and no database (`data/DATASET.md` maps each one to its script):

```sh
cd code/analysis_rev1
python paper_tables.py       --data ../../data > paper_tables.tex   # every table body, as LaTeX
python paper_numbers.py      --data ../../data > paper_numbers.txt  # numbers quoted in the text
python phase_only_numbers.py --data ../../data > phase_only_numbers.txt
python mixed_models.py       --data ../../data --out out
cd figures
for f in fig_network_topology fig_network_sld fig_hm_time fig_hm_peak fig_hm_energy \
         fig_reductions_ci fig_trafo_composition; do
    python $f.py --data ../../../data --out ../out
done
python network_report.py --data ../../../data --out ../out/networks_report.pdf  # per-network annex
```

Each figure script is named after the figure it produces and draws the network
of the paper by default. The prosumer schematic and the calculation flowchart are
drawn in TikZ in the manuscript source and need no data.

## Re-running the simulations

```sh
apptainer build duilio-base.sif code/containers/duilio-base.def
# one JSON per scenario, exactly as deposited
python code/generate_queue_files.py --mode fixed-storage-sweep \
    --prefix MyRun --profile-prefix MyRun- --seeds 1111 2222 \
    --baseline-dir 00_baseline --output-dir 01_params
# build the networks and the frozen load/PV allocation, then drain the queue
apptainer exec --env-file run.env duilio-base.sif \
    python -m simulation_worker.RegenerateAssets --network --profile --folder 00_baseline
apptainer exec --env-file run.env duilio-base.sif \
    python -m simulation_worker.SimulationWorker --workers 16
```

`run.env` holds the queue directories and the PostgreSQL/TimescaleDB connection;
`code/containers/run.env.example` is a template. `code/containers/rev3-array.sbatch`
is the Slurm script that ran the published campaigns (one simulation per job), and
`code/containers/manifests/code_rev3.sha256` is the SHA-256 manifest of the code
tree it executed. The released simulator matches that manifest except where the database
password used to have a hard-coded fallback (`simulation_worker/RegenerateAssets.py`,
`create_tables.py`, `duilio_3ph_evaluate.py`); there the release reads it from the
environment only. The analysis scripts (`analysis_rev1/`) read only the results and
were revised after the runs, so they differ from the manifest. The manifest also lists development scripts of that tree that are
not part of the release.

Alternatively, the configuration of every deposited scenario can be written back
out of the dataset:

```python
import pandas as pd, pathlib
for r in pd.read_parquet('data/scenario_configs.parquet').itertuples():
    pathlib.Path('01_params', r.name).write_text(r.config)
```

## Reproducibility

All simulations ran in one container image: Python 3.13, Mosaik 3.5.0,
mosaik-api-v3 3.0.13, pandapower 2.14.11, NumPy 1.26.4, pandas 2.2.3, SciPy
1.13.1, pvlib 0.9.5, networkx 3.4.2 (the complete pinned set is
`code/requirements.txt`). Every random quantity derives from the scenario seed
through a `numpy.random.SeedSequence` tree, so adding or removing entities
elsewhere does not perturb existing draws; two independent executions of the same
scenario produce bit-identical time series for every stored variable.

Not every quantity the simulator computes is deposited: the full per-bus voltage
and per-household time series of all scenarios amount to more than a terabyte.
The deposit contains what the paper's metrics are computed from — the per-phase
transformer power of every scenario — plus the per-household energy balances, the
network PV generation of the cohort, the household battery series behind Fig. 6,
and the configuration needed to regenerate the rest.
