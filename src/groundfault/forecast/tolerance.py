# -*- coding: utf-8 -*-
"""Margin of a forecast from comparisons with measured earth faults – the one-sided tolerance limit of the ratios
forecast/measurement.

Every comparison of a forecast with a measured current gives a ratio q = I_forecast/I_measured: the checks of the
network model ([`cross_check`][groundfault.forecast.model.NetworkModel.cross_check],
[`fault_check`][groundfault.forecast.model.NetworkModel.fault_check],
[`verify`][groundfault.forecast.model.NetworkModel.verify]) and V3 against a later earth fault. Taking ln q as
normally distributed, the forecast multiplied by

    s_Z(N) = exp(k_N·s − m)

covers the measured current in at least the share ``coverage`` of the cases with the probability ``confidence`` – m
and s are the mean and the standard deviation of ln q over the N ratios, and k_N is the factor of the one-sided
tolerance limit of a normal distribution,

    k_N = t'_{N−1}(confidence; δ = z_p·√N)/√N,

the quantile of the non-central t distribution with N − 1 degrees of freedom and the non-centrality z_p·√N, z_p the
quantile of the standard normal distribution at ``coverage`` (D. B. Owen, 1958; M. G. Natrella, *Experimental
Statistics*, NBS Handbook 91, 1963, Table A-7; ISO 16269-6). k_N falls towards z_p with every further comparison
(k_∞ = 1.645 for 95 %), so the factor falls with N also when the scatter stays the same, and a forecast that lies high
on average (m > 0) needs less.

The factor, its coverage and its confidence stay the user's: the package contains none of them.
[`anonymous_comparisons`][groundfault.forecast.tolerance.anonymous_comparisons] writes the comparisons of a network
without its names, so that the comparisons of several networks can be pooled.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from ..i18n import tr

__all__ = ["ToleranceFactor", "tolerance_k", "tolerance_factor", "anonymous_comparisons"]


def _share(name: str, value: Any) -> float:
    """A share strictly between 0 and 1."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = float("nan")
    if not 0.0 < v < 1.0 or isinstance(value, bool):
        raise ValueError(tr("forecast.share_open", name=name, value=value))
    return v


def tolerance_k(n: int, coverage: float, confidence: float) -> float:
    """Factor k_N of the one-sided tolerance limit of a normal distribution.

    Parameters
    ----------
    n : int
        Number of values N (at least 2).
    coverage : float
        Share of the population below the limit, e.g. 0.95.
    confidence : float
        Probability that the limit covers this share, e.g. 0.90.

    Returns
    -------
    float
        k_N – the limit is mean + k_N·standard deviation of the sample.

    Raises
    ------
    ValueError
        For N < 2 or a share outside (0, 1).

    Examples
    --------
    >>> round(tolerance_k(10, 0.95, 0.95), 3)
    2.911
    """
    from scipy import stats

    n = int(n)
    if n < 2:
        raise ValueError(tr("forecast.tolerance_two", n=n))
    p, g = _share("coverage", coverage), _share("confidence", confidence)
    return float(stats.nct.ppf(g, n - 1, stats.norm.ppf(p) * math.sqrt(n)) / math.sqrt(n))


@dataclass(frozen=True)
class ToleranceFactor:
    """Multiplicative factor s_Z of a forecast from N ratios forecast/measurement.

    Attributes
    ----------
    factor : float
        s_Z = exp(k_N·s − m).
    k : float
        Factor k_N of the one-sided tolerance limit.
    n : int
        Number N of ratios.
    mean_ln, std_ln : float
        Mean m and standard deviation s (N − 1 in the denominator) of ln q.
    coverage, confidence : float
        Share of the cases the factor covers and the probability that it does.
    """
    factor: float
    k: float
    n: int
    mean_ln: float
    std_ln: float
    coverage: float
    confidence: float

    def __float__(self) -> float:
        return float(self.factor)


def tolerance_factor(ratios, *, coverage: float, confidence: float) -> ToleranceFactor:
    """Multiplicative factor s_Z of a forecast from comparisons with measured currents.

    Parameters
    ----------
    ratios : array_like or pandas.DataFrame
        Ratios q = I_forecast/I_measured (forecasts without margin and factor), or a table of a check with the column
        ``ratio`` – select its rows first (per order, or the rows ``I_H``). Values that are not finite are left out.
    coverage : float
        Share of the cases the factor shall cover, e.g. 0.95 – your choice, no default.
    confidence : float
        Probability that it covers them, e.g. 0.90 – your choice, no default.

    Returns
    -------
    ToleranceFactor

    Raises
    ------
    ValueError
        With fewer than two finite ratios, a ratio that is not positive or a share outside (0, 1).
    """
    q = np.asarray(ratios["ratio"] if isinstance(ratios, pd.DataFrame) else ratios, dtype=float).ravel()
    q = q[np.isfinite(q)]
    if (q <= 0).any():
        raise ValueError(tr("forecast.tolerance_positive"))
    k = tolerance_k(q.size, coverage, confidence)
    ln = np.log(q)
    m, s = float(ln.mean()), float(ln.std(ddof=1))
    return ToleranceFactor(factor=math.exp(k * s - m), k=k, n=int(q.size), mean_ln=m, std_ln=s,
                           coverage=float(coverage), confidence=float(confidence))


def anonymous_comparisons(checks: pd.DataFrame, network: str = "") -> pd.DataFrame:
    """The comparisons of a network without its names – to be pooled with those of other networks.

    Parameters
    ----------
    checks : pandas.DataFrame
        Rows of [`cross_check`][groundfault.forecast.model.NetworkModel.cross_check],
        [`fault_check`][groundfault.forecast.model.NetworkModel.fault_check] or
        [`verify`][groundfault.forecast.model.NetworkModel.verify] (or any table with ``order``, ``I_measured_A`` and
        ``I_forecast_A``) – best without margin and factor.
    network : str, optional
        A label of your choice for the network (e.g. ``"A"``) – not its name if the table leaves the company.

    Returns
    -------
    pandas.DataFrame
        ``network``, ``case`` (the targets numbered in their order of appearance), ``mode``, ``Z_F_Ohm``, ``order``,
        ``kind``, ``I_measured_A``, ``I_forecast_A``, ``ratio`` and ``ln_ratio`` – the columns that exist; no name of
        a test, an earth fault or a model.
    """
    df = checks.copy()
    if "ratio" not in df.columns:
        with np.errstate(divide="ignore", invalid="ignore"):
            df["ratio"] = df["I_forecast_A"].astype(float) / df["I_measured_A"].astype(float)
    targets = df["target"] if "target" in df.columns else pd.Series(range(len(df)), index=df.index)
    df.insert(0, "case", pd.factorize(targets)[0] + 1)
    df.insert(0, "network", str(network))
    with np.errstate(divide="ignore", invalid="ignore"):
        df["ln_ratio"] = np.log(df["ratio"].astype(float))
    keep = ["network", "case", "mode", "Z_F_Ohm", "order", "kind", "I_measured_A", "I_forecast_A", "ratio", "ln_ratio"]
    return df[[c for c in keep if c in df.columns]].reset_index(drop=True)
