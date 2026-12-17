# -*- coding: utf-8 -*-
"""Jobs: library work off the caller's thread, with progress, cancel and the language of the caller.

A user interface has one rule for long work: the event loop that draws the window never waits for an evaluation.
[`JobRunner`][groundfault.api.JobRunner] runs a function in a worker thread and hands back a
[`JobHandle`][groundfault.api.JobHandle] that a timer of the interface polls ([`JobHandle.status`] is plain data).
The runner works through its jobs one after another: the library keeps state per process (the figures of the report
draw with ``matplotlib.pyplot``), so two evaluations never run at the same time – a second job waits as ``"queued"``.
For the same reason the runner switches Matplotlib to the backend without a window (``agg``) when its first job
starts: a window backend (macOS, Tk, Qt) makes its figures in the main thread only.

Language
--------
A job runs in the output language of the code that submitted it (or the one given): a tab of the GUI in German and
another in English get their tables, hints and files in their own language ([`groundfault.i18n.language`]).

Progress and cancel
-------------------
A function with a parameter ``job`` receives a [`JobContext`][groundfault.api.JobContext]: ``job.progress(done,
total, label)`` reports how far it is, ``job.check_cancelled()`` raises [`JobCancelled`][groundfault.api.JobCancelled]
once the job was cancelled. Cancelling is cooperative, because Python cannot stop a thread from outside: a step
without such a check runs to its end, and its result is then discarded. A queued job that is cancelled never starts.

A job either completes (``"done"``, with its result) or it does not (``"cancelled"``, ``"failed"``). A failure is
data (the type and the message of the exception), never an exception in the polling thread;
[`JobHandle.result`] raises it again as [`JobFailed`][groundfault.api.JobFailed] for code that waits.

Examples
--------
>>> from groundfault.api import JobRunner
>>> runner = JobRunner()
>>> handle = runner.submit(lambda job: (job.progress(1, 1, "done"), 42)[1], label="answer")
>>> handle.result(timeout=10), handle.status().state
(42, 'done')
>>> runner.shutdown()
"""
from __future__ import annotations

import inspect
import itertools
import logging
import threading
import time
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from .. import i18n

__all__ = ["JobCancelled", "JobFailed", "Progress", "JobStatus", "JobContext", "JobHandle", "JobRunner"]

logger = logging.getLogger(__name__)


class JobCancelled(Exception):
    """The job was cancelled (raised inside the job by [`JobContext.check_cancelled`] and by
    [`JobHandle.result`] of a cancelled job)."""


class JobFailed(RuntimeError):
    """The job raised an exception; ``error_type`` and ``error_message`` name it."""

    def __init__(self, message: str, error_type: str = "", error_message: str = "") -> None:
        super().__init__(message)
        self.error_type = error_type
        self.error_message = error_message


@dataclass(frozen=True)
class Progress:
    """How far a job is: ``done`` of ``total`` units and what it does now (``label``)."""

    done: int = 0
    total: int = 0
    label: str = ""

    @property
    def fraction(self) -> Optional[float]:
        """``done/total`` between 0 and 1, or None without a total."""
        if self.total <= 0:
            return None
        return min(1.0, max(0.0, self.done / self.total))


@dataclass(frozen=True)
class JobStatus:
    """State of a job as plain data.

    Attributes
    ----------
    id : str
        Number of the job in its runner.
    label : str
        What the job does (given to [`JobRunner.submit`]).
    state : {"queued", "running", "done", "failed", "cancelled"}
        Where the job is.
    progress : Progress
        The last progress it reported.
    error : str or None
        ``"<type>: <message>"`` of a failed job.
    duration_s : float or None
        Running time in s so far (or in all, once it ended); None before it started.
    """

    id: str
    label: str
    state: str
    progress: Progress
    error: Optional[str] = None
    duration_s: Optional[float] = None


class JobContext:
    """What a running job sees of its handle: progress and the cancel request."""

    def __init__(self, handle: "JobHandle") -> None:
        self._handle = handle

    def progress(self, done: int, total: int = 0, label: str = "") -> None:
        """Report that ``done`` of ``total`` units are finished; ``label`` says what runs now."""
        self._handle._progress = Progress(int(done), int(total), str(label))

    @property
    def cancelled(self) -> bool:
        """True once the job was cancelled."""
        return self._handle._cancel.is_set()

    def check_cancelled(self) -> None:
        """Raise [`JobCancelled`][groundfault.api.JobCancelled] once the job was cancelled."""
        if self.cancelled:
            raise JobCancelled(self._handle.label or self._handle.id)


class JobHandle:
    """A submitted job: its status, its result and the way to cancel it (made by [`JobRunner.submit`])."""

    def __init__(self, job_id: str, label: str) -> None:
        self.id = job_id
        self.label = label
        self._future: Optional[Future] = None
        self._cancel = threading.Event()
        self._progress = Progress()
        self._state = "queued"
        self._error: Optional[str] = None
        self._error_type = self._error_message = ""
        self._result: Any = None
        self._started: Optional[float] = None
        self._ended: Optional[float] = None
        self._finished = threading.Event()

    @property
    def done(self) -> bool:
        """True once the job has ended (done, failed or cancelled)."""
        return self._finished.is_set()

    def status(self) -> JobStatus:
        """The state as plain data (for a timer of the interface)."""
        duration = None
        if self._started is not None:
            duration = (self._ended or time.monotonic()) - self._started
        return JobStatus(self.id, self.label, self._state, self._progress, self._error, duration)

    def cancel(self) -> bool:
        """Ask the job to stop; False if it has already ended. A queued job never starts."""
        if self.done:
            return False
        self._cancel.set()
        if self._future is not None and self._future.cancel():         # still queued
            self._end("cancelled")
        return True

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Wait until the job has ended; False if ``timeout`` (s) passed before."""
        return self._finished.wait(timeout)

    def result(self, timeout: Optional[float] = None) -> Any:
        """The result of the job, waiting up to ``timeout`` s.

        Raises
        ------
        TimeoutError
            The job has not ended within ``timeout``.
        JobCancelled
            The job was cancelled.
        JobFailed
            The job raised an exception.
        """
        if not self.wait(timeout):
            raise TimeoutError(self.label or self.id)
        if self._state == "cancelled":
            raise JobCancelled(self.label or self.id)
        if self._state == "failed":
            raise JobFailed(self._error or "", self._error_type, self._error_message)
        return self._result

    def _end(self, state: str) -> None:
        if self._finished.is_set():
            return
        self._state = state
        self._ended = time.monotonic()
        self._finished.set()


def _draw_without_a_window() -> None:
    """Switch Matplotlib to the backend without a window (``agg``) – called once in the worker thread.

    A window backend (``macosx``, Tk, Qt) creates its figure managers in the main thread only; the first figure of a
    job would raise there. The figures of a step are kept as SVG text or written to files, never shown in a window.

    ``matplotlib.use`` switches ``pyplot`` if it is loaded and otherwise only notes the backend for its import: the
    first job does not wait for ``pyplot`` and the font cache it builds on a computer that has none yet (up to a
    minute on macOS) – that work is left to the first step that draws.
    """
    import matplotlib
    matplotlib.use("agg")


class JobRunner:
    """Runs jobs one after another in a worker thread.

    Parameters
    ----------
    keep : int, optional
        Ended jobs kept in [`jobs`] (the oldest are forgotten).
    """

    def __init__(self, keep: int = 100) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="groundfault-job",
                                            initializer=_draw_without_a_window)
        self._ids = itertools.count(1)
        self._jobs: List[JobHandle] = []
        self._keep = keep
        self._lock = threading.Lock()
        self._closed = False

    def submit(self, fn: Callable[..., Any], *args: Any, label: str = "", language: Optional[str] = None,
               **kwargs: Any) -> JobHandle:
        """Run ``fn(*args, **kwargs)`` as a job.

        Parameters
        ----------
        fn : callable
            The work; if it has a parameter ``job``, it receives a [`JobContext`][groundfault.api.JobContext].
        label : str, optional
            What the job does (shown with its progress).
        language : {"en", "de"}, optional
            Output language of the job; default: the language of the caller
            ([`groundfault.i18n.get_language`]).

        Returns
        -------
        JobHandle
            The handle to poll, wait for or cancel.
        """
        if self._closed:
            raise RuntimeError("the job runner has been shut down")
        lang = i18n.normalize_language(language) if language else i18n.get_language()
        handle = JobHandle(str(next(self._ids)), label)
        if _takes_job(fn):
            kwargs = dict(kwargs, job=JobContext(handle))
        with self._lock:
            self._jobs.append(handle)
            ended = [h for h in self._jobs if h.done]
            for h in ended[:max(0, len(self._jobs) - self._keep)]:
                self._jobs.remove(h)
            handle._future = self._executor.submit(self._run, handle, fn, args, kwargs, lang)
        return handle

    def jobs(self) -> List[JobHandle]:
        """The jobs, oldest first (ended ones up to ``keep``)."""
        with self._lock:
            return list(self._jobs)

    def shutdown(self, wait: bool = True) -> None:
        """Accept no more jobs; cancel the queued ones and, with ``wait``, wait for the running one."""
        self._closed = True
        for handle in self.jobs():
            if handle.status().state == "queued":
                handle.cancel()
        self._executor.shutdown(wait=wait, cancel_futures=True)

    @staticmethod
    def _run(handle: JobHandle, fn: Callable[..., Any], args: tuple, kwargs: dict, lang: str) -> None:
        if handle._cancel.is_set():
            handle._end("cancelled")
            return
        handle._state = "running"
        handle._started = time.monotonic()
        try:
            with i18n.language(lang):
                result = fn(*args, **kwargs)
        except (JobCancelled, CancelledError):
            handle._end("cancelled")
        except BaseException as exc:  # noqa: BLE001 – a failure is data, also of a job that exits
            logger.exception("job %s (%s) failed", handle.id, handle.label)
            handle._error_type, handle._error_message = type(exc).__name__, str(exc)
            handle._error = "%s: %s" % (handle._error_type, handle._error_message)
            handle._end("failed")
        else:
            if handle._cancel.is_set():                               # finished after the cancel request
                handle._end("cancelled")
            else:
                handle._result = result
                handle._end("done")


def _takes_job(fn: Callable[..., Any]) -> bool:
    """True if ``fn`` has a parameter named ``job``."""
    try:
        return "job" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
