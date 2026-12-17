# The GUI

`groundfault-gui` does what the notebooks do, without a notebook: evaluate a recording, evaluate a campaign, the
forecast without an earth fault (V3) and with the network model (V4 to V7), and an earth fault that turns into a double
earth fault with saturated sensors. It runs the same steps as the notebooks – those of the service layer
[`groundfault.api`](../reference/api.md) – with the same settings, so both give the same tables, figures and files.

It has the look and feel of `groundinsight-gui`: the same toolkit (NiceGUI 4.0), toolbar, colours, light and dark
appearance and language switch, so that the packages of the ground family look and work alike.

![The measurement tab of the GUI with the settings of the demo and the steps to run](../assets/gui_measurement.png)

The GUI runs on your computer only (`127.0.0.1`) and reads the campaign folders where they are; measurement data is
not uploaded anywhere.

## Installation

The GUI is a distribution of its own in the folder `gui/` of the repository, released with the library under the same
version. Neither is on PyPI; install both in one call, so that pip satisfies the pin of the library with the one given
beside it:

```bash
pip install "groundfault[all] @ git+https://github.com/Ce1ectric/groundfault" \
            "groundfault-gui @ git+https://github.com/Ce1ectric/groundfault#subdirectory=gui"
```

From a clone: `pip install -e ".[all]" -e ./gui`. The GUI needs Python 3.11 or newer (NiceGUI 4.0); the library
itself runs from Python 3.10. For a desktop window instead of a browser tab add the extra `native`
(`groundfault-gui[native]`, pywebview).

## Start

```bash
groundfault-gui                        # opens the browser; the start page asks for the work folder
groundfault-gui --folder ~/earth_faults  # starts with this work folder
groundfault-gui --demo                 # creates the demo campaign in ~/groundfault-demo and opens it
groundfault-gui --native               # a desktop window
groundfault-gui --lang en              # English page (default: German)
```

| Option | Effect |
|---|---|
| `--folder FOLDER` | start with this work folder – or a folder inside it: the first folder upwards with a campaigns folder is the work folder, as in the notebooks |
| `--demo`, `--demo-folder FOLDER` | create the [demo campaign](index.md#trying-it-with-the-demo-campaign) (default `~/groundfault-demo`) if it is missing and open it |
| `--lang de\|en` | language of the page; the toggle in the toolbar switches it |
| `--native` | a desktop window instead of a browser tab (needs the extra `native`) |
| `--port PORT`, `--no-browser` | port (default 8080, a free one with `--native`); do not open a browser |
| `--host HOST` | interface to listen on, default `127.0.0.1` (this computer only) |

!!! warning "Only on this computer"
    The app has no login. With `--host 0.0.0.0` every computer that reaches yours could read the measurement data of
    the work folder and write into it. Keep the default.

## The page

The **toolbar** shows the work folder (its full path on hover), a sign while a job runs, and buttons to close the work
folder, to open another one, for the appearance (light, dark or that of the system) and the language (DE, EN). Without
an open work folder the **start page** offers to open one – type its path or browse – or to create the demo.

With a work folder open, the page has one tab per workflow:

| Tab | Workflow | Notebook |
|---|---|---|
| Recordings | the campaigns of the work folder and the recordings of the chosen one, as rows of the [register](campaigns.md#the-register) (site, file, kind, additional impedance, sampling rate, duration, start, intervals, status) | – |
| Measurement | evaluate one recording | [`evaluate_measurement`](notebooks.md#the-measurement-notebook) |
| Campaign | evaluate the measurements of a campaign | [`evaluate_campaign`](notebooks.md#the-campaign-notebook) |
| Without fault | forecast without an earth fault (V3) | [`forecast_without_fault`](../forecast/without-fault.md#the-notebook) |
| Network model | network model and forecast (V4 to V7) | [`network_model_forecast`](../forecast/guide.md#the-forecast-notebook) |
| Double earth fault | stages, saturated sensors, reconstruction of the current, evaluation per stage | – ([Evolving faults](../methods/evolving-faults.md)) |

Each workflow tab has three parts.

**Settings.** The form holds the fields of the workflow's settings – their names are those of the variables in
section 1 of the notebook in lower case (`steady_state` for `STEADY_STATE`); pointing at a field shows its help. The
fields that are changed most are shown at once, the others under *More settings*. Fields with named values (`dc`,
`groundmeas_export`, `source` …) are choices; numbers take the decimal comma on a German page; tuples, lists and
dictionaries are written in Python notation, e.g. `(2.6, 4.4)` or `{5: 250.0, 7: 130.0}`. In the Measurement and the
Double earth fault tab, `file` is a choice of the recordings of the campaign. *Demo values* fills in the values of the
example notebook for the demo campaign; in the demo campaign the form starts with them. Nothing runs until the
settings are valid: an entry that is no value of its field – text in a number field, a tuple not in Python notation –
is marked at the field, and what the settings refuse – a misspelt key, a former value of the predecessor tool – is
named in a message with the allowed values and the current name of a former one, as the notebook reports it.

**Steps.** The steps of the notebook, in its order, to tick. *Run* runs the ticked steps as one job; while it runs, the
toolbar shows the step and a button that cancels the job before its next step. The workflow keeps what its steps found
while the settings stay the same, so a later step – the export, say – can run on its own after the others, as a cell
of the notebook; a step whose earlier step has not run is skipped with a hint that names it, and other settings start
anew. The steps that write – the export, the entry in groundmeas, the Word report, the model file – are not ticked at
the start: tick them deliberately, as you would run the cell of the notebook.

**Results.** Every step that ran is listed with a sign – done, done with warnings, not applicable (its first line says
why) or broken off (with the error) – and opens to what the notebook cell shows: texts, hints (ℹ ✓ ⚠ ✗), tables in the
language of the page and figures – the interactive Plotly figures of the notebook (zoom, hover, legend) and the A4
figures of the report as images. A step is drawn when you open it, and the steps open in one run stay open for the
next; a step that broke off opens by itself. The files a step wrote are listed at its end. The RMS trend of a
measurement proposes the steady-state interval; *Take the proposal* enters it in `steady_state`.

## Results and files

The GUI writes what the notebooks write, into the same folders of the work folder: result files, tables, figures, the
explorer as HTML, the Word report, the model file and the tables of the forecast. A measurement evaluated in the GUI is
read by the campaign notebook, and the other way round. The GUI keeps nothing of its own: closing the browser tab
loses the form and the results shown, not a file.

Several browser tabs are separate sessions, each with its own work folder, language and jobs – one tab may show the
German page while another one runs an English job. The output language of tables, hints and figures follows the page.

## For developers: the test plan

`gui/TESTPLAN.md` lists every case of the GUI with the test that checks it, and `gui/tests/test_testplan.py` keeps the
plan and the tests in step. NiceGUI's simulated user checks every page and action and compares every table shown with
a run of the service layer with the same settings; browser tests with Playwright check what only a browser shows –
that every tab draws without a JavaScript error, Plotly follows the dark appearance, the report figures load, no table
covers the text below it, a narrow window keeps its width, the page is never loaded again and keeps its connection –
and compare the look with `groundinsight-gui` in the same browser.

```bash
pip install -e ".[all]" -e "./gui[test]"     # from the repository root
python -m playwright install chromium        # or GROUNDFAULT_GUI_CHROMIUM=<path of a Chromium>
cd gui && python -m pytest                   # the browser tests skip without Chromium
```

`GROUNDFAULT_GUI_GROUNDINSIGHT` names a Python with `groundinsight-gui` for the comparison of the look; without it that
test is skipped. Screenshots of the browser tests go to `gui/tests/screens/`.
