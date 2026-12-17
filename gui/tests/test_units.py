# gui/tests/test_units.py
"""
The pure functions of the GUI: number formatting and parsing, the listing of
the file dialog, the command line, the texts in both languages, the rows and
columns of a grid -- and the examples of their docstrings.
"""

import doctest
import importlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from groundfault_gui.__main__ import parse_options
from groundfault_gui.files import breadcrumbs, list_directory, start_directory
from groundfault_gui.formatting import DASH, format_number, header_min_width, parse_number
from groundfault_gui.i18n import STRINGS, missing_keys, text
from groundfault_gui.widgets import column_defs, rows


@pytest.mark.parametrize("module", ["groundfault_gui.formatting", "groundfault_gui.files", "groundfault_gui.forms",
                                    "groundfault_gui.i18n",
                                    "groundfault_gui.widgets"])
def test_the_examples_of_the_docstrings(module):
    result = doctest.testmod(importlib.import_module(module))
    assert result.failed == 0 and result.attempted > 0


def test_numbers_in_both_languages():
    assert format_number(0.0373, "de") == "0,0373"
    assert format_number(1234.5678, "en") == "1235"
    assert format_number(float("nan"), "de") == DASH
    assert format_number(True, "de") == DASH


@pytest.mark.parametrize("typed, value", [("0,8", 0.8), ("1e3", 1000.0), (" 2.5 ", 2.5), (3, 3.0)])
def test_typed_numbers(typed, value):
    assert parse_number(typed) == value


@pytest.mark.parametrize("typed", ["", "1,000.5", "x", None, True, "inf"])
def test_typed_text_that_is_no_number(typed):
    with pytest.raises(ValueError):
        parse_number(typed)


def test_a_column_of_numbers_and_words_is_shown_as_it_is():
    """The grid would take the kind of a column from its first row and call a word in it an invalid number."""
    frame = pd.DataFrame({"order": [5, 7, "I_H"], "name": ["a", "b", "c"], "I_A": [1.0, 2.0, 3.0]})
    defs = {d["field"]: d for d in column_defs(frame, "de")}
    assert defs["order"]["cellDataType"] is False and defs["name"]["cellDataType"] is False
    assert "cellDataType" not in defs["I_A"] and defs["I_A"]["type"] == "numericColumn"
    assert [r["order"] for r in rows(frame, "de")] == [5, 7, "I_H"]


def test_headers_keep_their_longest_word():
    assert header_min_width("Berührungsspannung_V") == 8 * len("Berührungsspannung") + 40


def test_the_listing_of_a_folder(tmp_path):
    (tmp_path / "b.cfg").write_text("")
    (tmp_path / "A.MAT").write_text("")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "raw").mkdir()
    (tmp_path / "notes.txt").write_text("")
    folders, files = list_directory(tmp_path, (".cfg", ".mat"))
    assert [p.name for p in folders] == ["raw"]
    assert [p.name for p in files] == ["A.MAT", "b.cfg"]
    assert list_directory(tmp_path)[1] == []                       # folder mode: no files
    assert list_directory(tmp_path / "missing") == ([], [])


def test_breadcrumbs_and_the_start_folder(tmp_path):
    assert breadcrumbs(tmp_path)[-1] == tmp_path
    assert start_directory(None, tmp_path / "missing", tmp_path) == tmp_path.resolve()
    assert start_directory(None) == Path.home()


def test_the_command_line():
    options = parse_options(["--lang", "en", "--folder", "/x", "--port", "8123", "--no-browser"])
    assert options.app.language == "en" and options.app.folder == "/x"
    assert options.port == 8123 and not options.open_browser and options.host == "127.0.0.1"
    assert parse_options(["--demo", "--demo-folder", "/d"]).demo
    with pytest.raises(SystemExit):
        parse_options(["--demo", "--folder", "/x"])


def test_both_languages_have_every_text():
    assert missing_keys() == []
    assert set(STRINGS) == {"de", "en"}
    assert text("fr", "open") == "Öffnen"                           # an unknown language falls back to German
    assert text("de", "no-such-key") == "no-such-key"


def test_rows_keep_the_numbers_and_translate_the_codes():
    frame = pd.DataFrame({"U_E_fault_V": [1.5, np.nan], "parallel_check": ["satisfied", "violated"],
                          "n": [np.int64(3), np.int64(4)], "ok": [True, False]})
    out = rows(frame, "de")
    assert out[0]["U_E_fault_V"] == 1.5 and out[1]["U_E_fault_V"] is None
    assert out[0]["n"] == 3 and isinstance(out[0]["n"], int)
    assert out[0]["ok"] is True
    from groundfault import i18n
    assert out[0]["parallel_check"] == i18n.value_label("parallel_check", "satisfied", "de")
    defs = column_defs(frame, "de")
    assert [d["field"] for d in defs] == list(frame.columns)
    assert defs[0]["headerName"].replace("\u200b", "") == i18n.column_label("U_E_fault_V", "de")
    assert "de-DE" in defs[0][":valueFormatter"] and defs[3].get("cellDataType") == "boolean"
