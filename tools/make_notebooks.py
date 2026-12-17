# -*- coding: utf-8 -*-
"""Generate the Jupyter notebooks of groundfault (user interface) in English or German.

Usage::

    python tools/make_notebooks.py --lang en --out notebooks/en --example
    python tools/make_notebooks.py --lang de --out <folder> [--templates-only] [--overwrite]
    python tools/make_notebooks.py --lang de --out <folder> --forecast [--forecast-only]

The evaluation notebooks, per language:

* ``evaluate_measurement.ipynb`` / ``Messung_auswerten.ipynb`` – one recording: channel roles, raw-data diagnostics,
  RMS trend, evaluation, station and earthing measurement (groundmeas), signal explorer, checks, export;
* ``evaluate_campaign.ipynb`` / ``Kampagne_auswerten.ipynb`` – a campaign: overview and consistency,
  equivalent-source method, residual current at the earthing impedance, resistive approach, stations, report
  tables and figures, entries in groundmeas.

The forecast notebooks of the optional part ``groundfault.forecast`` – only with ``--forecast`` (or
``--forecast-only``), in their own folder ``forecast/`` (German ``Prognose/``):

* ``forecast_without_fault.ipynb`` / ``Prognose_ohne_Erdschluss.ipynb`` – the estimates without an earth fault (V0
  to V3): network data, resonance of the busbar, the MV network from undisturbed recordings of the transformer node
  (angle error of the current transformers from a reference clamp, the share of the HV-driven variation per recording,
  pooled estimate), the methods side by side;
* ``network_model_forecast.ipynb`` / ``Netzmodell_Prognose.ipynb`` – the network model of a busbar from the staged
  fault tests of one or more campaigns (V4 to V7): calibration, checks between the tests, update and checks with
  recorded earth faults (node rule with coil currents), checks with other measurements (e.g. a test in the network),
  forecast of the harmonic residual current at the busbar or behind a line, model file.

The code cells are identical in both languages (English names); comments, explanations and printed texts follow
the language. ``--example`` fills the configuration for the demo campaign (``groundfault.demo.make_campaign``),
which the notebooks create on the first run (the forecast notebook adds a recorded earth fault, the notebook
without an earth fault a measuring day of undisturbed transformer recordings) – they then run without any measurement
data. Without ``--example`` the configuration contains placeholders. Unchanged reference
copies (``templates/*_DEFAULT.ipynb`` or ``Vorlagen/*_DEFAULT.ipynb``) are always written; working copies are written
only if they do not exist yet (own changes are kept) unless ``--overwrite`` is given.
"""
import argparse
import os
import re

import nbformat as nbf

NAMES = {"en": ("evaluate_measurement", "evaluate_campaign", "templates"),
         "de": ("Messung_auswerten", "Kampagne_auswerten", "Vorlagen")}
FORECAST_NAMES = {"en": ("network_model_forecast", "forecast"), "de": ("Netzmodell_Prognose", "Prognose")}
"""Forecast notebook (optional part): file name and folder per language."""
WITHOUT_FAULT_NAMES = {"en": "forecast_without_fault", "de": "Prognose_ohne_Erdschluss"}
"""Forecast notebook without an earth fault (optional part, in the folder of the forecast notebook)."""


def md(text):
    return nbf.v4.new_markdown_cell(text.strip("\n"))


def code(text):
    return nbf.v4.new_code_cell(text.strip("\n"))


def keyed(key, cell):
    """The cell with an id of its own (``<name>-<key>``) instead of a position number. Cells added after a release
    get a key, so the numbered ids of the existing cells – which a working copy shares with its reference copy – do
    not shift and updating a working copy maps every cell to its counterpart."""
    cell["id"] = "@" + key
    return cell


def setup(lang, forecast=False):
    """The first code cell of every notebook: groundfault (installed or from the source folder of a clone), the
    language, the work folder ``WS`` and the display options; ``forecast`` also imports ``groundfault.forecast``."""
    t = (lambda en, de: en if lang == "en" else de)
    return '''%matplotlib inline
import sys
from pathlib import Path

LANGUAGE = "''' + lang + '''"                ''' + t("# output language of tables, hints and figures: \"en\" | \"de\"",
                                                     "# Sprache von Tabellen, Hinweisen und Abbildungen: \"de\" | \"en\"") + '''
try:
    import groundfault as gf
except ImportError:            ''' + t("# not installed: use the source folder of a clone (…/groundfault/src)",
                                     "# nicht installiert: Quellordner eines Klons verwenden (…/groundfault/src)") + '''
    for p in [Path.cwd(), *Path.cwd().parents]:    # ./src, ./groundfault/src, ./*/groundfault/src
        try:
            candidates = [p / "src", p / "groundfault" / "src", *sorted(p.glob("*/groundfault/src"))]
        except OSError:
            candidates = [p / "src", p / "groundfault" / "src"]
        hits = [c for c in candidates if (c / "groundfault" / "__init__.py").is_file()]
        if hits:
            sys.path.insert(0, str(hits[0]))
            break
    import groundfault as gf
import numpy as np
import pandas as pd
from IPython.display import Markdown, display
from groundfault import (api, campaign, corrections, demo, diagnostics, disturbances, document, earthing,
                         equivalent_source, explorer, i18n, interactive, layout, pq, register, report, rms, sites,
                         transformer)
''' + ("from groundfault import forecast as fc\n" if forecast else "") + '''
i18n.set_language(LANGUAGE)
''' + t("# work folder = this folder or the first folder above it with a campaigns folder (\"campaigns\" or\n"
        "# \"01_Messkampagnen\"); its name gives the folder layout, without one the layout of LANGUAGE is used",
        "# Arbeitsordner = dieser Ordner oder der erste Ordner darüber mit einem Kampagnenordner („01_Messkampagnen“\n"
        "# oder „campaigns“); dessen Name gibt die Ordnerstruktur, ohne ihn gilt die Ordnerstruktur von LANGUAGE") + '''
WS = api.Workspace(Path.cwd(), LANGUAGE)
WORK_FOLDER, LAYOUT = WS.folder, WS.layout
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)
pd.set_option("display.float_format", lambda x: "%.4g" % x)
report.activate_style()        ''' + t("# notebook preview = typeface of the exported figures",
                                       "# Vorschau im Notebook = Schriftbild der exportierten Abbildungen") + '''


def show(df):
    """''' + t("Table with column names and codes in the output language.",
               "Tabelle mit Spaltennamen und Codes in der Ausgabesprache.") + '''"""
    display(i18n.localize(df))


print("groundfault %s · ''' + t("work folder", "Arbeitsordner") + ''': %s · ''' + t("layout", "Ordnerstruktur") + \
        ''': %s · ''' + t("font of the figures", "Schrift der Abbildungen") + ''': %s"
      % (gf.__version__, WORK_FOLDER, LAYOUT.language, report.used_font()))'''


# =========================================================================== single measurement
def measurement_notebook(lang: str, example: bool) -> nbf.NotebookNode:
    t = (lambda en, de: en if lang == "en" else de)
    if example:
        conf = t('''CAMPAIGN    = "2026-01-15_Demo"                     # folder in the campaigns folder
FILE        = "raw/SUB/SUB_0_10_000kHz.cfg"          # .cfg relative to the campaign folder
MEASUREMENT = None                                   # name for exports (None = file name without extension)
Z_FAULT     = 0.0                                    # additional impedance in the fault branch in Ω (substation: 0 / 2.5 / 5, station: None)
DEMO        = True                                   # create the demo campaign if missing (changes nothing outside it)

# ---------------------------------------------------------------- analysis intervals in s (read them in section 3!)
# demo substation 0 Ω – fault from 2 s to 6 s, active residual current increased from 4.6 s:
STEADY_STATE = (2.6, 4.4)   # steady-state fault – after the transient (disturbed states inside are left out)
PRE_FAULT    = (0.2, 1.8)   # operation without fault before the fault
POST_FAULT   = (7.0, 8.8)   # after the decay of the neutral displacement voltage''',
                 '''CAMPAIGN    = "2026-01-15_Demo"                     # Ordner im Kampagnenordner
FILE        = "1_Rohdaten/UW/UW_0_10_000kHz.cfg"     # .cfg relativ zum Kampagnenordner
MEASUREMENT = None                                   # Name für Exporte (None = Dateiname ohne Endung)
Z_FAULT     = 0.0                                    # Zusatzimpedanz im Fehlerzweig in Ω (UW: 0 / 2,5 / 5 – Station: None)
DEMO        = True                                   # Demo-Kampagne anlegen, falls sie fehlt (ändert nichts außerhalb)

# ---------------------------------------------------------------- Auswertebereiche in s (in Abschnitt 3 ablesen!)
# Demo-UW 0 Ω – Fehler von 2 s bis 6 s, Wattreststromerhöhung ab 4,6 s:
STEADY_STATE = (2.6, 4.4)   # stationärer Erdschluss – nach dem Einschwingen (gestörte Zustände darin werden ausgeblendet)
PRE_FAULT    = (0.2, 1.8)   # erdschlussfreier Betrieb vor dem Fehler
POST_FAULT   = (7.0, 8.8)   # nach dem Abklingen der Verlagerungsspannung''')
        rms_file = "None"
        db = '"demo_groundmeas.db"   ' + t("# demo database in the work folder (written with the demo campaign)",
                                            "# Demo-Datenbank im Arbeitsordner (mit der Demo-Kampagne angelegt)")
        pq_files = t('''["raw/PQ/SUB_PQ_export.csv"]   # demo: PQ export of the demo busbar (written with the demo campaign)''',
                     '''["1_Rohdaten/PQ/UW_PQ_Export.csv"]   # Demo: PQ-Export der Demo-Sammelschiene (mit der Demo-Kampagne angelegt)''')
    else:
        conf = t('''CAMPAIGN    = "YYYY-MM-DD_Place"                     # folder in the campaigns folder
FILE        = "raw/<site>/<file>.cfg"                 # .cfg relative to the campaign folder
MEASUREMENT = None                                    # name for exports (None = file name without extension)
Z_FAULT     = 0.0                                     # additional impedance in the fault branch in Ω (substation: 0 / 2.5 / 5, station: None)
DEMO        = False                                   # True: create the demo campaign if it does not exist yet

# ---------------------------------------------------------------- analysis intervals in s (read them in section 3!)
STEADY_STATE = None   # (t0, t1) steady-state fault – after the transient (disturbed states inside are left out)
PRE_FAULT    = None   # (t0, t1) operation without fault before the fault
POST_FAULT   = None   # (t0, t1) after the decay of the neutral displacement voltage''',
                 '''CAMPAIGN    = "JJJJ-MM-TT_Ort"                       # Ordner im Kampagnenordner
FILE        = "1_Rohdaten/<Messort>/<Datei>.cfg"      # .cfg relativ zum Kampagnenordner
MEASUREMENT = None                                    # Name für Exporte (None = Dateiname ohne Endung)
Z_FAULT     = 0.0                                     # Zusatzimpedanz im Fehlerzweig in Ω (UW: 0 / 2,5 / 5 – Station: None)
DEMO        = False                                   # True: Demo-Kampagne anlegen, falls sie noch nicht existiert

# ---------------------------------------------------------------- Auswertebereiche in s (in Abschnitt 3 ablesen!)
STEADY_STATE = None   # (t0, t1) stationärer Erdschluss – nach dem Einschwingen (gestörte Zustände darin werden ausgeblendet)
PRE_FAULT    = None   # (t0, t1) erdschlussfreier Betrieb vor dem Fehler
POST_FAULT   = None   # (t0, t1) nach dem Abklingen der Verlagerungsspannung''')
        rms_file = "None"
        db = "None   " + t("# None = the *.db in the work folder, else as groundmeas (GROUNDMEAS_DB or ~/.config/groundmeas/config.json)",
                           "# None = die *.db im Arbeitsordner, sonst wie groundmeas (GROUNDMEAS_DB bzw. ~/.config/groundmeas/config.json)")
        pq_files = t('''None    # export(s) of a PQ instrument at the busbar, e.g. ["…/Export.csv"] (relative to the campaign folder or absolute; None = no scaling)''',
                     '''None    # Export(e) eines PQ-Messgeräts an der Sammelschiene, z. B. ["…/Export.csv"] (relativ zum Kampagnenordner oder absolut; None = keine Skalierung)''')
    notes = "notes/corrections.csv" if lang == "en" else "0_Notizen/Korrekturen.csv"
    cells = [
        md(t('''
# Staged earth-fault test – evaluate one measurement

Evaluation of one COMTRADE recording of a staged earth-fault test in a compensated (resonant-earthed) network. All
computations are in the package **`groundfault`** – the notebook is only the user interface. Reference copy:
`templates/evaluate_measurement_DEFAULT.ipynb`.

**Procedure**
1. **Configuration** – campaign, file, additional impedance; your limits, margins and factors (groundfault has none).
   Leave the analysis intervals empty at first.
2. **Open the file** – check the channel roles and the raw-data diagnostics.
3. **RMS trend** – read the times of the *steady-state fault*, *pre-fault* and *post-fault* intervals, enter them in
   section 1 and run the notebook again (*Run All*). groundfault proposes the undisturbed part of the fault as the
   steady state. Of all undisturbed 200-ms windows in the steady-state interval the window with the **largest**
   residual current is assessed – an active residual current increase or a network change (a section trips) inside
   the interval is detected and left out.
4. **Evaluation** – assessment quantities with your measurement-uncertainty margins, angle method, plausibility checks, voltages
   before/during/after the fault, station and transformer if measured. At a **station**: earth potential rise and
   touch voltage per frequency (direct and fault-related), PEN currents and current into the LV network (Z_E,LV),
   comparison with the **earthing measurement from groundmeas** and **reduction factor**.
5. **Signal explorer** – look at all channels: RMS value over time with harmonics/THD on hover, instantaneous values
   and spectrum of a freely chosen excerpt (check that the numbers match the curves).
6. **Checks** (optional) – mains frequency, spectra per window, comparison with the RMS values of the recorder,
   resonance curve.
7. **Export** – result file (input of `evaluate_campaign.ipynb`), tables (CSV/XLSX/DOCX/Markdown), figures
   (PDF/SVG/PNG, without titles, A4 type area) and the signal explorer as an HTML file; entry in groundmeas.
''', '''
# Erdschlussmessung auswerten – Einzelmessung

Auswertung einer COMTRADE-Aufzeichnung eines Erdschlussversuchs im kompensierten Netz. Alle Berechnungen stecken im
Paket **`groundfault`** – das Notebook ist nur die Bedienoberfläche. Ausgangsfassung:
`Vorlagen/Messung_auswerten_DEFAULT.ipynb`.

**Ablauf**
1. **Konfiguration** – Kampagne, Datei, Zusatzimpedanz; eigene Grenzwerte, Zuschläge und Faktoren (groundfault hat
   keine). Auswertebereiche zunächst leer lassen.
2. **Datei öffnen** – Kanalrollen und Rohdaten-Diagnose prüfen.
3. **Effektivwertverlauf** – Zeiten für *stationären Fehler*, *Vorfehler* und *Nachfehler* ablesen
   und in Abschnitt 1 eintragen, dann das Notebook erneut ausführen (*Run All*). groundfault schlägt den ungestörten
   Teil des Fehlers als stationären Bereich vor. Aus allen ungestörten 200-ms-Fenstern im stationären Bereich wird
   das Fenster mit dem **größten** Erdschlussreststrom bewertet – eine Wattreststromerhöhung oder eine Netzänderung
   (ein Netzabschnitt löst aus) im Bereich wird erkannt und ausgeblendet.
4. **Auswertung** – Bewertungsgrößen mit den eigenen Messunsicherheitszuschlägen, Winkelverfahren, Plausibilitätsprüfungen, Spannungen
   vor/im/nach dem Fehler, ggf. Station und Trafo. An einer **Station**: Erdungs- und Berührungsspannung je Frequenz
   (direkt und fehlerbedingt), PEN-Ströme und Strom ins Ortsnetz (Z_E,Ortsnetz), Vergleich mit der
   **Erdungsmessung aus groundmeas** und **Reduktionsfaktor**.
5. **Signal-Explorer** – alle Kanäle ansehen: Effektivwert über der Zeit mit Harmonischen/THD im Mouse-over,
   Momentanwerte und Spektrum eines frei wählbaren Ausschnitts (prüfen, ob die Zahlen zur Kurve passen).
6. **Kontrollen** (optional) – Netzfrequenz, Spektren je Fenster, Vergleich mit den RMS-Werten des Messgeräts, V-Kurve.
7. **Export** – Ergebnisdatei (Grundlage für `Kampagne_auswerten.ipynb`), Tabellen (CSV/XLSX/DOCX/Markdown),
   Abbildungen (PDF/SVG/PNG, ohne Titel, A4-Satzspiegel) und der Signal-Explorer als HTML-Datei; Eintrag in groundmeas.
''')),
        code(setup(lang)),
        md(t("## 1 · Configuration", "## 1 · Konfiguration")),
        code(t("# ---------------------------------------------------------------- measurement\n",
               "# ---------------------------------------------------------------- Messung\n") + conf + t('''

# ---------------------------------------------------------------- limits, margins and factors – defined by you
# groundfault contains no limits or safety factors: take them from the operator's specification or the applicable
# standard. Not set (the values below), the parts that need them are skipped with a note.
LIMITS            = ()      # limits of the residual current in A, e.g. (I_1, I_2): extrapolation of the station voltages
U_TP              = None    # permissible touch voltage U_Tp in V (relevance of the reduction factor)
F_FACTOR          = None    # factor F of the permissible earth potential rise F·U_Tp
REFERENCE_CURRENT = None    # reference current in A for the reduction factor (None = the largest of LIMITS)
UNCERTAINTY_I     = 0.0     # measurement-uncertainty margin m_I of currents as a fraction: I·(1 + m_I) (0.0 = none)
UNCERTAINTY_U     = 0.0     # measurement-uncertainty margin m_U of voltages as a fraction: U·(1 − m_U) (0.0 = none)
PQ_SAFETY_FACTOR  = 1.0     # factor on the 95 % quantile of a PQ measurement (1.0 = none)
PQ_FACTORS        = None    # factor on the quantile by the duration of the PQ measurement {minimum days: factor} (None = PQ_SAFETY_FACTOR)
R_TYPICAL         = None    # range (low, high) of the reduction factor at 50 Hz you expect, e.g. from your experience
# (LIMITS, U_TP, F_FACTOR, UNCERTAINTY_I/_U and PQ_SAFETY_FACTOR become the settings ires_limits, u_tp, f_factor,
#  uncertainty_I/_U and pq_safety_factor and are stored in the result file)

# ---------------------------------------------------------------- power-quality (PQ) measurement of the busbar
# With PQ_FILES the quantiles of the PQ measurement scale the harmonic content in section 4: every order of the
# positive or negative sequence (5, 7, 11, 13 …) with its own quantile (largest loop per 10-min interval – largest phase
# for an export with line-to-earth values only), without one
# with the quantile of the THD (largest line-to-line loop); the zero sequence (3, 9, 15 …) and the even orders stay as
# measured (table harmonic_scaling, rows IH_zero, IH_even, IH_other, IH_scaled and IRMS_forecast).
PQ_FILES          = ''' + pq_files + '''
PQ_TIMEZONE       = None    # time zone of the instrument clock, e.g. "Europe/Berlin" (None = time stamps as exported)
PQ_QUANTILE       = 0.95    # quantile of the 10-min values

# ---------------------------------------------------------------- evaluation parameters
SETTINGS = gf.Settings(
    T_win=0.200,                 # window length in s (step = window length)
    harmonics=(1, 3, 5, 7),      # orders of the assessment quantities
    dc="highpass",               # DC component: zero-phase high-pass (dc_cutoff_hz=5.0), then the mean per window (default) | "median": per window only
    uncertainty_I=UNCERTAINTY_I,  # increases currents
    uncertainty_U=UNCERTAINTY_U,  # decreases voltages
    u_thd95_percent=None,        # 95 % quantile of the THD (line-to-line) of a PQ measurement in % (None = no scaling; with PQ_FILES from the measurement)
    pq_safety_factor=PQ_SAFETY_FACTOR,
    correct_polarity=True,       # Iw < 0 → rotate the current phasors by 180° (clamp reversed)
    exclude_disturbances=True,   # active residual current increase and network change are not the reference
    transformer_sign=None,       # transformer currents: None = polarity from the upstream impedance, +1 as measured, -1 reversed
    ires_limits=LIMITS, u_tp=U_TP, f_factor=F_FACTOR,
)

# ---------------------------------------------------------------- channels (only if needed)
# Permanent corrections of the campaign (wrong CT ratio, clamp around one of several conductors, polarity, channel
# to be ignored, main channel) belong in ''' + notes + ''' of the campaign –
# they are applied automatically and documented in the result. Here only settings for this run:
APPLY_CORRECTIONS = True
ROLE_OVERRIDES = {}      # e.g. {"ISp22": None} = ignore the channel, {"U1": "u_l1e"} = fix the role
MAIN_CHANNEL   = {}      # e.g. {"i_res": "IF2"} (default: IF before IF1 before IFr with the largest range)
ALIGNMENT      = None    # time offset between subsystems, e.g. dict(roles=["u_l1e", "u_l2e", "u_l3e"], dt_s=1.5)
FS_OVERRIDE    = None    # force the sampling rate (only for a defective time base, see the diagnostics)

# ---------------------------------------------------------------- checks and export
RMS_FILE         = ''' + rms_file + '''      # RMS export of the recorder (check), e.g. "raw/<site>/<file>_10_000Hz.cfg"
V_CURVE          = False   # fundamental trend / resonance curve (coil adjustment during the fault)
SHOW_ENVELOPE    = False   # also the envelope of the instantaneous values of the whole recording (interactive)
EXPORT_FORMATS   = ("pdf", "svg", "png")
RECORD_INTERVALS = True    # document the chosen intervals in the register of the work folder (not with DEMO = True)

# ---------------------------------------------------------------- signal explorer and earthing measurement (station)
SIGNAL_EXPLORER  = True    # section 5: look at all channels (hover with RMS value, harmonics, THD)
EXPLORER_HTML    = True    # also export the explorer as an HTML file (opens in a browser without Python)
GROUNDMEAS_DB    = ''' + db + '''
GROUNDMEAS_LOCATION = None       # location in groundmeas; None = from the sites file of the campaign or the folder name
GROUNDMEAS_MEASUREMENTS = None   # comparison: ids of the measurements in groundmeas, e.g. [3, 21]; None = all of the location
GROUNDMEAS_EXPORT = False        # True: enter as "staged_fault_test" (after a backup copy); "replace": renew the own entry
GROUNDMEAS_UNCERTAIN = "mark"    # uncertain fault-related values: "mark" (with a remark) | "omit"
GROUNDMEAS_UNITS = "suitable"    # "suitable": readable per quantity (mV, mA …; groundmeas ≥ 1.6.1) | "base": V and A
GROUNDMEAS_DESCRIPTION = ""      # optional text before the automatic description, e.g. "20 to 0.4 kV, compensated"
GROUNDMEAS_TIMEZONE = None       # time zone of the recorder clock if it is not UTC, e.g. "Europe/Berlin"
GROUNDMEAS_TIMESTAMP = None      # only for a wrongly set recorder clock: start of the recording in UTC "YYYY-MM-DD hh:mm:ss"''',
                                                                                       '''

# ---------------------------------------------------------------- Grenzwerte, Zuschläge und Faktoren – selbst festlegen
# groundfault enthält keine Grenzwerte oder Sicherheitsfaktoren: aus der Vorgabe des Netzbetreibers bzw. der geltenden
# Norm übernehmen. Nicht gesetzt (die Werte unten), werden die Teile, die sie brauchen, mit einem Hinweis übersprungen.
LIMITS            = ()      # Grenzwerte des Reststroms in A, z. B. (I_1, I_2): Hochrechnung der Stationsspannungen
U_TP              = None    # zulässige Berührungsspannung U_Tp in V (Bewertungsrelevanz des Reduktionsfaktors)
F_FACTOR          = None    # Faktor F der zulässigen Erdungsspannung F·U_Tp
REFERENCE_CURRENT = None    # Bezugsstrom in A für den Reduktionsfaktor (None = größter Wert von LIMITS)
UNCERTAINTY_I     = 0.0     # Messunsicherheitszuschlag m_I der Ströme als Anteil: I·(1 + m_I) (0.0 = keiner)
UNCERTAINTY_U     = 0.0     # Messunsicherheitszuschlag m_U der Spannungen als Anteil: U·(1 − m_U) (0.0 = keiner)
PQ_SAFETY_FACTOR  = 1.0     # Faktor auf das 95-%-Quantil einer PQ-Messung (1.0 = keiner)
PQ_FACTORS        = None    # Faktor auf das Quantil nach Dauer der PQ-Messung {Mindesttage: Faktor} (None = PQ_SAFETY_FACTOR)
R_TYPICAL         = None    # erwarteter Bereich (unten, oben) des Reduktionsfaktors bei 50 Hz, z. B. aus Erfahrung
# (LIMITS, U_TP, F_FACTOR, UNCERTAINTY_I/_U und PQ_SAFETY_FACTOR werden zu den Einstellungen ires_limits, u_tp,
#  f_factor, uncertainty_I/_U und pq_safety_factor und in der Ergebnisdatei gespeichert)

# ---------------------------------------------------------------- Netzqualitätsmessung (PQ) der Sammelschiene
# Mit PQ_FILES skalieren die Quantile der PQ-Messung den Oberschwingungsanteil in Abschnitt 4: jede Ordnung des Mit-
# oder Gegensystems (5, 7, 11, 13 …) mit ihrem eigenen Quantil (größte Leiter-Leiter-Spannung je 10-min-Intervall –
# größter Leiter bei einem Export nur mit Leiter-Erde-Werten), ohne eines mit dem
# Quantil des THD (größte Leiter-Leiter-Schleife); Nullsystem (3, 9, 15 …) und gerade Ordnungen bleiben wie gemessen
# (Tabelle harmonic_scaling, Zeilen IH_null, IH_gerade, IH_sonstige, IH_skaliert und IRMS_prognose).
PQ_FILES          = ''' + pq_files + '''
PQ_TIMEZONE       = None    # Zeitzone der Geräteuhr, z. B. "Europe/Berlin" (None = Zeitstempel wie exportiert)
PQ_QUANTILE       = 0.95    # Quantil der 10-min-Werte

# ---------------------------------------------------------------- Auswerteparameter
SETTINGS = gf.Settings(
    T_win=0.200,                 # Fensterlänge in s (Schrittweite = Fensterlänge)
    harmonics=(1, 3, 5, 7),      # Ordnungen der Bewertungsgrößen
    dc="highpass",               # Gleichanteil: phasenfreier Hochpass (dc_cutoff_hz=5.0), dann Mittelwert je Fenster (Standard) | "median": nur je Fenster
    uncertainty_I=UNCERTAINTY_I,  # vergrößert die Ströme
    uncertainty_U=UNCERTAINTY_U,  # verkleinert die Spannungen
    u_thd95_percent=None,        # 95-%-Quantil des THD (L-L) einer PQ-Messung in % (None = keine Skalierung; mit PQ_FILES aus der Messung)
    pq_safety_factor=PQ_SAFETY_FACTOR,
    correct_polarity=True,       # Iw < 0 → Stromzeiger um 180° drehen (verpolte Zange)
    exclude_disturbances=True,   # Wattreststromerhöhung und Netzänderung nicht als Referenz verwenden
    transformer_sign=None,       # Trafoströme: None = Polarität aus der Vorimpedanz, +1 wie gemessen, -1 umgekehrt
    ires_limits=LIMITS, u_tp=U_TP, f_factor=F_FACTOR,
)

# ---------------------------------------------------------------- Kanäle (nur bei Bedarf)
# Dauerhafte Korrekturen der Kampagne (falsche Wandlerübersetzung, Zange nur auf einem von mehreren Leitern,
# Polarität, Kanal ignorieren, Hauptkanal) gehören in ''' + notes + ''' der Kampagne –
# sie werden automatisch angewendet und im Ergebnis dokumentiert. Hier nur Einstellungen für diesen Lauf:
APPLY_CORRECTIONS = True
ROLE_OVERRIDES = {}      # z. B. {"ISp22": None} = Kanal ignorieren, {"U1": "u_l1e"} = Rolle festlegen
MAIN_CHANNEL   = {}      # z. B. {"i_res": "IF2"} (Standard: IF vor IF1 vor IFr mit größtem Messbereich)
ALIGNMENT      = None    # Zeitversatz zwischen Subsystemen, z. B. dict(roles=["u_l1e", "u_l2e", "u_l3e"], dt_s=1.5)
FS_OVERRIDE    = None    # Abtastrate erzwingen (nur bei defekter Zeitbasis, siehe Diagnose)

# ---------------------------------------------------------------- Kontrollen & Export
RMS_FILE         = ''' + rms_file + '''      # RMS-Export des Messgeräts (Kontrolle), z. B. "1_Rohdaten/<Messort>/<Datei>_10_000Hz.cfg"
V_CURVE          = False   # Grundschwingungsverlauf/V-Kurve (Spulenverstellung während des Fehlers)
SHOW_ENVELOPE    = False   # zusätzlich Momentanwert-Hüllkurve der ganzen Aufzeichnung (interaktiv)
EXPORT_FORMATS   = ("pdf", "svg", "png")
RECORD_INTERVALS = True    # gewählte Bereiche im Messregister des Arbeitsordners dokumentieren (nicht mit DEMO = True)

# ---------------------------------------------------------------- Signal-Explorer und Erdungsmessung (Station)
SIGNAL_EXPLORER  = True    # Abschnitt 5: alle Kanäle ansehen (Mouse-over mit Effektivwert, Harmonischen, THD)
EXPLORER_HTML    = True    # Explorer zusätzlich als HTML-Datei exportieren (ohne Python im Browser zu öffnen)
GROUNDMEAS_DB    = ''' + db + '''
GROUNDMEAS_LOCATION = None       # Ort in groundmeas; None = aus der Messorte-Datei der Kampagne bzw. dem Ordnernamen
GROUNDMEAS_MEASUREMENTS = None   # Vergleich: IDs der Messungen in groundmeas, z. B. [3, 21]; None = alle des Ortes
GROUNDMEAS_EXPORT = False        # True: als „staged_fault_test“ eintragen (nach Sicherungskopie); "replace": eigenen Eintrag erneuern
GROUNDMEAS_UNCERTAIN = "mark"    # unsichere fehlerbedingte Werte: "mark" (mit Vermerk) | "omit" (weglassen)
GROUNDMEAS_UNITS = "suitable"    # "suitable": je Größe gut lesbar (mV, mA …; groundmeas ≥ 1.6.1) | "base": V und A
GROUNDMEAS_DESCRIPTION = ""      # optional, vor der automatischen Beschreibung, z. B. "20 to 0.4 kV, compensated"
GROUNDMEAS_TIMEZONE = None       # Zeitzone der Geräteuhr, falls nicht UTC, z. B. "Europe/Berlin"
GROUNDMEAS_TIMESTAMP = None      # nur bei falsch gestellter Geräteuhr: Beginn der Aufzeichnung in UTC "JJJJ-MM-TT hh:mm:ss"''')),
        md(t('''
## 2 · Open the file, channel roles, raw-data diagnostics

Check: Are all roles detected correctly (line-to-earth voltages, fault current, coils, station)? Is the right
**main channel** of the fault current marked (✓)? Does the diagnosis report saturation, flat channels, a deviating
time base or a time offset between voltage and current channels? The corrections of the campaign are applied here
and shown as a table.
''', '''
## 2 · Datei öffnen, Kanalrollen, Rohdaten-Diagnose

Prüfen: Sind alle Rollen richtig erkannt (Leiter-Erde-Spannungen, Fehlerstrom, Spulen, Station)? Ist der
richtige **Hauptkanal** des Fehlerstroms markiert (✓)? Meldet die Diagnose Sättigung, flache Kanäle, eine
abweichende Zeitbasis oder einen Zeitversatz zwischen Spannungs- und Stromkanälen?
Die Korrekturen der Kampagne werden hier angewendet und als Tabelle angezeigt.
''')),
        code(t("# the settings of section 1 – after a change, run the notebook again from here",
               "# die Einstellungen aus Abschnitt 1 – nach einer Änderung das Notebook ab hier neu ausführen") + '''
M = api.Measurement(WS, api.MeasurementSettings.from_variables(globals()))
api.show(M.step("open"))
rec, roles, CAMPAIGN_FOLDER = M.rec, M.roles, M.campaign_folder   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t('''
## 3 · RMS trend – read the analysis intervals

Moving true RMS value (20-ms windows, DC removed per window). Read the times with zoom and range slider:
**steady state** = after the transient; **pre-fault** and **post-fault** = operation without fault (after the decay of
the neutral displacement voltage). Entered intervals are shaded.

groundfault searches the whole fault for **disturbed states** – an active residual current increase (Iw rises
abruptly for a few seconds) and a network change (a section trips or is switched: Iv and thus the fundamental
component and the RMS value change abruptly) – shades them red and proposes the undisturbed part as `STEADY_STATE`:
the first undisturbed range of at least 1 s after the fault state has **settled** (RMS value, Iw, Iv and the even
harmonics – after a metallic fault this may take seconds; the text names it). Inside `STEADY_STATE` they are left out
automatically (`exclude_disturbances` in section 1); a coil adjustment is no disturbance. A transformer recording without a fault-current channel is scanned with the fault current estimated from
the negative-sequence current of the transformer; enter a pre-fault interval for it in the evaluation as well.
''', '''
## 3 · Effektivwertverlauf – Auswertebereiche ablesen

Gleitender Echt-Effektivwert (20-ms-Fenster, DC je Fenster entfernt). Mit Zoom/Range-Slider die Zeiten ablesen:
**stationär** = nach dem Einschwingen; **Vorfehler** und **Nachfehler** = erdschlussfreier Betrieb (nach dem Abklingen
der Verlagerungsspannung). Eingetragene Bereiche werden farbig hinterlegt.

groundfault durchsucht den ganzen Fehler nach **gestörten Zuständen** – Wattreststromerhöhung (Iw steigt für einige
Sekunden sprunghaft) und Netzänderung (ein Netzabschnitt löst aus oder wird umgeschaltet: Iv und damit
Grundschwingung und Effektivwert ändern sich sprunghaft) –, hinterlegt sie rot und schlägt den ungestörten Teil als
`STEADY_STATE` vor: den ersten ungestörten Bereich von mindestens 1 s, nachdem der Fehlerzustand **eingeschwungen** ist
(Effektivwert, Iw, Iv und die geraden Harmonischen – nach einem satten Fehler kann das Sekunden dauern; der Text nennt
es). Innerhalb von `STEADY_STATE` werden sie automatisch ausgeblendet (`exclude_disturbances` in Abschnitt 1); eine
Spulenverstellung ist keine Störung. Eine Trafoaufzeichnung ohne Fehlerstromkanal wird mit dem aus
dem Gegenstrom des Trafos geschätzten Fehlerstrom durchsucht; dafür in der Auswertung auch einen Vorfehlerbereich
eintragen.
''')),
        code('''api.show(M.step("rms_trend"))
SCAN = M.scan                          ''' + t("# disturbed states in the whole fault, suggestion", "# gestörte Zustände im ganzen Fehler, Vorschlag")),
        md(t("## 4 · Evaluation", "## 4 · Auswertung")),
        keyed("pq-scaling", code('''api.show(M.step("pq"))
PQ = M.pq                              ''' + t("# scales the harmonic content of the evaluation (a valid PQ measurement)", "# skaliert den Oberschwingungsgehalt der Auswertung (gültige PQ-Messung)"))),
        code('''api.show(M.step("evaluate"))
res = M.res                            ''' + t("# the result: tables, values, summary", "# das Ergebnis: Tabellen, Werte, Zusammenfassung")),
        md(t("### Voltages before, during and after the fault", "### Spannungen vor, im und nach dem Fehler")),
        code('''api.show(M.step("voltages"))'''),
        md(t("### Fault current – harmonics per window and statistics over the steady-state interval",
             "### Fehlerstrom – Harmonische je Fenster und Statistik über den stationären Bereich")),
        code('''api.show(M.step("fault_current"))'''),
        md(t("### Station (earth potential rise, touch voltage, shield current) – if measured",
             "### Station (Erdungs-/Berührungsspannung, Schirmstrom) – falls gemessen")),
        code('''api.show(M.step("station"))'''),
        md(t('''
### Station: earth potential rise and touch voltage per frequency

Per probe and harmonic (I_F ≥ 1 % of the fundamental): **direct** = voltage/fault current during the fault, as
measured; **fault-related** = only the part caused by the fault current. Before the fault there is often already a
voltage at the station (**background**, e.g. currents from the LV network) – it is subtracted with three methods:
time reference at the fault inception, time reference at the fault clearance and (if measured) reference to the
line-to-line voltage.

**How reliable is the fault-related part?** `method_spread_pct` shows how well the methods agree. `uncertainty_pct`
estimates how much the background can distort the result: a fluctuating background (null test in the fault-free
intervals) and – without a voltage measurement – the frequency reference through the fault current, each × background
/ fault-related part. If one of them exceeds 20 %, `uncertain` is True and the figures show the value as **⊗** –
typical at 150 Hz, where the background is often larger than the fault-related part. The **touch voltage** comes from
the 1-m probe (U1m, UE1 …) or – as an approximation – from the shortest probe up to 5 m (see the role table in
section 2). For the comparison with the earthing measurement the fault-related part counts.

**PEN currents and LV network** (if `IPEN_v`/`IPEN_n` are measured): the same superposition separates the load
unbalance of the PEN current (present before the fault) from the fault-related current into the LV network I_LV.
`IPEN_v` (sum of the LV feeders, before the transformer star point) and `IPEN_n` (to the main earthing busbar) must
carry the same fault-related current (Kirchhoff's current law – the current of the transformer star point does not
change). **Z_E,LV = ΔU_E/I_LV** per frequency and as an RMS value – for every earth-potential probe and for the
**probe maximum** (`channel` = `max(UE)`, column `probe`): per frequency the highest voltage of all probes against the
station earth, as RMS value the probe with the highest RMS value. Potentials spread differently; each probe measures
at most the full earth potential rise. **Parallel check** (`parallel_check`): the LV network is a branch of the total
earthing, so |Z_E,LV| ≥ |r·Z_E| = |max(U_E)/I_F| (equivalent to |I_LV| ≤ |I_F|) at every frequency; with a shield
current also against the earth current I_E = I_F − I_S (`earth_current_check`). Violated only if the deviation exceeds
the measurement uncertainty. The comparison with the earthing measurement follows in the next section.
''', '''
### Station: Erdungs- und Berührungsspannung je Frequenz

Je Sonde und Harmonische (I_F ≥ 1 % der Grundschwingung): **direkt** = Spannung/Fehlerstrom im Fehler, wie gemessen;
**fehlerbedingt** = nur der vom Fehlerstrom verursachte Anteil. Vor dem Fehler liegt an der Station oft schon eine
Spannung an (**Grundlast**, z. B. Ströme aus dem NS-Netz) – sie wird mit drei Verfahren abgezogen: Zeitbezug am
Fehlereintritt, Zeitbezug am Fehlerende und (falls gemessen) Bezug auf die Leiter-Leiter-Spannung.

**Wie verlässlich ist der fehlerbedingte Anteil?** `Streuung_Verfahren_proz` zeigt, wie gut die Verfahren
übereinstimmen. `Unsicherheit_proz` schätzt, wie stark die Grundlast das Ergebnis verfälschen kann: schwankende
Grundlast (Nulltest in den fehlerfreien Abschnitten) und – ohne Spannungsmessung – der Frequenzbezug über den
Fehlerstrom, jeweils × Grundlast/fehlerbedingter Anteil. Liegt eines davon über 20 %, steht in `unsicher` „True“ und
die Abbildungen zeigen den Wert als **⊗** – typisch bei 150 Hz, wo die Grundlast oft größer ist als der
fehlerbedingte Anteil. Die **Berührungsspannung** stammt von der 1-m-Sonde (U1m, UE1 …) oder – Näherung – von
der kürzesten Sonde bis 5 m (siehe Rollentabelle in Abschnitt 2). Für den Vergleich mit der Erdungsmessung gilt der
fehlerbedingte Anteil.

**PEN-Ströme und Ortsnetz** (falls `IPEN_v`/`IPEN_n` gemessen): Dieselbe Überlagerung trennt beim PEN-Strom die
Unsymmetrie der Last (schon vor dem Fehler vorhanden) vom fehlerbedingten Strom ins Ortsnetz I_ON. `IPEN_v` (Summe der
NS-Abgänge, vor dem Trafoknoten) und `IPEN_n` (zur Haupterdungsschiene) müssen denselben fehlerbedingten Strom führen
(Knotenregel – der Strom des Trafosternpunkts ändert sich nicht). **Z_E,Ortsnetz = ΔU_E/I_ON** je Frequenz und als
Effektivwert – für jede Erdungsspannungssonde und für das **Sondenmaximum** (`Kanal` = `max(UE)`, Spalte `Sonde`): je
Frequenz die höchste Spannung aller Sonden gegen die Stationserde, effektiv die Sonde mit dem höchsten Effektivwert.
Die Potentiale breiten sich unterschiedlich aus; jede Sonde misst höchstens die volle Erdungsspannung.
**Prüfung Parallelschaltung** (`Pruefung_Parallelschaltung`): Das Ortsnetz ist ein Zweig der Gesamterdung, also
|Z_E,Ortsnetz| ≥ |r·Z_E| = |max(U_E)/I_F| (gleichbedeutend |I_ON| ≤ |I_F|), bei jeder Frequenz; mit
Schirmstrom zusätzlich gegen den Erdungsstrom I_E = I_F − I_S (`Pruefung_Erdungsstrom`). Verletzt erst, wenn die
Abweichung größer ist als die Messunsicherheit. Der Vergleich mit der Erdungsmessung folgt im nächsten Abschnitt.
''')),
        code('''api.show(M.step("station_frequency"))'''),
        md(t('''
### Station: comparison with the earthing measurement (groundmeas)

The earthing measurements (current injection) are kept in a **groundmeas database**, which is only **read** here.
The location comes from the sites file of the campaign, otherwise from the folder name (typing errors are tolerated)
– if needed set `GROUNDMEAS_LOCATION` or `GROUNDMEAS_MEASUREMENTS` in section 1. Compared is the **voltage per ampere**
(V/A = Ω) at the same frequency: injection (probe at a comparable distance) ↔ fault-related part of the fault test.
For the earth potential rise the fault test gives **r·Z_E** = U_E/I_F – the earthing impedance times the reduction
factor, because only the earth current I_E = r·I_F flows into the earthing system (the rest returns through cable
shields) – while the earthing measurement gives Z_E itself. At a remote probe their ratio is the effective
**reduction factor**. Add probe distances that are not in the channel name (`UEr`, `UE`) to the corrections file (column
`distance_m`). The entry of this measurement in groundmeas follows in section 7.

**Reduction factor** r = r·Z_E (fault test) / Z_E (earthing measurement), magnitudes only: per harmonic – shown
over the frequency like the impedances, with the span of the superposition methods and the trend r ∝ f^b – and as an
RMS value over all harmonics (weighted with the fault current); for comparison the RMS value from the measured
RMS values (with background, earthing impedance at 50 Hz) and – if measured – the cross-check from the shield
current. Decisive is the **probe maximum** of the fault test (`max(UE)`: highest voltage of all probes) against the
farthest probe of the earthing measurement; in addition each probe against the probe at a comparable distance. If the
earthing measurement lacks a frequency, it is interpolated between the neighbouring frequencies (never extrapolated).
**Classification:** r at 50 Hz against the range you expect (`R_TYPICAL` in section 1, e.g. from your experience
with comparable installations – groundfault has no default range); r should fall with the frequency (inductive
coupling of the return conductors, f → ∞: r → 0). Much smaller values indicate too high a value of the earthing
measurement (methodological error of the fall-of-potential method) or further return paths.
**Relevance for the assessment:** for small impedances relative deviations look large – the voltage decides. Both
impedances are converted to the reference current (`REFERENCE_CURRENT`, otherwise the largest of `LIMITS`) and the
deviation is related to F·U_Tp (`F_FACTOR`, `U_TP`): `assessment_relevance` "negligible" (< 10 %), "unchanged" (both
on the same side of F·U_Tp) or "relevant". Without these values of yours the relevance is not determined.
**LV network ↔ earthing measurement:** as a parallel branch Z_E,LV should also exceed Z_E of the earthing measurement
(`injection_comparison`). If it is smaller while the check against the fault test is satisfied, the earthing
measurement probably measures too much – a finding, not an error of the LV-network evaluation.
''', '''
### Station: Vergleich mit der Erdungsmessung (groundmeas)

Die Erdungsmessungen (Strom-Einspeisung) liegen in der **groundmeas-Datenbank**. Sie wird hier nur **gelesen**.
Der Ort kommt aus der Messorte-Datei der Kampagne, sonst aus dem Ordnernamen (Tippfehler werden erkannt) – bei Bedarf
`GROUNDMEAS_LOCATION` bzw. `GROUNDMEAS_MEASUREMENTS` in Abschnitt 1 setzen. Verglichen wird **Spannung je Ampere**
(V/A = Ω) bei derselben Frequenz: Einspeisung (Sonde in vergleichbarem Abstand) ↔ fehlerbedingter Anteil im
Erdschluss. Für die Erdungsspannung liefert der Erdschluss **r·Z_E** = U_E/I_F – die Erdungsimpedanz mal den
Reduktionsfaktor, denn nur der Erdungsstrom I_E = r·I_F fließt in die Erdungsanlage (der Rest über die Kabelschirme
zurück) –, die Erdungsmessung dagegen Z_E selbst. An einer fernen Sonde ist ihr Verhältnis der wirksame
**Reduktionsfaktor**. Sondenabstände, die nicht im Kanalnamen stehen (`UEr`, `UE`), in der Korrekturen-Datei
(Spalte `Abstand_m`) nachtragen. Der Eintrag dieser Messung in groundmeas folgt in Abschnitt 7.

**Reduktionsfaktor** r = r·Z_E (Erdschluss) / Z_E (Erdungsmessung), nur Beträge: je Harmonische – über der Frequenz
dargestellt wie die Impedanzen, mit der Spanne der Überlagerungsverfahren und dem Verlauf r ∝ f^b – und als
Effektivwert über alle Harmonischen (gewichtet mit dem Fehlerstrom); zum Vergleich der Effektivwert aus den
gemessenen Effektivwerten (mit Grundlast, Erdungsimpedanz bei 50 Hz) und – falls gemessen – die Gegenprobe aus dem
Schirmstrom. Maßgeblich ist das **Sondenmaximum** des Erdschlusses (`max(UE)`: höchste Spannung aller Sonden) gegen die
fernste Sonde der Erdungsmessung; dazu jede Sonde gegen die Sonde mit vergleichbarem Abstand. Fehlt die Erdungsmessung
bei einer Frequenz, wird zwischen den Nachbarfrequenzen interpoliert (nie extrapoliert).
**Einordnung:** r bei 50 Hz gegen den Bereich, den Sie erwarten (`R_TYPICAL` in Abschnitt 1, z. B. aus eigener
Erfahrung mit vergleichbaren Anlagen – groundfault hat keinen vorgegebenen Bereich); mit steigender Frequenz sollte r
fallen (induktive Kopplung der Rückleiter, f → ∞: r → 0). Deutlich kleinere Werte deuten auf einen zu hohen Messwert
der Erdungsmessung (methodischer Fehler des Strom-Spannungs-Verfahrens) oder weitere Rückleiter.
**Bedeutung für die Bewertung:** Bei kleinen Impedanzen wirken relative Abweichungen groß – entscheidend ist die
Spannung. Beide Impedanzen werden auf den Bezugsstrom (`REFERENCE_CURRENT`, sonst der größte Wert von `LIMITS`)
umgerechnet und die Abweichung auf F·U_Tp (`F_FACTOR`, `U_TP`) bezogen: `Bewertungsrelevanz` „vernachlässigbar“
(< 10 %), „Bewertung unverändert“ (beide auf derselben Seite von F·U_Tp) oder „bewertungsrelevant“. Ohne diese
eigenen Werte wird die Bewertungsrelevanz nicht bestimmt.
**Ortsnetz ↔ Erdungsmessung:** Als Parallelzweig sollte Z_E,Ortsnetz auch über Z_E der Erdungsmessung liegen
(`Vergleich_Erdungsmessung`). Ist es kleiner, die Prüfung gegen den Erdschluss aber erfüllt, misst die Erdungsmessung
vermutlich zu viel – ein Befund, kein Fehler der Ortsnetzauswertung.
''')),
        code('''api.show(M.step("earthing"))
COMPARISON, RATIO, RF, RF_EFF = M.comparison, M.ratio, M.reduction, M.reduction_eff   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        keyed("transformer-node-text", md(t('''
### Transformer node: power and impedance per harmonic before, during and after the fault

With the three line currents of the HV/MV transformer (`I1` … `I3`, `IL1` … `IL3`) and the busbar voltages, the
harmonic sources of the whole network – bundled at the transformer – can be followed through the fault. The states
are the pre-fault interval, the undisturbed windows of `STEADY_STATE` and the post-fault interval. Without a
fault-current channel the fault current for the detection of disturbed states (active residual current increase,
network change) is estimated from the change of the negative-sequence current of the transformer (3·ΔI₂).

* **Power per order** (sum of the sequences, consumer reference arrow system: P > 0 flows from the HV into the MV
  network). P_m < 0 means that the MV network as a whole feeds this harmonic into the HV network. Table
  `transformer_node` holds U, I, P, Q and the apparent impedance U/I per state, order and sequence,
  `transformer_power_change` the changes fault − pre-fault and post-fault − pre-fault (null test).
* **Upstream impedance** Z_up = −ΔU/ΔI (`transformer_impedance`): the earth fault draws positive- and
  negative-sequence currents of every order through the transformer; the busbar voltage changes by −Z_up·ΔI. Z_up is
  the impedance of transformer and HV network seen from the MV busbar – inductive, X_up/m about constant. Two
  estimates (fault − pre-fault, fault − post-fault) and the null test give the uncertainty; `significant` = at most
  20 %. Positive and negative sequence must agree (`pos_neg_deviation_pct`); orders divisible by 3 and the
  fundamental are affected by other effects (voltage transformers at the raised voltage of the healthy phases, load
  changes). With HV voltages Z_up is split into transformer and HV network.
* **Polarity:** a capacitive Z_up means that the currents were measured in the generator reference arrow system –
  they are reversed automatically (hint and plausibility table); `transformer_sign` in `SETTINGS` (section 1) fixes
  the sign.
''', '''
### Trafoknoten: Leistung und Impedanz je Harmonische vor, im und nach dem Erdschluss

Mit den drei Leiterströmen des HS/MS-Trafos (`I1` … `I3`, `IL1` … `IL3`) und den Sammelschienenspannungen lässt sich
verfolgen, wie sich die Oberschwingungsquellen des ganzen Netzes – gebündelt am Trafo – im Erdschluss verhalten. Die
Zustände sind der Vorfehlerbereich, die ungestörten Fenster von `STEADY_STATE` und der Nachfehlerbereich. Ohne
Fehlerstromkanal wird der Fehlerstrom für die Erkennung gestörter Zustände (Wattreststromerhöhung, Netzänderung) aus
der Änderung des Gegenstroms des Trafos geschätzt (3·ΔI₂).

* **Leistung je Ordnung** (Summe der Systeme, Verbraucherzählpfeilsystem: P > 0 fließt vom HS- ins MS-Netz). P_m < 0
  heißt: Das MS-Netz speist diese Harmonische als Ganzes ins HS-Netz. Die Tabelle `trafoknoten` enthält U, I, P, Q
  und die scheinbare Impedanz U/I je Zustand, Ordnung und System, `trafo_leistungsaenderung` die Änderungen
  Erdschluss − Vorfehler und Nachfehler − Vorfehler (Nulltest).
* **Vorimpedanz** Z_vor = −ΔU/ΔI (`trafo_impedanz`): Der Erdschluss zieht Mit- und Gegenströme aller Ordnungen über
  den Trafo; die Sammelschienenspannung ändert sich um −Z_vor·ΔI. Z_vor ist die Impedanz von Trafo und HS-Netz von der
  MS-Sammelschiene aus – induktiv, X_vor/m etwa konstant. Zwei Schätzungen (Erdschluss − Vorfehler,
  Erdschluss − Nachfehler) und der Nulltest ergeben die Unsicherheit; `signifikant` = höchstens 20 %. Mit- und
  Gegensystem müssen übereinstimmen (`Abweichung_Mit_Gegen_proz`); durch 3 teilbare Ordnungen und die
  Grundschwingung sind von anderen Effekten beeinflusst (Spannungswandler bei der erhöhten Spannung der gesunden
  Leiter, Laständerungen). Mit HS-Spannungen wird Z_vor in Trafo und HS-Netz aufgeteilt.
* **Polarität:** Eine kapazitive Z_vor bedeutet, dass die Ströme im Erzeugerzählpfeilsystem gemessen wurden – sie
  werden automatisch umgekehrt (Hinweis und Plausibilitätstabelle); `transformer_sign` in `SETTINGS` (Abschnitt 1)
  legt das Vorzeichen fest.
'''))),
        keyed("transformer-node", code('''api.show(M.step("transformer_node"))''')),
        md(t('''
## 5 · Signal explorer – check the values at the curve

All channels of the recording: **at the top** the RMS value per 200-ms window over the whole file – on hover all
selected channels show RMS value, harmonics (H1, H3, H5, H7), THD and DC component at the same instant; **below**
instantaneous values, spectrum and characteristic values of the excerpt marked grey. Operation: select channels on the
left (Ctrl/⌘ or Shift for several), move the excerpt with the slider, with *instant* (fault inception, max window, …)
or ◀ ▶, set *width* and *up to order*. The max window gives the same values as the evaluation. The explorer also works
before the intervals are entered (then without the max window).
''', '''
## 5 · Signal-Explorer – Werte an der Kurve prüfen

Alle Kanäle der Aufzeichnung: **oben** der Effektivwert je 200-ms-Fenster über der ganzen Datei – der Mouse-over zeigt
für alle gewählten Kanäle Effektivwert, Harmonische (H1, H3, H5, H7), THD und Gleichanteil zum selben Zeitpunkt;
**darunter** Momentanwerte, Spektrum und Kennwerte des grau markierten Ausschnitts. Bedienung: Kanäle links wählen
(Strg/⌘ bzw. Shift für mehrere), Ausschnitt mit dem Schieberegler, *Zeitpunkt* (Fehlereintritt, Max-Fenster, …)
oder ◀ ▶ verschieben, *Breite* und *bis Ordnung* einstellen. Das Max-Fenster liefert dieselben Werte wie die Auswertung.
Der Explorer funktioniert auch schon vor dem Eintragen der Bereiche (dann ohne Max-Fenster).
''')),
        code('''EX = (explorer.explorer(rec, res, alignment=M.settings.alignment)
      if SIGNAL_EXPLORER and rec is not None else None)
EX'''),
        md(t("## 6 · Checks (optional)", "## 6 · Kontrollen (optional)")),
        code('''api.show(M.step("checks"))
FT, VC = M.trend, M.vcurve             ''' + t("# fundamental trend and resonance curve (V_CURVE)", "# Grundschwingungsverlauf und V-Kurve (V_CURVE)")),
        md(t('''
## 7 · Export for the campaign evaluation and the report

* `<results>/<measurement>/<measurement>_result.json` – complete result (input of `evaluate_campaign.ipynb`)
* `<results>/<measurement>/tables/` – all tables as CSV, Markdown, one Excel workbook and one Word file with
  formatted tables
* `<figures>/<measurement>/` – figures in final size (15.9 cm wide, without titles) as PDF, SVG and PNG
* `<figures>/<measurement>/<measurement>_explorer.html` – signal explorer to pass on (opens in a browser without
  Python; for stations with the figures per frequency and the comparison with the earthing measurement)
''', '''
## 7 · Export für Kampagnenauswertung und Bericht

* `2_Auswertung/<Messung>/<Messung>_ergebnis.json` – vollständiges Ergebnis (Grundlage für `Kampagne_auswerten.ipynb`)
* `2_Auswertung/<Messung>/tabellen/` – alle Tabellen als CSV (Semikolon/Dezimalkomma), Markdown, eine Excel-Mappe
  und eine Word-Datei mit formatierten Tabellen
* `3_Abbildungen/<Messung>/` – Abbildungen in Endgröße (15,9 cm breit, ohne Titel) als PDF, SVG und PNG
* `3_Abbildungen/<Messung>/<Messung>_explorer.html` – Signal-Explorer zum Weitergeben (im Browser öffnen, ohne Python;
  bei Stationen mit den Abbildungen „frequenzselektiv“ und „Vergleich mit der Erdungsmessung“)
''')),
        code('''api.show(M.step("export"))'''),
        md(t('''
### groundmeas – enter this measurement

The evaluated measurement can be entered as a **staged fault test** (`staged_fault_test`) in the groundmeas database –
its dashboard then shows it at the same location as the earthing measurement. **Station:** fault current, earth
potential rise and touch voltage per probe (with distance) and frequency – fault-related part, angle relative to I_F
– and shield current; **substation:** fault current per order, fault resistance = additional impedance. Location,
coordinates, asset type, voltage level and distance to the substation come from the sites file of the campaign
(created pre-filled from groundmeas the first time – **enter coordinates for a new location**). At first only the
planned entry is shown (dry run); it is written with `GROUNDMEAS_EXPORT = True` – after a backup copy of the database,
in one transaction, without changing existing entries. An entry made before is recognised;
`GROUNDMEAS_EXPORT = "replace"` renews the own entry.
''', '''
### groundmeas – diese Messung eintragen

Die ausgewertete Messung kann als **Erdschlussmessung** (`staged_fault_test`) in die groundmeas-Datenbank übernommen
werden – dort steht sie im Dashboard am selben Ort wie die Erdungsmessung. **Station:** Fehlerstrom, Erdungs- und
Berührungsspannung je Sonde (mit Abstand) und Frequenz – fehlerbedingter Anteil, Winkel bezogen auf I_F – und
Schirmstrom; **UW:** Fehlerstrom je Ordnung, Fehlerwiderstand = Zusatzimpedanz. Ort, Koordinaten, Anlagentyp,
Spannungsebene und Entfernung zum UW stehen in der Messorte-Datei der Kampagne (wird beim ersten Mal aus groundmeas
vorbelegt angelegt – für einen **neuen Ort Koordinaten eintragen**). Zunächst wird nur angezeigt, was eingetragen würde
(Trockenlauf); geschrieben wird mit `GROUNDMEAS_EXPORT = True` – nach einer Sicherungskopie der Datenbank, in einer
Transaktion, ohne vorhandene Einträge zu verändern. Eine schon eingetragene Messung wird erkannt;
`GROUNDMEAS_EXPORT = "replace"` erneuert den eigenen Eintrag.
''')),
        code('''api.show(M.step("groundmeas_export"))
PLAN = M.plan                          ''' + t("# the planned (or written) entry", "# der geplante (bzw. geschriebene) Eintrag")),
        md(t('''
---
**Conventions**
* Phasors are RMS phasors (cosine convention). Angles in the tables "ref. U_L1-L2" refer to the fundamental of the
  line-to-line voltage U_L1-L2 (order m: X_m·e^(−j·m·φ)) and are therefore independent of the time origin of the
  recording.
* Polarity: the active component of the fundamental must be positive (Iw > 0). If it is negative, the fault current
  is rotated by 180° (note in the table). With this orientation **Iv > 0 means over-compensation** (inductive excess).
* DC offset: removed by a zero-phase high-pass (5 Hz) on every interval and the mean per window. RMS value = true RMS
  value over all frequencies, not only over the selected harmonics.
''', '''
---
**Konventionen**
* Phasoren sind Effektivwertzeiger (Kosinus-Konvention). Winkel in den Tabellen „bez. U_L1-L2“ sind auf die
  Grundschwingung der Leiter-Leiter-Spannung U_L1-L2 bezogen (Ordnung m: X_m·e^(−j·m·φ)) und damit unabhängig vom
  Zeitursprung der Aufzeichnung.
* Polarität: Der Wirkanteil der Grundschwingung muss positiv sein (Iw > 0). Ist er negativ, wird der Fehlerstrom um
  180° gedreht (Hinweis in der Tabelle). Mit dieser Orientierung bedeutet **Iv > 0 Überkompensation** (induktiver
  Überschuss).
* DC-Offset: mit einem phasenfreien Hochpass (5 Hz) je Intervall und dem Mittelwert je Fenster entfernt.
  Effektivwert = Echt-Effektivwert über alle Frequenzen, nicht nur über die ausgewählten Harmonischen.
''')),
    ]
    return _notebook(cells, lang, NAMES[lang][0])


# =========================================================================== campaign
def campaign_notebook(lang: str, example: bool) -> nbf.NotebookNode:
    t = (lambda en, de: en if lang == "en" else de)
    if example:
        conf = t('''CAMPAIGN = "2026-01-15_Demo"
DEMO     = True      # create the demo campaign and evaluate its recordings if the result files are missing
# Result files of evaluate_measurement.ipynb: <results>/<measurement>/<measurement>_result.json
# Order = columns of the report tables. Z = additional impedance in Ω (None → not in the equivalent-source method)
MEASUREMENTS = [
    dict(name="Measurement 1 (SUB 2.5 Ω)", measurement="SUB_2_5_10_000kHz", Z=2.5),
    dict(name="Measurement 2 (SUB 5 Ω)",   measurement="SUB_5_10_000kHz",   Z=5.0),
    dict(name="Measurement 3 (SUB 0 Ω)",   measurement="SUB_0_10_000kHz",   Z=0.0),
    dict(name="Measurement 4 (Station)",   measurement="Station_Elm_Road_10_000kHz", Z=None),
]''', '''CAMPAIGN = "2026-01-15_Demo"
DEMO     = True      # Demo-Kampagne anlegen und auswerten, falls die Ergebnisdateien fehlen
# Ergebnisdateien aus Messung_auswerten.ipynb: 2_Auswertung/<Messung>/<Messung>_ergebnis.json
# Reihenfolge = Spalten der Berichtstabellen. Z = Zusatzimpedanz in Ω (None → nicht im Ersatzquellenverfahren)
MEASUREMENTS = [
    dict(name="Messung 1 (UW 2,5 Ω)", measurement="UW_2_5_10_000kHz", Z=2.5),
    dict(name="Messung 2 (UW 5 Ω)",   measurement="UW_5_10_000kHz",   Z=5.0),
    dict(name="Messung 3 (UW 0 Ω)",   measurement="UW_0_10_000kHz",   Z=0.0),
    dict(name="Messung 4 (Station)",  measurement="Station_Elm_Road_10_000kHz", Z=None),
]''')
        db = '"demo_groundmeas.db"   ' + t("# demo database in the work folder (written with the demo campaign)",
                                            "# Demo-Datenbank im Arbeitsordner (mit der Demo-Kampagne angelegt)")
        z_e = "2.5                " + t("# demo value: earthing impedance in Ω at which I_RES is computed",
                                        "# Demo-Wert: Erdungsimpedanz in Ω, an der I_RES berechnet wird")
        pq_files = t('''["raw/PQ/SUB_PQ_export.csv"]   # demo: PQ export of the demo busbar (written with the demo campaign)''',
                     '''["1_Rohdaten/PQ/UW_PQ_Export.csv"]   # Demo: PQ-Export der Demo-Sammelschiene (mit der Demo-Kampagne angelegt)''')
        report = t('''dict(network="20 kV network of the demo substation",   # demo: invented names
              authors=["Demo author"],
              expansion=True,                             # network expansion (section 3.3) – e.g. dict(I_CE=800.0): the planned I_CE in A
              places={"SUB": "Demo substation", "Station_Elm_Road": "Station Elm Road"})''',
                   '''dict(network="20-kV-Netz des Demo-Umspannwerks",       # Demo: erfundene Namen
              authors=["Demo-Bearbeitung"],
              expansion=True,                             # Netzausbau (Abschnitt 3.3) – z. B. dict(I_CE=800.0): der geplante I_CE in A
              places={"UW": "Demo-Umspannwerk", "Station_Elm_Road": "Station Elm Road"})''')
    else:
        conf = t('''CAMPAIGN = "YYYY-MM-DD_Place"
DEMO     = False
# Result files of evaluate_measurement.ipynb: <results>/<measurement>/<measurement>_result.json
# Order = columns of the report tables. Z = additional impedance in Ω (None → not in the equivalent-source method)
MEASUREMENTS = [
    dict(name="Measurement 1 (substation 2.5 Ω)", measurement="<measurement_2_5>", Z=2.5),
    dict(name="Measurement 2 (substation 5 Ω)",   measurement="<measurement_5>",   Z=5.0),
    dict(name="Measurement 3 (substation 0 Ω)",   measurement="<measurement_0>",   Z=0.0),
    dict(name="Measurement 4 (station)",          measurement="<station>",         Z=None),
]''', '''CAMPAIGN = "JJJJ-MM-TT_Ort"
DEMO     = False
# Ergebnisdateien aus Messung_auswerten.ipynb: 2_Auswertung/<Messung>/<Messung>_ergebnis.json
# Reihenfolge = Spalten der Berichtstabellen. Z = Zusatzimpedanz in Ω (None → nicht im Ersatzquellenverfahren)
MEASUREMENTS = [
    dict(name="Messung 1 (UW 2,5 Ω)", measurement="<Messung_2_5>", Z=2.5),
    dict(name="Messung 2 (UW 5 Ω)",   measurement="<Messung_5>",   Z=5.0),
    dict(name="Messung 3 (UW 0 Ω)",   measurement="<Messung_0>",   Z=0.0),
    dict(name="Messung 4 (Station)",  measurement="<Station>",     Z=None),
]''')
        db = "None   " + t("# None = the *.db in the work folder, else as groundmeas (GROUNDMEAS_DB or ~/.config/groundmeas/config.json)",
                           "# None = die *.db im Arbeitsordner, sonst wie groundmeas (GROUNDMEAS_DB bzw. ~/.config/groundmeas/config.json)")
        z_e = "None               " + t("# earthing impedance in Ω at which I_RES is computed – a value of your network (None = not set)",
                                        "# Erdungsimpedanz in Ω, an der I_RES berechnet wird – Wert des eigenen Netzes (None = nicht gesetzt)")
        pq_files = t('''None               # export(s) of a PQ instrument at the busbar, e.g. ["…/Export.csv"] (relative to the campaign folder or absolute)''',
                     '''None               # Export(e) eines PQ-Messgeräts an der Sammelschiene, z. B. ["…/Export.csv"] (relativ zum Kampagnenordner oder absolut)''')
        report = t('''dict(network="",     # line under the title, e.g. "20 kV network of substation …"
              authors=[],     # names on the title page
              specified_by="",  # who specifies limits and factors, e.g. the network operator ("" = neutral: "specifications")
              expansion=True, # network expansion (section 3.3): True = 1.25/1.5/2 × I_CE of today, dict(I_CE=800.0) = the planned I_CE in A, False = none
              places={})      # name of every site in the text, e.g. {"SUB": "Substation …", "<station folder>": "…"}''',
                   '''dict(network="",     # Zeile unter dem Titel, z. B. "20-kV-Netzbereich UW …"
              authors=[],     # Namen auf der Titelseite
              specified_by="",  # wer Grenzwerte und Faktoren vorgibt, z. B. der Netzbetreiber ("" = neutral: "Vorgaben")
              expansion=True, # Netzausbau (Abschnitt 3.3): True = 1,25/1,5/2 × heutiger I_CE, dict(I_CE=800.0) = geplanter I_CE in A, False = keiner
              places={})      # Name jedes Messorts im Text, z. B. {"UW": "Umspannwerk …", "<Stationsordner>": "…"}''')
    report_conf_en = '''

# ---------------------------------------------------------------- report (Word, section 8)
# Title page and texts (keys of groundfault.document.ReportInfo; None = no report). Names of the network, places and
# persons appear only as you give them here; limits, U_Tp, F and margins are those of this configuration.
REPORT = ''' + report + '''
PHOTOS = {}                        # photos on site in <media>: {"setup_impedance": …, "recorder": …, "station": …} (missing: placeholder)
REPORT_TEMPLATE = None             # Word file of your organisation (styles, header and footer, logo), e.g. made with document.make_template
REPORT_STYLES = None               # style names of the template, e.g. {"title": "…", "subtitle": "…", "table": "…"}
REPORT_PDF = False                 # also write a PDF with LibreOffice (if installed)'''
    report_conf_de = '''

# ---------------------------------------------------------------- Bericht (Word, Abschnitt 8)
# Titelseite und Texte (Schlüssel von groundfault.document.ReportInfo; None = kein Bericht). Namen von Netz, Orten und
# Personen erscheinen nur so, wie sie hier stehen; Grenzwerte, U_Tp, F und Zuschläge sind die dieser Konfiguration.
REPORT = ''' + report + '''
PHOTOS = {}                        # Fotos vor Ort in <Medien>: {"setup_impedance": …, "recorder": …, "station": …} (fehlt: Platzhalter)
REPORT_TEMPLATE = None             # Word-Datei der eigenen Organisation (Formatvorlagen, Kopf-/Fußzeile, Logo), z. B. mit document.make_template
REPORT_STYLES = None               # Namen der Formatvorlagen der Vorlage, z. B. {"title": "…", "subtitle": "…", "table": "…"}
REPORT_PDF = False                 # zusätzlich ein PDF mit LibreOffice schreiben (falls installiert)'''
    conf += t('''
# optional per measurement: location="…" (exact location name in groundmeas, otherwise from the sites file or the
# site), description="…" (text before the automatic groundmeas description), timestamp="YYYY-MM-DD hh:mm:ss" (UTC,
# only for a wrongly set recorder clock)''', '''
# optional je Messung: location="…" (genauer Ortsname in groundmeas, sonst aus der Messorte-Datei bzw. dem Messort),
# description="…" (Text vor der automatischen groundmeas-Beschreibung, englisch), timestamp="JJJJ-MM-TT hh:mm:ss"
# (UTC, nur bei falsch gestellter Geräteuhr)''')
    cells = [
        md(t('''
# Evaluate a campaign – overview, equivalent-source method, report tables

Works only with the **result files** of the single evaluations (`evaluate_measurement.ipynb`, section 7) – the raw
data are not read again. Reference copy: `templates/evaluate_campaign_DEFAULT.ipynb`.

1. **Overview and consistency** of the measurements (same fundamental component, coil currents, harmonics decrease
   with Z).
2. **Equivalent-source method**: active two-terminal equivalent per harmonic with a common angle reference
   (U_L1-L2), normalization of the source fluctuation to the voltage level before/after the fault, two estimators in
   comparison, pairwise solution of two measurements, forecast error, jackknife and Monte Carlo uncertainty – and the
   **measured source** (U_q = pre-fault voltage of the faulted phase, Z_q from the tests), which carries beyond the
   tested additional impedances.
3. **Residual current at Z_E** with the measured source (or the fitted one, `SOURCE`), the other one for comparison,
   scaling to the quantile of a **PQ measurement** of the busbar (read from the export of the PQ instrument: 10-min
   values, largest phase, quantile, factor by the duration) and your limits of the residual current; **resistive
   approach** (after the VDE Impuls on the residual earth-fault current).
4. **Stations** – earth potential rise and touch voltage per frequency (direct and fault-related), comparison with
   the earthing measurements from **groundmeas**, **reduction factor** (per harmonic and RMS value) and – with PEN
   currents – current into the **LV network** and Z_E,LV with the parallel check.
5. **Report tables** and **figures** – export to `<results>/campaign` and `<figures>/campaign`.
6. **groundmeas** – enter all measurements of the campaign as staged fault tests (dry run, then on request).
7. **Report** as a Word file (`REPORT`) with placeholders for the photos on site – in `<report>`.
''', '''
# Messkampagne auswerten – Übersicht, Ersatzquellenverfahren, Berichtstabellen

Arbeitet ausschließlich mit den **Ergebnisdateien** der Einzelauswertungen (`Messung_auswerten.ipynb`, Abschnitt 7) –
die Rohdaten werden nicht erneut gelesen. Ausgangsfassung: `Vorlagen/Kampagne_auswerten_DEFAULT.ipynb`.

1. **Übersicht und Konsistenz** der Messungen (gleiche Grundschwingung, Spulenströme, Oberschwingungen sinken mit Z).
2. **Ersatzquellenverfahren**: aktiver Zweipol je Harmonische mit gemeinsamem Winkelbezug (U_L1-L2), Normierung der
   Quellschwankung auf den Spannungspegel vor/nach dem Fehler, zwei Schätzverfahren im Vergleich, paarweise Lösung aus
   je zwei Messungen, Prognosefehler, Jackknife und Monte-Carlo-Unsicherheit – und die **gemessene Quelle**
   (U_q = Vorfehlerspannung des Fehlerleiters, Z_q aus den Versuchen), die über die Zusatzimpedanzen der Versuche
   hinaus trägt.
3. **Erdschlussreststrom an Z_E** mit der gemessenen Quelle (oder der geschätzten, `SOURCE`), die andere zum
   Vergleich, Skalierung auf das Quantil einer **PQ-Messung** der Sammelschiene (aus dem Export des PQ-Messgeräts:
   10-min-Werte, größter Leiter, Quantil, Faktor nach Messdauer) und den eigenen Grenzwerten des Reststroms;
   **resistiver Ansatz** (nach dem VDE Impuls zum Erdschluss-Reststrom).
4. **Station** – Erdungs- und Berührungsspannung je Frequenz (direkt und fehlerbedingt), Vergleich mit den
   Erdungsmessungen aus **groundmeas**, **Reduktionsfaktor** (je Harmonische und effektiv) und – mit PEN-Strömen –
   Strom ins **Ortsnetz** und Z_E,Ortsnetz mit Parallelschaltungsprüfung.
5. **Berichtstabellen** und **Abbildungen** – Export nach `2_Auswertung/Kampagne` und `3_Abbildungen/Kampagne`.
6. **groundmeas** – alle Messungen der Kampagne als Erdschlussmessungen eintragen (Trockenlauf, dann auf Wunsch).
7. **Bericht** als Word-Datei (`REPORT`) mit Platzhaltern für die Fotos vor Ort – in `4_Bericht`.
''')),
        code(setup(lang)),
        md(t("## 1 · Configuration", "## 1 · Konfiguration")),
        code(conf + t('''

# ---------------------------------------------------------------- equivalent-source method
ORDERS        = "auto"             # "auto" = odd orders with ≥ 0.5 A in ≥ 2 measurements, otherwise e.g. [3, 5, 7, 11, 13]
NORMALIZATION = "complex"          # "complex" (magnitude and phase) | "magnitude" | None
LEVEL         = "mean"             # source level: "pre_fault" | "post_fault" | "mean"
METHOD        = "equation_error"   # "equation_error" (linear least squares) | "output_error" (nonlinear)
SOURCE        = "measured"         # source of the result I_RES(Z_E): "measured" (pre-fault voltage) | "fitted" (from the currents)
SOURCE_IMPEDANCE = "median"        # Z_q of the measured source: "median" over the tests | "smallest" (test without additional impedance, the others check it)
SOURCE_VOLTAGE = "sequence"        # source level: "sequence" (sequence of the order) | "phase" (full line-to-earth voltage of the faulted phase, all three sequences)
SOURCE_FORM   = "complex"          # measured source: "complex" (Z_q as measured) | "magnitude" (R_q = 0 with |Z_q| kept: U_q/√(|Z_q|² + Z_E²))
Z_E           = ''' + z_e + '''
Z_E_MAX       = 10.0               # end of the axis of the figure I_RES(Z_E)
IG_CHOICE     = "max"              # fundamental component: "max" (conservative) | "median" | a number in A

# ---------------------------------------------------------------- scaling to the 95 % quantile of a PQ measurement
# U95 scales every order of the positive or negative sequence (5, 7, 11, 13, 17 …) with its own 95 % value – also in
# the remainder outside the orders of the model; THD95_PERCENT scales flat with THD95/THD of the series the orders
# without their own value (alone: all of them). The zero sequence (3, 9, 15 …) and the even orders stay as measured.
U95 = None                         # per order in V, e.g. {5: U_5, 7: U_7}
U95_REFERENCE = "LL"               # "LL" = line-to-line (PQ device) | "seq" = sequence voltage (line-to-earth)
THD95_PERCENT = None               # flat: 95 % quantile of the THD in % (line-to-line), alone or together with U95
# With PQ_FILES section 4 takes U95 (line-to-line, largest loop per 10-min interval – line-to-earth, largest phase, for
# an export without line-to-line values) and THD95_PERCENT (largest loop)
# from the export(s) of a PQ instrument at the busbar – the values above are then replaced.
PQ_FILES      = ''' + pq_files + '''
PQ_TIMEZONE   = None               # time zone of the instrument clock, e.g. "Europe/Berlin" (None = time stamps as exported)
PQ_QUANTILE   = 0.95               # quantile of the 10-min values

# ---------------------------------------------------------------- limits, margins and factors – defined by you
# groundfault contains no limits or safety factors: take them from the operator's specification or the applicable
# standard. Not set (the values below), the parts that need them are skipped with a note.
LIMITS            = ()      # limits of the residual current in A, e.g. (I_1, I_2): lines in the figures I_RES(Z_E)
U_TP              = None    # permissible touch voltage U_Tp in V (resistive approach; reduction factor: None = from the result file)
F_FACTOR          = None    # factor F of the permissible earth potential rise F·U_Tp (as U_TP)
REFERENCE_CURRENT = None    # reference current in A for the reduction factor (None = largest limit of the result file)
UNCERTAINTY_I     = 0.0     # measurement-uncertainty margin m_I of currents for I_RES at Z_E: I·(1 + m_I) (0.0 = none)
UNCERTAINTY_U     = 0.0     # … m_U of voltages: an order scaled with a measured voltage takes k_m/(1 − m_U) (0.0 = none)
LOO_LIMIT_PCT     = None    # leave-one-out check: permissible deviation in % of every test from the model of the others (None = without assessment)
LOO_LIMIT_A       = None    # … and in A, for the small currents of the higher orders (within one of the two = passed; None = not used)
PQ_SAFETY_FACTOR  = 1.0     # factor on the 95 % quantiles of the PQ measurement (1.0 = none)
PQ_FACTORS        = None    # factor on the quantile by the duration of the PQ measurement {minimum days: factor} (None = PQ_SAFETY_FACTOR)
R_TYPICAL         = None    # range (low, high) of the reduction factor at 50 Hz you expect, e.g. from your experience

# ---------------------------------------------------------------- groundmeas (comparison section 5, entries section 7)
GROUNDMEAS_DB = ''' + db + '''
GROUNDMEAS_EXPORT = False          # True: enter the measurements (one backup copy before); "replace": renew own entries
GROUNDMEAS_UNCERTAIN = "mark"      # uncertain fault-related values: "mark" (with a remark) | "omit"
GROUNDMEAS_UNITS = "suitable"      # "suitable": readable per quantity (mV, mA …; groundmeas ≥ 1.6.1) | "base": V and A

# ---------------------------------------------------------------- resistive approach (data of your network)
RESISTIVE = dict(U_thd95_V=None,   # harmonic voltage (95 %) in V (None = skip)
                 from_ll=True,     # True: the value is line-to-line → /√3
                 R_E_max=None, R1_km=None, R0_km=None,   # largest earthing resistance in Ω; Ω/km at the dominant frequency
                 r=1.0,            # reduction factor; r < 1: r·R_E acts in the fault circuit
                 I_res_max=None)   # permissible residual current in A (None = F_FACTOR·U_TP/(r·R_E_max))

EXPORT_FORMATS = ("pdf", "svg", "png")''' + report_conf_en, '''

# ---------------------------------------------------------------- Ersatzquellenverfahren
ORDERS        = "auto"             # "auto" = ungerade Ordnungen mit ≥ 0,5 A in ≥ 2 Messungen, sonst z. B. [3, 5, 7, 11, 13]
NORMALIZATION = "complex"          # "complex" (Betrag + Phase) | "magnitude" (nur Betrag) | None
LEVEL         = "mean"             # Quellenpegel: "pre_fault" (Vorfehler) | "post_fault" (Nachfehler) | "mean" (Mittel)
METHOD        = "equation_error"   # "equation_error" (Gleichungsfehler, linear) | "output_error" (Ausgangsfehler, nichtlinear)
SOURCE        = "measured"         # Quelle des Ergebnisses I_RES(Z_E): "measured" (Vorfehlerspannung) | "fitted" (aus den Strömen)
SOURCE_IMPEDANCE = "median"        # Z_q der gemessenen Quelle: "median" über die Versuche | "smallest" (Versuch ohne Zusatzimpedanz, die übrigen prüfen)
SOURCE_VOLTAGE = "sequence"        # Quellenpegel: "sequence" (Drehsystem der Ordnung) | "phase" (volle Leiter-Erde-Spannung des Fehlerleiters, alle drei Drehsysteme)
SOURCE_FORM   = "complex"          # gemessene Quelle: "complex" (Z_q wie gemessen) | "magnitude" (Betragsform R_q = 0, |Z_q| bleibt: U_q/√(|Z_q|² + Z_E²))
Z_E           = ''' + z_e + '''
Z_E_MAX       = 10.0               # Achsenende im Diagramm I_RES(Z_E)
IG_CHOICE     = "max"              # Grundschwingung: "max" (konservativ) | "median" | Zahl in A

# ---------------------------------------------------------------- Skalierung auf das 95-%-Quantil einer PQ-Messung
# U95 skaliert jede Ordnung des Mit- oder Gegensystems (5, 7, 11, 13, 17 …) mit ihrem eigenen 95-%-Wert – auch im Rest
# außerhalb der Ordnungen des Modells; THD95_PERCENT pauschal mit THD95/THD der Messreihe die Ordnungen ohne eigenen
# Wert (allein: alle). Nullsystem (3, 9, 15 …) und gerade Ordnungen bleiben wie gemessen.
U95 = None                         # je Ordnung in V, z. B. {5: U_5, 7: U_7}
U95_REFERENCE = "LL"               # "LL" = Leiter-Leiter (PQ-Gerät) | "seq" = Sequenzspannung (L-E)
THD95_PERCENT = None               # pauschal: THD-95-%-Quantil in % (L-L), allein oder zusammen mit U95
# Mit PQ_FILES übernimmt Abschnitt 4 U95 (Leiter-Leiter, größte Schleife je 10-min-Intervall – Leiter-Erde, größter
# Leiter bei einem Export ohne Leiter-Leiter-Werte) und THD95_PERCENT (größte
# Schleife) aus dem Export bzw. den Exporten eines PQ-Messgeräts an der Sammelschiene – die Werte oben werden ersetzt.
PQ_FILES      = ''' + pq_files + '''
PQ_TIMEZONE   = None               # Zeitzone der Geräteuhr, z. B. "Europe/Berlin" (None = Zeitstempel wie exportiert)
PQ_QUANTILE   = 0.95               # Quantil der 10-min-Werte

# ---------------------------------------------------------------- Grenzwerte, Zuschläge und Faktoren – selbst festlegen
# groundfault enthält keine Grenzwerte oder Sicherheitsfaktoren: aus der Vorgabe des Netzbetreibers bzw. der geltenden
# Norm übernehmen. Nicht gesetzt (die Werte unten), werden die Teile, die sie brauchen, mit einem Hinweis übersprungen.
LIMITS            = ()      # Grenzwerte des Reststroms in A, z. B. (I_1, I_2): Linien in den Diagrammen I_RES(Z_E)
U_TP              = None    # zulässige Berührungsspannung U_Tp in V (resistiver Ansatz; Reduktionsfaktor: None = aus der Ergebnisdatei)
F_FACTOR          = None    # Faktor F der zulässigen Erdungsspannung F·U_Tp (wie U_TP)
REFERENCE_CURRENT = None    # Bezugsstrom in A für den Reduktionsfaktor (None = größter Grenzwert der Ergebnisdatei)
UNCERTAINTY_I     = 0.0     # Messunsicherheitszuschlag m_I der Ströme für I_RES an Z_E: I·(1 + m_I) (0.0 = keiner)
UNCERTAINTY_U     = 0.0     # … m_U der Spannungen: eine mit gemessener Spannung skalierte Ordnung erhält k_m/(1 − m_U) (0.0 = keiner)
LOO_LIMIT_PCT     = None    # Leave-one-out-Prüfung: zulässige Abweichung in % jedes Versuchs vom Modell der übrigen (None = ohne Bewertung)
LOO_LIMIT_A       = None    # … und in A, für die kleinen Ströme der höheren Ordnungen (innerhalb einer der beiden = erfüllt; None = nicht genutzt)
PQ_SAFETY_FACTOR  = 1.0     # Faktor auf die 95-%-Quantile der PQ-Messung (1.0 = keiner)
PQ_FACTORS        = None    # Faktor auf das Quantil nach Dauer der PQ-Messung {Mindesttage: Faktor} (None = PQ_SAFETY_FACTOR)
R_TYPICAL         = None    # erwarteter Bereich (unten, oben) des Reduktionsfaktors bei 50 Hz, z. B. aus Erfahrung

# ---------------------------------------------------------------- groundmeas (Vergleich Abschnitt 5, Eintrag Abschnitt 7)
GROUNDMEAS_DB = ''' + db + '''
GROUNDMEAS_EXPORT = False          # True: Messungen eintragen (eine Sicherungskopie vorher); "replace": eigene erneuern
GROUNDMEAS_UNCERTAIN = "mark"      # unsichere fehlerbedingte Werte: "mark" (mit Vermerk) | "omit" (weglassen)
GROUNDMEAS_UNITS = "suitable"      # "suitable": je Größe gut lesbar (mV, mA …; groundmeas ≥ 1.6.1) | "base": V und A

# ---------------------------------------------------------------- Resistiver Ansatz (Daten des eigenen Netzes)
RESISTIVE = dict(U_thd95_V=None,   # Oberschwingungsspannung 95 % in V (None = überspringen)
                 from_ll=True,     # True: Wert ist Leiter-Leiter → /√3
                 R_E_max=None, R1_km=None, R0_km=None,   # größter Erdungswiderstand in Ω; Ω/km bei der dominanten Frequenz
                 r=1.0,            # Reduktionsfaktor; r < 1: im Fehlerkreis wirkt r·R_E
                 I_res_max=None)   # zulässiger Erdschlussreststrom in A (None = F_FACTOR·U_TP/(r·R_E_max))

EXPORT_FORMATS = ("pdf", "svg", "png")''' + report_conf_de)),
        md(t("## 2 · Load the results – overview and consistency", "## 2 · Ergebnisse laden – Übersicht und Konsistenz")),
        code(t("# the settings of section 1 – after a change, run the notebook again from here",
  "# die Einstellungen aus Abschnitt 1 – nach einer Änderung das Notebook ab hier neu ausführen") + '''
C = api.Campaign(WS, api.CampaignSettings.from_variables(globals()))
api.show(C.step("load"))
RESULTS, CAMPAIGN_FOLDER = C.results, C.campaign_folder   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t('''
## 3 · Equivalent-source method (active two-terminal equivalent per harmonic)

**Normalization:** the harmonic level of the network fluctuates between the measurements (minutes apart). Each current
is referred to the level of the natural sequence measured at the same time *at the faulted phase* (5th/11th negative
sequence, 7th/13th positive sequence; for L2/L3 rotated by ±120°). Orders of the zero sequence (3rd, 9th) are **not**
normalized – their current only arises in the earth fault.
**Two estimators:** *equation error* (linear least squares) and *output error* (minimises the current deviation). If
they disagree strongly, U_q and Z_q are individually uncertain (the hint says whether the forecast within the measured
range is stable nevertheless).
**Thevenin check:** physically U_q is the pre-fault voltage of the faulted phase → column `Uq_ref_faulted_phase` ≈ 1 and
`Uq_angle_ref_faulted_phase_deg` ≈ 0°. A deviation of more than 10 % or 10° shows that the fitted U_q has absorbed
changes of the network between the tests: U_q is the slope of 1/I over Z, poorly determined when the additional
impedances are small compared with |Z_q|. Within the tested range the model current stays reliable, beyond it not.
**Sensitivity** `dZq_rel_per_1pct`: relative change of Z_q for an error of 1 % (or 0.5°) of one current – above 0.1
ill-conditioned.
**Measured source:** U_q as measured – the pre-fault voltage of the faulted phase – and Z_q = U_q/I_k − Z_k from the
tests (`SOURCE_IMPEDANCE`: the median over the tests or the test without additional impedance); one test suffices, every
further test is checked against the model of the others (leave-one-out, `LOO_LIMIT_PCT`). The table of the single
tests shows how much the network changed between them, the comparison where the two sources agree (tested range) and
where not. Orders of the zero sequence keep the fitted source – their source
arises in the fault. `SOURCE` selects the result of the checks and of section 4; the other source is drawn dashed.
**Source voltage** (`SOURCE_VOLTAGE`): the level of the sequence of the order, or the full line-to-earth voltage of the
faulted phase (`"phase"`, all three sequences – the Thevenin source of a single-phase fault, as in the network model).
Where the other sequences are not negligible the two differ; the level table shows both, and a hint names the orders.
**Magnitude form** (`SOURCE_FORM = "magnitude"`): R_q = 0 with |Z_q| kept – I = U_q/√(|Z_q|² + Z_E²) for an ohmic
Z_E, for R_q ≥ 0 at least the current of the complex form; with a line in series not necessarily.
''', '''
## 3 · Ersatzquellenverfahren (aktiver Zweipol je Harmonische)

**Normierung:** Der Oberschwingungspegel des Netzes schwankt zwischen den Messungen (Minuten). Jeder Strom wird auf den
gleichzeitig gemessenen Pegel der natürlichen Sequenz *am Fehlerleiter* bezogen (5./11. Gegensystem, 7./13. Mitsystem;
bei L2/L3 um ±120° gedreht). Ordnungen des Nullsystems (3., 9.) werden **nicht** normiert – ihr Strom entsteht erst im
Erdschluss.
**Zwei Schätzer:** *Gleichungsfehler* (lineare Ausgleichsrechnung) und *Ausgangsfehler* (minimiert die
Stromabweichung). Liegen beide weit auseinander, sind U_q und Z_q einzeln unsicher (der Hinweis nennt, ob die
Vorhersage im Messbereich trotzdem stabil ist).
**Thevenin-Kontrolle:** Physikalisch ist U_q die Vorfehlerspannung des Fehlerleiters → Spalte
`Uq_bez_Fehlerleiter` ≈ 1 und `Uq_Winkel_bez_Fehlerleiter_deg` ≈ 0°. Mehr als 10 % bzw. 10° Abweichung zeigen, dass
das geschätzte U_q Änderungen des Netzes zwischen den Versuchen aufgenommen hat: U_q ist die Steigung von 1/I über Z,
schlecht bestimmt, wenn die Zusatzimpedanzen klein gegen |Z_q| sind. Im Bereich der Versuche bleibt der Modellstrom
belastbar, darüber hinaus nicht. **Empfindlichkeit**: relative Änderung von Z_q bei 1 % (bzw. 0,5°) Fehler eines
Stroms – über 0,1 schlecht konditioniert.
**Gemessene Quelle:** U_q wie gemessen – die Vorfehlerspannung des Fehlerleiters – und Z_q = U_q/I_k − Z_k aus den
Versuchen (`SOURCE_IMPEDANCE`: der Median über die Versuche oder der Versuch ohne Zusatzimpedanz); ein Versuch genügt,
jeder weitere wird mit dem Modell der übrigen geprüft (Leave-one-out, `LOO_LIMIT_PCT`). Die Tabelle der einzelnen
Versuche zeigt, wie stark sich das Netz zwischen ihnen geändert hat, der Vergleich, wo beide Quellen übereinstimmen
(Messbereich) und wo nicht. Ordnungen des Nullsystems behalten die
geschätzte Quelle – ihre Quelle entsteht im Fehler. `SOURCE` wählt das Ergebnis der Kontrollen und von Abschnitt 4;
die andere Quelle ist gestrichelt eingezeichnet.
**Quellenspannung** (`SOURCE_VOLTAGE`): der Pegel des Drehsystems der Ordnung oder die volle Leiter-Erde-Spannung des
Fehlerleiters (`"phase"`, alle drei Drehsysteme – die Thevenin-Quelle eines einpoligen Fehlers, wie im Netzmodell).
Wo die übrigen Drehsysteme nicht klein sind, unterscheiden sich beide; die Pegeltabelle zeigt beide, ein Hinweis nennt
die Ordnungen.
**Betragsform** (`SOURCE_FORM = "magnitude"`): R_q = 0 bei unverändertem |Z_q| – I = U_q/√(|Z_q|² + Z_E²) für ein
ohmsches Z_E, bei R_q ≥ 0 mindestens der Strom der komplexen Form; mit einer Leitung in Reihe nicht unbedingt.
''')),
        code('''api.show(C.step("equivalent_source"))
SERIES, MEASURED, MAIN, OTHER = C.series, C.measured, C.main, C.other   ''' + t(
  "# fitted and measured source, result (SOURCE), comparison", "# geschätzte und gemessene Quelle, Ergebnis (SOURCE), Vergleich")),
        md(t("### Checks: pairwise solution, forecast per measurement, jackknife, Monte Carlo",
             "### Kontrollen: paarweise Lösung, Prognose je Messung, Jackknife, Monte Carlo")),
        code('''api.show(C.step("checks"))
LOO, MC = C.loo, C.mc                  ''' + t("# leave-one-out table, Monte Carlo of I_RES at Z_E", "# Leave-one-out-Tabelle, Monte Carlo von I_RES bei Z_E")),
        md(t("## 4 · Residual current at the earthing impedance and resistive approach",
             "## 4 · Erdschlussreststrom an der Erdungsimpedanz und resistiver Ansatz")),
        keyed("pq-text", md(t('''
### Power-quality measurement of the busbar (PQ)

With `PQ_FILES` the export(s) of a PQ instrument at the busbar replace `U95`, `U95_REFERENCE`, `THD95_PERCENT` and
`PQ_SAFETY_FACTOR` of section 1: 10-min values (from shorter intervals as the square root of the mean of the
squares), per interval the **largest phase** (harmonic voltage line-to-earth per order) or **loop** (THD
line-to-line), of these values the quantile `PQ_QUANTILE`. The factor on the quantile follows from the longest stretch
of **gapless** values and `PQ_FACTORS`; shorter than every duration of `PQ_FACTORS` the measurement is not valid and
nothing is scaled with it. The PQ measurement and the tests must refer to the same network and switching state.
Without a value in `RESISTIVE["U_thd95_V"]` the resistive approach gets the quantile of the harmonic voltage
(line-to-line) times the factor. The table of the tests shows where their pre-fault voltages lie in the distribution
of the PQ measurement: a low percentile is normal for a test at a time of low harmonic voltage (night, weekend) –
compare the time window of the same weekday; a test level above the largest value of the PQ measurement points to a
different network state (switching state, capacitances, transformer). Figures: 10-min values over the period, duration
curve with the levels of the tests and the weekly profile.
''', '''
### Netzqualitätsmessung der Sammelschiene (PQ)

Mit `PQ_FILES` ersetzt der Export bzw. ersetzen die Exporte eines PQ-Messgeräts an der Sammelschiene `U95`,
`U95_REFERENCE`, `THD95_PERCENT` und `PQ_SAFETY_FACTOR` aus Abschnitt 1: 10-min-Werte (aus kürzeren Intervallen als
quadratischer Mittelwert), je Intervall der **größte Leiter** (Oberschwingungsspannung Leiter-Erde je Ordnung) bzw.
die **größte Schleife** (THD Leiter-Leiter), davon das Quantil `PQ_QUANTILE`. Der Faktor auf das Quantil folgt aus der
längsten Strecke **lückenloser** Werte und `PQ_FACTORS`; kürzer als jede Dauer von `PQ_FACTORS` ist die Messung nicht
gültig, und mit ihr wird nichts skaliert. PQ-Messung und Versuche müssen sich auf dasselbe Netz und denselben
Schaltzustand beziehen. Ohne Wert in `RESISTIVE["U_thd95_V"]` erhält der resistive Ansatz das Quantil der
Oberschwingungsspannung (Leiter-Leiter) mal Faktor. Die Tabelle der Versuche zeigt, wo deren Vorfehlerspannungen in
der Verteilung der PQ-Messung liegen: Ein niedriges Perzentil ist normal für einen Versuch zu einer Zeit kleiner
Oberschwingungsspannung (Nacht, Wochenende) – dazu das Zeitfenster desselben Wochentags vergleichen; ein Pegel über
dem größten Wert der PQ-Messung deutet auf einen anderen Netzzustand (Schaltzustand, Kapazitäten, Trafo). Abbildungen:
10-min-Werte über den Zeitraum, Dauerlinie mit den Pegeln der Versuche und Wochengang.
'''))),
        keyed("pq", code('''api.show(C.step("pq"))
PQ, PQ_LEVELS, PQ_COMPARISON = C.pq, C.pq_levels, C.pq_comparison   ''' + t(
  "# the 95 % values it gives: C.u95, C.thd95_percent", "# die 95-%-Werte daraus: C.u95, C.thd95_percent"))),
        code('''api.show(C.step("residual_current"))
SCALING = C.scaling                    ''' + t("# how the orders were scaled", "# wie die Ordnungen skaliert wurden")),
        keyed("pq-comparison-text", md(t('''
### PQ scaling at Z_E: per order, as a time series and with the THD

**Result** (`SCALING`): every order of the positive or negative sequence (5, 7, 11, 13, 17 …) with its own factor
quantile/level of the tests times the factor – also in the remainder outside the orders of the model; an order without
its own value (no quantile, level below 1 V) with the THD factor. The zero sequence (3, 9, 15 …) arises in the earth
fault and stays as measured; the even orders stay as measured and are listed separately (atypical – a hint names them
from 5 % of the harmonic content). **Time series**: the same for every 10-min value, of these I_RES the quantile
`PQ_QUANTILE` (times the factor) – smaller when the orders do not reach their high values at the same time. **THD**:
one flat factor THD quantile/THD of the tests for every order of the positive or negative sequence – the rule without
values per order.
''', '''
### PQ-Skalierung an Z_E: je Ordnung, als Zeitreihe und mit dem THD

**Ergebnis** (`SCALING`): jede Ordnung des Mit- oder Gegensystems (5, 7, 11, 13, 17 …) mit ihrem eigenen Faktor
Quantil/Pegel der Versuche mal Faktor – auch im Rest außerhalb der Ordnungen des Modells; eine Ordnung ohne eigenen
Wert (kein Quantil, Pegel unter 1 V) mit dem THD-Faktor. Das Nullsystem (3, 9, 15 …) entsteht im Erdschluss und bleibt
wie gemessen; die geraden Ordnungen bleiben wie gemessen und werden gesondert aufgeführt (untypisch – ein Hinweis nennt
sie ab 5 % des Oberschwingungsanteils). **Zeitreihe**: dasselbe für jeden 10-min-Wert, davon von I_RES das Quantil
`PQ_QUANTILE` (mal Faktor) – kleiner, wenn die Ordnungen ihre hohen Werte nicht gleichzeitig erreichen. **THD**: ein
pauschaler Faktor THD-Quantil/THD der Versuche für jede Ordnung des Mit- oder Gegensystems – die Regel ohne Werte je
Ordnung.
'''))),
        keyed("pq-comparison", code('''api.show(C.step("pq_scaling"))
PQ_SCALING = C.pq_scaling_table        ''' + t("# for your own analyses", "# für eigene Auswertungen"))),
        md(t('''
## 5 · Stations: earth potential rise and touch voltage per frequency, earthing measurement (groundmeas)

For every station measurement of the campaign (result file with the table `station_frequency`): voltage per ampere of
fault current over the frequency – **direct** as measured and **fault-related** (without the background before the
fault) – and, if the location is in groundmeas, the comparison with the earthing measurement (injection) with the
ratio (for the earth potential rise at a remote probe = effective reduction factor). groundmeas is only read.
**Reduction factor** per harmonic and as RMS value (earth potential rise per ampere, fault test ÷ earthing measurement,
magnitudes; decisive is the probe maximum `max(UE)` against the farthest probe of the earthing measurement) with
classification (against your range `R_TYPICAL` at 50 Hz, falling with f) and relevance of the deviation for the
assessment (voltage at the reference current against F·U_Tp – `REFERENCE_CURRENT`, `U_TP` and `F_FACTOR` of section 1,
otherwise the values stored in the result file); with PEN currents also the current into the **LV network** and
Z_E,LV = ΔU_E/I_LV with the parallel check (against the fault test max(U_E)/I_F and the earth current) and the
comparison with the earthing measurement.
''', '''
## 5 · Station: Erdungs-/Berührungsspannung je Frequenz und Erdungsmessung (groundmeas)

Für jede Stationsmessung der Kampagne (Ergebnisdatei mit Tabelle `station_frequency`): Spannung je Ampere
Fehlerstrom über der Frequenz – **direkt** gemessen und **fehlerbedingt** (ohne die Grundlast vor dem Fehler) – und,
falls der Ort in groundmeas erfasst ist, der Vergleich mit der Erdungsmessung (Einspeisung) samt Verhältnis
(für die Erdungsspannung an einer fernen Sonde = wirksamer Reduktionsfaktor). groundmeas wird nur gelesen.
**Reduktionsfaktor** je Harmonische und effektiv (Erdungsspannung je Ampere, Erdschluss ÷ Erdungsmessung, Beträge;
maßgeblich das Sondenmaximum `max(UE)` gegen die fernste Sonde der Erdungsmessung) mit Einordnung (gegen den eigenen
Bereich `R_TYPICAL` bei 50 Hz, fallend mit f) und Bedeutung der Abweichung für die Bewertung (Spannung beim Bezugsstrom
gegen F·U_Tp – `REFERENCE_CURRENT`, `U_TP` und `F_FACTOR` aus Abschnitt 1, sonst die Werte der Ergebnisdatei); mit
PEN-Strömen außerdem der Strom ins **Ortsnetz** und Z_E,Ortsnetz = ΔU_E/I_ON samt Parallelschaltungsprüfung (gegen
den Erdschluss max(U_E)/I_F und den Erdungsstrom) und dem Vergleich mit der Erdungsmessung.
''')),
        code('''api.show(C.step("stations"))
STATIONS, COMPARISONS, REDUCTION = C.stations, C.comparisons, C.reduction   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t('''
## 6 · Export the report tables and figures

Report tables (voltages before/after, residual current, split at 50 Hz, earth potential rises, shield current,
transformer, assessment quantities, equivalent sources) as an Excel workbook, a Word file, CSV and Markdown; figures
in final size without titles as PDF/SVG/PNG.
''', '''
## 6 · Berichtstabellen und Abbildungen exportieren

Berichtstabellen (Spannungen vor/nach, Erdschlussreststrom, Aufteilung 50 Hz, Erdungsspannungen, Schirmstrom, Trafo,
Bewertungsgrößen, Ersatzquellen) als Excel-Mappe, Word-Datei, CSV und Markdown; Abbildungen in Endgröße ohne Titel als
PDF/SVG/PNG.
''')),
        code('''api.show(C.step("export"))'''),
        md(t('''
## 7 · groundmeas: enter the measurements of the campaign

Every measurement of `MEASUREMENTS` as a staged fault test (`staged_fault_test`) in groundmeas – substation with the
fault current per order and the fault resistance, station also with the earth potential rise and touch voltage per
probe and frequency (fault-related part) and the shield current. Location, coordinates, asset type, voltage level and
distance to the substation come from the sites file of the campaign (created pre-filled from groundmeas the first
time – **enter coordinates for new locations**). At first only the overview (dry run); written with
`GROUNDMEAS_EXPORT = True` – after **one** backup copy of the database; measurements entered before are recognised and
skipped (`"replace"` renews the own entries), other entries are never changed.
''', '''
## 7 · groundmeas: Messungen der Kampagne eintragen

Jede Messung aus `MEASUREMENTS` als Erdschlussmessung (`staged_fault_test`) in groundmeas – UW mit dem Fehlerstrom je
Ordnung und dem Fehlerwiderstand, Station zusätzlich mit Erdungs-/Berührungsspannung je Sonde und Frequenz
(fehlerbedingter Anteil) und Schirmstrom. Ort, Koordinaten, Anlagentyp, Spannungsebene und Entfernung zum UW stehen in
der Messorte-Datei der Kampagne (wird beim ersten Mal aus groundmeas vorbelegt angelegt – für **neue Orte Koordinaten
eintragen**). Zuerst nur Übersicht (Trockenlauf); geschrieben wird mit `GROUNDMEAS_EXPORT = True` – nach **einer**
Sicherungskopie der Datenbank; schon eingetragene Messungen werden erkannt und übersprungen (`"replace"` erneuert die
eigenen Einträge), andere Einträge werden nie verändert.
''')),
        code('''api.show(C.step("groundmeas_export"))
PLANS = C.plans                        ''' + t("# the planned (or written) entries", "# die geplanten (bzw. geschriebenen) Einträge")),
        keyed("report-text", md(t('''
## 8 · Report (Word)

The report of the campaign as a Word file in `<report>`: title page, key results, contents, chapters 1 to 3 (setup
and procedure; results; assessment with the equivalent sources, the touch voltage at the stations, the uncertainties
and the summary) and appendices (data of the recordings, plausibility checks, symbols). Every number comes from the
objects of this notebook and the result files, waveforms and fault times from the raw recordings. Photos on site
(`PHOTOS`, file names in the media folder) are inserted, missing ones are framed placeholders; the recommendation stays
a highlighted placeholder until `REPORT["recommendation"]` gives it. With `REPORT_TEMPLATE` the report takes the
styles, header, footer and logo of your organisation. Open the file in Word and update the fields (contents, numbers of
figures and tables). Running this section again replaces an unchanged report; one saved in Word since is kept as
`<name>_<date>_<time>.docx`.
''', '''
## 8 · Bericht (Word)

Der Bericht der Kampagne als Word-Datei in `4_Bericht`: Titelseite, Kurzfassung, Inhalt, Kapitel 1 bis 3 (Aufbau und
Durchführung; Ergebnisse; Bewertung mit den Ersatzquellen, der Berührungsspannung an den Stationen, den Unsicherheiten
und der Zusammenfassung) und Anhänge (Messdaten, Plausibilitätsprüfung, Formelzeichen). Jede Zahl stammt aus den
Objekten dieses Notebooks und den Ergebnisdateien, Verläufe und Fehlerzeitpunkte aus den Rohdaten. Fotos vor Ort
(`PHOTOS`, Dateinamen im Medienordner) werden eingesetzt, fehlende sind gerahmte Platzhalter; die Empfehlung bleibt ein
markierter Platzhalter, bis `REPORT["recommendation"]` sie angibt. Mit `REPORT_TEMPLATE` übernimmt der Bericht
Formatvorlagen, Kopf- und Fußzeile und Logo der eigenen Organisation. Die Datei in Word öffnen und die Felder
aktualisieren (Inhaltsverzeichnis, Nummern der Abbildungen und Tabellen). Erneutes Ausführen ersetzt einen unveränderten
Bericht; ein seitdem in Word gespeicherter bleibt als `<Name>_<Datum>_<Uhrzeit>.docx` erhalten.
'''))),
        keyed("report", code('''api.show(C.step("report"))
REPORT_FILE, REPORT_OUT = C.report_file, C.report_out   ''' + t(
            "# the Word report (None: none) with its figures, placeholders and hints",
            "# der Word-Bericht (None: keiner) mit Abbildungen, Platzhaltern und Hinweisen"))),
    ]
    return _notebook(cells, lang, NAMES[lang][1])


# =========================================================================== forecast (optional part)
def forecast_notebook(lang: str, example: bool) -> nbf.NotebookNode:
    """The forecast notebook (optional part of groundfault): network model of a busbar and forecast."""
    t = (lambda en, de: en if lang == "en" else de)
    if example:
        conf = t('''NETWORK   = "Demo substation"            # name of the network model (substation, busbar)
DEMO      = True                         # create the demo campaign, a recorded earth fault and their result files if missing
CAMPAIGNS = ["2026-01-15_Demo"]          # campaigns whose staged fault tests calibrate the model (from the register)
TESTS     = None                         # None = the tests of CAMPAIGNS from the register; or a list of dict(campaign=…, measurement=…, Z=…)
# Recorded earth faults at the busbar (update): result files of evaluate_measurement.ipynb with the busbar voltages
# before and during the fault – no fault current needed; with coil currents also the fault current per order
FAULTS = [
    dict(campaign="2026-01-15_Demo", measurement="SUB_fault_10_000kHz"),
]
# Measurements to check the model with, e.g. a staged fault test at a location in the network:
# dict(campaign=…, measurement=<busbar recording>, Z=…, current=<recording with the fault current>, line=LINE)
CHECKS = []''', '''NETWORK   = "Demo-UW"                    # Name des Netzmodells (Umspannwerk, Sammelschiene)
DEMO      = True                         # Demo-Kampagne, einen aufgezeichneten Erdschluss und ihre Ergebnisdateien anlegen, falls sie fehlen
CAMPAIGNS = ["2026-01-15_Demo"]          # Kampagnen, deren Erdschlussversuche das Modell kalibrieren (aus dem Messregister)
TESTS     = None                         # None = die Versuche von CAMPAIGNS aus dem Messregister; oder eine Liste dict(campaign=…, measurement=…, Z=…)
# Aufgezeichnete Erdschlüsse an der Sammelschiene (Nachführung): Ergebnisdateien aus Messung_auswerten.ipynb mit den
# Sammelschienenspannungen vor und im Fehler – ohne Fehlerstrom; mit Spulenströmen auch der Fehlerstrom je Ordnung
FAULTS = [
    dict(campaign="2026-01-15_Demo", measurement="UW_Erdschluss_10_000kHz"),
]
# Messungen zur Prüfung des Modells, z. B. ein Erdschlussversuch an einem Ort im Netz:
# dict(campaign=…, measurement=<Aufzeichnung der Sammelschiene>, Z=…, current=<Aufzeichnung mit dem Fehlerstrom>, line=LINE)
CHECKS = []''')
        voltages = t('''{3: 30.0, 5: 250.0, 7: 130.0, 11: 40.0, 13: 30.0}   # demo values: 95 % quantiles in V (line-to-earth)''',
                     '''{3: 30.0, 5: 250.0, 7: 130.0, 11: 40.0, 13: 30.0}   # Demo-Werte: 95-%-Quantile in V (Leiter-Erde)''')
        line = t('''dict(name="Demo feeder, station 4", segments=[         # demo: 4 km cable, 1.5 km overhead line
    dict(length_km=4.0, R1=0.125, X1=0.11, R0=0.50, X0=0.40, C1_uF=0.30),
    dict(length_km=1.5, R1=0.30,  X1=0.35, R0=0.45, X0=1.20, C1_uF=0.01)])''', '''dict(name="Demo-Abgang, Station 4", segments=[         # Demo: 4 km Kabel, 1,5 km Freileitung
    dict(length_km=4.0, R1=0.125, X1=0.11, R0=0.50, X0=0.40, C1_uF=0.30),
    dict(length_km=1.5, R1=0.30,  X1=0.35, R0=0.45, X0=1.20, C1_uF=0.01)])''')
    else:
        conf = t('''NETWORK   = "<substation>"               # name of the network model (substation, busbar)
DEMO      = False
CAMPAIGNS = ["YYYY-MM-DD_Place"]         # campaigns whose staged fault tests calibrate the model (from the register)
TESTS     = None                         # None = the tests of CAMPAIGNS from the register; or a list of dict(campaign=…, measurement=…, Z=…)
# Recorded earth faults at the busbar (update): result files of evaluate_measurement.ipynb with the busbar voltages
# before and during the fault – no fault current needed; with coil currents also the fault current per order
FAULTS = [
    # dict(campaign="YYYY-MM-DD_Place", measurement="<recording>"),
]
# Measurements to check the model with, e.g. a staged fault test at a location in the network:
# dict(campaign=…, measurement=<busbar recording>, Z=…, current=<recording with the fault current>, line=LINE)
CHECKS = []''', '''NETWORK   = "<UW>"                       # Name des Netzmodells (Umspannwerk, Sammelschiene)
DEMO      = False
CAMPAIGNS = ["JJJJ-MM-TT_Ort"]           # Kampagnen, deren Erdschlussversuche das Modell kalibrieren (aus dem Messregister)
TESTS     = None                         # None = die Versuche von CAMPAIGNS aus dem Messregister; oder eine Liste dict(campaign=…, measurement=…, Z=…)
# Aufgezeichnete Erdschlüsse an der Sammelschiene (Nachführung): Ergebnisdateien aus Messung_auswerten.ipynb mit den
# Sammelschienenspannungen vor und im Fehler – ohne Fehlerstrom; mit Spulenströmen auch der Fehlerstrom je Ordnung
FAULTS = [
    # dict(campaign="JJJJ-MM-TT_Ort", measurement="<Aufzeichnung>"),
]
# Messungen zur Prüfung des Modells, z. B. ein Erdschlussversuch an einem Ort im Netz:
# dict(campaign=…, measurement=<Aufzeichnung der Sammelschiene>, Z=…, current=<Aufzeichnung mit dem Fehlerstrom>, line=LINE)
CHECKS = []''')
        voltages = t('''None   # harmonic voltages per order in V, e.g. {5: U_5, 7: U_7}, or a CSV file (None = no forecast)''',
                     '''None   # Oberschwingungsspannungen je Ordnung in V, z. B. {5: U_5, 7: U_7}, oder eine CSV-Datei (None = keine Prognose)''')
        line = t('''None   # fault location in the network: dict(name=…, segments=[dict(length_km=…, R1=…, X1=…, R0=…, X0=…, C1_uF=…)])''',
                 '''None   # Fehlerort im Netz: dict(name=…, segments=[dict(length_km=…, R1=…, X1=…, R0=…, X0=…, C1_uF=…)])''')
    conf += t('''
# optional per entry: name="…" (default: the measurement), meta=dict(…) (e.g. load, PV infeed, switching state),
# transformer="…" (transformer recording of the same earth fault by a second recorder: its upstream impedance Z_up),
# line=dict(…) (a test in the network: the line to its fault location)

# ---------------------------------------------------------------- model
ORDERS        = "auto"            # "auto" = odd orders ≥ 3 with at least MIN_CURRENT_A in the test, otherwise e.g. [3, 5, 7, 11, 13]
MIN_CURRENT_A = 0.3               # smallest current of an order for "auto" in A
HOW           = "median"          # Z_q over the earth faults: "median" | "mean" | "latest" (the last one added)
TWO_SOURCE    = "zero_sequence"   # orders with a source that arises in the fault: "zero_sequence" (3, 9, 15 …) | [orders] | None

# ---------------------------------------------------------------- forecast
VOLTAGES          = ''' + voltages + '''
VOLTAGE_REFERENCE = "LE"          # "LE" = line-to-earth | "LL" = line-to-line (divided by √3; no zero sequence)
CSV_OPTIONS       = dict(sep=";", decimal=",", index_col=0)   # reading a CSV file (pandas.read_csv): one column per order
QUANTILE          = 0.95          # quantile of a time series (and of the 10-min values of PQ_FILES)
PQ_FILES          = None          # export(s) of a PQ instrument at the busbar → VOLTAGES = quantile per order (largest loop/√3, or largest phase line-to-earth) × factor; relative to the work folder or absolute
PQ_TIMEZONE       = None          # time zone of the instrument clock, e.g. "Europe/Berlin" (None = time stamps as exported)
PQ_SERIES         = False         # True: every 10-min value of PQ_FILES (time series) → quantile QUANTILE of I_H and I_RES
Z_F               = 0.0           # fault impedance in Ω (0 = fault without resistance)
VOLTAGE_AT        = "busbar"      # where VOLTAGES were measured before the fault: "busbar" | "fault" (the fault location behind LINE)
FORM              = "complex"     # Z_q of the model: "complex" | "magnitude" (R_q = 0 with |Z_q| kept)
TRANSFER_IMPEDANCE = None         # {order: T_n} in Ω of a station (measured or calculated): its earth potential rise per order
LINE              = ''' + line + '''
# per-length values at 50 Hz (Ω/km, µF/km) give R constant, X ∝ m – not on the safe side; at the orders of interest give
# values of their own: per segment orders={5: dict(R1=…, X1=…, R0=…, X0=…)} (Ω/km at 250 Hz, X not divided by 5) or for
# the whole line loop={5: Z_qL} (Ω, e.g. measured with MODEL.line_from_fault(<recorded earth fault behind the line>))

# ---------------------------------------------------------------- margins and limits – defined by you
# groundfault contains no margins or limits. Not set (the values below), the forecast is shown without them.
MARGIN_A      = 0.0     # margin per order in A: a number or {order: A} (0.0 = none), e.g. from the checks of section 3
FACTOR        = 1.0     # factor s_Z on the current of the model (before MARGIN_A): a number or "tolerance" = s_Z of section 5 (1.0 = none)
TOLERANCE_COVERAGE   = None   # tolerance limit (section 5): share of the earth faults s_Z is to cover (0 … 1, None = no tolerance limit)
TOLERANCE_CONFIDENCE = None   # … and the confidence with which it covers them (0 … 1)
FUNDAMENTAL_A = None    # fundamental residual current in A (None = median of √(I_w² + I_v²) of the tests)
LIMITS        = ()      # limits of the residual current in A, e.g. (I_1, I_2)
PQ_SAFETY_FACTOR = 1.0  # factor on the quantile of the PQ measurement (1.0 = none)
PQ_FACTORS    = None    # factor on the quantile by the duration of the PQ measurement {minimum days: factor} (None = PQ_SAFETY_FACTOR)''', '''
# optional je Eintrag: name="…" (Standard: die Messung), meta=dict(…) (z. B. Last, PV-Einspeisung, Schaltzustand),
# transformer="…" (Trafoaufzeichnung desselben Erdschlusses, zweites Messgerät: deren Vorimpedanz Z_vor),
# line=dict(…) (ein Versuch im Netz: die Leitung bis zu seinem Fehlerort)

# ---------------------------------------------------------------- Modell
ORDERS        = "auto"            # "auto" = ungerade Ordnungen ≥ 3 mit mindestens MIN_CURRENT_A im Versuch, sonst z. B. [3, 5, 7, 11, 13]
MIN_CURRENT_A = 0.3               # kleinster Strom einer Ordnung für "auto" in A
HOW           = "median"          # Z_q über die Erdschlüsse: "median" | "mean" (Mittel) | "latest" (der zuletzt hinzugefügte)
TWO_SOURCE    = "zero_sequence"   # Ordnungen mit einer im Fehler entstehenden Quelle: "zero_sequence" (3, 9, 15 …) | [Ordnungen] | None

# ---------------------------------------------------------------- Prognose
VOLTAGES          = ''' + voltages + '''
VOLTAGE_REFERENCE = "LE"          # "LE" = Leiter-Erde | "LL" = Leiter-Leiter (durch √3 geteilt; ohne Nullsystem)
CSV_OPTIONS       = dict(sep=";", decimal=",", index_col=0)   # Lesen einer CSV-Datei (pandas.read_csv): eine Spalte je Ordnung
QUANTILE          = 0.95          # Quantil einer Zeitreihe (und der 10-min-Werte von PQ_FILES)
PQ_FILES          = None          # Export(e) eines PQ-Messgeräts an der Sammelschiene → VOLTAGES = Quantil je Ordnung (größte Schleife/√3 bzw. größter Leiter Leiter-Erde) × Faktor; relativ zum Arbeitsordner oder absolut
PQ_TIMEZONE       = None          # Zeitzone der Geräteuhr, z. B. "Europe/Berlin" (None = Zeitstempel wie exportiert)
PQ_SERIES         = False         # True: jeder 10-min-Wert von PQ_FILES (Zeitreihe) → Quantil QUANTILE von I_H und I_RES
Z_F               = 0.0           # Fehlerimpedanz in Ω (0 = Fehler ohne Widerstand)
VOLTAGE_AT        = "busbar"      # wo VOLTAGES vor dem Fehler gemessen wurden: "busbar" (Sammelschiene) | "fault" (Fehlerort hinter LINE)
FORM              = "complex"     # Z_q des Modells: "complex" | "magnitude" (R_q = 0 bei unverändertem |Z_q|)
TRANSFER_IMPEDANCE = None         # {Ordnung: T_n} in Ω einer Station (gemessen oder berechnet): ihre Erdungsspannung je Ordnung
LINE              = ''' + line + '''
# Beläge bei 50 Hz (Ω/km, µF/km) heißen R konstant, X ∝ m – nicht auf der sicheren Seite; für die wichtigen Ordnungen
# eigene Werte angeben: je Abschnitt orders={5: dict(R1=…, X1=…, R0=…, X0=…)} (Ω/km bei 250 Hz, X nicht durch 5 geteilt)
# oder für die ganze Leitung loop={5: Z_qL} (Ω, z. B. gemessen mit MODEL.line_from_fault(<Erdschluss hinter der Leitung>))

# ---------------------------------------------------------------- Zuschläge und Grenzwerte – selbst festlegen
# groundfault enthält keine Zuschläge oder Grenzwerte. Nicht gesetzt (die Werte unten), zeigt die Prognose sie nicht.
MARGIN_A      = 0.0     # Zuschlag je Ordnung in A: eine Zahl oder {Ordnung: A} (0.0 = keiner), z. B. aus der Prüfung in Abschnitt 3
FACTOR        = 1.0     # Faktor s_Z auf den Strom des Modells (vor MARGIN_A): eine Zahl oder "tolerance" = s_Z aus Abschnitt 5 (1.0 = keiner)
TOLERANCE_COVERAGE   = None   # Toleranzgrenze (Abschnitt 5): Anteil der Erdschlüsse, den s_Z abdecken soll (0 … 1, None = keine Toleranzgrenze)
TOLERANCE_CONFIDENCE = None   # … und das Vertrauen, mit dem er sie abdeckt (0 … 1)
FUNDAMENTAL_A = None    # Grundschwingungsreststrom in A (None = Median von √(I_w² + I_v²) der Versuche)
LIMITS        = ()      # Grenzwerte des Reststroms in A, z. B. (I_1, I_2)
PQ_SAFETY_FACTOR = 1.0  # Faktor auf das Quantil der PQ-Messung (1.0 = keiner)
PQ_FACTORS    = None    # Faktor auf das Quantil nach Dauer der PQ-Messung {Mindesttage: Faktor} (None = PQ_SAFETY_FACTOR)''')
    cells = [
        md(t('''
# Forecast of the harmonic residual current – network model of a busbar

An **optional part** of groundfault: it builds on the **result files** of the single evaluations
(`evaluate_measurement.ipynb`, section 7) and needs nothing else of the evaluation. The **network model** of the
earth-fault loop at a busbar per harmonic order is calibrated with the staged fault tests, updated with every earth
fault recorded at the busbar and checked; from harmonic voltages – e.g. the 95 % quantiles of a power-quality
measurement – it forecasts the **harmonic residual current** I_H and the residual current I_RES of an earth fault at
the busbar or behind a line. Reference copy: `templates/network_model_forecast_DEFAULT.ipynb`. Method and
equivalent circuits: online documentation, *Forecast*.

1. **Calibration** with the staged fault tests of the campaigns (fault current measured): sequence impedances
   Z_0, Z_1, Z_2 per order from the changes of the busbar voltages, Z_q = (Z_0 + Z_1 + Z_2)/3; at the orders of the
   zero sequence also the source that only exists during the fault (saturating coils and transformers).
2. **Checks between the tests** – the deviations show the margin a forecast needs.
3. **Recorded earth faults** (busbar voltages, e.g. of a disturbance recorder): Z_1, Z_2, Z_q updated, the fault
   current estimated (with coil currents by the node rule at every order) and the forecast checked at each of them.
4. **Checks with other measurements**, e.g. a staged fault test at a location in the network.
5. **Forecast** of I_H and I_RES (one value per order or a time series; at the busbar or behind `LINE`).
6. **Save** the model file and the tables in the forecast folder of the work folder.
''', '''
# Prognose des Oberschwingungsreststroms – Netzmodell einer Sammelschiene

Ein **optionaler Teil** von groundfault: Er baut auf den **Ergebnisdateien** der Einzelauswertungen auf
(`Messung_auswerten.ipynb`, Abschnitt 7) und braucht sonst nichts von der Auswertung. Das **Netzmodell** der
Erdschlussschleife an einer Sammelschiene je Oberschwingungsordnung wird mit den Erdschlussversuchen kalibriert, mit
jedem an der Sammelschiene aufgezeichneten Erdschluss nachgeführt und geprüft; aus Oberschwingungsspannungen – z. B.
den 95-%-Quantilen einer Netzqualitätsmessung – prognostiziert es den **Oberschwingungsreststrom** I_H und den
Reststrom I_RES eines Erdschlusses an der Sammelschiene oder hinter einer Leitung. Ausgangsfassung:
`Vorlagen/Netzmodell_Prognose_DEFAULT.ipynb`. Verfahren und Ersatzschaltbilder: Online-Dokumentation, *Forecast*.

1. **Kalibrierung** mit den Erdschlussversuchen der Kampagnen (Fehlerstrom gemessen): Sequenzimpedanzen Z_0, Z_1, Z_2
   je Ordnung aus den Änderungen der Sammelschienenspannungen, Z_q = (Z_0 + Z_1 + Z_2)/3; bei den Ordnungen des
   Nullsystems zusätzlich die Quelle, die nur im Fehler besteht (sättigende Spulen und Wandler).
2. **Prüfung zwischen den Versuchen** – die Abweichungen zeigen, welchen Zuschlag eine Prognose braucht.
3. **Aufgezeichnete Erdschlüsse** (Sammelschienenspannungen, z. B. eines Störschreibers): Z_1, Z_2, Z_q nachgeführt,
   der Fehlerstrom geschätzt (mit Spulenströmen über die Knotenregel bei jeder Ordnung) und die Prognose an jedem von
   ihnen geprüft.
4. **Prüfung mit weiteren Messungen**, z. B. einem Erdschlussversuch an einem Ort im Netz.
5. **Prognose** von I_H und I_RES (ein Wert je Ordnung oder eine Zeitreihe; an der Sammelschiene oder hinter `LINE`).
6. Modelldatei und Tabellen im Prognoseordner des Arbeitsordners **speichern**.
''')),
        code(setup(lang, forecast=True)),
        md(t("## 1 · Configuration", "## 1 · Konfiguration")),
        code(conf),
        md(t('''
## 2 · Calibration with the staged fault tests

Per test and order the **B method**: Z_s = 3·p_s·ΔU_s/I (s = zero, positive, negative sequence; ΔU = change of the
busbar voltage during the fault, I = fault current, p_s = phase factor of the faulted phase). The source is the
pre-fault voltage of the faulted phase, U_q = −Σ p_s·U_pre,s. At the orders of `TWO_SOURCE` the tests with different
additional impedances also separate the source U_s that arises in the fault (`two_source`); with only one additional
impedance the measured current is used for every fault impedance (`constant`). With coil currents in the tests the
admittance of the network without the coils, Y_0,net = (I − I_coil)/(3·ΔU_0), is kept for the node rule (section 4).
''', '''
## 2 · Kalibrierung mit den Erdschlussversuchen

Je Versuch und Ordnung das **B-Verfahren**: Z_s = 3·p_s·ΔU_s/I (s = Null-, Mit-, Gegensystem; ΔU = Änderung der
Sammelschienenspannung im Fehler, I = Fehlerstrom, p_s = Phasenfaktor des Fehlerleiters). Quelle ist die
Vorfehlerspannung des Fehlerleiters, U_q = −Σ p_s·U_pre,s. Bei den Ordnungen von `TWO_SOURCE` trennen Versuche mit
verschiedener Zusatzimpedanz zusätzlich die im Fehler entstehende Quelle U_s ab (`zwei Quellen`); mit nur einer
Zusatzimpedanz gilt der gemessene Strom für jede Fehlerimpedanz (`konstant`). Mit Spulenströmen in den Versuchen wird
die Admittanz des Netzes ohne die Spulen, Y_0,Netz = (I − I_Spule)/(3·ΔU_0), für die Knotenregel (Abschnitt 4)
behalten.
''')),
        code(t("# the settings of section 1 – after a change, run the notebook again from here",
               "# die Einstellungen aus Abschnitt 1 – nach einer Änderung das Notebook ab hier neu ausführen") + '''
N = api.NetworkModelWorkflow(WS, api.NetworkModelSettings.from_variables(globals()))
api.show(N.step("calibration"))
MODEL = N.model                        ''' + t("# the network model (forecast, add_fault, line_from_fault, save)",
                                           "# das Netzmodell (forecast, add_fault, line_from_fault, save)")),
        md(t('''
## 3 · Checks between the tests

Every test is forecast from its own pre-fault voltage and additional impedance with the model of other tests:
`loo` = model of all other tests, `pairwise` = model of one other test (every pair), `chain` = Z_0 of one test, Z_q
from the busbar voltages of a second one (as a recorded earth fault), forecast for a third. `deviation_A` = forecast
− measured: **negative values are underestimates**. The largest underestimate per order of `loo` – a model of the
other tests, like the forecast with all of them – is a basis for your margin `MARGIN_A`; `pairwise` and `chain` show
how far a single test or an update with a recorded earth fault carries (with one test the orders of the zero sequence
keep the current of that test). The row `I_H` is the whole harmonic content (orders not modelled included).
''', '''
## 3 · Prüfung zwischen den Versuchen

Jeder Versuch wird aus seiner eigenen Vorfehlerspannung und Zusatzimpedanz mit dem Modell anderer Versuche
prognostiziert: `alle anderen` = Modell aller übrigen Versuche, `paarweise` = Modell eines anderen Versuchs (jedes
Paar), `Lernkette` = Z_0 eines Versuchs, Z_q aus den Sammelschienenspannungen eines zweiten (wie ein aufgezeichneter
Erdschluss), Prognose für einen dritten. `Abweichung_A` = Prognose − Messung: **negative Werte sind
Unterschätzungen**. Die größte Unterschätzung je Ordnung von `alle anderen` – ein Modell der übrigen Versuche, wie
die Prognose mit allen – ist eine Grundlage für den eigenen Zuschlag `MARGIN_A`; `paarweise` und `Lernkette` zeigen,
wie weit ein einzelner Versuch oder eine Nachführung mit einem aufgezeichneten Erdschluss trägt (mit einem Versuch
behalten die Ordnungen des Nullsystems den Strom dieses Versuchs). Die Zeile `I_H` ist der gesamte
Oberschwingungsanteil (nicht modellierte Ordnungen eingeschlossen).
''')),
        code('''api.show(N.step("cross_checks"))
CROSS_CHECKS = N.cross_checks          ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t('''
## 4 · Recorded earth faults

An earth fault of the network recorded at the busbar – line-to-earth voltages before and during the fault, evaluated
with `evaluate_measurement.ipynb` (pre-fault and steady-state interval; a fault current is not needed). With Z_0 of
the tests: Z_s = Z_0·p_s·ΔU_s/ΔU_0. The **fault current** of the earth fault (`I_estimated_A`): with the coil currents
in the recording and in the tests by the **node rule** of the zero sequence, I_F = 3·Y_0,net·ΔU_0 + I_coil – at every
order, also where a source arises in the fault –, otherwise 3·|ΔU_0|/|Z_0|. The orders of `TWO_SOURCE` are not
updated. A recording with the line currents of the transformer – or `transformer=` – also gives the upstream impedance
Z_up and with it the MV network Z_down. Each earth fault then **checks the forecast**: the model of all other earth
faults forecasts it from its own pre-fault voltage with the fault impedance 0 (the fault impedance of a natural earth
fault is not known – its current can only be smaller).
''', '''
## 4 · Aufgezeichnete Erdschlüsse

Ein an der Sammelschiene aufgezeichneter Erdschluss des Netzes – Leiter-Erde-Spannungen vor und im Fehler,
ausgewertet mit `Messung_auswerten.ipynb` (Vorfehler- und stationärer Bereich; ein Fehlerstrom ist nicht nötig). Mit
Z_0 der Versuche: Z_s = Z_0·p_s·ΔU_s/ΔU_0. Der **Fehlerstrom** des Erdschlusses (`I_geschaetzt_A`): mit Spulenströmen
in der Aufzeichnung und in den Versuchen über die **Knotenregel** des Nullsystems, I_F = 3·Y_0,Netz·ΔU_0 + I_Spule –
bei jeder Ordnung, auch wo im Fehler eine Quelle entsteht –, sonst 3·|ΔU_0|/|Z_0|. Die Ordnungen von `TWO_SOURCE`
werden nicht nachgeführt. Eine Aufzeichnung mit den Leiterströmen des Trafos – oder `transformer=` – liefert
zusätzlich die Vorimpedanz Z_vor und damit das MS-Netz Z_MS. Jeder Erdschluss **prüft dann die Prognose**: Das Modell
aller anderen Erdschlüsse prognostiziert ihn aus seiner eigenen Vorfehlerspannung mit der Fehlerimpedanz 0 (die
Fehlerimpedanz eines natürlichen Erdschlusses ist unbekannt – sein Strom kann nur kleiner sein).
''')),
        code('''api.show(N.step("faults"))
FAULT_CHECKS = N.fault_checks          ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t('''
## 5 · Checks with other measurements

A measurement that is not part of the model – e.g. a staged fault test at a location in the network: the busbar
voltages of the substation recording (`measurement`), the fault current of the recording at the fault location
(`current`, magnitudes per order) and the line to the fault location (`line`). The model forecasts the fault current
from the pre-fault voltage of the busbar, the fault impedance `Z` and the line, Z_q + (2·Z_1L + Z_0L)/3 + Z_F. For an
entry with a line the busbar voltages of the same fault also measure the line per order (`MODEL.line_from_fault`):
Z_qL,m = −U_ph,bus,m/I_F,m − Z_F with the fault current from the busbar (node rule, otherwise 3·ΔU_0/Z_0 at the orders
without a source in the fault). `LINE_MEASURED` holds the values – as `loop=` of a line they give the forecast its own
values per order.
''', '''
## 5 · Prüfung mit weiteren Messungen

Eine Messung, die nicht Teil des Modells ist – z. B. ein Erdschlussversuch an einem Ort im Netz: die
Sammelschienenspannungen der UW-Aufzeichnung (`measurement`), der Fehlerstrom der Aufzeichnung am Fehlerort
(`current`, Beträge je Ordnung) und die Leitung bis zum Fehlerort (`line`). Das Modell prognostiziert den Fehlerstrom
aus der Vorfehlerspannung der Sammelschiene, der Fehlerimpedanz `Z` und der Leitung, Z_q + (2·Z_1L + Z_0L)/3 + Z_F. Für
einen Eintrag mit Leitung messen die Sammelschienenspannungen desselben Fehlers auch die Leitung je Ordnung
(`MODEL.line_from_fault`): Z_qL,m = −U_L,SS,m/I_F,m − Z_F mit dem Fehlerstrom aus der Sammelschiene (Knotenregel, sonst
3·ΔU_0/Z_0 bei den Ordnungen ohne Quelle im Fehler). `LINE_MEASURED` enthält die Werte – als `loop=` einer Leitung geben
sie der Prognose eigene Werte je Ordnung.
''')),
        code('''api.show(N.step("checks"))
VERIFY, LINE_TABLE, LINE_MEASURED = N.verify_table, N.line_table, N.line_measured   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        keyed("tolerance-text", md(t('''
### Factor s_Z from the comparisons (one-sided tolerance limit)

Every comparison of sections 3 to 5 gives a ratio q = I_forecast/I_measured of I_H, with forecasts without margin and
factor: the tests left out one at a time, the recorded earth faults and the further measurements. Taking ln q as
normally distributed, the one-sided tolerance limit gives the factor s_Z = exp(k_N·s − m) (m and s: mean and standard
deviation of ln q, k_N: tolerance factor for N ratios) with which the forecast covers the share `TOLERANCE_COVERAGE` of
the earth faults with the confidence `TOLERANCE_CONFIDENCE` – both your choice; without them there is no factor.
`FACTOR = "tolerance"` applies it in section 6. The table of the ratios names no measurement, only the network
(`NETWORK` – choose a label for it before the table leaves your company), and can be pooled with those of other
networks.
''', '''
### Faktor s_Z aus den Vergleichen (einseitige Toleranzgrenze)

Jeder Vergleich der Abschnitte 3 bis 5 gibt ein Verhältnis q = I_Prognose/I_gemessen von I_H, mit Prognosen ohne
Zuschlag und Faktor: die einzeln ausgelassenen Versuche, die aufgezeichneten Erdschlüsse und die weiteren Messungen. Mit
ln q als normalverteilt ergibt die einseitige Toleranzgrenze den Faktor s_Z = exp(k_N·s − m) (m und s: Mittel und
Standardabweichung von ln q, k_N: Toleranzfaktor für N Verhältnisse), mit dem die Prognose den Anteil
`TOLERANCE_COVERAGE` der Erdschlüsse mit dem Vertrauen `TOLERANCE_CONFIDENCE` abdeckt – beides selbst festlegen; ohne sie
gibt es keinen Faktor. `FACTOR = "tolerance"` wendet ihn in Abschnitt 6 an. Die Tabelle der Verhältnisse nennt keine
Messung, nur das Netz (`NETWORK` – vor der Weitergabe eine Kennung dafür wählen), und lässt sich mit denen anderer Netze
zusammenfassen.
'''))),
        keyed("tolerance", code('''api.show(N.step("tolerance"))
TOLERANCE = N.tolerance                ''' + t("# s_Z: TOLERANCE.factor (None without coverage and confidence)",
                                           "# s_Z: TOLERANCE.factor (None ohne Anteil und Vertrauen)"))),
        md(t('''
## 6 · Forecast of the harmonic residual current

Harmonic voltages of the busbar per order (line-to-earth, the largest of the three phases): one value per order –
e.g. the 95 % quantile of a power-quality measurement – or a time series (CSV file, one column per order such as
`U_H5`; the last number of a column name is the order). Per order |I_F,m| = s_Z·(|U_m| + |U_s,m|)/|Z_q,m + Z_qL,m +
Z_F| + margin (Z_qL = 0 at the busbar, (2·Z_1L + Z_0L)/3 behind `LINE`; s_Z = `FACTOR`), then I_H = √(Σ I_F,m² +
I_rest²) with I_rest = harmonic content of the tests outside the forecast orders and I_RES = √(I_1² + I_H²). A time
series gives the quantile `QUANTILE` of the time series of I_H and I_RES. `VOLTAGE_AT` says where the voltages were
measured: the source of the loop is the voltage at the fault location – behind a line the busbar voltage stands in for
it, and a hint says so. `FORM = "magnitude"` takes R_q = 0 with |Z_q| kept, and `TRANSFER_IMPEDANCE` {order: T_n}
gives the earth potential rise U_E,n = T_n·I_F,n of a station in the table. With `PQ_FILES` the orders of the positive or negative sequence
get the quantile of the PQ measurement (times the factor of `PQ_FACTORS`); the zero sequence (3, 9, 15 …) – it arises
in the earth fault – and the even orders keep the pre-fault voltage of the tests (not scaled). A PQ measurement shorter
than every duration of `PQ_FACTORS` (gapless values) is not valid and gives no voltages.
''', '''
## 6 · Prognose des Oberschwingungsreststroms

Oberschwingungsspannungen der Sammelschiene je Ordnung (Leiter-Erde, die größte der drei Phasen): ein Wert je Ordnung
– z. B. das 95-%-Quantil einer Netzqualitätsmessung – oder eine Zeitreihe (CSV-Datei, eine Spalte je Ordnung wie
`U_H5`; die letzte Zahl eines Spaltennamens ist die Ordnung). Je Ordnung |I_F,m| = s_Z·(|U_m| + |U_s,m|)/|Z_q,m +
Z_qL,m + Z_F| + Zuschlag (Z_qL = 0 an der Sammelschiene, (2·Z_1L + Z_0L)/3 hinter `LINE`; s_Z = `FACTOR`), dann
I_H = √(Σ I_F,m² + I_Rest²) mit I_Rest = Oberschwingungsanteil der Versuche außerhalb der Prognoseordnungen und
I_RES = √(I_1² + I_H²). Eine Zeitreihe ergibt das Quantil `QUANTILE` der Zeitreihe von I_H und I_RES. `VOLTAGE_AT` sagt,
wo die Spannungen gemessen wurden: Quelle der Schleife ist die Spannung am Fehlerort – hinter einer Leitung steht die
Sammelschienenspannung für sie, und ein Hinweis sagt es. `FORM = "magnitude"` nimmt R_q = 0 bei unverändertem |Z_q|,
und `TRANSFER_IMPEDANCE` {Ordnung: T_n} gibt in der Tabelle die Erdungsspannung U_E,n = T_n·I_F,n einer Station. Mit `PQ_FILES` erhalten die Ordnungen des Mit-
oder Gegensystems das Quantil der PQ-Messung (mal Faktor aus `PQ_FACTORS`); das Nullsystem (3, 9, 15 …) – es entsteht
im Erdschluss – und die geraden Ordnungen behalten die Vorfehlerspannung der Versuche (nicht skaliert). Eine PQ-Messung
kürzer als jede Dauer von `PQ_FACTORS` (lückenlose Werte) ist nicht gültig und liefert keine Spannungen.
''')),
        code('''api.show(N.step("forecast"))
FORECASTS, FORECAST_TABLE, PQ = N.forecasts, N.forecast_table, N.pq   ''' + t("# for your own analyses", "# für eigene Auswertungen")),
        md(t("## 7 · Save the model and export the tables", "## 7 · Modell speichern und Tabellen exportieren")),
        code('''api.show(N.step("save"))'''),
    ]
    return _notebook(cells, lang, FORECAST_NAMES[lang][0])


def _aligned(text: str, column: int = 32) -> str:
    """Configuration lines with their comments from ``column`` on (one space after a longer assignment)."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"^([A-Z][A-Z0-9_]* *= .*?) +(# .*)$", line)
        out.append(m.group(1).ljust(column - 1) + " " + m.group(2) if m and m.group(1).count('"') % 2 == 0
                   else line)
    return "\n".join(out)


def without_fault_notebook(lang: str, example: bool) -> nbf.NotebookNode:
    """The forecast notebook without an earth fault (optional part of groundfault): V3 from the transformer node."""
    t = (lambda en, de: en if lang == "en" else de)
    if example:
        raw = t("campaigns/2026-03-10_Demo/raw/SUB", "01_Messkampagnen/2026-03-10_Demo/1_Rohdaten/UW")
        v = dict(NETWORK=t('"Demo substation"', '"Demo-UW"'), DEMO="True", U_N="20e3", U_LE="20e3 / 3 ** 0.5",
                 I_C="700.0", I_L="735.0", D="0.03", R_HV="0.03", X_HV="0.12", RESISTANCE='"constant"', U_K="0.18",
                 S_RT="40e6", VOLTAGES="{5: 250.0, 7: 130.0}", Z_F="(0.0, 2.5, 5.0)",
                 RECORDINGS='"%s/TRU_*.cfg"' % raw,
                 REFERENCE='dict(recording="%s/TRU_02h_10_000kHz.cfg", channel="I1", reference="IRef")' % raw,
                 data=t(" (demo values)", " (Demo-Werte)"),
                 voltages=t("demo values: 95 % quantiles in V (line-to-earth), e.g. of a power-quality measurement",
                            "Demo-Werte: 95-%-Quantile in V (Leiter-Erde), z. B. einer Netzqualitätsmessung"),
                 recordings=t("demo: pattern relative to the work folder, or a list of .cfg or .mat paths or of phasor "
                              "files",
                              "Demo: Muster relativ zum Arbeitsordner oder eine Liste von .cfg- oder .mat-Pfaden oder "
                              "Zeigerdateien"),
                 reference=t("reference clamp parallel to a transformer current (demo: in the first recording) – gives "
                             "the angle error\n# per order; None = CT_ANGLE",
                             "Referenzzange parallel zu einem Trafostrom (Demo: in der ersten Aufzeichnung) – gibt den "
                             "Winkelfehler\n# je Ordnung; None = CT_ANGLE"))
    else:
        v = dict(NETWORK=t('"<substation>"', '"<UW>"'), DEMO="False", U_N="None", U_LE="None", I_C="None",
                 I_L="None", D="None", R_HV="None", X_HV="None", RESISTANCE="None", U_K="None", S_RT="None",
                 VOLTAGES="None", Z_F="(0.0,)", RECORDINGS="[]", REFERENCE="None", data="",
                 voltages=t("harmonic voltages per order in V (line-to-earth), e.g. {5: U_5, 7: U_7} (None = no "
                            "forecast)",
                            "Oberschwingungsspannungen je Ordnung in V (Leiter-Erde), z. B. {5: U_5, 7: U_7} (None = "
                            "keine Prognose)"),
                 recordings=t('pattern relative to the work folder (e.g. "campaigns/<campaign>/raw/<folder>/*.cfg", '
                              '"…/*.mat" or "…/*.phasors.npz") or a list of paths',
                              'Muster relativ zum Arbeitsordner (z. B. "01_Messkampagnen/<Kampagne>/1_Rohdaten/'
                              '<Ordner>/*.cfg", "…/*.mat" oder "…/*.phasors.npz") oder Liste von Pfaden'),
                 reference=t("reference clamp: dict(recording=…, channel=<transformer current>, reference=<clamp>) – "
                             "gives the angle error\n# per order; None = CT_ANGLE",
                             "Referenzzange: dict(recording=…, channel=<Trafostrom>, reference=<Zange>) – gibt den "
                             "Winkelfehler\n# je Ordnung; None = CT_ANGLE"))
    conf = t('''NETWORK = @NETWORK@ # name of the network (substation, busbar) – also the sub-folder of the forecast folder
DEMO    = @DEMO@ # create demo recordings of the undisturbed transformer node if missing

# ---------------------------------------------------------------- network data@data@
U_N    = @U_N@ # nominal voltage of the MV network in V
U_LE   = @U_LE@ # line-to-earth voltage (fundamental) in V
I_C    = @I_C@ # capacitive earth-fault current in A (coil controller)
I_L    = @I_L@ # coil current in A (coil controller; None = I_C, tuned)
D      = @D@ # damping I_w/I_C (coil controller) of the zero sequence
Z0_DAMPING = "series" # how D acts at the orders: "series" = resistance d·X_C0, "parallel" = conductance d/X_C0 (larger current)
# HV network: R and X at the fundamental from the short-circuit calculation (c = 1.1), referred to the MV side
R_HV   = @R_HV@ # resistance of the HV network in Ω
X_HV   = @X_HV@ # reactance of the HV network in Ω
RESISTANCE = @RESISTANCE@ # your rule for the resistances at order m: "constant" (R_m = R) | "proportional" (R_m = m·R)
# transformer from its rating plate (or from the recordings, Z_T_FROM_RECORDINGS)
U_K    = @U_K@ # short-circuit voltage of the transformer (0.18 = 18 %)
S_RT   = @S_RT@ # rated power of the transformer in VA
U_RT   = None # rated voltage of the transformer's MV winding in V (rating plate, e.g. 21e3; None = U_N)
R_T    = None # resistance of the transformer at the fundamental in Ω, MV side (None = X_T alone)

# ---------------------------------------------------------------- harmonic voltages and fault impedances
ORDERS   = (5, 7) # orders of the positive and negative sequence (not 3, 9, 15 …: their source arises in the fault)
VOLTAGES = @VOLTAGES@ # @voltages@
Z_F      = @Z_F@ # fault impedances in Ω
PQ_FILES    = None # export(s) of a PQ instrument at the busbar → VOLTAGES (quantile × factor); relative to the work folder or absolute
PQ_TIMEZONE = None # time zone of the instrument clock, e.g. "Europe/Berlin" (None = time stamps as exported)
PQ_QUANTILE = 0.95 # quantile of the 10-min values
ZERO_SEQUENCE_A = None # {order: A} for orders of the zero sequence from your own source, e.g. a staged test (None = none)
TRANSFER_IMPEDANCE = None # {order: T_n} in Ω of a station (measured or calculated): its earth potential rise per order

# ---------------------------------------------------------------- V3: undisturbed recordings of the transformer node
RECORDINGS = @RECORDINGS@ # @recordings@
SIGN       = None # polarity of the transformer currents: +1 as measured, −1 reversed (None = from all recordings)
CT_ANGLE   = None # angle error of the transformer current transformers in degrees: one value or {order: angle}
REFERENCE  = @REFERENCE@
# @reference@
INTERVALS  = None # undisturbed ranges in s per recording, {file name: [(t0, t1), …]} – for a recording with an
                                # earth fault the ranges before and after it (None = the whole recordings)
SECTIONS_S = None # length in s of the sections a recording is cut into, each an estimate of its own (None = whole recordings)
V3_SEQUENCE = "natural" # sequence of each order for V3: "natural" or "other" (where the MV sources drive the natural one)
Z_T_FROM_RECORDINGS = None # transformer impedance from the recordings (KVL across the transformer): True, False or
                                # None = only without the rating plate (U_K, S_RT)
UPSTREAM_RECORDINGS = None # file names of recordings in which the MV side drives the variation (small hv_share) – check of Z_up
QUANTILE   = None # quantile of V3 over the recordings or sections, 0 … 1 (None = the pooled estimate only)

# ---------------------------------------------------------------- limits – defined by you
# groundfault contains no limits. Not set (the values below), the notebook lists the values without assessing them.
MIN_HV_SHARE  = None # V3: smallest share of the HV-driven variation of a reliable recording (None = not assessed)
FUNDAMENTAL_A = None # fundamental residual current in A for I_RES (None = I_H only)
LIMITS        = () # limits of the residual current in A, e.g. (I_1, I_2)
PQ_SAFETY_FACTOR = 1.0 # factor on the quantile of the PQ measurement (1.0 = none)
PQ_FACTORS    = None # factor on the quantile by the duration of the PQ measurement {minimum days: factor} (None = PQ_SAFETY_FACTOR)''',
             '''NETWORK = @NETWORK@ # Name des Netzes (Umspannwerk, Sammelschiene) – auch der Unterordner des Prognoseordners
DEMO    = @DEMO@ # Demo-Aufzeichnungen des ungestörten Trafoknotens anlegen, falls sie fehlen

# ---------------------------------------------------------------- Netzdaten@data@
U_N    = @U_N@ # Nennspannung des MS-Netzes in V
U_LE   = @U_LE@ # Leiter-Erde-Spannung (Grundschwingung) in V
I_C    = @I_C@ # kapazitiver Erdschlussstrom in A (Spulenregler)
I_L    = @I_L@ # Spulenstrom in A (Spulenregler; None = I_C, abgestimmt)
D      = @D@ # Dämpfung I_w/I_C (Spulenregler) des Nullsystems
Z0_DAMPING = "series" # Wirkung von D bei den Ordnungen: "series" = Reihenwiderstand d·X_C0, "parallel" = Leitwert d/X_C0 (größerer Strom)
# HS-Netz: R und X bei der Grundschwingung aus der Kurzschlussrechnung (c = 1,1), bezogen auf die MS-Seite
R_HV   = @R_HV@ # Resistanz des HS-Netzes in Ω
X_HV   = @X_HV@ # Reaktanz des HS-Netzes in Ω
RESISTANCE = @RESISTANCE@ # Ihre Regel für die Resistanzen bei Ordnung m: "constant" (R_m = R) | "proportional" (R_m = m·R)
# Trafo vom Typschild (oder aus den Aufzeichnungen, Z_T_FROM_RECORDINGS)
U_K    = @U_K@ # Kurzschlussspannung des Trafos (0.18 = 18 %)
S_RT   = @S_RT@ # Bemessungsleistung des Trafos in VA
U_RT   = None # Bemessungsspannung der MS-Wicklung des Trafos in V (Typschild, z. B. 21e3; None = U_N)
R_T    = None # Resistanz des Trafos bei der Grundschwingung in Ω, MS-Seite (None = nur X_T)

# ---------------------------------------------------------------- Oberschwingungsspannungen und Fehlerimpedanzen
ORDERS   = (5, 7) # Ordnungen des Mit- und Gegensystems (nicht 3, 9, 15 …: deren Quelle entsteht im Fehler)
VOLTAGES = @VOLTAGES@ # @voltages@
Z_F      = @Z_F@ # Fehlerimpedanzen in Ω
PQ_FILES    = None # Export(e) eines PQ-Messgeräts an der Sammelschiene → VOLTAGES (Quantil × Faktor); relativ zum Arbeitsordner oder absolut
PQ_TIMEZONE = None # Zeitzone der Geräteuhr, z. B. "Europe/Berlin" (None = Zeitstempel wie exportiert)
PQ_QUANTILE = 0.95 # Quantil der 10-min-Werte
ZERO_SEQUENCE_A = None # {Ordnung: A} für Ordnungen des Nullsystems aus eigener Quelle, z. B. einem Versuch (None = keine)
TRANSFER_IMPEDANCE = None # {Ordnung: T_n} in Ω einer Station (gemessen oder berechnet): ihre Erdungsspannung je Ordnung

# ---------------------------------------------------------------- V3: ungestörte Aufzeichnungen des Trafoknotens
RECORDINGS = @RECORDINGS@ # @recordings@
SIGN       = None # Polarität der Trafoströme: +1 wie gemessen, −1 umgekehrt (None = aus allen Aufzeichnungen)
CT_ANGLE   = None # Winkelfehler der Trafostromwandler in Grad: ein Wert oder {Ordnung: Winkel}
REFERENCE  = @REFERENCE@
# @reference@
INTERVALS  = None # ungestörte Bereiche in s je Aufzeichnung, {Dateiname: [(t0, t1), …]} – bei einer Aufzeichnung
                                # mit Erdschluss die Bereiche davor und danach (None = ganze Aufzeichnungen)
SECTIONS_S = None # Länge in s der Abschnitte, in die eine Aufzeichnung geteilt wird, jeder eine eigene Schätzung (None = ganze Aufzeichnungen)
V3_SEQUENCE = "natural" # Drehsystem je Ordnung für V3: "natural" (natürliches) oder "other" (das andere – wenn die
                                # Quellen des MS-Netzes das natürliche treiben)
Z_T_FROM_RECORDINGS = None # Trafoimpedanz aus den Aufzeichnungen (Maschenregel über den Trafo): True, False oder
                                # None = nur ohne Typschild (U_K, S_RT)
UPSTREAM_RECORDINGS = None # Dateinamen von Aufzeichnungen, in denen das MS-Netz die Schwankung treibt (kleiner hv_share) – Kontrolle von Z_vor
QUANTILE   = None # Quantil von V3 über die Aufzeichnungen bzw. Abschnitte, 0 … 1 (None = nur die gepoolte Schätzung)

# ---------------------------------------------------------------- Grenzwerte – selbst festlegen
# groundfault enthält keine Grenzwerte. Nicht gesetzt (die Werte unten), listet das Notebook die Werte ohne Bewertung.
MIN_HV_SHARE  = None # V3: kleinster Anteil der HS-getriebenen Schwankung einer verlässlichen Aufzeichnung (None = ohne Bewertung)
FUNDAMENTAL_A = None # Grundschwingungsreststrom in A für I_RES (None = nur I_H)
LIMITS        = () # Grenzwerte des Reststroms in A, z. B. (I_1, I_2)
PQ_SAFETY_FACTOR = 1.0 # Faktor auf das Quantil der PQ-Messung (1.0 = keiner)
PQ_FACTORS    = None # Faktor auf das Quantil nach Dauer der PQ-Messung {Mindesttage: Faktor} (None = PQ_SAFETY_FACTOR)''')
    for key, value in v.items():
        conf = conf.replace("@%s@" % key, value)
    conf = _aligned(conf)
    first = t("# the settings of section 1 – after a change, run the notebook again from here",
              "# die Einstellungen aus Abschnitt 1 – nach einer Änderung das Notebook ab hier neu ausführen")
    cells = [
        md(t('''
# Forecast without an earth fault – estimate V3 from the transformer node

An **optional part** of groundfault: the harmonic fault current at a busbar from undisturbed recordings of the
transformer node (HV voltages, MV voltages and transformer currents in one device) and the network data, **without a
staged fault test** (method V3). In undisturbed operation the harmonic sources of the HV and of the MV network vary all
the time; with the HV voltage as instrument the recordings measure the MV network per order, and the fault loop with
the upstream impedance and the zero sequence gives the fault current.

The orders of the zero sequence (3, 9, 15 …) have a source that arises only in the fault: without an earth fault there
is no forecast for them (`ZERO_SEQUENCE_A` takes values of your own). With staged fault tests or recorded earth faults
use `network_model_forecast.ipynb` (V4 to V7). The estimates V0 to V2 from network data alone are deprecated and will be
removed in groundfault 4.0. Reference copy: `templates/forecast_without_fault_DEFAULT.ipynb`. Methods: online
documentation, *Forecast*.

1. **Configuration** – network data, harmonic voltages, recordings of the transformer node, limits.
2. **Network data** – the upstream impedance per order from the HV network (R and X of the short-circuit calculation)
   and the transformer (rating plate or recordings), with a check from a variation driven from the MV side.
3. **V3** – the MV network from each undisturbed recording with its checks, and the pooled estimate of the reliable ones.
4. **Forecast** per order and fault impedance, I_H and I_RES; per recording with its quantile.
5. **Export** of the tables to the forecast folder of the work folder.
''', '''
# Prognose ohne Erdschluss – Schätzung V3 aus dem Trafoknoten

Ein **optionaler Teil** von groundfault: der Oberschwingungs-Fehlerstrom an einer Sammelschiene aus ungestörten
Aufzeichnungen des Trafoknotens (HS-Spannungen, MS-Spannungen und Trafoströme in einem Gerät) und den Netzdaten, **ohne
Erdschlussversuch** (Verfahren V3). Im ungestörten Betrieb schwanken die Oberschwingungsquellen des HS- und des
MS-Netzes ständig; mit der HS-Spannung als Instrument messen die Aufzeichnungen das MS-Netz je Ordnung, und die
Fehlerschleife mit der Vorimpedanz und dem Nullsystem ergibt den Fehlerstrom.

Die Ordnungen des Nullsystems (3, 9, 15 …) haben eine Quelle, die erst im Fehler entsteht: Ohne Erdschluss gibt es für
sie keine Prognose (`ZERO_SEQUENCE_A` nimmt eigene Werte auf). Mit Erdschlussversuchen oder aufgezeichneten
Erdschlüssen `Netzmodell_Prognose.ipynb` verwenden (V4 bis V7). Die Abschätzungen V0 bis V2 allein aus Netzdaten sind
abgekündigt und entfallen mit groundfault 4.0. Ausgangsfassung: `Vorlagen/Prognose_ohne_Erdschluss_DEFAULT.ipynb`.
Verfahren: Online-Dokumentation, *Forecast*.

1. **Konfiguration** – Netzdaten, Oberschwingungsspannungen, Aufzeichnungen des Trafoknotens, Grenzwerte.
2. **Netzdaten** – die Vorimpedanz je Ordnung aus dem HS-Netz (R und X der Kurzschlussrechnung) und dem Trafo (Typschild
   oder Aufzeichnungen), mit einer Kontrolle aus einer vom MS-Netz getriebenen Schwankung.
3. **V3** – das MS-Netz aus jeder ungestörten Aufzeichnung mit ihren Prüfungen und die gepoolte Schätzung der
   verlässlichen.
4. **Prognose** je Ordnung und Fehlerimpedanz, I_H und I_RES; je Aufzeichnung mit ihrem Quantil.
5. **Export** der Tabellen in den Prognoseordner des Arbeitsordners.
''')),
        code(setup(lang, forecast=True)),
        md(t("## 1 · Configuration", "## 1 · Konfiguration")),
        code(conf),
        md(t('''
## 2 · Network data – the upstream impedance at the orders

The HV network as the short-circuit calculation delivers it: R and X at the fundamental, computed with the voltage
factor c = 1.1 of IEC 60909-0 (Z_Q = c·U_nQ²/S″_kQ) and referred to the MV side (`R_HV`, `X_HV`). The reactance rises
with the order, X_m = m·X; for the resistance there is no rule that always holds, so `RESISTANCE` states yours:
`"constant"` (R_m = R, the lower limit) or `"proportional"` (R_m = m·R, R/X as at the fundamental). The choice matters
most near the resonances of the busbar, where the damping sets the current. The transformer comes from its rating
plate, X_T = u_k·U_rT²/S_rT with the rated voltage U_rT of the MV winding (`U_RT`, e.g. 21 kV; without it U_n) and its
resistance `R_T` under the same rule, or from the recordings (Kirchhoff's voltage law across the transformer,
`Z_T_FROM_RECORDINGS`; without the rating plate always). The upstream impedance is Z_up,m = Z_T,m + Z_HV,m; Z_HV also
corrects the instrument of V3 (section 3).
''', '''
## 2 · Netzdaten – die Vorimpedanz bei den Ordnungen

Das HS-Netz, wie die Kurzschlussrechnung es liefert: R und X bei der Grundschwingung, gerechnet mit dem Spannungsfaktor
c = 1,1 der IEC 60909-0 (Z_Q = c·U_nQ²/S″_kQ) und bezogen auf die MS-Seite (`R_HV`, `X_HV`). Die Reaktanz steigt mit
der Ordnung, X_m = m·X; für die Resistanz gibt es keine Regel, die immer gilt, deshalb nennt `RESISTANCE` Ihre:
`"constant"` (R_m = R, die Untergrenze) oder `"proportional"` (R_m = m·R, R/X wie bei der Grundschwingung). Die Wahl
wirkt am stärksten nahe den Resonanzen der Sammelschiene, wo die Dämpfung den Strom bestimmt. Der Trafo kommt vom
Typschild, X_T = u_k·U_rT²/S_rT mit der Bemessungsspannung U_rT der MS-Wicklung (`U_RT`, z. B. 21 kV; ohne Angabe U_n)
und seiner Resistanz `R_T` nach derselben Regel, oder aus den Aufzeichnungen (Maschenregel über den Trafo,
`Z_T_FROM_RECORDINGS`; ohne Typschild immer). Die Vorimpedanz ist Z_vor,m = Z_T,m + Z_HS,m; Z_HS korrigiert auch das
Instrument von V3 (Abschnitt 3).
''')),
        code(first + '''
W = api.WithoutFault(WS, api.WithoutFaultSettings.from_variables(globals()))
api.show(W.step("network_data"))
Z_HV, Z_T, Z_UP = W.z_hv, W.z_t, W.z_up      ''' + t("# per order in Ω", "# je Ordnung in Ω")),
        keyed("upstream-text", md(t('''
### Check of the upstream impedance – a variation driven from the MV side

Where the sources of the MV network drive the variation (small `hv_share` in section 3), busbar voltage and
transformer current vary by ΔU = −Z_up·ΔI: such a recording measures the upstream impedance and, with the HV voltage,
the HV network – a check of the network data above. `UPSTREAM_RECORDINGS` names these recordings (file names).
''', '''
### Kontrolle der Vorimpedanz – eine vom MS-Netz getriebene Schwankung

Wo die Quellen des MS-Netzes die Schwankung treiben (kleiner `hv_share` in Abschnitt 3), ändern sich
Sammelschienenspannung und Trafostrom um ΔU = −Z_vor·ΔI: Eine solche Aufzeichnung misst die Vorimpedanz und mit der
HS-Spannung das HS-Netz – eine Kontrolle der Netzdaten oben. `UPSTREAM_RECORDINGS` nennt diese Aufzeichnungen
(Dateinamen).
'''))),
        keyed("upstream", code('''api.show(W.step("upstream"))
UPSTREAM_TABLE = W.upstream_table       ''' + t("# for your own analyses", "# für eigene Auswertungen"))),
        md(t('''
## 3 · V3 – the MV network from undisturbed recordings

In undisturbed operation the harmonic sources of the HV and of the MV network vary all the time. A variation driven
from the HV side changes busbar voltage and transformer current by ΔU = Z_MV·ΔI, one driven from the MV side by
ΔU = −Z_up·ΔI. The HV voltage, corrected by the drop over the HV network (E = U_HV + Z_HV·I_T), follows only the HV
sources and serves as **instrument**: per 200-ms window the deviations from the mean give
Z_MV = ΣΔU·ΔE*/ΣΔI·ΔE* in the natural sequence of each order. Before that the angle error of the transformer current
transformers is corrected (reference clamp `REFERENCE` or `CT_ANGLE`).

Checks per recording: correlation between current and instrument (`corr_I_hv`), a capacitive result with a positive
real part, and the **share of the HV-driven variation** in the variance of the busbar voltage (`hv_share`). The share
is what decides: where the MV side drives most of the variation the estimate drifts towards −Z_up, and neither the
correlation nor the angle shows it. The share changes over the day (e.g. higher at night), so record at several times.
The recordings that pass (`MIN_HV_SHARE`, your choice) are pooled – the estimate for the forecast. `SECTIONS_S` cuts
long recordings into sections, each an entry of its own.
''', '''
## 3 · V3 – das MS-Netz aus ungestörten Aufzeichnungen

Im ungestörten Betrieb schwanken die Oberschwingungsquellen des HS- und des MS-Netzes ständig. Eine vom HS-Netz
getriebene Schwankung ändert Sammelschienenspannung und Trafostrom um ΔU = Z_MS·ΔI, eine vom MS-Netz getriebene um
ΔU = −Z_vor·ΔI. Die HS-Spannung, korrigiert um den Spannungsfall über dem HS-Netz (E = U_HS + Z_HS·I_T), folgt nur den
HS-Quellen und dient als **Instrument**: Je 200-ms-Fenster ergeben die Abweichungen vom Mittel
Z_MS = ΣΔU·ΔE*/ΣΔI·ΔE* im natürlichen Drehsystem jeder Ordnung. Vorher wird der Winkelfehler der Trafostromwandler
korrigiert (Referenzzange `REFERENCE` oder `CT_ANGLE`).

Prüfwerte je Aufzeichnung: Korrelation zwischen Strom und Instrument (`corr_I_hv`), ein kapazitives Ergebnis mit
positivem Wirkanteil und der **Anteil der HS-getriebenen Schwankung** an der Varianz der Sammelschienenspannung
(`hv_share`). Der Anteil entscheidet: Treibt das MS-Netz den größten Teil der Schwankung, rückt die Schätzung zu
−Z_vor, und weder die Korrelation noch der Winkel zeigen das. Der Anteil ändert sich über den Tag (z. B. nachts höher),
deshalb zu mehreren Zeiten aufzeichnen. Die bestandenen Aufzeichnungen (`MIN_HV_SHARE`, selbst festlegen) werden
zusammengefasst – die Schätzung für die Prognose. `SECTIONS_S` teilt lange Aufzeichnungen in Abschnitte, jeder ein
eigener Eintrag.
''')),
        code('''api.show(W.step("v3"))
V3_TABLE, V3_POOLED, Z_MV = W.v3_table, W.v3_pooled, W.z_mv   ''' + t(
            "# per recording, pooled, Z_MV per order", "# je Aufzeichnung, gepoolt, Z_MS je Ordnung")),
        md(t('''
## 4 · Forecast V3 per order and fault impedance

The fault loop at the busbar per order, I_m = 3·U_m/|Z_0,m + Z_1,m + Z_2,m + 3·Z_F|, with Z_1 = Z_2 =
(1/Z_up + 1/Z_MV)⁻¹ – the upstream impedance of section 2 parallel to the MV network of section 3 – and the capacitive
Z_0 from I_C with the coil and the damping `D`: as the series resistance d·X_C0, or with `Z0_DAMPING = "parallel"` as
the conductance d/X_C0, which leaves hardly any damping at the orders and gives the larger current. The rows `I_H` hold
√Σ I_m² over the orders of the table, with `FUNDAMENTAL_A` also `I_1` and I_RES = √(I_1² + I_H²); `ZERO_SEQUENCE_A`
adds currents of the zero sequence of your own (rows `given`), `TRANSFER_IMPEDANCE` the earth potential rise
U_E = I_m·|T_n| of a station. With `QUANTILE` every reliable recording or section gives its own V3 and the quantile
over them – the state of the network changes over the day and the year.
''', '''
## 4 · Prognose V3 je Ordnung und Fehlerimpedanz

Die Fehlerschleife an der Sammelschiene je Ordnung, I_m = 3·U_m/|Z_0,m + Z_1,m + Z_2,m + 3·Z_F|, mit Z_1 = Z_2 =
(1/Z_vor + 1/Z_MS)⁻¹ – die Vorimpedanz aus Abschnitt 2 parallel zum MS-Netz aus Abschnitt 3 – und dem kapazitiven Z_0
aus I_C mit der Spule und der Dämpfung `D`: als Reihenwiderstand d·X_C0 oder mit `Z0_DAMPING = "parallel"` als Leitwert
d/X_C0, der bei den Ordnungen kaum Dämpfung lässt und den größeren Strom ergibt. Die Zeilen `I_H` enthalten √Σ I_m²
über die Ordnungen der Tabelle, mit `FUNDAMENTAL_A` auch `I_1` und I_RES = √(I_1² + I_H²); `ZERO_SEQUENCE_A` fügt
eigene Ströme des Nullsystems hinzu (Zeilen `given`), `TRANSFER_IMPEDANCE` die Erdungsspannung U_E = I_m·|T_n| einer
Station. Mit `QUANTILE` ergibt jede verlässliche Aufzeichnung bzw. jeder Abschnitt ein eigenes V3 und das Quantil
darüber – der Zustand des Netzes ändert sich über den Tag und das Jahr.
''')),
        code('''api.show(W.step("estimate"))
FORECAST, SERIES, QUANTILES = W.comparison, W.series, W.quantiles   ''' + t(
            "# for your own analyses", "# für eigene Auswertungen")),
        md(t("## 5 · Export the tables", "## 5 · Tabellen exportieren")),
        code('''api.show(W.step("export"))'''),
    ]
    return _notebook(cells, lang, WITHOUT_FAULT_NAMES[lang])


def _notebook(cells, lang, name):
    """Notebook of the cells with deterministic cell ids: ``<name>-<number>`` counted over the cells without a key
    (e.g. ``evaluate_measurement-07``), ``<name>-<key>`` for cells with a key (see ``keyed``).

    nbformat gives new cells random ids; fixed ids make every regeneration of an unchanged notebook give the same
    file (a reference copy and its working copy share the ids).
    """
    number = 0
    for cell in cells:
        if cell["id"].startswith("@"):
            cell["id"] = "%s-%s" % (name, cell["id"][1:])
        else:
            cell["id"] = "%s-%02d" % (name, number)
            number += 1
    nb = nbf.v4.new_notebook(cells=cells)
    nb.metadata = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}}
    return nb


def write(nb, path, overwrite=True):
    """Write a notebook (an existing working copy only with ``overwrite``)."""
    if os.path.exists(path) and not overwrite:
        print("exists, not overwritten:", path)
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    nbf.validate(nb)
    with open(path, "w", encoding="utf-8", newline="\n") as f:         # the same bytes on every platform
        nbf.write(nb, f)
    print("written:", path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", choices=("en", "de"), default="en", help="language of the notebooks")
    ap.add_argument("--out", default=".", help="target folder")
    ap.add_argument("--example", action="store_true", help="configuration for the demo campaign")
    ap.add_argument("--templates-only", action="store_true", help="write only the reference copies")
    ap.add_argument("--overwrite", action="store_true", help="also overwrite existing working copies")
    ap.add_argument("--forecast", action="store_true",
                    help="also write the forecast notebooks (optional part) into <out>/forecast (German: <out>/Prognose)")
    ap.add_argument("--forecast-only", action="store_true", help="write only the forecast notebooks")
    a = ap.parse_args(argv)
    meas, camp, templates = NAMES[a.lang]
    if not a.forecast_only:
        write(measurement_notebook(a.lang, False), os.path.join(a.out, templates, meas + "_DEFAULT.ipynb"))
        write(campaign_notebook(a.lang, False), os.path.join(a.out, templates, camp + "_DEFAULT.ipynb"))
        if not a.templates_only:
            write(measurement_notebook(a.lang, a.example), os.path.join(a.out, meas + ".ipynb"), overwrite=a.overwrite)
            write(campaign_notebook(a.lang, a.example), os.path.join(a.out, camp + ".ipynb"), overwrite=a.overwrite)
    if a.forecast or a.forecast_only:
        name, folder = FORECAST_NAMES[a.lang]
        out = os.path.join(a.out, folder)
        for build, nb_name in ((forecast_notebook, name), (without_fault_notebook, WITHOUT_FAULT_NAMES[a.lang])):
            write(build(a.lang, False), os.path.join(out, templates, nb_name + "_DEFAULT.ipynb"))
            if not a.templates_only:
                write(build(a.lang, a.example), os.path.join(out, nb_name + ".ipynb"), overwrite=a.overwrite)


if __name__ == "__main__":
    main()
