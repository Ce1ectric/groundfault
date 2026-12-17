# -*- coding: utf-8 -*-
"""Service layer: the workflows of the notebooks as steps that a notebook and the GUI call alike.

The notebooks combine the functions of the library in their cells: the order of the steps, the choices between them
and the texts around the tables. This package holds that orchestration once, free of any user interface:

* a [`Workspace`][groundfault.api.Workspace] is the work folder with its campaigns,
* every step of a workflow returns a [`Step`][groundfault.api.Step] – texts, hints, tables, figures and the files it
  wrote, in the order of the notebook –, which the notebook shows with [`show`][groundfault.api.show] and the GUI
  with its widgets,
* long steps run as jobs ([`JobRunner`][groundfault.api.JobRunner]) with progress, cancel and the output language of
  the caller.

The package is optional and not loaded by ``import groundfault`` (``from groundfault import api``).
"""
from .core import (INTERVAL_FIELDS, LEVELS, Figure, Message, Range, Step, Table, Text, WorkflowSettings, capture,
                   options, ranges, show, svg)
from .campaign import CAMPAIGN_STEPS, Campaign, CampaignSettings, demo_measurements, measurements_from_results
from .evolving import EVOLVING_FAULT_STEPS, EvolvingFault, EvolvingFaultSettings
from .measurement import MEASUREMENT_STEPS, Measurement, MeasurementSettings
from .jobs import JobCancelled, JobContext, JobFailed, JobHandle, JobRunner, JobStatus, Progress
from .network_model import NETWORK_MODEL_STEPS, NetworkModelSettings, NetworkModelWorkflow
from .without_fault import WITHOUT_FAULT_STEPS, WithoutFault, WithoutFaultSettings
from .workspace import DEMO_CAMPAIGN, DEMO_DATABASE, Workspace

__all__ = ["LEVELS", "Text", "Message", "Table", "Figure", "Step", "WorkflowSettings", "options", "Range", "ranges",
           "INTERVAL_FIELDS", "capture", "show",
           "svg",
           "JobCancelled", "JobFailed", "Progress", "JobStatus", "JobContext", "JobHandle", "JobRunner",
           "Workspace", "DEMO_CAMPAIGN", "DEMO_DATABASE", "MeasurementSettings", "Measurement", "MEASUREMENT_STEPS",
           "CampaignSettings", "Campaign", "CAMPAIGN_STEPS", "demo_measurements", "measurements_from_results",
           "WithoutFaultSettings", "WithoutFault", "WITHOUT_FAULT_STEPS",
           "NetworkModelSettings", "NetworkModelWorkflow", "NETWORK_MODEL_STEPS",
           "EvolvingFaultSettings", "EvolvingFault", "EVOLVING_FAULT_STEPS"]
