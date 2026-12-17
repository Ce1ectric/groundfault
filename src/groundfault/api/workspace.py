# -*- coding: utf-8 -*-
"""The work folder: its layout, its campaigns, their recordings and result files – where every workflow starts.

A work folder holds the campaigns folder (``campaigns`` or ``01_Messkampagnen``, see [`groundfault.layout`]); the
notebooks find it from their own folder upwards, the GUI from the folder the user chooses. The recordings are read
from the folders of a campaign where they are: nothing is copied or uploaded.

Examples
--------
>>> import tempfile
>>> from groundfault.api import Workspace
>>> ws = Workspace.demo(tempfile.mkdtemp(), layout="en")          # the demo campaign with its recordings
>>> ws.campaigns()
['2026-01-15_Demo']
"""
from __future__ import annotations

import glob
import os
from pathlib import Path
from typing import List, Optional, Tuple, Union

import pandas as pd

from .. import layout as layout_
from ..layout import CampaignLayout

__all__ = ["Workspace", "DEMO_CAMPAIGN", "DEMO_DATABASE"]

DEMO_CAMPAIGN = "2026-01-15_Demo"
"""Name of the demo campaign ([`groundfault.demo.make_campaign`])."""
DEMO_DATABASE = "demo_groundmeas.db"
"""File name of the groundmeas database of the demo in the work folder, written with the demo campaign."""


class Workspace:
    """A work folder and its layout.

    Parameters
    ----------
    folder : str or path-like
        The work folder or a folder inside it: the first folder from there upwards that holds a campaigns folder is
        the work folder (as in the notebooks); without one, ``folder`` itself.
    layout : {"en", "de"} or CampaignLayout, optional
        Layout of a work folder without campaigns, and the preferred one if it holds both campaigns folders.

    Raises
    ------
    FileNotFoundError
        If ``folder`` does not exist.
    """

    def __init__(self, folder: Union[str, os.PathLike], layout: Union[str, CampaignLayout, None] = None) -> None:
        start = Path(folder).expanduser()
        if not start.is_dir():
            raise FileNotFoundError(str(start))
        found, lay = layout_.find_work_folder(start, default=layout)
        self.folder = Path(found)
        self.layout: CampaignLayout = lay

    def __repr__(self) -> str:
        return "Workspace(%r, layout=%r)" % (str(self.folder), self.layout.language)

    @classmethod
    def demo(cls, folder: Union[str, os.PathLike], layout: Union[str, CampaignLayout, None] = "en",
             campaign: str = DEMO_CAMPAIGN) -> "Workspace":
        """The work folder ``folder`` with the demo campaign; the folder and the campaign are created if they are
        missing.

        The demo changes nothing outside its own campaign folder (see [`groundfault.demo.make_campaign`]).
        """
        from .. import demo as demo_
        Path(folder).expanduser().mkdir(parents=True, exist_ok=True)
        ws = cls(folder, layout)
        if not ws.campaign_folder(campaign).is_dir():
            demo_.make_campaign(str(ws.folder), campaign, layout=ws.layout.language)
        return cls(ws.folder, ws.layout)

    # ------------------------------------------------------------------ campaigns
    @property
    def campaigns_folder(self) -> Path:
        """The campaigns folder of the work folder."""
        return self.folder / self.layout.campaigns

    def campaigns(self) -> List[str]:
        """Names of the campaign folders, sorted."""
        return sorted(os.path.basename(p) for p in glob.glob(str(self.campaigns_folder / "*")) if os.path.isdir(p))

    def campaign_folder(self, campaign: str) -> Path:
        """Folder of the campaign ``campaign``."""
        return self.campaigns_folder / campaign

    def recordings(self, campaign: Optional[str] = None, with_roles: bool = True) -> pd.DataFrame:
        """The recordings of one campaign (or of all) as rows of the register.

        Parameters
        ----------
        campaign : str, optional
            Name of the campaign folder; default: all campaigns.
        with_roles : bool, optional
            Detect the channel roles for the column ``measurement_kind``.

        Returns
        -------
        pandas.DataFrame
            Columns of [`groundfault.register.REGISTER_COLUMNS`]; ``path`` is relative to the work folder (see
            [`split_path`]).
        """
        from .. import register
        names = [campaign] if campaign else self.campaigns()
        if not names:
            return pd.DataFrame(columns=list(register.REGISTER_COLUMNS))
        return register.scan(str(self.folder), with_roles=with_roles, layout=self.layout, campaigns=names)

    def split_path(self, path: Union[str, os.PathLike]) -> Tuple[str, str]:
        """``(campaign, file)`` of a recording: the campaign folder and the path in it (with ``/``), as the
        workflows take them.

        Parameters
        ----------
        path : str or path-like
            Path relative to the work folder (column ``path`` of [`recordings`]) or absolute.

        Raises
        ------
        ValueError
            If the path is not inside the campaigns folder.
        """
        p = Path(path)
        p = p if p.is_absolute() else self.folder / p
        try:
            rel = p.resolve().relative_to(self.campaigns_folder.resolve())
        except ValueError:
            raise ValueError("%s is not inside %s" % (p, self.campaigns_folder)) from None
        if len(rel.parts) < 2:
            raise ValueError("%s is not a file of a campaign" % p)
        return rel.parts[0], "/".join(rel.parts[1:])

    def result_files(self, campaign: str) -> List[Path]:
        """Result files of the evaluated measurements of a campaign, sorted."""
        folder = self.campaign_folder(campaign) / self.layout.results
        return sorted(Path(p) for p in glob.glob(str(folder / "*" / ("*" + self.layout.result_suffix))))

    def groundmeas_database(self, path: Union[str, os.PathLike, None] = None) -> Optional[Path]:
        """The groundmeas database: ``path`` (relative to the work folder or absolute), else the one of the work
        folder (``*.db`` in it, the demo database last), else None – the one configured for groundmeas
        (``GROUNDMEAS_DB`` or ``~/.config/groundmeas/config.json``)."""
        if path:
            p = Path(path)
            return p if p.is_absolute() else self.folder / p
        found = sorted(Path(p) for p in glob.glob(str(self.folder / "*.db")))
        found.sort(key=lambda p: p.name == DEMO_DATABASE)
        return found[0] if found else None
