import base64
import json
import math
import sys

import rasterio
from rasterio.io import MemoryFile

data = json.load(sys.stdin)
longitude, latitude = data["coordinate"]


def reading(dataset, band):
    row, column = dataset.index(longitude, latitude)
    return row, column, float(dataset.read(band, masked=True)[row, column])


expected = {}
with rasterio.open(sys.argv[1]) as source:
    expected["vv"] = reading(source, 1)
    expected["vh"] = reading(source, 2)

for filename, encoded in data["canonical"].items():
    key = next((layer for layer in ("water_mask", "water_probability") if layer in filename), None)
    if key:
        with MemoryFile(base64.b64decode(encoded)) as memory, memory.open() as raster:
            expected[key] = reading(raster, 1)

assert set(expected) == {"vv", "vh", "water_mask", "water_probability"}, list(data["canonical"])
assert set(data["observed"]) == set(expected), list(data["observed"])
for key, (row, column, value) in expected.items():
    actual = data["observed"][key]
    assert actual["state"] == "valid", (key, actual)
    assert (actual["row"], actual["column"]) == (row, column), (key, actual)
    assert math.isclose(actual["value"], value, rel_tol=1e-7, abs_tol=1e-8), (key, actual, value)
    print(f"{key}: canonical value {value} at row {row}, column {column}")
