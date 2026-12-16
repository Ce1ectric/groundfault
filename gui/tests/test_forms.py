# gui/tests/test_forms.py
"""
The forms built from the settings of a workflow: the kind of input of every
field, its help text from the docstring, and the way a typed text becomes a
value of the field and back -- without a browser.
"""

import dataclasses

import pytest

import groundfault as gf
from groundfault.api import (CampaignSettings, EvolvingFaultSettings, MeasurementSettings, NetworkModelSettings,
                             WithoutFaultSettings)
from groundfault_gui.forms import FieldSpec, field_help, field_specs, format_value, parse_value

ALL = [MeasurementSettings, CampaignSettings, WithoutFaultSettings, NetworkModelSettings, EvolvingFaultSettings,
       gf.Settings]


def _spec(cls, name):
    return next(s for s in field_specs(cls) if s.name == name)


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_every_field_has_an_input_and_a_help_text(cls):
    specs = field_specs(cls)
    assert [s.name for s in specs] == [f.name for f in dataclasses.fields(cls)]
    assert {s.kind for s in specs} <= {"switch", "choice", "number", "integer", "text", "literal", "group"}
    assert [s.name for s in specs if not s.help] == []


@pytest.mark.parametrize("cls, name, kind, optional", [
    (MeasurementSettings, "demo", "switch", False),
    (MeasurementSettings, "z_fault", "number", True),
    (MeasurementSettings, "file", "text", False),
    (MeasurementSettings, "measurement", "text", True),
    (MeasurementSettings, "steady_state", "literal", True),
    (MeasurementSettings, "limits", "literal", False),
    (MeasurementSettings, "settings", "group", False),
    (gf.Settings, "thd_max_order", "integer", False),
    (gf.Settings, "T_hop", "number", True),
    (WithoutFaultSettings, "z_t_from_recordings", "choice", True),
    (NetworkModelSettings, "factor", "literal", False),
])
def test_the_kind_of_input_follows_the_annotation(cls, name, kind, optional):
    spec = _spec(cls, name)
    assert (spec.kind, spec.optional) == (kind, optional)


def test_a_text_option_is_a_choice_of_its_values():
    assert _spec(gf.Settings, "window").choices == ("hann", "hann_periodic", "rectangular")
    assert _spec(WithoutFaultSettings, "resistance").choices == (None, "constant", "proportional")
    assert _spec(MeasurementSettings, "groundmeas_export").choices == ("replace", False, True)
    assert _spec(WithoutFaultSettings, "z_t_from_recordings").choices == (None, False, True)
    assert _spec(MeasurementSettings, "settings").group is gf.Settings


def test_the_help_text_comes_from_the_docstring():
    helps = field_help(MeasurementSettings)
    assert helps["u_tp"] == helps["reference_current"]                     # one entry for several fields
    assert "touch voltage" in helps["u_tp"]
    assert helps["groundmeas_timestamp"].startswith("The earthing measurements in groundmeas")   # two header lines
    sign = field_help(WithoutFaultSettings)["sign"]                         # the cross-references as plain names
    assert "mv_network_series" in sign and "][" not in sign and "groundfault.transformer" not in sign
    assert "``" not in field_help(gf.Settings)["dc"]


@pytest.mark.parametrize("kind, value, language, text", [
    ("number", 0.5, "de", "0,5"),
    ("number", 0.5, "en", "0.5"),
    ("number", 20000.0, "de", "20000"),
    ("number", 1e-5, "de", "1e-05"),
    ("number", None, "de", ""),
    ("integer", 40, "de", "40"),
    ("text", "raw/SUB/x.cfg", "de", "raw/SUB/x.cfg"),
    ("text", None, "de", ""),
    ("literal", (2.6, 4.4), "de", "(2.6, 4.4)"),
    ("literal", {5: 250.0}, "de", "{5: 250.0}"),
    ("literal", None, "de", ""),
])
def test_a_value_as_text(kind, value, language, text):
    assert format_value(FieldSpec("x", kind), value, language) == text


def test_a_numpy_value_is_written_as_a_plain_literal():
    import numpy as np
    assert format_value(FieldSpec("x", "literal"), (np.float64(1.5), np.int64(2)), "de") == "(1.5, 2)"


@pytest.mark.parametrize("spec, text, value", [
    (FieldSpec("x", "number"), "0,5", 0.5),
    (FieldSpec("x", "number"), " 1e3 ", 1000.0),
    (FieldSpec("x", "number", optional=True), "", None),
    (FieldSpec("x", "number", default=0.03), "", 0.03),
    (FieldSpec("x", "integer"), "40", 40),
    (FieldSpec("x", "text", optional=True), " ", None),
    (FieldSpec("x", "text"), "abc", "abc"),
    (FieldSpec("x", "literal"), "(2.6, 4.4)", (2.6, 4.4)),
    (FieldSpec("x", "literal"), "60, 90, 120", (60, 90, 120)),
    (FieldSpec("x", "literal", optional=True), "", None),
    (FieldSpec("x", "literal", default=()), "", ()),
    (FieldSpec("x", "literal"), "{5: (0.1+0.2j)}", {5: 0.1 + 0.2j}),
])
def test_a_typed_text_as_value(spec, text, value):
    assert parse_value(spec, text) == value


@pytest.mark.parametrize("spec, text, key", [
    (FieldSpec("x", "number"), "abc", "number_expected"),
    (FieldSpec("x", "integer"), "2,5", "integer_expected"),
    (FieldSpec("x", "literal"), "(2.6, 4.4", "literal_expected"),
    (FieldSpec("x", "literal"), "__import__('os')", "literal_expected"),
])
def test_a_text_that_is_no_value_names_the_reason(spec, text, key):
    with pytest.raises(ValueError, match=key):
        parse_value(spec, text)


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_the_defaults_survive_the_round_trip_through_the_texts(cls):
    """Every default of a settings class written into its input and read again is the default (both languages)."""
    defaults = cls()
    for language in ("de", "en"):
        for spec in field_specs(cls):
            if spec.kind in ("switch", "choice", "group"):
                continue
            value = getattr(defaults, spec.name)
            again = parse_value(spec, format_value(spec, value, language))
            assert again == value or (again == list(value) if isinstance(value, tuple) else False), \
                (cls.__name__, spec.name, value, again)
