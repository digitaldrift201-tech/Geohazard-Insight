import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from geohazard.flood_detection import detect_flood, flood_area_km2, flood_mask


def test_flood_mask_flags_sharp_drop_only():
    before = np.array([[-10.0, -10.0], [-10.0, np.nan]])
    after = np.array([[-16.0, -11.0], [-13.0, -20.0]])
    mask = flood_mask(before, after, drop_threshold_db=3.0)
    assert mask.tolist() == [[True, False], [True, False]]


def test_flood_mask_rejects_mismatched_shapes():
    with pytest.raises(ValueError):
        flood_mask(np.zeros((2, 2)), np.zeros((3, 3)))


def test_flood_area_km2():
    mask = np.array([[True, True], [False, True]])  # 3 pixels of 10m x 10m
    assert flood_area_km2(mask, 10, 10) == pytest.approx(0.0003)


def _write_tif(path, array):
    profile = dict(
        driver="GTiff", width=array.shape[1], height=array.shape[0], count=1,
        dtype="float32", crs="EPSG:32642",
        transform=from_origin(500000, 3800000, 10, 10),
    )
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(array.astype("float32"), 1)


def test_detect_flood_end_to_end(tmp_path):
    before = np.full((10, 10), -10.0)
    after = np.full((10, 10), -10.0)
    after[:5, :] = -17.0  # top half floods
    _write_tif(tmp_path / "before.tif", before)
    _write_tif(tmp_path / "after.tif", after)

    report = detect_flood(
        tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif"
    )
    assert report["flooded_pixels"] == 50
    assert report["flood_area_km2"] == pytest.approx(0.005)
    with rasterio.open(tmp_path / "mask.tif") as src:
        assert src.read(1).sum() == 50
        assert str(src.crs) == "EPSG:32642"
