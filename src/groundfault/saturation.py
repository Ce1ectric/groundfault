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
of every later result. The reconstruction needs free segments: a current so large that the sensor shows no flank cannot
be reconstructed.

**Every kind of sensor.** The steps are the same for every channel – find the saturation, describe the sensor,
reconstruct from the best evidence available, mark what was reconstructed –, only the model of the sensor changes. Each
model records a current, inverts a recording and marks its saturated samples
([`sensor_model`][groundfault.saturation.sensor_model] builds it from the type and the range of the sensor):

* [`SensorModel`][groundfault.saturation.SensorModel] with poles – a Rogowski coil with its integrator. It keeps its
  state (``memory``): after a saturation every free segment has an unknown offset.
* [`SensorModel`][groundfault.saturation.SensorModel] without poles – the input range of the recorder, a divider, a
  probe, a Hall clamp: clipping without memory. The free samples are valid as recorded; the slowly drifting offset of a
  Hall clamp is taken out linearly between the rest before the fault and the range ``zero`` after it.
* [`CoreSensor`][groundfault.saturation.CoreSensor] – an iron-core clamp or a current transformer, whose core
  saturates once its flux reaches the knee, earlier with a DC component or remanence. The samples up to the knee in
  every half period are valid, the rest is a gap ([`fit_core`][groundfault.saturation.fit_core] reads knee and
  remanence off a recording).

Without a reference ``reconstruct(…, reference=None)`` fits a model of the current itself – harmonics and a decaying DC
component per stage of the fault – to the free segments. [`scan`][groundfault.saturation.scan] lists the saturated
ranges of every channel of a recording, [`evidence`][groundfault.saturation.evidence] compares the methods that apply
(a second sensor, Kirchhoff's current law, a reference, the model of the current) stage by stage.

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
import warnings
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from . import i18n
from .i18n import tr

__all__ = ["SensorModel", "CoreSensor", "sensor_model", "sensor_kind", "fit_sensor", "fit_core", "find_limits",
           "saturated", "scan", "Reconstruction", "reconstruct", "evidence", "SENSOR_KINDS", "SCAN_COLUMNS"]

SENSOR_KINDS = ("rogowski", "core", "hall", "divider", "probe")
"""Types of sensors: Rogowski coil with integrator, iron-core clamp or current transformer, Hall clamp, voltage divider,
probe (see [`sensor_model`][groundfault.saturation.sensor_model])."""
_KIND_ALIASES = {"rogowskispule": "rogowski", "integrator": "rogowski", "ct": "core", "clamp": "core",
                 "wandler": "core", "stromwandler": "core", "eisenkern": "core", "stromzange": "core", "zange": "core",
                 "hallwandler": "hall", "hallzange": "hall", "teiler": "divider", "spannungsteiler": "divider",
                 "tastkopf": "probe", "sonde": "probe"}
SCAN_COLUMNS = ("channel", "kind", "from_s", "to_s", "duration_ms", "value", "note")
"""Columns of [`scan`][groundfault.saturation.scan]."""
_EVIDENCE_COLUMNS = ("stage", "order", "method", "basis", "magnitude", "angle_deg", "error", "reconstructed_pct",
                     "deviation_pct", "best")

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
    "saturation.large_gap_model": {
        "en": "Between {start:.4f} s and {stop:.4f} s no sensor is free for {ms:.1f} ms – the waveform there follows "
              "the model of the current alone.",
        "de": "Zwischen {start:.4f} s und {stop:.4f} s ist {ms:.1f} ms lang kein Sensor frei – der Verlauf folgt dort "
              "allein dem Modell des Stroms."},
    "saturation.decay_at_bound": {
        "en": "The time constant of the DC component lies at its bound ({ms:.3g} ms) – widen time_constant_ms, or the "
              "free segments do not determine it.",
        "de": "Die Zeitkonstante des Gleichanteils liegt an ihrer Grenze ({ms:.3g} ms) – time_constant_ms erweitern, "
              "oder die freien Abschnitte bestimmen sie nicht."},
    "saturation.gap_not_filled": {
        "en": "{count} gaps longer than max_gap_ms = {ms:g} ms not filled (the longest {longest:.1f} ms): the current "
              "there is unknown.",
        "de": "{count} Lücken länger als max_gap_ms = {ms:g} ms nicht gefüllt (die längste {longest:.1f} ms): Der "
              "Strom ist dort unbekannt."},
    "saturation.no_reference": {
        "en": "A reconstruction with the model of the current has no reference and no transfer function.",
        "de": "Eine Rekonstruktion mit dem Modell des Stroms hat keine Bezugsgröße und keine Übertragungsfunktion."},
    "saturation.knee": {
        "en": "The knee of a core must be a positive flux in A·s: {knee}",
        "de": "Das Knie eines Kerns muss ein positiver Fluss in A·s sein: {knee}"},
    "saturation.kind": {
        "en": "Unknown type of sensor {kind!r} – allowed: {allowed}",
        "de": "Unbekannter Sensortyp {kind!r} – zulässig: {allowed}"},
    "saturation.core_range": {
        "en": "A core needs its range (peak value of the largest sinusoidal current without saturation).",
        "de": "Ein Kern braucht seinen Messbereich (Scheitelwert des größten sinusförmigen Stroms ohne Sättigung)."},
    "saturation.no_core": {
        "en": "The recording shows no saturation of a core (no collapse of the secondary current).",
        "de": "Die Aufzeichnung zeigt keine Sättigung eines Kerns (kein Zusammenbruch des Sekundärstroms)."},
    "saturation.note_offset": {
        "en": "offset of the sensor after the saturation, decays to {share:.0f} % of the limit",
        "de": "Versatz des Sensors nach der Sättigung, klingt auf {share:.0f} % der Grenze ab"},
    "saturation.note_offset_unknown": {
        "en": "offset of the sensor after the saturation or a DC component of the current – a second sensor or the type "
              "of the sensor tells them apart",
        "de": "Versatz des Sensors nach der Sättigung oder Gleichanteil des Stroms – ein zweiter Sensor oder der "
              "Sensortyp unterscheidet sie"},
    "saturation.note_group_offset": {
        "en": "offset after the saturation that {others} do not show",
        "de": "Versatz nach der Sättigung, den {others} nicht zeigen"},
    "saturation.note_plateau": {
        "en": "{count} plateaus at the limit",
        "de": "{count} Plateaus an der Grenze"},
    "saturation.note_dc": {
        "en": "DC component that {others} do not show",
        "de": "Gleichanteil, den {others} nicht zeigen"},
    "saturation.note_core": {
        "en": "secondary current collapses at a flux of {flux:.3g} A·s",
        "de": "Sekundärstrom bricht bei einem Fluss von {flux:.3g} A·s zusammen"},
    "saturation.note_jump": {
        "en": "step of {pct:.0f} % of the amplitude in one sample, no other channel changes",
        "de": "Sprung um {pct:.0f} % der Amplitude in einem Abtastwert, kein anderer Kanal ändert sich"},
})
i18n.register_labels(columns={
    "sensor": "Sensor", "duration_ms": "Dauer_ms", "offset_A": "Versatz_A", "anchored": "Versatz_bekannt",
    "n_samples": "Abtastwerte",
    "deviation_without_A": "Abweichung_ohne_Abschnitt_A", "offset_without_A": "Versatzaenderung_ohne_Abschnitt_A",
    "adjustment_start_A": "Anpassung_Beginn_A", "adjustment_end_A": "Anpassung_Ende_A", "peak_A": "Scheitel_A",
    "filled": "gefuellt", "kind": "Art", "value": "Wert", "note": "Hinweis", "method": "Methode", "basis": "Grundlage",
    "best": "beste", "reconstructed_pct": "rekonstruiert_proz"},
    values={"kind": {"plateau": "Plateau", "offset": "Versatz", "dc": "Gleichanteil", "core": "Kern",
                     "jump": "Sprung"},
            "basis": {"measured": "gemessen", "reference": "Bezugsgroesse", "model": "Strommodell"}})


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
    def memory(self) -> bool:
        """True with a high-pass: the integrator keeps its state, and a saturation leaves an unknown offset behind.
        Without poles the model clips without memory (the input range of a recorder, a divider, a Hall clamp)."""
        return bool(self.poles)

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

    def with_limits(self, recorded, fs: float, name: str = "–") -> "SensorModel":
        """The model with its limits – read off the plateaus of a recording
        ([`find_limits`][groundfault.saturation.find_limits]) unless given.

        Raises
        ------
        ValueError
            If the recording shows no plateau on both sides.
        """
        if self.limits is not None:
            return self
        found = find_limits(self.at_limiter(recorded, fs), fs)
        if found is None:
            raise ValueError(tr("saturation.no_limits", name=name))
        return replace(self, limits=found)

    def saturation(self, recorded, fs: float, tolerance: float = 0.05, before_ms: float = 0.2,
                   after_ms: float = 0.2) -> np.ndarray:
        """Saturated samples of a recording: at the limits in front of the AC coupling, widened by the margins (see
        [`saturated`][groundfault.saturation.saturated]). The recording starts with the sensor at rest.

        Raises
        ------
        ValueError
            Without limits, if the recording shows no plateau.
        """
        inner = self.at_limiter(recorded, fs)
        return saturated(inner, fs, self.with_limits(recorded, fs).limits, tolerance, before_ms, after_ms)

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
        return dict(kind="rogowski" if self.poles else "range",
                    poles=[[p.real, p.imag] for p in self.poles], limits=list(self.limits) if self.limits else None,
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


@dataclass(frozen=True)
class CoreSensor:
    """Iron-core clamp or current transformer – a core that saturates with its flux.

    The flux of the core is the integral of the voltage across the secondary loop, i.e. of the secondary current times
    the resistance of the loop. Referred to the primary current it is λ(t) = λ_0 + ∫ i_2 dt in A·s. Below the knee the
    secondary current follows the primary current (DC components too); at |λ| = knee the magnetising branch takes the
    current and the secondary current collapses until the primary current reverses – the ideal saturation, the first
    approximation of the models of current transformers in protection studies. A DC component or remanence shifts the
    flux and saturates the core earlier. The samples up to the knee in every half period are valid, the rest is a gap;
    the valid samples carry no offset (no memory).

    Attributes
    ----------
    knee_As : float
        Knee of the flux in A·s, referred to the primary current. A sinusoid of the peak value Î at f1 reaches
        Î/(2π·f1): a core rated for Î without saturation has at least this knee (``sensor_model("core", Î)``).
    remanence_As : float
        Flux at the start of the recording in A·s.
    residual : float
        Spread of the flux levels of the saturations in A·s (of [`fit_core`][groundfault.saturation.fit_core]).

    Raises
    ------
    ValueError
        For a knee that is not positive.

    Examples
    --------
    >>> import numpy as np
    >>> core = sensor_model("core", 1000.0)                 # 1 kA peak at 50 Hz without saturation
    >>> t = np.arange(0, 0.2, 1e-4)
    >>> i = 1414.0 * (np.exp(-t / 0.03) - np.cos(2 * np.pi * 50 * t))      # fully offset fault current
    >>> y = core.record(i, 1e4)
    >>> valid = ~core.saturation(y, 1e4)
    >>> bool(np.allclose(y[valid], i[valid])), round(float(valid.mean()), 2)
    (True, 0.51)
    """
    knee_As: float
    remanence_As: float = 0.0
    residual: float = float("nan")
    memory = False
    """A saturated core leaves no offset in the valid samples."""

    def __post_init__(self):
        if not (math.isfinite(float(self.knee_As)) and float(self.knee_As) > 0):
            raise ValueError(tr("saturation.knee", knee=self.knee_As))
        object.__setattr__(self, "knee_As", float(self.knee_As))
        object.__setattr__(self, "remanence_As", float(self.remanence_As))

    def gain(self, f) -> Union[complex, np.ndarray]:
        """Gain below the knee: 1 at every frequency."""
        return complex(1.0) if np.ndim(f) == 0 else np.ones(np.shape(f), complex)

    def flux(self, recorded, fs: float) -> np.ndarray:
        """Flux λ in A·s from the recorded secondary current (from rest, zero offset removed)."""
        return self.remanence_As + np.cumsum(np.asarray(recorded, float)) / fs

    def invert(self, recorded, fs: float) -> np.ndarray:
        """The current behind the valid samples: the recording itself."""
        return np.array(recorded, float)

    def saturation(self, recorded, fs: float, tolerance: float = 0.05, before_ms: float = 0.2,
                   after_ms: float = 0.2) -> np.ndarray:
        """Samples with a flux within ``tolerance`` of the knee, widened by the margins in ms."""
        hit = np.abs(self.flux(recorded, fs)) >= self.knee_As * (1 - tolerance)
        return _widen(hit, fs, before_ms, after_ms)

    def record(self, current, fs: float, limits: bool = True) -> np.ndarray:
        """What the channel shows for a given current – for tests and demos (``limits=False``: the current)."""
        x = np.asarray(current, float)
        if not limits:
            return x.copy()
        y, lam, knee = np.empty(len(x)), self.remanence_As, self.knee_As
        for k, v in enumerate(x):
            new = min(knee, max(-knee, lam + v / fs))
            y[k], lam = (new - lam) * fs, new
        return y

    def to_dict(self) -> Dict[str, Any]:
        """JSON form."""
        return dict(kind="core", knee_As=self.knee_As, remanence_As=self.remanence_As,
                    residual_As=None if not math.isfinite(self.residual) else float(self.residual))


def sensor_model(kind: str, peak: Optional[float], *, poles: Sequence[complex] = (), coupling: Optional[float] = None,
                 f1: float = 50.0, remanence_As: float = 0.0) -> Union[SensorModel, CoreSensor]:
    """Sensor model from the type and the range of a sensor (columns of the corrections file).

    Parameters
    ----------
    kind : str
        One of [`SENSOR_KINDS`][groundfault.saturation.SENSOR_KINDS] (German names such as ``Wandler``,
        ``Eisenkern``, ``Hallwandler``, ``Teiler``, ``Tastkopf`` too): ``"rogowski"`` – high-pass with ``poles`` and
        limits; ``"core"`` – [`CoreSensor`][groundfault.saturation.CoreSensor]; ``"hall"``, ``"divider"``, ``"probe"``
        – clipping without memory.
    peak : float or None
        Range: the largest instantaneous value the sensor transfers, in the unit of the channel (for a rating in RMS
        values of a sinusoid times √2). For a core the peak value of the largest sinusoidal current at ``f1`` without
        saturation: knee = peak/(2π·f1). None: limits unknown (found from the plateaus).
    poles, coupling
        High-pass of a Rogowski coil (see [`SensorModel`][groundfault.saturation.SensorModel]).
    f1 : float, optional
        Frequency of the rating of a core in Hz.
    remanence_As : float, optional
        Remanence of a core in A·s.

    Returns
    -------
    SensorModel or CoreSensor

    Raises
    ------
    ValueError
        For an unknown type, or a core without a range.
    """
    k = sensor_kind(kind)
    if k == "core":
        if not peak:
            raise ValueError(tr("saturation.core_range"))
        return CoreSensor(float(peak) / (2 * math.pi * f1), remanence_As)
    limits = (-float(peak), float(peak)) if peak else None
    return SensorModel(tuple(poles), limits, coupling) if k == "rogowski" else SensorModel((), limits)


def sensor_kind(name: str) -> str:
    """One of [`SENSOR_KINDS`][groundfault.saturation.SENSOR_KINDS] for a type of sensor as written in the corrections
    file (``"Wandler"`` → ``"core"``); ValueError for an unknown one."""
    k = str(name).strip().lower()
    k = _KIND_ALIASES.get(k, k)
    if k not in SENSOR_KINDS:
        raise ValueError(tr("saturation.kind", kind=name, allowed=", ".join(SENSOR_KINDS)))
    return k


def fit_core(recorded, fs: float, f1: float = 50.0, min_ms: float = 1.0, tolerance: float = 0.05) -> CoreSensor:
    """Knee and remanence of a core from a recording in which it saturates.

    While the core is saturated the secondary current collapses to almost zero – a *dead stretch*, entered with a step
    and shorter than half a period – and the flux stands at the knee: λ_rel = ∫ i_2 dt from the start reads knee − λ_0
    on the positive and −knee − λ_0 on the negative side. With both sides the knee and the remanence follow; with one
    side the remanence cannot be told from the knee and is taken as zero.

    Parameters
    ----------
    recorded : array_like
        Recorded secondary current, referred to the primary side, starting at rest with its zero offset removed.
    fs : float
        Sampling rate in Hz.
    f1 : float, optional
        Fundamental frequency in Hz (a dead stretch is shorter than half a period).
    min_ms : float, optional
        Shortest dead stretch in ms (a zero crossing of a sinusoid within 5 % lasts 0.3 ms at 50 Hz).
    tolerance : float, optional
        Band around zero of a dead stretch, as a share of the amplitude of the channel.

    Returns
    -------
    CoreSensor

    Raises
    ------
    ValueError
        If the recording shows no saturation.
    """
    y = np.asarray(recorded, float)
    lam = np.cumsum(y) / fs
    levels: Dict[int, List[float]] = {1: [], -1: []}
    for a, b, sign in _dead(y, fs, f1, min_ms, tolerance):
        levels[sign].append(float(np.median(lam[a:b])))
    if not levels[1] and not levels[-1]:
        raise ValueError(tr("saturation.no_core"))
    up, lo = (float(np.median(v)) if v else None for v in (levels[1], levels[-1]))
    knee, rem = ((up - lo) / 2, -(up + lo) / 2) if up is not None and lo is not None else (abs(up or lo), 0.0)
    spread = [x - float(np.median(v)) for v in levels.values() for x in v]
    return CoreSensor(knee, rem, residual=float(np.sqrt(np.mean(np.square(spread)))))


def _dead(y: np.ndarray, fs: float, f1: float, min_ms: float, tolerance: float,
          every: bool = False) -> List[Tuple[int, int, int]]:
    """(start, stop, sign) of the ranges in which a secondary current collapses: near zero for ``min_ms`` up to half a
    period, entered with a step from at least a fifth of the amplitude (not at a zero crossing); ``every``: also the
    longer ones and those that last to the end."""
    amp = float(np.quantile(np.abs(y), 0.99)) if len(y) else 0.0
    if amp <= 0:
        return []
    n_min, n_max, k = int(round(min_ms * 1e-3 * fs)), int(round(fs / (2 * f1))), max(1, int(round(3e-4 * fs)))
    out = []
    for a, b in _runs(np.abs(y) <= tolerance * amp):
        if a == 0 or b - a < n_min or not every and (b == len(y) or b - a > n_max):
            continue
        before = y[max(0, a - k):a]
        if np.abs(before).max() >= 0.2 * amp:
            out.append((a, b, 1 if before[np.argmax(np.abs(before))] > 0 else -1))
    return out


# ---------------------------------------------------------------- clipping
def find_limits(recorded, fs: float, min_ms: float = 0.3, tolerance: float = 0.01,
                both: bool = True) -> Optional[Tuple[float, float]]:
    """Limits of a channel from its plateaus: the signal stays within ``tolerance`` of its largest (smallest) value for
    at least ``min_ms``.

    A crest is flat as well: 1 % of the peak of a sine at 50 Hz lasts 0.9 ms, and a third or fifth harmonic flattens
    a crest further or gives it two humps (the current in a PEN conductor, a network voltage). A plateau therefore
    only counts if it is flat – the median step between two samples in it is at most 0.1 % of the limit, the noise of
    a clipped channel – and if the signal enters it with a kink. A smooth signal with the curvature c (second
    difference) it shows just before the band reaches the band, of the height δ, with a step of about √(2·c·δ) + c; a
    clipped signal does so with the slope of its flank. The step into the band must be at least twice that, at least
    five times the steps inside and at least half the band. A sine of 50 Hz sampled at 10 kHz and clipped by 4 % of
    its peak or more is found with the default tolerance. How a sensor leaves a plateau depends on how it recovers
    from the saturation and is not tested.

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
    both : bool, optional
        True (default): both sides must show a plateau. False: one side is enough if it shows at least two – a DC
        component drives a sensor to one of its limits only –; the other limit is then ±inf.

    Returns
    -------
    (float, float) or None
        Smallest and largest value; None unless both sides (with ``both=False``: one side) show a plateau.
    """
    y = np.asarray(recorded, float)
    n = max(3, int(round(min_ms * 1e-3 * fs)))
    (lo, n_lo), (hi, n_hi) = _plateaus(y, n, -1.0, tolerance), _plateaus(y, n, 1.0, tolerance)
    if n_lo and n_hi:
        return lo, hi
    if both or max(n_lo, n_hi) < 2:
        return None
    return (lo if n_lo else -np.inf), (hi if n_hi else np.inf)


def _plateaus(y: np.ndarray, n: int, sign: float, tolerance: float) -> Tuple[float, int]:
    """Largest (``sign`` = 1) or smallest value (−1) of ``y`` and the number of plateaus at it."""
    v = sign * y
    top = float(np.nanmax(v))
    band = top * tolerance
    count = 0
    for a, b in _runs(v >= top - band) if top > 0 else ():
        if b - a < n:
            continue
        inside = float(np.median(np.abs(np.diff(v[a:b])))) if b - a > 2 else 0.0
        if inside > 1e-3 * top:
            continue
        # the entry (the exit only for a plateau at the start): a sensor recovers from saturation as its circuit
        # lets it, the step out of a plateau tells nothing
        kink = _kink(v[max(0, a - n - 2):a + 1], band) or _kink(v[b - 1:b + n + 2][::-1], band)
        if kink is not None:
            step, smooth = kink
            count += step >= 2.0 * smooth and step > 5 * inside and step > band / 2
    return sign * top, int(count)


def _kink(w: np.ndarray, band: float) -> Optional[Tuple[float, float]]:
    """Step into a plateau and the step a smooth signal would take there: ``w`` leads into the plateau, its last
    sample is the first one on it. None if ``w`` is too short (the plateau at the start or end of the recording)."""
    s = np.diff(w)
    if len(s) < 4:
        return None
    c = float(np.median(np.abs(np.diff(s[:-1]))))        # curvature before the band (the last step may enter it)
    return float(np.max(s[-2:])), float(np.sqrt(2.0 * c * band) + c)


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
    return _widen((y >= hi * (1 - tolerance)) | (y <= lo * (1 - tolerance)), fs, before_ms, after_ms)


def _widen(hit: np.ndarray, fs: float, before_ms: float, after_ms: float) -> np.ndarray:
    """Runs of True widened by margins in ms."""
    out = np.array(hit, bool)
    a, b = int(round(before_ms * 1e-3 * fs)), int(round(after_ms * 1e-3 * fs))
    for i, j in _runs(hit):
        out[max(0, i - a):j + b] = True
    return out


def _runs(mask: np.ndarray) -> List[Tuple[int, int]]:
    """(start, stop) of the runs of True."""
    m = np.concatenate([[False], np.asarray(mask, bool), [False]])
    d = np.flatnonzero(m[1:] != m[:-1])
    return [(int(a), int(b)) for a, b in zip(d[::2], d[1::2])]


def _merge(runs: Sequence[Tuple[int, int]], gap: int) -> List[Tuple[int, int, int]]:
    """Runs less than ``gap`` samples apart joined into ranges: ``[(start, stop, number of runs)]``."""
    out: List[Tuple[int, int, int]] = []
    for a, b in sorted(runs):
        if out and a - out[-1][1] <= gap:
            out[-1] = (out[-1][0], max(out[-1][1], b), out[-1][2] + 1)
        else:
            out.append((a, b, 1))
    return out


def _decay(x: np.ndarray, after: Sequence[Tuple[int, int]], level: float, T: int) -> List[Tuple[int, int]]:
    """Ranges from the end of a saturation until ``|x|`` stays below ``level`` (before the next saturation), if it is
    still above it one period after the end: ``after`` holds (end of the saturation, start of the next)."""
    out = []
    for b, c in after:
        q = b + T
        if c - b <= 2 * T or q >= len(x) or abs(x[q]) < level:
            continue
        above = np.flatnonzero(np.abs(x[q:min(c, len(x))]) >= level)
        out.append((b, q + int(above[-1]) + 1))
    return out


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
        Current from the reference – or from the model of the current – alone in A (NaN outside the range of the fit).
    channels : dict
        Per sensor the signal without its high-pass and offset in A (NaN while it was saturated).
    segments : pandas.DataFrame
        The free segments: sensor, range, offset, whether the offset was known (``anchored``), number of samples and
        the RMS deviation from the reference (``deviation_A``); from the fit that leaves its group out the deviation
        in shape (``deviation_without_A``) and the change of the offset (``offset_without_A``) – the
        independent check of the linear relation.
    gaps : pandas.DataFrame
        The ranges without a free sensor: duration, largest current, the adjustment of the reference at both ends
        (``adjustment_start_A``, ``adjustment_end_A``) and whether the gap was filled (``filled``, see ``max_gap_ms``).
    parameters : dict
        With a reference the transfer function per ampere: ``gains`` and the time constant ``T_s``. With the model of
        the current ``T_s`` of the DC components and per stage (``stages``) its range, the RMS phasors per order
        (``phasors``, phase referred to the first sample of ``t``) and the initial value of the DC component
        (``decay_A``).
    replicates : list of numpy.ndarray
        The currents of the jackknife fits, each without one group of free segments that overlap in time.
    sensors : dict
        Sensor models used (with the limits found from the plateaus).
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
    sensors: Dict[str, Any] = field(default_factory=dict)
    residual: float = float("nan")
    hints: List[str] = field(default_factory=list)

    def transfer(self, f: float, reference: Optional[str] = None) -> complex:
        """Reference per ampere of the fault current at the frequency ``f`` in Hz (e.g. V/A = Ω for a voltage) – with
        several references the value of one of them with the others at zero.

        Raises
        ------
        ValueError
            For a reconstruction with the model of the current (no reference).
        """
        p = self.parameters
        if "gains" not in p:
            raise ValueError(tr("saturation.no_reference"))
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


def _reference_basis(t, refs, fs, derivative):
    """Columns of i = Σ (g_0 + s·g_1)/(1 + s·T)·u_j plus the free response of the low-pass from the start."""
    def basis(T: float) -> np.ndarray:
        cols = []
        for u in refs.values():
            w = _low_pass(u, T, fs)
            cols += [w, (u - w) / T] if derivative else [w]
        cols.append(np.exp(-(t - t[0]) / T))
        return np.array(cols).T
    return basis


def _model_basis(t, spans, orders, f1, t0):
    """Columns of the model of the current: per stage the harmonics and a DC component that decays from its start."""
    def basis(T: float) -> np.ndarray:
        cols = []
        for a, b in spans:
            w = np.zeros(len(t)); w[a:b] = 1.0
            for m in orders:
                arg = 2 * np.pi * f1 * m * (t - t0)
                cols += [w * np.cos(arg), w * np.sin(arg)]
            cols.append(w * np.exp(-np.clip(t - t[a], 0.0, None) / T))
        return np.array(cols).T
    return basis


class _Fit:
    """Least squares of the free segments against the columns of a basis(T) for one set of segments."""

    def __init__(self, basis, segments, scale, bounds):
        self.basis, self.segments, self.scale, self.bounds = basis, segments, scale, bounds

    def solve(self, T: float):
        B = self.basis(T)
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
        n = B.shape[1]
        offsets = {j: float(p[n + i]) for i, j in enumerate(free)}
        at_bound = k in (0, len(grid) - 1) and min(abs(r.x - lo), abs(r.x - hi)) < 0.02 * (hi - lo)
        return dict(T=T, p=p[:n], offsets=offsets, reference=B @ p[:n], residual=res, at_bound=at_bound)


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


def _assemble(t, segments, offsets, ref, k0, k1, skip: Sequence[int] = (), max_gap_ms: Optional[float] = None):
    """Current from the free segments and, in the gaps, the reference adjusted linearly to their ends (not to a
    segment outside the fit); gaps longer than ``max_gap_ms`` stay NaN."""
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
        fill = ref[a:b] + np.interp(t[a:b], [t[max(a - 1, 0)], t[min(b, n - 1)]], [e0, e1])
        ms = 1e3 * float(t[b - 1] - t[a]) + 1e3 * float(t[1] - t[0])
        filled = max_gap_ms is None or ms <= max_gap_ms
        out[a:b] = fill if filled else np.nan
        gaps.append(dict(from_s=float(t[a]), to_s=float(t[b - 1]), duration_ms=ms,
                         peak_A=float(fill[np.argmax(np.abs(fill))]), adjustment_start_A=float(e0),
                         adjustment_end_A=float(e1), filled=filled))
    return out, count > 0, gaps


def reconstruct(t, recorded, sensors, reference, *, rest: Tuple[float, float], start: Optional[float] = None,
                stop: Optional[float] = None, zero: Optional[Tuple[float, float]] = None,
                exclude: Sequence[Tuple[float, float]] = (),
                lost: Optional[Mapping[str, Sequence[Tuple[float, float]]]] = None, tolerance: float = 0.05,
                before_ms: float = 0.2, after_ms: float = 0.2, min_ms: float = 0.6,
                time_constant_ms: Optional[Tuple[float, float]] = None,
                derivative: bool = True, scale_A: Optional[float] = None, smooth: int = 5,
                jackknife: bool = True, breaks: Sequence[float] = (), f1: float = 50.0,
                orders: Sequence[int] = (1,), max_gap_ms: Optional[float] = None) -> Reconstruction:
    """Reconstruct a current from saturated sensors and a reference that does not saturate – or, without a reference,
    from a model of the current.

    The free segments of all sensors – each with its own offset if the sensor keeps a state (``memory``) – are fitted
    together with

        i(t) = Σ_j (g_0j + s·g_1j)/(1 + s·T) · u_j(t)

    of the references u_j. With one voltage as reference this is i = (1 + s·T)⁻¹·(g_0 + s·g_1)·u, the inverse of an
    impedance with a resistive and an inductive part: the same parameters give the fundamental, the harmonics and a
    decaying DC component. The fit is robust (soft-L1 loss), the time constant is found by a bounded search. Free
    samples keep their measured value; in a gap the reference is shifted linearly so that it meets the free samples at
    both ends.

    Without a reference (``reference=None``) the flanks alone carry the information: the model of the current is, per
    stage between ``breaks``, the harmonics ``orders`` of ``f1`` and a DC component that decays from the start of the
    stage, i(t) = Σ_m √2·Re(I_m·e^{jmωt}) + A·e^{−(t − t_s)/T} – the current of a linear fault loop driven by the
    voltages of the network, with one time constant T = L/R for all stages.

    The offset of a segment is known – the segment is *anchored* – for a sensor without memory, before the first
    saturation (the sensor was at rest before the fault) and where it reaches the range ``zero`` without current. These
    segments fix the DC component. A sensor without memory (input range, Hall clamp) may drift: with ``zero`` its
    offset is taken out linearly between ``rest`` and ``zero``.

    Parameters
    ----------
    t : array_like
        Times in s, uniform, from the rest before the fault to the end of the range.
    recorded : array_like or mapping
        Recorded current in A, or ``{name: signal}`` for several sensors on the same conductor, all with the same sign.
    sensors : SensorModel, CoreSensor or mapping
        Sensor model (with its limits, else they are found from the plateaus), or one per channel.
    reference : array_like, mapping or None
        Reference signal, or ``{name: signal}`` for several that act together, e.g. the earth potential rise and the
        zero-sequence voltage (which drives further currents into the earthing system); None: the model of the current.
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
        Detection of the saturated samples, see [`saturated`][groundfault.saturation.saturated].
    min_ms : float, optional
        Shortest free segment in ms.
    time_constant_ms : (float, float), optional
        Bounds of the time constant T in ms (default: 0.02 to 20 ms with a reference, 0.5 to 500 ms for the model).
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
    breaks : sequence of float, optional
        Model of the current: times in s at which the fault changes (the limits of its stages).
    f1 : float, optional
        Model of the current: fundamental frequency in Hz (of the interval before the fault).
    orders : sequence of int, optional
        Model of the current: harmonic orders (default the fundamental; few free samples determine few orders).
    max_gap_ms : float, optional
        Longest gap in ms that is filled; longer gaps stay NaN, with a hint (default: every gap is filled).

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
    model = reference is None
    rec, refs = _as_dict(recorded, "i"), ({} if model else _as_dict(reference, "reference"))
    sens = dict(sensors) if isinstance(sensors, Mapping) else {k: sensors for k in rec}
    for name, x in [*rec.items(), *refs.items()]:
        if len(np.asarray(x)) != len(t):
            raise ValueError(tr("saturation.lengths", name=name, have=len(np.asarray(x)), need=len(t)))
    r0, r1 = np.searchsorted(t, [rest[0] - 0.25 / fs, rest[1] - 0.25 / fs])
    masks, free_signal, usable = {}, {}, {}
    for name, x in rec.items():
        y = np.asarray(x, float) - float(np.mean(np.asarray(x, float)[r0:r1]))
        s = sens[name]
        s = s.with_limits(y[r1:], fs, name) if isinstance(s, SensorModel) else s
        m = np.zeros(len(t), bool)
        m[r1:] = s.saturation(y[r1:], fs, tolerance, before_ms, after_ms)
        for a, b in (lost or {}).get(name, ()):
            m |= (t >= a) & (t <= b)
        z = np.zeros(len(t)); z[r1:] = s.invert(y[r1:], fs)
        if zero and not s.memory:                    # a drifting offset (Hall clamp): linear from rest to zero
            q = (t >= zero[0]) & (t < zero[1])
            t_r, t_z = 0.5 * (t[r0] + t[r1 - 1]), 0.5 * (zero[0] + zero[1])
            z[r1:] -= float(np.mean(z[q])) * (t[r1:] - t_r) / (t_z - t_r) if q.any() else 0.0
        masks[name], free_signal[name], usable[name] = m, z, s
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
            anchored, offset = b <= first[name] or not usable[name].memory, 0.0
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
    part = slice(k0, end)                                       # the basis starts with the fit
    tp = t[part]
    if model:
        edges = [tp[0]] + sorted(float(b) for b in breaks if tp[0] < b < t[k1 - 1]) + [np.inf]
        spans = [(int(np.searchsorted(tp, a - 0.25 / fs)), int(np.searchsorted(tp, b - 0.25 / fs)))
                 for a, b in zip(edges[:-1], edges[1:])]
        basis = _model_basis(tp, spans, [int(m) for m in orders], float(f1), float(t[0]))
        n_basis = len(spans) * (2 * len(orders) + 1)
    else:
        sm = {}
        for name, u in refs.items():
            u = np.asarray(u, float)
            u = u - float(np.mean(u[r0:r1]))
            if smooth and smooth > 2:
                from scipy.signal import savgol_filter
                u = savgol_filter(u, int(smooth) | 1, 2)
            sm[name] = u[part]
        basis = _reference_basis(tp, sm, fs, derivative)
        n_basis = (2 if derivative else 1) * len(refs) + 1
    parameters = n_basis + sum(not s["anchored"] for s in segments)
    samples, used = sum(len(s["index"]) for s in segments), sum(len(s["index"]) > 0 for s in segments)
    if samples < 2 * parameters or used < 2:
        raise ValueError(tr("saturation.too_few", n=samples, k=used, p=parameters))
    shift = lambda s: dict(s, index=s["index"] - k0)
    bounds = tuple(1e-3 * x for x in (time_constant_ms or ((0.5, 500.0) if model else (0.02, 20.0))))

    def run(segs, scale):
        f = _Fit(basis, [shift(s) for s in segs], scale, bounds)
        q = f.run()
        ref = np.full(len(t), np.nan); ref[part] = q["reference"]
        return q, ref, f.scale

    main, ref, scale = run(segments, scale_A)
    current, measured, gaps = _assemble(t, segments, main["offsets"], ref, k0, k1, max_gap_ms=max_gap_ms)
    current[r1:k0] = _mean_before(free_signal, masks, r1, k0, {n: s.memory for n, s in usable.items()})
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
        c_, _, _ = _assemble(t, segments, {kept[j]: v for j, v in q_["offsets"].items()}, ref_, k0, k1, skip=group,
                             max_gap_ms=max_gap_ms)
        bad = ~np.isfinite(c_)
        c_[bad] = current[bad]; c_[:k0] = current[:k0]
        replicates.append(c_)
    hints = []
    if not any(s["anchored"] and len(s["index"]) for s in segments):
        hints.append(tr("saturation.not_anchored"))
    for g in gaps:
        if g["duration_ms"] > 10.0 and g["filled"]:
            hints.append(tr("saturation.large_gap_model" if model else "saturation.large_gap", start=g["from_s"],
                            stop=g["to_s"], ms=g["duration_ms"]))
    open_ = [g["duration_ms"] for g in gaps if not g["filled"]]
    if open_:
        hints.append(tr("saturation.gap_not_filled", count=len(open_), ms=max_gap_ms, longest=max(open_)))
    if main["at_bound"]:
        hints.append(tr("saturation.decay_at_bound" if model else "saturation.corner_at_bound", ms=1e3 * main["T"]))
    channels = {}
    for name in rec:
        c = np.full(len(t), np.nan)
        for k, s in enumerate(segments):
            if s["sensor"] == name:
                c[s["all"]] = s["x_all"] - (s["offset"] if s["anchored"] else main["offsets"][k])
        channels[name] = c
    p = main["p"]
    info = dict(T_s=main["T"], start_s=float(t[k0]), stop_s=float(t[min(k1, len(t)) - 1]), scale_A=float(scale))
    if model:
        size = 2 * len(orders) + 1
        info.update(f1=float(f1), orders=tuple(int(m) for m in orders), stages=[
            dict(from_s=float(tp[a]), to_s=float(t[min(k0 + b, k1) - 1]),
                 phasors={int(m): complex(p[j * size + 2 * i], -p[j * size + 2 * i + 1]) / math.sqrt(2)
                          for i, m in enumerate(orders)}, decay_A=float(p[j * size + size - 1]))
            for j, (a, b) in enumerate(spans)])
    else:
        step = 2 if derivative else 1
        info["gains"] = {name: (float(p[step * j]), float(p[step * j + 1]) if derivative else 0.0)
                         for j, name in enumerate(refs)}
    res = main["residual"]
    return Reconstruction(
        t=t, current=current, measured=measured, from_reference=ref, channels=channels, segments=pd.DataFrame(rows),
        gaps=pd.DataFrame(gaps, columns=["from_s", "to_s", "duration_ms", "peak_A", "adjustment_start_A",
                                         "adjustment_end_A", "filled"]),
        parameters=info, replicates=replicates, sensors=usable, residual=float(np.sqrt(np.mean(res * res))),
        hints=hints)


def _mean_before(signals: Mapping[str, np.ndarray], masks: Mapping[str, np.ndarray], a: int, b: int,
                 memory: Mapping[str, bool]) -> np.ndarray:
    """Mean of the free sensors before the range of the fit (samples a … b): a sensor with memory only up to its first
    saturation (its offset is unknown afterwards), one without at all its free samples; NaN where none is free."""
    x = np.array([np.where(np.maximum.accumulate(masks[n][a:b]) if memory[n] else masks[n][a:b], np.nan, v[a:b])
                  for n, v in signals.items()])
    n = np.isfinite(x).sum(axis=0)
    return np.where(n > 0, np.nansum(x, axis=0) / np.maximum(n, 1), np.nan)


# ---------------------------------------------------------------- scan of every channel
def scan(t, signals: Mapping[str, Any], sensors: Optional[Mapping[str, Any]] = None, *,
         rest: Optional[Tuple[float, float]] = None, f1: float = 50.0, groups: Sequence[Sequence[str]] = (),
         cores: Optional[Sequence[str]] = None, tolerance: float = 0.01, min_ms: float = 0.3, offset: float = 0.02,
         jump: float = 0.5) -> pd.DataFrame:
    """Saturated ranges and artefacts of every channel of a recording.

    Kinds (column ``kind``):

    * ``plateau`` – the channel stays flat within ``tolerance`` of a limit for at least ``min_ms`` (limits of its
      sensor model, else from [`find_limits`][groundfault.saturation.find_limits] – one side is enough, as a DC
      component drives a sensor to one limit only); one row per limit for plateaus less than a period apart, the
      number in ``note``; ``value``: the limit (less the zero offset of ``rest``).
    * ``offset`` – after a saturation (plateaus less than two periods apart) the state that an integrator lost,
      decaying with the time constants of the sensor: it looks like a DC component of the current, which never flowed.
      In a group of channels that measure the same current (``groups``): the mean over one period differs from the
      median of the group (of the channels free at the time) by more than ``offset`` times the amplitude, from the end
      of the saturation until it stays below; ``value``: the largest deviation (with two channels half their
      difference). Without a group: the mean itself stays above ``offset`` times the limit, only for sensors with
      memory or without a model – without a model the note says that a DC component of the current looks the same;
      ``value``: the mean one period after the saturation.
    * ``dc`` – the mean over one period of a channel differs from the median of its group by more than ``offset``
      times its amplitude, for at least one period, and no saturation of a channel of the group explains it. With two
      channels in a group both are listed.
    * ``core`` – the signs of a saturating core: the secondary current collapses for a part of a half period, at
      least twice ([`fit_core`][groundfault.saturation.fit_core]); with a
      [`CoreSensor`][groundfault.saturation.CoreSensor] the samples at its knee. ``value``: the flux in A·s.
    * ``jump`` – a step of more than ``jump`` times the amplitude within one sample while no other channel changes
      within ±1 ms (by more than a tenth of its amplitude from one period to the next), e.g. a poor contact of a probe.
      A change of the fault itself shows in several channels at once and is no artefact.

    The amplitude of a channel is the 99 % quantile of its magnitude.

    Parameters
    ----------
    t : array_like
        Times in s, uniform.
    signals : mapping
        ``{channel: array}``.
    sensors : mapping, optional
        ``{channel: SensorModel or CoreSensor}`` – e.g. from the corrections file.
    rest : (float, float), optional
        Range without current before the fault: its mean is the zero offset of every channel (needed for a sensor
        model with an AC coupling and for a core).
    f1 : float, optional
        Fundamental frequency in Hz.
    groups : sequence of sequences, optional
        Channels that measure the same current, e.g. two clamps on the same conductor.
    cores : sequence of str, optional
        Channels without a sensor model that may hold a core (default: all; give the current channels, so that the
        drop-out of a probe counts as a jump).
    tolerance, min_ms, offset, jump : float, optional
        Thresholds of the kinds above.

    Returns
    -------
    pandas.DataFrame
        Columns [`SCAN_COLUMNS`][groundfault.saturation.SCAN_COLUMNS], sorted by time.
    """
    t = np.asarray(t, float)
    fs = (len(t) - 1) / float(t[-1] - t[0])
    n, T = len(t), max(2, int(round(fs / f1)))
    sensors = dict(sensors or {})
    data, amp, change, mean = {}, {}, {}, {}
    for name, x in signals.items():
        y = np.asarray(x, float)
        if rest is not None:
            y = y - float(np.mean(y[(t >= rest[0]) & (t < rest[1])]))
        data[name], amp[name] = y, float(np.quantile(np.abs(y), 0.99)) or 1.0
        d = np.zeros(n); d[T:] = np.abs(y[T:] - y[:-T])
        change[name] = _widen(d > 0.1 * amp[name], fs, 1.0, 1.0)
        c = np.cumsum(np.concatenate([[0.0], y]))
        mean[name] = (c[1:] - c[np.maximum(np.arange(1, n + 1) - T, 0)]) / np.minimum(np.arange(1, n + 1), T)
    rows: List[Dict[str, Any]] = []

    def add(name, kind, a, b, value, note=""):
        rows.append(dict(channel=name, kind=kind, from_s=float(t[a]), to_s=float(t[b - 1]),
                         duration_ms=1e3 * (b - a) / fs, value=float(value), note=note))
    n_min, k_step = max(2, int(round(min_ms * 1e-3 * fs))), max(1, int(round(3e-4 * fs)))
    grouped = {g for group in groups if sum(o in data for o in group) > 1 for g in group}
    free, after = {}, {}
    for name, y in data.items():
        s, busy = sensors.get(name), np.zeros(n, bool)
        lam = s.flux(y, fs) if isinstance(s, CoreSensor) else np.cumsum(y) / fs
        if isinstance(s, CoreSensor):
            fall = dead = _runs(s.saturation(y, fs, 0.05, 0.0, 0.0))
        elif s is None and (cores is None or name in cores):
            fall = [(a, b) for a, b, _ in _dead(y, fs, f1, 1.0, 0.05, every=True)]
            dead = [(a, b) for a, b in fall if b < n and b - a <= T // 2]
            dead = dead if len(dead) > 1 else []
        else:
            fall = dead = []
        for a, b, _ in _merge(dead, T):
            flux = float(lam[a + int(np.argmax(np.abs(lam[a:b])))])
            add(name, "core", a, b, flux, tr("saturation.note_core", flux=flux))
        for a, b in fall:                                 # the collapse of a core is no jump
            busy[max(0, a - k_step):b + 1] = True
        inner = s.at_limiter(y, fs) if isinstance(s, SensorModel) else y
        lim = s.limits if isinstance(s, SensorModel) and s.limits else \
            None if isinstance(s, CoreSensor) else find_limits(inner, fs, min_ms, both=False)
        top = max(abs(x) for x in lim if np.isfinite(x)) if lim else 0.0
        runs = [(a, b) for a, b in _runs(saturated(inner, fs, lim, tolerance, 0.0, 0.0)) if b - a >= n_min
                and np.median(np.abs(np.diff(inner[a:b]))) <= 1e-3 * top] if lim else []
        for side in (1, 0):                               # one row per range and limit
            for a, b, count in _merge([r for r in runs if (inner[r[0]] > 0) == bool(side)], T):
                add(name, "plateau", a, b, lim[side], tr("saturation.note_plateau", count=count) if count > 1 else "")
        bad = np.zeros(n, bool)                           # the mean over one period sees the saturated samples
        for a, b in runs + dead:
            busy[a:b + 1] = True
            bad[a:min(n, b + T)] = True
        ranges = _merge(runs, 2 * T)                      # plateaus less than two periods apart
        free[name], after[name] = ~bad, [(b, c) for (_, b, _), (c, _, _) in zip(ranges, ranges[1:] + [(n, n, 0)])]
        if name not in grouped and (s is None or s.memory):   # without redundant channels: the mean itself
            for a, b in _decay(mean[name], after[name], offset * top, T):
                add(name, "offset", a, b, mean[name][a + T],
                    tr("saturation.note_offset", share=100 * offset) if s is not None
                    else tr("saturation.note_offset_unknown"))
        steps = np.zeros(n, bool)
        steps[1:] = np.abs(np.diff(y)) > jump * amp[name]
        others = np.zeros(n, bool)
        for o, c in change.items():
            others |= c if o != name else False
        cand = np.flatnonzero(steps & ~busy & ~others)
        for group in np.split(cand, np.flatnonzero(np.diff(cand) > T) + 1) if len(cand) else []:
            size = float(np.max(np.abs(y[group] - y[group - 1])))
            add(name, "jump", int(group[0]), int(group[-1]) + 1, size,
                tr("saturation.note_jump", pct=100 * size / amp[name]))
    for group in groups:                                  # redundant channels: median of those free at the time
        names = [g for g in group if g in mean]
        if len(names) < 2:
            continue
        ok = np.array([free[g] for g in names])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)           # no channel free: NaN
            median = np.nanmedian(np.where(ok, np.array([mean[g] for g in names]), np.nan), axis=0)
        dev = {g: np.where(ok[k] & (ok.sum(axis=0) > 1), mean[g] - median, 0.0) for k, g in enumerate(names)}
        explained = np.zeros(n, bool)                     # a deviation after the saturation of one channel
        for g in names:
            others = ", ".join(o for o in names if o != g)
            for a, b in _decay(dev[g], after[g], offset * amp[g], T):
                peak = a + int(np.argmax(np.abs(dev[g][a:b])))
                add(g, "offset", a, b, dev[g][peak], tr("saturation.note_group_offset", others=others))
                explained[a:b] = True
        for g in names:
            hit = (np.abs(dev[g]) > offset * amp[g]) & ~explained
            hit[:T] = False
            for a, b in _runs(hit):
                if b - a >= T:
                    add(g, "dc", a, b, dev[g][a + int(np.argmax(np.abs(dev[g][a:b])))],
                        tr("saturation.note_dc", others=", ".join(o for o in names if o != g)))
    out = pd.DataFrame(rows, columns=list(SCAN_COLUMNS))
    return out.sort_values(["from_s", "channel"], kind="stable").reset_index(drop=True)


# ---------------------------------------------------------------- the best evidence first
def evidence(t, methods: Mapping[str, Any], stages: Sequence[Any], *, f1: float = 50.0,
             decay_ms: Union[Sequence[float], Mapping[str, Sequence[float]]] = (),
             degree: Optional[int] = None) -> pd.DataFrame:
    """The same current from several methods side by side, stage by stage, and the best evidence available.

    Recommended order, best first: a second sensor of the same current with a larger range or another principle (two
    sensors with the same range saturate together and add little); Kirchhoff's current law from other measured
    currents, e.g. the transformer currents at the substation (a lower limit where generation and motors feed in
    too); a reconstruction from a reference over a linear path (the earth potential rise, the voltage of the faulted
    phase at the busbar); the sensor model alone; the model of the current fitted to the free segments
    (``reconstruct(…, reference=None)``). Interpolation only across gaps much shorter than a period.

    Parameters
    ----------
    t : array_like
        Times in s, uniform.
    methods : mapping
        ``{name: array or Reconstruction}`` in the order of the evidence, best first.
    stages : sequence of Stage
        Stages of the fault ([`groundfault.stages.Stage`][groundfault.stages.Stage]).
    f1, decay_ms, degree
        As in [`evaluate_stages`][groundfault.stages.evaluate_stages].

    Returns
    -------
    pandas.DataFrame
        One row per stage, order and method: ``basis`` (``measured``, ``reference`` or ``model`` – the assumption of the
        method), ``magnitude``, ``angle_deg``, ``error``, ``reconstructed_pct`` (share of the samples of the stage that
        were not measured), ``deviation_pct`` (distance of the phasor from that of the best method in per cent of it)
        and ``best`` (the first method with a value that rests on measured samples).
    """
    from .stages import evaluate_stages
    r = evaluate_stages(t, methods, stages, f1=f1, decay_ms=decay_ms, degree=degree)
    basis = {k: ("model" if "stages" in getattr(v, "parameters", {}) else "reference") if hasattr(v, "measured")
             else "measured" for k, v in methods.items()}
    rows = []
    for (stage, order), g in r.phasors.groupby(["stage", "order"], sort=False):
        g = g.set_index("signal").reindex([k for k in methods if k in set(g["signal"])])
        ok = [k for k in g.index if np.isfinite(abs(g.at[k, "value"])) and g.at[k, "reconstructed_pct"] < 100]
        best = ok[0] if ok else None
        ref = g.at[best, "value"] if best else complex("nan")
        for k, q in g.iterrows():
            rows.append(dict(stage=stage, order=int(order), method=k, basis=basis[k], magnitude=q["magnitude"],
                             angle_deg=q["angle_deg"], error=q["error"], reconstructed_pct=q["reconstructed_pct"],
                             deviation_pct=float(100 * abs(q["value"] - ref) / abs(ref)) if best else float("nan"),
                             best=k == best))
    return pd.DataFrame(rows, columns=list(_EVIDENCE_COLUMNS))
