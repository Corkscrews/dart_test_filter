"""A clean, color-coded test output filter for dart test and flutter test."""

from dart_test_filter.filter import AnsiColors, TestFilter

__all__ = ["AnsiColors", "TestFilter", "main"]
__version__ = "0.1.1"


def main() -> None:
    """CLI entry point."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="dart-test-filter",
        description="Color-coded test output filter for dart test and flutter test.",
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
    args = parser.parse_args()

    tf = TestFilter(colors=AnsiColors.detect(), report=args.report, ci=args.ci)
    sys.exit(tf.run())
