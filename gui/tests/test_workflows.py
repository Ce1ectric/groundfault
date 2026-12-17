# gui/tests/test_workflows.py
"""
The workflows as tabs, driven by NiceGUI's simulated ``User`` (no browser):
the settings form with the demo values, the chosen steps as one job, and the
results of every step.

Every table the GUI shows is compared with a run of the service layer with
the same settings, in the language of the page: the rows of each grid are the
rows of the step's frame (``widgets.rows``). Each test works in a folder of
its own, because the workflows write into the work folder.
"""

import asyncio
import base64

import pytest
from nicegui.testing import User

from groundfault import i18n
from groundfault.api import (CAMPAIGN_STEPS, EVOLVING_FAULT_STEPS, MEASUREMENT_STEPS, NETWORK_MODEL_STEPS,
                             WITHOUT_FAULT_STEPS, Campaign, CampaignSettings, EvolvingFault, EvolvingFaultSettings,
                             Measurement, MeasurementSettings, NetworkModelSettings, NetworkModelWorkflow,
                             WithoutFault, WithoutFaultSettings, Workspace)
from groundfault_gui.app import AppOptions, build_app
from groundfault_gui.widgets import rows
from groundfault_gui.workflows import FLOWS

pytestmark = pytest.mark.anyio

#: A job ends within this many retries of 0.1 s (60 s on a loaded machine).
JOB_RETRIES = 600


@pytest.fixture
def folder(tmp_path):
    """A work folder with the demo campaign of its own (English layout)."""
    return Workspace.demo(tmp_path, layout="en").folder


def _element(user: User, marker: str):
    elements = user.find(marker=marker).elements
    assert len(elements) == 1, (marker, len(elements))
    return next(iter(elements))


async def _idle(page):
    """Wait until the jobs of the page have ended."""
    for _ in range(JOB_RETRIES):
        if not page.watched:
            return
        await asyncio.sleep(0.1)
    assert not page.watched


async def _open(user: User, folder, flow: str):
    """The app with the work folder open (its recordings read) and the tab of ``flow`` shown; the page and the view
    of the flow."""
    pages = build_app(AppOptions(folder=str(folder)))
    await user.open("/")
    await user.should_see(marker=f"tab-{flow}")
    page = pages[-1]
    await _idle(page)
    user.find(marker=f"tab-{flow}").click()
    return page, page.views[flow]


async def _run(user: User, page, flow: str, last: str):
    """Run the chosen steps, wait until the job has ended, see the result of step ``last`` and open every step (its
    tables and figures are drawn when it is opened)."""
    user.find(marker=f"{flow}-run").click()
    await _idle(page)
    await user.should_see(marker=f"{flow}-step-{last}")
    for key in page.views[flow].steps:
        _element(user, f"{flow}-step-{key}").set_value(True)


def _service(workflow, settings_cls, folder, steps):
    """The steps of the service layer with the demo values, in the language of the page."""
    work = Workspace(folder)
    with i18n.language("de"):
        return {s.key: s for s in workflow(work, settings_cls.demo_values(work.layout)).run(steps)}


def _same_tables(user: User, flow: str, view, expected):
    """Every table of every step: shown as the service layer computed it."""
    assert list(view.steps) == list(expected)
    compared = 0
    for key, step in expected.items():
        assert [t.name for t in view.steps[key].tables] == [t.name for t in step.tables], key
        for table in step.tables:
            grid = _element(user, f"{flow}-{key}-table-{table.name}")
            assert grid.options["rowData"] == rows(table.frame, "de"), (key, table.name)
            compared += 1
    assert compared > 0


async def test_every_workflow_has_a_tab_with_its_settings_and_steps(user: User, demo_folder):
    page, _ = await _open(user, demo_folder, "measurement")
    assert [f.key for f in FLOWS] == ["measurement", "campaign", "without_fault", "network_model", "evolving"]
    for flow in FLOWS:
        await user.should_see(marker=f"tab-{flow.key}")
        for key in flow.steps:
            box = _element(user, f"{flow.key}-run-{key}")
            assert box.value is (key in flow.default_steps), (flow.key, key)
        assert page.views[flow.key].form is not None
    # the demo campaign is open: the forms start with the demo values of the notebooks
    assert _element(user, "measurement-form-file").value == "raw/SUB/SUB_0_10_000kHz.cfg"
    assert _element(user, "measurement-form-steady_state").value == "(2.6, 4.4)"
    assert _element(user, "without_fault-form-u_n").value == "20000"
    assert _element(user, "measurement-form-settings-T_win").value == "0,2"      # decimal comma on a German page
    await user.should_see(marker="measurement-form-more")


async def test_a_measurement_is_shown_as_the_service_layer_computed_it(user: User, folder):
    page, view = await _open(user, folder, "measurement")
    await _run(user, page, "measurement", "transformer_node")
    expected = _service(Measurement, MeasurementSettings, folder, MEASUREMENT_STEPS[:10])
    _same_tables(user, "measurement", view, expected)
    assert _element(user, "measurement-rms_trend-figure-rms_values").figure is not None    # a Plotly figure
    # the proposal of the scan for the steady state goes into its input
    user.find(marker="measurement-form-steady_state").clear().type("(1, 2)")
    user.find(marker="measurement-suggestion").click()
    shown = _element(user, "measurement-form-steady_state").value
    assert shown == repr(tuple(expected["rms_trend"].data["suggestion"]))


async def test_a_campaign_is_shown_as_the_service_layer_computed_it(user: User, folder):
    page, view = await _open(user, folder, "campaign")
    await _run(user, page, "campaign", "stations")
    _same_tables(user, "campaign", view, _service(Campaign, CampaignSettings, folder, CAMPAIGN_STEPS[:7]))


async def test_the_forecast_without_a_fault_is_shown_as_the_service_layer_computed_it(user: User, folder):
    page, view = await _open(user, folder, "without_fault")
    await _run(user, page, "without_fault", "estimate")
    expected = _service(WithoutFault, WithoutFaultSettings, folder, WITHOUT_FAULT_STEPS[:4])
    _same_tables(user, "without_fault", view, expected)


async def test_the_network_model_is_shown_as_the_service_layer_computed_it(user: User, folder):
    page, view = await _open(user, folder, "network_model")
    await _run(user, page, "network_model", "forecast")
    expected = _service(NetworkModelWorkflow, NetworkModelSettings, folder, NETWORK_MODEL_STEPS[:6])
    _same_tables(user, "network_model", view, expected)


async def test_an_evolving_fault_is_shown_with_its_svg_figures(user: User, folder):
    page, view = await _open(user, folder, "evolving")
    await _run(user, page, "evolving", "evaluate")
    expected = _service(EvolvingFault, EvolvingFaultSettings, folder, EVOLVING_FAULT_STEPS[:7])
    _same_tables(user, "evolving", view, expected)
    image = _element(user, "evolving-stages-figure-stages")
    prefix = "data:image/svg+xml;base64,"
    assert image.source.startswith(prefix)
    assert base64.b64decode(image.source[len(prefix):]).decode("utf-8") == view.steps["stages"].figure("stages")


async def test_a_text_that_is_no_number_is_shown_at_its_input_and_nothing_runs(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    user.find(marker="measurement-form-z_fault").clear().type("abc")
    user.find(marker="measurement-run").click()
    await user.should_see("Einstellungen prüfen")
    assert _element(user, "measurement-form-z_fault").error == "Zahl erwartet"
    assert view.steps == {} and page.watched == {}


async def test_only_the_ticked_steps_run_and_a_later_step_runs_on_what_they_found(user: User, folder):
    page, view = await _open(user, folder, "measurement")
    for key in MEASUREMENT_STEPS[2:10]:                       # keep "open" and "rms_trend"
        user.find(marker=f"measurement-run-{key}").click()
    await _run(user, page, "measurement", "rms_trend")
    assert list(view.steps) == ["open", "rms_trend"]
    workflow = view.workflow
    for key in ("open", "rms_trend"):
        user.find(marker=f"measurement-run-{key}").click()
    user.find(marker="measurement-run-evaluate").click()
    await _run(user, page, "measurement", "evaluate")
    assert view.workflow is workflow and view.steps["evaluate"].ok        # the recording opened by the first run
    assert list(view.steps) == ["open", "rms_trend", "evaluate"]
    # other settings: a new workflow, the results of the old one are gone
    user.find(marker="measurement-form-measurement").type("Versuch_1")
    await _run(user, page, "measurement", "evaluate")
    assert view.workflow is not workflow and list(view.steps) == ["evaluate"]
    assert view.steps["evaluate"].skipped                                  # nothing was opened


async def test_a_step_is_drawn_when_it_is_opened_and_stays_open_for_the_next_run(user: User, folder, monkeypatch,
                                                                                  caplog):
    page, view = await _open(user, folder, "measurement")
    for key in MEASUREMENT_STEPS[3:10]:                       # "open", "rms_trend" and "pq"
        user.find(marker=f"measurement-run-{key}").click()
    user.find(marker="measurement-run").click()
    await _idle(page)
    await user.should_see(marker="measurement-step-pq")
    assert view.opened == {"pq"}                             # a first run: its last step that had work to do
    await user.should_not_see(marker="measurement-open-table-roles")
    _element(user, "measurement-step-open").set_value(True)
    await user.should_see(marker="measurement-open-table-roles")
    _element(user, "measurement-step-pq").set_value(False)
    assert view.opened == {"open"}
    user.find(marker="measurement-run").click()
    await _idle(page)
    assert view.opened == {"open"}                           # what is open stays open, and is drawn again
    await user.should_see(marker="measurement-open-table-roles")
    await user.should_not_see(marker="measurement-rms_trend-figure-rms_values")

    def broken(key):
        raise RuntimeError("Testfehler")

    monkeypatch.setattr(view.workflow, "step", broken)
    _element(user, "measurement-step-open").set_value(False)
    user.find(marker="measurement-run").click()
    await _idle(page)
    assert view.opened == {"open"}                           # a step that broke off is shown open
    await user.should_see("Testfehler")
    assert [r.exc_info[1].args for r in caplog.records if r.levelname == "ERROR"] == [("Testfehler",)]
    caplog.clear()                                           # the log of the broken step was expected


async def test_the_files_a_step_writes_are_listed(user: User, folder):
    page, view = await _open(user, folder, "evolving")
    user.find(marker="evolving-run-export").click()
    await _run(user, page, "evolving", "export")
    listing = _element(user, "evolving-export-files")
    assert view.steps["export"].files and listing is not None


async def test_a_run_can_be_cancelled(user: User, folder):
    page, view = await _open(user, folder, "evolving")
    user.find(marker="evolving-run").click()
    await user.should_see(marker="busy-cancel")
    user.find(marker="busy-cancel").click()
    await user.should_see("Abgebrochen", retries=JOB_RETRIES)
    assert view.steps == {}


async def test_the_demo_values_button_fills_the_form_again(user: User, demo_folder):
    await _open(user, demo_folder, "measurement")
    user.find(marker="measurement-form-steady_state").clear().type("(1, 2)")
    user.find(marker="measurement-demo").click()
    assert _element(user, "measurement-form-steady_state").value == "(2.6, 4.4)"


async def test_what_was_typed_stays_when_the_language_changes(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    user.find(marker="measurement-form-measurement").type("Versuch_1")
    page._set_language("en")
    await user.should_see("Evaluate a measurement")
    assert _element(user, "measurement-form-measurement").value == "Versuch_1"
    assert _element(user, "measurement-form-settings-T_win").value == "0.2"    # a number in the new language
    user.find(marker="measurement-form-z_fault").clear().type("x")
    page._set_language("de")
    await user.should_see("Messung auswerten")
    assert _element(user, "measurement-form-z_fault").value == "x"            # no value: kept as typed
