# Geospatial analytics

The pipeline carries the input CRS, affine transform, bounds and resolution into its analysis metadata. Raster outputs preserve source georeferencing. The area and vector paths require suitable WGS84 rasters. The area analyzer checks for north-up, unrotated grid geometry and supported geographic bounds. If a source fails these checks, validate any upstream reprojection before interpreting areas. [Metadata analyzer](../ml/src/floodvision/inference/geospatial.py) · [Area analyzer](../ml/src/floodvision/inference/area_analyzer.py)

The area analyzer computes WGS84 geodesic pixel area by row and weights water, dry and invalid classes separately. Reported water area share uses valid area as the denominator. Pixel coverage and area coverage represent different quantities. All-invalid input has no defined water coverage. Vectorization extracts water polygons using configurable four- or eight-neighbor connectivity. The geometry processor repairs polygonal geometry and attempts topology-preserving simplification with an area-change budget. The fidelity validator rasterizes geometry back to the source grid and checks water IoU, invalid-pixel encroachment and polygon overlap. If simplified geometry fails fidelity, the pipeline retains the original product and reports the fallback. [Vectorizer](../ml/src/floodvision/inference/vectorizer.py) · [Geometry processing](../ml/src/floodvision/inference/geometry_processor.py) · [Fidelity validation](../ml/src/floodvision/inference/geometry_fidelity.py)

## Analysis artifacts

| File | Contents |
| --- | --- |
| `water_mask.tif` | Int8 labels with `-1` as nodata |
| `water_probability.tif` | Float32 water probabilities with NaN as nodata |
| `water_regions_original.geojson` | Original water polygons in longitude/latitude coordinates |
| `water_regions_simplified.geojson` | Processed polygons when the selected geometry passes fidelity checks |
| `analysis_report.json` | Model details, metadata, statistics, timings, warnings, and available GIS artifact entries |
| `manifest.json` | Published-member inventory with SHA-256 and byte sizes |

Raster and vector files depend on enabled operations and validation outcomes. WGS84 GeoJSON contains vector properties including region IDs and area. The local publication step stages files beside the requested destination, verifies registered files and renames the staging directory into place. An error before publication triggers staging cleanup. Existing output directories are rejected. The manifest lists the analysis report and GIS artifacts and excludes itself. The returned `PipelineResult` includes both the report and manifest. [Raster exporter](../ml/src/floodvision/inference/raster_exporter.py) · [Vector exporter](../ml/src/floodvision/inference/vector_exporter.py) · [Artifact manager](../ml/src/floodvision/inference/artifact_manager.py) · [Validation evidence](../research/experiment-results/geospatial/geospatial_validation_report.json)

## Detailed workflow

### Geospatial processing and publication

```mermaid
flowchart TD
    A["Mask, probabilities and raster metadata"] --> B["Geodesic area by row"]
    A --> C["Write selected georeferenced rasters"]
    A --> D["Extract water polygons and validate original fidelity"]
    D --> E["Process geometry and check processed fidelity"]
    E --> F["Keep original and publish processed geometry only if valid"]
    B --> G["Verify staged files and publish directory"]
    C --> G
    F --> G
```

*Figure A10. Original vector fidelity must pass. Failed simplified fidelity retains the original vector output.* [Source](../ml/src/floodvision/inference/pipeline.py)

## Visual evidence

> **Figure G01 placeholder — redistribution clearance pending.** Water mask and vector polygons. Saved output, cell index 30.

*Figure G01. Saved output, cell index 30. The raster mask and extracted water polygons show the raster-to-vector conversion.* [Source](../ml/notebooks/13_geospatial_analytics_validation.ipynb)

> **Figure G02 placeholder — redistribution clearance pending.** Original and processed polygons. Saved output, cell index 39.

*Figure G02. Saved output, cell index 39. Geometry before and after processing is shown at map scale. Evaluate fidelity with the numeric reconstruction checks.* [Source](../ml/notebooks/13_geospatial_analytics_validation.ipynb)
