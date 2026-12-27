"""Check package data, media, and the evidence attached to the defense artifacts."""
import csv
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from PIL import Image


root = Path(__file__).resolve().parents[1]
work = root / "Process/VisualPolish"
export = root / "Blender/Landscape/export"
files = list((root / "Media/Renders/Polished").glob("*.png"))
assert len(files) == 6
for path in files:
    with Image.open(path) as image:
        assert image.size == (1920, 1080), path
        image.verify()

roles = {"BaseColor", "Normal", "Roughness", "Metallic", "AO"}
sets = {}
for folder in (root / "Textures").iterdir():
    if not folder.is_dir():
        continue
    entries = list(folder.glob("*.png"))
    if not entries:
        continue
    assert {path.stem.split("_")[-1] for path in entries} == roles, folder
    for path in entries:
        with Image.open(path) as image:
            assert image.size == (512, 512), path
    sets[folder.name] = len(entries)
assert len(sets) == 7

with (export / "geometry_inventory.csv").open(encoding="utf-8-sig", newline="") as stream:
    rows = list(csv.DictReader(stream))
assert sum(int(row["TrianglesTotal"]) for row in rows) == 260744
assert all(row["Materials"] for row in rows)

video = root / "Media/PolishedWalkthrough.mp4"
decode = (work / "walkthrough-decode.txt").read_text(encoding="utf-8")
assert "Duration: 00:01:00.00" in decode and "1920x1080" in decode and "24 fps" in decode and "Audio: aac" in decode
deck = root / "docs/山海回响_答辩.pptx"
with ZipFile(deck) as archive:
    assert len([s for s in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", s)]) == 15
    attached = [archive.read(info) for info in archive.infolist() if info.filename.endswith(".mp4")]
assert len(attached) == 1 and hashlib.sha256(attached[0]).hexdigest() == hashlib.sha256(video.read_bytes()).hexdigest()
report = Document(root / "docs/course_design.docx")
document = "\n".join(paragraph.text for paragraph in report.paragraphs)
assert "附录 B 新版交付验收" in document and "419,586" in document

smoke = json.loads((work / "smoke.json").read_text(encoding="utf-8-sig"))
assert smoke["readableCards"] == smoke["routeCount"] == 8
assert smoke["tourSeconds"] == 78 and smoke["machRings"] == 5
assert "xrsdk-pre-init-library" not in (root / "Build/ShanhaiEchoes_Data/boot.config").read_text()
report = {"stills": dict.fromkeys((p.name for p in sorted(files)), [1920, 1080]),
          "material_sets": sets, "environment_triangles": 260744, "master_triangles": 419586,
          "video_seconds": 60, "video_bytes": video.stat().st_size, "deck_slides": 15, "cards": 8}
(work / "delivery-validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
