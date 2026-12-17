# -*- coding: utf-8 -*-
"""Workflow "network model and forecast" (V4 to V7): the steps of the notebook ``network_model_forecast``
(``Netzmodell_Prognose``).

[`NetworkModelSettings`][groundfault.api.NetworkModelSettings] holds what section 1 of the notebook sets, under the
names of its variables in lower case, and what 3.8.0 adds: the factor s_Z from the tolerance limit of the comparisons
([`tolerance_factor`][groundfault.forecast.tolerance.tolerance_factor]), the transfer impedance T_n of a station, the
magnitude form and the voltage at the fault location. [`NetworkModelWorkflow`][groundfault.api.NetworkModelWorkflow]
calibrates the model with the staged fault tests, checks it between the tests, at recorded earth faults and at other
measurements, and forecasts the harmonic residual current at the busbar and behind a line.

Examples
--------
>>> import tempfile
>>> from groundfault.api import NetworkModelSettings, NetworkModelWorkflow, Workspace
>>> ws = Workspace.demo(tempfile.mkdtemp())
>>> run = NetworkModelWorkflow(ws, NetworkModelSettings.demo_values(ws.layout))
>>> [s.ok for s in run.run(("calibration", "forecast"))]
[True, True]
>>> len(run.model.tests)
3
"""
from __future__ import annotations

import datetime
import json
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Union

import pandas as pd

from .. import i18n, legacy
from ..i18n import tr
from .core import Step, WorkflowSettings, capture
from .workspace import DEMO_CAMPAIGN, Workspace

__all__ = ["NetworkModelSettings", "NetworkModelWorkflow", "NETWORK_MODEL_STEPS"]

NETWORK_MODEL_STEPS = ("calibration", "cross_checks", "faults", "checks", "tolerance", "forecast", "save")
"""Steps of [`NetworkModelWorkflow`][groundfault.api.NetworkModelWorkflow] in the order of the notebook."""

i18n.register({
    "api.network_model.title_calibration": {"en": "Calibration with the staged fault tests",
                                            "de": "Kalibrierung mit den Erdschlussversuchen"},
    "api.network_model.title_cross_checks": {"en": "Checks between the tests",
                                             "de": "Kontrollen zwischen den Versuchen"},
    "api.network_model.title_faults": {"en": "Recorded earth faults", "de": "Aufgezeichnete Erdschlüsse"},
    "api.network_model.title_checks": {"en": "Checks with other measurements",
                                       "de": "Kontrollen mit anderen Messungen"},
    "api.network_model.title_tolerance": {
        "en": "Factor s_Z from the comparisons (one-sided tolerance limit)",
        "de": "Faktor s_Z aus den Vergleichen (einseitige Toleranzgrenze)"},
    "api.network_model.title_forecast": {"en": "Forecast of the harmonic residual current",
                                         "de": "Prognose des Oberschwingungs-Reststroms"},
    "api.network_model.title_save": {"en": "Save the model and export the tables",
                                     "de": "Modell speichern und Tabellen exportieren"},
    "api.network_model.tests": {"en": "Staged fault tests", "de": "Erdschlussversuche"},
    "api.network_model.model_table": {"en": "Sequence impedances per test and order",
                                      "de": "Systemimpedanzen je Versuch und Ordnung"},
    "api.network_model.source_table": {"en": "Model per order", "de": "Modell je Ordnung"},
    "api.network_model.no_tests": {
        "en": "No calibration – the model needs at least one staged fault test with the fault current (tests).",
        "de": "Keine Kalibrierung – das Modell braucht mindestens einen Erdschlussversuch mit Fehlerstrom (tests)."},
    "api.network_model.no_model": {"en": "The model is missing (step “calibration”).",
                                   "de": "Das Modell fehlt (Schritt „Kalibrierung“)."},
    "api.network_model.two_tests": {"en": "The checks need at least two staged fault tests.",
                                    "de": "Die Kontrollen brauchen mindestens zwei Erdschlussversuche."},
    "api.network_model.summary": {"en": "Deviation per order and check (forecast − measured; negative: "
                                        "underestimate)",
                                  "de": "Abweichung je Ordnung und Kontrolle (Prognose − Messung; negativ: "
                                        "Unterschätzung)"},
    "api.network_model.underestimate": {"en": "Largest underestimate per order without margin ({mode}): {values}",
                                        "de": "Größte Unterschätzung je Ordnung ohne Zuschlag ({mode}): {values}"},
    "api.network_model.loo": {"en": "All other tests (loo)", "de": "Alle übrigen Versuche (loo)"},
    "api.network_model.no_faults": {"en": "No recorded earth fault in the model (faults).",
                                    "de": "Kein aufgezeichneter Erdschluss im Modell (faults)."},
    "api.network_model.fault_needs_tests": {"en": "a recorded earth fault needs Z_0 of a calibration",
                                            "de": "ein aufgezeichneter Erdschluss braucht Z_0 einer Kalibrierung"},
    "api.network_model.faults_table": {"en": "Recorded earth faults per order", "de": "Aufgezeichnete Erdschlüsse je "
                                                                                    "Ordnung"},
    "api.network_model.zq_ratio": {"en": "|Z_q| of the earth faults ÷ median of the tests",
                                   "de": "|Z_q| der Erdschlüsse ÷ Median der Versuche"},
    "api.network_model.fault_checks": {"en": "Forecast (fault impedance 0, without margin) ÷ estimated fault current",
                                       "de": "Prognose (Fehlerimpedanz 0, ohne Zuschlag) ÷ geschätzter Fehlerstrom"},
    "api.network_model.no_checks": {"en": "No further measurements (checks).",
                                    "de": "Keine weiteren Messungen (checks)."},
    "api.network_model.verify": {"en": "Forecast against the measured fault current",
                                 "de": "Prognose gegen den gemessenen Fehlerstrom"},
    "api.network_model.line_table": {
        "en": "Line per order: given (line) and measured from the busbar voltages of the fault",
        "de": "Leitung je Ordnung: angegeben (line) und aus den Sammelschienenspannungen des Fehlers gemessen"},
    "api.network_model.no_tolerance": {
        "en": "No factor s_Z – coverage and confidence are not set (tolerance_coverage, tolerance_confidence).",
        "de": "Kein Faktor s_Z – Überdeckung und Vertrauen sind nicht gesetzt (tolerance_coverage, "
              "tolerance_confidence)."},
    "api.network_model.no_comparisons": {"en": "No comparisons – run the checks first.",
                                         "de": "Keine Vergleiche – zuerst die Kontrollen ausführen."},
    "api.network_model.comparisons": {
        "en": "Comparisons of the I_H rows (forecast without margin and factor ÷ measurement)",
        "de": "Vergleiche der Zeilen I_H (Prognose ohne Zuschlag und Faktor ÷ Messung)"},
    "api.network_model.tolerance": {
        "en": "s_Z = {factor:.3f} from N = {n} ratios (k_N = {k:.3f}, mean of ln q {m:+.3f}, standard deviation "
              "{s:.3f}; coverage {coverage:g}, confidence {confidence:g})",
        "de": "s_Z = {factor:.3f} aus N = {n} Verhältnissen (k_N = {k:.3f}, Mittel von ln q {m:+.3f}, "
              "Standardabweichung {s:.3f}; Überdeckung {coverage:g}, Vertrauen {confidence:g})"},
    "api.network_model.tolerance_failed": {"en": "No factor s_Z: {error}", "de": "Kein Faktor s_Z: {error}"},
    "api.network_model.no_voltages": {"en": "Forecast skipped – the voltages are not set (voltages, pq_files).",
                                      "de": "Prognose übersprungen – die Spannungen sind nicht gesetzt (voltages, "
                                            "pq_files)."},
    "api.network_model.pq_invalid": {
        "en": "The PQ measurement is not valid for the assessment (gapless values shorter than every duration of "
              "pq_factors) – no voltages from it.",
        "de": "Die PQ-Messung ist für die Bewertung nicht gültig (lückenlose Werte kürzer als jede Dauer von "
              "pq_factors) – keine Spannungen aus ihr."},
    "api.network_model.kept": {
        "en": "Zero sequence and even orders – pre-fault voltage of the tests (median, not scaled): {values}",
        "de": "Nullsystem und gerade Ordnungen – Vorfehlerspannung der Versuche (Median, nicht skaliert): {values}"},
    "api.network_model.pq_voltages": {"en": "Voltages from the PQ measurement (quantile × {factor:g}, reference "
                                            "{reference}): {values}",
                                      "de": "Spannungen aus der PQ-Messung (Quantil × {factor:g}, Bezug {reference}): "
                                            "{values}"},
    "api.network_model.factor_missing": {
        "en": "factor = \"tolerance\" needs the factor of step “tolerance” (coverage and confidence set).",
        "de": "factor = \"tolerance\" braucht den Faktor aus Schritt „Toleranz“ (Überdeckung und Vertrauen gesetzt)."},
    "api.network_model.result": {"en": "Forecast{series}: I_H = {ih:.2f} A, I_RES = {ires:.2f} A (fault impedance "
                                       "{z:g} Ω)",
                                 "de": "Prognose{series}: I_H = {ih:.2f} A, I_RES = {ires:.2f} A (Fehlerimpedanz "
                                       "{z:g} Ω)"},
    "api.network_model.series": {"en": " (quantile {q:g} of {n} time steps)",
                                 "de": " (Quantil {q:g} von {n} Zeitschritten)"},
    "api.network_model.limit": {"en": "I_RES = {ires:.2f} A {sign} {limit:g} A",
                                "de": "I_RES = {ires:.2f} A {sign} {limit:g} A"},
    "api.network_model.no_margin": {
        "en": "Without a margin – margin_a is not set; the checks show the deviations of the model.",
        "de": "Ohne Zuschlag – margin_a ist nicht gesetzt; die Kontrollen zeigen die Abweichungen des Modells."},
    "api.network_model.no_limits": {"en": "No comparison with limits – limits are not set.",
                                    "de": "Kein Vergleich mit Grenzwerten – limits ist nicht gesetzt."},
    "api.network_model.busbar": {"en": "busbar", "de": "Sammelschiene"},
    "api.network_model.model_file": {"en": "model file: {path}", "de": "Modelldatei: {path}"},
    "api.network_model.files": {"en": "{n} table files in {path}", "de": "{n} Tabellen-Dateien in {path}"},
    "api.network_model.demo_line": {"en": "Demo feeder, station 4", "de": "Demo-Abgang, Station 4"},
})


@dataclass
class NetworkModelSettings(WorkflowSettings):
    """What section 1 of the notebook sets, under the names of its variables in lower case, and the factor s_Z, the
    transfer impedance, the form and the voltage at the fault location.

    Margins, factors and limits stay the user's: unset, the forecast is shown without them.

    Attributes
    ----------
    network : str
        Name of the network model (substation, busbar).
    demo : bool
        Create the demo campaign, a recorded earth fault and their result files if they are missing.
    campaigns : list of str
        Campaigns whose staged fault tests calibrate the model (from the register).
    tests : list of dict, optional
        ``dict(campaign=…, measurement=…, Z=…)`` instead of the tests of ``campaigns``.
    faults, checks : list of dict
        Recorded earth faults at the busbar (update) and measurements to check the model with (keys
        ``groundfault.forecast.ENTRY_KEYS`` and ``current``).
    orders, min_current_a, how, two_source
        The model (as in [`NetworkModel`][groundfault.forecast.model.NetworkModel]).
    voltages : dict or str, optional
        ``{order: U}`` (e.g. 95 % quantiles) or a CSV file of a time series (one column per order); ``pq_files``
        replaces them.
    voltage_reference, csv_options, quantile
        ``"LE"`` or ``"LL"``; reading the CSV file; quantile of a time series.
    pq_files, pq_timezone, pq_series, pq_safety_factor, pq_factors
        The PQ measurement of the busbar (paths relative to the work folder).
    z_f : float or dict
        Fault impedance in Ω (one value or ``{order: Z_F}``).
    line : dict, optional
        The line to a fault location in the network (keys of [`Line`][groundfault.forecast.line.Line]).
    voltage_at : str
        ``"busbar"`` or ``"fault"`` – where the voltages were measured.
    form : str
        ``"complex"`` or ``"magnitude"`` (R_q = 0 with |Z_q| kept).
    transfer_impedance : dict, optional
        ``{order: T_n}`` of a station – the earth potential rise per order.
    margin_a : float or dict
        Margin per order in A.
    factor : float or str
        Factor s_Z on the forecast, or ``"tolerance"`` for the factor of step ``tolerance``.
    tolerance_coverage, tolerance_confidence : float, optional
        Coverage and confidence of the tolerance limit – no default.
    fundamental_a : float, optional
        Fundamental residual current in A (None: median of the tests).
    limits : tuple of float
        Limits of the residual current in A.
    """

    network: str = ""
    demo: bool = False
    campaigns: List[str] = field(default_factory=list)
    tests: Optional[List[Dict[str, Any]]] = None
    faults: List[Dict[str, Any]] = field(default_factory=list)
    checks: List[Dict[str, Any]] = field(default_factory=list)
    orders: Union[str, Sequence[int]] = "auto"
    min_current_a: float = 0.3
    how: Literal["median", "mean", "latest"] = "median"
    two_source: Union[str, Sequence[int], None] = "zero_sequence"
    voltages: Union[None, str, Dict[int, float]] = None
    voltage_reference: Literal["LE", "LL"] = "LE"
    csv_options: Dict[str, Any] = field(default_factory=lambda: dict(sep=";", decimal=",", index_col=0))
    quantile: float = 0.95
    pq_files: Sequence[str] = ()
    pq_timezone: Optional[str] = None
    pq_series: bool = False
    pq_safety_factor: float = 1.0
    pq_factors: Optional[Mapping[float, float]] = None
    z_f: Union[float, Dict[int, complex]] = 0.0
    line: Optional[Dict[str, Any]] = None
    voltage_at: Literal["busbar", "fault"] = "busbar"
    form: Literal["complex", "magnitude"] = "complex"
    transfer_impedance: Optional[Dict[int, complex]] = None
    margin_a: Union[float, Dict[int, float]] = 0.0
    factor: Union[float, str] = 1.0
    tolerance_coverage: Optional[float] = None
    tolerance_confidence: Optional[float] = None
    fundamental_a: Optional[float] = None
    limits: Sequence[float] = ()

    def __post_init__(self) -> None:
        from ..forecast import ENTRY_KEYS
        super().__post_init__()
        if isinstance(self.factor, str):                      # or a number
            legacy.check_option("factor", self.factor, ("tolerance",))
        for i, e in enumerate(list(self.faults) + list(self.checks)):
            legacy.check_keys("faults" if i < len(self.faults) else "checks", e, ENTRY_KEYS + ("current",))

    @classmethod
    def demo_values(cls, layout: Any = "en", **changes: Any) -> "NetworkModelSettings":
        """The demo of the notebook in the folder layout ``layout``: the demo campaign, a recorded earth fault and a
        feeder of 4 km cable and 1.5 km overhead line (invented values) – a start for your own."""
        from ..layout import get_layout
        lang = get_layout(layout).language
        fault = "SUB_fault_10_000kHz" if lang == "en" else "UW_Erdschluss_10_000kHz"
        line = dict(name=tr("api.network_model.demo_line", lang), segments=[
            dict(length_km=4.0, R1=0.125, X1=0.11, R0=0.50, X0=0.40, C1_uF=0.30),
            dict(length_km=1.5, R1=0.30, X1=0.35, R0=0.45, X0=1.20, C1_uF=0.01)])
        values = dict(network="Demo substation" if lang == "en" else "Demo-UW", demo=True,
                      campaigns=[DEMO_CAMPAIGN], faults=[dict(campaign=DEMO_CAMPAIGN, measurement=fault)],
                      voltages={3: 30.0, 5: 250.0, 7: 130.0, 11: 40.0, 13: 30.0}, line=line)
        values.update(changes)
        return cls(**values)


class NetworkModelWorkflow:
    """The network model and its forecast, step by step as in the notebook.

    Parameters
    ----------
    workspace : Workspace
        The work folder.
    settings : NetworkModelSettings
        What section 1 of the notebook sets.

    Attributes
    ----------
    model : NetworkModel
        The model (None until the calibration ran).
    tests : list of dict
        The staged fault tests of the calibration.
    cross_checks, fault_checks, verify_table, line_table, comparisons
        The checks and the comparisons (I_H rows) behind the factor s_Z.
    tolerance : ToleranceFactor
        The factor s_Z of the comparisons (None without coverage and confidence).
    forecasts : dict
        ``{place: Forecast}`` at the busbar and behind the line.
    forecast_table : pandas.DataFrame
        The forecast of every place.
    """

    def __init__(self, workspace: Workspace, settings: NetworkModelSettings) -> None:
        self.workspace = workspace
        self.settings = settings
        self.model = None
        self.tests: List[Dict[str, Any]] = []
        self.cross_checks = self.fault_checks = self.verify_table = self.line_table = pd.DataFrame()
        self.line_measured: Dict[str, Dict[int, complex]] = {}
        self.comparisons = pd.DataFrame()
        self.tolerance = None
        self.forecasts: Dict[str, Any] = {}
        self.forecast_table = None
        self.pq = None

    @property
    def _model_args(self) -> Dict[str, Any]:
        return dict(how=self.settings.how, two_source=self.settings.two_source)

    def _needs(self, step: Step) -> bool:
        if self.model is None or not self.model.tests:
            step.skip(tr("api.network_model.no_model"))
            return False
        return True

    def _make_demo(self) -> None:
        """The demo of the notebook: campaign, a recording of the busbar voltages and coil currents, result files."""
        import groundfault as gf
        from .. import demo
        from .. import forecast as fc
        s, ws = self.settings, self.workspace
        lay, folder = ws.layout, str(ws.folder)
        for c in s.campaigns:
            if not ws.campaign_folder(c).exists():
                demo.make_campaign(folder, c, layout=lay.language)
        entries = [*s.faults, *[dict(campaign=c, measurement=t["measurement"], Z=t["Z"]) for c in s.campaigns
                                for t in fc.campaign_tests(folder, c, layout=lay)]]
        for e in entries:
            campaign = ws.campaign_folder(e["campaign"])
            cfg = campaign / lay.raw / ("SUB" if lay.language == "en" else "UW") / (e["measurement"] + ".cfg")
            if e in s.faults and not cfg.exists():
                demo.make_substation_recording(str(cfg), 0.0, drift=demo.polar(1.15, 20), fault_current=False,
                                               seed=7, start=datetime.datetime(2026, 3, 2, 14, 7))
            if not Path(fc.result_path(folder, e["campaign"], e["measurement"], layout=lay)).exists():
                with open(str(cfg).replace(".cfg", "_truth.json"), encoding="utf-8") as f:
                    b = json.load(f)["intervals"]
                res = gf.evaluate(gf.open_recording(str(cfg)),
                                  gf.Intervals(*(tuple(b[k]) for k in ("steady_state", "pre_fault", "post_fault"))),
                                  z_fault_ohm=e.get("Z"))
                res.save_json(lay.result_path(campaign, e["measurement"]))

    # ------------------------------------------------------------------ 2 calibration
    def calibration(self) -> Step:
        """The model from the staged fault tests: sequence impedances per test and the model per order."""
        from .. import forecast as fc
        s, ws = self.settings, self.workspace
        step = Step("calibration", tr("api.network_model.title_calibration"))
        self.model, self.tests = None, []
        with capture(step):
            if s.demo:
                self._make_demo()
            try:
                self.tests = list(s.tests) if s.tests is not None else [
                    t for c in s.campaigns for t in fc.campaign_tests(str(ws.folder), c, layout=ws.layout)]
            except (FileNotFoundError, ValueError) as ex:          # no register, or a campaign not in it
                step.error(str(ex))
                return step
            step.add_table("tests", pd.DataFrame(self.tests), tr("api.network_model.tests"))
            self.model = fc.NetworkModel(s.network)
            for msg in fc.add_entries(self.model, str(ws.folder), self.tests, "test", orders=s.orders,
                                      min_current_A=s.min_current_a, layout=ws.layout):
                step.info(msg)
        if not self.model.tests:
            return step.skip(tr("api.network_model.no_tests"))
        step.add_table("calibrations", self.model.table(), tr("api.network_model.model_table"))
        step.add_table("model", self.model.source_table(**self._model_args), tr("api.network_model.source_table"))
        for term in self.model.source_terms(**self._model_args).values():
            for h in term.hints:
                step.info(h)
        step.data["model"] = self.model
        return step

    # ------------------------------------------------------------------ 3 to 5 checks
    def cross_checks_step(self) -> Step:
        """Every test forecast from the model of other tests (loo, pairwise, chain) – without margin and factor."""
        s = self.settings
        step = Step("cross_checks", tr("api.network_model.title_cross_checks"))
        self.cross_checks = pd.DataFrame()
        if not self._needs(step):
            return step
        if len(self.model.tests) < 2:
            return step.skip(tr("api.network_model.two_tests"))
        modes = ["loo", "pairwise"] + (["chain"] if len(self.model.tests) >= 3 else [])
        with capture(step):
            self.cross_checks = cc = pd.concat([self.model.cross_check(0.0, mode, form=s.form, **self._model_args)
                                                for mode in modes], ignore_index=True)
        summary = (cc.assign(order=cc["order"].astype(str)).groupby(["order", "mode"], sort=False)
                   .agg(n=("deviation_A", "size"), deviation_min_A=("deviation_A", "min"),
                        deviation_max_A=("deviation_A", "max"), ratio_min=("ratio", "min"),
                        ratio_max=("ratio", "max")).reset_index())
        step.add_table("cross_check_summary", summary, tr("api.network_model.summary"))
        under = cc[cc["order"] != "I_H"].groupby(["mode", "order"])["deviation_A"].min()
        for mode in [m for m in modes if m in under.index.get_level_values(0)]:
            values = ", ".join(i18n.format_text("{}: {:.2f} A", m, min(v, 0.0)) for m, v in under[mode].items())
            step.add_text(tr("api.network_model.underestimate", mode=i18n.value_label("mode", mode), values=values),
                          "plain")
        step.add_table("cross_checks", cc[cc["mode"] == "loo"], tr("api.network_model.loo"))
        step.data["cross_checks"] = cc
        return step

    def faults(self) -> Step:
        """The recorded earth faults: the model updated with them, and each checks the forecast of the others."""
        from .. import forecast as fc
        s, ws = self.settings, self.workspace
        step = Step("faults", tr("api.network_model.title_faults"))
        self.fault_checks = pd.DataFrame()
        if not self._needs(step):
            return step
        if not s.faults:
            return step.skip(tr("api.network_model.no_faults"))
        with capture(step):
            if not self.model.faults:
                for msg in fc.add_entries(self.model, str(ws.folder), s.faults, "fault", two_source=s.two_source,
                                          layout=ws.layout):
                    step.info(msg)
            if not self.model.faults:
                return step.skip(tr("api.network_model.no_faults"))
            tab = self.model.table()
            step.add_table("faults", tab[tab["kind"] == "fault"], tr("api.network_model.faults_table"))
            ref = tab[tab["kind"] == "test"].groupby("order")["Zq_Ohm"].median()
            ratio = tab[tab["kind"] == "fault"].pivot(index="order", columns="name", values="Zq_Ohm").div(ref, axis=0)
            step.add_table("zq_ratio", ratio.reset_index(), tr("api.network_model.zq_ratio"))
            if any(c.currents for c in self.model.faults):
                self.fault_checks = self.model.fault_check(0.0, form=s.form, **self._model_args)
                step.add_table("fault_checks", self.fault_checks, tr("api.network_model.fault_checks"))
        step.data["fault_checks"] = self.fault_checks
        return step

    def checks(self) -> Step:
        """Other measurements (e.g. a staged fault test in the network) forecast with the model, and the line
        measured from the busbar voltages of the same fault."""
        from .. import forecast as fc
        s, ws = self.settings, self.workspace
        step = Step("checks", tr("api.network_model.title_checks"))
        self.verify_table, self.line_table, self.line_measured = pd.DataFrame(), pd.DataFrame(), {}
        if not self._needs(step):
            return step
        if not s.checks:
            return step.skip(tr("api.network_model.no_checks"))
        parts, rows = [], []
        with capture(step):
            for e in s.checks:
                try:
                    fd = fc.check_data(str(ws.folder), e, layout=ws.layout)
                    parts.append(self.model.verify(fd, 0.0, form=s.form, **self._model_args))
                    if fd.line is None:
                        continue
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter("always")
                        z = self.line_measured[fd.name] = self.model.line_from_fault(fd, fd.Z_F or 0.0,
                                                                                     two_source=s.two_source)
                    for w in caught:
                        step.info(str(w.message))
                    for m, v in sorted(z.items()):
                        g = fd.line.Zq(m)
                        rows.append(dict(target=fd.name, order=m, line_values=fd.line.source(m), Z_line_Ohm=abs(g),
                                         R_measured_Ohm=v.real, X_measured_Ohm=v.imag, Z_measured_Ohm=abs(v),
                                         ratio=abs(v) / abs(g) if abs(g) else float("nan")))
                except (OSError, ValueError) as ex:
                    step.warning(str(ex))
        if parts:
            self.verify_table = pd.concat(parts, ignore_index=True)
            step.add_table("verify", self.verify_table, tr("api.network_model.verify"))
        if rows:
            self.line_table = pd.DataFrame(rows)
            step.add_table("line", self.line_table, tr("api.network_model.line_table"))
        step.data.update(verify=self.verify_table, line_measured=self.line_measured)
        return step

    # ------------------------------------------------------------------ factor s_Z
    def tolerance_step(self) -> Step:
        """The factor s_Z from the I_H rows of the checks (forecasts without margin and factor ÷ measurements) – the
        one-sided tolerance limit with your coverage and confidence."""
        from .. import forecast as fc
        s = self.settings
        step = Step("tolerance", tr("api.network_model.title_tolerance"))
        self.tolerance, self.comparisons = None, pd.DataFrame()
        if not self._needs(step):
            return step
        if s.tolerance_coverage is None or s.tolerance_confidence is None:
            return step.skip(tr("api.network_model.no_tolerance"))
        parts = [t for t in (self.cross_checks[self.cross_checks["mode"] == "loo"] if len(self.cross_checks)
                             else pd.DataFrame(), self.fault_checks, self.verify_table) if len(t)]
        if not parts:
            return step.skip(tr("api.network_model.no_comparisons"))
        checks = pd.concat(parts, ignore_index=True)
        checks = checks[checks["order"].astype(str) == "I_H"]
        self.comparisons = fc.anonymous_comparisons(checks, s.network)
        step.add_table("comparisons", self.comparisons, tr("api.network_model.comparisons"))
        try:
            t = self.tolerance = fc.tolerance_factor(self.comparisons, coverage=s.tolerance_coverage,
                                                     confidence=s.tolerance_confidence)
        except ValueError as ex:
            step.warning(tr("api.network_model.tolerance_failed", error=ex))
            return step
        step.add_text(tr("api.network_model.tolerance", factor=t.factor, n=t.n, k=t.k, m=t.mean_ln, s=t.std_ln,
                         coverage=t.coverage, confidence=t.confidence), "plain")
        step.data["tolerance"] = t
        return step

    # ------------------------------------------------------------------ 6 forecast
    def _voltages(self, step: Step):
        import groundfault as gf
        from .. import pq
        s = self.settings
        voltages, reference = s.voltages, s.voltage_reference
        self.pq = None
        if s.pq_files:
            files = [self.workspace.folder / p for p in ([s.pq_files] if isinstance(s.pq_files, (str, Path))
                                                         else s.pq_files)]
            self.pq = q = pq.assess(pq.read(files, timezone=s.pq_timezone), quantile=s.quantile,
                                    **(dict(factors=dict(s.pq_factors)) if s.pq_factors
                                       else dict(factor=s.pq_safety_factor)))
            step.add_text(q.summary(), "plain")
            for h in q.hints:
                step.info(h)
            if not q.valid:
                step.warning(tr("api.network_model.pq_invalid"))
            else:
                voltages, reference = (q.series() if s.pq_series else q.voltages()), q.reference
                kept = ({m: u for m, u in self.model.test_voltages().items()
                         if gf.formulas.harmonic_category(m) in ("zero", "even")} if reference == "LE" else {})
                for m, u in kept.items():
                    if s.pq_series:
                        for df in voltages.values():
                            df[m] = u
                    else:
                        voltages[m] = u
                if kept:
                    step.add_text(tr("api.network_model.kept", values=", ".join(
                        i18n.format_text("{}: {:.1f} V", m, u) for m, u in kept.items())), "plain")
                if not s.pq_series:
                    step.add_text(tr("api.network_model.pq_voltages", factor=q.factor, reference=q.reference,
                                     values=", ".join(i18n.format_text("{}: {:.1f} V", m, u)
                                                      for m, u in voltages.items() if m not in kept)), "plain")
        if isinstance(voltages, (str, Path)):
            path = Path(voltages)
            voltages = pd.read_csv(path if path.is_absolute() else self.workspace.folder / path, **s.csv_options)
        return voltages, reference

    def forecast(self) -> Step:
        """The harmonic residual current at the busbar and behind the line, with margin, factor s_Z, the transfer
        impedance of a station and the comparison with the limits."""
        s = self.settings
        step = Step("forecast", tr("api.network_model.title_forecast"))
        self.forecasts, self.forecast_table = {}, None
        if not self._needs(step):
            return step
        factor = s.factor
        if factor == "tolerance":
            if self.tolerance is None:
                step.error(tr("api.network_model.factor_missing"))
                return step
            factor = self.tolerance.factor
        with capture(step):
            voltages, reference = self._voltages(step)
            if voltages is None:
                return step.skip(tr("api.network_model.no_voltages"))
            places = [(None, tr("api.network_model.busbar"))] + ([(s.line, s.line.get("name") or "line")]
                                                                  if s.line else [])
            tables = []
            for line, place in places:
                f = self.forecasts[place] = self.model.forecast(
                    voltages, Z_F=s.z_f, margin_A=s.margin_a, factor=factor, T=s.transfer_impedance,
                    reference=reference, fundamental_A=s.fundamental_a, line=line, form=s.form,
                    voltage_at=s.voltage_at, **self._model_args)
                series = len(f.currents) > 1
                tab = f.table(s.quantile if series else None)
                tab.insert(0, "location", place)
                tables.append(tab)
                step.add_text("**%s**" % place)
                step.add_table("forecast_%d" % len(tables), tab)
                for h in f.hints:
                    step.info(h)
                value = tab.set_index("order")["I_forecast_A"]
                z = abs(complex(s.z_f)) if not isinstance(s.z_f, Mapping) else float("nan")
                step.add_text(tr("api.network_model.result", ih=value["I_H"], ires=value["I_RES"], z=z,
                                 series=tr("api.network_model.series", q=s.quantile, n=len(f.currents))
                                 if series else ""), "plain")
                for limit in s.limits:
                    step.add_text(tr("api.network_model.limit", ires=value["I_RES"], limit=limit,
                                     sign="≤" if value["I_RES"] <= limit else ">"), "plain")
            self.forecast_table = pd.concat(tables, ignore_index=True)
        if not s.margin_a:
            step.info(tr("api.network_model.no_margin"))
        if not s.limits:
            step.info(tr("api.network_model.no_limits"))
        step.data.update(forecasts=self.forecasts, table=self.forecast_table)
        return step

    # ------------------------------------------------------------------ 7 save
    def save(self) -> Step:
        """Save the model (JSON) and export the tables in the forecast folder of the network."""
        from .. import forecast as fc
        from .. import report
        s, ws = self.settings, self.workspace
        step = Step("save", tr("api.network_model.title_save"))
        if not self._needs(step):
            return step
        out = Path(fc.forecast_folder(str(ws.folder), s.network, layout=ws.layout))
        with capture(step):
            path = out / (report.slug(s.network or "network") + "_network_model.json")
            self.model.save(str(path))
            checks = pd.concat([t for t in (self.cross_checks, self.verify_table) if len(t)], ignore_index=True) \
                if len(self.cross_checks) or len(self.verify_table) else pd.DataFrame()
            tables = {"forecast_calibrations": self.model.table(),
                      "forecast_model": self.model.source_table(**self._model_args),
                      "forecast_checks": checks, "forecast_faults": self.fault_checks,
                      "forecast_comparisons": self.comparisons, "forecast": self.forecast_table}
            paths = report.export_tables({k: v for k, v in tables.items() if v is not None and len(v)}, str(out),
                                         prefix=report.slug(s.network or "network") + "_", formats=("csv", "md"))
        step.success(tr("api.network_model.model_file", path=path))
        step.add_text(tr("api.network_model.files", n=len(paths), path=out), "plain")
        step.files = [str(path)] + [str(p) for p in paths]
        return step

    # ------------------------------------------------------------------ all steps
    def step(self, key: str) -> Step:
        """Run the step ``key`` (one of [`NETWORK_MODEL_STEPS`][groundfault.api.NETWORK_MODEL_STEPS])."""
        if key not in NETWORK_MODEL_STEPS:
            raise ValueError("step %r (known: %s)" % (key, ", ".join(NETWORK_MODEL_STEPS)))
        method = {"cross_checks": "cross_checks_step", "tolerance": "tolerance_step"}.get(key, key)
        return getattr(self, method)()

    def run(self, steps: Sequence[str] = NETWORK_MODEL_STEPS) -> List[Step]:
        """Run several steps in order (default: all)."""
        return [self.step(k) for k in steps]
