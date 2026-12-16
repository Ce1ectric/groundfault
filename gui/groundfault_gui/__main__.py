# groundfault_gui/__main__.py
"""
``python -m groundfault_gui`` -- start the GUI.

Browser mode is the default: NiceGUI serves the app on ``127.0.0.1`` and opens
it in the default browser, so it runs wherever Python runs. ``--native`` opens
a desktop window through pywebview instead (``pip install
"groundfault-gui[native]"``). Listening on another interface (``--host
0.0.0.0``) is possible but deliberately not the default: the app has no login,
and every visitor could read the measurement data of the work folder.

The options are parsed into a :class:`LaunchOptions` first, so the command
line is testable without starting a server.
"""

import argparse
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from .app import DEFAULT_DEMO_FOLDER, AppOptions, run_app
from .i18n import LANGUAGES

logger = logging.getLogger(__name__)

__all__ = ["LaunchOptions", "main", "parse_options"]


@dataclass(frozen=True)
class LaunchOptions:
    """
    The parsed command line.

    Attributes
    ----------
    native : bool
        Desktop window instead of a browser.
    host : str
        Interface to listen on.
    port : int, optional
        Port; chosen automatically when omitted.
    open_browser : bool
        Open the default browser (browser mode only).
    demo : bool
        Create the demo campaign (in ``app.demo_folder``) and start with it.
    app : AppOptions
        What the app starts with.
    """

    native: bool = False
    host: str = "127.0.0.1"
    port: Optional[int] = None
    open_browser: bool = True
    demo: bool = False
    app: AppOptions = field(default_factory=AppOptions)


def _parser() -> argparse.ArgumentParser:
    """The argument parser."""
    parser = argparse.ArgumentParser(
        prog="groundfault-gui",
        description="Start the groundfault GUI (browser mode unless --native).",
    )
    parser.add_argument("--native", action="store_true",
                        help="open a desktop window (needs groundfault-gui[native])")
    parser.add_argument("--host", default="127.0.0.1",
                        help="interface to listen on (default 127.0.0.1: this computer only)")
    parser.add_argument("--port", type=int, default=None, help="port (default 8080, a free one with --native)")
    parser.add_argument("--no-browser", dest="open_browser", action="store_false",
                        help="do not open a browser (browser mode)")
    parser.add_argument("--lang", choices=LANGUAGES, default=LANGUAGES[0], help="interface language")
    parser.add_argument("--folder", default=None, help="start with this work folder")
    parser.add_argument("--demo", action="store_true",
                        help="create the demo campaign (in --demo-folder) and start with it")
    parser.add_argument("--demo-folder", default=None,
                        help=f"folder of the demo campaign (default {DEFAULT_DEMO_FOLDER})")
    return parser


def parse_options(argv: Optional[List[str]] = None) -> LaunchOptions:
    """
    Parse the command line.

    Parameters
    ----------
    argv : list of str, optional
        Arguments without the program name; default ``sys.argv[1:]``.

    Returns
    -------
    LaunchOptions
        The options.

    Raises
    ------
    SystemExit
        For invalid arguments (argparse prints the usage), or ``--folder``
        together with ``--demo``.
    """
    parser = _parser()
    args = parser.parse_args(argv)
    if args.folder and args.demo:
        parser.error("--folder and --demo exclude each other")
    return LaunchOptions(
        native=args.native,
        host=args.host,
        port=args.port,
        open_browser=args.open_browser,
        demo=args.demo,
        app=AppOptions(language=args.lang, folder=args.folder, demo_folder=args.demo_folder),
    )


def main(argv: Optional[List[str]] = None) -> None:
    """
    Start the GUI and serve it until the window or the server is closed.

    Parameters
    ----------
    argv : list of str, optional
        Arguments without the program name; default ``sys.argv[1:]``.
    """
    options = parse_options(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app_options = options.app
    if options.demo:
        from dataclasses import replace

        from groundfault.api import Workspace

        folder = Path(app_options.demo_folder or DEFAULT_DEMO_FOLDER).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        workspace = Workspace.demo(folder, layout=app_options.language)
        app_options = replace(app_options, folder=str(workspace.folder))
    logger.info("starting groundfault GUI (%s mode)", "native" if options.native else "browser")
    run_app(app_options, native=options.native, host=options.host, port=options.port,
            open_browser=options.open_browser)


# NiceGUI's native mode starts helper processes with the "spawn" method; they import this module as
# ``__mp_main__`` and must not start a second server.
if __name__ == "__main__":
    main()
