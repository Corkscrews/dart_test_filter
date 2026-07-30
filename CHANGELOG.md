# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-07-30

### Added

- ASCII-safe output by default to avoid multi-byte UTF-8 and large `\r` scrollback confusing IDE terminal capture during long runs.
- `--unicode` flag to restore emoji symbols, carriage-return progress, and raw Unicode in printed test output.
- Suppression of non-JSON stderr noise after the JSON reporter stream starts (use `--all` to show everything).

### Changed

- UI step markers use ASCII by default (`[ok]`, `->`, `[i]` instead of ✅, →, ℹ).
- Progress updates use newline-based lines by default instead of `\r` overwrites.

## [0.2.0] - 2026-07-17

### Added

- UI integration-test mode (`--ui`) for `flutter drive` logs using the `[uitest]` protocol.
- Auto-detection of UI mode when the first `[uitest]` line appears.
- `--all` flag to show raw drive/app log lines alongside filtered UI progress.
- Stripping of `flutter: ` prefixes from drive output.
- Capture and display of Flutter `EXCEPTION CAUGHT` blocks in filtered UI mode.
- `[uitest] note` lines always printed even when noise is suppressed.

## [0.1.2] - 2026-03-12

### Added

- Collapse of verbose outdated-dependency lines in `--ci` mode into a single summary line.

## [0.1.1] - 2026-03-12

### Added

- `--ci` flag for CI-friendly output: no live progress bar, failures and summary only.
- MIT License.
- `pipx` install instructions in the README.

## [0.1.0] - 2026-03-12

### Added

- Initial release.
- JSON reporter filter for `dart test` and `flutter test`.
- Live progress line with completed/total count, percentage, and pass/skip/fail counts.
- Inline failure details with error messages and stack traces.
- Final summary banner.
- `--report` flag to write errors and skips to a timestamped log file.
- ANSI color support with auto-detection (including Windows console setup).
- Exit code `1` when any test fails.

[0.2.1]: https://github.com/Corkscrews/dart_test_filter/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Corkscrews/dart_test_filter/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/Corkscrews/dart_test_filter/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Corkscrews/dart_test_filter/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Corkscrews/dart_test_filter/releases/tag/v0.1.0
