# Changelog

All notable changes to groundfault are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and groundfault adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Planned changes are listed in the roadmap (`ROADMAP.md`).

## [Unreleased]

## [3.9.0] - 2026-12-17

A minor version for the GUI: the forms of `groundfault-gui` for users who do not program, and the errors found when
the GUI of 3.8.0 was tested by hand on macOS with the demo campaign. The settings of a workflow now refuse numbers
outside their range when they are made (see *Changed*); the results of an evaluation do not change.

### Changed

- **Forms of the GUI in words.** Every field has a label with its unit (*Additional impedance Z_F in Ω*) instead of
  the name of its variable, a help text in German and English on pointing at it, and its place in a group
  (*Measurement data*, *Analysis intervals*, *Network data* …). Nothing is written in Python notation any more: a
  range is two numbers, several values are separated by semicolons, values per order or channel and lists of entries
  are tables with rows to add and delete, options are words. Voltages are entered in kV, apparent power in MVA,
  shares in %. A few fields for experts (time offset between subsystems, intervals per measurement, settings per
  stage, sensors, lost channels) keep the notation of the notebook and say so in their help.
- The steps of a workflow are numbered and set in rows and columns, with *All* and *None*.
- *Run* checks the form first: required fields, numbers and their ranges, the order of a range, an order entered
  twice, the recording in the campaign. What is wrong is marked at its field with the reason in words; nothing runs.
- Choosing a recording takes its additional impedance and its analysis intervals from the register of measurements
  (in the demo campaign: from the demo) into the form.
- A step that breaks off gives its reason as a sentence with the labels of the form; the name of the Python error is
  shown only for an error that was not expected. Results that belong to earlier settings are marked.
- Tables of the GUI name the unit of a column in words, and a column is as wide as its cells need.
- A work folder with the demo campaign opens in the demo campaign; *Open* without a path says what is missing.
- `groundfault.api`: the settings of a workflow refuse numbers outside their range when they are made – a negative
  additional impedance, a quantile or a share outside 0 … 1, an analysis interval that ends before it starts.
  `groundfault.api.ranges(cls)` names the ranges.

### Fixed

- GUI on macOS: the export step broke off, because Matplotlib's window backend makes figures in the main thread
  only. The `JobRunner` switches to the backend without a window when its first job starts.
- GUI: the demo values of the measurement fit only one of the two demo recordings; the other one broke off with an
  interval outside the recording. The intervals now follow the chosen recording.
- GUI: a negative additional impedance was evaluated and exported.
- GUI: the sum rows of the forecast tables showed "Invalid Number" in the column of the order.
- GUI: *Run* without a recording started and broke off. In the demo work folder the form was empty after loading the
  page again, because a later campaign than the demo was chosen.

### Internal

- The GUI tests run on macOS as well as on Linux in the CI, with the Matplotlib backend of the platform.

## [3.8.0] - 2026-12-17

A minor version with a graphical user interface, a forecast that concentrates on two methods, and saturated sensors of
every kind. `groundfault-gui` does what the notebooks do, with the look and feel of groundinsight-gui; the GUI and the
notebooks run the same steps of the new service layer `groundfault.api`. The forecast concentrates on the transformer
node (V3) and on measured earth faults (V4 to V7): V3 takes R and X of the short-circuit calculation, gives its
forecast per recording with a quantile and checks the upstream impedance; V0 to V2 are deprecated and will be removed
in 4.0.0. A factor s_Z from the tolerance limit of comparisons with measured earth faults and the earthing impedance
per order (T_n, τ_n) enter the forecasts. Every evaluation scans every channel for saturation, and an earth fault that
turns into a double earth fault is evaluated stage by stage, with its current reconstructed from saturated sensors.
Results change for recordings with an empty start, for windows with saturated samples of the fault current in the
steady-state interval and for V3 recordings whose polarity the passivity of the estimate decided (see *Changed*).

### Added

- **Saturated current sensors** (`groundfault.saturation`): the current of a fault far beyond the range of a Rogowski
  coil with integrator, reconstructed from its unsaturated flanks. `fit_sensor` takes the high-pass of the sensor from
  its free response after the clearance, `SensorModel.invert` removes it, `find_limits` and `saturated` mark the clipped
  samples (also behind a high-pass at the input of the recorder, `coupling`), and `reconstruct` determines the lost
  offset of every free segment together with a first-order transfer function to a reference that does not saturate –
  the earth potential rise or the voltage of the faulted phase at the busbar – and fills the gaps with it. The
  `Reconstruction` marks measured and filled samples and lists the segments, the gaps and the residual; `spread` gives
  the jackknife standard error of anything computed from the current. On a synthetic double earth fault of 1.8 kA,
  recorded with sensors that clip at 0.6 kA, the RMS values come back within 0.1 %.
- **Evolving faults** (`groundfault.stages`): `evaluate_stages` gives phasors, peaks and RMS values per `Stage`, also for
  stages of about one period (least squares with a decaying DC component), and `StageResult.ratio` compares two signals
  over all stages – the linearity check of the earth potential rise against the fault current from some hundred amperes
  to the double earth fault.
- `Settings(dc="fit")` – DC removal in an interval of a few periods, e.g. the short stage before an earth fault turns
  into a double earth fault: a polynomial fitted together with the harmonic orders (`dsp.remove_drift`); above 0.5 s the
  high-pass as before. `dsp.ls_phasors`: phasors of a range shorter than a window.
- Figures `report.stage_waveforms`, `report.reconstructed_current` and `report.stage_ratio`.
- **Own sections in the Word report**: `document.campaign_report(…, sections=[…])` adds texts, lists, formulas, tables,
  figures and photos at the end of a chapter or as a chapter of their own, with references to figures and tables by
  name, rows of the key results and sentences of the summary.
- `demo.make_evolving_fault_recording` – a double earth fault with saturated sensors and known solution; documentation
  page "Evolving faults and saturated sensors".
- **Saturated sensors of every kind** (`groundfault.saturation`, decision of 2026-12-16): one interface – record,
  invert, valid samples – for every sensor. `SensorModel` describes a high-pass with the memory of an integrator
  (Rogowski coil) or, with `poles=()`, clipping without memory (input range of the recorder, divider, probe, Hall
  clamp); `CoreSensor` an iron-core clamp or current transformer, whose core saturates once its flux reaches the knee,
  so that the samples up to the knee in every half period stay valid (`fit_core`); `sensor_model` builds one from the
  type and the range (`SENSOR_KINDS`). `reconstruct` takes any of them; without a reference (`reference=None`) it fits
  a model of the current – harmonics and a DC component that decays from the start of each stage (`breaks`) – to the
  free segments, and `max_gap_ms` leaves longer gaps unfilled, with a hint. `scan` lists the saturated ranges and
  artefacts of every channel over the whole recording (`SCAN_COLUMNS`): plateaus at a limit, also on one side only
  where a DC component drives the sensor there; the offset after a plateau that decays with the time constants of the
  sensor; a DC component that the redundant channels do not show; the signs of a saturating core; jumps of a probe.
  A plateau counts only where the signal enters it with a kink against its curvature, so the crests of a healthy
  phase at √3 times its voltage and those of a current flattened by the third harmonic are no plateaus.
  `evidence` sets the same current from several methods side by side per stage, the best evidence first, with the
  basis of each (`measured`, `reference`, `model`) and the share of reconstructed samples.
- **Type, range and poles of every sensor** in the corrections file (optional columns `sensor`, `range`, `poles`,
  German `Sensor`, `Messbereich`, `Pole`) – the range as the largest instantaneous value; the minimum and maximum of a
  COMTRADE channel describe the scaling of the export, not the range of the sensor. The scan and the reconstruction use
  them, and the Word report lists them.
- **Saturation in every evaluation**: `evaluate` scans the whole recording (table `saturation`, also in the result
  file and in the Word report with what was done with each range). Windows of the steady-state interval with saturated
  samples of the fault current are left out of the reference (`Settings.exclude_saturation`, default True), with a
  hint; another hint says when the DC component of a channel has not decayed in the steady-state interval.
  `disturbances.scan` lets the proposed interval begin after a saturation of the fault current and the offset that
  follows it.
- **Short stages in `evaluate`**: `Settings(f1_source="pre_fault")` takes the network frequency of the interval before
  the fault – a few periods do not determine it well enough –, and `Settings.for_stage(duration_s)` gives window, hop,
  DC removal and f1 source for a stage of a given length.
- **Stages found automatically** (`stages.scan_stages`): the steps of the half-period RMS values of the line-to-earth
  voltages and of further signals such as the earth potential rise divide the recording into ranges – a range begins
  after the last steady state before its step, also where a decaying DC component delays the step –, each with the
  type of the fault from the fundamental of the three voltages (`single_phase`, `two_phase_earth`, `three_phase`,
  `two_phase`, `displacement`, `undisturbed`, `de_energized`) and the faulted phases. The stages of the fault go
  straight to `evaluate_stages`.
- **Hint on a current through the earthing system at the fundamental** (`station.frequency_selective`): where the
  angle of U/I_F at 50 Hz differs by more than `TRANSIT_ANGLE_DEG` (30°) from the value that the harmonics give for it
  (U/I_F linear in the order, extrapolated to the order 1), a hint names the likely causes – the capacitive earth-fault
  current of the cables behind the station, which returns through their shields, or a reduction factor that changes
  strongly with the frequency – and the shield currents that tell them apart; the groundmeas export passes it on.
  `demo.make_station_recording(…, transit=…)` adds such a current.
- **Voltage before the fault at the fault location** (`NetworkModel.forecast(…, voltage_at="fault")`): behind a line
  the source of the loop is the voltage at the fault location, and a long line with the network behind it changes the
  harmonic voltages along the feeder; with the busbar voltage – the default – and a line a hint says so.
  `line_from_fault(…, U_pre_location=…)` removes the difference of the voltages before the fault along the line from
  the measurement of the line (phasors on the reference of the busbar recording).
- **Margin from comparisons with measured earth faults** (`forecast.tolerance_factor`): the one-sided tolerance limit
  of the ratios q = forecast/measurement, s_Z = exp(k_N·s − m) with m and s the mean and the standard deviation of
  ln q and k_N the factor of the one-sided tolerance limit of a normal distribution (non-central t,
  `forecast.tolerance_k`) – coverage and confidence are parameters without a default. The factor falls with every
  further comparison and is smaller for a forecast that lies high on average. `NetworkModel.forecast`, `cross_check`,
  `verify` and `fault_check` take it as `factor` next to `margin_A` (I = s_Z·I_model + margin; the forecast table shows
  `factor`), and `forecast.anonymous_comparisons` writes the comparisons of a network without its names, so that
  those of several networks can be pooled.
- **Earthing impedance per order**: the transfer impedance T_n of a station (earth potential rise per ampere of the
  fault current of order n, from a measurement or a calculation) changes with the frequency. `formulas` gives the
  earth potential rise per order U_E,n = |I_n|·|T_n| (`earth_potential_rise`), the weights τ_n = |T_n|/|T_1|
  (`transfer_weights`) and the weighted residual current √(I_G² + Σ(τ_n·I_n)²) (`weighted_residual_current`), which
  against F·U_Tp/T_1 is the earth potential rise against F·U_Tp. `NetworkModel.forecast(…, T=…)` and
  `estimates_without_fault(…, T=…)` add |T_n| and U_E,n to their tables, with U_E of the harmonics, of the
  fundamental and in total; `Forecast.earth_potential_rise` and `Forecast.weighted_IRES` give them per time step. The
  fault impedance Z_F of the forecasts and the earthing impedance Z_E of the equivalent sources (`ires_at_impedance`,
  `ires_over_time`, `ires_over_line`, `monte_carlo`, `expansion_curve`, `jackknife_table`) may be given per order,
  `estimates_without_fault` also takes several variants of Z_F. There is no default for a missing order; left out of
  the fault loop, T_n keeps the current on the safe side.
- **Upstream impedance from a variation driven from the MV side** (`transformer.upstream_from_variation`): where the
  MV sources drive, ΔU = −Z_up·ΔI and ΔU_HV = −Z_HV·ΔI (referred to the MV side) – the simple regressions measure the
  upstream impedance and that of the HV network, the check of the values from S″_k and the nameplate; they may be
  given as `Z_up` and `Z_hv` to `mv_network_series`. Which recordings or sections are driven from the MV side
  (`hv_share`) is the user's choice.
- **V3 per recording and its quantile** (`forecast.network_estimate_series`): every reliable entry of
  `mv_network_series` gives its own MV network and V3; the quantile over the entries – chosen by the user – is taken
  per order and of I_H and I_RES themselves, so the forecast follows the unfavourable state of the network instead of
  the pooled estimate.
- **Orders of the zero sequence and the fundamental without an earth fault** (`estimates_without_fault(…,
  zero_sequence_A=…, fundamental_A=…)`): the orders 3, 9, 15 … have no estimate without an earth fault (their source
  arises in the fault); a current per such order given by the user – from a staged test or an assumption, no
  default – stands in its own row (`given`) and enters I_H, and with the fundamental the table ends with `I_1` and
  `I_RES` (with `T` also their earth potential rise).
- `forecast.impedance_at_order(R1, X1, m, resistance=…)` – the impedance at the orders from R and X at the
  fundamental as the short-circuit calculation delivers them (c = 1.1), with the rule for the resistance chosen by the
  user (`"constant"` or `"proportional"`, no default).
- **Full line-to-earth voltage as the source** (`fit_equivalent_source(…, voltage="phase")`,
  `measured_source(…, voltage="phase")`, `SOURCE_VOLTAGE` in the campaign notebook): the source of the equivalent is
  the full line-to-earth voltage of the faulted phase U_x = U_0 + p_pos·U_pos + p_neg·U_neg
  (`SourceMeasurement.phase_level`) – the Thevenin source of a single-phase fault, as in the network model – instead of
  the level of the sequence of the order alone. With the default `voltage="sequence"` a hint names the orders whose
  full voltage differs from it by more than the magnitude tolerance of the Thevenin check, and `level_table` shows both
  voltages (`U_phase_pre_V`, `U_phase_post_V`, `phase_vs_sequence_pct`).
- **Magnitude form as a free choice** (`measured_source(…, form="magnitude")`, `NetworkModel.forecast`,
  `source_terms`, `cross_check`, `verify` and `fault_check` with `form=…`, `SOURCE_FORM` in the campaign notebook):
  R_q = 0 with |Z_q| kept (`formulas.magnitude_form`) – a test transferred to another fault resistance without the
  angle of Z_q, U_q/√(|Z_q|² + R_F²); for R_q ≥ 0 at least the current of the complex form, with a line in series not
  necessarily. So far it was only the fallback for R_q < 0.
- **Sections of one recording** (`mv_network_series(…, sections_s=…)`): every undisturbed range is cut into
  sections of about that length, each evaluated on its own, and the reliable ones are pooled – for a long recording
  in which the HV side drives only at times. The table has the new columns `entry` and `section`.
- **Service layer** (`groundfault.api`, optional, not loaded by `import groundfault`): the orchestration of the
  notebooks once, for the notebooks and the GUI alike. A `Workspace` is the work folder with its campaigns, their
  recordings and result files (`Workspace.demo` creates the demo campaign); every step of a workflow returns a `Step`
  – texts, hints, tables with English column names, Plotly figures and the files written, in the order of the
  notebook –, which `api.show` displays in a notebook; `JobRunner` runs long steps off the caller's thread with
  progress, cooperative cancel and the output language of the caller. Five workflows: `Measurement`, `Campaign`,
  `WithoutFault` (V3), `NetworkModelWorkflow` (V4 to V7) and `EvolvingFault`. Their settings are data classes named
  like the variables of the notebooks (`WorkflowSettings.from_variables(globals())` takes them from a notebook, and
  `demo_values()` gives those of the demo campaign); named values and keys are checked when the settings are made, and
  a former value names the current one. Without a groundmeas database in the work folder the one configured for
  groundmeas is used, as in the notebooks. `groundfault.Settings` names the values of its text options (`Literal`),
  so that a front end can offer them as a choice.
- **groundfault-gui** (`gui/`, a distribution of its own with the same version): every function of the notebooks
  without a notebook, with the look and feel of groundinsight-gui (NiceGUI 4.0, toolbar, colours, light and dark
  appearance, German and English). It runs on this computer only and reads the campaign folders where they are. One
  tab per workflow with a form of its settings, the chosen steps as one job with progress and cancel, and the results
  per step; tested with NiceGUI's simulated user and in Chromium against a test plan (`gui/TESTPLAN.md`).
- **Documentation**: pages "The GUI" and `groundfault.api`; "Without an earth fault" for V3 alone, with a measuring
  day as example and the check of the upstream impedance; the earth potential rise per order, the factor s_Z and the
  source of a fault behind a line on their pages; saturated sensors in every evaluation, sensors of every kind, the
  best evidence first and the protection of the measurement against a double earth fault.

### Changed

- **The notebooks run the steps of the service layer.** Section 1 sets exactly the settings of the workflow, one
  variable per field in upper case; the first cell of section 2 makes the workflow from them, and every further cell
  runs one step (`api.show(M.step("open"))`) and keeps what it gives as variables for your own analyses (e.g.
  `rec, roles, CAMPAIGN_FOLDER = M.rec, M.roles, M.campaign_folder`). The cells keep their ids. The notebook without
  an earth fault keeps V3 only: the HV network as `R_HV` and `X_HV` from the short-circuit calculation with the rule
  `RESISTANCE` (instead of `S_K` and an assumed R/X), new `R_T`, `SECTIONS_S`, `UPSTREAM_RECORDINGS`,
  `ZERO_SEQUENCE_A`, `TRANSFER_IMPEDANCE` and `QUANTILE`; its result is `FORECAST` (formerly `COMPARISON`). The
  network-model notebook gets `FACTOR` with `TOLERANCE_COVERAGE` and `TOLERANCE_CONFIDENCE`, `VOLTAGE_AT`, `FORM` and
  `TRANSFER_IMPEDANCE`; its results are `FORECASTS` and `FORECAST_TABLE` (formerly `FORECAST`). The campaign notebook
  gets `SOURCE_VOLTAGE` and `SOURCE_FORM`.
- **Word report of a campaign with different recordings**: recorders with different sampling rates are named with their
  places (so far the highest rate stood for all), and tests evaluated with another DC removal, another window or a fixed
  fundamental frequency are named with these settings below the processing steps; the range of the fundamental frequency
  comes from the tests that estimate it. The RMS trend shows the analysis intervals with a margin instead of the whole
  recording if they cover less than half of it, and the waveforms of a test with `dc="fit"` are drawn without the
  decaying DC component (`report.instantaneous(…, remove_dc="fit")`, also in `report.all_figures`).

- **Empty start of a recording**: samples that a recorder writes before its inputs deliver a signal – all
  channels near zero, `Recording.empty_start` – are left out of the undisturbed ranges of the transformer node
  (`mv_network_impedance`, `mv_network_series`, `transformer_impedance`), of phasor files (`write_phasors` notes
  where the start ended; in a file of 3.7 the empty windows are found from their RMS values) and of the pre-fault
  interval of `evaluate`, with a hint. Taken as part of a range, the jump to the signal level spoilt V3; results of
  recordings with such a start change.
- **Polarity of the transformer currents from the transformer** (`mv_network_impedance`, `mv_network_series` without
  `sign`): Kirchhoff's voltage law across the transformer decides – the transformer is inductive, counted with the
  fundamental and the natural sequences whose reactance differs significantly from zero (`KVL_SIGNIFICANCE`
  standard errors), as `transformer_impedance` does. The passivity of the estimate decides only where these do not
  agree. Where the MV side drives the variation, the passivity turned the currents (and the estimate into +Z_up), or
  nothing decided and currents in the generator reference arrow system were taken as measured; the polarity now
  holds, the estimate of such a recording is −Z_up (not reliable, as before), and a hint names the conflict.
- The hint about a low share of the HV-driven variation gives the share of the other sequence next to that of the
  natural one (`sequence="other"` may then help).
- `mv_network_series` pools the reliable entries by their position, no longer by the name of the file: the same
  file passed several times with different ranges was pooled completely, reliable or not.
- **Voltages of the MV level with the suffix `MS`** (`UL1E MS`, `U2MS`, `UL12 MS`) get the MV roles `u_l1e` … and
  `u_l12` …, like those with `HS` the HV roles; so far they were left without a role (`u_gen`).

- **Output language per thread and task**: a `with i18n.language(…)` block now holds for its own thread or asyncio
  task only, so that two users of one process (two tabs of the GUI, a job in the background) work in different
  languages; `set_language` sets the default of everything else as before.

- **Windows with saturated samples of the fault current** are no longer the reference of the steady-state interval
  (`Settings.exclude_saturation=False` keeps them, as before); results of such recordings change.

### Deprecated

- **The estimates from network data alone (V0 to V2)** – the forecast concentrates on the transformer node (V3) and
  on measured earth faults (V4 to V7), decision of 2026-12-13: `classical_bound` (V0), `resonance_bound` (V1),
  `network_data_estimate` and `network_data_envelope` (V2), with them `mv_network_from_data`, `earth_capacitance` and
  `resonance_order`, and the columns `V0_A` to `V2_envelope_A` and `m_over_mr` of `estimates_without_fault`. They
  compute as before and warn (`FutureWarning`); they will be removed in 4.0.0. `estimates_without_fault(…,
  v0_to_v2=False)` gives the table of 4.0.0, V3 alone. V3 keeps `network_estimate`, `zero_sequence_impedance` and
  the upstream impedance (`transformer_reactance`, `hv_network_reactance`, `at_order`).

### Fixed

- The Word report no longer gives "share of the shield current in the fault current – %" if no shield current was
  measured.
- A step of the fault current in the last window of the steady-state interval is always given the state after the
  step (an active residual current increase, a network change). So far, depending on the noise, the window was
  sometimes labelled as the reference while it was left out of it.
- Deprecated pandas calls (`dayofweek`, enlarging a frame with `.at`) replaced; pandas 3 warned about them.
- The network frequency of a short clean section (a few periods) no longer counts as implausible for a weak 50-Hz
  peak: the reference band of the prominence (`dsp.f1_spectral`) is now wider than the main lobe of the window.
- The interactive RMS values (`interactive.rms_values`, `interactive.overview`) name the analysis intervals in the top
  panel only; the lower panels showed Plotly's placeholder "new text".

## [3.7.0] - 2026-11-20

A minor version for recordings of other recorders: MAT files are read directly, and the forecast without an earth
fault (V3) runs with them – also with a missing transformer current, without the nameplate of the transformer and
where the MV sources drive the natural sequence. The numbers of earlier evaluations do not change, except for V3 of
long undisturbed ranges (now read in pieces of 30 s: a few tenths of a percent) and for recordings whose channels are
stored in kV, kA, mV or mA: they are now converted to V and A (see *Changed* – check corrections files that
contain a factor for the unit).

### Added

- **MAT files as recordings** (`groundfault.matfile`): MATLAB files of recorder exports – Level 5 (MATLAB v5 … v7,
  also compressed) and v7.3 (HDF5, with the new extra `mat`: h5py) – open like a COMTRADE recording
  (`open_recording("….mat")` returns a `MatRecording`): evaluation, transformer node, signal explorer, register and
  corrections work with them. One numeric vector per channel or a matrix with the channels in its columns; the
  metadata of the export give names, units, sampling rates and the start time (a channel table with variable names,
  `…start_time_in_ns_since_1970`), a time vector the sampling rate and a check of the time base (gaps, several
  segments); channels with a lower sampling rate (RMS values) are listed in `skipped`. Opening reads only the headers
  (a 3-GB file in well under a second); the samples are decompressed once, as a stream with little RAM, into a cache
  outside the work folder (`cache_dir`, environment variable `GROUNDFAULT_CACHE`, `clear_cache`; one file per channel,
  `float32` by default, `dtype="float64"` exact) and memory-mapped like a `.dat` file; other choices of channels
  reuse it. Also `variables` and `read_variable` for any variable of a MAT file. The register lists `.mat` files, the
  corrections file matches them (`*.mat`).
- `corrections.open_corrected` – a recording with the factors and roles of the corrections file of its campaign, as
  the measurement notebook opens it.
- **Phasor files** (`groundfault.phasors`): `write_phasors` keeps the window phasors of a recording instead of its
  samples – per 200-ms window and channel the complex RMS phasors of the chosen orders (default 1, 3, 5, 7, 11, 13),
  the true RMS value and the frequency used, in a file `*.phasors.npz`. An hour of nine channels takes about 8 MB
  instead of 1.3 GB at 10 kHz. `open_recording` opens the file as a `PhasorRecording`; `mv_network_impedance`,
  `mv_network_series`, `transformer_impedance` and `ct_angle_from_reference` take it like a recording and give the
  result of the samples (the same windows, read in the same pieces; `dtype="complex128"` exactly, the default
  `"complex64"` to seven digits). The file holds the values as recorded: the corrections file of the campaign applies
  when it is opened (`open_corrected`, `PhasorRecording.set_correction`) with the rules of the recording it was
  computed from, so a correction entered later needs no new file. An evaluation that needs samples (`evaluate`, the
  explorer) names the reason (`PhasorError`).
- `transformer.transformer_impedance` – the impedance of the transformer per order from undisturbed operation:
  Kirchhoff's voltage law across the transformer with the HV and MV voltages and the transformer currents of one
  recording, least squares over the windows, two estimates (phasors, variations) and the ratio with the vector group.
  It gives the upstream impedance of V3 without the nameplate (Z_up = Z_T + Z_HV) and checks the nameplate.
- **Two transformer currents suffice**: a missing third line current is computed from I_L1 + I_L2 + I_L3 = 0
  (`RoleAssignment.line_currents_completed`, `transformer.line_current_phasors`) – valid without zero-sequence current
  through the transformer, e.g. in undisturbed operation at the harmonic orders; a hint says so, also for the
  fault-related values of the transformer node, where it holds only if no zero-sequence current flows through the
  transformer.
- `mv_network_series(…, sequence="other")` – V3 in the sequence that is not the natural one of each order, for
  networks whose MV sources drive the variation of the natural sequence (a symmetrical MV network has the same
  impedance in both).
- Notebook without an earth fault: recordings as `.cfg` or `.mat`, opened with the corrections of their campaign;
  `INTERVALS` (undisturbed ranges per recording, e.g. before and after a staged fault), `V3_SEQUENCE`,
  `Z_T_FROM_RECORDINGS` (the transformer from the recordings when `U_K`/`S_RT` are missing or for comparison) and the
  table `forecast_transformer`.
- `U_RT` in the notebook without an earth fault: X_T = u_k·U_rT²/S_rT with the rated voltage of the transformer's MV
  winding from the rating plate (e.g. 21 kV). Without it the nominal voltage of the network is used as before – for a
  110/21-kV transformer in a 20-kV network X_T is then 9 % smaller. In a measured network the transformer impedance
  from undisturbed operation agreed with the rating plate to 0.3 % with the rated voltage of the winding.
- **Tap positions in `transformer_impedance`**: the estimate from the phasors fits one ratio per range (recording or
  interval) and one common Z_T, so recordings of a measuring day with different tap positions give the mean impedance
  of these positions instead of a wrong one (a common ratio turned its change, which follows the load, into more
  than 5 % at the fundamental). New columns `ratio_spread_pct` and `ranges`, `attrs["ratios"]` (ratio of the
  fundamental per range), a hint on different tap positions (`KVL_TAP_SPREAD_PCT` = 0.5 %); the hint on two
  differing estimates names a tap change within a range as a cause.
- `transformer_impedance(…, ct_angle_deg=…)` – the angle error of the current transformers, as in
  `mv_network_impedance`: it turns Z_T, R_T by about X_T·sin δ; X_T needs no correction.
- **Damping of the zero sequence in two forms**: `formulas.zero_sequence_impedance(…, damping="series" | "parallel")`
  and the same option in `network_estimate`, `network_data_estimate` and `estimates_without_fault` (notebook
  `Z0_DAMPING`). `"series"` is the form used so far (resistance d·X_C0: all of d in the series resistances along the
  feeders); `"parallel"` is the form of the literature (conductance d/X_C0: the leakage and the losses of the coils),
  exact at the fundamental and with hardly any damping at the harmonic orders – it gives the larger current (+4 to
  5 % in the example of the documentation). Both are limiting cases of one model assumption, explained in the
  documentation. The default and the numbers are unchanged.
- Hints of `mv_network_impedance` and `transformer_impedance` on a phasor file whose windows were computed with
  other settings than those given (they are not applied to it), and on converted units.
- `demo.make_undisturbed_transformer_recording(…, load_fluctuation=…, ratio=…)` – a fundamental load whose active
  and reactive power vary (the transformer impedance at the fundamental) and another ratio (tap position); the
  truth holds `Z_T` and `ratio`. Without them the recordings are those of 3.6, sample for sample.
- Documentation: *Assumptions and their basis* with references for the estimates without an earth fault
  (Forecast → Without an earth fault), *Units of the channels* (User guide → Campaigns), the messages of the
  transformer node in undisturbed operation and of phasor files in the troubleshooting.
- A roadmap of planned changes (`ROADMAP.md`, in the documentation under About).

### Changed

- **Units with an SI prefix are converted to the base unit when a recording is opened** – COMTRADE and MAT files:
  kV, kA, mV, mA, µV, µA (also `KV`, `kv`, `ma`, `uV` …) become V and A (`comtrade.unit_scale`), so impedances,
  powers and every other quotient come out in base units whatever the recorder writes. Up to 3.6 such a channel was
  read as if it were in V or A – a voltage in kV with a current in A gave an impedance a thousand times too small,
  without a hint. `Recording.units` now returns the base units; `AnalogChannel.unit_file` and `unit_factor`,
  `Recording.unit_conversions`, the columns `unit_file` and `unit_factor` of `channel_table()` and `info()` list what
  was converted; the evaluation names it in its hints and stores it in the result file (`meta.unit_conversions`).
  `MV` and `MA` are ambiguous (mega, or milli in capitals) and are not converted – a warning says so.
  `open_recording(…, scale_units=False)` keeps the values of the file. **If a corrections file contains a factor
  that was meant for the unit (1000 for kV), remove it** – it is applied in addition; the corrections file gets a
  hint when a factor equals the factor of the unit. Recordings in V and A – every recording of the demo and of the
  recorders used so far – are unchanged.
- `mv_network_impedance` reads long undisturbed ranges in pieces of whole windows (`IV_CHUNK_S` = 30 s) – a range of
  minutes at 100 kHz no longer needs GBs of RAM; the deviations still refer to the mean of the whole range.
- `mv_network_impedance` and `mv_network_series` accept one role assignment per recording (`roles=[…]`) and paths of
  `.mat` files and of phasor files.
- The hints of `mv_network_impedance` about weak or inductive estimates name the order and the sequence ("5 neg")
  – with `sequence="other"` the hints about the natural sequence are no longer mistaken for the chosen one.

## [3.6.0] - 2026-10-26

A minor version for the reader of the Word report: its typography, the reference of the power-quality measurement,
clearer texts where a reader stumbled, and new optional settings of `ReportInfo`. The numbers of the evaluation do
not change, except for a PQ export with both line-to-earth and line-to-line harmonic voltages (now the line-to-line
ones, see below) and the network expansion of the report (U_LE of the nominal voltage instead of the measured one).

### Changed

- **Non-breaking spaces in the report** (`document.nbsp`): in the text and in the tables a line no longer breaks
  between a number and its unit (2,5 Ω, 95 %, 30,0 Tage), a label and its number or name (Messung 1, Tabelle 10,
  UW 2,5 Ω, Fall 4, Abschnitt 3.1), an ordinal and its noun (5. Ordnung) or around the operators of a calculation
  (ΔI_v = 1,8 × ΔI (1,6 … 2,0), I = 200 V/(1·2,5 Ω)); the label of a caption and its number stay together as well.
- **Line-to-line reference of the power-quality measurement.** In a three-wire medium-voltage network the
  line-to-line voltages are the usual reference of the voltage quality (EN 50160): `PQData.reference` is now `"LL"`
  when the export contains line-to-line harmonic voltages – also when it has line-to-earth ones as well (before:
  `"LE"` whenever line-to-earth values were contained) – and `"LE"` only for an export with line-to-earth values
  alone; `pq.assess(…, reference="LE")` keeps the line-to-earth values of such an export. A hint names the reference
  (`pq.ll_chosen`, `pq.le_chosen`, `pq.le_only`: line-to-earth values contain the zero sequence and lie above – on
  the safe side). The Word report follows the reference of the data – the method, the caption of the table of the
  quantiles, the note on the pre-fault voltages of the tests, step 2 with k_m = k_s·U_95,m/(√3·U_m) and the source
  voltage of the equivalent sources k_s·U_95,m/√3 (before, it said line-to-earth for line-to-line data as well) –
  and adds a note for an export with line-to-earth values only.
- Word report, **factor on the quantile**: "Because of the measuring window (… days of gapless values) the
  uncertainty factor k_s is applied to the 95 % quantile of the measurement to estimate the 95 % quantile of a whole
  year (rule …)" – the span follows the longest duration of your rule.
- Word report, **tests in the distribution of the PQ measurement**: without the time window of the week (±1 h) and
  its percentile – it is right only when the clocks of the recorder and of the PQ instrument agree, and the times of
  the tests are at the beginning of the report; the percentile is explained as the share of the 10-min values below
  the value of the test. `PQAssessment.comparability` keeps both.
- Word report, **voltage per ampere** of the fault current (r·Z_E of a station) in V/A, or in V/kA when every value is
  below 0.1 V/A (a station far from the fault), instead of V per 100 A – the table of the station, the figure
  `report.station_voltages` and the table `epr_<measurement>` of the campaign tables (`report.per_current_unit`,
  `PER_KA_BELOW`); the hover of the interactive station figure gives V/kA. The result tables keep `V_per_100A_…`.
- Word report, **touch voltage**: the prospective (open-circuit) touch voltage U_vT throughout (condition, formula,
  table, figure axis, summary); the measured cases are named after their probe and its distance ("4 gemessen an der
  Sonde in 20 m (…)", "Sonde 1 m") instead of the normative terms earth potential rise and touch voltage, which a
  measuring point does not always fit; a touch-voltage probe farther than 1 m gives U_vT "estimated from the nearest
  possible measuring point" in the table and in the caption of the figure. The sentence and the check on a nearer
  probe with the larger voltage give both distances. `touch_voltage_cases` stores the probes and their distances in
  `attrs` (`probe_distance_m`, `probe_ut`, `probe_ut_distance_m`).
- Word report, **coil controller**: a deviation of the measured values from the display names its possible causes –
  the displacement voltage of the tests against the rated voltage of the coils to which their scales refer (new key
  `coil_controller["rated_voltage_kV"]`: the expected deviation in %), the reading accuracy of the scales at the coils
  (marks at full 10 A or 20 A) and the measurement uncertainty of the transducers and clamps.
- Word report, **equivalent sources**: for the orders of the zero sequence the voltage before the fault "is not
  relevant – the quantities of the zero sequence are assumed to arise only in the earth fault"; the legend of the
  figure of the currents over the additional impedance names the model (lines) and the measured values of the tests
  (circles); the effect of the scaling at Z_E is explained in words (only the harmonic content changes, the
  fundamental depends on capacitance, detuning and damping). The **leave-one-out** is assessed with the orders of the
  positive and negative sequence, whose sources are the harmonic voltages of the network; the orders of the zero
  sequence follow for information – their source presumably arises in the fault and depends on the operating point of
  the coils (text, check in appendix B, table of uncertainties).
- Word report, forecast: a series resonance of the capacitive source impedances with an inductive fault impedance is
  "a rather theoretical case of little practical importance" – with a fault in the network the resistances of the
  cables and lines in the positive and zero sequence damp the current.
- Word report, **network expansion**: the section explains why the split of Z_q into Z_0 and Z_1 is needed and how it
  is taken before using it – split 1 (network data) and split 2 (busbar voltages), so named in the tables –; U_LE of
  the network data is U_n/√3 of the nominal voltage (new key `expansion["U_n_kV"]`, default the standard voltage
  nearest to √3·U_0 of the tests, `formulas.standard_voltage_kV`) instead of the measured zero-sequence voltage; an
  order with a negative resistance of Z_0 or Z_1 is named as one uncertainty of the conversion, with the reason.
- Word report, **limits**: the sentence of the applying limit gives the residual current that keeps the permissible
  touch voltage at its Z_E, F·U_Tp/(r·Z_E); the summary names the margin as that of the measurement uncertainties
  (+m_I %), the test of the largest scaled value, and compares the permissible earthing impedance with Z_E of the
  assessment and its basis (`Z_E_basis`).
- Hints and docstrings on the zero sequence say what is assumed ("presumably arises in the fault") instead of stating
  it as a fact.

### Added

- `ReportInfo.specified_by`: who specifies the limits and parameters, e.g. the network operator – "specifications of
  …" in the texts; without it the neutral "specifications" (before: always "of the network operator").
- `limit_cases` keys `origin` (where a limit comes from, e.g. the standard behind it) and `remark` (a remark of the
  author) – after the result of the limit that applies; the section of the limits names the origin of the others.
- `pq.assess(…, reference=…)`, `PQData.has_harmonics`, `formulas.standard_voltage_kV` and `STANDARD_VOLTAGES_KV`,
  `report.per_current_unit` and `PER_KA_BELOW`, `document.nbsp`; `ires_at_impedance` returns `u95_reference`.

## [3.5.0] - 2026-10-24

A minor version with a new default of the DC removal, a suggestion of the steady-state interval that waits for the
settled fault state, a reader for the PQL files of a LEM Memobox and six fixes. Results change where a window
contains even harmonics or a drifting offset: the true RMS value is now exact (the harmonics of the orders m ≥ 1 are
the same). `Settings(dc="median")` gives the default up to 3.4 again, `dc="highpass_median"` the high-pass of 3.4
(`dc="highpass"` there, the setting of the notebooks).

### Changed

- **DC removal: zero-phase high-pass and the mean per window by default** (`Settings.dc = "highpass"`, before
  `"median"`). Every analysis interval passes the Butterworth high-pass of 3.4 (order 4, `dc_cutoff_hz` = 5 Hz,
  forwards and backwards, mirror extension at both ends) before it is cut into windows; the mean of every window is
  then removed. The median of a waveform with even harmonics differs from its mean, and the true RMS value came out too
  high – by 3.6 % for 30 A with 12 A of the 2nd and 8 A of the 4th harmonic (34.48 A instead of 33.29 A); after the
  high-pass the mean of a window is its DC component, and the RMS value is exact (33.29 A). A decaying offset of a
  clamp or of the coil current after the fault inception disappears as well. `"highpass_median"` is the former
  `"highpass"` (high-pass, then the median), `"median"`, `"mean"` and `"none"` remove the DC component per window as
  before. The result file stores the DC removal of the windows (`measurement.dc_window`); a result file of 3.4 with
  `"highpass"` counts as `"highpass_median"` in the Word report.
- Check *Low-frequency component of I_RES (< f1/2)*: with the high-pass it sees the filtered window, and its text
  names the drift that is faster than the high-pass (a clamp that saturates or recovers).
- Signal explorer: the DC component of a window is its mean, as in the evaluation.
- Word report, classification of the scaling factors: an order whose level in the tests lay at or below the 5th
  percentile of the power-quality measurement and whose factor k_m is 2 or more is named – its factor raises it to
  a level the network did not have on the day of the tests, and the text asks to check that the PQ measurement and
  the tests have the same network and switching state. Section *Network expansion*: an order whose busbar split
  was rejected and whose split from network data has a negative real part as well gets one sentence instead of two,
  and a range of the two splits whose ends round to the same number is given as that number (63.3 A, not
  63.3–63.3 A). Step 2 of the processing of the residual current gives the THD factor k_THD = k_s·THD_95/THD_test
  with its values whenever an order is scaled with it; with the THD of the PQ measurement only (no quantile per
  order) it says that every order of the positive or negative sequence takes the THD factor.
- **Suggestion of the steady-state interval** (`disturbances.scan`): the scan starts once the **fault state has
  settled**, not only the RMS value of the fault current – Iw and Iv (|I_H1| without U0) and the change of the RMS
  value caused by the even harmonics, E²/(2·I_RES) with E the RMS sum of the orders 2, 4, 6, 8, 10
  (`SETTLE_ORDERS`). Settled is the first window from which the medians of two consecutive blocks of three windows
  differ by less than half the step threshold for every one of them (`SETTLE_SHARE`), at the latest 4 s after the
  inception (`SETTLE_MAX_S`); the odd harmonics follow the harmonic voltage of the network and take no part. After a
  metallic fault Iw and Iv may need seconds (a saturating clamp or transformer, the DC component of the coil current):
  before, the remaining drift looked like a step at the edge of the scan, was classified as a network change, and the
  suggestion was a short range in the transient with the start of the scan as the reference. The suggestion is now
  the first undisturbed range of at least `MIN_SUGGESTION_S` = 1 s, else the longest; `Disturbances.text()` names a
  shifted start and the quantity that settled last (`meta["settling"]`).

### Added

- `pq.read_pql`: interval values of a *LEM Memobox* (file `*.PQL` of the software CODAM): per phase or loop the
  fundamental and the harmonic voltages of the orders 2 … 50 (mean of the interval, primary values), line-to-line or
  line-to-earth from the configuration of the job, the THD computed from the orders 2 … 40; the scale is checked
  against the nominal voltage of the job (a factor 10ⁿ is corrected with a hint), rows with a wrong number of values
  are skipped with a hint, and a hint gives the resolution of the harmonic voltages when it is coarse (CODAM stores
  them in steps of about 0.05 % of the fundamental, ≈ 10 V at 20 kV: the orders from about the 11th on are hardly
  resolved). `pq.read` recognises such files.
- `disturbances.settled_index` – the settling test – and the constants `SETTLE_SHARE`, `SETTLE_MAX_S`,
  `SETTLE_ORDERS`, `MIN_SUGGESTION_S`; `dsp.window_dc` and `dsp.HIGHPASS_FILTERS` (the DC removal per window that
  belongs to a value of `Settings.dc`); `evaluation.condition_blocks` (the intervals as the windows see them – used by
  `evaluate`, `scan` and the transformer scan alike).
- `formulas.typical_factor` and `formulas.TYPICAL_FACTORS`: the typical error of a measuring chain that explains a
  ratio measured/expected – 3, 2, 10, 100, 1000 or the inverse (a clamp around one of the three conductors of a
  star-point former or one of two parallel conductors, the measuring range, the CT ratio), within 15 %. The
  consistency check of the campaign (`campaign.consistency`) names it for a coil current that differs from the other
  tests, with the correction for the corrections file (before: only a power of ten, “factor ≈ 10”).
- An export with the THD only (no harmonic voltages per order) is refused with a message that asks for an export with
  the harmonics; quoted column names of CSV exports are read.
- Documentation: *Evaluation chain* – block diagrams of the evaluation of a recording, the DC removal and the window
  analysis, the analysis intervals with the settling and the disturbed states, the max window and the assessment
  quantities, and the campaign evaluation.

### Fixed

- **Network expansion with the split from the busbar voltages** (`equivalent_source.network_expansion`,
  `split="busbar"`): an order at which this split gives an impedance with a negative real part (Re Z_0 < 0 or
  Re Z_1 < 0 – no passive network, typically an order the tests hardly excite) took it nevertheless, and the parallel
  resonance computed with it gave an implausibly large current of that order in the expanded network. Such an order
  now takes the split from the network data, with a hint (column `busbar_rejected` of the table); the Word report
  names the orders.
- **Scaling with a quantile of 0 V** (`formulas.order_scaling`, used by the evaluation and the equivalent-source
  method): an order of the positive or negative sequence whose 95 % quantile is 0 V – below the resolution of the PQ
  instrument – got the factor 0, and its measured current was removed from the scaled harmonic content. Such an
  order is now scaled with the THD factor (without one: as measured), like an order without a quantile.
- Word report: tests on both sides of a change between summer and standard time – the column heading says *local
  time*, and every time carries its own label (CEST/CET, German MESZ/MEZ); before, all times were labelled with the
  zone of the first test.
- Word report, notes on the forecast of the equivalent sources: without a scaling to a power-quality measurement the
  note on the network state says that the value holds for the harmonic voltage on the day of the tests; before, it
  read “scaled to the quantiles of the power-quality measurement” for a campaign without one.
- Word report without a file of the PQ measurement but with quantiles given in the evaluation (`U95`,
  `THD95_PERCENT` or the settings of the single evaluations): section 2.4.1 names these quantiles and the factor;
  before, it said that no PQ measurement was available although the tests were scaled to one.
- Word report, scaled value of the equivalent sources at Z_E (3.2): the sentence says how the orders are scaled –
  with their own quantile, with the THD factor k_THD and its value, or both – and that only the zero sequence, the
  even orders and the content between the orders stay as measured; before, it always read “U_q,m set to
  k_s·U_95,m; … the rest as measured”, also with the THD of a PQ measurement only and although the remainder
  outside the orders of the model is scaled by the same rules.

## [3.4.0] - 2026-10-23

A minor version for the question of network planning: can further cables be connected at the substation? The
equivalent sources of today – an active two-terminal network per harmonic order – are converted to a network with more
cable and the coils retuned, giving the residual current over the capacitive earth-fault current and the value at which
every limit is reached; the Word report has a section of its own for it. Nothing that 3.3 computes changes.

### Added

- **Network expansion** (`equivalent_source.network_expansion`, `expansion_curve`, `expansion_limit`,
  `busbar_impedances`): the equivalent sources of today converted to a network with more cable at the substation and
  the coils retuned to the same detuning, I_L,new = I_L·I_C,new/I_C. Per order the added earth admittance and the
  coils lie in parallel with Z_0, the operating capacitance of the new cables (C_1 = c·C_E) with Z_1 – it shifts the
  parallel resonance of the busbar; the source voltage of the busbar follows Z_1,new/Z_1, at the orders of the zero
  sequence Z_0,new/Z_0 and the coil current; the fundamental grows with the damping of the new cables and the
  detuning. The split of Z_q into Z_0 and Z_1 comes from network data (`split="sources"`, default) or from the busbar
  voltages of the tests (`split="busbar"`, the B method of the forecast; at the zero sequence Z_0 = 3·Z_q − 2·Z_1);
  I_C,new = I_C returns the series unchanged. `expansion_curve`: I_RES at Z_E over I_C with the scaling and the margins
  of `ires_at_impedance`; `expansion_limit`: the I_C at which a curve reaches a limit. Checked against the nodal
  calculation of a synthetic network before and after an expansion: the busbar split reproduces it exactly, the split
  from network data within 2 % (7 % at the 3rd order).
- **Word report: section *Network expansion*** (3.3; `ReportInfo.expansion`, default on, `False` leaves it out): the
  residual current at the earthing impedance of every limit over I_CE – both splits of the source impedance, the
  larger value deciding – in a table at the planned I_CE (`I_CE`, e.g. `800`; default 1.25, 1.5 and 2 times today)
  with the fundamental, the harmonic content and the proportional estimate, a table per order with the factor of its
  source voltage, a figure and the I_CE at which every limit is reached (the smaller of the limit and
  F·U_Tp/(r·Z_E)), with the formulas and the assumptions (`damping_added`, `c1_ratio`, `I_L_max`, `I_CE_max`,
  `zero_sequence`); in the key results, the summary and the table of uncertainties. The sections after it move by
  one (3.4 earthing of the stations, 3.5 uncertainties, 3.6 summary).
- Figure `report.ires_over_ice`: I_RES,ass over I_CE at the earthing impedances of the limits, with the limits, I_CE
  of today and the planned values.
- `formulas.zero_sequence_impedance`: Z_0 of the network with its coils at an order from I_C, I_L and the damping –
  the form of the estimates without an earth fault, which use it now (`forecast.network_estimate`, unchanged results).
- Campaign notebook: `expansion` in `REPORT`, with a note on the planned I_CE.
- Documentation: *Network expansion* in *Equivalent-source method* (model, the two splits, the check against the
  reference network, an example), the section and its settings in *Word report of a campaign*, the figure in
  *Report*, a pointer in the limits of the forecast model.

## [3.3.0] - 2026-10-23

A minor version with a new module for the Word report of a campaign (`groundfault.document`, optional with the extra
`export`) and the building blocks it uses. The assessment values of the equivalent sources can take the voltage margin
m_U as the scaling of a single test does (new argument `uncertainty_U`, default 0 – the results of 3.2 are unchanged).

### Added

- **Word report of a campaign** (`groundfault.document`, needs python-docx): `campaign_report(results, …)` writes the
  report from the result files and the objects of the campaign evaluation – every number computed, the formulas with
  the values inserted.
  - Title page, key results against the limits of the user (the decisive value marked), contents, *1 Set-up and
    procedure* (tests with place, additional impedance, fault inception and duration from the recordings, measured
    quantities and transducers, corrections of the measuring chain), *2 Results* (measurement uncertainty, processing,
    waveforms, the spectrum with all orders above a threshold grouped by sequence, split of the fundamental and coil
    currents, earth potential rise per station with the earthing measurement, reduction factor and LV network, the
    power-quality measurement and the voltages of the tests), *3 Assessment* (processing of the residual current in
    three steps, equivalent-source method and what it means for the forecast, touch voltage per station, uncertainties,
    summary) and the appendices *data of the recordings*, *plausibility checks* and *symbols*. Sections without data
    are left out or say so.
  - `ReportInfo`: title page and texts (network, places, authors, recorder, transducers – without them the table of
    measured quantities has no column for them –, own names of measured quantities `quantity_labels`, accuracy of the
    measuring chain, the display of the coil controller `coil_controller` – coil currents, detuning, active current;
    its I_CE, given or I_L/(1 + v), is compared with the measured values –, limit of the network, decisive value
    `assessment` = `"Z_E"`, `"busbar"` or `"auto"`, where Z_E comes from `Z_E_basis`, reference frequency and flat
    reduction factor of the touch voltage, `station_detail="compact"` for a station shown for information,
    recommendation). Names of the network, places, persons and the organisation appear only as given.
  - **Limits with their conditions** (`limit_cases`): every limit is assessed at the largest earthing impedance of its
    case – I_RES,ass(Z_E) from the equivalent sources against the limit and U_E = r·I_RES,ass·Z_E against F·U_Tp – in
    a table, the key results and the summary; the figure of I_RES over Z_E marks on the line of a limit the Z_E of
    its condition and adds the assessment value.
  - **Context** where a reader would ask: the factors of the scaling classified by the percentile of the tests and the
    median of the dominant order on the weekday of the tests and over the week; a station with a larger harmonic
    current than the busbar test explained by its larger voltage before the fault (active two-terminal network,
    current per volt); much larger even orders of one test and their decay in the steady state; a change of the
    reactive current between the tests at an equal active current – with the coil current balance of the single
    evaluations (ΔIv/ΔΣI_L ≈ 1) attributed to an adjustment of the coils during the fault; the orders that change by
    more than 20 % over the windows of the steady state (table of uncertainties); the step from the measured to the
    scaled residual current at Z_E. The waveforms are drawn without the DC component, as evaluated (`report.instantaneous(…, remove_dc=True)`).
  - **Word equations**: the displayed formulas are Office Math objects (editable in the equation editor of Word) –
    indices, exponents, roots, sums, delimiters, functions; words between them stay normal text (`equations=False`:
    text). `document.omml` converts a formula of the report mark-up.
  - **Layout of a scientific report**, also on top of a template: the body text justified in a style of its own
    (`styles["body"]`, default “Body Text”, created if the template has none – with 6 pt between the paragraphs if
    the template sets no spacing), widow and orphan control, automatic hyphenation and the language of the report
    (de-DE/en-GB) for spelling and hyphenation; lists indented (bullet or number at 0.63 cm, text at 1.27 cm) with
    the list styles of the template or a numbering of their own (`styles["list_paragraph"]`), every numbered list
    starting at 1; captions centred in the size of the body text; a blank line between a displayed formula, a figure
    or a table and the text. **Footnotes**: sources and side remarks of the texts are footnotes (formats and
    standards, the software, the source of the accuracies, the earthing measurement, the errors of the Monte Carlo
    simulation, the leave-one-out, where Z_E comes from); the mark-up `[^text of the note^]` makes a footnote in
    every text of the report, also in the texts of `ReportInfo`.
  - Placeholders for the photos on site (framed, with caption) and for the recommendation (highlighted); photos from
    the media folder of the campaign (`photos`). English or German (`language`). The template of an organisation
    (`template`: styles, headers, footers, logo; `styles` maps the style names; `make_template` turns an earlier report
    into a template). Numbered headings, captions and contents as Word fields, updated when Word opens the file;
    `to_pdf` with LibreOffice. A report that was edited since it was written (saved in Word) is not overwritten but
    kept as `<name>_<date>_<time>.docx`.
  - The raw recordings of the campaign folder are evaluated again for waveforms, trends, fault inception and
    clearance and as a check of the result files. Every test is scaled with the PQ measurement of the campaign
    (consistent within the report, whatever the single evaluation used). `touch_voltage_cases`: the touch voltage of a
    station by four approaches – the limit current with r = 1 and with a flat r, per frequency with r·Z_E of the test
    and the assessment current per order, the measured earth potential rise and its extrapolation to the limit current
    – and the measured touch voltage of a probe. The table of uncertainties: measuring chain, steady state of the
    fault, differences between the tests, model of the equivalent sources (Monte Carlo, leave-one-out), sample of the
    PQ measurement (bootstrap over days), method of the scaling, range of the equivalent sources. The plausibility
    appendix adds the checks of the report: I_w² + I_v² = I_G², I_RES² = I_G² + I_H² + I_lf², the same PQ settings and
    margins in the single evaluations and the report, the reproduction from the raw data, the equivalent sources at the
    impedances of the tests, their residual and leave-one-out per order, a touch-voltage probe above the earth
    potential rise and the validity of the PQ measurement.
  - The key results give the section of every value. The symbols keep the residual current with the scaled harmonic
    content (I_RES,max) apart from the assessment value with the margins (I_RES,ass – of a test or at Z_E); the
    voltages of the scaling (quantile of the largest phase, sequence component of the test, source voltage) are
    defined where they are used. The station sections name the probe and the method (direct, fault-related, probe
    maximum) of every value and list the notes of the earthing comparison.
- Campaign notebook: section 8 *Report (Word)* with `REPORT`, `PHOTOS`, `REPORT_TEMPLATE`, `REPORT_STYLES` and
  `REPORT_PDF`; `UNCERTAINTY_U` (margin of the voltages for I_RES at Z_E, as in the measurement notebook).
- `evaluation.rescale_harmonics`: the harmonic currents of an evaluated recording scaled to other PQ quantiles and
  another factor without a new evaluation (the same rules per order; with the settings of the evaluation it gives the
  stored values).
- `PQAssessment.quantile_bootstrap`: the spread of the quantiles from the limited duration of the measurement (block
  bootstrap over days). `PQAssessment.window_factors`: the factor every shorter window of a measurement would have
  needed to reach its quantile (sub-window analysis) – with a measurement over a year a way to derive the factor of a
  rule {minimum days: factor} from own data. `PQAssessment.scaling_methods`: I_RES at Z_E without scaling, per order, as the quantile of
  the time series and with the THD factor side by side, with the margins.
- `equivalent_source.ires_at_impedance` and `ires_over_time`: `uncertainty_U` – in the scaled assessment values an
  order scaled with a measured voltage takes k_m/(1 − m_U), as in the scaling of a single test – and
  `IH_scaled_assessed`; margins outside 0 ≤ m < 1 raise a ValueError. `monte_carlo` returns the fundamental it used
  (`IG`) and its errors (`settings`), `loo_table` keeps its limits in `attrs`.
- Figure `report.touch_voltage_cases` (bars of the approaches with U_Tp).
- **High-pass against the DC component** (`Settings(dc="highpass")`, cut-off `dc_cutoff_hz`, default 5 Hz;
  `dsp.highpass`): a zero-phase Butterworth high-pass on every interval before the windows, then the median per
  window – removes also a slowly decaying offset (clamps); the harmonics are the same as with the median per window.
  The check of the low-frequency part then sees the filtered window. The default stays the median per window; the
  measurement notebooks set `dc="highpass"` in `SETTINGS`.
- **Measuring periods of a PQ measurement** (`PQData.periods`, `PQAssessment.periods`, `PERIOD_GAP_DAYS`): exports of
  different seasons are periods between gaps of at least a day; per period the quantile with the definition of
  `assess`, a hint with the quantile of the dominant order per period. The Word report names the periods, compares the
  assessment voltage with the highest period and shows I_RES(Z_E) scaled with each period alone in its table of
  uncertainties; the key results give the covered days and the number of periods.
- Documentation: the page *Word report of a campaign* of the user guide (step by step from the result files to the
  report, its layout) and its API reference; the bootstrap, the
  rescaling, the measuring periods and how to check the factor of a rule with further measurements of the same busbar
  in *Power-quality measurements*.

### Changed

- Campaign notebook: the comparison of the scaling methods uses `PQAssessment.scaling_methods` with `UNCERTAINTY_I`
  and `UNCERTAINTY_U`; the demo evaluation passes `UNCERTAINTY_U` as well.
- `campaign.consistency`: the span of I_G and U0 with its unit; the comment states the outcome (as expected, or what a
  large span points to) and is specific to I_G and U0.
- Plausibility check of the pre-fault current: the comment says what is expected and what a larger value points to
  (before it read like a statement about the measured value); the report shows comments of earlier result files in
  this wording.
- Leave-one-out (notebook and `loo_table`): a large deviation is a hint that the network or the sources changed between
  the tests (before: “the network changed”).
- Report figures: a legend above the axes takes fewer columns when its labels would not fit into the figure.
- `report.ires_over_ze`: `limit_ranges` (a mark on a limit line at the largest earthing impedance of its
  condition), `Z_E` (vertical line) and `margins` (curve of the assessment value).
- `pq.assess`: with shorter values in the export (e.g. 30 s) the criterion of an earth fault or dip
  (`fault_threshold`) is applied to them as well – an earth fault of a few seconds hardly changes the 10-min value of
  the fundamental but distorts the 10-min harmonic values; the interval that contains it is left out (hint).
- `report.pq_series`: no line across a gap of the measurement (e.g. between two periods).

### Fixed

- Campaign notebook: the Monte Carlo band of I_RES at Z_E is computed with `IG_CHOICE` – before always with the
  largest measured fundamental, so that with `IG_CHOICE = "median"` the band could lie above the value printed at Z_E.

## [3.2.0] - 2026-10-21

A minor version with a new module for power-quality measurements and corrected rules for the scaling to a
power-quality quantile: the zero sequence and the even orders are no longer scaled, every order of the positive or
negative sequence is scaled with its own voltage – also in the remainder outside the orders of the model (see
*Changed*). Without a scaling the results of 3.1 are unchanged. Result files of an evaluation with a scaling gain the
rows `IH_zero`, `IH_even`, `IH_other` and the table `harmonic_scaling`.

### Added

- **Power-quality measurements** (`groundfault.pq`): the voltage of the busbar in undisturbed operation as recorded
  by a PQ instrument, and its use in the assessment.
  - Reading: `read_winpq` (CSV export of WinPQ mobil for the PQ-Box instruments: header with instrument, serial
    number, measurement, interval and nominal voltage; comma or semicolon, decimal point or comma), `from_frame` (any
    instrument, after reading its export with pandas; harmonic voltages in V or % of the fundamental) and `read`
    (several files; identical files and the same period are used once, overlapping time stamps keep the values of
    the first file, exports with different intervals are refused). Time stamps mark the end of an interval;
    `timezone` localises the instrument clock.
  - `ten_minute_values`: clock-aligned 10-min intervals as the square root of the mean of the squares of the shorter
    values (IEC 61000-4-30) or as the mean; incomplete intervals are left out and counted. Time stamps are localised
    in the order of the file (the repeated hour at the end of daylight saving time), the interval of the header is
    checked against the step of the time stamps, columns without values are left out.
  - `assess` → `PQAssessment`: per 10-min interval the largest of the three phases (line-to-earth, per order) and the
    largest loop (line-to-line THD), the quantile over the measurement (default 0.95), a factor of the user – directly
    (`factor`) or by the duration of the measurement from a rule `{minimum days: factor}` (`factors`,
    `duration_factor`); groundfault contains no such factor. The duration is the longest stretch of gapless values
    (`PQData.coverage()["gapless_days"]`, `max_gap_minutes` tolerates short gaps); a measurement shorter than every
    duration of the rule is not valid (`valid`, factor NaN): `scaling`, `settings`, `voltages` and `series` then raise a
    ValueError. Intervals with an earth fault or a dip of one phase are left out (`fault_threshold`). Tables `table()`
    (per order and phase) and `summary_table()`, the 10-min values per phase (`series`) and of the largest phase
    (`largest`), the weekly profile (`profile`).
  - The values for the evaluation: `PQAssessment.settings()` (`Settings`: quantiles per order and of the THD),
    `scaling()` (keyword arguments of `equivalent_source.ires_at_impedance`), `voltages()` and `series()` (the
    forecast).
  - `pre_fault_levels(result, kind=…)` and `PQAssessment.comparability(levels, times)`: where the pre-fault voltage
    of a test lies in the distribution of the PQ measurement, over the whole measurement and in the time window of
    the test (the same time of the week ± `window_h` hours, recorder time in UTC). Line-to-line data keep their
    reference in all values.
- `formulas.harmonic_category` (`"pos_neg"`, `"zero"`, `"even"`, `"fundamental"`) and `formulas.order_scaling`: the
  factor and rule of one order (`"own voltage"`, `"THD"`, `"as measured"`, `"no information"`).
- Equivalent-source method: the result of `ires_at_impedance` gains the result per order `table` (orders of the model
  at Z_E and orders of the remainder with test, level, quantile, factor and rule), `rules`, `IH_rest_scaled`,
  `IH_zero`, `IH_even`, `IH_other` and `rest_test`; a hint names the even orders from 5 % of the harmonic content.
  `ires_over_time(series, Z_E, voltages)`: I_RES at Z_E for every time step of a time series of harmonic voltages
  (e.g. the 10-min values of a PQ measurement) – its quantile instead of the quantiles per order.
  `ires_over_line(…, rest_A=)`: a scaled remainder. The settings of a series store `min_level_V`.
- Evaluation: `Settings.pq_u95` (quantiles per order), `pq_u95_reference` and `pq_min_level_V`; the table
  `harmonic_scaling` per order and the rows `IH_zero`, `IH_even` and `IH_other`.
- Forecast: `NetworkModel.test_voltages()` – the pre-fault voltage per order of the calibration tests (the orders
  that are not scaled to a PQ measurement).
- Figures `report.pq_series` (10-min values with the quantile and the quantile times the factor), `report.pq_duration`
  (duration curve with the levels of the tests) and `report.pq_profile` (weekly profile).
- `demo.make_pq_export`: a synthetic export in the WinPQ format with a weekly and a daily pattern and known quantiles;
  the demo campaign contains one (`raw/PQ/SUB_PQ_export.csv`, German `1_Rohdaten/PQ/UW_PQ_Export.csv`).
- Notebooks: `PQ_FILES`, `PQ_TIMEZONE`, `PQ_QUANTILE` and `PQ_FACTORS` in all four notebooks; a measurement that is
  not valid is reported and not used. The measurement notebook takes the quantiles per order and of the THD and the
  factor into `SETTINGS` and shows the table per order; the campaign notebook replaces `U95`, `U95_REFERENCE`,
  `THD95_PERCENT` and `PQ_SAFETY_FACTOR` with the values of the measurement, shows the tests in its distribution and
  three figures, the result per order at Z_E, and compares I_RES at Z_E per order, as the quantile of the time series
  and with the THD factor; the forecast notebooks take `VOLTAGES` from it (network model also as a time series,
  `PQ_SERIES`; the zero sequence and the even orders keep the voltage of the tests). Export of the tables
  `pq_quantiles`, `pq_summary`, `pq_tests`, `pq_scaling` and the figures.
- Documentation: the page *Power-quality measurements* of the user guide, the method in *Assessment quantities*, the
  rules per order, the remainder and the time series in *Equivalent-source method*.

### Changed

- **Scaling to a power-quality quantile** – single recording (`Settings.u_thd95_percent`/`u_thd95_volt`) and
  equivalent-source method (`ires_at_impedance(u95=…, thd95_percent=…)`), rules per order:
  - an order of the positive or negative sequence (5, 7, 11, 13 …) with its own voltage U_95,m/U_m, without its own
    value (no quantile, level below 1 V) with the THD factor – as before for the orders of the model;
  - the orders of the zero sequence (3, 9, 15 …) are **not scaled** (before: with their own value or the THD factor) –
    the zero sequence arises in the earth fault;
  - the even orders are **not scaled** (before: with the THD factor or the largest factor) and are listed separately;
  - the remainder outside the orders of the model is scaled order by order with the levels of its test (before: with
    the largest factor of the orders); its content without an order stays as measured;
  - the flat THD scaling of a single recording scales only the orders of the positive or negative sequence,
    I_H,scaled = √((I_H² − I_u²)·(U_95/U_meas)² + I_u²) with I_u the part not scaled (before: I_H·U_95/U_meas);
    `formulas.scaled_harmonic_current(…, I_unscaled=)`.

## [3.1.0] - 2026-10-18

A minor version with an optional new part; the results of 3.0 are unchanged except the summary value X_up/m of the
transformer node (see *Changed*), and result files gain three entries and a column.

### Added

- **Forecast** (`groundfault.forecast`), an optional subpackage that `import groundfault` does not load: a network
  model of the earth-fault loop at a busbar per harmonic order and the forecast of the harmonic residual current from
  harmonic voltages.
  - `NetworkModel.add_test` calibrates with a staged fault test: Z_k = 3·p_k·ΔU_k/I_F from the changes of the busbar
    voltages, with the pre-fault voltage of the faulted phase as the source (Thevenin). `add_fault` updates with an
    earth fault recorded at the busbar without a fault current: Z_k = Z_0·p_k·ΔU_k/(p_0·ΔU_0) with Z_0 of the
    calibration.
  - **Node rule** with the coil currents: the fault current of a recorded earth fault per order,
    I_F = 3·Y_0,net·ΔU_0 + ΔI_coil, with the zero-sequence admittance of the network without the coils from the tests
    – also at the orders where saturating coils and transformers add harmonic currents. Every coil channel is
    oriented by its 50-Hz current; a reversed channel is reported. Without coil currents: 3·|ΔU_0|/|Z_0| at the orders
    without a source in the fault.
  - **Source that arises with the fault**: tests with different series impedances (additional impedance plus line)
    separate it from the source impedance by linear least squares; with one series impedance the measured current is
    used (`constant`), with a hint when a forecast asks for a smaller one.
  - **Fault behind a line** (`Line`, `LineSegment`): the series impedances of the line per segment enter the loop,
    Z_qL = (2·Z_1L + Z_0L)/3, with the length as a fraction of a quarter wavelength as a validity hint – for tests in
    the network, forecasts and checks. **Values per order**: R′, X′ of a segment at m·50 Hz (`orders`), totals per
    order (`Line.from_impedances(…, orders=)`) or the loop contribution of the whole line (`loop`); the other orders use
    the 50-Hz values (resistance constant, reactance ∝ m), and the forecast names them.
  - `NetworkModel.line_from_fault`: the loop contribution of the line per order from a recorded earth fault behind it,
    Z_qL,m = −U_ph,bus,m/I_F,m − Z_F, with the fault current from the node rule or the zero-sequence voltage – a
    measurement of the line at the harmonic orders from the substation alone.
  - `forecast` per order and in total (I_H, I_RES) from one value per order (e.g. 95 % quantiles), a time series
    (quantiles of the totals), per phase, line-to-line or in percent; the magnitudes of the two sources are added; a
    margin per order is a parameter without a default.
  - Checks: `cross_check` between the tests (`loo`, `pairwise`, `chain`), `fault_check` at the recorded earth faults
    with an estimated current, `verify` with another measurement such as a staged test in the network.
  - Upstream split with the transformer node: the MV network Z_down = 1/(1/Z_1 − 1/Z_up) and forecasts for another
    upstream impedance (`upstream=`).
  - Input: `load_fault_data` (result files), `fault_data_from_values` (phasors of another tool),
    `fault_data_from_measurement`; campaigns of a work folder: `campaign_tests` (the staged tests from the register),
    `build_model`, `add_entries`, `check_data`, `forecast_folder`.
  - Estimates without a calibration: `classical_bound` and `resonance_bound`.
  - Model file (JSON, format `groundfault-network-model`, version 2) with `save` and `load`; `subset` selects earth
    faults by name, kind or metadata.
  - Tests against an independent three-phase nodal calculation of a synthetic network: limit cases (no earth
    admittance, Z_F → ∞, stiff source, tuned coil), calibration, update, node rule, two-source fit, a fault behind a
    line with and without shunt capacitance, `line_from_fault` and the classical estimate below the resonance.
- The forecast notebook `forecast/network_model_forecast.ipynb` (German `Prognose/Netzmodell_Prognose.ipynb`),
  written by `tools/make_notebooks.py --forecast` or `--forecast-only`: calibration from the campaigns of the register,
  checks between the tests, recorded earth faults, checks with other measurements, forecast at the busbar and behind a
  line, model file and tables in the forecast folder of the work folder (`forecast/`, German `05_Prognose/`).
- `i18n.register_labels`: German column names and codes for the tables of an optional part; report titles of
  registered messages `report.title_<name>`.
- `demo.make_substation_recording`: positive- and negative-sequence impedances at the busbar (`DemoHarmonic.Z1`,
  `Z2`), a source that exists only during the fault (`DemoHarmonic.Us`, optionally carried by the coil currents) and
  recordings without a fault current (`fault_current=False`).
- Result files: `voltage.fault_mean_phasor` and `voltage.coil_mean_phasor` – the busbar phasors and the coil currents
  during the fault, averaged over the reference windows of the steady state (`voltage.fault_mean_windows`) – and
  `voltage.coil_pre_phasor`, the coil currents before the fault (mean over the pre-fault interval).
- Documentation: the section *Forecast* with the pages *Model and equations* (equivalent circuits, assumptions),
  *Measurements for the model* (requirements for a disturbance recorder) and *Working with the network model*.
- Transformer node: `transformer.voltage_divider` – the share k = Z_HV/(Z_T + Z_HV) of the HV network from the
  fault-related change of the HV and MV voltages of the same recording, also without transformer currents (table
  `transformer_divider`, `res.values["transformer_divider"]` in the result file, plausibility row); with the
  currents also Z_HV = k·Z_up and Z_T = (1 − k)·Z_up – a second method beside Z_HV from HV voltage and current.
- Documentation: the HV network with its line to the EHV/HV substation (capacitance at the far end, parallel path)
  and the voltage divider, figure `forecast_hv_network`.
- Documentation of the equivalent-source method: *Within and beyond the tested range* – with additional impedances
  small compared with |Z_q| the fitted source voltage is poorly determined (error amplification
  V = √(|I_1|² + |I_2|²)/|I_1 − I_2|); within the tested range the errors of U_q and Z_q compensate, beyond it (larger
  earthing impedance, a line) they do not. Check the source voltage with the Thevenin check, compute with the measured
  pre-fault level beyond the tested range, or choose the largest additional impedance of the order of |Z_q|; the
  zero-sequence orders are the exception. The forecast documentation explains why one test is enough there.
- **Measured source** in the equivalent-source method: `equivalent_source.measured_source(series)` takes the source
  voltage as measured – the pre-fault voltage of the faulted phase – and Z_q = U_q/I_k − Z_k as the median over the
  tests (default, `impedance="median"`) or from the test with the smallest additional impedance
  (`impedance="smallest"`); the zero-sequence orders keep the fitted equivalent, a Z_q with a negative real part
  becomes R_q = 0 with |Z_q| kept. `SourceSeries.loo_table(limit_pct=None, limit_A=None)` forecasts every test with
  the model of the other tests (leave-one-out, both sources); the permissible deviations in % and in A are parameters
  without a default. It also takes the measurements themselves – one test is enough; the zero-sequence orders then
  stay in the remainder. `SourceSeries.single_test_table()` gives Z_q of every single test,
  `equivalent_source.compare_sources(measured, fitted, Z_E)` the currents with both sources; `ires_at_impedance`, `ires_over_line`, `jackknife_table` and `monte_carlo` work with the measured source.
  `fit_equivalent_source` gives a hint when the Thevenin check deviates by more than `thevenin_tolerance`
  (`THEVENIN_TOLERANCE`, ±10 % / ±10°). `report.source_fit`, `report.ires_over_ze`, `report.report_tables`,
  `interactive.source_fit` and `interactive.ires_ze` take a second series as `comparison` (dashed);
  `report.source_plane` marks the single tests of a measured series.
- Campaign notebook: the result I_RES(Z_E) – checks, section 4, report table and figures – uses the measured source
  (`SOURCE = "measured"`, `SOURCE_IMPEDANCE = "median"`), the fitted one is shown for comparison; the checks show the
  leave-one-out table with your permissible deviations `LOO_LIMIT_PCT` and `LOO_LIMIT_A` (`None`: without
  assessment); section 3 shows the single tests and the comparison of both sources within and beyond the tested range.
  A campaign with one substation test now gets the curve I_RES(Z_E) as well (measured source).
- **MV network impedance from undisturbed operation**: `transformer.mv_network_impedance(recordings, orders, intervals)`
  estimates the impedance of the MV network seen from the busbar, Z_MV = Σ ΔU·ΔU_HV*/Σ ΔI·ΔU_HV*, from the variations
  of undisturbed operation with the HV voltage as instrumental variable – the MV network with its damping, which U/I of
  the undisturbed node does not show. Pooled over recordings, with a bootstrap range, the strength of the instrument
  (`corr_I_hv`), the polarity of the current transformers from the passivity of the result, an optional correction
  with the HV network impedance (`Z_hv`: the instrument becomes the HV source voltage) and the check against a result
  that is the upstream impedance (`IV_MIN_CORRELATION`, `IV_MAX_ANGLE_DEG`). `demo.make_undisturbed_transformer_recording`
  writes a recording with independently fluctuating sources on both sides and known Z_MV.
- `forecast.network_estimate`: the harmonic fault current from quantities of undisturbed operation and network data –
  Z_1 = Z_up ∥ Z_MV per sequence, Z_0 capacitive from I_C with the damping d = I_w/I_C as a series resistance – without
  a staged test (an estimate, not a bound; the orders with a source in the fault need a test or a recorded fault).
- **Share of the HV-driven variation** (V3): `mv_network_impedance(…, Z_up=…)` gives `hv_share` =
  |Z_MV/(Z_up + Z_MV)|²·Σ|ΔU + Z_up·ΔI|²/Σ|ΔU|², the share of the HV-driven variation in the variance of the busbar
  voltage, per order and sequence; `min_hv_share` (a value you define, no default; needs `Z_up` and `Z_hv`, since the
  share holds only with the corrected instrument) marks recordings below it as not reliable, with a hint. Where the
  MV side drives most of the variation the estimate drifts towards −Z_up, and neither the correlation nor the angle
  shows it until it drives nearly everything.
- **Angle error of the current transformers** (V3): `mv_network_impedance(…, ct_angle_deg=…)` rotates the transformer
  currents back by the angle error per order (one value, `{order: angle}` or the table of the reference clamp);
  `transformer.ct_angle_from_reference(recording, channel, reference, orders)` gives the angle and ratio error of a
  current channel against a reference clamp on the same conductor, with the reversed clamp recognised.
- `transformer.mv_network_series(recordings, orders, …)`: a series of undisturbed recordings – e.g. one every hour of a
  measuring day – each evaluated on its own (natural sequence), the polarity taken once from all of them, and the
  pooled estimate of the reliable recordings per order.
- Forecast without an earth fault, **V2**: `forecast.network_data_estimate` (the loop from network data with an assumed
  damping G of the MV network, Z_MV = 1/(G + j·m·ω₁·C_1)) and `forecast.network_data_envelope` (the largest current
  over a range of G – searched, since near the resonance a larger damping raises the current);
  `forecast.estimates_without_fault` puts V0 to V3 side by side per order and fault impedance with I_H.
  `groundfault.forecast.network_data`: `transformer_reactance`, `hv_network_reactance`, `at_order`,
  `earth_capacitance`, `mv_network_from_data`, `resonance_order` – the impedances from rating plate, S″_k, I_C and C_1
  (the R/X ratios and the damping are your assumptions).
- The notebook `forecast/forecast_without_fault.ipynb` (German `Prognose/Prognose_ohne_Erdschluss.ipynb`), written with
  `--forecast`: network data and resonance of the busbar, the angle error from a reference clamp, V3 per recording
  with its checks and pooled, V0 to V3 side by side, export; with `DEMO = True` a measuring day of six demo
  recordings. `demo.make_undisturbed_transformer_recording` gains `ct_angle_deg`, `reference_clamp` and `start`, and its
  truth file the share `hv_share` per order and sequence.
- Documentation: the forecast is arranged by the methods V0 to V8 (overview with the choice of a method, the page
  *Without an earth fault* with the measuring day and an example); the methods page of the transformer node and
  *Measurements for the model* describe the share of the HV-driven variation, the angle correction and the
  undisturbed recordings.

### Changed

- Transformer node: the summary value `X1_up_Ohm` (and `X1_transformer_Ohm`, `X1_hv_Ohm`) is the mean over the
  sequence **other than the natural one** of each order (m = 5, 11 …: positive, m = 7, 13 …: negative sequence);
  without a significant order there over both sequences as before (`X1_up_other_sequence`). The natural sequence
  carries the pre-fault harmonic – ten to a hundred times the other sequence – and its drift enters ΔU and ΔI. The
  table `transformer_impedance` gains the column `natural_sequence`; `transformer.is_natural`.
- Forecast: the upstream impedance Z_up of a transformer recording is taken per order from the sequence other than
  the natural one (before: the natural sequence); an order without a significant value there gets no Z_up.

### Fixed

- Documentation of the transformer node: the HV network can form a parallel resonance with its capacitance, and
  X_up/m is then not constant near it; this replaces the statement that X_HV/m can be half of U_n²/S_k,HV.
- Documentation of the line model: a frequency-independent resistance and a reactance proportional to m err in
  opposite directions – the resistance rises with frequency, the reactance of earth-return paths and of cables with
  bonded sheaths rises less than proportionally –, so the forecast behind a line is not on the safe side by
  construction; values per order can be given instead. New: the largest rise of an order behind a line
  (series resonance of the fault loop, g_max = 1/|sin(φ_q − φ_z)|), the line impedance from a recorded fault behind a
  line, and the time base needed to calibrate with a test in the network. Instrument transformers: the statement on
  the frequency response of inductive voltage transformers is replaced by a reference to measurements and
  IEC TR 61869-103.
- Figure of the node rule (`forecast_node_rule`): the fault impedance lies in series with the parallel connection of
  the network admittance and the coils – one loop with the source and the positive- and negative-sequence impedances;
  before, it was drawn as a third parallel branch, which would let a current flow without earth admittance. The
  equations were right.
- `classical_bound` and `resonance_bound` are estimates, not upper bounds at every order: below the resonance of the
  busbar the inductive Z_1 + Z_2 partly cancels the capacitive Z_0 (series resonance of the fault loop, for a cable
  network near m ≈ 3), and the current can exceed the classical estimate severalfold (docstrings, documentation of the
  forecast and of the transformer node).

## [3.0.0] - 2026-10-14

A major version because of incompatible changes: columns of the station, reduction-factor and LV-network tables are
renamed (r·Z_E, see *Changed*), disturbed states inside the steady-state interval are now left out of the assessment
by default, which changes the results of recordings that contain them, and the transformer evaluation determines the
polarity of the transformer currents itself. Result files of groundfault 2.0 are read and translated;
`Settings(exclude_disturbances=False, transformer_sign=1)` gives the results of 2.0 (except the table
`transformer_power`, see *Changed*).

### Added

- Disturbed states during the fault (`groundfault.disturbances`): an **active residual current increase** (a resistor
  switched on for a few seconds to locate the faulted feeder) and a **network change** (a network section trips or is
  switched) are found as abrupt steps of the active and the reactive current (angle method relative to U0) in the
  200-ms windows. A step of the reactive current that the measured coil currents follow is a coil change and stays
  part of the reference; without coil currents a reactive step is treated as a network change, and without U0 only
  steps of the fundamental component are found. Windows without fault current – a steady-state interval that reaches
  beyond the clearance or begins before the inception – are left out as well (state `no fault current`).
- `disturbances.scan` searches the whole fault – from the settled fault current after inception to the clearance –
  and proposes the first undisturbed range as the steady-state interval. The measurement notebook shows the proposal
  in section 3 and shades the disturbed ranges in the RMS trend.
- `evaluate` leaves disturbed windows of the steady-state interval out of the max window, the statistics, the
  stationarity check, the coil-current balance and the least-squares superposition at a station
  (`Settings.exclude_disturbances`, default `True`; `Settings.disturbance_threshold`, default 5 % of |I_H1|, at least
  0.5 A). New: the table `steady_state_segments`, the plausibility row *Disturbed states in the steady-state interval*,
  the section `disturbances` of the result file, `Result.disturbances` and `Result.reference_windows`; the RMS trend
  and the harmonics per window (report and interactive figures) hatch the disturbed ranges.
- Reduction factor over the frequency, drawn like the impedances: `report.reduction_factor` and
  `interactive.reduction_factor` show r per order with the span of the superposition methods (columns `r_min` and
  `r_max`), optionally the direct ratio (`direct=True`), and a trend r = c·f^b fitted over the orders (`trend=True`,
  `earthing.power_fit`); the lower panel shows the two compared quantities r·Z_E and Z_E.
- Station extrapolation: the column `U_background_plus_fault_in_phase_V`, an upper bound with the background and the
  scaled fault-related component in phase at every order. The phasor sum of the test is only one case – at a real
  fault the phase relation is another one, and a background in antiphase makes the measured voltage even smaller than
  the fault-related component.
- Demo: `demo.make_substation_recording(network_step=(t, ΔIv))` adds a network change with unchanged coil currents.
- Transformer node (`groundfault.transformer`): with the three line currents of the HV/MV transformer, `evaluate`
  analyses power and impedance per order and sequence before, during and after the earth fault – how the harmonic
  sources of the network, bundled at the transformer, behave through the fault. New tables `transformer_node` (U, I,
  P, Q and the apparent impedance U/I per state, order and sequence, consumer reference arrow system),
  `transformer_power_change` (fault − pre-fault and post-fault − pre-fault) and `transformer_impedance`: the
  **upstream impedance** Z_up = −ΔU/ΔI of transformer and HV network from the fault-related change of every order,
  with a second estimate (fault − post-fault), null test, uncertainty, significance and the deviation between positive
  and negative sequence; with HV voltages split into the transformer and the HV network (ratio and vector group from
  the fundamental). `res.values["transformer"]` (also in the result file) holds the polarity, X_up/m over the
  significant orders, the HV ratio and vector group and the change of the fundamental power.
  `transformer.summary_text` and `transformer.power_overview` give a one-line summary and P, Q per order and state
  side by side; plausibility rows *Polarity of the transformer currents*, *Upstream impedance* and *HV side*.
- Polarity of the transformer currents from the angle of the upstream impedance (inductive for transformer and HV
  network): currents measured in the generator reference arrow system are reversed automatically
  (`Settings.transformer_sign = None`, the new default), with a hint and the status `CORRECTED`; `+1`/`−1` fix it and
  a contradiction is reported.
- Without a fault-current channel – the usual case for a transformer recording – the fault current for the detection
  of disturbed states is estimated from the change of the negative-sequence current of the transformer (3·ΔI₂), so an
  active residual current increase or a network change is left out of the fault state of the transformer node too.
  `disturbances.scan` searches transformer recordings in the same way (the fault from the zero-sequence voltage,
  `transformer.fault_times`; the start once the estimate has settled, at least 1.5 s after the inception), and the
  measurement notebook shows its proposal for them as well. A step of the estimate counts only if it is at least four
  times its window-to-window noise (`transformer.estimate_noise`). `disturbances.detect(orient=False)` takes such an
  already oriented current.
- Figures `report.transformer_impedance` (apparent impedance per state, upstream impedance over the frequency with
  m·X_up,1 and the shares of transformer and HV network; also in `report.all_figures`) and the campaign table
  `transformer_summary` of `report.report_tables` (polarity, X_up/m, transformer and HV network, ΔP and ΔQ at 50 Hz per
  measurement). The measurement notebook has a new section *Transformer node* and the option `transformer_sign` in
  `SETTINGS`.
- Demo: `demo.make_transformer_recording` models the upstream impedance (`Z_transformer`, `Z_hv`), the fault current
  of every order (`Iw`, `Iv`, `fault_harmonics`, `share`), currents in the generator reference arrow system
  (`generator_reference`) and an active residual current increase (`active_step`), with the true values in the truth
  file.

### Changed

- The ratio U_E/I_F of the staged fault test is called **r·Z_E** – the earth potential rise per ampere of fault current
  contains the reduction factor r – and Z_E denotes only the earthing impedance: from the earth current
  I_E = I_F − I_S of the fault test or from the earthing measurement. Renamed columns:
  - `UE_per_A_fault`, `Z_E_fault_Ohm` → `rZE_fault_Ohm` (and `…_eff_Ohm`), `UE_per_A_direct` → `rZE_direct_Ohm`,
    `Z_E_fault_50Hz_Ohm` → `rZE_fault_50Hz_Ohm`, `Z_LV_to_Z_E_fault` → `Z_LV_to_rZE_fault`, `exponent_Z_fault` →
    `exponent_rZE_fault`;
  - `UE_per_A_earth_current`, `Z_total_fault_Ohm` → `Z_E_earth_current_Ohm` (and `…_eff_Ohm`),
    `Z_E_fault_to_injection` → `Z_E_earth_current_to_injection` (and `…_eff`);
  - `UE_per_A_injection`, `Z_injection_Ohm` → `Z_E_injection_Ohm` (and `…_eff_Ohm`), `exponent_Z_injection` →
    `exponent_Z_E_injection`.

  In German output the ratios U/I_F of the table `station_frequency` are called `U_zu_I_F_<method>_Ohm` (before
  `Z_<method>_Ohm`); the English keys `Z_<method>_Ohm` are unchanged.
- Result format version 4. Result files of groundfault 2.0 (version 3) are read, and their renamed columns are
  translated.
- With a disturbed state inside the steady-state interval the assessment refers to the undisturbed state, so the
  residual current and all values of the max window can differ from groundfault 2.0 for such recordings.
  `Settings(exclude_disturbances=False)` only reports the disturbed states and gives the results of 2.0; recordings
  without disturbed states give identical results.
- `Settings.transformer_sign` defaults to `None` (polarity from the upstream impedance) instead of `1.0`;
  `transformer_voltage` names the side of the transformer currents. Values other than `None`, `+1` and `−1` raise a
  `ValueError`.
- The table `transformer_power` keeps its columns, but the fault state is the mean over the undisturbed windows of the
  steady-state interval instead of the max window (a transformer recording has no fault current that defines a max
  window), and the sequence currents are RMS values over the windows instead of medians; P and Q are in the consumer
  reference arrow system after the polarity decision. The figure `report.transformer_power` has its legend above both
  panels (above panel (a) it pushed panel (b) aside).
- The section *Station … and transformer* of the measurement notebook shows the station tables only; the transformer
  has its own section. Its two cells have cell ids with a name (`evaluate_measurement-transformer-node`), so the
  numbered ids of the other cells are those of 2.x and updating a working copy maps every cell to its counterpart.

## [2.0.1] - 2026-10-14

### Fixed

- The measurement register listed every recording twice on case-insensitive file systems (Windows): a second search
  for `*.CFG` also found the `.cfg` files. Configuration files are now collected in one pass over the folder tree, in
  any letter case and each once; hidden files are skipped as before.
- Messages name files relative to the campaign folder with forward slashes on every operating system, e.g. the source
  of an applied correction (`notes/corrections.csv, line 2`).

## [2.0.0] - 2026-10-14

First public release. groundfault is the English, published successor of an in-house tool (version 1.x): API and
documentation in English, output in English or German, campaigns in an English or a German folder layout. It reads
the result files, the campaign files and the German folder layout of its predecessor, and it reproduces the results
of the predecessor on field recordings of several campaigns exactly (all numerical results identical) when it is given
the values the predecessor had preset – limits of the residual current, permissible touch voltage, factor F,
measurement-uncertainty margins and the range of the reduction factor.

### Added

- COMTRADE reader (IEEE C37.111, revisions 1991, 1999 and 2013; ASCII, BINARY, BINARY32 and FLOAT32 data files,
  binary data memory-mapped for large recordings) and writer (revision 1999, for synthetic recordings), and raw-data
  diagnostics (file structure, time base, active channels, time offset between subsystems of the recorder).
- Channel roles detected from the channel names; per-campaign corrections of the measuring chain (ratio, polarity,
  role, main channel, probe distance) and measurement sites.
- Evaluation of a recording in 200-ms windows: RMS values and harmonic phasors, assessment quantities (residual
  earth-fault current, fundamental component, harmonics, active and detuning current by the angle method) with
  measurement uncertainty, scaling to the 95 % quantile of a power-quality measurement, voltages and sequence
  components before, during and after the fault, plausibility checks and hints; harmonic power and sequence currents
  at a transformer.
- Equivalent-source method: an active two-terminal equivalent per harmonic order from a series of tests with
  different fault impedances, and from it the residual current at any earthing impedance Z_E.
- Secondary substations: earth potential rise and touch voltage per frequency, direct and fault-related
  (superposition) with an uncertainty estimate; PEN and shield currents, the current into the LV network and the
  earthing impedance of the LV network.
- Earthing measurements from a groundmeas SQLite database (opened read-only): comparison with the staged fault test,
  reduction factor per harmonic and as an RMS value, and entry of evaluated tests (dry run first, backup copy).
- Campaign evaluation over the result files: overview and consistency checks, resistive approach (after the published
  VDE Impuls of the VDE ETG, 2021, generalised to a factor F, a reduction factor r and a critical line length), report
  tables and figures.
- Evaluation of RMS recordings: trend, resonance curve and comparison with the RMS values of the recorder.
- Report output: figures in their final size for an A4 report (PDF, SVG, PNG; no titles, one font) and tables as CSV,
  Markdown, Excel and Word; interactive Plotly figures.
- Signal explorer: all channels with RMS values, harmonics and THD on hover, in the notebook and as a single HTML
  file.
- Measurement register and folder overview of a campaign; English and German folder layouts, detected
  automatically.
- Output in English or German: hints, tables, figure labels and exported files (`groundfault.i18n`).
- Jupyter notebooks as the user interface in English and German (`notebooks/en`, `notebooks/de`), generated by
  `tools/make_notebooks.py`.
- Synthetic demo campaign with a known solution and a demo groundmeas database (`groundfault.demo.make_campaign`),
  so that everything runs without measurement data.
- Test suite on synthetic recordings: every numerical method is checked against an exact solution or a second
  method.
- Documentation with MkDocs Material: installation, quickstart, user guide, methods and API reference.

### Changed

Compared with the in-house predecessor, the API is English throughout: modules, functions, parameters, table columns,
the codes in table cells and the keys of the result files. German names remain only where German is the content: in
the output – the message catalogues and the German display names of columns and codes (`i18n.COLUMNS_DE`,
`i18n.VALUES_DE`) –, in the German folder layout with the German headers of its campaign files, and in reading older
files: `groundfault.legacy` translates the files of the predecessor when they are read. Options are not translated: a
value or key of the predecessor given as an option (settings copied from an old notebook) raises an error that names
the current name, so that it is neither ignored nor misread. English is the default output
language and the English folder layout the default for new campaigns; German output and the German layout remain
available.

- **No preset limits or safety factors.** The limits of the residual current, the permissible touch voltage U_Tp, the
  factor F of the permissible earth potential rise F·U_Tp (new setting `Settings.f_factor`, stored in the result file
  like `u_tp`), the reference current of the reduction factor, the measurement-uncertainty margins, the factor on the
  95 % quantile of a power-quality measurement and the range of the reduction factor are parameters of the user;
  groundfault contains none of them and recommends no values. Defaults: `Settings(ires_limits=(), u_tp=None,
  f_factor=None, uncertainty_I=0.0, uncertainty_U=0.0, pq_safety_factor=1.0)`, `earthing.reduction_factor(F=None,
  U_Tp=None, reference_current_A=None, r_typical=None)` (missing values from the settings of the evaluation),
  `equivalent_source.ires_at_impedance(uncertainty_I=0.0)`. Without them the parts that need them are skipped –
  `NaN` or “–” and a hint that names the missing parameter; `formulas.max_residual_current` requires `U_Tp` and `F`,
  `campaign.resistive_approach` requires `I_res_max` or `U_Tp` and `F`, and the soil resistivity of
  `formulas.earth_return_depth` and `formulas.z0_overhead_line` is a required argument. `earthing.R_TYPICAL` is not
  part of the API. The values are validated (limits and `pq_safety_factor` > 0, margins 0 ≤ m < 1). The notebooks
  collect these parameters in one block of their configuration cell, not set; the earthing impedance `Z_E` of the
  campaign notebook, a value of the user's network, is not set in the templates either.
- **One sign convention for the detuning:** Iv > 0 means over-compensation everywhere. `formulas.detuning_current`
  returns I_operating − I_resonance, so `formulas.detuning` and `formulas.sqrt2_method` give the sign of the angle
  method; the resonance-curve formulas of the predecessor used the opposite sign.

[3.9.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.9.0
[3.8.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.8.0
[3.7.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.7.0
[3.6.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.6.0
[3.5.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.5.0
[3.4.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.4.0
[3.3.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.3.0
[3.2.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.2.0
[3.1.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.1.0
[3.0.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v3.0.0
[2.0.1]: https://github.com/Ce1ectric/groundfault/releases/tag/v2.0.1
[2.0.0]: https://github.com/Ce1ectric/groundfault/releases/tag/v2.0.0
