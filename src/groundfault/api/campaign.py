# -*- coding: utf-8 -*-
"""Workflow "evaluate a campaign": the steps of the notebook ``evaluate_campaign`` (``Kampagne_auswerten``).

[`CampaignSettings`][groundfault.api.CampaignSettings] holds what section 1 of the notebook sets, under the names of
its variables in lower case; [`Campaign`][groundfault.api.Campaign] carries out the sections one by one, each as a
[`Step`][groundfault.api.Step]: the result files and their consistency, the equivalent sources with their checks, the
PQ measurement, the residual current at the earthing impedance, the stations, the export, the entries in groundmeas
and the Word report.

Examples
--------
>>> import tempfile
>>> from groundfault.api import Campaign, CampaignSettings, Workspace, demo_measurements
>>> ws = Workspace.demo(tempfile.mkdtemp())
>>> c = Campaign(ws, CampaignSettings(demo=True, measurements=demo_measurements("en"), z_e=2.5))
>>> [s.ok for s in c.run(("load", "equivalent_source"))]
[True, True]
>>> sorted(c.results)[0]
'Measurement 1 (SUB 2.5 Ω)'
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from .. import i18n, legacy
from ..i18n import tr
from .core import Step, WorkflowSettings, assess_pq, capture, interactive_figure
from .workspace import DEMO_CAMPAIGN, DEMO_DATABASE, Workspace

__all__ = ["CampaignSettings", "Campaign", "CAMPAIGN_STEPS", "demo_measurements", "measurements_from_results"]

CAMPAIGN_STEPS = ("load", "equivalent_source", "checks", "pq", "residual_current", "pq_scaling", "stations",
                  "export", "groundmeas_export", "report")
"""Steps of [`Campaign`][groundfault.api.Campaign] in the order of the notebook."""

MEASUREMENT_KEYS = ("name", "measurement", "Z", "location", "description", "timestamp")
"""Keys of an entry of ``measurements`` (as in the notebook)."""

RESISTIVE_KEYS = ("U_thd95_V", "from_ll", "R_E_max", "R1_km", "R0_km", "r", "I_res_max")
"""Keys of ``resistive`` (the data of your network for the resistive approach)."""

i18n.register({
    "api.campaign.title_load": {"en": "Load the results – overview and consistency",
                                "de": "Ergebnisse laden – Übersicht und Konsistenz"},
    "api.campaign.title_equivalent_source": {
        "en": "Equivalent-source method (active two-terminal equivalent per harmonic)",
        "de": "Ersatzquellenverfahren (aktiver Zweipol je Harmonische)"},
    "api.campaign.title_checks": {
        "en": "Checks: pairwise solution, forecast per measurement, jackknife, Monte Carlo",
        "de": "Kontrollen: Lösung je Versuchspaar, Prognose je Messung, Jackknife, Monte Carlo"},
    "api.campaign.title_pq": {"en": "Power-quality measurement of the busbar (PQ)",
                              "de": "Netzqualitätsmessung der Sammelschiene (PQ)"},
    "api.campaign.title_residual_current": {
        "en": "Residual current at the earthing impedance and resistive approach",
        "de": "Erdschlussreststrom an der Erdungsimpedanz und resistiver Ansatz"},
    "api.campaign.title_pq_scaling": {"en": "PQ scaling at Z_E: per order, as a time series and with the THD",
                                      "de": "PQ-Skalierung an Z_E: je Ordnung, als Zeitreihe und mit dem THD"},
    "api.campaign.title_stations": {
        "en": "Stations: earth potential rise and touch voltage per frequency, earthing measurement (groundmeas)",
        "de": "Stationen: Erdungs- und Berührungsspannung je Frequenz, Erdungsmessung (groundmeas)"},
    "api.campaign.title_export": {"en": "Export the report tables and figures",
                                  "de": "Berichtstabellen und Abbildungen exportieren"},
    "api.campaign.title_groundmeas_export": {"en": "groundmeas: enter the measurements of the campaign",
                                             "de": "groundmeas: Messungen der Kampagne eintragen"},
    "api.campaign.title_report": {"en": "Report (Word)", "de": "Bericht (Word)"},
    "api.campaign.not_loaded": {"en": "Load the results first (step “load”).",
                                "de": "Zuerst die Ergebnisse laden (Schritt „Laden“)."},
    "api.campaign.no_measurements": {"en": "No measurements given (measurements).",
                                     "de": "Keine Messungen angegeben (measurements)."},
    "api.campaign.none_loaded": {"en": "None of the measurements has a result yet – evaluate them first.",
                                 "de": "Noch keine der Messungen hat ein Ergebnis – zuerst auswerten."},
    "api.campaign.missing": {"en": "missing: {path} → evaluate it first (evaluate one measurement)",
                             "de": "fehlt: {path} → zuerst auswerten (Messung auswerten)"},
    "api.campaign.overview": {"en": "Overview of the measurements", "de": "Übersicht der Messungen"},
    "api.campaign.consistency": {"en": "Consistency between the measurements",
                                 "de": "Konsistenz zwischen den Messungen"},
    "api.campaign.measured_source": {"en": "measured source", "de": "gemessene Quelle"},
    "api.campaign.fitted_source": {"en": "fitted source", "de": "geschätzte Quelle"},
    "api.campaign.one_impedance": {
        "en": "One additional impedance only: the fitted source needs two – result with the measured source.",
        "de": "Nur eine Zusatzimpedanz: die geschätzte Quelle braucht zwei – Ergebnis mit der gemessenen Quelle."},
    "api.campaign.no_series": {
        "en": "The equivalent-source method needs at least one substation measurement with its additional impedance "
              "Z (the fitted source two different ones).",
        "de": "Für das Ersatzquellenverfahren ist mindestens eine UW-Messung mit ihrer Zusatzimpedanz Z nötig (für "
              "die geschätzte Quelle zwei verschiedene)."},
    "api.campaign.measurements_table": {"en": "Tests of the series", "de": "Versuche der Reihe"},
    "api.campaign.level": {
        "en": "Source level before/after the fault (drift within one measurement = quality of the normalization)",
        "de": "Quellenpegel vor/nach dem Fehler (Drift innerhalb einer Messung = Güte der Normierung)"},
    "api.campaign.fitted_table": {"en": "Fitted source: two-terminal equivalents per order (Thevenin check ≈ 1∠0°)",
                                  "de": "Geschätzte Quelle: Zweipol-Parameter je Ordnung (Thevenin-Kontrolle ≈ 1∠0°)"},
    "api.campaign.order_hint": {"en": "harmonic {m}: {hint}", "de": "{m}. Harmonische: {hint}"},
    "api.campaign.single_tests": {
        "en": "Measured source – U_q = pre-fault voltage of the faulted phase; Z_q of every single test (the spread "
              "is the change of the network between the tests)",
        "de": "Gemessene Quelle – U_q = Vorfehlerspannung des Fehlerleiters; Z_q jedes einzelnen Versuchs (die "
              "Streuung ist die Änderung des Netzes zwischen den Versuchen)"},
    "api.campaign.measured_table": {"en": "Measured source of the series", "de": "Gemessene Quelle der Reihe"},
    "api.campaign.compare_sources": {
        "en": "Measured against fitted source – current per order and I_RES within and beyond the tested range "
              "(interpolation = within the tested additional impedances)",
        "de": "Gemessene gegen geschätzte Quelle – Strom je Ordnung und I_RES im Messbereich und darüber hinaus "
              "(Interpolation = im Bereich der Zusatzimpedanzen der Versuche)"},
    "api.campaign.pairwise": {"en": "Fitted source: solution of every pair of tests",
                              "de": "Geschätzte Quelle: Lösung aus je zwei Versuchen"},
    "api.campaign.forecast": {"en": "Result ({source}): model against measurement per test",
                              "de": "Ergebnis ({source}): Modell gegen Messung je Versuch"},
    "api.campaign.loo": {
        "en": "Leave-one-out: every test from the model of the other tests (a large deviation: the network or the "
              "sources changed between the tests)",
        "de": "Leave-one-out: jeder Versuch aus dem Modell der übrigen (große Abweichung: Netz oder Quellen haben "
              "sich zwischen den Versuchen geändert)"},
    "api.campaign.loo_outside": {
        "en": "Leave-one-out: {bad} of {count} values outside the permissible deviation ({limits}) – a hint that the "
              "network or the sources changed between the tests",
        "de": "Leave-one-out: {bad} von {count} Werten außerhalb der zulässigen Abweichung ({limits}) – ein Hinweis "
              "auf eine Änderung von Netz oder Quellen zwischen den Versuchen"},
    "api.campaign.jackknife": {"en": "Jackknife at Z_E = {z:g} Ω", "de": "Jackknife an Z_E = {z:g} Ω"},
    "api.campaign.check_table": {
        "en": "Residual current at the measured impedances – model (with the level and I_G of each measurement, "
              "rest = orders not fitted) against the measured true RMS value",
        "de": "Reststrom an den Messimpedanzen – Modell (mit Pegel und I_G der jeweiligen Messung, Rest = nicht "
              "gefittete Ordnungen) gegen den gemessenen Echt-Effektivwert"},
    "api.campaign.no_ze_checks": {
        "en": "Jackknife and Monte Carlo at Z_E skipped – Z_E is not set (z_e).",
        "de": "Jackknife und Monte Carlo an Z_E übersprungen – Z_E ist nicht gesetzt (z_e)."},
    "api.campaign.monte_carlo": {
        "en": "Monte Carlo (1 %/0.5° current, 2 % Z, model residual): I_RES(Z_E = {z:g} Ω) P5 … P95 = {p5:.1f} … "
              "{p95:.1f} A (median {p50:.1f} A)",
        "de": "Monte Carlo (1 %/0,5° Strom, 2 % Z, Modellresiduum): I_RES(Z_E = {z:g} Ω) P5 … P95 = {p5:.1f} … "
              "{p95:.1f} A (Median {p50:.1f} A)"},
    "api.campaign.within": {"en": "Z_E lies within the measured range {a:.1f} … {b:.1f} Ω",
                            "de": "Z_E liegt innerhalb des Messbereichs {a:.1f} … {b:.1f} Ω"},
    "api.campaign.outside": {"en": "Z_E lies OUTSIDE the measured range {a:.1f} … {b:.1f} Ω (extrapolation)",
                             "de": "Z_E liegt AUSSERHALB des Messbereichs {a:.1f} … {b:.1f} Ω (Extrapolation)"},
    "api.campaign.source_fit": {"en": "Equivalent sources: current per order over the additional impedance",
                                "de": "Ersatzquellen: Strom je Ordnung über der Zusatzimpedanz"},
    "api.campaign.no_main": {"en": "The equivalent sources are missing (step “equivalent_source”).",
                             "de": "Die Ersatzquellen fehlen (Schritt „Ersatzquellen“)."},
    "api.campaign.no_pq": {"en": "No PQ measurement (pq_files) – u95/thd95_percent are used if set.",
                           "de": "Keine PQ-Messung (pq_files) – u95/thd95_percent, falls gesetzt."},
    "api.campaign.pq_quantiles": {"en": "Quantiles per order", "de": "Quantile je Ordnung"},
    "api.campaign.pq_summary": {"en": "Characteristic values of the PQ measurement",
                                "de": "Kennwerte der PQ-Messung"},
    "api.campaign.pq_resistive": {
        "en": "Resistive approach: U_thd95_V = {u:.1f} V (quantile of the harmonic voltage line-to-line × {f:g})",
        "de": "Resistiver Ansatz: U_thd95_V = {u:.1f} V (Quantil der Oberschwingungsspannung Leiter-Leiter × {f:g})"},
    "api.campaign.pq_invalid": {
        "en": "The PQ measurement is not valid for the assessment (gapless values shorter than every duration of "
              "pq_factors) – nothing is scaled with it; u95/thd95_percent of the settings stay.",
        "de": "Die PQ-Messung ist für die Bewertung nicht gültig (lückenlose Werte kürzer als jede Dauer von "
              "pq_factors) – mit ihr wird nichts skaliert; u95/thd95_percent der Einstellungen bleiben."},
    "api.campaign.pq_tests": {
        "en": "Fault tests in the distribution of the PQ measurement – share of the 10-min values below the "
              "pre-fault voltage of the test (largest loop or phase) over the whole measurement and in its time "
              "window (only right with synchronised clocks); factor_to_test = quantile/level of the test",
        "de": "Erdschlussversuche in der Verteilung der PQ-Messung – Anteil der 10-min-Werte unter der "
              "Vorfehlerspannung des Versuchs (größte Schleife bzw. größter Leiter) über die ganze Messung und im "
              "Zeitfenster des Versuchs (nur bei synchronisierten Uhren aussagekräftig); Faktor_zu_Versuch = "
              "Quantil/Pegel des Versuchs"},
    "api.campaign.pq_series": {"en": "10-min values over the period", "de": "10-min-Werte über den Zeitraum"},
    "api.campaign.pq_duration": {"en": "Duration curve with the levels of the tests",
                                 "de": "Dauerlinie mit den Pegeln der Versuche"},
    "api.campaign.pq_profile": {"en": "Weekly profile", "de": "Wochengang"},
    "api.campaign.thd_series": {"en": "THD of the series (mean before/after, largest loop): {thd:.2f} %",
                                "de": "THD der Messreihe (Mittel vor/nach, max. Schleife): {thd:.2f} %"},
    "api.campaign.no_ze": {
        "en": "Residual current at Z_E skipped – Z_E is not set (z_e); the figure shows I_RES over Z_E.",
        "de": "Reststrom an Z_E übersprungen – Z_E ist nicht gesetzt (z_e); das Diagramm zeigt I_RES über Z_E."},
    "api.campaign.ires": {
        "en": "{source}: I_G = {ig:.2f} A | I_H(Z_E) = {ih:.2f} A (rest {rest:.2f} A) | I_RES(Z_E = {z:g} Ω) = "
              "{ires:.2f} A",
        "de": "{source}: I_G = {ig:.2f} A | I_H(Z_E) = {ih:.2f} A (davon Rest {rest:.2f} A) | I_RES(Z_E = {z:g} Ω) "
              "= {ires:.2f} A"},
    "api.campaign.ires_margin": {"en": " | with the measurement-uncertainty margin: {ires:.2f} A",
                                 "de": " | mit Messunsicherheitszuschlag: {ires:.2f} A"},
    "api.campaign.scaled": {"en": "scaled: I_H = {ih:.2f} A → I_RES = {ires:.2f} A",
                            "de": "skaliert: I_H = {ih:.2f} A → I_RES = {ires:.2f} A"},
    "api.campaign.scaled_margin": {"en": " (with the margin: {ires:.2f} A)", "de": " (mit Zuschlag: {ires:.2f} A)"},
    "api.campaign.not_scaled": {
        "en": " | not scaled: zero sequence {zero:.2f} A, even orders {even:.2f} A, without an order {other:.2f} A",
        "de": " | nicht skaliert: Nullsystem {zero:.2f} A, gerade Ordnungen {even:.2f} A, ohne Ordnung "
              "{other:.2f} A"},
    "api.campaign.per_order": {
        "en": "Result per order at Z_E = {z:g} Ω – the orders of the model at Z_E, the remainder of the test {test} "
              "(the largest one); rule: own voltage (positive/negative sequence, quantile/level of the tests × "
              "factor), THD (without their own value), as measured (zero sequence, even orders)",
        "de": "Ergebnis je Ordnung an Z_E = {z:g} Ω – die Ordnungen des Modells an Z_E, der Rest des Versuchs {test} "
              "(der größte); Regel: eigene Spannung (Mit-/Gegensystem, Quantil/Pegel der Versuche × Faktor), THD "
              "(ohne eigenen Wert), wie gemessen (Nullsystem, gerade Ordnungen)"},
    "api.campaign.comparison": {"en": "comparison {source}: I_H(Z_E) = {ih:.2f} A | I_RES(Z_E) = {ires:.2f} A",
                                "de": "Vergleich {source}: I_H(Z_E) = {ih:.2f} A | I_RES(Z_E) = {ires:.2f} A"},
    "api.campaign.comparison_scaled": {"en": " | scaled: I_RES = {ires:.2f} A",
                                       "de": " | skaliert: I_RES = {ires:.2f} A"},
    "api.campaign.no_limits": {
        "en": "No limit lines in the figures I_RES(Z_E) – the limits are not set (limits).",
        "de": "Keine Grenzwertlinien in den Diagrammen I_RES(Z_E) – die Grenzwerte sind nicht gesetzt (limits)."},
    "api.campaign.ires_ze": {"en": "Residual current over the earthing impedance",
                             "de": "Erdschlussreststrom über der Erdungsimpedanz"},
    "api.campaign.resistive_skipped": {"en": "Resistive approach skipped – not set: {names}",
                                       "de": "Resistiver Ansatz übersprungen – nicht gesetzt: {names}"},
    "api.campaign.resistive": {"en": "Resistive approach", "de": "Resistiver Ansatz"},
    "api.campaign.pq_at_ze": {
        "en": "Residual current at Z_E = {z:g} Ω with the PQ measurement (quantile {q:g}, factor {f:g}; assessed = "
              "with uncertainty_i and uncertainty_u)",
        "de": "Erdschlussreststrom an Z_E = {z:g} Ω mit der PQ-Messung (Quantil {q:g}, Faktor {f:g}; Bewertung = "
              "mit uncertainty_i und uncertainty_u)"},
    "api.campaign.above": {"en": "I_RES above {limit:g} A: {methods}", "de": "I_RES über {limit:g} A: {methods}"},
    "api.campaign.no_pq_scaling_invalid": {
        "en": "No PQ scaling at Z_E – the PQ measurement is not valid for the assessment (step “pq”).",
        "de": "Keine PQ-Skalierung an Z_E – die PQ-Messung ist für die Bewertung nicht gültig (Schritt „PQ“)."},
    "api.campaign.no_pq_scaling": {
        "en": "No comparison at Z_E – Z_E, the equivalent sources or a scaling are missing.",
        "de": "Kein Vergleich an Z_E – Z_E, die Ersatzquellen oder eine Skalierung fehlen."},
    "api.campaign.no_r_typical": {"en": "No classification of r at 50 Hz – r_typical is not set.",
                                  "de": "Keine Einordnung von r bei 50 Hz – r_typical ist nicht gesetzt."},
    "api.campaign.no_database": {"en": "groundmeas database not available: {error}",
                                 "de": "groundmeas-Datenbank nicht verfügbar: {error}"},
    "api.campaign.no_station": {"en": "No station measurement with an evaluation per frequency.",
                                "de": "Keine Stationsmessung mit frequenzselektiver Auswertung."},
    "api.campaign.lv_network": {"en": "LV network – current I_LV and Z_E,LV = ΔU_E/I_LV (per frequency and RMS value)",
                                "de": "Ortsnetz – Strom I_ON und Z_E,Ortsnetz = ΔU_E/I_ON (je Frequenz und effektiv)"},
    "api.campaign.groundmeas": {"en": "groundmeas: location “{location}”, measurements {ids}",
                                "de": "groundmeas: Ort „{location}“, Messungen {ids}"},
    "api.campaign.relevance_not_set": {
        "en": "{name}: relevance of the deviation for the assessment not determined – neither set nor stored in the "
              "result file: {names}",
        "de": "{name}: Bedeutung der Abweichung für die Bewertung nicht bestimmt – weder gesetzt noch in der "
              "Ergebnisdatei gespeichert: {names}"},
    "api.campaign.reduction": {"en": "Reduction factor (RMS value and per harmonic)",
                               "de": "Reduktionsfaktor (effektiv und je Harmonische)"},
    "api.campaign.lv_check": {"en": "LV network ↔ earthing measurement", "de": "Ortsnetz ↔ Erdungsmessung"},
    "api.campaign.station_figure": {"en": "{name}: earth potential rise and touch voltage per frequency",
                                    "de": "{name}: Erdungs- und Berührungsspannung je Frequenz"},
    "api.campaign.files_written": {"en": "{tables} table files in {out} · {figures} figure files in {fig}",
                                   "de": "{tables} Tabellen-Dateien in {out} · {figures} Abbildungsdateien in {fig}"},
    "api.campaign.entered": {"en": "entered – backup copy: {backup} – now set groundmeas_export back to False.",
                             "de": "eingetragen – Sicherungskopie: {backup} – jetzt groundmeas_export wieder auf False "
                                   "stellen."},
    "api.campaign.dry_run": {
        "en": "Dry run – enter with groundmeas_export = True (the values per measurement in step.data[\"plans\"]).",
        "de": "Trockenlauf – eintragen mit groundmeas_export = True (die Werte je Messung in step.data[\"plans\"])."},
    "api.campaign.sites": {"en": "Sites file {path}", "de": "Messorte-Datei {path}"},
    "api.campaign.no_report": {"en": "No report – report is None.", "de": "Kein Bericht – report ist None."},
    "api.campaign.no_docx": {"en": "No report – python-docx is missing: pip install 'groundfault[export]'",
                             "de": "Kein Bericht – python-docx fehlt: pip install 'groundfault[export]'"},
    "api.campaign.report": {"en": "report: {path}{pdf}", "de": "Bericht: {path}{pdf}"},
    "api.campaign.report_basis": {"en": "assessment with {basis} · {figures} figures",
                                  "de": "Bewertung mit {basis} · {figures} Abbildungen"},
    "api.campaign.placeholder": {"en": "to fill in Word: {text}", "de": "in Word zu füllen: {text}"},
    "api.campaign.demo_name": {"en": "Measurement {n} ({what})", "de": "Messung {n} ({what})"},
})


def demo_measurements(language: Optional[str] = None) -> List[Dict[str, Any]]:
    """The measurements of the demo campaign as in the notebook (names in ``language``, files of its layout).

    Examples
    --------
    >>> [m["Z"] for m in demo_measurements("en")]
    [2.5, 5.0, 0.0, None]
    """
    lang = i18n.normalize_language(language)
    sub = "UW" if lang == "de" else "SUB"
    rows = [(2.5, "2_5"), (5.0, "5"), (0.0, "0")]
    out = [dict(name=tr("api.campaign.demo_name", lang, n=k + 1, what=i18n.format_text("%s {:g} Ω" % sub, z,
                                                                                         lang=lang)),
                measurement="%s_%s_10_000kHz" % (sub, tag), Z=z) for k, (z, tag) in enumerate(rows)]
    out.append(dict(name=tr("api.campaign.demo_name", lang, n=4, what="Station"),
                    measurement="Station_Elm_Road_10_000kHz", Z=None))
    return out


def measurements_from_results(workspace: Workspace, campaign: str) -> List[Dict[str, Any]]:
    """One entry of ``measurements`` per result file of the campaign: named like the file, with the additional
    impedance that the evaluation stored (``Z_fault``; None for a station or a measurement without one)."""
    from ..evaluation import load_result
    out = []
    for path in workspace.result_files(campaign):
        name = path.name[:-len(workspace.layout.result_suffix)]
        try:
            z = load_result(str(path)).values.get("Z_fault")
        except (OSError, ValueError, KeyError):
            z = None
        out.append(dict(name=name, measurement=name, Z=None if z is None or not np.isfinite(z) else float(z)))
    return out


@dataclass
class CampaignSettings(WorkflowSettings):
    """What section 1 of the notebook sets, under the names of its variables in lower case.

    Limits, margins, factors and the earthing impedance stay the user's: unset, the parts that need them are
    skipped with a hint.

    Attributes
    ----------
    campaign : str
        Folder in the campaigns folder.
    demo : bool
        Create the demo campaign and evaluate its recordings if the result files are missing.
    measurements : list of dict
        ``name``, ``measurement`` (the result file without its suffix), ``Z`` (additional impedance in Ω; None: not in
        the equivalent-source method) and optionally ``location``, ``description``, ``timestamp`` – in the order of
        the columns of the report tables.
    orders, normalization, level, method, source, source_impedance, source_voltage, source_form
        The equivalent-source method (see [`groundfault.equivalent_source`]).
    z_e : float, optional
        Earthing impedance in Ω at which I_RES is computed.
    z_e_max : float
        End of the axis of the figure I_RES(Z_E).
    ig_choice : str or float
        Fundamental component: ``"max"``, ``"median"`` or a number in A.
    u95, u95_reference, thd95_percent
        Scaling to the quantile of a PQ measurement given by hand (replaced by ``pq_files``).
    pq_files, pq_timezone, pq_quantile, pq_safety_factor, pq_factors
        The PQ measurement of the busbar.
    limits, u_tp, f_factor, reference_current, uncertainty_i, uncertainty_u, loo_limit_pct, loo_limit_a, r_typical
        Limits, margins and factors – defined by you.
    groundmeas_db, groundmeas_export, groundmeas_uncertain, groundmeas_units
        The earthing measurements in groundmeas and the entries of the campaign (``groundmeas_db`` relative to the
        work folder or absolute; default: the database of the work folder, without one the database configured for
        groundmeas – ``GROUNDMEAS_DB`` or ``~/.config/groundmeas/config.json``).
    resistive : dict
        The data of your network for the resistive approach (keys in ``RESISTIVE_KEYS``).
    export_formats : tuple of str
        Formats of the exported figures.
    report, photos, report_template, report_styles, report_pdf
        The Word report (``report`` None: no report).
    """

    campaign: str = DEMO_CAMPAIGN
    demo: bool = False
    measurements: List[Dict[str, Any]] = field(default_factory=list)
    orders: Union[str, Sequence[int]] = "auto"
    normalization: Optional[Literal["complex", "magnitude"]] = "complex"
    level: Literal["mean", "pre_fault", "post_fault"] = "mean"
    method: Literal["equation_error", "output_error"] = "equation_error"
    source: Literal["measured", "fitted"] = "measured"
    source_impedance: Literal["median", "smallest"] = "median"
    source_voltage: Literal["sequence", "phase"] = "sequence"
    source_form: Literal["complex", "magnitude"] = "complex"
    z_e: Optional[float] = None
    z_e_max: float = 10.0
    ig_choice: Union[str, float] = "max"
    u95: Optional[Mapping[int, float]] = None
    u95_reference: Literal["LL", "seq"] = "LL"
    thd95_percent: Optional[float] = None
    pq_files: Tuple[str, ...] = ()
    pq_timezone: Optional[str] = None
    pq_quantile: float = 0.95
    limits: Tuple[float, ...] = ()
    u_tp: Optional[float] = None
    f_factor: Optional[float] = None
    reference_current: Optional[float] = None
    uncertainty_i: float = 0.0
    uncertainty_u: float = 0.0
    loo_limit_pct: Optional[float] = None
    loo_limit_a: Optional[float] = None
    pq_safety_factor: float = 1.0
    pq_factors: Optional[Mapping[float, float]] = None
    r_typical: Optional[Tuple[float, float]] = None
    groundmeas_db: Optional[str] = None
    groundmeas_export: Union[bool, Literal["replace"]] = False
    groundmeas_uncertain: Literal["mark", "omit"] = "mark"
    groundmeas_units: Literal["suitable", "base"] = "suitable"
    resistive: Dict[str, Any] = field(default_factory=lambda: dict(U_thd95_V=None, from_ll=True, R_E_max=None,
                                                                   R1_km=None, R0_km=None, r=1.0, I_res_max=None))
    export_formats: Tuple[str, ...] = ("pdf", "svg", "png")
    report: Optional[Dict[str, Any]] = None
    photos: Dict[str, str] = field(default_factory=dict)
    report_template: Optional[str] = None
    report_styles: Optional[Dict[str, str]] = None
    report_pdf: bool = False

    def __post_init__(self) -> None:
        super().__post_init__()
        if isinstance(self.ig_choice, str):                   # or a number in A
            legacy.check_option("ig_choice", self.ig_choice, ("max", "median"))
        for m in self.measurements:                           # known keys only (a misspelt key would be ignored)
            legacy.check_keys("measurements", m, MEASUREMENT_KEYS)
        legacy.check_keys("resistive", self.resistive, RESISTIVE_KEYS)

    @classmethod
    def demo_values(cls, layout: Any = "en", **changes: Any) -> "CampaignSettings":
        """The demo of the notebook in the folder layout ``layout``: the four measurements of the demo campaign, the
        earthing impedance, the PQ export of the busbar, the demo database of groundmeas in the work folder and the
        title page of the report (invented names) – a start for your own."""
        from ..layout import get_layout
        lay = get_layout(layout)
        if lay.language == "en":
            pq_name, report = "SUB_PQ_export.csv", dict(
                network="20 kV network of the demo substation", authors=["Demo author"], expansion=True,
                places={"SUB": "Demo substation", "Station_Elm_Road": "Station Elm Road"})
        else:
            pq_name, report = "UW_PQ_Export.csv", dict(
                network="20-kV-Netz des Demo-Umspannwerks", authors=["Demo-Bearbeitung"], expansion=True,
                places={"UW": "Demo-Umspannwerk", "Station_Elm_Road": "Station Elm Road"})
        values = dict(demo=True, measurements=demo_measurements(lay.language), z_e=2.5,
                      pq_files=("/".join((lay.raw, "PQ", pq_name)),), report=report, groundmeas_db=DEMO_DATABASE)
        values.update(changes)
        return cls(**values)


class Campaign:
    """The evaluation of a campaign, step by step as in the notebook.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    settings : CampaignSettings
        What section 1 of the notebook sets.

    Attributes
    ----------
    results : dict
        The loaded results by the name of the measurement.
    series, measured, main, other
        The fitted and the measured equivalent source, the result (``source``) and the comparison.
    loo, mc
        Leave-one-out and Monte Carlo of the result at Z_E.
    pq, pq_levels, pq_comparison
        The PQ assessment, the pre-fault levels of the tests and their place in its distribution.
    u95, u95_reference, thd95_percent, pq_safety_factor, resistive
        The scaling inputs: those of the settings, replaced by a valid PQ measurement.
    scaling, pq_scaling_table
        The scaling of the residual current at Z_E and its methods with the PQ measurement.
    stations, comparisons, reduction, plans
        The station measurements per frequency, their comparison with groundmeas, the reduction factors and the
        planned (or written) entries in groundmeas.
    report_out, report_file
        What [`document.campaign_report`][groundfault.document.campaign_report] returned and the Word report it wrote.

    Every attribute is None or empty until its step ran.
    """

    def __init__(self, workspace: Workspace, settings: CampaignSettings) -> None:
        self.workspace = workspace
        self.settings = settings
        self.results: Dict[str, Any] = {}
        self.loaded = False
        self.series = self.measured = self.main = self.other = self.mc = self.loo = None
        self.pq = self.pq_levels = self.pq_comparison = self.pq_scaling_table = self.scaling = None
        self._scaling_inputs()
        self.stations: Dict[str, Any] = {}
        self.comparisons: Dict[str, Tuple[pd.DataFrame, pd.DataFrame]] = {}
        self.reduction: Dict[str, Dict[str, pd.DataFrame]] = {}
        self.plans: Dict[str, Dict[str, Any]] = {}
        self.report_out: Optional[Dict[str, Any]] = None
        self.report_file: Optional[Path] = None

    def _scaling_inputs(self) -> None:
        s = self.settings
        self.u95, self.u95_reference, self.thd95_percent = s.u95, s.u95_reference, s.thd95_percent
        self.pq_safety_factor, self.resistive = s.pq_safety_factor, dict(s.resistive)

    # ------------------------------------------------------------------ paths
    @property
    def campaign_folder(self) -> Path:
        """Folder of the campaign."""
        return self.workspace.campaign_folder(self.settings.campaign)

    def result_file(self, measurement: str) -> Path:
        """Result file of a measurement (also with the suffix of the other layout)."""
        from .. import layout
        p = Path(self.workspace.layout.result_path(self.campaign_folder, measurement))
        other = [p.parent / (measurement + lay.result_suffix) for lay in layout.LAYOUTS.values()]
        return next((x for x in [p, *other] if x.exists()), p)

    @property
    def substation(self) -> List[Dict[str, Any]]:
        """The measurements with an additional impedance that have a result."""
        return [m for m in self.settings.measurements if m["Z"] is not None and m["name"] in self.results]

    def _source_text(self, series) -> str:
        return tr("api.campaign.%s_source" % series.settings["source"])

    def _needs(self, step: Step, main: bool = False) -> bool:
        if not self.loaded:
            step.skip(tr("api.campaign.not_loaded"))
            return False
        if not self.results:
            step.skip(tr("api.campaign.none_loaded"))
            return False
        if main and self.main is None:
            step.skip(tr("api.campaign.no_main"))
            return False
        return True

    # ------------------------------------------------------------------ 2 load
    def load(self) -> Step:
        """Load the result files (the demo evaluates its recordings first): overview, consistency and the hints of
        every result."""
        import groundfault as gf
        from .. import campaign, corrections, demo
        s, ws = self.settings, self.workspace
        step = Step("load", tr("api.campaign.title_load"))
        if not s.measurements:
            return step.skip(tr("api.campaign.no_measurements"))
        with capture(step):
            if s.demo:
                if not self.campaign_folder.exists():
                    demo.make_campaign(str(ws.folder), s.campaign, layout=ws.layout.language)
                corr = corrections.load(self.campaign_folder)
                for m in s.measurements:
                    if self.result_file(m["measurement"]).exists():
                        continue
                    cfg = next(self.campaign_folder.glob("%s/*/%s.cfg" % (ws.layout.raw, m["measurement"])))
                    with open(str(cfg).replace(".cfg", "_truth.json"), encoding="utf-8") as f:
                        b = json.load(f)["intervals"]
                    rec = gf.open_recording(str(cfg))
                    corr.apply(rec)
                    roles = gf.detect_roles(rec.channel_names, rec.units, corr.role_overrides(rec),
                                            corr.main_channel(rec), corr.distances(rec))
                    res = gf.evaluate(rec, gf.Intervals(*(tuple(b[k]) for k in ("steady_state", "pre_fault",
                                                                                 "post_fault"))),
                                      gf.Settings(uncertainty_I=s.uncertainty_i, uncertainty_U=s.uncertainty_u,
                                                  ires_limits=tuple(s.limits), u_tp=s.u_tp, f_factor=s.f_factor),
                                      roles=roles, z_fault_ohm=m["Z"])
                    res.save_json(ws.layout.result_path(self.campaign_folder, m["measurement"]))
            self.results = {}
            for m in s.measurements:
                p = self.result_file(m["measurement"])
                if p.exists():
                    self.results[m["name"]] = gf.load_result(str(p), m["name"])
                else:
                    step.warning(tr("api.campaign.missing", path=p.relative_to(ws.folder)))
        self.loaded = True
        step.add_table("overview", campaign.overview(self.results), tr("api.campaign.overview"))
        step.add_table("consistency", campaign.consistency({m["name"]: self.results[m["name"]]
                                                            for m in self.substation}),
                       tr("api.campaign.consistency"))
        for n, e in self.results.items():
            for h in e.hints:
                step.warning("%s: %s" % (n, h))
        step.data["results"] = self.results
        return step

    # ------------------------------------------------------------------ 3 equivalent sources
    def equivalent_source(self) -> Step:
        """The fitted and the measured equivalent source per order; ``source`` selects the result."""
        from .. import equivalent_source
        s = self.settings
        step = Step("equivalent_source", tr("api.campaign.title_equivalent_source"))
        self.series = self.measured = self.main = self.other = None
        if not self._needs(step):
            return step
        entries = [dict(file=str(self.result_file(m["measurement"])), Z=m["Z"], name=m["name"])
                   for m in self.substation]
        if not entries:
            return step.skip(tr("api.campaign.no_series"))
        with capture(step):
            tests = equivalent_source.load_series(entries)
            if len({complex(e["Z"]) for e in entries}) >= 2:
                self.series = equivalent_source.fit_equivalent_source(
                    tests, orders=s.orders, normalization=s.normalization, reference=s.level, method=s.method,
                    voltage=s.source_voltage)
                self.measured = equivalent_source.measured_source(self.series, impedance=s.source_impedance,
                                                                  form=s.source_form)
            else:
                self.measured = equivalent_source.measured_source(
                    tests, impedance=s.source_impedance, orders=s.orders, reference=s.level,
                    voltage=s.source_voltage, form=s.source_form)
                step.info(tr("api.campaign.one_impedance"))
        self.main, self.other = (self.measured, self.series) if s.source == "measured" or self.series is None \
            else (self.series, self.measured)
        step.add_table("measurements", self.main.measurements_table(), tr("api.campaign.measurements_table"))
        step.add_table("level", self.main.level_table(s.level), tr("api.campaign.level"))
        if self.series is not None:
            step.add_table("fitted_source", self.series.source_table(), tr("api.campaign.fitted_table"))
            for h in self.series.hints:
                step.info(h)
            for m, fit in self.series.fits.items():
                for h in fit.hints:
                    step.info(tr("api.campaign.order_hint", m=m, hint=h))
        step.add_table("single_tests", self.measured.single_test_table(), tr("api.campaign.single_tests"))
        step.add_table("measured_source", self.measured.source_table()[
            ["order", "f_Hz", "sequence", "method", "Uq_V", "Rq_Ohm", "Xq_Ohm", "Zq_Ohm", "residual_pct",
             "Rq_fixed"]], tr("api.campaign.measured_table"))
        for h in (self.measured.hints[-1:] if self.series is not None else self.measured.hints):
            step.info(h)
        for m, fit in self.measured.fits.items():
            for h in (fit.hints if fit.method == "measured" else fit.hints[-1:]):
                step.info(tr("api.campaign.order_hint", m=m, hint=h))
        if self.series is not None:
            zmax = self.series.Z_range[1]
            at = [0.0, zmax, 2 * zmax] + ([s.z_e] if s.z_e is not None and s.z_e not in (0.0, zmax, 2 * zmax) else [])
            step.add_table("compare_sources", equivalent_source.compare_sources(self.measured, self.series, at,
                                                                                IG=s.ig_choice),
                           tr("api.campaign.compare_sources"))
        step.data.update(series=self.series, measured=self.measured, main=self.main, other=self.other)
        return step

    def checks(self) -> Step:
        """Pairwise solution, model against measurement, leave-one-out, jackknife and Monte Carlo at Z_E."""
        from .. import equivalent_source, interactive
        s = self.settings
        step = Step("checks", tr("api.campaign.title_checks"))
        self.mc = self.loo = None
        if not self._needs(step, main=True):
            return step
        main = self.main
        with capture(step):
            if self.series is not None:
                step.add_table("pairwise", self.series.pairwise_table(), tr("api.campaign.pairwise"))
            step.add_table("forecast", main.forecast_table(),
                           tr("api.campaign.forecast", source=self._source_text(main)))
            self.loo = loo = main.loo_table(s.loo_limit_pct, s.loo_limit_a)
            step.add_table("loo", loo, tr("api.campaign.loo"))
            bad = loo["within_limit"].eq(False) if "within_limit" in loo else loo["order"].isna()
            if bad.any():
                limits = " / ".join(i18n.format_text(f, v) for f, v in (("±{:g} %", s.loo_limit_pct),
                                                                          ("±{:g} A", s.loo_limit_a)) if v is not None)
                step.warning(tr("api.campaign.loo_outside", bad=int(bad.sum()),
                                count=int(loo["within_limit"].notna().sum()), limits=limits))
            if s.z_e is not None:
                step.add_table("jackknife", main.jackknife_table(s.z_e), tr("api.campaign.jackknife", z=s.z_e))
            step.add_table("check", main.check_table(), tr("api.campaign.check_table"))
            if s.z_e is None:
                step.info(tr("api.campaign.no_ze_checks"))
            else:
                self.mc = mc = equivalent_source.monte_carlo(main, s.z_e, n=2000, IG=s.ig_choice)
                step.add_text(tr("api.campaign.monte_carlo", z=s.z_e, p5=mc["IRES"][5], p95=mc["IRES"][95],
                                 p50=mc["IRES"][50]), "plain")
                a, b = main.Z_range
                step.add_text(tr("api.campaign.within" if a <= abs(s.z_e) <= b else "api.campaign.outside", a=a, b=b),
                              "plain")
        step.add_figure("source_fit", interactive_figure(interactive.source_fit, main, s.z_e, comparison=self.other),
                        tr("api.campaign.source_fit"))
        step.data.update(monte_carlo=self.mc, loo=self.loo)
        return step

    # ------------------------------------------------------------------ 4 PQ, residual current at Z_E
    def assess_pq(self) -> Step:
        """The PQ measurement of the busbar: quantiles, validity and where the tests lie in its distribution; a
        valid one replaces ``u95``, ``thd95_percent`` and the factor of the settings."""
        import groundfault as gf
        from .. import pq, report
        s = self.settings
        step = Step("pq", tr("api.campaign.title_pq"))
        self.pq = self.pq_comparison = self.pq_levels = None
        self._scaling_inputs()
        if not self._needs(step):
            return step
        if not s.pq_files:
            return step.skip(tr("api.campaign.no_pq"))
        self.pq = q = assess_pq(step, s, self.campaign_folder, s.pq_quantile)
        with capture(step):
            step.add_table("pq_quantiles", q.table().query("order >= 2"), tr("api.campaign.pq_quantiles"))
            step.add_table("pq_summary", q.summary_table(), tr("api.campaign.pq_summary"))
            if q.valid:
                self.u95, self.u95_reference = q.u95(), ("seq" if q.reference == "LE" else "LL")
                self.thd95_percent = q.thd95() if np.isfinite(q.thd95()) else None
                self.pq_safety_factor = q.factor
                if self.resistive.get("U_thd95_V") is None and np.isfinite(q.uh95_ll):
                    self.resistive = dict(self.resistive, U_thd95_V=q.uh95_ll * q.factor, from_ll=True)
                    step.add_text(tr("api.campaign.pq_resistive", u=self.resistive["U_thd95_V"], f=q.factor),
                                  "plain")
            else:
                step.warning(tr("api.campaign.pq_invalid"))
            levels, times = {}, {}
            for m in self.substation:
                levels[m["name"]], times[m["name"]] = pq.pre_fault_levels(self.results[m["name"]],
                                                                          kind=q.reference)
            self.pq_levels = levels
            orders = sorted(o for o in (self.main.fits if self.main is not None else q.u95())
                            if gf.formulas.harmonic_category(o) == "pos_neg" and o in q.data.orders)
            self.pq_comparison = q.comparability(levels, times, orders=orders or None)
            for h in self.pq_comparison.attrs.get("hints", []):
                step.info(h)
            step.add_table("pq_tests", self.pq_comparison, tr("api.campaign.pq_tests"))
            step.add_figure("pq_series", report.pq_series(q), tr("api.campaign.pq_series"))
            step.add_figure("pq_duration", report.pq_duration(q, levels=self._pq_duration_levels()),
                            tr("api.campaign.pq_duration"))
            step.add_figure("pq_profile", report.pq_profile(q), tr("api.campaign.pq_profile"))
        step.data.update(pq=self.pq, pq_levels=self.pq_levels, pq_comparison=self.pq_comparison)
        return step

    def _pq_duration_levels(self) -> Dict[str, float]:
        q = self.pq
        return {n: lv[q.dominant_order] for n, lv in (self.pq_levels or {}).items() if q.dominant_order in lv}

    def residual_current(self) -> Step:
        """The residual current at the earthing impedance Z_E per order (scaled with the PQ quantiles where given),
        the figure I_RES over Z_E and the resistive approach."""
        from .. import campaign, equivalent_source, interactive
        step = Step("residual_current", tr("api.campaign.title_residual_current"))
        self.scaling = None
        if not self._needs(step):
            return step
        with capture(step):
            if self.main is not None:
                self._residual_current_at_ze(step, equivalent_source, interactive)
            self._resistive(step, campaign)
        step.data.update(scaling=self.scaling)
        return step

    def _residual_current_at_ze(self, step: Step, equivalent_source, interactive) -> None:
        s, main = self.settings, self.main
        if self.u95 or self.thd95_percent:
            self.scaling = dict(safety_factor=self.pq_safety_factor)
        if self.u95:
            self.scaling.update(u95=self.u95, u95_reference=self.u95_reference)
        if self.thd95_percent:
            names = [m["name"] for m in self.substation]
            thd = float(pd.concat([e.tables["voltage_metrics"] for n, e in self.results.items() if n in names])
                        .query("interval != 'fault'")[["UTHD12_pct", "UTHD23_pct", "UTHD31_pct"]].max(axis=1)
                        .mean())
            self.scaling.update(thd95_percent=self.thd95_percent, thd_measured_percent=thd)
            step.add_text(tr("api.campaign.thd_series", thd=thd), "plain")
        if s.z_e is None:
            step.info(tr("api.campaign.no_ze"))
        else:
            r = equivalent_source.ires_at_impedance(main, s.z_e, IG=s.ig_choice, uncertainty_I=s.uncertainty_i,
                                                    uncertainty_U=s.uncertainty_u, **(self.scaling or {}))
            margin = s.uncertainty_i > 0 or s.uncertainty_u > 0
            text = tr("api.campaign.ires", source=self._source_text(main), ig=r["IG"], ih=r["IH"],
                      rest=r["IH_rest"], z=s.z_e, ires=r["IRES"])
            if margin:
                text += tr("api.campaign.ires_margin", ires=r["IRES_assessed"])
            step.add_text(text, "plain")
            if self.scaling:
                step.add_text(tr("api.campaign.scaled", ih=r["IH_scaled"], ires=r["IRES_scaled"])
                              + (tr("api.campaign.scaled_margin", ires=r["IRES_scaled_assessed"]) if margin else "")
                              + tr("api.campaign.not_scaled", zero=r["IH_zero"], even=r["IH_even"],
                                   other=r["IH_other"]), "plain")
            step.add_table("ires_at_ze", r["table"], tr("api.campaign.per_order", z=s.z_e,
                                                        test=r["rest_test"] or "–"))
            for h in r["hints"]:
                step.info(h)
            step.data["ires_at_ze"] = r
            if self.other is not None:
                o = equivalent_source.ires_at_impedance(self.other, s.z_e, IG=s.ig_choice, **(self.scaling or {}))
                step.add_text(tr("api.campaign.comparison", source=self._source_text(self.other), ih=o["IH"],
                                 ires=o["IRES"])
                              + (tr("api.campaign.comparison_scaled", ires=o["IRES_scaled"]) if self.scaling else ""),
                              "plain")
        if not s.limits:
            step.info(tr("api.campaign.no_limits"))
        step.add_figure("ires_ze", interactive_figure(interactive.ires_ze, main, s.z_e_max, tuple(s.limits), self.scaling,
                                           comparison=self.other), tr("api.campaign.ires_ze"))

    def _resistive(self, step: Step, campaign) -> None:
        s, rs = self.settings, self.resistive
        not_set = [k for k in ("U_thd95_V", "R_E_max", "R1_km", "R0_km") if rs.get(k) is None]
        if rs.get("I_res_max") is None:                           # otherwise I_RES,max = F·U_Tp/(r·R_E,max)
            not_set += [n for n, v in (("u_tp", s.u_tp), ("f_factor", s.f_factor)) if v is None]
        if not_set:
            step.info(tr("api.campaign.resistive_skipped", names=", ".join(
                n if n in ("u_tp", "f_factor") else "resistive[%r]" % n for n in not_set)))
            return
        ig_all = [e.values["IG"] for e in self.results.values() if np.isfinite(e.values.get("IG", np.nan))] or [0.0]
        ig = max(ig_all) if s.ig_choice == "max" else float(np.median(ig_all)) if s.ig_choice == "median" \
            else float(s.ig_choice)
        values = campaign.resistive_approach(rs["U_thd95_V"], ig, rs["R_E_max"], rs["R1_km"], rs["R0_km"],
                                             I_res_max=rs.get("I_res_max"), U_Tp=s.u_tp, F=s.f_factor,
                                             from_ll=rs.get("from_ll", False), r=rs.get("r", 1.0))
        step.add_table("resistive_approach", pd.DataFrame([values]), tr("api.campaign.resistive"))

    def pq_scaling(self) -> Step:
        """The residual current at Z_E with the PQ measurement: per order, as a time series and with the THD."""
        s = self.settings
        step = Step("pq_scaling", tr("api.campaign.title_pq_scaling"))
        self.pq_scaling_table = None
        if not self._needs(step):
            return step
        q = self.pq
        if q is None:
            return step.skip(tr("api.campaign.no_pq"))
        if not q.valid:
            return step.skip(tr("api.campaign.no_pq_scaling_invalid"))
        if self.main is None or s.z_e is None or not self.scaling:
            return step.skip(tr("api.campaign.no_pq_scaling"))
        with capture(step):
            self.pq_scaling_table = t = q.scaling_methods(self.main, s.z_e, IG=s.ig_choice,
                                                          uncertainty_I=s.uncertainty_i,
                                                          uncertainty_U=s.uncertainty_u, scaling=self.scaling)
        step.add_table("pq_scaling", t, tr("api.campaign.pq_at_ze", z=s.z_e, q=s.pq_quantile, f=q.factor))
        for h in t.attrs.get("hints", []):
            step.info(h)
        for limit in s.limits:
            over = t.loc[t["IRES_assessed_A"] > limit, "method"]
            step.add_text(tr("api.campaign.above", limit=limit, methods=", ".join(over) or "–"), "plain")
        step.data["pq_scaling"] = t
        return step

    # ------------------------------------------------------------------ 5 stations
    def stations_step(self) -> Step:
        """Every station measurement per frequency, compared with the earthing measurement in groundmeas, with the
        reduction factor and the LV network."""
        from .. import earthing, interactive, sites
        s = self.settings
        step = Step("stations", tr("api.campaign.title_stations"))
        self.stations, self.comparisons, self.reduction = {}, {}, {}
        if not self._needs(step):
            return step
        self.stations = {n: e for n, e in self.results.items()
                         if not e.tables.get("station_frequency", pd.DataFrame()).empty}
        if not self.stations:
            return step.skip(tr("api.campaign.no_station"))
        if s.r_typical is None:
            step.info(tr("api.campaign.no_r_typical"))
        try:
            site_file = sites.load(self.campaign_folder)
        except ValueError as ex:
            site_file = sites.Sites()
            step.warning(str(ex))
        db = None
        path = self.workspace.groundmeas_database(s.groundmeas_db)
        try:
            db = earthing.Database(str(path) if path else None)       # None: as configured for groundmeas
        except (FileNotFoundError, ValueError) as ex:
            step.info(tr("api.campaign.no_database", error=ex))
        try:
            with capture(step):
                for n, e in self.stations.items():
                    self._station(step, n, e, db, site_file, earthing, interactive)
        finally:
            if db is not None:
                db.close()
        step.data.update(stations=self.stations, comparisons=self.comparisons, reduction=self.reduction)
        return step

    def _station(self, step: Step, n: str, e, db, site_file, earthing, interactive) -> None:
        from ..report import slug
        s, key = self.settings, slug(n)
        step.add_text("### %s" % n)
        step.add_table("station_frequency_" + key, e.table("station_frequency"))
        step.add_figure("station_frequency_" + key, interactive_figure(interactive.station_frequency, e),
                        tr("api.campaign.station_figure", name=n))
        if not e.tables.get("station_lv_network", pd.DataFrame()).empty:
            step.add_table("station_lv_network_eff_" + key, e.table("station_lv_network_eff"),
                           tr("api.campaign.lv_network"))
            step.add_table("station_lv_network_" + key, e.table("station_lv_network"))
        if db is None:
            return
        m = next(x for x in s.measurements if x["name"] == n)
        site = e.data.get("meta", {}).get("site") or ""
        entry = site_file.for_site(site)
        location = m.get("location") or (entry.location if entry is not None and entry.location else None) or \
            earthing.location_from_site(site or m["measurement"])
        choice = db.choose_location(location, exact_only=bool(m.get("location") or (entry is not None
                                                                                       and entry.location)),
                                    preset='location="{}" in measurements')
        if choice["note"]:
            step.info(choice["note"])
        if choice["location"] is None:
            return
        meas = earthing.exclude_own(db.measurements(location=choice["location"]), s.campaign, m["measurement"])
        response = earthing.frequency_response(db, meas["measurement_id"])
        long_df, ratio = earthing.compare(e.table("station_frequency"), response, measurement=n)
        self.comparisons[n] = (long_df, ratio)
        step.add_text(tr("api.campaign.groundmeas", location=choice["location"],
                         ids=", ".join(map(str, meas["measurement_id"]))), "plain")
        if len(ratio):
            step.add_table("earthing_ratio_" + key, ratio)
        if long_df["source"].isin([earthing.SOURCE_INJECTION, earthing.SOURCE_GROUNDMEAS_FAULT]).any():
            step.add_figure("earthing_comparison_" + key, interactive_figure(interactive.earthing_comparison, long_df, ratio))
        rf, rf_eff = earthing.reduction_factor(e, response, reference_current_A=s.reference_current, U_Tp=s.u_tp,
                                               F=s.f_factor, r_typical=s.r_typical)
        not_set = [v for v, c in (("reference_current", "reference_current_A"), ("u_tp", "U_Tp_V"),
                                  ("f_factor", "F_factor")) if len(rf_eff) and rf_eff[c].isna().all()]
        if not_set:
            step.info(tr("api.campaign.relevance_not_set", name=n, names=", ".join(not_set)))
        lvc, lvc_eff = earthing.check_lv_network(e, response)
        self.reduction[n] = dict(reduction_factor=rf, reduction_factor_eff=rf_eff, lv_network_check=lvc,
                                 lv_network_check_eff=lvc_eff)
        if len(rf_eff):
            step.add_table("reduction_factor_eff_" + key, rf_eff, tr("api.campaign.reduction"))
            step.add_table("reduction_factor_" + key, rf)
            step.add_figure("reduction_factor_" + key, interactive_figure(interactive.reduction_factor, rf, rf_eff))
        if len(lvc):
            step.add_table("lv_network_check_eff_" + key, lvc_eff, tr("api.campaign.lv_check"))
            step.add_table("lv_network_check_" + key, lvc)
            step.add_figure("lv_network_" + key, interactive_figure(interactive.lv_network, e.table("station_lv_network"), lvc))
        for h in earthing.reduction_hints(rf_eff, lvc):
            step.warning("%s: %s" % (n, h))

    # ------------------------------------------------------------------ 6 export
    def export(self) -> Step:
        """The report tables (CSV, Markdown) and the figures of the campaign in their final size."""
        from .. import campaign, report
        s, ws = self.settings, self.workspace
        slug = report.slug
        step = Step("export", tr("api.campaign.title_export"))
        if not self._needs(step):
            return step
        sub = "campaign" if ws.layout.language == "en" else "Kampagne"
        out = self.campaign_folder / ws.layout.results / sub
        fig = self.campaign_folder / ws.layout.figures / sub
        formats = s.export_formats
        with capture(step):
            tables = report.report_tables(self.results, series=self.main, Z_E=s.z_e, comparison=self.other)
            tables["overview"] = campaign.overview(self.results)
            for n, e in self.stations.items():
                tables["station_frequency_" + slug(n)] = e.table("station_frequency")
                if n in self.comparisons and len(self.comparisons[n][1]):
                    tables["earthing_ratio_" + slug(n)] = self.comparisons[n][1]
                if not e.tables.get("station_lv_network_eff", pd.DataFrame()).empty:
                    tables["station_lv_network_eff_" + slug(n)] = e.table("station_lv_network_eff")
                    tables["station_lv_network_" + slug(n)] = e.table("station_lv_network")
                for t_, df in self.reduction.get(n, {}).items():
                    if len(df):
                        tables[t_ + "_" + slug(n)] = df
            if self.pq is not None:
                tables["pq_quantiles"] = self.pq.table().query("order >= 2")
                tables["pq_summary"] = self.pq.summary_table()
                for name, df in (("pq_tests", self.pq_comparison), ("pq_scaling", self.pq_scaling_table)):
                    if df is not None and len(df):
                        tables[name] = df
            for name, df in tables.items():
                step.add_table(name, df, report.table_title(name, self.results))
            paths = report.export_tables(tables, str(out), prefix="campaign_", formats=("csv", "md"),
                                         names=self.results)
            figures = []
            for n, e in self.stations.items():
                figures += report.save(report.station_frequency(e), str(fig / ("station_frequency_" + slug(n))),
                                       formats, close=True)
                figures += report.save(report.station_background(e), str(fig / ("station_background_" + slug(n))),
                                       formats, close=True)
                if n in self.comparisons:
                    try:
                        figures += report.save(report.earthing_comparison(*self.comparisons[n]),
                                               str(fig / ("earthing_comparison_" + slug(n))), formats, close=True)
                    except ValueError as ex:
                        step.info("%s: %s" % (n, ex))
                rd = self.reduction.get(n, {})
                if len(rd.get("reduction_factor_eff", [])):
                    figures += report.save(report.reduction_factor(rd["reduction_factor"], rd["reduction_factor_eff"]),
                                           str(fig / ("reduction_factor_" + slug(n))), formats, close=True)
                if not e.tables.get("station_lv_network", pd.DataFrame()).empty:
                    lvc = rd.get("lv_network_check")
                    figures += report.save(report.lv_network(e.table("station_lv_network"),
                                                             lvc if lvc is not None and len(lvc) else None),
                                           str(fig / ("lv_network_" + slug(n))), formats, close=True)
            sub_results = [self.results[m["name"]] for m in self.substation]
            if sub_results:
                figures += report.save(report.spectrum_comparison(sub_results, [m["name"] for m in self.substation]),
                                       str(fig / "fault_current_spectrum_comparison"), formats, close=True)
            if self.main is not None:
                figures += report.save(report.source_fit(self.main, Z_E=s.z_e, comparison=self.other),
                                       str(fig / "source_fit"), formats, close=True)
                figures += report.save(report.source_plane(self.main, self.mc), str(fig / "source_impedance"),
                                       formats, close=True)
                figures += report.save(report.ires_over_ze(self.main, s.z_e_max, tuple(s.limits), s.ig_choice,
                                                           self.scaling, comparison=self.other),
                                       str(fig / "ires_over_ZE"), formats, close=True)
            if self.pq is not None:
                figures += report.save(report.pq_series(self.pq), str(fig / "pq_series"), formats, close=True)
                figures += report.save(report.pq_duration(self.pq, levels=self._pq_duration_levels()),
                                       str(fig / "pq_duration"), formats, close=True)
                figures += report.save(report.pq_profile(self.pq), str(fig / "pq_profile"), formats, close=True)
        step.add_text(tr("api.campaign.files_written", tables=len(paths), out=out.relative_to(ws.folder),
                         figures=len(figures), fig=fig.relative_to(ws.folder)), "plain")
        step.files = [str(p) for p in list(paths) + list(figures)]
        return step

    # ------------------------------------------------------------------ 7 groundmeas, 8 report
    def groundmeas_export(self) -> Step:
        """Plan (dry run) or carry out the entries of the measurements in groundmeas (``groundmeas_export``)."""
        from .. import earthing, sites
        s = self.settings
        step = Step("groundmeas_export", tr("api.campaign.title_groundmeas_export"))
        self.plans = {}
        if not self._needs(step):
            return step
        path = self.workspace.groundmeas_database(s.groundmeas_db)
        backup: Union[bool, str] = True
        with capture(step):
            for m in s.measurements:
                if m["name"] not in self.results:
                    continue
                try:
                    self.plans[m["name"]] = p = earthing.export_to_groundmeas(
                        self.results[m["name"]], self.campaign_folder, str(path) if path else None,
                        location=m.get("location"), write=bool(s.groundmeas_export),
                        existing="replace" if s.groundmeas_export == "replace" else "skip",
                        uncertain_mode=s.groundmeas_uncertain, description=m.get("description", ""),
                        timestamp=m.get("timestamp"), units=s.groundmeas_units, backup=backup)
                    if p.get("written"):
                        backup = p["backup"]                    # one backup copy for all entries of this run
                except FileNotFoundError as ex:
                    return step.skip(tr("api.campaign.no_database", error=ex))
                except ValueError as ex:
                    step.info("%s: %s" % (m["name"], ex))
        if not self.plans:
            return step
        step.add_table("plan_overview", earthing.plan_overview(self.plans))
        for n, p in self.plans.items():
            for h in p["hints"]:
                step.info("%s: %s" % (n, h))
            for w in p["warnings"]:
                step.warning("%s: %s" % (n, w))
        step.add_table("sites", sites.load(self.campaign_folder).table(), tr(
            "api.campaign.sites", path=Path(sites.path_for(self.campaign_folder)).relative_to(self.campaign_folder)))
        if isinstance(backup, str):
            step.success(tr("api.campaign.entered", backup=backup))
        elif any(p["writable"] for p in self.plans.values()):
            step.add_text(tr("api.campaign.dry_run"))
        step.data["plans"] = self.plans
        return step

    def report(self) -> Step:
        """The Word report of the campaign (``report``; None: no report)."""
        from .. import document
        s, ws = self.settings, self.workspace
        step = Step("report", tr("api.campaign.title_report"))
        if not self._needs(step):
            return step
        if s.report is None:
            return step.skip(tr("api.campaign.no_report"))
        if not document.docx_available():
            return step.skip(tr("api.campaign.no_docx"))
        with capture(step):
            out = document.campaign_report(
                self.results, info=s.report, measurements=s.measurements, campaign_folder=str(self.campaign_folder),
                series=self.main, comparison=self.other, monte_carlo=self.mc, loo=self.loo if self.main is not None
                else None, Z_E=s.z_e, IG=s.ig_choice, limits=tuple(s.limits), u_tp=s.u_tp, f_factor=s.f_factor,
                uncertainty_I=s.uncertainty_i, uncertainty_U=s.uncertainty_u, scaling=self.scaling, pq=self.pq,
                pq_levels=self.pq_levels, pq_comparison=self.pq_comparison, earthing=self.comparisons,
                reduction=self.reduction, photos=s.photos, template=s.report_template, styles=s.report_styles,
                language=i18n.get_language(), pdf=s.report_pdf)
        self.report_out = out
        path = self.report_file = Path(out["path"])
        step.success(tr("api.campaign.report", path=path.relative_to(ws.folder), pdf=" + PDF" if out["pdf"] else ""))
        step.add_text(tr("api.campaign.report_basis", basis=out["basis"], figures=len(out["figures"])), "plain")
        for p in out["placeholders"]:
            step.info(tr("api.campaign.placeholder", text=p))
        for h in out["hints"]:
            step.info(h)
        step.files = [str(path)] + ([str(out["pdf"])] if out["pdf"] else [])
        step.data["report"] = out
        return step

    # ------------------------------------------------------------------ all steps
    def step(self, key: str) -> Step:
        """Run the step ``key`` (one of [`CAMPAIGN_STEPS`][groundfault.api.CAMPAIGN_STEPS])."""
        if key not in CAMPAIGN_STEPS:
            raise ValueError("step %r (known: %s)" % (key, ", ".join(CAMPAIGN_STEPS)))
        method = {"pq": "assess_pq", "stations": "stations_step"}.get(key, key)
        return getattr(self, method)()

    def run(self, steps: Sequence[str] = CAMPAIGN_STEPS[:7]) -> List[Step]:
        """Run several steps in order (default: from loading the results to the stations)."""
        return [self.step(k) for k in steps]
