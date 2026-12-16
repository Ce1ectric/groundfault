# -*- coding: utf-8 -*-
"""Fault stages: phasors of the short states of an evolving fault."""
import json

import numpy as np
import pytest

from groundfault import demo, i18n, open_recording, saturation
from groundfault.stages import Stage, evaluate_stages, scan_stages, stage_orders

FS = 10000.0
T = np.arange(0, 0.3, 1 / FS)


@pytest.fixture(autouse=True)
def english():
    """Messages in English (the suite checks the German output by default)."""
    with i18n.language("en"):
        yield


def _wave(X, m=1, f=50.0):
    return np.sqrt(2) * np.real(X * np.exp(2j * np.pi * m * f * T))


def test_phasors_of_short_stages_with_a_decaying_dc_component():
    """18 ms, 25 ms and 56 ms: magnitude within 0.5 %, phase referred to the first sample of the time vector."""
    stages = [Stage("B", 0.17, 0.188), Stage("C", 0.188, 0.213), Stage("D", 0.213, 0.269)]
    true = {"B": 1800 * np.exp(2.9j), "C": 1300 * np.exp(2.3j), "D": 400 * np.exp(1.9j)}
    i = np.zeros(len(T)); last = 0.0
    for s in stages:
        k = (T >= s.start - 1e-6) & (T < s.end - 1e-6)
        w = _wave(true[s.name])[k]
        i[k] = w + (last - w[0]) * np.exp(-(T[k] - T[k][0]) / 0.002)
        last = i[k][-1]
    r = evaluate_stages(T, {"i_f": i, "u_e": 0.07 * i}, stages, decay_ms=(2.0,))
    for name, X in true.items():
        assert r.value(name, "i_f") == pytest.approx(X, rel=0.005), name
        assert r.error(name, "i_f") < 1.0
    q = r.ratio("u_e", "i_f")
    assert q["ratio"].tolist() == pytest.approx([0.07] * 3) and q["deviation_pct"].max() < 1e-6
    assert q.attrs["common"] == pytest.approx(0.07)
    assert r.hints == [] and r.f1 == 50.0
    s = r.summary.set_index(["stage", "signal"])
    assert s.loc[("B", "i_f"), "peak_max"] == pytest.approx(i[1700:1880].max())
    assert s.loc[("D", "i_f"), "duration_ms"] == pytest.approx(56.0)


def test_orders_follow_the_length_of_the_stage():
    assert stage_orders(0.017) == (1, 3, 5, 7) and max(stage_orders(0.05)) == 13 and max(stage_orders(0.2)) == 25
    x = _wave(30.0) + _wave(10.0, 5) + _wave(4.0, 7) + _wave(5.0, 2) + 200 * np.exp(-T / 0.05)
    r = evaluate_stages(T, {"i_f": x}, [Stage("A", 0.0, 0.2), Stage("x", 0.2, 0.22, orders=(1, 5))],
                        decay_ms={"A": (50.0,)})
    assert abs(r.value("A", "i_f", 5)) == pytest.approx(10.0, rel=0.01)
    assert abs(r.value("A", "i_f", 2)) == pytest.approx(5.0, rel=0.02)
    assert set(r.phasors.loc[r.phasors["stage"] == "x", "order"]) == {1, 5}
    assert np.isnan(r.value("x", "i_f", 7)) and np.isnan(r.error("x", "i_f", 7))
    t = r.table(order=5)
    assert list(t.index) == ["A", "x"] and t.loc["A", "i_f"] == pytest.approx(10.0, rel=0.01)


def test_common_ratio_of_selected_stages():
    """The single-phase stage does not take part in the common value but shows its deviation."""
    i = _wave(1000.0)
    u = np.where(T < 0.1, 0.12, 0.05) * i
    r = evaluate_stages(T, {"i": i, "u": u}, [Stage("A", 0.0, 0.1), Stage("B", 0.1, 0.2), Stage("C", 0.2, 0.3)])
    q = r.ratio("u", "i", stages=["B", "C"]).set_index("stage")
    assert q.loc["B", "deviation_pct"] < 0.1 and q.loc["A", "deviation_pct"] == pytest.approx(140, abs=1)


def test_wrong_input_is_named():
    with pytest.raises(ValueError, match="Stage B"):
        Stage("B", 0.2, 0.2005)
    s = [Stage("A", 0.0, 0.1)]
    with pytest.raises(ValueError, match="twice"):
        evaluate_stages(T, {"i": _wave(1.0)}, s + s)
    with pytest.raises(ValueError, match="samples"):
        evaluate_stages(T, {"i": _wave(1.0)[:-1]}, s)
    r = evaluate_stages(T, {"i": _wave(1.0)}, s)
    with pytest.raises(KeyError, match="No stage"):
        r.value("Z", "i")
    with pytest.raises(KeyError, match="No signal"):
        r.ratio("u", "i")
    short = evaluate_stages(T, {"i": _wave(1.0)}, [Stage("k", 0.0, 0.006, settle_ms=0.0, orders=(1, 3, 5))])
    assert short.hints and "too short" in short.hints[0]


def test_stages_of_a_reconstructed_current(tmp_path):
    """Chain on the demo recording: sensors, reconstruction, stages – against the true phasors; JSON and labels."""
    d = demo.make_evolving_fault_recording(str(tmp_path / "EV_10_000kHz.cfg"))
    rec = open_recording(str(tmp_path / "EV_10_000kHz.cfg"))
    x, t = rec.read(0, rec.n), d["t"]
    ch = {n.split("_", 2)[-1].replace(" Inst", ""): x[:, k] for k, n in enumerate(rec.channel_names)}
    k, free = t < d["t_off"] + 0.02, t > d["t_off"] + 0.05
    sensor = {"IF1": saturation.fit_sensor(t[free], ch["IF1"][free])}
    R = saturation.reconstruct(t[k], {"IF1": ch["IF1"][k]}, sensor, ch["UE_100m"][k], rest=(0.0, d["t_on"] - 0.005),
                               start=d["stages"][1]["start"], zero=(d["t_off"] + 0.003, d["t_off"] + 0.013))
    st = [Stage(s["name"], s["start"], s["end"], "stage " + s["name"]) for s in d["stages"][1:]]
    r = evaluate_stages(t[k], {"i_f": R, "u_e": ch["UE_100m"][k]}, st, f1=d["f1"], decay_ms=(2.0,))
    for s in st:
        assert r.value(s.name, "i_f") == pytest.approx(d["currents"][s.name], rel=0.01), s.name
    assert r.error("B", "i_f") > 0
    q = r.ratio("u_e", "i_f")
    assert q["deviation_pct"].max() < 6                         # 18 ms with one time constant for both signals
    again = json.loads(json.dumps(r.to_dict()))
    assert [s["name"] for s in again["stages"]] == ["B", "C", "D"]
    assert complex(*again["stages"][2]["signals"]["i_f"]["phasors"]["1"]) == pytest.approx(r.value("D", "i_f"))
    assert list(i18n.localize(q, "de").columns)[:2] == ["Abschnitt", "Groesse"]


# ---------------------------------------------------------------- stages found automatically
def test_stages_found_from_the_voltages(tmp_path):
    """The stages of the double earth fault of the demo from the steps of the line-to-earth voltages – the last two
    have the same voltages and are told apart by the earth potential rise –, each with the type of the fault from the
    sequence components: limits within a millisecond, ready for evaluate_stages."""
    d = demo.make_evolving_fault_recording(str(tmp_path / "EV_10_000kHz.cfg"))
    rec = open_recording(str(tmp_path / "EV_10_000kHz.cfg"))
    x, t = rec.read(0, rec.n), d["t"]
    ch = {n.split("_", 2)[-1].replace(" Inst", ""): x[:, k] for k, n in enumerate(rec.channel_names)}
    voltages = {n: ch[n] for n in ("V1", "V2", "V3")}
    table = scan_stages(t, voltages, currents={"UE_100m": ch["UE_100m"]}, U_n=20e3)
    fault = table[table["stage"] != ""]
    assert fault["stage"].tolist() == ["A", "B", "C", "D"]
    for row, s in zip(fault.itertuples(), d["stages"]):
        assert row.from_s == pytest.approx(s["start"], abs=1e-3) and row.to_s == pytest.approx(s["end"], abs=1e-3)
    assert fault["kind"].tolist() == ["single_phase", "two_phase_earth", "three_phase", "three_phase"]
    assert fault["phases"].tolist() == ["L3", "L1, L3", "L1, L2, L3", "L1, L2, L3"]
    assert fault["U0_pu"].iloc[0] == pytest.approx(1.0, abs=0.02) and fault["U1_pu"].iloc[0] == pytest.approx(1.0,
                                                                                                             abs=0.02)
    assert table["kind"].iloc[0] == "undisturbed" and table["kind"].iloc[-1] == "de_energized"
    found = table.attrs["stages"]
    assert [s.name for s in found] == ["A", "B", "C", "D"] and found[1].description == "double earth fault L1, L3"
    r = evaluate_stages(t, {"u_e": ch["UE_100m"]}, found[1:], f1=d["f1"], decay_ms=(2.0,))
    assert list(r.summary["stage"]) == ["B", "C", "D"]
    alone = scan_stages(t, voltages)                                    # without the earth potential rise: C and D
    assert alone[alone["stage"] != ""]["kind"].tolist() == ["single_phase", "two_phase_earth", "three_phase"]
    assert alone.attrs["U_ph"] == pytest.approx(20e3 / np.sqrt(3), rel=0.01)       # from the first range
    with i18n.language("de"):
        assert scan_stages(t, voltages).attrs["stages"][0].description == "Erdschluss L3"
    with pytest.raises(ValueError, match="three line-to-earth voltages"):
        scan_stages(t, {"V1": ch["V1"]})

