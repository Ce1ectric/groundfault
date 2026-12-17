# -*- coding: utf-8 -*-
"""Pictures of the GUI for the documentation, taken with the demo work folder (no measurement data).

Usage::

    python docs/scripts/make_gui_screens.py [--out docs/assets] [--chromium PATH]

Starts ``groundfault-gui`` with the demo campaign (English layout and page) on a free port of this computer, opens it
in Chromium through Playwright and saves ``gui_measurement.png``: the measurement tab with the settings of the demo
and the steps to run. Needs the GUI (``pip install -e ./gui``) and Playwright with its Chromium
(``python -m playwright install chromium``); ``--chromium`` or ``GROUNDFAULT_GUI_CHROMIUM`` names another Chromium.
"""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))

VIEWPORT = {"width": 1440, "height": 900}
#: Pixels per CSS pixel: sharp on screens with a high resolution.
SCALE = 2


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for(url: str, app: subprocess.Popen, log_path: str) -> None:
    """Return once the app answers; stop if it exits."""
    for _ in range(600):
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except OSError:
            if app.poll() is not None:
                raise SystemExit("the app exited, see " + log_path)
            time.sleep(0.1)
    raise SystemExit("the app does not answer, see " + log_path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "assets"))
    ap.add_argument("--chromium", default=os.environ.get("GROUNDFAULT_GUI_CHROMIUM"),
                    help="Chromium executable instead of the one of Playwright")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    from groundfault.api import Workspace

    os.makedirs(a.out, exist_ok=True)
    folder = Workspace.demo(os.path.join(tempfile.mkdtemp(), "groundfault-demo"), layout="en").folder
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "NICEGUI_"))}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [os.path.join(ROOT, "gui"), os.path.join(ROOT, "src"),
                                                      env.get("PYTHONPATH")]))
    env["MPLBACKEND"] = "Agg"
    log_path = os.path.join(tempfile.mkdtemp(), "app.log")
    with open(log_path, "w", encoding="utf-8") as log:            # an unread pipe would fill up and block the app
        app = subprocess.Popen([sys.executable, "-m", "groundfault_gui", "--folder", str(folder), "--lang", "en",
                                "--port", str(port), "--no-browser"],
                               env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            url = "http://127.0.0.1:%d/" % port
            _wait_for(url, app, log_path)
            with sync_playwright() as p:
                options = dict(executable_path=a.chromium, args=["--headless", "--no-sandbox"]) if a.chromium else {}
                browser = p.chromium.launch(**options)
                page = browser.new_context(viewport=VIEWPORT, device_scale_factor=SCALE, locale="en-GB").new_page()
                page.goto(url)
                page.wait_for_function("window.did_handshake === true")
                page.get_by_role("tab", name="Measurement", exact=True).click()
                panel = page.locator(".gf-panel-measurement")
                panel.get_by_role("button", name="Run").wait_for()
                panel.get_by_text("More settings").first.wait_for()
                page.wait_for_timeout(500)                          # fonts and the last layout
                path = os.path.join(a.out, "gui_measurement.png")
                page.screenshot(path=path)
                browser.close()
            print(path)
        finally:
            app.terminate()
            app.wait(timeout=10)


if __name__ == "__main__":
    main()
