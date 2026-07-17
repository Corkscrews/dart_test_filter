"""Unit tests for [uitest] protocol filtering — no Dart SDK required."""

from __future__ import annotations

import io

from conftest import NO_COLOR
from dart_test_filter.filter import TestFilter


def _ui_tf(**kwargs) -> tuple[TestFilter, io.StringIO]:
    buf = io.StringIO()
    return TestFilter(colors=NO_COLOR, output=buf, **kwargs), buf


class TestUiProtocolParsing:
    def test_suite_start_sets_expected_steps(self):
        f, _ = _ui_tf(ui=True)
        f.process_event("[uitest] suite start|offline|Offline consultation|4")
        assert f.total_expected == 4

    def test_step_pass_increments_passed(self):
        f, _ = _ui_tf(ui=True)
        f.process_event("[uitest] suite start|offline|Offline consultation|2")
        f.process_event("[uitest] step start|offline|A|Scenario A: full offline")
        f.process_event("[uitest] step pass|offline|A")
        assert f.passed == 1
        assert f.failed == 0

    def test_step_fail_increments_failed_and_prints(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("[uitest] suite start|offline|Offline consultation|1")
        f.process_event("[uitest] step start|offline|C|Scenario C: mid-drop")
        f.process_event("[uitest] step fail|offline|C|pumpAndSettle timed out")
        assert f.failed == 1
        output = buf.getvalue()
        assert "FAIL:" in output
        assert "Scenario C: mid-drop" in output
        assert "pumpAndSettle timed out" in output

    def test_strips_flutter_drive_prefix(self):
        f, _ = _ui_tf(ui=True)
        f.process_event("flutter: [uitest] suite start|offline|Offline|1")
        f.process_event("flutter: [uitest] step start|offline|A|Scenario A")
        f.process_event("flutter: [uitest] step pass|offline|A")
        assert f.total_expected == 1
        assert f.passed == 1

    def test_auto_detects_ui_mode_from_protocol_line(self):
        f, buf = _ui_tf()  # ui=False; activates on first [uitest]
        f.process_event("[uitest] suite start|full-scope|Full scope|1")
        f.process_event("flutter: [Dio] noise after activate")
        f.process_event("[uitest] step start|full-scope|setup|setupApp")
        f.process_event("[uitest] step pass|full-scope|setup")
        assert f.passed == 1
        assert "Dio" not in buf.getvalue()
        assert f._ui_active is True

    def test_explicit_ui_suppresses_noise_before_protocol(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("flutter: [Dio] noise before protocol")
        f.process_event("[uitest] suite start|full-scope|Full scope|1")
        assert "Dio" not in buf.getvalue()

    def test_note_is_always_printed(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("[uitest] note|offline|templates cached: 3")
        assert "templates cached: 3" in buf.getvalue()


class TestUiNoiseSuppression:
    def test_ui_mode_suppresses_unrelated_lines(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("flutter: ╔╣ Request ║ POST")
        f.process_event("flutter: [SocketIoWrapper] close()")
        f.process_event("[uitest] suite start|offline|Offline|1")
        f.process_event("[uitest] step start|offline|A|A")
        f.process_event("[uitest] step pass|offline|A")
        output = buf.getvalue()
        assert "Request" not in output
        assert "SocketIoWrapper" not in output

    def test_show_all_keeps_noise(self):
        f, buf = _ui_tf(ui=True, show_all=True)
        f.process_event("flutter: ╔╣ Request ║ POST")
        f.process_event("[uitest] suite start|offline|Offline|1")
        assert "Request" in buf.getvalue()

    def test_captures_flutter_exception_block(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("[uitest] suite start|offline|Offline|1")
        f.process_event("[uitest] step start|offline|C|Scenario C")
        f.process_event(
            "flutter: ══╡ EXCEPTION CAUGHT BY FLUTTER TEST FRAMEWORK ╞══"
        )
        f.process_event("flutter: The following assertion was thrown running a test:")
        f.process_event("flutter: pumpAndSettle timed out")
        f.process_event("flutter: end of failure 1")
        output = buf.getvalue()
        assert "EXCEPTION CAUGHT" in output
        assert "pumpAndSettle timed out" in output


class TestUiSummaryAndExit:
    def test_summary_uses_steps_wording(self):
        f, buf = _ui_tf(ui=True)
        lines = "\n".join(
            [
                "[uitest] suite start|offline|Offline|2",
                "[uitest] step start|offline|A|A",
                "[uitest] step pass|offline|A",
                "[uitest] step start|offline|B|B",
                "[uitest] step pass|offline|B",
                "[uitest] suite done|offline",
            ]
        )
        code = f.run(io.StringIO(lines))
        assert code == 0
        output = buf.getvalue()
        assert "2 steps:" in output
        assert "2 passed" in output
        assert "0 failed" in output

    def test_returns_one_when_step_fails(self):
        f, _ = _ui_tf(ui=True)
        lines = "\n".join(
            [
                "[uitest] suite start|offline|Offline|1",
                "[uitest] step start|offline|C|C",
                "[uitest] step fail|offline|C|boom",
                "[uitest] suite done|offline",
            ]
        )
        assert f.run(io.StringIO(lines)) == 1

    def test_progress_line_includes_counts(self):
        f, buf = _ui_tf(ui=True)
        f.process_event("[uitest] suite start|offline|Offline|2")
        f.process_event("[uitest] step start|offline|A|Scenario A")
        f.process_event("[uitest] step pass|offline|A")
        assert "Running: 1/2" in buf.getvalue()
        assert "Passed: 1" in buf.getvalue()
