# -*- coding: utf-8 -*-
"""The workflow "evaluate a campaign" of the service layer: the steps of the notebook in its order, with the
numbers of the library, and a hint instead of an error where a part does not apply."""
import doctest
import importlib
import os

import pandas as pd
import pytest

from groundfault import document, equivalent_source, i18n, pq
from groundfault.api import (CAMPAIGN_STEPS, Campaign, CampaignSettings, Workspace, demo_measurements,
                             measurements_from_results)

PQ_FILE = "raw/PQ/SUB_PQ_export.csv"
REPORT = dict(network="20 kV network of the demo substation", authors=["Demo author"], expansion=True,
              places={"SUB": "Demo substation", "Station_Elm_Road": "Station Elm Road"})


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return Workspace.demo(tmp_path_factory.mktemp("work"), layout="en")


@pytest.fixture(scope="module")
def evaluated(work):
    settings = CampaignSettings(demo=True, measurements=demo_measurements("en"), z_e=2.5, pq_files=(PQ_FILE,),
                                report=REPORT)
    with i18n.language("en"):
        c = Campaign(work, settings)
        steps = {s.key: s for s in c.run(CAMPAIGN_STEPS)}
    return c, steps


def test_the_steps_run_in_the_order_of_the_notebook(evaluated):
    c, steps = evaluated
    assert list(steps) == list(CAMPAIGN_STEPS)
    for key in CAMPAIGN_STEPS:
        if key == "report" and not document.docx_available():
            assert steps[key].skipped.startswith("No report – python-docx is missing")
            continue
        assert steps[key].ok, (key, steps[key].skipped, [m.text for m in steps[key].messages])
    assert list(c.results) == [m["name"] for m in demo_measurements("en")]
    assert steps["load"].has("overview") and steps["load"].has("consistency")
    assert steps["equivalent_source"].has("fitted_source") and steps["equivalent_source"].has("compare_sources")
    assert steps["checks"].has("loo") and steps["checks"].has("jackknife")
    assert steps["checks"].texts[0].text.startswith("Monte Carlo")


def test_the_numbers_are_those_of_the_library(evaluated):
    """The steps call the library as the notebook does: the same series, sources, PQ scaling and residual current
    at Z_E."""
    c, steps = evaluated
    entries = [dict(file=str(c.result_file(m["measurement"])), Z=m["Z"], name=m["name"])
               for m in demo_measurements("en") if m["Z"] is not None]
    series = equivalent_source.fit_equivalent_source(equivalent_source.load_series(entries), orders="auto",
                                                     normalization="complex", reference="mean",
                                                     method="equation_error", voltage="sequence")
    measured = equivalent_source.measured_source(series, impedance="median", form="complex")
    q = pq.assess(pq.read([c.campaign_folder / PQ_FILE]), quantile=0.95, factor=1.0)
    scaling = dict(safety_factor=q.factor, u95=q.u95(), u95_reference="seq" if q.reference == "LE" else "LL")
    thd = float(pd.concat([c.results[e["name"]].tables["voltage_metrics"] for e in entries])
                .query("interval != 'fault'")[["UTHD12_pct", "UTHD23_pct", "UTHD31_pct"]].max(axis=1).mean())
    scaling.update(thd95_percent=q.thd95(), thd_measured_percent=thd)
    with i18n.language("en"):
        r = equivalent_source.ires_at_impedance(measured, 2.5, IG="max", uncertainty_I=0.0, uncertainty_U=0.0,
                                                **scaling)
        pd.testing.assert_frame_equal(steps["equivalent_source"].table("fitted_source"), series.source_table())
    pd.testing.assert_frame_equal(steps["residual_current"].table("ires_at_ze"), r["table"])
    assert steps["residual_current"].data["ires_at_ze"]["IRES_scaled"] == pytest.approx(r["IRES_scaled"], rel=1e-12)


def test_the_pq_measurement_replaces_the_values_of_the_settings(evaluated):
    c, steps = evaluated
    assert c.pq.valid and c.u95 == c.pq.u95() and c.scaling["u95"] == c.pq.u95()
    assert [f.kind for f in steps["pq"].figures] == ["svg", "svg", "svg"]
    assert steps["pq_scaling"].has("pq_scaling")


def test_the_tests_in_the_distribution_of_the_pq_measurement_and_the_scaling_methods(evaluated):
    """The tests with an additional impedance are placed in the distribution of the PQ measurement (positive and
    negative sequence); at Z_E the residual current with each scaling method, per order with its rule."""
    c, steps = evaluated
    tests = c.pq_comparison
    assert set(tests["test"]) == {m["name"] for m in c.settings.measurements if m["Z"] is not None}
    assert tests["order"].map(lambda m: m % 3 != 0).all() and tests["window"].str.contains("±").all()
    table = c.pq_scaling_table.set_index("method")["IRES_A"]
    assert len(table) == 4
    none, per_order, series = table.iloc[0], table.iloc[1], table.iloc[2]
    assert per_order > none and series <= per_order * (1 + 1e-6)          # equal for orders that rise together
    assert steps["residual_current"].data["ires_at_ze"]["IRES_scaled"] == pytest.approx(per_order)
    per = steps["residual_current"].table("ires_at_ze").set_index("order")
    assert per.loc[3, "rule"] == "as measured" and per.loc[5, "rule"] == "own voltage"
    assert set(per["part"]) == {"model", "remainder"} and (per.loc[per["category"] == "even", "factor"] == 1.0).all()


def test_an_invalid_pq_measurement_scales_nothing(work, evaluated):
    """A PQ measurement shorter than every duration of ``pq_factors`` is not valid: the values of the settings
    stay (here none) and nothing is scaled."""
    settings = CampaignSettings(measurements=demo_measurements("en"), z_e=2.5, pq_files=(PQ_FILE,),
                                pq_factors={1000.0: 1.0})
    with i18n.language("en"):
        c = Campaign(work, settings)
        steps = {s.key: s for s in c.run(("load", "equivalent_source", "pq", "residual_current", "pq_scaling"))}
    assert not c.pq.valid and c.u95 is None and c.scaling is None and c.pq_scaling_table is None
    assert any(m.level == "warning" and m.text.startswith("The PQ measurement is not valid")
               for m in steps["pq"].messages)
    assert steps["pq_scaling"].skipped.startswith("No PQ scaling at Z_E – the PQ measurement is not valid")


def test_the_station_with_the_earthing_measurement(evaluated):
    c, steps = evaluated
    step = steps["stations"]
    name = "Measurement 4 (Station)"
    assert list(c.stations) == [name]
    assert step.has("station_frequency_measurement_4_station")
    assert any(t.text.startswith("groundmeas: location") for t in step.texts)
    assert name in c.comparisons


def test_the_export_and_the_dry_run_of_groundmeas(evaluated, work):
    c, steps = evaluated
    assert steps["export"].files and all(os.path.isfile(f) for f in steps["export"].files)
    assert {"pq_quantiles", "pq_summary", "pq_tests", "pq_scaling"} <= {t.name for t in steps["export"].tables}
    names = {os.path.basename(f) for f in steps["export"].files}
    assert {"pq_series.png", "pq_duration.png", "pq_profile.png"} <= names
    plans = steps["groundmeas_export"].data["plans"]
    assert set(plans) == set(c.results) and not any(p["written"] for p in plans.values())


def test_the_report_names_its_file(evaluated):
    c, steps = evaluated
    if not document.docx_available():
        pytest.skip("python-docx missing")
    assert steps["report"].files[0].endswith(".docx") and os.path.isfile(steps["report"].files[0])
    assert len(steps["report"].data["report"]["placeholders"]) == 4     # three photos and the recommendation
    assert str(c.report_file) == steps["report"].files[0]               # the notebook keeps it as REPORT_FILE
    assert c.report_out is steps["report"].data["report"]               # ... and the rest as REPORT_OUT


def test_without_the_earthing_impedance_the_parts_at_z_e_are_skipped(work, evaluated):
    settings = CampaignSettings(measurements=demo_measurements("en"))
    with i18n.language("en"):
        c = Campaign(work, settings)
        steps = {s.key: s for s in c.run(("load", "equivalent_source", "checks", "residual_current", "pq_scaling"))}
    assert any("Z_E is not set" in m.text for m in steps["checks"].messages)
    assert any("Z_E is not set" in m.text for m in steps["residual_current"].messages)
    assert steps["pq_scaling"].skipped.startswith("No PQ measurement")
    assert not steps["checks"].has("jackknife")


def test_a_step_needs_the_results(work):
    with i18n.language("en"):
        c = Campaign(work, CampaignSettings(measurements=demo_measurements("en")))
        assert c.equivalent_source().skipped == "Load the results first (step “load”)."
        assert Campaign(work, CampaignSettings()).load().skipped == "No measurements given (measurements)."
        none = Campaign(work, CampaignSettings(measurements=[dict(name="M", measurement="not_evaluated", Z=0.0)]))
        assert none.load().messages[0].text.startswith("missing: ")
        assert none.export().skipped == "None of the measurements has a result yet – evaluate them first."


def test_unknown_keys_and_steps_are_errors(work):
    with pytest.raises(ValueError, match="typo"):
        Campaign(work, CampaignSettings(measurements=[dict(name="a", measurement="b", Z=1.0, typo=2)]))
    with pytest.raises(ValueError, match="step"):
        Campaign(work, CampaignSettings()).step("stations_step")


def test_the_measurements_from_the_result_files(work, evaluated):
    found = {m["name"]: m["Z"] for m in measurements_from_results(work, work.campaigns()[0])}
    assert found["SUB_0_10_000kHz"] == 0.0 and found["SUB_2_5_10_000kHz"] == 2.5
    assert found["Station_Elm_Road_10_000kHz"] is None


def test_the_demo_measurements_in_german():
    names = [m["name"] for m in demo_measurements("de")]
    assert names[0] == "Messung 1 (UW 2,5 Ω)" and names[-1] == "Messung 4 (Station)"


def test_the_examples_of_the_docstrings():
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module("groundfault.api.campaign"), optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
