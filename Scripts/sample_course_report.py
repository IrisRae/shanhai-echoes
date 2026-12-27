"""Build a review copy with the original cover, contents, abstract and last appendix."""
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "Process/VisualPolish/report-format"
document = Document(ROOT / "docs/course_design.docx")
paragraphs = document.paragraphs
chapter = next(p._p for p in paragraphs if p.text == "1　需求分析" and p.style.name == "山海章题")
appendix = next(p._p for p in paragraphs if p.text == "附录 B 新版交付验收" and p.style.name == "山海章题")
stop = appendix.getprevious()
body = document._element.body
node = chapter
while node is not stop:
    following = node.getnext()
    body.remove(node)
    node = following
for item in body.xpath(".//w:instrText"):
    run = item.getparent()
    run.getparent().remove(run)
for item in body.xpath(".//w:fldChar"):
    run = item.getparent()
    run.getparent().remove(run)
for node in body.xpath(".//w:lastRenderedPageBreak"):
    node.getparent().remove(node)
document.save(WORK / "layout-sample.docx")
