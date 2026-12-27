import hashlib
import os

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin

from geohazard.cli import main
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


# --- GHI-02: output path safety -------------------------------------------


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def rasters(tmp_path):
    before = np.full((4, 4), -10.0)
    after = np.full((4, 4), -17.0)
    _write_tif(tmp_path / "before.tif", before)
    _write_tif(tmp_path / "after.tif", after)
    return tmp_path / "before.tif", tmp_path / "after.tif"


def _assert_rejected(before, after, out):
    hashes = (_sha(before), _sha(after))
    with pytest.raises(ValueError, match="same file as the"):
        detect_flood(before, after, out)
    assert (_sha(before), _sha(after)) == hashes


@pytest.mark.parametrize("which", [0, 1])
def test_output_same_path_as_input_is_rejected(rasters, which):
    _assert_rejected(*rasters, rasters[which])


@pytest.mark.parametrize("which", [0, 1])
def test_output_relative_equivalent_is_rejected(rasters, which, monkeypatch):
    (rasters[0].parent / "sub").mkdir()
    monkeypatch.chdir(rasters[0].parent)
    rel = ("./sub/../before.tif", "sub/../after.tif")[which]
    _assert_rejected(*rasters, rel)


def test_output_relative_vs_absolute_is_rejected(rasters, monkeypatch):
    monkeypatch.chdir(rasters[0].parent)
    hashes = (_sha(rasters[0]), _sha(rasters[1]))
    with pytest.raises(ValueError, match="same file as the 'before'"):
        detect_flood("before.tif", "after.tif", rasters[0])
    assert (_sha(rasters[0]), _sha(rasters[1])) == hashes


@pytest.mark.parametrize("which", [0, 1])
def test_output_symlink_to_input_is_rejected(rasters, which):
    link = rasters[0].parent / "link.tif"
    try:
        os.symlink(rasters[which], link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported here")
    _assert_rejected(*rasters, link)
    assert link.is_symlink()


def test_output_symlink_chain_is_rejected(rasters):
    d = rasters[0].parent
    try:
        os.symlink(rasters[0], d / "one.tif")
        os.symlink(d / "one.tif", d / "two.tif")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported here")
    _assert_rejected(*rasters, d / "two.tif")


def test_output_inside_symlinked_directory_is_rejected(rasters):
    d = rasters[0].parent
    try:
        os.symlink(d, d / "dirlink", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported here")
    _assert_rejected(*rasters, d / "dirlink" / "after.tif")


@pytest.mark.parametrize("which", [0, 1])
def test_output_hard_link_to_input_is_rejected(rasters, which):
    link = rasters[0].parent / "hard.tif"
    try:
        os.link(rasters[which], link)
    except (OSError, NotImplementedError, AttributeError):
        pytest.skip("hard links not supported here")
    _assert_rejected(*rasters, link)


def test_rejection_writes_nothing(rasters):
    d = rasters[0].parent
    before_listing = sorted(p.name for p in d.iterdir())
    with pytest.raises(ValueError):
        detect_flood(*rasters, rasters[0])
    assert sorted(p.name for p in d.iterdir()) == before_listing


def test_new_output_path_still_works(rasters):
    out = rasters[0].parent / "newdir" / "mask.tif"
    report = detect_flood(*rasters, out)
    assert out.exists() and report["flooded_pixels"] == 16


def test_existing_unrelated_output_is_still_overwritten(rasters):
    out = rasters[0].parent / "mask.tif"
    out.write_bytes(b"old")
    detect_flood(*rasters, out)
    assert out.read_bytes() != b"old"


def test_dangling_symlink_output_behaviour_is_unchanged(rasters):
    d = rasters[0].parent
    try:
        os.symlink(d / "target.tif", d / "dangling.tif")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported here")
    detect_flood(*rasters, d / "dangling.tif")
    assert (d / "target.tif").exists()


@pytest.mark.parametrize("which", [0, 1])
def test_cli_rejects_output_that_is_an_input(rasters, which, capsys):
    hashes = (_sha(rasters[0]), _sha(rasters[1]))
    code = main(["flood", str(rasters[0]), str(rasters[1]), "--out", str(rasters[which])])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("Error: Output path")
    assert "Traceback" not in captured.err
    assert (_sha(rasters[0]), _sha(rasters[1])) == hashes
