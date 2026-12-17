# groundfault_gui/fields.py
"""
What the forms say about each setting: its label, unit, help and editor.

The settings of ``groundfault.api`` carry the names of the notebook variables
and docstrings written for people who read code. A form is for people who do
not: every field gets a label in the language of the page with its symbol and
unit, a help text in that language, a group, and -- where the value is more
than a number or a word -- an editor that asks for it without any notation of
Python: two number fields for a range, a small table for a list of records or
for values per order.

This module is data only. :data:`FIELDS` is keyed by the name of the field;
``"<Class>.<field>"`` holds what differs in one settings class.
:func:`info` returns the entry of a field, :func:`value_label` the word shown
for an option. Units are scaled for reading (kV, MVA, %): ``scale`` is the
factor from the number shown to the value of the field, so the library
receives volts and fractions as before.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

__all__ = ["Column", "FIELDS", "GROUPS", "Info", "OPEN_GROUPS", "REPLACED", "VALUE_LABELS", "group_title", "info",
           "value_label"]

Texts = Tuple[str, str]                                        # (German, English)


@dataclass(frozen=True)
class Column:
    """
    A column of a table editor, or a key of a record editor.

    Attributes
    ----------
    key : str
        The key in the row (a dict), or the role in a table of pairs:
        ``"key"`` and ``"value"`` of a mapping, ``"re"`` and ``"im"`` of a
        complex value, ``"from"`` and ``"to"`` of a range.
    label : (str, str)
        German and English label, with the unit.
    kind : {"number", "integer", "text", "texts", "choice", "switch", "table"}
        The input of a cell; ``"table"`` is a table of its own inside a record.
    choices : tuple
        The options of a choice.
    keep_none : bool
        An empty cell is written as ``None``; otherwise its key is left out.
    required : bool
        A row needs this cell.
    shape, columns
        Of a nested table (see :class:`Info`).
    """

    key: str
    label: Texts
    kind: str = "number"
    choices: Tuple[Any, ...] = ()
    keep_none: bool = False
    required: bool = False
    shape: str = ""
    columns: Tuple["Column", ...] = ()


@dataclass(frozen=True)
class Info:
    """
    What a form says about one field.

    Attributes
    ----------
    label, help : (str, str)
        German and English text. The label carries the symbol; the unit is
        appended (``"Nennspannung U_n in kV"``).
    group : str
        Key of :data:`GROUPS`.
    unit : str
        Unit of the number shown.
    scale : float
        ``value = shown · scale`` (1000 for kV, 0.01 for %).
    editor : {"", "pair", "table", "record", "literal"}
        Empty: from the annotation of the field. ``"literal"``: the notation
        of the notebook (a field for experts).
    shape : {"", "mapping", "complex", "records", "pairs"}
        What a table holds: ``{key: value}``, ``{key: R + jX}``, a list of
        dicts, a list of ranges.
    columns : tuple of Column
        Columns of a table or keys of a record.
    words : tuple of str
        Words a number field takes besides numbers (``"auto"``).
    empty_word : bool
        The word *none* stands for an empty list, where an empty field means
        "not set" (the default of the library).
    options : tuple of str
        Fixed options of a list of words (file formats).
    required : bool
        The run needs a value.
    free : bool
        The field also takes the notation of the notebook, for the forms of
        the value that have no editor (values per order, say).
    alt : (str, str), optional
        A table offers a text field with this label instead (a file).
    values : dict
        Labels of options that differ from :data:`VALUE_LABELS`.
    """

    label: Texts
    help: Texts
    group: str = "more"
    unit: str = ""
    scale: float = 1.0
    editor: str = ""
    shape: str = ""
    columns: Tuple[Column, ...] = ()
    words: Tuple[str, ...] = ()
    empty_word: bool = False
    options: Tuple[str, ...] = ()
    required: bool = False
    free: bool = False
    alt: Optional[Texts] = None
    values: Dict[Any, Texts] = field(default_factory=dict)


#: The groups of a form in their order: key → (German, English) title.
GROUPS: Dict[str, Texts] = {
    "source": ("Messdaten", "Measurement data"),
    "intervals": ("Auswertebereiche", "Analysis intervals"),
    "network": ("Netzdaten", "Network data"),
    "transformer": ("Transformator", "Transformer"),
    "forecast": ("Prognose", "Forecast"),
    "assessment": ("Bewertung und Grenzwerte", "Assessment and limits"),
    "stages": ("Abschnitte des Fehlers", "Stages of the fault"),
    "reconstruction": ("Sensoren und Rekonstruktion", "Sensors and reconstruction"),
    "pq": ("Netzqualität (PQ-Messung)", "Power quality (PQ measurement)"),
    "method": ("Verfahren", "Method"),
    "channels": ("Kanäle und Korrekturen", "Channels and corrections"),
    "output": ("Ausgabe und Export", "Output and export"),
    "report": ("Bericht (Word)", "Report (Word)"),
    "groundmeas": ("Erdungsmessungen (groundmeas)", "Earthing measurements (groundmeas)"),
    "window": ("Fenster und Frequenz", "Windows and frequency"),
    "harmonics": ("Harmonische", "Harmonics"),
    "disturbances": ("Störungen im Bereich", "Disturbances in the interval"),
    "evaluation": ("Auswerteparameter", "Evaluation parameters"),
    "demo": ("Demo", "Demo"),
    "more": ("Weitere Einstellungen", "More settings"),
}

#: Groups that are open when a form is drawn; the others open on a click.
OPEN_GROUPS = frozenset({"source", "intervals", "network", "transformer", "forecast", "assessment"})

#: The word shown for an option: value → (German, English).
VALUE_LABELS: Dict[Any, Texts] = {
    None: ("–", "–"),
    True: ("ja", "yes"),
    False: ("nein", "no"),
    "auto": ("automatisch", "automatic"),
    "max": ("Maximum", "maximum"),
    "median": ("Median", "median"),
    "mean": ("Mittelwert", "mean"),
    "latest": ("jüngster Wert", "latest value"),
    "smallest": ("kleinster Wert", "smallest value"),
    "none": ("keine", "none"),
    "model": ("aus dem Modell", "from the model"),
    "tolerance": ("Toleranzgrenze", "tolerance limit"),
    "zero_sequence": ("Ordnungen des Nullsystems", "orders of the zero sequence"),
    "complex": ("komplex (Betrag und Winkel)", "complex (magnitude and angle)"),
    "magnitude": ("nur Betrag", "magnitude only"),
    "pre_fault": ("vor dem Fehler", "before the fault"),
    "post_fault": ("nach dem Fehler", "after the fault"),
    "interval": ("im Auswertebereich", "in the interval"),
    "equation_error": ("Gleichungsfehler", "equation error"),
    "output_error": ("Ausgangsfehler", "output error"),
    "measured": ("gemessen", "measured"),
    "fitted": ("angepasst", "fitted"),
    "sequence": ("Mitsystemspannung", "positive-sequence voltage"),
    "phase": ("Leiter-Erde-Spannung", "line-to-earth voltage"),
    "LL": ("Leiter-Leiter", "line-to-line"),
    "LE": ("Leiter-Erde", "line-to-earth"),
    "seq": ("Leiter-Erde", "line-to-earth"),
    "replace": ("ja, vorhandene ersetzen", "yes, replace existing"),
    "mark": ("kennzeichnen", "mark"),
    "omit": ("weglassen", "omit"),
    "suitable": ("passend skaliert (kV, A, Ω)", "suitably scaled (kV, A, Ω)"),
    "base": ("Grundeinheiten (V, A, Ω)", "base units (V, A, Ω)"),
    "series": ("in Reihe", "in series"),
    "parallel": ("parallel", "in parallel"),
    "constant": ("konstant über die Ordnungen", "constant over the orders"),
    "proportional": ("proportional zur Ordnung", "proportional to the order"),
    "natural": ("natürliches System der Ordnung", "natural sequence of the order"),
    "other": ("das andere System", "the other sequence"),
    "busbar": ("an der Sammelschiene", "at the busbar"),
    "fault": ("an der Fehlerstelle", "at the fault location"),
    "hann": ("Hann", "Hann"),
    "hann_periodic": ("Hann, periodisch", "Hann, periodic"),
    "rectangular": ("Rechteck", "rectangular"),
    "highpass": ("Hochpass, dann Mittelwert je Fenster", "high-pass, then the mean per window"),
    "highpass_median": ("Hochpass, dann Median je Fenster", "high-pass, then the median per window"),
    "fit": ("Anpassung mit Polynom (kurze Abschnitte)", "fit with a polynomial (short stages)"),
    "spectral": ("Spektrum", "spectrum"),
    "mv": ("Mittelspannung", "medium voltage"),
    "hv": ("Hochspannung", "high voltage"),
    "undisturbed": ("ungestört", "undisturbed"),
    "displacement": ("Verlagerung", "displacement"),
    "single_phase": ("einpoliger Erdschluss", "single-phase earth fault"),
    "two_phase": ("zweipoliger Kurzschluss", "two-phase short circuit"),
    "two_phase_earth": ("Doppelerdschluss", "two-phase earth fault"),
    "three_phase": ("dreipoliger Kurzschluss", "three-phase short circuit"),
    "de_energized": ("spannungslos", "de-energized"),
}

#: Fields of a nested dataclass that the form does not show, by the field that holds the dataclass: the workflow
#: replaces them with the fields of the same meaning beside it (``MeasurementSettings.evaluation``), so an input
#: there would change nothing.
REPLACED = {"settings": ("ires_limits", "u_tp", "f_factor", "uncertainty_I", "uncertainty_U", "pq_safety_factor")}

STAGE_KINDS = ("undisturbed", "displacement", "single_phase", "two_phase", "two_phase_earth", "three_phase",
               "de_energized")

FIELDS: Dict[str, Info] = {}


def _add(name: str, label_de: str, label_en: str, help_de: str, help_en: str, group: str = "more",
         **options: Any) -> None:
    FIELDS[name] = Info((label_de, label_en), (help_de, help_en), group, **options)


_ORDER = Column("key", ("Ordnung", "Order"), "integer", required=True)
_SEMICOLON_DE = " Mehrere Werte mit Semikolon trennen, z. B. 60; 90; 120."
_SEMICOLON_EN = " Separate several values with semicolons, e.g. 60; 90; 120."
_ORDERS_DE = " Mit Semikolon trennen; ein Bereich als 1–25."
_ORDERS_EN = " Separate with semicolons; a range as 1–25."
_NAMES_DE = " Mehrere Namen mit Semikolon trennen."
_NAMES_EN = " Separate several names with semicolons."

# -- measurement data --------------------------------------------------------------------------------------------

_add("campaign", "Kampagne", "Campaign",
     "Der Ordner der Messkampagne im Arbeitsordner.",
     "The folder of the measurement campaign in the work folder.", "source", required=True)
_add("file", "Aufzeichnung", "Recording",
     "Die Aufzeichnung des Versuchs (Datei .cfg oder .mat) aus dem Ordner der Kampagne.",
     "The recording of the test (file .cfg or .mat) from the folder of the campaign.", "source", required=True)
_add("measurement", "Name der Messung", "Name of the measurement",
     "Unter diesem Namen werden die Ergebnisse gespeichert. Leer: der Name der Datei.",
     "The results are saved under this name. Empty: the name of the file.", "source")
_add("z_fault", "Zusatzimpedanz Z_F", "Additional impedance Z_F",
     "Der Widerstand, der im Versuch in den Fehlerzweig geschaltet war (im Umspannwerk z. B. 0, 2,5 oder 5 Ω). "
     "Bei einer Messung in einer Station bleibt das Feld leer.",
     "The resistance that was connected into the fault branch during the test (in the substation e.g. 0, 2.5 or "
     "5 Ω). Leave the field empty for a measurement in a station.", "source", unit="Ω")
_add("demo", "Demo-Daten anlegen, falls sie fehlen", "Create the demo data if it is missing",
     "Legt die synthetischen Demo-Daten an, wenn sie im Arbeitsordner fehlen. Für eigene Messungen ausschalten.",
     "Creates the synthetic demo data if the work folder lacks it. Switch off for your own measurements.", "demo")
_add("network", "Name des Netzes", "Name of the network",
     "Bezeichnung des Netzes, z. B. Umspannwerk und Sammelschiene. Unter diesem Namen wird die Prognose "
     "gespeichert.",
     "Name of the network, e.g. substation and busbar. The forecast is saved under this name.", "source",
     required=True)
_add("CampaignSettings.measurements", "Messungen der Kampagne", "Measurements of the campaign",
     "Die ausgewerteten Messungen in der Reihenfolge des Berichts. „Ergebnis“ ist der Name, unter dem die Messung "
     "gespeichert wurde. Z_F leer: Die Messung nimmt nicht am Ersatzquellenverfahren teil (Station).",
     "The evaluated measurements in the order of the report. “Result” is the name under which the measurement was "
     "saved. Z_F empty: the measurement takes no part in the equivalent-source method (station).",
     "source", editor="table", shape="records", columns=(
         Column("name", ("Bezeichnung", "Name"), "text", required=True),
         Column("measurement", ("Ergebnis", "Result"), "text", required=True),
         Column("Z", ("Z_F in Ω", "Z_F in Ω"), "number", keep_none=True),
         Column("location", ("Ort", "Location"), "text"),
         Column("description", ("Beschreibung", "Description"), "text"),
         Column("timestamp", ("Zeitpunkt", "Time"), "text")))
_add("campaigns", "Kampagnen mit Erdschlussversuchen", "Campaigns with staged tests",
     "Die Kampagnen, deren Erdschlussversuche das Netzmodell bestimmen.",
     "The campaigns whose staged earth-fault tests determine the network model.", "source")
_ENTRY = (Column("campaign", ("Kampagne", "Campaign"), "text", required=True),
          Column("measurement", ("Ergebnis", "Result"), "text", required=True),
          Column("Z", ("Z_F in Ω", "Z_F in Ω"), "number"),
          Column("name", ("Bezeichnung", "Name"), "text"))
_add("tests", "Eigene Auswahl der Versuche", "Own choice of the tests",
     "Nur diese Versuche bestimmen das Modell, statt aller Versuche der Kampagnen. Leer: alle Versuche.",
     "Only these tests determine the model, instead of all tests of the campaigns. Empty: all tests.",
     "source", editor="table", shape="records", columns=_ENTRY)
_add("faults", "Aufgezeichnete Erdschlüsse", "Recorded earth faults",
     "Erdschlüsse im Betrieb, an der Sammelschiene aufgezeichnet und ausgewertet. Sie führen das Modell nach.",
     "Earth faults in operation, recorded at the busbar and evaluated. They update the model.",
     "source", editor="table", shape="records", columns=_ENTRY)
_add("checks", "Messungen zur Kontrolle", "Measurements for checking",
     "Messungen, an denen die Prognose des Modells geprüft wird. Sie verändern das Modell nicht.",
     "Measurements against which the forecast of the model is checked. They do not change the model.",
     "source", editor="table", shape="records", columns=_ENTRY)
_add("recordings", "Aufzeichnungen des Trafoknotens", "Recordings of the transformer node",
     "Aufzeichnungen des ungestörten Betriebs am Transformator, relativ zum Arbeitsordner. Ein Muster mit * fasst "
     "mehrere Dateien zusammen; mehrere Einträge mit Semikolon trennen.",
     "Recordings of undisturbed operation at the transformer, relative to the work folder. A pattern with * takes "
     "several files; separate several entries with semicolons.", "source")
_add("WithoutFaultSettings.reference", "Referenzzange", "Reference clamp",
     "Eine Aufzeichnung, in der die Referenzzange denselben Strom misst wie ein Kanal der Messung. Daraus folgt "
     "der Winkelfehler der Stromzangen. Leer: keine Korrektur.",
     "A recording in which the reference clamp measures the same current as a channel of the measurement. It "
     "gives the angle error of the current clamps. Empty: no correction.",
     "source", editor="record", columns=(
         Column("recording", ("Aufzeichnung", "Recording"), "text"),
         Column("channel", ("Kanal der Messung", "Channel of the measurement"), "text"),
         Column("reference", ("Kanal der Referenzzange", "Channel of the reference clamp"), "text")))

# -- intervals -----------------------------------------------------------------------------------------------------

_add("steady_state", "Stationärer Bereich", "Steady-state interval",
     "Der Zeitabschnitt, in dem der Erdschluss eingeschwungen ansteht. Aus ihm stammen die Ergebnisse. Der "
     "Schritt „Effektivwertverlauf“ schlägt einen Bereich vor.",
     "The time span in which the earth fault is present in steady state. The results come from it. The step "
     "“RMS trend” proposes an interval.", "intervals", unit="s")
_add("pre_fault", "Bereich vor dem Fehler", "Interval before the fault",
     "Ein Zeitabschnitt vor dem Erdschluss, für die Pegel der Spannungsharmonischen. Leer: nicht ausgewertet.",
     "A time span before the earth fault, for the levels of the voltage harmonics. Empty: not evaluated.",
     "intervals", unit="s")
_add("post_fault", "Bereich nach dem Fehler", "Interval after the fault",
     "Ein Zeitabschnitt nach dem Erdschluss, für die Pegel der Spannungsharmonischen. Leer: nicht ausgewertet.",
     "A time span after the earth fault, for the levels of the voltage harmonics. Empty: not evaluated.",
     "intervals", unit="s")
_add("rest", "Stromloser Bereich vor dem Fehler", "Range without current before the fault",
     "Ein Zeitabschnitt ohne Fehlerstrom vor dem Fehler. Leer: bis zu 2 s, die 5 ms vor dem Fehler enden.",
     "A time span without fault current before the fault. Empty: up to 2 s ending 5 ms before the fault.",
     "intervals", unit="s")
_add("zero", "Stromloser Bereich nach der Abschaltung", "Range without current after the clearance",
     "Ein Zeitabschnitt ohne Fehlerstrom nach der Abschaltung. Leer: 3 bis 13 ms nach der Abschaltung.",
     "A time span without fault current after the clearance. Empty: 3 to 13 ms after the clearance.",
     "intervals", unit="s")

# -- network data and transformer ------------------------------------------------------------------------------

_add("u_n", "Nennspannung U_n", "Nominal voltage U_n",
     "Nennspannung des Mittelspannungsnetzes (Leiter-Leiter).",
     "Nominal voltage of the medium-voltage network (line-to-line).", "network", unit="kV", scale=1e3)
_add("EvolvingFaultSettings.u_n", "Nennspannung U_n", "Nominal voltage U_n",
     "Nennspannung des Netzes (Leiter-Leiter). Leer: aus der Mitsystemspannung der ersten zehn Perioden.",
     "Nominal voltage of the network (line-to-line). Empty: from the positive-sequence voltage of the first ten "
     "periods.", "source", unit="kV", scale=1e3)
_add("u_le", "Leiter-Erde-Spannung U_LE", "Line-to-earth voltage U_LE",
     "Leiter-Erde-Spannung der Grundschwingung im Betrieb. Leer: U_n/√3.",
     "Line-to-earth voltage of the fundamental in operation. Empty: U_n/√3.", "network", unit="kV", scale=1e3)
_add("i_c", "Kapazitiver Erdschlussstrom I_C", "Capacitive earth-fault current I_C",
     "Kapazitiver Erdschlussstrom des Netzes, z. B. vom Spulenregler.",
     "Capacitive earth-fault current of the network, e.g. from the coil controller.", "network", unit="A")
_add("i_l", "Spulenstrom I_L", "Coil current I_L",
     "Strom der Erdschlusslöschspule, z. B. vom Spulenregler. Leer: Die Spule ist auf I_C abgestimmt.",
     "Current of the arc-suppression coil, e.g. from the coil controller. Empty: the coil is tuned to I_C.",
     "network", unit="A")
_add("d", "Dämpfung d = I_W/I_C", "Damping d = I_W/I_C",
     "Verhältnis des Wirkreststroms zum kapazitiven Erdschlussstrom.",
     "Ratio of the active residual current to the capacitive earth-fault current.", "network", unit="%",
     scale=0.01)
_add("z0_damping", "Wirkung der Dämpfung bei den Ordnungen", "Effect of the damping at the orders",
     "Ob die Dämpfung bei den Oberschwingungen als Widerstand in Reihe oder parallel zum Nullsystem wirkt.",
     "Whether the damping acts at the harmonics as a resistance in series or in parallel to the zero sequence.",
     "network")
_add("r_hv", "R des Hochspannungsnetzes", "R of the HV network",
     "Widerstand des vorgelagerten Netzes bei 50 Hz aus der Kurzschlussberechnung (c = 1,1), bezogen auf die "
     "Mittelspannungsseite.",
     "Resistance of the upstream network at 50 Hz from the short-circuit calculation (c = 1.1), referred to the "
     "medium-voltage side.", "network", unit="Ω")
_add("x_hv", "X des Hochspannungsnetzes", "X of the HV network",
     "Reaktanz des vorgelagerten Netzes bei 50 Hz aus der Kurzschlussberechnung (c = 1,1), bezogen auf die "
     "Mittelspannungsseite.",
     "Reactance of the upstream network at 50 Hz from the short-circuit calculation (c = 1.1), referred to the "
     "medium-voltage side.", "network", unit="Ω")
_add("resistance", "Widerstände bei den Ordnungen", "Resistances at the orders",
     "Wie sich die Widerstände mit der Ordnung der Oberschwingung ändern. Diese Annahme treffen Sie selbst; es "
     "gibt keinen Vorgabewert.",
     "How the resistances change with the order of the harmonic. This assumption is yours; there is no default.",
     "network")
_add("u_k", "Kurzschlussspannung u_k", "Short-circuit voltage u_k",
     "Kurzschlussspannung des Transformators vom Leistungsschild.",
     "Short-circuit voltage of the transformer from its rating plate.", "transformer", unit="%", scale=0.01)
_add("s_rt", "Bemessungsleistung S_rT", "Rated power S_rT",
     "Bemessungsleistung des Transformators vom Leistungsschild.",
     "Rated power of the transformer from its rating plate.", "transformer", unit="MVA", scale=1e6)
_add("u_rt", "Bemessungsspannung U_rT", "Rated voltage U_rT",
     "Bemessungsspannung der Mittelspannungswicklung. Leer: die Nennspannung U_n.",
     "Rated voltage of the medium-voltage winding. Empty: the nominal voltage U_n.", "transformer", unit="kV",
     scale=1e3)
_add("r_t", "Widerstand R_T", "Resistance R_T",
     "Widerstand des Transformators bei 50 Hz, bezogen auf die Mittelspannungsseite. Leer: nur die Reaktanz X_T.",
     "Resistance of the transformer at 50 Hz, referred to the medium-voltage side. Empty: the reactance X_T "
     "alone.", "transformer", unit="Ω")
_add("z_t_from_recordings", "Transformator aus den Aufzeichnungen", "Transformer from the recordings",
     "Die Impedanz des Transformators aus den Aufzeichnungen bestimmen (Spannungen auf beiden Seiten). "
     "„–“: nur, wenn die Daten des Leistungsschilds fehlen.",
     "Determine the impedance of the transformer from the recordings (voltages on both sides). “–”: only if the "
     "data of the rating plate is missing.", "transformer")

# -- forecast --------------------------------------------------------------------------------------------------

_VOLTAGE = Column("value", ("Spannung in V", "Voltage in V"), "number", required=True)
_add("voltages", "Spannungen der Oberschwingungen", "Harmonic voltages",
     "Die Spannung je Ordnung (Leiter-Erde), für die prognostiziert wird, z. B. die 95-%-Quantile einer "
     "PQ-Messung. PQ-Dateien ersetzen diese Werte.",
     "The voltage per order (line-to-earth) the forecast is made for, e.g. the 95 % quantiles of a PQ "
     "measurement. PQ files replace these values.",
     "forecast", editor="table", shape="mapping", columns=(_ORDER, _VOLTAGE))
_add("NetworkModelSettings.voltages", "Spannungen der Oberschwingungen", "Harmonic voltages",
     "Die Spannung je Ordnung, für die prognostiziert wird, z. B. die 95-%-Quantile einer PQ-Messung, oder eine "
     "CSV-Datei mit einer Zeitreihe (eine Spalte je Ordnung). PQ-Dateien ersetzen diese Werte.",
     "The voltage per order the forecast is made for, e.g. the 95 % quantiles of a PQ measurement, or a CSV file "
     "with a time series (one column per order). PQ files replace these values.",
     "forecast", editor="table", shape="mapping", columns=(_ORDER, _VOLTAGE),
     alt=("oder CSV-Datei mit Zeitreihe", "or CSV file with a time series"))
_add("EvolvingFaultSettings.voltages", "Kanäle der Leiter-Erde-Spannungen", "Channels of the line-to-earth voltages",
     "Die Kurznamen der drei Kanäle L1, L2, L3. Leer: nach den Rollen der Kanäle." + _NAMES_DE,
     "The short names of the three channels L1, L2, L3. Empty: by the roles of the channels." + _NAMES_EN,
     "channels")
_add("voltage_reference", "Bezug der Spannungen", "Reference of the voltages",
     "Ob die Spannungen der Oberschwingungen Leiter-Erde oder Leiter-Leiter angegeben sind.",
     "Whether the harmonic voltages are given line-to-earth or line-to-line.", "forecast")
_add("csv_options", "Format der CSV-Datei", "Format of the CSV file",
     "Wie die CSV-Datei der Spannungen gelesen wird.",
     "How the CSV file of the voltages is read.", "forecast", editor="record", columns=(
         Column("sep", ("Trennzeichen der Spalten", "Column separator"), "text"),
         Column("decimal", ("Dezimalzeichen", "Decimal sign"), "text"),
         Column("index_col", ("Nummer der Zeitspalte (ab 0)", "Number of the time column (from 0)"), "integer")))
_add("quantile", "Quantil", "Quantile",
     "Das Quantil der Zeitreihe, für das prognostiziert wird, z. B. 95 %.",
     "The quantile of the time series the forecast is made for, e.g. 95 %.", "forecast", unit="%", scale=0.01)
_add("WithoutFaultSettings.quantile", "Quantil über die Aufzeichnungen", "Quantile over the recordings",
     "Das Quantil der Prognose über alle Aufzeichnungen, z. B. 95 %. Leer: jede Aufzeichnung für sich.",
     "The quantile of the forecast over all recordings, e.g. 95 %. Empty: each recording on its own.",
     "forecast", unit="%", scale=0.01)
_add("WithoutFaultSettings.z_f", "Fehlerimpedanzen Z_F", "Fault impedances Z_F",
     "Die Impedanzen an der Fehlerstelle, für die prognostiziert wird." + _SEMICOLON_DE.replace("60; 90; 120", "0; 2,5; 5"),
     "The impedances at the fault location the forecast is made for." + _SEMICOLON_EN.replace("60; 90; 120", "0; 2.5; 5"),
     "forecast", unit="Ω")
_add("NetworkModelSettings.z_f", "Fehlerimpedanz Z_F", "Fault impedance Z_F",
     "Die Impedanz an der Fehlerstelle, für die prognostiziert wird.",
     "The impedance at the fault location the forecast is made for.", "forecast", unit="Ω", free=True)
_SEGMENTS = Column("segments", ("Abschnitte der Leitung", "Sections of the line"), "table", shape="records", columns=(
    Column("length_km", ("Länge in km", "Length in km"), "number", required=True),
    Column("R1", ("R′₁ in Ω/km", "R′₁ in Ω/km"), "number", required=True),
    Column("X1", ("X′₁ in Ω/km", "X′₁ in Ω/km"), "number", required=True),
    Column("R0", ("R′₀ in Ω/km", "R′₀ in Ω/km"), "number", required=True),
    Column("X0", ("X′₀ in Ω/km", "X′₀ in Ω/km"), "number", required=True),
    Column("C1_uF", ("C′₁ in µF/km", "C′₁ in µF/km"), "number")))
_add("line", "Leitung bis zur Fehlerstelle", "Line to the fault location",
     "Für einen Fehler im Netz statt an der Sammelschiene: die Leitung vom Umspannwerk bis zur Fehlerstelle mit "
     "ihren Belägen im Mit- und Nullsystem. Leer: Fehler an der Sammelschiene.",
     "For a fault in the network instead of at the busbar: the line from the substation to the fault location "
     "with its per-length values in the positive and zero sequence. Empty: fault at the busbar.",
     "forecast", editor="record", columns=(Column("name", ("Bezeichnung", "Name"), "text"), _SEGMENTS))
_add("voltage_at", "Messort der Spannungen", "Where the voltages were measured",
     "Wo die Spannungen der Oberschwingungen gelten: an der Sammelschiene oder an der Fehlerstelle.",
     "Where the harmonic voltages apply: at the busbar or at the fault location.", "forecast")
_add("form", "Quellenimpedanz", "Source impedance",
     "Mit der komplexen Quellenimpedanz rechnen oder nur mit ihrem Betrag (R_q = 0).",
     "Compute with the complex source impedance or with its magnitude alone (R_q = 0).", "method")
_add("transfer_impedance", "Transferimpedanz T_n einer Station", "Transfer impedance T_n of a station",
     "Die Impedanz je Ordnung, mit der aus dem Reststrom die Erdungsspannung der Station folgt. Leer: nur der "
     "Strom.",
     "The impedance per order that turns the residual current into the earth potential rise of the station. "
     "Empty: the current alone.",
     "forecast", editor="table", shape="complex", columns=(
         _ORDER, Column("re", ("R in Ω", "R in Ω"), "number", required=True),
         Column("im", ("X in Ω", "X in Ω"), "number", required=True)))
_add("margin_a", "Zuschlag je Ordnung", "Margin per order",
     "Ein Zuschlag in A auf den prognostizierten Strom jeder Ordnung, den Sie selbst festlegen.",
     "A margin in A on the forecast current of every order, defined by you.", "forecast", unit="A", free=True)
_add("factor", "Faktor s_Z auf die Prognose", "Factor s_Z on the forecast",
     "Ein Faktor auf die Prognose, den Sie selbst festlegen, oder das Wort „Toleranzgrenze“: dann gilt der "
     "Faktor aus dem Schritt Toleranzgrenze.",
     "A factor on the forecast, defined by you, or the words “tolerance limit”: then the factor of the step "
     "tolerance limit applies.", "forecast", words=("tolerance",))
_add("tolerance_coverage", "Überdeckung der Toleranzgrenze", "Coverage of the tolerance limit",
     "Der Anteil künftiger Erdschlüsse, den die Toleranzgrenze einschließen soll. Diese Vorgabe treffen Sie "
     "selbst; es gibt keinen Vorgabewert.",
     "The share of future earth faults the tolerance limit shall include. This is your choice; there is no "
     "default.", "forecast", unit="%", scale=0.01)
_add("tolerance_confidence", "Konfidenz der Toleranzgrenze", "Confidence of the tolerance limit",
     "Die Sicherheit, mit der die Toleranzgrenze den Anteil einschließt. Diese Vorgabe treffen Sie selbst; es "
     "gibt keinen Vorgabewert.",
     "The confidence with which the tolerance limit includes the share. This is your choice; there is no "
     "default.", "forecast", unit="%", scale=0.01)
_add("fundamental_a", "Reststrom der Grundschwingung", "Residual current of the fundamental",
     "Der Reststrom bei 50 Hz für die Zeilen I_1 und I_RES der Prognose.",
     "The residual current at 50 Hz for the rows I_1 and I_RES of the forecast.", "forecast", unit="A")
_add("NetworkModelSettings.fundamental_a", "Reststrom der Grundschwingung", "Residual current of the fundamental",
     "Der Reststrom bei 50 Hz für die Zeilen I_1 und I_RES der Prognose. Leer: der Median der Versuche.",
     "The residual current at 50 Hz for the rows I_1 and I_RES of the forecast. Empty: the median of the tests.",
     "forecast", unit="A")
_add("zero_sequence_a", "Ströme der Nullsystem-Ordnungen", "Currents of the zero-sequence orders",
     "Ströme der Ordnungen 3, 9, 15 …, die Sie selbst angeben. Ohne Erdschluss lassen sie sich nicht schätzen.",
     "Currents of the orders 3, 9, 15 … that you state yourself. They cannot be estimated without an earth "
     "fault.", "forecast", editor="table", shape="mapping", columns=(
         _ORDER, Column("value", ("Strom in A", "Current in A"), "number", required=True)))

# -- assessment --------------------------------------------------------------------------------------------------

_add("limits", "Grenzwerte des Reststroms", "Limits of the residual current",
     "Grenzwerte, die Sie selbst festlegen, z. B. aus der Vorgabe des Netzbetreibers." + _SEMICOLON_DE,
     "Limits defined by you, e.g. from the operator's specification." + _SEMICOLON_EN, "assessment", unit="A")
_add("u_tp", "Zulässige Berührungsspannung U_Tp", "Permissible touch voltage U_Tp",
     "Die zulässige Berührungsspannung, die Sie selbst festlegen. Mit dem Faktor F ergibt sie die zulässige "
     "Erdungsspannung F·U_Tp.",
     "The permissible touch voltage, defined by you. With the factor F it gives the permissible earth potential "
     "rise F·U_Tp.", "assessment", unit="V")
_add("f_factor", "Faktor F", "Factor F",
     "Verhältnis der zulässigen Erdungsspannung zur zulässigen Berührungsspannung, das Sie selbst festlegen.",
     "Ratio of the permissible earth potential rise to the permissible touch voltage, defined by you.",
     "assessment")
_add("reference_current", "Bezugsstrom des Reduktionsfaktors", "Reference current of the reduction factor",
     "Der Strom, auf den der Reduktionsfaktor bezogen wird. Leer: der größte Grenzwert.",
     "The current the reduction factor refers to. Empty: the largest limit.", "assessment", unit="A")
_add("uncertainty_i", "Zuschlag für die Messunsicherheit der Ströme", "Margin for the uncertainty of currents",
     "Bewerteter Strom = gemessener Strom · (1 + Zuschlag). Den Zuschlag legen Sie selbst fest, z. B. aus der "
     "Genauigkeit der Messkette.",
     "Assessed current = measured current · (1 + margin). The margin is defined by you, e.g. from the accuracy of "
     "the measuring chain.", "assessment", unit="%", scale=0.01)
_add("uncertainty_u", "Zuschlag für die Messunsicherheit der Spannungen", "Margin for the uncertainty of voltages",
     "Bewertete Spannung = gemessene Spannung · (1 − Zuschlag). Den Zuschlag legen Sie selbst fest.",
     "Assessed voltage = measured voltage · (1 − margin). The margin is defined by you.", "assessment", unit="%",
     scale=0.01)
_add("r_typical", "Erwarteter Reduktionsfaktor bei 50 Hz", "Expected reduction factor at 50 Hz",
     "Der Bereich, in dem Sie den Reduktionsfaktor erwarten. Liegt das Ergebnis außerhalb, weist die Auswertung "
     "darauf hin.",
     "The range in which you expect the reduction factor. The evaluation points out a result outside it.",
     "assessment")
_add("z_e", "Erdungsimpedanz Z_E", "Earthing impedance Z_E",
     "Die Erdungsimpedanz, für die der Reststrom berechnet wird.",
     "The earthing impedance for which the residual current is computed.", "assessment", unit="Ω")
_add("z_e_max", "Ende der Achse Z_E im Bild", "End of the Z_E axis in the figure",
     "Bis zu dieser Erdungsimpedanz zeichnet das Bild den Reststrom über Z_E.",
     "The figure draws the residual current over Z_E up to this earthing impedance.", "assessment", unit="Ω")
_add("ig_choice", "Anteil der Grundschwingung", "Fundamental component",
     "Welcher Wert der Grundschwingung in den Reststrom eingeht: das Maximum oder der Median der Versuche, oder "
     "ein eigener Wert in A.",
     "Which value of the fundamental enters the residual current: the maximum or the median of the tests, or a "
     "value of your own in A.", "assessment", words=("max", "median"))
_add("loo_limit_pct", "Grenze der Kontrolle je Messung, relativ", "Limit of the check per measurement, relative",
     "Größte zulässige Abweichung, wenn eine Messung aus den übrigen vorhergesagt wird. Die Grenze legen Sie "
     "selbst fest.",
     "Largest permitted deviation when one measurement is predicted from the others. The limit is defined by "
     "you.", "assessment", unit="%")
_add("loo_limit_a", "Grenze der Kontrolle je Messung, absolut", "Limit of the check per measurement, absolute",
     "Größte zulässige Abweichung in A, wenn eine Messung aus den übrigen vorhergesagt wird.",
     "Largest permitted deviation in A when one measurement is predicted from the others.", "assessment", unit="A")
_add("resistive", "Daten für den ohmschen Ansatz", "Data for the resistive approach",
     "Die Daten Ihres Netzes für die Abschätzung mit dem ohmschen Ansatz. Leere Felder: Der Ansatz wird nicht "
     "gerechnet.",
     "The data of your network for the estimate with the resistive approach. Empty fields: the approach is not "
     "computed.", "assessment", editor="record", columns=(
         Column("U_thd95_V", ("95-%-Quantil der Oberschwingungsspannung in V", "95 % quantile of the harmonic "
                              "voltage in V"), "number", keep_none=True),
         Column("from_ll", ("Spannung ist Leiter-Leiter", "Voltage is line-to-line"), "switch"),
         Column("R_E_max", ("Größter Erdungswiderstand in Ω", "Largest earthing resistance in Ω"), "number",
                keep_none=True),
         Column("R1_km", ("R′₁ der Leitung in Ω/km", "R′₁ of the line in Ω/km"), "number", keep_none=True),
         Column("R0_km", ("R′₀ der Leitung in Ω/km", "R′₀ of the line in Ω/km"), "number", keep_none=True),
         Column("r", ("Reduktionsfaktor r", "Reduction factor r"), "number", keep_none=True),
         Column("I_res_max", ("Größter Reststrom in A", "Largest residual current in A"), "number",
                keep_none=True)))

# -- stages, sensors and reconstruction ----------------------------------------------------------------------

_add("stages", "Eigene Abschnitte", "Own stages",
     "Die Abschnitte des Fehlers von Hand, statt der automatischen Suche. Leer: automatische Suche.",
     "The stages of the fault by hand, instead of the automatic scan. Empty: automatic scan.",
     "stages", editor="table", shape="records", columns=(
         Column("name", ("Bezeichnung", "Name"), "text", required=True),
         Column("start", ("Beginn in s", "Start in s"), "number", required=True),
         Column("end", ("Ende in s", "End in s"), "number", required=True),
         Column("kind", ("Art", "Kind"), "choice", choices=STAGE_KINDS),
         Column("description", ("Beschreibung", "Description"), "text")))
_add("step_signals", "Weitere Signale für die Suche", "Further signals for the scan",
     "Kurznamen weiterer Kanäle, deren Sprünge Abschnitte trennen." + _NAMES_DE,
     "Short names of further channels whose steps divide stages." + _NAMES_EN, "stages")
_add("threshold", "Kleinster Sprung", "Smallest step",
     "Ein Sprung ab dieser Größe trennt zwei Abschnitte, bezogen auf die Leiter-Erde-Spannung.",
     "A step of at least this size divides two stages, as a share of the line-to-earth voltage.", "stages",
     unit="%", scale=0.01)
_add("min_ms", "Kleinster Abstand zweier Sprünge", "Smallest distance of two steps",
     "Sprünge, die dichter aufeinander folgen, zählen als einer.",
     "Steps that follow each other more closely count as one.", "stages", unit="ms")
_add("low", "Grenze für einen Leiter mit Fehler", "Bound of a faulted phase",
     "Ein Leiter mit einer Spannung unter diesem Anteil der Leiter-Erde-Spannung gilt als fehlerbehaftet.",
     "A phase with a voltage below this share of the line-to-earth voltage counts as faulted.", "stages", unit="%",
     scale=0.01)
_add("dead", "Grenze für spannungslos", "Bound of de-energized",
     "Liegen alle Leiter unter diesem Anteil der Leiter-Erde-Spannung, gilt der Abschnitt als spannungslos.",
     "With all phases below this share of the line-to-earth voltage the stage counts as de-energized.", "stages",
     unit="%", scale=0.01)
_add("displacement", "Grenze für eine Verlagerung", "Bound of a displacement",
     "Eine Nullspannung über diesem Anteil gilt als Verlagerung. Die natürliche Verlagerung des gelöschten Netzes "
     "muss darunter bleiben.",
     "A zero-sequence voltage above this share counts as a displacement. The natural displacement of the "
     "resonant-earthed network has to stay below it.", "stages", unit="%", scale=0.01)
_add("settle_ms", "Wartezeit nach einem Sprung", "Settling time after a step",
     "Erst nach dieser Zeit wird die Art eines Abschnitts bestimmt.",
     "The kind of a stage is determined only after this time.", "stages", unit="ms")
_add("stage_settings", "Auswerteparameter des einpoligen Abschnitts", "Evaluation parameters of the single-phase stage",
     "Feld für Fachleute: Änderungen der Auswerteparameter für den kurzen einpoligen Abschnitt, in der "
     "Schreibweise des Notebooks, z. B. {'T_win': 0.04}.",
     "A field for experts: changes of the evaluation parameters for the short single-phase stage, in the "
     "notation of the notebook, e.g. {'T_win': 0.04}.", "stages", editor="literal")
_add("currents", "Sensoren des Fehlerstroms", "Sensors of the fault current",
     "Kurznamen der Kanäle, die den Fehlerstrom messen. Leer: nach den Rollen der Kanäle." + _NAMES_DE,
     "Short names of the channels that measure the fault current. Empty: by the roles of the channels." + _NAMES_EN,
     "reconstruction")
_add("sensors", "Modelle der Sensoren", "Models of the sensors",
     "Feld für Fachleute: das Modell je Kanal in der Schreibweise des Notebooks, z. B. "
     "{'IF2': {'kind': 'rogowski', 'peak': 3000}}. Leer: aus der Korrekturdatei und dem Ausschwingen nach der "
     "Abschaltung.",
     "A field for experts: the model per channel in the notation of the notebook, e.g. "
     "{'IF2': {'kind': 'rogowski', 'peak': 3000}}. Empty: from the corrections file and the free response after "
     "the clearance.", "reconstruction", editor="literal")
_add("coupling", "Kanäle mit Wechselspannungskopplung", "Channels with AC coupling",
     "Kurznamen der Kanäle, deren Messkette hinter dem Begrenzer einen Hochpass hat." + _NAMES_DE,
     "Short names of the channels whose measuring chain has a high-pass behind the limiter." + _NAMES_EN,
     "reconstruction")
_add("EvolvingFaultSettings.reference", "Referenzsignale der Rekonstruktion", "References of the reconstruction",
     "Kurznamen der Kanäle, aus denen der Strom rekonstruiert wird. Leer: die Erdungsspannung. Das Wort „keine“: "
     "nur das Modell des Stroms." + _NAMES_DE,
     "Short names of the channels the current is reconstructed from. Empty: the earth potential rise. The word "
     "“none”: the model of the current alone." + _NAMES_EN, "reconstruction", empty_word=True)
_add("derivative", "Ableitung der Referenzen anpassen", "Fit the derivative of the references",
     "Ausschalten für eine Spannung über einer Längsimpedanz.",
     "Switch off for a voltage across a series impedance.", "reconstruction")
_add("second_reference", "Zweite Referenz", "Second reference",
     "Kurzname eines Kanals mit einer Referenz über einen anderen Weg, z. B. die Spannung des fehlerbehafteten "
     "Leiters an der Sammelschiene.",
     "Short name of a channel with a reference over another path, e.g. the voltage of the faulted phase at the "
     "busbar.", "reconstruction")
_add("wide_range", "Sensoren mit größerem Messbereich", "Sensors with a larger range",
     "Kurznamen der Kanäle, die denselben Strom mit größerem Messbereich messen. Sie sind der beste Beleg." +
     _NAMES_DE,
     "Short names of the channels that measure the same current with a larger range. They are the best "
     "evidence." + _NAMES_EN, "reconstruction")
_add("kirchhoff", "Fehlerstrom als Summe anderer Ströme", "Fault current as the sum of other currents",
     "Die Kanäle, deren Summe den Fehlerstrom ergibt, je mit ihrem Faktor (z. B. 1 oder −1).",
     "The channels whose sum is the fault current, each with its factor (e.g. 1 or −1).",
     "reconstruction", editor="table", shape="mapping", columns=(
         Column("key", ("Kanal", "Channel"), "text", required=True),
         Column("value", ("Faktor", "Factor"), "number", required=True)))
_add("start", "Beginn der Rekonstruktion", "Start of the reconstruction",
     "Ab diesem Zeitpunkt wird rekonstruiert. Leer: ab dem Abschnitt nach dem einpoligen Erdschluss.",
     "The reconstruction starts at this time. Empty: at the stage after the single-phase earth fault.",
     "reconstruction", unit="s")
_add("exclude", "Ausgeschlossene Zeitabschnitte", "Excluded time spans",
     "Zeitabschnitte, die nicht in die Anpassung eingehen.",
     "Time spans that do not enter the fit.", "reconstruction", editor="table", shape="pairs", columns=(
         Column("from", ("von in s", "from in s"), "number", required=True),
         Column("to", ("bis in s", "to in s"), "number", required=True)))
_add("lost", "Verlorene Abschnitte je Kanal", "Lost spans per channel",
     "Feld für Fachleute: Zeitabschnitte je Kanal, in denen sein Signal unbrauchbar ist, in der Schreibweise des "
     "Notebooks, z. B. {'IF2': [(2.31, 2.35)]}.",
     "A field for experts: time spans per channel in which its signal is unusable, in the notation of the "
     "notebook, e.g. {'IF2': [(2.31, 2.35)]}.", "reconstruction", editor="literal")
_add("max_gap_ms", "Längste überbrückte Lücke", "Longest bridged gap",
     "Lücken zwischen brauchbaren Abschnitten bis zu dieser Dauer werden überbrückt.",
     "Gaps between usable spans up to this duration are bridged.", "reconstruction", unit="ms")
_add("jackknife", "Streuung mit Jackknife schätzen", "Estimate the scatter with the jackknife",
     "Schätzt die Unsicherheit der Rekonstruktion, indem je ein Abschnitt weggelassen wird.",
     "Estimates the uncertainty of the reconstruction by leaving out one span at a time.", "reconstruction")
_add("current", "Verfahren des Hauptergebnisses", "Method of the main result",
     "Name des Verfahrens, dessen Strom als Hauptergebnis gilt. Leer: das erste, der beste Beleg.",
     "Name of the method whose current is the main result. Empty: the first, the best evidence.",
     "reconstruction")
_add("decay_ms", "Zeitkonstanten abklingender Gleichanteile", "Time constants of decaying DC components",
     "Zeitkonstanten in ms, mit Semikolon getrennt, oder „aus dem Modell“: die des Strommodells. Das Wort "
     "„keine“: ohne Gleichanteil.",
     "Time constants in ms, separated by semicolons, or “from the model”: that of the model of the current. The "
     "word “none”: no DC component.", "reconstruction", unit="ms", words=("model",), empty_word=True, free=True)

# -- power quality -----------------------------------------------------------------------------------------------

_add("pq_files", "PQ-Dateien der Sammelschiene", "PQ files of the busbar",
     "Exporte der Netzqualitätsmessung an der Sammelschiene, relativ zum Ordner der Kampagne. Aus ihnen stammen "
     "die Quantile der Oberschwingungsspannungen.",
     "Exports of the power-quality measurement at the busbar, relative to the folder of the campaign. They give "
     "the quantiles of the harmonic voltages.", "pq")
for _name in ("WithoutFaultSettings.pq_files", "NetworkModelSettings.pq_files"):
    _add(_name, "PQ-Dateien der Sammelschiene", "PQ files of the busbar",
         "Exporte der Netzqualitätsmessung an der Sammelschiene, relativ zum Arbeitsordner. Mehrere Dateien mit "
         "Semikolon trennen.",
         "Exports of the power-quality measurement at the busbar, relative to the work folder. Separate several "
         "files with semicolons.", "pq")
_add("pq_timezone", "Zeitzone des PQ-Geräts", "Time zone of the PQ instrument",
     "Zum Beispiel Europe/Berlin. Leer: wie in der Datei angegeben.",
     "For example Europe/Berlin. Empty: as stated in the file.", "pq")
_add("pq_quantile", "Quantil der 10-Minuten-Werte", "Quantile of the 10-min values",
     "Das Quantil der PQ-Messung, auf das skaliert wird, z. B. 95 %.",
     "The quantile of the PQ measurement that is scaled to, e.g. 95 %.", "pq", unit="%", scale=0.01)
_add("pq_safety_factor", "Faktor auf das Quantil", "Factor on the quantile",
     "Ein Faktor auf das Quantil der PQ-Messung, den Sie selbst festlegen (1 = kein Faktor).",
     "A factor on the quantile of the PQ measurement, defined by you (1 = no factor).", "pq")
_add("pq_factors", "Faktor nach Dauer der PQ-Messung", "Factor by the duration of the PQ measurement",
     "Statt des einen Faktors: ein Faktor je Mindestdauer der PQ-Messung in Tagen.",
     "Instead of the one factor: a factor per minimum duration of the PQ measurement in days.",
     "pq", editor="table", shape="mapping", columns=(
         Column("key", ("Mindestdauer in Tagen", "Minimum duration in days"), "number", required=True),
         Column("value", ("Faktor", "Factor"), "number", required=True)))
_add("pq_series", "Prognose über die Zeitreihe der PQ-Messung", "Forecast over the time series of the PQ measurement",
     "Rechnet die Prognose für jeden 10-Minuten-Wert und nimmt dann das Quantil, statt mit den Quantilen der "
     "Spannungen zu rechnen.",
     "Computes the forecast for every 10-min value and then takes the quantile, instead of computing with the "
     "quantiles of the voltages.", "pq")
_add("u95", "Quantile der Spannung von Hand", "Quantiles of the voltage by hand",
     "Das 95-%-Quantil der Oberschwingungsspannung je Ordnung, wenn keine PQ-Datei vorliegt.",
     "The 95 % quantile of the harmonic voltage per order, where there is no PQ file.",
     "pq", editor="table", shape="mapping", columns=(_ORDER, _VOLTAGE))
_add("u95_reference", "Bezug der Quantile von Hand", "Reference of the quantiles by hand",
     "Ob die Quantile Leiter-Leiter oder Leiter-Erde angegeben sind.",
     "Whether the quantiles are given line-to-line or line-to-earth.", "pq")
_add("thd95_percent", "95-%-Quantil des THD von Hand", "95 % quantile of the THD by hand",
     "Das 95-%-Quantil des THD der Leiter-Leiter-Spannung, wenn keine PQ-Datei vorliegt.",
     "The 95 % quantile of the THD of the line-to-line voltage, where there is no PQ file.", "pq", unit="%")

# -- method ----------------------------------------------------------------------------------------------------------

_add("orders", "Ordnungen", "Orders",
     "Die Ordnungen der Oberschwingungen, die ausgewertet werden, oder „automatisch“." + _ORDERS_DE,
     "The orders of the harmonics that are evaluated, or “automatic”." + _ORDERS_EN, "method", words=("auto",))
_add("WithoutFaultSettings.orders", "Ordnungen", "Orders",
     "Die Ordnungen des Mit- und Gegensystems, für die prognostiziert wird, z. B. 5; 7." + _ORDERS_DE,
     "The orders of the positive and negative sequence the forecast is made for, e.g. 5; 7." + _ORDERS_EN,
     "method")
_add("EvolvingFaultSettings.orders", "Ordnungen des Strommodells", "Orders of the model of the current",
     "Die Ordnungen, aus denen das Modell des Fehlerstroms besteht." + _ORDERS_DE,
     "The orders the model of the fault current consists of." + _ORDERS_EN, "reconstruction")
_add("normalization", "Normierung auf den Pegel der Quelle", "Normalization to the level of the source",
     "Gleicht Schwankungen der Oberschwingungsspannung zwischen den Versuchen aus: komplex (empfohlen), nur nach "
     "dem Betrag, oder „–“ für keine Normierung.",
     "Compensates fluctuations of the harmonic voltage between the tests: complex (recommended), by the magnitude "
     "alone, or “–” for none.", "method")
_add("level", "Pegel für die Normierung", "Level for the normalization",
     "Welcher Pegel der Spannung für die Normierung gilt: vor dem Fehler, nach dem Fehler oder der Mittelwert.",
     "Which level of the voltage is used for the normalization: before the fault, after the fault or the mean.",
     "method")
_add("method", "Anpassung der Ersatzquelle", "Fit of the equivalent source",
     "Das Verfahren der Ausgleichsrechnung für die Ersatzquelle.",
     "The method of the least-squares fit of the equivalent source.", "method")
_add("source", "Quellenspannung", "Source voltage",
     "Die gemessene Spannung als Quelle verwenden oder die angepasste.",
     "Use the measured voltage as the source, or the fitted one.", "method")
_add("source_impedance", "Quellenimpedanz aus den Versuchen", "Source impedance from the tests",
     "Welcher Wert aus den Versuchspaaren als Quellenimpedanz gilt.",
     "Which value from the pairs of tests is taken as the source impedance.", "method")
_add("source_voltage", "Spannung der Quelle", "Voltage of the source",
     "Welche Spannung die Quelle beschreibt.",
     "Which voltage describes the source.", "method")
_add("source_form", "Form der Quellenimpedanz", "Form of the source impedance",
     "Mit der komplexen Quellenimpedanz rechnen oder nur mit ihrem Betrag.",
     "Compute with the complex source impedance or with its magnitude alone.", "method")
_add("min_current_a", "Kleinster auswertbarer Strom", "Smallest usable current",
     "Ordnungen mit einem kleineren Strom im Versuch gehen nicht in das Modell ein.",
     "Orders with a smaller current in the test do not enter the model.", "method", unit="A")
_add("how", "Zusammenfassung mehrerer Versuche", "Combination of several tests",
     "Wie die Werte mehrerer Versuche zu einem Modell zusammengefasst werden.",
     "How the values of several tests are combined into one model.", "method")
_add("two_source", "Ordnungen mit einer Quelle im Fehler", "Orders with a source in the fault",
     "Ordnungen, bei denen im Fehler selbst eine Quelle entsteht. Bei ihnen wird die Impedanz nicht nachgeführt. "
     "Vorgabe: die Ordnungen des Nullsystems (3, 9, 15 …). Leer: keine Ordnung." + _ORDERS_DE,
     "Orders at which a source arises in the fault itself. Their impedance is not updated. Default: the orders "
     "of the zero sequence (3, 9, 15 …). Empty: no order." + _ORDERS_EN,
     "method", words=("zero_sequence",))
_add("sign", "Vorzeichen der Transformatorströme", "Sign of the transformer currents",
     "+1: wie gemessen (Verbraucherzählpfeilsystem), −1: umgekehrt. Leer: aus dem Winkel der vorgelagerten "
     "Impedanz.",
     "+1: as measured (consumer reference arrow system), −1: reversed. Empty: from the angle of the upstream "
     "impedance.", "method")
_add("ct_angle", "Winkelfehler der Stromwandler", "Angle error of the current transformers",
     "Der Winkelfehler in Grad, um den die Ströme korrigiert werden. Leer: keine Korrektur.",
     "The angle error in degrees by which the currents are corrected. Empty: no correction.", "method", unit="°",
     free=True)
_add("intervals", "Auswertebereiche je Aufzeichnung", "Intervals per recording",
     "Feld für Fachleute: Zeitabschnitte je Datei in der Schreibweise des Notebooks, z. B. "
     "{'TRU_02h.cfg': [(0.5, 9.5)]}. Leer: die ganze Aufzeichnung.",
     "A field for experts: time spans per file in the notation of the notebook, e.g. "
     "{'TRU_02h.cfg': [(0.5, 9.5)]}. Empty: the whole recording.", "method", editor="literal")
_add("v3_sequence", "System der Ordnung", "Sequence of the order",
     "Ob jede Ordnung in ihrem natürlichen System (5: Gegensystem, 7: Mitsystem) ausgewertet wird oder im anderen.",
     "Whether every order is evaluated in its natural sequence (5: negative, 7: positive) or in the other.",
     "method")
_add("sections_s", "Länge der Teilabschnitte", "Length of the sections",
     "Teilt jede Aufzeichnung in Abschnitte dieser Länge. Leer: jede Aufzeichnung als Ganzes.",
     "Divides every recording into sections of this length. Empty: every recording as a whole.", "method", unit="s")
_add("min_hv_share", "Kleinster Anteil der Hochspannungsseite", "Smallest share of the HV side",
     "Abschnitte, in denen die Oberschwingung zu einem kleineren Anteil aus dem vorgelagerten Netz stammt, gehen "
     "nicht ein. Leer: alle Abschnitte.",
     "Sections in which a smaller share of the harmonic comes from the upstream network are left out. Empty: all "
     "sections.", "method", unit="%", scale=0.01)
_add("upstream_recordings", "Aufzeichnungen zur Kontrolle der vorgelagerten Impedanz",
     "Recordings to check the upstream impedance",
     "Namen der Aufzeichnungen, in denen die Mittelspannungsseite die Änderung treibt." + _NAMES_DE,
     "Names of the recordings in which the medium-voltage side drives the variation." + _NAMES_EN, "method")

# -- channels and corrections --------------------------------------------------------------------------------

_add("apply_corrections", "Korrekturdatei der Kampagne anwenden", "Apply the corrections file of the campaign",
     "Wendet die Korrekturen der Kampagne an (Wandlerfaktoren, Vorzeichen, Rollen der Kanäle).",
     "Applies the corrections of the campaign (transducer factors, signs, roles of the channels).", "channels")
_add("role_overrides", "Rollen der Kanäle für diesen Lauf", "Roles of the channels for this run",
     "Weist einem Kanal für diesen Lauf eine andere Rolle zu. Rolle leer: Der Kanal hat keine Rolle.",
     "Gives a channel another role for this run. Role empty: the channel has no role.",
     "channels", editor="table", shape="mapping", columns=(
         Column("key", ("Kanal", "Channel"), "text", required=True),
         Column("value", ("Rolle", "Role"), "text", keep_none=True)))
_add("main_channel", "Hauptkanal je Rolle", "Main channel per role",
     "Legt fest, welcher Kanal eine Rolle vertritt, wenn mehrere Kanäle sie haben.",
     "States which channel stands for a role where several channels have it.",
     "channels", editor="table", shape="mapping", columns=(
         Column("key", ("Rolle", "Role"), "text", required=True),
         Column("value", ("Kanal", "Channel"), "text", required=True)))
_add("alignment", "Zeitversatz zwischen Teilsystemen", "Time offset between subsystems",
     "Feld für Fachleute: der Zeitversatz zwischen getrennt aufgezeichneten Teilsystemen in der Schreibweise des "
     "Notebooks.",
     "A field for experts: the time offset between subsystems recorded separately, in the notation of the "
     "notebook.", "channels", editor="literal")
_add("fs_override", "Abtastrate bei fehlerhafter Zeitbasis", "Sampling rate for a defective time base",
     "Nur wenn die Datei eine falsche Abtastrate nennt: die richtige. Leer: wie in der Datei.",
     "Only where the file states a wrong sampling rate: the right one. Empty: as in the file.", "channels",
     unit="Hz")
_add("rms_file", "Effektivwert-Export des Rekorders", "RMS export of the recorder",
     "Eine Datei mit den Effektivwerten des Rekorders zur Kontrolle, relativ zum Ordner der Kampagne.",
     "A file with the RMS values of the recorder as a check, relative to the folder of the campaign.", "channels")
_add("f_nominal", "Netzfrequenz", "Network frequency",
     "Die Nennfrequenz des Netzes.", "The rated frequency of the network.", "channels", unit="Hz")

# -- output and export -------------------------------------------------------------------------------------------

_add("v_curve", "Grundschwingungsverlauf und Resonanzkurve", "Fundamental trend and resonance curve",
     "Zeichnet den Verlauf der Grundschwingung und daraus die Resonanzkurve.",
     "Draws the trend of the fundamental and from it the resonance curve.", "output")
_add("show_envelope", "Hüllkurve der Augenblickswerte", "Envelope of the instantaneous values",
     "Zeichnet im Effektivwertverlauf auch die Hüllkurve der Augenblickswerte.",
     "Also draws the envelope of the instantaneous values in the RMS trend.", "output")
_add("export_formats", "Formate der Bilder", "Formats of the figures",
     "In diesen Formaten werden die Bilder gespeichert.",
     "The figures are saved in these formats.", "output", options=("pdf", "svg", "png"))
_add("record_intervals", "Bereiche im Messregister vermerken", "Note the intervals in the register",
     "Schreibt die Auswertebereiche beim Export in das Messregister.",
     "Writes the analysis intervals into the register of measurements on export.", "output")
_add("explorer_html", "Signalansicht als HTML-Datei", "Signal explorer as an HTML file",
     "Speichert beim Export die interaktive Signalansicht als HTML-Datei.",
     "Saves the interactive signal explorer as an HTML file on export.", "output")

# -- report ------------------------------------------------------------------------------------------------------

_add("report", "Angaben für den Bericht", "Details of the report",
     "Die Angaben der Titelseite. Sind alle Felder leer, wird kein Bericht geschrieben.",
     "The details of the title page. With all fields empty no report is written.",
     "report", editor="record", columns=(
         Column("network", ("Netz", "Network"), "text"),
         Column("authors", ("Verfasser (mit Semikolon trennen)", "Authors (separate with semicolons)"), "texts"),
         Column("expansion", ("Abschnitt zum Netzausbau", "Section on the network expansion"), "switch"),
         Column("places", ("Bezeichnungen der Messorte", "Names of the measurement sites"), "table",
                shape="mapping", columns=(
                    Column("key", ("Ordner des Messorts", "Folder of the site"), "text", required=True),
                    Column("value", ("Bezeichnung im Bericht", "Name in the report"), "text", required=True)))))
_add("photos", "Fotos", "Photos",
     "Fotos für den Bericht: je Bezeichnung die Bilddatei, relativ zum Ordner der Kampagne.",
     "Photos for the report: the image file per caption, relative to the folder of the campaign.",
     "report", editor="table", shape="mapping", columns=(
         Column("key", ("Bezeichnung", "Caption"), "text", required=True),
         Column("value", ("Bilddatei", "Image file"), "text", required=True)))
_add("report_template", "Word-Vorlage", "Word template",
     "Eine eigene Vorlage (.docx) für den Bericht. Leer: die Vorlage von groundfault.",
     "A template of your own (.docx) for the report. Empty: the template of groundfault.", "report")
_add("report_styles", "Formatvorlagen der Word-Vorlage", "Styles of the Word template",
     "Nur mit eigener Vorlage: welche Formatvorlage für welches Element des Berichts gilt.",
     "Only with a template of your own: which style applies to which element of the report.",
     "report", editor="table", shape="mapping", columns=(
         Column("key", ("Element", "Element"), "text", required=True),
         Column("value", ("Formatvorlage", "Style"), "text", required=True)))
_add("report_pdf", "Bericht auch als PDF", "Report also as a PDF",
     "Wandelt den Bericht zusätzlich in ein PDF um (braucht Word oder LibreOffice).",
     "Also converts the report into a PDF (needs Word or LibreOffice).", "report")

# -- groundmeas --------------------------------------------------------------------------------------------------

_add("groundmeas_db", "Datenbank der Erdungsmessungen", "Database of the earthing measurements",
     "Die groundmeas-Datenbank, relativ zum Arbeitsordner. Leer: die Datenbank des Arbeitsordners, sonst die für "
     "groundmeas eingerichtete.",
     "The groundmeas database, relative to the work folder. Empty: the database of the work folder, otherwise "
     "the one configured for groundmeas.", "groundmeas")
_add("groundmeas_location", "Messort in der Datenbank", "Site in the database",
     "Der Name des Messorts in groundmeas. Leer: aus der Kampagne.",
     "The name of the site in groundmeas. Empty: from the campaign.", "groundmeas")
_add("groundmeas_measurements", "Nummern der Erdungsmessungen", "Numbers of the earthing measurements",
     "Die Nummern der Messungen in groundmeas, mit denen verglichen wird. Leer: alle des Messorts." + _ORDERS_DE,
     "The numbers of the measurements in groundmeas to compare with. Empty: all of the site." + _ORDERS_EN,
     "groundmeas")
_add("groundmeas_export", "Ergebnis in die Datenbank eintragen", "Enter the result into the database",
     "Trägt die Ergebnisse dieser Auswertung in groundmeas ein. „Nein“ zeigt nur, was eingetragen würde.",
     "Enters the results of this evaluation into groundmeas. “No” only shows what would be entered.",
     "groundmeas")
_add("groundmeas_uncertain", "Unsichere Werte", "Uncertain values",
     "Ob unsichere Werte gekennzeichnet eingetragen oder weggelassen werden.",
     "Whether uncertain values are entered with a mark or left out.", "groundmeas")
_add("groundmeas_units", "Einheiten in der Datenbank", "Units in the database",
     "Ob die Werte passend skaliert oder in Grundeinheiten eingetragen werden.",
     "Whether the values are entered suitably scaled or in base units.", "groundmeas")
_add("groundmeas_description", "Beschreibung des Eintrags", "Description of the entry",
     "Ein freier Text zum Eintrag in groundmeas.", "A free text for the entry in groundmeas.", "groundmeas")
_add("groundmeas_timezone", "Zeitzone des Eintrags", "Time zone of the entry",
     "Zum Beispiel Europe/Berlin. Leer: die Zeitzone des Rechners.",
     "For example Europe/Berlin. Empty: the time zone of the computer.", "groundmeas")
_add("groundmeas_timestamp", "Zeitpunkt des Eintrags", "Time of the entry",
     "Der Zeitpunkt der Messung, z. B. 2026-01-15 09:00. Leer: der Beginn der Aufzeichnung.",
     "The time of the measurement, e.g. 2026-01-15 09:00. Empty: the start of the recording.", "groundmeas")

# -- evaluation parameters (groundfault.Settings) ----------------------------------------------------------

_add("settings", "Auswerteparameter", "Evaluation parameters",
     "Fenster, Ordnungen und Gleichanteil der Auswertung. Die Vorgaben passen für die meisten Messungen. "
     "Grenzwerte und Zuschläge stehen unter „Bewertung und Grenzwerte“.",
     "Windows, orders and DC removal of the evaluation. The defaults suit most measurements. Limits and margins "
     "stand under “Assessment and limits”.", "evaluation")
_add("Settings.f_nominal", "Netzfrequenz", "Network frequency",
     "Die Nennfrequenz des Netzes.", "The rated frequency of the network.", "window", unit="Hz")
_add("T_win", "Fensterlänge", "Window length",
     "Die Länge eines Auswertefensters. 0,2 s sind zehn Perioden bei 50 Hz.",
     "The length of an analysis window. 0.2 s are ten periods at 50 Hz.", "window", unit="s")
_add("T_hop", "Abstand der Fenster", "Hop between windows",
     "Der Abstand zwischen den Anfängen zweier Fenster. Leer: die Fensterlänge (Fenster ohne Überlappung).",
     "The distance between the starts of two windows. Empty: the window length (windows without overlap).",
     "window", unit="s")
_add("window", "Fensterfunktion", "Window function",
     "Die Fensterfunktion der Fourier-Analyse.", "The window function of the Fourier analysis.", "window")
_add("dc", "Entfernen des Gleichanteils", "Removal of the DC component",
     "Wie der Gleichanteil vor der Analyse entfernt wird. Der Hochpass entfernt auch den abklingenden "
     "Gleichanteil nach dem Fehlereintritt und eine langsam driftende Zange. Die Harmonischen sind bei jedem "
     "Verfahren gleich; der Unterschied liegt im Echteffektivwert.",
     "How the DC component is removed before the analysis. The high-pass also removes the DC component that "
     "decays after the fault inception and a slowly drifting clamp. The harmonics are the same with every "
     "method; the difference lies in the true RMS value.", "window",
     values={"median": ("Median je Fenster", "median per window"), "mean": ("Mittelwert je Fenster", "mean per window"),
             "none": ("nicht entfernen", "do not remove")})
_add("dc_cutoff_hz", "Grenzfrequenz des Hochpasses", "Cut-off frequency of the high-pass",
     "Höchstens ein Viertel der Netzfrequenz.", "At most a quarter of the network frequency.", "window", unit="Hz")
_add("estimate_frequency", "Grundfrequenz je Bereich schätzen", "Estimate the fundamental frequency per interval",
     "Aus: Es wird mit der Nennfrequenz gerechnet.", "Off: the rated frequency is used.", "window")
_add("f1_method", "Verfahren der Frequenzschätzung", "Method of the frequency estimate",
     "Das Verfahren der Frequenzschätzung; das andere dient zur Kontrolle.",
     "The method of the frequency estimate; the other one serves as a cross-check.", "window",
     values={"phase": ("Phasenfortschritt der Grundschwingung", "phase progression of the fundamental")})
_add("f1_source", "Grundfrequenz des stationären Bereichs", "Fundamental frequency of the steady-state interval",
     "Im Bereich selbst geschätzt, oder aus dem Bereich vor dem Fehler übernommen (für einen Abschnitt von "
     "wenigen Perioden).",
     "Estimated in the interval itself, or taken from the interval before the fault (for a stage of a few "
     "periods).", "window")
_add("max_search_hop", "Feinerer Abstand für die Suche des Maximums", "Finer hop for the search of the maximum",
     "Ein feinerer Abstand der Fenster nur für die Suche des Fensters mit dem größten Strom. Leer: wie der "
     "Abstand der Fenster.",
     "A finer hop of the windows only for the search of the window with the largest current. Empty: as the hop "
     "between windows.", "window", unit="s")
_add("harmonics", "Ordnungen in der Bewertungstabelle", "Orders in the assessment table",
     "Die Ordnungen des Fehlerstroms in der Tabelle der Bewertungsgrößen. Die Grundschwingung ist immer dabei." +
     _ORDERS_DE,
     "The orders of the fault current in the table of the assessment quantities. The fundamental is always "
     "included." + _ORDERS_EN, "harmonics")
_add("export_orders", "Ordnungen in der Ergebnisdatei", "Orders in the result file",
     "Die Ordnungen, deren Zeiger gespeichert werden. Das Ersatzquellenverfahren der Kampagne braucht sie." +
     _ORDERS_DE,
     "The orders whose phasors are saved. The equivalent-source method of the campaign needs them." + _ORDERS_EN,
     "harmonics")
_add("voltage_harmonics", "Ordnungen der Spannungspegel", "Orders of the voltage levels",
     "Die Ordnungen der Spannungspegel vor und nach dem Fehler." + _ORDERS_DE,
     "The orders of the voltage levels before and after the fault." + _ORDERS_EN, "harmonics")
_add("thd_max_order", "Höchste Ordnung des THD", "Highest order of the THD",
     "Der THD umfasst die Ordnungen 2 bis zu dieser (40 nach IEC 61000-4-7).",
     "The THD covers the orders 2 up to this one (40 as in IEC 61000-4-7).", "harmonics")
_add("correct_polarity", "Polarität des Fehlerstroms berichtigen", "Correct the polarity of the fault current",
     "Ein negativer Wirkanteil ist physikalisch unmöglich: Die Zeiger des Fehlerstroms werden dann um 180° "
     "gedreht.",
     "A negative active component is physically impossible: the phasors of the fault current are then rotated by "
     "180°.", "harmonics")
_add("uncertainty_I", "Zuschlag für die Messunsicherheit der Ströme", "Margin for the uncertainty of currents",
     "Bewerteter Strom = gemessener Strom · (1 + Zuschlag). Den Zuschlag legen Sie selbst fest.",
     "Assessed current = measured current · (1 + margin). The margin is defined by you.", "assessment", unit="%",
     scale=0.01)
_add("uncertainty_U", "Zuschlag für die Messunsicherheit der Spannungen", "Margin for the uncertainty of voltages",
     "Bewertete Spannung = gemessene Spannung · (1 − Zuschlag). Den Zuschlag legen Sie selbst fest.",
     "Assessed voltage = measured voltage · (1 − margin). The margin is defined by you.", "assessment", unit="%",
     scale=0.01)
_add("ires_limits", "Grenzwerte des Reststroms", "Limits of the residual current",
     "Grenzwerte, die Sie selbst festlegen. Die Spannungen der Station werden auf sie hochgerechnet." +
     _SEMICOLON_DE,
     "Limits defined by you. The voltages of the station are extrapolated to them." + _SEMICOLON_EN, "assessment",
     unit="A")
_add("u_thd95_percent", "95-%-Quantil des THD", "95 % quantile of the THD",
     "Das 95-%-Quantil des THD der Leiter-Leiter-Spannung aus einer PQ-Messung. Damit wird der Oberschwingungs"
     "anteil auf dieses Quantil skaliert.",
     "The 95 % quantile of the THD of the line-to-line voltage from a PQ measurement. It scales the harmonic "
     "content to this quantile.", "pq", unit="%")
_add("u_thd95_volt", "95-%-Quantil der Oberschwingungsspannung", "95 % quantile of the harmonic voltage",
     "Statt des THD in Prozent: das 95-%-Quantil der Oberschwingungsspannung (Leiter-Leiter).",
     "Instead of the THD in percent: the 95 % quantile of the harmonic voltage (line-to-line).", "pq", unit="V")
_add("pq_u95", "95-%-Quantil der Spannung je Ordnung", "95 % quantile of the voltage per order",
     "Mit diesen Werten wird jede Ordnung des Mit- oder Gegensystems mit ihrer eigenen Spannung skaliert.",
     "With these values every order of the positive or negative sequence is scaled with its own voltage.",
     "pq", editor="table", shape="mapping", columns=(_ORDER, _VOLTAGE))
_add("pq_u95_reference", "Bezug der Quantile je Ordnung", "Reference of the quantiles per order",
     "Ob die Quantile Leiter-Erde oder Leiter-Leiter angegeben sind.",
     "Whether the quantiles are given line-to-earth or line-to-line.", "pq")
_add("pq_min_level_V", "Kleinster Pegel für einen eigenen Faktor", "Smallest level for a factor of its own",
     "Eine Ordnung mit einem kleineren Pegel im Versuch wird mit dem Faktor des THD skaliert.",
     "An order with a smaller level in the test is scaled with the factor of the THD.", "pq", unit="V")
_add("thd_reference", "Bezugsbereich der Skalierung", "Reference interval of the scaling",
     "Auf welchen Bereich sich der gemessene THD und die Pegel je Ordnung beziehen.",
     "Which interval the measured THD and the levels per order refer to.", "pq")
_add("transformer_voltage", "Seite der Transformatorströme", "Side of the transformer currents",
     "Auf welcher Seite des Transformators die Ströme gemessen sind.",
     "On which side of the transformer the currents are measured.", "transformer")
_add("transformer_sign", "Vorzeichen der Transformatorströme", "Sign of the transformer currents",
     "+1: wie gemessen (Verbraucherzählpfeilsystem), −1: umgekehrt. Leer: aus dem Winkel der vorgelagerten "
     "Impedanz im Fehler.",
     "+1: as measured (consumer reference arrow system), −1: reversed. Empty: from the angle of the upstream "
     "impedance during the fault.", "transformer")
_add("exclude_disturbances", "Gestörte Zustände auslassen", "Leave out disturbed states",
     "Fenster während einer Wirkreststromerhöhung oder nach einem Sprung des Blindanteils gehen nicht in die "
     "Ergebnisse ein. Aus: Sie werden nur gemeldet.",
     "Windows during an active residual current increase or after a step of the reactive component do not enter "
     "the results. Off: they are only reported.", "disturbances")
_add("disturbance_threshold", "Kleinster Sprung einer Störung", "Smallest step of a disturbance",
     "Ein Sprung des Wirk- oder Blindanteils ab diesem Anteil des Grundschwingungsstroms gilt als Störung.",
     "A step of the active or reactive component of at least this share of the fundamental current counts as a "
     "disturbance.", "disturbances", unit="%", scale=0.01)
_add("exclude_saturation", "Fenster mit gesättigtem Sensor auslassen", "Leave out windows with a saturated sensor",
     "Fenster mit gesättigten Abtastwerten des Fehlerstroms gehen nicht in die Ergebnisse ein. Aus: Sie werden "
     "nur gemeldet.",
     "Windows with saturated samples of the fault current do not enter the results. Off: they are only reported.",
     "disturbances")


def info(cls: Optional[type], name: str) -> Info:
    """
    What the form says about a field.

    Parameters
    ----------
    cls : type, optional
        The settings class; its own entry ``"<Class>.<field>"`` comes first.
    name : str
        The field.

    Returns
    -------
    Info
        The entry; for a field the catalogue does not know, its name as label
        and no help (the form then takes the docstring).

    Examples
    --------
    >>> info(None, "u_n").unit, info(None, "u_n").scale
    ('kV', 1000.0)
    """
    own = FIELDS.get(f"{cls.__name__}.{name}") if cls is not None else None
    return own or FIELDS.get(name) or Info((name, name), ("", ""))


def group_title(key: str, language: str) -> str:
    """The title of a group of fields in ``language`` (``"de"`` or ``"en"``)."""
    german, english = GROUPS.get(key, GROUPS["more"])
    return german if language == "de" else english


def value_label(value: Any, language: str, own: Optional[Dict[Any, Texts]] = None) -> str:
    """
    The word shown for an option.

    Parameters
    ----------
    value : Any
        The option (a word, True, False or None).
    language : {"de", "en"}
        Language of the page.
    own : dict, optional
        Labels of the field that differ from the general ones.

    Returns
    -------
    str
        The label; the option itself if it has none.

    Examples
    --------
    >>> value_label("pre_fault", "de"), value_label(None, "en"), value_label("pdf", "de")
    ('vor dem Fehler', '–', 'pdf')
    """
    for table in (own or {}, VALUE_LABELS):
        for key, texts in table.items():
            if key is value or (type(key) is type(value) and key == value):
                return texts[0] if language == "de" else texts[1]
    return str(value)
