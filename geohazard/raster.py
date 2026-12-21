"""Reading basic information from raster files (GeoTIFF and friends)."""

from __future__ import annotations

from pathlib import Path

import rasterio


def raster_info(path: str | Path) -> dict:
    """Return the key facts about a raster file.

    Raises a clear ``FileNotFoundError`` if the file does not exist and
    ``ValueError`` if it exists but cannot be read as a raster.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"No such file: {path}")
    try:
        with rasterio.open(path) as src:
            return {
                "path": str(path),
                "width": src.width,
                "height": src.height,
                "bands": src.count,
                "crs": str(src.crs) if src.crs else None,
                "resolution": tuple(src.res),
                "bounds": tuple(src.bounds),
                "dtype": src.dtypes[0] if src.dtypes else None,
                "nodata": src.nodata,
            }
    except rasterio.errors.RasterioIOError as exc:
        raise ValueError(f"Could not read {path} as a raster: {exc}") from exc
