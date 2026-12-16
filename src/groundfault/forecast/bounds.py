# -*- coding: utf-8 -*-
"""Estimates of the harmonic fault current without a staged fault test (methods V0 to V3 of the
[forecast overview](https://ce1ectric.github.io/groundfault/forecast/)).

All use the capacitive zero-sequence impedance of a tuned network, Z_0,m = 1/(j·(m/X_C0 − 1/(m·X_L0))) with
X_C0 = 3·U_LE/I_C and X_L0 = 3·U_LE/I_L:

* [`classical_bound`][groundfault.forecast.bounds.classical_bound] (V0) – without positive and negative sequence;
* [`resonance_bound`][groundfault.forecast.bounds.resonance_bound] (V1) – at the parallel resonance of the busbar with
  an upper limit of the damping;
* [`network_data_estimate`][groundfault.forecast.bounds.network_data_estimate] and
  [`network_data_envelope`][groundfault.forecast.bounds.network_data_envelope] (V2) – the full fault loop from network
  data with an assumed damping G of the MV network, and the largest current over a range of G;
* [`network_estimate`][groundfault.forecast.bounds.network_estimate] (V3) – with the impedance of the MV network
  measured in undisturbed operation ([`mv_network_impedance`][groundfault.transformer.mv_network_impedance]) and the
  upstream impedance: the fault loop of the forecast model with every quantity taken from undisturbed operation and
  network data; [`network_estimate_series`][groundfault.forecast.bounds.network_estimate_series] – V3 per recording
  or section of a measuring day and its quantile.

V0 to V2 are deprecated since 3.8.0 and will be removed in 4.0.0 (decision to concentrate the forecast on the
transformer node and on measured earth faults); each call warns. `estimates_without_fault(…, v0_to_v2=False)` gives V3
alone, as from 4.0.0 on.

The first two give an order of magnitude; neither is an upper bound at every order: below the parallel resonance m_r
of the busbar ([`resonance_order`][groundfault.forecast.network_data.resonance_order]) Z_1 + Z_2 is inductive and
partly cancels the capacitive Z_0 (a series resonance of the fault loop, for a cable network with m_r ≈ 5 near m ≈ 3),
and the current can exceed the classical estimate severalfold. Above m_r both are capacitive and the classical
estimate lies above the current. None of them contains a source that arises only in the fault (the orders 3, 9,
15 … of the zero sequence).
"""
from __future__ import annotations

import warnings
from typing import Any, Mapping, Optional, Tuple

import numpy as np
import pandas as pd

from ..formulas import earth_potential_rise, order_value, zero_sequence_impedance
from ..i18n import tr
from ..legacy import deprecated
from .network_data import mv_network_from_data

__all__ = ["classical_bound", "resonance_bound", "network_data_estimate", "network_data_envelope", "network_estimate",
           "estimates_without_fault", "network_estimate_series"]


def _ohm(z) -> float:
    """A fault impedance as a number of the table: a real value as given, a complex one as its magnitude."""
    return float(z) if isinstance(z, (int, float, np.integer, np.floating)) else abs(complex(z))


def _z0_capacitive(m: int, I_C: float, U_LE: float, I_L: Optional[float]) -> complex:
    XC0 = 3 * U_LE / I_C
    XL0 = 3 * U_LE / (I_L if I_L else I_C)
    return 1.0 / (1j * (m / XC0 - 1.0 / (m * XL0)))


@deprecated("3.8.0", "4.0.0", "V0")
def classical_bound(U_m: float, m: int, I_C: float, U_LE: float, Z_F: complex = 0.0,
                    I_L: Optional[float] = None) -> float:
    """Classical estimate of the fault current of order m without positive and negative sequence (Z_1 = Z_2 = 0):
    3·U_m/|Z_0,m + 3·Z_F| with the capacitive zero-sequence impedance from I_C and the coils (≈ m·I_C·U_m/U_LE).
    Not an upper bound below the resonance of the busbar (see the module notes).

    **Deprecated** since 3.8.0, removed in 4.0.0 (V0): the forecast concentrates on V3 and on measured earth faults.

    Parameters
    ----------
    U_m : float
        Harmonic voltage (line-to-earth) in V.
    m : int
        Harmonic order.
    I_C : float
        Capacitive earth-fault current in A.
    U_LE : float
        Line-to-earth voltage (fundamental) in V.
    Z_F : complex, optional
        Fault impedance in Ω.
    I_L : float, optional
        Coil current in A (default I_C, tuned network).

    Returns
    -------
    float
        Current in A.
    """
    return float(3 * abs(U_m) / abs(_z0_capacitive(m, I_C, U_LE, I_L) + 3 * complex(Z_F)))


@deprecated("3.8.0", "4.0.0", "V1")
def resonance_bound(U_m: float, m: int, I_C: float, U_LE: float, G_max: float, Z_F: complex = 0.0,
                    I_L: Optional[float] = None) -> float:
    """Estimate for the order at the resonance of the transformer node: 3·U_m/|2/G_max + Z_0,m + 3·Z_F| (Z_1 = Z_2 =
    1/G at the resonance, G_max = upper limit of the damping of the MV network – a value you define).

    **Deprecated** since 3.8.0, removed in 4.0.0 (V1): the forecast concentrates on V3 and on measured earth faults.

    Parameters
    ----------
    U_m, m, I_C, U_LE, Z_F, I_L
        As in [`classical_bound`][groundfault.forecast.bounds.classical_bound].
    G_max : float
        Upper limit of the damping (conductance) of the MV network at that frequency in S.

    Returns
    -------
    float
        Current in A.
    """
    return float(3 * abs(U_m) / abs(2.0 / G_max + _z0_capacitive(m, I_C, U_LE, I_L) + 3 * complex(Z_F)))


def network_estimate(U_m: float, m: int, Z_mv: complex, Z_up: complex, I_C: float, U_LE: float, Z_F: complex = 0.0,
                     I_L: Optional[float] = None, d: float = 0.0, Z_mv_neg: Optional[complex] = None,
                     damping: str = "series") -> float:
    """Fault current of order m from quantities of undisturbed operation and network data – without a staged test.

    Fault loop at the busbar, I = 3·U_m/|Z_0,m + Z_1,m + Z_2,m + 3·Z_F|, with

    * Z_1 = (1/Z_up + 1/Z_mv)⁻¹ and Z_2 likewise with ``Z_mv_neg`` – the upstream impedance (transformer and HV
      network, e.g. from nameplate and S″_k or from the transformer node) parallel to the MV network measured in
      undisturbed operation ([`mv_network_impedance`][groundfault.transformer.mv_network_impedance]);
    * Z_0 = the capacitive zero-sequence impedance from I_C with the coils (as in
      [`classical_bound`][groundfault.forecast.bounds.classical_bound]) with the damping d = I_w/I_C of the coil
      controller – by default as the resistance d·X_C0 in series with the earth capacitances, with
      ``damping="parallel"`` as the conductance d/X_C0 parallel to them, which leaves hardly any damping of the zero
      sequence at the harmonic orders and gives the larger current
      ([`zero_sequence_impedance`][groundfault.formulas.zero_sequence_impedance] explains both forms).

    An estimate, not a bound: the deviations of I_C, d and the effective earth capacitance at the order from their
    values at 50 Hz enter directly, and the source that arises in the fault (orders 3, 9, 15 …) is missing.

    Parameters
    ----------
    U_m : float
        Harmonic voltage (line-to-earth) of the busbar in V.
    m : int
        Harmonic order.
    Z_mv : complex
        Impedance of the MV network seen from the busbar at order m in Ω (positive sequence).
    Z_up : complex
        Upstream impedance (transformer and HV network) at order m in Ω.
    I_C : float
        Capacitive earth-fault current in A.
    U_LE : float
        Line-to-earth voltage (fundamental) in V.
    Z_F : complex or mapping, optional
        Fault impedance in Ω, or ``{order: Z_F}`` (the value of order m is used).
    I_L : float, optional
        Coil current in A (default I_C, tuned network).
    d : float, optional
        Damping I_w/I_C of the zero sequence.
    Z_mv_neg : complex, optional
        Impedance of the MV network in the negative sequence (default ``Z_mv``).
    damping : {"series", "parallel"}, optional
        Form in which ``d`` enters Z_0 ([`zero_sequence_impedance`][groundfault.formulas.zero_sequence_impedance]).

    Returns
    -------
    float
        Current in A.
    """
    Z0 = zero_sequence_impedance(m, I_C, U_LE, I_L, d, damping)
    Zup = complex(Z_up)
    Z1 = 1.0 / (1.0 / Zup + 1.0 / complex(Z_mv))
    Z2 = 1.0 / (1.0 / Zup + 1.0 / complex(Z_mv if Z_mv_neg is None else Z_mv_neg))
    return float(3 * abs(U_m) / abs(Z0 + Z1 + Z2 + 3 * order_value(Z_F, m, "Z_F")))


@deprecated("3.8.0", "4.0.0", "V2")
def network_data_estimate(U_m: float, m: int, G: float, C_1: float, Z_up: complex, I_C: float, U_LE: float,
                          Z_F: complex = 0.0, I_L: Optional[float] = None, d: float = 0.0,
                          f1: float = 50.0, damping: str = "series") -> float:
    """Fault current of order m from network data with an assumed damping of the MV network (V2).

    **Deprecated** since 3.8.0, removed in 4.0.0 (V2): the forecast concentrates on V3 and on measured earth faults.

    The fault loop of [`network_estimate`][groundfault.forecast.bounds.network_estimate] with the MV network from
    its damping G and its operating capacitance C_1, Z_MV = 1/(G + j·m·ω₁·C_1)
    ([`mv_network_from_data`][groundfault.forecast.network_data.mv_network_from_data]), in the positive and the
    negative sequence alike. Near the parallel resonance of the busbar G sets the current, and G is the least known
    quantity: the result is an estimate for the G you assume;
    [`network_data_envelope`][groundfault.forecast.bounds.network_data_envelope] gives the largest current over a
    range of G.

    Parameters
    ----------
    U_m : float
        Harmonic voltage (line-to-earth) of the busbar in V.
    m : int
        Harmonic order.
    G : float
        Conductance of the MV network at order m in S – your assumption.
    C_1 : float
        Operating capacitance of the MV network per phase in F.
    Z_up : complex
        Upstream impedance (transformer and HV network) at order m in Ω, e.g.
        ``at_order(X_T + X_Q, m, R/X)`` ([`at_order`][groundfault.forecast.network_data.at_order]).
    I_C : float
        Capacitive earth-fault current in A.
    U_LE : float
        Line-to-earth voltage (fundamental) in V.
    Z_F : complex, optional
        Fault impedance in Ω.
    I_L : float, optional
        Coil current in A (default I_C, tuned network).
    d : float, optional
        Damping I_w/I_C of the zero sequence.
    f1 : float, optional
        Mains frequency in Hz.
    damping : {"series", "parallel"}, optional
        Form in which ``d`` enters Z_0 ([`zero_sequence_impedance`][groundfault.formulas.zero_sequence_impedance]).

    Returns
    -------
    float
        Current in A.
    """
    return network_estimate(U_m, m, mv_network_from_data.__wrapped__(m, G, C_1, f1), Z_up, I_C, U_LE, Z_F=Z_F,
                            I_L=I_L, d=d, damping=damping)


@deprecated("3.8.0", "4.0.0", "V2")
def network_data_envelope(U_m: float, m: int, G_min: float, G_max: float, C_1: float, Z_up: complex, I_C: float,
                          U_LE: float, Z_F: complex = 0.0, I_L: Optional[float] = None, d: float = 0.0,
                          f1: float = 50.0, points: int = 201) -> Tuple[float, float]:
    """Largest fault current of order m over a range of the damping of the MV network (V2, envelope).

    **Deprecated** since 3.8.0, removed in 4.0.0 (V2): the forecast concentrates on V3 and on measured earth faults.

    [`network_data_estimate`][groundfault.forecast.bounds.network_data_estimate] for G from ``G_min`` to ``G_max``
    (``points`` values, both ends included); the current is not monotonic in G – near the resonance a larger damping
    can raise it. With ``d = 0`` (the default) the zero sequence has no damping either. The envelope would be a bound
    if G lay in the range and C_1, Z_up and Z_0 were right; without a measurement that is not certain.

    Parameters
    ----------
    U_m, m, C_1, Z_up, I_C, U_LE, Z_F, I_L, d, f1
        As in [`network_data_estimate`][groundfault.forecast.bounds.network_data_estimate].
    G_min, G_max : float
        Range of the conductance of the MV network at order m in S – your assumption.
    points : int, optional
        Number of values of G.

    Returns
    -------
    (float, float)
        The largest current in A and the conductance in S at which it occurs.
    """
    gs = np.linspace(float(G_min), float(G_max), max(2, int(points)))
    estimate = network_data_estimate.__wrapped__
    currents = [estimate(U_m, m, g, C_1, Z_up, I_C, U_LE, Z_F=Z_F, I_L=I_L, d=d, f1=f1) for g in gs]
    k = int(np.argmax(currents))
    return float(currents[k]), float(gs[k])


def estimates_without_fault(voltages: Mapping[int, float], I_C: float, U_LE: float, Z_up: Mapping[int, complex],
                            Z_F: Any = 0.0, I_L: Optional[float] = None, d: float = 0.0,
                            C_1: Optional[float] = None, m_r: Optional[float] = None, G_max: Optional[float] = None,
                            G: Optional[float] = None, G_range: Optional[Tuple[float, float]] = None,
                            Z_mv: Optional[Mapping[int, complex]] = None, f1: float = 50.0,
                            damping: str = "series", v0_to_v2: Optional[bool] = None,
                            T: Optional[Mapping[int, complex]] = None,
                            zero_sequence_A: Optional[Mapping[int, float]] = None,
                            fundamental_A: Optional[float] = None) -> pd.DataFrame:
    """The estimates without an earth fault side by side – per order and fault impedance, and I_H over the orders.

    The columns of V0 to V2 (and ``m_over_mr``) are deprecated since 3.8.0 and will be removed in 4.0.0: with
    ``v0_to_v2=False`` the table holds V3 alone, as from 4.0.0 on; by default it keeps them and warns.

    * ``V0_A`` – [`classical_bound`][groundfault.forecast.bounds.classical_bound];
    * ``V1_A`` – [`resonance_bound`][groundfault.forecast.bounds.resonance_bound] with ``G_max``;
    * ``V2_A`` – [`network_data_estimate`][groundfault.forecast.bounds.network_data_estimate] with ``G`` and ``C_1``;
    * ``V2_envelope_A`` and ``G_envelope_S`` – [`network_data_envelope`][groundfault.forecast.bounds.network_data_envelope]
      over ``G_range`` with ``C_1``, without damping of the zero sequence (d = 0);
    * ``V3_A`` – [`network_estimate`][groundfault.forecast.bounds.network_estimate] with the MV network measured in
      undisturbed operation (``Z_mv`` per order, the natural sequence for both sequences – the MV network is
      symmetrical); with the transfer impedance ``T`` also ``T_Ohm`` = |T_n| and the earth potential rise
      ``U_E_V`` = V3·|T_n| ([`earth_potential_rise`][groundfault.formulas.earth_potential_rise]).

    A column is left out when its inputs are missing. The rows ``order == "I_H"`` hold √Σ I_m² (and √Σ U_E,m²) over
    the orders of the table for each fault impedance. The orders of the zero sequence (3, 9, 15 …) have no estimate
    without an earth fault – their source arises in the fault –; a current per such order given by the user
    (``zero_sequence_A``, e.g. from a staged test of the network) stands in its own row (``given``) for every method
    and enters I_H. With the fundamental (``fundamental_A``) the rows ``I_1`` and ``I_RES`` = √(I_1² + I_H²) follow.

    Parameters
    ----------
    voltages : mapping
        ``{order: U_m}`` – harmonic voltage (line-to-earth) of the busbar in V, e.g. the 95 % quantile.
    I_C, U_LE, I_L, d, f1
        As in [`network_estimate`][groundfault.forecast.bounds.network_estimate].
    Z_up : mapping
        ``{order: upstream impedance in Ω}``, e.g. from
        [`at_order`][groundfault.forecast.network_data.at_order].
    Z_F : float, complex, mapping or sequence, optional
        Fault impedance in Ω – one value, or ``{order: Z_F,m}`` (complex, e.g. the transfer impedance of a station in
        the loop) – or a sequence of such variants. With a mapping among them the variants are numbered (column
        ``variant``) and ``Z_F_Ohm`` is |Z_F,m| of the row.
    C_1 : float, optional
        Operating capacitance of the MV network per phase in F (V2).
    m_r : float, optional
        Resonance order of the busbar ([`resonance_order`][groundfault.forecast.network_data.resonance_order]) – adds
        the column ``m_over_mr``.
    G_max : float, optional
        Upper limit of the damping for V1 in S.
    G : float, optional
        Damping for the V2 estimate in S.
    G_range : (float, float), optional
        Range of the damping for the V2 envelope in S.
    Z_mv : mapping, optional
        ``{order: Z_MV in Ω}`` measured in undisturbed operation (V3).
    v0_to_v2 : bool, optional
        False: V3 alone – ``Z_mv`` is needed, and ``C_1``, ``m_r``, ``G_max``, ``G`` and ``G_range`` are refused.
        None (default) or True: with the columns of V0 to V2 and a ``FutureWarning``.
    T : mapping, optional
        ``{order: T_n in Ω}`` – transfer impedance U_E,n/I_F,n of the station, one for every order (measured or
        calculated; no default) – with ``zero_sequence_A`` and ``fundamental_A`` also for these orders. It gives the
        earth potential rise of V3 and is not added to the loop (give it in ``Z_F`` for that).
    zero_sequence_A : mapping, optional
        ``{order: current in A}`` for orders of the zero sequence without an estimate – from a staged test or an
        assumption of yours; no default (None: they are not in the table).
    fundamental_A : float, optional
        Fundamental component of the residual current in A for the rows ``I_1`` and ``I_RES`` (None: without them).

    Returns
    -------
    pandas.DataFrame
        ``variant`` (with a fault impedance per order), ``order`` (or ``"I_H"``, ``"I_1"``, ``"I_RES"``), ``f_Hz``,
        ``m_over_mr``, ``Z_F_Ohm``, ``U_V``, ``given`` (with ``zero_sequence_A`` or ``fundamental_A``: a current given
        by the user, not estimated), the columns of the methods in A and, with ``T``, ``T_Ohm`` and ``U_E_V``.

    Raises
    ------
    ValueError
        With ``v0_to_v2=False``: without ``Z_mv`` or with an input of V0 to V2; with ``T`` but without V3; if ``Z_F``
        or ``T`` lack an order; for an order of ``zero_sequence_A`` that is not one of the zero sequence or has an
        estimate, or for a negative current.
    """
    variants = list(Z_F) if isinstance(Z_F, (list, tuple)) else [Z_F]
    numbered = any(isinstance(z, Mapping) for z in variants)
    orders = sorted(int(m) for m in voltages)
    if v0_to_v2 is False:
        given = [k for k, v in dict(C_1=C_1, m_r=m_r, G_max=G_max, G=G, G_range=G_range).items() if v is not None]
        if given:
            raise ValueError(tr("forecast.v0_to_v2_inputs", inputs=", ".join(given)))
        if Z_mv is None:
            raise ValueError(tr("forecast.v3_needs_z_mv"))
    else:
        warnings.warn(tr("forecast.v0_to_v2_columns"), FutureWarning, stacklevel=2)
    if T is not None and Z_mv is None:
        raise ValueError(tr("forecast.v3_needs_z_mv"))
    for z in variants:
        for m in orders:
            order_value(z, m, "Z_F")
    zero = {int(m): float(v) for m, v in (zero_sequence_A or {}).items()}
    bad = sorted(m for m, v in zero.items() if m % 3 or m in orders or not v >= 0)
    if bad or (fundamental_A is not None and not float(fundamental_A) >= 0):
        raise ValueError(tr("forecast.zero_sequence_orders", orders=bad or [1]))
    given = bool(zero) or fundamental_A is not None
    if T is not None:                                                # every order needs its T_n
        earth_potential_rise({m: 0.0 for m in orders + list(zero) + ([1] if fundamental_A is not None else [])}, T)
    classical, resonance = classical_bound.__wrapped__, resonance_bound.__wrapped__
    estimate, envelope = network_data_estimate.__wrapped__, network_data_envelope.__wrapped__
    old = v0_to_v2 is not False
    methods = (["V0_A"] if old else []) + (["V1_A"] if G_max is not None else []) + \
              (["V2_A"] if G is not None and C_1 else []) + (["V2_envelope_A"] if G_range is not None and C_1 else []) + \
              (["V3_A"] if Z_mv is not None and any(m in Z_mv for m in orders) else [])
    t_abs = (lambda m: abs(order_value(T, m, "T"))) if T is not None else None
    rows = []
    for k, z in enumerate(variants, start=1):
        part = []
        for m in sorted(set(orders) | set(zero)):
            r = dict(variant=k) if numbered else {}
            r.update(order=m, f_Hz=m * f1)
            if m_r:
                r["m_over_mr"] = m / m_r
            if m in zero:                                            # given by the user, the same for every method
                r.update(Z_F_Ohm=float("nan") if numbered else _ohm(z), U_V=float("nan"), given=True)
                r.update({c: zero[m] for c in methods})
                if T is not None:
                    r.update(T_Ohm=t_abs(m), U_E_V=zero[m] * t_abs(m))
                part.append(r)
                continue
            zf = order_value(z, m, "Z_F")
            U = abs(complex(voltages[m]))
            r.update(Z_F_Ohm=abs(zf) if numbered else _ohm(z), U_V=U)
            if given:
                r["given"] = False
            if "V0_A" in methods:
                r["V0_A"] = classical(U, m, I_C, U_LE, Z_F=zf, I_L=I_L)
            if "V1_A" in methods:
                r["V1_A"] = resonance(U, m, I_C, U_LE, G_max, Z_F=zf, I_L=I_L)
            if "V2_A" in methods:
                r["V2_A"] = estimate(U, m, G, C_1, Z_up[m], I_C, U_LE, Z_F=zf, I_L=I_L, d=d, f1=f1, damping=damping)
            if "V2_envelope_A" in methods:
                r["V2_envelope_A"], r["G_envelope_S"] = envelope(U, m, G_range[0], G_range[1], C_1, Z_up[m], I_C,
                                                                 U_LE, Z_F=zf, I_L=I_L, d=0.0, f1=f1)
            if "V3_A" in methods:
                zm = Z_mv.get(m)
                r["V3_A"] = (network_estimate(U, m, zm, Z_up[m], I_C, U_LE, Z_F=zf, I_L=I_L, d=d, damping=damping)
                             if zm is not None and np.isfinite(complex(zm)) else float("nan"))
                if T is not None:
                    r["T_Ohm"] = t_abs(m)
                    r["U_E_V"] = r["V3_A"] * r["T_Ohm"]
            part.append(r)
        cols = methods + (["U_E_V"] if T is not None else [])
        head = dict(variant=k) if numbered else {}
        head.update(Z_F_Ohm=float("nan") if numbered else _ohm(z))
        total = dict(head, order="I_H", **({"given": False} if given else {}))
        total.update({c: float(np.sqrt(sum(r[c] ** 2 for r in part))) for c in cols})
        rows.extend(part + [total])
        if fundamental_A is not None:
            I1 = float(fundamental_A)
            one = dict(head, order="I_1", given=True, **{c: I1 for c in methods})
            if T is not None:
                one.update(T_Ohm=t_abs(1), U_E_V=I1 * t_abs(1))
            rows.extend([one, dict(head, order="I_RES", given=False,
                                   **{c: float(np.hypot(one[c], total[c])) for c in cols})])
    df = pd.DataFrame(rows)
    first = (["variant"] if numbered else []) + ["order", "f_Hz"] + (["m_over_mr"] if m_r else []) + \
        ["Z_F_Ohm", "U_V"] + (["given"] if given else [])
    rest = [c for c in df.columns if c not in first]
    return df[first + rest]


def network_estimate_series(series: pd.DataFrame, voltages: Mapping[int, float], I_C: float, U_LE: float,
                            Z_up: Mapping[int, complex], *, quantile: float, Z_F: Any = 0.0,
                            I_L: Optional[float] = None, d: float = 0.0, f1: float = 50.0, damping: str = "series",
                            zero_sequence_A: Optional[Mapping[int, float]] = None,
                            fundamental_A: Optional[float] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """V3 per recording or section of a measuring day, and its quantile over them.

    The state of the network changes over the day and the year, and the forecast needs its unfavourable quantile, not
    the estimate of the pooled recordings. Every reliable entry of
    [`mv_network_series`][groundfault.transformer.mv_network_series] gives its own MV network and with it its own V3
    ([`estimates_without_fault`][groundfault.forecast.bounds.estimates_without_fault], V3 alone); the quantile over
    the entries is taken per order and of I_H and I_RES themselves. With the quantile of the voltage (e.g. the 95 %
    quantile of a power-quality measurement) the quantile of the current is the forecast with the corresponding
    quantile of the loop impedance (e.g. its 5 % quantile). The quantile of I_H is smaller than √Σ of the quantiles of
    the orders (``attrs["IH_of_quantiles_A"]``) when the orders do not reach their high values at the same time.

    Parameters
    ----------
    series : pandas.DataFrame
        The first table of [`mv_network_series`][groundfault.transformer.mv_network_series] (``entry`` or
        ``recording``, ``order``, ``R_Ohm``, ``X_Ohm``, ``reliable``); only its reliable rows are used.
    voltages, I_C, U_LE, Z_up, I_L, d, f1, damping, zero_sequence_A, fundamental_A
        As in [`estimates_without_fault`][groundfault.forecast.bounds.estimates_without_fault].
    quantile : float
        The quantile over the entries, 0 … 1 (e.g. 0.95) – yours, no default.
    Z_F : float, complex or mapping, optional
        Fault impedance in Ω, one value or ``{order: Z_F,m}``.

    Returns
    -------
    (pandas.DataFrame, pandas.DataFrame)
        Per entry the table of ``estimates_without_fault`` (V3) with ``entry``, ``recording``, ``section``,
        ``start`` and ``Z_MV_Ohm`` – NaN for an order that is not reliable in the entry, and then also for its
        ``I_H`` and ``I_RES``; and per order (and ``I_H``, ``I_1``, ``I_RES``) ``entries`` (with a value),
        ``quantile_A``, ``median_A``, ``min_A`` and ``max_A``. The second table's ``attrs`` hold ``quantile``,
        ``IH_of_quantiles_A`` and ``hints``.

    Raises
    ------
    ValueError
        For a quantile outside 0 … 1, several variants of ``Z_F`` or a series without a reliable entry.
    """
    q = float(quantile)
    if not 0.0 <= q <= 1.0 or isinstance(Z_F, (list, tuple)):
        raise ValueError(tr("forecast.series_inputs", quantile=quantile))
    key = "entry" if "entry" in series.columns else "recording"
    info = [c for c in ("entry", "recording", "section", "start") if c in series.columns]
    ok = series[series.reliable.astype(bool) & series.order.isin([int(m) for m in voltages])]
    parts = []
    for _, g in ok.groupby(key, sort=True):
        z_mv = {int(r.order): complex(r.R_Ohm, r.X_Ohm) for r in g.itertuples()}
        t = estimates_without_fault(voltages, I_C, U_LE, Z_up, Z_F=Z_F, I_L=I_L, d=d, Z_mv=z_mv, f1=f1,
                                    damping=damping, v0_to_v2=False, zero_sequence_A=zero_sequence_A,
                                    fundamental_A=fundamental_A)
        if "V3_A" not in t.columns:
            continue
        t.insert(t.columns.get_loc("V3_A"), "Z_MV_Ohm", [abs(z_mv[o]) if o in z_mv else float("nan")
                                                         for o in t.order])
        for j, c in enumerate(info):
            t.insert(j, c, g[c].iloc[0])
        parts.append(t)
    if not parts:
        raise ValueError(tr("forecast.series_empty"))
    per = pd.concat(parts, ignore_index=True)
    rows = []
    for o in parts[0].order:
        v = pd.to_numeric(per.loc[per.order == o, "V3_A"], errors="coerce").dropna().to_numpy()
        rows.append(dict(order=o, entries=int(v.size), quantile_A=float(np.quantile(v, q)) if v.size else np.nan,
                         median_A=float(np.median(v)) if v.size else np.nan,
                         min_A=float(v.min()) if v.size else np.nan, max_A=float(v.max()) if v.size else np.nan))
    summary = pd.DataFrame(rows)
    numeric = summary[[not isinstance(o, str) for o in summary.order]]
    lacking = int(per.loc[per.order == "I_H", "V3_A"].isna().sum())
    summary.attrs.update(quantile=q, IH_of_quantiles_A=float(np.sqrt(np.nansum(numeric.quantile_A ** 2))),
                         hints=[tr("forecast.series_incomplete", n=lacking, total=len(parts))] if lacking else [])
    return per, summary
