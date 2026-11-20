# -*- coding: utf-8 -*-
"""Phasor files: the window phasors of a recording give the same transformer node as its samples."""
import os

import numpy as np
import pytest

from groundfault import Intervals, demo, detect_roles, evaluate, i18n, open_recording, phasors, transformer

COLUMNS = ["Z_Ohm", "Z_angle_deg", "G_S", "B_S", "corr_I_hv", "corr_U_hv", "Z_low_Ohm", "Z_high_Ohm"]


@pytest.fixture(scope="module")
def node(tmp_path_factory):
    """Undisturbed transformer node with a reference clamp, 70 s (three pieces of the piecewise reading)."""
    d = tmp_path_factory.mktemp("phasors")
    path = str(d / "TRP_10_000kHz.cfg")
    truth = demo.make_undisturbed_transformer_recording(path, duration=70.0, ct_angle_deg={5: 3.0, 7: 4.0},
                                                         reference_clamp=True)
    return path, truth


def _same(a, b, rtol):
    assert list(a.order) == list(b.order) and list(a.sequence) == list(b.sequence)
    assert (a.windows == b.windows).all() and (a.reliable == b.reliable).all()
    for c in COLUMNS:
        assert np.allclose(a[c].to_numpy(float), b[c].to_numpy(float), rtol=rtol, atol=1e-9, equal_nan=True), c


def test_phasor_file_gives_the_same_mv_network(node, tmp_path):
    """From the phasor file the instrument estimate is the one of the samples – exactly with double precision, to
    seven digits with single precision – at a fraction of the size."""
    path, w = node
    kw = dict(orders=(5, 7), Z_hv=complex(0.03, 0.12), Z_up=complex(0.08, 1.92), n_boot=50)
    direct = transformer.mv_network_impedance(path, **kw)
    p64 = phasors.write_phasors(path, str(tmp_path / ("double" + phasors.PHASOR_SUFFIX)), dtype="complex128")
    p32 = phasors.write_phasors(path)
    assert p32 == os.path.splitext(path)[0] + phasors.PHASOR_SUFFIX and phasors.is_phasor_file(p32)
    assert not phasors.is_phasor_file(path) and not os.path.exists(p32 + ".tmp")
    a = transformer.mv_network_impedance(p64, **kw)
    b = transformer.mv_network_impedance(p32, **kw)
    _same(direct, a, 1e-12)
    _same(direct, b, 1e-5)
    assert np.allclose(direct.hv_share, a.hv_share, rtol=1e-12)
    assert (a.attrs["sign"], a.attrs["group"]) == (direct.attrs["sign"], direct.attrs["group"])
    assert a.attrs["ratio"] == pytest.approx(direct.attrs["ratio"], rel=1e-12)
    assert os.path.getsize(p32) < os.path.getsize(os.path.splitext(path)[0] + ".dat") / 50


def test_phasor_recording_like_a_recording(node):
    """``open_recording`` opens the file; names, units, start, roles and the windows are those of the recording."""
    path, w = node
    rec = open_recording(path)
    p = phasors.write_phasors(rec, orders=(5, 7))
    with open_recording(p) as ph:
        assert isinstance(ph, phasors.PhasorRecording) and ph.file_format == "phasors"
        assert ph.channel_names == rec.channel_names and ph.units == rec.units and ph.fs == rec.fs
        assert ph.duration_s == pytest.approx(rec.duration_s) and ph.t_start == rec.t_start
        assert ph.orders == [1, 5, 7] and ph.T_win == 0.2 and ph.n_windows == 350
        assert ph.source == os.path.basename(path) and ph.intervals == [(0.0, rec.duration_s)]
        assert ph.index("I1") == rec.index("I1") and ph.index(2) == 2
        assert ph.roles.line_to_earth == detect_roles(rec.channel_names, rec.units).line_to_earth
        assert ph.info()["windows"] == 350 and "350 windows" in repr(ph)
        pieces = ph.window_blocks()
        assert [len(b.t_mid) for b in pieces] == [150, 150, 50] and pieces[0].ix(5) == 1
        assert len(ph.window_blocks(10.0, 20.0)[0].t_mid) == 50
        assert ph.window_blocks(10.05, 10.3) == []                      # no whole window
        with pytest.raises(KeyError):
            ph.index("no such channel")
        with pytest.raises(IndexError):
            ph.index(99)


def test_series_transformer_and_reference_clamp_from_phasor_files(node, tmp_path):
    """The series of recordings, the transformer impedance and the angle error against a reference clamp work with
    phasor files – also mixed with recordings."""
    path, w = node
    other = str(tmp_path / "TRP_02_10_000kHz.cfg")
    demo.make_undisturbed_transformer_recording(other, duration=30.0, seed=41)
    files = [phasors.write_phasors(path, orders=(5, 7)), phasors.write_phasors(other, orders=(5, 7))]
    ta, pa = transformer.mv_network_series([path, other], (5, 7), n_boot=10)
    tb, pb = transformer.mv_network_series(files, (5, 7), n_boot=10)
    tc, pc = transformer.mv_network_series([files[0], other], (5, 7), n_boot=10)
    assert list(tb.recording) == ["TRP_10_000kHz.phasors", "TRP_10_000kHz.phasors", "TRP_02_10_000kHz.phasors",
                                  "TRP_02_10_000kHz.phasors"]
    assert list(ta.start) == list(tb.start)
    for a, b in ((ta, tb), (pa, pb), (pa, pc)):
        assert np.allclose(a.Z_Ohm, b.Z_Ohm, rtol=1e-5) and np.allclose(a.Z_angle_deg, b.Z_angle_deg, atol=1e-3)
    za = transformer.transformer_impedance(path, (1, 5, 7))
    zb = transformer.transformer_impedance(files[0], (1, 5, 7)).set_index("order")
    for m in (5, 7):                                  # single precision: the harmonic orders to seven digits
        assert np.allclose(za.set_index("order").loc[m, "Z_T_Ohm"], zb.loc[m, "Z_T_Ohm"], rtol=1e-5)
    exact = phasors.write_phasors(path, str(tmp_path / ("exact" + phasors.PHASOR_SUFFIX)), dtype="complex128")
    zc = transformer.transformer_impedance(exact, (1, 5, 7))             # double precision: also the fundamental,
    assert np.allclose(za.Z_T_Ohm, zc.Z_T_Ohm, rtol=1e-9) and np.allclose(za.ratio, zc.ratio, rtol=1e-9)   # a small
    #                                                                     difference of large voltages
    ra = transformer.ct_angle_from_reference(path, "I1", "IRef", orders=(1, 5, 7))
    rb = transformer.ct_angle_from_reference(files[0], "I1", "IRef", orders=(1, 5, 7))
    assert np.allclose(ra.angle_deg, rb.angle_deg, atol=0.02) and np.allclose(ra.ratio, rb.ratio, rtol=1e-3)
    assert (ra.windows == rb.windows).all() and rb.angle_deg[1] == pytest.approx(w["ct_angle_deg"][5], abs=0.05)


def test_ranges_and_roles_are_kept(node, tmp_path):
    """Ranges limit the file, and the roles given when writing are those of the opened file."""
    path, w = node
    rec = open_recording(path)
    full = detect_roles(rec.channel_names, rec.units)
    i3 = rec.channel_names[full.line_currents[2]]
    two = detect_roles(rec.channel_names, rec.units, {i3: None})
    p = phasors.write_phasors(rec, str(tmp_path / ("two" + phasors.PHASOR_SUFFIX)), orders=(5,), roles=two,
                              intervals=[(0.0, 20.0), (40.0, 60.0)])
    ph = phasors.open_phasors(p)
    assert ph.roles.line_currents is None and ph.roles.line_currents_completed == full.line_currents[:2] + [None]
    assert ph.n_windows == 200 and ph.intervals == [(0.0, 20.0), (40.0, 60.0)]
    a = transformer.mv_network_impedance(rec, (5,), intervals=[(0.0, 20.0), (40.0, 60.0)], roles=two, n_boot=10)
    b = transformer.mv_network_impedance(p, (5,), intervals=[(0.0, 20.0), (40.0, 60.0)], n_boot=10)
    assert np.allclose(a.Z_Ohm, b.Z_Ohm, rtol=1e-5) and (a.windows == b.windows).all()
    assert any("I_L1 + I_L2 + I_L3" in h for h in b.attrs["hints"])
    c = transformer.mv_network_impedance(p, (5,), intervals=[(0.0, 60.0)], n_boot=10)   # only what the file covers
    assert (c.windows == 200).all()


def test_corrections_are_applied_when_the_file_is_opened(node, tmp_path):
    """The file holds the values as recorded – also when written from a corrected recording; the corrections file of
    the campaign applies to the phasor file of a recording like to the recording itself."""
    from groundfault import corrections
    path, w = node
    rec = open_recording(path)
    plain = phasors.open_phasors(phasors.write_phasors(rec, str(tmp_path / ("plain" + phasors.PHASOR_SUFFIX))))
    rec.set_correction("I1", 2.0, source="test")
    again = phasors.open_phasors(phasors.write_phasors(rec, str(tmp_path / ("corr" + phasors.PHASOR_SUFFIX))))
    j = rec.index("I1")
    assert np.allclose(again.X, plain.X, rtol=1e-6) and np.allclose(again.rms, plain.rms, rtol=1e-6)
    assert again.corrections == [] and plain.corrections == []
    plain.set_correction("I1", -3.0, "reversed, one of three conductors", "by hand")
    assert np.allclose(plain.X[:, j], -3.0 * again.X[:, j]) and np.allclose(plain.rms[:, j], 3.0 * again.rms[:, j])
    assert plain.corrections[0]["factor_total"] == -3.0 and plain.corrections[0]["short"] == "I1"
    with pytest.raises(ValueError):
        plain.set_correction("I1", 0.0)
    # the corrections file of a campaign: all three transformer currents reversed
    camp = tmp_path / "campaign"
    (camp / "0_Notizen").mkdir(parents=True)
    (camp / "0_Notizen" / "Korrekturen.csv").write_text(
        "Datei;Kanal;Faktor;Rolle;Hauptkanal;Bemerkung\nTRP_10_*;I1;-1;;;verpolt\nTRP_10_*;I2;-1;;;verpolt\n"
        "TRP_10_*;I3;-1;;;verpolt\n", encoding="utf-8")
    p = phasors.write_phasors(path, str(camp / ("TRP_10_000kHz" + phasors.PHASOR_SUFFIX)), orders=(5, 7))
    ph, roles, corr = corrections.open_corrected(p, campaign_folder=str(camp))
    assert len(ph.corrections) == 3 and set(corr.log(ph).factor_total) == {-1.0} and corr.hints == []
    corr.apply(ph)                                                        # a second call applies nothing
    assert len(ph.corrections) == 3
    a = transformer.mv_network_impedance(path, (5, 7), sign=1.0, n_boot=10)
    b = transformer.mv_network_impedance(ph, (5, 7), sign=-1.0, roles=roles, n_boot=10)
    assert np.allclose(a.Z_Ohm, b.Z_Ohm, rtol=1e-5) and np.allclose(a.Z_angle_deg, b.Z_angle_deg, atol=1e-3)


def test_errors_of_phasor_files(node, tmp_path):
    """Missing orders, samples asked of a phasor file, other files and unknown options are named."""
    path, w = node
    p = phasors.write_phasors(path, str(tmp_path / ("few" + phasors.PHASOR_SUFFIX)), orders=(5,))
    with i18n.language("en"):
        with pytest.raises(ValueError, match="holds the orders"):
            transformer.mv_network_impedance(p, (5, 7), n_boot=5)
        with pytest.raises(phasors.PhasorError, match="not the samples"):
            evaluate(open_recording(p), Intervals((1.0, 2.0), (3.0, 4.0), (5.0, 6.0)))
        with pytest.raises(phasors.PhasorError, match="not the samples"):
            phasors.open_phasors(p).read(0, 10)
        with pytest.raises(ValueError, match="not computed"):
            phasors.write_phasors(path, str(tmp_path / ("x" + phasors.PHASOR_SUFFIX)), orders=(5, 999))
        with pytest.raises(ValueError, match="complex64"):
            phasors.write_phasors(path, dtype="float32")
        with pytest.raises(ValueError, match="shorter than one window"):
            phasors.write_phasors(path, str(tmp_path / ("y" + phasors.PHASOR_SUFFIX)), intervals=[(1.0, 1.1)])
        bad = str(tmp_path / ("bad" + phasors.PHASOR_SUFFIX))
        np.savez(bad, something=np.zeros(3))
        with pytest.raises(phasors.PhasorError, match="not a phasor file"):
            open_recording(bad)
    with pytest.raises(ValueError, match="Zeigerdatei"):
        transformer.mv_network_impedance(p, (7,), n_boot=5)


def test_settings_that_a_phasor_file_cannot_follow_are_named(node, tmp_path):
    """The windows of a phasor file are fixed when it is written: other settings given to an evaluation are not
    applied – a hint says so instead of silence; the settings of the file and no settings give no hint."""
    from groundfault import Settings
    path, w = node
    p = phasors.write_phasors(path, str(tmp_path / ("s" + phasors.PHASOR_SUFFIX)), orders=(5, 7))
    with i18n.language("en"):
        plain = transformer.mv_network_impedance(p, (5, 7), n_boot=5)
        same = transformer.mv_network_impedance(p, (5, 7), settings=Settings(), n_boot=5)
        other = transformer.mv_network_impedance(p, (5, 7), settings=Settings(T_win=0.1, window="rect"), n_boot=5)
        zt = transformer.transformer_impedance(p, (5, 7), settings=Settings(T_win=0.1))
        direct = transformer.mv_network_impedance(path, (5, 7), settings=Settings(T_win=0.1), n_boot=5)
    assert not any("phasor file" in h for h in plain.attrs["hints"] + same.attrs["hints"] + direct.attrs["hints"])
    hint = [h for h in other.attrs["hints"] if "phasor file" in h]
    assert len(hint) == 1 and "T_win_s=0.2" in hint[0] and "T_win_s=0.1" in hint[0] and "window=rect" in hint[0]
    assert (other.windows == plain.windows).all() and (direct.windows == 2 * plain.windows).all()
    assert any("phasor file" in h and "T_win_s=0.1" in h for h in zt.attrs["hints"])
    with i18n.language("de"):
        de = transformer.mv_network_impedance(p, (5,), settings=Settings(T_win=0.1), n_boot=5)
    assert any("Zeigerdatei" in h and "wirken darauf nicht" in h for h in de.attrs["hints"])
