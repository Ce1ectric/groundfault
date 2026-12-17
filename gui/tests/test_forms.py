# gui/tests/test_forms.py
"""
The forms built from the settings of a workflow: the editor of every field,
its label and help in both languages, and the way a typed text becomes a
value of the field and back -- without a browser.
"""

import dataclasses

import pytest

import groundfault as gf
from groundfault.api import (CampaignSettings, EvolvingFaultSettings, MeasurementSettings, NetworkModelSettings,
                             Range, WithoutFaultSettings)
from groundfault_gui.fields import FIELDS, GROUPS, info, value_label
from groundfault_gui.forms import (CELL_KINDS, FieldSpec, field_help, field_specs, format_value, parse_value,
                                   range_text, readable)

ALL = [MeasurementSettings, CampaignSettings, WithoutFaultSettings, NetworkModelSettings, EvolvingFaultSettings,
       gf.Settings]

#: Fields without an editor of their own: they take the notation of the notebook and say so in their help.
EXPERT = {"alignment", "intervals", "stage_settings", "sensors", "lost"}


def _spec(cls, name):
    return next(s for s in field_specs(cls) if s.name == name)


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_every_field_has_an_editor_a_label_and_a_help_text_in_both_languages(cls):
    specs = field_specs(cls)
    assert [s.name for s in specs] == [f.name for f in dataclasses.fields(cls)]
    assert {s.kind for s in specs} <= set(CELL_KINDS) | {"pair", "table", "record", "group"}
    for spec in specs:
        about = info(cls, spec.name)
        assert f"{cls.__name__}.{spec.name}" in FIELDS or spec.name in FIELDS, spec.name
        assert all(about.label) and all(about.help) and about.group in GROUPS, spec.name
        assert spec.name not in about.label, spec.name                    # words, not the name of the variable
        if spec.kind in ("table", "record"):
            assert about.columns and all(all(c.label) for c in about.columns), spec.name


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_only_the_fields_for_experts_ask_for_the_notation_of_the_notebook(cls):
    literal = {s.name for s in field_specs(cls) if s.kind == "literal"}
    assert literal <= EXPERT
    for name in literal:
        assert "Fachleute" in info(cls, name).help[0] and "experts" in info(cls, name).help[1]


@pytest.mark.parametrize("cls, name, kind, optional", [
    (MeasurementSettings, "demo", "switch", False),
    (MeasurementSettings, "z_fault", "number", True),
    (MeasurementSettings, "file", "text", False),
    (MeasurementSettings, "measurement", "text", True),
    (MeasurementSettings, "steady_state", "pair", True),
    (MeasurementSettings, "r_typical", "pair", True),
    (MeasurementSettings, "limits", "numbers", False),
    (MeasurementSettings, "pq_files", "texts", False),
    (MeasurementSettings, "pq_factors", "table", True),
    (MeasurementSettings, "role_overrides", "table", False),
    (MeasurementSettings, "alignment", "literal", True),
    (MeasurementSettings, "settings", "group", False),
    (CampaignSettings, "measurements", "table", False),
    (CampaignSettings, "orders", "integers", False),
    (CampaignSettings, "ig_choice", "number", False),
    (CampaignSettings, "report", "record", True),
    (gf.Settings, "thd_max_order", "integer", False),
    (gf.Settings, "T_hop", "number", True),
    (gf.Settings, "harmonics", "integers", False),
    (WithoutFaultSettings, "z_t_from_recordings", "choice", True),
    (WithoutFaultSettings, "recordings", "texts", True),
    (WithoutFaultSettings, "reference", "record", True),
    (WithoutFaultSettings, "voltages", "table", True),
    (WithoutFaultSettings, "transfer_impedance", "table", True),
    (NetworkModelSettings, "factor", "number", False),
    (NetworkModelSettings, "z_f", "number", False),
    (NetworkModelSettings, "campaigns", "texts", False),
    (NetworkModelSettings, "line", "record", True),
    (EvolvingFaultSettings, "exclude", "table", False),
    (EvolvingFaultSettings, "decay_ms", "numbers", False),
    (EvolvingFaultSettings, "reference", "texts", True),
])
def test_the_editor_follows_the_annotation(cls, name, kind, optional):
    spec = _spec(cls, name)
    assert (spec.kind, spec.optional) == (kind, optional)


def test_a_text_option_is_a_choice_of_its_values():
    assert _spec(gf.Settings, "window").choices == ("hann", "hann_periodic", "rectangular")
    assert _spec(WithoutFaultSettings, "resistance").choices == (None, "constant", "proportional")
    assert _spec(MeasurementSettings, "groundmeas_export").choices == ("replace", False, True)
    assert _spec(WithoutFaultSettings, "z_t_from_recordings").choices == (None, False, True)
    assert _spec(MeasurementSettings, "settings").group is gf.Settings


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_every_option_is_shown_as_a_word_of_the_language(cls):
    for spec in field_specs(cls):
        for value in spec.choices + spec.words:
            own = info(cls, spec.name).values
            german, english = value_label(value, "de", own), value_label(value, "en", own)
            assert german and english and "_" not in german + english, (spec.name, value)


def test_a_list_of_values_keeps_its_container():
    assert _spec(NetworkModelSettings, "campaigns").container is list
    assert _spec(MeasurementSettings, "limits").container is tuple
    assert _spec(WithoutFaultSettings, "recordings").single            # one pattern is the pattern, not a list


def test_the_units_are_scaled_for_reading():
    shown = {name: (info(WithoutFaultSettings, name).unit, info(WithoutFaultSettings, name).scale)
             for name in ("u_n", "u_le", "s_rt", "u_k", "d", "i_c", "r_hv")}
    assert shown == {"u_n": ("kV", 1e3), "u_le": ("kV", 1e3), "s_rt": ("MVA", 1e6), "u_k": ("%", 0.01),
                     "d": ("%", 0.01), "i_c": ("A", 1.0), "r_hv": ("Ω", 1.0)}
    assert _spec(WithoutFaultSettings, "s_rt").scale == 1e6


def test_the_help_text_of_the_docstring():
    helps = field_help(MeasurementSettings)
    assert helps["u_tp"] == helps["reference_current"]                     # one entry for several fields
    assert "touch voltage" in helps["u_tp"]
    assert helps["groundmeas_timestamp"].startswith("The earthing measurements in groundmeas")   # two header lines
    sign = field_help(WithoutFaultSettings)["sign"]                         # the cross-references as plain names
    assert "mv_network_series" in sign and "][" not in sign and "groundfault.transformer" not in sign
    assert "``" not in field_help(gf.Settings)["dc"]


@pytest.mark.parametrize("spec, value, language, text", [
    (FieldSpec("x", "number"), 0.5, "de", "0,5"),
    (FieldSpec("x", "number"), 0.5, "en", "0.5"),
    (FieldSpec("x", "number"), 20000.0, "de", "20000"),
    (FieldSpec("x", "number"), 1e-5, "de", "1e-05"),
    (FieldSpec("x", "number"), None, "de", ""),
    (FieldSpec("x", "number", scale=1e3), 20000.0, "de", "20"),
    (FieldSpec("x", "number", scale=1e3), 11547.005383792515, "de", "11,54700538"),
    (FieldSpec("x", "number", scale=1e6), 40e6, "en", "40"),
    (FieldSpec("x", "number", scale=0.01), 0.03, "de", "3"),
    (FieldSpec("x", "number", words=("max",)), "max", "de", "Maximum"),
    (FieldSpec("x", "number", free=True), {5: 2.5}, "de", "{5: 2.5}"),
    (FieldSpec("x", "integer"), 40, "de", "40"),
    (FieldSpec("x", "text"), "raw/SUB/x.cfg", "de", "raw/SUB/x.cfg"),
    (FieldSpec("x", "text"), None, "de", ""),
    (FieldSpec("x", "numbers"), (0.0, 2.5, 5.0), "de", "0; 2,5; 5"),
    (FieldSpec("x", "numbers"), (0.0, 2.5, 5.0), "en", "0; 2.5; 5"),
    (FieldSpec("x", "numbers"), (), "de", ""),
    (FieldSpec("x", "numbers", words=("model",), empty_word=True), (), "de", "keine"),
    (FieldSpec("x", "numbers", words=("model",), empty_word=True), "model", "en", "from the model"),
    (FieldSpec("x", "integers"), (5, 7), "de", "5; 7"),
    (FieldSpec("x", "integers"), tuple(range(1, 26)), "de", "1–25"),
    (FieldSpec("x", "integers"), (1, 2, 3, 5, 6, 7, 8), "de", "1; 2; 3; 5–8"),
    (FieldSpec("x", "integers", words=("auto",)), "auto", "en", "automatic"),
    (FieldSpec("x", "texts"), ("V1", "V2", "V3"), "de", "V1; V2; V3"),
    (FieldSpec("x", "texts", single=True), "campaigns/*/raw/*.cfg", "de", "campaigns/*/raw/*.cfg"),
    (FieldSpec("x", "literal"), {"IF2": [(2.31, 2.35)]}, "de", "{'IF2': [(2.31, 2.35)]}"),
    (FieldSpec("x", "literal"), None, "de", ""),
])
def test_a_value_as_text(spec, value, language, text):
    assert format_value(spec, value, language) == text


def test_a_numpy_value_is_written_as_a_plain_literal():
    import numpy as np
    assert format_value(FieldSpec("x", "literal"), (np.float64(1.5), np.int64(2)), "de") == "(1.5, 2)"


@pytest.mark.parametrize("spec, text, value", [
    (FieldSpec("x", "number"), "0,5", 0.5),
    (FieldSpec("x", "number"), " 1e3 ", 1000.0),
    (FieldSpec("x", "number", optional=True), "", None),
    (FieldSpec("x", "number", default=0.03), "", 0.03),
    (FieldSpec("x", "number", scale=1e3), "20", 20000.0),
    (FieldSpec("x", "number", scale=1e3), "11,547", 11547.0),
    (FieldSpec("x", "number", scale=0.01), "7", 0.07),
    (FieldSpec("x", "number", scale=0.01), "2,5", 0.025),
    (FieldSpec("x", "number", words=("max", "median")), "Maximum", "max"),
    (FieldSpec("x", "number", words=("max", "median")), "median", "median"),
    (FieldSpec("x", "number", free=True), "{5: (2+1j)}", {5: 2 + 1j}),
    (FieldSpec("x", "integer"), "40", 40),
    (FieldSpec("x", "text", optional=True), " ", None),
    (FieldSpec("x", "text"), "abc", "abc"),
    (FieldSpec("x", "numbers"), "60; 90; 120,5", (60.0, 90.0, 120.5)),
    (FieldSpec("x", "numbers", container=list), "60", [60.0]),
    (FieldSpec("x", "numbers", default=()), "", ()),
    (FieldSpec("x", "numbers", words=("model",), empty_word=True, default="model"), "Keine", ()),
    (FieldSpec("x", "numbers", words=("model",), empty_word=True, default="model"), "aus dem Modell", "model"),
    (FieldSpec("x", "integers"), "5;7", (5, 7)),
    (FieldSpec("x", "integers"), "1–25", tuple(range(1, 26))),
    (FieldSpec("x", "integers"), "1-3; 7", (1, 2, 3, 7)),
    (FieldSpec("x", "integers", words=("auto",)), "automatisch", "auto"),
    (FieldSpec("x", "texts"), "V1; V2 ;V3", ("V1", "V2", "V3")),
    (FieldSpec("x", "texts", container=list), "a", ["a"]),
    (FieldSpec("x", "texts", single=True, optional=True), "a/*.cfg", "a/*.cfg"),
    (FieldSpec("x", "texts", single=True, optional=True), "a.cfg; b.cfg", ("a.cfg", "b.cfg")),
    (FieldSpec("x", "literal"), "{'T_win': 0.04}", {"T_win": 0.04}),
    (FieldSpec("x", "literal", optional=True), "", None),
])
def test_a_typed_text_as_value(spec, text, value):
    read = parse_value(spec, text)
    assert read == value and type(read) is type(value)


@pytest.mark.parametrize("spec, text, key", [
    (FieldSpec("x", "number"), "abc", "number_expected"),
    (FieldSpec("x", "number"), "(2.6, 4.4)", "number_expected"),          # no notation of Python in a number field
    (FieldSpec("x", "integer"), "2,5", "integer_expected"),
    (FieldSpec("x", "numbers"), "60, 90", "numbers_expected"),            # the comma is the decimal sign
    (FieldSpec("x", "integers"), "5; x", "integers_expected"),
    (FieldSpec("x", "literal"), "(2.6, 4.4", "literal_expected"),
    (FieldSpec("x", "literal"), "__import__('os')", "literal_expected"),
    (FieldSpec("x", "number", free=True), "{5: ", "literal_expected"),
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
            if spec.kind not in CELL_KINDS or spec.kind in ("switch", "choice"):
                continue
            value = getattr(defaults, spec.name)
            again = parse_value(spec, format_value(spec, value, language))
            assert again == value and type(again) is type(value), (cls.__name__, spec.name, value, again)


def test_a_range_in_words_and_in_the_unit_of_the_field():
    assert range_text(Range(0.0), unit="Ω", language="de") == "mindestens 0 Ω"
    assert range_text(Range(0.0, low_included=False), 1e3, "kV", "en") == "greater than 0 kV"
    assert range_text(Range(0.0, 1.0, low_included=False), 0.01, "%", "de") == "größer als 0 und höchstens 100 %"


def test_a_message_of_the_library_names_the_labels_of_the_form():
    labels = {"post_fault": "Bereich nach dem Fehler in s", "z_fault": "Zusatzimpedanz Z_F in Ω", "file": "Aufzeichnung"}
    assert readable("Bereich post_fault=(7.0, 8.8) liegt nicht in 0 … 8,000 s", labels) == \
        "Bereich „Bereich nach dem Fehler in s“ = (7.0, 8.8) liegt nicht in 0 … 8,000 s"
    assert readable("z_fault=-3.0 liegt außerhalb", labels).startswith("„Zusatzimpedanz Z_F in Ω“ = -3.0")
    assert readable("profile.cfg fehlt", labels) == "profile.cfg fehlt"         # a word inside a name stays
