"""Decode samples from the completed MP4 and check cuts and motion in the encoded movie."""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROCESS = ROOT / "Process/Walkthrough"
VIDEO = ROOT / "Media/blender_walkthrough.mp4"


def main():
    runtime = "--" in sys.argv
    video, process = (map(Path, sys.argv[sys.argv.index("--") + 1:]) if runtime else (VIDEO, PROCESS))
    sample_times = (1, 3, 3.5, 7, 12, 25, 42, 46, 60, 95) if runtime else (4, 12, 12.5, 22, 33, 40, 42, 45, 53, 62)
    expected_frames = 2304 if runtime else 1584
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = 1920,1080
    scene.render.resolution_percentage = 100
    seq = scene.sequence_editor_create()
    strip = seq.strips.new_movie(video.stem, str(video), channel=1, frame_start=1)
    scene.render.use_sequencer = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.fps = round(strip.fps)
    scene.frame_end = strip.frame_duration
    camera = bpy.data.objects.new("Decoder", bpy.data.cameras.new("Decoder"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    samples = {}
    out = process / "decoded"
    out.mkdir(exist_ok=True)
    for seconds in sample_times:
        f = 1 + round(seconds * strip.fps)
        scene.frame_set(f)
        file = out / f"frame_{f:04}.png"
        scene.render.filepath = str(file)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(file))
        if tuple(img.size) != (1920,1080):
            raise ValueError(f"Unexpected native frame dimensions {tuple(img.size)}")
        img.scale(480,270)
        img.save()
        color = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(color)
        samples[seconds] = color.reshape(img.size[1], img.size[0], 4)[::6, ::6, :3].copy()
        bpy.data.images.remove(img)
    changes = [np.mean(np.abs(previous - current)).item()
               for previous, current in zip(list(samples.values()), list(samples.values())[1:])]
    results = {"fps":strip.fps, "frames":strip.frame_duration, "sample_seconds":list(samples),
               "source_frame_size":[1920,1080], "full_frame_thumbnail_size":[480,270],
               "sample_rgb_mean_abs_difference":changes,
               "pelican_motion_half_second_difference":float(np.mean(np.abs(samples[sample_times[1]] - samples[sample_times[2]])))}
    with video.open("rb") as stream:
        results["movie_sha256"] = hashlib.file_digest(stream,"sha256").hexdigest()
    if not runtime:
        results["nautilus_three_second_difference"] = float(np.mean(np.abs(samples[42] - samples[45])))
        if results["nautilus_three_second_difference"] < .01:
            raise ValueError(f"Flight sample lacks visible movement {results}")
    if round(strip.fps) != 24 or strip.frame_duration != expected_frames or min(changes) < .002:
        raise ValueError(f"Unexpected decoded video {results}")
    (process / "decode_verification.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results))


if __name__ == "__main__":
    main()
