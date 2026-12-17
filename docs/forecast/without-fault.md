# Without an earth fault (V3)

Before the first staged fault test – or where none is possible – the harmonic fault current of a busbar comes from
undisturbed recordings of the transformer node and the network data (method **V3**). A recorder at the transformer
records the HV voltages, the MV busbar voltages and the transformer currents in one device; the recordings measure the
MV network per order with its damping, and the fault loop with the upstream impedance and the zero sequence gives the
fault current.

| Step | Data | Result | Functions |
|---|---|---|---|
| upstream impedance | R and X of the HV network from the short-circuit calculation (c = 1.1), rating plate of the transformer – or the transformer from the recordings | Z_up per order | [`impedance_at_order`][groundfault.forecast.network_data.impedance_at_order], [`transformer_reactance`][groundfault.forecast.network_data.transformer_reactance], [`transformer_impedance`][groundfault.transformer.transformer_impedance] |
| MV network | undisturbed recordings of the transformer node, e.g. one every hour of a measuring day | Z_MV per order and recording, the pooled estimate | [`mv_network_series`][groundfault.transformer.mv_network_series] |
| forecast | harmonic voltages of the busbar, I_C, I_L and the damping d of the coil controller | the current per order and fault impedance, I_H and I_RES; per recording and its quantile | [`estimates_without_fault`][groundfault.forecast.bounds.estimates_without_fault], [`network_estimate_series`][groundfault.forecast.bounds.network_estimate_series] |

The notebook `forecast_without_fault.ipynb` (German `Prognose_ohne_Erdschluss.ipynb`) and the tab *Without fault* of
the [GUI](../user-guide/gui.md) run the whole sequence ([below](#the-notebook)). V3 does not know the source that
arises in the fault: at the orders of the zero sequence (3, 9, 15 …) there is no forecast without an earth fault – a
current of your own for them, e.g. from a staged test of the network, enters I_H
([below](#orders-of-the-zero-sequence-the-fundamental-and-the-earth-potential-rise)).

!!! warning "V0 to V2 are deprecated"
    The estimates from network data alone – the classical estimate (V0), the resonance bound (V1) and the estimate
    with an assumed damping of the MV network and its envelope (V2) – are deprecated since 3.8.0 and will be removed in
    4.0.0: the forecast concentrates on the transformer node (V3) and on measured earth faults
    ([V4 to V7](model.md)). [`classical_bound`][groundfault.forecast.bounds.classical_bound],
    [`resonance_bound`][groundfault.forecast.bounds.resonance_bound],
    [`network_data_estimate`][groundfault.forecast.bounds.network_data_estimate],
    [`network_data_envelope`][groundfault.forecast.bounds.network_data_envelope],
    [`mv_network_from_data`][groundfault.forecast.network_data.mv_network_from_data],
    [`earth_capacitance`][groundfault.forecast.network_data.earth_capacitance] and
    [`resonance_order`][groundfault.forecast.network_data.resonance_order] compute as before and warn
    (`FutureWarning`); `estimates_without_fault(…, v0_to_v2=False)` gives the table of 4.0.0, V3 alone. Their
    description stays in the documentation of version 3.7
    ([`docs/forecast/without-fault.md` of v3.7.0](https://github.com/Ce1ectric/groundfault/blob/v3.7.0/docs/forecast/without-fault.md)).

## The fault loop

V3 uses the [fault loop](model.md#fault-loop-per-order) at the busbar with the magnitude of the harmonic voltage U_m
of the busbar before the fault as the source,

\[
I_{\text{F},m} = \frac{3\,U_m}{\lvert \underline{Z}_{0,m} + \underline{Z}_{1,m} + \underline{Z}_{2,m} + 3 Z_\text{F}\rvert},
\qquad
\underline{Z}_{0,m} = \frac{1}{j\,(m/X_{C0} - 1/(m\,X_{L0}))} + d\,X_{C0},
\qquad
\underline{Z}_{1,m} = \underline{Z}_{2,m} = \Bigl(\frac{1}{\underline{Z}_{\text{up},m}} + \frac{1}{\underline{Z}_{\text{MV},m}}\Bigr)^{-1}
\]

with X_C0 = 3·U_LE/I_C and X_L0 = 3·U_LE/I_L from the coil controller, its damping d = I_w/I_C as a series resistance
of the zero sequence ([below](#damping-of-the-zero-sequence)), the upstream impedance Z_up of transformer and HV
network and the MV network Z_MV seen from the busbar, measured in undisturbed operation
([below](#v3-the-mv-network-measured-in-undisturbed-operation);
[`network_estimate`][groundfault.forecast.bounds.network_estimate]).

**Upstream impedance.** The network calculation delivers the HV network as R and X at the fundamental, computed with
the voltage factor c = 1.1 of IEC 60909-0 (Z_Q = c·U_nQ²/S″_kQ) and referred to the MV side; the transformer comes
from its rating plate:

\[
X_\text{T} = u_\text{k}\,\frac{U_\text{rT}^2}{S_\text{rT}},\qquad
\underline{Z}_m = R_m + j\,m\,X \quad\text{with}\quad R_m = R\ (\text{"constant"})\ \text{or}\ R_m = m\,R\ (\text{"proportional"}),
\qquad
\underline{Z}_{\text{up},m} = \underline{Z}_{\text{T},m} + \underline{Z}_{\text{HV},m}
\]

([`transformer_reactance`][groundfault.forecast.network_data.transformer_reactance],
[`impedance_at_order`][groundfault.forecast.network_data.impedance_at_order]) with the rated voltage U_rT of the
transformer's MV winding (e.g. 21 kV for a 110/21-kV transformer – the nominal voltage of the network, 20 kV, would
make X_T 9 % smaller) and its resistance R_T where you know it. For the resistance at the orders there is no rule that
always holds, so it is yours, the same for the transformer and the HV network: `"constant"` keeps the resistance of
the fundamental (lines without skin effect – the lower limit), `"proportional"` lets it rise like X (skin effect, eddy
currents; R/X as at the fundamental). Neither rule is on the safe side in general: in the example below the
proportional one gives the larger current – more resistance damps the parallel resonance of upstream impedance and MV
network and lowers Z_1. With only S″_k at hand,
[`hv_network_reactance`][groundfault.forecast.network_data.hv_network_reactance] gives X_Q = c·U_n²/S″_k. The upstream
impedance can also be measured: the transformer from the recordings of V3
([below](#the-transformer-from-the-same-recordings)), Z_up from a variation driven from the MV side
([below](#check-of-the-upstream-impedance)) or from an earth fault recorded with the transformer currents
([transformer node](../methods/transformer-node.md#upstream-impedance-from-the-fault-related-change)).

What these formulas assume: X_T is the short-circuit reactance of the rating plate ([IEC 60909-0](#references),
without the correction factor K_T, which belongs to the short-circuit calculation); u_k holds for the principal tap
and changes by a few percent over the tapping range. R and X of the HV network refer the network feeder to the MV side
– exactly with the square of the actual ratio t of the transformer (rated voltages and tap position, e.g. the `ratio`
that [`transformer_impedance`][groundfault.transformer.transformer_impedance] measures); with another ratio the
difference, up to about 10 % of Z_HV, is around 1 % of Z_up. The rise of X with m holds for the leakage reactance of
the transformer; its resistance rises with the frequency as well (eddy-current and stray losses,
[CIGRE](#references)). For the HV network the rise with m assumes an inductive network without a resonance up to the
order – see [What the sequence impedances contain](model.md#what-the-sequence-impedances-contain) for the resonance of
the HV network and how the recordings measure the split.

**Resonance of the busbar.** The upstream impedance resonates with the operating capacitance C_1 of the MV network at
m_r = √(X_C1/X_up) with X_C1 = 1/(ω₁·C_1) – in the example below (C_1 = 65 µF, X_up = 1.92 Ω) at m_r = 5.05. Near it
the damping of the MV network sets the current, and network data do not give it with the accuracy it needs – the
reason why V3 measures Z_MV with its damping. Below m_r the positive and negative sequence are inductive and partly
cancel the capacitive zero sequence: a series resonance of the fault loop, for a cable network with m_r ≈ 5 near
m ≈ 3.

### Damping of the zero sequence

The damping d = I_w/I_C of the coil controller is a quantity of the fundamental. The literature writes it with
parallel losses – the losses of the coils and the leakage of the network as resistances parallel to the earth
capacitances ([Obkircher](#references)) –, and its estimates of the harmonic residual current leave the shunt
admittances out at the harmonic orders and keep the series resistances of the lines ([VDE Impuls](#references)).
How d acts at order m depends on where the losses arise;
[`zero_sequence_impedance`][groundfault.formulas.zero_sequence_impedance] offers the two limiting forms:

| `damping` | Z_0,m | Stands for | At order m |
|---|---|---|---|
| `"series"` (default) | 1/(j·(m/X_C0 − 1/(m·X_L0))) + d·X_C0 | resistances that the capacitive current passes: conductors, cable screens, the return through earth | the same resistance at every order; not meant for m = 1 (in a tuned network no active current is left) |
| `"parallel"` | 1/(d/X_C0 + j·(m/X_C0 − 1/(m·X_L0))) | losses of the coils, leakage – the definition of d | equivalent to a series resistance of about d·X_C0/m²: hardly any damping; exact at m = 1 (I_w = d·I_C) |

Both are limiting cases of one **model assumption**. The damping that the coil controller measures is the sum of a
series share d_s and a parallel share d_p:

* **Series share.** The lumped earth capacitance is an idealisation: the capacitance is distributed along the feeders,
  and its current passes the conductor and screen resistances on the way. An open feeder of length l with the
  resistance R′ and the capacitance C′ per length acts like its capacitance in series with R′·l/3 (the exact line
  equations and a ladder of 2000 sections agree with it to 2 % up to 350 Hz for the feeder below), so
  d_s = (R′·l/3)·ω₁·C′·l – independent of the number of parallel feeders, growing with the square of their length.
  At the harmonic orders the resistance stays (and rises with the skin effect and the return through earth).
* **Parallel share.** The leakage of cables, overhead lines and other equipment between conductor and earth, and the
  losses of the coils, whose series resistance converts to a parallel conductance R/(R² + X²). At order m a constant
  conductance is worth a series resistance of about d_p·X_C0/m²; that of the coils falls even faster.

With d = d_s + d_p the zero sequence is Z_0,m ≈ −j·X_C0/m + d_s·X_C0 + d_p·X_C0/m²: `"series"` takes all of d as d_s,
`"parallel"` all of it as d_p. The coil controller cannot tell them apart, and the split differs from network to
network – 10 km of cable with a zero-sequence resistance of 1 Ω/km and 0.3 µF/km give d_s = 0.3 %, 20 km 1.2 %, of a
measured d of typically 2 to 5 %. Zero-sequence impedances measured in staged tests have supported the size d·X_C0 at
the harmonic orders, which is why the series form is the default. The
series form gives the **smaller** current. In the example below (d = 0.03, Z_F = 0) the true loop gives 24.06 A at
250 Hz and 16.47 A at 350 Hz with the series form and 25.15 A and 17.14 A with the parallel one (+4.5 % and +4.1 %;
without any damping of the zero sequence 25.20 A and 17.16 A). The difference grows where the MV network damps
little and shrinks with the fault impedance. Compare both (`damping="parallel"` in
[`network_estimate`][groundfault.forecast.bounds.network_estimate],
[`estimates_without_fault`][groundfault.forecast.bounds.estimates_without_fault] and
[`network_estimate_series`][groundfault.forecast.bounds.network_estimate_series], notebook `Z0_DAMPING`), and where
it decides, measure Z_0 with a staged test ([Model and equations](model.md#calibration-with-a-staged-fault-test)).

## V3 – the MV network measured in undisturbed operation

V3 measures the MV network Z_MV per order, with its damping, in undisturbed operation. A recorder at the transformer
records the HV voltages, the MV busbar voltages and the transformer currents in **one device**; every 200-ms window
gives the phasors per order.

### The instrument

In undisturbed operation the harmonic sources of the HV and of the MV network vary all the time. A variation driven
from the HV side changes busbar voltage and transformer current by ΔU = Z_MV·ΔI (current from the HV into the MV
network), one driven from the MV side by ΔU = −Z_up·ΔI. The ratio of the deviations, ΣΔU·ΔI*/Σ|ΔI|², mixes both and
lies between Z_MV and −Z_up. A quantity that varies with the HV sources but not with the MV sources separates them – an
**instrumental variable** (a term from statistics: an auxiliary quantity that varies with the cause one wants to
measure but not with the disturbance). The HV voltage nearly is one; corrected by the voltage drop that the transformer
current itself causes over the HV network, E = U_HV + Z_HV·I_T, it is the voltage of the HV source, which the MV
sources do not change. With the deviations of the windows from their mean

\[
\underline{Z}_\text{MV} = \frac{\sum \Delta\underline{U}\,\Delta\underline{E}^{*}}{\sum \Delta\underline{I}\,\Delta\underline{E}^{*}}
\]

per order and sequence ([`mv_network_impedance`][groundfault.transformer.mv_network_impedance] with `Z_hv`). Evaluate
the **natural sequence** of an order (negative sequence at 250 Hz, positive at 350 Hz): the other sequence varies
little. The MV network is symmetrical, so its value holds for both sequences.

### Angle error of the current transformers

Near the resonance Z_MV is capacitive with a damping that is small against its susceptance; a few degrees of angle
error of the transformer current change the real part of Y_MV = 1/Z_MV and with it the forecast by about 1–2.5 % per
degree. Measure the angle error once: a reference clamp with a small known angle error, for a few minutes parallel to a
transformer current in the same recorder, gives per order

\[
\varphi_m = \arg \sum \underline{I}_{\text{CT},m}\,\underline{I}_{\text{ref},m}^{*}
\]

([`ct_angle_from_reference`][groundfault.transformer.ct_angle_from_reference]); `ct_angle_deg` rotates the current
phasors back before the estimate.

### Who drives the variation – the share of the HV side

The estimate holds only where the HV network drives a fair share of the variation. Where the sources in the MV network
drive most of it, the MV variations that still reach the instrument through an inexact Z_HV gain weight, the instrument
becomes weak, and the estimate drifts towards −Z_up. The correlation between current and instrument and the angle of
the result do not show this until the MV side drives nearly everything. The recording itself shows it:
ΔU + Z_up·ΔI is the variation of the HV source referred to the MV side, and the part Z_MV/(Z_up + Z_MV) of it reaches
the busbar, so

\[
s_\text{HV} = \Bigl\lvert\frac{\underline{Z}_\text{MV}}{\underline{Z}_\text{up} + \underline{Z}_\text{MV}}\Bigr\rvert^2
\frac{\sum\lvert\Delta\underline{U} + \underline{Z}_\text{up}\,\Delta\underline{I}\rvert^2}{\sum\lvert\Delta\underline{U}\rvert^2}
\]

is the share of the HV-driven variation in the variance of the busbar voltage – column `hv_share` with `Z_up`, assessed
with `min_hv_share`. Two further ways give the same share: the square of the correlation between busbar voltage and
instrument (`corr_U_hv`², without Z_up), and the position of the plain ratio ΣΔU·ΔI*/Σ|ΔI|² on the line from Z_MV to
−Z_up – the complex power of the variation, ΣΔU·ΔI*, compared with what it would be if only the HV side drove it. In
synthetic test series of a few hundred networks the three agreed closely with the true share (correlation about 0.97),
and the forecast with the measured Z_MV stayed within about ±10 % where the HV network drove at least a third of the
variation; below a fifth it degraded quickly. Choose `min_hv_share` from such tests or from a comparison with staged tests in your
own networks; the package contains no value. The share holds only with the corrected instrument (`Z_hv`): with the HV
voltage itself as instrument the estimate drifts where the MV side dominates, and the share is overestimated with it –
`min_hv_share` therefore needs `Z_hv` and `Z_up`.

**The power flow does not show it.** The harmonic power flowing through the transformer tells who supplies the
*level*, not who drives the *variation*: in the synthetic series the mean 250-Hz power flowed from the HV into the MV
network in the same share of the networks at every share of the HV-driven variation, and it changes with the phase
between the sources. The active power of the variation itself flows into the MV network as long as the MV network
carries most of the damping (its resistance was some 30 times that of the upstream impedance at 250 Hz); it changed
its sign only where the HV side drove hardly 5 % of the variation. In the demo of the example below:

| Recording | `hv_share` (250 Hz) | mean 250-Hz power, HV → MV | active power of the variation |
|---|---|---|---|
| 02 h | 0.81 | 197 W | 14.2 W |
| 06 h | 0.64 | 170 W | 9.9 W |
| 10 h | 0.18 | 170 W | 2.3 W |
| 12 h | 0.03 | 175 W | 0.4 W |
| 16 h | 0.27 | 169 W | 3.5 W |
| 22 h | 0.68 | 178 W | 10.7 W |

Only the complete complex power of the variation, set against Z_MV and −Z_up, carries the share – the third way above.

### The other sequence

The natural sequence of an order (5, 11 … negative, 7, 13 … positive) carries the harmonic sources and the larger
values. Where the sources of the MV network drive its variation – `hv_share` small in every recording, also during the
night –, the other sequence may still be driven from the HV side: its sources (unbalanced loads and the HV background)
are small, but its variation follows the HV voltage. A symmetrical MV network has the same impedance in both
sequences, so `mv_network_series(…, sequence="other")` (notebook `V3_SEQUENCE = "other"`) gives Z_MV from there. Check
`hv_share` of both, and with a staged test or a recorded earth fault check that the other sequence gives the same
current – the voltages and currents of the other sequence are small, so the angle error of the current transformers
and noise weigh more.

### The transformer from the same recordings

V3 needs the upstream impedance Z_up = Z_T + Z_HV. Without the nameplate of the transformer, the recordings of V3 give
Z_T themselves: between the HV and the MV voltage transformers there is only the transformer, so U_MV = a·U_HV − Z_T·I
holds in every window, and least squares over the undisturbed windows give the ratio and Z_T per order
([`transformer_impedance`][groundfault.transformer.transformer_impedance],
[Transformer node](../methods/transformer-node.md#transformer-impedance-from-undisturbed-operation)). The HV network
still comes from the short-circuit calculation. With the nameplate at hand the measured value checks it (tap position).

The recordings of a measuring day differ in the **tap position** of the transformer: the ratio is fitted per
recording (and per range), Z_T is the mean over the tap positions, and a hint names the spread of the ratio. A range
must not contain a tap change – the two estimates of the fundamental then drift apart and the value is flagged. The
fundamental gives Z_T only if the load varies within the range; R_T needs the angle error of the current transformers
(`ct_angle_deg`), X_T does not ([Transformer node](../methods/transformer-node.md#transformer-impedance-from-undisturbed-operation)).

### Check of the upstream impedance

Where the sources of the MV network drive the variation, the HV source stays still, and busbar voltage and HV voltage
change only by the drops over the upstream impedances: ΔU = −Z_up·ΔI and ΔU′_HV = −Z_HV·ΔI (U′_HV the HV voltage
referred to the MV side with the ratio and the vector group of the fundamental). The simple regressions over the
windows of such a recording measure Z_up and Z_HV
([`upstream_from_variation`][groundfault.transformer.upstream_from_variation], notebook `UPSTREAM_RECORDINGS`) – a check
of the network data; the values of the natural sequences may also be given to `mv_network_series` as `Z_up` and
`Z_hv`.

Choose recordings in which the HV side drives hardly anything. With a share s_I of the HV-driven variation in the
variance of the current (larger than `hv_share` where |Z_MV| < |Z_up|), the regressions give

\[
(1 - s_I)\,\underline{Z}_\text{up} - s_I\,\underline{Z}_\text{MV}
\qquad\text{and}\qquad
\underline{Z}_\text{HV} - s_I\,(\underline{Z}_\text{up} + \underline{Z}_\text{MV})
\]

– the large real part of Z_MV turns the small resistances negative already at a few percent, and the small Z_HV is
spoilt first: the check is one of the reactance X_up. In the demo the recording of 12 h (`hv_share` 0.03 and 0.02)
gives X_up/m = 1.90 Ω and 1.88 Ω at 250 and 350 Hz against 1.92 Ω of the network data, but R_up = −0.10 Ω and −0.18 Ω
instead of 0.08 Ω and X_HV/m = 0.10 Ω and 0.08 Ω instead of 0.12 Ω; with the recording of 10 h added (0.18 and 0.10)
X_up/m falls to 1.86 Ω and 1.76 Ω. A high `corr_U_I` shows one dominant driver, not which one.

### Two transformer currents, long and disturbed recordings

* **Two currents.** If one transformer current is missing or ignored, it follows from the zero sum of the other two –
  valid in undisturbed operation at the harmonic orders
  ([Transformer node](../methods/transformer-node.md#two-transformer-currents)).
* **Long recordings** – minutes at 100 kHz – are read in pieces of 30 s (`IV_CHUNK_S`); the deviations still refer to
  the mean of the whole range.
* **A recording with an earth fault** – e.g. the transformer node recorded during a staged test – is usable before and
  after the fault: give the undisturbed ranges (`intervals`, notebook `INTERVALS`).
* **Recordings of another recorder** (MAT files) are opened with the corrections of their campaign – factors and channel
  roles ([`open_corrected`][groundfault.corrections.open_corrected]).

### Phasor files for long measurements

The samples of long undisturbed measurements are large – nine channels at 10 kHz fill about 1.3 GB per hour –, and V3
uses only the phasors of a few orders per 200-ms window. [`write_phasors`][groundfault.phasors.write_phasors] keeps
exactly these in a phasor file (`*.phasors.npz`): per window and channel the phasors of the chosen orders (by default
1, 3, 5, 7, 11, 13 – about 8 MB per hour). The functions of V3 take such a file like a recording, and the result is
the one of the samples:

```python
from groundfault import phasors, transformer

path = phasors.write_phasors("node_1200.cfg")                  # node_1200.phasors.npz next to the recording
transformer.mv_network_impedance(path, orders=(5, 7), Z_hv=Z_hv, Z_up=Z_up)
```

In the notebook, `RECORDINGS` may name phasor files (`"…/*.phasors.npz"`). The file holds the values as recorded;
the corrections file of the campaign applies when it is opened, with the rules of the recording it was computed from –
a correction entered later needs no new file. Its windows are fixed when it is written: other settings (window length,
window function) given to an evaluation are not applied to it, and a hint says so. A phasor file has no samples: keep
the samples of at least one recording of a series as evidence, and of every recording with an earth fault (its
evaluation needs them). With a reference
clamp, write the file with all channels – [`ct_angle_from_reference`][groundfault.transformer.ct_angle_from_reference]
reads it as well.

### A measuring day

Who drives the variation changes over the day – inverters, loads and the HV background change –, so one recording
says little about the network. Record at several times, e.g. ten minutes every hour for a day including the night;
[`mv_network_series`][groundfault.transformer.mv_network_series] evaluates each recording on its own, takes the
polarity of the currents once from all of them, and pools the reliable recordings of each order (the sums of all their
windows, like one long recording). Two minutes per recording give a usable estimate, ten minutes halve its spread;
longer recordings help little, because the spread of the network state over the day remains. A long recording in which
the HV side drives only at times is cut into sections (`sections_s`, notebook `SECTIONS_S`), each an entry of its own,
and its reliable sections are pooled. If hardly any recording passes, the MV side drives the variation at this busbar
most of the time: a staged fault test (V4) is the way to the forecast.

What the share does not check: an angle error of the current transformers (measure it with the reference clamp), and
the parts of the loop that still come from network data – Z_0 from the coil controller and Z_up. A staged test per
network shows how far they carry.

### Limits

* **One device.** HV voltages, MV voltages and transformer currents need a common sampling; two devices need a common
  time base better than about 10 µs (1° at 250 Hz).
* **HV voltages.** The instrument needs them; inductive HV voltage transformers are usable at the orders 5 and 7 – check
  their frequency response for higher orders.
* **Polarity.** Taken from the transformer: Kirchhoff's voltage law across it gives Z_T, which is inductive – with the
  fundamental and the natural sequences whose reactance differs significantly from zero
  ([`KVL_SIGNIFICANCE`][groundfault.transformer.KVL_SIGNIFICANCE]). Only where these do not decide, the passivity of the
  result does (Z_MV has a positive real part); a recording driven from the MV side then gives −Z_up and is marked as
  not reliable, and a hint names a conflict between the two. Give the polarity yourself (`sign`, notebook `SIGN`)
  where neither decides – from an earth fault of the same recorder.
* **Parallel transformers.** The estimate is the MV network seen through the measured transformer; with a parallel
  transformer on the busbar its share of the current enters.
* **Empty start of a recording.** A recorder may write samples before its inputs deliver a signal (seen: the first
  0.3 s at almost zero). Inside an undisturbed range the jump to the signal level would act as a large variation and
  distort V3 – in one recording the HV share of an order rose from 0.04 to 0.84. Such a start – the voltages and the
  transformer currents all below 5 % of their usual level (`EMPTY_LEVEL`, windows of 20 ms) – is found
  ([`Recording.empty_start`][groundfault.comtrade.Recording.empty_start]) and left out of the ranges, also when a
  phasor file is written; the hints say so. The pre-fault interval of an earth fault begins after it as well.
* **Channel names.** MV busbar voltages named by the suffix "MS" (`UL1E MS`, `U2MS`) get the roles `u_l1e` …, as the
  suffix "HS" gives the HV roles; other names are assigned in the
  [corrections file](../user-guide/corrections.md#channels-of-another-recorder).
* **Units.** Impedances are quotients of voltages and currents: a recording in kV, kA, mV or mA is converted to V
  and A when it is opened ([Units](../user-guide/campaigns.md#units-of-the-channels)).
* **Tap changer.** One tap position per range; see [above](#the-transformer-from-the-same-recordings).

## From the MV network to the forecast

[`estimates_without_fault`][groundfault.forecast.bounds.estimates_without_fault] with `v0_to_v2=False` gives V3 per
order and fault impedance with the pooled MV network, and the rows `I_H` = √Σ I_m² over the orders. The fault
impedance is one value, a value per order (complex, e.g. the transfer impedance of a station in the loop) or a sequence
of such variants.

**Per recording and its quantile.** The state of the network changes over the day and the year, and the forecast
needs its unfavourable quantile, not the estimate of the pooled recordings.
[`network_estimate_series`][groundfault.forecast.bounds.network_estimate_series] gives every reliable recording or
section its own MV network and its own V3, and the quantile over them – the quantile is yours (notebook `QUANTILE`),
taken per order and of I_H and I_RES themselves. With the quantile of the voltage (e.g. the 95 % quantile of a
power-quality measurement) the quantile of the current is the forecast with the corresponding quantile of the loop
impedance. The quantile of I_H is smaller than √Σ of the quantiles of the orders (`attrs["IH_of_quantiles_A"]`) when
the orders do not reach their high values at the same time. An entry without a reliable value of an order has no I_H;
a hint says how many are left out.

### Orders of the zero sequence, the fundamental and the earth potential rise

* **Orders of the zero sequence** (3, 9, 15 …) have no estimate without an earth fault – their source arises in the
  fault. A current per such order from your own source, e.g. a staged test of the network (`zero_sequence_A`, notebook
  `ZERO_SEQUENCE_A`; no default), stands in its own row (`given`) and enters I_H.
* **The fundamental** (`fundamental_A`, notebook `FUNDAMENTAL_A`) adds the rows `I_1` and I_RES = √(I_1² + I_H²).
* **Earth potential rise per order.** The transfer impedance T_n = U_E,n/I_F,n of a station – the earth potential rise
  per ampere of the fault current of order n, the reduction factor included – changes with the frequency. With `T`
  (notebook `TRANSFER_IMPEDANCE`: one value for every order, from a measurement or a calculation; no default) the
  table adds |T_n| and U_E,n = I_n·|T_n|, which add as RMS values
  ([`earth_potential_rise`][groundfault.formulas.earth_potential_rise];
  [Assessment](../methods/assessment.md#earth-potential-rise-per-order)). T_n is not added to the loop: give it in
  `Z_F` for that – left out, the current stays on the safe side.

## Assumptions and their basis

Every part of the estimate rests on a model. The table names each assumption, what it is based on – a standard, the
literature or the electrotechnical argument – and where it ends.

| Assumption | Basis | Holds while |
|---|---|---|
| Fault loop: positive-, negative- and zero-sequence network in series with 3·Z_F; the source is the harmonic voltage of the faulted phase before the fault | Thevenin's theorem (superposition in a linear network) with symmetrical components ([Fortescue](#references)); the same loop for the harmonic residual current in the [VDE Impuls](#references) | the network is linear and its harmonic sources do not change with the fault; no source arises in the fault (orders 3, 9, 15 …: no forecast) |
| Z_1 = Z_2 | lines, cables, transformers and passive loads have the same impedance in both sequences; at the harmonic orders also machines (slip ≈ 1 in both) | converters with their control are not passive two-ports – compare both sequences (`hv_share`, [the other sequence](#the-other-sequence)) |
| Z_0 from I_C and I_L: earth capacitances parallel to the coils | I_C = 3·ω·C_E·U_LE and I_L = U_LE/(ω·L) of the coil controller; the equivalent circuit of the resonant-earthed network ([Obkircher](#references), [VDE Impuls](#references)) | the feeders are electrically short: an open feeder of length l has the capacitance C·tan(x)/x with x = m·ω₁·l·√(L′C′) – for 10 km of cable with 0.35 mH/km and 0.3 µF/km +0.9 % at 250 Hz and +6 % at 650 Hz; long feeders and overhead lines add series resonances of their own |
| Damping d as the series resistance d·X_C0 | a model assumption: the limiting case in which all of d arises in the series resistances along the feeders (distributed capacitance); the other limit is the parallel conductance – [Damping of the zero sequence](#damping-of-the-zero-sequence) | compare with `damping="parallel"`; measure Z_0 where it decides |
| X_T = u_k·U_rT²/S_rT | short-circuit impedance of a two-winding transformer, [IEC 60909-0](#references) | the principal tap; u_k changes by a few percent with the tap – or measured: [`transformer_impedance`][groundfault.transformer.transformer_impedance] |
| Z_HV from R and X of the short-circuit calculation with c = 1.1 | network feeder, [IEC 60909-0](#references), referred to the MV side with the square of the ratio | R and X belong to the switching state; an inductive HV network without a resonance up to the order |
| Z_m = R_m + j·m·X with R_m = R or m·R | the leakage inductance is constant up to some kHz; the resistance rises with the frequency ([CIGRE](#references)) – between the two rules | the rule is yours; its influence is small while the MV network carries most of the damping |
| The HV voltage, corrected by Z_HV·I_T, as an instrumental variable | instrumental-variable method of system identification ([Söderström and Stoica](#references)); harmonic impedances from natural variations ([Xu et al.](#references)) | the variations of the HV and of the MV sources are uncorrelated and the network does not change within a recording; `hv_share` shows who drives |
| Transformer: U_MV = a·U_HV − Z_T·I | series (short-circuit) equivalent circuit; magnetising current (a few tenths of a percent of the rated current) and winding capacitances neglected ([CIGRE](#references)) | one tap position per range; errors of the HV voltage transformers enter a, those of the MV voltage and current transformers enter Z_T |
| A missing line current from I_L1 + I_L2 + I_L3 = 0 | Kirchhoff's current law without a zero-sequence current through the transformer | undisturbed operation; not during an earth fault with the coils at the star point of the transformer |
| Phasors of 200-ms windows | the window length of IEC 61000-4-7; unlike there not synchronised – the frequency is estimated and the DFT evaluated at its multiples ([Signal processing](../methods/signal-processing.md)) | one network frequency per piece of 30 s; orders well below the Nyquist frequency |

## References

* **IEC 60909-0** – IEC 60909-0:2016, Short-circuit currents in three-phase a.c. systems – Part 0: Calculation of
  currents (network feeders; two-winding transformers).
* **VDE Impuls** – VDE ETG: *VDE Impuls „Erdschluss-Reststrom in Mittelspannungsnetzen: Eine (überschätzte)
  Gefahr?“*, Frankfurt am Main, October 2021 (sequence networks of the earth fault per harmonic order, series
  resonance of the fault loop, resistive approach).
* **Obkircher** – C. Obkircher: *Ausbaugrenzen gelöscht betriebener Netze*, dissertation, Graz University of
  Technology, 2008 (damping as parallel losses of coils and leakage; harmonic residual current scaled from the
  harmonic voltages).
* **CIGRE** – CIGRE WG 36-05: Harmonics, characteristic parameters, methods of study, estimates of existing values
  in the network, *Electra* 77, 1981; CIGRE JWG C4/B4.38: *Network modelling for harmonic studies*, Technical
  Brochure 766, 2019 (models of transformers, lines and loads at harmonic frequencies).
* **Xu et al.** – W. Xu, E. E. Ahmed, X. Zhang, X. Liu: Measurement of network harmonic impedances: practical
  implementation issues and their solutions, *IEEE Transactions on Power Delivery* 17 (2002), no. 1, pp. 210–216.
* **Söderström and Stoica** – T. Söderström, P. Stoica: *Instrumental Variable Methods for System Identification*,
  Springer, 1983.
* **Fortescue** – C. L. Fortescue: Method of symmetrical co-ordinates applied to the solution of polyphase networks,
  *Transactions of the AIEE* 37 (1918), pp. 1027–1140.

## The notebook

`forecast_without_fault.ipynb` (German `Prognose_ohne_Erdschluss.ipynb`) is written with the forecast notebook
(`tools/make_notebooks.py --forecast`) into the folder `notebooks/<language>/forecast/` (German `Prognose/`), with a
reference copy in `templates/`. With `DEMO = True` it creates a measuring day of the demo – six one-minute recordings
of the undisturbed transformer node, one with a reference clamp – and runs without measurement data. Its cells run the
steps of the service layer ([How a notebook runs](../user-guide/notebooks.md#how-a-notebook-runs)); the tab
*Without fault* of the [GUI](../user-guide/gui.md) runs the same steps with the same settings.

| Section | What you do |
|---|---|
| 1 · Configuration | network data (coil controller, R and X of the HV network, rating plate), harmonic voltages or a power-quality measurement, the recordings of the transformer node and the reference clamp, your limits |
| 2 · Network data | the recordings with the corrections of their campaign; the transformer from the rating plate or from the recordings (without a nameplate or with `Z_T_FROM_RECORDINGS = True`); Z_HV, Z_T and Z_up per order; the check of the upstream impedance from `UPSTREAM_RECORDINGS` |
| 3 · V3 | the angle error from the reference clamp; per recording (or section) Z_MV and its checks (`corr_I_hv`, `hv_share`, `reliable`), the pooled estimate |
| 4 · Forecast | V3 per order and fault impedance, I_H, I_RES with the fundamental, the earth potential rise with `TRANSFER_IMPEDANCE`; with `QUANTILE` per recording and its quantile |
| 5 · Export | the tables in the forecast folder of the work folder, prefix `<network>_without_fault_`; nothing is written while there is nothing to write |

| Name | Meaning |
|---|---|
| `NETWORK`, `DEMO` | name of the network (also the sub-folder of the forecast folder); create the demo recordings if they are missing |
| `U_N`, `U_LE`, `I_C`, `I_L`, `D` | nominal voltage, line-to-earth voltage, capacitive earth-fault current, coil current, damping I_w/I_C |
| `Z0_DAMPING` | how `D` acts at the orders: `"series"` (default, resistance d·X_C0) or `"parallel"` (conductance d/X_C0 – hardly any damping, the larger current), see [Damping of the zero sequence](#damping-of-the-zero-sequence) |
| `R_HV`, `X_HV` | R and X of the HV network at the fundamental from the short-circuit calculation (c = 1.1), referred to the MV side |
| `RESISTANCE` | your rule for the resistances at the orders: `"constant"` or `"proportional"` – not set, nothing is computed |
| `U_K`, `S_RT`, `U_RT`, `R_T` | rating plate of the transformer (short-circuit voltage, rated power, rated voltage of the MV winding – without it `U_N`) and its resistance at the fundamental (without it X_T alone) |
| `ORDERS`, `VOLTAGES`, `Z_F` | orders, harmonic voltages (e.g. 95 % quantiles), fault impedances |
| `PQ_FILES`, `PQ_TIMEZONE`, `PQ_QUANTILE`, `PQ_FACTORS`, `PQ_SAFETY_FACTOR` | export(s) of a power-quality measurement of the busbar instead of `VOLTAGES`: the quantile per order (line-to-earth, largest phase per 10-min interval) × your factor; a measurement shorter than every duration of `PQ_FACTORS` (gapless values) is not valid and gives no voltages ([Power-quality measurements](../user-guide/pq.md)) |
| `ZERO_SEQUENCE_A`, `TRANSFER_IMPEDANCE` | currents of orders of the zero sequence from your own source; T_n of a station per order – both without a default ([above](#orders-of-the-zero-sequence-the-fundamental-and-the-earth-potential-rise)) |
| `RECORDINGS`, `SIGN`, `CT_ANGLE`, `REFERENCE` | the undisturbed recordings (pattern or list of `.cfg` or `.mat` files or of [phasor files](#phasor-files-for-long-measurements)), polarity (None: from the transformer), angle error or reference clamp |
| `INTERVALS` | undisturbed ranges in s per recording, `{file name: [(t0, t1), …]}` – for a recording with an earth fault the ranges before and after it (None: the whole recordings) |
| `SECTIONS_S` | length in s of the sections a recording is cut into, each an entry of its own (None: whole recordings) |
| `V3_SEQUENCE` | `"natural"` (default) or `"other"` – the sequence of each order for V3 ([The other sequence](#the-other-sequence)) |
| `Z_T_FROM_RECORDINGS` | transformer impedance from the recordings: `True`, `False`, or `None` – only without `U_K`/`S_RT` |
| `UPSTREAM_RECORDINGS` | file names of recordings in which the MV side drives the variation – the [check of the upstream impedance](#check-of-the-upstream-impedance) |
| `QUANTILE` | quantile of V3 over the recordings or sections, 0 … 1 (None: the pooled estimate only) |
| `MIN_HV_SHARE`, `FUNDAMENTAL_A`, `LIMITS` | your limits: share of the HV side, fundamental residual current, limits of I_RES – not set, the notebook lists the values without assessing them |

## Example

A measuring day of the demo: six one-minute recordings of an undisturbed transformer node, in which the share of the
HV-driven variation falls towards noon; the current transformers have an angle error of 2° at 250 Hz and 2.8° at
350 Hz, the first recording carries a reference clamp. The true MV network of the demo is
8.08 Ω ∠−55.6° (250 Hz) and 5.92 Ω ∠−57.8° (350 Hz); its transformer and HV network are 0.05 Ω + j1.8 Ω and
0.03 Ω + j0.12 Ω at 50 Hz with a constant resistance – the network data below.

```python
import datetime
import numpy as np
from groundfault import demo, transformer
from groundfault import forecast as fc

z_mv = {m: 1 / complex(g, m * 2 * np.pi * 50.0 * 65e-6) for m, g in ((5, 0.07), (7, 0.09))}   # the truth
files = []
for k, (hour, hv, mv) in enumerate(((2, 0.10, 0.05), (6, 0.08, 0.07), (10, 0.04, 0.10), (12, 0.02, 0.13),
                                    (16, 0.05, 0.09), (22, 0.09, 0.06))):
    path = "TRU_%02dh_10_000kHz.cfg" % hour
    demo.make_undisturbed_transformer_recording(path, duration=60.0, Z_mv=z_mv, hv_fluctuation=hv, mv_fluctuation=mv,
                                                ct_angle_deg={5: 2.0, 7: 2.8}, reference_clamp=(k == 0), seed=30 + k,
                                                start=datetime.datetime(2026, 3, 10, hour, 0))
    files.append(path)

X_T = fc.transformer_reactance(0.18, 40e6, 20e3)                          # rating plate: 1.8 Ω
Z_T = fc.impedance_at_order(0.05, X_T, (5, 7), resistance="constant")     # R_T = 0.05 Ω; the rule is yours
Z_hv = fc.impedance_at_order(0.03, 0.12, (5, 7), resistance="constant")   # R and X of the short-circuit calculation
Z_up = {m: Z_T[m] + Z_hv[m] for m in (5, 7)}

ct = transformer.ct_angle_from_reference("TRU_02h_10_000kHz.cfg", "I1", "IRef", orders=(5, 7))
print(ct[["order", "angle_deg", "angle_low_deg", "angle_high_deg", "ratio"]].round(2).to_string(index=False))
```

```text
 order  angle_deg  angle_low_deg  angle_high_deg  ratio
     5        2.0           1.99            2.01    1.0
     7        2.8           2.79            2.82    1.0
```

```python
table, pooled = transformer.mv_network_series(files, (5, 7), Z_hv=Z_hv, Z_up=Z_up, ct_angle_deg=ct,
                                              min_hv_share=0.25)                    # 0.25: your limit
print(table[["recording", "order", "Z_Ohm", "Z_angle_deg", "corr_I_hv", "hv_share", "reliable"]]
      .round(2).to_string(index=False))
print(pooled[["order", "recordings", "Z_Ohm", "Z_angle_deg", "G_S", "B_S"]].round(3).to_string(index=False))
```

```text
        recording  order  Z_Ohm  Z_angle_deg  corr_I_hv  hv_share  reliable
TRU_02h_10_000kHz      5   8.28       -54.75       0.92      0.81      True
TRU_02h_10_000kHz      7   6.00       -60.00       0.95      0.63      True
TRU_06h_10_000kHz      5   8.43       -57.31       0.83      0.64      True
TRU_06h_10_000kHz      7   6.01       -60.53       0.86      0.36      True
TRU_10h_10_000kHz      5   8.23       -58.47       0.47      0.18     False
TRU_10h_10_000kHz      7   6.65       -72.16       0.56      0.10     False
TRU_12h_10_000kHz      5   8.00       -60.28       0.21      0.03     False
TRU_12h_10_000kHz      7   9.22       -43.43       0.20      0.02     False
TRU_16h_10_000kHz      5   8.57       -54.81       0.56      0.27      True
TRU_16h_10_000kHz      7   5.27       -59.70       0.60      0.08     False
TRU_22h_10_000kHz      5   7.97       -53.27       0.87      0.68      True
TRU_22h_10_000kHz      7   5.63       -59.19       0.90      0.43      True
 order  recordings  Z_Ohm  Z_angle_deg   G_S   B_S
     5           4  8.257      -54.952 0.070 0.099
     7           3  5.882      -59.879 0.085 0.147
```

At 10 and 12 h the MV side drives most of the variation: the correlation still passes at 10 h, the share does not.
The pooled estimate of the remaining recordings lies within 2.2 % and 2.1° of the truth. The forecast with
U_5 = 250 V, U_7 = 130 V, I_C = 700 A, I_L = 735 A and d = 0.03:

```python
Z_mv = {int(r.order): complex(r.R_Ohm, r.X_Ohm) for r in pooled.itertuples()}
t = fc.estimates_without_fault({5: 250.0, 7: 130.0}, I_C=700.0, U_LE=20e3 / 3 ** 0.5, Z_up=Z_up, Z_F=(0.0, 5.0),
                               I_L=735.0, d=0.03, Z_mv=Z_mv, v0_to_v2=False)
print(t.drop(columns=["f_Hz"]).round(2).to_string(index=False))
```

```text
order  Z_F_Ohm   U_V  V3_A
    5      0.0 250.0 24.28
    7      0.0 130.0 16.23
  I_H      0.0   NaN 29.21
    5      5.0 250.0 16.48
    7      5.0 130.0 11.01
  I_H      5.0   NaN 19.82
```

With the true Z_MV the loop gives 24.06 A and 16.47 A without fault impedance (I_H 29.16 A) – V3 lies within 1.5 %.
With `resistance="proportional"` for transformer and HV network (R_m = m·R) the same Z_MV gives 25.25 A and 16.48 A
instead: near the resonance the rule for the resistances counts. Per recording and the 95 % quantile over them:

```python
per, q = fc.network_estimate_series(table, {5: 250.0, 7: 130.0}, I_C=700.0, U_LE=20e3 / 3 ** 0.5, Z_up=Z_up,
                                    quantile=0.95, I_L=735.0, d=0.03)                 # 0.95: your quantile
print(per[["recording", "order", "Z_MV_Ohm", "V3_A"]].round(2).to_string(index=False))
print(q.round(2).to_string(index=False))
print(q.attrs["hints"])
```

```text
        recording order  Z_MV_Ohm  V3_A
TRU_02h_10_000kHz     5      8.28 24.40
TRU_02h_10_000kHz     7      6.00 15.91
TRU_02h_10_000kHz   I_H       NaN 29.13
TRU_06h_10_000kHz     5      8.43 22.59
TRU_06h_10_000kHz     7      6.01 15.79
TRU_06h_10_000kHz   I_H       NaN 27.56
TRU_16h_10_000kHz     5      8.57 24.14
TRU_16h_10_000kHz     7       NaN   NaN
TRU_16h_10_000kHz   I_H       NaN   NaN
TRU_22h_10_000kHz     5      7.97 25.67
TRU_22h_10_000kHz     7      5.63 17.04
TRU_22h_10_000kHz   I_H       NaN 30.81
order  entries  quantile_A  median_A  min_A  max_A
    5        4       25.48     24.27  22.59  25.67
    7        3       16.93     15.91  15.79  17.04
  I_H        3       30.64     29.13  27.56  30.81
['1 of 4 entries lack a reliable value of an order – their I_H and I_RES are left out of the quantile.']
```

The quantile follows the unfavourable state of the network: 25.48 A at 250 Hz against 24.28 A of the pooled estimate.
The recording of 16 h has no reliable value at 350 Hz, so its I_H is left out of the quantile of I_H.
