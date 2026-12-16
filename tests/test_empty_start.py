# -*- coding: utf-8 -*-
"""Empty start of a recording: samples written before the inputs of the recorder deliver a signal are left out of the
undisturbed ranges – of the forecast without an earth fault (V3) and of the pre-fault interval."""
import numpy as np
import pytest

from groundfault import Intervals, demo, evaluate, i18n, open_recording, phasors, transformer
from groundfault.comtrade import Recording

EMPTY_S = 0.283           # the recorder writes almost zeros for this long …
SIGNAL_S = 0.30           # … so the signal begins in the window 0.28–0.30 s, which is left out as well


def _rewrite(src, dst, empty_s=0.0, extra=None):
    """Copy a recording as FLOAT32 (no new quantisation), its first ``empty_s`` seconds almost zero; ``extra`` adds
    channels ``{name: (unit, values)}``."""
    rec = open_recording(src)
    x = rec.read(0, rec.n)
    k = int(round(empty_s * rec.fs))
    rng = np.random.default_rng(3)
    x[:k] = 1e-4 * rng.standard_normal((k, x.shape[1]))             # almost zero, not exactly
    signals = {nm: (u, x[:, j]) for j, (nm, u) in enumerate(zip(rec.channel_names, rec.units))}
    signals.update(extra or {})
    demo.write_comtrade(dst, signals, rec.fs, file_format="FLOAT32")
    return dst


@pytest.fixture(scope="module")
def node(tmp_path_factory):
    """An undisturbed transformer node of 30 s – once as recorded, once with an empty start."""
    d = tmp_path_factory.mktemp("empty")
    src = str(d / "SRC_10_000kHz.cfg")
    truth = demo.make_undisturbed_transformer_recording(src, duration=30.0, seed=41)
    clean = _rewrite(src, str(d / "TRC_10_000kHz.cfg"))
    empty = _rewrite(src, str(d / "TRE_10_000kHz.cfg"), EMPTY_S)
    return clean, empty, truth


def test_a_recording_finds_its_empty_start(node, tmp_path):
    """The start is empty while every channel stays near zero; it ends after the window in which the signal begins.
    A channel that is zero throughout does not count; one that carries noise throughout keeps the start from being
    empty – unless the channels to look at leave it out."""
    clean, empty, _ = node
    assert open_recording(clean).empty_start() == 0.0
    rec = open_recording(empty)
    assert rec.empty_start() == pytest.approx(SIGNAL_S)
    assert rec.empty_start(channels=[0, 1, 2]) == pytest.approx(SIGNAL_S)
    n = rec.n
    zero = _rewrite(empty, str(tmp_path / "TRZ_10_000kHz.cfg"), extra={"Spare": ("V", np.zeros(n))})
    assert open_recording(zero).empty_start() == pytest.approx(SIGNAL_S)
    noise = np.random.default_rng(7).standard_normal(n)
    noisy = open_recording(_rewrite(empty, str(tmp_path / "TRN_10_000kHz.cfg"), extra={"Spare": ("V", noise)}))
    assert noisy.empty_start() == 0.0
    assert noisy.empty_start(channels=list(range(len(noisy.channel_names) - 1))) == pytest.approx(SIGNAL_S)


def _same(a, b, rtol=1e-9):
    assert list(a.order) == list(b.order) and list(a.sequence) == list(b.sequence)
    assert (a.windows == b.windows).all()
    for c in ("Z_Ohm", "Z_angle_deg", "corr_I_hv"):
        assert np.allclose(a[c].to_numpy(float), b[c].to_numpy(float), rtol=rtol, atol=1e-9), c


def test_v3_leaves_out_the_empty_start(node, monkeypatch):
    """The impedance of the MV network and that of the transformer come from the signal only – the jump from zero to
    the signal level is no variation of the network –, the hints say so, and ranges that reach into the empty start
    are shortened or left out."""
    clean, empty, _ = node
    with i18n.language("en"):
        got = transformer.mv_network_impedance(empty, (5, 7), n_boot=20)
    want = transformer.mv_network_impedance(clean, (5, 7), n_boot=20, intervals=[(SIGNAL_S, 30.0)])
    _same(got, want)
    assert any("empty" in h and "0.3" in h for h in got.attrs["hints"])
    assert not any("empty" in h for h in want.attrs["hints"])
    with monkeypatch.context() as mp:                  # taken as part of the range, the empty start spoils V3
        mp.setattr(Recording, "empty_start", lambda self, *a, **k: 0.0)
        spoilt = transformer.mv_network_impedance(empty, (5, 7), n_boot=20)
    assert (np.abs(spoilt.Z_Ohm / want.Z_Ohm - 1.0) > 0.5).any()
    _same(transformer.mv_network_impedance(empty, (5, 7), n_boot=20, intervals=[(0.0, 12.0), (14.0, 30.0)]),
          transformer.mv_network_impedance(clean, (5, 7), n_boot=20, intervals=[(SIGNAL_S, 12.0), (14.0, 30.0)]))
    _same(transformer.mv_network_impedance(empty, (5, 7), n_boot=20, intervals=[(0.0, 0.2), (1.0, 30.0)]),
          transformer.mv_network_impedance(clean, (5, 7), n_boot=20, intervals=[(1.0, 30.0)]))
    with i18n.language("en"):
        zt = transformer.transformer_impedance(empty, (1, 5, 7))
    zc = transformer.transformer_impedance(clean, (1, 5, 7), intervals=[(SIGNAL_S, 30.0)])
    assert np.allclose(zt.Z_T_Ohm, zc.Z_T_Ohm, rtol=1e-9)
    assert any("empty" in h for h in zt.attrs["hints"])
    with i18n.language("en"):
        table, _ = transformer.mv_network_series([empty], (5, 7), n_boot=10)
    assert any("empty" in h for h in table.attrs["hints"]["TRE_10_000kHz"])


def test_phasor_files_without_the_empty_start(node, tmp_path):
    """A phasor file keeps no window of the empty start and says how long it was; in a file of an earlier version
    the windows of an empty start are found from their RMS values."""
    clean, empty, _ = node
    p = phasors.write_phasors(empty, str(tmp_path / ("empty" + phasors.PHASOR_SUFFIX)), dtype="complex128")
    rec = phasors.open_phasors(p)
    assert rec.t_mid[0] - rec.T_win / 2 >= SIGNAL_S - 1e-9
    assert rec.empty_start() == pytest.approx(SIGNAL_S)
    with i18n.language("en"):
        a = transformer.mv_network_impedance(p, (5, 7), n_boot=20)
    _same(a, transformer.mv_network_impedance(empty, (5, 7), n_boot=20))
    assert any("empty" in h for h in a.attrs["hints"])
    # a file of groundfault 3.7: two empty windows at the start, no note of them
    old = str(tmp_path / ("old" + phasors.PHASOR_SUFFIX))
    phasors.write_phasors(clean, old, dtype="complex128")
    with np.load(old) as f:
        data = {k: f[k] for k in f.files}
    data["X"][:2] *= 1e-6
    data["rms"][:2] *= 1e-6
    meta = __import__("json").loads(bytes(data["meta"]).decode("utf-8"))
    meta.pop("empty_start_s", None)
    data["meta"] = np.frombuffer(__import__("json").dumps(meta).encode("utf-8"), np.uint8)
    with open(old, "wb") as fh:
        np.savez_compressed(fh, **data)
    rec = phasors.open_phasors(old)
    t_e = rec.t_mid[2] + rec.T_win / 2                       # the window after the empty ones is left out as well
    assert rec.empty_start() == pytest.approx(t_e)
    ref = phasors.write_phasors(clean, str(tmp_path / ("ref" + phasors.PHASOR_SUFFIX)), dtype="complex128")
    _same(transformer.mv_network_impedance(old, (5, 7), n_boot=20),
          transformer.mv_network_impedance(ref, (5, 7), n_boot=20, intervals=[(t_e, 30.0)]))


def test_the_pre_fault_interval_begins_after_the_empty_start(tmp_path):
    """An earth fault recorded with an empty start: the pre-fault interval is shortened to the signal (or left out if
    it lies in the empty start), with a hint."""
    src = str(tmp_path / "SRC_10_000kHz.cfg")
    w = demo.make_transformer_recording(src)
    b = w["intervals"]
    clean = _rewrite(src, str(tmp_path / "TRC_10_000kHz.cfg"))
    empty = _rewrite(src, str(tmp_path / "TRE_10_000kHz.cfg"), 0.45)
    t_e = 0.46
    with i18n.language("en"):
        res = evaluate(open_recording(empty), Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]),
                                                        tuple(b["post_fault"])))
    assert res.intervals.pre_fault == pytest.approx((t_e, b["pre_fault"][1]))
    assert any("empty" in h for h in res.hints)
    ref = evaluate(open_recording(clean), Intervals(tuple(b["steady_state"]), (t_e, b["pre_fault"][1]),
                                                    tuple(b["post_fault"])))
    assert np.allclose(res.pre_fault.rms, ref.pre_fault.rms, rtol=1e-9)
    with i18n.language("en"):
        gone = evaluate(open_recording(empty), Intervals(tuple(b["steady_state"]), (0.1, 0.4),
                                                         tuple(b["post_fault"])))
    assert gone.pre_fault is None and gone.intervals.pre_fault is None
    assert any("empty" in h for h in gone.hints)
