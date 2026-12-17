# gui/tests/conftest.py
"""
Shared fixtures of the GUI tests.

The NiceGUI ``user`` fixture is asynchronous; anyio's pytest plugin (installed
with NiceGUI's dependencies) runs the tests marked ``anyio`` on the backend
this fixture names. The demo work folder is created once per test run: every
test that needs measurements reads it, none changes it.
"""

import matplotlib
import pytest

matplotlib.use("Agg")

# Loading the font manager builds Matplotlib's font cache where the computer has none yet (a fresh CI runner; up to
# a minute on macOS). Done here, once, so that no test waits for it inside the time it gives a job.
import matplotlib.font_manager  # noqa: E402,F401


@pytest.fixture
def anyio_backend():
    """Run the async GUI tests on asyncio, NiceGUI's event loop."""
    return "asyncio"


@pytest.fixture(scope="session")
def demo_folder(tmp_path_factory):
    """A work folder with the demo campaign (English layout)."""
    from groundfault.api import Workspace

    return Workspace.demo(tmp_path_factory.mktemp("demo"), layout="en").folder
