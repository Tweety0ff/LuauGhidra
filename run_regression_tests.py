#!/usr/bin/env python3
"""Run the complete Python regression suite for LuauGhidra.

From the repository root:
    python run_regression_tests.py

These regression tests inspect source contracts; they do not execute
envlog.luau inside a Luau/Roblox runtime.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "tests"


def _report_details(label: str, cases: list[tuple[unittest.case.TestCase, str]]) -> None:
    for test, traceback_text in cases:
        lines = [line.strip() for line in traceback_text.splitlines() if line.strip()]
        reason = lines[-1] if lines else "no traceback detail"
        print(f"{label}: {test.id()}: {reason}", file=sys.stderr)


def main() -> int:
    if not TESTS.is_dir():
        print(f"Test directory not found: {TESTS}", file=sys.stderr)
        return 2

    suite = unittest.defaultTestLoader.discover(
        start_dir=str(TESTS),
        pattern="test_*.py",
    )
    count = suite.countTestCases()
    print(f"LuauGhidra regression suite: {count} test(s)")
    result = unittest.TextTestRunner(verbosity=0).run(suite)

    if result.wasSuccessful():
        print(f"PASS: {result.testsRun}/{count} tests passed.")
        return 0

    _report_details("FAIL", result.failures)
    _report_details("ERROR", result.errors)
    print(
        f"FAILED: {len(result.failures)} failure(s), "
        f"{len(result.errors)} error(s), {result.testsRun}/{count} tests.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
