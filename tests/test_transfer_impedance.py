# -*- coding: utf-8 -*-
"""Earthing impedance per order: the fault impedance as a complex value per order in the forecasts, the earth
potential rise per order U_E,n = |I_F,n|·|T_n| and the weighting τ_n = |T_n|/T_1 of the assessment."""
import math

import numpy as np
import pandas as pd
import pytest

from groundfault import equivalent_source, i18n
from groundfault import forecast as fc
from groundfault import formulas as fml

T = {1: complex(1.6, 0.4), 5: complex(1.2, 1.5), 7: complex(1.0, 2.2)}     # an overhead-line station: |T_n| rises


def test_weights_and_weighted_current():
    """τ_n = |T_n|/|T_1|; √(I_G² + Σ(τ_n·I_n)²)·|T_1| is the earth potential rise √Σ U_E,n² – so the weighted current
    against F·U_Tp/T_1 is the earth potential rise against F·U_Tp. No order without its weight."""
    tau = fml.transfer_weights(T)
    assert tau[1] == pytest.approx(1.0)
    assert tau[5] == pytest.approx(abs(T[5]) / abs(T[1])) and tau[7] == pytest.approx(abs(T[7]) / abs(T[1]))
    I = {1: 20.0, 5: 12.0, 7: 6.0}
    w = fml.weighted_residual_current(I[1], {5: I[5], 7: I[7]}, tau)
    assert w == pytest.approx(math.sqrt(20 ** 2 + (tau[5] * 12) ** 2 + (tau[7] * 6) ** 2))
    U_E = fml.earth_potential_rise(I, T)
    assert U_E == pytest.approx({m: I[m] * abs(T[m]) for m in I})
    assert w * abs(T[1]) == pytest.approx(math.sqrt(sum(v ** 2 for v in U_E.values())))
    with i18n.language("en"):
        with pytest.raises(ValueError, match="order 1"):
            fml.transfer_weights({5: 1.0})
        with pytest.raises(ValueError, match="11"):
            fml.weighted_residual_current(20.0, {5: 12.0, 11: 3.0}, tau)
        with pytest.raises(ValueError, match="11"):
            fml.earth_potential_rise({5: 12.0, 11: 3.0}, T)


U_LE = 20e3 / math.sqrt(3)
I_C, I_L = 300.0, 310.0
U = {5: 150.0, 7: 80.0}
Z_UP = {m: fc.at_order(1.9, m, 0.03) for m in U}
Z_MV = {5: complex(1.0, -8.0), 7: complex(0.8, -6.0)}


def test_v3_with_the_fault_impedance_per_order_and_the_earth_potential_rise():
    """V3 with Z_F per order equals the single orders with their own Z_F; with T the table gives |T_n| and U_E,n =
    I_n·|T_n| per order and √Σ U_E,n² in the row I_H."""
    ZF = {5: complex(0.5, 0.6), 7: complex(0.4, 0.9)}
    t = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_F=ZF, I_L=I_L, Z_mv=Z_MV, T=T, v0_to_v2=False)
    rows = t[t.order != "I_H"].set_index("order")
    for m in U:
        want = fc.network_estimate(U[m], m, Z_MV[m], Z_UP[m], I_C, U_LE, Z_F=ZF[m], I_L=I_L)
        assert rows.loc[m, "V3_A"] == pytest.approx(want)
        assert fc.network_estimate(U[m], m, Z_MV[m], Z_UP[m], I_C, U_LE, Z_F=ZF, I_L=I_L) == pytest.approx(want)
        assert rows.loc[m, "Z_F_Ohm"] == pytest.approx(abs(ZF[m]))
        assert rows.loc[m, "T_Ohm"] == pytest.approx(abs(T[m]))
        assert rows.loc[m, "U_E_V"] == pytest.approx(rows.loc[m, "V3_A"] * abs(T[m]))
    h = t[t.order == "I_H"].iloc[0]
    assert h.U_E_V == pytest.approx(math.sqrt((rows.U_E_V ** 2).sum()))
    # variants: a value and a mapping – numbered
    two = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_F=[0.0, ZF], I_L=I_L, Z_mv=Z_MV, v0_to_v2=False)
    assert list(two.variant) == [1, 1, 1, 2, 2, 2] and list(two.order) == [5, 7, "I_H", 5, 7, "I_H"]
    assert two.V3_A.iloc[3] == pytest.approx(rows.loc[5, "V3_A"])
    plain = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_F=[0.0, 5.0], I_L=I_L, Z_mv=Z_MV, v0_to_v2=False)
    assert "variant" not in plain.columns and "U_E_V" not in plain.columns          # as before
    with i18n.language("en"):
        with pytest.raises(ValueError, match="7"):
            fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_F={5: 0.5}, I_L=I_L, Z_mv=Z_MV, v0_to_v2=False)
        with pytest.raises(ValueError, match="7"):
            fc.estimates_without_fault(U, I_C, U_LE, Z_UP, I_L=I_L, Z_mv=Z_MV, T={1: 1.0, 5: 1.0},
                                       v0_to_v2=False)


def _model():
    model = fc.NetworkModel("T")
    for Z in (0.0, 5.0):
        model.add_test(fc.fault_data_from_values(
            "T%g" % Z, {5: {"pos": 0j, "neg": complex(200.0)}, 7: {"pos": complex(100.0), "neg": 0j}},
            {5: {"zero": complex(50.0), "pos": 0j, "neg": complex(195.0)},
             7: {"zero": complex(30.0), "pos": complex(98.0), "neg": 0j}},
            I={5: 10.0 / (1 + Z / 10), 7: 5.0 / (1 + Z / 10)}, Z_F=Z))
    return model


def test_network_model_with_the_fault_impedance_per_order_and_the_earth_potential_rise():
    """The forecast with Z_F per order equals the forecasts with the single values; with T the table gives |T_n|,
    U_E,n per order, U_E of the harmonics, of the fundamental and in total – and the weighted current."""
    model = _model()
    ZF = {5: complex(0.5, 0.6), 7: complex(0.4, 0.9)}
    f = model.forecast({5: 200.0, 7: 100.0}, Z_F=ZF, fundamental_A=20.0, rest_A=0.0, T=T)
    tab = f.table().set_index("order")
    for m in (5, 7):
        single = model.forecast({5: 200.0, 7: 100.0}, Z_F=ZF[m], fundamental_A=20.0, rest_A=0.0).table()
        assert tab.loc[m, "I_forecast_A"] == pytest.approx(single.set_index("order").loc[m, "I_forecast_A"])
        assert tab.loc[m, "T_Ohm"] == pytest.approx(abs(T[m]))
        assert tab.loc[m, "U_E_V"] == pytest.approx(tab.loc[m, "I_forecast_A"] * abs(T[m]))
    UH = math.sqrt(tab.loc[5, "U_E_V"] ** 2 + tab.loc[7, "U_E_V"] ** 2)
    assert tab.loc["U_E_H", "U_E_V"] == pytest.approx(UH)
    assert tab.loc["U_E_1", "U_E_V"] == pytest.approx(20.0 * abs(T[1]))
    assert tab.loc["U_E", "U_E_V"] == pytest.approx(math.hypot(20.0 * abs(T[1]), UH))
    w = f.weighted_IRES(fml.transfer_weights(T))
    assert w.iloc[0] == pytest.approx(tab.loc["U_E", "U_E_V"] / abs(T[1]))
    plain = model.forecast({5: 200.0, 7: 100.0}, Z_F=ZF[5], rest_A=0.0)
    assert "T_Ohm" not in plain.table().columns and "U_E_V" not in plain.table().columns      # as before
    with pytest.raises(ValueError):
        plain.earth_potential_rise()
    rest = model.forecast({5: 200.0, 7: 100.0}, Z_F=ZF, fundamental_A=20.0, rest_A=3.0, T=T)
    with pytest.raises(ValueError):
        rest.weighted_IRES(fml.transfer_weights(T))                   # the remainder needs its own weight
    w2 = rest.weighted_IRES(fml.transfer_weights(T), tau_rest=2.0).iloc[0]
    assert w2 == pytest.approx(math.sqrt(w.iloc[0] ** 2 + (2.0 * 3.0) ** 2))
    with pytest.raises(ValueError):
        model.forecast({5: 200.0, 7: 100.0}, Z_F=ZF, T={1: 1.0, 5: 2.0})          # T of order 7 missing


def test_equivalent_source_with_the_earthing_impedance_per_order(demo_results):
    """ires_at_impedance with Z_E per order equals the orders at their own Z_E."""
    entry = [dict(file=p, Z=Z, name="%g Ω" % Z) for Z, (_, _, p, _) in sorted(demo_results.items())]
    series = equivalent_source.fit_equivalent_source(equivalent_source.load_series(entry), normalization="complex")
    orders = sorted(series.fits)
    ZE = {m: complex(1.0 + 0.1 * m, 0.2 * m) for m in orders}
    per = equivalent_source.ires_at_impedance(series, ZE)
    for m in orders:
        single = equivalent_source.ires_at_impedance(series, ZE[m])
        assert per["parts"][m] == pytest.approx(single["parts"][m])
    assert per["IH"] == pytest.approx(math.sqrt(sum(v ** 2 for v in per["parts"].values()) + per["IH_rest"] ** 2))
    with pytest.raises(ValueError):
        equivalent_source.ires_at_impedance(series, {orders[0]: 1.0})


def test_zero_sequence_currents_and_the_fundamental_without_an_earth_fault():
    """The orders of the zero sequence have no estimate without an earth fault – their source arises in the fault. A
    current per such order, given by the user, enters I_H; with the fundamental the table ends with I_1 and I_RES, and
    with T the earth potential rise covers all of them."""
    T0 = {**T, 3: complex(1.1, 0.9), 9: complex(0.8, 2.6)}
    t = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, I_L=I_L, Z_mv=Z_MV, v0_to_v2=False,
                                   zero_sequence_A={3: 12.0, 9: 2.0}, fundamental_A=25.0, T=T0)
    assert list(t.order) == [3, 5, 7, 9, "I_H", "I_1", "I_RES"]
    rows = t.set_index("order")
    assert list(rows.given) == [True, False, False, True, False, True, False]
    assert rows.loc[3, "V3_A"] == 12.0 and np.isnan(rows.loc[3, "U_V"])
    est = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, I_L=I_L, Z_mv=Z_MV, v0_to_v2=False).set_index("order")
    IH = math.sqrt(est.loc[5, "V3_A"] ** 2 + est.loc[7, "V3_A"] ** 2 + 12.0 ** 2 + 2.0 ** 2)
    assert rows.loc["I_H", "V3_A"] == pytest.approx(IH)
    assert rows.loc["I_1", "V3_A"] == 25.0 and rows.loc["I_RES", "V3_A"] == pytest.approx(math.hypot(25.0, IH))
    assert rows.loc[9, "U_E_V"] == pytest.approx(2.0 * abs(T0[9]))
    UH = math.sqrt(sum((rows.loc[m, "V3_A"] * abs(T0[m])) ** 2 for m in (3, 5, 7, 9)))
    assert rows.loc["I_H", "U_E_V"] == pytest.approx(UH)
    assert rows.loc["I_1", "U_E_V"] == pytest.approx(25.0 * abs(T0[1]))
    assert rows.loc["I_RES", "U_E_V"] == pytest.approx(math.hypot(25.0 * abs(T0[1]), UH))
    with i18n.language("en"):
        with pytest.raises(ValueError, match="zero sequence"):
            fc.estimates_without_fault(U, I_C, U_LE, Z_UP, I_L=I_L, Z_mv=Z_MV, v0_to_v2=False,
                                       zero_sequence_A={5: 1.0})
        with pytest.raises(ValueError, match="9"):
            fc.estimates_without_fault(U, I_C, U_LE, Z_UP, I_L=I_L, Z_mv=Z_MV, v0_to_v2=False,
                                       zero_sequence_A={3: 12.0, 9: 2.0}, T={**T, 3: 1.0})


def _series():
    """A measuring day in brief: the MV network of four reliable entries of mv_network_series (one order of the
    last entry not reliable)."""
    rows = []
    for k, scale in enumerate((1.0, 0.8, 1.2, 0.9)):
        for m in (5, 7):
            z = Z_MV[m] * scale
            rows.append(dict(entry=k, recording="R%d" % k, section="", start=None, order=m, R_Ohm=z.real,
                             X_Ohm=z.imag, reliable=not (k == 3 and m == 7)))
    return pd.DataFrame(rows)


def test_v3_per_recording_and_its_quantile():
    """The state of the network changes over the day: V3 per reliable entry of the series and the quantile over the
    entries – of every order and of I_H itself (smaller than √Σ of the quantiles of the orders when their high values
    do not coincide)."""
    per, summary = fc.network_estimate_series(_series(), U, I_C, U_LE, Z_UP, quantile=0.9, I_L=I_L,
                                              zero_sequence_A={3: 4.0}, fundamental_A=20.0)
    est = {(k, m): fc.network_estimate(U[m], m, Z_MV[m] * s, Z_UP[m], I_C, U_LE, I_L=I_L)
           for k, s in enumerate((1.0, 0.8, 1.2, 0.9)) for m in (5, 7)}
    rows = per.set_index(["entry", "order"])
    assert rows.loc[(0, 5), "V3_A"] == pytest.approx(est[(0, 5)])
    assert np.isnan(rows.loc[(3, 7), "V3_A"]) and np.isnan(rows.loc[(3, "I_H"), "V3_A"])
    ih = [math.sqrt(est[(k, 5)] ** 2 + est[(k, 7)] ** 2 + 4.0 ** 2) for k in range(3)]
    assert [rows.loc[(k, "I_H"), "V3_A"] for k in range(3)] == pytest.approx(ih)
    s = summary.set_index("order")
    assert s.loc[5, "entries"] == 4 and s.loc[7, "entries"] == 3 and s.loc["I_H", "entries"] == 3
    assert s.loc[5, "quantile_A"] == pytest.approx(np.quantile([est[(k, 5)] for k in range(4)], 0.9))
    assert s.loc["I_H", "quantile_A"] == pytest.approx(np.quantile(ih, 0.9))
    assert s.loc["I_RES", "quantile_A"] == pytest.approx(np.quantile([math.hypot(20.0, x) for x in ih], 0.9))
    assert s.loc[3, "quantile_A"] == 4.0
    assert summary.attrs["quantile"] == 0.9
    assert summary.attrs["IH_of_quantiles_A"] >= s.loc["I_H", "quantile_A"] - 1e-9
    with pytest.raises(TypeError):
        fc.network_estimate_series(_series(), U, I_C, U_LE, Z_UP, I_L=I_L)       # the quantile is yours
    with pytest.raises(ValueError):
        fc.network_estimate_series(_series(), U, I_C, U_LE, Z_UP, quantile=1.5, I_L=I_L)
