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


@pytest.fixture
def anyio_backend():
    """Run the async GUI tests on asyncio, NiceGUI's event loop."""
    return "asyncio"


@pytest.fixture(scope="session")
def demo_folder(tmp_path_factory):
    """A work folder with the demo campaign (English layout)."""
    from groundfault.api import Workspace

    return Workspace.demo(tmp_path_factory.mktemp("demo"), layout="en").folder
