"""Core filtering logic for dart/flutter test JSON reporter output."""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TextIO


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


@dataclass
class TestFilter:
    """Stateful filter that transforms JSON test events into readable output."""

    __test__ = False

    colors: AnsiColors = field(default_factory=AnsiColors)
    output: TextIO = field(default_factory=lambda: sys.stdout)
    report: bool = False
    ci: bool = False

    total_expected: int = field(default=0, init=False)
    passed: int = field(default=0, init=False)
    failed: int = field(default=0, init=False)
    skipped: int = field(default=0, init=False)
    _tests: dict[int, dict] = field(default_factory=dict, init=False)
    _pending_errors: dict[int, list[tuple[str, str]]] = field(default_factory=dict, init=False)
    _report_lines: list[str] = field(default_factory=list, init=False)
    _last_progress_time: float = field(default=0.0, init=False)
    _suppressed_deps: int = field(default=0, init=False)

    @property
    def completed(self) -> int:
        return self.passed + self.failed + self.skipped

    def run(self, input_stream: TextIO | None = None) -> int:
        """Process all events from *input_stream* (default ``stdin``). Returns exit code."""
        for raw in input_stream or sys.stdin:
            self.process_event(raw)
        if self.report:
            self._write_report()
        return 1 if self.failed > 0 else 0

    def process_event(self, raw: str) -> None:
        """Process a single raw line from the JSON reporter."""
        line = raw.rstrip("\n")
        if not line:
            return

        try:
            event = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            stripped = line.strip()
            if not stripped or not stripped.isprintable():
                return
            if self.ci and self._filter_dep_noise(stripped):
                return
            print(stripped, file=self.output)
            return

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

    # -- event handlers --------------------------------------------------------

    def _on_group(self, event: dict) -> None:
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
            self.output.write("\n".join(lines) + "\n")

        force = self.total_expected > 0 and self.completed >= self.total_expected
        self._write_progress(force=force)

        self._tests.pop(tid, None)
        self._pending_errors.pop(tid, None)

    def _on_done(self, event: dict) -> None:
        c = self.colors
        total = self.completed
        border = c.green if self.failed == 0 else c.red
        sep = f"{border}{'=' * 50}{c.reset}"
        self.output.write(
            f"\n\n{sep}\n"
            f"  {c.bold}{total} tests:{c.reset}"
            f" {c.green}{self.passed} passed{c.reset}"
            f", {c.yellow}{self.skipped} skipped{c.reset}"
            f", {c.red}{self.failed} failed{c.reset}\n"
            f"{sep}\n"
        )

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
        print(f"\nReport written to {filename}", file=self.output)

    # -- CI dependency noise filtering -----------------------------------------

    def _filter_dep_noise(self, line: str) -> bool:
        """Collapse verbose dependency-resolution output in CI mode. Returns True if handled."""
        if line.endswith("available)"):
            self._suppressed_deps += 1
            return True
        if line == "Got dependencies!":
            if self._suppressed_deps > 0:
                print(
                    f"Got dependencies! ({self._suppressed_deps} outdated dependencies hidden)",
                    file=self.output,
                )
                self._suppressed_deps = 0
            else:
                print(line, file=self.output)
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
            if self.ci:
                self.output.write(f"{c.green}Running... Passed: {self.passed}{c.reset}\n")
            else:
                self.output.write(f"\r{c.green}Running... Passed: {self.passed}{c.reset}{c.clear_eol}")
            self.output.flush()
            return

        completed = self.completed
        pct = min(completed * 100 // self.total_expected, 100)
        if self.ci:
            parts = [
                f"{c.bold}Running: {completed}/{self.total_expected} ({pct}%){c.reset}",
                f" | {c.green}Passed: {self.passed}{c.reset}",
            ]
        else:
            parts = [
                f"\r{c.bold}Running: {completed}/{self.total_expected} ({pct}%){c.reset}",
                f" | {c.green}Passed: {self.passed}{c.reset}",
            ]
        if self.skipped:
            parts.append(f" | {c.yellow}Skipped: {self.skipped}{c.reset}")
        if self.failed:
            parts.append(f" | {c.red}Failed: {self.failed}{c.reset}")
        if self.ci:
            self.output.write(f"{''.join(parts)}\n")
        else:
            self.output.write(f"{''.join(parts)}{c.clear_eol}")
        self.output.flush()
