# Roadmap

Planned changes to groundfault that are not implemented yet, each with the finding behind it. The order within a
section is not binding; what has been released is listed in the changelog. Limits, surcharges and safety factors
stay the user's choice – groundfault does not build any in.

## Next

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
  user's.
- **One MV feeder as instrument.** The current of a feeder with a dominant harmonic source (e.g. an industrial
  customer) as instrument for the rest of the MV network, the feeder itself from network data – so far tested in a
  model only.
