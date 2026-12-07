"""Package the reviewed local Chromium captures and a smaller portfolio selection."""
import csv
import io
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[2]
CAPTURES = ROOT / "docs/assets/phase46/closure"
OUTPUT = ROOT / "exports/phase46"
PUBLIC = CAPTURES / "product-final/public"
WORKSPACE = CAPTURES / "product-final/workspace"
SAMPLE = CAPTURES / "catalog-portfolio"
GIS = CAPTURES / "catalog-live"

entries = {}


def add(group, source, route, theme, state, viewport=None):
    with Image.open(source) as image:
        pixels = f"{image.width} × {image.height}"
        width = image.width
    filename = f"{group}/{source.name}"
    entries[filename] = (source, [filename, route, viewport or f"{width}px wide", pixels, theme, state])
    return filename


for path in sorted(PUBLIC.glob("*.png")):
    name = path.stem
    route = next(("/" + item for item in ("research", "methodology", "about") if name.startswith(item)), "/")
    theme = "Dark" if "dark" in name or name in {"demonstration", "interactive-earth"} else "Light"
    state = "Public page and archived aggregate evidence"
    if name == "demonstration":
        state = "Deterministic synthetic illustration, with no inference request"
    add("public", path, route, theme, state, "1440px wide" if name == "demonstration" else None)

for path in sorted(WORKSPACE.glob("*.png")):
    match = re.fullmatch(r"(.+)-(light|dark)-(\d+)", path.stem)
    if match:
        area, theme, width = match.groups()
        route = "Workspace overview" if area == "workspace-overview" else area
        add("workspace-matrix", path, route, theme.title(), "Test workspace, including initial loading and empty states", width + " × 900")

for name, route, state in [
    ("desktop-login", "Sign in", "Blank sign-in form"),
    ("registration", "Register", "Blank registration form"),
    ("onboarding", "Workspaces", "First-time workspace state"),
    ("monitoring-synthetic-history", "Live activity / Watch zones", "Synthetic scheduler history"),
    ("activity-reconnected", "Live activity", "Authenticated workspace after reconnect"),
    ("copilot-watch-evidence", "AI Copilot", "Grounded synthetic watch-zone evidence"),
]:
    add("workspace", WORKSPACE / f"{name}.png", route, "Light", state)

for path in sorted((CAPTURES / "product-final/demo").glob("*.png")):
    add("demo", path, "Public workspace demonstration", "System", "Labeled synthetic demonstration")

for name, route, state in [
    ("sample-library", "Analysis Studio", "Sample catalog and verified input"),
    ("results-1440", "Analysis Studio", "Completed worker-backed analysis"),
    ("batch-completed", "Batch processing", "Completed aligned catalog pair"),
    ("temporal-exposure", "Temporal change and exposure", "Comparison of real predictions from aligned synthetic inputs"),
    ("copilot-analysis-batch", "AI Copilot", "Grounded evidence from the synthetic analysis and batch"),
    ("report-preview", "Reports and exports", "Rendered scientific PDF for the catalog run"),
]:
    add("sample-workflow", SAMPLE / f"{name}.png", route, "Light", state)

for path in sorted(SAMPLE.glob("*.png")):
    match = re.fullmatch(r"(dashboard|analytics)-(light|dark)-(\d+)", path.stem)
    if match:
        route, theme, width = match.groups()
        add("sample-workflow", path, route, theme.title(), "Real workspace measurements from synthetic samples", width + " × 900")

for name, state in [("gis-populated", "Four canonical layers, vector selection and sampled values"),
                    ("gis-distance", "Comparison and geodesic measurement")]:
    add("sample-workflow", GIS / f"{name}.png", "GIS Explorer", "Light", state, "1440 × 900")

selected = [
    ("public/desktop-hero.png", "Public landing"),
    ("sample-workflow/dashboard-light-1440.png", "Intelligence dashboard"),
    ("sample-workflow/sample-library.png", "Sample imagery"),
    ("sample-workflow/gis-populated.png", "GIS Explorer"),
    ("sample-workflow/report-preview.png", "Scientific report"),
    ("sample-workflow/copilot-analysis-batch.png", "Grounded Copilot"),
    ("workspace-matrix/research-dark-1440.png", "Research Center"),
    ("sample-workflow/temporal-exposure.png", "Temporal and exposure"),
    ("sample-workflow/analytics-dark-390.png", "Mobile analytics"),
]

composite = Image.new("RGB", (1800, 1230), "#0d1a2a")
draw = ImageDraw.Draw(composite)
for index, (name, caption) in enumerate(selected):
    source = entries[name][0]
    left, top = (index % 3) * 600 + 16, (index // 3) * 410 + 12
    with Image.open(source) as image:
        offset = 780 if name.endswith("/temporal-exposure.png") else 0
        image = image.convert("RGB").crop((0, offset, image.width, min(offset + 900, image.height)))
        image = ImageOps.contain(image, (568, 363))
        composite.paste(image, (left + (568 - image.width) // 2, top + (363 - image.height) // 2))
    draw.text((left, top + 376), caption, fill="#eff6ff", font_size=21)
composite.save(OUTPUT / "portfolio-composite.png", optimize=True)


def write(name, keep, lightweight=False):
    index = io.StringIO(newline="")
    writer = csv.writer(index)
    writer.writerow(["File", "Route or surface", "Viewport", "Capture pixels", "Theme", "State and provenance"])
    with ZipFile(OUTPUT / name, "w", ZIP_DEFLATED) as archive:
        for filename in keep:
            source, row = entries[filename]
            if lightweight:
                with Image.open(source) as image:
                    image = image.convert("RGB")
                    image.thumbnail((1400, 1900))
                    data = io.BytesIO()
                    image.save(data, format="WEBP", quality=87)
                    filename = filename.removesuffix(".png") + ".webp"
                    archive.writestr(filename, data.getvalue())
                    row = [filename, *row[1:3], f"{image.width} × {image.height}", *row[4:]]
            else:
                archive.write(source, filename)
            writer.writerow(row)
        archive.writestr("VISUAL_INDEX.csv", index.getvalue())
        archive.write(OUTPUT / "portfolio-composite.png", "portfolio-composite.png")
    with ZipFile(OUTPUT / name) as archive:
        assert archive.testzip() is None
        print(f"{name}: {len(archive.namelist())} entries, integrity passed")


write("FloodVision_Final_Platform_Screenshots.zip", sorted(entries))
write("FloodVision_Curated_Portfolio_Screenshots.zip", [name for name, _ in selected], lightweight=True)
