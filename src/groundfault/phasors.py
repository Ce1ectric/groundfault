# -*- coding: utf-8 -*-
"""Phasor files – the window phasors of a recording instead of its samples.

Long recordings of undisturbed operation – the transformer node for the forecast without an earth fault – are large:
nine channels at 10 kHz fill more than a GB per hour. The evaluation of such a recording uses only the phasors of a
few orders per 200-ms window. A phasor file keeps exactly these: per window and channel the complex RMS phasors of
the chosen orders, the true RMS value and the frequency used, with the channel names, units and the start time. An
hour of nine channels with six orders takes about 8 MB.

[`write_phasors`][groundfault.phasors.write_phasors] computes the phasors with the window analysis of the evaluation
– piece by piece, like the transformer node reads long undisturbed ranges – and writes the file;
[`open_recording`][groundfault.comtrade.open_recording] opens it (``*.phasors.npz``) as a
[`PhasorRecording`][groundfault.phasors.PhasorRecording]. The functions of the transformer node that work on
windows take it like a recording: [`mv_network_impedance`][groundfault.transformer.mv_network_impedance],
[`mv_network_series`][groundfault.transformer.mv_network_series],
[`transformer_impedance`][groundfault.transformer.transformer_impedance] and
[`ct_angle_from_reference`][groundfault.transformer.ct_angle_from_reference]. For a whole recording the result is
the one of the samples (the same windows, the same phasors – with ``dtype="complex64"`` rounded to seven digits).

The file holds the values as recorded. Corrections (a wrong ratio, a reversed clamp – the corrections file of the
campaign, [`groundfault.corrections`][groundfault.corrections]) are applied when the file is opened, as for a
recording: a correction that is entered later needs no new phasor file.

A phasor file has no samples: the evaluation of an earth fault, the signal explorer and the diagnostics need the
recording itself. Keep the samples of at least one recording of a series, and of everything that is not undisturbed
operation.

Examples
--------
>>> from groundfault import phasors, transformer
>>> path = phasors.write_phasors("node_1200.cfg")                    # doctest: +SKIP
>>> transformer.mv_network_impedance(path, orders=(5, 7))            # doctest: +SKIP
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from typing import Dict, List, Optional, Sequence, Union

import numpy as np

from . import i18n
from .comtrade import EMPTY_LEVEL, EMPTY_SEARCH_S, leading_empty_windows
from .i18n import tr

__all__ = ["PHASOR_SUFFIX", "DEFAULT_ORDERS", "PhasorError", "PhasorRecording", "write_phasors", "open_phasors",
           "is_phasor_file"]

PHASOR_SUFFIX = ".phasors.npz"
"""File name ending of a phasor file."""
DEFAULT_ORDERS = (1, 3, 5, 7, 11, 13)
"""Orders that [`write_phasors`][groundfault.phasors.write_phasors] keeps by default (the fundamental is always
kept: it is the angle reference of the windows)."""
_FORMAT = 1

i18n.register({
    "phasors.not_a_file": {
        "en": "{path} is not a phasor file of groundfault (*{suffix}).",
        "de": "{path} ist keine Zeigerdatei von groundfault (*{suffix})."},
    "phasors.format": {
        "en": "{path}: phasor file of format {found} – this version of groundfault reads format {known}.",
        "de": "{path}: Zeigerdatei im Format {found} – diese Version von groundfault liest Format {known}."},
    "phasors.no_samples": {
        "en": "{name} is a phasor file: it holds the phasors of the windows, not the samples – use the recording "
              "itself for this evaluation.",
        "de": "{name} ist eine Zeigerdatei: Sie enthält die Zeiger der Fenster, nicht die Momentanwerte – für diese "
              "Auswertung die Aufzeichnung selbst verwenden."},
    "phasors.orders": {
        "en": "{name}: the phasor file holds the orders {have}, not {orders} – write it again with these orders.",
        "de": "{name}: Die Zeigerdatei enthält die Ordnungen {have}, nicht {orders} – mit diesen Ordnungen neu "
              "schreiben."},
    "phasors.orders_not_computed": {
        "en": "Orders {orders} are not computed by the window analysis – extend Settings.export_orders.",
        "de": "Die Ordnungen {orders} berechnet die Fensteranalyse nicht – Settings.export_orders erweitern."},
    "phasors.dtype": {
        "en": "dtype must be 'complex64' or 'complex128', not {dtype!r}.",
        "de": "dtype muss 'complex64' oder 'complex128' sein, nicht {dtype!r}."},
})


class PhasorError(ValueError):
    """A file is not a readable phasor file, or an evaluation needs the samples that a phasor file does not hold."""


def is_phasor_file(path) -> bool:
    """True if the name of ``path`` ends like a phasor file ([`PHASOR_SUFFIX`][groundfault.phasors.PHASOR_SUFFIX])."""
    return isinstance(path, (str, os.PathLike)) and os.fspath(path).lower().endswith(PHASOR_SUFFIX)


def write_phasors(recording, path: Optional[str] = None, orders: Sequence[int] = DEFAULT_ORDERS, intervals=None,
                  settings=None, roles=None, dtype: str = "complex64") -> str:
    """Compute the window phasors of a recording and write them as a phasor file.

    The windows are those of the transformer node for undisturbed operation: each range is read in pieces of
    [`IV_CHUNK_S`][groundfault.transformer.IV_CHUNK_S] (frequency estimate per piece, 200-ms windows without overlap
    by default), so [`mv_network_impedance`][groundfault.transformer.mv_network_impedance] gives the same result from
    the file as from the recording.

    Parameters
    ----------
    recording : Recording or str
        Recording, or the path of a ``.cfg`` or ``.mat`` file. The file holds the values as recorded: factors set on
        the recording ([`set_correction`][groundfault.comtrade.Recording.set_correction], the corrections file) are
        taken out again – they are applied when the phasor file is opened with the corrections of its campaign
        ([`open_corrected`][groundfault.corrections.open_corrected]).
    path : str, optional
        Path of the phasor file; default: next to the recording, its name with
        [`PHASOR_SUFFIX`][groundfault.phasors.PHASOR_SUFFIX].
    orders : sequence of int, optional
        Orders to keep (computed by the window analysis of ``settings``); the fundamental is added.
    intervals : list, optional
        Time ranges in s, ``[(t0, t1), …]``; None = the whole recording. Later evaluations can only use windows
        inside these ranges. An empty start of the recording ([`empty_start`][groundfault.comtrade.Recording.empty_start]
        of the voltages and the transformer currents) is left out and its end noted in the file.
    settings : Settings, optional
        Window analysis (window length, frequency estimation); default ``Settings()``.
    roles : RoleAssignment, optional
        Channel roles (e.g. of the corrections file). They decide the reference of the frequency estimate and are
        stored, so the file opens with the same roles; default: detected from the channel names.
    dtype : {"complex64", "complex128"}, optional
        Precision of the stored phasors: single (seven digits, half the size) or double.

    Returns
    -------
    str
        Path of the written file.

    Raises
    ------
    ValueError
        If an order is not computed, ``dtype`` is unknown or a range is shorter than one window.
    """
    from .channels import detect_roles
    from .comtrade import open_recording
    from .evaluation import Settings, _analyse, load_blocks
    from .transformer import _chunks, _node_channels, _signal_ranges

    if dtype not in ("complex64", "complex128"):
        raise ValueError(tr("phasors.dtype", dtype=dtype))
    e = settings or Settings()
    rec = open_recording(recording, emit_warnings=False) if isinstance(recording, (str, os.PathLike)) else recording
    ro = roles if roles is not None else detect_roles(rec.channel_names, rec.units)
    keep = sorted({1} | {int(m) for m in orders})
    name = os.path.basename(rec.cfg_path)
    ranges, _ = _signal_ranges(rec, intervals, ro, e.T_win)
    t_empty = rec.empty_start(_node_channels(ro)) if hasattr(rec, "empty_start") else 0.0
    cf = np.ones(len(rec.channel_names))                          # factors set on the recording: taken out again
    for c in getattr(rec, "corrections", None) or []:
        cf[rec.index(c["channel"])] = float(c["factor_total"])
    X, rms, t_mid, f1, piece = [], [], [], [], []
    k = 0
    for t0, t1 in ranges:
        for c0, c1 in _chunks(t0, t1, e.T_win):
            bl = load_blocks(rec, {"u": (c0, c1)})
            b = _analyse("undisturbed", *bl["u"], rec, ro, e)
            del bl
            missing = [m for m in keep if m not in b.orders]
            if missing:
                raise ValueError(tr("phasors.orders_not_computed", orders=missing))
            ix = [b.ix(m) for m in keep]
            X.append(b.X[:, :, ix] / cf[None, :, None]); rms.append(b.rms / np.abs(cf)[None, :]); t_mid.append(b.t_mid)
            f1.append(np.full(len(b.t_mid), b.f1["f1_used"]))
            piece.append(np.full(len(b.t_mid), k, np.int32))
            k += 1
    start = getattr(rec, "t_start", None)
    meta = dict(format=_FORMAT, source=name, channel_names=list(rec.channel_names), units=list(rec.units),
                fs_hz=float(rec.fs), duration_s=float(rec.duration_s), start=start.isoformat() if start else None,
                T_win_s=float(e.T_win), T_hop_s=float(e.T_hop or e.T_win), window=e.window, dc=e.dc,
                f_nominal_hz=float(e.f_nominal), intervals=ranges, empty_start_s=float(t_empty),
                roles={c.name: c.role for c in ro.channels}, main_channels=dict(getattr(ro, "_main", {}) or {}),
                roles_given=roles is not None, version=_version())
    path = os.fspath(path) if path is not None else os.path.splitext(rec.cfg_path)[0] + PHASOR_SUFFIX
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:                                   # written completely, then renamed
        np.savez_compressed(fh, X=np.concatenate(X).astype(dtype), rms=np.concatenate(rms).astype(np.float32),
                            t_mid=np.concatenate(t_mid).astype(np.float64), f1=np.concatenate(f1).astype(np.float64),
                            piece=np.concatenate(piece), orders=np.asarray(keep, np.int32),
                            meta=np.frombuffer(json.dumps(meta, ensure_ascii=False).encode("utf-8"), np.uint8))
    os.replace(tmp, path)
    return path


def _version() -> str:
    from . import __version__
    return __version__


class _Block:
    """The windows of a phasor file as the window analysis of an interval (the attributes the transformer node
    uses: ``X``, ``rms``, ``t_mid``, ``orders``, ``nan_window``, ``ix``, ``f1``)."""

    def __init__(self, name, t0, f1, t_mid, rms, X, orders, nan_window):
        self.name, self.t0, self.f1 = name, t0, f1
        self.t_mid, self.rms, self.X, self.orders, self.nan_window = t_mid, rms, X, orders, nan_window

    def ix(self, m: int) -> int:
        """Index of the order ``m`` in the last axis of ``X``."""
        return self.orders.index(m)


class PhasorRecording:
    """Opened phasor file – the window phasors of a recording, without its samples.

    Usually created with [`open_recording`][groundfault.comtrade.open_recording] or
    [`open_phasors`][groundfault.phasors.open_phasors]. It carries what the window-based functions of the transformer
    node need of a recording; reading samples raises [`PhasorError`][groundfault.phasors.PhasorError].

    Parameters
    ----------
    path : str
        Path of the phasor file.

    Attributes
    ----------
    cfg_path, dat_path : str
        Path of the phasor file (the names follow [`Recording`][groundfault.comtrade.Recording]).
    file_format : str
        ``"phasors"``.
    source : str
        File name of the recording the phasors were computed from.
    channel_names, units : list of str
        Channels of the recording.
    fs : float
        Sampling rate of the recording in Hz.
    duration_s : float
        Duration of the recording in s.
    t_start : datetime.datetime or None
        Time of the first sample of the recording.
    orders : list of int
        Orders in the file.
    T_win : float
        Window length in s.
    intervals : list of tuple
        Time ranges of the recording that the file covers.
    corrections : list of dict
        Corrections applied to the opened file
        ([`set_correction`][groundfault.phasors.PhasorRecording.set_correction]), as for a recording.
    roles : RoleAssignment
        Channel roles: those given to [`write_phasors`][groundfault.phasors.write_phasors], else detected from the
        channel names.
    t_mid : numpy.ndarray
        Window centres in s from the start of the recording.
    X : numpy.ndarray
        Complex RMS phasors (windows × channels × orders), phase relative to the start of each window – as in the
        window analysis; the transformer node refers them to the fundamental of U_L1-L2 of the window.
    rms : numpy.ndarray
        True RMS values (windows × channels).
    f1 : numpy.ndarray
        Fundamental frequency used for each window in Hz.
    warnings : list of str
        Empty (a recording lists the findings of its reader here).
    """

    file_format = "phasors"

    def __init__(self, path: str):
        path = os.fspath(path)
        try:
            with np.load(path, allow_pickle=False) as z:
                data = {k: z[k] for k in ("X", "rms", "t_mid", "f1", "piece", "orders", "meta")}
        except (OSError, ValueError, KeyError) as exc:
            raise PhasorError(tr("phasors.not_a_file", path=path, suffix=PHASOR_SUFFIX)) from exc
        meta = json.loads(bytes(data["meta"]).decode("utf-8"))
        if meta.get("format") != _FORMAT:
            raise PhasorError(tr("phasors.format", path=path, found=meta.get("format"), known=_FORMAT))
        self.cfg_path = self.dat_path = path
        self.source = meta["source"]
        self.channel_names: List[str] = list(meta["channel_names"])
        self.units: List[str] = list(meta["units"])
        self.fs = float(meta["fs_hz"])
        self.duration_s = float(meta["duration_s"])
        self.t_start = _dt.datetime.fromisoformat(meta["start"]) if meta.get("start") else None
        self.t_trigger = None
        self.T_win = float(meta["T_win_s"])
        self.line_frequency = float(meta.get("f_nominal_hz", 50.0))
        self.intervals = [tuple(iv) for iv in meta.get("intervals", [])]
        self._empty_start_s = float(meta.get("empty_start_s") or 0.0)
        self.corrections: List[Dict[str, object]] = []
        self._cf = np.ones(len(self.channel_names))
        self.settings: Dict[str, object] = {k: meta.get(k) for k in ("T_win_s", "T_hop_s", "window", "dc",
                                                                       "f_nominal_hz")}
        self.written_with = meta.get("version", "")
        self.warnings: List[str] = []
        self.orders: List[int] = [int(m) for m in data["orders"]]
        self.X, self.rms, self.t_mid, self.f1, self._piece = (data[k] for k in ("X", "rms", "t_mid", "f1", "piece"))
        self._roles_meta = (meta.get("roles") or {}, meta.get("main_channels") or {}, bool(meta.get("roles_given")))
        self._roles = None

    # -------------------------------------------------------------- like a recording
    def __enter__(self) -> "PhasorRecording":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        """Nothing to close – the file is read completely when it is opened."""

    def __repr__(self) -> str:
        return "<PhasorRecording %s: %d channels, %d windows of %g ms, orders %s>" % (
            os.path.basename(self.cfg_path), len(self.channel_names), len(self.t_mid), 1000 * self.T_win, self.orders)

    @property
    def n_windows(self) -> int:
        """Number of windows in the file."""
        return int(len(self.t_mid))

    @property
    def roles(self):
        """Channel roles stored with the file (see the class description)."""
        if self._roles is None:
            from .channels import RoleAssignment, detect_roles
            roles, main, given = self._roles_meta
            if given:
                self._roles = RoleAssignment(self.channel_names, self.units, overrides=dict(roles),
                                             main_channel=dict(main))
            else:
                self._roles = detect_roles(self.channel_names, self.units)
        return self._roles

    def index(self, channel: Union[int, str]) -> int:
        """Index of a channel given by its index, its full name, its short name or a unique part of its name (as
        [`Recording.index`][groundfault.comtrade.Recording.index]).

        Raises
        ------
        IndexError
            For an index outside the channel range.
        KeyError
            If the name matches no channel or several channels.
        """
        names = self.channel_names
        if isinstance(channel, (int, np.integer)):
            if not 0 <= int(channel) < len(names):
                raise IndexError(tr("comtrade.index_out_of_range", index=channel, last=len(names) - 1))
            return int(channel)
        if channel in names:
            return names.index(channel)
        from .channels import short_name
        short = [i for i, nm in enumerate(names) if short_name(nm)[0].lower() == channel.lower()]
        if len(short) == 1:
            return short[0]
        hits = [i for i, nm in enumerate(names) if channel.lower() in nm.lower()]
        if len(hits) == 1:
            return hits[0]
        raise KeyError(tr("comtrade.channel_ambiguous", channel=channel, matches=[names[i] for i in hits]))

    def set_correction(self, channel: Union[int, str], factor: float, remark: str = "", source: str = "") -> int:
        """Multiply the phasors of a channel by ``factor`` (the RMS values by its magnitude) – as
        [`Recording.set_correction`][groundfault.comtrade.Recording.set_correction] does with the samples; several
        calls multiply. The file itself is not changed.

        Returns
        -------
        int
            Index of the corrected channel.

        Raises
        ------
        ValueError
            If ``factor`` is zero or not finite.
        """
        f = float(factor)
        if not np.isfinite(f) or f == 0.0:
            raise ValueError(tr("comtrade.correction_factor", channel=channel, factor=factor))
        j = self.index(channel)
        self._cf[j] *= f
        self.X[:, j, :] *= f
        self.rms[:, j] *= abs(f)
        from .channels import short_name
        self.corrections.append(dict(channel=self.channel_names[j], short=short_name(self.channel_names[j])[0],
                                     factor=f, factor_total=float(self._cf[j]), remark=str(remark),
                                     source=str(source)))
        return j

    def empty_start(self, channels=None, level: float = EMPTY_LEVEL, window_s: Optional[float] = None,
                    search_s: float = EMPTY_SEARCH_S) -> float:
        """End of an empty start of the recording in s – 0.0 if it starts with a signal (as
        [`Recording.empty_start`][groundfault.comtrade.Recording.empty_start], with the windows of the file).

        A file written by groundfault 3.8 or later holds no window of an empty start and notes where it ended; in a
        file of an earlier version the windows of an empty start are found from their RMS values, and the window in
        which the signal begins is left out as well.

        Parameters
        ----------
        channels : int, str, sequence or None, optional
            Channels to look at (see [`index`][groundfault.phasors.PhasorRecording.index]); None = all channels.
        level : float, optional
            Largest share of the usual level of a channel in an empty window.
        window_s : None, optional
            Not used: the windows of the file.
        search_s : float, optional
            Length in s of the start that is looked at.

        Returns
        -------
        float
            Time in s from which on the recording carries a signal.
        """
        if channels is None:
            idx = list(range(len(self.channel_names)))
        elif isinstance(channels, (int, np.integer, str)):
            idx = [self.index(channels)]
        else:
            idx = [self.index(c) for c in channels]
        sel = np.flatnonzero(self.t_mid - self.T_win / 2.0 < float(search_s))
        k0 = leading_empty_windows(self.rms[sel][:, idx], level) if sel.size >= 2 else 0
        found = float(self.t_mid[sel[k0]] + self.T_win / 2.0) if 0 < k0 < sel.size else 0.0
        return max(found, self._empty_start_s)

    def info(self) -> Dict[str, object]:
        """Header information: ``file``, ``format``, ``source``, ``channels``, ``fs_hz``, ``duration_s``, ``start``,
        ``windows``, ``window_s`` and ``orders``."""
        return dict(file=os.path.basename(self.cfg_path), format=self.file_format, source=self.source,
                    channels=len(self.channel_names), fs_hz=self.fs, duration_s=self.duration_s,
                    start=self.t_start.isoformat() if self.t_start else None, windows=self.n_windows,
                    window_s=self.T_win, orders=list(self.orders))

    def read(self, *args, **kwargs):
        """A phasor file has no samples.

        Raises
        ------
        PhasorError
            Always.
        """
        raise PhasorError(tr("phasors.no_samples", name=os.path.basename(self.cfg_path)))

    read_time = envelope = rms_trend = read

    # -------------------------------------------------------------- windows
    def window_blocks(self, t0: float = 0.0, t1: Optional[float] = None, orders: Optional[Sequence[int]] = None,
                      name: str = "undisturbed") -> list:
        """The windows that lie completely in ``[t0, t1]``, as window analyses – one per piece of the recording that
        the file was computed from (for the transformer node; one piece has one frequency estimate).

        Parameters
        ----------
        t0, t1 : float, optional
            Time range in s from the start of the recording; default: everything.
        orders : sequence of int, optional
            Orders that must be in the file.
        name : str, optional
            Name of the interval.

        Returns
        -------
        list
            Window analyses with ``X``, ``rms``, ``t_mid``, ``orders`` and ``nan_window``; empty without a window.

        Raises
        ------
        ValueError
            If the file lacks one of ``orders``.
        """
        if orders is not None:
            missing = [int(m) for m in orders if int(m) not in self.orders]
            if missing:
                raise ValueError(tr("phasors.orders", name=os.path.basename(self.cfg_path), have=self.orders,
                                    orders=missing))
        t1 = self.duration_s if t1 is None else float(t1)
        half = self.T_win / 2.0
        eps = 1e-9 * max(1.0, self.duration_s)
        inside = (self.t_mid - half >= float(t0) - eps) & (self.t_mid + half <= t1 + eps)
        out = []
        for k in np.unique(self._piece[inside]):
            sel = inside & (self._piece == k)
            X = self.X[sel].astype(complex)
            nan = ~np.isfinite(self.rms[sel]).all(axis=1)
            out.append(_Block(name, float(self.t_mid[sel][0] - half), dict(f1_used=float(self.f1[sel][0])),
                              self.t_mid[sel], self.rms[sel].astype(float), X, list(self.orders), nan))
        return out


def open_phasors(path: str) -> PhasorRecording:
    """Open a phasor file written by [`write_phasors`][groundfault.phasors.write_phasors].

    Raises
    ------
    PhasorError
        If the file is no phasor file or was written in a newer format.
    """
    return PhasorRecording(path)
