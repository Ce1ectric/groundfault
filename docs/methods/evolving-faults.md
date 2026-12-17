# Evolving faults and saturated sensors

A staged earth fault does not always end as planned: the voltage of the healthy phases, √3 times higher during the
earth fault, can break down the insulation at another place, and the earth fault turns into a double earth fault. The
recording then holds several short **stages** – each with its own current, from some ten to more than a thousand
amperes, and some only one period long –, and the current sensors, chosen for the residual current of a compensated
network, saturate. Such a recording still answers most questions:

* the stages are **found** from the steps of the line-to-earth voltages, each with the type of the fault;
* every channel is **scanned** for saturation and artefacts – in every evaluation, not only in this one;
* the single-phase stage is evaluated as usual, with a DC removal for a short interval;
* the current of the double earth fault is **reconstructed** from the unsaturated parts of the sensors – for every type
  of sensor, with the methods that apply side by side and the best evidence first;
* every stage gives one point of a linearity check: the earth potential rise per ampere does not depend on the
  current.

The steps are the same for every channel – find the saturation, describe the sensor, reconstruct from the best
evidence available, mark what was reconstructed –, only the model of the sensor changes.

| Step | Function |
|---|---|
| stages from the steps of the voltages | [`stages.scan_stages`](../reference/stages.md) |
| saturation and artefacts of every channel | [`saturation.scan`](../reference/saturation.md); in every evaluation the table `saturation` ([Saturated sensors](../user-guide/evaluation.md#saturated-sensors)) |
| the single-phase stage as a measurement | [`Settings.for_stage`](../reference/evaluation.md), `Settings(dc="fit")`, [`dsp.remove_drift`](../reference/dsp.md) |
| model of a sensor from its type and range, or from the recording | [`saturation.sensor_model`](../reference/saturation.md) (columns of the [corrections file](../user-guide/corrections.md)), [`fit_sensor`](../reference/saturation.md), [`fit_core`](../reference/saturation.md), [`find_limits`](../reference/saturation.md) |
| current of the saturated stages | [`saturation.reconstruct`](../reference/saturation.md) – with a reference, or with the model of the current |
| the methods side by side | [`saturation.evidence`](../reference/saturation.md) |
| phasors, peaks and ratios per stage | [`stages.evaluate_stages`](../reference/stages.md) |
| figures | [`report.stage_waveforms`](../reference/report.md), [`reconstructed_current`](../reference/report.md), [`stage_ratio`](../reference/report.md) |
| report | own sections of the [Word report](../user-guide/document.md#own-sections) |
| all steps in one workflow | [`api.EvolvingFault`](../reference/api.md), tab *Double earth fault* of the [GUI](../user-guide/gui.md) |

The figures and numbers on this page come from a synthetic recording with a known solution
([`demo.make_evolving_fault_recording`](../reference/demo.md)): 0.25 s after the inception the fault in L3 becomes a
double earth fault; its stages B, C and D last 18, 25 and 56 ms.

![Waveforms with the stages of the fault](../assets/evolving_fault_stages.png)

## The single-phase stage

A stage of 0.1 to 0.3 s right after the fault inception still contains the decaying DC component of the inception and,
if a sensor was overdriven, its recovery. Both are far larger there than the steady state allows for. The high-pass of
the [DC removal](signal-processing.md#dc-removal) needs an interval much longer than 1/f_c = 0.2 s; the mean of one
window leaves the slope of the decay in the window. `Settings(dc="fit")` fits a polynomial (one degree per 50 ms)
**together with** the harmonic orders to the interval and subtracts the polynomial only. `Settings.for_stage` sets what
a short stage needs:

```python
import groundfault as gf

settings = gf.Settings.for_stage(0.25)                # stage A of the demo: 250 ms
print(round(settings.T_win, 3), round(settings.T_hop, 3), settings.window, settings.dc, settings.f1_source)
```

```text
0.2 0.02 rectangular fit pre_fault
```

The window holds the largest whole number of periods that fits into the stage after `settle_ms` (at most ten), with a
rectangular window, which is exact over whole periods; the hop is one period. The network frequency of so short an
interval is uncertain, so `f1_source="pre_fault"` takes it from the interval before the fault. An interval longer than
0.5 s takes the high-pass also with `"fit"`, so the intervals before and after the fault are treated as usual. If the
DC component of a channel of the fault current or of a probe has not decayed across the steady-state interval of an
evaluation, a hint says so ([Saturated sensors](../user-guide/evaluation.md#saturated-sensors)).

## Why a saturated Rogowski coil can be repaired

A Rogowski coil with an active integrator does not measure the DC component: its integrator leaks, and the sensor acts
as a high-pass of order 1 to 3 with a cut-off frequency near 1 Hz. If the output reaches its limit, two things happen:

1. the signal is **clipped** – nothing is known about the current there, and
2. the integrator **loses its state** – when the sensor comes back, its output has the right slope but a wrong offset,
   which then decays with the time constants of the high-pass.

The offset is not an error that has to be estimated sample by sample. With the poles p_k of the high-pass

\[
H(s) = \prod_k \frac{s}{s - p_k}
\]

the inverse filter turns the recorded signal y back into the current, and the lost state becomes **one unknown
constant** per unsaturated segment j:

\[
i(t) = H^{-1}\{y\}(t) + c_j .
\]

The poles come from the recording itself: after the clearance the current is zero and the sensor shows its free
response, a sum of the modes e^(p_k·t) (`fit_sensor`). Some recorders couple the signal of the sensor to the input
through a high-pass **behind** the limiter. The plateaus of the clipped signal then droop instead of staying at the
limit; `coupling` names the pole of this high-pass, and the limits apply to the signal in front of it
(`SensorModel.at_limiter`).

![Recorded signals of two saturated sensors and the reconstructed current](../assets/evolving_fault_current.png)

## Sensors of every kind

Each model of a sensor records a current (`record`), inverts a recording (`invert`) and marks its saturated samples
(`saturation`), so `reconstruct` takes any of them:

| Sensor | Model | What a saturation leaves |
|---|---|---|
| Rogowski coil with integrator | `SensorModel` with the poles of its high-pass | clipped samples, and an unknown offset in every free segment after them (`memory`) |
| input range of the recorder, voltage divider, probe, Hall clamp | `SensorModel` without poles | clipped samples; the free samples are valid as recorded. The slowly drifting offset of a Hall clamp is taken out linearly between the rest before the fault and the range `zero` after it |
| iron-core clamp, current transformer | `CoreSensor` | the core saturates once its flux reaches the knee – earlier with a DC component or remanence. The samples up to the knee in every half period are valid, the rest is a gap; the valid samples carry no offset |

`sensor_model(kind, peak)` builds the model from the type and the range of the sensor – the columns `sensor`, `range`
and `poles` of the [corrections file](../user-guide/corrections.md), which reach the scan and the reconstruction with
the recording. The range is the largest instantaneous value that the sensor transfers. For a core it is the peak value
Î of the largest sinusoidal current at f1 without saturation, which gives the knee Î/(2π·f1) in A·s. Without a range
the limits follow from the plateaus of the recording (`find_limits`) – which works for a clipped output, not for a
core: its waveform shows no plateau.

The flux of a core is the integral of the voltage across the secondary loop, i.e. of the secondary current times the
resistance of the loop; referred to the primary current, λ(t) = λ_0 + ∫ i_2 dt in A·s. Below the knee the secondary
current follows the primary current, DC components included. At the knee the magnetising inductance collapses, the
magnetising branch takes the current, and the secondary current collapses until the primary current reverses. This
ideal saturation is the first approximation of a current transformer; a real core enters it gradually, so the samples
just before the knee are the least certain, and the detection widens every saturated range by `before_ms` and
`after_ms`. `fit_core` reads knee and remanence off a recording: while the core is saturated, the secondary current
stays near zero for a part of the half period, and the flux there stands at the knee – with saturations on both sides
the knee and the remanence follow, with one side the remanence is taken as zero.

## The reference fills the gaps

Where all sensors are clipped, the current follows from a **reference**: a measured quantity that the same current
drives through a linear path. The path is a first-order transfer function

\[
i(t) = \sum_r \left(g_{0,r}\,\tilde u_r(t) + g_{1,r}\,\frac{\mathrm{d}\tilde u_r}{\mathrm{d}t}\right),\qquad
T\,\frac{\mathrm{d}\tilde u_r}{\mathrm{d}t} + \tilde u_r = u_r .
\]

The earth potential rise at the fault location has this form (R_E, X_E of the earthing system), and so has the voltage
of the faulted phase at the busbar with the line to the fault in between (`derivative=False`: R + sL of the line).
g_0, g_1, the constants c_j and the time constant T follow together from **all unsaturated samples** by least squares.
In the gaps the current is the one of the reference, corrected linearly so that it meets the measured current at both
ends.

Two references with different paths check each other. The earth potential rise makes the ratio U_E/I_F of the filled
stages depend on itself, so a linearity check needs a current that does **not** use it: from the voltage at the
busbar, from the model of the current (below), or from a stage in which the sensors were free most of the time.

The range of the fit usually starts with the double earth fault (`start`), because in the single-phase stage the
reference follows the current differently (see [below](#what-the-stages-tell)). Before it, a sensor counts only up to
its first saturation; the discharge at the fault inception is often enough for that. From there on the offset of its
integrator is unknown, and once every sensor has been saturated, `current` is NaN and `measured` is False up to
`start`, although the sensors are free again. Evaluate the single-phase stage from the recorded signal with its DC
component removed, not from the reconstruction.

**Without a reference.** `reconstruct(…, reference=None)` fits a model of the current itself to the free segments: per
stage between `breaks`, the harmonics `orders` of `f1` and a DC component that decays from the start of the stage,

\[
i(t) = \sum_m \sqrt{2}\,\mathrm{Re}\!\left(\underline{I}_m\,e^{\mathrm{j}m\omega t}\right) + A\,e^{-(t - t_s)/T} ,
\]

the current of a linear fault loop driven by the voltages of the network, with one time constant T = L/R for all
stages. The model assumes that the current is stationary within a stage apart from its DC component; few free samples
determine few orders, so start with the fundamental. `max_gap_ms` leaves longer gaps unfilled (NaN, with a hint).

`Reconstruction` keeps the evidence: the segments with their offsets and the deviation from the reference, the gaps
with the peak and the adjustment at both ends, the residual of the fit, and the replicates of a jackknife that leaves
out one group of simultaneous segments at a time – `spread(function)` turns them into the standard error of anything
computed from the current.

## The best evidence first

Several methods give the current of a stage, and they do not rest on the same evidence. In this order, best first:

1. a **second sensor** of the same current with a larger range or another principle – measured; two sensors with the
   same range saturate together and add little;
2. **Kirchhoff's current law** from other measured currents, e.g. the transformer currents at the substation – a lower
   limit where generation and motors feed in too;
3. a reconstruction from a **reference** over a linear path (the earth potential rise, the voltage of the faulted phase
   at the busbar);
4. the **sensor model** alone;
5. the **model of the current** fitted to the free segments.

Interpolation suits only gaps much shorter than a period. `evidence` puts the methods side by side, stage by
stage and order by order: the `basis` of each (`measured`, `reference` or `model` – the assumption it rests on), its
phasor with the `error`, the share of samples of the stage that were not measured (`reconstructed_pct`), the distance
from the best method (`deviation_pct`), and `best` – the first method with a value that rests on measured samples. In
the workflow ([`api.EvolvingFault`](../reference/api.md)) the settings `wide_range`, `kirchhoff`, `reference`,
`second_reference` and `orders` name the channels of each method; its step *reconstruct* computes all that apply.

## Phasors of one period

A stage of one or two periods is too short for a DFT window, and a stage that starts with a step carries a decaying DC
component. `evaluate_stages` fits the orders, a constant and, with `decay_ms`, exponentials with given time constants
to each stage (`dsp.ls_phasors`). The number of orders follows from the length: a stage of one period gives the
fundamental and little else. `settle_ms` leaves out the start of a stage – the oscillation of the cables after a step.

```python
import os
import tempfile

import groundfault as gf
from groundfault import demo, saturation, stages

cfg = os.path.join(tempfile.mkdtemp(), "ST_evolving_10_000kHz.cfg")
truth = demo.make_evolving_fault_recording(cfg)
rec = gf.open_recording(cfg)
t, x = truth["t"], rec.read(0, rec.n)
channel = {name.split("_", 2)[-1].replace(" Inst", ""): x[:, k] for k, name in enumerate(rec.channel_names)}
t_on, t_off = truth["t_on"], truth["t_off"]
fault = [stages.Stage(**s) for s in truth["stages"]]                   # A single-phase, B … D double earth fault

# 1 sensor models from the free response after the clearance
free = t > t_off + 0.05
one = saturation.fit_sensor(t[free], channel["IF1"][free])
two = saturation.fit_sensor(t[free], channel["IF2"][free])
two = saturation.SensorModel(two.poles, coupling=two.poles[-1].real)    # AC coupling behind the limiter
print("IF1: %s" % ", ".join("%.3f%+.3fj" % (p.real, p.imag) for p in one.poles))
print("IF2: %s" % ", ".join("%.3f%+.3fj" % (p.real, p.imag) for p in two.poles))

# 2 reconstruction from the double earth fault on, reference: the earth potential rise
k = t < t_off + 0.02
current = saturation.reconstruct(
    t[k], {"IF1": channel["IF1"][k], "IF2": channel["IF2"][k]}, {"IF1": one, "IF2": two}, channel["UE_100m"][k],
    rest=(0.0, t_on - 0.005), start=fault[1].start, zero=(t_off + 0.003, t_off + 0.013))
print("filled gaps: %d, longest %.1f ms, largest peak %.0f A, residual %.2f A"
      % (len(current.gaps), current.gaps["duration_ms"].max(), current.gaps["peak_A"].abs().max(), current.residual))

# 3 phasors per stage and the ratio of the earth potential rise to the fault current
res = stages.evaluate_stages(t[k], {"i_f": current, "u_e": channel["UE_100m"][k]}, fault[1:], f1=50.0, decay_ms=(2.0,))
ratio = res.ratio("u_e", "i_f")
for _, r in ratio.iterrows():
    print("stage %s: I_F %6.1f A (true %6.1f A)   U_E %6.2f V   U_E/I_F %.4f Ω"
          % (r["stage"], r["denominator"], abs(truth["currents"][r["stage"]]), r["numerator"], r["ratio"]))
print("common ratio %.4f Ω, largest deviation %.1f %%" % (abs(ratio.attrs["common"]), ratio["deviation_pct"].abs().max()))
```

```text
IF1: -2.200+5.500j, -2.200-5.500j
IF2: -1.300+5.000j, -1.300-5.000j, -1.802+0.000j
filled gaps: 8, longest 9.2 ms, largest peak 2559 A, residual 0.41 A
stage B: I_F 1800.4 A (true 1800.0 A)   U_E 132.40 V   U_E/I_F 0.0735 Ω
stage C: I_F 1300.4 A (true 1300.0 A)   U_E  93.82 V   U_E/I_F 0.0721 Ω
stage D: I_F  400.1 A (true  400.0 A)   U_E  29.05 V   U_E/I_F 0.0726 Ω
common ratio 0.0728 Ω, largest deviation 2.0 %
```

The sensors clip at about 600 A; the currents of 1800 and 1300 A come back within 0.1 %. The ratios of the stages
differ by 2 % although the model is exactly linear: 18 ms are less than one period, and the fit cannot separate the
fundamental from the decaying component completely. A deviation of this size is the resolution of the check, not a
finding.

![Earth potential rise and touch voltage over the fault current of the stages](../assets/evolving_fault_ratio.png)

The current from the earth potential rise is no independent check of U_E/I_F. The model of the current is one – it
uses the free segments alone:

```python
model = saturation.reconstruct(
    t[k], {"IF1": channel["IF1"][k], "IF2": channel["IF2"][k]}, {"IF1": one, "IF2": two}, None,
    rest=(0.0, t_on - 0.005), start=fault[1].start, zero=(t_off + 0.003, t_off + 0.013),
    breaks=[s.start for s in fault[2:]])
print("model of the current: T = %.1f ms" % (1e3 * model.parameters["T_s"]))
ev = saturation.evidence(t[k], {"reference": current, "model": model}, fault[1:], decay_ms=(2.0,))
print(ev[ev["order"] == 1][["stage", "method", "basis", "magnitude", "angle_deg", "reconstructed_pct",
                            "deviation_pct", "best"]].round(2).to_string(index=False))
```

```text
model of the current: T = 2.0 ms
stage    method     basis  magnitude  angle_deg  reconstructed_pct  deviation_pct  best
    B reference reference    1800.38     170.02              74.71           0.00  True
    B     model     model    1800.03     170.01              74.71           0.03 False
    C reference reference    1300.44     135.00              75.00           0.00  True
    C     model     model    1300.29     135.00              75.00           0.01 False
    D reference reference     400.08     109.99              24.91           0.00  True
    D     model     model     400.07     110.00              24.91           0.01 False
```

Three quarters of the samples of the stages B and C were not measured; the two methods still agree within 0.03 %, and
the model finds the time constant L/R of the fault loop of the demo, 2 ms.

## Stages and saturation found automatically

The stages above come from the demo itself. `scan_stages` finds them from the recording: a step of the line-to-earth
voltages – or of a further signal such as the earth potential rise, which does not saturate – changes their RMS value
over half a period, and the type of each range follows from the fundamental of the three voltages as a share of the
phase voltage. `saturation.scan` lists the saturated ranges of every channel:

```python
found = stages.scan_stages(t, {p: channel[p] for p in ("V1", "V2", "V3")}, currents={"UE": channel["UE_100m"]})
print(found[["stage", "from_s", "to_s", "duration_ms", "kind", "phases"]].round(3).to_string(index=False))
scan = saturation.scan(t, {name: channel[name] for name in ("IF1", "IF2", "UE_100m")}, rest=(0.0, t_on - 0.005),
                       groups=[("IF1", "IF2")], cores=("IF1", "IF2"))
print(scan.round(3).to_string(index=False))
```

```text
stage  from_s  to_s  duration_ms            kind     phases
        0.000 1.000       1000.0     undisturbed
    A   1.000 1.250        250.0    single_phase         L3
    B   1.250 1.268         18.0 two_phase_earth     L1, L3
    C   1.268 1.293         25.0     three_phase L1, L2, L3
    D   1.293 1.349         56.0     three_phase L1, L2, L3
        1.349 5.349       4000.0    de_energized
channel    kind  from_s  to_s  duration_ms    value                    note
    IF1 plateau   1.250 1.293         42.3  580.256 4 plateaus at the limit
    IF2 plateau   1.250 1.290         39.1  624.780 4 plateaus at the limit
    IF1 plateau   1.255 1.304         49.3 -600.285 3 plateaus at the limit
    IF2 plateau   1.255 1.301         46.0 -595.717 3 plateaus at the limit
```

The ranges of the fault get the names A, B, …; `found.attrs["stages"]` holds them as `Stage` for `evaluate_stages`.
Two phases low with earth (`two_phase_earth`) is the double earth fault seen from one location – from its voltages
alone it cannot be told from a two-phase short circuit with earth there. Both sensors clip from the double earth fault
on, at their limits of about +580 and −600 A (IF1) and +625 and −596 A (IF2); the earth potential rise does not.
Every evaluation runs the same scan with the sensor models of the corrections file, starts the proposed steady-state
interval after a saturation of the fault current and leaves windows with saturated samples out of its reference
([Saturated sensors](../user-guide/evaluation.md#saturated-sensors)).

## What the stages tell

* **The linearity check** covers the measuring chain from some hundred amperes to the double earth fault: sensor,
  probe and recorder. A stage far off the common line points to a saturated channel that was taken as measured, to a
  wrong offset or to a probe that lost contact.
* **The single-phase stage need not lie on that line at the fundamental.** In a compensated network the earth fault
  also drives the capacitive currents of the network behind the station through its earthing system (screens, common
  earth). They belong to the earth potential rise, but not to the current at the fault location, and may reach the size
  of the residual current at 50 Hz, with another angle. In the double earth fault, whose current is many times larger
  while the displacement voltage is not, their share is small. The ratio of the double earth fault is the better value
  of r·Z_E at 50 Hz – as far as its current returns the same way: to the second fault location instead of the
  substation. The evaluation of a station gives a hint where the angle of U/I_F at 50 Hz is far from the value of the
  harmonics, and the shield currents of the cables tell the share
  ([Stations and the LV network](../user-guide/station.md#the-table-station_frequency)).
* **Filled samples are not measurements.** Peaks inside a gap are a result of the model; give them with the spread and
  with the second reference, not as recorded values.

## Protection of the measurement

A double earth fault cannot be ruled out in a staged earth fault test: the healthy phases carry the line-to-line
voltage for the whole test. A few measures before the test keep its current measurable:

* **One sensor with a range of several kiloamperes** next to the sensors for the residual current, on the same
  conductor – the best evidence for the stages of a double earth fault. Two sensors with the same range saturate
  together.
* **The references of a reconstruction on a common time base:** the earth potential rise at the fault location, the
  line-to-earth voltages at the busbar and the transformer currents of the substation. They follow the fault current
  over linear paths and do not saturate; recorded together with the sensors, they fill the gaps and check each other.
* **Type and range of every current sensor** in the [corrections file](../user-guide/corrections.md) (`sensor`,
  `range`, `poles`), and the input range of the recorder. The scan then knows the limits instead of reading them off
  plateaus, and it finds a core that saturates, whose waveform shows no plateau.
* **A rest before and after the fault.** The zero offsets of the sensors come from the interval before the inception;
  the free response of a Rogowski integrator after the clearance gives its poles and decays with its cut-off frequency
  of about 1 Hz – record a few seconds after the clearance.

## Assumptions

The sensor is linear up to its limit and its poles do not change; a core saturates ideally at its knee; the current is
zero in the interval `zero` after the clearance; the path to the reference is linear and of first order in the range
of the fundamental and the low orders; the reference is not saturated and not driven by other currents of the same
size; without a reference, the current of a stage is stationary apart from its decaying DC component. Two sensors on
the same conductor improve the offsets but do not double the evidence (they saturate at almost the same time).
