# groundfault_gui/forms.py
"""
Forms built from the settings of a workflow -- for people who do not program.

Every field of a settings dataclass of ``groundfault.api`` gets one editor.
Its label, unit, help and group come from :mod:`~groundfault_gui.fields` in
the language of the page; the annotation of the field (and, where it leaves
a choice, the catalogue) decides the editor:

=========================================  ====================================
annotation                                 editor
=========================================  ====================================
``bool``                                   switch
``Literal[...]``, ``Optional[bool]``       choice of the options, in words
``int``, ``float``                         number, with either decimal sign
``str``                                    text, or a choice of files
``Tuple[float, float]``                    two numbers: from, to
a sequence of numbers or words             the values separated by semicolons
a mapping, a list of dicts                 a small table with rows to add
a dict with fixed keys                     one input per key
a dataclass                                a form of its own
=========================================  ====================================

No field asks for the notation of Python. A few fields for experts (sensor
models, intervals per file) have no editor of their own; they say so in their
help and take the notation of the notebook.

Numbers are shown in the unit of their label (kV, MVA, %) and handed to the
dataclass in the unit of the library. A value that was not touched is handed
back exactly as it was shown, so reading a form never rounds a setting.
:meth:`SettingsForm.read` checks what the run needs before it starts --
required fields, the ranges of ``groundfault.api.ranges``, the order of a
range -- and shows the reason at the field.
"""

import ast
import collections.abc
import dataclasses
import inspect
import re
import types
import typing
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from nicegui import ui

from groundfault.api import Range, ranges

from .fields import GROUPS, OPEN_GROUPS, REPLACED, Column, Info, group_title, info, value_label
from .formatting import parse_number

__all__ = ["FieldSpec", "FormError", "Invalid", "SettingsForm", "field_help", "field_specs", "format_value",
           "parse_value", "range_text", "readable"]

#: Literal values longer than this are edited in a text area that spans the form.
LONG_LITERAL = 48

#: The word for an empty list where an empty field means "not set": (German, English).
EMPTY_WORDS = ("keine", "none")

#: Kinds of field whose editor is one input (a cell).
CELL_KINDS = ("switch", "choice", "number", "integer", "text", "numbers", "integers", "texts", "literal")

_REFERENCE = re.compile(r"\[`?([^`\]]+)`?\]\[[^\]]*\]")       # [`name`][groundfault.module.name]
_BARE_REFERENCE = re.compile(r"\[`([^`\]]+)`\]")              # [`groundfault.module`]
_RANGE = re.compile(r"^(\d+)\s*[–-]\s*(\d+)$")                # 1–25


@dataclass(frozen=True)
class FieldSpec:
    """
    The editor of one field (or of one cell of a table).

    Attributes
    ----------
    name : str
        Name of the field.
    kind : str
        ``"switch"``, ``"choice"``, ``"number"``, ``"integer"``, ``"text"``,
        ``"numbers"``, ``"integers"``, ``"texts"`` (values separated by
        semicolons), ``"pair"``, ``"table"``, ``"record"``, ``"literal"`` (the
        notation of the notebook) or ``"group"`` (a dataclass).
    optional : bool
        Whether the field may be ``None`` (an empty input).
    choices : tuple
        The values of a choice.
    help : str
        Help text from the docstring of the dataclass (English).
    group : type, optional
        The dataclass of a group.
    default : Any
        The default of the field (an empty input of a field that may not be ``None``).
    scale : float
        ``value = shown · scale``.
    words : tuple of str
        Words a number field takes besides numbers.
    empty_word : bool
        The word *none* stands for an empty list.
    free : bool
        The input also takes the notation of the notebook.
    container : type
        ``tuple`` or ``list``: what a list of values becomes.
    single : bool
        One word in a list of words is the word itself, not a list of one.
    """

    name: str
    kind: str
    optional: bool = False
    choices: Tuple[Any, ...] = ()
    help: str = ""
    group: Optional[type] = None
    default: Any = None
    scale: float = 1.0
    words: Tuple[str, ...] = ()
    empty_word: bool = False
    free: bool = False
    container: type = tuple
    single: bool = False


class Invalid(ValueError):
    """An input holds no value of its field: the key of the reason in the texts of the GUI, and its fields."""

    def __init__(self, reason: str, **values: Any) -> None:
        super().__init__(reason)
        self.key = reason
        self.values = values


class FormError(ValueError):
    """
    A form holds inputs that are no value of their field; the reason is shown at each of them.

    Attributes
    ----------
    labels : list of str
        The labels of the fields with a reason.
    """

    def __init__(self, message: str = "", labels: Sequence[str] = ()) -> None:
        self.labels = list(labels)
        super().__init__(message or ", ".join(self.labels))


def _plain(text: str) -> str:
    """A docstring text without its cross-references and code marks."""
    text = _BARE_REFERENCE.sub(r"\1", _REFERENCE.sub(r"\1", text))
    return " ".join(text.replace("``", "").replace("`", "").split())


def field_help(cls: type) -> Dict[str, str]:
    """
    The help texts of the docstring: the entries under *Attributes*.

    An entry may name several fields (``u_tp, f_factor : float``) and its
    names may take more than one line; every field it names gets its text.
    The forms show the texts of :mod:`~groundfault_gui.fields`; the docstring
    stands in for a field the catalogue does not know.

    Parameters
    ----------
    cls : type
        A dataclass with a numpydoc docstring.

    Returns
    -------
    dict
        ``{field: text}`` -- plain text without cross-references.
    """
    lines = (inspect.getdoc(cls) or "").splitlines()
    out: Dict[str, str] = {}
    header: List[str] = []
    text: List[str] = []

    def flush() -> None:
        if header:
            names = " ".join(header).split(" : ")[0]
            for name in names.split(","):
                out[name.strip()] = _plain(" ".join(text))
        header.clear()
        text.clear()

    inside = False
    for i, line in enumerate(lines):
        underline = i + 1 < len(lines) and set(lines[i + 1].strip()) == {"-"}
        if underline:                                          # a section heading
            flush()
            inside = line.strip() == "Attributes"
            continue
        if not inside or not line.strip() or set(line.strip()) == {"-"}:
            continue
        if line.startswith(" "):
            text.append(line.strip())
        else:
            if text:
                flush()
            header.append(line.strip())
    flush()
    return out


def _members(annotation: Any) -> Tuple[List[Any], bool]:
    """The types of a ``Union`` (or the annotation alone) without ``None``, and whether ``None`` was one."""
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        args = typing.get_args(annotation)
        return [a for a in args if a is not type(None)], type(None) in args
    return [annotation], False


def _default(f: dataclasses.Field) -> Any:
    if f.default is not dataclasses.MISSING:
        return f.default
    if f.default_factory is not dataclasses.MISSING:
        return f.default_factory()
    return None


def _is_mapping(member: Any) -> bool:
    origin = typing.get_origin(member)
    return origin in (dict, collections.abc.Mapping) or member in (dict, Dict)


def _sequence(member: Any) -> Optional[Tuple[type, List[Any], bool]]:
    """Container, element types and whether the length is fixed, of a sequence annotation; None for anything else."""
    origin = typing.get_origin(member)
    if origin not in (tuple, list, collections.abc.Sequence):
        return None
    args = typing.get_args(member)
    elements = [a for a in args if a is not Ellipsis]
    return (list if origin is list else tuple), elements, origin is tuple and Ellipsis not in args


def _spec(f: dataclasses.Field, annotation: Any, help_text: str, about: Info) -> FieldSpec:
    members, optional = _members(annotation)
    common = dict(optional=optional, help=help_text, default=_default(f), scale=about.scale, words=about.words,
                  empty_word=about.empty_word, free=about.free)
    if about.editor in ("literal", "table", "record", "pair"):
        return FieldSpec(f.name, about.editor, **common)
    literal = [m for m in members if typing.get_origin(m) is typing.Literal]
    if literal and all(m in literal or m is bool for m in members):
        choices = tuple(v for m in literal for v in typing.get_args(m)) + ((False, True) if bool in members else ())
        return FieldSpec(f.name, "choice", choices=((None,) if optional else ()) + choices, **common)
    if members == [bool]:
        if optional:
            return FieldSpec(f.name, "choice", choices=(None, False, True), **common)
        return FieldSpec(f.name, "switch", **common)
    if len(members) == 1 and dataclasses.is_dataclass(members[0]):
        return FieldSpec(f.name, "group", group=members[0], **common)
    # the forms of the value that have an input: words stand beside numbers, a mapping is left to the notation
    plain = [m for m in members if not (about.free and _is_mapping(m))]
    sequences = [s for s in map(_sequence, plain) if s is not None]
    scalars = [m for m in plain if _sequence(m) is None]
    if len(sequences) == 1 and all(m is str for m in scalars):
        container, elements, fixed = sequences[0]
        if fixed and len(elements) == 2 and not scalars and set(elements) <= {int, float}:
            return FieldSpec(f.name, "pair", **common)
        if elements and set(elements) <= {int, float}:
            kind = "integers" if set(elements) == {int} else "numbers"
            return FieldSpec(f.name, kind, container=container, **common)
        if elements == [str]:
            return FieldSpec(f.name, "texts", container=container, single=bool(scalars), **common)
    if not sequences:
        numbers = [m for m in scalars if m in (int, float)]
        if numbers and all(m in (int, float) or (m is str and about.words) for m in scalars):
            return FieldSpec(f.name, "integer" if set(numbers) == {int} else "number", **common)
        if scalars == [str]:
            return FieldSpec(f.name, "text", **common)
    return FieldSpec(f.name, "literal", **common)


def field_specs(cls: type) -> List[FieldSpec]:
    """
    The editors of the fields of a settings dataclass, in their order.

    Parameters
    ----------
    cls : type
        A settings dataclass of ``groundfault.api`` (or ``groundfault.Settings``).

    Returns
    -------
    list of FieldSpec
        One per field.
    """
    hints = typing.get_type_hints(cls)
    helps = field_help(cls)
    return [_spec(f, hints[f.name], helps.get(f.name, ""), info(cls, f.name)) for f in dataclasses.fields(cls)
            if f.init]


def _python(value: Any) -> Any:
    """``value`` with plain Python numbers and containers (NumPy numbers have no literal of their own)."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_python(v) for v in value.tolist()]
    if isinstance(value, dict):
        return {_python(k): _python(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_python(v) for v in value)
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_))


def _number_text(value: Any, language: str, scale: float = 1.0, integer: bool = False) -> str:
    """A number as it is typed: every digit that matters, the decimal sign of the language, no exponent of ten."""
    if integer and float(value) == int(value):
        return str(int(value))
    if scale != 1.0:
        text = f"{float(value) / scale:.10g}"                  # 11547.005383792515 V → 11.54700538 kV
    else:
        text = repr(float(value))
        text = text[:-2] if text.endswith(".0") else text
    return text.replace(".", ",") if language == "de" else text


def _integers_text(values: Sequence[int]) -> str:
    """Whole numbers separated by semicolons; four or more in a row as a range (``1–25``)."""
    parts: List[str] = []
    run: List[int] = []

    def flush() -> None:
        if len(run) >= 4:
            parts.append(f"{run[0]}–{run[-1]}")
        else:
            parts.extend(str(v) for v in run)
        run.clear()

    for value in values:
        value = int(value)
        if run and value != run[-1] + 1:
            flush()
        run.append(value)
    flush()
    return "; ".join(parts)


def format_value(spec: FieldSpec, value: Any, language: str) -> str:
    """
    The text of a value in the input of its field.

    Parameters
    ----------
    spec : FieldSpec
        The editor (a kind with one input).
    value : Any
        The value of the field.
    language : {"de", "en"}
        Language of the page: a number gets its decimal sign, a word its translation.

    Returns
    -------
    str
        The text; empty for ``None``.

    Examples
    --------
    >>> format_value(FieldSpec("u_n", "number", scale=1e3), 20e3, "de"), format_value(FieldSpec("d", "number"), 0.03, "de")
    ('20', '0,03')
    >>> format_value(FieldSpec("limits", "numbers"), (60.0, 90.0, 120.5), "de")
    '60; 90; 120,5'
    >>> format_value(FieldSpec("orders", "integers", words=("auto",)), "auto", "de")
    'automatisch'
    >>> format_value(FieldSpec("export_orders", "integers"), tuple(range(1, 26)), "en")
    '1–25'
    """
    if value is None:
        return ""
    if spec.kind == "literal":
        return repr(_python(value))
    if isinstance(value, str) and value in spec.words:
        return value_label(value, language)
    if spec.kind in ("number", "integer"):
        if _is_number(value):
            return _number_text(value, language, spec.scale, spec.kind == "integer")
        return repr(_python(value))                            # a form of the value without an input (free)
    if spec.kind in ("numbers", "integers", "texts"):
        if isinstance(value, str):
            return value
        if not isinstance(value, (list, tuple, np.ndarray)):
            return repr(_python(value))
        values = list(value)
        if not values:
            return EMPTY_WORDS[0 if language == "de" else 1] if spec.empty_word else ""
        if spec.kind == "texts":
            return "; ".join(str(v) for v in values)
        if not all(_is_number(v) for v in values):
            return repr(_python(value))
        if spec.kind == "integers":
            return _integers_text(values)
        return "; ".join(_number_text(v, language, spec.scale) for v in values)
    return str(value)


def _number(text: str, spec: FieldSpec) -> float:
    try:
        number = parse_number(text)
    except ValueError:
        raise Invalid("number_expected") from None
    return float(f"{number * spec.scale:.12g}") if spec.scale != 1.0 else number


def _integer(text: str) -> int:
    try:
        number = parse_number(text)
    except ValueError:
        raise Invalid("integer_expected") from None
    if number != int(number):
        raise Invalid("integer_expected")
    return int(number)


def _items(text: str) -> List[str]:
    return [part.strip() for part in re.split(r"[;\n]", text) if part.strip()]


def _word(text: str, words: Sequence[str]) -> Optional[str]:
    """The word of ``words`` that ``text`` names: the word itself or its label in German or English."""
    typed = text.casefold()
    for word in words:
        if typed in {word.casefold(), value_label(word, "de").casefold(), value_label(word, "en").casefold()}:
            return word
    return None


def parse_value(spec: FieldSpec, text: Any) -> Any:
    """
    The value of a typed text.

    Parameters
    ----------
    spec : FieldSpec
        The editor (a kind with one input).
    text : str
        What was typed. A number may have a decimal comma or point; several
        values are separated by semicolons; a range of whole numbers is
        ``1–25``.

    Returns
    -------
    Any
        The value: ``None`` for an empty input of a field that may be
        ``None``, the default of the field for an empty one otherwise.

    Raises
    ------
    Invalid
        With the key of the reason (``number_expected``, ``integer_expected``,
        ``numbers_expected``, ``integers_expected``, ``literal_expected``).

    Examples
    --------
    >>> parse_value(FieldSpec("limits", "numbers"), "60; 90; 120,5")
    (60.0, 90.0, 120.5)
    >>> parse_value(FieldSpec("u_k", "number", scale=0.01), "18")
    0.18
    >>> parse_value(FieldSpec("orders", "integers", words=("auto",)), "Automatisch")
    'auto'
    >>> parse_value(FieldSpec("orders", "integers", container=list), "1-4; 7")
    [1, 2, 3, 4, 7]
    """
    text = text.strip() if isinstance(text, str) else ("" if text is None else str(text))
    if text == "":
        return None if spec.optional else spec.default
    if spec.kind == "literal" or (spec.free and text[0] in "{[("):
        try:
            return ast.literal_eval(text)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            raise Invalid("literal_expected") from None
    word = _word(text, spec.words)
    if word is not None:
        return word
    if spec.empty_word and text.casefold() in EMPTY_WORDS:
        return spec.container()
    if spec.kind == "number":
        return _number(text, spec)
    if spec.kind == "integer":
        return _integer(text)
    if spec.kind == "numbers":
        try:
            return spec.container(_number(part, spec) for part in _items(text))
        except Invalid:
            raise Invalid("numbers_expected") from None
    if spec.kind == "integers":
        out: List[int] = []
        try:
            for part in _items(text):
                found = _RANGE.match(part)
                if found and int(found[1]) <= int(found[2]):
                    out.extend(range(int(found[1]), int(found[2]) + 1))
                else:
                    out.append(_integer(part))
        except Invalid:
            raise Invalid("integers_expected") from None
        return spec.container(out)
    if spec.kind == "texts":
        parts = _items(text)
        return parts[0] if spec.single and len(parts) == 1 else spec.container(parts)
    return text


def range_text(limits: Range, scale: float = 1.0, unit: str = "", language: str = "de") -> str:
    """
    A range in words, in the unit of the field.

    Parameters
    ----------
    limits : groundfault.api.Range
        The range of the value.
    scale : float, optional
        ``value = shown · scale``.
    unit : str, optional
        Unit of the number shown.
    language : {"de", "en"}
        Language of the text.

    Returns
    -------
    str
        The range as it is shown at the field.

    Examples
    --------
    >>> from groundfault.api import Range
    >>> range_text(Range(0.0, 1.0, low_included=False), 0.01, "%", "de"), range_text(Range(0.0), language="en")
    ('größer als 0 und höchstens 100 %', 'at least 0')
    """
    words = {"de": ("mindestens", "größer als", "höchstens", "kleiner als", " und "),
             "en": ("at least", "greater than", "at most", "less than", " and ")}["de" if language == "de" else "en"]
    parts = []
    if limits.low is not None:
        parts.append(f"{words[0 if limits.low_included else 1]} {_number_text(limits.low, language, scale)}")
    if limits.high is not None:
        parts.append(f"{words[2 if limits.high_included else 3]} {_number_text(limits.high, language, scale)}")
    return words[4].join(parts) + (f" {unit}" if unit else "")


def readable(message: str, labels: Dict[str, str]) -> str:
    """
    A message of the library with the names of the settings replaced by the labels of the form.

    The library names a setting as the notebook does (``post_fault=(7.0, 8.8)``);
    the form shows its label instead.

    Parameters
    ----------
    message : str
        The message.
    labels : dict
        ``{field: label}`` of the form.

    Returns
    -------
    str
        The message for the page.

    Examples
    --------
    >>> readable("z_fault=-3.0 liegt außerhalb", {"z_fault": "Zusatzimpedanz Z_F in Ω"})
    '„Zusatzimpedanz Z_F in Ω“ = -3.0 liegt außerhalb'
    """
    for name in sorted(labels, key=len, reverse=True):
        message = re.sub(rf"(?<![\w.]){re.escape(name)}\s*=\s*", f"„{labels[name]}“ = ", message)
        message = re.sub(rf"(?<![\w.„]){re.escape(name)}(?![\w“])", f"„{labels[name]}“", message)
    return message


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, (str, list, tuple, dict)) and len(value) == 0)


# -- the inputs -----------------------------------------------------------------------------------------------------


class _Cell:
    """
    One input: a number, a text, values separated by semicolons, a choice or a switch.

    A value that was put into the cell and not touched is read back as it
    was put, whatever its text rounds.
    """

    def __init__(self, form: "SettingsForm", spec: FieldSpec, label: str, value: Any, marker: str,
                 options: Optional[Sequence[str]] = None, own_values: Optional[Dict[Any, Any]] = None,
                 help_text: str = "") -> None:
        self.form, self.spec = form, spec
        self.options = None if options is None else [str(v) for v in options]
        self.own_values = own_values or {}
        self.choices = list(spec.choices)
        self.shown: Optional[Tuple[Any, Any]] = None
        language = form.language
        if spec.kind == "switch":
            self.element = ui.switch(label, value=bool(value))
        elif spec.kind == "choice":
            self.element = ui.select(self._choice_options(value), label=label, value=self.choices.index(value))
        elif self.options is not None and spec.kind == "texts":
            chosen = [str(v) for v in (value or ())]
            self.element = ui.select(self.options + [v for v in chosen if v not in self.options], label=label,
                                     value=chosen, multiple=True, with_input=True,
                                     new_value_mode="add-unique").props("use-chips")
        elif self.options is not None:
            text = format_value(spec, value, language)
            self.element = ui.select(self.options + ([text] if text and text not in self.options else []),
                                     label=label, value=text or None, with_input=True, new_value_mode="add-unique")
            self.shown = (text, value)
        else:
            text = format_value(spec, value, language)
            if spec.kind == "literal" and (len(text) > LONG_LITERAL or "\n" in text):
                self.element = ui.textarea(label, value=text).props("autogrow").classes("col-span-full")
            else:
                self.element = ui.input(label, value=text)
            if spec.kind == "literal":
                self.element.classes("gf-literal")
            self.shown = (text, value)
        self.element.classes("w-full").mark(marker)
        if help_text:
            with self.element:
                _tooltip(help_text)
        if form.on_change is not None:
            self.element.on_value_change(lambda _: form.on_change())

    def _choice_options(self, value: Any) -> Dict[int, str]:
        """The options of a choice by index; a value that is none of them (an alias, say) is added."""
        if not any(c is value or (type(c) is type(value) and c == value) for c in self.choices):
            self.choices.append(value)
        return {i: value_label(v, self.form.language, self.own_values) for i, v in enumerate(self.choices)}

    def _index(self, value: Any) -> int:
        return next(i for i, c in enumerate(self.choices) if c is value or (type(c) is type(value) and c == value))

    def raw(self) -> Any:
        """What the element holds (a text, an index, a bool, a list of words)."""
        return self.element.value

    def read(self) -> Any:
        """The value of the input; :class:`Invalid` if it holds none."""
        spec, held = self.spec, self.element.value
        if spec.kind == "switch":
            return bool(held)
        if spec.kind == "choice":
            return self.choices[held]
        if self.options is not None and spec.kind == "texts":
            return spec.container(str(v) for v in (held or ()))
        text = "" if held is None else str(held)
        if self.shown is not None and text == self.shown[0]:
            return self.shown[1]
        return parse_value(spec, text)

    def put(self, value: Any) -> None:
        """Show ``value``."""
        spec, element = self.spec, self.element
        self.error(None)
        if spec.kind == "switch":
            element.value = bool(value)
        elif spec.kind == "choice":
            element.options = self._choice_options(value)
            element.update()
            element.value = self._index(value)
        elif self.options is not None and spec.kind == "texts":
            chosen = [str(v) for v in (value or ())]
            element.options = self.options + [v for v in chosen if v not in self.options]
            element.update()
            element.value = chosen
        else:
            text = format_value(spec, value, self.form.language)
            self.put_raw(text)
            self.shown = (text, value)

    def put_raw(self, held: Any) -> None:
        """Show what :meth:`raw` returned (a text that is no value stays as typed)."""
        element = self.element
        self.shown = None
        if self.spec.kind in ("switch", "choice") or (self.options is not None and self.spec.kind == "texts"):
            element.value = held
        elif self.options is not None:
            if held and held not in element.options:
                element.options = list(element.options) + [held]
                element.update()
            element.value = held or None
        else:
            element.value = held or ""

    def set_options(self, values: Sequence[str]) -> None:
        """New values to choose from (what is chosen stays)."""
        self.options = [str(v) for v in values]
        held = self.element.value
        kept = [v for v in (held if isinstance(held, list) else [held]) if v and v not in self.options]
        self.element.options = self.options + kept
        self.element.update()

    def empty(self) -> bool:
        """Whether nothing is typed or chosen (a switch is never empty, it says nothing about the row either)."""
        if self.spec.kind == "switch":
            return True
        if self.spec.kind == "choice":
            return self.choices[self.element.value] is None
        return _empty(self.element.value) or (isinstance(self.element.value, str) and not self.element.value.strip())

    def error(self, text: Optional[str]) -> None:
        """Show the reason at the input (None: none)."""
        if hasattr(self.element, "error"):
            self.element.error = text


def _tooltip(text: str) -> None:
    """The help of a field: above it, so that it does not cover an open choice below."""
    ui.tooltip(text).props('anchor="top middle" self="bottom middle" :delay="350"').classes(
        "max-w-md text-sm whitespace-pre-line")


def _cell_spec(column: Column) -> FieldSpec:
    """The spec of a cell of a table or record: empty is None."""
    kind = column.kind
    choices = ((None,) + tuple(column.choices)) if kind == "choice" else ()
    return FieldSpec(column.key, kind, optional=True, choices=choices,
                     container=list if kind == "texts" else tuple)


class _Editor:
    """An editor of a field made of several inputs: a caption with the help, the reason below it."""

    def __init__(self, form: "SettingsForm", label: str, help_text: str, marker: str, nested: bool = False,
                 wide: bool = True) -> None:
        self.form, self.marker = form, marker
        self.box = ui.column().classes(("col-span-full " if wide else "") + "w-full gap-1 "
                                       + ("" if nested else "gf-box")).mark(marker)
        with self.box:
            with ui.row().classes("items-center gap-1"):
                caption = ui.label(label).classes("text-sm font-medium text-gray-800")
                if help_text:
                    ui.icon("help_outline", size="xs").classes("text-gray-500")
                    with caption:
                        _tooltip(help_text)
            self.reason = ui.label("").classes("text-xs text-negative").mark(f"{marker}-error")
            self.reason.set_visibility(False)

    def error(self, text: Optional[str]) -> None:
        """Show the reason below the caption (None: none)."""
        self.reason.set_text(text or "")
        self.reason.set_visibility(bool(text))

    def _changed(self) -> None:
        if self.form.on_change is not None:
            self.form.on_change()


class _Pair(_Editor):
    """A range: two numbers, from and to."""

    def __init__(self, form: "SettingsForm", spec: FieldSpec, label: str, help_text: str, value: Any,
                 marker: str) -> None:
        super().__init__(form, label, help_text, marker, wide=False)
        self.spec = spec
        number = FieldSpec(spec.name, "number", optional=True, scale=spec.scale)
        first, second = (value[0], value[1]) if value is not None else (None, None)
        with self.box:
            with ui.row().classes("w-full gap-4 no-wrap"):
                self.cells = (_Cell(form, number, form.t("from"), first, f"{marker}-from"),
                              _Cell(form, number, form.t("to"), second, f"{marker}-to"))
        self.shown = value

    def read(self) -> Any:
        if all(c.empty() for c in self.cells):
            return None if self.spec.optional else self.spec.default
        if any(c.empty() for c in self.cells):
            raise Invalid("pair_incomplete")
        first, second = (c.read() for c in self.cells)
        if not first < second:
            raise Invalid("pair_order")
        return (first, second)

    def put(self, value: Any) -> None:
        self.error(None)
        for cell, part in zip(self.cells, value if value is not None else (None, None)):
            cell.put(part)

    def raw(self) -> Any:
        return [c.raw() for c in self.cells]

    def put_raw(self, held: Any) -> None:
        for cell, part in zip(self.cells, held):
            cell.put_raw(part)

    def error(self, text: Optional[str]) -> None:
        super().error(text)
        for cell in self.cells:
            cell.error(None)


class _Table(_Editor):
    """
    A small table with rows to add and to delete.

    ``shape`` says what the rows are: ``"mapping"`` -- ``{key: value}``,
    ``"complex"`` -- ``{key: R + jX}``, ``"records"`` -- a list of dicts (the
    keys of a row that have no column are kept), ``"pairs"`` -- a tuple of
    ranges. A row with nothing typed is no row.
    """

    def __init__(self, form: "SettingsForm", label: str, help_text: str, value: Any, marker: str, shape: str,
                 columns: Sequence[Column], optional: bool, default: Any, alt: Optional[str] = None,
                 nested: bool = False) -> None:
        super().__init__(form, label, help_text, marker, nested)
        self.shape, self.columns, self.optional, self.default = shape, tuple(columns), optional, default
        self.rows: List[Tuple[Any, Dict[str, _Cell], Dict[str, Any]]] = []
        self.count = 0
        self.alt: Optional[_Cell] = None
        with self.box:
            if alt:
                self.alt = _Cell(form, FieldSpec("alt", "text", optional=True), alt,
                                 value if isinstance(value, str) else None, f"{marker}-alt")
            self.body = ui.column().classes("w-full gap-0")
            ui.button(form.t("row_add"), icon="add", on_click=lambda: (self._add({}), self._changed())).props(
                "flat dense no-caps").mark(f"{marker}-add")
        self._fill(value)

    # -- value ↔ rows ------------------------------------------------------------------------

    def _records(self, value: Any) -> List[Dict[str, Any]]:
        """The rows of a value, one dict per row."""
        if value is None or isinstance(value, str):
            return []
        keys = [c.key for c in self.columns]
        if self.shape == "mapping":
            return [{keys[0]: k, keys[1]: v} for k, v in value.items()]
        if self.shape == "complex":
            return [{keys[0]: k, "re": complex(v).real, "im": complex(v).imag} for k, v in value.items()]
        if self.shape == "pairs":
            return [{"from": a, "to": b} for a, b in value]
        return [dict(row) for row in value]

    def _fill(self, value: Any) -> None:
        for element, _, _ in self.rows:
            element.delete()
        self.rows, self.count = [], 0
        for record in self._records(value):
            self._add(record)

    def _add(self, record: Dict[str, Any]) -> None:
        index, self.count = self.count, self.count + 1
        with self.body:
            with ui.row().classes("w-full items-start gap-2 gf-row") as element:
                cells = {}
                for column in self.columns:
                    with ui.element("div").classes("gf-cell"):
                        cells[column.key] = _Cell(self.form, _cell_spec(column), self.form.text(column.label),
                                                  record.get(column.key), f"{self.marker}-{index}-{column.key}")
                entry = (element, cells, record)
                ui.button(icon="delete_outline", on_click=lambda: self._remove(entry)).props(
                    f'flat dense round aria-label="{self.form.t("row_delete")}"').classes("mt-2").tooltip(
                    self.form.t("row_delete")).mark(f"{self.marker}-{index}-delete")
        self.rows.append(entry)

    def _remove(self, entry: Any) -> None:
        entry[0].delete()
        self.rows = [row for row in self.rows if row is not entry]
        self._changed()

    def _row(self, number: int, cells: Dict[str, _Cell]) -> Dict[str, Any]:
        """The values of a row; the reason is shown at the cell."""
        values: Dict[str, Any] = {}
        failed: Optional[Invalid] = None
        for column in self.columns:
            cell = cells[column.key]
            cell.error(None)
            try:
                values[column.key] = cell.read()
                if column.required and _empty(values[column.key]):
                    raise Invalid("required")
            except Invalid as exc:
                cell.error(self.form.t(exc.key, **exc.values))
                failed = failed or Invalid("row_invalid", row=number)
        if failed is not None:
            raise failed
        return values

    def read(self) -> Any:
        if self.alt is not None and not self.alt.empty():
            return self.alt.read()
        rows = [(cells, original) for _, cells, original in self.rows
                if not all(cell.empty() for cell in cells.values())]
        records = []
        problem: Optional[Invalid] = None
        for number, (cells, original) in enumerate(rows, start=1):
            try:
                records.append((self._row(number, cells), original))
            except Invalid as exc:
                problem = problem or exc
        if problem is not None:
            raise problem
        if not records:
            if self.optional:
                return None
            return type(self.default)() if isinstance(self.default, (dict, list, tuple)) else (
                {} if self.shape in ("mapping", "complex") else [])
        keys = [c.key for c in self.columns]
        if self.shape in ("mapping", "complex"):
            out: Dict[Any, Any] = {}
            for values, _ in records:
                key = values[keys[0]]
                if key in out:
                    raise Invalid("duplicate_key", entry=key)
                out[key] = complex(values["re"], values["im"]) if self.shape == "complex" else values[keys[1]]
            return out
        if self.shape == "pairs":
            for number, (values, _) in enumerate(records, start=1):
                if not values["from"] < values["to"]:
                    raise Invalid("row_order", row=number)
            pairs = [(values["from"], values["to"]) for values, _ in records]
            return pairs if isinstance(self.default, list) else tuple(pairs)
        return [_merge(original, values, self.columns) for values, original in records]

    def put(self, value: Any) -> None:
        self.error(None)
        if self.alt is not None:
            self.alt.put(value if isinstance(value, str) else None)
        self._fill(value)

    def raw(self) -> Any:
        return (None if self.alt is None else self.alt.raw(),
                [({key: cell.raw() for key, cell in cells.items()}, original) for _, cells, original in self.rows])

    def put_raw(self, held: Any) -> None:
        alt, rows = held
        if self.alt is not None:
            self.alt.put_raw(alt)
        self._fill(None)
        for texts, original in rows:
            self._add(original)
            for key, text in texts.items():
                self.rows[-1][1][key].put_raw(text)

    def empty(self) -> bool:
        """Whether no row holds anything (and no file is named)."""
        return (self.alt is None or self.alt.empty()) and all(
            all(cell.empty() for cell in cells.values()) for _, cells, _ in self.rows)


def _merge(original: Dict[str, Any], values: Dict[str, Any], columns: Sequence[Column]) -> Dict[str, Any]:
    """A row as a dict: the keys without a column as they were, an empty cell as None or left out."""
    out = {k: v for k, v in original.items() if k not in {c.key for c in columns}}
    ordered: Dict[str, Any] = {}
    for column in columns:
        value = values.get(column.key)
        if not _empty(value) or column.kind == "switch":
            ordered[column.key] = value
        elif column.keep_none:
            ordered[column.key] = None
    return {**ordered, **out}


class _Record(_Editor):
    """A dict with fixed keys: one input per key, a table for a key that holds one."""

    def __init__(self, form: "SettingsForm", spec: FieldSpec, about: Info, label: str, help_text: str, value: Any,
                 marker: str) -> None:
        super().__init__(form, label, help_text, marker)
        self.spec, self.columns = spec, about.columns
        self.original: Dict[str, Any] = dict(value or {})
        self.parts: Dict[str, Any] = {}
        held = self.original
        with self.box:
            with ui.element("div").classes(form.GRID):
                for column in self.columns:
                    if column.kind != "table":
                        self.parts[column.key] = _Cell(form, _cell_spec(column), form.text(column.label),
                                                       held.get(column.key), f"{marker}-{column.key}")
            for column in self.columns:
                if column.kind == "table":
                    self.parts[column.key] = _Table(
                        form, form.text(column.label), "", held.get(column.key), f"{marker}-{column.key}",
                        column.shape, column.columns, optional=True, default=None, nested=True)

    def _blank(self) -> bool:
        return all(part.empty() for part in self.parts.values())

    def read(self) -> Any:
        if self._blank() and self.spec.optional:
            return None
        values: Dict[str, Any] = {}
        problem: Optional[Invalid] = None
        for column in self.columns:
            part = self.parts[column.key]
            part.error(None)
            try:
                values[column.key] = part.read()
            except Invalid as exc:
                if isinstance(part, _Cell):
                    part.error(self.form.t(exc.key, **exc.values))
                    problem = problem or Invalid("record_invalid")
                else:
                    part.error(self.form.t(exc.key, **exc.values))
                    problem = problem or Invalid("record_invalid")
        if problem is not None:
            raise problem
        return _merge(self.original, values, self.columns)

    def put(self, value: Any) -> None:
        self.error(None)
        self.original = dict(value or {})
        for column in self.columns:
            self.parts[column.key].put(self.original.get(column.key))

    def raw(self) -> Any:
        return (self.original, {key: part.raw() for key, part in self.parts.items()})

    def put_raw(self, held: Any) -> None:
        self.original, parts = held
        for key, part in parts.items():
            self.parts[key].put_raw(part)


# -- the form ---------------------------------------------------------------------------------------------------------


class SettingsForm:
    """
    The editors of a settings dataclass, in groups.

    The fields stand in the groups of :mod:`~groundfault_gui.fields`, each
    group in an expansion (those of
    :data:`~groundfault_gui.fields.OPEN_GROUPS` open); a nested dataclass is
    a group with a form of its own, whose groups are headings. Every input
    is marked ``<marker>-<field>``, a group ``<marker>-group-<key>``.

    Parameters
    ----------
    cls : type
        The settings dataclass.
    value : object
        The settings shown first (an instance of ``cls``).
    language : {"de", "en"}
        Language of the page.
    t : callable
        The texts of the GUI: ``t(key)``.
    marker : str
        Prefix of the markers.
    options : dict, optional
        ``{field: values}``: a text field becomes a choice of these values (a
        value may also be typed).
    nested : bool, optional
        The form of a nested dataclass: its groups are headings.
    on_change : callable, optional
        Called whenever an input changes.
    hidden : sequence of str, optional
        Fields without an editor: they keep the value they were given.

    Attributes
    ----------
    editors : dict
        ``{field: editor}``; an editor reads, puts and shows the reason.
    inputs : dict
        ``{field: element}`` of the fields with one input.
    groups : dict
        ``{field: SettingsForm}`` of the nested dataclasses.
    """

    GRID = "grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-x-4 gap-y-1 w-full items-start"

    def __init__(self, cls: type, value: Any, language: str, t: Callable[..., str], marker: str,
                 options: Optional[Dict[str, Sequence[str]]] = None, nested: bool = False,
                 on_change: Optional[Callable[[], Any]] = None, hidden: Sequence[str] = ()) -> None:
        self.cls = cls
        self.language = language
        self.t = t
        self.marker = marker
        self.on_change = on_change
        self.specs = {s.name: s for s in field_specs(cls) if s.name not in hidden}
        self.kept = {name: getattr(value, name) for name in hidden}
        self.about = {name: info(cls, name) for name in self.specs}
        self.ranges = ranges(cls)
        self.options = dict(options or {})
        self.editors: Dict[str, Any] = {}
        self.inputs: Dict[str, Any] = {}
        self.groups: Dict[str, SettingsForm] = {}
        self.sections: Dict[str, Any] = {}
        self.section_of: Dict[str, str] = {}
        for key in GROUPS:
            names = [n for n in self.specs if self.about[n].group == key]
            if not names:
                continue
            for name in names:
                self.section_of[name] = key
            if nested:
                ui.label(group_title(key, language)).classes("text-sm font-medium text-gray-800 mt-2").mark(
                    f"{marker}-group-{key}")
                self._fields(names, value)
            else:
                with ui.expansion(group_title(key, language), value=key in OPEN_GROUPS).classes(
                        "w-full gf-group").mark(f"{marker}-group-{key}") as section:
                    self._fields(names, value)
                self.sections[key] = section

    # -- texts -------------------------------------------------------------------------------

    def text(self, texts: Tuple[str, str]) -> str:
        """The German or English text of a pair, by the language of the page."""
        return texts[0] if self.language == "de" else texts[1]

    def label(self, name: str) -> str:
        """The label of a field: its name in words, its symbol, its unit."""
        about = self.about[name]
        return self.text(about.label) + (f" {self.t('in_unit')} {about.unit}" if about.unit else "")

    def help(self, name: str) -> str:
        """The help of a field in the language of the page, and its name in the notebook."""
        about = self.about[name]
        text = self.text(about.help) or self.specs[name].help
        return f"{text}\n{self.t('notebook_name', name=name)}".strip()

    def labels(self) -> Dict[str, str]:
        """``{field: label}`` of this form and its nested forms."""
        out = {name: self.label(name) for name in self.specs}
        for group in self.groups.values():
            out = {**group.labels(), **out}
        return out

    # -- building ------------------------------------------------------------------------------

    def _fields(self, names: Sequence[str], value: Any) -> None:
        """The editors of ``names``: the single inputs and the ranges in a grid, then the tables and records."""
        small = [n for n in names if self.specs[n].kind in CELL_KINDS + ("pair",)]
        if small:
            with ui.element("div").classes(self.GRID):
                for name in small:
                    if self.specs[name].kind == "pair":
                        self.editors[name] = _Pair(self, self.specs[name], self.label(name), self.help(name),
                                                   getattr(value, name), f"{self.marker}-{name}")
                    else:
                        self._cell(name, getattr(value, name))
        for name in names:
            spec, about = self.specs[name], self.about[name]
            held, marker = getattr(value, name), f"{self.marker}-{name}"
            if spec.kind == "table":
                alt = self.text(about.alt) if about.alt else None
                self.editors[name] = _Table(self, self.label(name), self.help(name), held, marker, about.shape,
                                            about.columns, spec.optional, spec.default, alt)
            elif spec.kind == "record":
                self.editors[name] = _Record(self, spec, about, self.label(name), self.help(name), held, marker)
            elif spec.kind == "group":
                ui.label(self.help(name).split("\n")[0]).classes("text-xs text-gray-500")
                with ui.column().classes("w-full gap-1").mark(marker):
                    self.groups[name] = SettingsForm(spec.group, held, self.language, self.t, marker, nested=True,
                                                     on_change=self.on_change, hidden=REPLACED.get(name, ()))

    def _cell(self, name: str, value: Any) -> None:
        options = self.options.get(name, self.about[name].options or None)
        cell = _Cell(self, self.specs[name], self.label(name), value, f"{self.marker}-{name}", options=options,
                     own_values=self.about[name].values, help_text=self.help(name))
        self.editors[name] = cell
        self.inputs[name] = cell.element

    # -- values --------------------------------------------------------------------------------

    def _check(self, name: str, value: Any) -> None:
        """What the run needs of a value: a required field is filled, a number lies in its range."""
        about = self.about[name]
        if about.required and (_empty(value) or (isinstance(value, str) and not value.strip())):
            raise Invalid("required")
        limits = self.ranges.get(name)
        if limits is not None:
            numbers = [value] if _is_number(value) else (
                [v for v in value if _is_number(v)] if isinstance(value, (list, tuple)) else [])
            if not all(limits.holds(float(v)) for v in numbers):
                raise Invalid("out_of_range", range=range_text(limits, about.scale, about.unit, self.language))

    def read(self, mark: bool = True) -> Any:
        """
        The settings in the inputs.

        Parameters
        ----------
        mark : bool, optional
            Show the reason at every field that holds no value and open its
            group. False only asks whether the form holds settings.

        Returns
        -------
        object
            An instance of the dataclass.

        Raises
        ------
        FormError
            If an input holds no value of its field, a required field is
            empty or a number lies outside its range (the reason is shown at
            the field, its group is opened) or the dataclass refuses the
            values.
        """
        values: Dict[str, Any] = {}
        failed: List[str] = []
        for name in self.specs:
            if name in self.groups:
                try:
                    values[name] = self.groups[name].read(mark)
                except FormError as exc:
                    failed.extend(exc.labels or [self.label(name)])
                    if mark:
                        self._open(name)
                continue
            editor = self.editors[name]
            if mark:
                editor.error(None)
            try:
                values[name] = editor.read()
                self._check(name, values[name])
            except Invalid as exc:
                failed.append(self.label(name))
                if mark:
                    editor.error(self.t(exc.key, **exc.values))
                    self._open(name)
        if failed:
            raise FormError(labels=failed)
        try:
            return self.cls(**self.kept, **values)
        except (TypeError, ValueError) as exc:
            raise FormError(readable(str(exc), self.labels())) from exc

    def _open(self, name: str) -> None:
        """Open the group of a field, so that its reason is seen."""
        section = self.sections.get(self.section_of.get(name, ""))
        if section is not None:
            section.value = True

    def set(self, value: Any) -> None:
        """Show the settings ``value`` (an instance of the dataclass) in the inputs."""
        self.kept = {name: getattr(value, name) for name in self.kept}
        for name in self.specs:
            self.put(name, getattr(value, name))

    def put(self, name: str, value: Any) -> None:
        """Show the value of one field in its editor."""
        if name in self.groups:
            self.groups[name].set(value)
        else:
            self.editors[name].put(value)

    def snapshot(self) -> Dict[str, Any]:
        """
        What the inputs hold now, to draw the form anew (in another language, say).

        Returns
        -------
        dict
            Per field ``(True, value)`` if its editor holds a value -- it is
            written again in the language of the new form --, ``(False, held)``
            with what it holds if not; a group as a dict of its own.
        """
        out: Dict[str, Any] = {}
        for name in self.specs:
            if name in self.groups:
                out[name] = self.groups[name].snapshot()
                continue
            editor = self.editors[name]
            try:
                out[name] = (True, editor.read())
            except Invalid:
                out[name] = (False, editor.raw())
            editor.error(None)
        return out

    def restore(self, snapshot: Dict[str, Any]) -> None:
        """Put back what :meth:`snapshot` returned."""
        for name, held in snapshot.items():
            if name in self.groups:
                self.groups[name].restore(held)
            elif name in self.editors:
                ok, value = held
                if ok:
                    self.editors[name].put(value)
                else:
                    self.editors[name].put_raw(value)

    def set_options(self, name: str, values: Sequence[str]) -> None:
        """New values of the choice of a text field (the value typed stays)."""
        self.editors[name].set_options(values)
