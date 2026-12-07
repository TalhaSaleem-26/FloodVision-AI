from io import BytesIO

import pytest

rasterio = pytest.importorskip("rasterio")
np = pytest.importorskip("numpy")

from rasterio.io import MemoryFile
from rasterio.transform import from_bounds

from app.workers.raster_rendering import SIZE, SingleRaster, derive, render_tile, sample_pixel, tile_bounds


def test_canonical_probability_samples(tmp_path):
    path = tmp_path / "probability.tif"
    with rasterio.open(path, "w", driver="GTiff", width=2, height=1, count=1, dtype="float32",
                       crs="EPSG:4326", transform=from_bounds(67, 24, 69, 25, 2, 1), nodata=-999) as raster:
        raster.write(np.array([[0.375, -999]], dtype="float32"), 1)
    contents = path.read_bytes()
    opener = SingleRaster(len(contents), lambda: BytesIO(contents))
    with rasterio.open(path) as raster:
        expected = float(raster.read(1)[0, 0])
    assert sample_pixel(opener, "water_probability", 67.5, 24.5, 2) == {
        "state": "valid", "value": expected, "row": 0, "column": 0, "units": None,
    }
    assert sample_pixel(opener, "water_probability", 68.5, 24.5, 2) == {
        "state": "nodata", "row": 0, "column": 1,
    }
    assert sample_pixel(opener, "water_probability", 69.5, 24.5, 2) == {"state": "outside_coverage"}


@pytest.mark.parametrize("crs,bounds", [
    ("EPSG:3857", (100, 100, 9000, 9000)),
    ("EPSG:4326", (.001, .001, .08, .08)),
])
@pytest.mark.parametrize("layer,expected", [
    ("water_mask", (33, 199, 238)),
    ("water_probability", (134, 245, 225)),
    ("vv", (255, 255, 255)),
    ("vh", (0, 0, 0)),
])
def test_cog_rendering(crs, bounds, layer, expected, tmp_path):
    source, target = tmp_path / "source.tif", tmp_path / "layer.tif"
    sar = layer in {"vv", "vh"}
    with rasterio.open(source, "w", driver="GTiff", width=544, height=544,
                       count=2 if sar else 1, dtype="float32", nodata=-999,
                       crs=crs, transform=from_bounds(*bounds, 544, 544)) as dataset:
        for band in range(1, dataset.count + 1):
            samples = np.full((544, 544), (5 if band == 1 else -35) if sar else 1, dtype="float32")
            samples[:180] = -999
            dataset.write(samples, band)
        if sar:
            dataset.descriptions = ("VV", "VH")
    digest = source.read_bytes()
    extent = derive(source, target, layer, 1_000_000)
    assert source.read_bytes() == digest and extent[0] > 0
    with rasterio.open(target) as result:
        assert result.crs == rasterio.crs.CRS.from_string(crs)
        assert result.overviews(1)
        assert np.isnan(result.nodata)
    z, x, y = 12, 2048, 2047
    reads = []

    def reader():
        reads.append(True)
        return BytesIO(target.read_bytes())

    png = render_tile("layer.tif", layer, z, x, y, opener=SingleRaster(target.stat().st_size, reader))
    assert reads
    with MemoryFile(png) as file, file.open() as image:
        data = image.read()
        assert data.shape == (4, SIZE, SIZE)
        assert tuple(data[:3, 170, 100]) == expected
        assert data[3, 170, 100] == 255
        assert data[3, 25, 100] == 0
    with MemoryFile(render_tile(target, layer, z, 0, 0)) as file, file.open() as image:
        assert not image.read(4).any()


def test_tile_coordinate_bounds():
    with pytest.raises(ValueError):
        tile_bounds(3, 8, 0)
    with pytest.raises(ValueError):
        tile_bounds(23, 0, 0)
