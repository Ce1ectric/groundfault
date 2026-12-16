# -*- coding: utf-8 -*-
"""Figures of the documentation, generated from the demo campaign (no measurement data).

Usage::

    python docs/scripts/make_figures.py [--out docs/assets]

Writes PNG files of the report figures (English labels) and a screenshot-free set of interactive figures as HTML is
not needed – the documentation embeds the PNG files only.
"""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from groundfault import (Intervals, corrections, demo, detect_roles, earthing, equivalent_source, evaluate,  # noqa: E402
                         i18n, open_recording, pq, report, saturation, stages)
from groundfault.layout import ENGLISH  # noqa: E402


def evolving_fault(base, save):
    """Earth fault that turns into a double earth fault, with saturated current sensors."""
    path = os.path.join(base, "ST_evolving_10_000kHz.cfg")
    w = demo.make_evolving_fault_recording(path)
    rec = open_recording(path)
    k = w["t"] < w["t_off"] + 0.02
    t, x = w["t"][k], rec.read(0, rec.n)[k]
    c = {n: x[:, next(i for i, name in enumerate(rec.channel_names) if n in name)]
         for n in ("V1", "V2", "V3", "UE_100m", "UT_1m", "IF1", "IF2")}
    st = [stages.Stage(**s) for s in w["stages"]]
    r = saturation.reconstruct(t, {n: c[n] for n in ("IF1", "IF2")}, w["sensor_models"], c["UE_100m"],
                               rest=(0.0, w["t_on"] - 0.005), start=st[1].start,
                               zero=(w["t_off"] + 0.003, w["t_off"] + 0.013))
    u = {r"$u_\mathrm{E}$": c["UE_100m"], r"$u_\mathrm{vT}$": c["UT_1m"]}
    save(report.stage_waveforms(t, [{n: c[n] / 1e3 for n in ("V1", "V2", "V3")}, u], st, ["$u$ in kV", "$u$ in V"],
                                t_range=(st[0].start - 0.02, st[-1].end + 0.01)), "evolving_fault_stages")
    save(report.reconstructed_current(r, {n: c[n] for n in ("IF1", "IF2")}, st,
                                      t_range=(st[1].start - 0.01, st[-1].end + 0.01)), "evolving_fault_current")
    res = stages.evaluate_stages(t, {"i_f": r, "u_e": c["UE_100m"], "u_t": c["UT_1m"]}, st[1:], decay_ms=(2.0,))
    save(report.stage_ratio({r"$U_\mathrm{E}$": res.ratio("u_e", "i_f"), r"$U_\mathrm{vT}$": res.ratio("u_t", "i_f")},
                            ylabel="$U$ in V"), "evolving_fault_ratio")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "assets"))
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    i18n.set_language("en")
    base = tempfile.mkdtemp()
    d = demo.make_campaign(base, layout="en")
    camp = d["campaign"]

    def save(fig, name):
        report.save(fig, os.path.join(a.out, name), ("png",), close=True)
        print("written:", name + ".png")

    # substation series
    results = {}
    for w in d["substation"]:
        rec = open_recording(os.path.join(camp, w["cfg"]))
        b = w["intervals"]
        res = evaluate(rec, Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]), tuple(b["post_fault"])),
                       z_fault_ohm=w["Z_F"])
        results[w["Z_F"]] = (res, rec)
        res.save_json(ENGLISH.result_path(camp, os.path.splitext(w["file"])[0]))
    res0, rec0 = results[0.0]
    save(report.rms_trend(res0, rec0, channels=("i_res", "i_coil")), "substation_rms_trend")
    save(report.spectrum(res0), "substation_spectrum")
    save(report.phasor_diagram(res0), "substation_phasor_diagram")
    save(report.spectrum_comparison([results[z][0] for z in (0.0, 2.5, 5.0)], ["0 Ω", "2.5 Ω", "5 Ω"]),
         "substation_spectrum_comparison")
    entries = [dict(file=ENGLISH.result_path(camp, os.path.splitext(w["file"])[0]), Z=w["Z_F"], name="%g Ω" % w["Z_F"])
               for w in d["substation"]]
    series = equivalent_source.fit_equivalent_source(equivalent_source.load_series(entries))
    save(report.source_fit(series, Z_E=2.5), "equivalent_source_fit")
    save(report.ires_over_ze(series, 10.0), "equivalent_source_ires_over_ze")    # no limits: the user defines them

    # power-quality measurement of the demo busbar (synthetic export of the demo campaign), an invented factor 1.5
    pqa = pq.assess(pq.read(os.path.join(camp, d["pq"]["file"])), factor=1.5)
    levels = {"%g Ω" % z: pq.pre_fault_levels(results[z][0])[0][5] for z in (0.0, 2.5, 5.0)}
    save(report.pq_series(pqa), "pq_series")
    save(report.pq_duration(pqa, levels=levels), "pq_duration")
    save(report.pq_profile(pqa), "pq_profile")

    # disturbed states: network change at 3.8 s (Iv +12 A, coil currents unchanged) and the active residual current
    # increase of the demo from 4.6 to 5.4 s, both inside the steady-state interval
    path = os.path.join(base, "SUB_network_10_000kHz.cfg")
    demo.make_substation_recording(path, 0.0, duration=9.0, network_step=(3.8, 12.0))
    rec_n = open_recording(path)
    res_n = evaluate(rec_n, Intervals((2.6, 5.9), (0.2, 1.8), (7.0, 8.8)))
    save(report.rms_trend(res_n, rec_n, channels=("i_res", "i_coil")), "disturbances_rms_trend")

    evolving_fault(base, save)

    # transformer node: currents in the generator reference arrow system, active residual current increase
    path = os.path.join(base, "TR_0_10_000kHz.cfg")
    w = demo.make_transformer_recording(path, generator_reference=True, active_step=(3.0, 3.8, 12.0), duration=7.0,
                                        t_off=5.5)
    b = w["intervals"]
    res_t = evaluate(open_recording(path), Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]),
                                                     tuple(b["post_fault"])))
    save(report.transformer_power(res_t, orders=(5, 7, 11)), "transformer_power")
    save(report.transformer_impedance(res_t, orders=(5, 7, 11)), "transformer_impedance")

    # station with the earthing measurement of the demo database
    st = d["station"]
    rec = open_recording(os.path.join(camp, st["cfg"]))
    corr = corrections.load(camp)
    corr.apply(rec)
    roles = detect_roles(rec.channel_names, rec.units, corr.role_overrides(rec), corr.main_channel(rec),
                         corr.distances(rec))
    b = st["intervals"]
    res = evaluate(rec, Intervals(tuple(b["steady_state"]), tuple(b["pre_fault"]), tuple(b["post_fault"])),
                   roles=roles)
    save(report.station_frequency(res), "station_frequency")
    save(report.station_background(res), "station_background")
    with earthing.Database(d["db"]) as db:
        response = earthing.frequency_response(db, db.measurements(location="Station Elm Road")["measurement_id"])
    long_df, ratio = earthing.compare(res.table("station_frequency"), response, measurement="Station Elm Road")
    save(report.earthing_comparison(long_df, ratio), "station_earthing_comparison")
    spectrum, effective = earthing.reduction_factor(res, response)       # no typical range of r: defined by the user
    save(report.reduction_factor(spectrum, effective), "station_reduction_factor")
    check, _ = earthing.check_lv_network(res, response)
    save(report.lv_network(res.table("station_lv_network"), check), "station_lv_network")


if __name__ == "__main__":
    main()
