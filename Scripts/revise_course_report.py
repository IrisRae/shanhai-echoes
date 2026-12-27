"""Update report scenes and consolidate its bibliography without changing citation anchors."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from shutil import copy2

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/course_design.docx"
WORK = ROOT / "Process/VisualPolish"
SCENES = WORK / "report-scenes"
STAGED = WORK / "report-format/report-revised.docx"
BASELINE = WORK / "report-format/before-references-and-scenes.docx"

copy2(SOURCE, BASELINE)
document = Document(BASELINE)
paras = list(document.paragraphs)

header = next(p for p in paras if p.style.name == "山海章题" and p.text == "参考文献")
toc = next(p for p in paras if p.style.name == "山海目录" and p.text.startswith("参考文献\t"))
contents_end = next(p for p in paras if p.style.name == "山海目录" and p._p.xpath("./w:pPr/w:sectPr"))
section = contents_end._p.xpath("./w:pPr/w:sectPr")[0]
contents_end._p.addnext(toc._p)
toc._p.get_or_add_pPr().append(section)
body = document._element.body
body.sectPr.addprevious(header._p)
header.paragraph_format.page_break_before = True
header.paragraph_format.keep_with_next = True
header.alignment = WD_ALIGN_PARAGRAPH.CENTER
spacing = header._p.xpath("./w:pPr/w:spacing")
if spacing:
    spacing[0].getparent().remove(spacing[0])


def add_resource_link(paragraph, title, target):
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(target, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = title
    run.append(text)
    link.append(run)
    paragraph._p.append(link)


refs = [p for p in paras if re.match(r"^\[\d+\] ", p.text)]
assert len(refs) == 18


def style_reference(paragraph):
    paragraph.style = document.styles["山海文献"]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.left_indent = Pt(21)
    paragraph.paragraph_format.first_line_indent = Pt(-21)
    paragraph.paragraph_format.keep_together = True
    paragraph.paragraph_format.keep_with_next = False


def write_citation(paragraph, metadata, doi_url=None):
    if not doi_url:
        paragraph.add_run(metadata)
        return
    marker = re.search(r" \[[JMC]\]", metadata)
    title_start = metadata.index(". ") + 2
    paragraph.add_run(metadata[:title_start])
    add_resource_link(paragraph, metadata[title_start:marker.start()], doi_url)
    paragraph.add_run(metadata[marker.start():])


for index, paragraph in enumerate(refs, 1):
    text = paragraph.text
    assert text.startswith(f"[{index}] ")
    style_reference(paragraph)
    if index <= 12:
        text = re.sub(r"\s+ISBN .*", "", text)
        text = re.sub(r"(\d)[–—](\d)", r"\1-\2", text)
        paragraph.clear()
        metadata, has_doi, doi = text.partition(" DOI: ")
        metadata = re.sub(r"(?<=\S)\[([JMC])\]", r" [\1]", metadata)
        write_citation(paragraph, metadata, "https://doi.org/" + doi.rstrip(".") if has_doi else None)
    else:
        name, path = text.split(". ", 2)[1:]
        paragraph.clear()
        paragraph.add_run(f"[{index}] 项目组. ")
        local_path = path.rstrip(".")
        assert (ROOT / local_path).is_file()
        add_resource_link(paragraph, name, "../" + local_path)
        paragraph.add_run(" [R]. 2026.")
    body.sectPr.addprevious(paragraph._p)

extra_references = (
    ("SLATER M, WILBUR S. A framework for immersive virtual environments (FIVE): speculations on the role of presence in virtual environments [J]. Presence: Teleoperators and Virtual Environments, 1997, 6(6): 603-616.",
     "https://doi.org/10.1162/pres.1997.6.6.603"),
    ("KHRONOS GROUP. Khronos OpenXR Registry [EB/OL].",
     "https://registry.khronos.org/OpenXR/"),
    ("UNITY TECHNOLOGIES. LOD Group: Unity 2022.3 Manual [EB/OL].",
     "https://docs.unity3d.com/2022.3/Documentation/Manual/class-LODGroup.html"),
    ("UNITY TECHNOLOGIES. GPU instancing: Unity 2022.3 Manual [EB/OL].",
     "https://docs.unity3d.com/2022.3/Documentation/Manual/GPUInstancing.html"),
    ("SOUSA T. Vegetation procedural animation and shading in Crysis [EB/OL]//GPU Gems 3. 2007.",
     "https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis"),
    ("BURLEY B. Physically-based shading at Disney [EB/OL]. SIGGRAPH, 2012.",
     "https://www.disneyanimation.com/publications/physically-based-shading-at-disney/"),
    ("UNITY TECHNOLOGIES. Color grading: Post Processing 3.4.0 Manual [EB/OL].",
     "https://docs.unity3d.com/Packages/com.unity.postprocessing@3.4/manual/Color-Grading.html"),
    ("UNITY TECHNOLOGIES. Application.targetFrameRate: Unity 2022.3 Scripting API [EB/OL].",
     "https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Application-targetFrameRate.html"),
    ("UNITY TECHNOLOGIES. Profiling your application: Unity 2022.3 Manual [EB/OL].",
     "https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-profiling-applications.html"),
)
for index, (reference, url) in enumerate(extra_references, 19):
    paragraph = document.add_paragraph()
    style_reference(paragraph)
    if "[EB/OL]" in reference:
        paragraph.add_run(f"[{index}] {reference} [2026-11-29]. ")
        add_resource_link(paragraph, url, url)
        paragraph.add_run(".")
    else:
        write_citation(paragraph, f"[{index}] {reference}", url)

design_context = (
    (("沉浸体验　Slater 与 Wilbur 将视听覆盖和用户动作与系统响应的对应关系视为沉浸的技术因素", 19),
     ("本项目用连续地貌和可预测的移动反馈建立空间感，头显端的视图空间与输入动作参考 OpenXR 接口", 20)),
    (("地形与植被　地形分级按屏幕中的相对尺寸换用网格，远处优先保留河谷和山脊的轮廓", 21),
     ("共享网格和材质的植被可由 GPU 实例化，减少重复绘制提交", 22),
     ("叶片的顶点风摆与远景卡片采用游戏植被渲染中常用的两类处理", 23)),
    (("渲染与性能　材质以粗糙度等参数控制反射；本项目通过区分石、木和铜的高光表现材质差异", 24),
     ("后处理通过 ACES 色调映射保留发光环和亮面层次", 25),
     ("桌面模式以目标帧率限制渲染频率", 26),
     ("运行开销在目标设备的独立播放器中计量，以减少编辑器对结果的影响", 27)),
)
for sentences in design_context:
    paragraph = header.insert_paragraph_before(style="山海正文")
    for text, index in sentences:
        paragraph.add_run(text)
        paragraph.add_run(f"[{index}]").font.superscript = True
        paragraph.add_run("。")

# The bibliography uses the same 12 pt Song type and 1.5-line spacing as the body.
for tag in document.styles["山海文献"]._element.xpath("./w:pPr/w:spacing"):
    tag.set(qn("w:after"), "0")

scene_files = {
    1: "01_river_gate.png",
    31: "05_nautilus.png",
    54: "01_river_gate.png",
    55: "02_pelican_express.png",
    56: "03_boardwalk.png",
    57: "04_armillary.png",
    58: "05_nautilus.png",
    59: "06_pavilion.png",
    60: "07_karst_horizon.png",
}
updated = {}
changed_parts = {}
for picture, caption in zip(paras, paras[1:]):
    figure = re.match(r"图(\d+)\s", caption.text)
    drawings = picture._p.xpath(".//a:blip | .//*[local-name()='imagedata']")
    if not figure or not drawings or int(figure[1]) not in scene_files:
        continue
    number = int(figure[1])
    file = SCENES / scene_files[number]
    relationship = drawings[0].get(qn("r:embed")) or drawings[0].get(qn("r:id"))
    part = document.part.related_parts[relationship]
    if part.partname not in changed_parts:
        old = part.blob
        with Image.open(BytesIO(old)) as original, Image.open(file) as render:
            assert render.size == (1920, 1080)
            encoded = BytesIO()
            ImageOps.fit(render.convert("RGB"), original.size, method=Image.Resampling.LANCZOS).save(
                encoded, format="JPEG", quality=93, subsampling=0, optimize=True)
        part._blob = encoded.getvalue()
        assert part.blob != old
        changed_parts[part.partname] = sha256(part.blob).hexdigest()
    for inline in picture._p.xpath(".//wp:docPr"):
        inline.set("descr", caption.text)
    for legacy in picture._p.xpath(".//*[local-name()='imagedata']"):
        legacy.set("{urn:schemas-microsoft-com:office:office}title", caption.text)
    updated[number] = file.relative_to(ROOT).as_posix()

assert set(updated) == set(scene_files)
for paragraph in paras:
    paths = [f"Media/Renders/{name}" for name in set(scene_files.values())]
    for run in paragraph.runs:
        original_text = run.text
        revised_text = original_text
        for path in paths:
            revised_text = revised_text.replace(path, f"Process/VisualPolish/report-scenes/{Path(path).name}")
        revised_text = revised_text.replace("环内一圈淡青色亮线", "内环的铜绿色轮廓")
        revised_text = revised_text.replace("另一个环以淡青色亮线围合成圆", "另一个环以铜绿色的金属边围合成圆")
        revised_text = revised_text.replace("纤细的铜架与发亮的内圈", "纤细的铜架与带铜绿的内圈")
        if revised_text != original_text:
            run.text = revised_text

for marker in document._element.xpath(".//w:lastRenderedPageBreak"):
    marker.getparent().remove(marker)
document.save(STAGED)
(SCENES / "report-images.json").write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
