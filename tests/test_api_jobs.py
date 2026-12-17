# -*- coding: utf-8 -*-
"""Jobs of the service layer (``groundfault.api.jobs``): library work off the caller's thread with progress, cancel
and the language of the caller – the event loop of the GUI never waits for an evaluation."""
import threading
import time

import pytest

from groundfault import i18n
from groundfault.api import JobCancelled, JobFailed, JobRunner


@pytest.fixture
def runner():
    r = JobRunner()
    yield r
    r.shutdown(wait=True)


def test_a_job_returns_its_result(runner):
    handle = runner.submit(lambda a, b: a + b, 2, 3, label="sum")
    assert handle.result(timeout=10) == 5
    status = handle.status()
    assert status.state == "done" and status.label == "sum" and status.error is None
    assert status.duration_s is not None and status.duration_s >= 0
    assert handle.done


def test_progress_is_reported_while_the_job_runs(runner):
    reached, release = threading.Event(), threading.Event()

    def work(job):
        job.progress(1, 4, "first")
        reached.set()
        release.wait(10)
        job.progress(4, 4, "last")
        return "ok"

    handle = runner.submit(work)
    assert reached.wait(10)
    status = handle.status()
    assert status.state == "running"
    assert (status.progress.done, status.progress.total, status.progress.label) == (1, 4, "first")
    assert status.progress.fraction == pytest.approx(0.25)
    release.set()
    assert handle.result(timeout=10) == "ok"
    assert handle.status().progress.fraction == pytest.approx(1.0)


def test_a_job_runs_in_the_language_of_the_caller(runner):
    with i18n.language("en"):
        english = runner.submit(lambda: (i18n.get_language(), i18n.format_number(0.5)))
    with i18n.language("de"):
        german = runner.submit(lambda: (i18n.get_language(), i18n.format_number(0.5)))
    explicit = runner.submit(lambda: i18n.get_language(), language="en")
    assert english.result(timeout=10) == ("en", "0.5")
    assert german.result(timeout=10) == ("de", "0,5")
    assert explicit.result(timeout=10) == "en"


def test_a_failure_is_data_and_raises_on_result(runner):
    def broken():
        raise ValueError("no fault current")

    handle = runner.submit(broken)
    assert handle.wait(timeout=10)
    status = handle.status()
    assert status.state == "failed"
    assert status.error == "ValueError: no fault current"
    with pytest.raises(JobFailed, match="no fault current"):
        handle.result(timeout=0)


def test_cancel_is_cooperative(runner):
    started = threading.Event()

    def work(job):
        started.set()
        for _ in range(1000):
            job.check_cancelled()
            time.sleep(0.01)
        return "finished"

    handle = runner.submit(work)
    assert started.wait(10)
    assert handle.cancel()
    assert handle.wait(timeout=10)
    assert handle.status().state == "cancelled"
    with pytest.raises(JobCancelled):
        handle.result(timeout=0)


def test_a_result_after_the_cancel_request_is_discarded(runner):
    started, release = threading.Event(), threading.Event()

    def work():
        started.set()
        release.wait(10)
        return "late"

    handle = runner.submit(work)
    assert started.wait(10)
    handle.cancel()
    release.set()
    assert handle.wait(timeout=10)
    assert handle.status().state == "cancelled"


def test_jobs_run_one_after_another_and_a_queued_job_can_be_cancelled(runner):
    started, release = threading.Event(), threading.Event()
    order = []

    def first():
        started.set()
        release.wait(10)
        order.append("first")

    a = runner.submit(first)
    b = runner.submit(lambda: order.append("second"))
    assert started.wait(10)
    assert b.status().state == "queued"
    assert b.cancel()
    release.set()
    assert a.wait(timeout=10) and b.wait(timeout=10)
    assert order == ["first"] and b.status().state == "cancelled"
    assert [h.id for h in runner.jobs()] == [a.id, b.id]


def test_after_shutdown_no_job_is_accepted():
    r = JobRunner()
    r.shutdown()
    with pytest.raises(RuntimeError):
        r.submit(lambda: None)


def test_a_job_draws_without_a_window(runner):
    """A window backend of Matplotlib (macOS, Tk, Qt) makes its figures in the main thread only, so a job draws
    with the backend without a window – whatever the session was started with."""
    import matplotlib
    import matplotlib.pyplot as plt

    before = matplotlib.get_backend()
    plt.switch_backend("svg")                                   # anything but the backend of the jobs
    try:
        assert runner.submit(matplotlib.get_backend).result(timeout=10).lower() == "agg"
    finally:
        plt.switch_backend(before)


def test_the_first_job_does_not_wait_for_pyplot():
    """The runner notes the backend without loading ``pyplot``: building the font cache of a computer that has none
    (up to a minute on macOS) is left to the first step that draws, and that step draws without a window."""
    import subprocess
    import sys

    code = (
        "import sys\n"
        "from groundfault.api import JobRunner\n"
        "r = JobRunner()\n"
        "print('matplotlib.pyplot' in sys.modules, r.submit(lambda: 'matplotlib.pyplot' in sys.modules).result(60))\n"
        "def draw():\n"
        "    import matplotlib.pyplot as plt\n"
        "    plt.figure()\n"
        "    return plt.get_backend().lower()\n"
        "print(r.submit(draw).result(120))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300, check=True).stdout
    assert out.split() == ["False", "False", "agg"]
