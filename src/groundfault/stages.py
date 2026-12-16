# -*- coding: utf-8 -*-
"""Fault stages – the short states of a fault that evolves, each with its own phasors.

An earth fault in a compensated network raises the voltage of the healthy phases. A weak point somewhere else can then
flash over: the earth fault turns into a double earth fault, later perhaps into a three-phase fault at the second
location, until the protection clears it. Each of these **stages** lasts a few periods at most – too short for the
windows of [`evaluate`][groundfault.evaluation.evaluate], and with a decaying DC component in all of them.

[`evaluate_stages`][groundfault.stages.evaluate_stages] fits every stage on its own
([`ls_phasors`][groundfault.dsp.ls_phasors]): harmonics, a DC component that decays with the time constant of the
fault loop, and a constant. Signals are plain arrays with a common time vector, or a
[`Reconstruction`][groundfault.saturation.Reconstruction] of a current whose sensors were saturated; its spread then
gives the uncertainty.

The earthing system is linear. [`StageResult.ratio`][groundfault.stages.StageResult.ratio] uses this for a check: the
earth potential rise per ampere of the fault current must be the same in every stage in which the current at this
location dominates – from some hundred amperes to some kiloamperes. In the **single-phase** stage of a compensated
network it usually differs at the fundamental: the residual current is small, and the capacitive current of the
network behind the fault location, which flows through the same earthing system, is not.

A stage of at least 0.1 s – the single-phase earth fault before the second fault – can also be evaluated with
[`evaluate`][groundfault.evaluation.evaluate] and ``Settings(dc="fit", T_win=0.1)``.

Examples
--------
>>> import numpy as np
>>> from groundfault.stages import Stage, evaluate_stages
>>> fs = 10000.0
>>> t = np.arange(0, 0.1, 1 / fs)
>>> i = np.sqrt(2) * np.where(t < 0.04, 1500.0, 350.0) * np.cos(2 * np.pi * 50 * t)
>>> r = evaluate_stages(t, {"i_f": i, "u_e": 0.055 * i}, [Stage("1", 0.0, 0.04), Stage("2", 0.04, 0.1)])
>>> round(abs(r.value("1", "i_f")), 1), round(abs(r.value("2", "i_f")), 1)
(1500.0, 350.0)
>>> r.ratio("u_e", "i_f").ratio.round(4).tolist()
[0.055, 0.055]
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from . import dsp, i18n
from .i18n import tr

__all__ = ["Stage", "StageResult", "evaluate_stages", "stage_orders"]

i18n.register({
    "stages.order": {
        "en": "Stage {name}: the end ({end:.4f} s) must lie after the start ({start:.4f} s) and the settling time.",
        "de": "Abschnitt {name}: Das Ende ({end:.4f} s) muss nach dem Beginn ({start:.4f} s) und der Einschwingzeit "
              "liegen."},
    "stages.twice": {"en": "Stage {name} is given twice.", "de": "Abschnitt {name} ist doppelt angegeben."},
    "stages.unknown_stage": {"en": "No stage {name!r} – available: {known}",
                             "de": "Kein Abschnitt {name!r} – vorhanden: {known}"},
    "stages.unknown_signal": {"en": "No signal {name!r} – available: {known}",
                              "de": "Kein Signal {name!r} – vorhanden: {known}"},
    "stages.length": {"en": "Signal {name}: {have} samples, but the time vector has {need}.",
                      "de": "Signal {name}: {have} Abtastwerte, der Zeitvektor hat aber {need}."},
    "stages.condition": {
        "en": "Stage {stage}: {ms:.1f} ms are too short for the orders {orders} (condition number {cond:.0f}) – the "
              "phasors are uncertain.",
        "de": "Abschnitt {stage}: {ms:.1f} ms sind zu kurz für die Ordnungen {orders} (Konditionszahl {cond:.0f}) – "
              "die Zeiger sind unsicher."},
})
i18n.register_labels(columns={
    "stage": "Abschnitt", "signal": "Signal", "error": "Unsicherheit", "peak_max": "Scheitel_max",
    "peak_min": "Scheitel_min", "ratio_angle_deg": "Verhaeltnis_Winkel_deg", "ratio_error": "Verhaeltnis_Unsicherheit",
    "numerator": "Groesse", "denominator": "Bezugsgroesse", "periods": "Perioden", "dc": "Gleichanteil"})


@dataclass(frozen=True)
class Stage:
    """One stage of a fault.

    Attributes
    ----------
    name : str
        Short name, e.g. ``"B"``.
    start, end : float
        Range in s.
    description : str
        Text for tables and figures, e.g. ``"double earth fault L3-L1"``.
    settle_ms : float
        Time in ms left out at the start: the change of the fault discharges cables and starts travelling waves.
    orders : tuple of int, optional
        Harmonic orders of the fit (default: [`stage_orders`][groundfault.stages.stage_orders]).
    """
    name: str
    start: float
    end: float
    description: str = ""
    settle_ms: float = 1.0
    orders: Optional[Tuple[int, ...]] = None

    def __post_init__(self):
        if not self.start + 1e-3 * self.settle_ms < self.end:
            raise ValueError(tr("stages.order", name=self.name, start=self.start, end=self.end))

    @property
    def duration_s(self) -> float:
        """Length in s."""
        return float(self.end - self.start)


def stage_orders(duration_s: float, f1: float = 50.0) -> Tuple[int, ...]:
    """Harmonic orders that a stage of a given length resolves.

    Up to 1.5 periods the odd orders 1 to 7, up to 4 periods the odd orders up to 13 – a short stage with its decaying
    DC component cannot separate even orders from that component –, above all orders up to 25.

    Examples
    --------
    >>> stage_orders(0.017), stage_orders(0.05), len(stage_orders(0.2))
    ((1, 3, 5, 7), (1, 3, 5, 7, 9, 11, 13), 25)
    """
    periods = float(duration_s) * float(f1)
    if periods > 4:
        return tuple(range(1, 26))
    return tuple(range(1, 14 if periods > 1.5 else 8, 2))


@dataclass
class StageResult:
    """Phasors of all signals in all stages.

    Attributes
    ----------
    stages : list of Stage
    f1 : float
        Fundamental frequency of the fits in Hz.
    phasors : pandas.DataFrame
        One row per stage, signal and order: ``value`` (complex RMS phasor, phase referred to the first sample of the
        time vector), ``magnitude``, ``angle_deg`` and ``error`` (standard error of the magnitude).
    summary : pandas.DataFrame
        One row per stage and signal: range, true RMS value, largest and smallest instantaneous value, constant part
        of the fit (``dc``), RMS value of the residual.
    hints : list of str
    """
    stages: List[Stage]
    f1: float
    phasors: pd.DataFrame
    summary: pd.DataFrame
    hints: List[str] = field(default_factory=list)

    def _check(self, stage: Optional[str] = None, signal: Optional[str] = None) -> None:
        names = [s.name for s in self.stages]
        if stage is not None and stage not in names:
            raise KeyError(tr("stages.unknown_stage", name=stage, known=", ".join(names)))
        known = list(dict.fromkeys(self.summary["signal"]))
        if signal is not None and signal not in known:
            raise KeyError(tr("stages.unknown_signal", name=signal, known=", ".join(known)))

    def value(self, stage: str, signal: str, order: int = 1) -> complex:
        """Complex RMS phasor (NaN if the order was not fitted).

        Raises
        ------
        KeyError
            For an unknown stage or signal.
        """
        return complex(self._row(stage, signal, order, "value"))

    def error(self, stage: str, signal: str, order: int = 1) -> float:
        """Standard error of the magnitude (NaN if the order was not fitted)."""
        return float(np.real(self._row(stage, signal, order, "error")))

    def _row(self, stage, signal, order, column):
        self._check(stage, signal)
        d = self.phasors
        d = d[(d["stage"] == stage) & (d["signal"] == signal) & (d["order"] == int(order))]
        return d[column].iloc[0] if len(d) else float("nan")

    def ratio(self, numerator: str, denominator: str, order: int = 1,
              stages: Optional[Sequence[str]] = None) -> pd.DataFrame:
        """Ratio of two signals per stage – e.g. the earth potential rise per ampere of the fault current in Ω.

        Parameters
        ----------
        numerator, denominator : str
            Names of the signals.
        order : int, optional
            Harmonic order.
        stages : sequence of str, optional
            Stages that define the common value (default: all).

        Returns
        -------
        pandas.DataFrame
            One row per stage: both magnitudes, ``ratio`` with its angle and standard error and ``deviation_pct`` – the
            distance of the ratio from the common value (the mean of the complex ratios of ``stages``) in per cent of
            it. The common value is stored in ``df.attrs["common"]``.

        Raises
        ------
        KeyError
            For an unknown stage or signal.
        """
        names = [s.name for s in self.stages]
        for s in stages or ():
            self._check(s)
        rows, values = [], {}
        for s in names:
            a, b = self.value(s, numerator, order), self.value(s, denominator, order)
            q = a / b if abs(b) > 0 else complex("nan")
            values[s] = q
            ea, eb = self.error(s, numerator, order), self.error(s, denominator, order)
            rows.append(dict(stage=s, numerator=abs(a), denominator=abs(b), ratio=abs(q),
                             ratio_angle_deg=float(np.degrees(np.angle(q))),
                             ratio_error=float(abs(q) * np.hypot(ea / abs(a), eb / abs(b))) if abs(a) > 0 else np.nan))
        use = [values[s] for s in (stages or names) if np.isfinite(abs(values[s]))]
        common = complex(np.mean(use)) if use else complex("nan")
        for r in rows:
            r["deviation_pct"] = float(100 * abs(values[r["stage"]] - common) / abs(common)) if use else float("nan")
        out = pd.DataFrame(rows)
        out.attrs["common"] = common
        return out

    def table(self, order: int = 1, signals: Optional[Sequence[str]] = None, value: str = "magnitude") -> pd.DataFrame:
        """One row per stage, one column per signal: ``value`` is a column of ``phasors`` (``"magnitude"``,
        ``"angle_deg"``, ``"error"``) for one order."""
        names = list(signals) if signals is not None else list(dict.fromkeys(self.summary["signal"]))
        for n in names:
            self._check(signal=n)
        d = self.phasors[self.phasors["order"] == int(order)]
        return d.pivot(index="stage", columns="signal", values=value).reindex(
            index=[s.name for s in self.stages], columns=names)

    def to_dict(self) -> Dict[str, Any]:
        """JSON form: stages, phasors as [real, imaginary], peaks and RMS values."""
        out: Dict[str, Any] = dict(f1=float(self.f1), stages=[], hints=list(self.hints))
        for s in self.stages:
            signals = {}
            for _, q in self.summary[self.summary["stage"] == s.name].iterrows():
                p = self.phasors[(self.phasors["stage"] == s.name) & (self.phasors["signal"] == q["signal"])]
                signals[q["signal"]] = dict(
                    {k: float(q[k]) for k in ("rms", "peak_max", "peak_min", "dc", "deviation")},
                    phasors={str(int(o)): [float(np.real(v)), float(np.imag(v))]
                             for o, v in zip(p["order"], p["value"])},
                    errors={str(int(o)): float(e) for o, e in zip(p["order"], p["error"])})
            out["stages"].append(dict(name=s.name, start_s=float(s.start), end_s=float(s.end),
                                      description=s.description, signals=signals))
        return out


def evaluate_stages(t, signals: Mapping[str, Any], stages: Sequence[Stage], *, f1: float = 50.0,
                    decay_ms: Union[Sequence[float], Mapping[str, Sequence[float]]] = (),
                    degree: Optional[int] = None) -> StageResult:
    """Phasors, RMS values and peaks of the signals in every stage.

    Parameters
    ----------
    t : array_like
        Times in s, uniform.
    signals : mapping
        ``{name: array}`` or ``{name: Reconstruction}`` (its current) on the time vector ``t``. Samples that are NaN
        are left out.
    stages : sequence of Stage
        Stages with different names.
    f1 : float, optional
        Fundamental frequency in Hz. Take it from the interval before the fault: a stage is too short to estimate it.
    decay_ms : sequence of float or mapping, optional
        Time constants in ms of decaying DC components – L/R of the fault loop, e.g. ``1e3·parameters["T_s"]`` of a
        reconstruction from the voltage at the busbar –, for all stages or per stage name.
    degree : int, optional
        Degree of the polynomial of the slow drift. Default: 0 (a constant) below three periods, above one degree per
        50 ms, at most 8.

    Returns
    -------
    StageResult

    Raises
    ------
    ValueError
        If two stages have the same name, the lengths differ or a stage has fewer samples than unknowns.
    """
    t = np.asarray(t, float)
    fs = (len(t) - 1) / float(t[-1] - t[0])
    stages = list(stages)
    seen = set()
    for s in stages:
        if s.name in seen:
            raise ValueError(tr("stages.twice", name=s.name))
        seen.add(s.name)
    arrays, spread = {}, {}
    for name, x in signals.items():
        if hasattr(x, "spread") and hasattr(x, "current"):
            spread[name], x = x.spread, x.current
        x = np.asarray(x, float)
        if len(x) != len(t):
            raise ValueError(tr("stages.length", name=name, have=len(x), need=len(t)))
        arrays[name] = x
    rows, summary, hints = [], [], []
    for s in stages:
        a, b = np.searchsorted(t, [s.start + 1e-3 * s.settle_ms - 0.25 / fs, s.end - 0.25 / fs])
        a0 = int(np.searchsorted(t, s.start - 0.25 / fs))
        length = (b - a) / fs
        orders = tuple(s.orders or stage_orders(length, f1))
        deg = degree if degree is not None else 0 if length * f1 < 3 else int(min(8, max(1, round(length / 0.05))))
        tau = [1e-3 * float(x) for x in (decay_ms.get(s.name, ()) if isinstance(decay_ms, Mapping) else decay_ms)]
        turn = np.exp(-2j * np.pi * f1 * (t[a] - t[0]) * np.asarray(orders))        # phase referred to t[0]

        def fit(x):
            r = dsp.ls_phasors(x[a:b], fs, f1, orders, deg, tau)
            return r, np.array([r.phasors[m] for m in orders]) * turn

        for name, x in arrays.items():
            r, p = fit(x)
            errors = np.array([r.errors[m] for m in orders])
            if name in spread:
                e = np.atleast_1d(spread[name](lambda c: fit(np.asarray(c, float))[1]))
                errors = np.where(np.isfinite(e), np.hypot(errors, np.where(np.isfinite(e), e, 0.0)), errors)
            for m, v, e in zip(orders, p, errors):
                rows.append(dict(stage=s.name, signal=name, order=int(m), value=complex(v), magnitude=float(abs(v)),
                                 angle_deg=float(np.degrees(np.angle(v))), error=float(e)))
            seg = x[a0:b]
            ok = np.isfinite(seg)
            summary.append(dict(
                stage=s.name, signal=name, from_s=float(s.start), to_s=float(s.end), duration_ms=1e3 * s.duration_s,
                periods=s.duration_s * f1, rms=float(np.sqrt(np.mean(seg[ok] ** 2))) if ok.any() else float("nan"),
                peak_max=float(np.max(seg[ok])) if ok.any() else float("nan"),
                peak_min=float(np.min(seg[ok])) if ok.any() else float("nan"),
                dc=float(np.mean(r.drift)), deviation=r.residual))
        if r.condition > 30:
            hints.append(tr("stages.condition", stage=s.name, ms=1e3 * length, cond=r.condition,
                            orders=", ".join(str(m) for m in orders)))
    return StageResult(stages, float(f1), pd.DataFrame(rows), pd.DataFrame(summary), hints)
