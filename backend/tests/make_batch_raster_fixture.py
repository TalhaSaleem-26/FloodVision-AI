"""Generate a small synthetic SAR input for the browser integration test."""
import sys

import numpy as np
import rasterio
from rasterio.transform import from_origin


if __name__ == "__main__":
    data = np.stack([np.full((192, 192), -14, dtype="float32"), np.full((192, 192), -20, dtype="float32")])
    with rasterio.open(sys.argv[1], "w", driver="GTiff", width=192, height=192, count=2, dtype="float32",
                       crs="EPSG:4326", transform=from_origin(72, 33, .00015, .00015)) as raster:
        raster.descriptions = ("VV", "VH")
        raster.write(data)
