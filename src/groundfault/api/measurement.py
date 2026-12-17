# -*- coding: utf-8 -*-
"""Workflow "evaluate one measurement": the steps of the notebook ``evaluate_measurement`` (``Messung_auswerten``).

[`MeasurementSettings`][groundfault.api.MeasurementSettings] holds what section 1 of the notebook sets, under the names
of its variables in lower case; [`Measurement`][groundfault.api.Measurement] carries out the sections one by one,
each as a [`Step`][groundfault.api.Step] with the texts, hints, tables and figures that the notebook shows. A later
step uses what the earlier ones found (the recording, the result of the evaluation …); the notebook and the GUI call
the same steps.

Examples
--------
>>> import tempfile
>>> from groundfault.api import Measurement, MeasurementSettings, Workspace
>>> ws = Workspace.demo(tempfile.mkdtemp())
>>> m = Measurement(ws, MeasurementSettings(file="raw/SUB/SUB_0_10_000kHz.cfg", steady_state=(2.6, 4.4),
...                                         pre_fault=(0.2, 1.8), post_fault=(7.0, 8.8)))
>>> m.open().ok, m.evaluate().ok
(True, True)
>>> m.evaluate().has("assessment_quantities")
True
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from .. import i18n
from ..evaluation import Intervals, Settings
from ..i18n import tr
from .core import Step, WorkflowSettings, capture
from .workspace import DEMO_CAMPAIGN, DEMO_DATABASE, Workspace

__all__ = ["MeasurementSettings", "Measurement", "MEASUREMENT_STEPS"]

MEASUREMENT_STEPS = ("open", "rms_trend", "pq", "evaluate", "voltages", "fault_current", "station", "station_frequency",
                     "earthing", "transformer_node", "explorer", "checks", "export", "groundmeas_export")
"""Steps of [`Measurement`][groundfault.api.Measurement] in the order of the notebook."""

i18n.register({
    "api.measurement.title_open": {"en": "Open the file, channel roles, raw-data diagnostics",
                                   "de": "Datei öffnen, Kanalrollen, Rohdaten-Diagnose"},
    "api.measurement.title_rms_trend": {"en": "RMS trend – read the analysis intervals",
                                        "de": "Effektivwertverlauf – Auswertebereiche ablesen"},
    "api.measurement.title_pq": {"en": "Power-quality (PQ) measurement of the busbar",
                                 "de": "Netzqualitätsmessung (PQ) der Sammelschiene"},
    "api.measurement.title_evaluate": {"en": "Evaluation", "de": "Auswertung"},
    "api.measurement.title_voltages": {"en": "Voltages before, during and after the fault",
                                       "de": "Spannungen vor, während und nach dem Fehler"},
    "api.measurement.title_fault_current": {
        "en": "Fault current – harmonics per window and statistics over the steady-state interval",
        "de": "Fehlerstrom – Harmonische je Fenster und Statistik über den stationären Bereich"},
    "api.measurement.title_station": {"en": "Station: earth potential rise, touch voltage and currents",
                                      "de": "Station: Erdungsspannung, Berührungsspannung und Ströme"},
    "api.measurement.title_station_frequency": {
        "en": "Station: earth potential rise and touch voltage per frequency",
        "de": "Station: Erdungs- und Berührungsspannung je Frequenz"},
    "api.measurement.title_earthing": {"en": "Station: comparison with the earthing measurement (groundmeas)",
                                       "de": "Station: Vergleich mit der Erdungsmessung (groundmeas)"},
    "api.measurement.title_transformer_node": {
        "en": "Transformer node: power and impedance per harmonic before, during and after the fault",
        "de": "Trafoknoten: Leistung und Impedanz je Harmonische vor, während und nach dem Fehler"},
    "api.measurement.title_explorer": {"en": "Signal explorer – check the values at the curve",
                                       "de": "Signal-Explorer – Werte an der Kurve prüfen"},
    "api.measurement.title_excerpt": {"en": "Excerpt {t0:.3f} s to {t1:.3f} s",
                                      "de": "Ausschnitt {t0:.3f} s bis {t1:.3f} s"},
    "api.measurement.title_checks": {"en": "Checks", "de": "Prüfungen"},
    "api.measurement.title_export": {"en": "Export for the campaign evaluation and the report",
                                     "de": "Export für die Kampagnenauswertung und den Bericht"},
    "api.measurement.title_groundmeas_export": {"en": "groundmeas – enter this measurement",
                                                "de": "groundmeas – diese Messung eintragen"},
    "api.measurement.not_open": {"en": "Open the recording first (step “open”).",
                                 "de": "Zuerst die Aufzeichnung öffnen (Schritt „Öffnen“)."},
    "api.measurement.not_evaluated": {"en": "Evaluate the recording first (step “evaluate”).",
                                      "de": "Zuerst die Aufzeichnung auswerten (Schritt „Auswertung“)."},
    "api.measurement.file_missing": {"en": "Recording not found: {path}", "de": "Aufzeichnung nicht gefunden: {path}"},
    "api.measurement.corrections": {"en": "Corrections of the campaign (contained in all following values)",
                                    "de": "Korrekturen der Kampagne (in allen folgenden Werten enthalten)"},
    "api.measurement.recording": {"en": "{rec} | start (cfg): {start} | kind of measurement: {kind}",
                                  "de": "{rec} | Start (cfg): {start} | Messart: {kind}"},
    "api.measurement.roles": {"en": "Channel roles", "de": "Kanalrollen"},
    "api.measurement.diagnostics": {"en": "Raw-data diagnostics per channel", "de": "Rohdaten-Diagnose je Kanal"},
    "api.measurement.rms_figure": {"en": "RMS values with the analysis intervals",
                                   "de": "Effektivwerte mit den Auswertebereichen"},
    "api.measurement.envelope_figure": {"en": "Envelope of the instantaneous values",
                                        "de": "Hüllkurve der Augenblickswerte"},
    "api.measurement.no_pq": {"en": "No PQ measurement given (pq_files).",
                              "de": "Keine PQ-Messung angegeben (pq_files)."},
    "api.measurement.pq_factor": {
        "en": "Factor {factor:g} · THD quantile (largest line-to-line loop per interval) {thd:.3f} % → U_95 = "
              "{u95:.3f} % · quantiles per order: {orders}",
        "de": "Faktor {factor:g} · THD-Quantil (größte Leiter-Leiter-Schleife je Intervall) {thd:.3f} % → U_95 = "
              "{u95:.3f} % · Quantile je Ordnung: {orders}"},
    "api.measurement.pq_invalid": {
        "en": "The PQ measurement is not valid for the assessment (gapless values shorter than every duration of "
              "pq_factors) – no scaling.",
        "de": "Die PQ-Messung ist für die Bewertung nicht gültig (lückenlose Werte kürzer als jede Dauer von "
              "pq_factors) – keine Skalierung."},
    "api.measurement.no_intervals": {
        "en": "First enter the steady-state interval (and the intervals before and after the fault), then evaluate.",
        "de": "Zuerst den stationären Bereich (und die Bereiche vor und nach dem Fehler) eintragen, dann auswerten."},
    "api.measurement.assessment": {
        "en": "Assessment quantities – measured value and assessment value with the measurement-uncertainty margins",
        "de": "Bewertungsgrößen – Messwert und Bewertung mit den Messunsicherheitszuschlägen"},
    "api.measurement.scaling": {
        "en": "Scaling per order – positive/negative sequence with its own quantile, without one with the THD; zero "
              "sequence and even orders as measured",
        "de": "Skalierung je Ordnung – Mit-/Gegensystem mit dem eigenen Quantil, ohne eines mit dem THD; Nullsystem "
              "und gerade Ordnungen wie gemessen"},
    "api.measurement.plausibility": {"en": "Plausibility checks", "de": "Plausibilitätsprüfungen"},
    "api.measurement.segments": {
        "en": "States in the steady-state interval – disturbed states are not part of the reference (used)",
        "de": "Zustände im stationären Bereich – gestörte Zustände sind nicht Teil der Referenz (verwendet)"},
    "api.measurement.no_voltages": {"en": "No line-to-earth voltages measured – section not applicable.",
                                    "de": "Keine Leiter-Erde-Spannungen gemessen – Abschnitt entfällt."},
    "api.measurement.no_fault_current": {"en": "No fault current measured – section not applicable.",
                                         "de": "Kein Fehlerstrom gemessen – Abschnitt entfällt."},
    "api.measurement.no_station": {
        "en": "No earth potential rise or touch voltage measured – section not applicable.",
        "de": "Keine Erdungs-/Berührungsspannung gemessen – Abschnitt entfällt."},
    "api.measurement.extrapolation": {
        "en": "Extrapolation to the limits of the residual current (proportional; fault-related; with background as "
              "in the test and – upper bound – in phase)",
        "de": "Hochrechnung auf die Grenzwerte des Reststroms (proportional; fehlerbedingt; mit Grundlast wie im "
              "Versuch und – obere Schranke – gleichphasig)"},
    "api.measurement.no_limits": {
        "en": "Extrapolation to the limits of the residual current skipped – the limits are not set.",
        "de": "Hochrechnung auf die Grenzwerte des Reststroms übersprungen – die Grenzwerte sind nicht gesetzt."},
    "api.measurement.station_figure": {"en": "Earth potential rise and touch voltage per frequency",
                                       "de": "Erdungs- und Berührungsspannung je Frequenz"},
    "api.measurement.currents_frequency": {
        "en": "PEN and shield currents per frequency – measured during the fault, background (load unbalance) and "
              "fault-related part (share = ΔI/I_F)",
        "de": "PEN- und Schirmströme je Frequenz – im Fehler gemessen, Grundlast (Unsymmetrie der Last) und "
              "fehlerbedingter Anteil (Anteil = ΔI/I_F)"},
    "api.measurement.lv_network": {
        "en": "LV network: current I_LV and earthing impedance Z_E,LV = ΔU_E/I_LV (per frequency and RMS value; "
              "parallel check: Z_E,LV ≥ r·Z_E = max(U_E)/I_F, earth-current check: |I_LV| ≤ |I_E|)",
        "de": "Ortsnetz: Strom I_ON und Erdungsimpedanz Z_E,Ortsnetz = ΔU_E/I_ON (je Frequenz und effektiv; Prüfung "
              "Parallelschaltung: Z_E,Ortsnetz ≥ r·Z_E = max(U_E)/I_F, Prüfung Erdungsstrom: |I_ON| ≤ |I_E|)"},
    "api.measurement.lv_figure": {"en": "LV network: current and earthing impedance",
                                  "de": "Ortsnetz: Strom und Erdungsimpedanz"},
    "api.measurement.no_database": {"en": "groundmeas database not available: {error}",
                                    "de": "groundmeas-Datenbank nicht verfügbar: {error}"},
    "api.measurement.similar_locations": {"en": "Locations in groundmeas with similar names",
                                          "de": "Orte in groundmeas, die ähnlich heißen"},
    "api.measurement.groundmeas_measurements": {
        "en": "groundmeas: {db} – {count} measurement(s) at the location “{location}” (searched: “{searched}”)",
        "de": "groundmeas: {db} – {count} Messung(en) am Ort „{location}“ (gesucht: „{searched}“)"},
    "api.measurement.ratio": {
        "en": "Ratio fault test / earthing measurement per frequency (distance_match “different”: probes not "
              "comparable, not to be read as a reduction factor)",
        "de": "Verhältnis Erdschluss / Erdungsmessung je Frequenz (Abstandsvergleich „abweichend“: Sonden nicht "
              "vergleichbar, nicht als Reduktionsfaktor deuten)"},
    "api.measurement.comparison_figure": {"en": "Earthing measurement (groundmeas) and fault test per frequency",
                                          "de": "Erdungsmessung (groundmeas) und Erdschluss je Frequenz"},
    "api.measurement.no_match": {
        "en": "No matching values in groundmeas for “{location}” – check the location or the ids.",
        "de": "Keine passenden Werte in groundmeas für „{location}“ – Ort oder IDs prüfen."},
    "api.measurement.no_r_typical": {"en": "No classification of r at 50 Hz – r_typical is not set.",
                                     "de": "Keine Einordnung von r bei 50 Hz – r_typical ist nicht gesetzt."},
    "api.measurement.relevance_not_set": {
        "en": "Relevance of the deviation for the assessment not determined – not set: {names}",
        "de": "Bedeutung der Abweichung für die Bewertung nicht bestimmt – nicht gesetzt: {names}"},
    "api.measurement.reduction_factor": {
        "en": "Reduction factor – RMS value (r_eff, also from the measured RMS values and from the shield current; "
              "classification at 50 Hz, trend over f, relevance for the assessment); first rows: probe maximum",
        "de": "Reduktionsfaktor – effektiv (r_eff, auch aus den gemessenen Effektivwerten und aus dem Schirmstrom; "
              "Einordnung bei 50 Hz, Verlauf über f, Bedeutung für die Bewertung); erste Zeilen: Sondenmaximum"},
    "api.measurement.reduction_factor_order": {"en": "Reduction factor per harmonic",
                                               "de": "Reduktionsfaktor je Harmonische"},
    "api.measurement.lv_check": {
        "en": "LV network ↔ earthing measurement (ratio Z_E,LV/Z_E ≥ 1 expected; parallel check: against the fault "
              "test)",
        "de": "Ortsnetz ↔ Erdungsmessung (Verhältnis Z_E,Ortsnetz/Z_E ≥ 1 erwartet; Prüfung Parallelschaltung: gegen "
              "den Erdschluss)"},
    "api.measurement.no_transformer": {"en": "No transformer currents measured – section not applicable.",
                                       "de": "Keine Trafoströme gemessen – Abschnitt entfällt."},
    "api.measurement.transformer_summary": {"en": "Transformer node: {text}", "de": "Trafoknoten: {text}"},
    "api.measurement.power": {"en": "Power per order (sum of the sequences, in kW and kvar)",
                              "de": "Leistung je Ordnung (Summe der Systeme, in kW und kvar)"},
    "api.measurement.significant": {"en": "{title} (significant orders)", "de": "{title} (signifikante Ordnungen)"},
    "api.measurement.explorer_overview": {"en": "Overview of all windows", "de": "Übersicht über alle Fenster"},
    "api.measurement.instantaneous": {"en": "Instantaneous values", "de": "Augenblickswerte"},
    "api.measurement.spectrum": {"en": "Spectrum", "de": "Spektrum"},
    "api.measurement.excerpt_table": {"en": "Characteristic values of the excerpt",
                                      "de": "Kennwerte des Ausschnitts"},
    "api.measurement.frequency_diagnosis": {"en": "Network frequency and its estimate",
                                            "de": "Netzfrequenz und ihre Schätzung"},
    "api.measurement.rms_missing": {"en": "RMS file not found: {path} – check skipped.{candidates}",
                                    "de": "RMS-Datei nicht gefunden: {path} – Kontrolle übersprungen.{candidates}"},
    "api.measurement.rms_candidates": {"en": " Files in the folder: {files}", "de": " Dateien im Ordner: {files}"},
    "api.measurement.rms_compare": {
        "en": "Own true RMS value ↔ RMS value of the recorder – deviations come mainly from DC offsets of the clamps "
              "(the recorder includes the DC, the evaluation removes it).",
        "de": "Eigener Echt-Effektivwert ↔ RMS des Messgeräts – Abweichungen entstehen v. a. durch DC-Offsets der "
              "Zangen (das Gerät rechnet den DC mit, die Auswertung entfernt ihn)."},
    "api.measurement.v_curve": {
        "en": "Resonance curve: smallest fundamental current {I:.2f} A at {t:.2f} s{fit} {note}",
        "de": "V-Kurve: kleinster Grundschwingungsstrom {I:.2f} A bei {t:.2f} s{fit} {note}"},
    "api.measurement.v_curve_fit": {"en": " (fitted parabola: {I:.2f} A)", "de": " (angepasste Parabel: {I:.2f} A)"},
    "api.measurement.v_curve_figure": {"en": "Fundamental trend", "de": "Grundschwingungsverlauf"},
    "api.measurement.explorer_html": {"en": "Signal explorer (HTML): {path}", "de": "Signal-Explorer (HTML): {path}"},
    "api.measurement.register_demo": {"en": "Register of the work folder left unchanged (demo)",
                                      "de": "Messregister des Arbeitsordners unverändert (Demo)"},
    "api.measurement.register_updated": {"en": "Register updated", "de": "Messregister aktualisiert"},
    "api.measurement.register_missing": {"en": "File not in the register – check the path",
                                         "de": "Datei nicht im Messregister – Pfad prüfen"},
    "api.measurement.result_file": {"en": "Result: {path}", "de": "Ergebnis: {path}"},
    "api.measurement.files_written": {"en": "{tables} table files, {figures} figure files",
                                      "de": "{tables} Tabellen-Dateien, {figures} Abbildungsdateien"},
    "api.measurement.groundmeas_impossible": {"en": "groundmeas entry not possible: {error}",
                                              "de": "groundmeas-Eintrag nicht möglich: {error}"},
    "api.measurement.check_before": {"en": "check before entering: {warning}",
                                     "de": "vor dem Eintragen prüfen: {warning}"},
    "api.measurement.entered": {
        "en": "{action} in groundmeas: measurement {id} at the location “{location}” (location {location_id}) – "
              "backup copy: {backup} – now set groundmeas_export back to False.",
        "de": "in groundmeas {action}: Messung {id} am Ort „{location}“ (Ort {location_id}) – Sicherungskopie: "
              "{backup} – jetzt groundmeas_export wieder auf False stellen."},
    "api.measurement.renewed": {"en": "renewed", "de": "erneuert"},
    "api.measurement.entered_new": {"en": "entered", "de": "eingetragen"},
    "api.measurement.not_entered": {"en": "Not entered: {reason}", "de": "Nicht eingetragen: {reason}"},
    "api.measurement.dry_run": {
        "en": "Dry run – the measurement would be entered like this (write with groundmeas_export = True):",
        "de": "Trockenlauf – so würde die Messung eingetragen (schreiben mit groundmeas_export = True):"},
    "api.measurement.description": {"en": "Description: {text}", "de": "Beschreibung: {text}"},
    "api.measurement.plan_items": {"en": "Values to be entered", "de": "Einzutragende Werte"},
    "api.measurement.plan_overview": {"en": "Overview of the entry", "de": "Übersicht des Eintrags"},
})


@dataclass
class MeasurementSettings(WorkflowSettings):
    """What section 1 of the notebook sets, under the names of its variables in lower case.

    Limits, margins and factors stay the user's: unset, the parts that need them are skipped with a hint.

    Attributes
    ----------
    campaign : str
        Folder in the campaigns folder.
    file : str
        The ``.cfg`` file relative to the campaign folder.
    measurement : str, optional
        Name for the exports (default: the file name without its extension).
    z_fault : float, optional
        Additional impedance in the fault branch in Ω (substation 0 / 2.5 / 5, station None).
    demo : bool
        Create the demo campaign if it is missing; the export then leaves the register unchanged.
    steady_state, pre_fault, post_fault : (float, float), optional
        Analysis intervals in s.
    limits : tuple of float
        Limits of the residual current in A (extrapolation of the station voltages).
    u_tp, f_factor, reference_current : float, optional
        Permissible touch voltage in V, factor F, reference current of the reduction factor in A.
    uncertainty_i, uncertainty_u : float
        Measurement-uncertainty margins of currents and voltages as fractions.
    pq_safety_factor : float
        Factor on the quantile of a PQ measurement.
    pq_factors : dict, optional
        ``{minimum days: factor}`` instead of ``pq_safety_factor``.
    r_typical : (float, float), optional
        Range of the reduction factor at 50 Hz that you expect.
    pq_files : tuple of str
        PQ exports of the busbar relative to the campaign folder.
    pq_timezone : str, optional
        Time zone of the PQ instrument.
    pq_quantile : float
        Quantile of the 10-min values.
    settings : Settings
        Evaluation parameters (window, orders, DC removal …); the limits and margins above take precedence.
    apply_corrections : bool
        Apply the corrections file of the campaign.
    role_overrides, main_channel : dict
        Settings of the channel roles for this run.
    alignment : dict, optional
        Time offset between subsystems.
    fs_override : float, optional
        Sampling rate for a defective time base.
    rms_file : str, optional
        RMS export of the recorder (check).
    v_curve, show_envelope : bool
        Fundamental trend and resonance curve; the envelope of the instantaneous values.
    export_formats : tuple of str
        Formats of the exported figures.
    record_intervals, explorer_html : bool
        Note the intervals in the register; export the signal explorer as an HTML file.
    groundmeas_db, groundmeas_location, groundmeas_measurements, groundmeas_export, groundmeas_uncertain,
    groundmeas_units, groundmeas_description, groundmeas_timezone, groundmeas_timestamp
        The earthing measurements in groundmeas and the entry of this measurement, as in the notebook
        (``groundmeas_db`` relative to the work folder or absolute; default: the database of the work folder,
        without one the database configured for groundmeas – ``GROUNDMEAS_DB`` or
        ``~/.config/groundmeas/config.json``).
    """

    campaign: str = DEMO_CAMPAIGN
    file: str = ""
    measurement: Optional[str] = None
    z_fault: Optional[float] = 0.0
    demo: bool = False
    steady_state: Optional[Tuple[float, float]] = None
    pre_fault: Optional[Tuple[float, float]] = None
    post_fault: Optional[Tuple[float, float]] = None
    limits: Tuple[float, ...] = ()
    u_tp: Optional[float] = None
    f_factor: Optional[float] = None
    reference_current: Optional[float] = None
    uncertainty_i: float = 0.0
    uncertainty_u: float = 0.0
    pq_safety_factor: float = 1.0
    pq_factors: Optional[Mapping[float, float]] = None
    r_typical: Optional[Tuple[float, float]] = None
    pq_files: Tuple[str, ...] = ()
    pq_timezone: Optional[str] = None
    pq_quantile: float = 0.95
    settings: Settings = field(default_factory=Settings)
    apply_corrections: bool = True
    role_overrides: Dict[str, Optional[str]] = field(default_factory=dict)
    main_channel: Dict[str, str] = field(default_factory=dict)
    alignment: Optional[Dict[str, Any]] = None
    fs_override: Optional[float] = None
    rms_file: Optional[str] = None
    v_curve: bool = False
    show_envelope: bool = False
    export_formats: Tuple[str, ...] = ("pdf", "svg", "png")
    record_intervals: bool = True
    explorer_html: bool = True
    groundmeas_db: Optional[str] = None
    groundmeas_location: Optional[str] = None
    groundmeas_measurements: Optional[Sequence[int]] = None
    groundmeas_export: Union[bool, Literal["replace"]] = False
    groundmeas_uncertain: Literal["mark", "omit"] = "mark"
    groundmeas_units: Literal["suitable", "base"] = "suitable"
    groundmeas_description: str = ""
    groundmeas_timezone: Optional[str] = None
    groundmeas_timestamp: Optional[str] = None

    def evaluation(self) -> Settings:
        """The evaluation parameters with the limits and margins of these settings."""
        return replace(self.settings, ires_limits=tuple(self.limits), u_tp=self.u_tp, f_factor=self.f_factor,
                       uncertainty_I=self.uncertainty_i, uncertainty_U=self.uncertainty_u,
                       pq_safety_factor=self.pq_safety_factor)

    def intervals(self) -> Intervals:
        """The analysis intervals."""
        return Intervals(self.steady_state, self.pre_fault, self.post_fault)

    @classmethod
    def demo_values(cls, layout: Any = "en", **changes: Any) -> "MeasurementSettings":
        """The demo of the notebook in the folder layout ``layout``: the substation test at 0 Ω of the demo campaign
        with its analysis intervals, the PQ export of the busbar and the demo database of groundmeas in the work
        folder – a start for your own."""
        from ..layout import get_layout
        lay = get_layout(layout)
        sub, pq_name = ("SUB", "SUB_PQ_export.csv") if lay.language == "en" else ("UW", "UW_PQ_Export.csv")
        values = dict(file="/".join((lay.raw, sub, sub + "_0_10_000kHz.cfg")), demo=True, steady_state=(2.6, 4.4),
                      pre_fault=(0.2, 1.8), post_fault=(7.0, 8.8), pq_files=("/".join((lay.raw, "PQ", pq_name)),),
                      groundmeas_db=DEMO_DATABASE)
        values.update(changes)
        return cls(**values)


def _figure(build, *args, **kwargs):
    """A Plotly figure of [`groundfault.interactive`], or None without Plotly."""
    try:
        return build(*args, **kwargs)
    except ImportError:
        return None


class Measurement:
    """The evaluation of one recording, step by step as in the notebook.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    settings : MeasurementSettings
        What section 1 of the notebook sets.

    Attributes
    ----------
    rec, roles, corrections, res, scan, pq
        What the steps found: the recording, its channel roles and corrections, the result of the evaluation, the
        scan for disturbed states and the PQ assessment (None until the step ran).
    comparison, ratio, reduction, reduction_eff, trend, vcurve, plan
        The comparison with groundmeas and the reduction factor, the fundamental trend and the resonance curve, the
        planned entry in groundmeas.
    """

    def __init__(self, workspace: Workspace, settings: MeasurementSettings) -> None:
        self.workspace = workspace
        self.settings = settings
        self.evaluation_settings = settings.evaluation()
        self.rec = self.roles = self.corrections = self.res = self.scan = self.pq = None
        self.signal_explorer = None
        self.comparison = self.ratio = None
        self.reduction = self.reduction_eff = self.lv_check = self.lv_check_eff = pd.DataFrame()
        self.trend = self.vcurve = None
        self.plan: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ paths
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

    def _title(self, key: str) -> str:
        return tr("api.measurement.title_" + key)

    def _needs(self, step: Step, evaluated: bool = False) -> bool:
        """False (and the step marked as skipped) if an earlier step is missing."""
        if self.rec is None:
            step.skip(tr("api.measurement.not_open"))
            return False
        if evaluated and self.res is None:
            step.skip(tr("api.measurement.not_evaluated"))
            return False
        return True

    # ------------------------------------------------------------------ 2 open
    def open(self) -> Step:
        """Open the recording with the corrections of its campaign, detect the channel roles, diagnose the raw data."""
        from .. import corrections, demo, diagnostics, sites
        from ..channels import detect_roles
        from ..comtrade import open_recording
        s = self.settings
        step = Step("open", self._title("open"))
        if s.demo and not self.campaign_folder.exists():
            demo.make_campaign(str(self.workspace.folder), s.campaign, layout=self.workspace.layout.language)
        if not self.cfg.is_file():
            step.error(tr("api.measurement.file_missing", path=self.cfg))
            return step
        with capture(step):
            self.site = sites.site_from_path(s.file)
            self.corrections = corrections.load(self.campaign_folder) if s.apply_corrections \
                else corrections.Corrections.empty()
            self.rec = open_recording(str(self.cfg), fs_override=s.fs_override)
            log = self.corrections.apply(self.rec)
            self.roles = detect_roles(self.rec.channel_names, self.rec.units,
                                      {**self.corrections.role_overrides(self.rec), **s.role_overrides},
                                      {**self.corrections.main_channel(self.rec), **s.main_channel},
                                      self.corrections.distances(self.rec))
        if len(log):
            step.add_table("corrections", log, tr("api.measurement.corrections"))
        for h in self.corrections.hints:
            step.warning(h)
        kind = "+".join(str(i18n.value_label("measurement_kind", k)) for k in self.roles.measurement_kind().split("+"))
        step.add_text(tr("api.measurement.recording", rec=self.rec, start=self.rec.t_start, kind=kind), "plain")
        step.add_table("roles", self.roles.table(), tr("api.measurement.roles"))
        dg = diagnostics.diagnose(self.rec, self.roles)
        step.add_text(dg.text(), "plain")
        step.add_table("diagnostics", dg.channels, tr("api.measurement.diagnostics"))
        step.data.update(rec=self.rec, roles=self.roles)
        return step

    # ------------------------------------------------------------------ 3 RMS trend
    def rms_trend(self) -> Step:
        """The RMS values with the analysis intervals and the proposal of the scan for disturbed states."""
        from .. import disturbances, interactive
        step = Step("rms_trend", self._title("rms_trend"))
        if not self._needs(step):
            return step
        intervals = self.settings.intervals()
        self.scan = None
        if self.roles.has("i_res") or self.roles.capabilities()["transformer"]:
            try:
                with capture(step):
                    self.scan = disturbances.scan(self.rec, self.roles, self.evaluation_settings)
                step.add_text(self.scan.text(), "plain")
                step.data["suggestion"] = self.scan.suggestion()
            except ValueError as ex:
                step.info(str(ex))
        step.add_figure("rms_values", _figure(interactive.rms_values, self.rec, self.roles, intervals=intervals,
                                              disturbances=self.scan), tr("api.measurement.rms_figure"))
        if self.settings.show_envelope:
            step.add_figure("overview", _figure(interactive.overview, self.rec, self.roles, intervals=intervals),
                            tr("api.measurement.envelope_figure"))
        return step

    # ------------------------------------------------------------------ 4 PQ measurement
    def assess_pq(self) -> Step:
        """The PQ measurement of the busbar: quantiles per order and of the THD; with a valid one the harmonic
        content of the evaluation is scaled."""
        from .. import pq
        s = self.settings
        step = Step("pq", self._title("pq"))
        self.pq = None
        if not s.pq_files:
            return step.skip(tr("api.measurement.no_pq"))
        files = [self.campaign_folder / p for p in ([s.pq_files] if isinstance(s.pq_files, (str, Path))
                                                    else s.pq_files)]
        with capture(step):
            self.pq = pq.assess(pq.read(files, timezone=s.pq_timezone), quantile=s.pq_quantile,
                                **(dict(factors=dict(s.pq_factors)) if s.pq_factors
                                   else dict(factor=s.pq_safety_factor)))
        step.add_text(self.pq.summary(), "plain")
        for h in self.pq.hints:
            step.info(h)
        self.evaluation_settings = s.evaluation()
        if self.pq.valid:
            self.evaluation_settings = replace(self.evaluation_settings, **self.pq.settings())
            orders = ", ".join(i18n.format_text("{}: {:.1f} V", m, u) for m, u in self.pq.u95().items())
            step.add_text(tr("api.measurement.pq_factor", factor=self.pq.factor, thd=self.pq.thd95(),
                             u95=self.pq.thd95(True), orders=orders), "plain")
        else:
            step.warning(tr("api.measurement.pq_invalid"))
        return step

    # ------------------------------------------------------------------ 4 evaluation
    def evaluate(self) -> Step:
        """Evaluate the recording in the analysis intervals: summary, assessment quantities, scaling, plausibility,
        disturbed states and the saturated ranges of every channel."""
        from ..evaluation import evaluate
        s = self.settings
        step = Step("evaluate", self._title("evaluate"))
        if not self._needs(step):
            return step
        self.res = None
        if s.steady_state is None:
            return step.skip(tr("api.measurement.no_intervals"))
        with capture(step):
            self.res = evaluate(self.rec, s.intervals(), self.evaluation_settings, self.roles, alignment=s.alignment,
                                name=self.name, z_fault_ohm=s.z_fault,
                                metadata=dict(campaign=s.campaign, site=getattr(self, "site", "")))
        res = self.res
        step.add_text(res.summary(), "plain")
        step.add_table("assessment_quantities", res.table("assessment_quantities"), tr("api.measurement.assessment"))
        if "harmonic_scaling" in res.tables:
            step.add_table("harmonic_scaling", res.table("harmonic_scaling"), tr("api.measurement.scaling"))
        step.add_table("plausibility", res.table("plausibility"), tr("api.measurement.plausibility"))
        if res.disturbances is not None and res.disturbances.found:
            step.add_table("steady_state_segments", res.table("steady_state_segments"),
                           tr("api.measurement.segments"))
        if not res.tables.get("saturation", pd.DataFrame()).empty:
            step.add_table("saturation", res.table("saturation"), tr("report.title_saturation"))
        step.data["res"] = res
        return step

    def voltages(self) -> Step:
        """Voltages before, during and after the fault."""
        from .. import interactive
        step = Step("voltages", self._title("voltages"))
        if not self._needs(step, evaluated=True):
            return step
        if "voltage" not in self.res.values:
            return step.skip(tr("api.measurement.no_voltages"))
        step.add_table("voltage_metrics", self.res.table("voltage_metrics"))
        step.add_figure("voltage_spectrum", _figure(interactive.voltage_spectrum, self.res))
        return step

    def fault_current(self) -> Step:
        """The fault current: harmonics per window, coil currents and the statistics over the steady state."""
        from .. import interactive
        step = Step("fault_current", self._title("fault_current"))
        if not self._needs(step, evaluated=True):
            return step
        if not self.res.roles.has("i_res"):
            return step.skip(tr("api.measurement.no_fault_current"))
        step.add_figure("window_spectrum", _figure(interactive.window_spectrum, self.res))
        step.add_figure("harmonics_time", _figure(interactive.harmonics_time, self.res))
        if not self.res.table("coil_currents").empty:
            step.add_table("coil_currents", self.res.table("coil_currents"))
        step.add_table("statistics", self.res.table("statistics"))
        return step

    def station(self) -> Step:
        """The station: earth potential rise, touch voltage, shield and PEN currents."""
        from .. import report
        step = Step("station", self._title("station"))
        if not self._needs(step, evaluated=True):
            return step
        for name in ("station_metrics", "station_voltages", "station_currents"):
            if name in self.res.tables and not self.res.tables[name].empty:
                step.add_table(name, self.res.tables[name], report.table_title(name))
        return step if step.items else step.skip(tr("api.measurement.no_station"))

    def station_frequency(self) -> Step:
        """The station per frequency: earth potential rise and touch voltage with the extrapolation to the limits,
        the PEN and shield currents and the LV network."""
        from .. import interactive, report
        step = Step("station_frequency", self._title("station_frequency"))
        if not self._needs(step, evaluated=True):
            return step
        res = self.res
        if res.tables.get("station_frequency", pd.DataFrame()).empty:
            return step.skip(tr("api.measurement.no_station"))
        step.add_table("station_frequency", res.table("station_frequency"), report.table_title("station_frequency"))
        if self.settings.limits:
            step.add_table("station_extrapolation", res.table("station_extrapolation"),
                           tr("api.measurement.extrapolation"))
        else:
            step.info(tr("api.measurement.no_limits"))
        step.add_figure("station_frequency", _figure(interactive.station_frequency, res),
                        tr("api.measurement.station_figure"))
        if not res.tables.get("station_currents_frequency", pd.DataFrame()).empty:
            step.add_table("station_currents_frequency", res.table("station_currents_frequency"),
                           tr("api.measurement.currents_frequency"))
        if not res.tables.get("station_lv_network", pd.DataFrame()).empty:
            step.add_table("station_lv_network", res.table("station_lv_network"), tr("api.measurement.lv_network"))
            step.add_table("station_lv_network_eff", res.table("station_lv_network_eff"))
            step.add_figure("lv_network", _figure(interactive.lv_network, res.table("station_lv_network")),
                            tr("api.measurement.lv_figure"))
        return step

    def earthing(self) -> Step:
        """The comparison with the earthing measurements in groundmeas and the reduction factor."""
        from .. import earthing, interactive, sites
        s = self.settings
        step = Step("earthing", self._title("earthing"))
        self.comparison = self.ratio = None
        self.reduction = self.reduction_eff = self.lv_check = self.lv_check_eff = pd.DataFrame()
        if not self._needs(step, evaluated=True):
            return step
        res = self.res
        if res.tables.get("station_frequency", pd.DataFrame()).empty:
            return step.skip(tr("api.measurement.no_station"))
        path = self.workspace.groundmeas_database(s.groundmeas_db)
        try:
            db = earthing.Database(str(path) if path else None)       # None: as configured for groundmeas
        except (FileNotFoundError, ValueError) as ex:
            return step.skip(tr("api.measurement.no_database", error=ex))
        try:
            with capture(step):
                try:
                    entry = sites.load(self.campaign_folder).for_site(getattr(self, "site", ""))
                except ValueError as ex:
                    entry = None
                    step.warning(str(ex))
                location = s.groundmeas_location or (entry.location if entry is not None and entry.location
                                                     else None) or earthing.location_from_site(self.site)
                choice = db.choose_location(location, exact_only=bool(s.groundmeas_location or (
                    entry is not None and entry.location)), preset='groundmeas_location = "{}"')
                location_db = choice["location"]
                if choice["note"]:
                    step.info(choice["note"])
                if location_db is None and len(choice["candidates"]):
                    step.add_table("locations", choice["candidates"], tr("api.measurement.similar_locations"))
                if s.groundmeas_measurements:
                    meas = db.measurements()[lambda d: d["measurement_id"].isin(list(s.groundmeas_measurements))]
                else:
                    meas = db.measurements(location=location_db) if location_db else db.measurements().iloc[0:0]
                meas = earthing.exclude_own(meas, s.campaign, self.name)
                step.add_table("measurements", meas, tr("api.measurement.groundmeas_measurements", db=db.path,
                                                        count=len(meas), location=location_db or "–",
                                                        searched=location))
                response = earthing.frequency_response(db, meas["measurement_id"])
                self.comparison, self.ratio = earthing.compare(res.table("station_frequency"), response,
                                                               measurement=self.name)
                if len(self.ratio):
                    step.add_table("earthing_ratio", self.ratio, tr("api.measurement.ratio"))
                if self.has_comparison:
                    step.add_figure("earthing_comparison", _figure(interactive.earthing_comparison, self.comparison,
                                                                   self.ratio), tr("api.measurement.comparison_figure"))
                else:
                    step.info(tr("api.measurement.no_match", location=location))
                self.reduction, self.reduction_eff = earthing.reduction_factor(
                    res, response, reference_current_A=s.reference_current, r_typical=s.r_typical)
                if len(self.reduction_eff) and s.r_typical is None:
                    step.info(tr("api.measurement.no_r_typical"))
                unset = [v for v, c in (("reference_current, limits", "reference_current_A"), ("u_tp", "U_Tp_V"),
                                        ("f_factor", "F_factor")) if len(self.reduction_eff)
                         and self.reduction_eff[c].isna().all()]
                if unset:
                    step.info(tr("api.measurement.relevance_not_set", names=", ".join(unset)))
                if len(self.reduction_eff):
                    step.add_table("reduction_factor_eff", self.reduction_eff, tr("api.measurement.reduction_factor"))
                    step.add_table("reduction_factor", self.reduction, tr("api.measurement.reduction_factor_order"))
                    step.add_figure("reduction_factor", _figure(interactive.reduction_factor, self.reduction,
                                                                self.reduction_eff))
                self.lv_check, self.lv_check_eff = earthing.check_lv_network(res, response)
                if len(self.lv_check):
                    step.add_table("lv_network_check_eff", self.lv_check_eff, tr("api.measurement.lv_check"))
                    step.add_table("lv_network_check", self.lv_check)
                    step.add_figure("lv_network_check", _figure(interactive.lv_network,
                                                                res.table("station_lv_network"), self.lv_check))
                for h in earthing.reduction_hints(self.reduction_eff, self.lv_check):
                    step.warning(h)
        finally:
            db.close()
        return step

    @property
    def has_comparison(self) -> bool:
        """True if groundmeas holds values that compare with the fault test."""
        from .. import earthing
        return self.comparison is not None and bool(self.comparison["source"].isin(
            [earthing.SOURCE_INJECTION, earthing.SOURCE_GROUNDMEAS_FAULT]).any())

    def transformer_node(self) -> Step:
        """The transformer node: power and impedance per harmonic before, during and after the fault."""
        from .. import report, transformer
        step = Step("transformer_node", self._title("transformer_node"))
        if not self._needs(step, evaluated=True):
            return step
        res = self.res
        if "transformer_node" not in res.tables:
            return step.skip(tr("api.measurement.no_transformer"))
        step.add_text(tr("api.measurement.transformer_summary", text=transformer.summary_text(res)))
        step.add_table("transformer_power", transformer.power_overview(res), tr("api.measurement.power"))
        if "transformer_impedance" in res.tables:
            zi = res.table("transformer_impedance")
            step.add_table("transformer_impedance", zi[zi["significant"]],
                           tr("api.measurement.significant", title=report.table_title("transformer_impedance")))
            step.add_figure("transformer_impedance", report.transformer_impedance(res))
        step.add_figure("transformer_power", report.transformer_power(res))
        return step

    # ------------------------------------------------------------------ 5 signal explorer
    def explorer(self) -> Step:
        """The signal explorer: the overview of all windows and the excerpts of the events
        (``data["times"]``); [`excerpt`][groundfault.api.Measurement.excerpt] shows one of them."""
        from .. import explorer
        step = Step("explorer", self._title("explorer"))
        if not self._needs(step):
            return step
        with capture(step):
            self.signal_explorer = explorer.explorer(self.rec, self.res, alignment=self.settings.alignment)
        step.add_figure("overview", _figure(self.signal_explorer.overview), tr("api.measurement.explorer_overview"))
        step.data.update(times=dict(self.signal_explorer.times), channels=list(self.signal_explorer.defaults))
        return step

    def excerpt(self, t0: float, t1: float, channels: Optional[Sequence[int]] = None) -> Step:
        """An excerpt of the signal explorer: instantaneous values, spectrum and characteristic values."""
        step = Step("excerpt", tr("api.measurement.title_excerpt", t0=t0, t1=t1))
        if self.signal_explorer is None:
            self.explorer()
        if self.signal_explorer is None:
            return step.skip(tr("api.measurement.not_open"))
        ex = self.signal_explorer
        step.add_figure("instantaneous", _figure(ex.instantaneous, t0, t1, channels),
                        tr("api.measurement.instantaneous"))
        step.add_figure("spectrum", _figure(ex.spectrum, t0, t1, channels), tr("api.measurement.spectrum"))
        step.add_table("excerpt", ex.table(t0, t1, channels), tr("api.measurement.excerpt_table"))
        return step

    # ------------------------------------------------------------------ 6 checks
    def checks(self) -> Step:
        """Network frequency, the RMS values of the recorder and the resonance curve."""
        from .. import interactive, report, rms
        from ..comtrade import open_recording
        s = self.settings
        step = Step("checks", self._title("checks"))
        self.trend = self.vcurve = None
        if not self._needs(step, evaluated=True):
            return step
        step.add_figure("frequency_diagnosis", _figure(interactive.frequency_diagnosis, self.rec, self.res),
                        tr("api.measurement.frequency_diagnosis"))
        path = self.campaign_folder / s.rms_file if s.rms_file else None
        if path is not None and not path.is_file():
            found = sorted(str(p.relative_to(self.campaign_folder)) for p in path.parent.glob("*.cfg")) \
                if path.parent.is_dir() else []
            step.warning(tr("api.measurement.rms_missing", path=s.rms_file, candidates=tr(
                "api.measurement.rms_candidates", files=", ".join(found)) if found else ""))
        elif path is not None:
            with capture(step):
                rec_rms = open_recording(str(path))
                self.corrections.apply(rec_rms)
            for h in self.corrections.hints:
                step.warning(h)
            step.add_table("rms_comparison", rms.compare_with_instantaneous(self.rec, rec_rms, s.steady_state),
                           tr("api.measurement.rms_compare"))
        if s.v_curve and self.res.roles.has("i_res"):
            self.trend = rms.fundamental_trend(self.rec, s.steady_state, self.res.roles)
            self.vcurve = vc = rms.v_curve(self.trend["t_s"], self.trend["IH1_A"])
            fit = "" if np.isnan(vc.I_min_fit) else tr("api.measurement.v_curve_fit", I=vc.I_min_fit)
            step.add_text(tr("api.measurement.v_curve", I=vc.I_min_measured, t=vc.t_min_s, fit=fit, note=vc.note),
                          "plain")
            step.add_table("fundamental_trend", self.trend)
            step.add_figure("v_curve", report.v_curve(self.trend["t_s"], self.trend["IH1_A"], vc, quantity="I_G"),
                            tr("api.measurement.v_curve_figure"))
        return step

    # ------------------------------------------------------------------ 7 export
    def export(self) -> Step:
        """Write the result file, the tables, the figures and the signal explorer, and note the intervals in the
        register of the work folder."""
        from .. import explorer, interactive, register, report
        s, ws, res = self.settings, self.workspace, self.res
        step = Step("export", self._title("export"))
        if not self._needs(step, evaluated=True):
            return step
        lay, name = ws.layout, self.name
        results = self.campaign_folder / lay.results / name
        figures_folder = self.campaign_folder / lay.figures / name
        with capture(step):
            path = res.save_json(lay.result_path(self.campaign_folder, name))
            tables = dict(res.tables)
            if self.has_comparison:
                tables.update(earthing_comparison=self.comparison, earthing_ratio=self.ratio)
            tables.update({n: df for n, df in (("reduction_factor", self.reduction),
                                               ("reduction_factor_eff", self.reduction_eff),
                                               ("lv_network_check", self.lv_check),
                                               ("lv_network_check_eff", self.lv_check_eff)) if len(df)})
            written = report.export_tables(tables, str(results / ("tables" if lay.language == "en" else "tabellen")),
                                           prefix=name + "_", formats=("csv", "md"))
            figures = report.all_figures(res, str(figures_folder), rec=self.rec, prefix=name + "_",
                                         formats=s.export_formats)
            if self.vcurve is not None:
                figures += report.save(report.v_curve(self.trend["t_s"], self.trend["IH1_A"], self.vcurve,
                                                      quantity="I_G"),
                                       str(figures_folder / (name + "_v_curve")), s.export_formats, close=True)
            extra = {}
            if not res.tables.get("station_frequency", pd.DataFrame()).empty:
                extra[tr("api.measurement.station_figure")] = _figure(interactive.station_frequency, res)
            if self.has_comparison:
                figures += report.save(report.earthing_comparison(self.comparison, self.ratio),
                                       str(figures_folder / (name + "_earthing_comparison")), s.export_formats,
                                       close=True)
                extra[tr("api.measurement.comparison_figure")] = _figure(interactive.earthing_comparison,
                                                                         self.comparison, self.ratio)
            if len(self.reduction_eff):
                figures += report.save(report.reduction_factor(self.reduction, self.reduction_eff),
                                       str(figures_folder / (name + "_reduction_factor")), s.export_formats,
                                       close=True)
                extra[tr("api.measurement.reduction_factor_order")] = _figure(
                    interactive.reduction_factor, self.reduction, self.reduction_eff)
            if not res.tables.get("station_lv_network", pd.DataFrame()).empty:
                if len(self.lv_check):
                    figures += report.save(report.lv_network(res.table("station_lv_network"), self.lv_check),
                                           str(figures_folder / (name + "_lv_network_injection")), s.export_formats,
                                           close=True)
                extra[tr("api.measurement.lv_figure")] = _figure(
                    interactive.lv_network, res.table("station_lv_network"), self.lv_check if len(self.lv_check)
                    else None)
            files = [path] + list(written) + list(figures)
            if s.explorer_html:
                try:
                    html = explorer.explorer_html(self.rec, str(figures_folder / (name + "_explorer.html")), res,
                                                  figures={k: v for k, v in extra.items() if v is not None},
                                                  alignment=s.alignment)
                    files.append(html)
                    step.add_text(tr("api.measurement.explorer_html", path=Path(html).relative_to(ws.folder)),
                                  "plain")
                except ImportError:
                    pass
        if s.record_intervals and s.demo:
            step.info(tr("api.measurement.register_demo"))
        elif s.record_intervals:
            args = (str(ws.folder), str(self.cfg.relative_to(ws.folder)), s.steady_state, s.pre_fault, s.post_fault,
                    s.z_fault)
            ok = register.record_intervals(*args)
            if not ok:
                register.write_register(str(ws.folder))
                ok = register.record_intervals(*args)
            (step.success if ok else step.warning)(tr("api.measurement.register_updated" if ok
                                                      else "api.measurement.register_missing"))
        step.success(tr("api.measurement.result_file", path=Path(path).relative_to(ws.folder)))
        step.add_text(tr("api.measurement.files_written", tables=len(written), figures=len(figures)), "plain")
        step.files = [str(f) for f in files]
        return step

    def groundmeas_export(self) -> Step:
        """Plan (dry run) or carry out the entry of this measurement in groundmeas (``groundmeas_export``)."""
        from .. import earthing
        s = self.settings
        step = Step("groundmeas_export", self._title("groundmeas_export"))
        self.plan = None
        if not self._needs(step, evaluated=True):
            return step
        path = self.workspace.groundmeas_database(s.groundmeas_db)
        try:
            with capture(step):
                plan = earthing.export_to_groundmeas(
                    self.res, self.campaign_folder, str(path) if path else None, location=s.groundmeas_location,
                    write=bool(s.groundmeas_export), existing="replace" if s.groundmeas_export == "replace" else "skip",
                    uncertain_mode=s.groundmeas_uncertain, description=s.groundmeas_description,
                    timezone=s.groundmeas_timezone, timestamp=s.groundmeas_timestamp, units=s.groundmeas_units)
        except (FileNotFoundError, ValueError) as ex:
            return step.skip(tr("api.measurement.groundmeas_impossible", error=ex))
        for h in plan["hints"]:
            step.info(h)
        for w in plan["warnings"]:
            step.warning(tr("api.measurement.check_before", warning=w))
        step.add_table("plan_overview", earthing.plan_overview({self.name: plan}), tr("api.measurement.plan_overview"))
        if plan["written"]:
            step.success(tr("api.measurement.entered", action=tr("api.measurement.renewed" if plan.get("renewed")
                                                                 else "api.measurement.entered_new"),
                            id=plan["measurement_id"], location=plan["location"], location_id=plan["location_id"],
                            backup=plan["backup"]))
        elif not plan["writable"]:
            step.info(tr("api.measurement.not_entered", reason="; ".join(plan["reasons"]) or plan.get("reason", "")))
        else:
            step.add_text(tr("api.measurement.dry_run"))
        step.add_text(tr("api.measurement.description", text=plan["measurement"]["description"]), "plain")
        step.add_table("plan_items", earthing.plan_items(plan), tr("api.measurement.plan_items"))
        step.data["plan"] = self.plan = plan
        return step

    # ------------------------------------------------------------------ all steps
    def step(self, key: str) -> Step:
        """Run the step ``key`` (one of [`MEASUREMENT_STEPS`][groundfault.api.MEASUREMENT_STEPS])."""
        if key not in MEASUREMENT_STEPS:
            raise ValueError("step %r (known: %s)" % (key, ", ".join(MEASUREMENT_STEPS)))
        return getattr(self, "assess_pq" if key == "pq" else key)()

    def run(self, steps: Sequence[str] = MEASUREMENT_STEPS[:10]) -> List[Step]:
        """Run several steps in order (default: from opening the file to the transformer node)."""
        return [self.step(k) for k in steps]
