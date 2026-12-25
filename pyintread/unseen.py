"""Privacy-safe structural scanner CLI for Intrepid Geophysics databases.

Usage:
    python -m pyintread.unseen <database_dir_or_root_folder>

Never prints filenames, paths, channel names, line numbers, coordinates, or values.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ._tracker import UnseenTracker
from .reader import read_intrepid


def _discover_databases(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    ds_dirs = sorted({p.parent for p in target.rglob("*") if p.is_file() and p.suffix.lower() == ".pd"})
    return ds_dirs


def scan_path(target: str | Path, tracker: UnseenTracker | None = None) -> UnseenTracker:
    """Scan one Intrepid database or recursively discover and scan all Intrepid databases under ``target``."""
    trk = tracker if tracker is not None else UnseenTracker()
    for ds_dir in _discover_databases(Path(target)):
        try:
            read_intrepid(ds_dir, tracker=trk)
        except Exception as exc:
            trk.record("parse_error", type(exc).__name__)
    return trk


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m pyintread.unseen",
        description="Privacy-safe structural anomaly scanner for Intrepid Geophysics databases.",
    )
    parser.add_argument("target", type=Path, help="Intrepid database directory or parent directory")
    args = parser.parse_args(argv)

    if not args.target.exists():
        print("Error: target path does not exist.", file=sys.stderr)
        return 2

    trk = scan_path(args.target)
    print(trk.format_report())
    return 0 if (trk.total_events == 0 and trk.total_remainder_bytes == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
