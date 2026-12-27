"""Apply the course's Word style and section rules while preserving its content and template."""
from copy import deepcopy
import json
from pathlib import Path
import re
from shutil import copy2

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt
from docx.text.paragraph import Paragraph


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/course_design.docx"
WORK = ROOT / "Process/VisualPolish/report-format"
WORK.mkdir(parents=True, exist_ok=True)
title = "附录 B 新版交付验收"
header_text = "山西晋中理工学院 虚拟现实技术 课程设计说明书"


def set_attr(element, **values):
    for name, value in values.items():
        element.set(qn(f"w:{name}"), str(value))


def typeface(rpr, font, size, bold=None):
    fonts = rpr.get_or_add_rFonts()
    for key in list(fonts.attrib):
        if "theme" in key.lower():
            del fonts.attrib[key]
    set_attr(fonts, ascii=font, hAnsi=font, eastAsia=font, cs=font)
    rpr.get_or_add_sz().val = Pt(size)
    for tag in ("szCs", "b", "bCs"):
        if tag in ("b", "bCs") and bold is None:
            continue
        node = rpr.find(qn("w:" + tag))
        if node is None:
            node = OxmlElement("w:" + tag)
            rpr.append(node)
        set_attr(node, val=round(size * 2) if tag == "szCs" else int(bold))


def paragraph_text_format(paragraph, font, size, bold=None):
    for run in paragraph.runs:
        if run.text:
            typeface(run._r.get_or_add_rPr(), font, size, bold)


def section_boundary(paragraph):
    return paragraph._p.xpath("./w:pPr/w:sectPr")


def add_internal_citation(paragraph, numbers):
    if not paragraph.text.endswith("。"):
        raise ValueError("Cited sentence must end with a Chinese full stop")
    paragraph.runs[-1].text = paragraph.runs[-1].text[:-1]
    citation = paragraph.add_run("".join(f"[{n}]" for n in numbers))
    citation.font.superscript = True
    paragraph.add_run("。")


report = Document(REPORT)
copy2(REPORT, WORK / "before-format.docx")
for section in report.sections:
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(30)
    section.bottom_margin = Mm(25)
    section.left_margin = Mm(30)
    section.right_margin = Mm(20)
    section.header_distance = Mm(25)
    section.footer_distance = Mm(18)

header = report.sections[2].header.paragraphs[0]
header.text = header_text
header.style = report.styles["山海页眉"]
paragraph_text_format(header, "黑体", 12, False)

body_styles = {
    "山海正文": ("宋体", 12, None),
    "山海章题": ("黑体", 15, True),
    "山海节题": ("黑体", 12, True),
    "山海三级": ("黑体", 12, False),
    "山海小题": ("黑体", 12, False),
    "山海表字": ("宋体", 10.5, None),
    "山海图注": ("宋体", 10.5, None),
    "山海目录": ("宋体", 10.5, None),
    "山海来源": ("宋体", 10.5, None),
    "山海文献": ("宋体", 12, None),
}
for name, (font, points, bold) in body_styles.items():
    style = report.styles[name]
    typeface(style._element.get_or_add_rPr(), font, points, bold)
    style.paragraph_format.line_spacing = 1.5
level_one = report.styles["山海章题"]
for key in ("before", "after", "beforeAutospacing", "afterAutospacing"):
    level_one._element.pPr.spacing.attrib.pop(qn("w:" + key), None)
set_attr(level_one._element.pPr.spacing, beforeLines=50, afterLines=50)
typeface(report.styles["山海页眉"]._element.get_or_add_rPr(), "黑体", 12, False)

paragraphs = report.paragraphs
boundaries = [i for i, paragraph in enumerate(paragraphs) if section_boundary(paragraph)]
cover_end, contents_end = boundaries
appendix = next(i for i, paragraph in enumerate(paragraphs) if paragraph.text == title)
paragraphs[appendix].style = level_one
for paragraph in paragraphs[appendix + 1:]:
    if paragraph.text:
        paragraph.style = report.styles["山海正文"]
        paragraph.paragraph_format.line_spacing = None
        paragraph.paragraph_format.space_after = None

# Retain the existing contents entries and bookmark links, including the three indentation levels.
# Add the new appendix by copying the top-level entry and its live page-reference field.
toc_model = next(paragraph for paragraph in paragraphs[cover_end:contents_end] if paragraph.style.name == "山海目录")
row = deepcopy(toc_model._p)
row.xpath(".//w:hyperlink")[0].set(qn("w:anchor"), "polish_appendix")
row.xpath(".//w:hyperlink//w:t")[0].text = title
row.xpath(".//w:fldSimple")[0].set(qn("w:instr"), r" PAGEREF polish_appendix \h ")
row.xpath(".//w:fldSimple//w:t")[0].text = "145"
last_entry = paragraphs[contents_end]
last_entry._p.addnext(row)
added = Paragraph(row, report._body)
added._p.get_or_add_pPr().append(section_boundary(last_entry)[0])
bookmark_id = max(int(node.get(qn("w:id"))) for node in report._element.xpath(".//w:bookmarkStart")) + 1
bookmark = OxmlElement("w:bookmarkStart")
set_attr(bookmark, id=bookmark_id, name="polish_appendix")
bookmark_end = OxmlElement("w:bookmarkEnd")
set_attr(bookmark_end, id=bookmark_id)
appendix_heading = paragraphs[appendix]._p
appendix_heading.insert(1, bookmark)
appendix_heading.append(bookmark_end)

for paragraph in report.paragraphs[cover_end + 1:]:
    spec = body_styles.get(paragraph.style.name)
    if spec:
        paragraph_text_format(paragraph, *spec)
        if paragraph.style.name == "山海章题":
            spacing = paragraph._p.xpath("./w:pPr/w:spacing")
            if spacing:
                spacing[0].getparent().remove(spacing[0])
for table in report.tables:
    for paragraph_xml in table._tbl.xpath(".//w:p"):
        paragraph = Paragraph(paragraph_xml, table)
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph_text_format(paragraph, "宋体", 10.5)

abstract = next(paragraph for paragraph in report.paragraphs if paragraph.text.startswith("场景布置六种植被"))
abstract.text = ("场景布置六种植被共 500 株，按最高精度展开实例共计 419,586 个三角面。"
                 "新版 Windows 播放器在 1920 × 1080 的可见窗口中完成 95 s 测试，平均为 59.99 帧/s。"
                 "八个观景站位均可贴地到达，六种植物和两处岩石的科普卡均可读取。"
                 "桌面端已完成测试，头显追踪与佩戴舒适性仍需设备实测。")

sources = [
    "项目组. 河谷资产清单. Blender/Landscape/export/geometry_inventory.csv.",
    "项目组. 峰柱基脚测量. Process/VisualPolish/karst/footing-validation.json.",
    "项目组. Blender 源文件与曲柄周期验证. Process/VisualPolish/blender-validation.json.",
    "项目组. Windows 功能检查. Process/VisualPolish/smoke.json.",
    "项目组. 1080p 帧耗时与加载记录. Process/VisualPolish/benchmark-cap.json.",
    "项目组. 交付项与影片解码记录. Process/VisualPolish/delivery-validation.json.",
]
for paragraph, citations in zip(paragraphs[appendix + 2:], ((13,), (13,), (14, 15), (16,), (17,), (18,))):
    add_internal_citation(paragraph, citations)
for index, source in enumerate(sources, 13):
    paragraph = report.add_paragraph(f"[{index}] {source}", style="山海来源")
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)

captions = [paragraph.text for paragraph in report.paragraphs if paragraph.style.name == "山海图注"]
figure_ids = [int(re.match(r"图(\d+)", text)[1]) for text in captions if re.match(r"图(\d+)", text)]
table_ids = [int(re.match(r"表(\d+)", text)[1]) for text in captions if re.match(r"表(\d+)", text)]
assert figure_ids == list(range(1, 61)) and table_ids == list(range(1, 99))
cites = [(run.text, paragraph.runs[index + 1].text)
         for paragraph in report.paragraphs for index, run in enumerate(paragraph.runs)
         if run.font.superscript and re.fullmatch(r"(\[\d+\])+", run.text)]
assert all(next_text.startswith("。") for _, next_text in cites)
temporary = WORK / "formatted.docx"
report.save(temporary)
copy2(temporary, REPORT)
(WORK / "layout-input.json").write_text(json.dumps({"sections": len(report.sections), "figures": len(figure_ids),
    "tables": len(table_ids), "existing_citations": len(cites), "contents_appendix": title}, ensure_ascii=False), encoding="utf-8")
