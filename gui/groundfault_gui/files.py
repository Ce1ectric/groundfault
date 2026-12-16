# groundfault_gui/files.py
"""
A file manager inside the app: browse folders, pick a work folder or a file.

Taken from ``groundinsight_gui.files`` (the ground family works alike) and
extended by the folder mode. The dialog lists the folders and the files of a
directory, walks into a folder on a click and up with the breadcrumb or the
*up* button, and either takes the folder shown (*folder*) or the file clicked
(*open*). It runs in the browser as well as in the native window, because it
lists the files of the machine the app runs on -- the browser of a local app
cannot hand out paths, and a native file dialog exists only in the native
mode. The path field stays for a path pasted from elsewhere.

The listing is a pure function of the directory (:func:`list_directory`), so
it is tested without a browser; hidden entries are left out, folders come
first, both sorted case-insensitively.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence, Tuple

from nicegui import ui

logger = logging.getLogger(__name__)

__all__ = ["FileDialog", "breadcrumbs", "list_directory", "start_directory"]


def list_directory(directory: Path, suffixes: Sequence[str] = ()) -> Tuple[List[Path], List[Path]]:
    """
    The folders and the files with one of ``suffixes`` of a directory.

    Parameters
    ----------
    directory : Path
        The directory.
    suffixes : sequence of str, optional
        File suffixes shown (case-insensitive); none: no files, only folders.

    Returns
    -------
    tuple of (list of Path, list of Path)
        Folders and files, each sorted by name case-insensitively; hidden
        entries (a leading dot) are left out, and so is anything that cannot
        be read.

    Examples
    --------
    >>> import tempfile
    >>> root = Path(tempfile.mkdtemp())
    >>> (root / "b.cfg").write_text(""); (root / "A").mkdir(); (root / "x.txt").write_text("")
    0
    0
    >>> folders, files = list_directory(root, (".cfg", ".mat"))
    >>> [p.name for p in folders], [p.name for p in files]
    (['A'], ['b.cfg'])
    """
    folders: List[Path] = []
    files: List[Path] = []
    suffixes = tuple(s.lower() for s in suffixes)
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return folders, files
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_dir():
                folders.append(Path(entry.path))
            elif suffixes and entry.is_file() and entry.name.lower().endswith(suffixes):
                files.append(Path(entry.path))
        except OSError:
            continue
    key = lambda p: p.name.lower()  # noqa: E731 -- a sort key
    return sorted(folders, key=key), sorted(files, key=key)


def breadcrumbs(directory: Path) -> List[Path]:
    """
    The directory and its parents, from the root down.

    Parameters
    ----------
    directory : Path
        An absolute directory.

    Returns
    -------
    list of Path
        ``[/, /Users, /Users/name, ...]``.

    Examples
    --------
    >>> [str(p) for p in breadcrumbs(Path("/a/b"))]
    ['/', '/a', '/a/b']
    """
    return [*reversed(directory.parents), directory]


def start_directory(*candidates: Optional[Path]) -> Path:
    """
    Where the dialog opens: the first candidate that is a folder, or home.

    Parameters
    ----------
    *candidates : Path or None
        Folders in the order of preference (the work folder, the last one
        used).

    Returns
    -------
    Path
        An existing directory.
    """
    for candidate in candidates:
        if candidate is not None and Path(candidate).expanduser().is_dir():
            return Path(candidate).expanduser().resolve()
    return Path.home()


class FileDialog:
    """
    The file manager dialog of the app.

    Parameters
    ----------
    t : callable
        The app's translation function (text key to text).
    mode : {"folder", "open"}
        Take the folder shown, or the file clicked.
    directory : Path
        The folder shown first.
    on_choose : callable
        Called with the chosen path (a ``str``); may be a coroutine function.
        Returning ``False`` keeps the dialog open.
    suffixes : sequence of str, optional
        The files listed (mode ``open``).
    title : str, optional
        Title of the dialog.
    """

    def __init__(self, t: Callable[..., str], mode: str, directory: Path, on_choose: Callable[[str], Any],
                 suffixes: Sequence[str] = (), title: str = "") -> None:
        self.t = t
        self.mode = mode
        self.directory = directory
        self.on_choose = on_choose
        self.suffixes = tuple(suffixes)
        self.title = title
        self.dialog: Any = None
        self.path_input: Any = None

    def open(self) -> None:
        """Build and open the dialog."""
        with ui.dialog() as self.dialog, ui.card().classes("w-[40rem] gap-2").mark(f"file-dialog-{self.mode}"):
            ui.label(self.title or self.t("choose_folder" if self.mode == "folder" else "choose_file")).classes(
                "text-base font-medium")
            self.listing()
            with ui.row().classes("w-full items-end gap-2 no-wrap"):
                self.path_input = ui.input(self.t("path"), placeholder=self.t("path_example")).classes(
                    "grow").mark("file-path")
                self.path_input.on("keydown.enter", lambda: self._confirm(self.path_input.value))
                ui.button(self.t("choose_this_folder") if self.mode == "folder" else self.t("open"),
                          on_click=lambda: self._confirm(self.path_input.value)).props("no-caps").mark(
                    "file-confirm")
                ui.button(self.t("cancel_dialog"), on_click=self.dialog.close).props("flat no-caps")
        self.dialog.on_value_change(lambda e: None if e.value else self.dialog.delete())
        self.dialog.open()

    @ui.refreshable_method
    def listing(self) -> None:
        """Breadcrumb, *up*, folders and files of the current folder."""
        with ui.row().classes("items-center gap-0 flex-wrap").mark("file-breadcrumbs"):
            ui.button(icon="arrow_upward", on_click=lambda: self.go(self.directory.parent)).props(
                f'flat dense round size=sm aria-label="{self.t("folder_up")}"').mark("file-up")
            for crumb in breadcrumbs(self.directory):
                ui.button(crumb.name or str(crumb), on_click=lambda _, c=crumb: self.go(c)).props(
                    "flat dense no-caps size=sm").mark(f"file-crumb-{crumb}")
        folders, files = list_directory(self.directory, self.suffixes)
        # Dense rows: about ten entries in view, as in a file manager.
        with ui.scroll_area().classes("w-full h-72 border rounded"):
            for folder in folders:
                with ui.item(on_click=lambda _, f=folder: self.go(f)).props("dense").mark(
                        f"file-folder-{folder.name}"):
                    with ui.item_section().props("avatar").classes("min-w-0 pr-2"):
                        ui.icon("folder", color="amber-8", size="xs")
                    ui.item_section(folder.name)
            for file in files:
                with ui.item(on_click=lambda _, f=file: self._choose(str(f))).props("dense").mark(
                        f"file-file-{file.name}"):
                    with ui.item_section().props("avatar").classes("min-w-0 pr-2"):
                        ui.icon("description", color="blue-grey-6", size="xs")
                    ui.item_section(file.name)
            if not folders and not files:
                ui.label(self.t("folder_empty")).classes("text-xs text-gray-500 p-2")

    def go(self, directory: Path) -> None:
        """
        Show another folder.

        Parameters
        ----------
        directory : Path
            The folder; ignored if it cannot be listed.
        """
        if directory.is_dir():
            self.directory = directory
            self.listing.refresh()

    async def _confirm(self, typed: Optional[str]) -> None:
        """The confirm button: a typed path wins, else the folder shown (folder mode)."""
        typed = (typed or "").strip()
        if typed:
            await self._choose(str(Path(os.path.expandvars(typed)).expanduser()))
        elif self.mode == "folder":
            await self._choose(str(self.directory))

    async def _choose(self, path: str) -> None:
        """Hand the path on; the dialog closes when the caller accepted it."""
        outcome = self.on_choose(path)
        if hasattr(outcome, "__await__"):
            outcome = await outcome
        if outcome is not False and not getattr(self.dialog, "is_deleted", False):
            self.dialog.close()
