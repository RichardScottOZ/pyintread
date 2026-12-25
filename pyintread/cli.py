"""Command-line interface for ``pyintread`` (inspect and convert Intrepid databases)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .exporters import export_csv, export_geoh5, export_geojson, export_parquet
from .reader import read_intrepid


def _cmd_info(args: argparse.Namespace) -> int:
    db = read_intrepid(args.path)
    print(f"Database : {db.name} ({db.data_type})")
    if db.version:
        print(f"Version  : {db.version}")
    print(f"Lines    : {db.n_lines:,} | Samples : {db.n_samples:,} | Channels : {len(db.channels)}")
    if db.aliases:
        print(f"Aliases  : {db.aliases}")
    if db.crs_info:
        print(f"CRS      : {db.crs_info}")
    print("\nChannels:")
    for cname, m in db.channels.items():
        grp = " [GroupBy/line]" if m.is_groupby else ""
        alias = f" alias={m.alias}" if m.alias else ""
        print(
            f"  {cname:22s} {m.cell_type:18s} ({m.byte_order}) "
            f"bands={m.n_bands:2d} w={m.byte_width:2d}B recs={m.n_records:9,d} rem={m.eof_remainder_bytes}B{grp}{alias}"
        )
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    db = read_intrepid(args.input)
    out = Path(args.output)
    ext = out.suffix.lower()
    if ext == ".csv":
        export_csv(db, out, channels=args.channels, limit=args.limit)
    elif ext == ".parquet":
        export_parquet(db, out, channels=args.channels, limit=args.limit)
    elif ext == ".geojson":
        export_geojson(db, out, x_channel=args.x, y_channel=args.y, decimate=args.decimate)
    elif ext == ".geoh5":
        export_geoh5(db, out, x_channel=args.x, y_channel=args.y, z_channel=args.z, channels=args.channels, limit=args.limit)
    else:
        print(f"Unsupported output extension {ext!r} (expected .csv, .parquet, .geojson, .geoh5)", file=sys.stderr)
        return 2
    print(f"Wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pyintread",
        description="Clean-room reader & open-format exporter for Intrepid Geophysics databases.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info", help="Summarize an Intrepid database directory or ..DIR marker.")
    p_info.add_argument("path", type=Path, help="Intrepid database directory, ..DIR marker, or .isi file")
    p_info.set_defaults(func=_cmd_info)

    p_conv = sub.add_parser("convert", help="Convert an Intrepid database to CSV, Parquet, GeoJSON, or GeoH5.")
    p_conv.add_argument("input", type=Path, help="Intrepid database directory or ..DIR marker")
    p_conv.add_argument("-o", "--output", type=Path, required=True, help="Output file (.csv, .parquet, .geojson, .geoh5)")
    p_conv.add_argument("--channels", nargs="+", default=None, help="Subset of channel names to export")
    p_conv.add_argument("--x", default=None, help="Override X coordinate channel name")
    p_conv.add_argument("--y", default=None, help="Override Y coordinate channel name")
    p_conv.add_argument("--z", default=None, help="Optional Z elevation channel name (for .geoh5)")
    p_conv.add_argument("--limit", type=int, default=None, help="Optional max sample rows")
    p_conv.add_argument("--decimate", type=int, default=1, help="Vertex decimation stride for GeoJSON flight lines")
    p_conv.set_defaults(func=_cmd_convert)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
