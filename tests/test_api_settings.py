# -*- coding: utf-8 -*-
"""The settings of the workflows: a text option names its values in its annotation (``Literal``) – the GUI offers
them as a choice – and they are the values the library checks; a number has the range of its quantity; the demo
values are those of the notebooks."""
import dataclasses

import pytest

import groundfault as gf
from groundfault import dsp, earthing, equivalent_source, evaluation, formulas
from groundfault.api import (INTERVAL_FIELDS, CampaignSettings, EvolvingFaultSettings, MeasurementSettings,
                             NetworkModelSettings, WithoutFaultSettings, demo_measurements, options, ranges)
from groundfault.forecast import model, network_data

SETTINGS = [MeasurementSettings, CampaignSettings, WithoutFaultSettings, NetworkModelSettings, EvolvingFaultSettings,
            gf.Settings]


def _default(f):
    return f.default if f.default is not dataclasses.MISSING else f.default_factory()


@pytest.mark.parametrize("cls", SETTINGS, ids=lambda c: c.__name__)
def test_every_text_option_names_its_values_and_its_default_is_one_of_them(cls):
    named = options(cls)
    for f in dataclasses.fields(cls):
        if f.name in named:
            assert _default(f) in named[f.name], (cls.__name__, f.name)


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
    assert set(options(cls)[name]) - {None} == set(values)          # None: not set (an optional field)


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


@pytest.mark.parametrize("cls, values", [
    (MeasurementSettings, dict(z_fault=-3.0)),                       # an additional impedance is a resistance
    (MeasurementSettings, dict(limits=(60.0, -90.0))),
    (MeasurementSettings, dict(u_tp=0.0)),
    (MeasurementSettings, dict(pq_quantile=1.5)),
    (MeasurementSettings, dict(steady_state=(4.4, 2.6))),            # the end before the start
    (MeasurementSettings, dict(pre_fault=(-0.2, 1.8))),
    (MeasurementSettings, dict(post_fault=(7.0,))),                  # half an interval
    (CampaignSettings, dict(z_e=-1.0)),
    (WithoutFaultSettings, dict(z_f=(0.0, -2.5))),
    (WithoutFaultSettings, dict(u_n=0.0)),
    (NetworkModelSettings, dict(tolerance_coverage=1.0)),
    (NetworkModelSettings, dict(z_f=-1.0)),
])
def test_a_value_outside_its_physical_range_is_refused_when_the_settings_are_made(cls, values):
    with pytest.raises(ValueError, match=next(iter(values))):
        cls(**values)


def test_the_ranges_of_a_settings_class_are_public_data():
    """A front end reads the ranges to check an input before a run; the library checks them all the same."""
    found = ranges(MeasurementSettings)
    assert found["z_fault"].text == "≥ 0" and found["z_fault"].holds(0.0) and not found["z_fault"].holds(-0.1)
    assert found["u_tp"].text == "> 0" and not found["u_tp"].holds(0.0)
    assert found["pq_quantile"].text == "> 0 … ≤ 1" and found["pq_quantile"].holds(1.0)
    assert set(found) <= {f.name for f in dataclasses.fields(MeasurementSettings)}
    assert "steady_state" in INTERVAL_FIELDS and "steady_state" not in found


@pytest.mark.parametrize("cls", SETTINGS, ids=lambda c: c.__name__)
def test_the_defaults_and_the_demo_values_lie_in_their_ranges(cls):
    if cls is gf.Settings:
        return
    cls()
    cls.demo_values()
