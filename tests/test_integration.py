"""Integration tests — require Dart SDK on PATH."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_DIR = os.path.join(ROOT, "example")
CALCULATOR_PATH = os.path.join(EXAMPLE_DIR, "lib", "calculator.dart")

CALCULATOR_CORRECT = textwrap.dedent("""\
    class Calculator {
      double add(double a, double b) => a + b;

      double subtract(double a, double b) => a - b;

      double multiply(double a, double b) => a * b;

      double divide(double a, double b) {
        if (b == 0) throw ArgumentError('Cannot divide by zero');
        return a / b;
      }
    }
""")

CALCULATOR_BUGGY = CALCULATOR_CORRECT.replace(
    "double subtract(double a, double b) => a - b;",
    "double subtract(double a, double b) => a + b;",
)

requires_dart = pytest.mark.skipif(
    shutil.which("dart") is None,
    reason="Dart SDK not found on PATH",
)


def _strip_ansi(text: str) -> str:
    return re.sub(r"\033\[[0-9;]*m", "", text)


def _resolve_cr(text: str) -> str:
    """Simulate carriage-return overwriting to get the final visible output."""
    lines = []
    for raw_line in text.split("\n"):
        parts = raw_line.split("\r")
        visible = parts[-1]
        if visible:
            lines.append(visible)
    return "\n".join(lines)


def _run_filtered(calculator_source: str) -> tuple[str, int]:
    with open(CALCULATOR_PATH, "w") as f:
        f.write(calculator_source)

    proc = subprocess.run(
        "dart test --reporter json | python3 -m dart_test_filter",
        shell=True,
        cwd=EXAMPLE_DIR,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": os.path.join(ROOT, "src")},
    )
    return _resolve_cr(_strip_ansi(proc.stdout)), proc.returncode


@pytest.fixture(autouse=True)
def _restore_calculator():
    yield
    with open(CALCULATOR_PATH, "w") as f:
        f.write(CALCULATOR_CORRECT)


@requires_dart
def test_all_passing():
    output, code = _run_filtered(CALCULATOR_CORRECT)
    assert code == 0
    assert "11 passed" in output
    assert "1 skipped" in output
    assert "0 failed" in output
    assert "12 tests:" in output
    assert "FAIL:" not in output


@requires_dart
def test_with_failures():
    output, code = _run_filtered(CALCULATOR_BUGGY)
    assert code != 0
    assert "9 passed" in output
    assert "2 failed" in output
    assert "FAIL:" in output
    assert "subtract" in output
    assert "Expected:" in output
