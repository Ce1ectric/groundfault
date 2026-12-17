# -*- coding: utf-8 -*-
"""Saturated current sensors: sensor model, clipping and reconstruction against a synthetic fault with a known
solution."""
import numpy as np
import pytest

from groundfault import demo, i18n, open_recording, saturation
from groundfault.saturation import SensorModel

FS = 10000.0
TWO = (-2.2 + 5.5j, -2.2 - 5.5j)
THREE = (-1.3 + 5.0j, -1.3 - 5.0j, -1.8)


@pytest.fixture(autouse=True)
def english():
    """Messages in English (the suite checks the German output by default)."""
    with i18n.language("en"):
        yield


@pytest.fixture(scope="module")
def evolving(tmp_path_factory):
    """Recording of the synthetic double earth fault with its true current and the channels by short name."""
    path = str(tmp_path_factory.mktemp("evolving") / "EV_10_000kHz.cfg")
    truth = demo.make_evolving_fault_recording(path)
    rec = open_recording(path)
    x = rec.read(0, rec.n)
    short = [n.split("_", 2)[-1].replace(" Inst", "") for n in rec.channel_names]
    return dict(truth, channels={n: x[:, k] for k, n in enumerate(short)}, rec=rec)


@pytest.fixture(scope="module")
def sensors(evolving):
    """Sensor models from the free response after the clearance."""
    t, free = evolving["t"], evolving["t"] > evolving["t_off"] + 0.05
    one = saturation.fit_sensor(t[free], evolving["channels"]["IF1"][free])
    two = saturation.fit_sensor(t[free], evolving["channels"]["IF2"][free])
    return {"IF1": one, "IF2": SensorModel(two.poles, coupling=two.poles[-1].real, residual=two.residual)}


def _fit(evolving, sensors, reference, **kw):
    t = evolving["t"]
    k = t < evolving["t_off"] + 0.02
    ref = {n: u[k] for n, u in reference.items()} if isinstance(reference, dict) else reference[k]
    R = saturation.reconstruct(t[k], {n: evolving["channels"][n][k] for n in sensors}, sensors, ref,
                               rest=(0.0, evolving["t_on"] - 0.005), start=evolving["stages"][1]["start"],
                               zero=(evolving["t_off"] + 0.003, evolving["t_off"] + 0.013), **kw)
    return R, evolving["i_f"][k], t[k] >= evolving["stages"][1]["start"]


# ---------------------------------------------------------------- sensor
def test_sensor_model_checks_poles_limits_and_coupling():
    with pytest.raises(ValueError, match="negative real part"):
        SensorModel((1.0,))
    with pytest.raises(ValueError, match="conjugate"):
        SensorModel((-1.0 + 2.0j,))
    with pytest.raises(ValueError, match="smallest"):
        SensorModel((-6.3,), limits=(10.0, 500.0))
    with pytest.raises(ValueError, match="coupling"):
        SensorModel(TWO, coupling=-1.4)
    s = SensorModel(THREE, (-590.0, 620.0), coupling=-1.8)
    assert s.to_dict()["limits"] == [-590.0, 620.0] and len(s.to_dict()["poles"]) == 3
    assert abs(s.gain(50.0)) == pytest.approx(1.0, abs=2e-3) and s.gain(1e-6) == pytest.approx(0.0, abs=1e-9)
    assert SensorModel().cutoff_hz == 0.0 and SensorModel((-2 * np.pi,)).cutoff_hz == pytest.approx(1.0, rel=0.01)


@pytest.mark.parametrize("sensor", [SensorModel((-6.3,)), SensorModel(TWO), SensorModel(THREE),
                                    SensorModel(THREE, coupling=-1.8)])
def test_inverse_restores_the_current(sensor):
    """record() without limits is the high-pass of gain(); invert() takes it back."""
    t = np.arange(0, 1.0, 1 / FS)
    i = 300 * np.sin(2 * np.pi * 50 * t) + 200 * np.exp(-t / 0.05)
    y = sensor.record(i, FS)
    assert np.abs(y - i).max() > 20                                              # the high-pass acts on the DC part
    assert np.abs(sensor.invert(y, FS) - i).max() < 1.0
    late = slice(5000, 10000)
    ratio = np.sum(y[late] * np.exp(-2j * np.pi * 50 * t[late])) / np.sum(i[late] * np.exp(-2j * np.pi * 50 * t[late]))
    assert ratio == pytest.approx(sensor.gain(50.0), abs=2e-3)


def test_fit_sensor_finds_the_poles_after_saturation(evolving, sensors):
    for name, model in sensors.items():
        true = np.sort_complex(np.asarray(evolving["sensor_models"][name].poles))
        assert np.sort_complex(np.asarray(model.poles)) == pytest.approx(true, abs=0.02), name
        assert model.residual < 0.1
    with pytest.raises(ValueError, match="at least"):
        saturation.fit_sensor(np.arange(100) / FS, np.zeros(100))


def test_limits_and_saturated_samples(evolving):
    """A plateau counts, a sinusoidal crest does not; the AC coupling is taken out before the limits are read."""
    t = evolving["t"]
    k = (t > evolving["t_on"] - 0.05) & (t < evolving["t_off"])
    y = evolving["channels"]["IF1"][k] - 0.8
    assert saturation.find_limits(y, FS) == pytest.approx((-600.0, 580.0), abs=1.0)
    assert saturation.find_limits(300 * np.sin(2 * np.pi * 50 * t[k]), FS) is None
    m = saturation.saturated(y, FS, (-600.0, 580.0), before_ms=0.0, after_ms=0.0)
    wide = saturation.saturated(y, FS, (-600.0, 580.0))
    assert m.any() and wide.sum() > m.sum() and (wide | m == wide).all()
    assert np.abs(y[~wide]).max() < 0.96 * 600
    s = evolving["sensor_models"]["IF2"]
    z = evolving["channels"]["IF2"][k] - 0.8
    inner = s.at_limiter(z, FS)
    assert saturation.find_limits(inner, FS) == pytest.approx((-590.0, 620.0), abs=1.0)
    assert abs(z.min() + 590.0) > 2.0                                            # the plateaus of the output droop


def test_the_crests_of_a_healthy_phase_are_no_plateaus(tmp_path):
    """In the fault the voltage of a healthy phase rises by √3; noise and harmonics let a few of its crests reach the
    band below the largest value for a few samples, where a sine changes little from sample to sample. A sine enters
    that band slowly, a clipped signal steeply: such crests are no plateaus. (The demo test at 0 Ω showed a plateau of
    V2 in the steady-state interval.)"""
    from groundfault import Intervals, evaluate
    cfg = str(tmp_path / "SUB_0_10_000kHz.cfg")
    w = demo.make_substation_recording(cfg, 0.0)
    rec = open_recording(cfg)
    x = rec.read(0, rec.n)
    for k, name in enumerate(rec.channel_names):
        assert saturation.find_limits(x[:, k], rec.fs, both=False) is None, name
    t = np.arange(rec.n) / rec.fs
    table = saturation.scan(t, {n: x[:, k] for k, n in enumerate(rec.channel_names)}, rest=(0.2, 1.8), f1=50.0)
    assert "plateau" not in set(table["kind"])
    b = w["intervals"]
    res = evaluate(rec, Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]), tuple(b["post_fault"])))
    assert not any("Saturation" in h for h in res.hints) and res.table("saturation").empty



@pytest.mark.parametrize("phase", [0.0, 60.0, 120.0, 180.0, 240.0, 300.0])
def test_a_crest_flattened_by_the_third_harmonic_is_no_plateau_but_its_clip_is(phase):
    """The current in a PEN conductor carries the third harmonic of the LV loads: its crests are flat or have two
    humps, and a few samples stay in the band below the largest value with little change, as on a plateau. Such a
    crest enters the band with the slope its curvature gives there; a clipped signal enters it with the slope of its
    flank."""
    t = np.arange(int(0.4 * FS)) / FS
    w = 2 * np.pi * 50.0
    y = 30 * np.sin(w * t) + 13 * np.sin(3 * w * t + np.radians(phase)) + 4 * np.sin(5 * w * t + 1.0)
    noise = np.random.default_rng(1).normal(0.0, 0.01, len(t))
    assert saturation.find_limits(y + noise, FS, both=False) is None
    lo, hi = 0.85 * y.min(), 0.85 * y.max()
    assert saturation.find_limits(np.clip(y, lo, hi) + noise, FS) == pytest.approx((lo, hi), abs=0.05)


def test_the_pen_currents_of_the_demo_station_have_no_plateau(tmp_path):
    """The demo campaign's station: the PEN current to the LV feeders with the third harmonic of the loads showed a
    plateau in the steady state."""
    cfg = str(tmp_path / "station.cfg")
    demo.make_station_recording(cfg, duration=8.0, t_on=2.0, t_off=5.5, with_voltages=True,
                                lv_network=dict(R_LV=4.0, X_LV1=0.4),
                                r_per_order={1: demo.polar(0.5, -10.0), 3: demo.polar(0.45, -15.0),
                                             5: demo.polar(0.4, -20.0), 7: demo.polar(0.35, -25.0),
                                             11: demo.polar(0.3, -30.0)})          # as in demo.make_campaign
    rec = open_recording(cfg)
    x = rec.read(0, rec.n)
    for k, name in enumerate(rec.channel_names):
        assert saturation.find_limits(x[:, k], rec.fs, both=False) is None, name


# ---------------------------------------------------------------- reconstruction
def test_reconstruction_with_the_earth_potential_rise(evolving, sensors):
    """Two sensors that clip at a quarter of the peak: the current comes back within a few amperes."""
    R, true, part = _fit(evolving, sensors, evolving["channels"]["UE_100m"])
    e = (R.current - true)[part]
    assert np.abs(true).max() > 2000 and np.abs(e).max() < 25 and np.sqrt(np.mean(e ** 2)) < 2
    g0, g1 = R.parameters["gains"]["reference"]
    want = evolving["transfer"]
    assert (g0, g1, R.parameters["T_s"]) == pytest.approx((want["g0"], want["g1"], want["T_s"]), rel=0.02)
    s = 2j * np.pi * 50
    assert R.transfer(50.0) == pytest.approx((1 + s * want["T_s"]) / (want["g0"] + s * want["g1"]), rel=0.01)
    assert not R.hints
    # measured samples keep their value, the gaps are marked
    assert 0.3 < 1 - R.measured[part].mean() < 0.8 and len(R.gaps) == 8
    assert set(R.segments["sensor"]) == {"IF1", "IF2"} and R.segments["anchored"].sum() == 4
    assert R.segments["deviation_A"].max() < 1.0
    assert np.isnan(R.channels["IF1"][~R.measured]).all()


def test_spread_contains_the_true_value(evolving, sensors):
    R, true, part = _fit(evolving, sensors, evolving["channels"]["UE_100m"] * 1.0)
    t = R.t
    b = evolving["stages"][2]
    k = (t >= b["start"]) & (t < b["end"])

    def rms(c):
        return float(np.sqrt(np.mean(c[k] ** 2)))
    e = R.spread(rms)
    assert 0 < e < 0.01 * rms(true) and abs(rms(R.current) - rms(true)) < max(5 * e, 2.0)
    one = saturation.Reconstruction(t, R.current, R.measured, R.from_reference, {}, R.segments, R.gaps, R.parameters)
    assert np.isnan(one.spread(rms))


def test_voltage_across_a_line_as_reference(evolving, sensors):
    """derivative=False: the busbar voltage across R + sL gives the current and the impedance of the line."""
    R, true, part = _fit(evolving, sensors, evolving["u_l3_busbar"], derivative=False)
    assert np.sqrt(np.mean((R.current - true)[part] ** 2)) < 3
    Z = R.transfer(50.0)
    assert Z == pytest.approx(complex(evolving["line"]["R_Ohm"], evolving["line"]["X_Ohm"]), rel=0.01)
    assert R.parameters["gains"]["reference"][1] == 0.0


def test_two_references_and_a_lost_state(evolving, sensors):
    """The single-phase stage: the transit current of the healthy network needs the second reference; a sensor whose
    integrator lost its state without reaching the limit is told by ``lost``."""
    t, ch = evolving["t"], evolving["channels"]
    a = evolving["stages"][0]
    k = t < a["end"]
    limits = {"IF1": SensorModel(sensors["IF1"].poles, (-600.0, 580.0)),
              "IF2": SensorModel(sensors["IF2"].poles, (-120.0, 620.0), coupling=sensors["IF2"].coupling)}
    lost = limits["IF1"].record(np.where(t > a["start"] + 0.003, 120.0, 0.0), FS, limits=False)
    recorded = {"IF1": (ch["IF1"] + lost)[k], "IF2": limits["IF2"].record(evolving["i_f"], FS)[k]}
    u0 = (ch["V1"] + ch["V2"] + ch["V3"])[k] / 3
    kw = dict(rest=(0.0, evolving["t_on"] - 0.005), start=a["start"], stop=a["end"] - 1e-3)
    R = saturation.reconstruct(t[k], recorded, limits, {"u_e": ch["UE_100m"][k], "u_0": u0},
                               lost={"IF1": [(a["start"] + 0.0029, a["start"] + 0.0031)]}, **kw)
    q = (t[k] > a["start"] + 0.004) & (t[k] < a["end"] - 1e-3)
    assert np.sqrt(np.mean((R.current - evolving["i_f"][k])[q] ** 2)) < 3
    wrong = saturation.reconstruct(t[k], recorded, limits, {"u_e": ch["UE_100m"][k], "u_0": u0}, **kw)
    assert np.sqrt(np.mean((wrong.current - evolving["i_f"][k])[q] ** 2)) > 20


def test_the_current_before_the_fit_is_unknown_after_a_saturation(evolving, sensors):
    """A sensor that lost its state before the range of the fit has an unknown offset there: no value instead of a
    wrong one; a second sensor that was free all the time still counts."""
    t, true, start = evolving["t"], evolving["i_f"], evolving["stages"][1]["start"]
    event = evolving["stages"][0]["start"] + 0.01
    k = t < evolving["t_off"] + 0.02
    u = evolving["channels"]["UE_100m"]
    before = k & (t < event - 1e-3)
    between = k & (t > event + 1e-3) & (t < start - 1e-3)
    both, _, _ = _fit(evolving, sensors, u, lost={n: [(event, event + 2e-4)] for n in sensors})
    assert np.isnan(both.current[between[k]]).all() and not both.measured[between[k]].any()
    assert np.abs(both.current - true[k])[before[k]].max() < 5 and both.measured[before[k]].all()
    assert np.isfinite(both.current[t[k] >= start]).all()
    one, _, _ = _fit(evolving, sensors, u, lost={"IF1": [(event, event + 2e-4)]})
    assert np.abs(one.current - true[k])[between[k]].max() < 5 and one.measured[between[k]].all()


def test_reconstruct_names_what_is_missing(evolving, sensors):
    t, ch = evolving["t"], evolving["channels"]
    k = t < evolving["t_on"] - 0.01
    kw = dict(rest=(0.0, 0.5))
    fixed = {"IF1": SensorModel(sensors["IF1"].poles, (-600.0, 580.0))}
    with pytest.raises(ValueError, match="nothing to reconstruct"):
        saturation.reconstruct(t[k], {"IF1": ch["IF1"][k]}, fixed, ch["UE_100m"][k], **kw)
    with pytest.raises(ValueError, match="limits"):
        saturation.reconstruct(t[k], {"IF1": ch["IF1"][k]}, sensors, ch["UE_100m"][k], **kw)
    with pytest.raises(ValueError, match="samples"):
        saturation.reconstruct(t[k], {"IF1": ch["IF1"][k]}, fixed, ch["UE_100m"][k][:-1], **kw)
    with pytest.raises(ValueError, match="too few"):
        _fit(evolving, sensors, ch["UE_100m"], min_ms=50.0)


def test_an_unsuitable_reference_is_reported(evolving, sensors):
    """A reference that does not follow the current with a first-order transfer function."""
    other = np.sign(evolving["channels"]["UE_100m"]) * np.abs(evolving["channels"]["UE_100m"]) ** 0.2
    R, true, part = _fit(evolving, sensors, other, jackknife=False)
    assert R.residual > 30 and R.segments["deviation_A"].max() > 60
