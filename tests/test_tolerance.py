# -*- coding: utf-8 -*-
"""Margin from comparisons with measured earth faults: the one-sided tolerance limit of the ratios
forecast/measurement gives a multiplicative factor s_Z of the forecast."""
import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from groundfault import forecast as fc
from groundfault import i18n


@pytest.mark.parametrize("n, coverage, confidence, k", [
    (10, 0.95, 0.95, 2.911), (20, 0.95, 0.95, 2.396), (5, 0.95, 0.95, 4.203),     # Natrella (1963), Table A-7
    (10, 0.95, 0.90, 2.568), (3, 0.90, 0.90, 4.258)])
def test_tolerance_k_against_the_tables(n, coverage, confidence, k):
    """k_N of the one-sided tolerance limit of a normal distribution (non-central t) – the tabulated values."""
    assert fc.tolerance_k(n, coverage, confidence) == pytest.approx(k, abs=6e-4)


def test_tolerance_k_tends_to_the_quantile():
    """With many comparisons k_N tends to the quantile of the coverage, k_∞ = 1.645 for 95 %, and it falls with every
    further comparison."""
    assert fc.tolerance_k(10 ** 6, 0.95, 0.90) == pytest.approx(stats.norm.ppf(0.95), abs=3e-3)
    ks = [fc.tolerance_k(n, 0.95, 0.90) for n in range(2, 40)]
    assert all(a > b for a, b in zip(ks, ks[1:]))


def test_factor_from_ratios():
    """s_Z = exp(k_N·s − m) with m and s the mean and the standard deviation of ln q: it falls with every further
    comparison at the same scatter, and a forecast that lies high on average needs less."""
    q = np.array([0.9, 1.1, 1.3, 0.8, 1.05, 1.2, 0.95, 1.15])
    t = fc.tolerance_factor(q, coverage=0.95, confidence=0.90)
    m, s = np.log(q).mean(), np.log(q).std(ddof=1)
    k = fc.tolerance_k(len(q), 0.95, 0.90)
    assert (t.n, t.mean_ln, t.std_ln, t.k) == pytest.approx((8, m, s, k))
    assert t.factor == pytest.approx(math.exp(k * s - m))
    assert (t.coverage, t.confidence) == (0.95, 0.90)
    more = fc.tolerance_factor(np.concatenate([q, q]), coverage=0.95, confidence=0.90)
    assert more.std_ln == pytest.approx(s, rel=0.07) and more.factor < t.factor
    high = fc.tolerance_factor(q * 1.3, coverage=0.95, confidence=0.90)
    assert high.factor == pytest.approx(t.factor / 1.3)
    # a table of a check: its column ratio; rows without a ratio are left out
    table = pd.DataFrame(dict(order=[5, 7, "I_H", 5], ratio=[0.9, 1.1, 1.0, float("nan")]))
    assert fc.tolerance_factor(table, coverage=0.95, confidence=0.90).n == 3


def test_factor_holds_its_promise():
    """Of many sets of N log-normal ratios, the factor covers the true 95 % quantile of 1/q in about 90 % of the sets
    (confidence 90 %) – the meaning of the tolerance limit."""
    rng = np.random.default_rng(11)
    mu, sigma, n, sets = -0.05, 0.2, 8, 4000
    true = math.exp(-mu + stats.norm.ppf(0.95) * sigma)            # 95 % of the cases need at most this factor
    hits = 0
    for _ in range(sets):
        q = np.exp(rng.normal(mu, sigma, n))
        hits += fc.tolerance_factor(q, coverage=0.95, confidence=0.90).factor >= true
    assert hits / sets == pytest.approx(0.90, abs=0.015)


def test_factor_needs_its_inputs():
    """Coverage and confidence have no default; at least two positive ratios."""
    with i18n.language("en"):
        with pytest.raises(TypeError):
            fc.tolerance_factor([0.9, 1.1])
        for bad in (0.0, 1.0, 1.5, -0.1):
            with pytest.raises(ValueError, match="coverage"):
                fc.tolerance_factor([0.9, 1.1], coverage=bad, confidence=0.9)
            with pytest.raises(ValueError, match="confidence"):
                fc.tolerance_factor([0.9, 1.1], coverage=0.95, confidence=bad)
        with pytest.raises(ValueError, match="two"):
            fc.tolerance_factor([0.9, float("nan")], coverage=0.95, confidence=0.9)
        with pytest.raises(ValueError, match="positive"):
            fc.tolerance_factor([0.9, 0.0, 1.1], coverage=0.95, confidence=0.9)


def test_anonymous_comparisons_pool_networks():
    """The comparisons of a network without its names: targets and models numbered, a label of your choice for the
    network – the tables of several networks are pooled by concatenation."""
    rows = pd.DataFrame(dict(mode="loo", target=["SUB_0", "SUB_0", "SUB_5", "SUB_5"],
                             model=["SUB_5", "SUB_5", "SUB_0", "SUB_0"], Z_F_Ohm=[0.0, 0.0, 5.0, 5.0],
                             order=[5, "I_H", 5, "I_H"], kind="pre_fault", I_measured_A=[10.0, 12.0, 8.0, 9.0],
                             I_forecast_A=[11.0, 12.5, 7.5, 9.5], deviation_A=0.0, ratio=[1.1, 12.5 / 12, 7.5 / 8, 9.5 / 9]))
    a = fc.anonymous_comparisons(rows, network="A")
    assert "target" not in a.columns and "model" not in a.columns
    assert list(a.case) == [1, 1, 2, 2] and set(a.network) == {"A"}
    assert not a.astype(str).apply(lambda c: c.str.contains("SUB")).any().any()
    assert np.allclose(a.ratio, rows.ratio) and np.allclose(a.ln_ratio, np.log(rows.ratio))
    pooled = pd.concat([a, fc.anonymous_comparisons(rows, network="B")], ignore_index=True)
    t = fc.tolerance_factor(pooled[pooled.order == "I_H"], coverage=0.9, confidence=0.9)
    assert t.n == 4


def test_forecast_with_a_factor():
    """The factor multiplies the current of every order of the model before the margin is added; the table shows
    both, and a tolerance factor can be given as it is."""
    model = fc.NetworkModel("factor")
    for Z in (0.0, 5.0):
        model.add_test(fc.fault_data_from_values(
            name="T%g" % Z, I={5: 10.0 / (1 + Z / 10), 7: 5.0 / (1 + Z / 10)},
            U_pre={5: {"pos": 0j, "neg": complex(200.0)}, 7: {"pos": complex(100.0), "neg": 0j}},
            U_fault={5: {"zero": complex(50.0), "pos": 0j, "neg": complex(195.0)},
                     7: {"zero": complex(30.0), "pos": complex(98.0), "neg": 0j}}, Z_F=Z))
    plain = model.forecast({5: 200.0, 7: 100.0}).table().set_index("order")
    t = fc.tolerance_factor([0.9, 1.1, 1.0, 0.95], coverage=0.95, confidence=0.9)
    for factor in (1.25, t):
        f = model.forecast({5: 200.0, 7: 100.0}, margin_A=2.0, factor=factor).table().set_index("order")
        s = factor if isinstance(factor, float) else t.factor
        for m in (5, 7):
            assert f.loc[m, "factor"] == pytest.approx(s)
            assert f.loc[m, "I_A"] == pytest.approx(plain.loc[m, "I_A"])
            assert f.loc[m, "I_forecast_A"] == pytest.approx(s * plain.loc[m, "I_A"] + 2.0)
    per_order = model.forecast({5: 200.0, 7: 100.0}, factor={5: 1.5}).table().set_index("order")
    assert per_order.loc[5, "I_forecast_A"] == pytest.approx(1.5 * plain.loc[5, "I_A"])
    assert per_order.loc[7, "I_forecast_A"] == pytest.approx(plain.loc[7, "I_A"])
    checked = model.cross_check(factor=1.25)
    base = model.cross_check()
    assert np.allclose(checked[checked.order != "I_H"].I_forecast_A, 1.25 * base[base.order != "I_H"].I_forecast_A)
