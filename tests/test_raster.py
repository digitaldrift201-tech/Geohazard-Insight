import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from geohazard.raster import raster_info


def test_raster_info(tmp_path):
    path = tmp_path / "sample.tif"
    profile = dict(
        driver="GTiff", width=4, height=3, count=1, dtype="float32",
        crs="EPSG:32642", transform=from_origin(500000, 3800000, 10, 10),
    )
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.zeros((3, 4), dtype="float32"), 1)

    info = raster_info(path)
    assert info["width"] == 4
    assert info["height"] == 3
    assert info["crs"] == "EPSG:32642"
    assert info["resolution"] == (10.0, 10.0)


def test_raster_info_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        raster_info(tmp_path / "nope.tif")
