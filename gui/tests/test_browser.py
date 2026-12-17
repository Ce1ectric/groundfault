# gui/tests/test_browser.py
"""
The app in a real browser: what the simulated ``User`` cannot see.

The app runs as ``python -m groundfault_gui`` in a subprocess with a demo
work folder (German layout); Playwright drives Chromium against it. Checked
here: that every tab draws, that Plotly draws its figures and follows the
dark appearance, that the A4 figures of the report arrive as images, that a
table covers nothing, that a wrong entry is shown at its field, that a narrow
window keeps the page within its width, that the look is the one of
groundinsight-gui -- and that the browser reports no error on any of these
pages and keeps its connection: a page loaded again would have lost what was
entered.

Screenshots go to ``tests/screens/`` for review (``TESTPLAN.md`` lists
them). Where reference images for this platform exist
(``tests/screens/reference/<platform>/``), each screenshot is compared with
its reference: the mean difference per pixel must stay below
:data:`MAX_MEAN_DIFFERENCE`. Without a reference the comparison is skipped;
``GROUNDFAULT_GUI_UPDATE_SCREENS=1`` writes the references.

The tests are skipped when Playwright or its Chromium is not installed
(``python -m playwright install chromium``); ``GROUNDFAULT_GUI_CHROMIUM``
names another Chromium. The comparison with groundinsight-gui runs where
``GROUNDFAULT_GUI_GROUNDINSIGHT`` names a Python with groundinsight-gui.
"""

import contextlib
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

pytestmark = pytest.mark.browser

GUI_ROOT = Path(__file__).resolve().parents[1]
SCREENS = Path(__file__).resolve().parent / "screens"
REFERENCES = SCREENS / "reference" / sys.platform

#: Mean absolute difference per pixel and channel (0..255) a screenshot may have from its reference.
MAX_MEAN_DIFFERENCE = 6.0

VIEWPORT = {"width": 1440, "height": 900}

#: A workflow of the demo ends within this time in ms (a loaded machine included).
RUN_TIMEOUT = 120_000

#: The tabs as the German page names them.
TABS = {"recordings": "Aufzeichnungen", "measurement": "Messung", "campaign": "Kampagne",
        "without_fault": "Ohne Erdschluss", "network_model": "Netzmodell", "evolving": "Doppelerdschluss"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def _serve(arguments, log_path: Path, python: str = sys.executable):
    """Run ``python -m <arguments>`` with a free port; the URL once the app answers."""
    port = _free_port()
    # The app's output goes to a file: an unread pipe fills up and blocks it.
    log = log_path.open("w", encoding="utf-8")
    # NiceGUI starts in its screen-test mode when it sees pytest's variables.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "NICEGUI_"))}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(GUI_ROOT), env.get("PYTHONPATH")]))
    # The app runs with the Matplotlib backend of the platform, as a user starts it: its jobs must draw without a
    # window by themselves (a window backend, as on macOS, makes figures in the main thread only).
    env.pop("MPLBACKEND", None)
    process = subprocess.Popen([python, "-m", *arguments, "--port", str(port), "--no-browser"],
                               env=env, stdout=log, stderr=subprocess.STDOUT, text=True)
    url = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(300):
            try:
                urllib.request.urlopen(url, timeout=1)
                break
            except OSError:
                if process.poll() is not None:
                    log.close()
                    pytest.fail(f"the app exited: {log_path.read_text(encoding='utf-8')}")
                time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)
        log.close()


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The app on a free port with the demo work folder; each page load opens a fresh session."""
    from groundfault.api import Workspace

    folder = Workspace.demo(tmp_path_factory.mktemp("work"), layout="de").folder
    with _serve(["groundfault_gui", "--folder", str(folder)], tmp_path_factory.mktemp("app") / "app.log") as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        chromium = os.environ.get("GROUNDFAULT_GUI_CHROMIUM")
        try:
            instance = p.chromium.launch(**({"executable_path": chromium, "args": ["--headless", "--no-sandbox"]}
                                            if chromium else {}))
        except Exception as exc:  # noqa: BLE001 -- any launch failure means no usable browser
            pytest.skip(f"Chromium is not available: {exc}")
        yield instance
        instance.close()


@pytest.fixture
def page(browser, server):
    context = browser.new_context(viewport=VIEWPORT, locale="de-DE")
    page = context.new_page()
    page.errors, sockets = [], []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.on("console", lambda m: page.errors.append(m.text) if m.type == "error" else None)
    page.on("websocket", sockets.append)
    page.goto(server)
    page.get_by_role("tab", name=TABS["recordings"], exact=True).wait_for()
    page.wait_for_function("window.did_handshake === true")
    # from here on the page keeps its document and its connection
    page.on("framenavigated", lambda f: page.errors.append(f"loaded again: {f.url}") if f == page.main_frame else None)
    page.on("websocket", lambda _: page.errors.append("connected again"))
    for socket_ in sockets:
        socket_.on("close", lambda _: page.errors.append("connection closed"))
    yield page
    context.close()


def _screenshot(page, name: str) -> None:
    """Save a screenshot and compare it with this platform's reference."""
    SCREENS.mkdir(exist_ok=True)
    path = SCREENS / f"{name}.png"
    page.wait_for_timeout(400)
    page.screenshot(path=str(path))
    reference = REFERENCES / f"{name}.png"
    if os.environ.get("GROUNDFAULT_GUI_UPDATE_SCREENS"):
        REFERENCES.mkdir(parents=True, exist_ok=True)
        reference.write_bytes(path.read_bytes())
        return
    if not reference.exists():
        return
    from PIL import Image, ImageChops, ImageStat

    shot, ref = Image.open(path).convert("RGB"), Image.open(reference).convert("RGB")
    assert shot.size == ref.size, (name, shot.size, ref.size)
    mean = sum(ImageStat.Stat(ImageChops.difference(shot, ref)).mean) / 3
    assert mean < MAX_MEAN_DIFFERENCE, f"{name}: mean difference {mean:.2f} from the reference"


def _tab(page, key: str):
    """Show a tab; its panel."""
    page.get_by_role("tab", name=TABS[key], exact=True).click()
    panel = page.locator(f".gf-panel-{key}")
    panel.wait_for()
    return panel


def _run(page, key: str, last: str):
    """Run the ticked steps of a workflow with its demo values; wait for the result of step ``last``."""
    panel = _tab(page, key)
    panel.get_by_role("button", name="Ausführen").click()
    panel.locator(f".gf-step-{last}").wait_for(timeout=RUN_TIMEOUT)
    return panel


def _covers_nothing(panel):
    """Every table of the panel takes the height its rows need: what follows it is not covered."""
    heights = panel.locator(".nicegui-aggrid").evaluate_all(
        "grids => grids.map(g => [g.querySelector('.ag-root-wrapper').offsetHeight, g.offsetHeight])")
    assert heights and all(inner <= outer + 1 for inner, outer in heights), heights


def _open_step(panel, key: str):
    """Open the result of a step (it is drawn when it is opened); the step."""
    step = panel.locator(f".gf-step-{key}")
    step.locator(".q-item").first.click()
    step.locator(".q-expansion-item__content").wait_for()
    return step


def test_every_tab_draws_without_errors(page):
    for key in TABS:
        panel = _tab(page, key)
        if key == "recordings":
            panel.locator(".ag-row").first.wait_for()
            _covers_nothing(panel)
        else:
            panel.get_by_role("button", name="Ausführen").wait_for()
            panel.get_by_text("Messdaten", exact=True).first.wait_for()      # the first group of every form
        _screenshot(page, f"tab_{key}")
    assert page.errors == []


def test_the_start_page_after_closing_the_folder(page):
    page.get_by_role("button", name="Arbeitsordner schließen").click()
    page.get_by_role("button", name="Demo anlegen und öffnen").wait_for()
    _screenshot(page, "start_page")
    assert page.errors == []


def test_a_measurement_draws_its_figures_and_follows_the_dark_appearance(page):
    panel = _run(page, "measurement", "transformer_node")
    shown = panel.locator(".gf-step-fault_current")           # open: the last step that had work to do
    shown.locator(".js-plotly-plot .main-svg").first.wait_for()
    shown.locator(".ag-row").first.wait_for()
    _covers_nothing(shown)
    assert panel.locator(".gf-step-rms_trend .js-plotly-plot").count() == 0    # closed: not drawn
    step = _open_step(panel, "rms_trend")
    step.locator(".js-plotly-plot .main-svg").first.wait_for()
    step.scroll_into_view_if_needed()
    _screenshot(page, "measurement_light")
    font = "document.querySelector('.gf-panel-measurement .js-plotly-plot')._fullLayout.font.color"
    light = page.evaluate(font)
    page.get_by_role("button", name="Erscheinungsbild").click()
    page.get_by_text("Dunkel", exact=True).click()
    page.wait_for_function(f"{font} !== {light!r}", timeout=10_000)
    assert page.evaluate(font) == "#e3e8ee"
    _screenshot(page, "measurement_dark")
    assert page.errors == []


def test_the_report_figures_of_a_double_earth_fault_arrive_as_images(page):
    panel = _run(page, "evolving", "evaluate")
    for key in ("stages", "reconstruct"):                      # "evaluate" is open
        _open_step(panel, key)
    images = panel.locator(".gf-figure img")
    images.nth(2).wait_for()
    assert panel.locator(".gf-figure").count() == 3                       # stages, current, ratio
    for i in range(3):                                         # an image loads when it comes into view
        images.nth(i).scroll_into_view_if_needed()
        page.wait_for_function("i => i.complete && i.naturalWidth > 0", arg=images.nth(i).element_handle(),
                               timeout=10_000)
    panel.locator(".gf-step-stages").scroll_into_view_if_needed()
    _screenshot(page, "evolving_figures")
    _covers_nothing(panel)
    assert page.errors == []


def test_a_wrong_entry_is_shown_at_its_field(page):
    panel = _tab(page, "measurement")
    field = panel.get_by_label("Zusatzimpedanz Z_F in Ω", exact=True)
    field.fill("abc")
    panel.get_by_role("button", name="Ausführen").click()
    panel.get_by_text("Zahl erwartet").wait_for()
    _screenshot(page, "field_error")
    assert page.errors == []


def test_the_help_of_a_field_appears_when_the_mouse_points_at_it(page):
    panel = _tab(page, "measurement")
    panel.get_by_label("Zusatzimpedanz Z_F in Ω", exact=True).hover()
    tip = page.locator(".q-tooltip")
    tip.wait_for()
    text = tip.inner_text()
    assert "Fehlerzweig" in text and "Name im Notebook: z_fault" in text      # in words, in the page's language
    box, field = tip.bounding_box(), panel.get_by_label("Zusatzimpedanz Z_F in Ω", exact=True).bounding_box()
    assert box["y"] + box["height"] <= field["y"] + 1                           # above the field: a choice opens below
    _screenshot(page, "field_help")
    assert page.errors == []


def test_typed_ranges_lists_and_table_rows_reach_the_evaluation(page):
    """Two numbers for a range, values with semicolons and a row added to a table -- typed in the browser, used by
    the run."""
    panel = _tab(page, "measurement")
    box = panel.locator(".gf-box", has_text="Stationärer Bereich in s")
    box.get_by_label("von", exact=True).fill("2,7")
    box.get_by_label("bis", exact=True).fill("4,3")
    panel.get_by_label("Grenzwerte des Reststroms in A", exact=True).fill("60; 90,5")
    panel.get_by_text("Netzqualität (PQ-Messung)", exact=True).first.click()   # a closed group opens on a click
    table = panel.locator(".gf-box", has_text="Faktor nach Dauer der PQ-Messung")
    table.get_by_role("button", name="Zeile hinzufügen").click()
    table.get_by_label("Mindestdauer in Tagen", exact=True).fill("7")
    table.get_by_label("Faktor", exact=True).fill("1,1")
    steps = panel.locator(".gf-steps")
    assert steps.evaluate("e => getComputedStyle(e).display") == "grid"         # the steps in rows and columns
    panel.get_by_role("button", name="Keine", exact=True).click()
    for number in (0, 3):                                                       # "open" and "evaluate"
        steps.locator(".q-checkbox").nth(number).click()
    panel.get_by_role("button", name="Ausführen").click()
    step = panel.locator(".gf-step-evaluate")
    step.wait_for(timeout=RUN_TIMEOUT)
    assert step.locator(".q-item .q-icon", has_text="error").count() == 0      # it ran with what was typed
    _open_step(panel, "evaluate") if step.locator(".q-expansion-item__content").count() == 0 else None
    step.locator(".ag-row").first.wait_for()
    _screenshot(page, "typed_values")
    assert page.errors == []


def test_a_narrow_window_keeps_the_page_within_its_width(page):
    page.set_viewport_size({"width": 700, "height": 900})
    _tab(page, "measurement")
    page.wait_for_timeout(500)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    _screenshot(page, "narrow_measurement")
    assert page.errors == []


#: The computed styles that the GUIs of the ground family share: page, toolbar, title, buttons, language toggle
#: and tabs (``prefix`` is "gi" for groundinsight-gui, "gf" for this app).
LOOK = """(prefix) => {
  const style = (element, names) => {
    if (!element) return null;
    const computed = getComputedStyle(element);
    const out = {height: Math.round(element.getBoundingClientRect().height)};
    for (const name of names) out[name] = computed.getPropertyValue(name);
    return out;
  };
  const toolbar = document.querySelector("." + prefix + "-toolbar");
  const tabs = document.querySelector("." + prefix + "-tabs");
  return {
    page: style(document.body, ["background-color", "color", "font-family", "font-size", "--q-primary"]),
    toolbar: style(toolbar, ["background-color", "box-shadow", "padding-top", "padding-left", "gap"]),
    title: style(toolbar.querySelector(".text-lg"), ["font-size", "font-weight", "letter-spacing", "color"]),
    subtitle: style(toolbar.querySelector(".text-sm"), ["font-size", "color"]),
    button: style(toolbar.querySelector(".q-btn--flat"), ["color", "width"]),
    language: style(toolbar.querySelector(".q-btn-toggle .bg-primary"), ["background-color", "color"]),
    tabs: style(tabs, ["background-color", "color"]),
    tab: style(tabs.querySelector(".q-tab"), ["font-size", "font-weight", "text-transform", "padding-left"]),
  };
}"""


#: No colour is changing any more (Quasar fades colours in).
SETTLED = "document.getAnimations().every(a => !(a instanceof CSSTransition) || a.playState !== 'running')"


def _look(browser, url: str, prefix: str):
    """The shared styles of an app, light and dark."""
    context = browser.new_context(viewport=VIEWPORT, locale="de-DE")
    page = context.new_page()
    page.goto(url)
    page.wait_for_function("window.did_handshake === true")
    page.locator(f".{prefix}-tabs .q-tab").first.wait_for()
    page.wait_for_function(SETTLED)
    light = page.evaluate(LOOK, prefix)
    page.get_by_role("button", name="Erscheinungsbild").click()
    page.get_by_text("Dunkel", exact=True).click()
    page.wait_for_function("document.body.classList.contains('body--dark')")
    page.keyboard.press("Escape")                              # the menu closes
    page.wait_for_function(SETTLED)
    dark = page.evaluate(LOOK, prefix)
    context.close()
    return light, dark


def test_the_look_is_the_one_of_groundinsight(browser, server, tmp_path):
    """Both apps side by side in one browser, the same window: the same page, toolbar, buttons and tabs.

    Runs where ``GROUNDFAULT_GUI_GROUNDINSIGHT`` names a Python with groundinsight-gui; its example network
    shows its tabs.
    """
    python = os.environ.get("GROUNDFAULT_GUI_GROUNDINSIGHT")
    if not python:
        pytest.skip("GROUNDFAULT_GUI_GROUNDINSIGHT names no Python with groundinsight-gui")
    with _serve(["groundinsight_gui", "--example", "quickstart", "--lang", "de"], tmp_path / "groundinsight.log",
                python) as url:
        family = _look(browser, url, "gi")
    ours = _look(browser, server, "gf")
    differences = [(mode, part, name, value, (ours[i][part] or {}).get(name))
                   for i, mode in enumerate(("light", "dark")) for part, values in family[i].items()
                   for name, value in (values or {}).items() if (ours[i][part] or {}).get(name) != value]
    assert differences == []
