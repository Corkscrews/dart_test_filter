from __future__ import annotations

import io
import json

import pytest

from dart_test_filter.filter import AnsiColors, TestFilter

NO_COLOR = AnsiColors()


def ev(**kwargs: object) -> str:
    """Build a single JSON event line."""
    return json.dumps(kwargs)


@pytest.fixture
def tf() -> tuple[TestFilter, io.StringIO]:
    """A TestFilter with colors disabled, writing to a captured buffer."""
    buf = io.StringIO()
    return TestFilter(colors=NO_COLOR, output=buf), buf
