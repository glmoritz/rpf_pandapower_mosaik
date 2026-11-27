# Third-party components and licences

| component | where | licence |
|---|---|---|
| this platform and its analysis scripts | everything not listed below | MIT (`LICENSE`) |
| `mosaik-pandapower-2`, modified | `code/local-mosaik-pandapower-2/` | MIT, Copyright (c) 2023 Eike Schulte — licence retained in that directory |
| pandapower, Mosaik, pvlib, NumPy, pandas, SciPy, … | not redistributed; pinned in `code/requirements.txt` | their own, see each project |
| ComStock / ResStock building-load profiles (NREL, via OpenEI) | **not redistributed**; the dataset stores only the identifier of each building profile used | NREL / OpenEI terms |
| IEEE European Low Voltage Test Feeder | **not redistributed**; `code/build_eulv_network.py` rebuilds it from the published data | IEEE PES Test Feeder terms |

The simulation results deposited in the companion dataset record are licensed
CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`).

Nothing in this deposit contains measured consumption of real households.
Every load profile is simulated building stock; every network is either
procedurally generated or a published test network.
