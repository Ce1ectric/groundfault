# -*- coding: utf-8 -*-
"""MATLAB MAT files as recordings – Level 5 (MATLAB v5 … v7, also compressed) and v7.3 (HDF5, needs ``h5py``).

Recorders and their software export measurements as MAT files: one variable per channel – a numeric vector of the
samples in physical units – and a little metadata (channel names, units, sampling rates, start time). This module
opens such a file as a [`Recording`][groundfault.comtrade.Recording], so everything that works with a COMTRADE
recording – evaluation, transformer node, signal explorer, register, corrections – works with it as well;
[`open_recording`][groundfault.comtrade.open_recording] opens ``.mat`` files directly.

Large files
-----------
Opening reads only the headers of the variables – also of a compressed file of several GB, in well under a second.
The samples are decompressed when they are first needed, as a stream (the RAM needed does not grow with the file),
into a cache: one file per channel, opened as a memory map like the ``.dat`` file of a COMTRADE recording. Later
openings use the cache directly, also with another choice of channels. The cache lies outside the measurement
folder (no copies in synchronised folders), see [`cache_dir`][groundfault.matfile.cache_dir];
[`clear_cache`][groundfault.matfile.clear_cache] removes it. The cache stores ``float32`` by default (half the
space; the rounding, 6·10⁻⁸ of the value, lies far below the resolution of a recorder), ``dtype="float64"`` keeps
the stored values exactly.

Channels and metadata
---------------------
* Every real numeric vector (n×1 or 1×n) of the most frequent length is a channel; a matrix with more rows than
  columns gives one channel per column (``<name>_1``, ``<name>_2`` …).
* A vector whose name ends in ``time`` (any letter case) is a time vector: it gives the sampling rate (checked
  against the metadata) and the time of the first sample; it is no channel. When the samples are first read, the
  whole time vector is checked for gaps.
* A struct array with one entry per variable – fields such as ``Matlab_Varname``, ``…Channelname``, ``Unit`` and
  ``Samplerate [Hz]``, the channel table of a recorder export – gives channel names, units and sampling rates.
  Of several sampling rates the highest is read; channels with a lower rate (RMS values, slow channels) are listed
  in ``skipped``.
* A scalar ``…start_time_in_ns_since_1970`` (or ``…_in_s_since_1970``) gives the start time (UTC), a scalar ``fs``
  or ``sample_rate`` the sampling rate.
* Without metadata the unit follows from the first letter of the name (``u…`` → V, ``i…`` → A).

Everything can be given explicitly (``channels``, ``fs``, ``start``, ``units``). The channel roles (MV and HV
voltages, transformer currents, fault current …) come, as for every recording, from the channel names or from the
corrections file of the campaign ([`groundfault.corrections`][groundfault.corrections], column ``role``).

Examples
--------
>>> from groundfault import open_recording
>>> with open_recording("recording.mat") as rec:                     # doctest: +SKIP
...     t, x = rec.read_time(2.0, 2.2, ["u_20_bb_a"])                # 200 ms of one channel
"""
from __future__ import annotations

import datetime as _dt
import fnmatch
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import warnings
import zlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np

from . import i18n
from .comtrade import AnalogChannel, ComtradeError, Recording
from .i18n import tr

__all__ = ["MatError", "MatVariable", "MatRecording", "variables", "read_variable", "open_mat", "cache_dir",
           "clear_cache", "CACHE_ENV"]

CACHE_ENV = "GROUNDFAULT_CACHE"
"""Environment variable with the folder of the cache (overrides the default of
[`cache_dir`][groundfault.matfile.cache_dir])."""

_MI = {1: "i1", 2: "u1", 3: "i2", 4: "u2", 5: "i4", 6: "u4", 7: "f4", 9: "f8", 12: "i8", 13: "u8"}
_MI_MATRIX, _MI_COMPRESSED, _MI_UTF8, _MI_UTF16, _MI_UTF32 = 14, 15, 16, 17, 18
_MX = {1: "cell", 2: "struct", 3: "object", 4: "char", 5: "sparse", 6: "double", 7: "single", 8: "int8",
       9: "uint8", 10: "int16", 11: "uint16", 12: "int32", 13: "uint32", 14: "int64", 15: "uint64",
       16: "function", 17: "opaque"}
_NUMERIC = {"double": "f8", "single": "f4", "int8": "i1", "uint8": "u1", "int16": "i2", "uint16": "u2",
            "int32": "i4", "uint32": "u4", "int64": "i8", "uint64": "u8", "logical": "u1"}
_HEADER_BYTES = 1 << 16        # decompressed bytes read to parse the header of a variable
_SMALL_BYTES = 1 << 22         # largest variable (bytes in the file) that is read as metadata
_CHUNK = 1 << 22               # bytes read from the file at once
_OUT = 1 << 24                 # largest piece of decompressed data at once
_ELEMENTS = 1 << 20            # samples converted at once
_HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"

i18n.register({
    "matfile.not_mat": {
        "en": "{path} is not a MATLAB MAT file (Level 5 or v7.3).",
        "de": "{path} ist keine MATLAB-MAT-Datei (Level 5 oder v7.3)."},
    "matfile.level4": {
        "en": "{path}: MAT files of Level 4 (MATLAB 4 and older) are not supported – save the file again in MATLAB "
              "(v7 or v7.3).",
        "de": "{path}: MAT-Dateien der Stufe 4 (MATLAB 4 und älter) werden nicht unterstützt – Datei in MATLAB neu "
              "speichern (v7 oder v7.3)."},
    "matfile.truncated": {
        "en": "{path}: the file ends inside the variable {name!r} – file possibly truncated.",
        "de": "{path}: Die Datei endet innerhalb der Variablen {name!r} – Datei evtl. abgeschnitten."},
    "matfile.h5py": {
        "en": "{path} is a MAT file v7.3 (HDF5); reading it needs the package h5py (pip install h5py, or "
              "groundfault[mat]).",
        "de": "{path} ist eine MAT-Datei v7.3 (HDF5); zum Lesen wird das Paket h5py gebraucht (pip install h5py "
              "oder groundfault[mat])."},
    "matfile.no_variable": {
        "en": "{path}: no variable {name!r} (variables: {names}).",
        "de": "{path}: keine Variable {name!r} (Variablen: {names})."},
    "matfile.too_large": {
        "en": "{path}: the variable {name!r} ({mclass}, {size} B) is too large to be read as metadata.",
        "de": "{path}: Die Variable {name!r} ({mclass}, {size} B) ist zu groß, um als Metadaten gelesen zu werden."},
    "matfile.no_channels": {
        "en": "{path}: no channel found – the file contains no real numeric vector{detail}.",
        "de": "{path}: kein Kanal gefunden – die Datei enthält keinen reellen numerischen Vektor{detail}."},
    "matfile.channel_unknown": {
        "en": "{path}: channel {channel!r} not found (channels: {names}).",
        "de": "{path}: Kanal {channel!r} nicht gefunden (Kanäle: {names})."},
    "matfile.lengths": {
        "en": "{path}: the chosen channels have different lengths ({lengths}) – choose channels of one sampling rate.",
        "de": "{path}: Die gewählten Kanäle sind unterschiedlich lang ({lengths}) – Kanäle einer Abtastrate wählen."},
    "matfile.skipped": {
        "en": "{count} numeric variable(s) with another sampling rate or length are no channels of this recording: "
              "{names}.",
        "de": "{count} numerische Variable(n) mit anderer Abtastrate oder Länge sind keine Kanäle dieser Aufzeichnung: "
              "{names}."},
    "matfile.complex": {
        "en": "{path}: the variable {name!r} is complex – only its real part is read.",
        "de": "{path}: Die Variable {name!r} ist komplex – nur ihr Realteil wird gelesen."},
    "matfile.no_fs": {
        "en": "{path}: sampling rate neither in the file (channel table, time vector, fs) nor given (fs=…).",
        "de": "{path}: Abtastrate weder in der Datei (Kanaltabelle, Zeitvektor, fs) noch angegeben (fs=…)."},
    "matfile.fs_file": {
        "en": "file (channel table)",
        "de": "Datei (Kanaltabelle)"},
    "matfile.fs_scalar": {
        "en": "file (variable {name})",
        "de": "Datei (Variable {name})"},
    "matfile.fs_time": {
        "en": "time vector {name}",
        "de": "Zeitvektor {name}"},
    "matfile.fs_deviation": {
        "en": "Sampling rate from the time vector ({fs_time:.6g} Hz) deviates by {deviation:.3f} % from the file "
              "({fs_file:.6g} Hz) – check the time base.",
        "de": "Abtastrate aus dem Zeitvektor ({fs_time:.6g} Hz) weicht um {deviation:.3f} % von der Datei "
              "({fs_file:.6g} Hz) ab – Zeitbasis prüfen."},
    "matfile.time_irregular": {
        "en": "Time vector {name!r} not uniform: {count} step(s) deviate from {dt:.6g} s (smallest {dt_min:.6g} s, "
              "largest {dt_max:.6g} s), the first at {t_first:.6f} s – gaps or several segments in the export; the "
              "times of the evaluation assume a uniform time axis.",
        "de": "Zeitvektor {name!r} nicht gleichmäßig: {count} Schritt(e) weichen von {dt:.6g} s ab (kleinster "
              "{dt_min:.6g} s, größter {dt_max:.6g} s), der erste bei {t_first:.6f} s – Lücken oder mehrere Abschnitte "
              "im Export; die Zeiten der Auswertung setzen eine gleichmäßige Zeitachse voraus."},
    "matfile.time_length": {
        "en": "Time vector {name!r} has {n_time} values, the channels {n} samples – not used.",
        "de": "Zeitvektor {name!r} hat {n_time} Werte, die Kanäle {n} Abtastwerte – nicht verwendet."},
    "matfile.disk_space": {
        "en": "Not enough free space for the cache of {file} in {folder}: {need:.2f} GB needed, {free:.2f} GB free – "
              "choose another folder (cache_dir=… or the environment variable {env}), read only some channels "
              "(channels=…) or keep them in memory (cache=False).",
        "de": "Zu wenig freier Platz für den Cache von {file} in {folder}: {need:.2f} GB nötig, {free:.2f} GB frei – "
              "anderen Ordner wählen (cache_dir=… oder Umgebungsvariable {env}), nur einige Kanäle lesen "
              "(channels=…) oder sie im Arbeitsspeicher halten (cache=False)."},
    "matfile.repr_channels": {
        "en": "channels", "de": "Kanäle"},
})


class MatError(ComtradeError):
    """Formal error in a MAT file (a [`ComtradeError`][groundfault.comtrade.ComtradeError], so code that handles
    reading errors of recordings catches it as well)."""


@dataclass
class MatVariable:
    """Variable of a MAT file as described by its header (no data read).

    Attributes
    ----------
    name : str
        Name of the variable.
    mclass : str
        MATLAB class: ``double``, ``single``, ``int8`` … ``uint64``, ``logical``, ``char``, ``struct``, ``cell``,
        ``object``, ``sparse`` …
    shape : tuple of int
        Dimensions as in MATLAB (e.g. ``(54056874, 1)`` for a column vector).
    complex : bool
        Complex values.
    dtype : str
        NumPy type of the stored real part (``"<f8"`` …; the storage type may be smaller than the class); ``""``
        for non-numeric variables.
    compressed : bool
        Stored compressed (Level 5).
    nbytes : int
        Bytes of the variable in the file.
    """

    name: str
    mclass: str
    shape: Tuple[int, ...]
    complex: bool = False
    dtype: str = ""
    compressed: bool = False
    nbytes: int = 0
    offset: int = 0                 # Level 5: file offset of the element tag
    data_offset: int = -1           # Level 5: offset of the real part in the element (−1: unknown, small element)
    data_nbytes: int = 0            # Level 5: bytes of the real part
    hdf5_path: str = ""             # v7.3: path of the dataset

    @property
    def size(self) -> int:
        """Number of elements."""
        return int(np.prod(self.shape)) if self.shape else 0

    @property
    def numeric(self) -> bool:
        """Real or complex numeric array (also logical)."""
        return self.mclass in _NUMERIC

    @property
    def is_vector(self) -> bool:
        """Numeric n×1 or 1×n array with n ≥ 2."""
        return self.numeric and len(self.shape) == 2 and min(self.shape) == 1 and max(self.shape) >= 2


# ====================================================================== file kind and Level-5 elements
def _file_kind(path: str) -> Tuple[str, str]:
    """``("5", "<"|">")`` for a Level-5 file (byte order), ``("7.3", "")`` for an HDF5-based file."""
    with open(path, "rb") as f:
        head = f.read(128)
        f.seek(512)
        sig = f.read(8)
    if sig == _HDF5_SIGNATURE:
        return "7.3", ""
    if len(head) == 128 and head[126:128] in (b"IM", b"MI") and b"MATLAB" in head[:116]:
        return "5", "<" if head[126:128] == b"IM" else ">"
    if len(head) >= 20 and b"MATLAB" not in head[:116]:
        for bo in "<>":
            mopt, rows, cols, imag, nlen = struct.unpack(bo + "5i", head[:20])
            if 0 <= mopt < 5000 and mopt % 10 in (0, 1, 2) and rows >= 0 and cols >= 0 and imag in (0, 1) and 0 < nlen < 64:
                raise MatError(tr("matfile.level4", path=path))
    raise MatError(tr("matfile.not_mat", path=path))


def _tag(buf, pos: int, bo: str) -> Tuple[int, int, int, int]:
    """(type, nbytes, start of the data, position of the next element) of the data element at ``pos``."""
    word = struct.unpack_from(bo + "I", buf, pos)[0]
    if word >> 16:              # small data element: type and size in one word, the data in the next four bytes
        return word & 0xFFFF, word >> 16, pos + 4, pos + 8
    nbytes = struct.unpack_from(bo + "I", buf, pos + 4)[0]
    return word, nbytes, pos + 8, pos + 8 + nbytes + (-nbytes % 8)


def _inflate_head(f, start: int, nbytes: int, limit: int) -> bytes:
    """The first ``limit`` decompressed bytes of a compressed element (fewer if it is shorter)."""
    f.seek(start)
    d = zlib.decompressobj()
    out = bytearray()
    left = nbytes
    while left > 0 and len(out) < limit:
        data = f.read(min(1 << 16, left))
        if not data:
            break
        left -= len(data)
        out += d.decompress(data, limit - len(out))
        while d.unconsumed_tail and len(out) < limit:
            out += d.decompress(d.unconsumed_tail, limit - len(out))
    return bytes(out)


def _header(buf: bytes, bo: str) -> Optional[MatVariable]:
    """Variable described by the start of an miMATRIX element (tag included); None for an empty element."""
    mtype, nbytes, d0, _ = _tag(buf, 0, bo)
    if mtype != _MI_MATRIX or nbytes == 0:
        return None
    _, _, p, q = _tag(buf, d0, bo)
    flags = struct.unpack_from(bo + "I", buf, p)[0]
    mclass = _MX.get(flags & 0xFF, str(flags & 0xFF))
    if flags & 0x0200 and mclass in _NUMERIC:
        mclass = "logical"
    _, n, p, q = _tag(buf, q, bo)
    dims = tuple(int(v) for v in struct.unpack_from(bo + "%di" % (n // 4), buf, p))
    _, n, p, q = _tag(buf, q, bo)
    name = bytes(buf[p:p + n]).decode("utf-8", "replace")
    var = MatVariable(name=name, mclass=mclass, shape=dims, complex=bool(flags & 0x0800))
    if mclass in _NUMERIC and q + 8 <= len(buf):
        t, n, p, _ = _tag(buf, q, bo)
        if t in _MI:
            var.dtype = bo + _MI[t]
            var.data_nbytes = n
            var.data_offset = p if p - q == 8 else -1          # small element: read as metadata
    return var


def _level5_variables(path: str, bo: str) -> List[MatVariable]:
    """Headers of all variables of a Level-5 file (no data decompressed)."""
    out: List[MatVariable] = []
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 128
        while pos + 8 <= size:
            f.seek(pos)
            mtype, nbytes = struct.unpack(bo + "II", f.read(8))
            if mtype == _MI_COMPRESSED:
                head = _inflate_head(f, pos + 8, nbytes, _HEADER_BYTES)
                nxt = pos + 8 + nbytes
            elif mtype == _MI_MATRIX:
                f.seek(pos)
                head = f.read(min(8 + nbytes, _HEADER_BYTES))
                nxt = pos + 8 + nbytes + (-nbytes % 8)
            else:                                   # other top-level elements are no variables
                pos += 8 + nbytes + (-nbytes % 8) if not mtype >> 16 else 8
                continue
            var = _header(head, bo) if len(head) >= 8 else None
            if var is not None:
                var.compressed = mtype == _MI_COMPRESSED
                var.offset, var.nbytes = pos, nbytes
                if nxt > size:
                    raise MatError(tr("matfile.truncated", path=path, name=var.name))
                out.append(var)
            pos = nxt
    return out


class _Element:
    """Bytes of one Level-5 variable (its miMATRIX element, tag included), decompressed on the fly and read in
    order – the RAM needed does not depend on the size of the variable."""

    def __init__(self, f, var: MatVariable, path: str):
        self._f, self._var, self._path = f, var, path
        if var.compressed:
            f.seek(var.offset + 8)
            self._left = var.nbytes
            self._z = zlib.decompressobj()
        else:
            f.seek(var.offset)
            self._left = var.nbytes + 8
            self._z = None
        self._tail = b""
        self._buf = bytearray()
        self._pos = 0

    def _pull(self) -> bytes:
        if self._z is None:
            k = min(_CHUNK, self._left)
            if k <= 0:
                return b""
            data = self._f.read(k)
            self._left -= len(data)
            return data
        while True:
            if self._tail:
                out = self._z.decompress(self._tail, _OUT)
                self._tail = self._z.unconsumed_tail
                if out:
                    return out
                continue
            if self._z.eof:
                return b""
            if self._left > 0:
                data = self._f.read(min(_CHUNK, self._left))
                if not data:
                    return b""
                self._left -= len(data)
                self._tail = data
                continue
            return self._z.flush()

    def read(self, n: int) -> bytes:
        """The next ``n`` bytes (MatError if the element ends before)."""
        while len(self._buf) - self._pos < n:
            more = self._pull()
            if not more:
                raise MatError(tr("matfile.truncated", path=self._path, name=self._var.name))
            if self._pos:
                del self._buf[:self._pos]
                self._pos = 0
            self._buf += more
        out = bytes(self._buf[self._pos:self._pos + n])
        self._pos += n
        return out

    def skip(self, n: int) -> None:
        """Skip ``n`` bytes."""
        while n > 0:
            k = min(n, _OUT)
            self.read(k)
            n -= k


def _parse_element(buf, pos: int, bo: str):
    """Python value of the miMATRIX element at ``pos`` → (value, position of the next element)."""
    mtype, nbytes, d0, nxt = _tag(buf, pos, bo)
    if mtype != _MI_MATRIX:
        raise MatError("miMATRIX expected, found type %d" % mtype)
    if nbytes == 0:
        return None, nxt
    _, _, p, q = _tag(buf, d0, bo)
    flags = struct.unpack_from(bo + "I", buf, p)[0]
    mclass = _MX.get(flags & 0xFF, "")
    _, n, p, q = _tag(buf, q, bo)
    dims = tuple(int(v) for v in struct.unpack_from(bo + "%di" % (n // 4), buf, p))
    _, n, p, q = _tag(buf, q, bo)                                 # array name (empty inside structs and cells)
    count = int(np.prod(dims)) if dims else 0
    if mclass in _NUMERIC:
        t, n, p, q = _tag(buf, q, bo)
        x = np.frombuffer(bytes(buf[p:p + n]), dtype=bo + _MI[t]).astype(_NUMERIC[mclass])
        if flags & 0x0800:
            t, n, p, q = _tag(buf, q, bo)
            x = x + 1j * np.frombuffer(bytes(buf[p:p + n]), dtype=bo + _MI[t])
        if flags & 0x0200:
            x = x.astype(bool)
        x = x.reshape(dims, order="F")
        return (x.reshape(()).item() if count == 1 else x), nxt
    if mclass == "char":
        t, n, p, q = _tag(buf, q, bo)
        raw = bytes(buf[p:p + n])
        if t == _MI_UTF8:
            chars = list(raw.decode("utf-8", "replace"))
        elif t in (_MI_UTF16, 4):
            chars = list(raw.decode("utf-16-le" if bo == "<" else "utf-16-be", "replace"))
        elif t == _MI_UTF32:
            chars = list(raw.decode("utf-32-le" if bo == "<" else "utf-32-be", "replace"))
        else:
            chars = list(raw.decode("latin-1"))
        if not dims or count == 0:
            return "", nxt
        if len(chars) != count:
            return "".join(chars), nxt
        rows = np.array(chars, dtype=object).reshape(dims, order="F")
        lines = ["".join(r) for r in rows.reshape(dims[0], -1)]
        return (lines[0] if len(lines) == 1 else lines), nxt
    if mclass in ("struct", "object"):
        if mclass == "object":
            _, n, p, q = _tag(buf, q, bo)                         # class name
        _, n, p, q = _tag(buf, q, bo)
        flen = struct.unpack_from(bo + "i", buf, p)[0]
        _, n, p, q = _tag(buf, q, bo)
        raw = bytes(buf[p:p + n])
        names = [raw[i:i + flen].split(b"\0")[0].decode("utf-8", "replace") for i in range(0, n, flen)] if flen else []
        items = []
        for _ in range(count):
            d = {}
            for fn in names:
                d[fn], q = _parse_element(buf, q, bo)
            items.append(d)
        return (items[0] if count == 1 else items), nxt
    if mclass == "cell":
        items = []
        for _ in range(count):
            v, q = _parse_element(buf, q, bo)
            items.append(v)
        return items, nxt
    return None, nxt                                               # sparse, function handle, opaque objects


def _read_small(path: str, var: MatVariable, bo: str):
    """Python value of a small Level-5 variable (metadata)."""
    if var.nbytes > _SMALL_BYTES:
        raise MatError(tr("matfile.too_large", path=path, name=var.name, mclass=var.mclass, size=var.nbytes))
    with open(path, "rb") as f:
        if var.compressed:
            f.seek(var.offset + 8)
            buf = zlib.decompress(f.read(var.nbytes))
        else:
            f.seek(var.offset)
            buf = f.read(var.nbytes + 8)
    return _parse_element(buf, 0, bo)[0]


def _fill_level5(path: str, var: MatVariable, bo: str, outs: Sequence[Optional[np.ndarray]],
                 progress=None) -> None:
    """Real part of a numeric Level-5 variable into ``outs`` – one array of the row count per column (None: column
    not wanted), read as a stream in column order (MATLAB stores column by column)."""
    rows = var.shape[0] if len(var.shape) == 2 and var.shape[1] == len(outs) else var.size
    src = np.dtype(var.dtype)
    with open(path, "rb") as f:
        el = _Element(f, var, path)
        el.skip(var.data_offset)
        for out in outs:
            done = 0
            while done < rows:
                k = min(rows - done, _ELEMENTS)
                data = el.read(k * src.itemsize)
                if out is not None:
                    out[done:done + k] = np.frombuffer(data, dtype=src)
                done += k
            if progress is not None:
                progress()


def _time_stats_level5(path: str, var: MatVariable, bo: str) -> dict:
    """First and last value, nominal step and irregular steps of a Level-5 time vector (read as a stream)."""
    src = np.dtype(var.dtype)
    n = var.size
    with open(path, "rb") as f:
        el = _Element(f, var, path)
        el.skip(var.data_offset)
        return _time_stats(lambda k: np.frombuffer(el.read(k * src.itemsize), dtype=src).astype(np.float64), n)


def _time_stats(read, n: int) -> dict:
    """Statistics of a time vector from ``read(k)`` (the next k values): first and last value, nominal step (from
    the first values) and the steps that deviate from it by more than 1 % (count, smallest and largest step, time
    of the first one)."""
    first = last = dt_ref = None
    dmin, dmax = np.inf, -np.inf
    count, t_first = 0, float("nan")
    done = 0
    while done < n:
        k = min(n - done, _ELEMENTS)
        x = read(k)
        steps = np.diff(x) if last is None else np.diff(np.concatenate(([last], x)))
        times = x[1:] if last is None else x
        if first is None:
            first = float(x[0])
        if steps.size:
            if dt_ref is None:
                dt_ref = float(np.median(steps))
            dmin, dmax = min(dmin, float(steps.min())), max(dmax, float(steps.max()))
            bad = np.flatnonzero(np.abs(steps - dt_ref) > 0.01 * abs(dt_ref)) if dt_ref else np.array([], int)
            if bad.size:
                if count == 0:
                    t_first = float(times[bad[0]])
                count += int(bad.size)
        last = float(x[-1])
        done += k
    dt = (last - first) / (n - 1) if n > 1 and last is not None else float("nan")
    return dict(first=first, last=last, n=int(n), dt=dt, dt_ref=dt_ref, dt_min=dmin, dt_max=dmax, irregular=count,
                t_first_irregular=t_first)


# ====================================================================== v7.3 (HDF5)
def _h5py(path: str):
    try:
        import h5py
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise MatError(tr("matfile.h5py", path=path)) from e
    return h5py


def _h5_class(obj) -> str:
    c = obj.attrs.get("MATLAB_class", b"")
    return c.decode("ascii", "replace") if isinstance(c, (bytes, np.bytes_)) else str(c)


def _h5_variables(path: str) -> List[MatVariable]:
    """Headers of the variables of a v7.3 file (datasets and groups at the top level)."""
    h5py = _h5py(path)
    out: List[MatVariable] = []
    with h5py.File(path, "r") as f:
        for key in f.keys():
            if key.startswith("#"):
                continue
            obj = f[key]
            cls = _h5_class(obj)
            if isinstance(obj, h5py.Dataset):
                empty = bool(obj.attrs.get("MATLAB_empty", 0))
                cplx = obj.dtype.names is not None and {"real", "imag"} <= set(obj.dtype.names)
                dt = obj.dtype["real"] if cplx else obj.dtype
                if not cls:
                    cls = {"f": "double" if dt.itemsize == 8 else "single", "i": "int%d" % (8 * dt.itemsize),
                           "u": "uint%d" % (8 * dt.itemsize)}.get(dt.kind, "")
                shape = (0, 0) if empty else tuple(int(s) for s in obj.shape[::-1])
                if len(shape) == 1:
                    shape = (shape[0], 1)
                numeric = cls in _NUMERIC and dt.kind in "fiub"
                out.append(MatVariable(name=key, mclass=cls, shape=shape, complex=cplx,
                                       dtype=dt.str if numeric else "", compressed=obj.compression is not None,
                                       nbytes=int(obj.id.get_storage_size()), data_offset=0 if numeric else -1,
                                       hdf5_path=obj.name))
            else:
                out.append(MatVariable(name=key, mclass=cls or "struct", shape=(1, 1), hdf5_path=obj.name))
    return out


def _h5_value(f, obj, h5py):
    """Python value of a v7.3 dataset or group (metadata)."""
    cls = _h5_class(obj)
    if isinstance(obj, h5py.Group):
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in obj.attrs.get("MATLAB_fields", [])]
        names = ["".join(x.decode() if isinstance(x, bytes) else str(x) for x in np.atleast_1d(n))
                 if not isinstance(n, str) else n for n in names] or list(obj.keys())
        fields = {k: obj[k] for k in names if k in obj}
        refs = {k: d for k, d in fields.items() if isinstance(d, h5py.Dataset) and d.dtype.kind == "O"}
        if fields and len(refs) == len(fields) and cls == "struct":
            sizes = {d.size for d in refs.values()}
            if len(sizes) == 1:                                  # struct array: one reference per element
                n = sizes.pop()
                rows = [{k: _h5_value(f, f[np.asarray(d[()]).T.flat[i]], h5py) for k, d in refs.items()}
                        for i in range(n)]
                return rows[0] if n == 1 else rows
        return {k: _h5_value(f, d, h5py) for k, d in fields.items()}
    if bool(obj.attrs.get("MATLAB_empty", 0)):
        return "" if cls == "char" else None
    data = obj[()]
    if obj.dtype.kind == "O":                                    # cell array: references
        return [_h5_value(f, f[r], h5py) for r in np.asarray(data).T.flat]
    x = np.asarray(data).T
    if cls == "char":
        rows = np.atleast_2d(x)
        lines = ["".join(chr(int(c)) for c in r) for r in rows]
        return lines[0] if len(lines) == 1 else lines
    if obj.dtype.names is not None and {"real", "imag"} <= set(obj.dtype.names):
        x = np.asarray(data["real"]).T + 1j * np.asarray(data["imag"]).T
    if cls == "logical":
        x = x.astype(bool)
    return x.reshape(()).item() if x.size == 1 else x


def _h5_fill(path: str, var: MatVariable, outs: Sequence[Optional[np.ndarray]], progress=None) -> None:
    """Real part of a numeric v7.3 variable into ``outs`` (one array per MATLAB column, None: not wanted)."""
    h5py = _h5py(path)
    with h5py.File(path, "r") as f:
        ds = f[var.hdf5_path]
        src = ds.fields("real") if var.complex else ds
        vector = ds.ndim == 1 or min(ds.shape) == 1
        rows = max(ds.shape) if vector else ds.shape[1]          # MATLAB rows (HDF5 stores the transpose)
        for k, out in enumerate(outs):
            if out is None:
                continue
            for a in range(0, rows, _ELEMENTS):
                b = min(rows, a + _ELEMENTS)
                if ds.ndim == 1:
                    out[a:b] = src[a:b]
                elif vector and ds.shape[0] == 1:
                    out[a:b] = src[0, a:b]
                elif vector:
                    out[a:b] = src[a:b, 0]
                else:
                    out[a:b] = src[k, a:b]                       # MATLAB column k
            if progress is not None:
                progress()


# ====================================================================== public reading functions
def variables(path: str) -> List[MatVariable]:
    """Variables of a MAT file (name, class, dimensions, storage) – only the headers are read.

    Parameters
    ----------
    path : str
        Path of the ``.mat`` file (Level 5 or v7.3).

    Returns
    -------
    list of MatVariable
        In the order of the file.

    Raises
    ------
    MatError
        If the file is no MAT file, a Level-4 file, truncated, or a v7.3 file without ``h5py``.
    """
    path = os.fspath(path)
    kind, bo = _file_kind(path)
    return _h5_variables(path) if kind == "7.3" else _level5_variables(path, bo)


def read_variable(path: str, name: str, dtype=None):
    """Read one variable of a MAT file.

    Numeric arrays are read as a stream (also compressed variables of several GB need only the RAM of the result);
    ``char``, ``struct`` and ``cell`` variables become ``str``, ``dict``/list of ``dict`` and ``list``.

    Parameters
    ----------
    path : str
        Path of the ``.mat`` file.
    name : str
        Name of the variable.
    dtype : str or numpy.dtype, optional
        Type of a numeric result (default: the MATLAB class, e.g. ``float64`` for ``double``).

    Returns
    -------
    numpy.ndarray, scalar, str, dict or list
        Numeric arrays with the MATLAB dimensions (column-major order); a 1×1 array as a scalar.

    Raises
    ------
    MatError
        If the variable does not exist or the file is defective.
    """
    path = os.fspath(path)
    kind, bo = _file_kind(path)
    vs = _h5_variables(path) if kind == "7.3" else _level5_variables(path, bo)
    var = next((v for v in vs if v.name == name), None)
    if var is None:
        raise MatError(tr("matfile.no_variable", path=path, name=name, names=", ".join(v.name for v in vs)))
    if (var.numeric and var.data_offset >= 0 and var.size > 1 and not (var.complex and var.nbytes <= _SMALL_BYTES)
            and (kind == "5" or min(var.shape) == 1)):
        if var.complex:
            warnings.warn(tr("matfile.complex", path=path, name=name), stacklevel=2)
        out = np.empty(var.size, dtype=dtype or _NUMERIC[var.mclass])
        if kind == "7.3":
            _h5_fill(path, var, [out])
        else:
            _fill_level5(path, var, bo, [out])
        if var.mclass == "logical" and dtype is None:
            out = out.astype(bool)
        return out.reshape(var.shape, order="F")
    if kind == "7.3":
        h5py = _h5py(path)
        with h5py.File(path, "r") as f:
            value = _h5_value(f, f[var.hdf5_path], h5py)
    else:
        value = _read_small(path, var, bo)
    if dtype is not None and isinstance(value, np.ndarray):
        value = value.astype(dtype)
    return value


# ====================================================================== metadata
def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _text(x) -> str:
    if x is None:
        return ""
    if isinstance(x, str):
        return x.strip()
    if isinstance(x, (list, tuple)):
        return " ".join(_text(v) for v in x).strip()
    if isinstance(x, np.ndarray) and x.size == 0:
        return ""
    return str(x).strip()


def _number(x) -> Optional[float]:
    try:
        v = float(np.asarray(x, dtype=float).reshape(-1)[0]) if np.size(x) == 1 else None
    except (TypeError, ValueError):
        return None
    return v if v is not None and np.isfinite(v) and v > 0 else None


def _channel_table(meta: Dict[str, object]) -> Dict[str, dict]:
    """``{variable: {"name", "unit", "fs"}}`` from a struct array with one entry per variable (a field that names
    the variable, e.g. ``Matlab_Varname``)."""
    for value in meta.values():
        rows = value if isinstance(value, list) else [value] if isinstance(value, dict) else []
        rows = [r for r in rows if isinstance(r, dict)]
        if not rows:
            continue
        keys = {_norm(k): k for k in rows[0]}
        var_key = next((keys[k] for k in keys if k.endswith("varname") or k in ("variable", "variablename")), None)
        if var_key is None:
            continue
        name_key = next((keys[k] for k in keys if k.endswith("channelname") or k in ("name", "channel", "label")),
                        None)
        unit_key = next((keys[k] for k in keys if k in ("unit", "units", "einheit")), None)
        fs_key = next((keys[k] for k in keys if k.startswith(("samplerate", "samplingrate", "samplefrequency",
                                                              "samplingfrequency")) or k in ("fs", "fshz")), None)
        table = {}
        for r in rows:
            v = _text(r.get(var_key))
            if v:
                table[v] = dict(name=_text(r.get(name_key)) if name_key else "",
                                unit=_text(r.get(unit_key)) if unit_key else "",
                                fs=_number(r.get(fs_key)) if fs_key else None)
        if table:
            return table
    return {}


def _scalar_fs(meta: Dict[str, object]) -> Tuple[Optional[float], str]:
    for k, v in meta.items():
        if _norm(k) in ("fs", "samplerate", "samplingrate", "samplefrequency", "samplingfrequency", "fshz"):
            fs = _number(v)
            if fs:
                return fs, k
    return None, ""


_EPOCH_UNITS = (("nssince1970", 1e-9), ("ussince1970", 1e-6), ("mssince1970", 1e-3), ("ssince1970", 1.0))


def _start_time(meta: Dict[str, object]) -> Optional[_dt.datetime]:
    """Start time (UTC, without time zone) from ``…start_time_in_ns_since_1970`` (or µs, ms, s) or an ISO text
    ``start_time``."""
    for k, v in meta.items():
        nk = _norm(k)
        if "start" not in nk or "time" not in nk:
            continue
        if isinstance(v, str):
            try:
                t = _dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
            except ValueError:
                continue
            return t.astimezone(_dt.timezone.utc).replace(tzinfo=None) if t.tzinfo else t
        for suffix, scale in _EPOCH_UNITS:
            if nk.endswith(suffix):
                x = _number(v)
                if x:
                    return _dt.datetime(1970, 1, 1) + _dt.timedelta(microseconds=round(x * scale * 1e6))
    return None


def _tool(meta: Dict[str, object]) -> str:
    parts = []
    for suffix in ("toolvendor", "toolname", "toolversion"):
        for k, v in meta.items():
            if _norm(k).endswith(suffix) and _text(v):
                parts.append(_text(v))
                break
    return " ".join(dict.fromkeys(parts))


def _origin(meta: Dict[str, object]) -> str:
    for k, v in meta.items():
        if _norm(k).endswith("originoffile") and isinstance(v, dict):
            name = _text(v.get("file"))
            if name:
                return os.path.splitext(os.path.basename(name.replace("\\", "/")))[0]
    return ""


def _unit_from_name(name: str) -> str:
    m = re.match(r"^(?:ch_)?([uUiI])(?:[_\d]|$)", name)
    return {"u": "V", "i": "A"}.get(m.group(1).lower(), "") if m else ""


# ====================================================================== cache
def cache_dir() -> str:
    """Folder of the cache of decompressed MAT channels.

    The environment variable ``GROUNDFAULT_CACHE`` if set, otherwise the cache folder of the user: macOS
    ``~/Library/Caches/groundfault``, Windows ``%LOCALAPPDATA%\\groundfault\\Cache``, Linux and others
    ``$XDG_CACHE_HOME/groundfault`` or ``~/.cache/groundfault``. It lies outside the measurement folders on purpose
    (no copies of several GB in synchronised folders).

    Returns
    -------
    str
        Absolute path (created when the first channel is cached).
    """
    return _default_cache_dir()


def _default_cache_dir() -> str:
    env = os.environ.get(CACHE_ENV)
    if env:
        return os.path.abspath(os.path.expanduser(env))
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Caches", "groundfault")
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local"),
                            "groundfault", "Cache")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"), "groundfault")


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:80] or "x"


def _source_folder(path: str, root: str) -> str:
    """Cache folder of one MAT file: its name, size and modification time (a changed file gets a new folder)."""
    st = os.stat(path)
    key = hashlib.sha1(("%s|%d|%d" % (os.path.basename(path), st.st_size, st.st_mtime_ns)).encode("utf-8"))
    return os.path.join(root, "mat", "%s_%s" % (_safe(os.path.splitext(os.path.basename(path))[0]),
                                                key.hexdigest()[:16]))


def clear_cache(path: Optional[str] = None, cache_dir: Optional[str] = None) -> int:
    """Remove cached channels – of one MAT file (all its versions) or all of them.

    Parameters
    ----------
    path : str, optional
        MAT file whose cache is removed; None removes the whole MAT cache.
    cache_dir : str, optional
        Folder of the cache (default [`cache_dir`][groundfault.matfile.cache_dir]).

    Returns
    -------
    int
        Bytes freed.
    """
    root = os.path.join(cache_dir or _default_cache_dir(), "mat")
    if not os.path.isdir(root):
        return 0
    prefix = _safe(os.path.splitext(os.path.basename(path))[0]) + "_" if path else ""
    freed = 0
    for entry in os.listdir(root):
        folder = os.path.join(root, entry)
        if not os.path.isdir(folder) or (prefix and not entry.startswith(prefix)):
            continue
        for dirpath, _, files in os.walk(folder):
            freed += sum(os.path.getsize(os.path.join(dirpath, x)) for x in files)
        shutil.rmtree(folder, ignore_errors=True)
    return freed


# ====================================================================== recording
@dataclass
class _Channel:
    name: str
    unit: str
    var: MatVariable
    column: int
    n: int
    fs: Optional[float]


class MatRecording(Recording):
    """Opened MAT file – metadata and, once the samples are needed, memory maps of the cached channels.

    Usually created with [`open_recording`][groundfault.comtrade.open_recording] or
    [`open_mat`][groundfault.matfile.open_mat]. It behaves like a COMTRADE
    [`Recording`][groundfault.comtrade.Recording] (``read``, ``read_time``, ``envelope``, ``rms_trend``,
    ``set_correction``, ``info`` …): ``cfg_path`` and ``dat_path`` are the path of the ``.mat`` file, ``file_format``
    is ``"MAT"``, ``revision`` the MAT version (``"5"`` or ``"7.3"``), ``fs_cfg`` the sampling rate given in the file
    (NaN without) and ``fs_timestamps`` the one of the time vector (NaN without). The values are physical values as
    stored (``a = 1``, ``b = 0``); corrections multiply them as for COMTRADE.

    Parameters
    ----------
    path : str
        Path of the ``.mat`` file.
    channels : str or sequence of str, optional
        Channels to read – names or patterns (``*``, ``?``) of channel names or of MAT variables, in this order.
        Default: all channels of the highest sampling rate (see the module description).
    fs : float, optional
        Sampling rate in Hz (overrides the file).
    start : datetime.datetime or str, optional
        Time of the first sample (overrides the file; ISO text such as ``"2026-07-08T08:19:15"``).
    units : dict, optional
        ``{channel or variable: unit}`` – overrides the units of the file.
    cache : bool, optional
        Decompress into the cache on disk (default) or keep the channels in memory.
    cache_dir : str, optional
        Folder of the cache (default [`cache_dir`][groundfault.matfile.cache_dir]).
    dtype : str, optional
        Type of the cached values, ``"float32"`` (default) or ``"float64"`` (exact).
    line_frequency : float, optional
        Nominal line frequency in Hz (a MAT file does not state it), default 50.
    scale_units : bool, optional
        Convert voltages and currents with an SI prefix (kV, mA …) to V and A
        ([`unit_scale`][groundfault.comtrade.unit_scale]), default True.

    Attributes
    ----------
    variables : list of str
        MAT variable of each analog channel (``name_<k>`` for column k of a matrix).
    skipped : list of str
        Numeric vectors that are no channel of this recording (other sampling rate or length).
    time_variable : str
        Time vector used for the sampling rate, the start and the check of the time base (``""`` without one).
    metadata : dict
        Small variables of the file (channel table, start time, origin …) as read.
    header : str
        Text of the file header (MATLAB version, platform, creation date).
    cache_path : str or None
        Folder of the cached channels once they are read (None in memory or before).
    """

    def __init__(self, path: str, channels: Union[str, Sequence[str], None] = None, fs: Optional[float] = None,
                 start: Union[_dt.datetime, str, None] = None, units: Optional[Dict[str, str]] = None,
                 cache: bool = True, cache_dir: Optional[str] = None, dtype: str = "float32",
                 line_frequency: float = 50.0, scale_units: bool = True):
        path = os.fspath(path)
        self.cfg_path = os.path.abspath(path)
        self.dat_path = self.cfg_path
        self.primary_values = True
        self.scale_units = bool(scale_units)
        self.warnings: List[str] = []
        self.corrections: List[Dict[str, object]] = []
        self.file_format = "MAT"
        self._kind, self._bo = _file_kind(self.cfg_path)
        self.revision = self._kind
        with open(self.cfg_path, "rb") as f:
            self.header = f.read(116).decode("latin-1", "replace").strip(" \0")
        self._vars = (_h5_variables(self.cfg_path) if self._kind == "7.3"
                      else _level5_variables(self.cfg_path, self._bo))
        self.metadata = self._read_metadata()
        table = _channel_table(self.metadata)
        chans, times = self._candidates(table)
        chosen = self._choose(chans, channels)
        units = units or {}
        for c in chosen:
            u = units.get(c.name, units.get(c.var.name))
            if u is not None:
                c.unit = str(u)
        self._channels = chosen
        self.analog = [AnalogChannel(number=k + 1, name=c.name, unit=c.unit, ccbm=c.var.name, min_value=float("nan"),
                                     max_value=float("nan")) for k, c in enumerate(chosen)]
        self.variables = [c.var.name if c.var.shape[1] == 1 or c.var.shape[0] == 1 else "%s_%d" % (c.var.name,
                                                                                                  c.column + 1)
                          for c in chosen]
        self._convert_units()                                     # kV, mA … → V, A (unit, unit_file, unit_factor)
        self.digital = []
        self.n = chosen[0].n
        self.skipped = [c.name for c in chans if c not in chosen]
        if self.skipped and channels is None:
            shown = self.skipped[:6] + (["…"] if len(self.skipped) > 6 else [])
            self.warnings.append(tr("matfile.skipped", count=len(self.skipped), names=", ".join(shown)))
        for c in chosen:
            if c.var.complex:
                self.warnings.append(tr("matfile.complex", path=os.path.basename(path), name=c.var.name))
        self._time = self._time_vector(times, chosen)
        self.time_variable = self._time.name if self._time is not None else ""
        self._determine_fs(fs, chosen)
        self.t_start = self._start(start)
        self.t_trigger = None
        self.line_frequency = float(line_frequency)
        self.timemult = 1.0
        self.cfg_encoding = ""
        self.station = _origin(self.metadata) or os.path.splitext(os.path.basename(path))[0]
        self.device = _tool(self.metadata)
        k = len(self.analog)
        self._a, self._b, self._fp, self._cf = np.ones(k), np.zeros(k), np.ones(k), np.ones(k)
        self._mm = None
        self._cols: Optional[List[np.ndarray]] = None
        self._cache = bool(cache)
        self._cache_root = cache_dir
        self._dtype = np.dtype(dtype or "float64")
        self.cache_path: Optional[str] = None
        self._emit = False

    # ------------------------------------------------------------------ opening
    def _read_metadata(self) -> Dict[str, object]:
        meta: Dict[str, object] = {}
        small = [v for v in self._vars if v.mclass in ("struct", "cell", "char", "object")
                 or (v.numeric and (v.size <= 16 or v.data_offset < 0))]
        if not small:
            return meta
        if self._kind == "7.3":
            h5py = _h5py(self.cfg_path)
            with h5py.File(self.cfg_path, "r") as f:
                for v in small:
                    try:
                        meta[v.name] = _h5_value(f, f[v.hdf5_path], h5py)
                    except Exception:  # unreadable metadata is no reason to refuse the recording
                        continue
            return meta
        for v in small:
            if v.nbytes > _SMALL_BYTES:
                continue
            try:
                meta[v.name] = _read_small(self.cfg_path, v, self._bo)
            except Exception:  # see above
                continue
        return meta

    def _candidates(self, table: Dict[str, dict]) -> Tuple[List[_Channel], List[_Channel]]:
        """Possible channels and time vectors (one entry per column of a matrix)."""
        chans: List[_Channel] = []
        times: List[_Channel] = []
        for v in self._vars:
            if not v.numeric or len(v.shape) != 2 or v.size < 2 or v.data_offset < 0:
                continue
            rows, cols = v.shape
            if min(rows, cols) == 1:
                n, ncol = max(rows, cols), 1
            elif rows > cols:
                n, ncol = rows, cols
            else:
                continue
            info = table.get(v.name, {})
            name = info.get("name") or v.name
            unit = info.get("unit") or _unit_from_name(name) or _unit_from_name(v.name)
            if ncol == 1 and (re.search(r"time$", v.name, re.I) or v.name.lower() == "t"):
                times.append(_Channel(name, unit or "s", v, 0, n, info.get("fs")))
                continue
            for k in range(ncol):
                nm = name if ncol == 1 else "%s_%d" % (name, k + 1)
                chans.append(_Channel(nm, unit, v, k, n, info.get("fs")))
        if not chans:
            detail = "" if not times else " (%s)" % ", ".join(t.var.name for t in times)
            raise MatError(tr("matfile.no_channels", path=self.cfg_path, detail=detail))
        return chans, times

    def _choose(self, chans: List[_Channel], channels) -> List[_Channel]:
        if channels is not None:
            pats = [channels] if isinstance(channels, str) else list(channels)
            chosen: List[_Channel] = []
            for pat in pats:
                p = str(pat).lower()
                hits = [c for c in chans if c not in chosen
                        and (fnmatch.fnmatchcase(c.name.lower(), p) or fnmatch.fnmatchcase(c.var.name.lower(), p))]
                if not hits:
                    raise MatError(tr("matfile.channel_unknown", path=os.path.basename(self.cfg_path), channel=pat,
                                      names=", ".join(c.name for c in chans)))
                chosen += hits
            lengths = sorted({c.n for c in chosen})
            if len(lengths) > 1:
                raise MatError(tr("matfile.lengths", path=os.path.basename(self.cfg_path),
                                  lengths=", ".join(str(n) for n in lengths)))
            return chosen
        groups: Dict[Tuple[float, int], List[_Channel]] = {}
        for c in chans:
            groups.setdefault((c.fs or 0.0, c.n), []).append(c)
        best = max(groups, key=lambda g: (g[0], len(groups[g]), g[1]))
        return groups[best]

    def _time_vector(self, times: List[_Channel], chosen: List[_Channel]) -> Optional[MatVariable]:
        same = [t for t in times if t.n == chosen[0].n]
        for t in times:
            if t.n != chosen[0].n and len(times) == 1:
                self.warnings.append(tr("matfile.time_length", name=t.var.name, n_time=t.n, n=chosen[0].n))
        if not same:
            return None
        names = {c.var.name.lower() for c in chosen}
        for t in same:
            base = re.sub(r"_?time$", "", t.var.name, flags=re.I).lower()
            if base in names:
                return t.var
        return same[0].var

    def _head(self, var: MatVariable, m: int) -> np.ndarray:
        """The first ``m`` values of a numeric vector."""
        out = np.empty(m)
        if self._kind == "7.3":
            h5py = _h5py(self.cfg_path)
            with h5py.File(self.cfg_path, "r") as f:
                ds = f[var.hdf5_path]
                out[:] = (ds[0, :m] if ds.ndim == 2 and ds.shape[0] == 1 else
                          ds[:m, 0] if ds.ndim == 2 else ds[:m])
            return out
        src = np.dtype(var.dtype)
        with open(self.cfg_path, "rb") as f:
            el = _Element(f, var, self.cfg_path)
            el.skip(var.data_offset)
            out[:] = np.frombuffer(el.read(m * src.itemsize), dtype=src)
        return out

    def _determine_fs(self, fs: Optional[float], chosen: List[_Channel]) -> None:
        rates = {c.fs for c in chosen if c.fs}
        fs_scalar, fs_name = _scalar_fs(self.metadata)
        fs_file = (max(rates) if rates else None) or fs_scalar
        self.fs_cfg = float(fs_file) if fs_file else float("nan")
        self.fs_timestamps = float("nan")
        self._t0 = 0.0
        if self._time is not None:
            t = self._head(self._time, min(self.n, 400_000))
            self._t0 = float(t[0])
            step = float(np.median(np.diff(t))) if t.size >= 3 else 0.0       # robust against a gap
            if step > 0:
                self.fs_timestamps = 1.0 / step
        if fs:
            self.fs = float(fs)
            self.fs_source = tr("comtrade.fs_manual")
        elif fs_file:
            self.fs = float(fs_file)
            self.fs_source = tr("matfile.fs_file") if rates else tr("matfile.fs_scalar", name=fs_name)
        elif np.isfinite(self.fs_timestamps):
            self.fs = self.fs_timestamps
            self.fs_source = tr("matfile.fs_time", name=self._time.name)
        else:
            raise MatError(tr("matfile.no_fs", path=self.cfg_path))
        if np.isfinite(self.fs_cfg) and np.isfinite(self.fs_timestamps) \
                and abs(self.fs_timestamps / self.fs_cfg - 1.0) > 0.005:
            self.warnings.append(tr("matfile.fs_deviation", fs_time=self.fs_timestamps,
                                    deviation=100 * (self.fs_timestamps / self.fs_cfg - 1), fs_file=self.fs_cfg))

    def _start(self, start) -> Optional[_dt.datetime]:
        if start is not None:
            t = _dt.datetime.fromisoformat(start) if isinstance(start, str) else start
            return t.astimezone(_dt.timezone.utc).replace(tzinfo=None) if t.tzinfo else t
        t = _start_time(self.metadata)
        if t is not None and self._t0:
            t += _dt.timedelta(seconds=self._t0)
        return t

    # ------------------------------------------------------------------ samples
    def _fill(self, var: MatVariable, outs: Sequence[Optional[np.ndarray]]) -> None:
        if self._kind == "7.3":
            _h5_fill(self.cfg_path, var, outs)
        else:
            _fill_level5(self.cfg_path, var, self._bo, outs)

    def _by_variable(self, indices: Sequence[int]) -> Dict[str, List[int]]:
        groups: Dict[str, List[int]] = {}
        for k in indices:
            groups.setdefault(self._channels[k].var.name, []).append(k)
        return groups

    def _outs(self, k_list: List[int], arrays: Dict[int, np.ndarray]) -> List[Optional[np.ndarray]]:
        var = self._channels[k_list[0]].var
        ncol = var.shape[1] if min(var.shape) > 1 else 1
        outs: List[Optional[np.ndarray]] = [None] * ncol
        for k in k_list:
            outs[self._channels[k].column] = arrays[k]
        return outs

    def _check_time(self, folder: Optional[str]) -> None:
        """Check the whole time vector once (gaps, several segments) – stored next to the cached channels."""
        if self._time is None:
            return
        stats = None
        p = os.path.join(folder, "_time_%s.json" % _safe(self._time.name)) if folder else None
        if p and os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    stats = json.load(f)
            except (OSError, ValueError):
                stats = None
        if stats is None:
            var = self._time
            if self._kind == "7.3":
                x = np.empty(var.size)
                _h5_fill(self.cfg_path, var, [x])
                pos = [0]

                def read(k):
                    a = pos[0]
                    pos[0] += k
                    return x[a:a + k]
                stats = _time_stats(read, var.size)
            else:
                stats = _time_stats_level5(self.cfg_path, var, self._bo)
            if p:
                with open(p + ".part", "w", encoding="utf-8") as f:
                    json.dump(stats, f)
                os.replace(p + ".part", p)
        if stats.get("irregular"):
            msg = tr("matfile.time_irregular", name=self._time.name, count=stats["irregular"],
                     dt=stats.get("dt_ref") or stats["dt"], dt_min=stats["dt_min"], dt_max=stats["dt_max"],
                     t_first=stats["t_first_irregular"])
            if msg not in self.warnings:
                self.warnings.append(msg)
                if self._emit:
                    warnings.warn(msg, stacklevel=4)

    def _ensure(self) -> None:
        """Make the samples available: decompress missing channels (cache or memory) and map them."""
        if self._cols is not None:
            return
        idx = list(range(len(self._channels)))
        if not self._cache:
            arrays = {k: np.empty(self.n, dtype=self._dtype) for k in idx}
            for _, ks in self._by_variable(idx).items():
                self._fill(self._channels[ks[0]].var, self._outs(ks, arrays))
            self._check_time(None)
            self._cols = [arrays[k] for k in idx]
            return
        folder = _source_folder(self.cfg_path, self._cache_root or _default_cache_dir())
        os.makedirs(folder, exist_ok=True)
        files = [os.path.join(folder, "%s.%s.bin" % (_safe(v), self._dtype.str[1:])) for v in self.variables]
        missing = [k for k in idx if not os.path.exists(files[k])]
        if missing:
            need = len(set(files[k] for k in missing)) * self.n * self._dtype.itemsize
            free = shutil.disk_usage(folder).free
            if need > 0.98 * free:
                raise MatError(tr("matfile.disk_space", file=os.path.basename(self.cfg_path), folder=folder,
                                  need=need / 1e9, free=free / 1e9, env=CACHE_ENV))
            tag = ".part-%d" % os.getpid()
            for _, ks in self._by_variable(missing).items():
                arrays = {k: np.memmap(files[k] + tag, dtype=self._dtype, mode="w+", shape=(self.n,)) for k in ks}
                try:
                    self._fill(self._channels[ks[0]].var, self._outs(ks, arrays))
                    for k in ks:
                        arrays[k].flush()
                finally:
                    for a in arrays.values():
                        mm = getattr(a, "_mmap", None)
                        if mm is not None:
                            mm.close()
                    del arrays
                for k in ks:
                    os.replace(files[k] + tag, files[k])
        self._check_time(folder)
        self._cols = [np.memmap(files[k], dtype=self._dtype, mode="r", shape=(self.n,)) for k in idx]
        self.cache_path = folder

    def load(self) -> "MatRecording":
        """Decompress the channels now (otherwise on the first read) – e.g. in a notebook cell of its own.

        Returns
        -------
        MatRecording
            The recording itself.
        """
        self._ensure()
        return self

    def _raw(self, i0: int, i1: int, idx: Sequence[int]) -> np.ndarray:
        self._ensure()
        cols = self._cols
        return np.stack([np.asarray(cols[j][i0:i1]) for j in idx], axis=1)

    def _scale(self, raw: np.ndarray, idx: Sequence[int]) -> np.ndarray:
        x = raw.astype(np.float64)
        x *= (self._fu * self._cf)[list(idx)]
        return x

    def timestamps_us(self, i0: int = 0, i1: Optional[int] = None) -> np.ndarray:
        """Times of the samples ``[i0, i1)`` in µs after the first sample (uniform time axis ``i/fs``)."""
        i1 = self.n if i1 is None else i1
        return np.arange(i0, i1, dtype=np.float64) * (1e6 / self.fs)

    def sample_numbers(self, i0: int = 0, i1: Optional[int] = None) -> np.ndarray:
        """Sample numbers (1-based, as in COMTRADE) of the samples ``[i0, i1)``."""
        i1 = self.n if i1 is None else i1
        return np.arange(i0 + 1, i1 + 1, dtype=np.int64)

    def digital_values(self, i0: int = 0, i1: Optional[int] = None) -> np.ndarray:
        """No digital channels: an empty boolean matrix of shape (i1 − i0, 0)."""
        i1 = self.n if i1 is None else i1
        return np.zeros((max(i1 - i0, 0), 0), bool)

    # ------------------------------------------------------------------ miscellaneous
    def channel_table(self):
        """Table of the analog channels (as for COMTRADE, with the column ``variable``)."""
        df = super().channel_table()
        df.insert(2, "variable", self.variables)
        return df

    def info(self) -> Dict[str, object]:
        """Metadata of the recording: the keys of [`Recording.info`][groundfault.comtrade.Recording.info] and
        ``variables``, ``skipped``, ``time_variable``, ``header`` and ``cache``."""
        d = super().info()
        d.update(variables=list(self.variables), skipped=list(self.skipped), time_variable=self.time_variable,
                 header=self.header, cache=self.cache_path)
        return d

    def close(self) -> None:
        """Release the memory maps of the cached channels (also done by the context manager)."""
        cols, self._cols = self._cols, None
        for c in cols or []:
            mm = getattr(c, "_mmap", None)
            if mm is not None:
                try:
                    mm.close()
                except Exception:
                    pass

    def __repr__(self) -> str:
        return ("<MatRecording %s | %d %s | %.6g Hz | %.2f s | MAT %s>"
                % (os.path.basename(self.cfg_path), len(self.analog), tr("matfile.repr_channels"), self.fs,
                   self.duration_s, self.revision))


def open_mat(path: str, channels: Union[str, Sequence[str], None] = None, fs: Optional[float] = None,
             start: Union[_dt.datetime, str, None] = None, units: Optional[Dict[str, str]] = None,
             cache: bool = True, cache_dir: Optional[str] = None, dtype: str = "float32",
             line_frequency: float = 50.0, emit_warnings: bool = True, scale_units: bool = True) -> MatRecording:
    """Open a MAT file as a recording.

    [`open_recording`][groundfault.comtrade.open_recording] calls this function for ``.mat`` files with the
    defaults; call it directly to choose channels, the cache or the type of the cached values.

    Parameters
    ----------
    path : str
        Path of the ``.mat`` file.
    channels, fs, start, units, cache, cache_dir, dtype, line_frequency, scale_units
        See [`MatRecording`][groundfault.matfile.MatRecording].
    emit_warnings : bool, optional
        Issue the findings of the reader (``warnings``) as ``UserWarning``, default True.

    Returns
    -------
    MatRecording
        The opened recording (only the headers are read; the samples follow on the first read or with
        [`load`][groundfault.matfile.MatRecording.load]).

    Raises
    ------
    MatError
        For a file that is no MAT file or is defective, an unknown channel, channels of different length, a missing
        sampling rate, or a v7.3 file without ``h5py``.
    """
    rec = MatRecording(path, channels=channels, fs=fs, start=start, units=units, cache=cache, cache_dir=cache_dir,
                       dtype=dtype, line_frequency=line_frequency, scale_units=scale_units)
    rec._emit = bool(emit_warnings)
    if emit_warnings:
        for w in rec.warnings:
            warnings.warn(w, stacklevel=2)
    return rec
