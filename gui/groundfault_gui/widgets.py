# groundfault_gui/widgets.py
"""
The widgets that show what the library returns: tables, figures, hints and
whole steps of a workflow (:class:`groundfault.api.Step`).

A table keeps the English column names of the library as the fields of its
rows; the headers and the codes in the cells are translated with
``groundfault.i18n`` into the language of the page, and the numbers are
formatted in the browser with the decimal separator of that language
(:func:`~groundfault_gui.formatting.number_formatter`). The rows are the
values of the frame unchanged -- the tests compare them with the library.
"""

import base64
import datetime as _dt
import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from nicegui import ui

from groundfault import i18n as gf_i18n
from groundfault.api import Figure, Message, Step, Table, Text

from .formatting import header_min_width, number_formatter

__all__ = ["LEVEL_STYLE", "column_defs", "figure", "grid", "grid_options", "header_text", "message", "rows",
           "step_view", "svg_source"]

#: Icon and colours of a hint per level.
LEVEL_STYLE = {
    "info": ("info", "bg-blue-50 text-blue-800"),
    "success": ("check_circle", "bg-green-50 text-green-800"),
    "warning": ("warning", "bg-amber-50 text-amber-800"),
    "error": ("error", "bg-red-50 text-red-800"),
}

#: Significant digits of a number in a table.
DIGITS = 4


def _cell(value: Any) -> Any:
    """A value of a frame as JSON: numbers as float or int, missing as None, times as text."""
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (complex, np.complexfloating)):
        return str(value)
    if isinstance(value, (pd.Timestamp, _dt.datetime, _dt.date)):
        return str(value)
    if value is pd.NaT:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value if isinstance(value, str) else str(value)


def rows(frame: pd.DataFrame, language: str) -> List[Dict[str, Any]]:
    """
    The rows of a frame for a grid: English column names as fields, codes in ``language``.

    Parameters
    ----------
    frame : pandas.DataFrame
        A table of the library (English column names and codes).
    language : {"de", "en"}
        Language of the codes in the cells (e.g. ``"satisfied"`` → ``"erfüllt"``).

    Returns
    -------
    list of dict
        One dict per row; numbers unchanged (None for NaN), codes translated.
    """
    frame = frame.reset_index(drop=True)
    shown = gf_i18n.localize(frame, language)
    shown.columns = list(frame.columns)                                  # the fields stay English
    return [{str(c): _cell(v) for c, v in zip(shown.columns, record)}
            for record in shown.itertuples(index=False, name=None)]


def header_text(label: str) -> str:
    """
    A column label as a grid header: it may wrap after an underscore.

    The column names of groundfault are words joined by underscores
    (``Fehlerwiderstand_Ohm``); a zero-width space after each underscore lets
    a narrow header wrap there instead of inside a word.

    Parameters
    ----------
    label : str
        The column label in the language of the page.

    Returns
    -------
    str
        The header; without the zero-width spaces it is ``label``.

    Examples
    --------
    >>> header_text("U_E_V").replace("\u200b", "")
    'U_E_V'
    """
    return label.replace("_", "_\u200b")


def column_defs(frame: pd.DataFrame, language: str, digits: int = DIGITS) -> List[Dict[str, Any]]:
    """
    Column definitions of a grid: headers in ``language``, numbers formatted in the browser.

    Parameters
    ----------
    frame : pandas.DataFrame
        The table.
    language : {"de", "en"}
        Language of the headers and of the decimal separator.
    digits : int, optional
        Significant digits of the numbers.

    Returns
    -------
    list of dict
        AG Grid column definitions; ``field`` is the English column name.
    """
    locale = "de-DE" if language == "de" else "en-US"
    out = []
    for column in frame.columns:
        header = str(gf_i18n.column_label(str(column), language))
        definition: Dict[str, Any] = {"field": str(column), "headerName": header_text(header), "sortable": True,
                                      "resizable": True, "minWidth": header_min_width(header)}
        dtype = frame[column].dtype
        if pd.api.types.is_bool_dtype(dtype):
            definition["cellDataType"] = "boolean"
        elif pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_complex_dtype(dtype):
            definition["type"] = "numericColumn"
            definition[":valueFormatter"] = number_formatter(locale, digits)
        else:                                                  # words, or numbers and words (an order and "I_H"):
            definition["cellDataType"] = False                 # shown as they are, the grid infers no kind
        out.append(definition)
    return out


def grid_options(frame: pd.DataFrame, language: str, no_rows: str = "–") -> Dict[str, Any]:
    """
    The options of a grid that shows ``frame``.

    Parameters
    ----------
    frame : pandas.DataFrame
        The table.
    language : {"de", "en"}
        Language of the page.
    no_rows : str, optional
        Text of an empty table.

    Returns
    -------
    dict
        AG Grid options.
    """
    return {
        "defaultColDef": {"flex": 1, "wrapHeaderText": True, "autoHeaderHeight": True},
        "columnDefs": column_defs(frame, language),
        "rowData": rows(frame, language),
        "rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True},
        "localeText": {"noRowsToShow": no_rows},
        "domLayout": "autoHeight" if len(frame) <= 15 else "normal",
    }


def grid(frame: pd.DataFrame, language: str, marker: Optional[str] = None, no_rows: str = "–") -> ui.aggrid:
    """
    A grid that shows a table of the library.

    Parameters
    ----------
    frame : pandas.DataFrame
        The table.
    language : {"de", "en"}
        Language of the page.
    marker : str, optional
        Marker of the grid (for the tests).
    no_rows : str, optional
        Text of an empty table.

    Returns
    -------
    ui.aggrid
        The grid.
    """
    # NiceGUI gives a grid a fixed height: a short table takes the height of its rows, a long one scrolls
    element = ui.aggrid(grid_options(frame, language, no_rows)).classes(
        "w-full " + ("h-96" if len(frame) > 15 else "h-auto"))
    return element.mark(marker) if marker else element


def message(item: Message, marker: Optional[str] = None) -> ui.row:
    """
    A hint as a coloured line with the icon of its level.

    Parameters
    ----------
    item : Message
        The hint.
    marker : str, optional
        Marker of the line.

    Returns
    -------
    ui.row
        The line.
    """
    icon, colours = LEVEL_STYLE[item.level]
    with ui.row().classes(f"w-full items-start gap-2 px-3 py-1 rounded no-wrap {colours}") as line:
        ui.icon(icon, size="xs").classes("mt-0.5")
        ui.label(item.text).classes("text-sm whitespace-pre-wrap")
    return line.mark(marker) if marker else line


def svg_source(text: str) -> str:
    """
    An SVG image as the source of an image element (a data URL).

    An image keeps the SVG of a Matplotlib figure apart from the page: its
    ids, styles and fonts cannot clash with those of other figures.

    Parameters
    ----------
    text : str
        The SVG text.

    Returns
    -------
    str
        ``data:image/svg+xml;base64,…``

    Examples
    --------
    >>> svg_source("<svg/>")
    'data:image/svg+xml;base64,PHN2Zy8+'
    """
    return "data:image/svg+xml;base64," + base64.b64encode(text.encode("utf-8")).decode("ascii")


def figure(item: Figure, marker: str) -> Optional[ui.element]:
    """
    A figure of a step: a Plotly figure, or the A4 figure of a report as an image.

    Parameters
    ----------
    item : Figure
        The figure (its ``figure`` is None where Plotly is missing).
    marker : str
        Marker of the element.

    Returns
    -------
    ui.element or None
        The element; None without a figure.
    """
    if item.figure is None:
        return None
    if item.kind == "svg":
        return ui.image(svg_source(item.figure)).classes("gf-figure w-full").mark(marker)
    return ui.plotly(item.figure).classes("gf-plot").mark(marker)


def step_view(step: Step, language: str, marker: str, no_rows: str = "–") -> None:
    """
    Show a step: its texts, hints, tables and figures in the order of the notebook.

    Every element is marked ``<marker>-<kind>-<name>`` (tables and figures by
    their name, texts and hints by their position), so that a test finds it.

    Parameters
    ----------
    step : Step
        The step.
    language : {"de", "en"}
        Language of the page.
    marker : str
        Prefix of the markers.
    no_rows : str, optional
        Text of an empty table.
    """
    if step.skipped:
        message(Message("info", step.skipped), marker=f"{marker}-skipped")
        return
    for i, item in enumerate(step.items):
        if isinstance(item, Text):
            if item.kind == "plain":
                ui.label(item.text).classes("gf-plain w-full").mark(f"{marker}-text-{i}")
            else:
                ui.markdown(item.text).classes("w-full").mark(f"{marker}-text-{i}")
        elif isinstance(item, Message):
            message(item, marker=f"{marker}-message-{i}")
        elif isinstance(item, Table):
            if item.caption:
                ui.label(item.caption).classes("text-sm font-medium text-gray-800 mt-2")
            grid(item.frame, language, marker=f"{marker}-table-{item.name}", no_rows=no_rows)
        elif isinstance(item, Figure):
            if item.caption:
                ui.label(item.caption).classes("text-sm font-medium text-gray-800 mt-2")
            figure(item, f"{marker}-figure-{item.name}")
