#!/usr/bin/env python3
"""Run the complete Python regression suite for LuauGhidra.

From the repository root:
    python run_regression_tests.py

This discovers every tests/test_*.py module, including the Path2D,
scheduler/Instance lifecycle, hierarchy-signal, and payload-extractor checks.
The current regression tests inspect source contracts; they do not execute
envlog.luau inside a Luau/Roblox runtime.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "tests"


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
    result = unittest.TextTestRunner(verbosity=1).run(suite)

    if result.wasSuccessful():
        print(f"\nPASS: {result.testsRun} test(s) passed.")
        return 0

    print(
        f"\nFAIL: {len(result.failures)} failure(s), "
        f"{len(result.errors)} error(s), "
        f"{result.testsRun} test(s) executed.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
