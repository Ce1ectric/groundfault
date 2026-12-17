# -*- coding: utf-8 -*-
"""The workflow "forecast without an earth fault" (V3) of the service layer: the upstream impedance from R and X of
the short-circuit calculation and the rating plate, the MV network from the demo measuring day, the estimate and its
quantile over the recordings – with the numbers of the library."""
import copy
import doctest
import importlib
import os
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from groundfault import forecast as fc
from groundfault import demo, i18n, transformer
from groundfault.api import WITHOUT_FAULT_STEPS, WithoutFault, WithoutFaultSettings, Workspace

TRUTH_MV = {m: 1 / complex(g, m * 2 * np.pi * 50.0 * 65e-6) for m, g in ((5, 0.07), (7, 0.09))}   # of the demo


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return Workspace(tmp_path_factory.mktemp("work"), layout="en")


@pytest.fixture(scope="module")
def demo_run(work):
    settings = WithoutFaultSettings.demo_values(work.layout, quantile=0.95, fundamental_a=20.0, limits=(30.0,),
                                                upstream_recordings=["TRU_12h_10_000kHz.cfg"])
    with i18n.language("en"):
        run = WithoutFault(work, settings)
        steps = {s.key: s for s in run.run()}
    return run, steps


def test_all_steps_run_on_the_demo(demo_run):
    run, steps = demo_run
    assert list(steps) == list(WITHOUT_FAULT_STEPS)
    for key, step in steps.items():
        assert step.ok, (key, step.skipped, [m.text for m in step.messages])
    assert len(run.recs) == 6 and steps["v3"].has("ct_angle") and steps["v3"].has("v3")


def test_the_upstream_impedance_from_r_and_x_and_the_rating_plate(demo_run):
    run, steps = demo_run
    # HV network: R and X of the short-circuit calculation, constant R; transformer: X_T = u_k·U²/S_rT, R_T not given
    x_t = 0.18 * 20e3 ** 2 / 40e6
    for m in (5, 7):
        assert run.z_hv[m] == pytest.approx(complex(0.03, 0.12 * m))
        assert run.z_up[m] == pytest.approx(complex(0.03, (0.12 + x_t) * m))
    assert steps["network_data"].table("network_data")["X_up_Ohm"].tolist() == pytest.approx([9.6, 13.44])


def test_the_mv_network_and_the_estimate_are_those_of_the_library(demo_run):
    run, steps = demo_run
    s = run.settings
    ct = transformer.ct_angle_from_reference(str(run.path(s.reference["recording"])), "I1", "IRef", orders=s.orders)
    table, pooled = transformer.mv_network_series(run.recs, s.orders, intervals=[None] * 6, roles=run.roles,
                                                  Z_hv=run.z_hv, Z_up=run.z_up, ct_angle_deg=ct)
    pd.testing.assert_frame_equal(steps["v3"].data["v3_pooled"], pooled)
    z_mv = {int(r.order): complex(r.R_Ohm, r.X_Ohm) for r in pooled.itertuples() if r.recordings}
    expected = fc.estimates_without_fault({5: 250.0, 7: 130.0}, 700.0, 20e3 / 3 ** 0.5, run.z_up, Z_F=(0.0, 2.5, 5.0),
                                          I_L=735.0, d=0.03, Z_mv=z_mv, v0_to_v2=False, fundamental_A=20.0)
    pd.testing.assert_frame_equal(steps["estimate"].table("estimate"), expected)
    for m, z in TRUTH_MV.items():                     # the demo's MV network within a few percent
        assert abs(run.z_mv[m] / z - 1) < 0.15


def test_the_quantile_over_the_recordings_and_the_limits(demo_run):
    run, steps = demo_run
    q = steps["estimate"].table("v3_quantile_0")
    assert set(q["order"].astype(str)) >= {"5", "7", "I_H", "I_RES"}
    texts = [t.text for t in steps["estimate"].texts]
    assert any(t.startswith("Z_F = 0 Ω – I_H = ") and "I_RES" in t for t in texts)
    assert any("30 A" in t for t in texts)


def test_the_check_of_the_upstream_impedance_from_a_variation_of_the_mv_side(demo_run):
    run, steps = demo_run
    t = steps["upstream"].table("upstream")
    natural = t[t["natural_sequence"]].set_index("order")
    for m in (5, 7):                                   # the demo: Z_T + Z_HV = (0.05 + 0.03) + j·m·(1.8 + 0.12)
        assert natural.loc[m, "X_up_Ohm"] == pytest.approx(1.92 * m, rel=0.05)
        assert natural.loc[m, "Z_up_data_Ohm"] == pytest.approx(abs(run.z_up[m]))


def test_the_export_writes_the_tables(demo_run):
    run, steps = demo_run
    assert steps["export"].files and all(os.path.isfile(f) for f in steps["export"].files)
    assert any(f.endswith("demo_substation_without_fault_forecast_v3.csv") for f in steps["export"].files)


def test_without_the_rule_of_the_resistance_v3_is_skipped(work, demo_run):
    run, _ = demo_run
    settings = replace(run.settings, resistance=None, demo=False, quantile=None, upstream_recordings=None)
    with i18n.language("en"):
        other = WithoutFault(work, settings)
        steps = {s.key: s for s in other.run(("network_data", "upstream", "v3", "estimate"))}
    assert any("resistance" in m.text for m in steps["network_data"].messages)
    assert steps["upstream"].skipped.startswith("No recordings for the check selected")
    assert steps["v3"].skipped.startswith("The upstream impedance is missing")
    assert steps["estimate"].skipped == "V3 is missing (step “v3”)."


def test_the_transformer_from_the_recordings_and_v3_in_the_other_sequence(work, demo_run):
    run, _ = demo_run
    settings = replace(run.settings, z_t_from_recordings=True, v3_sequence="other", demo=False,
                       upstream_recordings=None)
    with i18n.language("en"):
        other = WithoutFault(work, settings)
        steps = {s.key: s for s in other.run(("network_data", "v3", "estimate"))}
    step = steps["network_data"]
    assert all(s.ok for s in steps.values())
    assert step.has("transformer") and any(t.text.startswith("X_T from the nameplate") for t in step.texts)
    for m in (5, 7):                                   # the demo transformer: 0.05 + j·1.8·m
        assert other.z_t[m].imag == pytest.approx(1.8 * m, rel=0.05)
        assert other.z_up[m] == pytest.approx(other.z_t[m] + other.z_hv[m])
    zt = other.zt_table                                # the load of the demo varies: the fundamental as well
    assert other.z_t and zt[zt.natural_sequence].reliable.all() and (zt.ranges == 6).all()
    assert not other.v3_table.natural_sequence.any() and other.comparison is not None


def _with(run, **changes):
    """``run`` with other settings, for the steps after those the changes concern (each step sets what it gives)."""
    other = copy.copy(run)
    other.settings = replace(run.settings, **changes)
    return other


def test_the_angle_error_of_the_current_transformers_from_the_reference_clamp(demo_run):
    _, steps = demo_run
    ct = steps["v3"].table("ct_angle").set_index("order")
    assert ct.loc[5, "angle_deg"] == pytest.approx(2.0, abs=0.05)          # the demo: 2.0° and 2.8°
    assert ct.loc[7, "angle_deg"] == pytest.approx(2.8, abs=0.05)


def test_with_a_least_share_of_the_hv_side_only_the_recordings_it_drives_are_pooled(demo_run):
    run, _ = demo_run
    other = _with(run, min_hv_share=0.25)
    with i18n.language("en"):
        assert other.v3().ok
    pooled = other.v3_pooled.set_index("order")
    assert pooled.loc[5, "recordings"] == 4 and pooled.loc[7, "recordings"] == 3
    table = other.v3_table
    assert not table[table.hv_share < 0.25].reliable.any()
    for m, z in TRUTH_MV.items():                     # the MV network of the demo within 6 %
        assert abs(other.z_mv[m] / z - 1) < 0.06


def test_the_voltages_from_a_pq_export(demo_run, tmp_path):
    """The quantile per order × factor of a PQ export replaces the voltages of the settings."""
    run, _ = demo_run
    w = demo.make_pq_export(str(tmp_path / "pq_export.csv"), days=8.0)
    other = _with(run, pq_files=(w["path"],), pq_safety_factor=1.25)
    with i18n.language("en"):
        assert other.estimate().ok
    u = other.pq.voltages()
    assert other.pq.valid and u[5] == pytest.approx(1.25 * w["quantiles"][0.95][5], rel=1e-4)
    s = run.settings
    expected = fc.estimates_without_fault({m: u[m] for m in s.orders}, s.i_c, s.u_le, run.z_up, Z_F=s.z_f,
                                          I_L=s.i_l, d=s.d, Z_mv=run.z_mv, v0_to_v2=False,
                                          fundamental_A=s.fundamental_a)
    pd.testing.assert_frame_equal(other.comparison, expected)


def test_x_t_with_the_rated_voltage_of_the_mv_winding(work, demo_run):
    """X_T = u_k·U_rT²/S_rT with the rated voltage of the transformer's MV winding, without it the nominal voltage
    of the network."""
    run, _ = demo_run
    with i18n.language("en"):
        other = WithoutFault(work, replace(run.settings, u_rt=21e3, recordings=None, demo=False))
        other.network_data()
    assert other.z_t[5].imag == pytest.approx(5 * 0.18 * 21e3 ** 2 / 40e6)


def test_the_damping_of_the_zero_sequence_as_a_parallel_conductance(demo_run):
    """As a parallel conductance the damping hardly acts at the orders: a little more current than in series."""
    run, _ = demo_run
    other = _with(run, z0_damping="parallel")
    with i18n.language("en"):
        assert other.estimate().ok
    computed = ~run.comparison["given"]                # not the fundamental you give
    series, parallel = run.comparison[computed].V3_A, other.comparison[computed].V3_A
    assert (parallel > series).all() and (parallel < 1.1 * series).all()


def test_the_demo_in_the_german_layout(tmp_path):
    settings = WithoutFaultSettings.demo_values("de")
    assert settings.network == "Demo-UW"
    assert settings.recordings == "01_Messkampagnen/2026-03-10_Demo/1_Rohdaten/UW/TRU_*.cfg"


def test_an_unknown_step_is_an_error(work):
    with pytest.raises(ValueError, match="step"):
        WithoutFault(work, WithoutFaultSettings()).step("v2")


def test_the_examples_of_the_docstrings():
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module("groundfault.api.without_fault"),
                                 optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
