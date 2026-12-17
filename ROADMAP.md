# Roadmap

Planned changes to groundfault that are not implemented yet, each with the finding behind it. The order within a
section is not binding; what has been released is listed in the changelog. Limits, surcharges and safety factors
stay the user's choice – groundfault does not build any in.

## Next

### 4.0.0 – the estimates from network data alone removed

- **V0 to V2 removed (decision of 2026-12-13).** The forecast concentrates on the transformer node (V3) and on
  measured earth faults (V4 to V7). Deprecated since 3.8.0 and to be removed – a breaking change, under Semantic
  Versioning 4.0.0: `classical_bound`, `resonance_bound`, `network_data_estimate`, `network_data_envelope`,
  `mv_network_from_data`, `earth_capacitance` and `resonance_order`; the columns `V0_A` to `V2_envelope_A` and
  `m_over_mr` of `estimates_without_fault` and its parameter `v0_to_v2` (from then on the table holds V3 alone); the
  tests of V0 to V2 and the warning box of the page "Without an earth fault". V3 keeps what it needs:
  `network_estimate`, `zero_sequence_impedance` and the upstream impedance (`transformer_reactance`,
  `hv_network_reactance`, `impedance_at_order`, `at_order`).

### Reading recordings

- **Lines of an older corrections file.** A line with the seven fields of the header before 3.8.0, appended to a file
  with the header of 3.8.0 (with `sensor`, `range`, `poles`), puts its remark into `sensor` and stops the reading
  with an unknown type of sensor. Planned: take the last field of a line with fewer fields than the header as its
  remark, with a hint naming the line.

### Saturated sensors

- **The field case on the validation page.** The synthetic double earth fault with a known solution validates the
  reconstruction for every type of sensor. Planned: the anonymised field case of a double earth fault with saturated
  Rogowski coils – the stages, the methods side by side and the earth potential rise per ampere – once its data may
  be shown.

### Documentation

- **Field comparisons.** The pages show the methods with synthetic data. Planned: anonymised field comparisons – V3
  against measured earth faults, staged test against staged test, a station test behind a line, the checks of the
  Thevenin assumptions (source unchanged, no new source, linear network) – and the data levels (transformer node, one
  earth fault, several earth faults) in the table of methods.
- **Values from practice as examples, not defaults.** A safety factor on the voltage, a lower limit of the HV share, a
  scale of s_Z by data level and a current for the order 3 – named with their origin, never built in.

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
- **Continuous evaluation of the transformer node.** V3 gives the forecast per recording and its quantile. Planned:
  phasor files evaluated continuously in blocks of 10 minutes, with the HV share as the indicator of the blocks that
  count – the distribution of the network state over days and seasons instead of a measuring day.
- **One MV feeder as instrument.** The current of a feeder with a dominant harmonic source (e.g. an industrial
  customer) as instrument for the rest of the MV network, the feeder itself from network data – so far tested in a
  model only.

## Not in groundfault

- **The location factor belongs to groundinsight (decision of 2026-12-13).** How much larger the current of a fault in
  the network gets than that of a fault at the busbar (the location factor κ, up to a series resonance behind overhead
  lines) depends on the network, not on the measurement in the substation; it is planned in groundinsight. groundfault
  keeps the line to a known fault location (`Line`, `line_from_fault`), which the evaluation of an earth fault away
  from the busbar needs, and the voltage before the fault at that location as the source of its forecast.
