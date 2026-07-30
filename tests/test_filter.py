"""Unit tests for TestFilter — no Dart SDK required."""

from __future__ import annotations

import io

from conftest import NO_COLOR, ev
from dart_test_filter.filter import TestFilter


class TestGroupCounting:
    def test_counts_root_group(self, tf):
        f, _ = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 5}))
        assert f.total_expected == 5

    def test_ignores_child_groups(self, tf):
        f, _ = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 5}))
        f.process_event(ev(type="group", group={"id": 1, "parentID": 0, "testCount": 3}))
        assert f.total_expected == 5

    def test_sums_multiple_root_groups(self, tf):
        f, _ = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 3}))
        f.process_event(ev(type="group", group={"id": 1, "parentID": None, "testCount": 2}))
        assert f.total_expected == 5


class TestPassingTests:
    def test_increments_passed(self, tf):
        f, _ = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        assert f.passed == 1
        assert f.failed == 0

    def test_skipped_test(self, tf):
        f, _ = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success", skipped=True))
        assert f.skipped == 1
        assert f.passed == 0

    def test_hidden_tests_are_ignored(self, tf):
        f, _ = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success", hidden=True))
        assert f.passed == 0
        assert f.completed == 0


class TestFailingTests:
    def test_increments_failed(self, tf):
        f, _ = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "broken"}))
        f.process_event(
            ev(type="error", testID=1, error="Expected: 6\n  Actual: 14", stackTrace="line 27")
        )
        f.process_event(ev(type="testDone", testID=1, result="error"))
        assert f.failed == 1

    def test_failure_output_includes_name_and_marker(self, tf):
        f, buf = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "broken test"}))
        f.process_event(ev(type="error", testID=1, error="bad", stackTrace=""))
        f.process_event(ev(type="testDone", testID=1, result="error"))
        output = buf.getvalue()
        assert "FAIL:" in output
        assert "broken test" in output

    def test_error_details_in_output(self, tf):
        f, buf = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "x"}))
        f.process_event(
            ev(
                type="error",
                testID=1,
                error="Expected: 6\n  Actual: 14",
                stackTrace="test.dart:27",
            )
        )
        f.process_event(ev(type="testDone", testID=1, result="error"))
        output = buf.getvalue()
        assert "Expected: 6" in output
        assert "Actual: 14" in output
        assert "test.dart:27" in output


class TestSummary:
    def test_all_passed_summary(self, tf):
        f, buf = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 2}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        f.process_event(ev(type="testStart", test={"id": 2, "name": "b"}))
        f.process_event(ev(type="testDone", testID=2, result="success"))
        f.process_event(ev(type="done", success=True))
        output = buf.getvalue()
        assert "2 tests:" in output
        assert "2 passed" in output
        assert "0 failed" in output

    def test_mixed_summary(self, tf):
        f, _ = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 3}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        f.process_event(ev(type="testStart", test={"id": 2, "name": "b"}))
        f.process_event(ev(type="testDone", testID=2, result="error"))
        f.process_event(ev(type="testStart", test={"id": 3, "name": "c"}))
        f.process_event(ev(type="testDone", testID=3, result="success", skipped=True))
        f.process_event(ev(type="done", success=False))
        assert f.passed == 1
        assert f.failed == 1
        assert f.skipped == 1


class TestRunMethod:
    def test_returns_zero_on_success(self, tf):
        f, _ = tf
        events = "\n".join(
            [
                ev(type="testStart", test={"id": 1, "name": "a"}),
                ev(type="testDone", testID=1, result="success"),
            ]
        )
        assert f.run(io.StringIO(events)) == 0

    def test_returns_one_on_failure(self, tf):
        f, _ = tf
        events = "\n".join(
            [
                ev(type="testStart", test={"id": 1, "name": "a"}),
                ev(type="testDone", testID=1, result="error"),
            ]
        )
        assert f.run(io.StringIO(events)) == 1

    def test_handles_non_json_lines(self, tf):
        f, buf = tf
        events = "\n".join(
            [
                "some debug output",
                ev(type="testStart", test={"id": 1, "name": "a"}),
                ev(type="testDone", testID=1, result="success"),
            ]
        )
        f.run(io.StringIO(events))
        assert "some debug output" in buf.getvalue()
        assert f.passed == 1

    def test_skips_empty_lines(self, tf):
        f, _ = tf
        events = "\n".join(
            [
                "",
                ev(type="testStart", test={"id": 1, "name": "a"}),
                "",
                ev(type="testDone", testID=1, result="success"),
                "",
            ]
        )
        f.run(io.StringIO(events))
        assert f.passed == 1


class TestAnsiColorsDetection:
    def test_no_color_when_not_tty(self):
        buf = io.StringIO()
        colors = TestFilter(output=buf).colors
        assert colors.red == ""
        assert colors.green == ""


class TestCiMode:
    def test_ci_suppresses_intermediate_progress(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 3}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        f.process_event(ev(type="testStart", test={"id": 2, "name": "b"}))
        f.process_event(ev(type="testDone", testID=2, result="success"))
        output = buf.getvalue()
        assert "Running:" not in output

    def test_ci_prints_final_progress(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 2}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        f.process_event(ev(type="testStart", test={"id": 2, "name": "b"}))
        f.process_event(ev(type="testDone", testID=2, result="success"))
        output = buf.getvalue()
        assert "Running: 2/2 (100%)" in output

    def test_ci_output_uses_newline_not_cr(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 1}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        output = buf.getvalue()
        assert "\r" not in output

    def test_ci_still_prints_failures(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 1}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "broken"}))
        f.process_event(
            ev(type="error", testID=1, error="Expected: 6\n  Actual: 14", stackTrace="")
        )
        f.process_event(ev(type="testDone", testID=1, result="error"))
        output = buf.getvalue()
        assert "FAIL:" in output
        assert "broken" in output

    def test_ci_summary(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 2}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        f.process_event(ev(type="testStart", test={"id": 2, "name": "b"}))
        f.process_event(ev(type="testDone", testID=2, result="success"))
        f.process_event(ev(type="done", success=True))
        output = buf.getvalue()
        assert "2 tests:" in output
        assert "2 passed" in output
        assert "0 failed" in output

    def test_ci_collapses_dependency_noise(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        dep_lines = [
            "Resolving dependencies...",
            "Downloading packages...",
            "analyzer 8.1.1 (11.0.0 available)",
            "equatable 2.0.7 (2.0.8 available)",
            "! win32 5.14.0 (overridden) (6.0.0 available)",
            "Got dependencies!",
            "3 packages have newer versions incompatible with dependency constraints.",
            "Try `flutter pub outdated` for more information.",
        ]
        for line in dep_lines:
            f.process_event(line)
        output = buf.getvalue()
        assert "Resolving dependencies..." in output
        assert "Downloading packages..." in output
        assert "Got dependencies! (3 outdated dependencies hidden)" in output
        assert "analyzer" not in output
        assert "equatable" not in output
        assert "win32" not in output
        assert "packages have newer versions" not in output
        assert "flutter pub outdated" not in output

    def test_ci_passes_deps_through_without_outdated(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=True)
        f.process_event("Resolving dependencies...")
        f.process_event("Got dependencies!")
        output = buf.getvalue()
        assert "Resolving dependencies..." in output
        assert "Got dependencies!" in output
        assert "hidden" not in output

    def test_non_ci_shows_all_dep_lines(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ci=False)
        f.process_event("analyzer 8.1.1 (11.0.0 available)")
        f.process_event("Got dependencies!")
        output = buf.getvalue()
        assert "analyzer 8.1.1 (11.0.0 available)" in output
        assert "Got dependencies!" in output


class TestAsciiSafeOutput:
    def test_default_uses_cr_progress(self, tf):
        f, buf = tf
        f.process_event(ev(type="group", group={"id": 0, "parentID": None, "testCount": 1}))
        f.process_event(ev(type="testStart", test={"id": 1, "name": "a"}))
        f.process_event(ev(type="testDone", testID=1, result="success"))
        assert "\r" in buf.getvalue()
        assert "Running: 1/1" in buf.getvalue()

    def test_sanitizes_unicode_in_failure_output(self, tf):
        f, buf = tf
        f.process_event(ev(type="testStart", test={"id": 1, "name": "café"}))
        f.process_event(ev(type="error", testID=1, error="Expected: é", stackTrace=""))
        f.process_event(ev(type="testDone", testID=1, result="error"))
        output = buf.getvalue()
        assert "café" not in output
        assert "caf\\xe9" in output
        assert "\\xe9" in output

    def test_unicode_flag_preserves_non_ascii(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, ascii_safe=False)
        f.process_event(ev(type="testStart", test={"id": 1, "name": "café"}))
        f.process_event(ev(type="error", testID=1, error="Expected: é", stackTrace=""))
        f.process_event(ev(type="testDone", testID=1, result="error"))
        output = buf.getvalue()
        assert "café" in output
        assert "Expected: é" in output

    def test_suppresses_stderr_noise_after_json_stream_starts(self, tf):
        f, buf = tf
        events = "\n".join(
            [
                ev(type="testStart", test={"id": 1, "name": "a"}),
                "flutter: ╔╣ Request ║ POST",
                ev(type="testDone", testID=1, result="success"),
            ]
        )
        f.run(io.StringIO(events))
        assert "Request" not in buf.getvalue()
        assert f.passed == 1

    def test_show_all_keeps_stderr_after_json_stream_starts(self, tf):
        f, buf = tf
        f.show_all = True
        events = "\n".join(
            [
                ev(type="testStart", test={"id": 1, "name": "a"}),
                "flutter: ╔╣ Request ║ POST",
                ev(type="testDone", testID=1, result="success"),
            ]
        )
        f.run(io.StringIO(events))
        assert "Request" in buf.getvalue()


class TestReport:
    def test_report_collects_errors(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, report=True)
        f.process_event(ev(type="testStart", test={"id": 1, "name": "broken"}))
        f.process_event(
            ev(type="error", testID=1, error="Expected: 6\n  Actual: 14", stackTrace="line 27")
        )
        f.process_event(ev(type="testDone", testID=1, result="error"))
        assert any("[ERROR] broken" in line for line in f._report_lines)
        assert any("Expected: 6" in line for line in f._report_lines)

    def test_report_collects_skips(self):
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, report=True)
        f.process_event(ev(type="testStart", test={"id": 1, "name": "pending"}))
        f.process_event(ev(type="testDone", testID=1, result="success", skipped=True))
        assert any("[SKIP]  pending" in line for line in f._report_lines)

    def test_report_writes_log_file(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, report=True)
        events = "\n".join([
            ev(type="testStart", test={"id": 1, "name": "bad"}),
            ev(type="error", testID=1, error="fail", stackTrace=""),
            ev(type="testDone", testID=1, result="error"),
            ev(type="done", success=False),
        ])
        f.run(io.StringIO(events))
        log_files = list(tmp_path.glob("*.log"))
        assert len(log_files) == 1
        content = log_files[0].read_text()
        assert "[ERROR] bad" in content
        assert "1 failed" in content

    def test_no_report_without_flag(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        buf = io.StringIO()
        f = TestFilter(colors=NO_COLOR, output=buf, report=False)
        events = "\n".join([
            ev(type="testStart", test={"id": 1, "name": "bad"}),
            ev(type="error", testID=1, error="fail", stackTrace=""),
            ev(type="testDone", testID=1, result="error"),
            ev(type="done", success=False),
        ])
        f.run(io.StringIO(events))
        assert list(tmp_path.glob("*.log")) == []
