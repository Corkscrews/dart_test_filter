"""A clean, color-coded test output filter for dart test and flutter test."""

from dart_test_filter.filter import AnsiColors, TestFilter

__all__ = ["AnsiColors", "TestFilter", "main"]
__version__ = "0.2.1"


def main() -> None:
    """CLI entry point."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="dart-test-filter",
        description=(
            "Color-coded test output filter for dart/flutter unit tests "
            "and UI integration tests ([uitest] protocol)."
        ),
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Write all errors and warnings to a timestamped .log file.",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="CI-friendly output: suppress live progress, print only failures and summary.",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help=(
            "UI integration-test mode: parse [uitest] protocol lines and suppress "
            "drive/app noise. Also auto-enabled when the first [uitest] line is seen."
        ),
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help=(
            "Show all non-protocol log lines (disable noise suppression in UI / JSON mode)."
        ),
    )
    parser.add_argument(
        "--unicode",
        action="store_true",
        help=(
            "Use Unicode symbols (emoji) and pass through non-ASCII text "
            "(may trigger IDE terminal decode noise during very long runs)."
        ),
    )
    args = parser.parse_args()

    tf = TestFilter(
        colors=AnsiColors.detect(),
        report=args.report,
        ci=args.ci,
        ui=args.ui,
        show_all=args.all,
        ascii_safe=not args.unicode,
    )
    sys.exit(tf.run())
