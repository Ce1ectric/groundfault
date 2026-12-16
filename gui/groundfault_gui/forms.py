# groundfault_gui/forms.py
"""
Forms built from the settings of a workflow.

Every field of a settings dataclass of ``groundfault.api`` gets one input,
labelled with the field's name -- the name of the variable in section 1 of
the notebook, in lower case -- and with its entry under *Attributes* of the
class docstring as help text. The annotation of a field decides the input:

=========================================  ====================================
annotation                                 input
=========================================  ====================================
``bool``                                   switch
``Literal[...]`` (also with ``None`` or    choice of the values (``None``: –)
``bool`` in a ``Union``), ``Optional[bool]``
``int``, ``float`` (also ``Optional``)     number, with the decimal separator
                                           of the page
``str`` (also ``Optional``)                text
a dataclass                                a form of its own (an expansion)
anything else                              a Python literal as in the notebook:
                                           ``(2.6, 4.4)``, ``{5: 250.0}``
=========================================  ====================================

An empty input is ``None`` where the field may be ``None`` and the field's
default otherwise. The values are handed to the dataclass unchanged; it and
the workflow check them as they check those of a notebook.
"""

import ast
import dataclasses
import inspect
import re
import types
import typing
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from nicegui import ui

from .formatting import parse_number

__all__ = ["FieldSpec", "FormError", "SettingsForm", "field_help", "field_specs", "format_value", "parse_value"]

#: Literal values longer than this are edited in a text area that spans the form.
LONG_LITERAL = 48

#: Shown for ``None`` in a choice.
NONE_LABEL = "–"

_REFERENCE = re.compile(r"\[`?([^`\]]+)`?\]\[[^\]]*\]")       # [`name`][groundfault.module.name]
_BARE_REFERENCE = re.compile(r"\[`([^`\]]+)`\]")              # [`groundfault.module`]


@dataclass(frozen=True)
class FieldSpec:
    """
    The input of one field.

    Attributes
    ----------
    name : str
        Name of the field (the label of the input).
    kind : {"switch", "choice", "number", "integer", "text", "literal", "group"}
        The input.
    optional : bool
        Whether the field may be ``None`` (an empty input).
    choices : tuple
        The values of a choice.
    help : str
        Help text from the docstring of the dataclass.
    group : type, optional
        The dataclass of a group.
    default : Any
        The default of the field (an empty input of a field that may not be ``None``).
    """

    name: str
    kind: str
    optional: bool = False
    choices: Tuple[Any, ...] = ()
    help: str = ""
    group: Optional[type] = None
    default: Any = None


class FormError(ValueError):
    """A form holds inputs that are no value of their field; the reason is shown at each of them."""


def _plain(text: str) -> str:
    """A docstring text without its cross-references and code marks."""
    text = _BARE_REFERENCE.sub(r"\1", _REFERENCE.sub(r"\1", text))
    return " ".join(text.replace("``", "").replace("`", "").split())


def field_help(cls: type) -> Dict[str, str]:
    """
    The help texts of the fields: the entries under *Attributes* of the docstring.

    An entry may name several fields (``u_tp, f_factor : float``) and its
    names may take more than one line; every field it names gets its text.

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


def _spec(f: dataclasses.Field, annotation: Any, help_text: str) -> FieldSpec:
    members, optional = _members(annotation)
    common = dict(optional=optional, help=help_text, default=_default(f))
    literal = [m for m in members if typing.get_origin(m) is typing.Literal]
    if literal and all(m in literal or m is bool for m in members):
        choices = tuple(v for m in literal for v in typing.get_args(m)) + ((False, True) if bool in members else ())
        return FieldSpec(f.name, "choice", choices=((None,) if optional else ()) + choices, **common)
    if members == [bool]:
        if optional:
            return FieldSpec(f.name, "choice", choices=(None, False, True), **common)
        return FieldSpec(f.name, "switch", **common)
    if members == [int]:
        return FieldSpec(f.name, "integer", **common)
    if members and set(members) <= {int, float}:
        return FieldSpec(f.name, "number", **common)
    if members == [str]:
        return FieldSpec(f.name, "text", **common)
    if len(members) == 1 and dataclasses.is_dataclass(members[0]):
        return FieldSpec(f.name, "group", group=members[0], **common)
    return FieldSpec(f.name, "literal", **common)


def field_specs(cls: type) -> List[FieldSpec]:
    """
    The inputs of the fields of a settings dataclass, in their order.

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
    return [_spec(f, hints[f.name], helps.get(f.name, "")) for f in dataclasses.fields(cls) if f.init]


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


def format_value(spec: FieldSpec, value: Any, language: str) -> str:
    """
    The text of a value in the input of its field.

    Parameters
    ----------
    spec : FieldSpec
        The input.
    value : Any
        The value of the field.
    language : {"de", "en"}
        Language of the page: a number gets its decimal separator.

    Returns
    -------
    str
        The text; empty for ``None``.

    Examples
    --------
    >>> format_value(FieldSpec("u_n", "number"), 20e3, "de"), format_value(FieldSpec("d", "number"), 0.03, "de")
    ('20000', '0,03')
    """
    if value is None:
        return ""
    if spec.kind in ("number", "integer"):
        text = str(int(value)) if spec.kind == "integer" else repr(float(value))
        text = text[:-2] if text.endswith(".0") else text
        return text.replace(".", ",") if language == "de" else text
    if spec.kind == "literal":
        return repr(_python(value))
    return str(value)


def parse_value(spec: FieldSpec, text: Any) -> Any:
    """
    The value of a typed text.

    Parameters
    ----------
    spec : FieldSpec
        The input.
    text : str
        What was typed (a number may have a decimal comma).

    Returns
    -------
    Any
        The value: ``None`` for an empty input of a field that may be
        ``None``, the default of the field for an empty one otherwise.

    Raises
    ------
    ValueError
        With the key of the reason (``number_expected``, ``integer_expected``,
        ``literal_expected``) as message.

    Examples
    --------
    >>> parse_value(FieldSpec("steady_state", "literal", optional=True), "(2.6, 4.4)")
    (2.6, 4.4)
    """
    text = text.strip() if isinstance(text, str) else ("" if text is None else str(text))
    if text == "":
        return None if spec.optional else spec.default
    if spec.kind in ("number", "integer"):
        try:
            number = parse_number(text)
        except ValueError:
            raise ValueError("number_expected") from None
        if spec.kind == "integer":
            if number != int(number):
                raise ValueError("integer_expected")
            return int(number)
        return number
    if spec.kind == "literal":
        try:
            return ast.literal_eval(text)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            raise ValueError("literal_expected") from None
    return text


def _choice_label(value: Any) -> str:
    return NONE_LABEL if value is None else str(value)


class SettingsForm:
    """
    The inputs of a settings dataclass.

    The fields named in ``main`` come first; the others sit in an expansion
    *more settings*, a nested dataclass in an expansion of its own. Every
    input is marked ``<marker>-<field>``.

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
    main : sequence of str, optional
        Fields shown at once; all if empty.
    options : dict, optional
        ``{field: values}``: a text field becomes a choice of these values (a
        value may also be typed).
    """

    def __init__(self, cls: type, value: Any, language: str, t: Callable[..., str], marker: str,
                 main: Sequence[str] = (), options: Optional[Dict[str, Sequence[str]]] = None) -> None:
        self.cls = cls
        self.language = language
        self.t = t
        self.marker = marker
        self.specs = {s.name: s for s in field_specs(cls)}
        self.options = dict(options or {})
        self.choices: Dict[str, List[Any]] = {n: list(s.choices) for n, s in self.specs.items() if s.kind == "choice"}
        self.inputs: Dict[str, Any] = {}
        self.groups: Dict[str, SettingsForm] = {}
        first = [n for n in self.specs if n in main] if main else list(self.specs)
        self._fields(first, value)
        rest = [n for n in self.specs if n not in first]
        if rest:
            with ui.expansion(t("more_settings"), icon="tune").classes("w-full gf-more").mark(f"{marker}-more"):
                self._fields(rest, value)

    # -- building ------------------------------------------------------------------

    def _fields(self, names: Sequence[str], value: Any) -> None:
        """The inputs of ``names``: a grid of inputs, then the groups."""
        with ui.element("div").classes("grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-x-4 gap-y-1 w-full"):
            for name in names:
                if self.specs[name].kind != "group":
                    self._input(self.specs[name], getattr(value, name))
        for name in names:
            spec = self.specs[name]
            if spec.kind == "group":
                with ui.expansion(name, icon="settings").classes("w-full").mark(f"{self.marker}-{name}"):
                    if spec.help:
                        ui.label(spec.help).classes("text-xs text-gray-500")
                    self.groups[name] = SettingsForm(spec.group, getattr(value, name), self.language, self.t,
                                                     f"{self.marker}-{name}")

    def _input(self, spec: FieldSpec, value: Any) -> None:
        marker = f"{self.marker}-{spec.name}"
        if spec.kind == "switch":
            element = ui.switch(spec.name, value=bool(value))
        elif spec.kind == "choice":
            element = ui.select(self._choice_options(spec.name, value), label=spec.name,
                                value=self.choices[spec.name].index(value))
        elif spec.name in self.options:
            values = [str(v) for v in self.options[spec.name]]
            text = format_value(spec, value, self.language)
            element = ui.select(values + ([text] if text and text not in values else []), label=spec.name,
                                value=text or None, with_input=True, new_value_mode="add-unique")
        else:
            text = format_value(spec, value, self.language)
            if spec.kind == "literal" and (len(text) > LONG_LITERAL or "\n" in text):
                element = ui.textarea(spec.name, value=text).props("autogrow").classes("col-span-full gf-literal")
            else:
                element = ui.input(spec.name, value=text)
                if spec.kind == "literal":
                    element.classes("gf-literal")
        element.classes("w-full")
        if spec.help:
            with element:
                ui.tooltip(spec.help).classes("max-w-md text-sm")
        self.inputs[spec.name] = element.mark(marker)

    def _choice_options(self, name: str, value: Any) -> Dict[int, str]:
        """The options of a choice by index; a value that is none of them (an alias, say) is added."""
        if value not in self.choices[name]:
            self.choices[name].append(value)
        return {i: _choice_label(v) for i, v in enumerate(self.choices[name])}

    # -- values --------------------------------------------------------------------

    def _value(self, name: str) -> Any:
        """The value of one input (a group: its dataclass)."""
        spec = self.specs[name]
        if spec.kind == "group":
            return self.groups[name].read()
        element = self.inputs[name]
        if spec.kind == "switch":
            return bool(element.value)
        if spec.kind == "choice":
            return self.choices[name][element.value]
        return parse_value(spec, element.value)

    def read(self) -> Any:
        """
        The settings in the inputs.

        Returns
        -------
        object
            An instance of the dataclass.

        Raises
        ------
        FormError
            If an input holds no value of its field (the reason is shown at
            the input) or the dataclass refuses the values.
        """
        values: Dict[str, Any] = {}
        failed = []
        for name in self.specs:
            element = self.inputs.get(name)
            if element is not None and hasattr(element, "error"):
                element.error = None
            try:
                values[name] = self._value(name)
            except FormError:
                failed.append(name)
            except ValueError as exc:
                failed.append(name)
                element.error = self.t(str(exc))
        if failed:
            raise FormError(", ".join(failed))
        try:
            return self.cls(**values)
        except (TypeError, ValueError) as exc:
            raise FormError(str(exc)) from exc

    def set(self, value: Any) -> None:
        """Show the settings ``value`` (an instance of the dataclass) in the inputs."""
        for name, spec in self.specs.items():
            if spec.kind == "group":
                self.groups[name].set(getattr(value, name))
            else:
                self._put(name, getattr(value, name))

    def _put(self, name: str, value: Any) -> None:
        """Show the value of a field in its input."""
        spec, element = self.specs[name], self.inputs[name]
        if hasattr(element, "error"):
            element.error = None
        if spec.kind == "switch":
            element.value = bool(value)
        elif spec.kind == "choice":
            element.options = self._choice_options(name, value)
            element.update()
            element.value = self.choices[name].index(value)
        else:
            self._put_text(name, format_value(spec, value, self.language))

    def _put_text(self, name: str, text: Any) -> None:
        """Put a text into an input (a text field with a choice of values gets it as a further value)."""
        element = self.inputs[name]
        if name in self.options:
            if text and text not in element.options:
                element.options = list(element.options) + [text]
                element.update()
            element.value = text or None
        else:
            element.value = text

    def snapshot(self) -> Dict[str, Any]:
        """
        What the inputs hold now, to draw the form anew (in another language, say).

        Returns
        -------
        dict
            Per field ``(True, value)`` if its input holds a value -- it is
            written again in the language of the new form --, ``(False, text)``
            if not; a group as a dict of its own.
        """
        out: Dict[str, Any] = {}
        for name in self.specs:
            if name in self.groups:
                out[name] = self.groups[name].snapshot()
                continue
            try:
                out[name] = (True, self._value(name))
            except ValueError:
                out[name] = (False, self.inputs[name].value)
        return out

    def restore(self, snapshot: Dict[str, Any]) -> None:
        """Put back what :meth:`snapshot` returned."""
        for name, held in snapshot.items():
            if name in self.groups:
                self.groups[name].restore(held)
            elif name in self.inputs:
                ok, value = held
                if ok:
                    self._put(name, value)
                else:
                    self._put_text(name, value)

    def set_options(self, name: str, values: Sequence[str]) -> None:
        """New values of the choice of a text field (the value typed stays)."""
        element = self.inputs[name]
        current = element.value
        values = [str(v) for v in values]
        element.options = values + ([current] if current and current not in values else [])
        element.update()
