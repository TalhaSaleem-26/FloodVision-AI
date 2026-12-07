import pytest

rasterio = pytest.importorskip("rasterio")
np = pytest.importorskip("numpy")

from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from app.workers.temporal import Incompatible, cell_areas, compare


def fixture(memory, values, west=0, resolution=.001, crs="EPSG:4326", north=.002):
    values = np.asarray(values, dtype=np.int8)
    dataset = memory.open(driver="GTiff", count=1, crs=crs, nodata=-1, dtype="int8",
                          transform=from_origin(west, north, resolution, resolution),
                          width=values.shape[1], height=values.shape[0])
    dataset.write(values, 1)
    return dataset


def test_classes_area_exposure_and_export():
    with MemoryFile() as a, MemoryFile() as b:
        with fixture(a, [[0, 1, -1], [1, 0, 0]]) as before, fixture(b, [[1, 0, 1], [1, 0, 1]]) as after:
            result = compare(before, after, fixtures=True)
            export = compare(before, after, export=True)
            identical = compare(before, before)
    assert result.counts == dict(persistent_non_water=1, newly_predicted_water=2, receding_predicted_water=1,
                                 persistent_predicted_water=1, invalid=1)
    assert result.area_m2["comparable_valid"] == pytest.approx(5 * 12309.07208, rel=1e-7)
    for name, count in (
        ("persistent_non_water", 1),
        ("newly_predicted_water", 2),
        ("receding_predicted_water", 1),
        ("persistent_predicted_water", 1),
    ):
        assert result.area_m2[name] == pytest.approx(count * 12309.07208, rel=1e-7)
    assert result.area_m2["net_predicted_water_change"] == pytest.approx(12309.07208, rel=1e-7)
    assert identical.counts["newly_predicted_water"] == identical.counts["receding_predicted_water"] == 0
    assert result.exposure.buildings_intersected == 2
    assert result.exposure.road_intersected_m == pytest.approx(111.31949, rel=1e-6)
    assert result.exposure.agricultural_intersected_m2 == pytest.approx(12309.07208, rel=1e-7)
    assert result.exposure.estimated_population == pytest.approx(100 / 3)
    assert sum(result.exposure.administrative_intersected_m2.values()) == pytest.approx(2 * 12309.07208)
    with MemoryFile(export) as memory, memory.open() as raster:
        assert raster.nodata == 255 and raster.crs.to_epsg() == 4326
        assert raster.transform == from_origin(0, .002, .001, .001)
        assert raster.read(1).tolist() == [[1, 2, 255], [3, 0, 1]]
    equator, high_latitude = (cell_areas(from_origin(0, latitude, .001, .001), 1)[0] for latitude in (.001, 60))
    assert high_latitude < .51 * equator


@pytest.mark.parametrize(("parameters", "message"), [
    ({"west": .0005}, "fractional"),
    ({"west": .010}, "no geographic overlap"),
    ({"resolution": .0005}, "different spatial resolutions"),
    ({"crs": "EPSG:3857"}, "WGS84"),
])
def test_incompatible_grids(parameters, message):
    with MemoryFile() as a, MemoryFile() as b:
        with fixture(a, [[0, 1]]) as before, fixture(b, [[0, 0]], **parameters) as after:
            with pytest.raises(Incompatible, match=message):
                compare(before, after)


def test_partial_native_alignment_and_no_valid_overlap():
    with MemoryFile() as a, MemoryFile() as b, MemoryFile() as c:
        with fixture(a, [[0, 1, 0]]) as before, fixture(b, [[0, 1, 1]], west=.001) as after:
            result = compare(before, after)
            assert result.bounds == pytest.approx((.001, .001, .003, .002))
            assert result.width == 2 and result.counts["receding_predicted_water"] == result.counts["newly_predicted_water"] == 1
            with fixture(c, [[-1, -1]], west=.001) as invalid:
                with pytest.raises(Incompatible, match="no common valid"):
                    compare(before, invalid)
