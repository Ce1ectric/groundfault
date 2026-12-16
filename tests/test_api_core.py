# -*- coding: utf-8 -*-
"""Steps of the service layer: texts, hints, tables and figures in the order of the notebook, the warnings of the
library as hints, and the display in a notebook."""
import doctest
import importlib
import warnings

import pandas as pd
import pytest

from groundfault import i18n
from groundfault.api import Figure, Message, Step, capture, show


def test_items_keep_their_order_and_are_found_by_name():
    step = Step("evaluate", "Evaluation")
    step.add_text("summary", kind="plain")
    step.add_table("statistics", pd.DataFrame({"U_E_fault_V": [1.0]}), "Statistics")
    step.info("a hint")
    step.add_figure("spectrum", {"data": []}, "Spectrum")
    step.add_table("missing", None)
    step.add_figure("missing", None)
    assert [type(i).__name__ for i in step.items] == ["Text", "Table", "Message", "Figure"]
    assert step.table("statistics")["U_E_fault_V"].iloc[0] == 1.0
    assert step.figure("spectrum") == {"data": []}
    assert step.has("statistics") and not step.has("missing")
    with pytest.raises(KeyError):
        step.table("missing")
    assert step.ok


def test_a_hint_is_given_once_and_errors_make_the_step_fail():
    step = Step("open")
    step.warning("clamp reversed")
    step.warning("clamp reversed")
    assert [m.text for m in step.messages] == ["clamp reversed"]
    step.error("file not found")
    assert not step.ok
    with pytest.raises(ValueError):
        Message("loud", "x")


def test_a_skipped_step_says_why():
    step = Step("station").skip("no station measured")
    assert step.skipped == "no station measured" and not step.ok


def test_tables_keep_english_names_and_are_shown_in_the_language():
    step = Step("x")
    step.add_table("t", pd.DataFrame({"U_E_fault_V": [1.5]}))
    table = step.tables[0]
    assert list(table.frame.columns) == ["U_E_fault_V"]
    assert list(table.localized("de").columns) == ["U_E_fehlerbedingt_V"]
    assert list(table.localized("en").columns) == ["U_E_fault_V"]


def test_capture_turns_library_warnings_into_hints():
    step = Step("x")
    with capture(step):
        warnings.warn("the clamp is near its range")
        warnings.warn("old name", DeprecationWarning)
        warnings.warn("invalid value", RuntimeWarning)
    assert [m.text for m in step.messages] == ["the clamp is near its range"]
    assert all(m.level == "warning" for m in step.messages)


def test_show_prints_hints_and_displays_tables_in_order(capsys):
    step = Step("x")
    step.add_text("**heading**")
    step.warning("check")
    step.add_table("t", pd.DataFrame({"U_E_fault_V": [1.5]}), "Table")
    shown = []
    with i18n.language("de"):
        show(step, display=shown.append)
    out = capsys.readouterr().out
    assert "⚠ check" in out
    assert any(isinstance(s, pd.DataFrame) and list(s.columns) == ["U_E_fehlerbedingt_V"] for s in shown)


def test_show_of_a_skipped_step(capsys):
    show(Step("x").skip("not measured"), display=lambda s: None)
    assert "ℹ not measured" in capsys.readouterr().out


def test_a_matplotlib_figure_is_kept_as_svg_and_closed():
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1])
    step = Step("x")
    step.add_figure("line", fig, "A line")
    item = step.figures[0]
    assert item.kind == "svg" and "<svg" in item.figure and item.figure.rstrip().endswith("</svg>")
    assert not plt.fignum_exists(fig.number)                  # the step holds no open figure of pyplot
    assert Figure("p", {"data": []}).kind == "plotly"


def test_show_displays_an_svg_figure_as_an_image():
    from IPython.display import SVG
    import matplotlib.pyplot as plt
    step = Step("x")
    step.add_figure("line", plt.figure(), "A line")
    shown = []
    show(step, display=shown.append)
    assert any(isinstance(s, SVG) for s in shown)


@pytest.mark.parametrize("module", ["groundfault.api.core", "groundfault.api.jobs", "groundfault.api.workspace"])
def test_the_examples_of_the_docstrings(module):
    with i18n.language("en"):
        result = doctest.testmod(importlib.import_module(module), optionflags=doctest.ELLIPSIS)
    assert result.failed == 0 and result.attempted > 0
