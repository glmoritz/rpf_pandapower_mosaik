"""
Test cases for HouseholdProducerModel power balance verification.

The fundamental energy balance at the AC bus at every simulation step must be:

    sum(P_phase_load) + BreakerOverload = load_mw - pv_mw + charge_power_mw

Or equivalently (with the model's output names):

    sum(P_{a,b,c}_load[MW]) + BreakerOverload[MW]
        = PowerConsumption[MW] - PVPowerGeneration[MW] + BatteryPower[MW]

These tests instantiate the HouseholdProducerModel directly (bypassing mosaik)
and call its step() method with known inputs, then verify the balance holds.

Bug hypotheses tested:
  1. Basic balance: no PV, no battery, no breaker → P_load must equal load.
  2. Curtailment bug: inverter_net_mw does NOT subtract curtailment, so the
     grid-side P_load includes power that should have been curtailed.
  3. Self-scheduling fallback bug: entity stores 'last_load_power_mw' but the
     step function reads entity.get('load_mw', 0.0) — so self-scheduled steps
     (no new inputs) silently reset load to 0.
  4. Breaker + various installation/inverter types.
"""

import pytest
import numpy as np
from household_producer.HouseholdProducerModel import HouseholdProducerModel


# ---------------------------------------------------------------------------
# Helper: create a fully initialised model with one entity
# ---------------------------------------------------------------------------
def make_model(
    solar_peak_mw=0.0,
    storage_mwh=0.0,
    initial_soc_pct=50.0,
    max_charge_mw=0.005,
    max_discharge_mw=0.005,
    inverter_type='3ph',
    installation_type='3ph',
    breaker_limit_mw=float('inf'),
    time_step=900,
    index='bus0',
):
    """Return (model, eid) ready for step() calls."""
    model = HouseholdProducerModel()
    model.init(
        sid='test',
        time_resolution=1,
        time_step=time_step,
        sim_start='2025-01-01 00:00:00',
        date_format='%Y-%m-%d %H:%M:%S',
        type='hybrid',
    )
    entities = model.create(
        num=1,
        model='HouseholdProducer',
        SolarPeakPower_MW=[solar_peak_mw],
        StorageCapacity_MWh=[storage_mwh],
        InitialSOC_percent=[initial_soc_pct],
        MaxChargePower_MW=[max_charge_mw],
        MaxDischargePower_MW=[max_discharge_mw],
        InverterType=[inverter_type],
        InstallationType=[installation_type],
        BreakerLimit_MW=[breaker_limit_mw],
        Index=[index],
    )
    eid = entities[0]['eid']
    return model, eid


def build_inputs(eid, power_mw=None, irradiance=None, export_limit=None,
                 grid_demand=None, power_factor=None):
    """Build the mosaik-style inputs dict for a single entity."""
    inp = {}
    if power_mw is not None:
        inp['PowerConsumption[MW]'] = {'src_power': power_mw}
    if irradiance is not None:
        inp['Irradiance[W/m2]'] = {'src_irr': irradiance}
    if export_limit is not None:
        inp['GridExportLimit[MW]'] = {'src_exp': export_limit}
    if grid_demand is not None:
        inp['GridDemand[MW]'] = {'src_gd': grid_demand}
    if power_factor is not None:
        inp['PowerFactorDemand'] = {'src_pf': power_factor}
    return {eid: inp}


def get_results(model, eid):
    """Extract the result dict for an entity after a step."""
    return model.results[eid]


def sum_p_load(results):
    """Sum P_{a,b,c}_load[MW] from results."""
    return (results['P_a_load[MW]']
            + results['P_b_load[MW]']
            + results['P_c_load[MW]'])


def check_balance(results, load_mw, atol=1e-12):
    """
    Verify the fundamental energy balance:
        sum(P_phase_load) + BreakerOverload = load - PV + BatteryCharge + Curtailment

    After the curtailment fix, inverter_net = pv - charge - curtailment,
    so: sum(P_load) = load - inverter_net = load - pv + charge + curtailment
    """
    lhs = sum_p_load(results) + results['BreakerOverload[MW]']
    pv = results['PVPowerGeneration[MW]']
    bat = results['BatteryPower[MW]']
    curtail = results.get('Curtailment[MW]', 0.0)
    rhs = load_mw - pv + bat + curtail
    assert abs(lhs - rhs) < atol, (
        f"Balance violated: LHS={lhs:.15e}  RHS={rhs:.15e}  "
        f"diff={lhs - rhs:.15e}\n"
        f"  sum(P_load)={sum_p_load(results):.6e}, "
        f"BreakerOverload={results['BreakerOverload[MW]']:.6e}, "
        f"load={load_mw:.6e}, PV={pv:.6e}, bat={bat:.6e}, curtail={curtail:.6e}"
    )
    return lhs, rhs


# ============================================================================
# TEST CASE 1 — No PV, no battery, no breaker limit
#   Expected: sum(P_load) == PowerConsumption exactly
# ============================================================================
class TestNoPvNoBattery:

    @pytest.mark.parametrize("load_kw", [0, 1, 3.5, 10, 0.001])
    def test_balance_various_loads(self, load_kw):
        """Pure load, no generation — P_load must equal the consumption."""
        model, eid = make_model(solar_peak_mw=0, storage_mwh=0)
        load_mw = load_kw / 1000.0

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=0), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)
        # With no PV/battery: sum(P_load) should be exactly load_mw
        assert abs(sum_p_load(r) - load_mw) < 1e-12, (
            f"P_load mismatch: sum={sum_p_load(r)}, load={load_mw}"
        )

    def test_balance_over_multiple_steps(self):
        """Run 10 steps at 900 s intervals — balance must hold each step."""
        model, eid = make_model(solar_peak_mw=0, storage_mwh=0)

        loads_kw = [2.0, 3.5, 0.5, 4.0, 1.0, 0.0, 2.5, 3.0, 1.5, 0.1]
        t = 0
        for load_kw in loads_kw:
            load_mw = load_kw / 1000.0
            model.step(t, build_inputs(eid, power_mw=load_mw, irradiance=0), max_advance=900)
            r = get_results(model, eid)
            check_balance(r, load_mw)
            assert abs(sum_p_load(r) - load_mw) < 1e-12
            t += 900

    @pytest.mark.parametrize("inst_type", ['1ph', '2ph', '3ph'])
    def test_installation_types_no_pv(self, inst_type):
        """Balance holds for all installation types when PV=0."""
        model, eid = make_model(
            solar_peak_mw=0, storage_mwh=0,
            inverter_type=inst_type, installation_type=inst_type,
        )
        load_mw = 0.003  # 3 kW

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=0), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)
        assert abs(sum_p_load(r) - load_mw) < 1e-12


# ============================================================================
# TEST CASE 2 — PV generation, no battery, no curtailment
#   Expected: sum(P_load) = load - PV  (can be negative = export)
# ============================================================================
class TestPvNoBattery:

    def test_pv_less_than_load(self):
        """PV doesn't cover full load — grid still imports."""
        model, eid = make_model(solar_peak_mw=0.002, storage_mwh=0)
        load_mw = 0.005  # 5 kW
        irr = 500  # W/m² → PV = 0.001 MW = 1 kW

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)

        expected_p_load = load_mw - r['PVPowerGeneration[MW]']
        assert abs(sum_p_load(r) - expected_p_load) < 1e-12

    def test_pv_exceeds_load(self):
        """PV exceeds load — grid exports (P_load < 0)."""
        model, eid = make_model(solar_peak_mw=0.010, storage_mwh=0)
        load_mw = 0.002  # 2 kW
        irr = 800  # W/m² → PV = 0.008 MW = 8 kW

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)

        # P_load should be negative (net export)
        assert sum_p_load(r) < 0

    def test_zero_load_full_pv(self):
        """Zero load, PV exports everything."""
        model, eid = make_model(solar_peak_mw=0.005, storage_mwh=0)
        load_mw = 0.0
        irr = 1000  # W/m² → PV = 0.005 MW full

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)


# ============================================================================
# TEST CASE 3 — Curtailment: PV surplus exceeds export limit
#   This tests the suspected curtailment bug: inverter_net_mw does NOT
#   subtract pv_curtail_mw, so the grid receives more than the export cap.
# ============================================================================
class TestCurtailment:

    def test_curtailment_enforced_on_grid(self):
        """
        PV=10kW, load=1kW, export limit=3kW, no battery.
        Surplus = 9kW.  Export should be capped at 3kW.
        Curtailment = 9 - 3 = 6 kW.

        Expected grid export per the PHYSICAL model:
            sum(P_load) = 1kW - (10kW - 6kW) = 1 - 4 = -3kW  (export capped at 3kW)

        BUG: code computes inverter_net = pv - battery = 10 - 0 = 10kW
             so sum(P_load) = 1 - 10 = -9kW  (violating the export cap!)
        """
        model, eid = make_model(solar_peak_mw=0.010, storage_mwh=0)
        load_mw = 0.001  # 1 kW
        irr = 1000  # PV = 10 kW = 0.010 MW
        export_limit_mw = 0.003  # 3 kW

        model.step(
            0,
            build_inputs(eid, power_mw=load_mw, irradiance=irr,
                         export_limit=export_limit_mw),
            max_advance=900,
        )
        r = get_results(model, eid)

        curtailment = r['Curtailment[MW]']
        pv = r['PVPowerGeneration[MW]']

        # The model's internal balance should still hold (its own accounting)
        check_balance(r, load_mw)

        # Now check if curtailment is actually enforced:
        # Physical export = -sum(P_load)  (negative P_load = export)
        actual_export_mw = -sum_p_load(r)

        print(f"\n  Curtailment: {curtailment*1000:.3f} kW")
        print(f"  PV: {pv*1000:.3f} kW")
        print(f"  Load: {load_mw*1000:.3f} kW")
        print(f"  Export limit: {export_limit_mw*1000:.3f} kW")
        print(f"  Actual grid export: {actual_export_mw*1000:.3f} kW")

        if curtailment > 1e-9:
            # If there IS curtailment, the export should respect the cap
            # This will FAIL if the curtailment bug exists
            assert actual_export_mw <= export_limit_mw + 1e-9, (
                f"CURTAILMENT BUG: Grid export ({actual_export_mw*1000:.3f} kW) "
                f"exceeds export limit ({export_limit_mw*1000:.3f} kW) "
                f"despite curtailment of {curtailment*1000:.3f} kW. "
                f"inverter_net_mw does not subtract curtailment!"
            )


# ============================================================================
# TEST CASE 4 — PV with battery
#   Tests charging and discharging scenarios.
# ============================================================================
class TestPvWithBattery:

    def test_battery_charging(self):
        """PV surplus charges battery — balance must hold."""
        model, eid = make_model(
            solar_peak_mw=0.010,  # 10 kW peak
            storage_mwh=0.010,    # 10 kWh
            initial_soc_pct=10,
            max_charge_mw=0.005,  # 5 kW
            max_discharge_mw=0.005,
        )
        load_mw = 0.002  # 2 kW
        irr = 1000  # PV = 10 kW

        # First step at t=0 has step_seconds=1 which is too short for the
        # minimum_battery_operation_time guard (10s). Run a second step
        # at proper interval so the battery can actually charge.
        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        model.step(900, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)

        # Battery should be charging (positive BatteryPower)
        assert r['BatteryPower[MW]'] > 0, "Battery should be charging"

    def test_battery_discharging_deficit(self):
        """Load exceeds PV — battery discharges to cover deficit."""
        model, eid = make_model(
            solar_peak_mw=0.002,  # 2 kW peak
            storage_mwh=0.010,    # 10 kWh
            initial_soc_pct=80,
            max_charge_mw=0.005,
            max_discharge_mw=0.005,
        )
        load_mw = 0.005  # 5 kW
        irr = 500  # PV = 1 kW

        # First step to establish SOC
        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        # Second step — SOC was integrated, balance should hold
        model.step(900, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)

        # Battery should be discharging (negative BatteryPower)
        assert r['BatteryPower[MW]'] < 0, "Battery should be discharging"

    def test_no_pv_battery_discharge(self):
        """Night time: no PV, battery discharges to reduce grid import."""
        model, eid = make_model(
            solar_peak_mw=0.005,
            storage_mwh=0.010,
            initial_soc_pct=80,
            max_charge_mw=0.005,
            max_discharge_mw=0.005,
        )
        load_mw = 0.003  # 3 kW
        irr = 0  # Night

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        model.step(900, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)


# ============================================================================
# TEST CASE 5 — Breaker limit engagement
# ============================================================================
class TestBreakerLimit:

    def test_breaker_clips_import(self):
        """Heavy load with tight breaker — BreakerOverload must be > 0."""
        model, eid = make_model(
            solar_peak_mw=0,
            storage_mwh=0,
            breaker_limit_mw=0.001,  # 1 kW per phase
            installation_type='3ph',
            inverter_type='3ph',
        )
        load_mw = 0.009  # 9 kW (3 kW per phase on average)

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=0), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)

        # With 9kW / 3 phases ≈ 3kW per phase, breaker at 1kW → overload
        assert r['BreakerOverload[MW]'] > 0, "Breaker should engage"

        # Each phase is capped at breaker_limit_mw
        for ph in ['a', 'b', 'c']:
            assert r[f'P_{ph}_load[MW]'] <= 0.001 + 1e-12

    def test_breaker_doesnt_affect_export(self):
        """Negative P_load (export) should NOT be capped by breaker."""
        model, eid = make_model(
            solar_peak_mw=0.010,
            storage_mwh=0,
            breaker_limit_mw=0.001,  # 1 kW per phase
        )
        load_mw = 0.001  # 1 kW
        irr = 1000  # PV = 10 kW

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)

        check_balance(r, load_mw)

        # P_load should be negative (export) — breaker only limits import
        assert sum_p_load(r) < 0
        assert r['BreakerOverload[MW]'] == 0  # No overload when exporting


# ============================================================================
# TEST CASE 6 — Self-scheduling fallback bug
#   When the householdproducer self-schedules (battery event), inputs may not
#   contain PowerConsumption[MW].  The fallback reads entity.get('load_mw')
#   but the entity stores 'last_load_power_mw' → defaults to 0!
# ============================================================================
class TestSelfSchedulingBug:

    def test_load_persists_without_new_input(self):
        """
        Simulate a self-scheduled step where PowerConsumption is NOT in inputs.
        The model should use the PREVIOUS load value, not default to 0.
        """
        model, eid = make_model(
            solar_peak_mw=0.005,
            storage_mwh=0.010,
            initial_soc_pct=50,
            max_charge_mw=0.005,
            max_discharge_mw=0.005,
        )
        load_mw = 0.003  # 3 kW

        # Step 1: provide full inputs
        model.step(
            0,
            build_inputs(eid, power_mw=load_mw, irradiance=800),
            max_advance=900,
        )
        r1 = get_results(model, eid)
        check_balance(r1, load_mw)

        # Step 2: simulate a self-scheduled sub-step → NO PowerConsumption input
        # Only provide irradiance (as if it's a trigger from another source)
        inputs_no_power = {eid: {
            'Irradiance[W/m2]': {'src_irr': 800},
            # PowerConsumption[MW] intentionally ABSENT
        }}
        model.step(450, inputs_no_power, max_advance=900)  # mid-step
        r2 = get_results(model, eid)

        # The load should still be 3kW, not 0!
        actual_load_used = sum_p_load(r2) + r2['BreakerOverload[MW]'] + r2['PVPowerGeneration[MW]'] - r2['BatteryPower[MW]']

        print(f"\n  Expected load: {load_mw*1000:.3f} kW")
        print(f"  Actual load inferred from balance: {actual_load_used*1000:.3f} kW")
        print(f"  sum(P_load): {sum_p_load(r2)*1000:.3f} kW")
        print(f"  PV: {r2['PVPowerGeneration[MW]']*1000:.3f} kW")
        print(f"  Battery: {r2['BatteryPower[MW]']*1000:.3f} kW")

        # THIS WILL FAIL if the bug exists (load defaults to 0)
        assert abs(actual_load_used - load_mw) < 1e-9, (
            f"SELF-SCHEDULING BUG: Load dropped to {actual_load_used*1000:.3f} kW "
            f"(expected {load_mw*1000:.3f} kW). "
            f"Entity stores 'last_load_power_mw' but step() reads 'load_mw'."
        )

    def test_load_persists_no_inputs_at_all(self):
        """
        Fully self-scheduled step: NO new inputs at all.
        """
        model, eid = make_model(
            solar_peak_mw=0.005,
            storage_mwh=0.010,
            initial_soc_pct=50,
            max_charge_mw=0.005,
            max_discharge_mw=0.005,
        )
        load_mw = 0.004  # 4 kW

        # Step 1: full inputs
        model.step(
            0,
            build_inputs(eid, power_mw=load_mw, irradiance=600),
            max_advance=900,
        )

        # Step 2: empty inputs (self-scheduled)
        model.step(300, {eid: {}}, max_advance=900)
        r = get_results(model, eid)

        actual_load = (sum_p_load(r) + r['BreakerOverload[MW]']
                       + r['PVPowerGeneration[MW]'] - r['BatteryPower[MW]'])

        assert abs(actual_load - load_mw) < 1e-9, (
            f"SELF-SCHEDULING BUG: Load={actual_load*1000:.3f} kW, "
            f"expected={load_mw*1000:.3f} kW"
        )


# ============================================================================
# TEST CASE 7 — Multi-step with changing inputs (regression suite)
#   Simulates a realistic day-night cycle and checks balance at every step.
# ============================================================================
class TestRealisticSequence:

    def test_day_night_cycle_no_battery(self):
        """
        Simulate 24h (96 steps × 900s) with sinusoidal load + PV.
        No battery. Balance must hold at every step.
        """
        model, eid = make_model(solar_peak_mw=0.005, storage_mwh=0)

        t = 0
        for step_idx in range(96):
            hour = step_idx * 0.25  # hours
            load_kw = 2.0 + 1.5 * np.sin(2 * np.pi * (hour - 6) / 24)
            load_mw = max(0, load_kw / 1000.0)

            # Simple irradiance profile: 0 at night, peak at noon
            if 6 <= hour <= 18:
                irr = 800 * np.sin(np.pi * (hour - 6) / 12)
            else:
                irr = 0.0

            model.step(
                t,
                build_inputs(eid, power_mw=load_mw, irradiance=irr),
                max_advance=900,
            )
            r = get_results(model, eid)
            check_balance(r, load_mw)
            t += 900

    def test_day_night_cycle_with_battery(self):
        """
        Same as above but WITH battery. Balance must still hold every step.
        """
        model, eid = make_model(
            solar_peak_mw=0.005,
            storage_mwh=0.010,
            initial_soc_pct=50,
            max_charge_mw=0.003,
            max_discharge_mw=0.003,
        )

        t = 0
        for step_idx in range(96):
            hour = step_idx * 0.25
            load_kw = 2.0 + 1.5 * np.sin(2 * np.pi * (hour - 6) / 24)
            load_mw = max(0, load_kw / 1000.0)

            if 6 <= hour <= 18:
                irr = 800 * np.sin(np.pi * (hour - 6) / 12)
            else:
                irr = 0.0

            model.step(
                t,
                build_inputs(eid, power_mw=load_mw, irradiance=irr),
                max_advance=900,
            )
            r = get_results(model, eid)
            check_balance(r, load_mw)
            t += 900


# ============================================================================
# TEST CASE 8 — 1-phase installation (common in Brazil)
#   Verify that even with uneven phase mapping, balance holds.
# ============================================================================
class TestSinglePhase:

    def test_1ph_no_pv(self):
        """1-phase install, no PV — all load on one phase."""
        model, eid = make_model(
            solar_peak_mw=0, storage_mwh=0,
            inverter_type='1ph', installation_type='1ph',
        )
        load_mw = 0.003

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=0), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)

        # Only phase 'a' should have load (internal mapping)
        assert abs(r['P_a_load[MW]'] - load_mw) < 1e-12
        assert abs(r['P_b_load[MW]']) < 1e-12
        assert abs(r['P_c_load[MW]']) < 1e-12

    def test_1ph_with_pv(self):
        """1-phase install with PV."""
        model, eid = make_model(
            solar_peak_mw=0.005, storage_mwh=0,
            inverter_type='1ph', installation_type='1ph',
        )
        load_mw = 0.002
        irr = 600  # PV = 0.003 MW

        model.step(0, build_inputs(eid, power_mw=load_mw, irradiance=irr), max_advance=900)
        r = get_results(model, eid)
        check_balance(r, load_mw)


# ============================================================================
# TEST CASE 9 — Aggregation consistency check
#   Verify that sum(P_load) reported by model == PowerConsumption when no
#   PV/battery/breaker — this is what the notebook plots compare.
# ============================================================================
class TestNotebookConsistency:
    """
    These tests mirror exactly what the notebook does:
    - Power[kW] from postgresreader (= PowerConsumption input × 1000)
    - P_%_load[MW] × 1000 from householdproducer

    The two should match when PV=0, Battery=0, BreakerOverload=0.
    """

    def test_exact_match_no_pv_no_battery(self):
        model, eid = make_model(solar_peak_mw=0, storage_mwh=0)

        test_loads_kw = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 0.1, 0.0]
        t = 0
        for load_kw in test_loads_kw:
            load_mw = load_kw / 1000.0
            model.step(
                t,
                build_inputs(eid, power_mw=load_mw, irradiance=0),
                max_advance=900,
            )
            r = get_results(model, eid)

            # What the notebook plots:
            house_grid_demand_kw = load_kw  # Power[kW] from postgresreader
            grid_power_demand_kw = sum_p_load(r) * 1000  # P_%_load[MW] × 1000

            assert abs(house_grid_demand_kw - grid_power_demand_kw) < 1e-9, (
                f"NOTEBOOK MISMATCH at t={t}: "
                f"House Grid Demand={house_grid_demand_kw:.6f} kW, "
                f"Grid Power Demand={grid_power_demand_kw:.6f} kW"
            )
            t += 900


# ============================================================================
# TEST CASE 10 — Multiple entities
#   Sum across entities should equal sum of individual loads.
# ============================================================================
class TestMultipleEntities:

    def test_two_entities_balance(self):
        """Two households — aggregate balance must hold."""
        model = HouseholdProducerModel()
        model.init(
            sid='test', time_resolution=1, time_step=900,
            sim_start='2025-01-01 00:00:00',
            date_format='%Y-%m-%d %H:%M:%S',
            type='hybrid',
        )
        entities = model.create(
            num=2,
            model='HouseholdProducer',
            SolarPeakPower_MW=[0.005, 0.003],
            StorageCapacity_MWh=[0, 0],
            InitialSOC_percent=[0, 0],
            MaxChargePower_MW=[0.005, 0.005],
            MaxDischargePower_MW=[0.005, 0.005],
            InverterType=['3ph', '1ph'],
            InstallationType=['3ph', '1ph'],
            BreakerLimit_MW=[float('inf'), float('inf')],
            Index=['bus0', 'bus1'],
        )

        eid0 = entities[0]['eid']
        eid1 = entities[1]['eid']

        load0_mw = 0.004  # 4 kW
        load1_mw = 0.002  # 2 kW
        irr = 500

        inputs = {
            eid0: {
                'PowerConsumption[MW]': {'src0': load0_mw},
                'Irradiance[W/m2]': {'src_irr0': irr},
            },
            eid1: {
                'PowerConsumption[MW]': {'src1': load1_mw},
                'Irradiance[W/m2]': {'src_irr1': irr},
            },
        }

        model.step(0, inputs, max_advance=900)

        r0 = model.results[eid0]
        r1 = model.results[eid1]

        check_balance(r0, load0_mw)
        check_balance(r1, load1_mw)

        # Aggregate (what the notebook queries with SUM):
        total_p_load = sum_p_load(r0) + sum_p_load(r1)
        total_power_kw = (load0_mw + load1_mw) * 1000
        total_pv = (r0['PVPowerGeneration[MW]'] + r1['PVPowerGeneration[MW]']) * 1000
        total_battery = (r0['BatteryPower[MW]'] + r1['BatteryPower[MW]']) * 1000
        total_overload = (r0['BreakerOverload[MW]'] + r1['BreakerOverload[MW]']) * 1000

        expected_grid_kw = total_power_kw - total_pv + total_battery - total_overload
        actual_grid_kw = total_p_load * 1000

        assert abs(actual_grid_kw - expected_grid_kw) < 1e-6, (
            f"Aggregate mismatch: actual={actual_grid_kw:.6f} kW, "
            f"expected={expected_grid_kw:.6f} kW"
        )


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
