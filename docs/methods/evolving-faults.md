# Evolving faults and saturated sensors

A staged earth fault does not always end as planned: the voltage of the healthy phases, √3 times higher during the
earth fault, can break down the insulation at another place, and the earth fault turns into a double earth fault. The
recording then holds several short **stages** – each with its own current, from some ten to more than a thousand
amperes, and some only one period long –, and the current sensors, chosen for the residual current of a compensated
network, saturate. Such a recording still answers most questions:

* the single-phase stage is evaluated as usual, with a DC removal for a short interval;
* the current of the double earth fault is **reconstructed** from the unsaturated parts of the sensors;
* every stage gives one point of a linearity check: the earth potential rise per ampere does not depend on the
  current.

| Step | Function |
|---|---|
| DC removal in an interval of a few periods | `Settings(dc="fit")`, [`dsp.remove_drift`](../reference/dsp.md) |
| sensor model from the free response after the clearance | [`saturation.fit_sensor`](../reference/saturation.md), [`find_limits`](../reference/saturation.md) |
| current of the saturated stages | [`saturation.reconstruct`](../reference/saturation.md) |
| phasors, peaks and ratios per stage | [`stages.evaluate_stages`](../reference/stages.md) |
| figures | [`report.stage_waveforms`](../reference/report.md), [`reconstructed_current`](../reference/report.md), [`stage_ratio`](../reference/report.md) |
| report | own sections of the [Word report](../user-guide/document.md#own-sections) |

The figures and numbers on this page come from a synthetic recording with a known solution
([`demo.make_evolving_fault_recording`](../reference/demo.md)): 0.25 s after the inception the fault in L3 becomes a
double earth fault; its stages B, C and D last 18, 25 and 56 ms.

![Waveforms with the stages of the fault](../assets/evolving_fault_stages.png)

## The single-phase stage

A stage of 0.1 to 0.3 s right after the fault inception still contains the decaying DC component of the inception and,
if a sensor was overdriven, its recovery. Both are far larger there than the steady state allows for. The high-pass of
the [DC removal](signal-processing.md#dc-removal) needs an interval much longer than 1/f_c = 0.2 s; the mean of one
window leaves the slope of the decay in the window. `Settings(dc="fit")` fits a polynomial (one degree per 50 ms)
**together with** the harmonic orders to the interval and subtracts the polynomial only. Choose the window so that it
fits into the stage:

```python
settings = gf.Settings(dc="fit", T_win=0.16, T_hop=0.01)
```

An interval longer than 0.5 s takes the high-pass also with `"fit"`, so the intervals before and after the fault are
treated as usual. The network frequency of so short an interval is uncertain; set `estimate_frequency=False` or take
f1 from the undisturbed operation before the fault if the two differ.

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
busbar, or from a stage in which the sensors were free most of the time.

The range of the fit usually starts with the double earth fault (`start`), because in the single-phase stage the
reference follows the current differently (see [below](#what-the-stages-tell)). Before it, a sensor counts only up to
its first saturation; the discharge at the fault inception is often enough for that. From there on the offset of its
integrator is unknown, and once every sensor has been saturated, `current` is NaN and `measured` is False up to
`start`, although the sensors are free again. Evaluate the single-phase stage from the recorded signal with its DC
component removed, not from the reconstruction.

`Reconstruction` keeps the evidence: the segments with their offsets and the deviation from the reference, the gaps
with the peak and the adjustment at both ends, the residual of the fit, and the replicates of a jackknife that leaves
out one group of simultaneous segments at a time – `spread(function)` turns them into the standard error of anything
computed from the current.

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
  substation.
* **Filled samples are not measurements.** Peaks inside a gap are a result of the model; give them with the spread and
  with the second reference, not as recorded values.

## Assumptions

The sensor is linear up to its limit and its poles do not change; the current is zero in the interval `zero` after
the clearance; the path to the reference is linear and of first order in the range of the fundamental and the low
orders; the reference is not saturated and not driven by other currents of the same size. Two sensors on the same
conductor improve the offsets but do not double the evidence (they saturate at almost the same time). Iron-core
current transformers and clamps saturate in another way – their core, not their output – and are not covered.
