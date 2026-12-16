# Roadmap

Planned changes to groundfault that are not implemented yet, each with the finding behind it. The order within a
section is not binding; what has been released is listed in the changelog. Limits, surcharges and safety factors
stay the user's choice – groundfault does not build any in.

## Next

### Graphical user interface

- **Every function of groundfault without a notebook (decision of 2026-12-16).** Today the notebooks are the only user
  interface; their cells hold the order of the steps and the choices between them. Planned: a desktop and browser
  front end, `groundfault-gui`, with the look and feel of `groundinsight-gui` – the same toolkit (NiceGUI 4.0), page
  layout, toolbar, colours, light and dark appearance and language switch – so that the packages of the ground family
  look and work alike. It covers what the four notebooks do: open a recording with the corrections and channel roles
  of its campaign, read the intervals off the RMS trend with the proposals of the scan, evaluate it (voltages, fault
  current, station, transformer node, earthing measurement), check it in the signal explorer and export it; evaluate a
  campaign (overview, equivalent sources and their checks, residual current at Z_E with the PQ measurement, stations,
  groundmeas, Word report); the forecast without an earth fault (V3) and with the network model (V4 to V7); evolving
  faults and the reconstruction of saturated sensors.
- **One orchestration for the notebooks and the GUI.** The steps that the notebook cells combine move into a service
  layer of the library (`groundfault.api`, free of any user interface, like `groundinsight.api`): the settings as data
  classes named like the variables of the notebooks, every step returning its tables, figures and messages. The GUI
  and the notebooks call the same steps, so a correction applies to both, and the notebooks get shorter.
- **A distribution of its own.** `groundfault-gui` lives in `gui/` of this repository and is released with the library
  under the same version; the library stays free of a web framework, as it keeps Plotly optional. The GUI runs locally
  (127.0.0.1) and reads the campaign folders where they are – measurement data is not uploaded.
- **Several tabs and jobs in one process.** The output language becomes a setting per context – a tab in German,
  another in English, a job in the background – and long steps run as jobs with progress and cancel, as in
  groundinsight.
- **Tested like `groundinsight-gui`.** NiceGUI's simulated user for every page and action, a browser test with
  screenshots for the figures and the light and dark appearance, and every number on screen compared with the library;
  a test plan lists the cases, so that they run automatically.

### Scope of the forecast

- **Two methods: the transformer node and measured earth faults.** The forecast concentrates on V3 (transformer node,
  undisturbed) and on V4 to V7 (staged tests and recorded earth faults); the estimates from network data alone – V0
  (classical estimate), V1 (resonance bound) and V2 (network data with a damping range) – are not needed (decision of
  2026-12-13). Planned: deprecate `classical_bound`, `resonance_bound`, `network_data_estimate` and
  `network_data_envelope`, with them `mv_network_from_data`, `earth_capacitance` and `resonance_order`, and the
  columns `V0_A` to `V2_envelope_A` of `estimates_without_fault`; remove them with the next version – a breaking
  change, under Semantic Versioning 4.0.0. V3 keeps what it needs: `network_estimate`, `zero_sequence_impedance` and
  the upstream impedance (`transformer_reactance`, `hv_network_reactance`, `at_order`). The page "Without an earth
  fault", the notebook `forecast_without_fault` (`Prognose_ohne_Erdschluss`) and the table of methods keep V3 only.
- **The location factor belongs to groundinsight.** How much larger the current of a fault in the network gets than
  that of a fault at the busbar (the location factor κ, up to a series resonance behind overhead lines) depends on the
  network, not on the measurement in the substation; it is planned in groundinsight. groundfault keeps the line to a
  known fault location (`Line`, `line_from_fault`), which the evaluation of an earth fault away from the busbar needs.

### Both methods

- **Margin from comparisons with measured earth faults.** The forecast offers an additive margin per order
  (`margin_A`) but no way to derive it from evidence. A one-sided tolerance limit does: from N ratios q =
  forecast/measurement (`cross_check`, `fault_check`, V3 against a later earth fault), s_Z(N) = exp(k_N·s − m) with m
  and s the mean and the standard deviation of ln q and k_N the factor of the one-sided tolerance limit of a normal
  distribution (non-central t; e.g. 95 % of the cases with 90 % confidence, k_∞ = 1.645). The margin falls with every
  further comparison, also when the scatter stays the same, and a forecast that lies high on average needs less.
  Planned: a function for s_Z from such ratios with coverage and confidence as parameters, a multiplicative factor in
  the forecast next to `margin_A`, and an export of the comparisons as a table without network names, so that the
  comparisons of several networks can be pooled. The factor stays the user's.
- **Earthing impedance per order and its frequency response.** The fault impedance is one value for all orders
  (`Z_F`), and the limit of the residual current is frequency-independent (`max_residual_current` = F·U_Tp/(r·R_E),
  `ires_limits`). At a station the transfer impedance T_n = U_E,n/I_F,n lies in the fault loop and changes with the
  order – at cable stations it falls with the frequency, at overhead-line stations it rises. Planned: Z_F as a complex
  value per order in `network_estimate`, `estimates_without_fault`, `ires_at_impedance` and `NetworkModel.forecast`;
  the earth potential rise per order U_E,n = |I_F,n|·|T_n| in the tables; and the weighting τ_n = |T_n|/T_1 in the
  assessment, I_G² + Σ(τ_n·I_H,n)² ≤ I_lim² with I_lim = F·U_Tp/T_1 (T_1 = r·R_E today). T_n and τ_n are inputs –
  measured (`earthing.frequency_response`) or calculated (groundinsight) – without defaults. For the upper limit of
  the current T_n = 0 stays the safe side: a probe measurement captures only part of T_n.

### Reading recordings

- **MV voltages with the suffix "MS".** Some recorder exports name the busbar voltages of both levels by a suffix,
  e.g. `UL1E HS` and `UL1E MS`. The HV suffix is recognised (`u_hv_l1e` …), the MV suffix is not: such channels
  become `u_gen`, and the forecast without an earth fault (V3) lacks the MV voltage unless the corrections file
  assigns the roles. Planned: `… MS` as `u_l1e` … `u_l3e`.
- **Empty start of a recording.** A recorder may write samples before its inputs deliver a signal (seen: the first
  0.28 s at almost zero). Taken as part of the undisturbed range, the jump to the signal level acts as a large
  variation and distorts V3 – in one recording the HV share of an order rose from 0.04 to 0.84. Planned: detect such
  a start (all channels near zero) and leave it out of the undisturbed ranges, with a hint. Until then, let
  `INTERVALS` begin after it.

### Evolving faults and saturated sensors

A staged earth fault in a station can turn into a double earth fault, and the Rogowski coils for the residual current
saturate. The next version reconstructs the current and evaluates every stage (`groundfault.saturation`,
`groundfault.stages`, `Settings(dc="fit")`, see the changelog). What such an evaluation still needs by hand:

- **Stages found automatically.** The limits of the stages are read off the voltages. Planned: a scan that proposes
  them from the steps of the line-to-earth voltages and of the earth potential rise, as `disturbances.scan` proposes the
  intervals of a steady fault, with the type of the fault per stage (single-phase, two-phase with earth, three-phase)
  from the sequence components.
- **Single-phase stage in `evaluate`.** The short stage needs `dc="fit"`, a window and a hop that fit into it, and the
  network frequency of the interval before the fault, because a few periods do not determine it well enough. Planned:
  an option of `Settings` that takes f1 from the pre-fault interval, and a proposal of window and hop from the length
  of the stage; a check that the DC component of a channel has decayed, instead of a steady-state interval in good
  faith.
- **Transit currents of the network through the station.** During a single-phase fault the earth potential rise at
  50 Hz can be clearly larger than the fault current and the earth potential rise per ampere of a double earth fault
  explain, with another angle, while the harmonics fit. The likely cause is the capacitive earth-fault current of the
  cables behind the station, which returns through their screens and the station earth. The reduction factor at 50 Hz is
  then wrong in both directions. Planned: a hint when the angle of U_E/I_F at 50 Hz is far from that of the earthing
  measurement or of the harmonics, and the screen currents of all cables of the station as a role, so that the share can
  be calculated.
- **Source of a fault behind a line.** A long line and the network behind it raise the harmonic voltage along the
  feeder; with the voltage before the fault at the busbar the harmonic currents at a remote station come out too low.
  The network model takes the voltage at the busbar.
  Planned: the voltage before the fault **at the fault location** as an input of `NetworkModel.forecast` and
  `line_from_fault` where it was measured, and a hint where a forecast behind a line uses the voltage at the busbar.
- **Reconstruction without a reference channel.** Where neither the earth potential rise nor the voltage of the faulted
  phase was recorded, the flanks alone carry the information. Planned: a model of the fault current itself (fundamental
  and a decaying DC component per stage) fitted to the free segments. Iron-core clamps, which saturate in their core and
  not at their output, need another model.
- **Protection of the measurement.** Hint for the procedure: where a double earth fault cannot be ruled out, record
  one sensor with a range of several kiloamperes next to the sensors for the residual current, record the references
  of a reconstruction (earth potential rise, line-to-earth voltages at the busbar, transformer currents) on a common
  time base, and note type and range of every current sensor.

**A general concept for saturated sensors (decision of 2026-12-16).** The reconstruction is to cover every sensor that
saturates, not only the Rogowski coils of the double earth fault. The steps stay the same for every channel – find the
saturation, describe the sensor, reconstruct from the best evidence available, mark what was reconstructed –, only the
model of the sensor changes. Planned for the next version:

- **Saturation found in every evaluation.** Today `evaluate` warns of flat tops in its steady-state block, and the
  reconstruction runs in a notebook of its own. Planned: a scan of every channel over the whole recording, before
  intervals are proposed, that lists the saturated ranges per channel and kind – plateaus at a limit; an offset that
  appears after a plateau and decays with the time constants of the sensor; a DC component that the redundant channels
  do not show (in the field case the only real DC component came from the Petersen coils and appears in the sum of the
  transformer currents as well); the signs of a saturating core (below). Steady-state intervals then avoid these
  ranges or say why they cannot, and the campaign report names the affected channels and what was done with them.
- **Type and range of every sensor.** The range is read from plateaus today. The minimum and maximum of a COMTRADE
  channel describe the scaling of the export, which some recorders fit to the extremes of each channel, not the range
  of the sensor. Planned: the type (Rogowski coil with integrator, iron-core clamp or current transformer, Hall clamp,
  divider, probe), the range and known poles per channel in the corrections file, used by the scan and the
  reconstruction and listed in the report.
- **Sensor models beyond the Rogowski coil.** `SensorModel` describes a limiter behind a high-pass. Planned: one
  interface for every kind of sensor – record, invert, valid samples –, so that `reconstruct` takes any of them: the
  input range of the recorder (clipping without memory); iron-core clamps and current transformers, whose core
  saturates once its flux – the integral of the secondary current times the resistance of the secondary loop – reaches
  the knee, earlier with a DC component or remanence, so that the samples up to the knee in every half period are
  valid and the rest is a gap; Hall clamps (limit and a drifting offset); voltage channels (a divider or probe at its
  range, and jumps such as those of the 1-m probe in the field case, probably a poor contact, as a second kind of
  artefact).
- **The best evidence first.** Planned order, with the assumptions of the method chosen in the result: a second sensor
  of the same current with a larger range or another principle (two sensors with the same range saturate together and
  add little); Kirchhoff's current law from other measured currents, e.g. the transformer currents at the substation
  (a lower limit where generation and motors feed in too); a reference over a linear path (`reconstruct` today: the
  earth potential rise, the voltage of the faulted phase at the busbar); the sensor model alone; a model of the
  current fitted to the free segments (item above); interpolation only across gaps much shorter than a period. Where
  several apply, they are computed side by side, as the field case did with two references, the balance at the
  substation and the line data.
- **Offset of the integrator in ordinary tests.** The discharge at the fault inception can saturate a Rogowski
  integrator without any double earth fault; in the field case it saturated both coils, and the offsets that followed
  looked like a DC component of the current. Today the single-phase stage is evaluated from the recorded signal with
  the DC component removed, and the reconstruction counts a sensor only up to its first saturation. Planned: detect
  such a saturation in every evaluation, and remove the offset with the sensor model and one constant per free
  segment, or let the steady-state interval begin once it has decayed – with a hint either way.
- **Harmonics of reconstructed samples.** The path to the reference is fitted as a first-order transfer function,
  mainly by the fundamental and the decaying DC component; in the gaps the harmonics are those of the reference
  carried through this path, not measured ones. Planned: every result per order states the share of reconstructed
  samples it rests on, and the harmonic evaluation of a steady earth fault uses free intervals only, unless the user
  chooses otherwise.
- **Validation per sensor type.** Planned: a synthetic case with a known solution for each model (today the Rogowski
  coil: a double earth fault of 1.8 kA, clipped at 0.6 kA); stated limits, e.g. no reconstruction where the free
  segments are shorter than a given part of a half period, with the reason in the result; and the anonymised field
  case on the validation page.

### Forecast without an earth fault (V3)

- **Polarity of the transformer currents from the transformer.** `mv_network_impedance` takes the polarity from the
  instrument. Where the MV sources drive the variation, no order has a strong instrument; the currents are then taken
  as measured – wrong for currents recorded in the generator reference arrow system, and every estimate turns
  inductive. Kirchhoff's voltage law across the transformer (`transformer_impedance`) decides the polarity of the same
  undisturbed recording reliably. Planned: use it when the instrument cannot decide (`sign=None`) and pass it on in
  the notebook without an earth fault. Until then, set `SIGN` by hand.
- **Sections of one recording.** `mv_network_series` pools the reliable recordings by their name; the same file
  passed several times with different intervals (sections of a long recording) is then pooled completely, reliable
  or not. Planned: pool by position, and sections of one recording as an option (e.g. one minute each, the reliable
  ones pooled) – for recordings in which the HV side drives only at times.
- **Upstream impedance from MV-driven variation.** Where the MV sources drive, the simple regressions of the
  variations give the upstream impedances: ΔU_MV/ΔI_T = −Z_up and ΔU_HV/ΔI_T = −Z_HV (referred to the MV side). This
  measures Z_up and the impedance of the HV network that the corrected instrument assumes from S″k – in one network
  X_HV per order 0.17 Ω instead of 0.36 Ω. Planned: report them as a check and offer them for `Z_hv` and `Z_up`.
- **HV share of the chosen sequence in the hints.** With `sequence="other"` the hint about a low HV share names the
  natural sequence only; the share of the chosen sequence is in the table. Planned: name both.
- **Upstream impedance from R and X of the short-circuit calculation.** The network calculation delivers the
  impedance of the HV network as R and X, computed with c = 1.1; the notebook asks for S″_k and an assumed R/X instead
  (`hv_network_reactance`, `at_order`). Planned: R and X at the fundamental as inputs of the notebook and a helper for
  the impedance at the order, with c = 1.1 as delivered (decision of 2026-12-13). The rule for R at the orders stays
  the user's and is stated with the result: R constant, or rising with the order like X (today's `at_order`); both
  are assumptions, and the choice matters most near the resonances.
- **Orders of the zero sequence.** Without an earth fault there is no forecast for the orders 3, 9, 15 … (their source
  arises in the fault), and I_H of the table covers only the orders of the positive and negative sequence. Planned:
  an optional current per zero-sequence order – from a staged test or an assumption, entered by the user, without a
  default – that enters I_H and I_RES together with the fundamental (`FUNDAMENTAL_A`).
- **Distribution instead of one value.** `mv_network_series` pools the reliable recordings into one impedance per
  order. The state of the network changes over the day and the year, and the forecast needs its unfavourable
  quantile, not its mean. Planned: the forecast per reliable recording and its quantile (e.g. the 95 % quantile of the
  voltage with the 5 % quantile of |Z_q|); later a continuous evaluation of phasor files in 10-min blocks with the HV
  share as indicator.

### Forecast from measured earth faults (V4 to V7)

- **Full line-to-earth voltage as the source.** The network model takes the pre-fault voltage of the faulted phase,
  `measured_source` the natural sequence only. Where the other sequence is not negligible the two differ – in one
  network by a fifth to a quarter at 250 Hz. Planned: the full line-to-earth voltage of the faulted phase as an
  option in `measured_source` and the campaign evaluation.
- **Magnitude form as an option.** U_q/√(|Z_q|² + R_F²) transfers a test to another fault resistance without the angle
  of Z_q; for R_q ≥ 0 it lies above the complex form (it drops the term 2·R_q·R_F), thus on the safe side, and in
  field comparisons it needed a smaller margin. Today it is only the fallback for R_q < 0 (`rq_non_negative`).
  Planned: a free choice in `measured_source` and the forecast.

### Documentation

- **Field comparisons.** The pages show the methods with synthetic data. Planned: anonymised field comparisons – V3
  against measured earth faults, staged test against staged test, a station test behind a line, the checks of the
  Thevenin assumptions (source unchanged, no new source, linear network) – and the data levels (transformer node, one
  earth fault, several earth faults) in the table of methods.
- **Values from practice as examples, not defaults.** A safety factor on the voltage, a lower limit of the HV share, a
  scale of s_Z by data level and a current for the order 3 – named with their origin, never built in.
- **Hints for the measurement and the limits.** Where much generation is installed, record the transformer node while
  it feeds in, or account for it (it shifts the resonances); for a fault behind a line, name the limits of the series
  formula (a large cable island behind a long overhead line raises the voltage before the fault; sources in the
  feeder).

## Later – depends on decisions on the method

- **Damping of the zero sequence at the harmonic orders.** The estimates without an earth fault use the damping
  d = I_w/I_C of the coil controller as a series resistance d·X_C0 at every order (`damping="series"`) – the limiting
  case in which all of d arises in the series resistances along the feeders. The other limit, all of d as leakage
  and coil losses (`damping="parallel"`), leaves about d·X_C0/m² (+4 to 5 % of current in the example of the
  documentation). Both are justified; the split is a model assumption. Possible refinements: a split d = d_s + d_p
  with d_s from the lengths and resistances of the feeders, or the resistance of the zero sequence per order from
  the staged tests of a network (Z_0 of the network model) instead of d.

- **Sequence per order.** The other sequence as a fallback for each order separately: the natural sequence where it
  passes the checks, else the other one with a flag ("other sequence, fallback"), else a warning. Today
  `sequence="other"` applies to all orders.
- **Plausibility checks for V3.** Optional upper limit of the HV share (e.g. 1) and a range of G (e.g. 0.02–0.15 S) –
  derived after the fact from two networks, not tested independently; parameters without defaults, the values are the
  user's. The lower limit (`min_hv_share`) is no firmer: in a field comparison a recording just above a threshold of
  0.25 still gave a forecast up to half too low.
- **One MV feeder as instrument.** The current of a feeder with a dominant harmonic source (e.g. an industrial
  customer) as instrument for the rest of the MV network, the feeder itself from network data – so far tested in a
  model only.
