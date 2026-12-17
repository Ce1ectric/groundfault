# groundfault_gui/app.py
"""
The NiceGUI app of groundfault-gui.

The page has the layout of ``groundinsight-gui``: a toolbar (title, the work
folder, appearance and language), the start page and, once a work folder is
open, the workflows in tabs.

Everything that touches a measurement goes through ``groundfault.api``:

* a :class:`~groundfault.api.Workspace` is the work folder of a browser tab;
* every step of a workflow runs as a job of the app's one
  :class:`~groundfault.api.JobRunner` -- in the language of the tab -- and a
  0.2 s timer polls it, so the event loop never waits for an evaluation; the
  runner works through the jobs of all tabs one after another, because the
  library draws its report figures with ``matplotlib.pyplot``;
* what a step returns is shown as it is (:func:`~groundfault_gui.widgets.step_view`):
  the GUI computes nothing of its own.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from nicegui import app, ui

from groundfault.api import DEMO_CAMPAIGN, JobHandle, JobRunner, Workspace

from .files import FileDialog, start_directory
from .i18n import LANGUAGES, text
from .theme import ACCENT, DARK_CSS, PAGE_CSS, PAGE_JS, THEME_ICONS, THEMES
from .widgets import grid
from .workflows import FLOWS, FlowView

logger = logging.getLogger(__name__)

__all__ = ["AppOptions", "Page", "build_app", "run_app"]

#: Where the demo is created unless the start page names another folder.
DEFAULT_DEMO_FOLDER = Path.home() / "groundfault-demo"


@dataclass(frozen=True)
class AppOptions:
    """
    How the app starts.

    Attributes
    ----------
    language : {"de", "en"}
        Initial language of a new tab.
    folder : str, optional
        Open this work folder at once instead of the start page.
    demo_folder : str, optional
        Folder proposed for the demo campaign; default ``~/groundfault-demo``.
    """

    language: str = LANGUAGES[0]
    folder: Optional[str] = None
    demo_folder: Optional[str] = None


def build_app(options: AppOptions = AppOptions()) -> List["Page"]:  # noqa: B008 -- frozen dataclass
    """
    Register the app's page with NiceGUI.

    Each browser tab gets its own :class:`Page` with its own work folder and
    language; all of them share one job runner.

    Parameters
    ----------
    options : AppOptions
        Start options.

    Returns
    -------
    list of Page
        The open pages (filled as tabs are opened); tests read them to compare
        what the GUI did with the library.
    """
    pages: List[Page] = []
    runner = JobRunner()

    @ui.page("/")
    def index() -> None:
        page = Page(options, runner)
        pages.append(page)

        def forget() -> None:
            if page in pages:
                pages.remove(page)

        ui.context.client.on_delete(forget)
        page.build()

    app.on_shutdown(lambda: runner.shutdown(wait=False))
    return pages


def run_app(options: AppOptions, *, native: bool = False, host: str = "127.0.0.1",
            port: Optional[int] = None, open_browser: bool = True) -> None:
    """
    Build the app and start NiceGUI.

    Parameters
    ----------
    options : AppOptions
        Start options.
    native : bool
        Open a desktop window (pywebview) instead of using a browser.
    host : str
        Interface to listen on; ``127.0.0.1`` keeps the app on this computer.
    port : int, optional
        Port; a free one in native mode, 8080 otherwise.
    open_browser : bool
        Browser mode: open the page in the default browser.
    """
    build_app(options)
    if port is None and native:
        from nicegui import native as native_module

        port = native_module.find_open_port()
    ui.run(
        title="groundfault",
        host=host,
        port=port or 8080,
        native=native,
        window_size=(1440, 900) if native else None,
        reload=False,
        show=open_browser and not native,
        language="de" if options.language == "de" else "en-US",
        favicon="⏚",
    )


class Page:
    """
    One browser tab: a work folder, a language and the widgets that show them.

    Parameters
    ----------
    options : AppOptions
        Start options.
    runner : JobRunner
        The job runner of the app.
    """

    def __init__(self, options: AppOptions, runner: JobRunner) -> None:
        self.options = options
        self.runner = runner
        self.language = options.language if options.language in LANGUAGES else LANGUAGES[0]
        self.theme = "auto"
        self.workspace: Optional[Workspace] = None
        self.campaign: Optional[str] = None
        self.recordings: Any = None
        self.tab = "recordings"
        #: The tab of every workflow (filled when a work folder opens).
        self.views: Dict[str, FlowView] = {}
        self.start_error: Optional[str] = None
        #: Running jobs of this tab: handle → (on success, on failure).
        self.watched: Dict[str, Any] = {}
        if options.folder:
            try:
                self._set_workspace(Workspace(options.folder))
            except (OSError, ValueError) as exc:
                self.start_error = f"{self.t('folder_missing')}: {exc}"

    # -- lifecycle ---------------------------------------------------------------

    def t(self, key: str, **values: Any) -> str:
        """The text of ``key`` in the page's language."""
        return text(self.language, key, **values)

    def build(self) -> None:
        """Create the page content and the job poller."""
        ui.add_css(PAGE_CSS + DARK_CSS)
        ui.add_head_html(PAGE_JS)
        ui.colors(primary=ACCENT, dark="#1e2227", dark_page="#14171a")
        self.dark_mode = ui.dark_mode(THEMES[self.theme])
        self.root()
        ui.timer(0.2, self._poll)
        if self.workspace is not None:
            self._scan()
        if self.start_error:
            ui.notify(self.start_error, type="negative", multi_line=True)

    # -- jobs --------------------------------------------------------------------

    def submit(self, fn: Callable[..., Any], *args: Any, label: str = "", on_done: Optional[Callable] = None,
               on_error: Optional[Callable] = None, **kwargs: Any) -> JobHandle:
        """
        Run ``fn`` as a job in the language of the page.

        Parameters
        ----------
        fn : callable
            The work.
        label : str, optional
            What it does (shown while it runs).
        on_done : callable, optional
            Called with the result once the job is done (in the event loop).
        on_error : callable, optional
            Called with the status of a failed or cancelled job.

        Returns
        -------
        JobHandle
            The handle.
        """
        handle = self.runner.submit(fn, *args, label=label, language=self.language, **kwargs)
        self.watched[handle.id] = (handle, on_done, on_error)
        self.busy.refresh()
        return handle

    def _poll(self) -> None:
        """Timer callback: the jobs of this tab that have ended."""
        for job_id, (handle, on_done, on_error) in list(self.watched.items()):
            if not handle.done:
                continue
            del self.watched[job_id]
            status = handle.status()
            if status.state == "done":
                if on_done is not None:
                    on_done(handle.result(timeout=0))
            else:
                message = self.t("cancelled") if status.state == "cancelled" else (
                    f"{self.t('job_failed')}: {status.error}")
                ui.notify(message, type="info" if status.state == "cancelled" else "negative", multi_line=True)
                if on_error is not None:
                    on_error(status)
        self.busy.refresh()

    @ui.refreshable_method
    def busy(self) -> None:
        """The running job of this tab with its progress and a cancel button."""
        running = [h for h, _, _ in self.watched.values() if not h.done]
        if not running:
            return
        handle = running[0]
        status = handle.status()
        with ui.row().classes("items-center gap-2").mark("busy"):
            ui.spinner(size="sm")
            label = status.progress.label or status.label
            ui.label(f"{self.t('queued') if status.state == 'queued' else self.t('busy')} {label}").classes(
                "text-sm text-gray-600")
            ui.button(icon="close", on_click=handle.cancel).props(
                f'flat dense round size=sm aria-label="{self.t("cancel")}"').tooltip(self.t("cancel")).mark(
                "busy-cancel")

    # -- layout ------------------------------------------------------------------

    @ui.refreshable_method
    def root(self) -> None:
        """Toolbar plus start page or workspace (rebuilt on a change of language or folder)."""
        self._toolbar()
        if self.workspace is None:
            self._start_page()
        else:
            self._workspace()

    def _toolbar(self) -> None:
        """Title, work folder, appearance, language."""
        with ui.row().classes("gf-toolbar w-full items-center gap-2 px-4 py-2 bg-white shadow-sm wrap").mark(
                "toolbar"):
            ui.label(self.t("app_title")).classes("text-lg font-semibold tracking-tight whitespace-nowrap")
            folder = self.workspace.folder if self.workspace is not None else None
            title = ui.label(folder.name if folder else "").classes("text-sm text-gray-600 truncate min-w-0").mark(
                "folder-title")
            if folder is not None:
                with title:
                    ui.tooltip(str(folder))
            ui.space()
            self.busy()
            if self.workspace is not None:
                self._icon_button("close_folder", "logout", self._close_folder)
            self._icon_button("open_folder", "folder_open", self._open_folder_dialog)
            with self._icon_button("theme", THEME_ICONS[self.theme], None) as self.theme_button:
                with ui.menu():
                    for theme in THEMES:
                        ui.menu_item(self.t(f"theme_{theme}"), on_click=lambda _, th=theme: self._set_theme(th)).mark(
                            f"theme-{theme}")
            ui.toggle({"de": "DE", "en": "EN"}, value=self.language,
                      on_change=lambda e: self._set_language(e.value)).props(
                f'dense aria-label="{self.t("language")}"').mark("lang")

    def _icon_button(self, key: str, icon: str, on_click: Any) -> Any:
        """A toolbar button with an icon, a tooltip and an accessible name (marked ``key``)."""
        button = ui.button(icon=icon, on_click=on_click).props(
            f'flat dense aria-label="{self.t(key)}"').tooltip(self.t(key))
        return button.mark(key)

    def _start_page(self) -> None:
        """Open a work folder, or create the demo."""
        with ui.column().classes("w-full items-center gap-6 p-8"):
            ui.label(self.t("start_title")).classes("text-2xl font-semibold")
            ui.label(self.t("start_subtitle")).classes("text-base text-gray-700")
            with ui.row().classes("gap-4 justify-center items-stretch"):
                with ui.card().classes("w-[30rem] gap-2"):
                    ui.label(self.t("open_folder")).classes("text-lg font-medium")
                    ui.label(self.t("work_folder_hint")).classes("text-sm text-gray-600")
                    self.folder_input = ui.input(self.t("path"), placeholder=self.t("path_example")).classes(
                        "w-full").mark("folder-path")
                    self.folder_input.on("keydown.enter", lambda: self._open_typed_folder())
                    with ui.row().classes("gap-2"):
                        ui.button(self.t("open"), icon="folder_open", on_click=self._open_typed_folder).props(
                            "no-caps").mark("folder-open")
                        ui.button(self.t("browse"), icon="folder", on_click=self._open_folder_dialog).props(
                            "outline no-caps").mark("folder-browse")
                with ui.card().classes("w-[30rem] gap-2"):
                    ui.label(self.t("demo_title")).classes("text-lg font-medium")
                    ui.label(self.t("demo_text")).classes("text-sm text-gray-600")
                    self.demo_input = ui.input(
                        self.t("demo_folder"), value=str(self.options.demo_folder or DEFAULT_DEMO_FOLDER)).classes(
                        "w-full").mark("demo-folder")
                    ui.button(self.t("demo_create"), icon="science", on_click=self._create_demo).props(
                        "no-caps").mark("demo-create")

    def _workspace(self) -> None:
        """The tabs of an open work folder."""
        with ui.tabs(value=self.tab, on_change=lambda e: setattr(self, "tab", e.value)).props(
                "dense inline-label align=left").classes("gf-tabs w-full bg-white text-gray-700").mark(
                "tabs") as self.tabs:
            ui.tab("recordings", label=self.t("tab_recordings"), icon="table_view").mark("tab-recordings")
            for flow in FLOWS:
                ui.tab(flow.key, label=self.t(f"tab_{flow.key}"), icon=flow.icon).mark(f"tab-{flow.key}")
        with ui.tab_panels(self.tabs, value=self.tab).classes("gf-panels w-full bg-transparent"):
            with ui.tab_panel("recordings").classes("gap-2 gf-panel-recordings"):
                self._recordings_panel()
            for flow in FLOWS:
                with ui.tab_panel(flow.key).classes(f"gap-2 gf-panel-{flow.key}"):
                    self.views[flow.key].panel()

    def _recordings_panel(self) -> None:
        """Campaign and its recordings."""
        campaigns = self.workspace.campaigns()
        with ui.card().classes("w-full gap-2"):
            if not campaigns:
                ui.label(self.t("no_campaigns")).classes("text-gray-500 italic").mark("no-campaigns")
                return
            with ui.row().classes("items-end gap-4"):
                ui.select(campaigns, value=self.campaign, label=self.t("campaign"),
                          on_change=lambda e: self._set_campaign(e.value)).classes("min-w-72").mark("campaign")
                ui.label(f"{self.t('layout')}: {self.t('layout_' + self.workspace.layout.language)}").classes(
                    "text-sm text-gray-600")
                ui.button(self.t("refresh"), icon="refresh", on_click=self._scan).props("flat no-caps").mark(
                    "recordings-refresh")
            ui.label(self.t("recordings_title")).classes("text-sm font-medium text-gray-800")
            self.recordings_view()

    @ui.refreshable_method
    def recordings_view(self) -> None:
        """The register rows of the campaign."""
        if self.recordings is None:
            return
        columns = ["site", "file", "measurement_kind", "fault_resistance_Ohm", "fs_Hz", "duration_s", "start_cfg",
                   "steady_state_s", "status"]
        frame = self.recordings[[c for c in columns if c in self.recordings.columns]]
        grid(frame, self.language, marker="recordings", no_rows=self.t("no_rows"))

    # -- actions -----------------------------------------------------------------

    def _set_workspace(self, workspace: Workspace) -> None:
        self.workspace = workspace
        campaigns = workspace.campaigns()
        # the demo campaign first, so that the demo starts with its values; else the latest campaign
        self.campaign = DEMO_CAMPAIGN if DEMO_CAMPAIGN in campaigns else (campaigns[-1] if campaigns else None)
        self.recordings = None
        self.views = {flow.key: FlowView(self, flow) for flow in FLOWS}

    def open_folder(self, path: str) -> bool:
        """
        Open a work folder.

        Parameters
        ----------
        path : str
            The folder (or a folder inside it).

        Returns
        -------
        bool
            False if it could not be opened (a notification says why).
        """
        try:
            workspace = Workspace(Path(path).expanduser())
        except (OSError, ValueError) as exc:
            ui.notify(f"{self.t('folder_missing')}: {exc}", type="negative", multi_line=True)
            return False
        self._set_workspace(workspace)
        self.root.refresh()
        self._scan()
        return True

    def _open_typed_folder(self) -> None:
        path = str(self.folder_input.value or "").strip()
        if path:
            self.open_folder(path)
        else:
            ui.notify(self.t("path_empty"), type="warning")

    def _open_folder_dialog(self) -> None:
        directory = start_directory(self.workspace.folder if self.workspace else None)
        FileDialog(self.t, "folder", directory, self.open_folder).open()

    def _close_folder(self) -> None:
        self.workspace = None
        self.campaign = None
        self.recordings = None
        self.root.refresh()

    def _create_demo(self) -> None:
        folder = Path(str(self.demo_input.value or DEFAULT_DEMO_FOLDER)).expanduser()
        language = self.language

        def create() -> str:
            return str(Workspace.demo(folder, layout=language).folder)

        self.submit(create, label=self.t("demo_title"), on_done=self.open_folder)

    def _set_campaign(self, campaign: Optional[str]) -> None:
        self.campaign = campaign
        self._scan()

    def _scan(self) -> None:
        """Read the recordings of the campaign (a job: the headers of many files take a while)."""
        if self.workspace is None or self.campaign is None:
            return
        workspace, campaign = self.workspace, self.campaign

        def done(frame: Any) -> None:
            self.recordings = frame
            self.recordings_view.refresh()

        self.submit(workspace.recordings, campaign, label=self.t("recordings_title"), on_done=done)

    def _set_theme(self, theme: str) -> None:
        """Switch to the light or dark appearance, or to that of the system."""
        self.theme = theme
        self.dark_mode.set_value(THEMES[theme])
        self.theme_button.set_icon(THEME_ICONS[theme])

    def _set_language(self, language: str) -> None:
        """Switch the language: the page is drawn anew, the tables with it."""
        if language == self.language:
            return
        for view in self.views.values():
            view.keep()
        self.language = language
        self.root.refresh()
