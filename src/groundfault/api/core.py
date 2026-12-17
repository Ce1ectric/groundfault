# -*- coding: utf-8 -*-
"""What a step of a workflow returns: texts, hints, tables, figures and files, in the order of the notebook.

A [`Step`][groundfault.api.Step] is plain data. Its tables keep the English column names and codes of the library
(the front end translates them with [`groundfault.i18n.localize`] when it shows them), its texts and hints are
written in the language the step ran in, its figures are Plotly figures of [`groundfault.interactive`] (missing
without the extra ``interactive``) or, for the A4 figures of [`groundfault.report`], the SVG text of the Matplotlib
figure. The notebooks show a step with [`show`][groundfault.api.show], the GUI with its own widgets – both from the
same data.

Examples
--------
>>> import pandas as pd
>>> from groundfault.api import Step
>>> step = Step("demo", "Demo")
>>> step.add_text("one recording")
>>> step.add_table("values", pd.DataFrame({"I_A": [1.5]}), "Values")
>>> step.warning("check the clamp")
>>> [type(item).__name__ for item in step.items], step.table("values")["I_A"].tolist()
(['Text', 'Table', 'Message'], [1.5])
"""
from __future__ import annotations

import contextlib
import dataclasses
import functools
import io
import typing
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Tuple, Type, TypeVar, Union

import pandas as pd

from .. import i18n, legacy

__all__ = ["LEVELS", "Text", "Message", "Table", "Figure", "Step", "WorkflowSettings", "options", "Range", "ranges",
           "INTERVAL_FIELDS", "capture", "show", "svg"]

i18n.register({
    "api.out_of_range": {
        "en": "{name}={value} is outside its range ({range})",
        "de": "{name}={value} liegt außerhalb des zulässigen Bereichs ({range})"},
    "api.interval_order": {
        "en": "{name}={value} is no interval: two times in s, the start at 0 or later and before the end",
        "de": "{name}={value} ist kein Bereich: zwei Zeiten in s, der Anfang ab 0 und vor dem Ende"},
})

LEVELS = ("info", "success", "warning", "error")
"""Levels of a [`Message`][groundfault.api.Message], from the plain hint to the error."""

_SYMBOLS = {"info": "ℹ", "success": "✓", "warning": "⚠", "error": "✗"}


@dataclass
class Text:
    """A text of a step: ``"markdown"`` (a short paragraph) or ``"plain"`` (a summary in a fixed-width font)."""

    text: str
    kind: str = "markdown"


@dataclass
class Message:
    """A hint of a step with its level (one of [`LEVELS`][groundfault.api.LEVELS])."""

    level: str
    text: str

    def __post_init__(self) -> None:
        if self.level not in LEVELS:
            raise ValueError("level %r (known: %s)" % (self.level, ", ".join(LEVELS)))


@dataclass
class Table:
    """A table of a step: its name (as in the result file or the export), the frame with English column names and
    codes, and a caption in the language of the step."""

    name: str
    frame: pd.DataFrame
    caption: str = ""

    def localized(self, lang: Optional[str] = None) -> pd.DataFrame:
        """The frame with column names and codes in ``lang`` (default: the active language)."""
        return i18n.localize(self.frame, lang)


@dataclass
class Figure:
    """A figure of a step: a Plotly figure or the SVG text of a Matplotlib figure, with its name and a caption in the
    language of the step."""

    name: str
    figure: Any
    caption: str = ""

    @property
    def kind(self) -> str:
        """``"svg"`` (the text of an SVG image) or ``"plotly"``."""
        return "svg" if isinstance(self.figure, str) else "plotly"


def svg(figure: Any) -> str:
    """The SVG text of a Matplotlib figure; the figure is closed.

    A step keeps the A4 figures of [`groundfault.report`] this way: as text they show in a notebook and in the GUI
    alike, and no figure stays open in pyplot (which a long session would fill).
    """
    import matplotlib.pyplot as plt
    buffer = io.StringIO()
    try:
        figure.savefig(buffer, format="svg")
    finally:
        plt.close(figure)
    return buffer.getvalue()


def interactive_figure(build: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """The Plotly figure that ``build`` (a function of [`groundfault.interactive`]) draws, or None without Plotly."""
    try:
        return build(*args, **kwargs)
    except ImportError:
        return None


Item = Union[Text, Message, Table, Figure]


@dataclass
class Step:
    """Result of one step of a workflow.

    Attributes
    ----------
    key : str
        Name of the step in its workflow (e.g. ``"evaluate"``).
    title : str
        Title in the language of the step.
    items : list
        Texts, hints, tables and figures in the order of the notebook.
    files : list of str
        Files the step has written.
    skipped : str
        Why the step does not apply (empty if it ran).
    data : dict
        Objects for later steps and for code (e.g. the result of the evaluation); not shown.
    """

    key: str
    title: str = ""
    items: List[Item] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    skipped: str = ""
    data: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ building
    def add_text(self, text: str, kind: str = "markdown") -> None:
        """Append a text (``"markdown"`` or ``"plain"``); an empty text is left out."""
        if text:
            self.items.append(Text(str(text), kind))

    def add_message(self, level: str, text: str) -> None:
        """Append a hint of the given level; the same hint is given once."""
        message = Message(level, str(text))
        if message not in self.messages:
            self.items.append(message)

    def info(self, text: str) -> None:
        """Append a hint."""
        self.add_message("info", text)

    def success(self, text: str) -> None:
        """Append a confirmation (something was written or entered)."""
        self.add_message("success", text)

    def warning(self, text: str) -> None:
        """Append a warning: the result holds, but something needs a look."""
        self.add_message("warning", text)

    def error(self, text: str) -> None:
        """Append an error: the step could not do its work."""
        self.add_message("error", text)

    def add_table(self, name: str, frame: Optional[pd.DataFrame], caption: str = "") -> None:
        """Append a table; None is left out (an empty frame is kept: it says that nothing was found)."""
        if frame is not None:
            self.items.append(Table(name, frame, caption))

    def add_figure(self, name: str, figure: Any, caption: str = "") -> None:
        """Append a figure; None is left out. A Matplotlib figure is kept as its SVG text (see
        [`svg`][groundfault.api.svg])."""
        if figure is None:
            return
        if hasattr(figure, "savefig"):
            figure = svg(figure)
        self.items.append(Figure(name, figure, caption))

    def skip(self, reason: str) -> "Step":
        """Mark the step as not applicable and return it."""
        self.skipped = str(reason)
        return self

    # ------------------------------------------------------------------ reading
    @property
    def texts(self) -> List[Text]:
        """The texts, in order."""
        return [i for i in self.items if isinstance(i, Text)]

    @property
    def messages(self) -> List[Message]:
        """The hints, in order."""
        return [i for i in self.items if isinstance(i, Message)]

    @property
    def tables(self) -> List[Table]:
        """The tables, in order."""
        return [i for i in self.items if isinstance(i, Table)]

    @property
    def figures(self) -> List[Figure]:
        """The figures, in order."""
        return [i for i in self.items if isinstance(i, Figure)]

    def table(self, name: str) -> pd.DataFrame:
        """The frame of the table ``name`` (KeyError if the step has none of this name)."""
        for t in self.tables:
            if t.name == name:
                return t.frame
        raise KeyError(name)

    def figure(self, name: str) -> Any:
        """The figure ``name`` (KeyError if the step has none of this name)."""
        for f in self.figures:
            if f.name == name:
                return f.figure
        raise KeyError(name)

    def has(self, name: str) -> bool:
        """True if the step has a table or a figure of this name."""
        return any(i.name == name for i in self.items if isinstance(i, (Table, Figure)))

    @property
    def ok(self) -> bool:
        """True if the step ran without an error."""
        return not self.skipped and not any(m.level == "error" for m in self.messages)


@functools.lru_cache(maxsize=None)
def options(cls: type) -> Dict[str, Tuple[Any, ...]]:
    """The fields of a settings class that take named values, with these values.

    A field annotated with ``Literal`` takes its values; ``None`` is added for an optional field and ``False``,
    ``True`` for a field that also takes a ``bool``.

    Examples
    --------
    >>> from groundfault.api import MeasurementSettings, options
    >>> options(MeasurementSettings)["groundmeas_units"]
    ('suitable', 'base')
    >>> options(MeasurementSettings)["groundmeas_export"]
    ('replace', False, True)
    """
    found: Dict[str, Tuple[Any, ...]] = {}
    for name, hint in typing.get_type_hints(cls).items():
        parts = typing.get_args(hint) if typing.get_origin(hint) is Union else (hint,)
        values = tuple(v for p in parts if typing.get_origin(p) is typing.Literal for v in typing.get_args(p))
        if values:
            found[name] = values + ((None,) if type(None) in parts else ()) + ((False, True) if bool in parts else ())
    return found


@dataclass(frozen=True)
class Range:
    """The range of a number: ``low`` and ``high`` (None: no bound) and whether each bound itself is a value.

    Examples
    --------
    >>> Range(0.0, 1.0, low_included=False).text, Range(0.0, 1.0, low_included=False).holds(1.0)
    ('> 0 … ≤ 1', True)
    """

    low: Optional[float] = None
    high: Optional[float] = None
    low_included: bool = True
    high_included: bool = True

    def holds(self, value: float) -> bool:
        """Whether ``value`` lies in the range (NaN never does)."""
        above = self.low is None or (value >= self.low if self.low_included else value > self.low)
        below = self.high is None or (value <= self.high if self.high_included else value < self.high)
        return bool(above and below)

    @property
    def text(self) -> str:
        """The range in symbols: ``"≥ 0"``, ``"> 0 … ≤ 1"``."""
        parts = []
        if self.low is not None:
            parts.append("%s %g" % ("≥" if self.low_included else ">", self.low))
        if self.high is not None:
            parts.append("%s %g" % ("≤" if self.high_included else "<", self.high))
        return " … ".join(parts)


_NOT_NEGATIVE, _POSITIVE = Range(0.0), Range(0.0, low_included=False)
_SHARE, _FRACTION = Range(0.0, 1.0, low_included=False), Range(0.0, 1.0, low_included=False, high_included=False)

_RANGES: Dict[str, Range] = {
    **dict.fromkeys(("z_fault", "z_f", "d", "r_hv", "x_hv", "r_t", "i_l", "fundamental_a", "min_current_a",
                     "thd95_percent"), _NOT_NEGATIVE),
    **dict.fromkeys(("z_e", "z_e_max", "limits", "u_tp", "f_factor", "reference_current", "pq_safety_factor", "u_n",
                     "u_le", "u_rt", "s_rt", "u_k", "i_c", "fs_override", "f_nominal", "sections_s", "max_gap_ms",
                     "loo_limit_pct", "loo_limit_a"), _POSITIVE),
    **dict.fromkeys(("pq_quantile", "quantile"), _SHARE),
    **dict.fromkeys(("tolerance_coverage", "tolerance_confidence"), _FRACTION),
    **dict.fromkeys(("uncertainty_i", "uncertainty_u"), Range(0.0, 1.0, high_included=False)),
    "min_hv_share": Range(0.0, 1.0),
}
"""Ranges of the numbers by field name – a name stands for the same quantity in every settings class: an impedance
and a current are not negative, a voltage, a limit and a factor are positive, a quantile is a share of 1."""

INTERVAL_FIELDS = frozenset({"steady_state", "pre_fault", "post_fault", "rest", "zero"})
"""Fields that take an interval ``(t0, t1)`` in s: the start at 0 or later and before the end."""


def ranges(cls: type) -> Dict[str, Range]:
    """The fields of a settings class whose numbers have a range, with it (a tuple of numbers: each of them).

    The settings check them when they are made; a front end reads them to refuse an input at its field.

    Examples
    --------
    >>> from groundfault.api import MeasurementSettings, ranges
    >>> ranges(MeasurementSettings)["z_fault"].text, ranges(MeasurementSettings)["pq_quantile"].text
    ('≥ 0', '> 0 … ≤ 1')
    """
    return {f.name: _RANGES[f.name] for f in dataclasses.fields(cls) if f.name in _RANGES}


def _numbers(value: Any) -> Tuple[float, ...]:
    """The numbers of a field value: the number itself or those of a tuple or list; nothing for other values."""
    if isinstance(value, bool) or value is None:
        return ()
    if isinstance(value, (int, float)):
        return (float(value),)
    if isinstance(value, (tuple, list)):
        return tuple(float(v) for v in value if isinstance(v, (int, float)) and not isinstance(v, bool))
    return ()


S = TypeVar("S", bound="WorkflowSettings")


class WorkflowSettings:
    """Base of the settings of a workflow: what section 1 of its notebook sets.

    A field is named like the variable of the notebook in lower case. A field that takes named values (see
    [`options`][groundfault.api.options]) is checked when the settings are made: an unknown value raises at once, and
    a former value of the predecessor tool names its current one. So is a number outside the range of its quantity
    ([`ranges`][groundfault.api.ranges]) – a negative impedance, a quantile above 1 – and an analysis interval that
    does not run forward ([`INTERVAL_FIELDS`][groundfault.api.INTERVAL_FIELDS]).
    """

    def __post_init__(self) -> None:
        for name, allowed in options(type(self)).items():
            legacy.check_option(name, getattr(self, name), allowed)
        for name, allowed_range in ranges(type(self)).items():
            for number in _numbers(getattr(self, name)):
                if not allowed_range.holds(number):
                    raise ValueError(i18n.tr("api.out_of_range", name=name, value=getattr(self, name),
                                             range=allowed_range.text))
        for f in dataclasses.fields(self):                    # type: ignore[arg-type]
            value = getattr(self, f.name)
            if f.name in INTERVAL_FIELDS and value is not None:
                times = _numbers(value)
                if len(times) != 2 or len(times) != len(value) or not 0.0 <= times[0] < times[1]:
                    raise ValueError(i18n.tr("api.interval_order", name=f.name, value=value))

    @classmethod
    def from_variables(cls: Type[S], variables: Mapping[str, Any], **changes: Any) -> S:
        """The settings from the variables of a notebook.

        Parameters
        ----------
        variables : mapping
            The variables, in a notebook ``globals()``: each field takes the variable of its name in upper case
            (``steady_state`` from ``STEADY_STATE``); a field without one keeps its default.
        **changes
            Values that replace those of the variables.

        Examples
        --------
        >>> from groundfault.api import MeasurementSettings
        >>> s = MeasurementSettings.from_variables(dict(FILE="raw/SUB/SUB_0_10_000kHz.cfg", Z_FAULT=2.5, OTHER=1))
        >>> s.file, s.z_fault, s.steady_state
        ('raw/SUB/SUB_0_10_000kHz.cfg', 2.5, None)
        """
        values = {f.name: variables[f.name.upper()] for f in dataclasses.fields(cls)  # type: ignore[arg-type]
                  if f.name.upper() in variables}
        values.update(changes)
        return cls(**values)


@contextlib.contextmanager
def capture(step: Step) -> Iterator[Step]:
    """Collect the warnings of the library (``warnings.warn``, a ``UserWarning``) as warnings of ``step``.

    Examples
    --------
    >>> import warnings
    >>> from groundfault.api import Step, capture
    >>> step = Step("demo")
    >>> with capture(step):
    ...     warnings.warn("clamp near its range")
    >>> step.messages[0].text
    'clamp near its range'
    """
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            yield step
        finally:
            for w in caught:
                if issubclass(w.category, UserWarning):           # the hints of the library (not numpy's
                    step.warning(str(w.message))                  # RuntimeWarning or a DeprecationWarning)


def assess_pq(step: Step, settings: Any, folder: Path, quantile: float) -> Any:
    """The PQ measurement of the busbar from the export files of ``settings.pq_files`` (one path or several,
    relative to ``folder`` or absolute): quantiles with the factor by its duration (``pq_factors``) or
    ``pq_safety_factor``; its summary and hints go to ``step``.

    Returns
    -------
    groundfault.pq.PQAssessment
    """
    from .. import pq
    s = settings
    files = [folder / p for p in ([s.pq_files] if isinstance(s.pq_files, (str, Path)) else s.pq_files)]
    with capture(step):
        q = pq.assess(pq.read(files, timezone=s.pq_timezone), quantile=quantile,
                      **(dict(factors=dict(s.pq_factors)) if s.pq_factors else dict(factor=s.pq_safety_factor)))
    step.add_text(q.summary(), "plain")
    for h in q.hints:
        step.info(h)
    return q


def show(step: Step, display: Optional[Callable[[Any], None]] = None) -> None:
    """Show a step in a notebook: texts, hints (ℹ ✓ ⚠ ✗), tables in the active language and figures, in order.

    Parameters
    ----------
    step : Step
        The step.
    display : callable, optional
        Shows a table or a figure; default ``IPython.display.display`` (``print`` without IPython).
    """
    markdown: Callable[[str], Any] = lambda s: s                     # noqa: E731
    image: Callable[[str], Any] = lambda s: s                        # noqa: E731
    try:
        from IPython.display import SVG as image                     # noqa: N811
    except ImportError:                                               # pragma: no cover – IPython is in the notebook
        pass
    if display is None:
        try:
            from IPython.display import Markdown, display as _display
            display, markdown = _display, Markdown
        except ImportError:                                           # pragma: no cover – IPython is in the notebook
            display = print
    if step.skipped:
        print(_SYMBOLS["info"], step.skipped)
        return
    for item in step.items:
        if isinstance(item, Text):
            if item.kind == "plain":
                print(item.text)
            else:
                display(markdown(item.text))
        elif isinstance(item, Message):
            print(_SYMBOLS[item.level], item.text)
        elif isinstance(item, Table):
            if item.caption:
                display(markdown("**%s**" % item.caption))
            display(item.localized())
        elif isinstance(item, Figure):
            if item.caption:
                display(markdown("**%s**" % item.caption))
            show_figure = getattr(item.figure, "show", None)
            if item.kind == "svg":
                display(image(item.figure))
            elif callable(show_figure):
                show_figure()
            else:
                display(item.figure)
