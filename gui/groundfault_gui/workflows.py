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

The settings are a form of their dataclass (:mod:`~groundfault_gui.forms`).
The ticked steps run in order as one job of the page -- its progress names
the step, and it can be cancelled between two steps -- and each step is
shown as the service layer returned it
(:func:`~groundfault_gui.widgets.step_view`). A workflow keeps what its steps
found while its settings stay the same, so a later step (an export, say) can
run on its own after the others, as the cells of a notebook; other settings
start a new one.
"""

import dataclasses
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from nicegui import ui

from groundfault import i18n as gf_i18n
from groundfault.api import (CAMPAIGN_STEPS, DEMO_CAMPAIGN, EVOLVING_FAULT_STEPS, MEASUREMENT_STEPS,
                             NETWORK_MODEL_STEPS, WITHOUT_FAULT_STEPS, Campaign, CampaignSettings, EvolvingFault,
                             EvolvingFaultSettings, JobCancelled, Measurement, MeasurementSettings,
                             NetworkModelSettings, NetworkModelWorkflow, Step, WithoutFault, WithoutFaultSettings,
                             Workspace)

from .forms import FormError, SettingsForm
from .widgets import step_view

logger = logging.getLogger(__name__)

__all__ = ["FLOWS", "Flow", "FlowView", "recording_files", "step_title"]

#: File types of a recording in the choice of the field ``file``.
RECORDING_SUFFIXES = (".cfg", ".mat")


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
    main : tuple of str
        Fields of the settings shown at once (the others under *more settings*).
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
    main: Tuple[str, ...]
    files: bool = False
    suggestion: Optional[str] = None


FLOWS: Tuple[Flow, ...] = (
    Flow("measurement", "query_stats", MeasurementSettings, Measurement, MEASUREMENT_STEPS, MEASUREMENT_STEPS[:10],
         ("campaign", "file", "measurement", "z_fault", "demo", "steady_state", "pre_fault", "post_fault", "limits",
          "u_tp", "f_factor", "pq_files"), files=True, suggestion="steady_state"),
    Flow("campaign", "summarize", CampaignSettings, Campaign, CAMPAIGN_STEPS, CAMPAIGN_STEPS[:7],
         ("campaign", "demo", "measurements", "z_e", "limits", "u_tp", "f_factor", "pq_files", "report")),
    Flow("without_fault", "electric_meter", WithoutFaultSettings, WithoutFault, WITHOUT_FAULT_STEPS,
         WITHOUT_FAULT_STEPS[:4],
         ("network", "demo", "u_n", "u_le", "i_c", "i_l", "d", "r_hv", "x_hv", "resistance", "u_k", "s_rt",
          "recordings", "reference", "voltages", "z_f", "limits")),
    Flow("network_model", "hub", NetworkModelSettings, NetworkModelWorkflow, NETWORK_MODEL_STEPS,
         NETWORK_MODEL_STEPS[:6],
         ("network", "demo", "campaigns", "faults", "checks", "voltages", "z_f", "line", "voltage_at", "form",
          "factor", "tolerance_coverage", "tolerance_confidence", "limits")),
    Flow("evolving", "bolt", EvolvingFaultSettings, EvolvingFault, EVOLVING_FAULT_STEPS, EVOLVING_FAULT_STEPS[:7],
         ("campaign", "file", "measurement", "demo", "u_n", "stages", "currents", "sensors", "coupling",
          "reference", "second_reference", "kirchhoff", "decay_ms", "limits"), files=True),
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
        """The choices of the text fields: the campaigns of the work folder and the recordings of the campaign."""
        options: Dict[str, Sequence[str]] = {}
        if "campaign" in self._fields():
            options["campaign"] = self.page.workspace.campaigns()
        if self.flow.files:
            options["file"] = recording_files(self.page.workspace, getattr(value, "campaign", None))
        return options

    def keep(self) -> None:
        """Keep what the form holds, typed or not, for the next drawing of the tab."""
        if self.form is not None:
            self.kept = self.form.snapshot()

    def demo(self) -> None:
        """Put the demo values of the notebook into the form."""
        self.form.set(self.flow.settings.demo_values(self.page.workspace.layout))

    # -- drawing -----------------------------------------------------------------

    def panel(self) -> None:
        """The content of the tab: settings, steps, results."""
        flow = self.flow
        value = self.settings or self.start_values()
        with ui.card().classes("w-full gap-1").mark(f"{flow.key}-settings"):
            with ui.row().classes("w-full items-center gap-2"):
                ui.label(self.t(f"title_{flow.key}")).classes("text-base font-medium")
                ui.space()
                ui.button(self.t("demo_values"), icon="science", on_click=self.demo).props("flat no-caps").mark(
                    f"{flow.key}-demo")
            ui.label(self.t(f"flow_hint_{flow.key}")).classes("text-sm text-gray-600")
            ui.label(self.t("settings_hint")).classes("text-xs text-gray-500")
            self.form = SettingsForm(flow.settings, value, self.page.language, self.t, f"{flow.key}-form",
                                     main=flow.main, options=self._options(value))
            if self.kept is not None:
                self.form.restore(self.kept)
                self.kept = None
            if flow.files:
                self.form.inputs["campaign"].on_value_change(lambda e: self.form.set_options(
                    "file", recording_files(self.page.workspace, e.value)))
        with ui.card().classes("w-full gap-2").mark(f"{flow.key}-steps"):
            ui.label(self.t("steps_title")).classes("text-base font-medium")
            with ui.row().classes("w-full gap-x-4 gap-y-0"):
                for key in flow.steps:
                    ui.checkbox(step_title(flow.key, key, self.page.language), value=key in self.selected,
                                on_change=lambda e, k=key: self._tick(k, e.value)).mark(f"{flow.key}-run-{key}")
            ui.button(self.t("run"), icon="play_arrow", on_click=self.run).props("no-caps").mark(f"{flow.key}-run")
        self.results()

    def _tick(self, key: str, on: bool) -> None:
        if on:
            self.selected.add(key)
        else:
            self.selected.discard(key)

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
            ui.button(self.t("suggestion", value=repr(value)), icon="input",
                      on_click=lambda: self.form._put(flow.suggestion, value)).props("flat no-caps").mark(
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

    def run(self) -> None:
        """Read the form and run the ticked steps as one job."""
        try:
            settings = self.form.read()
        except FormError as exc:
            ui.notify(f"{self.t('form_invalid')}: {exc}", type="negative", multi_line=True)
            return
        keys = [k for k in self.flow.steps if k in self.selected]
        if not keys:
            ui.notify(self.t("no_steps"), type="warning")
            return
        if self.workflow is None or settings != self.settings:
            try:
                workflow = self.flow.workflow(self.page.workspace, settings)
            except (TypeError, ValueError) as exc:
                ui.notify(f"{self.t('form_invalid')}: {exc}", type="negative", multi_line=True)
                return
            self.workflow, self.settings, self.steps = workflow, settings, {}
            self.results.refresh()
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
                    broken.error(f"{self.t('step_failed')}: {type(exc).__name__}: {exc}")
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

        self.page.submit(work, label=self.t(f"title_{self.flow.key}"), on_done=done)
