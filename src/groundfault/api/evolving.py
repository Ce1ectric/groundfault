# -*- coding: utf-8 -*-
"""Workflow "evolving fault and saturated sensors": a staged earth fault that turned into a double earth fault.

The steps follow the methods page on evolving faults: open the recording, find the stages of the fault from the steps
of the line-to-earth voltages ([`scan_stages`][groundfault.stages.scan_stages]), scan every channel for saturation
([`scan`][groundfault.saturation.scan]), evaluate the single-phase stage as a measurement
([`Settings.for_stage`][groundfault.evaluation.Settings.for_stage]), describe the sensors of the fault current,
reconstruct the current with every method that applies and compare them
([`evidence`][groundfault.saturation.evidence]), evaluate every stage
([`evaluate_stages`][groundfault.stages.evaluate_stages]) with the earth potential rise per ampere as a check of
linearity, and export. What was reconstructed stays marked: the tables per stage give the share of reconstructed
samples.

Examples
--------
>>> import tempfile
>>> from groundfault.api import EvolvingFault, EvolvingFaultSettings, Workspace
>>> ws = Workspace.demo(tempfile.mkdtemp())
>>> run = EvolvingFault(ws, EvolvingFaultSettings.demo_values(ws.layout))
>>> [s.ok for s in run.run(("open", "stages"))]
[True, True]
>>> [(x.name, run.kinds[x.name]) for x in run.fault_stages]
[('A', 'single_phase'), ('B', 'two_phase_earth'), ('C', 'three_phase'), ('D', 'three_phase')]
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from .. import i18n
from ..i18n import tr
from .core import Step, WorkflowSettings, capture
from .measurement import Measurement, MeasurementSettings
from .workspace import DEMO_CAMPAIGN, Workspace

__all__ = ["EvolvingFaultSettings", "EvolvingFault", "EVOLVING_FAULT_STEPS"]

EVOLVING_FAULT_STEPS = ("open", "stages", "saturation", "single_phase", "sensors", "reconstruct", "evaluate",
                        "export")
"""Steps of [`EvolvingFault`][groundfault.api.EvolvingFault] in their order."""

#: station of the demo recording in the demo campaign
DEMO_STATION = "Station_Mill_Lane"
#: kinds of a stage in which the current at the fault location dominates (the stages of the common ratio)
_DOMINANT = ("two_phase", "two_phase_earth", "three_phase")

i18n.register({
    "api.evolving.title_stages": {"en": "Stages of the fault", "de": "Abschnitte des Fehlers"},
    "api.evolving.title_saturation": {"en": "Saturation and artefacts of every channel",
                                      "de": "Sättigung und Artefakte aller Kanäle"},
    "api.evolving.title_single_phase": {"en": "Single-phase stage as a measurement",
                                        "de": "Einpoliger Abschnitt als Messung"},
    "api.evolving.title_sensors": {"en": "Sensors of the fault current", "de": "Sensoren des Fehlerstroms"},
    "api.evolving.title_reconstruct": {"en": "Fault current reconstructed, methods compared",
                                       "de": "Fehlerstrom rekonstruiert, Methoden verglichen"},
    "api.evolving.title_evaluate": {"en": "Phasors per stage and earth potential rise per ampere",
                                    "de": "Zeiger je Abschnitt und Erdungsspannung je Ampere"},
    "api.evolving.title_export": {"en": "Export", "de": "Export"},
    "api.evolving.not_open": {"en": "The recording is not open (step “open”).",
                              "de": "Die Aufzeichnung ist nicht geöffnet (Schritt „open“)."},
    "api.evolving.no_stages_yet": {"en": "The stages are missing (step “stages”).",
                                   "de": "Die Abschnitte fehlen (Schritt „stages“)."},
    "api.evolving.unknown_channel": {"en": "No channel {names} – channels with a role: {known}",
                                     "de": "Kein Kanal {names} – Kanäle mit Rolle: {known}"},
    "api.evolving.three_voltages": {
        "en": "The scan of the stages needs the three line-to-earth voltages (roles u_l1e, u_l2e, u_l3e, or "
              "“voltages”); found: {found}. Give the stages yourself (“stages”).",
        "de": "Die Suche der Abschnitte braucht die drei Leiter-Erde-Spannungen (Rollen u_l1e, u_l2e, u_l3e oder "
              "„voltages“); gefunden: {found}. Abschnitte selbst angeben („stages“)."},
    "api.evolving.no_stages": {"en": "No stage of a fault found.", "de": "Kein Abschnitt eines Fehlers gefunden."},
    "api.evolving.stages": {"en": "{n} stages of the fault: {items}.", "de": "{n} Abschnitte des Fehlers: {items}."},
    "api.evolving.ranges": {
        "en": "Without current: before the fault {rest}, after the clearance {zero}; free response of the sensors "
              "{free}.",
        "de": "Ohne Strom: vor dem Fehler {rest}, nach der Abschaltung {zero}; Ausschwingen der Sensoren {free}."},
    "api.evolving.none": {"en": "none", "de": "keiner"},
    "api.evolving.figure_stages": {"en": "Voltages with the stages of the fault",
                                   "de": "Spannungen mit den Abschnitten des Fehlers"},
    "api.evolving.no_saturation": {"en": "No channel saturated, no artefact found.",
                                   "de": "Kein Kanal gesättigt, kein Artefakt gefunden."},
    "api.evolving.saturated_channel": {"en": "{channel}: {kinds} from {start:.4f} s to {stop:.4f} s.",
                                       "de": "{channel}: {kinds} von {start:.4f} s bis {stop:.4f} s."},
    "api.evolving.no_single_phase": {"en": "No single-phase stage.", "de": "Kein einpoliger Abschnitt."},
    "api.evolving.stage_settings": {
        "en": "Stage {stage} ({start:.3f} s to {end:.3f} s): window {win:.3f} s, hop {hop:.3f} s, DC component "
              "fitted, f1 from the interval before the fault (Settings.for_stage).",
        "de": "Abschnitt {stage} ({start:.3f} s bis {end:.3f} s): Fenster {win:.3f} s, Schrittweite {hop:.3f} s, "
              "Gleichanteil angepasst, f1 aus dem Intervall vor dem Fehler (Settings.for_stage)."},
    "api.evolving.nothing_saturated": {
        "en": "No sensor of the fault current saturated – the stages use the recorded current.",
        "de": "Kein Sensor des Fehlerstroms gesättigt – die Abschnitte nutzen den aufgezeichneten Strom."},
    "api.evolving.no_currents": {"en": "No channel of the fault current (role i_res, or “currents”).",
                                 "de": "Kein Kanal des Fehlerstroms (Rolle i_res oder „currents“)."},
    "api.evolving.no_model": {"en": "{channel}: no sensor model – {error}",
                              "de": "{channel}: kein Sensormodell – {error}"},
    "api.evolving.no_free_response": {
        "en": "give type, range and poles in the corrections file (“sensors”), or record the free response after "
              "the clearance",
        "de": "Typ, Bereich und Pole in der Korrekturdatei angeben („sensors“) oder das Ausschwingen nach der "
              "Abschaltung aufzeichnen"},
    "api.evolving.no_coupling": {"en": "{channel}: the model has no real pole for the AC coupling.",
                                 "de": "{channel}: Das Modell hat keinen reellen Pol für die AC-Kopplung."},
    "api.evolving.sensors": {"en": "Sensor models", "de": "Sensormodelle"},
    "api.evolving.no_sensor": {"en": "No sensor with a model – nothing to reconstruct.",
                               "de": "Kein Sensor mit Modell – nichts zu rekonstruieren."},
    "api.evolving.no_rest": {
        "en": "No range without current before the fault: the recording starts in the fault. Set “rest”.",
        "de": "Kein Bereich ohne Strom vor dem Fehler: Die Aufzeichnung beginnt im Fehler. „rest“ setzen."},
    "api.evolving.no_reference": {
        "en": "No reference (earth potential rise): the current comes from the model of the current alone.",
        "de": "Keine Bezugsgröße (Erdungsspannung): Der Strom stammt allein aus dem Strommodell."},
    "api.evolving.method": {
        "en": "{method}: {gaps} gaps filled, the longest {longest:.1f} ms, largest peak {peak:.0f} A, residual "
              "{residual:.2f} A, time constant {T:.2f} ms.",
        "de": "{method}: {gaps} Lücken gefüllt, die längste {longest:.1f} ms, größter Scheitelwert {peak:.0f} A, "
              "Restabweichung {residual:.2f} A, Zeitkonstante {T:.2f} ms."},
    "api.evolving.segments": {"en": "Free segments ({method})", "de": "Freie Segmente ({method})"},
    "api.evolving.gaps": {"en": "Gaps ({method})", "de": "Lücken ({method})"},
    "api.evolving.evidence": {"en": "The methods per stage and order (best evidence first)",
                              "de": "Die Methoden je Abschnitt und Ordnung (beste Grundlage zuerst)"},
    "api.evolving.figure_current": {"en": "Recorded sensors and the reconstructed current",
                                    "de": "Aufgezeichnete Sensoren und rekonstruierter Strom"},
    "api.evolving.unknown_method": {"en": "No method {method!r} – available: {known}",
                                    "de": "Keine Methode {method!r} – vorhanden: {known}"},
    "api.evolving.phasors": {"en": "Fundamental per stage (RMS values)",
                             "de": "Grundschwingung je Abschnitt (Effektivwerte)"},
    "api.evolving.summary": {"en": "Stages: RMS values, peaks, DC component, share reconstructed",
                             "de": "Abschnitte: Effektivwerte, Scheitelwerte, Gleichanteil, rekonstruierter Anteil"},
    "api.evolving.ratios": {"en": "Voltage per ampere of the fault current per stage and method",
                            "de": "Spannung je Ampere des Fehlerstroms je Abschnitt und Methode"},
    "api.evolving.common": {
        "en": "{signal}/I_F ({method}): common value {z:.4f} Ω at {angle:.1f}° from the stages {stages}; largest "
              "deviation of these {dev:.1f} %.",
        "de": "{signal}/I_F ({method}): gemeinsamer Wert {z:.4f} Ω bei {angle:.1f}° aus den Abschnitten {stages}; "
              "größte Abweichung dieser {dev:.1f} %."},
    "api.evolving.single_deviation": {
        "en": "Stage {stage} (single-phase) deviates by {dev:.0f} % at {angle:.1f}°: in a compensated network the "
              "capacitive currents of the network behind the station flow through its earthing system as well – they "
              "belong to the earth potential rise, not to the current at the fault location.",
        "de": "Abschnitt {stage} (einpolig) weicht um {dev:.0f} % bei {angle:.1f}° ab: Im kompensierten Netz fließen "
              "die kapazitiven Ströme des Netzes hinter der Station ebenfalls über ihre Erdungsanlage – sie gehören "
              "zur Erdungsspannung, nicht zum Strom an der Fehlerstelle."},
    "api.evolving.circular": {
        "en": "{signal}/I_F ({method}) is no independent check in the stages {stages}: their gaps were filled from "
              "{signal} itself. Compare with the model of the current or a second reference.",
        "de": "{signal}/I_F ({method}) ist in den Abschnitten {stages} keine unabhängige Prüfung: Ihre Lücken wurden "
              "aus {signal} selbst gefüllt. Mit dem Strommodell oder einer zweiten Bezugsgröße vergleichen."},
    "api.evolving.figure_ratio": {"en": "Voltage over the fault current of the stages",
                                  "de": "Spannung über dem Fehlerstrom der Abschnitte"},
    "api.evolving.no_result": {"en": "The stages are not evaluated (step “evaluate”).",
                               "de": "Die Abschnitte sind nicht ausgewertet (Schritt „evaluate“)."},
    "api.evolving.files": {"en": "{n} files in {path}", "de": "{n} Dateien in {path}"},
})


@dataclass
class EvolvingFaultSettings(WorkflowSettings):
    """What the evaluation of an evolving fault needs. Thresholds and options have the defaults of the library;
    margins and limits stay the user's.

    Attributes
    ----------
    campaign, file, measurement
        Campaign, recording (relative to the campaign folder) and its name in the exports (default: the stem).
    demo : bool
        Write the demo recording if it is missing.
    apply_corrections, role_overrides, main_channel, fs_override
        As in [`MeasurementSettings`][groundfault.api.MeasurementSettings].
    f_nominal : float
        Rated network frequency in Hz.
    u_n : float, optional
        Rated line-to-line voltage in V (default: the positive-sequence voltage of the first ten periods).
    voltages, step_signals : sequence of str, optional
        The three line-to-earth voltages L1, L2, L3 and further signals whose steps divide stages (short names;
        default: the main channels of the roles ``u_l1e`` … ``u_l3e`` and ``u_e``).
    threshold, min_ms, low, dead, displacement, settle_ms
        The scan of the stages ([`scan_stages`][groundfault.stages.scan_stages]).
    stages : list of dict, optional
        Own stages ``dict(name=…, start=…, end=…, description=…, kind=…)`` instead of the scan (``kind`` one of
        [`STAGE_KINDS`][groundfault.stages.STAGE_KINDS]).
    rest, zero : (float, float), optional
        Ranges without current in s before the fault and after the clearance (default: up to 2 s ending 5 ms before
        the fault; 3 to 13 ms after the clearance).
    z_fault, stage_settings, limits, u_tp, f_factor
        The single-phase stage as a measurement: additional impedance in Ω, changes of
        [`Settings.for_stage`][groundfault.evaluation.Settings.for_stage], and the user's limits.
    currents : sequence of str, optional
        Sensors of the fault current (default: the channels of the role ``i_res``).
    sensors : dict
        ``{channel: SensorModel, CoreSensor or dict(kind=…, peak=…, poles=…)}`` – before the corrections file and the
        free response after the clearance ([`fit_sensor`][groundfault.saturation.fit_sensor]).
    coupling : sequence of str
        Channels with an AC coupling behind the limiter: the real pole of the fitted high-pass belongs to it.
    reference : sequence of str, optional
        References of the reconstruction (default: the earth potential rise); empty: the model of the current alone.
    derivative : bool
        Fit the terms g_1 of the references (False for a voltage across a series impedance).
    second_reference : str, optional
        A reference over another path, e.g. the voltage of the faulted phase at the busbar (without g_1).
    wide_range : sequence of str
        Sensors of the same current with a larger range – measured, the best evidence.
    kirchhoff : dict
        ``{channel: factor}`` – the fault current as the sum of other measured currents.
    start, exclude, lost, max_gap_ms, jackknife, orders
        As in [`reconstruct`][groundfault.saturation.reconstruct] (default ``start``: the stage after the
        single-phase stage); ``orders`` of the model of the current.
    current : str, optional
        Method of the main result (default: the first – the best evidence).
    decay_ms : str, sequence of float or dict
        Time constants of decaying DC components in ms ([`evaluate_stages`][groundfault.stages.evaluate_stages]):
        ``"model"`` – that of the model of the current, fitted to the free segments, in its stages; ``()`` – none.
    export_formats : tuple of str
        Formats of the figures.
    """

    campaign: str = DEMO_CAMPAIGN
    file: str = ""
    measurement: Optional[str] = None
    demo: bool = False
    apply_corrections: bool = True
    role_overrides: Dict[str, Optional[str]] = field(default_factory=dict)
    main_channel: Dict[str, str] = field(default_factory=dict)
    fs_override: Optional[float] = None
    f_nominal: float = 50.0
    u_n: Optional[float] = None
    voltages: Optional[Sequence[str]] = None
    step_signals: Optional[Sequence[str]] = None
    threshold: float = 0.05
    min_ms: float = 5.0
    low: float = 0.3
    dead: float = 0.05
    displacement: float = 0.1
    settle_ms: float = 1.0
    stages: Optional[List[Dict[str, Any]]] = None
    rest: Optional[Tuple[float, float]] = None
    zero: Optional[Tuple[float, float]] = None
    z_fault: Optional[float] = 0.0
    stage_settings: Dict[str, Any] = field(default_factory=dict)
    limits: Sequence[float] = ()
    u_tp: Optional[float] = None
    f_factor: Optional[float] = None
    currents: Optional[Sequence[str]] = None
    sensors: Dict[str, Any] = field(default_factory=dict)
    coupling: Sequence[str] = ()
    reference: Optional[Sequence[str]] = None
    derivative: bool = True
    second_reference: Optional[str] = None
    wide_range: Sequence[str] = ()
    kirchhoff: Dict[str, float] = field(default_factory=dict)
    start: Optional[float] = None
    exclude: Sequence[Tuple[float, float]] = ()
    lost: Dict[str, Sequence[Tuple[float, float]]] = field(default_factory=dict)
    max_gap_ms: Optional[float] = None
    jackknife: bool = True
    orders: Sequence[int] = (1,)
    current: Optional[str] = None
    decay_ms: Union[str, Sequence[float], Dict[str, Sequence[float]]] = "model"
    export_formats: Tuple[str, ...] = ("pdf", "svg", "png")

    @classmethod
    def demo_values(cls, layout: Any = "en", **changes: Any) -> "EvolvingFaultSettings":
        """The demo in the folder layout ``layout``: a station of the demo campaign at which the earth fault turned
        into a double earth fault, recorded by two current sensors that saturate
        ([`make_evolving_fault_recording`][groundfault.demo.make_evolving_fault_recording]). The second sensor has an
        AC coupling behind its limiter – known from the recorder, as such a fact would be."""
        from ..layout import get_layout
        lay = get_layout(layout)
        values = dict(file="/".join((lay.raw, DEMO_STATION, DEMO_STATION + "_10_000kHz.cfg")), demo=True,
                      u_n=20e3, coupling=("IF2",))
        values.update(changes)
        return cls(**values)


def _plain(o: Any) -> Any:
    """JSON form of numbers, complex numbers (as [real, imaginary]), arrays and nested containers."""
    if isinstance(o, dict):
        return {str(k): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [_plain(v) for v in o]
    if isinstance(o, (complex, np.complexfloating)):
        return [float(np.real(o)), float(np.imag(o))]
    if isinstance(o, (np.floating, float)):
        return float(o) if math.isfinite(float(o)) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


class EvolvingFault:
    """The evaluation of an evolving fault with saturated sensors, step by step.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    settings : EvolvingFaultSettings
        What the evaluation needs.

    Attributes
    ----------
    rec, roles, corrections, t, signals
        The recording, its channel roles and corrections, the time vector and ``{short name: samples}``.
    known : dict
        ``{short name: sensor model}`` of the channels whose sensors the recording describes.
    stage_table, fault_stages, kinds, single
        The ranges of the recording, the [`Stage`][groundfault.stages.Stage] of every range of the fault, their
        kinds and the single-phase stage (None without one).
    rest, zero, free
        Ranges without current before the fault and after the clearance, and the free response of the sensors.
    fit_start : float
        Start of the first stage after the single-phase one, in s (None without one).
    scan : pandas.DataFrame
        Saturated ranges and artefacts of every channel.
    measurement : Measurement
        The single-phase stage as a measurement.
    sensors, sensor_table
        The models of the sensors of the fault current.
    methods : dict
        ``{method: array or Reconstruction}`` – the fault current of every method, best evidence first.
    evidence_table, result, ratios, figure_ratios
        The methods per stage and order, the [`StageResult`][groundfault.stages.StageResult], the ratios and those
        of the figure ``{voltage: ratios}``.
    """

    def __init__(self, workspace: Workspace, settings: EvolvingFaultSettings) -> None:
        from .. import legacy
        if isinstance(settings.decay_ms, str):
            legacy.check_option("decay_ms", settings.decay_ms, ("model",))
        self.workspace = workspace
        self.settings = settings
        self.measurement: Optional[Measurement] = None
        self.rec = self.roles = self.corrections = self.t = None
        self.signals: Dict[str, np.ndarray] = {}
        self.known: Dict[str, Any] = {}
        self.stage_table = pd.DataFrame()
        self.fault_stages: List[Any] = []
        self.kinds: Dict[str, str] = {}
        self.single = self.rest = self.zero = self.free = self.fit_start = None
        self.scan = pd.DataFrame()
        self.sensors: Dict[str, Any] = {}
        self.sensor_table = pd.DataFrame()
        self.methods: Dict[str, Any] = {}
        self.evidence_table = self.ratios = pd.DataFrame()
        self.figure_ratios: Dict[str, pd.DataFrame] = {}
        self.result = None

    # ------------------------------------------------------------------ paths and helpers
    @property
    def campaign_folder(self) -> Path:
        """Folder of the campaign."""
        return self.workspace.campaign_folder(self.settings.campaign)

    @property
    def cfg(self) -> Path:
        """The recording."""
        return self.campaign_folder / self.settings.file

    @property
    def name(self) -> str:
        """Name of the measurement in the exports."""
        return self.settings.measurement or Path(self.settings.file).stem

    @property
    def window(self) -> np.ndarray:
        """Samples of the reconstruction and of the stages: from the rest before the fault to 20 ms after the
        clearance."""
        lo = self.rest[0] if self.rest else float(self.t[0])
        hi = self.zero[1] + 0.007 if self.zero else float(self.t[-1]) + 1.0
        return (self.t >= lo - 1e-9) & (self.t < hi)

    def _measurement_settings(self, **changes: Any) -> MeasurementSettings:
        s = self.settings
        return MeasurementSettings(campaign=s.campaign, file=s.file, measurement=self.name, z_fault=s.z_fault,
                                   apply_corrections=s.apply_corrections, role_overrides=dict(s.role_overrides),
                                   main_channel=dict(s.main_channel), fs_override=s.fs_override,
                                   limits=tuple(s.limits), u_tp=s.u_tp, f_factor=s.f_factor,
                                   export_formats=tuple(s.export_formats), **changes)

    def _needs(self, step: Step, stages: bool = False) -> bool:
        """False (and the step marked as skipped) if an earlier step is missing."""
        if self.rec is None:
            step.skip(tr("api.evolving.not_open"))
            return False
        if stages and not self.fault_stages:
            step.skip(tr("api.evolving.no_stages_yet"))
            return False
        return True

    def _channels(self, names: Optional[Sequence[str]], roles: Sequence[str]) -> List[str]:
        """The channels ``names`` (checked), else the main channel of every role in ``roles``."""
        if names is not None:
            missing = [n for n in names if n not in self.signals]
            if missing:
                raise ValueError(tr("api.evolving.unknown_channel", names=", ".join(missing),
                                    known=", ".join(self.signals)))
            return list(names)
        mains = [self.roles.main(r) for r in roles]
        return [k.short for k in mains if k is not None and k.short in self.signals]

    def _currents(self) -> List[str]:
        s = self.settings
        return self._channels(s.currents, ()) if s.currents is not None else \
            [k.short for k in self.roles.with_role("i_res") if k.short in self.signals]

    def _earthing(self) -> List[str]:
        """Channels of the earth potential rise and the touch voltages."""
        return [k.short for k in self.roles.channels if k.role in ("u_e", "u_t") and k.short in self.signals]

    def _range(self, lo: float, hi: float) -> np.ndarray:
        return (self.t >= lo) & (self.t <= hi)

    # ------------------------------------------------------------------ 1 open
    def open(self) -> Step:
        """Open the recording with the corrections of its campaign (the demo recording is written if missing) –
        the step of [`Measurement`][groundfault.api.Measurement] – and read its samples."""
        from .. import demo
        s, ws = self.settings, self.workspace
        if s.demo and not self.cfg.exists():
            if not self.campaign_folder.exists():
                demo.make_campaign(str(ws.folder), s.campaign, layout=ws.layout.language)
            self.cfg.parent.mkdir(parents=True, exist_ok=True)
            demo.make_evolving_fault_recording(str(self.cfg))
        m = self.measurement = Measurement(ws, self._measurement_settings())
        step = m.open()
        self.rec, self.roles, self.corrections = m.rec, m.roles, m.corrections
        if self.rec is None:
            return step
        x = self.rec.read(0, self.rec.n)
        self.t = np.arange(self.rec.n) / self.rec.fs
        names = self.rec.channel_names
        self.signals = {k.short: x[:, k.index] for k in self.roles.channels if k.role}
        models = getattr(self.rec, "sensors", None) or {}
        self.known = {k.short: models[names[k.index]] for k in self.roles.channels
                      if k.role and names[k.index] in models}
        return step

    # ------------------------------------------------------------------ 2 stages
    def stages(self) -> Step:
        """The stages of the fault from the steps of the line-to-earth voltages and of the earth potential rise, or
        your own; the ranges without current before and after the fault."""
        from .. import legacy
        from ..evaluation import Settings
        from ..stages import STAGE_COLUMNS, Stage, scan_stages
        s = self.settings
        step = Step("stages", tr("api.evolving.title_stages"))
        self.fault_stages, self.kinds, self.single = [], {}, None
        if not self._needs(step):
            return step
        with capture(step):
            if s.stages:
                own = [dict(d) for d in s.stages]
                for d in own:
                    legacy.check_keys("stages", d, ("name", "start", "end", "description", "settle_ms", "orders",
                                                    "kind"))
                self.fault_stages = [Stage(**{k: v for k, v in d.items() if k != "kind"}) for d in own]
                self.kinds = {d["name"]: d.get("kind", "") for d in own}
                table = pd.DataFrame([dict(stage=x.name, from_s=x.start, to_s=x.end, duration_ms=1e3 * x.duration_s,
                                           kind=self.kinds[x.name], description=x.description)
                                      for x in self.fault_stages], columns=list(STAGE_COLUMNS))
            else:
                volts = self._channels(s.voltages, ("u_l1e", "u_l2e", "u_l3e"))
                if len(volts) != 3:
                    step.error(tr("api.evolving.three_voltages", found=", ".join(volts) or "–"))
                    return step
                table = scan_stages(self.t, {n: self.signals[n] for n in volts},
                                    currents={n: self.signals[n] for n in self._channels(s.step_signals, ("u_e",))},
                                    f1=s.f_nominal, U_n=s.u_n, threshold=s.threshold, min_ms=s.min_ms, low=s.low,
                                    dead=s.dead, displacement=s.displacement, settle_ms=s.settle_ms)
                self.fault_stages = list(table.attrs["stages"])
                self.kinds = {r.stage: r.kind for r in table.itertuples() if r.stage}
        self.stage_table = table
        step.add_table("stages", table)
        if not self.fault_stages:
            return step.skip(tr("api.evolving.no_stages"))
        first, last = self.fault_stages[0], self.fault_stages[-1]
        t0, t1 = float(self.t[0]), float(self.t[-1])
        lo = max(t0, first.start - 2.0)
        self.rest = tuple(s.rest) if s.rest else (lo, first.start - 0.005) if first.start - 0.025 > lo else None
        after = table[(table["from_s"] >= last.end - 1e-9) & (table["stage"] == "")]
        quiet = t1 if s.stages else float(after["to_s"].iloc[0]) if len(after) and \
            after["kind"].iloc[0] in ("de_energized", "undisturbed") else None
        self.zero = tuple(s.zero) if s.zero else (last.end + 0.003, last.end + 0.013) \
            if quiet is not None and last.end + 0.013 < quiet else None
        self.free = (last.end + 0.05, quiet) if quiet is not None and quiet - last.end > 0.25 else None
        self.single = next((x for x in self.fault_stages if self.kinds.get(x.name) == "single_phase"), None)
        later = [x for x in self.fault_stages if self.single is not None and x.start >= self.single.end - 1e-9]
        self.fit_start = later[0].start if later else None
        step.add_text(tr("api.evolving.stages", n=len(self.fault_stages), items=", ".join(
            i18n.format_text("{} ({}, {:.1f} ms)", x.name, x.description, 1e3 * x.duration_s)
            for x in self.fault_stages)), "plain")

        def span(r):
            return i18n.format_text("{:.3f} s … {:.3f} s", *r) if r else tr("api.evolving.none")
        step.add_text(tr("api.evolving.ranges", rest=span(self.rest), zero=span(self.zero), free=span(self.free)),
                      "plain")
        if self.single is not None:
            try:
                e = Settings.for_stage(self.single.duration_s, f_nominal=s.f_nominal, settle_ms=s.settle_ms)
                step.info(tr("api.evolving.stage_settings", stage=self.single.name, start=self.single.start,
                             end=self.single.end, win=e.T_win, hop=e.T_hop))
            except ValueError as ex:
                step.info(str(ex))
        step.add_figure("stages", self._stage_figure(), tr("api.evolving.figure_stages"))
        step.data.update(stages=self.fault_stages, rest=self.rest, zero=self.zero)
        return step

    # ------------------------------------------------------------------ 3 saturation
    def saturation(self) -> Step:
        """Saturated ranges and artefacts of every channel over the whole recording
        ([`scan`][groundfault.saturation.scan]) – with the sensor models of the corrections file."""
        from .. import saturation as sat
        step = Step("saturation", tr("api.evolving.title_saturation"))
        if not self._needs(step):
            return step
        cur = self._currents()
        with capture(step):
            self.scan = sat.scan(self.t, self.signals, self.known, rest=self.rest, f1=self.settings.f_nominal,
                                 groups=[cur] if len(cur) > 1 else [], cores=cur)
        step.add_table("saturation", self.scan, tr("report.title_saturation"))
        if self.scan.empty:
            step.success(tr("api.evolving.no_saturation"))
        for channel, g in self.scan.groupby("channel", sort=False):
            step.add_text(tr("api.evolving.saturated_channel", channel=channel, start=float(g["from_s"].min()),
                             stop=float(g["to_s"].max()),
                             kinds=", ".join(str(i18n.value_label("kind", k)) for k in dict.fromkeys(g["kind"]))),
                          "plain")
        return step

    # ------------------------------------------------------------------ 4 single-phase stage
    def single_phase(self) -> Step:
        """The single-phase stage evaluated as a measurement – window, hop and DC fit for a short stage, f1 from the
        interval before the fault ([`Settings.for_stage`][groundfault.evaluation.Settings.for_stage]) – with the
        station parts, also per frequency, and the hint on transit currents."""
        from ..evaluation import Settings
        s = self.settings
        step = Step("single_phase", tr("api.evolving.title_single_phase"))
        if not self._needs(step, stages=True):
            return step
        st = self.single
        if st is None:
            return step.skip(tr("api.evolving.no_single_phase"))
        try:
            e = Settings.for_stage(st.duration_s, f_nominal=s.f_nominal, settle_ms=s.settle_ms, **s.stage_settings)
        except ValueError as ex:
            return step.skip(str(ex))
        old = self.measurement
        m = self.measurement = Measurement(self.workspace, self._measurement_settings(
            steady_state=(st.start + 1e-3 * s.settle_ms, st.end), pre_fault=self.rest, settings=e))
        m.rec, m.roles, m.corrections, m.site = self.rec, self.roles, self.corrections, getattr(old, "site", "")
        step.add_text(tr("api.evolving.stage_settings", stage=st.name, start=st.start, end=st.end, win=e.T_win,
                         hop=e.T_hop), "plain")
        for part in (m.evaluate(), m.station(), m.station_frequency()):
            step.items += [i for i in part.items if getattr(i, "name", "") != "saturation"]     # in step saturation
        step.data["res"] = m.res
        return step

    # ------------------------------------------------------------------ 5 sensors
    def _to_rebuild(self) -> List[str]:
        """Sensors of the fault current that the scan or ``lost`` mark."""
        marked = set(self.scan["channel"]) if len(self.scan) else set()
        return [c for c in self._currents() if c in marked or c in self.settings.lost]

    def sensors_step(self) -> Step:
        """The model of every saturated sensor of the fault current: from the settings, the corrections file or its
        free response after the clearance ([`fit_sensor`][groundfault.saturation.fit_sensor])."""
        from .. import legacy
        from .. import saturation as sat
        s = self.settings
        step = Step("sensors", tr("api.evolving.title_sensors"))
        self.sensors, rows = {}, []
        if not self._needs(step, stages=True):
            return step
        if not self._currents():
            return step.skip(tr("api.evolving.no_currents"))
        channels = self._to_rebuild()
        if not channels:
            return step.skip(tr("api.evolving.nothing_saturated"))
        for ch in channels:
            if ch in s.sensors:
                spec = s.sensors[ch]
                if not isinstance(spec, (sat.SensorModel, sat.CoreSensor)):
                    legacy.check_keys("sensors", spec, ("kind", "peak", "poles", "coupling", "f1", "remanence_As"))
                    spec = sat.sensor_model(**spec)
                model, source = spec, "settings"
            elif ch in self.known:
                model, source = self.known[ch], "corrections"
            else:
                try:
                    if self.free is None:
                        raise ValueError(tr("api.evolving.no_free_response"))
                    k = self._range(*self.free)
                    model, source = sat.fit_sensor(self.t[k], self.signals[ch][k]), "free_response"
                except ValueError as ex:
                    step.warning(tr("api.evolving.no_model", channel=ch, error=ex))
                    continue
            if ch in s.coupling and isinstance(model, sat.SensorModel):
                real = [p.real for p in model.poles if abs(p.imag) < 1e-9]
                if real:
                    model = replace(model, coupling=real[-1])
                else:
                    step.warning(tr("api.evolving.no_coupling", channel=ch))
            self.sensors[ch] = model
            d = model.to_dict()
            rows.append(dict(channel=ch, source=source, kind=d["kind"],
                             poles=" ".join("%.3f%+.3fj" % tuple(p) for p in d.get("poles", ())),
                             cutoff_hz=d.get("cutoff_hz"), limits=d.get("limits"), coupling=d.get("coupling"),
                             knee_As=d.get("knee_As"), residual_A=d.get("residual_A")))
        self.sensor_table = pd.DataFrame(rows)
        step.add_table("sensors", self.sensor_table, tr("api.evolving.sensors"))
        if not self.sensors:
            step.skip(tr("api.evolving.no_sensor"))
        return step

    # ------------------------------------------------------------------ 6 reconstruction
    def reconstruct(self) -> Step:
        """The fault current with every method that applies, best evidence first – a sensor with a larger range,
        Kirchhoff's current law, the references, the model of the current – and the methods compared stage by stage
        ([`evidence`][groundfault.saturation.evidence])."""
        from .. import saturation as sat
        s = self.settings
        step = Step("reconstruct", tr("api.evolving.title_reconstruct"))
        self.methods, self.evidence_table = {}, pd.DataFrame()
        if not self._needs(step, stages=True):
            return step
        k = self.window
        t = self.t[k]
        for ch in s.wide_range:
            self.methods["sensor:" + ch] = self.signals[self._channels([ch], ())[0]][k]
        if s.kirchhoff:
            self.methods["kirchhoff"] = sum(f * self.signals[c][k] for c, f in zip(
                self._channels(list(s.kirchhoff), ()), s.kirchhoff.values()))
        if not self.sensors:
            return step.skip(tr("api.evolving.nothing_saturated") if not self._to_rebuild()
                             else tr("api.evolving.no_sensor"))
        if self.rest is None:
            step.error(tr("api.evolving.no_rest"))
            return step
        recorded = {ch: self.signals[ch][k] for ch in self.sensors}
        start = s.start if s.start is not None else self.fit_start
        common = dict(rest=self.rest, zero=self.zero, start=start, exclude=list(s.exclude), lost=dict(s.lost) or None,
                      max_gap_ms=s.max_gap_ms, jackknife=s.jackknife, f1=s.f_nominal)
        refs = self._channels(s.reference, ("u_e",))
        with capture(step):
            if refs:
                self.methods["reference:" + "+".join(refs)] = sat.reconstruct(
                    t, recorded, self.sensors, {n: self.signals[n][k] for n in refs}, derivative=s.derivative,
                    **common)
            else:
                step.info(tr("api.evolving.no_reference"))
            if s.second_reference:
                second = self._channels([s.second_reference], ())[0]
                self.methods["reference:" + second] = sat.reconstruct(t, recorded, self.sensors,
                                                                      {second: self.signals[second][k]},
                                                                      derivative=False, **common)
            breaks = [x.start for x in self.fault_stages if start is not None and x.start > start + 1e-9]
            self.methods["model"] = sat.reconstruct(t, recorded, self.sensors, None, breaks=breaks,
                                                    orders=tuple(s.orders), **common)
            self.evidence_table = sat.evidence(t, self.methods, self.fault_stages, f1=s.f_nominal,
                                               decay_ms=self._decay())
        rebuilt = {n: r for n, r in self.methods.items() if isinstance(r, sat.Reconstruction)}
        for n, r in rebuilt.items():
            step.add_text(tr("api.evolving.method", method=n, gaps=int(r.gaps["filled"].sum()) if len(r.gaps) else 0,
                             longest=float(r.gaps["duration_ms"].max()) if len(r.gaps) else 0.0,
                             peak=float(r.gaps["peak_A"].abs().max()) if len(r.gaps) else 0.0,
                             residual=r.residual, T=1e3 * float(r.parameters.get("T_s", float("nan")))), "plain")
            for h in r.hints:
                step.info(h)
        main_name, main = next(iter(rebuilt.items()))
        step.add_table("evidence", self.evidence_table, tr("api.evolving.evidence"))
        step.add_table("segments", main.segments, tr("api.evolving.segments", method=main_name))
        step.add_table("gaps", main.gaps, tr("api.evolving.gaps", method=main_name))
        step.add_figure("current", self._current_figure(), tr("api.evolving.figure_current"))
        step.data.update(methods=self.methods, evidence=self.evidence_table)
        return step

    def _decay(self) -> Union[Sequence[float], Dict[str, Sequence[float]]]:
        """``decay_ms`` of the settings, ``"model"``: the time constant of the model of the current in its stages."""
        d = self.settings.decay_ms
        if not isinstance(d, str):
            return d
        model = self.methods.get("model")
        if model is None or not math.isfinite(float(model.parameters.get("T_s", float("nan")))):
            return ()
        start = float(model.parameters.get("start_s", -np.inf))
        return {x.name: (1e3 * float(model.parameters["T_s"]),) for x in self.fault_stages if x.start >= start - 1e-9}

    # ------------------------------------------------------------------ 7 stages evaluated
    def evaluate(self) -> Step:
        """Phasors of every method and voltage per stage ([`evaluate_stages`][groundfault.stages.evaluate_stages])
        and the voltage per ampere of the fault current: one line through the origin in a linear system."""
        from ..stages import evaluate_stages
        s = self.settings
        step = Step("evaluate", tr("api.evolving.title_evaluate"))
        self.result, self.ratios, self.figure_ratios = None, pd.DataFrame(), {}
        if not self._needs(step, stages=True):
            return step
        if not self.methods:
            cur = self._currents()
            if not cur:
                return step.skip(tr("api.evolving.no_currents"))
            self.methods = {"sensor:" + cur[0]: self.signals[cur[0]][self.window]}
        main = s.current or next(iter(self.methods))
        if main not in self.methods:
            raise ValueError(tr("api.evolving.unknown_method", method=main, known=", ".join(self.methods)))
        k = self.window
        voltages = {n: self.signals[n][k] for n in [*self._earthing(), *self._channels(
            s.voltages, ("u_l1e", "u_l2e", "u_l3e"))]}
        with capture(step):
            res = self.result = evaluate_stages(self.t[k], {**self.methods, **voltages}, self.fault_stages,
                                                f1=s.f_nominal, decay_ms=self._decay())
        for h in res.hints:
            step.info(h)
        step.add_table("phasors", res.table().reset_index(), tr("api.evolving.phasors"))
        step.add_table("stage_summary", res.summary, tr("api.evolving.summary"))
        dominant = [x.name for x in self.fault_stages if self.kinds.get(x.name) in _DOMINANT] or None
        parts = []
        rebuilt = res.summary.set_index(["stage", "signal"])["reconstructed_pct"]
        for u in self._earthing():
            for method in self.methods:
                r = res.ratio(u, method, stages=dominant)
                c = r.attrs["common"]
                parts.append(r.assign(method=method, signal=u, common_Ohm=abs(c),
                                      common_angle_deg=float(np.degrees(np.angle(c)))))
                if method != main:
                    continue
                self.figure_ratios[u] = r
                used = r if dominant is None else r[r["stage"].isin(dominant)]
                step.add_text(tr("api.evolving.common", signal=u, method=method, z=abs(c),
                                 angle=float(np.degrees(np.angle(c))), stages=", ".join(used["stage"]),
                                 dev=float(used["deviation_pct"].max())), "plain")
                if self.single is not None and dominant and len(self.figure_ratios) == 1:
                    one = r[r["stage"] == self.single.name].iloc[0]
                    step.info(tr("api.evolving.single_deviation", stage=self.single.name, dev=one["deviation_pct"],
                                 angle=one["ratio_angle_deg"]))
                if method.startswith("reference:") and u in method[len("reference:"):].split("+"):
                    filled = [x for x in used["stage"] if rebuilt.get((x, method), 0.0) > 0]
                    if filled:
                        step.info(tr("api.evolving.circular", signal=u, method=method, stages=", ".join(filled)))
        if parts:
            self.ratios = pd.concat(parts, ignore_index=True)[
                ["method", "signal", *parts[0].columns.drop(["method", "signal"])]]
            step.add_table("ratios", self.ratios, tr("api.evolving.ratios"))
            step.add_figure("ratio", self._ratio_figure(), tr("api.evolving.figure_ratio"))
        step.data.update(result=res, ratios=self.ratios)
        return step

    # ------------------------------------------------------------------ 8 export
    def export(self) -> Step:
        """Write the single-phase stage as a measurement (result file, tables, figures – the export of
        [`Measurement`][groundfault.api.Measurement]), the tables of the stages and methods, a JSON file of the
        stages and the figures."""
        from .. import report
        s, lay = self.settings, self.workspace.layout
        step = Step("export", tr("api.evolving.title_export"))
        if not self._needs(step, stages=True):
            return step
        if self.result is None:
            return step.skip(tr("api.evolving.no_result"))
        files: List[str] = []
        if self.measurement is not None and self.measurement.res is not None:
            part = self.measurement.export()
            step.items += part.items
            files += part.files
        results = self.campaign_folder / lay.results / self.name
        figures = self.campaign_folder / lay.figures / self.name
        tables = dict(stages=self.stage_table, saturation_scan=self.scan, sensor_models=self.sensor_table,
                      evidence=self.evidence_table, stage_phasors=self.result.phasors.drop(columns="value"),
                      stage_summary=self.result.summary, stage_ratios=self.ratios)
        main = next((r for r in self.methods.values() if hasattr(r, "segments")), None)
        if main is not None:
            tables.update(reconstruction_segments=main.segments, reconstruction_gaps=main.gaps)
        with capture(step):
            files += report.export_tables({n: d for n, d in tables.items() if len(d)},
                                          str(results / ("tables" if lay.language == "en" else "tabellen")),
                                          prefix=self.name + "_", formats=("csv", "md"))
            path = results / (self.name + "_stages.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            methods = {n: dict(basis="measured") if not hasattr(r, "parameters") else dict(
                parameters=r.parameters, residual_A=r.residual, sensors={c: m.to_dict() for c, m in r.sensors.items()})
                for n, r in self.methods.items()}
            path.write_text(json.dumps(_plain(dict(recording=s.file, stages=self.result.to_dict(), methods=methods,
                                                   rest_s=self.rest, zero_s=self.zero)), indent=1), encoding="utf-8")
            files.append(str(path))
            for item in self._figures():
                files += report.save(item[1], str(figures / ("%s_%s" % (self.name, item[0]))), s.export_formats,
                                     close=True)
        step.add_text(tr("api.evolving.files", n=len(files), path=results), "plain")
        step.files = files
        return step

    def _stage_figure(self):
        """Line-to-earth voltages and earthing voltages with the stages (report figure)."""
        from .. import report
        k = self._range(self.fault_stages[0].start - 0.02, self.fault_stages[-1].end + 0.01)
        volts, earthing = self._channels(self.settings.voltages, ("u_l1e", "u_l2e", "u_l3e")), self._earthing()
        panels = [p for p in ({n: self.signals[n][k] / 1e3 for n in volts}, {n: self.signals[n][k] for n in earthing})
                  if p]
        labels = ["$u$ in kV"] * bool(volts) + ["$u$ in V"] * bool(earthing)
        return report.stage_waveforms(self.t[k], panels, self.fault_stages, labels)

    def _current_figure(self):
        """The recorded sensors and the current of the first reconstruction, the others dashed (report figure)."""
        from .. import report
        rebuilt = [r for r in self.methods.values() if hasattr(r, "segments")]
        start = self.settings.start if self.settings.start is not None else self.fit_start
        lo = (start if start is not None else self.fault_stages[0].start) - 0.01
        return report.reconstructed_current(rebuilt[0], {c: self.signals[c][self.window] for c in self.sensors},
                                            self.fault_stages, t_range=(lo, self.fault_stages[-1].end + 0.01),
                                            others={n: r.current for n, r in self.methods.items()
                                                    if hasattr(r, "segments") and r is not rebuilt[0]})

    def _ratio_figure(self):
        """The earthing voltages over the fault current of the main method (report figure)."""
        from .. import report
        return report.stage_ratio(self.figure_ratios, ylabel="$U$ in V")

    def _figures(self) -> List[Tuple[str, Any]]:
        """The report figures of the stages for the export."""
        out = [("stages", self._stage_figure())]
        if any(hasattr(r, "segments") for r in self.methods.values()):
            out.append(("reconstructed_current", self._current_figure()))
        if self.figure_ratios:
            out.append(("stage_ratio", self._ratio_figure()))
        return out

    # ------------------------------------------------------------------ all steps
    def step(self, key: str) -> Step:
        """Run the step ``key`` (one of [`EVOLVING_FAULT_STEPS`][groundfault.api.EVOLVING_FAULT_STEPS])."""
        if key not in EVOLVING_FAULT_STEPS:
            raise ValueError("step %r (known: %s)" % (key, ", ".join(EVOLVING_FAULT_STEPS)))
        return getattr(self, {"sensors": "sensors_step"}.get(key, key))()

    def run(self, steps: Sequence[str] = EVOLVING_FAULT_STEPS) -> List[Step]:
        """Run several steps in order (default: all)."""
        return [self.step(k) for k in steps]
