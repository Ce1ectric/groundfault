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
        "theme": "Darstellung",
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
        "browse": "Durchsuchen",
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
        "folder_up": "Übergeordneter Ordner",
        "folder_empty": "Leerer Ordner",
        "cancel_dialog": "Abbrechen",
        "campaign": "Kampagne",
        "no_campaigns": "Der Arbeitsordner enthält noch keine Kampagne.",
        "tab_recordings": "Aufzeichnungen",
        "recordings_title": "Aufzeichnungen der Kampagne",
        "refresh": "Neu einlesen",
        "no_rows": "Keine Einträge",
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
        "settings_hint": "Die Namen sind die der Variablen in Abschnitt 1 des Notebooks; die Hilfe erscheint beim "
                         "Zeigen auf ein Feld. Listen und Tabellen in Python-Schreibweise, z. B. (2.6, 4.4).",
        "more_settings": "Weitere Einstellungen",
        "demo_values": "Demo-Werte",
        "steps_title": "Schritte",
        "run": "Ausführen",
        "no_results": "Noch keine Ergebnisse – Schritte wählen und ausführen.",
        "no_steps": "Kein Schritt gewählt.",
        "form_invalid": "Einstellungen prüfen",
        "number_expected": "Zahl erwartet",
        "integer_expected": "Ganze Zahl erwartet",
        "literal_expected": "Python-Schreibweise erwartet, z. B. (2.6, 4.4)",
        "suggestion": "Vorschlag übernehmen: steady_state = {value}",
        "files_written": "Geschriebene Dateien",
        "step_failed": "Der Schritt ist abgebrochen",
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
        "browse": "Browse",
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
        "folder_up": "Parent folder",
        "folder_empty": "Empty folder",
        "cancel_dialog": "Cancel",
        "campaign": "Campaign",
        "no_campaigns": "The work folder holds no campaign yet.",
        "tab_recordings": "Recordings",
        "recordings_title": "Recordings of the campaign",
        "refresh": "Read again",
        "no_rows": "No entries",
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
        "settings_hint": "The names are those of the variables in section 1 of the notebook; point at a field for its "
                         "help. Lists and tables in Python notation, e.g. (2.6, 4.4).",
        "more_settings": "More settings",
        "demo_values": "Demo values",
        "steps_title": "Steps",
        "run": "Run",
        "no_results": "No results yet – choose steps and run them.",
        "no_steps": "No step chosen.",
        "form_invalid": "Check the settings",
        "number_expected": "A number is expected",
        "integer_expected": "A whole number is expected",
        "literal_expected": "Python notation expected, e.g. (2.6, 4.4)",
        "suggestion": "Take the proposal: steady_state = {value}",
        "files_written": "Files written",
        "step_failed": "The step broke off",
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
