# groundfault_gui/workflows.py
"""
The workflows of groundfault as tabs: settings, steps and results.

Each tab is one workflow of ``groundfault.api`` with the steps of its
notebook:

==================  ==========================================  ===============================
tab                 workflow and settings                       notebook
==================  ==========================================  ===============================
``measurement``     ``Measurement``, ``MeasurementSettings``    evaluate_measurement
``campaign``        ``Campaign``, ``CampaignSettings``          evaluate_campaign
``without_fault``   ``WithoutFault``, ``WithoutFaultSettings``  forecast_without_fault (V3)
``network_model``   ``NetworkModelWorkflow``, its settings      network_model_forecast (V4–V7)
``evolving``        ``EvolvingFault``, its settings             -- (the service layer only)
==================  ==========================================  ===============================

The settings are a form of their dataclass (:mod:`~groundfault_gui.forms`):
labelled in the language of the page, grouped, checked before a run. When a
recording is chosen, the form takes what the register of measurements knows
of it -- the additional impedance and the analysis intervals noted by an
earlier evaluation (for a demo recording: those it was made with).
The ticked steps run in order as one job of the page -- its progress names
the step, and it can be cancelled between two steps -- and each step is
shown as the service layer returned it
(:func:`~groundfault_gui.widgets.step_view`). A workflow keeps what its steps
found while its settings stay the same, so a later step (an export, say) can
run on its own after the others, as the cells of a notebook; other settings
start a new one.
"""

import dataclasses
import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from nicegui import ui

from groundfault import i18n as gf_i18n
from groundfault.api import (CAMPAIGN_STEPS, DEMO_CAMPAIGN, EVOLVING_FAULT_STEPS, MEASUREMENT_STEPS,
                             NETWORK_MODEL_STEPS, WITHOUT_FAULT_STEPS, Campaign, CampaignSettings, EvolvingFault,
                             EvolvingFaultSettings, JobCancelled, Measurement, MeasurementSettings, Message,
                             NetworkModelSettings, NetworkModelWorkflow, Step, WithoutFault, WithoutFaultSettings,
                             Workspace)

from .formatting import format_number, parse_number
from .forms import FormError, SettingsForm, readable
from .widgets import message, step_view

logger = logging.getLogger(__name__)

__all__ = ["FLOWS", "Flow", "FlowView", "known_of_recording", "pq_files", "recording_files", "step_title"]

#: File types of a recording in the choice of the field ``file``.
RECORDING_SUFFIXES = (".cfg", ".mat")

#: File types of a PQ export in the choice of the field ``pq_files``.
PQ_SUFFIXES = (".csv", ".xlsx", ".xls")

#: The fields of the analysis intervals and their columns in the register of measurements.
INTERVAL_COLUMNS = {"steady_state": "steady_state_s", "pre_fault": "pre_fault_s", "post_fault": "post_fault_s"}

#: Errors of a step that state their reason in a sentence; any other is shown as unexpected, with its kind.
EXPECTED_ERRORS = (ValueError, FileNotFoundError, KeyError, PermissionError)


@dataclass(frozen=True)
class Flow:
    """
    A workflow of the service layer as a tab.

    Attributes
    ----------
    key : str
        Name of the tab; also the prefix of the step titles of the workflow
        in ``groundfault.i18n`` (``api.<key>.title_<step>``).
    icon : str
        Icon of the tab.
    settings, workflow : type
        The settings dataclass and the workflow class.
    steps, default_steps : tuple of str
        All steps in order, and those ticked at first.
    files : bool
        The field ``file`` is a choice of the recordings of the campaign.
    suggestion : str, optional
        The field that takes the proposal of a step (``step.data["suggestion"]``).
    """

    key: str
    icon: str
    settings: type
    workflow: type
    steps: Tuple[str, ...]
    default_steps: Tuple[str, ...]
    files: bool = False
    suggestion: Optional[str] = None


FLOWS: Tuple[Flow, ...] = (
    Flow("measurement", "query_stats", MeasurementSettings, Measurement, MEASUREMENT_STEPS, MEASUREMENT_STEPS[:10],
         files=True, suggestion="steady_state"),
    Flow("campaign", "summarize", CampaignSettings, Campaign, CAMPAIGN_STEPS, CAMPAIGN_STEPS[:7]),
    Flow("without_fault", "electric_meter", WithoutFaultSettings, WithoutFault, WITHOUT_FAULT_STEPS,
         WITHOUT_FAULT_STEPS[:4]),
    Flow("network_model", "hub", NetworkModelSettings, NetworkModelWorkflow, NETWORK_MODEL_STEPS,
         NETWORK_MODEL_STEPS[:6]),
    Flow("evolving", "bolt", EvolvingFaultSettings, EvolvingFault, EVOLVING_FAULT_STEPS, EVOLVING_FAULT_STEPS[:7],
         files=True),
)


def step_title(flow: str, key: str, language: str) -> str:
    """
    The title of a step before it ran, as the service layer writes it.

    Parameters
    ----------
    flow : str
        The workflow (key of its tab).
    key : str
        The step.
    language : {"de", "en"}
        Language of the title.

    Returns
    -------
    str
        The title (a step the workflow takes over from *evaluate a
        measurement* has that title; the key without one).
    """
    for name in (f"api.{flow}.title_{key}", f"api.measurement.title_{key}"):
        if gf_i18n.has_message(name):
            return gf_i18n.tr(name, language)
    return key


def recording_files(workspace: Workspace, campaign: Optional[str]) -> List[str]:
    """
    The recordings of a campaign as the field ``file`` takes them.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    campaign : str, optional
        The campaign.

    Returns
    -------
    list of str
        Paths relative to the campaign folder (with ``/``), sorted; empty
        without the campaign.
    """
    if not campaign:
        return []
    folder = workspace.campaign_folder(campaign)
    raw = folder / workspace.layout.raw
    if not raw.is_dir():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in raw.rglob("*")
                  if p.is_file() and p.suffix.lower() in RECORDING_SUFFIXES)


def pq_files(workspace: Workspace, campaign: Optional[str]) -> List[str]:
    """
    The files of a campaign that may be PQ exports, as the field ``pq_files`` takes them.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    campaign : str, optional
        The campaign.

    Returns
    -------
    list of str
        Tables below the raw folder (.csv, .xlsx, .xls), relative to the
        campaign folder (with ``/``), sorted; empty without the campaign.
    """
    if not campaign:
        return []
    folder = workspace.campaign_folder(campaign)
    raw = folder / workspace.layout.raw
    if not raw.is_dir():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in raw.rglob("*")
                  if p.is_file() and p.suffix.lower() in PQ_SUFFIXES)


def _interval(text: Any) -> Optional[Tuple[float, float]]:
    """An interval as the register notes it (``"2.6–4.4"``, also with decimal commas); None if it notes none."""
    parts = str(text).replace("--", "–").split("–") if isinstance(text, str) else []
    try:
        start, end = (parse_number(part) for part in parts)
    except ValueError:
        return None
    return (start, end) if start < end else None


def known_of_recording(workspace: Workspace, campaign: Optional[str], file: Optional[str],
                       register: Any = None) -> Dict[str, Any]:
    """
    What is known of a recording before it is evaluated.

    The register of measurements holds the additional impedance of the test
    and the analysis intervals an earlier evaluation noted. A recording of
    the demo campaign has the intervals it was made with beside it
    (``<name>_truth.json``).

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    campaign : str, optional
        The campaign.
    file : str, optional
        The recording relative to the campaign folder.
    register : pandas.DataFrame, optional
        The recordings of the campaign (``Workspace.recordings``).

    Returns
    -------
    dict
        ``z_fault`` (None for a station) where the register has the
        recording, and ``steady_state``, ``pre_fault``, ``post_fault`` as
        ``(start, end)`` where they are known; empty without the recording.
    """
    if not campaign or not file:
        return {}
    try:
        path = workspace.campaign_folder(campaign) / file
        relative = path.resolve().relative_to(workspace.folder.resolve()).as_posix()
    except (OSError, ValueError):
        return {}
    known: Dict[str, Any] = {}
    truth = path.with_name(path.stem + "_truth.json")
    if truth.is_file():
        try:
            intervals = json.loads(truth.read_text(encoding="utf-8")).get("intervals") or {}
        except (OSError, ValueError):
            intervals = {}
        for name in INTERVAL_COLUMNS:
            if intervals.get(name):
                known[name] = tuple(float(f"{float(x):.9g}") for x in intervals[name])
    if register is not None and "path" in getattr(register, "columns", ()):
        rows = register[register["path"].astype(str).str.replace("\\", "/", regex=False) == relative]
        if len(rows):
            row = rows.iloc[0]
            resistance = row.get("fault_resistance_Ohm")
            try:
                resistance = float(resistance)
            except (TypeError, ValueError):
                resistance = math.nan
            known["z_fault"] = resistance if math.isfinite(resistance) else None
            for name, column in INTERVAL_COLUMNS.items():
                noted = _interval(row.get(column))
                if noted is not None:
                    known[name] = noted
    return known


def _step_icon(step: Step) -> str:
    """The icon of a step in its header: broken off, not applicable, with warnings, done."""
    levels = {m.level for m in step.messages}
    if "error" in levels:
        return "error"
    if step.skipped:
        return "do_not_disturb_on"
    return "warning" if "warning" in levels else "check_circle"


class FlowView:
    """
    The tab of one workflow on one page: its form, its steps, its results.

    Parameters
    ----------
    page : groundfault_gui.app.Page
        The page (work folder, language, jobs).
    flow : Flow
        The workflow.

    Attributes
    ----------
    settings : object
        The settings of the last run (None before it).
    workflow : object
        The workflow of the last run; it keeps what its steps found.
    steps : dict
        ``{step: Step}`` of the workflow, in the order they ran.
    opened : set
        The steps whose results are open; the others are drawn when they are opened, so that a run of many steps
        does not hold up the browser.
    """

    def __init__(self, page: Any, flow: Flow) -> None:
        self.page = page
        self.flow = flow
        self.selected = set(flow.default_steps)
        self.settings: Any = None
        self.workflow: Any = None
        self.steps: Dict[str, Step] = {}
        self.opened: Set[str] = set()
        self.form: Optional[SettingsForm] = None
        self.kept: Optional[Dict[str, Any]] = None
        self.boxes: Dict[str, Any] = {}
        self.stale: Any = None
        #: True while the form is filled by the program: what it puts is not a choice of the user.
        self.filling = False

    def t(self, key: str, **values: Any) -> str:
        """The text of ``key`` in the page's language."""
        return self.page.t(key, **values)

    # -- values ------------------------------------------------------------------

    def _fields(self) -> List[str]:
        return [f.name for f in dataclasses.fields(self.flow.settings)]

    def start_values(self) -> Any:
        """The demo values in the demo campaign, the defaults (with the campaign of the page) elsewhere."""
        workspace, campaign = self.page.workspace, self.page.campaign
        if campaign == DEMO_CAMPAIGN:
            return self.flow.settings.demo_values(workspace.layout)
        values: Dict[str, Any] = {}
        if campaign and "campaign" in self._fields():
            values["campaign"] = campaign
        if campaign and "campaigns" in self._fields():
            values["campaigns"] = [campaign]
        return self.flow.settings(**values)

    def _options(self, value: Any) -> Dict[str, Sequence[str]]:
        """The choices of the text fields: the campaigns of the work folder, the recordings and the PQ files of the
        campaign."""
        options: Dict[str, Sequence[str]] = {}
        fields, workspace = self._fields(), self.page.workspace
        campaign = getattr(value, "campaign", None)
        if "campaign" in fields:
            options["campaign"] = workspace.campaigns()
        if "campaigns" in fields:
            options["campaigns"] = workspace.campaigns()
        if self.flow.files:
            options["file"] = recording_files(workspace, campaign)
        if "campaign" in fields and "pq_files" in fields:
            options["pq_files"] = pq_files(workspace, campaign)
        return options

    def keep(self) -> None:
        """Keep what the form holds, typed or not, for the next drawing of the tab."""
        if self.form is not None:
            self.kept = self.form.snapshot()

    def demo(self) -> None:
        """Put the demo values of the notebook into the form."""
        self._fill(lambda: self.form.set(self.flow.settings.demo_values(self.page.workspace.layout)))
        self._changed()

    def _fill(self, put: Any) -> None:
        """Put values into the form as the program, not as the user."""
        self.filling = True
        try:
            put()
        finally:
            self.filling = False

    def _campaign_chosen(self, campaign: Any) -> None:
        """Another campaign: its recordings and PQ files to choose from."""
        workspace = self.page.workspace
        if self.flow.files:
            self.form.set_options("file", recording_files(workspace, campaign))
        if "pq_files" in self.form.editors:
            self.form.set_options("pq_files", pq_files(workspace, campaign))

    def _file_chosen(self, file: Any) -> None:
        """
        Another recording, chosen by the user: the form takes what is known of it.

        The additional impedance comes from the register of measurements; the
        analysis intervals are those an earlier evaluation noted there (a demo
        recording: those it was made with). Intervals that are not known are
        emptied -- those of another recording do not fit this one.
        """
        if self.filling or self.form is None or not file:
            return
        try:
            campaign = self.form.editors["campaign"].read()
        except ValueError:
            return
        register = self.page.recordings if campaign == self.page.campaign else None
        known = known_of_recording(self.page.workspace, campaign, str(file), register)

        def put() -> None:
            if "z_fault" in known and "z_fault" in self.form.editors:
                self.form.put("z_fault", known["z_fault"])
            for name in INTERVAL_COLUMNS:
                if name in self.form.editors:
                    self.form.put(name, known.get(name))

        self._fill(put)
        if "z_fault" in known or any(name in known for name in INTERVAL_COLUMNS):
            ui.notify(self.t("from_register"), type="info")
        self._changed()

    def _changed(self) -> None:
        """An input changed: results of other settings are marked as such."""
        if self.stale is None or self.filling:
            return
        stale = False
        if self.steps and self.settings is not None:
            try:
                stale = self.form.read(mark=False) != self.settings
            except FormError:
                stale = True
        self.stale.set_visibility(stale)

    # -- drawing -----------------------------------------------------------------

    def panel(self) -> None:
        """The content of the tab: settings, steps, results."""
        flow = self.flow
        value = self.settings or self.start_values()
        self.filling = True
        with ui.card().classes("w-full gap-1").mark(f"{flow.key}-settings"):
            with ui.row().classes("w-full items-center gap-2"):
                ui.label(self.t(f"title_{flow.key}")).classes("text-base font-medium")
                ui.space()
                ui.button(self.t("demo_values"), icon="science", on_click=self.demo).props("flat no-caps").mark(
                    f"{flow.key}-demo")
            ui.label(self.t(f"flow_hint_{flow.key}")).classes("text-sm text-gray-600")
            ui.label(self.t("settings_hint")).classes("text-xs text-gray-500")
            self.form = SettingsForm(flow.settings, value, self.page.language, self.t, f"{flow.key}-form",
                                     options=self._options(value), on_change=self._changed)
            if self.kept is not None:
                self.form.restore(self.kept)
                self.kept = None
            if "campaign" in self.form.inputs:
                self.form.inputs["campaign"].on_value_change(lambda e: self._campaign_chosen(e.value))
            if flow.files:
                self.form.inputs["file"].on_value_change(lambda e: self._file_chosen(e.value))
        with ui.card().classes("w-full gap-2").mark(f"{flow.key}-steps"):
            with ui.row().classes("w-full items-center gap-2"):
                ui.label(self.t("steps_title")).classes("text-base font-medium")
                ui.space()
                ui.button(self.t("steps_all"), on_click=lambda: self._tick_all(True)).props(
                    "flat dense no-caps").mark(f"{flow.key}-steps-all")
                ui.button(self.t("steps_none"), on_click=lambda: self._tick_all(False)).props(
                    "flat dense no-caps").mark(f"{flow.key}-steps-none")
            with ui.element("div").classes(
                    "grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-x-6 gap-y-0 w-full gf-steps"):
                for number, key in enumerate(flow.steps, start=1):
                    self.boxes[key] = ui.checkbox(
                        f"{number}  {step_title(flow.key, key, self.page.language)}", value=key in self.selected,
                        on_change=lambda e, k=key: self._tick(k, e.value)).mark(f"{flow.key}-run-{key}")
            ui.button(self.t("run"), icon="play_arrow", on_click=self.run).props("no-caps").mark(f"{flow.key}-run")
        self.stale = message(Message("warning", self.t("stale_results")), marker=f"{flow.key}-stale")
        self.stale.set_visibility(False)
        self.filling = False
        self._changed()
        self.results()

    def _tick(self, key: str, on: bool) -> None:
        if on:
            self.selected.add(key)
        else:
            self.selected.discard(key)

    def _tick_all(self, on: bool) -> None:
        for box in self.boxes.values():
            box.value = on

    @ui.refreshable_method
    def results(self) -> None:
        """One expansion per step that ran, in the order of the workflow."""
        with ui.column().classes("w-full gap-2").mark(f"{self.flow.key}-results"):
            if not self.steps:
                ui.label(self.t("no_results")).classes("text-gray-500 italic px-2")
                return
            for key in self.flow.steps:
                if key in self.steps:
                    self._step(self.steps[key])

    def _step(self, step: Step) -> None:
        """A step in an expansion; its tables and figures are drawn the first time it is open."""
        flow, key = self.flow, step.key
        with ui.expansion(step.title or step_title(flow.key, key, self.page.language), icon=_step_icon(step),
                          value=key in self.opened).classes(f"w-full bg-white rounded shadow-sm gf-step gf-step-{key}"
                                                            ).mark(f"{flow.key}-step-{key}") as expansion:
            content = ui.column().classes("w-full gap-2")

        def show() -> None:
            (self.opened.add if expansion.value else self.opened.discard)(key)
            if expansion.value and not content.default_slot.children:
                with content:
                    step_view(step, self.page.language, f"{flow.key}-{key}", no_rows=self.t("no_rows"))
                    self._extras(step)

        expansion.on_value_change(show)
        show()

    def _extras(self, step: Step) -> None:
        """The proposal of a step for a field, and the files the step wrote."""
        flow = self.flow
        proposal = step.data.get("suggestion") if flow.suggestion else None
        if proposal:
            value = tuple(float(x) for x in proposal)
            shown = self.t("range_value", start=format_number(value[0], self.page.language, 6),
                           end=format_number(value[1], self.page.language, 6))

            def take() -> None:
                self._fill(lambda: self.form.put(flow.suggestion, value))
                self._changed()

            ui.button(self.t("suggestion", value=shown), icon="input", on_click=take).props("flat no-caps").mark(
                f"{flow.key}-suggestion")
        if step.files:
            with ui.column().classes("gap-0 mt-2").mark(f"{flow.key}-{step.key}-files"):
                ui.label(self.t("files_written")).classes("text-sm font-medium text-gray-800")
                for path in step.files:
                    ui.label(self._relative(path)).classes("gf-plain text-gray-700")

    def _relative(self, path: Any) -> str:
        """A written file relative to the work folder (as it is outside)."""
        try:
            return Path(path).resolve().relative_to(self.page.workspace.folder.resolve()).as_posix()
        except ValueError:
            return str(path)

    # -- running -----------------------------------------------------------------

    def _refuse(self, text: str) -> None:
        ui.notify(f"{self.t('form_invalid')}: {text}", type="negative", multi_line=True)

    def _recording_missing(self, settings: Any) -> bool:
        """Whether the recording named in the form is not there (the demo creates its own)."""
        if not self.flow.files or getattr(settings, "demo", False):
            return False
        try:
            return not (self.page.workspace.campaign_folder(settings.campaign) / settings.file).is_file()
        except (OSError, ValueError):
            return True

    def failure(self, exc: BaseException, labels: Dict[str, str]) -> str:
        """
        Why a step broke off, as a sentence for the page.

        An error the library raises on purpose states its reason; the names
        of settings in it become the labels of the form. Any other error is
        shown as unexpected, with its kind.

        Parameters
        ----------
        exc : BaseException
            The error of the step.
        labels : dict
            ``{field: label}`` of the form.

        Returns
        -------
        str
            The text of the hint.
        """
        text = str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc)
        if isinstance(exc, EXPECTED_ERRORS):
            return f"{self.t('step_failed')}: {readable(text, labels)}"
        return f"{self.t('step_failed')}. {self.t('unexpected_error', kind=type(exc).__name__)}: {text}"

    def run(self) -> None:
        """Read the form, check what the run needs, and run the ticked steps as one job."""
        try:
            settings = self.form.read()
        except FormError as exc:
            self._refuse(str(exc))
            return
        if self._recording_missing(settings):
            self.form.editors["file"].error(self.t("file_missing"))
            self._refuse(self.form.label("file"))
            return
        keys = [k for k in self.flow.steps if k in self.selected]
        if not keys:
            ui.notify(self.t("no_steps"), type="warning")
            return
        labels = self.form.labels()
        if self.workflow is None or settings != self.settings:
            try:
                workflow = self.flow.workflow(self.page.workspace, settings)
            except (TypeError, ValueError) as exc:
                self._refuse(readable(str(exc), labels))
                return
            self.workflow, self.settings, self.steps = workflow, settings, {}
            self.results.refresh()
        self._changed()
        workflow = self.workflow
        titles = [step_title(self.flow.key, k, self.page.language) for k in keys]

        def work(job: Any) -> List[Step]:
            out: List[Step] = []
            for i, key in enumerate(keys):
                job.check_cancelled()
                job.progress(i, len(keys), titles[i])
                try:
                    out.append(workflow.step(key))
                except JobCancelled:
                    raise
                except Exception as exc:  # noqa: BLE001 -- the step is shown broken off, the steps before stay
                    logger.exception("step %s of %s", key, self.flow.key)
                    broken = Step(key, titles[i])
                    broken.error(self.failure(exc, labels))
                    out.append(broken)
                    break
            return out

        def done(steps: List[Step]) -> None:
            if workflow is self.workflow:
                self.steps.update({s.key: s for s in steps})
                # a step that broke off is shown open; without an open step, the last one that had work to do
                self.opened.update(s.key for s in steps if any(m.level == "error" for m in s.messages))
                worked = [s.key for s in steps if not s.skipped]
                if worked and not self.opened & set(self.steps):
                    self.opened.add(worked[-1])
                self.results.refresh()
                self._changed()

        self.page.submit(work, label=self.t(f"title_{self.flow.key}"), on_done=done)
