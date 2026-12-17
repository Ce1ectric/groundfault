# -*- coding: utf-8 -*-
"""Workflow "forecast without an earth fault" (V3): the MV network measured at the transformer node in undisturbed
operation, the fault loop at the busbar from it and the network data.

The successor of the notebook ``forecast_without_fault`` (``Prognose_ohne_Erdschluss``) with V3 alone – the estimates
from network data alone (V0 to V2) are deprecated since 3.8.0. The impedance of the HV network comes as R and X at the
fundamental from the short-circuit calculation (c = 1.1, referred to the MV side) with your rule for the resistance at
the orders ([`impedance_at_order`][groundfault.forecast.network_data.impedance_at_order]); the transformer from its
rating plate or – Kirchhoff's voltage law across it – from the recordings.

Examples
--------
>>> import tempfile
>>> from groundfault.api import WithoutFault, WithoutFaultSettings, Workspace
>>> ws = Workspace(tempfile.mkdtemp(), layout="en")
>>> run = WithoutFault(ws, WithoutFaultSettings.demo_values(ws.layout))
>>> [s.ok for s in run.run(("network_data", "v3", "estimate"))]
[True, True, True]
>>> sorted(run.z_mv)
[5, 7]
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from .. import i18n
from ..i18n import tr
from .core import Step, WorkflowSettings, capture
from .workspace import Workspace

__all__ = ["WithoutFaultSettings", "WithoutFault", "WITHOUT_FAULT_STEPS"]

WITHOUT_FAULT_STEPS = ("network_data", "upstream", "v3", "estimate", "export")
"""Steps of [`WithoutFault`][groundfault.api.WithoutFault] in order."""

DEMO_DAY = "2026-03-10_Demo"
"""Campaign of the demo measuring day at the undisturbed transformer node."""


def _demo_folder(layout: Any = None) -> str:
    """Folder of the demo recordings relative to the work folder, in the folder layout ``layout``."""
    from ..layout import get_layout
    lay = get_layout(layout)
    return "/".join((lay.campaigns, DEMO_DAY, lay.raw, "SUB" if lay.language == "en" else "UW"))

i18n.register({
    "api.without_fault.title_network_data": {"en": "Network data – upstream impedance at the orders",
                                             "de": "Netzdaten – die Vorimpedanz bei den Ordnungen"},
    "api.without_fault.title_upstream": {
        "en": "Check of the upstream impedance – a variation driven from the MV side",
        "de": "Kontrolle der Vorimpedanz – eine vom MS-Netz getriebene Schwankung"},
    "api.without_fault.title_v3": {"en": "V3 – the MV network from undisturbed recordings",
                                   "de": "V3 – das MS-Netz aus ungestörten Aufzeichnungen"},
    "api.without_fault.title_estimate": {"en": "Forecast without an earth fault (V3)",
                                         "de": "Prognose ohne Erdschluss (V3)"},
    "api.without_fault.title_export": {"en": "Export the tables", "de": "Tabellen exportieren"},
    "api.without_fault.recordings": {"en": "{n} recording(s) of the transformer node: {names}",
                                     "de": "{n} Aufzeichnung(en) des Trafoknotens: {names}"},
    "api.without_fault.no_recordings": {"en": "No recordings of the transformer node (recordings).",
                                        "de": "Keine Aufzeichnungen des Trafoknotens (recordings)."},
    "api.without_fault.transformer_table": {"en": "Transformer impedance from the recordings (KVL across the "
                                                  "transformer)",
                                            "de": "Trafoimpedanz aus den Aufzeichnungen (Maschenregel über dem "
                                                  "Trafo)"},
    "api.without_fault.x_t_compare": {
        "en": "X_T from the nameplate {plate:.3f} Ω, from the recordings {rec:.3f} Ω ({dev:+.1f} %)",
        "de": "X_T vom Typschild {plate:.3f} Ω, aus den Aufzeichnungen {rec:.3f} Ω ({dev:+.1f} %)"},
    "api.without_fault.network_table": {
        "en": "Upstream impedance per order: HV network from R and X of the short-circuit calculation (rule of the "
              "resistance: {rule}), transformer from {source}",
        "de": "Vorimpedanz je Ordnung: HS-Netz aus R und X der Kurzschlussrechnung (Regel der Resistanz: {rule}), "
              "Trafo {source}"},
    "api.without_fault.from_plate": {"en": "the nameplate", "de": "vom Typschild"},
    "api.without_fault.from_recordings": {"en": "the recordings", "de": "aus den Aufzeichnungen"},
    "api.without_fault.not_set": {"en": "Not set: {names} – the parts that need them are left out.",
                                  "de": "Nicht gesetzt: {names} – die Teile, die sie brauchen, entfallen."},
    "api.without_fault.no_upstream": {
        "en": "The upstream impedance is missing – it needs r_hv, x_hv, resistance and the transformer (u_k, s_rt "
              "or the recordings).",
        "de": "Die Vorimpedanz fehlt – sie braucht r_hv, x_hv, resistance und den Trafo (u_k, s_rt oder die "
              "Aufzeichnungen)."},
    "api.without_fault.no_upstream_recordings": {
        "en": "No recordings for the check selected (upstream_recordings) – choose those in which the MV side drives "
              "the variation (small hv_share of step “v3”).",
        "de": "Keine Aufzeichnungen für die Kontrolle gewählt (upstream_recordings) – die wählen, in denen das "
              "MS-Netz die Schwankung treibt (kleiner hv_share in Schritt „V3“)."},
    "api.without_fault.upstream_table": {
        "en": "Upstream impedance Z_up and HV network Z_HV from the variation, against the network data",
        "de": "Vorimpedanz Z_up und HS-Netz Z_HV aus der Schwankung, gegen die Netzdaten"},
    "api.without_fault.ct_table": {"en": "Angle error of the current transformers against the reference clamp",
                                   "de": "Winkelfehler der Stromwandler gegen die Referenzzange"},
    "api.without_fault.per_recording": {
        "en": "Per recording ({sequence} sequence; polarity of the currents: {sign:+g})",
        "de": "Je Aufzeichnung ({sequence} System; Polarität der Ströme: {sign:+g})"},
    "api.without_fault.natural": {"en": "natural", "de": "natürliches"},
    "api.without_fault.other": {"en": "the other", "de": "das andere"},
    "api.without_fault.pooled": {"en": "Pooled estimate of the reliable recordings",
                                 "de": "Gepoolte Schätzung der zuverlässigen Aufzeichnungen"},
    "api.without_fault.no_min_hv_share": {
        "en": "The share of the HV-driven variation (hv_share) is listed, not assessed – min_hv_share is not set. "
              "Recordings in which the MV side drives most of the variation are then pooled too.",
        "de": "Der Anteil der HS-getriebenen Schwankung (hv_share) wird gelistet, nicht bewertet – min_hv_share ist "
              "nicht gesetzt. Aufzeichnungen, in denen das MS-Netz den größten Teil treibt, werden dann mitgepoolt."},
    "api.without_fault.no_v3": {"en": "V3 is missing (step “v3”).", "de": "V3 fehlt (Schritt „V3“)."},
    "api.without_fault.no_voltages": {"en": "No forecast – the harmonic voltages are not set (voltages, pq_files).",
                                      "de": "Keine Prognose – die Oberschwingungsspannungen sind nicht gesetzt "
                                            "(voltages, pq_files)."},
    "api.without_fault.no_network": {"en": "No forecast – network data missing: {names}.",
                                     "de": "Keine Prognose – Netzdaten fehlen: {names}."},
    "api.without_fault.pq_invalid": {
        "en": "The PQ measurement is not valid for the assessment (gapless values shorter than every duration of "
              "pq_factors) – no voltages from it.",
        "de": "Die PQ-Messung ist für die Bewertung nicht gültig (lückenlose Werte kürzer als jede Dauer von "
              "pq_factors) – keine Spannungen aus ihr."},
    "api.without_fault.pq_voltages": {
        "en": "Voltages from the PQ measurement (quantile × {factor:g}, line-to-earth or line-to-line/√3): {values}",
        "de": "Spannungen aus der PQ-Messung (Quantil × {factor:g}, Leiter-Erde bzw. Leiter-Leiter/√3): {values}"},
    "api.without_fault.estimate_table": {"en": "V3 per order and fault impedance (pooled MV network)",
                                         "de": "V3 je Ordnung und Fehlerimpedanz (gepooltes MS-Netz)"},
    "api.without_fault.ih": {"en": "Z_F = {z:g} Ω – I_H = {ih:.1f} A{ires}",
                             "de": "Z_F = {z:g} Ω – I_H = {ih:.1f} A{ires}"},
    "api.without_fault.ires": {"en": " · I_RES = {ires:.1f} A", "de": " · I_RES = {ires:.1f} A"},
    "api.without_fault.above": {"en": "   I_RES {ires:.1f} A {sign} {limit:g} A",
                                "de": "   I_RES {ires:.1f} A {sign} {limit:g} A"},
    "api.without_fault.no_fundamental": {"en": "I_RES not computed – fundamental_a is not set.",
                                         "de": "I_RES nicht berechnet – fundamental_a ist nicht gesetzt."},
    "api.without_fault.series_table": {"en": "V3 per recording or section (Z_F = {z:g} Ω)",
                                       "de": "V3 je Aufzeichnung bzw. Abschnitt (Z_F = {z:g} Ω)"},
    "api.without_fault.quantile_table": {"en": "Quantile {q:g} over the recordings (Z_F = {z:g} Ω)",
                                         "de": "Quantil {q:g} über die Aufzeichnungen (Z_F = {z:g} Ω)"},
    "api.without_fault.no_quantile": {
        "en": "No quantile over the recordings – quantile is not set (the forecast then rests on the pooled "
              "estimate).",
        "de": "Kein Quantil über die Aufzeichnungen – quantile ist nicht gesetzt (die Prognose beruht dann auf der "
              "gepoolten Schätzung)."},
    "api.without_fault.files": {"en": "{n} table files in {path}", "de": "{n} Tabellen-Dateien in {path}"},
    "api.without_fault.nothing": {"en": "Nothing to export.", "de": "Nichts zu exportieren."},
})


@dataclass
class WithoutFaultSettings(WorkflowSettings):
    """Network data, recordings and voltages of the forecast without an earth fault (V3).

    Network data, rules and limits are yours – the package contains none; unset, the parts that need them are
    skipped with a hint.

    Attributes
    ----------
    network : str
        Name of the network (substation, busbar) – also the sub-folder of the forecast folder.
    demo : bool
        Create the demo recordings of the undisturbed transformer node if they are missing.
    u_n, u_le : float, optional
        Nominal voltage of the MV network and line-to-earth voltage (fundamental) in V.
    i_c, i_l : float, optional
        Capacitive earth-fault current and coil current in A (coil controller; ``i_l`` None: tuned).
    d, z0_damping : float, str
        Damping I_w/I_C of the zero sequence and how it acts at the orders (``"series"``, ``"parallel"``).
    r_hv, x_hv : float, optional
        R and X of the HV network at the fundamental in Ω from the short-circuit calculation (c = 1.1), referred to
        the MV side.
    resistance : str, optional
        Rule for the resistances at the orders, ``"constant"`` or ``"proportional"`` – no default.
    u_k, s_rt, u_rt, r_t : float, optional
        Transformer from its rating plate: short-circuit voltage (fraction), rated power in VA, rated voltage of the MV
        winding in V (None: ``u_n``) and its resistance at the fundamental in Ω (None: X_T alone).
    z_t_from_recordings : bool, optional
        The transformer from the recordings (Kirchhoff's voltage law across it): True, False or None (only without
        the rating plate).
    orders : tuple of int
        Orders of the positive and negative sequence.
    recordings : str or list
        Pattern relative to the work folder, or a list of recordings (``.cfg``, ``.mat``) or phasor files.
    sign, ct_angle, reference, intervals, v3_sequence, sections_s, min_hv_share
        As in [`mv_network_series`][groundfault.transformer.mv_network_series] (``reference``: the reference clamp,
        ``dict(recording=…, channel=…, reference=…)``; ``intervals``: ``{file name: [(t0, t1), …]}``).
    upstream_recordings : list of str, optional
        File names of the recordings in which the MV side drives the variation – the check of the upstream
        impedance ([`upstream_from_variation`][groundfault.transformer.upstream_from_variation]).
    voltages : dict, optional
        ``{order: U_m}`` line-to-earth in V, e.g. the 95 % quantiles; ``pq_files`` replaces them.
    pq_files, pq_timezone, pq_quantile, pq_safety_factor, pq_factors
        The PQ measurement of the busbar (paths relative to the work folder).
    z_f : tuple of float
        Fault impedances in Ω.
    zero_sequence_a : dict, optional
        ``{order: A}`` for orders of the zero sequence (no estimate without an earth fault).
    fundamental_a : float, optional
        Fundamental residual current in A (rows ``I_1`` and ``I_RES``).
    transfer_impedance : dict, optional
        ``{order: T_n in Ω}`` of a station – its earth potential rise per order.
    quantile : float, optional
        Quantile of V3 over the recordings ([`network_estimate_series`][groundfault.forecast.network_estimate_series]).
    limits : tuple of float
        Limits of the residual current in A.
    """

    network: str = ""
    demo: bool = False
    u_n: Optional[float] = None
    u_le: Optional[float] = None
    i_c: Optional[float] = None
    i_l: Optional[float] = None
    d: float = 0.0
    z0_damping: Literal["series", "parallel"] = "series"
    r_hv: Optional[float] = None
    x_hv: Optional[float] = None
    resistance: Optional[Literal["constant", "proportional"]] = None
    u_k: Optional[float] = None
    s_rt: Optional[float] = None
    u_rt: Optional[float] = None
    r_t: Optional[float] = None
    z_t_from_recordings: Optional[bool] = None
    orders: Tuple[int, ...] = (5, 7)
    recordings: Union[str, Sequence[str], None] = None
    sign: Optional[float] = None
    ct_angle: Union[None, float, Mapping[int, float]] = None
    reference: Optional[Dict[str, str]] = None
    intervals: Optional[Dict[str, List[Tuple[float, float]]]] = None
    v3_sequence: Literal["natural", "other"] = "natural"
    sections_s: Optional[float] = None
    min_hv_share: Optional[float] = None
    upstream_recordings: Optional[Sequence[str]] = None
    voltages: Optional[Dict[int, float]] = None
    pq_files: Tuple[str, ...] = ()
    pq_timezone: Optional[str] = None
    pq_quantile: float = 0.95
    pq_safety_factor: float = 1.0
    pq_factors: Optional[Mapping[float, float]] = None
    z_f: Tuple[float, ...] = (0.0,)
    zero_sequence_a: Optional[Dict[int, float]] = None
    fundamental_a: Optional[float] = None
    transfer_impedance: Optional[Dict[int, complex]] = None
    quantile: Optional[float] = None
    limits: Tuple[float, ...] = ()

    @classmethod
    def demo_values(cls, layout: Any = "en", **changes: Any) -> "WithoutFaultSettings":
        """The demo: a measuring day of six recordings of one minute in the folder layout ``layout`` (that of the
        work folder), network data of the demo substation (invented values) – a start for your own."""
        from ..layout import get_layout
        folder = _demo_folder(layout)
        values = dict(network="Demo substation" if get_layout(layout).language == "en" else "Demo-UW", demo=True,
                      u_n=20e3, u_le=20e3 / 3 ** 0.5, i_c=700.0, i_l=735.0, d=0.03, r_hv=0.03, x_hv=0.12,
                      resistance="constant", u_k=0.18, s_rt=40e6, recordings=folder + "/TRU_*.cfg",
                      reference=dict(recording=folder + "/TRU_02h_10_000kHz.cfg", channel="I1", reference="IRef"),
                      voltages={5: 250.0, 7: 130.0}, z_f=(0.0, 2.5, 5.0))
        values.update(changes)
        return cls(**values)


class WithoutFault:
    """The forecast without an earth fault (V3), step by step.

    Parameters
    ----------
    workspace : Workspace
        The work folder (recordings and PQ files relative to it; the forecast folder in it).
    settings : WithoutFaultSettings
        Network data, recordings and voltages.

    Attributes
    ----------
    recs, roles : list
        The recordings with the corrections of their campaign and their channel roles.
    z_hv, z_t, z_up : dict
        ``{order: impedance}`` of the HV network, the transformer and the upstream impedance in Ω.
    v3_table, v3_pooled : pandas.DataFrame
        V3 per recording (or section) and pooled.
    z_mv : dict
        The pooled MV network ``{order: impedance}``.
    comparison, series, quantiles
        The forecast with the pooled MV network, and per recording with its quantile.
    """

    def __init__(self, workspace: Workspace, settings: WithoutFaultSettings) -> None:
        self.workspace = workspace
        self.settings = settings
        self.files: List[Path] = []
        self.recs: List[Any] = []
        self.roles: List[Any] = []
        self.z_hv: Dict[int, complex] = {}
        self.z_t: Dict[int, complex] = {}
        self.z_up: Dict[int, complex] = {}
        self.network_table = self.zt_table = self.upstream_table = None
        self.ct_table = self.v3_table = self.v3_pooled = None
        self.z_mv: Dict[int, complex] = {}
        self.comparison = None
        self.series: Dict[float, pd.DataFrame] = {}
        self.quantiles: Dict[float, pd.DataFrame] = {}
        self.pq = None

    # ------------------------------------------------------------------ helpers
    def path(self, p: Union[str, Path]) -> Path:
        """A path relative to the work folder (an absolute path as it is)."""
        p = Path(p)
        return p if p.is_absolute() else self.workspace.folder / p

    def _intervals(self) -> List[Any]:
        return [(self.settings.intervals or {}).get(Path(f).name) for f in self.files]

    def _make_demo(self) -> None:
        """The demo recordings: a measuring day, the share of the HV side falls towards noon."""
        from .. import demo
        s = self.settings
        folder = self.path(Path(s.recordings).parent)
        folder.mkdir(parents=True, exist_ok=True)
        z_mv = {m: 1 / complex(g, m * 2 * np.pi * 50.0 * 65e-6) for m, g in ((5, 0.07), (7, 0.09))}
        for k, (hour, hv, mv) in enumerate(((2, 0.10, 0.05), (6, 0.08, 0.07), (10, 0.04, 0.10), (12, 0.02, 0.13),
                                            (16, 0.05, 0.09), (22, 0.09, 0.06))):
            cfg = folder / ("TRU_%02dh_10_000kHz.cfg" % hour)
            if not cfg.exists():
                demo.make_undisturbed_transformer_recording(
                    str(cfg), duration=60.0, Z_mv=z_mv, hv_fluctuation=hv, mv_fluctuation=mv,
                    ct_angle_deg={5: 2.0, 7: 2.8}, reference_clamp=(k == 0), seed=30 + k,
                    start=datetime.datetime(2026, 3, 10, hour, 0), load_fluctuation=0.05)

    # ------------------------------------------------------------------ steps
    def network_data(self) -> Step:
        """Open the recordings, take the transformer from the rating plate or the recordings and the HV network from
        R and X of the short-circuit calculation: the upstream impedance per order."""
        from .. import corrections, transformer
        from ..forecast import network_data as nd
        s = self.settings
        step = Step("network_data", tr("api.without_fault.title_network_data"))
        self.recs, self.roles, self.files = [], [], []
        self.z_hv, self.z_t, self.z_up, self.zt_table = {}, {}, {}, None
        with capture(step):
            if s.demo and isinstance(s.recordings, str):
                self._make_demo()
            if isinstance(s.recordings, str):
                self.files = sorted(self.workspace.folder.glob(s.recordings))
            elif s.recordings:
                self.files = [self.path(p) for p in s.recordings]
            for f in self.files:
                rec, roles, corr = corrections.open_corrected(f, emit_warnings=False)
                self.recs.append(rec)
                self.roles.append(roles)
                for h in corr.hints:
                    step.info(h)
            if self.files:
                step.add_text(tr("api.without_fault.recordings", n=len(self.files),
                                 names=", ".join(f.name for f in self.files)), "plain")
            else:
                step.info(tr("api.without_fault.no_recordings"))
            orders = sorted({int(m) for m in s.orders})
            u_t = s.u_rt if s.u_rt is not None else s.u_n
            x_t = nd.transformer_reactance(s.u_k, s.s_rt, u_t) if None not in (s.u_k, s.s_rt, u_t) else None
            from_recordings = self.recs and (s.z_t_from_recordings or (s.z_t_from_recordings is None and x_t is None))
            if from_recordings:
                self.zt_table = zt = transformer.transformer_impedance(self.recs, sorted({1, *orders}),
                                                                       intervals=self._intervals(), roles=self.roles,
                                                                       sign=s.sign)
                step.add_table("transformer", zt[zt.natural_sequence][
                    ["order", "sequence", "windows", "R_T_Ohm", "X_T_Ohm", "X_T_per_order_Ohm", "deviation_pct",
                     "ratio", "ratio_angle_deg", "reliable"]], tr("api.without_fault.transformer_table"))
                for h in zt.attrs["hints"]:
                    step.info(h)
                measured = {int(r.order): complex(r.R_T_Ohm, r.X_T_Ohm)
                            for r in zt[zt.natural_sequence & zt.reliable].itertuples()}
                if x_t is not None and 1 in measured:
                    step.add_text(tr("api.without_fault.x_t_compare", plate=x_t, rec=measured[1].imag,
                                     dev=100 * (measured[1].imag / x_t - 1)), "plain")
                self.z_t = {m: measured[m] for m in orders if m in measured}
            if s.resistance is not None and x_t is not None and not self.z_t:
                self.z_t = nd.impedance_at_order(s.r_t or 0.0, x_t, orders, resistance=s.resistance)
            if None not in (s.r_hv, s.x_hv, s.resistance):
                self.z_hv = nd.impedance_at_order(s.r_hv, s.x_hv, orders, resistance=s.resistance)
            if self.z_hv and all(m in self.z_t for m in orders):
                self.z_up = {m: self.z_t[m] + self.z_hv[m] for m in orders}
        rows = [dict(order=m, f_Hz=50.0 * m, Z_HV_Ohm=abs(self.z_hv[m]) if m in self.z_hv else np.nan,
                     R_HV_Ohm=self.z_hv[m].real if m in self.z_hv else np.nan,
                     X_HV_Ohm=self.z_hv[m].imag if m in self.z_hv else np.nan,
                     R_T_Ohm=self.z_t[m].real if m in self.z_t else np.nan,
                     X_T_Ohm=self.z_t[m].imag if m in self.z_t else np.nan,
                     R_up_Ohm=self.z_up[m].real if m in self.z_up else np.nan,
                     X_up_Ohm=self.z_up[m].imag if m in self.z_up else np.nan) for m in sorted({*s.orders})]
        self.network_table = pd.DataFrame(rows)
        step.add_table("network_data", self.network_table, tr(
            "api.without_fault.network_table", rule=s.resistance or "–",
            source=tr("api.without_fault.from_recordings" if from_recordings else "api.without_fault.from_plate")))
        missing = [n for n, v in (("u_le", s.u_le), ("i_c", s.i_c), ("r_hv", s.r_hv), ("x_hv", s.x_hv),
                                  ("resistance", s.resistance)) if v is None]
        if not self.z_t:
            missing += ["u_k, s_rt (u_rt)"]
        if missing:
            step.info(tr("api.without_fault.not_set", names=", ".join(missing)))
        step.data.update(z_hv=self.z_hv, z_t=self.z_t, z_up=self.z_up)
        return step

    def upstream(self) -> Step:
        """The check of the upstream impedance from the recordings in which the MV side drives the variation."""
        from .. import transformer
        s = self.settings
        step = Step("upstream", tr("api.without_fault.title_upstream"))
        self.upstream_table = None
        if not s.upstream_recordings:
            return step.skip(tr("api.without_fault.no_upstream_recordings"))
        chosen = [k for k, f in enumerate(self.files) if f.name in set(s.upstream_recordings)]
        if not chosen:
            return step.skip(tr("api.without_fault.no_upstream_recordings"))
        with capture(step):
            t = transformer.upstream_from_variation([self.recs[k] for k in chosen], s.orders,
                                                    intervals=[self._intervals()[k] for k in chosen],
                                                    roles=[self.roles[k] for k in chosen], sign=s.sign,
                                                    ct_angle_deg=self._ct_angle())
        t = t.copy()
        t["Z_up_data_Ohm"] = [abs(self.z_up[m]) if m in self.z_up else np.nan for m in t["order"]]
        t["Z_hv_data_Ohm"] = [abs(self.z_hv[m]) if m in self.z_hv else np.nan for m in t["order"]]
        self.upstream_table = t
        step.add_table("upstream", t, tr("api.without_fault.upstream_table"))
        for h in t.attrs.get("hints", []):
            step.info(h)
        return step

    def _ct_angle(self):
        return self.ct_table if self.ct_table is not None else self.settings.ct_angle

    def v3(self) -> Step:
        """The MV network per recording (or section) with the corrected HV voltage as instrument, and pooled."""
        from .. import transformer
        s = self.settings
        step = Step("v3", tr("api.without_fault.title_v3"))
        self.ct_table = self.v3_table = self.v3_pooled = None
        self.z_mv = {}
        if not self.recs:
            return step.skip(tr("api.without_fault.no_recordings"))
        if not self.z_up or not self.z_hv:
            return step.skip(tr("api.without_fault.no_upstream"))
        with capture(step):
            if s.reference:
                self.ct_table = transformer.ct_angle_from_reference(str(self.path(s.reference["recording"])),
                                                                    s.reference["channel"], s.reference["reference"],
                                                                    orders=s.orders)
                step.add_table("ct_angle", self.ct_table, tr("api.without_fault.ct_table"))
            self.v3_table, self.v3_pooled = transformer.mv_network_series(
                self.recs, s.orders, intervals=self._intervals(), roles=self.roles, sign=s.sign, Z_hv=self.z_hv,
                Z_up=self.z_up, ct_angle_deg=self._ct_angle(), min_hv_share=s.min_hv_share, sequence=s.v3_sequence,
                sections_s=s.sections_s)
        table = self.v3_table
        cols = [c for c in ("recording", "section", "start", "order", "sequence", "Z_Ohm", "Z_angle_deg", "G_S", "B_S",
                            "corr_I_hv", "hv_share", "reliable") if c in table.columns]
        step.add_table("v3_recordings", table[cols], tr(
            "api.without_fault.per_recording", sign=table.attrs["sign"],
            sequence=tr("api.without_fault.natural" if s.v3_sequence == "natural" else "api.without_fault.other")))
        for name, hints in table.attrs["hints"].items():
            for h in hints:
                step.info("%s: %s" % (name, h))
        pooled = self.v3_pooled
        step.add_table("v3", pooled[[c for c in ("order", "sequence", "recordings", "Z_Ohm", "Z_angle_deg",
                                                 "Z_low_Ohm", "Z_high_Ohm", "G_S", "B_S", "hv_share", "names")
                                     if c in pooled.columns]], tr("api.without_fault.pooled"))
        self.z_mv = {int(r.order): complex(r.R_Ohm, r.X_Ohm) for r in pooled.itertuples() if r.recordings}
        if s.min_hv_share is None:
            step.info(tr("api.without_fault.no_min_hv_share"))
        step.data.update(z_mv=self.z_mv, v3_table=self.v3_table, v3_pooled=self.v3_pooled)
        return step

    def _voltages(self, step: Step) -> Optional[Dict[int, float]]:
        from .. import pq
        s = self.settings
        voltages = dict(s.voltages) if s.voltages else None
        self.pq = None
        if s.pq_files:
            files = [self.path(p) for p in ([s.pq_files] if isinstance(s.pq_files, (str, Path)) else s.pq_files)]
            self.pq = q = pq.assess(pq.read(files, timezone=s.pq_timezone), quantile=s.pq_quantile,
                                    **(dict(factors=dict(s.pq_factors)) if s.pq_factors
                                       else dict(factor=s.pq_safety_factor)))
            step.add_text(q.summary(), "plain")
            for h in q.hints:
                step.info(h)
            if q.valid:
                voltages = q.voltages() if q.reference == "LE" else {m: u / 3 ** 0.5 for m, u in q.voltages().items()
                                                                       if m % 3}
                step.add_text(tr("api.without_fault.pq_voltages", factor=q.factor, values=", ".join(
                    i18n.format_text("{}: {:.1f} V", m, voltages[m]) for m in s.orders if m in voltages)), "plain")
            else:
                step.warning(tr("api.without_fault.pq_invalid"))
        return voltages

    def estimate(self) -> Step:
        """V3 per order and fault impedance with the pooled MV network, and per recording with its quantile."""
        from .. import forecast as fc
        s = self.settings
        step = Step("estimate", tr("api.without_fault.title_estimate"))
        self.comparison, self.series, self.quantiles = None, {}, {}
        if not self.z_mv:
            return step.skip(tr("api.without_fault.no_v3"))
        with capture(step):
            voltages = self._voltages(step)
            if voltages is None:
                return step.skip(tr("api.without_fault.no_voltages"))
            missing = [n for n, v in (("u_le", s.u_le), ("i_c", s.i_c)) if v is None]
            if missing:
                return step.skip(tr("api.without_fault.no_network", names=", ".join(missing)))
            u = {m: voltages[m] for m in s.orders if m in voltages}
            common = dict(I_L=s.i_l, d=s.d or 0.0, damping=s.z0_damping, zero_sequence_A=s.zero_sequence_a,
                          fundamental_A=s.fundamental_a)
            self.comparison = fc.estimates_without_fault(u, s.i_c, s.u_le, self.z_up, Z_F=tuple(s.z_f),
                                                         Z_mv=self.z_mv, v0_to_v2=False, T=s.transfer_impedance,
                                                         **common)
            step.add_table("estimate", self.comparison, tr("api.without_fault.estimate_table"))
            for zf in self.comparison.Z_F_Ohm.unique():
                rows = self.comparison[self.comparison.Z_F_Ohm == zf].set_index("order")["V3_A"]
                ires = rows.get("I_RES")
                step.add_text(tr("api.without_fault.ih", z=zf, ih=rows["I_H"], ires=tr(
                    "api.without_fault.ires", ires=ires) if ires is not None else ""), "plain")
                for limit in (s.limits if ires is not None else ()):
                    step.add_text(tr("api.without_fault.above", ires=ires, limit=limit,
                                     sign="≤" if ires <= limit else ">"), "plain")
            if s.fundamental_a is None:
                step.info(tr("api.without_fault.no_fundamental"))
            if s.quantile is None:
                step.info(tr("api.without_fault.no_quantile"))
            else:
                for zf in s.z_f:
                    per, q = fc.network_estimate_series(self.v3_table, u, s.i_c, s.u_le, self.z_up,
                                                        quantile=s.quantile, Z_F=zf, **common)
                    self.series[zf], self.quantiles[zf] = per, q
                    step.add_table("v3_series_%g" % zf, per, tr("api.without_fault.series_table", z=zf))
                    step.add_table("v3_quantile_%g" % zf, q, tr("api.without_fault.quantile_table", q=s.quantile,
                                                                 z=zf))
                    for h in q.attrs.get("hints", []):
                        step.info(h)
        step.data.update(comparison=self.comparison, series=self.series, quantiles=self.quantiles)
        return step

    def export(self) -> Step:
        """The tables in the forecast folder of the network (CSV, Markdown)."""
        from .. import forecast as fc
        from .. import report
        s = self.settings
        step = Step("export", tr("api.without_fault.title_export"))
        out = Path(fc.forecast_folder(str(self.workspace.folder), s.network, layout=self.workspace.layout))
        tables = {"forecast_network_data": self.network_table, "forecast_transformer": self.zt_table,
                  "forecast_upstream": self.upstream_table, "forecast_ct_angle": self.ct_table,
                  "forecast_v3_recordings": self.v3_table, "forecast_v3": self.v3_pooled,
                  "forecast_without_fault": self.comparison}
        for zf in self.series:
            tables["forecast_v3_series_%g" % zf] = self.series[zf]
            tables["forecast_v3_quantile_%g" % zf] = self.quantiles[zf]
        tables = {k: v for k, v in tables.items() if v is not None and len(v)       # with a value besides the orders
                  and v.drop(columns=["order", "f_Hz"], errors="ignore").notna().any().any()}
        if not tables:
            return step.skip(tr("api.without_fault.nothing"))
        with capture(step):
            paths = report.export_tables(tables, str(out), prefix=report.slug(s.network or "network")
                                         + "_without_fault_", formats=("csv", "md"))
        step.success(tr("api.without_fault.files", n=len(paths), path=out))
        step.files = [str(p) for p in paths]
        return step

    # ------------------------------------------------------------------ all steps
    def step(self, key: str) -> Step:
        """Run the step ``key`` (one of [`WITHOUT_FAULT_STEPS`][groundfault.api.WITHOUT_FAULT_STEPS])."""
        if key not in WITHOUT_FAULT_STEPS:
            raise ValueError("step %r (known: %s)" % (key, ", ".join(WITHOUT_FAULT_STEPS)))
        return getattr(self, key)()

    def run(self, steps: Sequence[str] = WITHOUT_FAULT_STEPS) -> List[Step]:
        """Run several steps in order (default: all)."""
        return [self.step(k) for k in steps]
