# -*- coding: utf-8 -*-
"""The workflow "evaluate one measurement" of the service layer: the steps of the notebook in its order, with the
numbers of the library, and a hint instead of an error where a part does not apply."""
import doctest
import importlib
import json
from dataclasses import replace

import pandas as pd
import pytest

import groundfault as gf
from groundfault import corrections, demo, i18n, pq
from groundfault.api import MEASUREMENT_STEPS, Measurement, MeasurementSettings, Workspace

SUB = "raw/SUB/SUB_0_10_000kHz.cfg"
STATION = "raw/Station_Elm_Road/Station_Elm_Road_10_000kHz.cfg"
PQ_FILE = "raw/PQ/SUB_PQ_export.csv"
SETTINGS = gf.Settings(T_win=0.2, harmonics=(1, 3, 5, 7))


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return Workspace.demo(tmp_path_factory.mktemp("work"), layout="en")


def _intervals(work, file):
    """The recommended intervals of a demo recording (from its truth file)."""
    truth = work.campaign_folder(work.campaigns()[0]) / file.replace(".cfg", "_truth.json")
    b = json.loads(truth.read_text(encoding="utf-8"))["intervals"]
    return dict(steady_state=tuple(b["steady_state"]), pre_fault=tuple(b["pre_fault"]),
                post_fault=tuple(b["post_fault"]))


@pytest.fixture(scope="module")
def substation(work):
    settings = MeasurementSettings(file=SUB, pq_files=(PQ_FILE,), settings=SETTINGS, demo=True,
                                   **_intervals(work, SUB))
    with i18n.language("en"):
        m = Measurement(work, settings)
        steps = {s.key: s for s in m.run()}
    return m, steps


@pytest.fixture(scope="module")
def station(work):
    settings = MeasurementSettings(file=STATION, settings=SETTINGS, demo=True, z_fault=None,
                                   **_intervals(work, STATION))
    with i18n.language("en"):
        m = Measurement(work, settings)
        steps = {s.key: s for s in m.run(MEASUREMENT_STEPS)}
    return m, steps


def test_the_steps_run_in_the_order_of_the_notebook(substation):
    m, steps = substation
    assert list(steps) == list(MEASUREMENT_STEPS[:10])
    for key in ("open", "rms_trend", "pq", "evaluate", "voltages", "fault_current"):
        assert steps[key].ok, (key, steps[key].skipped, [x.text for x in steps[key].messages])
    assert steps["open"].has("roles") and steps["open"].has("diagnostics")
    assert steps["rms_trend"].has("rms_values")
    assert steps["evaluate"].has("assessment_quantities") and steps["evaluate"].has("harmonic_scaling")
    assert steps["fault_current"].has("statistics")


def test_the_scan_proposes_a_steady_state_inside_the_fault(substation):
    m, steps = substation
    a, b = steps["rms_trend"].data["suggestion"]
    s = m.settings
    assert s.pre_fault[1] < a < b < s.post_fault[0]                   # inside the fault
    assert max(a, s.steady_state[0]) < min(b, s.steady_state[1])     # where the demo recommends it


def test_the_numbers_are_those_of_the_library(substation):
    """The steps call the library as the notebook does: the same recording, corrections, roles, PQ scaling and
    evaluation give the same tables."""
    m, steps = substation
    rec = gf.open_recording(str(m.cfg))
    corr = corrections.load(m.campaign_folder)
    corr.apply(rec)
    roles = gf.detect_roles(rec.channel_names, rec.units, corr.role_overrides(rec), corr.main_channel(rec),
                            corr.distances(rec))
    assessment = pq.assess(pq.read([m.campaign_folder / PQ_FILE]), quantile=0.95, factor=1.0)
    settings = replace(m.settings.evaluation(), **assessment.settings())
    with i18n.language("en"):
        res = gf.evaluate(rec, m.settings.intervals(), settings, roles, name=m.name, z_fault_ohm=0.0,
                          metadata=dict(campaign=m.settings.campaign, site="SUB"))
    for name in ("assessment_quantities", "harmonic_scaling", "statistics"):
        frame = steps["evaluate"].table(name) if steps["evaluate"].has(name) else steps["fault_current"].table(name)
        pd.testing.assert_frame_equal(frame, res.table(name))


def test_a_step_needs_the_earlier_ones(work):
    m = Measurement(work, MeasurementSettings(file=SUB))
    with i18n.language("en"):
        assert m.evaluate().skipped.startswith("Open the recording first")
        assert m.station().skipped.startswith("Open the recording first")
        assert m.station_frequency().skipped.startswith("Open the recording first")
        m.open()
        assert m.evaluate().skipped.startswith("First enter the steady-state interval")
        assert m.voltages().skipped.startswith("Evaluate the recording first")


def test_a_missing_file_is_an_error_of_the_step(work):
    with i18n.language("en"):
        step = Measurement(work, MeasurementSettings(file="raw/SUB/none.cfg")).open()
    assert not step.ok and step.messages[0].level == "error" and "none.cfg" in step.messages[0].text


def test_without_a_pq_measurement_the_step_is_skipped(work):
    with i18n.language("en"):
        step = Measurement(work, MeasurementSettings(file=SUB)).assess_pq()
    assert step.skipped == "No PQ measurement given (pq_files)."


def test_the_station_per_frequency_and_the_earthing_measurement(station):
    m, steps = station
    assert steps["station"].ok and steps["station"].has("station_metrics")
    assert not steps["station"].has("station_frequency")              # the values per frequency: the next step
    per_frequency = steps["station_frequency"]
    assert per_frequency.ok and per_frequency.has("station_frequency")
    assert any(f.name == "station_frequency" for f in per_frequency.figures)
    assert any("not set" in x.text for x in per_frequency.messages)              # no limits: no extrapolation
    earthing = steps["earthing"]
    assert earthing.ok and earthing.has("measurements")
    assert m.has_comparison == earthing.has("earthing_comparison")


def test_without_a_database_in_the_work_folder_the_one_configured_for_groundmeas(station, work, tmp_path,
                                                                                  monkeypatch):
    m, steps = station
    monkeypatch.setattr(Workspace, "groundmeas_database", lambda self, path=None: None)
    monkeypatch.delenv("GROUNDMEAS_DB", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))                     # no ~/.config/groundmeas/config.json
    with i18n.language("en"):
        assert m.earthing().skipped.startswith("groundmeas database not available")
        monkeypatch.setenv("GROUNDMEAS_DB", str(work.folder / "demo_groundmeas.db"))
        again = m.earthing()
    assert again.ok and again.has("measurements") and again.has("earthing_ratio")
    pd.testing.assert_frame_equal(again.table("earthing_ratio"), steps["earthing"].table("earthing_ratio"))


def test_the_transformer_node_with_the_figures_of_the_report_as_svg(work, substation):
    m, steps = substation
    assert steps["transformer_node"].skipped.startswith("No transformer currents measured")
    file = "raw/TR/TR_10_000kHz.cfg"
    path = work.campaign_folder(work.campaigns()[0]) / file
    path.parent.mkdir(parents=True, exist_ok=True)
    truth = demo.make_transformer_recording(str(path))
    b = truth["intervals"]
    settings = MeasurementSettings(file=file, settings=SETTINGS, steady_state=tuple(b["steady_state"]),
                                   pre_fault=tuple(b["pre_fault"]), post_fault=tuple(b["post_fault"]))
    with i18n.language("en"):
        m = Measurement(work, settings)
        node = m.run(("open", "evaluate", "transformer_node"))[-1]
    assert node.ok and node.has("transformer_power") and node.has("transformer_impedance")
    assert node.texts[0].text.startswith("Transformer node: ")
    assert [f.kind for f in node.figures] == ["svg", "svg"]


def test_the_signal_explorer_and_an_excerpt(substation):
    m, steps = substation
    with i18n.language("en"):
        explorer = m.explorer()
    assert explorer.ok and explorer.has("overview") and explorer.data["times"]
    t0, t1 = m.settings.steady_state[0], m.settings.steady_state[0] + 0.1
    with i18n.language("en"):
        excerpt = m.excerpt(t0, t1)
    assert excerpt.title == "Excerpt %.3f s to %.3f s" % (t0, t1)
    assert excerpt.has("excerpt") and len(excerpt.table("excerpt"))


def test_the_checks_with_the_resonance_curve(work):
    settings = MeasurementSettings(file=SUB, settings=SETTINGS, v_curve=True, **_intervals(work, SUB))
    with i18n.language("en"):
        m = Measurement(work, settings)
        m.open(), m.evaluate()
        step = m.checks()
    assert step.ok and step.has("fundamental_trend")
    assert step.texts[0].text.startswith("Resonance curve: smallest fundamental current")
    assert [f.kind for f in step.figures if f.name == "v_curve"] == ["svg"]


def test_the_export_writes_the_files_and_leaves_the_register_of_the_demo(station, work):
    m, steps = station
    step = steps["export"]
    assert step.ok and step.files
    assert all((work.folder / f).is_file() if not f.startswith("/") else __import__("os").path.isfile(f)
               for f in step.files)
    assert any(f.endswith(".json") for f in step.files)
    assert any("left unchanged (demo)" in x.text for x in step.messages)


def test_the_groundmeas_entry_is_a_dry_run_by_default(station, work):
    m, steps = station
    step = steps["groundmeas_export"]
    if step.skipped:
        pytest.fail(step.skipped)
    assert step.has("plan_items") and not step.data["plan"]["written"]


def test_unknown_steps_and_options_are_errors(work):
    with pytest.raises(ValueError, match="step"):
        Measurement(work, MeasurementSettings(file=SUB)).step("station_spectrum")
    with pytest.raises(ValueError, match="groundmeas_export"):                   # when the settings are made
        MeasurementSettings(file=SUB, groundmeas_export="yes")


def test_texts_follow_the_language_of_the_call(work):
    m = Measurement(work, MeasurementSettings(file=SUB))
    with i18n.language("de"):
        step = m.open()
    assert step.title == "Datei öffnen, Kanalrollen, Rohdaten-Diagnose"
    assert "Messart" in step.texts[0].text


def test_the_examples_of_the_docstrings():
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module("groundfault.api.measurement"), optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
