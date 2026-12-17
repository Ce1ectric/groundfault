# -*- coding: utf-8 -*-
"""Notebook generator (tools/make_notebooks.py): section 1 of every notebook sets exactly the settings of its
workflow (those of the example notebooks are the demo of the GUI), limits and data of your network are not set, the
code cells run the steps of the service layer in order – the example notebooks on the demo, the templates without
data – and the committed notebooks are exactly what the generator writes."""
import ast
import contextlib
import dataclasses
import glob
import importlib.util
import os
import re
from pathlib import Path

import pytest

from groundfault import api

nbformat = pytest.importorskip("nbformat")
HERE = os.path.dirname(os.path.abspath(__file__))

#: per notebook: the function of the generator, the settings and the variable of its workflow, and its steps
NOTEBOOKS = {"measurement": ("measurement_notebook", api.MeasurementSettings, "M", api.MEASUREMENT_STEPS),
             "campaign": ("campaign_notebook", api.CampaignSettings, "C", api.CAMPAIGN_STEPS),
             "forecast": ("forecast_notebook", api.NetworkModelSettings, "N", api.NETWORK_MODEL_STEPS),
             "without_fault": ("without_fault_notebook", api.WithoutFaultSettings, "W", api.WITHOUT_FAULT_STEPS)}
#: variables of section 1 that are no settings of the workflow
NOTEBOOK_ONLY = {"SIGNAL_EXPLORER"}


@pytest.fixture(scope="module")
def generator():
    spec = importlib.util.spec_from_file_location("make_notebooks", os.path.join(os.path.dirname(HERE), "tools",
                                                                                 "make_notebooks.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _notebook(generator, key, lang, example):
    return getattr(generator, NOTEBOOKS[key][0])(lang, example)


def _code(nb):
    return [c.source for c in nb.cells if c.cell_type == "code"]


def _python(cell):
    """The code of a cell without the IPython magics."""
    return "\n".join(line for line in cell.splitlines() if not line.startswith("%"))


def _run_cells(cells, namespace=None):
    """Run code cells of a notebook in-process; returns their variables."""
    namespace = {"__name__": "notebook"} if namespace is None else namespace
    for cell in cells:
        exec(_python(cell), namespace)
    return namespace


@contextlib.contextmanager
def _work_folder(folder):
    """Run cells in ``folder`` (the work folder of the notebook) and restore what they change for the other tests:
    the current folder, the language, the style of matplotlib and the display options of pandas."""
    import matplotlib
    import matplotlib.pyplot as plt
    import pandas as pd
    from groundfault import i18n
    options = [x for o in ("display.max_columns", "display.width", "display.float_format") for x in
               (o, pd.get_option(o))]
    cwd = os.getcwd()
    os.chdir(folder)
    try:
        with matplotlib.rc_context(), pd.option_context(*options):
            yield
    finally:
        os.chdir(cwd)
        plt.close("all")
        i18n.set_language("de")                                                # the language of the test suite


@pytest.fixture(scope="module")
def configured(generator, tmp_path_factory):
    """``(notebook, variables of its first two cells)`` per notebook, language and kind (template, example)."""
    cache = {}

    def get(key, lang, example):
        if (key, lang, example) not in cache:
            nb = _notebook(generator, key, lang, example)
            with _work_folder(tmp_path_factory.mktemp("work")):
                cache[(key, lang, example)] = nb, _run_cells(_code(nb)[:2])
        return cache[(key, lang, example)]
    return get


@pytest.mark.parametrize("lang", ["en", "de"])
def test_demo_only_with_example(generator, lang):
    for key in NOTEBOOKS:
        for example in (False, True):
            demo = [re.match(r"DEMO\s*=\s*(\w+)", line).group(1) for cell in _code(_notebook(generator, key, lang,
                                                                                              example))
                    for line in cell.splitlines() if re.match(r"DEMO\s*=", line)]
            assert demo == [str(example)], (key, example)


def _assigned(cell):
    """The names a cell assigns at its top level."""
    return {t.id for node in ast.parse(_python(cell)).body if isinstance(node, ast.Assign) for t in node.targets
            if isinstance(t, ast.Name)}


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("key", list(NOTEBOOKS))
def test_section_1_sets_exactly_the_settings_of_the_workflow(configured, key, lang):
    """Section 1 names every setting of the workflow, in upper case, and nothing else – the notebook cannot miss a
    setting; the settings of the example notebook are the demo of the GUI."""
    cls = NOTEBOOKS[key][1]
    fields = {f.name.upper() for f in dataclasses.fields(cls)}
    for example in (False, True):
        nb, variables = configured(key, lang, example)
        assert _assigned(_code(nb)[1]) - NOTEBOOK_ONLY == fields, (example, sorted(
            _assigned(_code(nb)[1]) ^ fields))
        settings = cls.from_variables(variables)
        if example:                                  # a list or None in the notebook, a tuple in the settings
            settings = dataclasses.replace(settings, pq_files=tuple(settings.pq_files or ()))
            assert settings == cls.demo_values(lang)


@pytest.mark.parametrize("key, variables, message", [
    ("measurement", dict(GROUNDMEAS_EXPORT="ersetzen"), "('ersetzen' ist der frühere Name von 'replace')"),
    ("campaign", dict(GROUNDMEAS_EXPORT="ersetzen"), "('ersetzen' ist der frühere Name von 'replace')"),
    ("campaign", dict(SOURCE="gemessen"), "source='gemessen' ist nicht zulässig"),
    ("campaign", dict(IG_CHOICE="maximal"), "ig_choice='maximal' ist nicht zulässig"),
    ("campaign", dict(SOURCE_IMPEDANCE="null"), "source_impedance='null' ist nicht zulässig"),
    ("campaign", dict(MEASUREMENTS=[dict(name="M1", messung="SUB_0", Z=0.0)]),
     "('messung' ist der frühere Name von 'measurement')"),
    ("campaign", dict(RESISTIVE=dict(U_thd95_V=300.0, aus_ll=True)), "('aus_ll' ist der frühere Name von 'from_ll')"),
    ("forecast", dict(FAULTS=[dict(campaign="c", measurment="m")]), "faults: unbekannter Schlüssel 'measurment'"),
    ("forecast", dict(FACTOR="Toleranz"), "factor='Toleranz' ist nicht zulässig"),
])
def test_a_wrong_or_former_value_stops_the_first_cell_of_the_workflow(configured, key, variables, message, tmp_path):
    """A misspelt value or key, or one of an earlier version, is not ignored: the cell that makes the workflow
    stops and names the values allowed (and the name to use now)."""
    nb, configuration = configured(key, "de", False)
    namespace = dict(configuration, **variables)
    with _work_folder(tmp_path), pytest.raises(ValueError, match=re.escape(message)):
        _run_cells(_code(nb)[2:3], namespace)


#: limits, margins and factors each user defines, and their values in the published notebooks: not set
USER_PARAMETERS = {"LIMITS": (), "U_TP": None, "F_FACTOR": None, "REFERENCE_CURRENT": None, "R_TYPICAL": None,
                   "UNCERTAINTY_I": 0.0, "UNCERTAINTY_U": 0.0, "PQ_SAFETY_FACTOR": 1.0, "PQ_FACTORS": None}
NOT_SET = {"measurement": USER_PARAMETERS,
           "campaign": dict(USER_PARAMETERS, LOO_LIMIT_PCT=None, LOO_LIMIT_A=None),
           "forecast": {"MARGIN_A": 0.0, "FUNDAMENTAL_A": None, "LIMITS": (), "PQ_SAFETY_FACTOR": 1.0,
                        "PQ_FACTORS": None, "FACTOR": 1.0, "TOLERANCE_COVERAGE": None, "TOLERANCE_CONFIDENCE": None},
           "without_fault": {"MIN_HV_SHARE": None, "FUNDAMENTAL_A": None, "LIMITS": (), "PQ_SAFETY_FACTOR": 1.0,
                             "PQ_FACTORS": None}}


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("key", list(NOTEBOOKS))
def test_no_limits_or_safety_factors_in_the_notebooks(configured, key, lang):
    """The notebooks contain no limits, U_Tp, F, reference current, uncertainty margins, safety factors, tolerance
    limit or typical range of r – section 1 names them, not set, and the workflow takes them from there."""
    for example in (False, True):
        nb, variables = configured(key, lang, example)
        assert {k: variables[k] for k in NOT_SET[key]} == NOT_SET[key], example
        text = "\n".join(c.source for c in nb.cells)
        for preset in ("60.0, 90.0, 120.0", "(60, 90, 120)", "75.0", "1,3 bei", "1.3 for", "0.2–0.7", "0,2–0,7",
                       "0.2, 0.7", "uncertainty_I=0.05", "R1_km=0.31", "rho_E=100"):
            assert preset not in text, (example, preset)


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("example", [False, True])
def test_earthing_impedance_is_site_data(generator, lang, example):
    """Z_E of the campaign notebook is the earthing impedance of your network: not set in the templates (the parts
    that need it are skipped with a hint), a marked demo value in the example notebooks."""
    campaign = "\n".join(_code(generator.campaign_notebook(lang, example)))
    m = re.search(r"^Z_E\s*=\s*(\S+)\s*#\s*(.*)$", campaign, re.M)
    assert m, "Z_E"
    if example:
        assert float(m.group(1)) == 2.5 and re.match(r"demo value|Demo-Wert", m.group(2)), m.group(0)
    else:
        assert m.group(1) == "None", m.group(0)


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("example", [False, True])
def test_the_forecast_notebook_contains_no_network_data(generator, lang, example):
    """The harmonic voltages and the line of the forecast notebook are not set in the templates and marked demo
    values in the example notebooks."""
    config = _code(generator.forecast_notebook(lang, example))[1]
    for name, mark in (("VOLTAGES", r"demo values|Demo-Werte"), ("LINE", r"demo|Demo")):
        m = re.search(r"^%s\s*=\s*(.+?)\s*#\s*(.*)$" % name, config, re.M)
        if example:
            assert re.match(mark, m.group(2)), m.group(0)
        else:
            assert m.group(1) == "None", m.group(0)


#: network data of the notebook without an earth fault: not set in the templates, demo values in the examples
WITHOUT_FAULT_DATA = ("U_N", "U_LE", "I_C", "I_L", "D", "R_HV", "X_HV", "RESISTANCE", "U_K", "S_RT", "VOLTAGES",
                      "REFERENCE")


@pytest.mark.parametrize("lang", ["en", "de"])
def test_the_notebook_without_an_earth_fault_contains_no_network_data(configured, lang):
    nb, variables = configured("without_fault", lang, False)
    assert {k: variables[k] for k in WITHOUT_FAULT_DATA} == dict.fromkeys(WITHOUT_FAULT_DATA)
    assert variables["RECORDINGS"] == []
    nb, variables = configured("without_fault", lang, True)
    config = _code(nb)[1]
    assert re.search(r"network data \(demo values\)|Netzdaten \(Demo-Werte\)", config)
    assert re.search(r"^VOLTAGES\s*=.*#\s*(demo values|Demo-Werte)", config, re.M)
    assert re.search(r"^RECORDINGS\s*=.*#\s*(demo|Demo)", config, re.M)


def test_committed_notebooks_are_regenerated_identically(generator, tmp_path):
    """Regenerating the notebooks as in the repository (both languages, ``--example --overwrite``) into a new folder
    gives files byte-identical to the committed ones: deterministic cell ids, the same bytes on every platform."""
    root = os.path.dirname(HERE)
    for lang in ("en", "de"):
        generator.main(["--lang", lang, "--out", str(tmp_path / lang), "--example", "--overwrite", "--forecast"])
    generated = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.ipynb"))
    committed = sorted(os.path.relpath(p, os.path.join(root, "notebooks")).replace(os.sep, "/")
                       for p in glob.glob(os.path.join(root, "notebooks", "**", "*.ipynb"), recursive=True))
    assert generated == committed and len(generated) == 16
    for rel in generated:
        new = (tmp_path / rel).read_bytes()
        with open(os.path.join(root, "notebooks", rel), "rb") as f:
            assert new == f.read(), "%s differs from the generator – regenerate the notebooks" % rel
    ids = [c["id"] for c in nbformat.read(str(tmp_path / generated[0]), as_version=4).cells]
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)


@pytest.mark.parametrize("lang", ["en", "de"])
def test_numbered_cell_ids_keep_their_cells(generator, lang):
    """Cells added after a release have a key instead of a number, so the numbered ids still denote the same cells
    and a working copy updated from an earlier version maps every cell to its counterpart: the section headings stay
    at the ids they had in 2.x, the numbers have no gaps, the later cells have keys."""
    sections = (("measurement", generator.NAMES[lang][0], (2, 4, 6, 8, 20, 22, 24)),
                ("campaign", generator.NAMES[lang][1], (2, 4, 6, 10, 12, 14, 16)),
                ("forecast", generator.FORECAST_NAMES[lang][0], (2, 4, 6, 8, 10, 12, 14)),
                ("without_fault", generator.WITHOUT_FAULT_NAMES[lang], (2, 4, 6, 8, 10)))
    keyed = {"measurement": {"pq-scaling": "api.show(M.step(\"pq\"))", "transformer-node-text": "### ",
                             "transformer-node": "api.show(M.step(\"transformer_node\"))"},
             "campaign": {"pq-text": "### ", "pq": "api.show(C.step(\"pq\"))", "pq-comparison-text": "### ",
                          "pq-comparison": "api.show(C.step(\"pq_scaling\"))", "report-text": "## ",
                          "report": "api.show(C.step(\"report\"))"},
             "forecast": {"tolerance-text": "### ", "tolerance": "api.show(N.step(\"tolerance\"))"},
             "without_fault": {"upstream-text": "### ", "upstream": "api.show(W.step(\"upstream\"))"}}
    for key, name, numbers in sections:
        cells = {c["id"]: c["source"] for c in _notebook(generator, key, lang, False).cells}
        for section, number in enumerate(numbers, start=1):
            assert cells["%s-%02d" % (name, number)].startswith("## %d · " % section)
        numbered = sorted(int(i[len(name) + 1:]) for i in cells if i[len(name) + 1:].isdigit())
        assert numbered == list(range(len(numbered)))
        for suffix, start in keyed[key].items():
            assert cells["%s-%s" % (name, suffix)].startswith(start), (key, suffix)


def _exposed(cells, variable):
    """``(name, attribute)`` of the assignments ``NAME = <variable>.attribute`` of the code cells (also in tuples)."""
    for cell in cells:
        for node in ast.parse(_python(cell)).body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
                pairs = zip(target.elts, value.elts) if isinstance(target, ast.Tuple) and isinstance(
                    value, ast.Tuple) else [(target, value)]
                for t, v in pairs:
                    if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == variable:
                        yield t.id, v.attr


#: the steps each example notebook skips on the demo (with a hint)
SKIPPED_IN_THE_DEMO = {"measurement": {"station", "station_frequency", "earthing", "transformer_node"},
                       "campaign": set(), "forecast": {"checks", "tolerance"}, "without_fault": {"upstream"}}
#: variables of each example notebook that the demo fills
FILLED_IN_THE_DEMO = {"measurement": ("rec", "roles", "SCAN", "PQ", "res", "PLAN"),
                      "campaign": ("RESULTS", "SERIES", "MEASURED", "MAIN", "LOO", "MC", "PQ", "PQ_COMPARISON",
                                   "SCALING", "PQ_SCALING", "STATIONS", "PLANS"),
                      "forecast": ("MODEL", "CROSS_CHECKS", "FAULT_CHECKS", "FORECASTS", "FORECAST_TABLE"),
                      "without_fault": ("Z_HV", "Z_T", "Z_UP", "V3_TABLE", "V3_POOLED", "Z_MV", "FORECAST")}


@pytest.mark.parametrize("key, lang", [("measurement", "de"), ("campaign", "en"), ("forecast", "de"),
                                       ("without_fault", "en")])
def test_the_example_notebook_runs_the_steps_of_its_workflow_on_the_demo(generator, key, lang, tmp_path,
                                                                         monkeypatch):
    """The code cells of the example notebook run every step of its workflow in order on the demo – none with an
    error, the expected ones skipped with a hint – and the variables for your own analyses are those of the
    workflow."""
    pytest.importorskip("IPython")
    shown = []
    monkeypatch.setattr(api, "show", lambda step, display=None: shown.append(step))
    cells = _code(_notebook(generator, key, lang, True))
    with _work_folder(tmp_path):
        variables = _run_cells(cells)
    steps = NOTEBOOKS[key][3]
    assert [s.key for s in shown] == [k for k in steps if k != "explorer"]       # the explorer: its own widget
    errors = {s.key: [m.text for m in s.messages if m.level == "error"] for s in shown}
    assert not any(errors.values()), errors
    assert {s.key for s in shown if s.skipped} == SKIPPED_IN_THE_DEMO[key], {s.key: s.skipped for s in shown}
    workflow = variables[NOTEBOOKS[key][2]]
    exposed = dict(_exposed(cells, NOTEBOOKS[key][2]))
    assert len(exposed) >= 3
    for name, attribute in exposed.items():
        value = getattr(workflow, attribute)
        assert variables[name] is value or (isinstance(value, Path) and variables[name] == value), name
    for name in FILLED_IN_THE_DEMO[key]:
        value = variables[name]
        assert name in exposed and value is not None and (not hasattr(value, "__len__") or len(value)), name
    if key == "measurement":
        assert variables["EX"] is not None and variables["res"].tables
    if key == "forecast":
        assert len(variables["MODEL"].tests) == 3 and len(variables["FORECASTS"]) == 2


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("key", list(NOTEBOOKS))
def test_the_template_runs_through_without_data(generator, key, lang, tmp_path, monkeypatch):
    """The template without data runs through and writes nothing: the first step says what is missing, the others
    are skipped with a hint."""
    pytest.importorskip("IPython")
    shown = []
    monkeypatch.setattr(api, "show", lambda step, display=None: shown.append(step))
    with _work_folder(tmp_path):
        _run_cells(_code(_notebook(generator, key, lang, False)))
    assert [s.key for s in shown] == [k for k in NOTEBOOKS[key][3] if k != "explorer"]
    assert not shown[0].skipped and shown[0].messages and all(s.skipped for s in shown[1:]), [
        (s.key, s.skipped, [m.text for m in s.messages]) for s in shown]
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
