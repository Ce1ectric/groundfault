# -*- coding: utf-8 -*-
"""A general concept for saturated sensors: one interface for every kind of sensor, the scan of every channel, the
reconstruction without a reference and the comparison of the methods – against synthetic cases with a known solution
(the double earth fault of the demo: 1.8 kA, sensors with a range of about 0.6 kA)."""
import numpy as np
import pytest

from groundfault import demo, i18n, open_recording, saturation
from groundfault.saturation import CoreSensor, SensorModel
from groundfault.stages import Stage, evaluate_stages

FS = 10000.0
W = 2 * np.pi * 50.0


@pytest.fixture(autouse=True)
def english():
    """Messages in English (the suite checks the German output by default)."""
    with i18n.language("en"):
        yield


@pytest.fixture(scope="module")
def evolving(tmp_path_factory):
    """Recording of the synthetic double earth fault with its true current and the channels by short name."""
    path = str(tmp_path_factory.mktemp("sensors") / "EV_10_000kHz.cfg")
    truth = demo.make_evolving_fault_recording(path)
    rec = open_recording(path)
    x = rec.read(0, rec.n)
    short = [n.split("_", 2)[-1].replace(" Inst", "") for n in rec.channel_names]
    t = truth["t"]
    k = t < truth["t_off"] + 0.02
    return dict(truth, channels={n: x[:, j] for j, n in enumerate(short)}, k=k,
                kw=dict(rest=(0.0, truth["t_on"] - 0.005), start=truth["stages"][1]["start"],
                        zero=(truth["t_off"] + 0.003, truth["t_off"] + 0.013)),
                part=t[k] >= truth["stages"][1]["start"])


@pytest.fixture(scope="module")
def rogowski(evolving):
    """Sensor models of the two Rogowski coils from the free response after the clearance."""
    t, free = evolving["t"], evolving["t"] > evolving["t_off"] + 0.05
    one = saturation.fit_sensor(t[free], evolving["channels"]["IF1"][free])
    two = saturation.fit_sensor(t[free], evolving["channels"]["IF2"][free])
    return {"IF1": one, "IF2": SensorModel(two.poles, coupling=two.poles[-1].real, residual=two.residual)}


def _rms(x):
    return float(np.sqrt(np.mean(np.asarray(x) ** 2)))


def _offset_fault(t, t_on=0.1, I_rms=800.0, tau=0.03):
    """A fault current with the largest DC component: zero at the inception, cleared at a current zero 205 ms later."""
    x = t - t_on
    i = np.sqrt(2) * I_rms * (np.exp(-x / tau) - np.cos(W * x))
    return np.where((x >= 0) & (x < 0.205), i, 0.0)


# ---------------------------------------------------------------- one interface
def test_every_sensor_has_the_same_interface():
    rogowski, recorder, core = SensorModel((-6.3,), (-600.0, 600.0)), SensorModel(limits=(-1e3, 1e3)), CoreSensor(2.5)
    assert rogowski.memory and not recorder.memory and not core.memory
    for s in (rogowski, recorder, core):
        assert all(callable(getattr(s, f)) for f in ("record", "invert", "saturation", "to_dict"))
    assert core.gain(50.0) == 1.0 and core.to_dict()["knee_As"] == 2.5 and core.to_dict()["kind"] == "core"
    with pytest.raises(ValueError, match="knee"):
        CoreSensor(0.0)
    with pytest.raises(ValueError, match="No limits"):
        SensorModel((-6.3,)).saturation(np.sin(W * np.arange(0, 0.1, 1 / FS)), FS)


def test_input_range_clips_without_memory():
    """The input range of the recorder (or a divider, a probe): clipped samples are lost, the others are exact."""
    t = np.arange(0, 0.5, 1 / FS)
    i = _offset_fault(t, I_rms=1500.0)
    s = SensorModel(limits=(-1000.0, 1000.0))
    y = s.record(i, FS)
    m = s.saturation(y, FS, before_ms=0.0, after_ms=0.0)
    assert 0.05 < m.mean() < 0.5 and np.array_equal(y[~m], i[~m]) and np.array_equal(s.invert(y, FS), y)


def test_core_saturates_with_its_flux():
    """An iron core: valid up to the knee of its flux in every half period, earlier with a DC component or remanence;
    every sample in which the core was saturated is marked, the valid ones are exact."""
    t = np.arange(0, 0.5, 1 / FS)
    i = _offset_fault(t)
    core = saturation.sensor_model("core", 1600.0)                  # a sinusoid of 1.6 kA peak just does not saturate
    assert isinstance(core, CoreSensor) and core.knee_As == pytest.approx(1600.0 / W)
    y = core.record(i, FS)
    m = core.saturation(y, FS, before_ms=0.0, after_ms=0.0)
    wrong = np.abs(y - i) > 1e-6 * np.abs(i).max()
    assert wrong.any() and not (wrong & ~m).any() and np.abs(y - i)[~m].max() < 1e-9 * np.abs(i).max()
    assert 0.1 < m[(t > 0.1) & (t < 0.305)].mean() < 0.9                  # the DC component saturates the core
    sine = np.sqrt(2) * 800.0 * np.cos(W * t)                              # the same current without DC component
    assert not core.saturation(core.record(sine, FS), FS).any()
    early = CoreSensor(core.knee_As, remanence_As=0.8 * core.knee_As)
    first = [np.flatnonzero(s.saturation(s.record(i, FS), FS, before_ms=0.0, after_ms=0.0))[0] for s in (core, early)]
    assert first[1] < first[0]
    assert np.array_equal(core.invert(y, FS), y)


def test_fit_core_from_the_dead_stretches():
    """Knee and remanence from the flux while the secondary current collapses – on both sides."""
    t = np.arange(0, 0.3, 1 / FS)
    i = np.sqrt(2) * 3000.0 * np.sin(W * t) * (t > 0.05)
    true = CoreSensor(3.0, remanence_As=1.0)
    fit = saturation.fit_core(true.record(i, FS), FS)
    assert fit.knee_As == pytest.approx(3.0, rel=0.01) and fit.remanence_As == pytest.approx(1.0, abs=0.03)
    with pytest.raises(ValueError, match="no saturation"):
        saturation.fit_core(i, FS)


def test_sensor_model_from_type_and_range():
    """Type and range of the corrections file: one factory for every kind, German names too."""
    s = saturation.sensor_model("rogowski", 600.0, poles=(-2.2 + 5.5j, -2.2 - 5.5j))
    assert isinstance(s, SensorModel) and s.limits == (-600.0, 600.0) and s.memory
    for kind in ("hall", "divider", "probe", "Hallwandler", "Teiler", "Tastkopf"):
        r = saturation.sensor_model(kind, 200.0)
        assert isinstance(r, SensorModel) and not r.memory and r.limits == (-200.0, 200.0), kind
    for kind in ("core", "ct", "Wandler", "Eisenkern", "Stromzange"):
        assert isinstance(saturation.sensor_model(kind, 1000.0), CoreSensor), kind
    assert saturation.sensor_model("rogowski", None).limits is None
    with pytest.raises(ValueError, match="rogowski"):
        saturation.sensor_model("unknown", 1.0)
    with pytest.raises(ValueError, match="range"):
        saturation.sensor_model("core", None)


# ---------------------------------------------------------------- reconstruction with every model
@pytest.mark.parametrize("kind, range_A", [("core", 800.0), ("divider", 600.0), ("hall", 600.0)])
def test_reconstruction_with_every_sensor_model(evolving, kind, range_A):
    """The double earth fault of 1.8 kA recorded by a core, an input range and a drifting Hall clamp (no memory: every
    free segment counts with its measured value) – reconstructed from the earth potential rise."""
    t, i, k = evolving["t"], evolving["i_f"], evolving["k"]
    s = saturation.sensor_model(kind, range_A)
    y = s.record(i, FS) + (20.0 * t if kind == "hall" else 0.0)            # the Hall clamp drifts by 20 A/s
    R = saturation.reconstruct(t[k], {"X": y[k]}, {"X": s}, evolving["channels"]["UE_100m"][k], **evolving["kw"])
    part = evolving["part"]
    assert _rms((R.current - i[k])[part]) < 3.0 and R.segments["anchored"].all()
    assert R.measured[part].mean() > 0.2 and all("no sensor is free" in h for h in R.hints)
    if kind == "hall":                                                      # without the range of zero current
        kw = dict(evolving["kw"], zero=None, stop=evolving["t_off"])
        drift = saturation.reconstruct(t[k], {"X": y[k]}, {"X": s}, evolving["channels"]["UE_100m"][k], **kw)
        fault = part & (t[k] < evolving["t_off"])
        assert _rms((drift.current - i[k])[fault]) > 2 * _rms((R.current - i[k])[fault])


def test_reconstruction_without_a_reference(evolving, rogowski):
    """Neither the earth potential rise nor a voltage: a model of the current – fundamental and a decaying DC
    component per stage – fitted to the free segments."""
    t, i, k, ch = evolving["t"], evolving["i_f"], evolving["k"], evolving["channels"]
    st = evolving["stages"]
    R = saturation.reconstruct(t[k], {n: ch[n][k] for n in rogowski}, rogowski, None,
                               breaks=[s["start"] for s in st[2:]], **evolving["kw"])
    part = evolving["part"]
    assert _rms((R.current - i[k])[part]) < 0.01 * np.abs(i).max()
    for s, p in zip(st[1:], R.parameters["stages"]):
        assert p["phasors"][1] == pytest.approx(evolving["currents"][s["name"]], rel=0.01), s["name"]
    assert R.parameters["T_s"] == pytest.approx(2e-3, rel=0.05)
    with pytest.raises(ValueError, match="no reference"):
        R.transfer(50.0)


def test_long_gaps_stay_open_on_request(evolving, rogowski):
    """A stated limit: gaps longer than ``max_gap_ms`` are not filled, with the reason in the hints."""
    t, k, ch = evolving["t"], evolving["k"], evolving["channels"]
    R = saturation.reconstruct(t[k], {n: ch[n][k] for n in rogowski}, rogowski, ch["UE_100m"][k], max_gap_ms=5.0,
                               **evolving["kw"])
    gaps = R.gaps[R.gaps["duration_ms"] > 5.0]
    assert len(gaps) and not gaps["filled"].any() and R.gaps["filled"].any()
    assert np.isnan(R.current[evolving["part"]]).any() and np.isfinite(R.current[R.measured]).all()
    assert any("not filled" in h and "max_gap_ms" in h for h in R.hints)


# ---------------------------------------------------------------- scan of every channel
def test_scan_lists_every_saturation(evolving, rogowski):
    """Plateaus and the offsets after them in both coils, nothing in the voltages; a core, a jump of a probe and a DC
    component that the redundant channels do not show."""
    t, ch, i = evolving["t"], evolving["channels"], evolving["i_f"]
    stages = evolving["stages"]
    core = CoreSensor(1.5)
    probe = ch["UT_1m"].copy()
    jump = (t > 1.33) & (t < 1.34)
    probe[jump] += 300.0                                                   # a poor contact for 10 ms
    signals = {**{n: ch[n] for n in ("IF1", "IF2", "UE_100m", "V1", "V2", "V3")}, "UT_1m": probe,
               "CT": core.record(i, FS)}
    table = saturation.scan(t, signals, rogowski, rest=(0.0, 0.9))
    assert list(table.columns) == list(saturation.SCAN_COLUMNS)
    kinds = table.groupby("channel")["kind"].apply(set).to_dict()
    assert kinds["IF1"] == {"plateau", "offset"} and kinds["IF2"] == {"plateau", "offset"}
    assert kinds["CT"] == {"core"} and kinds["UT_1m"] == {"jump"}
    assert not {"UE_100m", "V1", "V2", "V3"} & set(kinds)                # the changes of the fault are no artefacts
    plateau = table[(table["channel"] == "IF1") & (table["kind"] == "plateau")]
    assert plateau["from_s"].min() >= stages[1]["start"] - 1e-3 and plateau["to_s"].max() <= evolving["t_off"]
    assert set(np.round(plateau["value"])) <= {-600.0, 580.0}
    offset = table[(table["channel"] == "IF1") & (table["kind"] == "offset")]
    assert offset["from_s"].min() >= plateau["to_s"].max() - 1e-3 and (offset["duration_ms"] > 100).all()
    found = table[table["channel"] == "UT_1m"]
    assert found["from_s"].min() == pytest.approx(1.33, abs=2e-3)
    dc = 50.0 * np.exp(-np.clip(t - 1.0, 0, None) / 0.3) * (t > 1.0)
    same = {"a": ch["UE_100m"], "b": ch["UE_100m"] + dc, "c": ch["UE_100m"] * 1.01}
    table = saturation.scan(t, same, rest=(0.0, 0.9), groups=[("a", "b", "c")])
    assert set(table["channel"]) == {"b"} and set(table["kind"]) == {"dc"}
    assert table["from_s"].min() == pytest.approx(1.0, abs=0.03)


def test_one_sided_saturation_and_the_offset_after_it():
    """A DC component drives a sensor to one of its limits only: plateaus on that side are enough for the scan. An
    input range has no memory and leaves no offset; behind an integrator the offset after the saturation belongs to the
    sensor, which a second sensor of the same current tells apart from a DC component of the current; a channel
    without a model cannot tell them apart and says so."""
    t = np.arange(0, 1.5, 1 / FS)
    i = _offset_fault(t, I_rms=400.0, tau=0.1)                    # first peak ≈ 1.1 kA, all of them positive
    clipped = SensorModel(limits=(-700.0, 700.0))
    y = clipped.record(i, FS)
    assert saturation.find_limits(y, FS) is None                  # a sensor model needs both limits
    assert saturation.find_limits(y, FS, both=False) == (-np.inf, 700.0)
    table = saturation.scan(t, {"i": y}, {"i": clipped})
    assert table["kind"].tolist() == ["plateau"] and table["value"].tolist() == [700.0]
    assert table["note"].iloc[0].endswith("plateaus at the limit") and table["from_s"].iloc[0] >= 0.1
    unknown = saturation.scan(t, {"i": y})
    assert unknown["kind"].tolist() == ["plateau", "offset"]
    assert "DC component of the current" in unknown["note"].iloc[1]
    rog = SensorModel((-2.2 + 5.5j, -2.2 - 5.5j), (-700.0, 700.0))
    pair = saturation.scan(t, {"a": rog.record(i, FS), "b": i}, {"a": rog}, groups=[("a", "b")])
    assert set(pair["channel"]) == {"a"} and set(pair["kind"]) == {"plateau", "offset"}
    offset = pair[pair["kind"] == "offset"]                      # the lost state drives it to the other limit
    assert set(offset["note"]) == {"offset after the saturation that b do not show"}
    assert pair["kind"].tolist() == ["plateau", "offset", "plateau", "offset"]
    assert set(pair["value"][pair["kind"] == "plateau"]) == {-700.0, 700.0}
    assert offset["to_s"].max() > 0.6                             # the integrator rings for a while


def test_scan_of_a_quiet_recording_is_empty():
    t = np.arange(0, 1.0, 1 / FS)
    table = saturation.scan(t, {"u": 100 * np.sin(W * t), "i": 5 * np.sin(W * t + 1) + 0.1})
    assert table.empty and list(table.columns) == list(saturation.SCAN_COLUMNS)


# ---------------------------------------------------------------- the best evidence first
def test_methods_side_by_side(evolving, rogowski):
    """A second sensor with a range of kiloamperes, the reference and the model of the current per stage: the best
    available evidence is chosen, the others are compared with it; the share of reconstructed samples is stated."""
    t, i, k, ch = evolving["t"], evolving["i_f"], evolving["k"], evolving["channels"]
    rec = {n: ch[n][k] for n in rogowski}
    by_ue = saturation.reconstruct(t[k], rec, rogowski, ch["UE_100m"][k], **evolving["kw"])
    model = saturation.reconstruct(t[k], rec, rogowski, None,
                                   breaks=[s["start"] for s in evolving["stages"][2:]], **evolving["kw"])
    second = i[k] + np.random.default_rng(1).normal(0, 2.0, k.sum())
    stages = [Stage(s["name"], s["start"], s["end"]) for s in evolving["stages"][1:]]
    table = saturation.evidence(t[k], {"second sensor": second, "earth potential rise": by_ue, "model": model},
                                stages, decay_ms=(2.0,))
    assert set(table["stage"]) == {"B", "C", "D"} and set(table["basis"]) == {"measured", "reference", "model"}
    one = table[table["order"] == 1]
    best = one[one["best"]]
    assert list(best["method"]) == ["second sensor"] * 3 and (best["deviation_pct"] == 0).all()
    assert one["deviation_pct"].max() < 2.0
    share = one.set_index(["stage", "method"])["reconstructed_pct"]
    assert share[("B", "second sensor")] == 0 and 30 < share[("B", "earth potential rise")] < 90
    r = evaluate_stages(t[k], {"i_f": by_ue}, stages, decay_ms=(2.0,))
    assert (r.phasors["reconstructed_pct"] > 0).all() and "reconstructed_pct" in r.summary
