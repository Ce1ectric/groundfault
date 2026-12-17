# gui/tests/test_testplan.py
"""
The test plan ``TESTPLAN.md`` and the tests stay in step: every test of the
GUI is a case of the plan, and every case names a test that exists.
"""

import ast
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PLAN = TESTS.parent / "TESTPLAN.md"


def _tests():
    """``file::test`` of every test function in the test modules."""
    found = set()
    for module in sorted(TESTS.glob("test_*.py")):
        for node in ast.parse(module.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                found.add(f"{module.name}::{node.name}")
    return found


def test_the_plan_lists_every_test_once_and_no_other():
    cases = re.findall(r"^\| [A-Z]-\d\d \|.*`(test_\w+\.py::test_\w+)` \|$", PLAN.read_text(encoding="utf-8"), re.M)
    assert len(cases) == len(set(cases))
    assert set(cases) == _tests()
