# -*- coding: utf-8 -*-
"""The workflow "evolving fault and saturated sensors" of the service layer on the synthetic double earth fault with a
known solution: stages, saturation scan, the single-phase stage as a measurement, sensor models, the reconstruction
with every method and the earth potential rise per ampere – with the numbers of the library."""
import doctest
import importlib
import json
import os
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from groundfault import demo, i18n, saturation, stages
from groundfault.api import EVOLVING_FAULT_STEPS, EvolvingFault, EvolvingFaultSettings, Workspace


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return Workspace.demo(tmp_path_factory.mktemp("work"), layout="en")


@pytest.fixture(scope="module")
def truth(work):
    """The demo recording written before the workflow opens it – with its true values."""
    s = EvolvingFaultSettings.demo_values(work.layout)
    path = work.campaign_folder(s.campaign) / s.file
    path.parent.mkdir(parents=True, exist_ok=True)
    return demo.make_evolving_fault_recording(str(path))


@pytest.fixture(scope="module")
def demo_run(work, truth):
    with i18n.language("en"):
        run = EvolvingFault(work, EvolvingFaultSettings.demo_values(work.layout, export_formats=("svg",)))
        steps = {s.key: s for s in run.run()}
    return run, steps


def test_the_steps_run_in_their_order(demo_run, truth):
    run, steps = demo_run
    assert list(steps) == list(EVOLVING_FAULT_STEPS)
    for key, step in steps.items():
        assert step.ok, (key, step.skipped, [m.text for m in step.messages])
    assert [(x.name, run.kinds[x.name]) for x in run.fault_stages] == [
        ("A", "single_phase"), ("B", "two_phase_earth"), ("C", "three_phase"), ("D", "three_phase")]
    for x, true in zip(run.fault_stages, truth["stages"]):
        assert (x.start, x.end) == pytest.approx((true["start"], true["end"]), abs=2e-4)
    assert run.rest == pytest.approx((0.0, truth["t_on"] - 0.005), abs=2e-4)
    assert run.zero == pytest.approx((truth["t_off"] + 0.003, truth["t_off"] + 0.013), abs=2e-4)
    assert run.fit_start == pytest.approx(truth["stages"][1]["start"], abs=2e-4)
    assert steps["stages"].figure("stages").lstrip().startswith("<?xml")                 # the report figure as SVG


def test_stages_and_scan_are_those_of_the_library(demo_run):
    run, steps = demo_run
    with i18n.language("en"):
        table = stages.scan_stages(run.t, {n: run.signals[n] for n in ("V1", "V2", "V3")},
                                   currents={"UE_100m": run.signals["UE_100m"]}, U_n=20e3)
        scan = saturation.scan(run.t, run.signals, {}, rest=run.rest, groups=[["IF1", "IF2"]],
                               cores=["IF1", "IF2"])
    pd.testing.assert_frame_equal(steps["stages"].table("stages"), table)
    pd.testing.assert_frame_equal(steps["saturation"].table("saturation"), scan)
    assert {"IF1", "IF2"} <= set(scan.loc[scan["kind"] == "plateau", "channel"])


def test_the_single_phase_stage_is_a_measurement(demo_run, truth):
    run, steps = demo_run
    res = steps["single_phase"].data["res"]
    e = res.settings
    assert (e.T_win, e.T_hop, e.dc, e.f1_source) == (pytest.approx(0.2), pytest.approx(0.02), "fit", "pre_fault")
    assert res.values["IG"] == pytest.approx(abs(truth["currents"]["A"]), rel=0.01)
    assert steps["single_phase"].has("assessment_quantities") and steps["single_phase"].has("station_frequency")
    assert not steps["single_phase"].has("saturation")                 # in the step "saturation"


def test_the_sensor_models_from_the_free_response(demo_run, truth):
    run, steps = demo_run
    table = steps["sensors"].table("sensors").set_index("channel")
    assert list(table["source"]) == ["free_response", "free_response"]
    for ch in ("IF1", "IF2"):
        def order(poles):
            return sorted(poles, key=lambda p: (p.real, p.imag))
        assert order(run.sensors[ch].poles) == pytest.approx(order(complex(*p) for p in truth["sensors"][ch]["poles"]),
                                                             rel=1e-2)
    assert run.sensors["IF1"].coupling is None and run.sensors["IF2"].coupling == pytest.approx(-1.8, rel=1e-2)


def test_the_reconstruction_is_that_of_the_library(demo_run, truth):
    run, steps = demo_run
    k = run.window
    t = run.t[k]
    recorded = {c: run.signals[c][k] for c in ("IF1", "IF2")}
    common = dict(rest=run.rest, zero=run.zero, start=run.fit_start)
    ref = saturation.reconstruct(t, recorded, run.sensors, {"UE_100m": run.signals["UE_100m"][k]}, **common)
    np.testing.assert_allclose(run.methods["reference:UE_100m"].current, ref.current, equal_nan=True)
    assert list(run.methods) == ["reference:UE_100m", "model"]
    evidence = steps["reconstruct"].table("evidence")
    for name in ("B", "C", "D"):
        rows = evidence[(evidence["stage"] == name) & (evidence["order"] == 1)].set_index("method")
        assert rows["magnitude"].tolist() == pytest.approx([abs(truth["currents"][name])] * 2, rel=1e-3)
        assert rows.loc["reference:UE_100m", "best"] and rows["reconstructed_pct"].max() < 100
    assert run.methods["model"].parameters["T_s"] == pytest.approx(2e-3, rel=0.02)     # L/R of the fault loop
    assert run._decay() == {n: (pytest.approx(2.0, rel=0.02),) for n in ("B", "C", "D")}


def test_the_ratio_is_the_transfer_of_the_earthing_system(demo_run, truth):
    run, steps = demo_run
    g = truth["transfer"]
    s = 2j * np.pi * 50.0
    z = (1 + s * g["T_s"]) / (g["g0"] + s * g["g1"])
    ratios = steps["evaluate"].table("ratios")
    assert set(ratios["method"]) == {"reference:UE_100m", "model"} and set(ratios["signal"]) == {"UE_100m", "UT_1m"}
    main = ratios[(ratios["method"] == "reference:UE_100m") & (ratios["signal"] == "UE_100m")].set_index("stage")
    assert main.loc["D", "ratio"] == pytest.approx(abs(z), rel=0.01)
    assert main.loc["D", "ratio_angle_deg"] == pytest.approx(np.degrees(np.angle(z)), abs=1.0)
    assert main["common_Ohm"].iloc[0] == pytest.approx(abs(z), rel=0.01)
    assert main.loc["A", "deviation_pct"] > 30                      # transit currents in the single-phase stage
    hints = [m.text for m in steps["evaluate"].messages]
    assert any(h.startswith("Stage A (single-phase) deviates") for h in hints)
    assert any("no independent check in the stages B, C, D" in h for h in hints)
    assert steps["evaluate"].table("phasors")["UE_100m"].notna().all()


def test_the_export(demo_run, work):
    run, steps = demo_run
    files = steps["export"].files
    assert all(os.path.isfile(f) for f in files)
    names = {os.path.basename(f) for f in files}
    stem = "Station_Mill_Lane_10_000kHz"
    assert {stem + "_result.json", stem + "_stages.json", stem + "_stage_ratios.csv", stem + "_stages.svg",
            stem + "_reconstructed_current.svg", stem + "_stage_ratio.svg"} <= names
    data = json.loads(next(open(f, encoding="utf-8").read() for f in files if f.endswith("_stages.json")))
    assert [x["name"] for x in data["stages"]["stages"]] == ["A", "B", "C", "D"]
    assert data["methods"]["model"]["parameters"]["T_s"] == pytest.approx(2e-3, rel=0.02)


def test_a_second_reference_and_kirchhoff(work, demo_run, truth):
    """A reference over another path (the voltage of the faulted phase at the busbar: R + jX of the line) and a
    current from Kirchhoff's current law – here the true current –, which then is the best evidence."""
    run, _ = demo_run
    settings = replace(run.settings, second_reference="U_L3_busbar", kirchhoff={"I_sum": 1.0}, demo=False)
    with i18n.language("en"):
        other = EvolvingFault(work, settings)
        other.open()
        other.signals.update(U_L3_busbar=truth["u_l3_busbar"], I_sum=truth["i_f"])
        steps = {s.key: s for s in other.run(("stages", "saturation", "sensors", "reconstruct", "evaluate"))}
    assert list(other.methods) == ["kirchhoff", "reference:UE_100m", "reference:U_L3_busbar", "model"]
    busbar = other.methods["reference:U_L3_busbar"]
    line = truth["line"]
    assert 1 / busbar.parameters["gains"]["U_L3_busbar"][0] == pytest.approx(line["R_Ohm"], rel=0.02)
    assert busbar.parameters["T_s"] == pytest.approx(line["X_Ohm"] / (2 * np.pi * 50) / line["R_Ohm"], rel=0.05)
    evidence = steps["reconstruct"].table("evidence")
    best = evidence[(evidence["order"] == 1) & evidence["best"]]
    assert set(best["method"]) == {"kirchhoff"}
    phasors = steps["evaluate"].table("phasors").set_index("stage")
    assert phasors.loc["C", "reference:U_L3_busbar"] == pytest.approx(abs(truth["currents"]["C"]), rel=2e-3)
    assert not any("no independent check" in m.text for m in steps["evaluate"].messages)   # the main method: KCL


def test_a_steady_earth_fault_needs_no_reconstruction(work):
    """The station recording of the demo campaign: one single-phase stage, no sensor saturated."""
    settings = EvolvingFaultSettings(file="raw/Station_Elm_Road/Station_Elm_Road_10_000kHz.cfg", u_n=20e3,
                                     export_formats=("svg",))
    with i18n.language("en"):
        run = EvolvingFault(work, settings)
        steps = {s.key: s for s in run.run(EVOLVING_FAULT_STEPS[:-1])}
    assert [run.kinds[x.name] for x in run.fault_stages] == ["single_phase"]
    assert steps["sensors"].skipped == steps["reconstruct"].skipped == \
        "No sensor of the fault current saturated – the stages use the recorded current."
    assert steps["evaluate"].ok and list(run.methods) == ["sensor:" + run.roles.main("i_res").short]
    assert steps["evaluate"].table("ratios")["deviation_pct"].abs().max() < 1e-9      # one stage: its own value


def test_own_stages_and_the_checks_of_the_options(work, demo_run):
    run, _ = demo_run
    own = [dict(name="X", start=1.25, end=1.293, kind="two_phase_earth"), dict(name="Y", start=1.293, end=1.349)]
    with i18n.language("en"):
        other = EvolvingFault(work, replace(run.settings, stages=own, demo=False))
        steps = {s.key: s for s in other.run(("open", "stages", "single_phase"))}
        assert [x.name for x in other.fault_stages] == ["X", "Y"] and other.kinds == {"X": "two_phase_earth", "Y": ""}
        assert steps["single_phase"].skipped == "No single-phase stage."
        with pytest.raises(ValueError, match="typo"):
            EvolvingFault(work, replace(run.settings, stages=[dict(name="X", start=1.0, end=1.1, typo=1)])).run(
                ("open", "stages"))
        with pytest.raises(ValueError, match="V9"):
            EvolvingFault(work, replace(run.settings, voltages=["V1", "V2", "V9"])).run(("open", "stages"))
        with pytest.raises(ValueError, match="decay_ms"):
            EvolvingFault(work, replace(run.settings, decay_ms="auto"))
        with pytest.raises(ValueError, match="nothing"):
            EvolvingFault(work, replace(run.settings, current="nothing")).run(("open", "stages", "evaluate"))
        with pytest.raises(ValueError, match="step"):
            EvolvingFault(work, run.settings).step("rebuild")


def test_a_step_needs_the_earlier_ones(work):
    with i18n.language("en"):
        run = EvolvingFault(work, EvolvingFaultSettings())
        assert run.stages().skipped == "The recording is not open (step “open”)."
        run.rec = object()
        assert run.sensors_step().skipped == "The stages are missing (step “stages”)."


def test_the_german_demo_values():
    s = EvolvingFaultSettings.demo_values("de")
    assert s.file == "1_Rohdaten/Station_Mill_Lane/Station_Mill_Lane_10_000kHz.cfg" and s.coupling == ("IF2",)


def test_the_examples_of_the_docstrings():
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module("groundfault.api.evolving"), optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
