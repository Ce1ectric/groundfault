# -*- coding: utf-8 -*-
"""Output language per context: a ``with i18n.language(…)`` block holds for its own thread or asyncio task only, so
that two browser tabs of the GUI (or a job in the background) can use different languages in one process;
``set_language`` stays the default of everything else."""
import asyncio
import threading

import pytest

from groundfault import i18n


@pytest.fixture
def default_en():
    old = i18n.get_language()
    i18n.set_language("en")
    yield
    i18n.set_language(old)


def test_two_threads_with_two_languages(default_en):
    barrier = threading.Barrier(2, timeout=10)
    seen = {}

    def work(lang):
        with i18n.language(lang):
            barrier.wait()                       # both blocks are open at the same time
            seen[lang] = (i18n.get_language(), i18n.column_label("U_E_fault_V"), i18n.format_number(0.5))
            barrier.wait()

    threads = [threading.Thread(target=work, args=(lang,)) for lang in ("de", "en")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert seen["de"] == ("de", "U_E_fehlerbedingt_V", "0,5")
    assert seen["en"] == ("en", "U_E_fault_V", "0.5")
    assert i18n.get_language() == "en"


def test_a_block_in_one_thread_leaves_the_others_alone(default_en):
    inside, outside = threading.Event(), threading.Event()
    seen = []

    def other():
        inside.wait(10)
        seen.append(i18n.get_language())
        outside.set()

    t = threading.Thread(target=other)
    t.start()
    with i18n.language("de"):
        inside.set()
        outside.wait(10)
        assert i18n.get_language() == "de"
    t.join()
    assert seen == ["en"]


def test_two_asyncio_tasks_with_two_languages(default_en):
    async def work(lang):
        with i18n.language(lang):
            await asyncio.sleep(0.01)            # the other task runs meanwhile
            return i18n.get_language(), i18n.format_number(1.25)

    async def main():
        return await asyncio.gather(work("de"), work("en"))

    assert asyncio.run(main()) == [("de", "1,25"), ("en", "1.25")]


def test_set_language_is_the_default_of_new_threads(default_en):
    i18n.set_language("de")
    seen = []
    t = threading.Thread(target=lambda: seen.append(i18n.get_language()))
    t.start()
    t.join()
    assert seen == ["de"]


def test_set_language_inside_a_block_applies_at_once(default_en):
    with i18n.language("de"):
        i18n.set_language("en")
        assert i18n.get_language() == "en"
    assert i18n.get_language() == "en"


def test_blocks_nest_and_restore(default_en):
    with i18n.language("de") as outer:
        assert outer == "de"
        with i18n.language("en"):
            assert i18n.get_language() == "en"
        assert i18n.get_language() == "de"
    assert i18n.get_language() == "en"


def test_a_failing_block_restores_the_language(default_en):
    with pytest.raises(RuntimeError):
        with i18n.language("de"):
            raise RuntimeError("x")
    assert i18n.get_language() == "en"
