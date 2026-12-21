"""First flood-detection module: Sentinel-1 change detection.

Idea: calm open water reflects radar away from the satellite, so a
flooded pixel usually shows a sharp *drop* in backscatter (in dB)
compared with before the flood. Comparing a "before" and an "after"
Sentinel-1 image and flagging pixels whose backscatter dropped by at
least ``drop_threshold_db`` gives a first, rough flood-extent mask.

Honesty note (also in the project plan): this is an approximation, not
an exact diagnosis. Vegetation, urban areas, smooth bare ground and
permanent water can all mislead the signal, so every result must be
reported together with its method and limitations, and checked
against reference or field data where possible.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio

LIMITATIONS = (
    "Approximate flood extent from Sentinel-1 backscatter change. "
    "Vegetation, urban areas, smooth surfaces and permanent water can "
    "cause false positives/negatives. Validate against reference or "
    "field data before using for decisions."
)


def flood_mask(
    before_db: np.ndarray,
    after_db: np.ndarray,
    drop_threshold_db: float = 3.0,
) -> np.ndarray:
    """Boolean mask of pixels whose backscatter dropped sharply.

    ``before_db`` and ``after_db`` are same-shape arrays of backscatter
    in decibels. Pixels that are NaN in either image are never flagged.
    """
    before = np.asarray(before_db, dtype=float)
    after = np.asarray(after_db, dtype=float)
    if before.shape != after.shape:
        raise ValueError(
            f"Before/after shapes differ: {before.shape} vs {after.shape}. "
            "Clip both images to the same area and resolution first."
        )
    if drop_threshold_db <= 0:
        raise ValueError("drop_threshold_db must be positive (a drop in dB).")
    change = after - before
    return np.isfinite(change) & (change <= -drop_threshold_db)


def flood_area_km2(mask: np.ndarray, pixel_width_m: float, pixel_height_m: float) -> float:
    """Area covered by True pixels, in square kilometres."""
    pixel_km2 = abs(pixel_width_m * pixel_height_m) / 1_000_000
    return float(np.count_nonzero(mask)) * pixel_km2


def detect_flood(
    before_path: str | Path,
    after_path: str | Path,
    out_path: str | Path,
    drop_threshold_db: float = 3.0,
) -> dict:
    """Run change detection on two GeoTIFFs and write a flood mask.

    The output GeoTIFF has one band: 1 = likely flooded, 0 = not.
    Returns a small report dict (area, pixel counts, method,
    limitations) so callers can record how the result was made.
    """
    for p in (before_path, after_path):
        if not Path(p).exists():
            raise FileNotFoundError(f"No such file: {p}")

    with rasterio.open(before_path) as before_src, rasterio.open(after_path) as after_src:
        if (before_src.width, before_src.height) != (after_src.width, after_src.height):
            raise ValueError(
                "Before/after images have different sizes: "
                f"{before_src.width}x{before_src.height} vs "
                f"{after_src.width}x{after_src.height}. "
                "Clip both to the same area and resolution first."
            )
        before = before_src.read(1).astype(float)
        after = after_src.read(1).astype(float)
        for arr, src in ((before, before_src), (after, after_src)):
            if src.nodata is not None:
                arr[arr == src.nodata] = np.nan
        profile = before_src.profile.copy()
        resolution = before_src.res

    mask = flood_mask(before, after, drop_threshold_db)

    profile.update(count=1, dtype="uint8", nodata=0)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(mask.astype("uint8"), 1)

    return {
        "output": str(out_path),
        "flooded_pixels": int(np.count_nonzero(mask)),
        "total_pixels": int(mask.size),
        "flood_area_km2": round(flood_area_km2(mask, resolution[0], resolution[1]), 4),
        "method": (
            f"Sentinel-1 backscatter change detection, "
            f"drop >= {drop_threshold_db} dB"
        ),
        "limitations": LIMITATIONS,
    }
