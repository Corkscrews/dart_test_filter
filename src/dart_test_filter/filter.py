"""Core filtering logic for dart/flutter test JSON reporter and UI test output."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TextIO

UITEST_PREFIX = "[uitest]"
_FLUTTER_DRIVE_PREFIX = re.compile(r"^flutter:\s*")
_EXCEPTION_START = re.compile(r"EXCEPTION CAUGHT|Failure Details:", re.IGNORECASE)
_EXCEPTION_END = re.compile(r"end of failure|Some tests failed\.?", re.IGNORECASE)


@dataclass(frozen=True)
class AnsiColors:
    """ANSI escape sequences — all empty when color is unsupported."""

    green: str = ""
    red: str = ""
    yellow: str = ""
    bold: str = ""
    reset: str = ""
    clear_eol: str = ""

    @classmethod
    def detect(cls, stream: TextIO | None = None) -> AnsiColors:
        """Auto-detect color support for the given output stream."""
        stream = stream or sys.stdout
        if not hasattr(stream, "isatty") or not stream.isatty():
            return cls()
        if os.name == "nt":
            try:
                import ctypes

                kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                handle = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                kernel32.GetConsoleMode(handle, ctypes.byref(mode))
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
            except Exception:
                return cls()
        return cls(
            green="\033[32m",
            red="\033[31m",
            yellow="\033[33m",
            bold="\033[1m",
            reset="\033[0m",
            clear_eol="\033[K",
        )


def _to_ascii(text: str) -> str:
    """Encode as ASCII so chunked terminal readers never split multi-byte UTF-8."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


@dataclass
class TestFilter:
    """Stateful filter that transforms JSON / [uitest] events into readable output."""

    __test__ = False

    colors: AnsiColors = field(default_factory=AnsiColors)
    output: TextIO = field(default_factory=lambda: sys.stdout)
    report: bool = False
    ci: bool = False
    ui: bool = False
    show_all: bool = False
    ascii_safe: bool = True

    total_expected: int = field(default=0, init=False)
    passed: int = field(default=0, init=False)
    failed: int = field(default=0, init=False)
    skipped: int = field(default=0, init=False)
    _tests: dict[int, dict] = field(default_factory=dict, init=False)
    _pending_errors: dict[int, list[tuple[str, str]]] = field(default_factory=dict, init=False)
    _report_lines: list[str] = field(default_factory=list, init=False)
    _last_progress_time: float = field(default=0.0, init=False)
    _suppressed_deps: int = field(default=0, init=False)

    # UI protocol state
    _ui_active: bool = field(default=False, init=False)
    _ui_summary_printed: bool = field(default=False, init=False)
    _step_labels: dict[str, str] = field(default_factory=dict, init=False)
    _suite_labels: dict[str, str] = field(default_factory=dict, init=False)
    _capturing_exception: bool = field(default=False, init=False)
    _json_mode: bool = field(default=False, init=False)

    @property
    def completed(self) -> int:
        return self.passed + self.failed + self.skipped

    @property
    def _in_ui_mode(self) -> bool:
        return self.ui or self._ui_active

    @property
    def _line_progress(self) -> bool:
        """Newline progress avoids huge \\r scrollback and IDE terminal decode issues."""
        return self.ci or self.ascii_safe

    def _out(self, text: str) -> None:
        if self.ascii_safe:
            text = _to_ascii(text)
        self.output.write(text)

    def _emit_line(self, text: str) -> None:
        self._out(text + "\n")
        self.output.flush()

    def run(self, input_stream: TextIO | None = None) -> int:
        """Process all events from *input_stream* (default ``stdin``). Returns exit code."""
        for raw in input_stream or sys.stdin:
            self.process_event(raw)
        if self._in_ui_mode and not self._ui_summary_printed:
            self._print_ui_summary()
        if self.report:
            self._write_report()
        return 1 if self.failed > 0 else 0

    def process_event(self, raw: str) -> None:
        """Process a single raw line from the JSON reporter or drive log."""
        line = raw.rstrip("\n")
        if not line:
            return

        try:
            event = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            self._process_text_line(line)
            return

        self._json_mode = True
        match event.get("type"):
            case "group":
                self._on_group(event)
            case "testStart":
                self._on_test_start(event)
            case "error":
                self._on_error(event)
            case "testDone":
                self._on_test_done(event)
            case "done":
                self._on_done(event)

    def _process_text_line(self, line: str) -> None:
        stripped = line.strip()
        if not stripped or not stripped.isprintable():
            return

        content = _FLUTTER_DRIVE_PREFIX.sub("", stripped).strip()

        if content.startswith(UITEST_PREFIX):
            self._ui_active = True
            self._on_uitest(content)
            return

        if self._in_ui_mode and not self.show_all:
            if self._capturing_exception:
                self._emit_plain(content)
                if _EXCEPTION_END.search(content):
                    self._capturing_exception = False
                return
            if _EXCEPTION_START.search(content):
                self._capturing_exception = True
                self._emit_plain(content)
                return
            if self.ci and self._filter_dep_noise(stripped):
                return
            return

        if (
            not self.show_all
            and self._json_mode
            and not self._in_ui_mode
        ):
            if self.ci and self._filter_dep_noise(stripped):
                return
            return

        if self.ci and self._filter_dep_noise(stripped):
            return
        self._emit_line(stripped)

    def _emit_plain(self, text: str) -> None:
        self._emit_line(text)

    # -- [uitest] protocol -----------------------------------------------------

    def _on_uitest(self, content: str) -> None:
        """Parse ``[uitest] <verb>|<fields...>`` lines."""
        body = content[len(UITEST_PREFIX) :].strip()
        if not body:
            return
        parts = body.split("|")
        verb = parts[0].strip().lower()

        match verb:
            case "suite start":
                self._ui_suite_start(parts)
            case "step start":
                self._ui_step_start(parts)
            case "step pass":
                self._ui_step_pass(parts)
            case "step fail":
                self._ui_step_fail(parts)
            case "suite done":
                self._ui_suite_done(parts)
            case "note":
                self._ui_note(parts)

    def _ui_suite_start(self, parts: list[str]) -> None:
        # suite start|<id>|<label>|<expectedSteps>
        if len(parts) < 4:
            return
        suite_id = parts[1].strip()
        label = parts[2].strip()
        try:
            expected = int(parts[3].strip())
        except ValueError:
            return
        self._suite_labels[suite_id] = label
        self.total_expected += expected
        c = self.colors
        self._emit_line(f"\n{c.bold}SUITE:{c.reset} {label} ({expected} steps)")

    def _ui_step_start(self, parts: list[str]) -> None:
        # step start|<suiteId>|<stepId>|<label>
        if len(parts) < 4:
            return
        suite_id = parts[1].strip()
        step_id = parts[2].strip()
        label = parts[3].strip()
        key = f"{suite_id}/{step_id}"
        self._step_labels[key] = label
        if self.ci:
            return
        c = self.colors
        suite = self._suite_labels.get(suite_id, suite_id)
        arrow = "->" if self.ascii_safe else "→"
        if self._line_progress:
            self._emit_line(f"{c.bold}  {arrow} {suite} / {label}{c.reset}")
        else:
            self._out(f"\r{c.bold}  {arrow} {suite} / {label}{c.reset}{c.clear_eol}\n")
            self.output.flush()

    def _ui_step_pass(self, parts: list[str]) -> None:
        # step pass|<suiteId>|<stepId>
        if len(parts) < 3:
            return
        suite_id = parts[1].strip()
        step_id = parts[2].strip()
        key = f"{suite_id}/{step_id}"
        label = self._step_labels.get(key, step_id)
        self.passed += 1
        c = self.colors
        suite = self._suite_labels.get(suite_id, suite_id)
        mark = "[ok]" if self.ascii_safe else "✅"
        self._emit_line(f"{c.green}  {mark} {suite} / {label}{c.reset}")
        force = self.total_expected > 0 and self.completed >= self.total_expected
        self._write_progress(force=force)

    def _ui_step_fail(self, parts: list[str]) -> None:
        # step fail|<suiteId>|<stepId>|<message>
        if len(parts) < 3:
            return
        suite_id = parts[1].strip()
        step_id = parts[2].strip()
        message = "|".join(parts[3:]).strip() if len(parts) > 3 else ""
        key = f"{suite_id}/{step_id}"
        label = self._step_labels.get(key, step_id)
        self.failed += 1
        c = self.colors
        suite = self._suite_labels.get(suite_id, suite_id)
        lines = [f"\n{c.red}{c.bold}FAIL:{c.reset} {c.red}{suite} / {label}{c.reset}"]
        if message:
            lines.extend(f"{c.red}  {m}{c.reset}" for m in message.split("\n"))
        self._emit_line("\n".join(lines))
        if self.report:
            self._report_lines.append(f"[ERROR] {suite} / {label}")
            if message:
                self._report_lines.extend(f"  {m}" for m in message.split("\n"))
        force = self.total_expected > 0 and self.completed >= self.total_expected
        self._write_progress(force=force)

    def _ui_suite_done(self, parts: list[str]) -> None:
        # suite done|<id> — summary printed at end of stream (or here if last)
        _ = parts
        if self.total_expected > 0 and self.completed >= self.total_expected:
            self._print_ui_summary()

    def _ui_note(self, parts: list[str]) -> None:
        # note|<suiteId>|<message>
        if len(parts) < 3:
            return
        suite_id = parts[1].strip()
        message = "|".join(parts[2:]).strip()
        suite = self._suite_labels.get(suite_id, suite_id)
        c = self.colors
        mark = "[i]" if self.ascii_safe else "ℹ"
        self._emit_line(f"{c.yellow}  {mark} {suite}: {message}{c.reset}")

    def _print_ui_summary(self) -> None:
        if self._ui_summary_printed:
            return
        self._ui_summary_printed = True
        c = self.colors
        total = self.completed
        border = c.green if self.failed == 0 else c.red
        sep = f"{border}{'=' * 50}{c.reset}"
        unit = "steps" if self._in_ui_mode else "tests"
        self._out(
            f"\n\n{sep}\n"
            f"  {c.bold}{total} {unit}:{c.reset}"
            f" {c.green}{self.passed} passed{c.reset}"
            f", {c.yellow}{self.skipped} skipped{c.reset}"
            f", {c.red}{self.failed} failed{c.reset}\n"
            f"{sep}\n"
        )
        self.output.flush()
        if self.report:
            plain_sep = "=" * 50
            self._report_lines.extend([
                "",
                plain_sep,
                f"  {total} {unit}: {self.passed} passed, "
                f"{self.skipped} skipped, {self.failed} failed",
                plain_sep,
            ])

    # -- JSON event handlers ---------------------------------------------------

    def _on_group(self, event: dict) -> None:
        if self._in_ui_mode:
            return
        group = event.get("group", {})
        if group.get("parentID") is None:
            self.total_expected += group.get("testCount", 0)

    def _on_test_start(self, event: dict) -> None:
        test = event.get("test", {})
        self._tests[test["id"]] = test

    def _on_error(self, event: dict) -> None:
        tid = event.get("testID")
        err = event.get("error", "")
        stk = event.get("stackTrace", "")
        self._pending_errors.setdefault(tid, []).append((err, stk))
        if self.report:
            name = self._tests.get(tid, {}).get("name", "unknown")
            self._report_lines.append(f"[ERROR] {name}")
            if err:
                self._report_lines.extend(f"  {line}" for line in err.strip().split("\n"))
            if stk:
                self._report_lines.extend(f"  {line}" for line in stk.strip().split("\n"))

    def _on_test_done(self, event: dict) -> None:
        if event.get("hidden", False):
            return

        # In UI mode the outer testWidgets is one shell; step protocol owns counts.
        if self._in_ui_mode:
            if event.get("result") != "success" and not event.get("skipped", False):
                # Surface shell failure if no step fail was emitted.
                if self.failed == 0:
                    self.failed += 1
                    name = self._tests.get(event.get("testID"), {}).get("name", "unknown")
                    c = self.colors
                    lines = [f"\n{c.red}{c.bold}FAIL:{c.reset} {c.red}{name}{c.reset}"]
                    for err, stk in self._pending_errors.get(event.get("testID"), []):
                        if err:
                            lines.extend(
                                f"{c.red}  {el}{c.reset}" for el in err.strip().split("\n")
                            )
                        if stk:
                            lines.extend(
                                f"{c.red}  {sl}{c.reset}" for sl in stk.strip().split("\n")
                            )
                    self._emit_line("\n".join(lines))
            self._tests.pop(event.get("testID"), None)
            self._pending_errors.pop(event.get("testID"), None)
            return

        c = self.colors
        tid = event.get("testID")

        if event.get("skipped", False):
            self.skipped += 1
            if self.report:
                name = self._tests.get(tid, {}).get("name", "unknown")
                reason = event.get("skippedReason", "")
                self._report_lines.append(f"[SKIP]  {name}{f' — {reason}' if reason else ''}")
        elif event.get("result") == "success":
            self.passed += 1
        else:
            self.failed += 1
            name = self._tests.get(tid, {}).get("name", "unknown")
            lines = [f"\n{c.red}{c.bold}FAIL:{c.reset} {c.red}{name}{c.reset}"]
            for err, stk in self._pending_errors.get(tid, []):
                if err:
                    lines.extend(f"{c.red}  {el}{c.reset}" for el in err.strip().split("\n"))
                if stk:
                    lines.extend(f"{c.red}  {sl}{c.reset}" for sl in stk.strip().split("\n"))
            self._emit_line("\n".join(lines))

        force = self.total_expected > 0 and self.completed >= self.total_expected
        self._write_progress(force=force)

        self._tests.pop(tid, None)
        self._pending_errors.pop(tid, None)

    def _on_done(self, event: dict) -> None:
        if self._in_ui_mode:
            self._print_ui_summary()
            return
        c = self.colors
        total = self.completed
        border = c.green if self.failed == 0 else c.red
        sep = f"{border}{'=' * 50}{c.reset}"
        self._out(
            f"\n\n{sep}\n"
            f"  {c.bold}{total} tests:{c.reset}"
            f" {c.green}{self.passed} passed{c.reset}"
            f", {c.yellow}{self.skipped} skipped{c.reset}"
            f", {c.red}{self.failed} failed{c.reset}\n"
            f"{sep}\n"
        )
        self.output.flush()

        if self.report:
            plain_sep = "=" * 50
            self._report_lines.extend([
                "",
                plain_sep,
                f"  {total} tests: {self.passed} passed, "
                f"{self.skipped} skipped, {self.failed} failed",
                plain_sep,
            ])

    def _write_report(self) -> None:
        if not self._report_lines:
            return
        ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"{ts}.log"
        with open(filename, "w") as f:
            f.write("\n".join(self._report_lines) + "\n")
        self._emit_line(f"\nReport written to {filename}")

    # -- CI dependency noise filtering -----------------------------------------

    def _filter_dep_noise(self, line: str) -> bool:
        """Collapse verbose dependency-resolution output in CI mode. Returns True if handled."""
        if line.endswith("available)"):
            self._suppressed_deps += 1
            return True
        if line == "Got dependencies!":
            if self._suppressed_deps > 0:
                self._emit_line(
                    f"Got dependencies! ({self._suppressed_deps} outdated dependencies hidden)"
                )
                self._suppressed_deps = 0
            else:
                self._emit_line(line)
            return True
        if "packages have newer versions" in line or "flutter pub outdated" in line:
            return True
        return False

    # -- progress output -------------------------------------------------------

    def _write_progress(self, force: bool = False) -> None:
        if self.ci and not force:
            return

        now = time.monotonic()
        if not force and now - self._last_progress_time < 0.05:
            return
        self._last_progress_time = now

        c = self.colors
        if self.total_expected <= 0:
            if self._line_progress:
                self._emit_line(f"{c.green}Running... Passed: {self.passed}{c.reset}")
            else:
                self._out(f"\r{c.green}Running... Passed: {self.passed}{c.reset}{c.clear_eol}")
                self.output.flush()
            return

        completed = self.completed
        pct = min(completed * 100 // self.total_expected, 100)
        parts = [
            f"{c.bold}Running: {completed}/{self.total_expected} ({pct}%){c.reset}",
            f" | {c.green}Passed: {self.passed}{c.reset}",
        ]
        if self.skipped:
            parts.append(f" | {c.yellow}Skipped: {self.skipped}{c.reset}")
        if self.failed:
            parts.append(f" | {c.red}Failed: {self.failed}{c.reset}")
        line = "".join(parts)
        if self._line_progress:
            self._emit_line(line)
        else:
            self._out(f"\r{line}{c.clear_eol}")
            self.output.flush()
