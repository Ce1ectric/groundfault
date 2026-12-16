# -*- coding: utf-8 -*-
"""The work folder of the service layer: its layout, its campaigns, the recordings and result files of a campaign,
and the demo campaign that changes nothing outside its own folder."""
import os

import pytest

from groundfault import layout
from groundfault.api import Workspace


@pytest.fixture(scope="module")
def demo_work_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("work")
    return Workspace.demo(folder, layout="en")


def test_the_demo_creates_a_work_folder_with_one_campaign(demo_work_folder):
    ws = demo_work_folder
    assert ws.layout is layout.ENGLISH
    assert ws.campaigns() == ["2026-01-15_Demo"]
    assert ws.campaign_folder("2026-01-15_Demo").is_dir()
    assert (ws.folder / "demo_groundmeas.db").is_file()
    assert ws.groundmeas_database() == ws.folder / "demo_groundmeas.db"


def test_the_recordings_of_a_campaign(demo_work_folder):
    ws = demo_work_folder
    rec = ws.recordings("2026-01-15_Demo")
    assert set(rec["campaign"]) == {"2026-01-15_Demo"}
    kinds = dict(zip(rec["file"], rec["measurement_kind"]))
    assert kinds["SUB_0_10_000kHz.cfg"] == "substation" and kinds["Station_Elm_Road_10_000kHz.cfg"] == "station"
    path = rec.loc[rec["file"] == "SUB_0_10_000kHz.cfg", "path"].iloc[0]
    assert ws.split_path(path) == ("2026-01-15_Demo", "raw/SUB/SUB_0_10_000kHz.cfg")
    assert (ws.folder / path).is_file()
    assert len(ws.recordings()) == len(rec)


def test_a_second_demo_call_keeps_the_campaign(demo_work_folder):
    again = Workspace.demo(demo_work_folder.folder, layout="en")
    assert again.campaigns() == ["2026-01-15_Demo"]


def test_a_folder_below_the_work_folder_finds_it(demo_work_folder):
    inner = demo_work_folder.campaign_folder("2026-01-15_Demo")
    ws = Workspace(inner)
    assert ws.folder == demo_work_folder.folder


def test_an_empty_folder_is_a_work_folder_without_campaigns(tmp_path):
    ws = Workspace(tmp_path, layout="de")
    assert ws.layout is layout.GERMAN
    assert ws.campaigns() == []
    assert ws.recordings().empty
    assert ws.groundmeas_database() is None


def test_a_missing_folder_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        Workspace(tmp_path / "missing")


def test_the_demo_creates_a_missing_work_folder(tmp_path):
    ws = Workspace.demo(tmp_path / "new" / "demo", layout="en")
    assert ws.folder == (tmp_path / "new" / "demo").resolve() and ws.campaigns() == ["2026-01-15_Demo"]


def test_the_german_demo_uses_the_german_layout(tmp_path):
    ws = Workspace.demo(tmp_path, layout="de")
    assert ws.layout is layout.GERMAN
    assert (ws.folder / "01_Messkampagnen" / "2026-01-15_Demo").is_dir()
    assert os.path.isdir(ws.campaign_folder("2026-01-15_Demo") / "1_Rohdaten" / "UW")


def test_result_files_of_a_campaign(demo_work_folder, tmp_path):
    ws = demo_work_folder
    assert ws.result_files("2026-01-15_Demo") == []
