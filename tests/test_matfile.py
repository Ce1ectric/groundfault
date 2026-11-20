# -*- coding: utf-8 -*-
"""MAT files as recordings: Level 5 (compressed and not, both byte orders) and v7.3 (HDF5), reading as a stream,
cache, metadata of a recorder export (channel table, start time), choice of channels, time vector – checked against
scipy.io.loadmat and against the same signals written as COMTRADE."""
import datetime
import os
import struct

import numpy as np
import pytest
from scipy.io import loadmat, savemat

from groundfault import corrections, i18n, matfile, open_recording, register, write_comtrade
from groundfault.comtrade import ComtradeError
from groundfault.matfile import MatError, MatRecording

FS = 10000.0
START = datetime.datetime(2026, 7, 8, 8, 19, 15, 130450)


def _signals(n=20000, fs=FS, seed=1):
    t = np.arange(n) / fs
    rng = np.random.default_rng(seed)
    w = 2 * np.pi * 50 * t
    sig = {}
    for k, ph in enumerate((0.0, -2.0944, 2.0944)):
        sig["u_20_bb_%s" % "abc"[k]] = ("V", 16330 * np.cos(w + ph) + 450 * np.cos(5 * (w + ph) + 0.4)
                                       + rng.normal(0, 3, n))
    for k, ph in enumerate((0.0, -2.0944)):
        sig["i_Tr_20_%s" % "ab"[k]] = ("A", 260 * np.cos(w + ph - 0.7) + 40 * np.cos(5 * (w + ph) + 1.1)
                                      + rng.normal(0, 0.05, n))
    sig["i_RES_rogo3000"] = ("A", 0.3 * np.sin(w) + rng.normal(0, 0.02, n))
    return sig


def _export(path, sig, fs=FS, start=START, compressed=True, time_vector=True, table=True, fs_in_table=None):
    """A MAT file laid out like a recorder export: ``ch_<name>`` per channel, a time vector, a slow RMS channel
    (another rate and length) and a channel table with names, units and sampling rates."""
    n = len(next(iter(sig.values()))[1])
    data = {"ch_" + k: v.reshape(-1, 1) for k, (u, v) in sig.items()}
    first = next(iter(sig))
    if time_vector:
        data["ch_%s_TIME" % first] = (np.arange(n) / fs).reshape(-1, 1)
    data["ch_%s_RMS" % first] = np.full((int(n / fs), 1), 11547.0)
    if table:
        rows = [("ch_" + k, k, u, fs_in_table or fs) for k, (u, v) in sig.items()]
        rows += [("ch_%s_RMS" % first, first + "_RMS", "V", 1.0), ("ch_%s_TIME" % first, first + "_TIME", "s", fs)]
        tab = np.empty((len(rows), 1), dtype=[("Matlab_Varname", "O"), ("Recorder_Channelname", "O"), ("Unit", "O"),
                                               ("Samplerate [Hz]", "O"), ("Sampletype", "O")])
        for k, r in enumerate(rows):
            tab[k, 0] = r + ("WAVEFORM",)
        data["meta_channel_lookup_table"] = tab
    if start is not None:
        data["meta_rec_start_time_in_ns_since_1970"] = float(
            (start - datetime.datetime(1970, 1, 1)) / datetime.timedelta(microseconds=1) * 1000)
    data["meta_origin_of_file"] = {"file": "Demo_0_Ohm_001.dmd", "path": "C:/data"}
    data["meta_tool_vendor"] = "Vendor"
    data["meta_tool_name"] = "Tool"
    savemat(str(path), data, do_compression=compressed, oned_as="column")
    return str(path)


@pytest.mark.parametrize("compressed", [True, False])
def test_variables_and_values_as_scipy(tmp_path, compressed):
    rng = np.random.default_rng(3)
    data = {"col": rng.normal(size=(5000, 1)), "row": rng.normal(size=(1, 3000)).astype(np.float32),
            "i16": rng.integers(-3000, 3000, (4000, 1)).astype(np.int16), "mat": rng.normal(size=(2000, 3)),
            "integral": np.arange(500.0).reshape(-1, 1),          # MATLAB/scipy may store it as a smaller type
            "text": "Kanal Ü", "scalar": 2.5}
    p = str(tmp_path / "v.mat")
    savemat(p, data, do_compression=compressed)
    vs = {v.name: v for v in matfile.variables(p)}
    assert vs["col"].mclass == "double" and vs["col"].shape == (5000, 1) and vs["col"].is_vector
    assert vs["row"].mclass == "single" and vs["row"].shape == (1, 3000)
    assert vs["mat"].shape == (2000, 3) and not vs["mat"].is_vector and vs["text"].mclass == "char"
    assert all(v.compressed == compressed for v in vs.values())
    ref = loadmat(p)
    for name in ("col", "row", "i16", "mat", "integral"):
        x = matfile.read_variable(p, name)
        assert x.dtype == ref[name].dtype and np.array_equal(x, ref[name]), name
    assert matfile.read_variable(p, "text") == "Kanal Ü" and matfile.read_variable(p, "scalar") == 2.5
    with pytest.raises(MatError):
        matfile.read_variable(p, "missing")


def test_stream_with_tiny_pieces(tmp_path, monkeypatch):
    """Decompression and conversion in pieces that do not fit the element boundaries give the same values."""
    rng = np.random.default_rng(4)
    x = np.cumsum(rng.normal(size=(30011, 1)), axis=0)
    p = str(tmp_path / "s.mat")
    savemat(p, {"x": x, "y": x[:, 0].astype(np.float32)}, do_compression=True, oned_as="column")
    monkeypatch.setattr(matfile, "_CHUNK", 7)
    monkeypatch.setattr(matfile, "_OUT", 13)
    monkeypatch.setattr(matfile, "_ELEMENTS", 5)
    assert np.array_equal(matfile.read_variable(p, "x"), x)
    assert np.array_equal(matfile.read_variable(p, "y"), loadmat(p)["y"])


def _big_endian_mat(path, x):
    """A Level-5 file in big-endian byte order (written by hand: header, one double column vector)."""
    def el(t, payload):
        pad = (-len(payload)) % 8
        return struct.pack(">II", t, len(payload)) + payload + b"\0" * pad
    body = el(6, struct.pack(">II", 6, 0)) + el(5, struct.pack(">2i", len(x), 1)) + el(1, b"x") + el(9, x.astype(">f8").tobytes())
    head = b"MATLAB 5.0 MAT-file, written by hand".ljust(116, b" ") + b"\0" * 8 + struct.pack(">H", 0x0100) + b"MI"
    with open(path, "wb") as f:
        f.write(head + el(14, body))


def test_big_endian_file(tmp_path):
    x = np.linspace(-1, 1, 777)
    p = str(tmp_path / "be.mat")
    _big_endian_mat(p, x)
    assert np.array_equal(matfile.read_variable(p, "x")[:, 0], x)
    assert np.array_equal(loadmat(p)["x"][:, 0], x)                     # the file is valid for scipy as well


def test_recording_as_comtrade(tmp_path):
    sig = _signals()
    p_mat = _export(tmp_path / "rec.mat", sig)
    p_cfg = str(tmp_path / "rec.cfg")
    write_comtrade(p_cfg, sig, FS, file_format="FLOAT32", t_start=START)
    with open_recording(p_mat, emit_warnings=False) as m, open_recording(p_cfg) as c:
        assert isinstance(m, MatRecording) and m.file_format == "MAT" and m.revision == "5"
        assert m.channel_names == list(sig) == c.channel_names and m.units == c.units
        assert m.variables == ["ch_" + k for k in sig]
        assert m.fs == FS and m.n == c.n and m.duration_s == pytest.approx(c.duration_s)
        assert m.t_start == START and m.time_variable == "ch_u_20_bb_a_TIME"
        assert m.skipped == ["u_20_bb_a_RMS"] and any("RMS" in w for w in m.warnings)
        assert m.station == "Demo_0_Ohm_001" and m.device == "Vendor Tool"
        assert m.fs_cfg == FS and m.fs_timestamps == pytest.approx(FS, rel=1e-9)
        x, y = m.read(0, m.n), c.read(0, c.n)
        span = np.max(np.abs(y), axis=0)
        assert np.max(np.abs(x - y) / span) < 1e-6
        t, xm = m.read_time(0.5, 0.7, ["u_20_bb_a", "i_Tr_20_b"])
        assert xm.shape == (2000, 2) and t[0] == pytest.approx(0.5)
        tm, rm = m.rms_trend(window_s=0.02)
        tc, rc = c.rms_trend(window_s=0.02)
        assert np.allclose(rm, rc, rtol=1e-5)
        _, lo, hi = m.envelope(200)
        _, lo2, hi2 = c.envelope(200)
        assert np.allclose(lo, lo2, rtol=1e-5, atol=1e-3) and np.allclose(hi, hi2, rtol=1e-5, atol=1e-3)
        assert m.timestamps_us(0, 3).tolist() == [0.0, 100.0, 200.0] and m.sample_numbers(0, 2).tolist() == [1, 2]
        assert m.digital_values(0, 5).shape == (5, 0)
        info = m.info()
        assert info["format"] == "MAT" and info["skipped"] == ["u_20_bb_a_RMS"] and info["cache"] == m.cache_path
        assert list(m.channel_table().variable) == m.variables
        assert "MatRecording rec.mat" in repr(m)
        m.set_correction("i_Tr_20_a", 10.0, "Zange 1/10")
        assert np.allclose(m.read(0, 10, "i_Tr_20_a")[:, 0], 10 * x[:10, 3])


def test_cache_reuse_partial_and_clear(tmp_path):
    sig = _signals(8000)
    p = _export(tmp_path / "c.mat", sig)
    cache = str(tmp_path / "cache")
    with matfile.open_mat(p, channels=["u_*"], cache_dir=cache) as rec:
        assert rec.channel_names == ["u_20_bb_a", "u_20_bb_b", "u_20_bb_c"] and rec.cache_path is None
        rec.load()
        folder = rec.cache_path
        first = {f: os.path.getmtime(os.path.join(folder, f)) for f in os.listdir(folder) if f.endswith(".bin")}
        assert len(first) == 3 and folder.startswith(cache)
    with matfile.open_mat(p, cache_dir=cache, dtype="float64") as exact, \
            matfile.open_mat(p, cache=False, dtype="float64") as memory:
        a, b = exact.read(0, exact.n), memory.read(0, memory.n)
        assert memory.cache_path is None and np.array_equal(a, b)
        assert np.array_equal(a[:, 0], loadmat(p)["ch_u_20_bb_a"][:, 0])          # float64: exactly as stored
    with matfile.open_mat(p, cache_dir=cache) as rec:
        rec.load()
        files = {f: os.path.getmtime(os.path.join(folder, f)) for f in os.listdir(folder) if f.endswith(".bin")}
    assert all(files[f] == t for f, t in first.items())                            # reused, not written again
    assert len([f for f in files if f.endswith(".f4.bin")]) == 6
    assert matfile.clear_cache(p, cache_dir=cache) > 0 and not os.path.exists(folder)
    assert matfile.clear_cache(p, cache_dir=cache) == 0


def test_cache_folder(monkeypatch, tmp_path):
    monkeypatch.setenv(matfile.CACHE_ENV, str(tmp_path / "gf"))
    assert matfile.cache_dir() == str(tmp_path / "gf")
    monkeypatch.delenv(matfile.CACHE_ENV)
    assert "groundfault" in matfile.cache_dir()


def test_sampling_rate_and_start(tmp_path):
    sig = _signals(4000)
    p = _export(tmp_path / "t.mat", sig, table=False, start=None)          # only a time vector
    with matfile.open_mat(p, cache=False, emit_warnings=False) as rec:
        assert rec.fs == pytest.approx(FS) and "ch_u_20_bb_a_TIME" in rec.fs_source and rec.t_start is None
        assert rec.units == ["V", "V", "V", "A", "A", "A"]                       # from the first letter
    with matfile.open_mat(p, fs=5000.0, start="2026-07-08T08:00:00+02:00", cache=False,
                          emit_warnings=False) as rec:
        assert rec.fs == 5000.0 and rec.t_start == datetime.datetime(2026, 7, 8, 6, 0)
    q = str(tmp_path / "f.mat")
    savemat(q, {"u1": np.zeros((100, 1)), "u2": np.ones((100, 1)), "Fs": 1000.0})
    with matfile.open_mat(q, cache=False) as rec:
        assert rec.fs == 1000.0 and "Fs" in rec.fs_source
    r = str(tmp_path / "n.mat")
    savemat(r, {"u1": np.zeros((100, 1))})
    with pytest.raises(MatError):
        matfile.open_mat(r)
    d = _export(tmp_path / "d.mat", sig, fs_in_table=FS * 1.01)              # table and time vector disagree
    with pytest.warns(UserWarning):
        rec = matfile.open_mat(d, cache=False)
    assert rec.fs == pytest.approx(FS * 1.01) and any("Zeitbasis" in w for w in rec.warnings)


def test_gap_in_the_time_vector(tmp_path):
    n = 3000
    t = np.arange(n) / FS
    t[2000:] += 0.25                                                          # a gap of 0.25 s
    p = str(tmp_path / "g.mat")
    savemat(p, {"u1": np.zeros((n, 1)), "u2": np.zeros((n, 1)), "time": t.reshape(-1, 1)})
    rec = matfile.open_mat(p, cache_dir=str(tmp_path / "c"), emit_warnings=False)
    assert not any("gleichmäßig" in w for w in rec.warnings)                 # checked when the data are read
    with pytest.warns(UserWarning, match="gleichmäßig"):
        matfile.open_mat(p, cache_dir=str(tmp_path / "c")).load()
    rec.load()
    assert any("1 Schritt(e)" in w and "0,450000 s" in w for w in rec.warnings)   # first sample after the gap
    assert rec.fs == pytest.approx(FS)                                            # median step, not the span
    again = matfile.open_mat(p, cache_dir=str(tmp_path / "c"), emit_warnings=False).load()   # stored check
    assert any("gleichmäßig" in w for w in again.warnings)


def test_matrix_and_choice_of_channels(tmp_path):
    p = str(tmp_path / "m.mat")
    data = np.column_stack([np.arange(500.0), -np.arange(500.0), np.ones(500)])
    savemat(p, {"data": data, "other": np.zeros((200, 1)), "fs": 100.0})
    with matfile.open_mat(p, cache=False, emit_warnings=False) as rec:
        assert rec.channel_names == ["data_1", "data_2", "data_3"] and rec.skipped == ["other"]
        assert np.array_equal(rec.read(0, 500), data) and rec.variables == ["data_1", "data_2", "data_3"]
    with matfile.open_mat(p, channels="other", cache=False) as rec:
        assert rec.channel_names == ["other"] and rec.n == 200
    with matfile.open_mat(p, channels=["data_3", "data_1"], cache_dir=str(tmp_path / "c")) as rec:
        assert rec.channel_names == ["data_3", "data_1"]
        assert np.array_equal(rec.read(0, 500), data[:, [2, 0]])
    with pytest.raises(MatError):
        matfile.open_mat(p, channels=["nope"])
    with pytest.raises(MatError):
        matfile.open_mat(p, channels=["data_1", "other"])


def test_errors(tmp_path):
    p = tmp_path / "x.mat"
    p.write_bytes(b"no MAT file at all" * 20)
    with pytest.raises(ComtradeError):                       # MatError is a ComtradeError
        open_recording(str(p))
    q = str(tmp_path / "v4.mat")
    savemat(q, {"x": np.arange(5.0)}, format="4")
    with pytest.raises(MatError, match="Stufe 4"):
        matfile.variables(q)
    r = str(tmp_path / "cut.mat")
    savemat(r, {"x": np.random.default_rng(1).normal(size=(5000, 1)), "y": np.ones((5000, 1))})
    with open(r, "rb") as f:
        raw = f.read()
    with open(r, "wb") as f:
        f.write(raw[:len(raw) - 1000])
    with pytest.raises(MatError, match="abgeschnitten"):
        matfile.open_mat(r)
    s = str(tmp_path / "z.mat")
    savemat(s, {"zc": (np.arange(100.0) + 1j).reshape(-1, 1), "u": np.zeros((100, 1)), "fs": 10.0})
    with pytest.warns(UserWarning, match="komplex"):
        rec = matfile.open_mat(s, cache=False)
    assert np.array_equal(rec.read(0, 100, "zc")[:, 0], np.arange(100.0))
    with i18n.language("en"):
        with pytest.raises(MatError, match="not a MATLAB MAT file"):
            matfile.variables(str(p))


def test_v73_hdf5(tmp_path):
    h5py = pytest.importorskip("h5py")
    p = str(tmp_path / "v73.mat")
    n = 5000
    sig = _signals(n)
    with h5py.File(p, "w", userblock_size=512) as f:
        for k, (u, v) in sig.items():
            d = f.create_dataset("ch_" + k, data=v.reshape(1, -1))     # MATLAB n×1 → HDF5 (1, n)
            d.attrs["MATLAB_class"] = np.bytes_("double")
        d = f.create_dataset("time", data=(np.arange(n) / FS).reshape(1, -1))
        d.attrs["MATLAB_class"] = np.bytes_("double")
        d = f.create_dataset("matrix", data=np.arange(12.0).reshape(3, 4))   # MATLAB 4×3
        d.attrs["MATLAB_class"] = np.bytes_("double")
        d = f.create_dataset("note", data=np.array([[ord(c)] for c in "Trafo"], dtype=np.uint16))
        d.attrs["MATLAB_class"] = np.bytes_("char")
        g = f.create_group("info")
        g.attrs["MATLAB_class"] = np.bytes_("struct")
        d = g.create_dataset("fs", data=np.array([[FS]]))
        d.attrs["MATLAB_class"] = np.bytes_("double")
    with open(p, "r+b") as f:
        f.write(b"MATLAB 7.3 MAT-file, written by a test".ljust(116, b" ") + b"\0" * 8 + struct.pack("<H", 0x0200) + b"IM")
    vs = {v.name: v for v in matfile.variables(p)}
    assert vs["ch_u_20_bb_a"].shape == (n, 1) and vs["matrix"].shape == (4, 3) and vs["info"].mclass == "struct"
    assert np.array_equal(matfile.read_variable(p, "matrix"), np.arange(12.0).reshape(3, 4).T)
    assert matfile.read_variable(p, "note") == "Trafo" and matfile.read_variable(p, "info") == {"fs": FS}
    with matfile.open_mat(p, cache_dir=str(tmp_path / "c"), emit_warnings=False) as rec:
        assert rec.revision == "7.3" and rec.fs == pytest.approx(FS) and rec.time_variable == "time"
        assert sorted(rec.channel_names) == sorted("ch_" + k for k in sig)     # HDF5: alphabetical order
        x = rec.read(0, n, "ch_u_20_bb_a")
        assert np.allclose(x[:, 0], sig["u_20_bb_a"][1], rtol=1e-6, atol=1e-3)


def test_register_and_corrections(tmp_path):
    base = tmp_path / "work"
    camp = base / "01_Messkampagnen" / "2026-01-15_Demo"
    raw = camp / "1_Rohdaten" / "UW_Trafo"
    raw.mkdir(parents=True)
    (camp / "0_Notizen").mkdir()
    p = _export(raw / "aufzeichnung_0Ohm.mat", _signals(6000))
    (camp / "0_Notizen" / "Korrekturen.csv").write_text(
        "Datei;Kanal;Faktor;Rolle;Hauptkanal;Abstand_m;Bemerkung\n"
        "*.mat;u_20_bb_a;;u_l1e;;;\n*.mat;u_20_bb_b;;u_l2e;;;\n*.mat;u_20_bb_c;;u_l3e;;;\n"
        "*.mat;i_Tr_20_a;10;i_l1;;;Zange 1/10\n*.mat;i_Tr_20_b;;i_l2;;;\n*.mat;i_RES_rogo3000;;i_res;ja;;\n",
        encoding="utf-8")
    df = register.scan(str(base))
    row = df[df.file == "aufzeichnung_0Ohm.mat"].iloc[0]
    assert row.site == "UW_Trafo" and row.fs_Hz == FS and row.duration_s == pytest.approx(0.6)
    assert row.kind == "instantaneous" and "u_20_bb_a" in row.channels and row.start_cfg.startswith("2026-07-08")
    rec, roles, corr = corrections.open_corrected(p, emit_warnings=False)
    assert roles.line_currents_completed == [3, 4, None] and roles.capabilities()["transformer"]
    assert roles.index("i_res") == 5 and rec._cf[3] == 10.0
    plain = open_recording(p, emit_warnings=False)
    assert np.allclose(rec.read(0, 50, "i_Tr_20_a"), 10 * plain.read(0, 50, "i_Tr_20_a"))


def test_units_of_a_mat_file_are_converted(tmp_path):
    """Channels of a MAT export in kV and mA are read in V and A – with the cache and without it."""
    sig = _signals(4000)
    scaled = {}
    for k, (u, v) in sig.items():
        scaled[k] = ("kV", v / 1e3) if u == "V" else ("mA", v * 1e3)
    a = matfile.open_mat(_export(tmp_path / "base.mat", sig), dtype="float64", cache=False)
    for cache in (False, True):
        b = matfile.open_mat(_export(tmp_path / ("pref%d.mat" % cache), scaled), dtype="float64", cache=cache)
        assert b.units == a.units and set(b.units) == {"V", "A"}
        assert {k.unit_file for k in b.analog} == {"kV", "mA"} and len(b.unit_conversions) == len(b.analog)
        assert np.allclose(a.read(0, a.n), b.read(0, b.n), rtol=1e-12, atol=1e-9)
        assert list(b.channel_table().unit_factor) == [1000.0 if u == "V" else 1e-3 for u in b.units]
        b.close()
    c = matfile.open_mat(str(tmp_path / "pref0.mat"), cache=False, scale_units=False)
    assert set(c.units) == {"kV", "mA"} and c.unit_conversions == []
    c.close(); a.close()
