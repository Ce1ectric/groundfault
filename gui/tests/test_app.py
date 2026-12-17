# gui/tests/test_app.py
"""
The NiceGUI app, driven by NiceGUI's simulated ``User`` (no browser): the start
page, opening a work folder and the demo, the recordings of a campaign, the
appearance and the language.

Every number the GUI shows is compared with the library: the rows of a grid
are the rows of the library's frame (``widgets.rows``), the headers its
column labels in the language of the page.
"""

from pathlib import Path

import pytest
from nicegui.testing import User

from groundfault import i18n as gf_i18n
from groundfault.api import Workspace
from groundfault_gui.app import AppOptions, build_app
from groundfault_gui.widgets import header_text, rows

pytestmark = pytest.mark.anyio

#: A job ends within this many retries of 0.1 s (30 s on a loaded machine).
JOB_RETRIES = 300


def _element(user: User, marker: str):
    elements = user.find(marker=marker).elements
    assert len(elements) == 1, (marker, len(elements))
    return next(iter(elements))


async def _start(user: User, **options):
    pages = build_app(AppOptions(**options))
    await user.open("/")
    return pages


async def test_the_start_page_offers_a_work_folder_and_the_demo(user: User):
    await _start(user)
    await user.should_see("Erdschlussversuche auswerten")
    for marker in ("folder-path", "folder-open", "folder-browse", "demo-folder", "demo-create", "lang", "theme"):
        await user.should_see(marker=marker)
    await user.should_not_see(marker="tabs")


async def test_the_demo_is_created_and_opened_with_its_recordings(user: User, tmp_path):
    pages = await _start(user, demo_folder=str(tmp_path / "demo"))
    user.find(marker="demo-create").click()
    await user.should_see(marker="recordings", retries=JOB_RETRIES)
    page = pages[-1]
    assert page.workspace.folder == (tmp_path / "demo").resolve()
    assert page.campaign == "2026-01-15_Demo"
    grid = _element(user, "recordings")
    library = Workspace(tmp_path / "demo").recordings("2026-01-15_Demo")
    shown = [c["field"] for c in grid.options["columnDefs"]]
    assert grid.options["rowData"] == rows(library[shown], "de")
    headers = [c["headerName"].replace("\u200b", "") for c in grid.options["columnDefs"]]
    assert headers == [header_text(gf_i18n.column_label(c, "de")).replace("\u200b", "") for c in shown]
    assert "Fehlerwiderstand in Ω" in headers and "Dauer in s" in headers     # the unit in words
    await user.should_see("demo")


async def test_a_typed_work_folder_opens(user: User, demo_folder):
    pages = await _start(user)
    user.find(marker="folder-path").type(str(demo_folder))
    user.find(marker="folder-open").click()
    await user.should_see(marker="recordings", retries=JOB_RETRIES)
    assert pages[-1].workspace.folder == Path(demo_folder)


async def test_a_missing_folder_is_reported_and_the_start_page_stays(user: User, tmp_path):
    await _start(user)
    user.find(marker="folder-path").type(str(tmp_path / "missing"))
    user.find(marker="folder-open").click()
    await user.should_see("Ordner nicht gefunden")
    await user.should_see(marker="demo-create")


async def test_the_folder_dialog_takes_the_folder_shown(user: User, demo_folder):
    pages = await _start(user)
    user.find(marker="folder-browse").click()
    await user.should_see(marker="file-dialog-folder")
    user.find(marker="file-path").type(str(demo_folder))
    user.find(marker="file-confirm").click()
    await user.should_see(marker="recordings", retries=JOB_RETRIES)
    assert pages[-1].workspace.folder == Path(demo_folder)


async def test_a_work_folder_given_at_the_start_opens_at_once(user: User, demo_folder):
    await _start(user, folder=str(demo_folder))
    await user.should_see(marker="tabs")
    await user.should_see(marker="campaign")
    await user.should_see(marker="recordings", retries=JOB_RETRIES)


async def test_closing_the_work_folder_returns_to_the_start_page(user: User, demo_folder):
    pages = await _start(user, folder=str(demo_folder))
    await user.should_see(marker="tabs")
    user.find(marker="close_folder").click()
    await user.should_see(marker="demo-create")
    assert pages[-1].workspace is None


async def test_an_empty_work_folder_says_that_it_holds_no_campaign(user: User, tmp_path):
    await _start(user, folder=str(tmp_path))
    await user.should_see(marker="no-campaigns")


async def test_the_language_switch_translates_the_page_and_the_tables(user: User, demo_folder):
    pages = await _start(user)
    user.find(marker="folder-path").type(str(demo_folder))
    user.find(marker="folder-open").click()
    await user.should_see(marker="recordings", retries=JOB_RETRIES)
    user.find(marker="lang").click()                 # the toggle's options are DE and EN
    pages[-1]._set_language("en")
    await user.should_see("Recordings")
    grid = _element(user, "recordings")
    shown = [c["field"] for c in grid.options["columnDefs"]]
    assert [c["headerName"].replace("\u200b", "") for c in grid.options["columnDefs"]] == \
        [header_text(gf_i18n.column_label(c, "en")).replace("\u200b", "") for c in shown]
    library = Workspace(demo_folder).recordings("2026-01-15_Demo")
    assert grid.options["rowData"] == rows(library[shown], "en")


async def test_the_appearance_menu_switches_to_dark_and_back(user: User):
    pages = await _start(user)
    page = pages[-1]
    user.find(marker="theme").click()
    user.find(marker="theme-dark").click()
    assert page.dark_mode.value is True and page.theme == "dark"
    user.find(marker="theme-light").click()
    assert page.dark_mode.value is False
    user.find(marker="theme-auto").click()
    assert page.dark_mode.value is None


async def test_the_page_has_the_look_of_the_family(user: User):
    """The colours, the page layout and the dark rules of groundinsight-gui (kept in step by hand)."""
    await _start(user)
    head = user._client.head_html
    assert "#f6f6f4" in head and ".gf-toolbar" in head and ".body--dark" in head
    assert "js-plotly-plot" in head                  # the figures follow the appearance
    toolbar = _element(user, "toolbar")
    assert {"bg-white", "shadow-sm", "px-4", "py-2"} <= set(toolbar.classes)


async def test_the_demo_campaign_is_chosen_where_the_work_folder_has_it(user: User, tmp_path):
    """A later campaign beside the demo: the page still starts in the demo campaign, with the forms filled."""
    folder = Workspace.demo(tmp_path, layout="en").folder
    (folder / "campaigns" / "2026-03-10_Other" / "raw").mkdir(parents=True)
    pages = await _start(user, folder=str(folder))
    await user.should_see(marker="tab-measurement")
    page = pages[-1]
    assert page.workspace.campaigns()[-1] == "2026-03-10_Other" and page.campaign == "2026-01-15_Demo"
    assert _element(user, "measurement-form-file").value == "raw/SUB/SUB_0_10_000kHz.cfg"


async def test_open_without_a_path_says_what_is_missing(user: User):
    await _start(user)
    user.find(marker="folder-open").click()
    await user.should_see("Bitte einen Ordner angeben")
    await user.should_not_see(marker="tabs")
