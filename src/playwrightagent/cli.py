"""Command line entry point for Playwright Agent (the manifest's entry_point)."""

import sys

from playwrightagent.launcher import main as _launch


def main() -> None:
    sys.exit(_launch())


__all__ = ["main"]
