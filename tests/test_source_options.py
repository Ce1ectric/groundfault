# -*- coding: utf-8 -*-
"""Source of the forecast from staged tests and measured earth faults (V4 to V7): the full line-to-earth voltage of
the faulted phase as the source of the equivalent, and the magnitude form U_q/√(|Z_q|² + R_F²) as a free choice – in
the equivalent source and in the network model. Synthetic phasors with known solution."""
import math

import numpy as np
import pytest

from groundfault import equivalent_source as es
from groundfault import forecast as nm
from groundfault import formulas as fml
from groundfault import i18n

SEQ = ("zero", "pos", "neg")


def polar(r, deg):
    return r * np.exp(1j * np.deg2rad(deg))


# order 5 (negative sequence) with a positive-sequence level of a quarter, order 7 (positive sequence) with a
# negative-sequence level of a fifth; small zero-sequence levels (invented values)
LEVELS = {5: {"zero": polar(2.0, 6), "pos": polar(15.0, -17), "neg": polar(60.0, 40)},
          7: {"zero": polar(1.0, 0), "pos": polar(10.0, -23), "neg": polar(2.0, 57)}}
ZQ = {5: 9.7 - 8.0j, 7: 1.2 - 2.2j}
DRIFTS = ((0.0, 1.0), (2.5, polar(1.1, 17)), (5.0, polar(0.9, -11)))


def _measurement(name, Z, phase, drift=1.0, IG=30.0):
    """Thevenin at the fault location with the full pre-fault voltage of the faulted phase: I'_m = −U_x,m/(Z_q,m + Z)
    with U_x = Σ p_s·U_s over the three sequences (L1-L2 reference); ``drift`` changes every level of the test
    alike."""
    I, Uv = {1: complex(IG)}, {1: {"zero": 1e4 + 0j, "pos": 1.15e4 + 0j}}
    for m, U in LEVELS.items():
        U = {s: drift * u for s, u in U.items()}
        I[m] = -sum(es.phase_factor(s, phase) * u for s, u in U.items()) / (ZQ[m] + Z)
        Uv[m] = U
    ih = math.sqrt(sum(abs(v) ** 2 for k, v in I.items() if k > 1))
    return es.SourceMeasurement(name, complex(Z), "", "v2", 50.0, 0.0, I, {}, U_pre=Uv, U_post=Uv, U_complex=True,
                                IRES=math.hypot(IG, ih), faulted_phase=phase, IH_sum=ih)


def _series(phase="L1"):
    return [_measurement("%g Ω" % z, z, phase, drift=d) for z, d in DRIFTS]


def _phase_voltage(m, phase="L1"):
    """|U_x| of the test without drift."""
    return abs(sum(es.phase_factor(s, phase) * u for s, u in LEVELS[m].items()))


# ------------------------------------------------------------------------------------ full line-to-earth voltage
@pytest.mark.parametrize("phase", ["L1", "L2", "L3"])
def test_full_line_to_earth_voltage_gives_the_source_of_the_network(phase):
    """With the full line-to-earth voltage of the faulted phase the fitted and the measured source give Z_q exactly,
    the Thevenin check 1∠0° and the current at any earthing impedance – beyond the tested range too."""
    fitted = es.fit_equivalent_source(_series(phase), reference="pre_fault", voltage="phase")
    measured = es.measured_source(fitted)
    assert fitted.settings["voltage"] == measured.settings["voltage"] == "phase"
    for m, Zq in ZQ.items():
        F, G = fitted.fits[m], measured.fits[m]
        assert F.Zq == pytest.approx(Zq, abs=1e-9) and F.resid_rel < 1e-9
        assert abs(F.thevenin) == pytest.approx(1.0) and abs(np.angle(F.thevenin)) < 1e-9
        assert F.level_reference == pytest.approx(_phase_voltage(m, phase))       # the middle test has |drift| = 1
        assert G.Zq == pytest.approx(Zq, abs=1e-9) and G.method == "measured"
        for Z_E in (0.0, 20.0, 3.0 + 4.0j):
            assert G.current(Z_E) == pytest.approx(_phase_voltage(m, phase) / abs(Zq + Z_E))
    assert not [h for h in fitted.hints if 'voltage="phase"' in h]


def test_natural_sequence_alone_misses_the_other_sequences():
    """The default – the level of the natural sequence – misses the other sequences: a hint names the orders and
    their deviation, the level table shows both voltages, and the measured source forecasts a wrong current beyond
    the tested range. A series fitted with one voltage is not switched silently."""
    series = _series()
    with i18n.language("en"):
        fitted = es.fit_equivalent_source(series, reference="pre_fault")
        assert fitted.settings["voltage"] == "sequence"
        hint = [h for h in fitted.hints if h.startswith("The full line-to-earth voltage of the faulted phase")]
        dev = {m: 100 * (_phase_voltage(m) / abs(LEVELS[m][es.natural_sequence(m)]) - 1) for m in ZQ}
        assert len(hint) == 1 and "m = 5: %+.0f %%" % dev[5] in hint[0] and "m = 7: %+.0f %%" % dev[7] in hint[0]
        with pytest.raises(ValueError, match='voltage=.sequence.'):
            es.measured_source(fitted, voltage="phase")
    table = fitted.level_table().set_index(["order", "measurement"])
    row = table.loc[(5, "0 Ω")]
    assert row["U_pre_V"] == pytest.approx(60.0) and row["U_phase_pre_V"] == pytest.approx(_phase_voltage(5))
    assert row["U_phase_post_V"] == pytest.approx(_phase_voltage(5))
    assert row["phase_vs_sequence_pct"] == pytest.approx(dev[5])
    measured = es.measured_source(fitted)
    assert measured.settings["voltage"] == "sequence" and hint[0] in measured.hints
    G = measured.fits[5]
    assert G.level_reference == pytest.approx(60.0)
    assert abs(G.current(20.0) / (_phase_voltage(5) / abs(ZQ[5] + 20.0)) - 1) > 0.05
    # the same series with the full voltage: no hint
    assert not [h for h in es.fit_equivalent_source(series, reference="pre_fault", voltage="phase").hints
                if "line-to-earth voltage" in h]


def test_measured_source_from_one_test_with_the_full_voltage():
    """One test calibrates the measured source with the full line-to-earth voltage; the measurements of a series are
    fitted with it first."""
    one = es.measured_source([_measurement("0 Ω", 0.0, "L2")], reference="pre_fault", voltage="phase")
    assert one.settings["voltage"] == "phase" and one.settings["form"] == "complex"
    direct = es.measured_source(_series("L3"), reference="pre_fault", voltage="phase")
    for m, Zq in ZQ.items():
        assert one.fits[m].Zq == pytest.approx(Zq, abs=1e-9)
        assert direct.fits[m].Zq == pytest.approx(Zq, abs=1e-9)
    with pytest.raises(ValueError, match="voltage"):
        es.fit_equivalent_source(_series(), voltage="line")


def test_full_voltage_falls_back_to_the_sequence_with_a_hint():
    """Without a known faulted phase or without complex levels the full voltage cannot be formed: the level of the
    sequence is used, with a hint per order."""
    series = _series()
    for mm in series:
        mm.faulted_phase = ""
    assert np.isnan(series[0].phase_level(5))
    with i18n.language("en"):
        F = es.fit_equivalent_source(series, reference="pre_fault", voltage="phase").fits[5]
    assert any(h.startswith("full line-to-earth voltage of the faulted phase not available") for h in F.hints)
    assert F.level_reference == pytest.approx(60.0)
    series = _series()
    for mm in series:
        mm.U_complex = False
    with i18n.language("de"):
        F = es.fit_equivalent_source(series, reference="pre_fault", voltage="phase").fits[5]
    assert F.normalization == "magnitude"
    assert any("keine komplexen Pegel" in h for h in F.hints)
    assert any(h.startswith("volle Leiter-Erde-Spannung des Fehlerleiters nicht verfügbar") for h in F.hints)


def test_phase_level_of_a_measurement():
    """U_x = U_0 + p_pos·U_pos + p_neg·U_neg with the phase factors of the faulted phase, before, after or the mean."""
    mm = _measurement("x", 0.0, "L2")
    U = LEVELS[7]
    expect = U["zero"] + es.phase_factor("pos", "L2") * U["pos"] + es.phase_factor("neg", "L2") * U["neg"]
    assert mm.phase_level(7) == pytest.approx(expect)
    assert mm.phase_level(7, "pre_fault", "L1") == pytest.approx(U["zero"] + U["pos"] + U["neg"])
    del mm.U_pre[7]["zero"]
    assert np.isnan(mm.phase_level(7, "pre_fault"))


# ------------------------------------------------------------------------------------ magnitude form
def test_magnitude_form_formula():
    """R_q = 0 with |Z_q| and the sign of X_q kept; for R_q ≥ 0 and an ohmic R_F the current is at least the one of
    the complex form."""
    assert fml.magnitude_form(3 + 4j) == 5j and fml.magnitude_form(3 - 4j) == -5j
    assert fml.SOURCE_FORMS == ("complex", "magnitude")
    rng = np.random.default_rng(1)
    for _ in range(200):
        Zq = complex(rng.uniform(0, 20), rng.uniform(-20, 20))
        R = rng.uniform(0, 50)
        assert abs(fml.magnitude_form(Zq) + R) <= abs(Zq + R) + 1e-12
        assert abs(fml.magnitude_form(Zq) + R) == pytest.approx(math.hypot(abs(Zq), R))


def test_magnitude_form_of_the_measured_source():
    """``form="magnitude"``: Z_q → j·sign(X_q)·|Z_q| for every order of the measured source – the short-circuit
    current stays the measured one, at an ohmic Z_E the current is |U_q|/√(|Z_q|² + Z_E²) and at least the one of the
    complex form (R_q ≥ 0); every forecast of the series uses it."""
    fitted = es.fit_equivalent_source(_series(), reference="pre_fault", voltage="phase")
    plain = es.measured_source(fitted)
    with i18n.language("en"):
        mag = es.measured_source(fitted, form="magnitude")
        with pytest.raises(ValueError, match="form"):
            es.measured_source(fitted, form="angle")
    assert plain.settings["form"] == "complex" and mag.settings["form"] == "magnitude"
    assert any(h.startswith("Magnitude form for the orders [5, 7]") for h in mag.hints)
    for m, Zq in ZQ.items():
        F, G = plain.fits[m], mag.fits[m]
        assert G.Zq == pytest.approx(fml.magnitude_form(Zq), abs=1e-9) and G.Rq_fixed and not F.Rq_fixed
        assert G.current(0.0) == pytest.approx(F.current(0.0))
        for R in (2.0, 10.0, 50.0):
            assert G.current(R) == pytest.approx(F.level_reference / math.hypot(abs(Zq), R))
            assert G.current(R) >= F.current(R)
    e = es.ires_at_impedance(mag, 10.0, rest=False)
    assert e["parts"][5] == pytest.approx(mag.fits[5].current(10.0))
    one = es.measured_source([_measurement("0 Ω", 0.0, "L1")], reference="pre_fault", voltage="phase",
                             form="magnitude")
    assert one.fits[5].Zq == pytest.approx(fml.magnitude_form(ZQ[5]), abs=1e-9)


# ------------------------------------------------------------------------------------ network model
def _fault_data(name, Z_F, phase="L3", U5=polar(220.0, -35), U7=polar(110.0, 50)):
    """Staged test of the network model: busbar phasors and fault current through Z_F (exact model, sequence
    impedances below, angle-method orientation)."""
    net = {5: (U5, 1.0 + 1.5j, 9.0 + 2.0j, 8.0 + 1.0j), 7: (U7, 12.0 + 0.5j, 1.0 - 6.0j, 2.0 - 5.0j)}
    pf = {s: es.phase_factor(s, phase) for s in SEQ}
    U_pre, U_fault, I = {}, {}, {}
    for m, (U, Z0, Z1, Z2) in net.items():
        pre = {s: 0j for s in SEQ}
        pre[es.natural_sequence(m)] = U
        Im = -sum(pf[s] * pre[s] for s in SEQ) / ((Z0 + Z1 + Z2) / 3 + Z_F)
        dU = {"zero": Z0 * Im / (3 * pf["zero"]), "pos": Z1 * Im / (3 * pf["pos"]), "neg": Z2 * Im / (3 * pf["neg"])}
        U_pre[m], U_fault[m], I[m] = pre, {s: pre[s] + dU[s] for s in SEQ}, Im
    IH = math.sqrt(sum(abs(v) ** 2 for v in I.values()))
    return nm.FaultData(name=name, kind="test", U_pre=U_pre, U_fault=U_fault, faulted_phase=phase, I=I,
                        Z_F=complex(Z_F), Iw=20.0, Iv=25.0, IH_sum=IH)


def test_magnitude_form_in_the_network_model():
    """``form="magnitude"`` in the network model: Z_q of every order → j·sign(X_q)·|Z_q| in the source terms, the
    forecast, the checks between the tests and at a measurement outside the model."""
    model = nm.NetworkModel("net")
    for z in (0.0, 2.5, 5.0):
        model.add_test(_fault_data("%g" % z, z))
    T = model.source_terms()
    M = model.source_terms(form="magnitude")
    for m in (5, 7):
        assert M[m].Zq == pytest.approx(fml.magnitude_form(T[m].Zq)) and M[m].kind == T[m].kind
    U = {5: 220.0, 7: 110.0}
    with i18n.language("en"):
        c = model.forecast(U, Z_F=4.0, rest_A=None)
        f = model.forecast(U, Z_F=4.0, rest_A=None, form="magnitude")
        with pytest.raises(ValueError, match="form"):
            model.forecast(U, form="angle")
    assert any(h.startswith("Magnitude form") for h in f.hints) and not any("Magnitude form" in h for h in c.hints)
    for m in (5, 7):
        assert f.currents.loc["value", m] == pytest.approx(U[m] / math.hypot(abs(T[m].Zq), 4.0))
        assert f.currents.loc["value", m] >= c.currents.loc["value", m]             # R_q ≥ 0 here
    loo, plain = (x[x["order"].isin([5, 7])] for x in (model.cross_check(form="magnitude"), model.cross_check()))
    assert len(loo) == 6 and (loo["I_forecast_A"].to_numpy() >= plain["I_forecast_A"].to_numpy() - 1e-9).all()
    v = model.verify(_fault_data("x", 7.0), form="magnitude").set_index("order")
    assert v.loc[5, "I_forecast_A"] == pytest.approx(220.0 / math.hypot(abs(T[5].Zq), 7.0))
