# -*- coding: utf-8 -*-
"""Deprecated since 3.8.0, removed in 4.0.0: the estimates from network data alone (V0 to V2). They still compute what
they computed, with a FutureWarning; the comparison table gives V3 alone on request."""
import warnings

import numpy as np
import pytest

from groundfault import forecast as fc
from groundfault import i18n

U_LE = 20e3 / np.sqrt(3)
I_C = 300.0
CE = I_C / (3 * 2 * np.pi * 50.0 * U_LE)
Z_UP = {5: fc.at_order(1.9, 5, 0.03), 7: fc.at_order(1.9, 7, 0.03)}

CALLS = {
    "classical_bound": ((100.0, 5, I_C, U_LE), "V0"),
    "resonance_bound": ((100.0, 5, I_C, U_LE, 0.2), "V1"),
    "network_data_estimate": ((100.0, 5, 0.05, CE, Z_UP[5], I_C, U_LE), "V2"),
    "network_data_envelope": ((100.0, 5, 0.01, 0.2, CE, Z_UP[5], I_C, U_LE), "V2"),
    "mv_network_from_data": ((5, 0.05, CE), "V2"),
    "earth_capacitance": ((I_C, U_LE), "V2"),
    "resonance_order": ((1.9, CE), "V0"),
}


@pytest.mark.parametrize("name", sorted(CALLS))
def test_v0_to_v2_warn_and_still_compute(name):
    """Every function of V0 to V2 warns once per call – deprecated since 3.8.0, removed in 4.0.0 – and returns what
    it returned before."""
    args, method = CALLS[name]
    fn = getattr(fc, name)
    with i18n.language("en"), pytest.warns(FutureWarning) as rec:
        got = fn(*args)
    text = str(rec[0].message)
    assert len(rec) == 1 and name in text and method in text and "3.8.0" in text and "4.0.0" in text
    assert rec[0].filename == __file__                           # it points at the caller
    want = fn.__wrapped__(*args)
    assert np.allclose(np.asarray(got, dtype=complex), np.asarray(want, dtype=complex))
    with i18n.language("de"), pytest.warns(FutureWarning, match="abgekündigt"):
        fn(*args)


def _quiet(fn, *args, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        return fn(*args, **kwargs)


def test_comparison_table_with_and_without_v0_to_v2():
    """By default the table keeps its columns of V0 to V2 and warns; ``v0_to_v2=False`` gives V3 alone without a
    warning – the table of 4.0.0 –, and refuses the inputs that only V0 to V2 need."""
    U = {5: 150.0, 7: 80.0}
    Z_mv = {5: complex(1.0, -8.0), 7: complex(0.8, -6.0)}
    with i18n.language("en"), pytest.warns(FutureWarning, match="v0_to_v2=False"):
        old = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_F=(0.0, 5.0), C_1=CE, G=0.06, Z_mv=Z_mv)
    assert {"V0_A", "V2_A", "V3_A"} <= set(old.columns)
    new = _quiet(fc.estimates_without_fault, U, I_C, U_LE, Z_UP, Z_F=(0.0, 5.0), Z_mv=Z_mv, v0_to_v2=False)
    assert list(new.columns) == ["order", "f_Hz", "Z_F_Ohm", "U_V", "V3_A"]
    assert np.allclose(new.V3_A.to_numpy(float), old.V3_A.to_numpy(float))
    with i18n.language("en"):
        for extra in (dict(C_1=CE), dict(G=0.06), dict(G_max=0.2), dict(G_range=(0.01, 0.2)), dict(m_r=5.0)):
            with pytest.raises(ValueError, match="V0 to V2"):
                fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_mv=Z_mv, v0_to_v2=False, **extra)
        with pytest.raises(ValueError, match="Z_mv"):
            fc.estimates_without_fault(U, I_C, U_LE, Z_UP, v0_to_v2=False)
        with pytest.warns(FutureWarning):
            again = fc.estimates_without_fault(U, I_C, U_LE, Z_UP, Z_mv=Z_mv, v0_to_v2=True)
    assert "V0_A" in again.columns


def test_v3_keeps_what_it_needs():
    """V3 keeps the fault loop and the upstream impedance – without a warning."""
    assert _quiet(fc.transformer_reactance, 0.14, 40e6, 20e3) == pytest.approx(1.4)
    assert _quiet(fc.hv_network_reactance, 2.5e9, 20e3) == pytest.approx(0.176)
    assert _quiet(fc.at_order, 1.576, 5, 0.03) == pytest.approx(complex(0.2364, 7.88))
    assert _quiet(fc.network_estimate, 100.0, 5, complex(1.0, -8.0), Z_UP[5], I_C, U_LE) > 0
