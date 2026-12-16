# -*- coding: utf-8 -*-
"""The settings of the workflows: a text option names its values in its annotation (``Literal``) – the GUI offers
them as a choice – and they are the values the library checks; the demo values are those of the notebooks."""
import dataclasses
import typing

import pytest

import groundfault as gf
from groundfault import dsp, earthing, equivalent_source, evaluation, formulas
from groundfault.api import (CampaignSettings, EvolvingFaultSettings, MeasurementSettings, NetworkModelSettings,
                             WithoutFaultSettings, demo_measurements)
from groundfault.forecast import model, network_data

SETTINGS = [MeasurementSettings, CampaignSettings, WithoutFaultSettings, NetworkModelSettings, EvolvingFaultSettings,
            gf.Settings]


def _options(annotation):
    """The values of the ``Literal`` in an annotation, also inside ``Optional``/``Union`` (there with False and True
    for a ``bool``)."""
    if typing.get_origin(annotation) is typing.Literal:
        return tuple(typing.get_args(annotation))
    args = typing.get_args(annotation)
    literal = tuple(v for a in args for v in _options(a))
    return literal + ((False, True) if literal and bool in args else ())


def _default(f):
    return f.default if f.default is not dataclasses.MISSING else f.default_factory()


@pytest.mark.parametrize("cls", SETTINGS, ids=lambda c: c.__name__)
def test_every_text_option_names_its_values_and_its_default_is_one_of_them(cls):
    hints = typing.get_type_hints(cls)
    named = {f.name: _options(hints[f.name]) for f in dataclasses.fields(cls)}
    for f in dataclasses.fields(cls):
        if named[f.name]:
            assert _default(f) in named[f.name] + (None,), (cls.__name__, f.name)


@pytest.mark.parametrize("cls, name, values", [
    (gf.Settings, "window", dsp.WINDOWS),
    (gf.Settings, "dc", dsp.DC_FILTERS),
    (gf.Settings, "thd_reference", evaluation._THD_REFERENCES),
    (gf.Settings, "transformer_voltage", evaluation._TRANSFORMER_VOLTAGES),
    (MeasurementSettings, "groundmeas_uncertain", earthing.UNCERTAIN_MODES),
    (MeasurementSettings, "groundmeas_units", earthing.UNIT_CHOICES),
    (CampaignSettings, "groundmeas_units", earthing.UNIT_CHOICES),
    (CampaignSettings, "level", equivalent_source._LEVELS),
    (CampaignSettings, "method", equivalent_source._METHODS),
    (CampaignSettings, "source_impedance", equivalent_source._IMPEDANCES),
    (CampaignSettings, "source_voltage", equivalent_source.SOURCE_VOLTAGES),
    (CampaignSettings, "source_form", formulas.SOURCE_FORMS),
    (WithoutFaultSettings, "resistance", network_data.RESISTANCE_RULES),
    (NetworkModelSettings, "how", model._HOW),
])
def test_the_values_are_those_the_library_checks(cls, name, values):
    assert set(_options(typing.get_type_hints(cls)[name])) == set(values)


def test_the_demo_of_a_measurement_is_that_of_the_notebook():
    s = MeasurementSettings.demo_values("en")
    assert (s.campaign, s.file, s.demo) == ("2026-01-15_Demo", "raw/SUB/SUB_0_10_000kHz.cfg", True)
    assert (s.steady_state, s.pre_fault, s.post_fault) == ((2.6, 4.4), (0.2, 1.8), (7.0, 8.8))
    assert s.pq_files == ("raw/PQ/SUB_PQ_export.csv",) and s.z_fault == 0.0
    de = MeasurementSettings.demo_values("de", z_fault=None)
    assert de.file == "1_Rohdaten/UW/UW_0_10_000kHz.cfg" and de.pq_files == ("1_Rohdaten/PQ/UW_PQ_Export.csv",)
    assert de.z_fault is None


def test_the_demo_of_a_campaign_is_that_of_the_notebook():
    s = CampaignSettings.demo_values("en")
    assert s.demo and s.measurements == demo_measurements("en") and s.z_e == 2.5
    assert s.pq_files == ("raw/PQ/SUB_PQ_export.csv",)
    assert s.report == dict(network="20 kV network of the demo substation", authors=["Demo author"], expansion=True,
                            places={"SUB": "Demo substation", "Station_Elm_Road": "Station Elm Road"})
    de = CampaignSettings.demo_values("de", z_e=None)
    assert de.measurements == demo_measurements("de") and de.z_e is None
    assert de.pq_files == ("1_Rohdaten/PQ/UW_PQ_Export.csv",) and de.report["places"]["UW"] == "Demo-Umspannwerk"
