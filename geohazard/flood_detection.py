"""First flood-detection module: Sentinel-1 change detection.

This is a first-pass approximation based on a drop in radar backscatter.
It is not a validated flood product: vegetation, urban areas, smooth
bare ground and permanent water can produce false positives/negatives.
"""
from __future__ import annotations

import os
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
    """Return True where backscatter drops by at least the threshold."""
    before = np.asarray(before_db, dtype=float)
    after = np.asarray(after_db, dtype=float)
    if before.shape != after.shape:
        raise ValueError(
            f"Before/after shapes differ: {before.shape} vs {after.shape}. "
            "Clip both images to the same area and resolution first."
        )
    if not np.isfinite(drop_threshold_db) or drop_threshold_db <= 0:
        raise ValueError("drop_threshold_db must be a finite positive number.")
    change = after - before
    return np.isfinite(before) & np.isfinite(after) & (change <= -drop_threshold_db)


def flood_area_km2(mask: np.ndarray, pixel_width_m: float, pixel_height_m: float) -> float:
    """Area covered by True pixels, in square kilometres."""
    if not np.isfinite(pixel_width_m) or not np.isfinite(pixel_height_m):
        raise ValueError("Pixel dimensions must be finite.")
    if pixel_width_m <= 0 or pixel_height_m <= 0:
        raise ValueError("Pixel dimensions must be positive.")
    pixel_km2 = (pixel_width_m * pixel_height_m) / 1_000_000
    return float(np.count_nonzero(mask)) * pixel_km2


def _validate_aligned_projected_rasters(before_src, after_src) -> float:
    """Validate grid alignment and return pixel area in square metres."""
    if (before_src.width, before_src.height) != (after_src.width, after_src.height):
        raise ValueError(
            "Before/after images have different sizes: "
            f"{before_src.width}x{before_src.height} vs "
            f"{after_src.width}x{after_src.height}. "
            "Clip both to the same area and resolution first."
        )
    if before_src.crs is None or after_src.crs is None:
        raise ValueError("Both rasters must define a CRS.")
    if before_src.crs != after_src.crs:
        raise ValueError("Before/after rasters use different coordinate reference systems.")
    if before_src.transform != after_src.transform:
        raise ValueError(
            "Before/after rasters are not aligned (different affine transforms). "
            "Reproject and resample them to the same grid first."
        )
    crs = before_src.crs
    if not crs.is_projected:
        raise ValueError(
            "Area calculation requires a projected CRS with metre units; "
            "geographic coordinates in degrees are not supported."
        )
    unit_name, metres_per_unit = crs.linear_units_factor
    if not np.isclose(metres_per_unit, 1.0, rtol=0.0, atol=1e-9):
        raise ValueError(
            "Area calculation requires projected CRS axes measured in metres; "
            f"got '{unit_name}' ({metres_per_unit} m per unit)."
        )
    transform = before_src.transform
    pixel_area_m2 = abs(transform.a * transform.e - transform.b * transform.d)
    if not np.isfinite(pixel_area_m2) or pixel_area_m2 <= 0:
        raise ValueError("Raster transform has an invalid pixel area.")
    return float(pixel_area_m2)


def _ensure_output_is_not_input(out_path, before_path, after_path) -> None:
    """Refuse an output path that is the same file as either input.

    Compares file identity (``os.path.samefile``), which also catches
    symlinks, hard links and case-insensitive matches, and then resolved
    paths as a second check. Must run before anything is written or created.
    """
    out = Path(out_path)
    if not os.path.lexists(out):
        return  # a file that does not exist yet cannot be an input
    for label, src in (("before", before_path), ("after", after_path)):
        try:
            same = os.path.samefile(out, src)
        except OSError:  # e.g. dangling symlink: fall back to resolved paths
            same = False
        if same or out.resolve() == Path(src).resolve():
            raise ValueError(
                f"Output path {str(out_path)!r} is the same file as the "
                f"'{label}' input {str(src)!r}. Choose a different output path."
            )


def detect_flood(
    before_path: str | Path,
    after_path: str | Path,
    out_path: str | Path,
    drop_threshold_db: float = 3.0,
) -> dict:
    """Create a flood mask GeoTIFF (1=flood, 0=valid non-flood, 255=NoData).

    Both inputs must be aligned, projected GeoTIFFs in metre units. The
    report distinguishes valid and excluded pixels so NoData is not
    confused with valid non-flood observations.
    """
    for path in (before_path, after_path):
        if not Path(path).exists():
            raise FileNotFoundError(f"No such file: {path}")
    if not np.isfinite(drop_threshold_db) or drop_threshold_db <= 0:
        raise ValueError("drop_threshold_db must be a finite positive number.")
    _ensure_output_is_not_input(out_path, before_path, after_path)

    with rasterio.open(before_path) as before_src, rasterio.open(after_path) as after_src:
        pixel_area_m2 = _validate_aligned_projected_rasters(before_src, after_src)
        crs = before_src.crs
        warnings = [
            "Area is calculated from the projected raster grid. Metre-based CRS "
            "units do not guarantee low area distortion; confirm that the CRS "
            "is suitable for area measurement at the study location."
        ]
        if crs.to_epsg() == 3857:
            warnings.append(
                "EPSG:3857 (Web Mercator) is designed primarily for web mapping "
                "and can substantially distort area. Reproject to a suitable "
                "local or equal-area CRS before interpreting flood_area_km2."
            )
        before = before_src.read(1).astype(np.float64)
        after = after_src.read(1).astype(np.float64)
        valid = (
            (before_src.read_masks(1) > 0)
            & (after_src.read_masks(1) > 0)
            & np.isfinite(before)
            & np.isfinite(after)
        )
        profile = before_src.profile.copy()

    flood = flood_mask(before, after, drop_threshold_db) & valid
    output = np.full(flood.shape, 255, dtype=np.uint8)
    output[valid] = 0
    output[flood] = 1

    profile.update(count=1, dtype="uint8", nodata=255)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(output, 1)

    valid_pixels = int(np.count_nonzero(valid))
    flooded_pixels = int(np.count_nonzero(flood))
    excluded_pixels = int(flood.size - valid_pixels)
    flood_area = flooded_pixels * pixel_area_m2 / 1_000_000
    return {
        "output": str(out_path),
        "flooded_pixels": flooded_pixels,
        "valid_pixels": valid_pixels,
        "excluded_pixels": excluded_pixels,
        "total_pixels": int(flood.size),
        "flood_area_km2": round(float(flood_area), 6),
        "method": f"Sentinel-1 backscatter change detection, drop >= {drop_threshold_db} dB",
        "limitations": LIMITATIONS,
        "warnings": warnings,
    }
