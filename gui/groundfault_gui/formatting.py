# groundfault_gui/formatting.py
"""
Number formatting and parsing -- the only arithmetic the GUI does.

Taken from ``groundinsight_gui.formatting`` (the ground family looks alike);
keep the two in step. A front end computes no physics, it formats the
numbers of the library: four significant digits and the decimal separator
of the language; parsing reads a typed value back with either separator,
because a German user types ``0,8``. All are pure functions, tested on
their own.
"""

import math
from typing import Any, Optional

__all__ = ["DASH", "format_number", "header_min_width", "number_formatter", "parse_number"]

#: Shown where the library gives no value (None or a non-finite number).
DASH = "–"


def format_number(value: Optional[float], language: str, digits: int = 4) -> str:
    """
    Format a number for display.

    Parameters
    ----------
    value : float or None
        The number; ``None`` and non-finite values show as a dash.
    language : {"de", "en"}
        ``"de"`` uses a decimal comma.
    digits : int, optional
        Significant digits (Python's ``g`` format). Default 4.

    Returns
    -------
    str
        The text.

    Examples
    --------
    >>> format_number(187.54548718780015, "de")
    '187,5'
    >>> format_number(None, "en")
    '–'
    """
    if value is None or isinstance(value, bool):
        return DASH
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return DASH
    text = f"{number:.{digits}g}"
    return text.replace(".", ",") if language == "de" else text


def number_formatter(locale: str, digits: int, scale: float = 1.0) -> str:
    """
    The AG Grid value formatter of a number column: a number as :func:`format_number` writes it.

    The digits and the decimal separator are the locale's; a magnitude below
    ``1e-4`` is written with an exponent as Python's ``g`` format writes it
    (``1,424e-10``), not as a run of zeros. Above the digits a grid keeps
    every digit of the integer part (``12350``).

    Parameters
    ----------
    locale : str
        ``"de-DE"`` or ``"en-US"``.
    digits : int
        Significant digits.
    scale : float, optional
        Factor applied before formatting: ``100`` shows a ratio in percent.

    Returns
    -------
    str
        A JavaScript arrow function for a ``:valueFormatter``; a missing or
        non-numeric value shows as a dash.

    Examples
    --------
    >>> number_formatter("de-DE", 4).startswith("p => {")
    True
    """
    options = f"{{maximumSignificantDigits: {digits}, useGrouping: false}}"
    return (
        f"p => {{ const v = {scale!r} * Number(p.value); "
        f"if (p.value == null || p.value === '' || !Number.isFinite(v)) return '{DASH}'; "
        f"const a = Math.abs(v); "
        f"if (a !== 0 && Number(a.toPrecision({digits})) < 1e-4) {{ "
        f"const [m, e] = v.toExponential({digits - 1}).split('e'); "
        f"return Number(m).toLocaleString('{locale}', {options}) + 'e' + (e[0] === '-' ? '-' : '+') "
        f"+ e.replace(/^[+-]/, '').padStart(2, '0'); }} "
        f"return v.toLocaleString('{locale}', {options}); }}"
    )


def header_min_width(header: str) -> int:
    """
    The narrowest a grid column may get without breaking a word of its header.

    A header wraps between its words; a word wider than its column is cut
    into pieces. Eight pixels a character and room for the sort icon and the
    padding keep the longest word whole; the column names of groundfault are
    long words joined by underscores, so the underscore separates words too.

    Parameters
    ----------
    header : str
        The header text.

    Returns
    -------
    int
        The ``minWidth`` in pixels, at least 80.

    Examples
    --------
    >>> header_min_width("U_E_fehlerbedingt_V"), header_min_width("Bus")
    (144, 80)
    """
    longest = max((len(word) for word in header.replace("_", " ").split()), default=0)
    return max(80, 8 * longest + 40)


def parse_number(value: Any) -> float:
    """
    Read a number typed into a field, with a decimal comma or point.

    Parameters
    ----------
    value : str, int or float
        The value. A string may use ``,`` or ``.`` as decimal separator and
        an exponent (``1e3``); thousands separators are not accepted.

    Returns
    -------
    float
        The finite number.

    Raises
    ------
    ValueError
        For an empty text, text that is no number, a boolean, ``None`` and
        non-finite numbers.

    Examples
    --------
    >>> parse_number("0,8")
    0.8
    """
    if isinstance(value, bool) or value is None:
        raise ValueError(f"not a number: {value!r}")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip()
        if text.count(",") > 1 or ("," in text and "." in text):
            raise ValueError(f"not a number: {value!r}")
        try:
            number = float(text.replace(",", "."))
        except ValueError:
            raise ValueError(f"not a number: {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"not a finite number: {value!r}")
    return number
