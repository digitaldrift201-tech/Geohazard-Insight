import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin

from geohazard.flood_detection import detect_flood, flood_area_km2, flood_mask


def test_flood_mask_flags_sharp_drop_only():
    before = np.array([[-10.0, -10.0], [-10.0, np.nan]])
    after = np.array([[-16.0, -11.0], [-13.0, -20.0]])
    mask = flood_mask(before, after, drop_threshold_db=3.0)
    assert mask.tolist() == [[True, False], [True, False]]


def test_flood_mask_rejects_mismatched_shapes():
    with pytest.raises(ValueError):
        flood_mask(np.zeros((2, 2)), np.zeros((3, 3)))


@pytest.mark.parametrize("threshold", [0, -1, np.nan, np.inf])
def test_flood_mask_rejects_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        flood_mask(np.zeros((1, 1)), np.zeros((1, 1)), threshold)


def test_flood_area_km2():
    mask = np.array([[True, True], [False, True]])
    assert flood_area_km2(mask, 10, 10) == pytest.approx(0.0003)


def test_flood_area_rejects_invalid_pixel_dimensions():
    with pytest.raises(ValueError):
        flood_area_km2(np.ones((1, 1), dtype=bool), 0, 10)


def _write_tif(path, array, *, crs="EPSG:32642", transform=None, nodata=None):
    profile = dict(
        driver="GTiff", width=array.shape[1], height=array.shape[0], count=1,
        dtype="float32", crs=crs,
        transform=transform or from_origin(500000, 3800000, 10, 10),
        nodata=nodata,
    )
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(array.astype("float32"), 1)


def test_detect_flood_end_to_end(tmp_path):
    before = np.full((10, 10), -10.0)
    after = np.full((10, 10), -10.0)
    after[:5, :] = -17.0
    _write_tif(tmp_path / "before.tif", before)
    _write_tif(tmp_path / "after.tif", after)

    report = detect_flood(
        tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif"
    )
    assert report["flooded_pixels"] == 50
    assert report["valid_pixels"] == 100
    assert report["excluded_pixels"] == 0
    assert report["flood_area_km2"] == pytest.approx(0.005)
    assert any(
        "Metre-based CRS units do not guarantee low area distortion" in warning
        for warning in report["warnings"]
    )
    with rasterio.open(tmp_path / "mask.tif") as src:
        result = src.read(1)
        assert np.count_nonzero(result == 1) == 50
        assert np.count_nonzero(result == 0) == 50
        assert src.nodata == 255
        assert str(src.crs) == "EPSG:32642"


def test_detect_flood_preserves_nodata_as_255(tmp_path):
    before = np.full((2, 2), -10.0)
    after = np.full((2, 2), -16.0)
    before[0, 0] = -9999
    _write_tif(tmp_path / "before.tif", before, nodata=-9999)
    _write_tif(tmp_path / "after.tif", after, nodata=-9999)

    report = detect_flood(
        tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif"
    )
    with rasterio.open(tmp_path / "mask.tif") as src:
        result = src.read(1)
        assert result[0, 0] == 255
        assert np.all(result[1:, :] == 1)
    assert report["flooded_pixels"] == 3
    assert report["valid_pixels"] == 3
    assert report["excluded_pixels"] == 1


def test_detect_flood_rejects_transform_mismatch(tmp_path):
    data = np.full((2, 2), -10.0)
    _write_tif(tmp_path / "before.tif", data)
    _write_tif(
        tmp_path / "after.tif", data,
        transform=from_origin(500010, 3800000, 10, 10),
    )
    with pytest.raises(ValueError, match="not aligned"):
        detect_flood(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif")


def test_detect_flood_rejects_crs_mismatch(tmp_path):
    data = np.full((2, 2), -10.0)
    _write_tif(tmp_path / "before.tif", data, crs="EPSG:32642")
    _write_tif(tmp_path / "after.tif", data, crs="EPSG:32643")
    with pytest.raises(ValueError, match="different coordinate"):
        detect_flood(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif")


def test_detect_flood_rejects_geographic_crs_for_area(tmp_path):
    data = np.full((2, 2), -10.0)
    _write_tif(
        tmp_path / "before.tif", data, crs="EPSG:4326",
        transform=from_origin(69.0, 34.0, 0.0001, 0.0001),
    )
    _write_tif(
        tmp_path / "after.tif", data, crs="EPSG:4326",
        transform=from_origin(69.0, 34.0, 0.0001, 0.0001),
    )
    with pytest.raises(ValueError, match="projected CRS"):
        detect_flood(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif")


@pytest.mark.parametrize(
    "crs",
    [
        "EPSG:2227",  # US survey foot
        "+proj=utm +zone=42 +datum=WGS84 +units=ft +type=crs",  # international foot
        "+proj=utm +zone=42 +datum=WGS84 +units=km +type=crs",
    ],
)
def test_detect_flood_rejects_non_metre_projected_crs(tmp_path, crs):
    data = np.full((2, 2), -10.0)
    _write_tif(tmp_path / "before.tif", data, crs=crs)
    _write_tif(tmp_path / "after.tif", data, crs=crs)
    with pytest.raises(ValueError, match="measured in metres"):
        detect_flood(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif")
    assert not (tmp_path / "mask.tif").exists()


def test_detect_flood_warns_for_web_mercator_without_rejecting_it(tmp_path):
    before = np.full((2, 2), -10.0)
    after = before - 7.0
    _write_tif(tmp_path / "before.tif", before, crs="EPSG:3857")
    _write_tif(tmp_path / "after.tif", after, crs="EPSG:3857")

    report = detect_flood(
        tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif"
    )

    assert report["flood_area_km2"] == pytest.approx(0.0004)
    assert any("EPSG:3857 (Web Mercator)" in warning for warning in report["warnings"])


def test_rotated_grid_pixel_area_uses_affine_determinant(tmp_path):
    data = np.full((2, 2), -10.0)
    rotated = Affine(10, 2, 500000, 1, -10, 3800000)
    _write_tif(tmp_path / "before.tif", data, transform=rotated)
    _write_tif(tmp_path / "after.tif", data - 7.0, transform=rotated)
    report = detect_flood(
        tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "mask.tif"
    )
    # |10 * -10 - 2 * 1| = 102 m² per pixel; four pixels = 408 m².
    assert report["flood_area_km2"] == pytest.approx(0.000408)
