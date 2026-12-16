# -*- coding: utf-8 -*-
"""The workflow "network model and forecast" (V4 to V7) of the service layer: calibration, checks, recorded earth
faults, the factor s_Z from the tolerance limit of the comparisons and the forecast – with the numbers of the
library."""
import doctest
import importlib
import os
from dataclasses import replace

import pandas as pd
import pytest

from groundfault import forecast as fc
from groundfault import i18n
from groundfault.api import NETWORK_MODEL_STEPS, NetworkModelSettings, NetworkModelWorkflow, Workspace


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
