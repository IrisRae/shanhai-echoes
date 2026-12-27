"""Update the existing defense deck, inventory and Word report with the final evidence."""
import json
from pathlib import Path
from shutil import copy2

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from openpyxl import load_workbook
from pptx import Presentation


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
MEDIA = ROOT / "Media"
WORK = ROOT / "Process/VisualPolish"
BACKUP = WORK / "before/docs"
BACKUP.mkdir(parents=True, exist_ok=True)
EDITION = "1.1.0"
TRIS = 419586


def original(name):
    reference = BACKUP / name
    if not reference.is_file():
        copy2(DOCS / name, reference)
    return reference


startup_path = WORK / "benchmark-cap-startup.json"
if not startup_path.is_file():
    startup_path = WORK / "smoke-startup.json"
startup = json.loads(startup_path.read_text(encoding="utf-8-sig"))["processStartToFirstFrameSeconds"]
mode = WORK / "benchmark-cap.json"
benchmark = json.loads(mode.read_text(encoding="utf-8-sig")) if mode.is_file() else {}
fps = benchmark.get("meanFps", 0)
valid_pacing = (
    benchmark.get("width") == 1920 and benchmark.get("height") == 1080
    and benchmark.get("targetFrameRate") == 60 and 58 <= fps <= 61
)
measured = (f"1920 × 1080，帧率上限 60，95 秒平均 {fps:.2f} FPS。"
            if valid_pacing else "桌面帧率上限设为 60。新版的有效可见窗口帧率结果待补测。")


def exchange(shape, replacements):
    for paragraph in shape.text_frame.paragraphs:
        runs = list(paragraph.runs)
        if not runs:
            continue
        original_text = paragraph.text
        updated = original_text
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != original_text:
            runs[0].text = updated
            for run in runs[1:]:
                run.text = ""


deck_name = "山海回响_答辩.pptx"
deck = Presentation(original(deck_name))
changes = {
    3: {"以同一高度数据对照地形网格与山体起伏，铜线标出栈道。":
        "高度数据也用于埋合峰柱基脚，消除坡面上露出的平底。"},
    5: {"晴天雾密度 0.0037，薄雾预设提高至 0.0082。":
        "晴岚雾密度为 0.0015，薄雾预设为 0.004。"},
    6: {"T 切换 78 秒游线，O 切换俯瞰，V 切换天气。":
        "T 开启 78 秒游线，每站停 1.5 秒。O 俯瞰，V 切换天气。"},
    11: {"419,618": "419,586", "34,392": "34,360"},
    12: {"95 秒实测，先看帧耗时": "1080p 运行与交互验证",
         "实测配置　RTX 5060 Laptop GPU · 46,817 帧 · 平均 492.80 FPS · 启动至首帧 4.348 s":
         f"新版首帧 {startup:.2f} s · " + (f"限帧实测 {fps:.2f} FPS" if valid_pacing else "上限 60 FPS · 可见窗口帧率待复测"),
         "95% 分位帧耗时 / ms": "前版 95% 分位帧耗时 / ms",
         "最慢单帧 / ms": "前版最慢单帧 / ms",
         "峰值工作集 / MiB": "前版峰值工作集 / MiB"},
    13: {"66 s / Blender 运镜": "60 s / 新版合成演示",
         "7 个机位，串联河湾、骑行、鹦鹉螺与远峰。": "新版运镜、启动页和原版交互实录。",
         "放映时点击画面可播放影片": "放映时点击左侧画面播放"},
}
for slide_index, replacements in changes.items():
    for shape in deck.slides[slide_index].shapes:
        if shape.has_text_frame:
            exchange(shape, replacements)
presentation = deck.slides[13]
poster_shape = presentation.shapes[12]
movie = presentation.shapes.add_movie(str(MEDIA / "PolishedWalkthrough.mp4"),
    poster_shape.left, poster_shape.top, poster_shape.width, poster_shape.height,
    poster_frame_image=str(MEDIA / "Renders/Polished/01_overview.png"), mime_type="video/mp4")
assert movie.width > 0 and len(deck.slides) == 15
deck.save(DOCS / deck_name)


book_name = "asset_inventory.xlsx"
workbook = load_workbook(original(book_name))
for sheet in workbook:
    for row in sheet:
        for cell in row:
            if isinstance(cell.value, str):
                cell.value = cell.value.replace("419,618", "419,586").replace("34,392", "34,360")
            elif sheet.title == "模型资源" and cell.value in (419618, 34392):
                cell.value -= 32
checklist = workbook["验收记录"]
for row in checklist.iter_rows(min_row=2):
    if "性能" in str(row[0].value):
        row[2].value = f"{measured} 当前构建从进程启动至首帧 {startup:.2f} 秒。"
checklist.append(("峰柱基脚", "坡面自然衔接", "76 座峰柱，908 个基环顶点。修订后地表上方露出数为 0，峰柱仍为 17,856 三角面。"))
checklist.append(("新版影像", "六张 1080p 效果图，60–120 秒实录", "六张 1920 × 1080 效果图，新版演示 60 秒。"))
workbook.save(DOCS / book_name)


report_name = "course_design.docx"
report = Document(original(report_name))
report.add_page_break()
title = report.add_paragraph()
run = title.add_run("附录 B 新版交付验收")
run.bold = True
run.font.size = Pt(16)
run.font.color.rgb = RGBColor(0, 0, 0)


def add(text):
    paragraph = report.add_paragraph(text)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.line_spacing = 1.18


add(f"本页记录 Windows {EDITION} 和统一 Blender 源文件的验收结果。正文的前版实测保留供对照。")
add("场地与模型　河谷地形为 224 m × 224 m，由 1025 × 1025 高程数据控制。包含山脊、溪谷、栈道、观景平台及远峰。六类植被共 500 株，含乔木、灌木、草、蕨与藤本。12 种岩石形态用于 141 块落地岩石，另有 76 座喀斯特峰柱。")
add(f"几何与材质　Blender 主场景按最高精度三角化，并逐个计入摆放实例，共 {TRIS:,} 三角面。地形按三个距离级别切换，植物远景用双面透明裁切卡。地表混合草苔、土和岩石，七套各五通道 PBR 贴图均为 512 × 512。两张水波法线为 256 × 256。")
add("模型修订　峰柱底环按实测坡面逐点下沉，908 个底环顶点中高于相应地表的数量从 564 减至 0。四个 Blender 文件统一为 24 fps，次级场景链接主文件。鹈鹕踏板相隔 46.8 帧回到同一位置，每圈为 1.95 秒。")
add("光照与交互　暖色侧光、渐变天空和高度雾形成远近层次。晴岚与薄雾的雾密度分别为 0.0015 和 0.004。桌面验证八处站位皆可到达并读卡，六类植物与两种岩石可点击。78 秒导览包含八次 1.5 秒停留。另可切换俯瞰、天气、飞行跟拍和神经剖视。")
add(f"运行验收　新版从进程启动至首帧为 {startup:.2f} 秒。{measured} 键鼠和 OpenXR 控制列于播放器旁的 README.txt。")
add("影像交付　提交六张 1920 × 1080 效果图与 60 秒演示。影片包含四段重新渲染的镜头、新版启动页和实机画面，并节选原版播放器中的读卡、天气、俯瞰和剖视操作。")
report.save(DOCS / report_name)
