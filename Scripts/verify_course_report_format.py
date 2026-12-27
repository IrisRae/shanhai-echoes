"""Verify Word's formatting structure, contents and exported pagination."""
import json
from pathlib import Path
import re

from docx import Document
from docx.oxml.ns import qn
import pymupdf as fitz


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish/report-format"
document = Document(ROOT / "docs/course_design.docx")
paragraphs = document.paragraphs
sections = document.sections
assert len(sections) == 3
dimensions = {
    "page_width": 210, "page_height": 297, "top_margin": 30, "bottom_margin": 25,
    "left_margin": 30, "right_margin": 20, "header_distance": 25, "footer_distance": 18,
}
for section in sections:
    assert all(abs(getattr(section, key).mm - value) < .02 for key, value in dimensions.items())

for section, expected in zip(sections, (None, "lowerRoman", "decimal")):
    position = section._sectPr.find(qn("w:pgNumType"))
    if expected:
        assert position.get(qn("w:fmt"), "decimal") == expected
        assert position.get(qn("w:start")) == "1"
    footer = section.footer._element
    has_page = any("PAGE" in (node.get(qn("w:instr")) or node.text or "")
                   for node in footer.xpath(".//w:fldSimple | .//w:instrText"))
    assert has_page == bool(expected)
assert sections[-1].header.paragraphs[0].text == "山西晋中理工学院 虚拟现实技术 课程设计说明书"

styles = {"山海章题": ("黑体", 15, True), "山海节题": ("黑体", 12, True),
          "山海三级": ("黑体", 12, False), "山海正文": ("宋体", 12, False),
          "山海图注": ("宋体", 10.5, False), "山海表字": ("宋体", 10.5, False)}
for name, (font, size, bold) in styles.items():
    style = document.styles[name]
    fonts = style._element.xpath("./w:rPr/w:rFonts")[0]
    assert fonts.get(qn("w:eastAsia"), fonts.get(qn("w:ascii"))) == font
    assert style.font.size.pt == size and bool(style.font.bold) == bold
    assert style.paragraph_format.line_spacing == 1.5
spacing = document.styles["山海章题"]._element.pPr.spacing
assert spacing.get(qn("w:beforeLines")) == spacing.get(qn("w:afterLines")) == "50"

boundary = [i for i, p in enumerate(paragraphs) if p._p.xpath("./w:pPr/w:sectPr")][-1]
entries = [p.text.split("\t")[0] for p in paragraphs[:boundary + 1] if p.style.name == "山海目录"]
headings = [p.text for p in paragraphs[boundary + 1:] if p.style.name in ("山海章题", "山海节题", "山海三级")]
assert entries == headings, {"entries": len(entries), "headings": len(headings),
    "differences": [(a, b) for a, b in zip(entries, headings) if a != b][:12]}
page_numbers = [int(p.text.rsplit("\t", 1)[1]) for p in paragraphs[:boundary + 1] if p.style.name == "山海目录"]
assert page_numbers == sorted(page_numbers) and page_numbers[0] == 1

citations = []
for paragraph in paragraphs[boundary + 1:]:
    runs = paragraph.runs
    for index, run in enumerate(runs):
        if run.font.superscript and re.fullmatch(r"(\[\d+\])+", run.text):
            assert runs[index + 1].text.startswith("。"), paragraph.text
            citations.extend(int(value) for value in re.findall(r"\d+", run.text))
assert list(dict.fromkeys(citations)) == list(range(1, 19)), citations

full_report = WORK / "course_report.pdf"
pdf_path = full_report if full_report.is_file() else WORK / "layout-sample.pdf"
pdf = fitz.open(pdf_path)
assert len(pdf) >= 5
physical_body = next(i for i, page in enumerate(pdf) if "摘要" in page.get_text()
                     and "《山海回响》是一套沿溪谷行进" in page.get_text())
appendix = next(i for i, page in enumerate(pdf) if "本页记录 Windows 1.1.0" in page.get_text())


def footer_text(page):
    return page.get_text(clip=fitz.Rect(0, page.rect.height - 73, page.rect.width, page.rect.height)).strip()


assert not re.search(r"^1$", footer_text(pdf[0]), re.MULTILINE)
assert re.search(r"^i$", footer_text(pdf[1]), re.MULTILINE | re.IGNORECASE)
assert re.search(r"^1$", footer_text(pdf[physical_body]), re.MULTILINE)
indices = {"cover": 0, "contents": 1, "abstract": physical_body, "revised-appendix": appendix,
           "last-page": len(pdf) - 1}
for name, index in indices.items():
    pdf[index].get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False).save(WORK / f"{name}.png")
for page in pdf[physical_body:]:
    assert len(page.get_text().strip()) > 30, page.number
summary = {"visual_review": pdf_path.name, "reviewed_pdf_pages": len(pdf),
           "contents_entries": len(entries), "citation_occurrences": len(citations),
           "body_starts_on_physical_page": physical_body + 1, "appendix_body_page": page_numbers[-1],
           "paper_mm": [210, 297], "margins_mm": [30, 25, 30, 20]}
(WORK / "verified-layout.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
