# groundfault_gui/__init__.py
"""
groundfault-gui -- the desktop and browser front end of groundfault.

Every function of the notebooks without a notebook, with the look and feel of
groundinsight-gui. The GUI calls the service layer of the library
(``groundfault.api``) and computes nothing of its own; it runs on this
computer only (``127.0.0.1``) and reads the campaign folders where they are.

Start it with ``groundfault-gui`` or ``python -m groundfault_gui``.
"""

__version__ = "3.9.0"
"""Version of the GUI: always that of the library it is released with."""

__all__ = ["__version__"]
