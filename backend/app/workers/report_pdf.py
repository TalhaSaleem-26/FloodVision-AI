from datetime import UTC
from io import BytesIO
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from xml.sax.saxutils import escape

import numpy as np
import rasterio
from PIL import Image as PILImage
from rasterio.enums import Resampling
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.reports import ReportDocument

NAVY = colors.HexColor("#11243b")
TEAL = colors.HexColor("#167976")
MUTED = colors.HexColor("#40556b")
PALE = colors.HexColor("#edf3f8")
PALETTE = ((33, 147, 174), (70, 84, 109), (216, 222, 231))
TEXT = ParagraphStyle("text", fontName="Helvetica", fontSize=9.5, leading=13.2, textColor=NAVY, splitLongWords=True)
SMALL = ParagraphStyle("small", parent=TEXT, fontSize=8, leading=11, textColor=MUTED)
LABEL = ParagraphStyle("label", parent=TEXT, fontName="Helvetica-Bold")
TITLE = ParagraphStyle("title", parent=LABEL, fontSize=23, leading=28, spaceAfter=8)
SECTION = ParagraphStyle("section", parent=LABEL, fontSize=13, leading=18, spaceBefore=10, spaceAfter=6,
                         textColor=TEAL, keepWithNext=True)


def text(value, style=TEXT):
    if value is None:
        value = "Unavailable"
    # Keep unsupported standard-font characters visible as escaped code points.
    value = str(value).encode("cp1252", errors="backslashreplace").decode("cp1252")
    return Paragraph(escape(value), style)


def value(summary, group, key):
    nested = summary.get(group)
    item = nested.get(key) if isinstance(nested, dict) else None
    if isinstance(item, (int, float)) and not isinstance(item, bool) and isfinite(item):
        return item
    return item[:120] if isinstance(item, str) else None


def quantity(summary, group, key, unit=""):
    item = value(summary, group, key)
    if not isinstance(item, (int, float)):
        return None
    return (f"{item:,}" if isinstance(item, int) else f"{item:,.5g}") + unit


def table(rows, widths):
    result = Table([[text(label, LABEL), text(content)] for label, content in rows], colWidths=widths, hAlign="LEFT")
    result.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [PALE, colors.white]),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return result


def mask_png(storage, mask, limits):
    with TemporaryDirectory(prefix="fv-report-") as temporary:
        path = Path(temporary) / "mask.tif"
        storage.download_verified(mask.key, path, mask.size_bytes, mask.sha256, monotonic() + 8,
                                  min(limits.max_bytes, 24 * 1024**2))
        with rasterio.Env(GDAL_CACHEMAX=24_000_000, GDAL_NUM_THREADS="1", GDAL_PAM_ENABLED="NO"):
            with rasterio.open(path, driver="GTiff") as raster:
                if raster.count != 1 or raster.width * raster.height > limits.max_pixels or raster.crs is None:
                    raise ValueError("unsupported_mask")
                ratio = min(1, 560 / raster.width, 420 / raster.height)
                width, height = max(1, round(raster.width * ratio)), max(1, round(raster.height * ratio))
                sampled = raster.read(1, out_shape=(height, width), masked=True, resampling=Resampling.nearest)
    values = sampled.data
    valid = ~np.ma.getmaskarray(sampled)
    if np.any(valid & (values != 0) & (values != 1)):
        raise ValueError("unsupported_mask_values")
    rgb = np.full((height, width, 3), PALETTE[2], dtype=np.uint8)
    rgb[valid & (values == 0)] = PALETTE[1]
    rgb[valid & (values == 1)] = PALETTE[0]
    png = BytesIO()
    PILImage.fromarray(rgb, "RGB").save(png, format="PNG")
    return png.getvalue(), width, height


def build_pdf(report: ReportDocument, preview=None):
    summary = report.measurements
    bounds = summary.get("geospatial_metadata", {})
    bounds = bounds.get("bounds", {}) if isinstance(bounds, dict) else {}
    extent = [bounds.get(key) for key in ("left", "bottom", "right", "top")] if isinstance(bounds, dict) else []
    extent_text = " / ".join(f"{entry:.7g}" for entry in extent) if len(extent) == 4 and all(
        isinstance(entry, (int, float)) and isfinite(entry) for entry in extent
    ) else None
    body = [
        text("Surface-water analysis", TITLE),
        text("Research prototype  |  SAR segmentation", SMALL),
        text("Analysis record", SECTION),
        table([
            ("Analysis ID", report.analysis_id), ("Source file", report.source_filename),
            ("Analysis completed (UTC)", report.analysis_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")),
            ("Model", value(summary, "model_provenance", "model_name")), ("Model version", report.model_version),
            ("Threshold", quantity(summary, "model", "threshold")),
            ("Source CRS", value(summary, "geospatial_metadata", "crs")),
            ("Raster width / height", " / ".join([quantity(summary, "geospatial_metadata", "width", " px") or "Unavailable",
                                                 quantity(summary, "geospatial_metadata", "height", " px") or "Unavailable"])),
            ("Extent W / S / E / N", extent_text),
        ], (146, 352)),
        text("Scientific measurements", SECTION),
        table([
            ("Predicted water coverage", quantity(summary, "statistics", "water_coverage", "%")),
            ("Estimated mapped area", quantity(summary, "area_analytics", "water_area_km2", " km²")),
            ("Valid / invalid pixels", " / ".join([quantity(summary, "statistics", "valid_pixels") or "Unavailable",
                                                 quantity(summary, "statistics", "invalid_pixels") or "Unavailable"])),
            ("Predicted water regions", quantity(summary, "vectorization", "region_count")),
        ], (146, 352)),
        text("Predicted surface-water mask", SECTION),
    ]
    if preview is None:
        body.append(text("The canonical mask was unavailable for visualization in this report."))
    else:
        png, width, height = preview
        scale = min(480 / width, 218 / height)
        image = Image(BytesIO(png), width * scale, height * scale, hAlign="LEFT")
        body.extend([image, Spacer(1, 5), text("Cyan · predicted water   |   Slate · other valid pixels   |   Light grey · nodata", SMALL),
                     text("Visualization uses nearest-neighbor sampling from the verified canonical mask.", SMALL)])
    body.extend([
        PageBreak(), text("Processing and integrity", TITLE),
        text("Processing timings", SECTION),
        table([
            ("Model inference", quantity(summary, "timing", "inference_ms", " ms")),
            ("Worker pipeline", quantity(summary, "worker_timing", "pipeline_ms", " ms")),
            ("Elapsed since admission", quantity(summary, "worker_timing", "elapsed_since_admission_ms", " ms")),
        ], (146, 352)),
        text("Data quality", SECTION),
    ])
    warnings = summary.get("warnings")
    if isinstance(warnings, list) and any(isinstance(item, str) for item in warnings):
        body.extend(text(item[:240], SMALL) for item in warnings[:8] if isinstance(item, str))
        if len(warnings) > 8 or any(isinstance(item, str) and len(item) > 240 for item in warnings):
            body.append(text("The analysis summary contains the full warning record.", SMALL))
    else:
        body.append(text("The analysis record contains no processing warnings.", SMALL))
    body.extend([
        text("Scientific limits", SECTION),
        text("Predicted water may include permanent water. Establish new inundation with independent or temporal evidence. "
             "This research prototype is unsuitable as the sole basis for emergency or safety-critical decisions."),
        text("Artifact integrity", SECTION), text("Verified input SHA-256", LABEL), text(report.source_sha256, SMALL), Spacer(1, 5),
    ])
    if not report.artifacts:
        body.append(text("No canonical artifact records were available."))
    for artifact in report.artifacts:
        body.extend([text(f"{artifact.filename} · {artifact.size_bytes:,} bytes", LABEL), text(artifact.sha256, SMALL)])

    def frame(canvas, document):
        width, height = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 36, width, 36, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(42, height - 23, "FloodVision-AI")
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(42, 26, f"Report {report.report_id}")
        canvas.drawRightString(width - 42, 26, f"Page {document.page}")

    target = BytesIO()
    document = SimpleDocTemplate(target, pagesize=A4, leftMargin=42, rightMargin=42, topMargin=52,
                                 bottomMargin=42, title="FloodVision-AI Surface-water analysis",
                                 author="FloodVision-AI", invariant=1, pageCompression=1)
    document.build(body, onFirstPage=frame, onLaterPages=frame)
    return target.getvalue()
