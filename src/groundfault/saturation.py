# -*- coding: utf-8 -*-
"""Saturated current sensors – the current of a fault beyond the range of the sensor, reconstructed.

A current clamp for the residual current of an earth fault (some tens of amperes) is far too small for the current of
a double earth fault (some kiloamperes). A Rogowski coil with an integrator then shows three effects in one channel:

1. **Clipping** – the output stays at its limit while the current is beyond the range.
2. **Lost state** – the integrator does not follow the current during the clipping; afterwards the waveform has the
   right shape but an unknown offset.
3. **Lower cut-off frequency** – the integrator is a high-pass of about 1 Hz. An offset that the clipping leaves
   behind decays with its time constant and looks like a large DC component of the current, which never flowed.

The module takes these effects back, in this order:

* [`fit_sensor`][groundfault.saturation.fit_sensor] finds the high-pass of the sensor from the free response after the
  fault has been cleared: the current is zero, what the channel still shows is the sensor alone.
* [`SensorModel.invert`][groundfault.saturation.SensorModel.invert] removes the high-pass from the recorded signal.
* [`saturated`][groundfault.saturation.saturated] marks the clipped samples. Between them lie the **free segments** –
  the flanks of the current, usually twice per period –, each with its own unknown offset.
* [`reconstruct`][groundfault.saturation.reconstruct] fits a **reference channel** that does not saturate to the free
  segments and fills the gaps with it. A reference is any signal that follows the fault current linearly: the earth
  potential rise at the fault location, the voltage of the faulted phase at the busbar (the drop across the line), the
  current of another clamp. Its relation to the current is a first-order transfer function, so a phase angle and a
  decaying DC component are reproduced.

The result states what was measured and what was reconstructed: the free samples keep their measured values, the gaps
are marked, and the spread over the fits that each leave out one flank of the current (jackknife) gives the uncertainty
of every later result. The reconstruction needs free segments: a current so large that the sensor shows no flank, or a
fault without any linear reference, cannot be reconstructed.

Where the current of a stage is compared with its reference afterwards (e.g. the earth potential rise per ampere), the
comparison is not independent in the gaps. [`Reconstruction.segments`][groundfault.saturation.Reconstruction] holds the
independent part: the deviation of every free segment from the fit of all others.

Examples
--------
>>> import numpy as np
>>> from groundfault.saturation import SensorModel
>>> sensor = SensorModel((-1.5 + 4.4j, -1.5 - 4.4j), limits=(-500.0, 500.0))
>>> fs = 10000.0
>>> t = np.arange(0, 0.2, 1 / fs)
>>> i = 300 * np.sin(2 * np.pi * 50 * t) + 150 * np.exp(-t / 0.05)      # A, with a decaying DC component
>>> recorded = sensor.record(i, fs)
>>> bool(np.abs(recorded - i).max() > 25), bool(np.abs(sensor.invert(recorded, fs) - i).max() < 0.5)
(True, True)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from . import i18n
from .i18n import tr

__all__ = ["SensorModel", "fit_sensor", "find_limits", "saturated", "Reconstruction", "reconstruct"]

i18n.register({
    "saturation.poles": {
        "en": "The poles of a sensor must have a negative real part, complex ones in conjugate pairs: {poles}",
        "de": "Die Pole eines Sensors brauchen einen negativen Realteil, komplexe treten paarweise konjugiert auf: "
              "{poles}"},
    "saturation.coupling": {
        "en": "coupling must be one of the real poles of the sensor: {coupling} (poles {poles})",
        "de": "coupling muss einer der reellen Pole des Sensors sein: {coupling} (Pole {poles})"},
    "saturation.limits": {
        "en": "The limits of a sensor must be (smallest, largest) with smallest < 0 < largest: {limits}",
        "de": "Die Grenzen eines Sensors müssen (kleinster, größter) Wert mit kleinster < 0 < größter sein: {limits}"},
    "saturation.free_response": {
        "en": "The free response of the sensor needs at least {need:.2g} s, given are {have:.2g} s.",
        "de": "Die freie Antwort des Sensors braucht mindestens {need:.2g} s, angegeben sind {have:.2g} s."},
    "saturation.no_limits": {
        "en": "No limits for the channel {name}: give SensorModel.limits (find_limits found no plateau).",
        "de": "Keine Grenzen für den Kanal {name}: SensorModel.limits angeben (find_limits fand kein Plateau)."},
    "saturation.not_saturated": {
        "en": "No channel reaches its limits between {start:.4f} s and {stop:.4f} s – nothing to reconstruct.",
        "de": "Kein Kanal erreicht zwischen {start:.4f} s und {stop:.4f} s seine Grenzen – nichts zu rekonstruieren."},
    "saturation.lengths": {
        "en": "{name}: {have} samples, but the time vector has {need}.",
        "de": "{name}: {have} Abtastwerte, der Zeitvektor hat aber {need}."},
    "saturation.too_few": {
        "en": "Only {n} free samples in {k} segments – too few for {p} parameters of the reference.",
        "de": "Nur {n} freie Abtastwerte in {k} Abschnitten – zu wenige für {p} Parameter der Bezugsgröße."},
    "saturation.not_anchored": {
        "en": "No free segment has a known offset (before the first saturation, or with a range of zero current after "
              "the clearance): the DC component of the reconstruction rests on the reference alone.",
        "de": "Kein freier Abschnitt hat einen bekannten Versatz (vor der ersten Sättigung oder mit einem stromlosen "
              "Bereich nach der Abschaltung): Der Gleichanteil der Rekonstruktion beruht allein auf der Bezugsgröße."},
    "saturation.large_gap": {
        "en": "Between {start:.4f} s and {stop:.4f} s no sensor is free for {ms:.1f} ms – the waveform there follows "
              "the reference alone.",
        "de": "Zwischen {start:.4f} s und {stop:.4f} s ist {ms:.1f} ms lang kein Sensor frei – der Verlauf folgt dort "
              "allein der Bezugsgröße."},
    "saturation.corner_at_bound": {
        "en": "The time constant of the reference lies at its bound ({ms:.3g} ms) – the reference does not follow the "
              "current with a first-order transfer function, or the free segments do not determine it.",
        "de": "Die Zeitkonstante der Bezugsgröße liegt an ihrer Grenze ({ms:.3g} ms) – die Bezugsgröße folgt dem Strom "
              "nicht mit einer Übertragungsfunktion erster Ordnung, oder die freien Abschnitte bestimmen sie nicht."},
})
i18n.register_labels(columns={
    "sensor": "Sensor", "duration_ms": "Dauer_ms", "offset_A": "Versatz_A", "anchored": "Versatz_bekannt",
    "n_samples": "Abtastwerte",
    "deviation_without_A": "Abweichung_ohne_Abschnitt_A", "offset_without_A": "Versatzaenderung_ohne_Abschnitt_A",
    "adjustment_start_A": "Anpassung_Beginn_A", "adjustment_end_A": "Anpassung_Ende_A", "peak_A": "Scheitel_A"})


# ---------------------------------------------------------------- sensor
@dataclass(frozen=True)
class SensorModel:
    """High-pass and limits of a current sensor.

    The recorded signal follows from the current with H(s) = sⁿ/Π(s − p_k) – gain 1 well above the cut-off frequency,
    no DC. Passive integrators of Rogowski coils have one pole, active ones two or three.

    Attributes
    ----------
    poles : tuple of complex
        Poles p_k in 1/s: negative real part, complex ones in conjugate pairs. Empty: no high-pass.
    limits : (float, float), optional
        Smallest and largest value that the channel can show, in A (with the sign of the corrected channel).
    coupling : float, optional
        Real pole in 1/s that belongs to an AC coupling **behind** the limiter. Such a channel does not stay at its
        limit: the plateaus droop towards zero, and their level shifts with the mean value of the signal before.
        ``limits`` then holds for the signal in front of the coupling
        ([`SensorModel.at_limiter`][groundfault.saturation.SensorModel.at_limiter]).
    residual : float
        Standard deviation of the free response from the model in A (of
        [`fit_sensor`][groundfault.saturation.fit_sensor]).

    Raises
    ------
    ValueError
        For poles that are not stable or not conjugate, or limits that do not enclose zero.

    Examples
    --------
    >>> s = SensorModel((-6.3,))                       # one pole: 1 Hz
    >>> round(s.cutoff_hz, 2), round(abs(s.gain(50.0)), 4)
    (1.0, 0.9998)
    """
    poles: Tuple[complex, ...] = ()
    limits: Optional[Tuple[float, float]] = None
    coupling: Optional[float] = None
    residual: float = float("nan")

    def __post_init__(self):
        p = tuple(complex(x) for x in self.poles)
        c = np.poly(p) if p else np.ones(1)
        if any(not math.isfinite(abs(x)) or x.real >= 0 for x in p) or \
                np.abs(np.imag(c)).max() > 1e-6 * max(1.0, np.abs(c).max()):
            raise ValueError(tr("saturation.poles", poles=self.poles))
        object.__setattr__(self, "poles", p)
        if self.limits is not None:
            lo, hi = (float(x) for x in self.limits)
            if not lo < 0 < hi:
                raise ValueError(tr("saturation.limits", limits=self.limits))
            object.__setattr__(self, "limits", (lo, hi))
        if self.coupling is not None:
            near = [x.real for x in p if abs(x.imag) < 1e-9 and abs(x.real - self.coupling) <= 1e-3 * abs(x.real)]
            if not near:
                raise ValueError(tr("saturation.coupling", coupling=self.coupling, poles=self.poles))
            object.__setattr__(self, "coupling", float(near[0]))

    @property
    def coefficients(self) -> np.ndarray:
        """c_1 … c_n of Π(s − p_k) = sⁿ + c_1·sⁿ⁻¹ + … + c_n."""
        return np.real(np.poly(self.poles))[1:] if self.poles else np.zeros(0)

    def gain(self, f) -> Union[complex, np.ndarray]:
        """Complex gain of the recorded signal at the frequency ``f`` in Hz."""
        s = 2j * np.pi * np.asarray(f, float)
        g = np.ones_like(s)
        for p in self.poles:
            g = g * s / (s - p)
        return complex(g) if np.ndim(f) == 0 else g

    @property
    def cutoff_hz(self) -> float:
        """Highest frequency at which the gain is 1/√2 (the lower cut-off frequency) in Hz; 0 without poles."""
        if not self.poles:
            return 0.0
        top = max(abs(p) for p in self.poles) / (2 * np.pi)
        f = np.geomspace(top / 100, top * 100, 4001)
        below = np.flatnonzero(np.abs(self.gain(f)) < math.sqrt(0.5))
        return float(f[below[-1]]) if len(below) else 0.0

    def invert(self, recorded, fs: float) -> np.ndarray:
        """The current behind a recorded signal: i = y + c_1·∫y + c_2·∬y + …

        The signal must start with the sensor at rest (zero current, its zero offset removed). Over long signals a
        remaining zero offset grows with the integrals: keep the range to the fault itself (some tenths of a second).
        Clipped samples enter the integrals with their limit: from there on the result has an unknown offset that
        changes slowly – [`reconstruct`][groundfault.saturation.reconstruct] determines it per free segment.

        Parameters
        ----------
        recorded : array_like
            Recorded signal in A.
        fs : float
            Sampling rate in Hz.

        Returns
        -------
        numpy.ndarray
        """
        y = np.asarray(recorded, float)
        out, integral = y.copy(), y
        for c in self.coefficients:
            integral = _cumulative(integral, fs)
            out += c * integral
        return out

    def at_limiter(self, recorded, fs: float) -> np.ndarray:
        """The signal in front of the AC coupling ``coupling``, where the limits are constant (without a coupling the
        recorded signal itself). The signal must start with the sensor at rest."""
        y = np.asarray(recorded, float)
        return y if self.coupling is None else y - self.coupling * _cumulative(y, fs)

    def record(self, current, fs: float, limits: bool = True) -> np.ndarray:
        """What the channel shows for a given current – for tests and demos.

        An integrator with the high-pass of ``poles`` that stops at its limits and loses the current beyond them, then
        the AC coupling. Without ``limits`` (or ``limits=False``) the linear response. The sensor is at rest before
        the first sample.
        """
        x = np.asarray(current, float)
        inner = [p for p in self.poles if self.coupling is None or p != complex(self.coupling)]
        y = x.copy()
        if inner:
            from scipy.signal import cont2discrete
            a = np.real(np.poly(inner))
            n = len(inner)
            F = np.zeros((n, n)); F[0] = -a[1:]
            F[1:, :-1] += np.eye(n - 1)
            # sⁿ/Π(s − p) = 1 + C·(s − F)⁻¹·B with the output as a state: integrate dy/dt = dx/dt − c_1·y − c_2·∫y − …
            lo, hi = self.limits if limits and self.limits else (-np.inf, np.inf)
            Fd = cont2discrete((F, np.eye(n), np.eye(n), np.zeros((n, n))), 1.0 / fs)[0]
            state = np.zeros(n)
            y = np.empty(len(x))
            for k, step in enumerate(np.diff(x, prepend=0.0)):
                state = Fd @ state
                state[0] = min(hi, max(lo, state[0] + step))
                y[k] = state[0]
        elif limits and self.limits:
            y = np.clip(y, *self.limits)
        if self.coupling is not None:
            from scipy.signal import lfilter
            b = np.exp(self.coupling / fs)
            y = lfilter([(1 + b) / 2, -(1 + b) / 2], [1.0, -b], y)
        return y

    def to_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return dict(poles=[[p.real, p.imag] for p in self.poles], limits=list(self.limits) if self.limits else None,
                    coupling=self.coupling,
                    residual_A=None if not math.isfinite(self.residual) else float(self.residual),
                    cutoff_hz=self.cutoff_hz)


def _cumulative(y: np.ndarray, fs: float) -> np.ndarray:
    """Integral from the first sample (trapezoidal rule)."""
    out = np.empty(len(y))
    if len(y):
        out[0] = 0.0
        np.cumsum((y[1:] + y[:-1]) * (0.5 / fs), out=out[1:])
    return out


def _poles_from(q: np.ndarray, order: int) -> np.ndarray:
    """Poles from the logarithms of ω_0 and 2ζ per pair and of the real pole – always stable."""
    out: List[complex] = []
    for k in range(order // 2):
        w0, two_zeta = np.exp(q[2 * k]), np.exp(q[2 * k + 1])
        out += list(np.roots([1.0, two_zeta * w0, w0 * w0]))
    if order % 2:
        out.append(-np.exp(q[-1]))
    return np.asarray(out, complex)


def fit_sensor(t, recorded, order: Optional[int] = None, limits: Optional[Tuple[float, float]] = None,
               offset: bool = True) -> SensorModel:
    """High-pass of a sensor from its free response – the recorded signal while the current is zero.

    After the fault has been cleared no current flows; what the channel still shows is Σ A_k·exp(p_k·t): the poles of
    the sensor, whatever happened before (also after a saturation). The fit varies the poles and solves the
    amplitudes linearly.

    Parameters
    ----------
    t : array_like
        Times in s (uniform); only a range with zero current, starting a few milliseconds after the clearance. It
        should last until the signal has decayed (some seconds for an integrator of 1 Hz).
    recorded : array_like
        Recorded signal in A.
    order : {1, 2, 3}, optional
        Number of poles; default: the smallest whose residual is at most 1.5 times the best of the three – a pole that
        hardly improves the free response is not determined by it and would add a wrong drift to the inverse.
    limits : (float, float), optional
        Limits of the channel, stored in the result ([`find_limits`][groundfault.saturation.find_limits]).
    offset : bool, optional
        Fit the zero offset of the channel as well (default True).

    Returns
    -------
    SensorModel

    Raises
    ------
    ValueError
        If the range is shorter than 0.2 s.
    """
    from scipy.optimize import least_squares

    t, y = np.asarray(t, float), np.asarray(recorded, float)
    span = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    if span < 0.2:
        raise ValueError(tr("saturation.free_response", need=0.2, have=span))
    k = max(1, len(t) // 3000)                                   # the response is slow: block means
    n = len(t) // k * k
    x, v = (t[:n].reshape(-1, k).mean(axis=1) - t[0]), y[:n].reshape(-1, k).mean(axis=1)
    scale = float(np.abs(v - v[-1]).max()) or 1.0

    def basis(poles):
        cols = []
        done: List[complex] = []
        for p in poles:
            if any(abs(p - np.conj(q)) < 1e-9 * max(1.0, abs(p)) for q in done) and abs(p.imag) > 0:
                continue
            done.append(p)
            e = np.exp(p.real * x)
            cols += [e * np.cos(p.imag * x), e * np.sin(p.imag * x)] if abs(p.imag) > 0 else [e]
        if offset:
            cols.append(np.ones_like(x))
        return np.array(cols).T

    def residual(q, order_):
        B = basis(_poles_from(q, order_))
        c, *_ = np.linalg.lstsq(B, v, rcond=None)
        return (B @ c - v) / scale

    fits = {}
    for m in ((order,) if order else (1, 2, 3)):
        best = None
        for w0 in (2.0, 6.0, 20.0):
            for zeta in ((0.6, 1.6) if m >= 2 else (1.0,)):
                q0 = ([math.log(w0), math.log(zeta)] if m >= 2 else []) + ([math.log(w0 / 3)] if m % 2 else [])
                r = least_squares(residual, q0, args=(m,), bounds=([math.log(1e-2)] * m, [math.log(1e3)] * m),
                                  xtol=1e-12, ftol=1e-12)
                if best is None or r.cost < best.cost:
                    best = r
        fits[m] = (best, float(np.sqrt(np.mean(best.fun ** 2)) * scale))
    top = min(s for _, s in fits.values())
    m = min(k_ for k_, (_, s) in fits.items() if s <= 1.5 * top)
    return SensorModel(tuple(_poles_from(fits[m][0].x, m)), limits, residual=fits[m][1])


# ---------------------------------------------------------------- clipping
def find_limits(recorded, fs: float, min_ms: float = 0.3, tolerance: float = 0.01) -> Optional[Tuple[float, float]]:
    """Limits of a channel from its plateaus: the signal stays within ``tolerance`` of its largest (smallest) value for
    at least ``min_ms``.

    A sinusoidal crest is flat as well: 1 % of the peak at 50 Hz lasts 0.9 ms. A plateau therefore only counts if the
    signal enters it with a kink – the slope before it is at least five times the slope inside.

    Parameters
    ----------
    recorded : array_like
        Recorded signal.
    fs : float
        Sampling rate in Hz.
    min_ms : float, optional
        Shortest plateau in ms.
    tolerance : float, optional
        Height of the band below the extreme value, as a share of it.

    Returns
    -------
    (float, float) or None
        Smallest and largest value; None unless both sides show a plateau.
    """
    y = np.asarray(recorded, float)
    n = max(3, int(round(min_ms * 1e-3 * fs)))
    out = []
    for sign in (-1.0, 1.0):
        v = sign * y
        top = float(np.nanmax(v))
        if top <= 0:
            return None
        runs = [r for r in _runs(v >= top * (1 - tolerance)) if r[1] - r[0] >= n]
        ok = False
        for a, b in runs:
            w = v[max(0, a - n):a + 1]
            if len(w) < 2:
                continue
            before = float(np.max(np.abs(np.diff(w))))
            inside = float(np.median(np.abs(np.diff(v[a:b])))) if b - a > 2 else 0.0
            ok |= before > 5 * inside and before > top * tolerance / 2
        if not ok:
            return None
        out.append(sign * top)
    return out[0], out[1]


def saturated(recorded, fs: float, limits: Tuple[float, float], tolerance: float = 0.05, before_ms: float = 0.2,
              after_ms: float = 0.2) -> np.ndarray:
    """Samples of a channel at its limits, widened by a margin on both sides.

    Parameters
    ----------
    recorded : array_like
        Recorded signal.
    fs : float
        Sampling rate in Hz.
    limits : (float, float)
        Smallest and largest value of the channel.
    tolerance : float, optional
        Band below a limit that counts as saturated, as a share of the limit. The output of an integrator overshoots
        when it reaches its limit and then settles a few per cent lower; the band must contain the settled level.
    before_ms, after_ms : float, optional
        Margins before and after every plateau in ms – an amplifier already bends before the limit and needs a moment
        to leave it.

    Returns
    -------
    numpy.ndarray of bool
    """
    y = np.asarray(recorded, float)
    lo, hi = limits
    hit = (y >= hi * (1 - tolerance)) | (y <= lo * (1 - tolerance))
    out = hit.copy()
    a, b = int(round(before_ms * 1e-3 * fs)), int(round(after_ms * 1e-3 * fs))
    for i, j in _runs(hit):
        out[max(0, i - a):j + b] = True
    return out


def _runs(mask: np.ndarray) -> List[Tuple[int, int]]:
    """(start, stop) of the runs of True."""
    m = np.concatenate([[False], np.asarray(mask, bool), [False]])
    d = np.flatnonzero(m[1:] != m[:-1])
    return [(int(a), int(b)) for a, b in zip(d[::2], d[1::2])]


# ---------------------------------------------------------------- reconstruction
@dataclass
class Reconstruction:
    """A reconstructed current: measured where a sensor was free, from the reference in between.

    Attributes
    ----------
    t : numpy.ndarray
        Times in s.
    current : numpy.ndarray
        Reconstructed current in A. Before the range of the fit it is known up to the first saturation, NaN after it.
    measured : numpy.ndarray of bool
        True where at least one sensor was free and its offset is known.
    from_reference : numpy.ndarray
        Current from the reference alone in A (NaN outside the range of the fit).
    channels : dict
        Per sensor the signal without its high-pass and offset in A (NaN while it was saturated).
    segments : pandas.DataFrame
        The free segments: sensor, range, offset, whether the offset was known (``anchored``), number of samples and
        the RMS deviation from the reference (``deviation_A``); from the fit that leaves its group out the deviation
        in shape (``deviation_without_A``) and the change of the offset (``offset_without_A``) – the
        independent check of the linear relation.
    gaps : pandas.DataFrame
        The ranges without a free sensor: duration, largest current and the adjustment of the reference at both ends
        (``adjustment_start_A``, ``adjustment_end_A``).
    parameters : dict
        Transfer function of the reference per ampere: the gains and the time constant.
    replicates : list of numpy.ndarray
        The currents of the jackknife fits, each without one group of free segments that overlap in time.
    sensors : dict
        Sensor models used.
    residual : float
        RMS deviation of the free samples from the reference in A.
    hints : list of str
    """
    t: np.ndarray
    current: np.ndarray
    measured: np.ndarray
    from_reference: np.ndarray
    channels: Dict[str, np.ndarray]
    segments: pd.DataFrame
    gaps: pd.DataFrame
    parameters: Dict[str, Any]
    replicates: List[np.ndarray] = field(default_factory=list)
    sensors: Dict[str, SensorModel] = field(default_factory=dict)
    residual: float = float("nan")
    hints: List[str] = field(default_factory=list)

    def transfer(self, f: float, reference: Optional[str] = None) -> complex:
        """Reference per ampere of the fault current at the frequency ``f`` in Hz (e.g. V/A = Ω for a voltage) – with
        several references the value of one of them with the others at zero."""
        p = self.parameters
        g0, g1 = p["gains"][reference or next(iter(p["gains"]))]
        s = 2j * np.pi * float(f)
        return complex((1 + s * p["T_s"]) / (g0 + s * g1))

    def spread(self, function) -> Any:
        """Standard error of ``function(current)`` over the jackknife fits (a number or an array, complex: of the real
        and the imaginary part together).

        Parameters
        ----------
        function : callable
            Takes a current (array like ``t``) and returns a number or an array.

        Returns
        -------
        float or numpy.ndarray
            NaN with fewer than two fits.
        """
        if len(self.replicates) < 2:
            return float("nan")
        v = np.array([function(c) for c in self.replicates])
        n = len(v)
        e = np.sqrt((n - 1) / n * np.sum(np.abs(v - v.mean(axis=0)) ** 2, axis=0))
        return float(e) if np.ndim(e) == 0 else e


def _as_dict(x, name: str) -> Dict[str, Any]:
    return dict(x) if isinstance(x, Mapping) else {name: x}


def _low_pass(u: np.ndarray, T: float, fs: float) -> np.ndarray:
    """First-order low-pass 1/(1 + s·T), starting in the steady state of the first sample."""
    from scipy.signal import lfilter
    a = 2 * fs * T
    b = np.array([1.0, 1.0]) / (1 + a)
    den = np.array([1.0, (1 - a) / (1 + a)])
    return lfilter(b, den, u, zi=np.array([u[0] * (1 - b[0])]))[0]


class _Fit:
    """Least squares of the free segments against the references for one set of segments."""

    def __init__(self, t, refs, segments, fs, start, scale, bounds, derivative):
        self.t, self.refs, self.segments, self.fs = t, refs, segments, fs
        self.start, self.scale, self.bounds, self.derivative = start, scale, bounds, derivative

    def columns(self, T: float) -> np.ndarray:
        cols = []
        for u in self.refs.values():
            w = _low_pass(u, T, self.fs)
            cols += [w, (u - w) / T] if self.derivative else [w]
        cols.append(np.exp(-(self.t - self.start) / T))
        return np.array(cols).T

    def solve(self, T: float):
        B = self.columns(T)
        free = [k for k, s in enumerate(self.segments) if not s["anchored"]]
        rows, rhs = [], []
        for k, s in enumerate(self.segments):
            i = s["index"]
            O = np.zeros((len(i), len(free)))
            if not s["anchored"]:
                O[:, free.index(k)] = 1.0
            rows.append(np.hstack([B[i], O])); rhs.append(s["x"] - (s["offset"] if s["anchored"] else 0.0))
        A, b = np.vstack(rows), np.concatenate(rhs)
        # scale of the columns over the whole range: a decay that is over before the first free sample stays a column
        # of zeros (cut off by rcond) instead of getting an arbitrary amplitude
        norm = np.concatenate([np.sqrt(np.mean(B * B, axis=0)), np.ones(len(free))]); norm[norm == 0] = 1.0
        w = np.ones(len(b))
        for _ in range(12):                                # robust: soft-L1 weights
            p, *_ = np.linalg.lstsq(A / norm * w[:, None], b * w, rcond=1e-6)
            r = A @ (p / norm) - b
            s = self.scale or max(1.4826 * float(np.median(np.abs(r))), 1e-9)
            new = (1 + (r / s) ** 2) ** -0.25
            if np.abs(new - w).max() < 1e-4:
                break
            w = new
        p = p / norm
        s = self.scale or max(1.4826 * float(np.median(np.abs(r))), 1e-9)
        cost = float(np.sum(2 * s * s * (np.sqrt(1 + (r / s) ** 2) - 1)))
        return cost, p, r, B, free

    def run(self):
        from scipy.optimize import minimize_scalar
        lo, hi = (math.log(x) for x in self.bounds)
        grid = np.linspace(lo, hi, 13)
        if self.scale is None:                             # one scale for the comparison of all time constants
            best = min((self.solve(math.exp(g)) for g in grid), key=lambda q: float(np.median(np.abs(q[2]))))
            self.scale = max(1.4826 * float(np.median(np.abs(best[2]))), 1e-9)
        c = [self.solve(math.exp(g))[0] for g in grid]
        k = int(np.argmin(c))
        r = minimize_scalar(lambda g: self.solve(math.exp(g))[0], method="bounded",
                            bounds=(grid[max(0, k - 1)], grid[min(len(grid) - 1, k + 1)]), options=dict(xatol=1e-3))
        T = math.exp(r.x)
        cost, p, res, B, free = self.solve(T)
        step = 2 if self.derivative else 1
        n = step * len(self.refs) + 1
        offsets = {j: float(p[n + i]) for i, j in enumerate(free)}
        gains = {name: (float(p[step * j]), float(p[step * j + 1]) if self.derivative else 0.0)
                 for j, name in enumerate(self.refs)}
        at_bound = k in (0, len(grid) - 1) and min(abs(r.x - lo), abs(r.x - hi)) < 0.02 * (hi - lo)
        return dict(T=T, gains=gains, offsets=offsets, reference=B @ p[:n], residual=res, at_bound=at_bound)


def _groups(segments) -> List[List[int]]:
    """Segments of the fit that overlap in time, over all sensors."""
    out: List[List[int]] = []
    end = -1
    for k in sorted((j for j, s in enumerate(segments) if len(s["index"])), key=lambda j: segments[j]["all"][0]):
        a, b = int(segments[k]["all"][0]), int(segments[k]["all"][-1])
        if a <= end:
            out[-1].append(k)
        else:
            out.append([k])
        end = max(end, b)
    return out


def _assemble(t, segments, offsets, ref, k0, k1, skip: Sequence[int] = ()):
    """Current from the free segments and, in the gaps, the reference adjusted linearly to their ends (not to a
    segment outside the fit)."""
    n = len(t)
    total, count, fitted = np.zeros(n), np.zeros(n), np.zeros(n, bool)
    for k, s in enumerate(segments):
        if k in skip:
            continue
        c = s["offset"] if s["anchored"] else offsets.get(k)
        total[s["all"]] += s["x_all"] - c
        count[s["all"]] += 1
        fitted[s["all"]] |= len(s["index"]) > 0
    out = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    gaps = []
    hole = count == 0
    hole[:k0] = False; hole[k1:] = False
    for a, b in _runs(hole):
        e0 = out[a - 1] - ref[a - 1] if a > k0 and fitted[a - 1] else 0.0
        e1 = out[b] - ref[b] if b < n and fitted[b] and np.isfinite(ref[b]) else 0.0
        out[a:b] = ref[a:b] + np.interp(t[a:b], [t[max(a - 1, 0)], t[min(b, n - 1)]], [e0, e1])
        gaps.append(dict(from_s=float(t[a]), to_s=float(t[b - 1]), duration_ms=1e3 * float(t[b - 1] - t[a]) + 1e3 *
                         float(t[1] - t[0]), peak_A=float(out[a:b][np.argmax(np.abs(out[a:b]))]),
                         adjustment_start_A=float(e0), adjustment_end_A=float(e1)))
    return out, count > 0, gaps


def reconstruct(t, recorded, sensors, reference, *, rest: Tuple[float, float], start: Optional[float] = None,
                stop: Optional[float] = None, zero: Optional[Tuple[float, float]] = None,
                exclude: Sequence[Tuple[float, float]] = (),
                lost: Optional[Mapping[str, Sequence[Tuple[float, float]]]] = None, tolerance: float = 0.05,
                before_ms: float = 0.2, after_ms: float = 0.2, min_ms: float = 0.6,
                time_constant_ms: Tuple[float, float] = (0.02, 20.0),
                derivative: bool = True, scale_A: Optional[float] = None, smooth: int = 5,
                jackknife: bool = True) -> Reconstruction:
    """Reconstruct a current from saturated sensors and a reference that does not saturate.

    The free segments of all sensors – each with its own offset – are fitted together with

        i(t) = Σ_j (g_0j + s·g_1j)/(1 + s·T) · u_j(t)

    of the references u_j. With one voltage as reference this is i = (1 + s·T)⁻¹·(g_0 + s·g_1)·u, the inverse of an
    impedance with a resistive and an inductive part: the same parameters give the fundamental, the harmonics and a
    decaying DC component. The fit is robust (soft-L1 loss), the time constant is found by a bounded search. Free
    samples keep their measured value; in a gap the reference is shifted linearly so that it meets the free samples at
    both ends.

    The offset of a segment is known – the segment is *anchored* – before the first saturation (the sensor was at rest
    before the fault) and where it reaches the range ``zero`` without current. These segments fix the DC component.

    Parameters
    ----------
    t : array_like
        Times in s, uniform, from the rest before the fault to the end of the range.
    recorded : array_like or mapping
        Recorded current in A, or ``{name: signal}`` for several sensors on the same conductor, all with the same sign.
    sensors : SensorModel or mapping
        Sensor model with its limits, or one per channel.
    reference : array_like or mapping
        Reference signal, or ``{name: signal}`` for several that act together, e.g. the earth potential rise and the
        zero-sequence voltage (which drives further currents into the earthing system).
    rest : (float, float)
        Range before the fault without current: gives the zero offset of the sensors and of the references; the
        sensors are at rest at its end.
    start, stop : float, optional
        Range of the fit in s. Default: from one period (20 ms) before the first saturation to the beginning of
        ``zero`` (or the end of ``t``). Choose ``start`` at the change of the fault if the reference follows the
        current differently before it.
    zero : (float, float), optional
        Range after the clearance without current.
    exclude : list of (float, float), optional
        Ranges left out of the fit (e.g. the first samples after a change of the fault, with travelling waves); the
        free samples in them still keep their measured value.
    lost : mapping, optional
        ``{name of the channel: [(from, to), …]}`` – ranges in s that count as saturated although the channel stays
        below its limits: a steep edge (the discharge at the fault inception) can overdrive the input of an
        integrator, which then loses its state. The sign is an offset that differs between two sensors on the same
        conductor.
    tolerance, before_ms, after_ms : float, optional
        Detection of the clipped samples, see [`saturated`][groundfault.saturation.saturated].
    min_ms : float, optional
        Shortest free segment in ms.
    time_constant_ms : (float, float), optional
        Bounds of the time constant T in ms.
    derivative : bool, optional
        Fit the terms g_1 (default True). False for a voltage across a series impedance R + s·L, e.g. the voltage of
        the faulted phase at the busbar during a double earth fault: i = g_0·u/(1 + s·T) with g_0 = 1/R and T = L/R –
        fewer unknowns, a smaller uncertainty.
    scale_A : float, optional
        Deviation in A above which a sample loses weight (default: from the spread of the deviations).
    smooth : int, optional
        Samples of the smoothing of the references (quadratic, odd; 1 = none) – the derivative g_1 amplifies noise.
    jackknife : bool, optional
        Repeat the fit without each group of free segments for the uncertainty (default True). A group holds the
        segments of all sensors that overlap in time: two clamps on the same conductor show the same flank twice.

    Returns
    -------
    Reconstruction

    Raises
    ------
    ValueError
        If no channel is saturated, a channel has no limits, the lengths differ or too few free samples are left.
    """
    t = np.asarray(t, float)
    fs = (len(t) - 1) / float(t[-1] - t[0])
    rec, refs = _as_dict(recorded, "i"), _as_dict(reference, "reference")
    sens = dict(sensors) if isinstance(sensors, Mapping) else {k: sensors for k in rec}
    for name, x in [*rec.items(), *refs.items()]:
        if len(np.asarray(x)) != len(t):
            raise ValueError(tr("saturation.lengths", name=name, have=len(np.asarray(x)), need=len(t)))
    r0, r1 = np.searchsorted(t, [rest[0] - 0.25 / fs, rest[1] - 0.25 / fs])
    masks, free_signal, usable = {}, {}, {}
    for name, x in rec.items():
        y = np.asarray(x, float) - float(np.mean(np.asarray(x, float)[r0:r1]))
        inner = np.zeros(len(t)); inner[r1:] = sens[name].at_limiter(y[r1:], fs)
        lim = sens[name].limits or find_limits(inner, fs)
        if lim is None:
            raise ValueError(tr("saturation.no_limits", name=name))
        masks[name] = saturated(inner, fs, lim, tolerance, before_ms, after_ms)
        for a, b in (lost or {}).get(name, ()):
            masks[name] |= (t >= a) & (t <= b)
        z = np.zeros(len(t)); z[r1:] = sens[name].invert(y[r1:], fs)
        free_signal[name] = z
        usable[name] = SensorModel(sens[name].poles, lim, sens[name].coupling, sens[name].residual)
    stop = float(stop if stop is not None else zero[0] if zero else t[-1])
    hits = [np.flatnonzero(m & (t <= stop)) for m in masks.values()]
    if not any(len(h) for h in hits):
        raise ValueError(tr("saturation.not_saturated", start=float(t[0] if start is None else start), stop=stop))
    first = {n: (h[0] if len(h) else len(t)) for n, h in zip(masks, hits)}
    start = float(start if start is not None else max(t[r1], t[min(first.values())] - 0.02))
    k0, k1 = np.searchsorted(t, [start - 0.25 / fs, stop + 0.25 / fs])
    end = np.searchsorted(t, zero[1] + 0.25 / fs) if zero else k1
    out_of_fit = np.zeros(len(t), bool)
    for a, b in exclude:
        out_of_fit |= (t >= a) & (t < b)
    n_min = max(3, int(round(min_ms * 1e-3 * fs)))
    segments = []
    for name, m in masks.items():
        ok = ~m
        ok[:k0] = False; ok[end:] = False
        for a, b in _runs(ok):
            b_fit = min(b, k1)
            z = free_signal[name]
            anchored, offset = b <= first[name], 0.0
            if b_fit - a < (1 if anchored else n_min):
                continue
            if zero and not anchored:
                q = np.arange(a, b)[(t[a:b] >= zero[0]) & (t[a:b] < zero[1])]
                if len(q) >= n_min:
                    anchored, offset = True, float(np.mean(z[q]))
            idx = np.arange(a, b_fit)
            idx = idx[~out_of_fit[idx]]
            if len(idx) < n_min:                                  # too short for the fit: measured values only
                if not anchored:
                    continue
                idx = idx[:0]
            segments.append(dict(sensor=name, all=np.arange(a, b), x_all=z[a:b], index=idx, x=z[idx],
                                 anchored=bool(anchored), offset=offset))
    parameters = (2 if derivative else 1) * len(refs) + 1 + sum(not s["anchored"] for s in segments)
    samples, used = sum(len(s["index"]) for s in segments), sum(len(s["index"]) > 0 for s in segments)
    if samples < 2 * parameters or used < 2:
        raise ValueError(tr("saturation.too_few", n=samples, k=used, p=parameters))
    sm = {}
    for name, u in refs.items():
        u = np.asarray(u, float)
        u = u - float(np.mean(u[r0:r1]))
        if smooth and smooth > 2:
            from scipy.signal import savgol_filter
            u = savgol_filter(u, int(smooth) | 1, 2)
        sm[name] = u
    part = slice(k0, end)                                       # the reference is filtered from the start of the fit on
    shift = lambda s: dict(s, index=s["index"] - k0)
    bounds = tuple(1e-3 * x for x in time_constant_ms)

    def run(segs, scale):
        f = _Fit(t[part], {k: u[part] for k, u in sm.items()}, [shift(s) for s in segs], fs, t[k0], scale, bounds,
                 derivative)
        q = f.run()
        ref = np.full(len(t), np.nan); ref[part] = q["reference"]
        return q, ref, f.scale

    main, ref, scale = run(segments, scale_A)
    current, measured, gaps = _assemble(t, segments, main["offsets"], ref, k0, k1)
    current[r1:k0] = _mean_before(free_signal, masks, r1, k0)
    current[:r1] = 0.0
    measured[:k0] = np.isfinite(current[:k0])
    if zero:
        after = np.arange(k1, len(t))
        current[after] = np.where(np.isfinite(current[after]), current[after], 0.0)
    rows, at = [], 0
    for k, s in enumerate(segments):
        n = len(s["index"])
        r = main["residual"][at:at + n]; at += n
        rows.append(dict(sensor=s["sensor"], from_s=float(t[s["all"][0]]), to_s=float(t[s["all"][-1]]),
                         duration_ms=1e3 * len(s["all"]) / fs, anchored=s["anchored"],
                         offset_A=s["offset"] if s["anchored"] else main["offsets"][k], n_samples=n,
                         deviation_A=float(np.sqrt(np.mean(r * r))) if n else float("nan"),
                         deviation_without_A=float("nan"), offset_without_A=float("nan")))
    replicates = []
    groups = _groups(segments)
    for group in groups if jackknife and len(groups) > 2 else []:
        kept = [j for j in range(len(segments)) if j not in group]
        try:
            q_, ref_, _ = run([segments[j] for j in kept], scale)
        except np.linalg.LinAlgError:
            continue
        for k in group:
            s = segments[k]
            if len(s["index"]) >= n_min:
                e = s["x"] - ref_[s["index"]]
                rows[k]["offset_without_A"] = float(np.mean(e)) - rows[k]["offset_A"]
                rows[k]["deviation_without_A"] = float(np.std(e))
        c_, _, _ = _assemble(t, segments, {kept[j]: v for j, v in q_["offsets"].items()}, ref_, k0, k1, skip=group)
        bad = ~np.isfinite(c_)
        c_[bad] = current[bad]; c_[:k0] = current[:k0]
        replicates.append(c_)
    hints = []
    if not any(s["anchored"] and len(s["index"]) for s in segments):
        hints.append(tr("saturation.not_anchored"))
    for g in gaps:
        if g["duration_ms"] > 10.0:
            hints.append(tr("saturation.large_gap", start=g["from_s"], stop=g["to_s"], ms=g["duration_ms"]))
    if main["at_bound"]:
        hints.append(tr("saturation.corner_at_bound", ms=1e3 * main["T"]))
    channels = {}
    for name in rec:
        c = np.full(len(t), np.nan)
        for k, s in enumerate(segments):
            if s["sensor"] == name:
                c[s["all"]] = s["x_all"] - (s["offset"] if s["anchored"] else main["offsets"][k])
        channels[name] = c
    res = main["residual"]
    return Reconstruction(
        t=t, current=current, measured=measured, from_reference=ref, channels=channels, segments=pd.DataFrame(rows),
        gaps=pd.DataFrame(gaps, columns=["from_s", "to_s", "duration_ms", "peak_A", "adjustment_start_A",
                                         "adjustment_end_A"]),
        parameters=dict(T_s=main["T"], gains=main["gains"], start_s=float(t[k0]),
                        stop_s=float(t[min(k1, len(t)) - 1]), scale_A=float(scale)),
        replicates=replicates, sensors=usable, residual=float(np.sqrt(np.mean(res * res))), hints=hints)


def _mean_before(signals: Mapping[str, np.ndarray], masks: Mapping[str, np.ndarray], a: int, b: int) -> np.ndarray:
    """Mean of the sensors up to their first saturation, NaN after the last one: the offset of a later free segment is
    unknown outside the fit (samples a … b)."""
    x = np.array([np.where(np.maximum.accumulate(masks[n][a:b]), np.nan, v[a:b]) for n, v in signals.items()])
    n = np.isfinite(x).sum(axis=0)
    return np.where(n > 0, np.nansum(x, axis=0) / np.maximum(n, 1), np.nan)
