"""Create small SYNTHETIC before/after GeoTIFFs to try the toolkit.

These are not real Sentinel-1 data — they only imitate its shape:
backscatter in dB, 10 m pixels, where a "river" strip drops sharply
in the after image. Run:

    python examples/make_sample.py
    geohazard info sample_data/before.tif
    geohazard flood sample_data/before.tif sample_data/after.tif --out flood_mask.tif
"""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

rng = np.random.default_rng(42)
before = rng.normal(-11, 1.5, (100, 100))  # land, ~-11 dB
after = before + rng.normal(0, 0.5, (100, 100))
after[40:60, :] = rng.normal(-19, 1.0, (20, 100))  # flooded strip, ~-19 dB

out = Path("sample_data")
out.mkdir(exist_ok=True)
profile = dict(
    driver="GTiff", width=100, height=100, count=1, dtype="float32",
    crs="EPSG:32642",  # UTM 42N — covers much of Afghanistan
    transform=from_origin(500000, 3800000, 10, 10),
)
for name, arr in (("before.tif", before), ("after.tif", after)):
    with rasterio.open(out / name, "w", **profile) as dst:
        dst.write(arr.astype("float32"), 1)
print("Wrote sample_data/before.tif and sample_data/after.tif (synthetic).")
