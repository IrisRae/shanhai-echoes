"""Encode sequential Unity screenshots to H.264 with Blender's bundled encoder.

blender -b -t 4 --python-exit-code 2 -P encode_demo.py -- frames output.mp4 24
"""
import re
import struct
import sys
from pathlib import Path

import bpy


def image_size(path):
    with path.open("rb") as source:
        header = source.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG screenshot: {path.name}")
    return struct.unpack(">II", header[16:24])


def encode(directory, target, fps):
    frame_pat = re.compile(r"[0-9]+(?=\.png$)", re.IGNORECASE)
    indexed = []
    for file in directory.glob("*.png"):
        match = frame_pat.search(file.name)
        if match:
            indexed.append((int(match.group()), file))
    indexed.sort()
    if not indexed:
        raise ValueError(f"No numbered screenshots in {directory}")
    if [i for i, _ in indexed] != list(range(indexed[0][0], indexed[0][0] + len(indexed))):
        raise ValueError("Screenshot numbers are duplicated or incomplete")
    width, height = image_size(indexed[0][1])
    for _, file in indexed:
        if image_size(file) != (width, height):
            raise ValueError(f"Inconsistent resolution at {file.name}")

    scene = bpy.context.scene
    editor = scene.sequence_editor_create()
    strips = editor.strips
    strip = strips.new_image("Unity runtime capture", str(indexed[0][1]), channel=1, frame_start=1)
    for _, file in indexed[1:]:
        strip.elements.append(file.name)
    strip.frame_final_end = 1 + len(indexed)
    scene.frame_start = 1
    scene.frame_end = len(indexed)
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.use_sequencer = True
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.stem + "-encoding.mp4")
    scene.render.filepath = str(temporary)
    scene.render.use_file_extension = False
    if scene.camera is None:
        camera = bpy.data.objects.new("Encoder camera", bpy.data.cameras.new("Encoder camera"))
        scene.collection.objects.link(camera)
        scene.camera = camera
    print(f"Encoding {len(indexed)} frames, {width}x{height} at {fps} fps", flush=True)
    bpy.ops.render.render(animation=True)
    if not temporary.is_file() or temporary.stat().st_size < 1024:
        raise RuntimeError("Encoder did not produce a complete MP4")
    temporary.replace(target)
    print(f"Saved {target.name}: {len(indexed) / fps:.2f} seconds", flush=True)


if __name__ == "__main__":
    source, output, fps = sys.argv[sys.argv.index("--") + 1:]
    encode(Path(source).resolve(), Path(output).resolve(), int(fps))
