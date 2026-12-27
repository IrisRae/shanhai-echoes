"""Extend the shipped environment inventory with its actual Unity material bindings."""
import csv
import json
from pathlib import Path
from struct import unpack


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish"
ASSETS = ROOT / "Unity"
TEXTURES = ASSETS / "Assets/Art/Textures/Landscape"
inventory = ROOT / "Blender/Landscape/export/geometry_inventory.csv"
geometry = json.loads((WORK / "blender-before.json").read_text(encoding="utf-8"))["objects"]
palette = json.loads((ASSETS / "Assets/Art/MaterialPalette.json").read_text(encoding="utf-8-sig"))
by_name = {entry["name"]: entry for entry in palette["materials"]}


def texture_names(material):
    data = by_name[material]
    textures = {Path(data[key]).name for key in ("albedo", "normal") if data.get(key)}
    textures.update(Path(extra["texture"]).name for extra in data.get("extra", ()))
    if data.get("albedo", "").endswith("_BaseColor.png"):
        stem = Path(data["albedo"]).name.removesuffix("_BaseColor.png")
        textures.update(f"{stem}_{role}.png" for role in ("Roughness", "AO")
                        if (TEXTURES / f"{stem}_{role}.png").is_file())
    if material == "MossBank":
        textures.update(("Soil_Roughness.png", "Rock_Roughness.png"))
    if material == "GlacialWater":
        textures.update(("WaterCurrent.png", "WaterRipples.png"))
    return sorted(textures)


def spec(name):
    with (TEXTURES / name).open("rb") as image:
        header = image.read(29)
    width, height, bits = unpack(">IIB", header[16:25])
    assert max(width, height) <= 2048
    return f"{name} ({width}×{height}, {bits}-bit PNG)"


with inventory.open(encoding="utf-8-sig", newline="") as source:
    rows = list(csv.DictReader(source))
assert sum(int(row["TrianglesTotal"]) for row in rows) == 260744
for row in rows:
    names = geometry[row["Mesh"]]["materials"]
    row["Materials"] = " | ".join(names)
    row["TextureSpecs"] = " | ".join(spec(name) for name in sorted({t for m in names for t in texture_names(m)}))
with inventory.open("w", encoding="utf-8-sig", newline="") as output:
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
