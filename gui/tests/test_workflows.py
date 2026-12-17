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
import dataclasses

import pytest
from nicegui.testing import User

from groundfault import i18n
from groundfault.api import (CAMPAIGN_STEPS, EVOLVING_FAULT_STEPS, MEASUREMENT_STEPS, NETWORK_MODEL_STEPS,
                             WITHOUT_FAULT_STEPS, Campaign, CampaignSettings, EvolvingFault, EvolvingFaultSettings,
                             Measurement, MeasurementSettings, NetworkModelSettings, NetworkModelWorkflow,
                             WithoutFault, WithoutFaultSettings, Workspace)
from groundfault_gui.app import AppOptions, build_app
from groundfault_gui.fields import REPLACED
from groundfault_gui.widgets import rows
from groundfault_gui.workflows import FLOWS, known_of_recording, pq_files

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
    assert _element(user, "measurement-form-steady_state-from").value == "2,6"   # decimal comma on a German page
    assert _element(user, "measurement-form-steady_state-to").value == "4,4"
    assert _element(user, "without_fault-form-u_n").value == "20"                # 20 kV
    assert _element(user, "without_fault-form-s_rt").value == "40"               # 40 MVA
    assert _element(user, "without_fault-form-u_k").value == "18"                # 18 %
    assert _element(user, "measurement-form-settings-T_win").value == "0,2"
    # words for people who do not program: labels with symbol and unit, the fields in groups
    assert _element(user, "measurement-form-z_fault").props["label"] == "Zusatzimpedanz Z_F in Ω"
    assert _element(user, "without_fault-form-u_n").props["label"] == "Nennspannung U_n in kV"
    await user.should_see("Auswertebereiche")
    await user.should_see(marker="measurement-form-group-source")
    assert _element(user, "measurement-form-group-source").value is True         # open
    assert _element(user, "measurement-form-group-groundmeas").value is False    # opens on a click


async def test_a_measurement_is_shown_as_the_service_layer_computed_it(user: User, folder):
    page, view = await _open(user, folder, "measurement")
    await _run(user, page, "measurement", "transformer_node")
    expected = _service(Measurement, MeasurementSettings, folder, MEASUREMENT_STEPS[:10])
    _same_tables(user, "measurement", view, expected)
    assert _element(user, "measurement-rms_trend-figure-rms_values").figure is not None    # a Plotly figure
    # the proposal of the scan for the steady state goes into its input
    user.find(marker="measurement-form-steady_state-from").clear().type("1")
    user.find(marker="measurement-form-steady_state-to").clear().type("2")
    assert view.form.read().steady_state == (1.0, 2.0)
    user.find(marker="measurement-suggestion").click()
    assert view.form.read().steady_state == tuple(expected["rms_trend"].data["suggestion"])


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
    await user.should_see("Bitte diese Eingaben prüfen: Zusatzimpedanz Z_F in Ω")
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
    user.find(marker="measurement-form-steady_state-from").clear().type("1")
    user.find(marker="measurement-demo").click()
    assert _element(user, "measurement-form-steady_state-from").value == "2,6"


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


@pytest.mark.parametrize("language", ["de", "en"])
async def test_the_demo_values_pass_through_every_form_unchanged(user: User, demo_folder, language):
    """What a form shows in words, units and tables is read back as exactly the settings it was given."""
    page, _ = await _open(user, demo_folder, "measurement")
    if language == "en":
        page._set_language("en")
        await user.should_see("Evaluate a measurement")
    layout = Workspace(demo_folder).layout
    for flow in FLOWS:
        read, demo = page.views[flow.key].form.read(), flow.settings.demo_values(layout)
        assert read == demo, [(f.name, getattr(read, f.name), getattr(demo, f.name))
                              for f in dataclasses.fields(demo) if getattr(read, f.name) != getattr(demo, f.name)]
        for name in ("limits", "pq_files", "campaigns", "coupling", "export_formats", "z_f"):
            if hasattr(demo, name):
                assert type(getattr(read, name)) is type(getattr(demo, name)), (flow.key, name)
    assert page.views["without_fault"].form.read().u_le == 20e3 / 3 ** 0.5        # shown rounded, kept exact
    # a label stands once in a form: the limits and margins the workflow puts into the evaluation parameters
    # (MeasurementSettings.evaluation) have no second input there
    form = page.views["measurement"].form
    assert set(REPLACED["settings"]).isdisjoint(form.groups["settings"].editors)
    for view in page.views.values():
        labels = [view.form.label(n) for n in view.form.specs] + [
            group.label(n) for group in view.form.groups.values() for n in group.specs]
        assert len(labels) == len(set(labels)), sorted(x for x in labels if labels.count(x) > 1)


async def test_a_required_field_left_empty_is_named_and_nothing_runs(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    _element(user, "measurement-form-file").set_value(None)
    user.find(marker="measurement-run").click()
    await user.should_see("Bitte diese Eingaben prüfen: Aufzeichnung")
    assert _element(user, "measurement-form-file").error == "Bitte ausfüllen"
    assert view.steps == {} and page.watched == {}


async def test_a_recording_that_is_not_there_is_named_before_the_run(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    _element(user, "measurement-form-demo").set_value(False)
    view.form.put("file", "raw/SUB/missing.cfg")
    user.find(marker="measurement-run").click()
    await user.should_see("Bitte diese Eingaben prüfen: Aufzeichnung")
    assert _element(user, "measurement-form-file").error == "Die Datei wurde nicht gefunden"
    assert view.steps == {} and page.watched == {}


async def test_a_number_outside_its_range_is_refused_at_its_field(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    user.find(marker="measurement-form-z_fault").clear().type("-3")
    user.find(marker="measurement-form-pq_quantile").clear().type("120")
    user.find(marker="measurement-run").click()
    await user.should_see("Bitte diese Eingaben prüfen")
    assert _element(user, "measurement-form-z_fault").error == "Der Wert muss mindestens 0 Ω sein"
    assert _element(user, "measurement-form-pq_quantile").error == "Der Wert muss größer als 0 und höchstens 100 % sein"
    assert _element(user, "measurement-form-group-pq").value is True          # the group of the field is opened
    assert view.steps == {} and page.watched == {}


async def test_a_range_needs_both_values_in_their_order(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    user.find(marker="measurement-form-steady_state-from").clear().type("5")
    user.find(marker="measurement-form-steady_state-to").clear().type("3")
    user.find(marker="measurement-form-pre_fault-to").clear()
    user.find(marker="measurement-run").click()
    await user.should_see("Bitte diese Eingaben prüfen: Stationärer Bereich in s, Bereich vor dem Fehler in s")
    await user.should_see("„von“ muss kleiner sein als „bis“")
    await user.should_see("Bitte beide Werte angeben oder beide leer lassen")
    assert view.steps == {} and page.watched == {}
    user.find(marker="measurement-form-pre_fault-from").clear()               # both empty: not evaluated
    user.find(marker="measurement-form-steady_state-to").clear().type("5,5")
    assert view.form.read().pre_fault is None and view.form.read().steady_state == (5.0, 5.5)


async def test_values_per_order_are_rows_of_a_table(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "without_fault")
    assert view.form.read().voltages == {5: 250.0, 7: 130.0}
    user.find(marker="without_fault-form-voltages-add").click()
    await user.should_see(marker="without_fault-form-voltages-2-key")
    user.find(marker="without_fault-form-voltages-2-key").type("11")
    user.find(marker="without_fault-form-voltages-2-value").type("40,5")
    assert view.form.read().voltages == {5: 250.0, 7: 130.0, 11: 40.5}
    user.find(marker="without_fault-form-voltages-0-delete").click()
    assert view.form.read().voltages == {7: 130.0, 11: 40.5}
    user.find(marker="without_fault-form-voltages-2-key").clear().type("7")   # an order twice
    user.find(marker="without_fault-run").click()
    await user.should_see("„7“ steht in mehr als einer Zeile")
    user.find(marker="without_fault-form-voltages-2-key").clear()             # a value without its order
    user.find(marker="without_fault-run").click()
    await user.should_see("Bitte Zeile 2 prüfen")
    assert _element(user, "without_fault-form-voltages-2-key").error == "Bitte ausfüllen"
    assert view.steps == {} and page.watched == {}
    # the impedance per order: R and X in columns, a complex number for the library
    user.find(marker="without_fault-form-transfer_impedance-add").click()
    await user.should_see(marker="without_fault-form-transfer_impedance-0-key")
    for key, typed in (("key", "5"), ("re", "0,4"), ("im", "1,2")):
        user.find(marker=f"without_fault-form-transfer_impedance-0-{key}").type(typed)
    user.find(marker="without_fault-form-voltages-2-delete").click()
    assert view.form.read().transfer_impedance == {5: complex(0.4, 1.2)}


async def test_a_list_of_records_is_a_table_and_keeps_what_has_no_column(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "campaign")
    measurements = view.form.read().measurements
    assert measurements[3] == {"name": "Measurement 4 (Station)", "measurement": "Station_Elm_Road_10_000kHz",
                               "Z": None}
    user.find(marker="campaign-form-measurements-3-location").type("Elm Road")
    user.find(marker="campaign-form-measurements-0-Z").clear().type("2,75")
    read = view.form.read().measurements
    assert read[3]["location"] == "Elm Road" and read[0]["Z"] == 2.75 and read[1] == measurements[1]
    report = view.form.read().report
    assert report["authors"] == ["Demo author"] and report["places"]["SUB"] == "Demo substation"
    user.find(marker="campaign-form-report-authors").clear().type("A. Muster; B. Beispiel")
    assert view.form.read().report["authors"] == ["A. Muster", "B. Beispiel"]
    # the line of the network model: a record with a table of its sections; a key without a column is kept
    model = page.views["network_model"]
    model.form.put("line", {**model.form.read().line, "loop": True})
    user.find(marker="network_model-form-line-segments-1-length_km").clear().type("2")
    line = model.form.read().line
    assert line["loop"] is True and [s["length_km"] for s in line["segments"]] == [4.0, 2.0]
    assert line["segments"][0] == {"length_km": 4.0, "R1": 0.125, "X1": 0.11, "R0": 0.5, "X0": 0.4, "C1_uF": 0.3}


async def test_choosing_a_recording_takes_what_is_known_of_it(user: User, folder):
    """The demo values fit the substation recording; those of the station are taken when it is chosen."""
    page, view = await _open(user, folder, "measurement")
    _element(user, "measurement-form-file").set_value("raw/Station_Elm_Road/Station_Elm_Road_10_000kHz.cfg")
    read = view.form.read()
    assert (read.steady_state, read.pre_fault, read.post_fault) == ((2.5, 5.3), (0.2, 1.8), (5.8, 7.8))
    assert read.z_fault is None and _element(user, "measurement-form-z_fault").value == ""     # a station
    await user.should_see("Aus dem Messregister übernommen")
    _element(user, "measurement-form-file").set_value("raw/SUB/SUB_2_5_10_000kHz.cfg")
    assert view.form.read().z_fault == 2.5 and view.form.read().post_fault == (7.0, 8.8)
    user.find(marker="measurement-steps-none").click()        # the station with its own intervals: it evaluates
    for key in ("open", "evaluate"):
        user.find(marker=f"measurement-run-{key}").click()
    _element(user, "measurement-form-file").set_value("raw/Station_Elm_Road/Station_Elm_Road_10_000kHz.cfg")
    await _run(user, page, "measurement", "evaluate")
    assert view.steps["evaluate"].ok and not view.steps["evaluate"].skipped


def test_what_the_register_knows_of_a_recording(tmp_path):
    import pandas as pd

    work = Workspace.demo(tmp_path, layout="en")
    campaign, file = "2026-01-15_Demo", "raw/SUB/SUB_5_10_000kHz.cfg"
    register = work.recordings(campaign)
    known = known_of_recording(work, campaign, file, register)
    assert known == {"z_fault": 5.0, "steady_state": (2.6, 4.4), "pre_fault": (0.2, 1.8), "post_fault": (7.0, 8.8)}
    noted = register.assign(steady_state_s="2,7–4,2", pre_fault_s=pd.NA)       # an evaluation noted its interval
    assert known_of_recording(work, campaign, file, noted)["steady_state"] == (2.7, 4.2)
    assert known_of_recording(work, campaign, file, noted)["pre_fault"] == (0.2, 1.8)
    assert known_of_recording(work, campaign, "raw/SUB/none.cfg", register) == {}
    assert known_of_recording(work, None, file, register) == {}
    assert "raw/PQ/SUB_PQ_export.csv" in pq_files(work, campaign)


async def test_results_of_other_settings_are_marked(user: User, folder):
    page, view = await _open(user, folder, "measurement")
    for key in MEASUREMENT_STEPS[1:10]:                       # "open" alone
        user.find(marker=f"measurement-run-{key}").click()
    await user.should_not_see("Die Ergebnisse gehören zu früheren Einstellungen")
    await _run(user, page, "measurement", "open")
    await user.should_not_see("Die Ergebnisse gehören zu früheren Einstellungen")
    user.find(marker="measurement-form-z_fault").clear().type("2,5")
    await user.should_see("Die Ergebnisse gehören zu früheren Einstellungen")
    user.find(marker="measurement-demo").click()             # the settings of the results again
    await user.should_not_see("Die Ergebnisse gehören zu früheren Einstellungen")


async def test_all_steps_are_ticked_or_cleared_at_once(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "campaign")
    user.find(marker="campaign-steps-all").click()
    assert view.selected == set(CAMPAIGN_STEPS)
    user.find(marker="campaign-steps-none").click()
    assert view.selected == set() and _element(user, "campaign-run-load").value is False
    user.find(marker="campaign-run").click()
    await user.should_see("Kein Schritt gewählt.")
    assert _element(user, "campaign-run-load").text.startswith("1  ")               # numbered, in a grid


async def test_a_step_that_breaks_off_says_why_in_a_sentence(user: User, demo_folder):
    page, view = await _open(user, demo_folder, "measurement")
    labels = view.form.labels()
    text = view.failure(ValueError("Bereich post_fault=(7.0, 8.8) liegt nicht in 0 … 8,000 s"), labels)
    assert text == ("Der Schritt ist abgebrochen: Bereich „Bereich nach dem Fehler in s“ = (7.0, 8.8) liegt nicht "
                    "in 0 … 8,000 s")
    assert view.failure(FileNotFoundError("Aufzeichnung nicht gefunden: x.cfg"), labels) == \
        "Der Schritt ist abgebrochen: Aufzeichnung nicht gefunden: x.cfg"
    assert view.failure(RuntimeError("Testfehler"), labels) == \
        "Der Schritt ist abgebrochen. Unerwarteter Fehler (RuntimeError): Testfehler"
