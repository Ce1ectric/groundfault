# -*- coding: utf-8 -*-
"""Impedances of the fault loop from network data – for the estimates without a staged fault test.

The forecast without an earth fault takes the impedances of the fault loop from the data a network operator has:
the rating plate of the transformer, the short-circuit power of the HV network, the capacitive earth-fault current
and the operating capacitance of the MV network. All values are referred to the MV side.

* [`transformer_reactance`][groundfault.forecast.network_data.transformer_reactance] – X_T = u_k·U_rT²/S_rT;
* [`hv_network_reactance`][groundfault.forecast.network_data.hv_network_reactance] – X_Q = c·U_n²/S″_k;
* [`at_order`][groundfault.forecast.network_data.at_order] – an impedance at order m from its reactance at the
  fundamental and an R/X ratio you choose, m·X·(R/X + j);
* [`impedance_at_order`][groundfault.forecast.network_data.impedance_at_order] – an impedance at order m from R and X
  at the fundamental, as the short-circuit calculation delivers them, with the rule for R that you choose;
* [`earth_capacitance`][groundfault.forecast.network_data.earth_capacitance] – C_E = I_C/(3·ω₁·U_LE) per phase;
* [`mv_network_from_data`][groundfault.forecast.network_data.mv_network_from_data] – the MV network as a damping G in
  parallel with its operating capacitance C_1, Z_MV = 1/(G + j·m·ω₁·C_1);
* [`resonance_order`][groundfault.forecast.network_data.resonance_order] – the parallel resonance of the busbar,
  m_r = √(X_C1/X_up) with X_C1 = 1/(ω₁·C_1).

The R/X ratios, the damping G and the operating capacitance are assumptions about the network; the package contains
no values for them.

`earth_capacitance`, `mv_network_from_data` and `resonance_order` serve the estimates from network data alone (V0 to
V2): they are deprecated since 3.8.0 and will be removed in 4.0.0. The upstream impedance stays – V3 needs it.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, Union

from ..legacy import check_option, deprecated

__all__ = ["transformer_reactance", "hv_network_reactance", "at_order", "impedance_at_order", "earth_capacitance",
           "mv_network_from_data", "resonance_order"]

RESISTANCE_RULES = ("constant", "proportional")
"""Rules for the resistance at the harmonic orders in
[`impedance_at_order`][groundfault.forecast.network_data.impedance_at_order]."""


def transformer_reactance(u_k: float, S_rT: float, U_n: float) -> float:
    """Short-circuit reactance of the transformer at the fundamental, X_T = u_k·U_rT²/S_rT.

    The short-circuit impedance of a two-winding transformer of IEC 60909-0 from its rating plate, taken as a
    reactance (R_T ≪ X_T for a network transformer) and without the correction factor K_T of the short-circuit
    calculation. u_k holds for the principal tap; it changes by a few percent over the tapping range.

    Parameters
    ----------
    u_k : float
        Short-circuit voltage as a fraction (0.14 for 14 %).
    S_rT : float
        Rated power in VA.
    U_n : float
        Rated voltage (line-to-line) of the transformer winding on the side the impedance is referred to, in V – for
        the MV side the rated voltage of the MV winding (e.g. 21 kV), not the nominal voltage of the network (20 kV),
        with which X_T would be (20/21)² = 9 % smaller.

    Returns
    -------
    float
        Reactance in Ω.
    """
    return float(u_k) * float(U_n) ** 2 / float(S_rT)


def hv_network_reactance(S_k: float, U_n: float, c: float = 1.1) -> float:
    """Reactance of the HV network at the fundamental from its short-circuit power, X_Q = c·U_n²/S″_k.

    The impedance of a network feeder of IEC 60909-0, Z_Q = c·U_nQ²/S″_kQ at its connection point, referred to the
    other side of the transformer with the square of its ratio: Z_Q/t². ``U_n`` stands for U_nQ/t. The nominal voltage
    of the MV network is the usual choice; exact is the nominal voltage of the HV network divided by the actual ratio
    t of the transformer (rated voltages and tap position – e.g. the ``ratio`` that
    [`transformer_impedance`][groundfault.transformer.transformer_impedance] measures). The difference is up to about
    10 % of X_Q, around 1 % of X_T + X_Q.

    Parameters
    ----------
    S_k : float
        Initial symmetrical short-circuit power S″_k of the HV network in VA.
    U_n : float
        Nominal voltage (line-to-line) of the side the impedance is referred to, in V (see above).
    c : float, optional
        Voltage factor of the short-circuit calculation (1.1 = c_max of IEC 60909 for nominal voltages above 1 kV).

    Returns
    -------
    float
        Reactance in Ω.
    """
    return float(c) * float(U_n) ** 2 / float(S_k)


def at_order(X1: float, m: int, r_x: float) -> complex:
    """Impedance at order m from the reactance at the fundamental with a constant R/X ratio: m·X1·(R/X + j).

    The reactance of an inductance rises with the order – the leakage inductance of a transformer is constant up to
    some kHz. Its resistance rises with the frequency as well (eddy-current and stray losses), so ``r_x`` is the ratio
    at the order, not that of the fundamental. For an HV network the linear rise holds below its first resonance.

    Parameters
    ----------
    X1 : float
        Reactance at the fundamental in Ω (e.g. X_T + X_Q).
    m : int
        Harmonic order.
    r_x : float
        Ratio R/X at order m – your assumption (smaller for the transformer than for the HV network).

    Returns
    -------
    complex
        Impedance in Ω.
    """
    return complex(r_x, 1.0) * float(m) * float(X1)


def impedance_at_order(R1: float, X1: float, m: Union[int, Iterable[int]], *,
                       resistance: str) -> Union[complex, Dict[int, complex]]:
    """Impedance at order m from R and X at the fundamental – e.g. those of the HV network from the short-circuit
    calculation.

    The network calculation delivers the impedance of the HV network as R and X at the fundamental, computed with the
    voltage factor c = 1.1 of IEC 60909-0 (Z_Q = c·U_nQ²/S″_kQ); they are taken as delivered, referred to the MV side
    (divided by the square of the ratio of the transformer if given at the HV connection point). The reactance rises
    with the order, X_m = m·X1 (below the first resonance of the HV network). For the resistance there is no rule
    that always holds, so it is yours and stated with the result:

    * ``"constant"`` – R_m = R1: the resistance of the fundamental (lines without skin effect; the lower limit);
    * ``"proportional"`` – R_m = m·R1, R/X as at the fundamental: rising with the frequency like X (skin effect, eddy
      currents; [`at_order`][groundfault.forecast.network_data.at_order] with R/X = R1/X1).

    Both are assumptions; the choice matters most near the resonances of the busbar, where the damping sets the
    current. [`mv_network_impedance`][groundfault.transformer.mv_network_impedance] takes a single complex value as
    the constant rule – give it the mapping of this function for the other one.

    Parameters
    ----------
    R1, X1 : float
        Resistance and reactance at the fundamental in Ω.
    m : int or iterable of int
        Harmonic order(s).
    resistance : {"constant", "proportional"}
        Rule for the resistance at the orders – no default.

    Returns
    -------
    complex or dict
        The impedance in Ω, or ``{order: impedance}`` for several orders.

    Raises
    ------
    ValueError
        For an unknown rule.

    Examples
    --------
    >>> impedance_at_order(0.05, 0.6, 5, resistance="proportional")
    (0.25+3j)
    >>> impedance_at_order(0.05, 0.6, [5, 7], resistance="constant")
    {5: (0.05+3j), 7: (0.05+4.2j)}
    """
    check_option("resistance", resistance, RESISTANCE_RULES)
    z = lambda k: complex(float(R1) * (k if resistance == "proportional" else 1), k * float(X1))
    if isinstance(m, Iterable):
        return {int(k): z(int(k)) for k in m}
    return z(int(m))


@deprecated("3.8.0", "4.0.0", "V2")
def earth_capacitance(I_C: float, U_LE: float, f1: float = 50.0) -> float:
    """Earth capacitance of the MV network from its capacitive earth-fault current, C_E = I_C/(3·ω₁·U_LE).

    **Deprecated** since 3.8.0, removed in 4.0.0 – it serves the estimates from network data alone (V2).

    Parameters
    ----------
    I_C : float
        Capacitive earth-fault current in A (e.g. from the coil controller).
    U_LE : float
        Line-to-earth voltage (fundamental) in V.
    f1 : float, optional
        Mains frequency in Hz.

    Returns
    -------
    float
        Capacitance line-to-earth per phase in F.
    """
    return float(I_C) / (3.0 * 2.0 * math.pi * float(f1) * float(U_LE))


@deprecated("3.8.0", "4.0.0", "V2")
def mv_network_from_data(m: int, G: float, C_1: float, f1: float = 50.0) -> complex:
    """Impedance of the MV network seen from the busbar at order m from a damping and the operating capacitance:
    Z_MV = 1/(G + j·m·ω₁·C_1).

    **Deprecated** since 3.8.0, removed in 4.0.0 – it serves the estimates from network data alone (V2).

    The operating capacitance C_1 comes from the cable lengths, or as C_1 ≈ q·C_E from the earth capacitance (cable
    networks q ≈ 1, mixed networks somewhat more); the damping G of the MV network at the order (loads, lines) is
    an assumption – measure it in undisturbed operation where you can
    ([`mv_network_impedance`][groundfault.transformer.mv_network_impedance]).

    Parameters
    ----------
    m : int
        Harmonic order.
    G : float
        Conductance of the MV network at order m in S.
    C_1 : float
        Operating capacitance of the MV network per phase in F.
    f1 : float, optional
        Mains frequency in Hz.

    Returns
    -------
    complex
        Impedance in Ω.
    """
    return 1.0 / complex(float(G), float(m) * 2.0 * math.pi * float(f1) * float(C_1))


@deprecated("3.8.0", "4.0.0", "V0")
def resonance_order(X_up: float, C_1: float, f1: float = 50.0) -> float:
    """Order of the parallel resonance of the busbar, m_r = √(X_C1/X_up) with X_C1 = 1/(ω₁·C_1).

    **Deprecated** since 3.8.0, removed in 4.0.0 – it serves the estimates from network data alone (V0 to V2).

    The upstream impedance (transformer and HV network) resonates with the operating capacitance of the MV network.
    Above about m_r both are capacitive in the fault loop and the classical estimate lies above the current; below
    m_r the positive and negative sequence are inductive and partly cancel the capacitive zero sequence, and the
    current can exceed the classical estimate (see
    [`classical_bound`][groundfault.forecast.bounds.classical_bound]).

    Parameters
    ----------
    X_up : float
        Upstream reactance at the fundamental in Ω (X_T + X_Q).
    C_1 : float
        Operating capacitance of the MV network per phase in F.
    f1 : float, optional
        Mains frequency in Hz.

    Returns
    -------
    float
        The resonance order m_r.
    """
    X_C1 = 1.0 / (2.0 * math.pi * float(f1) * float(C_1))
    return math.sqrt(X_C1 / float(X_up))
