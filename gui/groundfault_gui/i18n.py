# groundfault_gui/i18n.py
"""
Texts of the GUI in German and English.

Only the GUI's own words live here: titles, buttons, tooltips. Everything
the library writes -- the hints of a step, the column names and codes of its
tables, the axis titles of its figures -- comes from ``groundfault.i18n`` in
the language of the page, because every step runs in that language.
"""

from typing import Dict, List

__all__ = ["LANGUAGES", "STRINGS", "missing_keys", "text"]

#: The languages of the GUI; the first is the default.
LANGUAGES = ("de", "en")

STRINGS: Dict[str, Dict[str, str]] = {
    "de": {
        "app_title": "groundfault",
        "language": "Sprache",
        "theme": "Erscheinungsbild",
        "theme_auto": "Wie das System",
        "theme_light": "Hell",
        "theme_dark": "Dunkel",
        "open_folder": "Arbeitsordner öffnen",
        "close_folder": "Arbeitsordner schließen",
        "start_title": "Erdschlussversuche auswerten",
        "start_subtitle": "Messungen, Kampagnen und die Prognose des Erdschlussreststroms – ohne Notebook.",
        "work_folder": "Arbeitsordner",
        "work_folder_hint": "Der Ordner mit dem Kampagnenordner (campaigns oder 01_Messkampagnen) oder ein Ordner "
                            "darin. Die Messdaten bleiben, wo sie sind.",
        "path": "Pfad",
        "path_example": "z. B. ~/Erdschlussmessungen",
        "open": "Öffnen",
        "browse": "Durchsuchen …",
        "demo_title": "Demo-Kampagne",
        "demo_text": "Eine synthetische Kampagne mit bekannter Lösung: drei Versuche im Umspannwerk, eine Station, "
                     "eine PQ-Messung und eine groundmeas-Datenbank.",
        "demo_create": "Demo anlegen und öffnen",
        "demo_folder": "Ordner der Demo",
        "folder_missing": "Ordner nicht gefunden",
        "folder_opened": "Arbeitsordner geöffnet",
        "choose_folder": "Arbeitsordner wählen",
        "choose_file": "Datei wählen",
        "choose_this_folder": "Diesen Ordner nehmen",
        "folder_up": "Ordner nach oben",
        "folder_empty": "Leerer Ordner",
        "cancel_dialog": "Abbrechen",
        "campaign": "Kampagne",
        "no_campaigns": "Der Arbeitsordner enthält noch keine Kampagne.",
        "tab_recordings": "Aufzeichnungen",
        "recordings_title": "Aufzeichnungen der Kampagne",
        "refresh": "Neu einlesen",
        "no_rows": "Keine Zeilen",
        "busy": "Läuft …",
        "queued": "Wartet …",
        "cancel": "Abbrechen",
        "cancelled": "Abgebrochen",
        "job_failed": "Fehlgeschlagen",
        "layout": "Ordnerstruktur",
        "layout_en": "englisch",
        "layout_de": "deutsch",
        "tab_measurement": "Messung",
        "tab_campaign": "Kampagne",
        "tab_without_fault": "Ohne Erdschluss",
        "tab_network_model": "Netzmodell",
        "tab_evolving": "Doppelerdschluss",
        "title_measurement": "Messung auswerten",
        "title_campaign": "Kampagne auswerten",
        "title_without_fault": "Prognose ohne Erdschluss (V3)",
        "title_network_model": "Netzmodell und Prognose (V4 bis V7)",
        "title_evolving": "Doppelerdschluss und gesättigte Sensoren",
        "flow_hint_measurement": "Eine Aufzeichnung eines Erdschlussversuchs auswerten – die Schritte des Notebooks "
                                 "„Messung auswerten“.",
        "flow_hint_campaign": "Die ausgewerteten Messungen einer Kampagne zusammenführen: Ersatzquellenverfahren, "
                              "Reststrom, PQ-Skalierung, Stationen, Export und Bericht.",
        "flow_hint_without_fault": "Den Oberschwingungsreststrom ohne Erdschluss prognostizieren – aus den Netzdaten "
                                   "und Aufzeichnungen des ungestörten Trafoknotens (V3).",
        "flow_hint_network_model": "Das Netzmodell aus Erdschlussversuchen und aufgezeichneten Erdschlüssen bilden, "
                                   "prüfen und den Reststrom prognostizieren (V4 bis V7).",
        "flow_hint_evolving": "Einen Doppelerdschluss in Abschnitte teilen, gesättigte Sensoren finden, den Strom "
                              "rekonstruieren und jeden Abschnitt auswerten.",
        "settings_hint": "Zeigen Sie auf ein Feld, um seine Hilfe zu sehen. Zahlen mit Komma oder Punkt; mehrere "
                         "Werte mit Semikolon trennen. Leere Felder nehmen die Vorgabe der Auswertung.",
        "demo_values": "Demo-Werte",
        "steps_title": "Schritte",
        "steps_all": "Alle",
        "steps_none": "Keine",
        "run": "Ausführen",
        "no_results": "Noch keine Ergebnisse – Schritte wählen und ausführen.",
        "no_steps": "Kein Schritt gewählt.",
        "stale_results": "Die Ergebnisse gehören zu früheren Einstellungen. „Ausführen“ rechnet mit den Eingaben "
                         "von jetzt.",
        "form_invalid": "Bitte diese Eingaben prüfen",
        "required": "Bitte ausfüllen",
        "out_of_range": "Der Wert muss {range} sein",
        "number_expected": "Zahl erwartet",
        "integer_expected": "Ganze Zahl erwartet",
        "numbers_expected": "Zahlen erwartet, mit Semikolon getrennt, z. B. 60; 90; 120",
        "integers_expected": "Ganze Zahlen erwartet, z. B. 5; 7 oder 1–25",
        "literal_expected": "Schreibweise des Notebooks erwartet",
        "pair_incomplete": "Bitte beide Werte angeben oder beide leer lassen",
        "pair_order": "„von“ muss kleiner sein als „bis“",
        "row_invalid": "Bitte Zeile {row} prüfen",
        "row_order": "Zeile {row}: „von“ muss kleiner sein als „bis“",
        "duplicate_key": "„{entry}“ steht in mehr als einer Zeile",
        "record_invalid": "Bitte die markierten Felder prüfen",
        "file_missing": "Die Datei wurde nicht gefunden",
        "from": "von",
        "to": "bis",
        "in_unit": "in",
        "row_add": "Zeile hinzufügen",
        "row_delete": "Zeile löschen",
        "notebook_name": "Name im Notebook: {name}",
        "suggestion": "Vorschlag übernehmen: stationärer Bereich {value}",
        "range_value": "{start} bis {end} s",
        "from_register": "Aus dem Messregister übernommen",
        "files_written": "Geschriebene Dateien",
        "step_failed": "Der Schritt ist abgebrochen",
        "unexpected_error": "Unerwarteter Fehler ({kind})",
        "path_empty": "Bitte einen Ordner angeben oder mit „Durchsuchen“ wählen.",
    },
    "en": {
        "app_title": "groundfault",
        "language": "Language",
        "theme": "Appearance",
        "theme_auto": "As the system",
        "theme_light": "Light",
        "theme_dark": "Dark",
        "open_folder": "Open work folder",
        "close_folder": "Close work folder",
        "start_title": "Evaluate staged earth-fault tests",
        "start_subtitle": "Measurements, campaigns and the forecast of the residual earth-fault current – without a "
                          "notebook.",
        "work_folder": "Work folder",
        "work_folder_hint": "The folder with the campaigns folder (campaigns or 01_Messkampagnen) or a folder in it. "
                            "The measurement data stays where it is.",
        "path": "Path",
        "path_example": "e.g. ~/earth-fault-tests",
        "open": "Open",
        "browse": "Browse …",
        "demo_title": "Demo campaign",
        "demo_text": "A synthetic campaign with known solution: three tests in the substation, a station, a PQ "
                     "measurement and a groundmeas database.",
        "demo_create": "Create and open the demo",
        "demo_folder": "Folder of the demo",
        "folder_missing": "Folder not found",
        "folder_opened": "Work folder opened",
        "choose_folder": "Choose the work folder",
        "choose_file": "Choose a file",
        "choose_this_folder": "Take this folder",
        "folder_up": "Folder up",
        "folder_empty": "Empty folder",
        "cancel_dialog": "Cancel",
        "campaign": "Campaign",
        "no_campaigns": "The work folder holds no campaign yet.",
        "tab_recordings": "Recordings",
        "recordings_title": "Recordings of the campaign",
        "refresh": "Read again",
        "no_rows": "No rows",
        "busy": "Running …",
        "queued": "Waiting …",
        "cancel": "Cancel",
        "cancelled": "Cancelled",
        "job_failed": "Failed",
        "layout": "Folder layout",
        "layout_en": "English",
        "layout_de": "German",
        "tab_measurement": "Measurement",
        "tab_campaign": "Campaign",
        "tab_without_fault": "Without fault",
        "tab_network_model": "Network model",
        "tab_evolving": "Double earth fault",
        "title_measurement": "Evaluate a measurement",
        "title_campaign": "Evaluate a campaign",
        "title_without_fault": "Forecast without an earth fault (V3)",
        "title_network_model": "Network model and forecast (V4 to V7)",
        "title_evolving": "Double earth fault and saturated sensors",
        "flow_hint_measurement": "Evaluate one recording of a staged earth-fault test – the steps of the notebook "
                                 "“evaluate measurement”.",
        "flow_hint_campaign": "Combine the evaluated measurements of a campaign: equivalent-source method, residual "
                              "current, PQ scaling, stations, export and report.",
        "flow_hint_without_fault": "Forecast the harmonic residual current without an earth fault – from the network "
                                   "data and recordings of the undisturbed transformer node (V3).",
        "flow_hint_network_model": "Build the network model from staged tests and recorded earth faults, check it and "
                                   "forecast the residual current (V4 to V7).",
        "flow_hint_evolving": "Split a double earth fault into stages, find saturated sensors, reconstruct the "
                              "current and evaluate every stage.",
        "settings_hint": "Point at a field to see its help. Numbers with a comma or a point; separate several "
                         "values with semicolons. An empty field takes the default of the evaluation.",
        "demo_values": "Demo values",
        "steps_title": "Steps",
        "steps_all": "All",
        "steps_none": "None",
        "run": "Run",
        "no_results": "No results yet – choose steps and run them.",
        "no_steps": "No step chosen.",
        "stale_results": "The results belong to earlier settings. “Run” computes with the present inputs.",
        "form_invalid": "Please check these inputs",
        "required": "Please fill in",
        "out_of_range": "The value must be {range}",
        "number_expected": "A number is expected",
        "integer_expected": "A whole number is expected",
        "numbers_expected": "Numbers are expected, separated by semicolons, e.g. 60; 90; 120",
        "integers_expected": "Whole numbers are expected, e.g. 5; 7 or 1–25",
        "literal_expected": "The notation of the notebook is expected",
        "pair_incomplete": "Please give both values or leave both empty",
        "pair_order": "“from” must be less than “to”",
        "row_invalid": "Please check row {row}",
        "row_order": "Row {row}: “from” must be less than “to”",
        "duplicate_key": "“{entry}” stands in more than one row",
        "record_invalid": "Please check the marked fields",
        "file_missing": "The file was not found",
        "from": "from",
        "to": "to",
        "in_unit": "in",
        "row_add": "Add a row",
        "row_delete": "Delete the row",
        "notebook_name": "Name in the notebook: {name}",
        "suggestion": "Take the proposal: steady-state interval {value}",
        "range_value": "{start} to {end} s",
        "from_register": "Taken from the register of measurements",
        "files_written": "Files written",
        "step_failed": "The step broke off",
        "unexpected_error": "Unexpected error ({kind})",
        "path_empty": "Please name a folder or choose one with “Browse”.",
    },
}


def text(language: str, key: str, **values: object) -> str:
    """
    The text of ``key`` in ``language``, filled with ``values``.

    Parameters
    ----------
    language : {"de", "en"}
        The language; an unknown one falls back to German.
    key : str
        The text key.
    **values
        Fields of the text (``str.format``).

    Returns
    -------
    str
        The text; the key itself if no language has it.

    Examples
    --------
    >>> text("en", "open"), text("de", "open")
    ('Open', 'Öffnen')
    """
    strings = STRINGS.get(language, STRINGS[LANGUAGES[0]])
    template = strings.get(key) or STRINGS["en"].get(key) or key
    return template.format(**values) if values else template


def missing_keys() -> List[str]:
    """
    Keys that one language has and the other has not.

    Returns
    -------
    list of str
        ``"<language>:<key>"`` for every missing text, sorted.
    """
    keys = set().union(*(STRINGS[lang] for lang in LANGUAGES))
    return sorted(f"{lang}:{key}" for lang in LANGUAGES for key in keys if key not in STRINGS[lang])
