# -*- coding: utf-8 -*-
"""The workflow "network model and forecast" (V4 to V7) of the service layer: calibration, checks, recorded earth
faults, the factor s_Z from the tolerance limit of the comparisons and the forecast – with the numbers of the
library."""
import doctest
import importlib
import os
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from groundfault import Intervals, demo, evaluate, open_recording
from groundfault import forecast as fc
from groundfault import i18n
from groundfault.api import NETWORK_MODEL_STEPS, NetworkModelSettings, NetworkModelWorkflow, Workspace
from groundfault.formulas import harmonic_category


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return Workspace.demo(tmp_path_factory.mktemp("work"), layout="en")


@pytest.fixture(scope="module")
def demo_run(work):
    settings = NetworkModelSettings.demo_values(work.layout, tolerance_coverage=0.9, tolerance_confidence=0.9,
                                                factor="tolerance", limits=(60.0,))
    with i18n.language("en"):
        run = NetworkModelWorkflow(work, settings)
        steps = {s.key: s for s in run.run()}
    return run, steps


def test_the_steps_run_in_the_order_of_the_notebook(demo_run):
    run, steps = demo_run
    assert list(steps) == list(NETWORK_MODEL_STEPS)
    for key, step in steps.items():
        if key == "checks":
            assert step.skipped == "No further measurements (checks)."
            continue
        assert step.ok, (key, step.skipped, [m.text for m in step.messages])
    assert len(run.model.tests) == 3 and len(run.model.faults) == 1
    assert steps["cross_checks"].has("cross_check_summary") and steps["faults"].has("fault_checks")


def test_the_forecast_is_that_of_the_library(demo_run, work):
    run, steps = demo_run
    s = run.settings
    model = fc.NetworkModel(s.network)
    fc.add_entries(model, str(work.folder), fc.campaign_tests(str(work.folder), s.campaigns[0]), "test")
    fc.add_entries(model, str(work.folder), s.faults, "fault")
    factor = run.tolerance.factor
    with i18n.language("en"):
        busbar = model.forecast(s.voltages, Z_F=0.0, factor=factor).table()
        line = model.forecast(s.voltages, Z_F=0.0, factor=factor, line=s.line).table()
    table = steps["forecast"].data["table"]
    for place, expected in (("busbar", busbar), (s.line["name"], line)):
        got = table[table["location"] == place].reset_index(drop=True)
        pd.testing.assert_frame_equal(got[list(expected.columns)], expected)
        assert got.drop(columns=["location", *expected.columns]).isna().all().all()   # columns of the other place


def test_the_factor_from_the_tolerance_limit_of_the_comparisons(demo_run):
    run, steps = demo_run
    comparisons = steps["tolerance"].table("comparisons")
    assert (comparisons["order"].astype(str) == "I_H").all() and "Demo substation" in set(comparisons["network"])
    t = fc.tolerance_factor(comparisons, coverage=0.9, confidence=0.9)
    assert run.tolerance.factor == pytest.approx(t.factor)
    assert steps["tolerance"].texts[0].text.startswith("s_Z = ")
    factors = steps["forecast"].data["table"]["factor"].dropna()
    assert len(factors) and factors.tolist() == pytest.approx([t.factor] * len(factors))


def test_the_limits_and_the_files(demo_run):
    run, steps = demo_run
    assert any(t.text.startswith("I_RES = ") and "60 A" in t.text for t in steps["forecast"].texts)
    assert steps["save"].files[0].endswith("demo_substation_network_model.json")
    assert all(os.path.isfile(f) for f in steps["save"].files)
    loaded = fc.NetworkModel.load(steps["save"].files[0])
    assert len(loaded.tests) == 3


def test_without_coverage_and_confidence_no_factor(work, demo_run):
    run, _ = demo_run
    settings = replace(run.settings, tolerance_coverage=None, factor="tolerance", demo=False)
    with i18n.language("en"):
        other = NetworkModelWorkflow(work, settings)
        steps = {s.key: s for s in other.run(("calibration", "tolerance", "forecast"))}
    assert steps["tolerance"].skipped.startswith("No factor s_Z – coverage and confidence are not set")
    assert not steps["forecast"].ok and "tolerance" in steps["forecast"].messages[0].text


def test_the_magnitude_form_and_the_voltage_at_the_fault_location(work, demo_run):
    run, _ = demo_run
    settings = replace(run.settings, factor=1.0, form="magnitude", voltage_at="fault", demo=False,
                       transfer_impedance={3: 0.5, 5: 0.6, 7: 0.7, 11: 0.9, 13: 1.0})
    with i18n.language("en"):
        other = NetworkModelWorkflow(work, settings)
        steps = {s.key: s for s in other.run(("calibration", "forecast"))}
    table = steps["forecast"].data["table"]
    assert steps["forecast"].ok and "U_E_V" in table.columns
    hints = " ".join(m.text for m in steps["forecast"].messages)
    assert "voltage_at" not in hints                     # with the voltage at the fault location no such hint


def _with(run, **changes):
    """A workflow with other settings and the model of ``run`` (for the steps after the calibration)."""
    other = NetworkModelWorkflow(run.workspace, replace(run.settings, demo=False, **changes))
    other.model = run.model
    return other


def test_a_transformer_recording_of_the_same_test_gives_its_upstream_impedance(work, demo_run, tmp_path):
    """A transformer recording of a test by a second recorder (key ``transformer``) adds its upstream impedance;
    one that is not there is named in a hint, and the test enters without it."""
    run, _ = demo_run
    cfg = str(tmp_path / "TR_0_10_000kHz.cfg")
    b = demo.make_transformer_recording(cfg)["intervals"]
    result = evaluate(open_recording(cfg), Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]),
                                                     tuple(b["post_fault"])))
    result.save_json(work.layout.result_path(work.campaign_folder(run.tests[0]["campaign"]), "TR_0_10_000kHz"))
    tests = [dict(t) for t in run.tests]
    tests[0]["transformer"], tests[1]["transformer"] = "TR_0_10_000kHz", "missing"
    with i18n.language("en"):
        other = NetworkModelWorkflow(work, replace(run.settings, tests=tests, demo=False))
        step = other.calibration()
    first, second = other.model.tests[:2]
    assert step.ok and any(e.Z_up is not None for e in first.orders.values())
    assert all(e.Z_up is None for e in second.orders.values())
    assert any(m.text.startswith(second.name) and "missing" in m.text for m in step.messages)


def test_a_check_with_the_fault_current_of_another_recording_and_its_line(demo_run):
    """A check takes the busbar voltages of one recording and the fault current of another; with its line the
    impedance of the line is measured from the busbar voltages – near zero for a test at the busbar."""
    run, _ = demo_run
    test = run.tests[2]
    other = _with(run, checks=[dict(campaign=test["campaign"], measurement=test["measurement"], Z=5.0,
                                    current=test["measurement"], line=run.settings.line)])
    with i18n.language("en"):
        step = other.checks()
    v = other.verify_table
    assert step.ok and set(v["mode"]) == {"verify"} and (v[v.order != "I_H"].deviation_A < 0).any()
    lt = other.line_table
    assert len(lt) and (lt["Z_measured_Ohm"] < 0.01 * lt["Z_line_Ohm"]).all()
    assert set(other.line_measured) == {lt["target"].iloc[0]}


def test_the_voltages_as_a_time_series_in_a_csv_file(demo_run, tmp_path):
    """A CSV file of the voltages per order gives a forecast per time step and its quantile."""
    run, _ = demo_run
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"U_H%d" % m: rng.uniform(0.5, 1.0, 300) * u for m, u in
                       ((3, 30.0), (5, 250.0), (7, 130.0), (11, 40.0), (13, 30.0))},
                      index=pd.date_range("2026-02-01", periods=300, freq="10min"))
    df.to_csv(tmp_path / "pq.csv", sep=";", decimal=",")
    other = _with(run, voltages=str(tmp_path / "pq.csv"), factor=1.0)
    with i18n.language("en"):
        step = other.forecast()
    f = other.forecasts["busbar"]
    assert step.ok and len(f.currents) == 300
    t = other.forecast_table
    table = t[t["location"] == "busbar"].set_index("order")
    assert table.loc["I_RES", "I_forecast_A"] == pytest.approx(float(f.IRES.quantile(0.95)))


@pytest.fixture(scope="module")
def pq_export(work):
    return str(work.campaign_folder("2026-01-15_Demo") / "raw" / "PQ" / "SUB_PQ_export.csv")


def test_the_voltages_from_the_pq_export(demo_run, pq_export):
    """The PQ export gives the quantile per order × factor in the positive and negative sequence; the zero sequence
    and the even orders keep the voltages before the fault of the tests (not scaled)."""
    run, _ = demo_run
    other = _with(run, pq_files=(pq_export,), pq_safety_factor=1.25, voltages=None, factor=1.0)
    with i18n.language("en"):
        step = other.forecast()
    q, f = other.pq, other.forecasts["busbar"]
    assert step.ok and q.valid and q.factor == 1.25 and len(f.currents) == 1
    used = f.voltages.iloc[0]
    for m, u in q.voltages().items():
        if m in used.index and harmonic_category(m) == "pos_neg":
            assert used[m] == pytest.approx(u)
    kept = run.model.test_voltages()
    assert used[3] == pytest.approx(kept[3]) and kept[3] != pytest.approx(q.voltages()[3])
    assert any(t.text.startswith("Zero sequence and even orders – pre-fault voltage of the tests") and
               ("3: %.1f V" % kept[3]) in t.text for t in step.texts)


def test_every_10_min_value_of_the_pq_export(demo_run, pq_export):
    """With ``pq_series`` every 10-min value is forecast: the quantile of I_RES(t) is not above I_RES of the
    quantiles."""
    run, _ = demo_run
    common = dict(pq_files=(pq_export,), voltages=None, factor=1.0)
    one, many = _with(run, **common), _with(run, pq_series=True, **common)
    with i18n.language("en"):
        one.forecast()
        step = many.forecast()
    assert step.ok and len(many.forecasts["busbar"].currents) == len(many.pq.data.harmonics)
    i = [w.forecast_table.set_index(["location", "order"]).loc[("busbar", "I_RES"), "I_forecast_A"]
         for w in (one, many)]
    assert i[1] <= i[0] * (1 + 1e-6)


def test_a_pq_measurement_shorter_than_every_duration_gives_no_voltages(demo_run, pq_export):
    run, _ = demo_run
    other = _with(run, pq_files=(pq_export,), pq_factors={1000.0: 1.0}, voltages=None, factor=1.0)
    with i18n.language("en"):
        step = other.forecast()
    assert not other.pq.valid and step.skipped and other.forecast_table is None
    assert any(m.level == "warning" for m in step.messages)


def test_without_the_register_the_calibration_names_it(tmp_path):
    with i18n.language("en"):
        other = NetworkModelWorkflow(Workspace(tmp_path, layout="en"), NetworkModelSettings(campaigns=["c"]))
        step = other.calibration()
        assert not step.ok and step.messages[0].text.startswith("register not found")
        assert other.cross_checks_step().skipped == "The model is missing (step “calibration”)."


def test_options_are_checked(work):
    with pytest.raises(ValueError, match="voltage_at"):
        NetworkModelWorkflow(work, NetworkModelSettings(voltage_at="station"))
    with pytest.raises(ValueError, match="typo"):
        NetworkModelWorkflow(work, NetworkModelSettings(faults=[dict(campaign="c", measurement="m", typo=1)]))
    with pytest.raises(ValueError, match="step"):
        NetworkModelWorkflow(work, NetworkModelSettings()).step("calibrate")


def test_a_step_needs_the_model(work):
    with i18n.language("en"):
        assert NetworkModelWorkflow(work, NetworkModelSettings()).forecast().skipped == \
            "The model is missing (step “calibration”)."


def test_the_german_demo_values():
    s = NetworkModelSettings.demo_values("de")
    assert s.network == "Demo-UW" and s.faults[0]["measurement"] == "UW_Erdschluss_10_000kHz"
    assert s.line["name"] == "Demo-Abgang, Station 4"


def test_the_examples_of_the_docstrings():
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module("groundfault.api.network_model"),
                                 optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
