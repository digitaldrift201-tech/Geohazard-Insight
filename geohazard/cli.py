"""Command-line interface: ``geohazard info`` and ``geohazard flood``."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .flood_detection import detect_flood
from .raster import raster_info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="geohazard",
        description="GeoHazard Insight — satellite-based flood mapping toolkit.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Print dimensions, CRS and resolution of a raster.")
    p_info.add_argument("file")

    p_flood = sub.add_parser(
        "flood", help="Detect likely flooded pixels from before/after Sentinel-1 GeoTIFFs (dB)."
    )
    p_flood.add_argument("before")
    p_flood.add_argument("after")
    p_flood.add_argument("--out", default="flood_mask.tif", help="Output mask GeoTIFF.")
    p_flood.add_argument(
        "--threshold", type=float, default=3.0,
        help="Backscatter drop in dB that counts as flooding (default 3).",
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "info":
            print(json.dumps(raster_info(args.file), indent=2))
        elif args.command == "flood":
            report = detect_flood(args.before, args.after, args.out, args.threshold)
            print(json.dumps(report, indent=2))
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
