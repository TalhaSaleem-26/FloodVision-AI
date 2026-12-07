import benchmarks from "./benchmarks.json";
export const research = benchmarks.models;
export const { regions, intervals } = benchmarks;

export const workflow = [
  ["SAR GeoTIFF input", "A two-band VV/VH radar raster with a coordinate reference system."],
  ["Secure upload", "An authorized workspace stages the input in private object storage."],
  ["Integrity verification", "The staged input is sealed and checked against its expected digest."],
  ["Asynchronous job dispatch", "The transactional outbox hands the queued analysis to Redis and Celery."],
  ["Scientific raster validation", "The worker checks the raster driver, bands, coordinate reference system, affine transform and processing bounds."],
  ["SAR preprocessing", "The pipeline normalizes inputs, preserves nodata and prepares overlapping tiles."],
  ["MobileNetV3 U-Net inference", "The existing worker computes surface-water probabilities and blends overlaps."],
  ["Geospatial analytics", "Requested products may include valid-pixel water coverage, estimated area and vector geometry."],
  ["Verified artifact publication", "Requested files are verified before the worker commits the result index."],
  ["Authorized result retrieval", "Workspace membership and permissions govern access to completed artifacts."],
] as const;

export const capabilities = [
  ["Map surface water", "Select a synthetic scene or bring a private VV/VH GeoTIFF. Run tiled inference in Studio or process several scenes as a batch.", "Analysis Studio", "/#/app/samples"],
  ["Inspect a prediction", "Compare radar bands and model outputs, sample canonical pixel values and measure distances on the map.", "GIS Explorer", "/#demo"],
  ["Compare two acquisitions", "Use aligned water masks to estimate newly predicted and receding water. Explore intersections with synthetic exposure references.", "Temporal change", "/#/app"],
  ["Follow a workspace", "Track real jobs, maintain watch zones, and review activity and notifications. Weather and scene discovery depend on upstream access.", "Monitoring", "/#/app"],
  ["Trace the evidence", "Compare four architectures and seven experiments. Examine how accuracy and inference latency change across models.", "Research Center", "/research"],
  ["Share a result", "Generate a scientific PDF, retrieve authorized artifacts, or ask the grounded Copilot to explain a workspace record.", "Reports and Copilot", "/#/app"],
] as const;
